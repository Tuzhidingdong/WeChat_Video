"""Safe downstream-only continuation for one frozen Micro Visual job.

Requires an explicit job_id. Never runs article discovery, Summary, Planner,
Stage A or Stage B. Reuses the existing Flow browser/submission/download and
Channels upload adapter.
"""
from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from . import channels_uploader as cu
from .media import probe_media
from .micro_visual_browser import (
    FlowBrowserController, ensure_flow_session, load_flow_config, submit_flow_generation,
)
from .micro_visual_download import DownloadCapture, prepare_job_download_dir
from .micro_visual_flow_guard import guard_before_submit, load_event, load_pending, submission_state
from .micro_visual_flow_identity import FlowGenerationCapture
from .micro_visual_flow_result import (
    PROMPT_MATCH_MIN_SCORE, RESULTS_LOCATED, RESULT_LOCATED,
    classify_states, download_generation_result,
    locate_generation_result, open_result_candidate_menu,
)
from .micro_visual_plan import prompt_sha256
from .micro_visual_summary_source import title_key
from .micro_visual_upload_adapter import (
    DRAFT_SAVED, upload_micro_visual_run, verify_uploader_identity,
)
from .process import run_checked
from .tooling import resolve_command, tool_env

LEDGER_PATH = "runtime/micro_visual_jobs.jsonl"


class ContinuationError(RuntimeError):
    pass


def _read_ledger(root: Path) -> list[dict[str, Any]]:
    path = root / LEDGER_PATH
    if not path.is_file():
        return []
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            records.append(json.loads(line))
    return records


def _append_ledger(root: Path, record: dict[str, Any]) -> None:
    path = root / LEDGER_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        handle.flush()


def validate_video(path: Path, config: dict[str, Any]) -> dict[str, Any]:
    """Read-only media validation; fail closed on missing/invalid streams."""
    probe = probe_media(path, count_frames=True)
    video = next((s for s in probe.get("streams", []) if s.get("codec_type") == "video"), None)
    audio = next((s for s in probe.get("streams", []) if s.get("codec_type") == "audio"), None)
    if video is None:
        raise ContinuationError("video stream missing")
    if audio is None:
        raise ContinuationError("audio stream missing")
    duration = float((probe.get("format") or {}).get("duration") or 0)
    if not 10.0 <= duration <= 20.0:
        raise ContinuationError(f"unexpected duration: {duration}")
    width, height = int(video.get("width") or 0), int(video.get("height") or 0)
    if width <= 0 or height <= 0 or abs(width / height - 9 / 16) > 0.05:
        raise ContinuationError(f"unexpected frame size/aspect: {width}x{height}")
    frames = int(video.get("nb_read_frames") or 0)
    if frames <= 0:
        raise ContinuationError("no decodable video frames")
    # Decode the whole file to prove it is playable, without re-encoding it.
    run_checked(
        [resolve_command("ffmpeg"), "-v", "error", "-i", str(path), "-f", "null", "-"],
        timeout_seconds=300, env=tool_env(),
    )
    return {
        "status": "PASS",
        "path": str(path),
        "sha256": cu._sha256(path),
        "size_bytes": path.stat().st_size,
        "duration_seconds": duration,
        "width": width, "height": height,
        "aspect_ratio": f"{width}:{height}",
        "video_codec": video.get("codec_name"),
        "audio_codec": audio.get("codec_name"),
        "decoded_frames": frames,
        "checked_at": datetime.now().isoformat(timespec="seconds"),
    }



def _collect_result_candidates(located: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalize one located result or all equally top-scoring result candidates."""
    state = str(located.get("state") or "")
    if state == RESULT_LOCATED:
        return [dict(located)]
    if state != RESULTS_LOCATED:
        raise ContinuationError(str(located.get("reason") or "Flow result not located"))

    candidates = located.get("result_candidates")
    if not isinstance(candidates, list) or len(candidates) < 2:
        raise ContinuationError("multi-result locator returned fewer than two candidates")
    normalized: list[dict[str, Any]] = []
    seen_tile_indices: set[int] = set()
    expected_tile_counts: set[int] = set()
    for item in candidates:
        if not isinstance(item, dict):
            raise ContinuationError("multi-result batch contains a malformed candidate")
        try:
            tile_index = int(item["tile_index"])
            tile_total_count = int(item["tile_total_count"])
            score = float(item["prompt_match_score"])
        except (KeyError, TypeError, ValueError):
            raise ContinuationError("multi-result candidate is missing its tile index/count/score")
        if tile_index < 0 or tile_total_count < 1 or tile_index >= tile_total_count:
            raise ContinuationError("multi-result candidate has an invalid tile index")
        if not (PROMPT_MATCH_MIN_SCORE <= score <= 1.0):
            raise ContinuationError("multi-result candidate is below threshold or has an invalid score")
        if tile_index in seen_tile_indices:
            raise ContinuationError("multi-result batch contains a duplicate tile index")
        seen_tile_indices.add(tile_index)
        expected_tile_counts.add(tile_total_count)
        normalized.append(dict(item))
    if len(expected_tile_counts) != 1:
        raise ContinuationError("multi-result candidates were ranked against different result grids")
    return sorted(normalized, key=lambda item: int(item["tile_index"]))


def _candidate_title(base_title: str, ordinal: int, config: dict[str, Any]) -> str:
    """Give each tied result a distinct, short draft title for manual review."""
    if ordinal < 1:
        raise ContinuationError("candidate ordinal must be positive")
    value = ordinal
    label = ""
    while value:
        value, remainder = divmod(value - 1, 26)
        label = chr(ord("A") + remainder) + label
    suffix = f"（{label}）"
    max_chars = int(config.get("title_max_chars", 16))
    min_chars = int(config.get("title_min_chars", 6))
    prefix = base_title[: max_chars - len(suffix)]
    title = prefix + suffix
    if len(title) < min_chars or len(title) > max_chars:
        raise ContinuationError(
            "cannot add a distinct candidate marker within the Channels title length limit"
        )
    return title


def continue_micro_visual_run(
    project_root: Path,
    job_id: str,
    *,
    deps: dict[str, Any] | None = None,
) -> dict[str, Any]:
    root = project_root.resolve()
    if not job_id or any(ch in job_id for ch in "\\/.."):
        raise ContinuationError("invalid job_id")
    run_dir = root / "outputs" / job_id
    if not run_dir.is_dir():
        raise ContinuationError(f"job directory missing: {run_dir}")
    plan = json.loads((run_dir / "micro_visual_plan.json").read_text(encoding="utf-8"))
    binding = json.loads((run_dir / "visual_theme_binding.json").read_text(encoding="utf-8"))
    source_evidence = json.loads((run_dir / "source_evidence.json").read_text(encoding="utf-8"))
    if str(plan.get("job_id")) != job_id:
        raise ContinuationError("plan job_id mismatch")
    if str(binding.get("article_id")) != str(source_evidence.get("article_id")):
        raise ContinuationError("article identity mismatch")
    original_draft_title = str(plan.get("draft_title") or "").strip()
    draft_title = (run_dir / "draft_title.txt").read_text(encoding="utf-8").strip()
    if draft_title != original_draft_title:
        raise ContinuationError("draft title mismatch")
    if not 6 <= len(original_draft_title) <= 16:
        raise ContinuationError("frozen draft title is outside the 6-16 character Channels title range")
    # The job title is frozen in the plan before Flow submission. For legacy
    # jobs, the already-resolved draft_title remains authoritative; never re-read
    # an old narration/summary sentence to choose a different title.
    selected_title = str(source_evidence.get("selected_title") or original_draft_title).strip()
    if selected_title != original_draft_title:
        raise ContinuationError("frozen selected title does not match the job draft title")
    title_source = str(
        source_evidence.get("selected_title_source")
        or source_evidence.get("draft_title_source")
        or "legacy_frozen_title"
    )
    draft_title = original_draft_title
    effective_title_sha256 = title_key(
        str(binding["article_id"]), str(binding["source_article_sha256"]), draft_title
    )
    stored_title_sha = str(source_evidence.get("selected_title_sha256") or "")
    if stored_title_sha and stored_title_sha.casefold() != effective_title_sha256.casefold():
        raise ContinuationError("frozen title SHA mismatch")
    original_prompt = (run_dir / "flow_prompt.txt").read_text(encoding="utf-8").strip()
    if prompt_sha256(original_prompt) != str(binding.get("flow_prompt_sha256") or ""):
        raise ContinuationError("frozen prompt SHA mismatch")
    submitted_path = run_dir / "flow_prompt_submitted.txt"
    prompt = (submitted_path.read_text(encoding="utf-8").strip()
              if submitted_path.is_file() else original_prompt)
    if not prompt:
        raise ContinuationError("submitted prompt is empty")
    for key in ("run_id", "article_id", "source_article_sha256", "source_run_id"):
        if not binding.get(key):
            raise ContinuationError(f"missing identity field: {key}")
    event_path = run_dir / "flow_generation_event.json"
    for record in _read_ledger(root):
        if str(record.get("job_id")) != job_id:
            continue
        if str(record.get("draft_state")) == DRAFT_SAVED:
            raise ContinuationError("this job already has a verified draft; refusing to upload again")
        if record.get("flow_submitted") is True:
            # A submitted Flow job is resumable ONLY when its generation event is
            # present and bound to this exact prompt. Never re-submit Generate.
            if not event_path.is_file():
                raise ContinuationError("flow submitted but generation event is missing")
            event = json.loads(event_path.read_text(encoding="utf-8"))
            if prompt_sha256(prompt) != str(event.get("flow_prompt_sha256") or ""):
                raise ContinuationError("flow generation event prompt SHA mismatch")

    config = load_flow_config(root)
    overrides = deps or {}
    verify_identity = overrides.get("verify_identity", verify_uploader_identity)
    ensure_session = overrides.get("ensure_session", ensure_flow_session)
    browser = overrides.get("browser", lambda ws, cfg: FlowBrowserController(ws, cfg))
    submit = overrides.get("submit", submit_flow_generation)
    flow_capture_cls = overrides.get("flow_capture", FlowGenerationCapture)
    locate = overrides.get("locate_result", locate_generation_result)
    prepare_dir = overrides.get("prepare_dir", prepare_job_download_dir)
    capture_cls = overrides.get("capture", DownloadCapture)
    download = overrides.get("download_result", download_generation_result)
    upload = overrides.get("upload", upload_micro_visual_run)

    identity = verify_identity(root, config_override=config.get("_uploader_config_override"))
    if not identity.get("verified"):
        raise ContinuationError("Channels identity preflight failed; no Flow submission")
    cu._write_json_atomic(run_dir / "uploader_identity.json", identity)

    guard_state = submission_state(
        run_dir, job_id=job_id, run_id=str(binding["run_id"]), prompt=prompt
    )
    if guard_state == "pending":
        raise ContinuationError(
            "FLOW_SUBMISSION_PENDING: Generate may have been accepted; verify manually, "
            "never submit again"
        )

    evidence = {
        "article_id": binding["article_id"],
        "source_article_sha256": binding["source_article_sha256"],
        "draft_title": draft_title,
        "draft_title_sha256": effective_title_sha256,
        "draft_title_source": title_source,
        "selected_title": draft_title,
        "selected_title_sha256": effective_title_sha256,
        "title_candidate_id": source_evidence.get("title_candidate_id"),
        "claim_ids": source_evidence.get("claim_ids") or [],
        "source_excerpt": source_evidence.get("source_excerpt") or "",
        "source_excerpt_references": source_evidence.get("source_excerpt_references") or [],
    }

    flow_event_file = run_dir / "flow_generation_event.json"
    final_path = run_dir / "final.mp4"
    resumed = flow_event_file.is_file()
    flow_identity: dict[str, Any] | None = None
    submission: dict[str, Any] | None = None
    result_candidates: list[dict[str, Any]] = []
    downloaded_candidates: list[dict[str, Any]] = []
    saved_candidates: list[dict[str, Any]] = []
    result_located = False
    download_stage = "FLOW_RESULT"

    try:
        if resumed:
            # A prior Generate event is authoritative. Never submit Generate again.
            event = json.loads(flow_event_file.read_text(encoding="utf-8"))
            if prompt_sha256(prompt) != str(event.get("flow_prompt_sha256") or ""):
                raise ContinuationError("existing Flow event prompt SHA mismatch")
            flow_identity = event
            submission = {
                "flow_job_id": event.get("flow_generation_id"),
                "flow_credit_usage": event.get("flow_credit_usage"),
                "resumed_existing_submission": True,
            }

        if resumed and final_path.is_file():
            # Preserve the established single-file recovery path when a download
            # already exists; no result-card or browser action is needed.
            download_stage = "VIDEO_VALIDATION"
            downloaded_candidates.append({
                "candidate_index": 1,
                "candidate_total": 1,
                "candidate_job_id": job_id,
                "run_dir": run_dir,
                "tile_index": None,
                "prompt_match_score": None,
                "menu_id": None,
                "downloaded": {
                    "path": str(final_path),
                    "sha256": cu._sha256(final_path),
                    "resolution_kind": flow_identity.get("downloaded_resolution_kind"),
                    "selected_resolution_label": flow_identity.get("downloaded_resolution_label"),
                },
                "validation": validate_video(final_path, config),
                "video_path": final_path,
            })
            result_candidates = [{
                "tile_index": None, "prompt_match_score": None,
                "candidate_rank": 1, "candidate_total": 1,
            }]
            result_located = True
        else:
            session, websocket = ensure_session(root, config)
            with browser(websocket, config) as controller:
                if not resumed:
                    flow_capture = flow_capture_cls(
                        controller.page, run_dir, config, prompt,
                        job_id=job_id, run_id=str(binding["run_id"]),
                    )
                    flow_capture.install()
                    guard_before_submit(
                        run_dir, job_id=job_id, run_id=str(binding["run_id"]), prompt=prompt
                    )
                    submission = submit(controller.page, config, prompt)
                    submitted_at = datetime.now().isoformat(timespec="seconds")
                    flow_identity = flow_capture.capture("SUBMITTED", submitted_at=submitted_at)
                    cu._write_json_atomic(run_dir / "flow_generation_report.json", {
                        "job_id": job_id,
                        "frozen_run_id": binding["run_id"],
                        "submitted_at": submitted_at,
                        "submission": submission,
                        "original_prompt_sha256": prompt_sha256(original_prompt),
                        "submitted_prompt_sha256": prompt_sha256(prompt),
                        "flow_generation_event": flow_identity,
                    })

                located = locate(
                    controller.page, config,
                    timeout_seconds=float(config.get("result_locate_timeout_seconds", 300)),
                    expected_prompt=prompt,
                )
                result_candidates = _collect_result_candidates(located)
                result_located = True
                candidate_total = len(result_candidates)

                # Every equally top-scoring candidate is downloaded into its own
                # isolated output directory. Lower-scoring lookalikes are excluded.
                for candidate_index, candidate in enumerate(result_candidates, start=1):
                    download_stage = "DOWNLOAD"
                    if candidate_total > 1:
                        open_candidate_menu = overrides.get(
                            "open_candidate_menu", open_result_candidate_menu
                        )
                        candidate_located = open_candidate_menu(
                            controller.page, config, candidate, expected_prompt=prompt
                        )
                        if candidate_located.get("state") != RESULT_LOCATED:
                            raise ContinuationError(
                                str(candidate_located.get("reason") or
                                    f"candidate {candidate_index} could not be safely reopened")
                            )
                        candidate_job_id = f"{job_id}_candidate_{candidate_index:02d}"
                        candidate_run_dir = root / "outputs" / candidate_job_id
                        if candidate_run_dir.exists():
                            raise ContinuationError(
                                f"candidate output already exists; refusing to overwrite: {candidate_job_id}"
                            )
                        candidate_run_dir.mkdir(parents=True, exist_ok=False)
                    else:
                        candidate_located = candidate
                        candidate_job_id = job_id
                        candidate_run_dir = run_dir

                    download_dir = prepare_dir(root, config, candidate_job_id)
                    download_dir = Path(download_dir).resolve()
                    if not download_dir.is_relative_to(root):
                        raise ContinuationError("candidate download directory escapes the project")
                    capture = capture_cls(controller.page, download_dir)
                    capture.install()
                    downloaded = download(
                        controller.page, capture, candidate_located, config
                    )
                    source_mp4 = Path(str(downloaded["path"])).resolve()
                    candidate_final_mp4 = (candidate_run_dir / "final.mp4").resolve()
                    if source_mp4 != candidate_final_mp4:
                        if candidate_final_mp4.exists():
                            raise ContinuationError(
                                f"candidate final.mp4 already exists; refusing overwrite: {candidate_job_id}"
                            )
                        candidate_final_mp4.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(source_mp4, candidate_final_mp4)

                    download_stage = "VIDEO_VALIDATION"
                    validation = validate_video(candidate_final_mp4, config)
                    if validation.get("status") != "PASS":
                        raise ContinuationError(
                            f"candidate {candidate_index} media validation did not pass"
                        )
                    downloaded_candidates.append({
                        "candidate_index": candidate_index,
                        "candidate_total": candidate_total,
                        "candidate_job_id": candidate_job_id,
                        "run_dir": candidate_run_dir,
                        "tile_index": candidate.get("tile_index"),
                        "prompt_match_score": candidate.get("prompt_match_score"),
                        "menu_id": candidate_located.get("menu_id"),
                        "downloaded": downloaded,
                        "validation": validation,
                        "video_path": candidate_final_mp4,
                    })
    except Exception as exc:  # noqa: BLE001 - never resubmit an existing Generate
        if flow_identity is not None and not resumed:
            try:
                flow_identity = flow_capture.finalize("FAILED", error=str(exc)[:1200])
            except Exception:
                pass
        failure_state = (
            "FAILED_VIDEO_VALIDATION" if download_stage == "VIDEO_VALIDATION"
            else "DOWNLOAD_FAILED" if result_located
            else "FLOW_SUBMISSION_UNKNOWN" if resumed or submission is not None
            else "FAILED"
        )
        flow_identity = dict(flow_identity or {})
        flow_identity.update({
            "flow_result_state": (
                "RESULTS_LOCATED" if len(result_candidates) > 1
                else "RESULT_LOCATED" if result_located
                else "RESULT_NOT_LOCATED"
            ),
            "flow_download_state": (
                "DOWNLOAD_SUCCESS" if len(downloaded_candidates) == len(result_candidates)
                and downloaded_candidates else
                "DOWNLOAD_FAILED" if result_located else "NOT_ATTEMPTED"
            ),
            "flow_failure_stage": download_stage,
            "workflow_error": str(exc)[:1200],
            "flow_platform_error": None,
            "flow_result_candidate_count": len(result_candidates),
            "flow_downloaded_candidate_count": len(downloaded_candidates),
        })
        cu._write_json_atomic(run_dir / "flow_generation_event.json", flow_identity)
        _append_ledger(root, {
            "job_id": job_id, "draft_state": failure_state,
            "flow_submitted": bool(submission is not None),
            "flow_result_state": flow_identity["flow_result_state"],
            "download_state": flow_identity["flow_download_state"],
            "failure_stage": download_stage,
            "candidate_count": len(result_candidates),
            "downloaded_candidate_count": len(downloaded_candidates),
            "flow_generation_event": flow_identity,
            "error": str(exc),
            "created_at": datetime.now().isoformat(timespec="seconds"),
        })
        return _result(
            failure_state, job_id=job_id,
            flow_result_state=flow_identity["flow_result_state"],
            download_state=flow_identity["flow_download_state"],
            failure_stage=download_stage,
            candidate_count=len(result_candidates),
            downloaded_candidate_count=len(downloaded_candidates),
            reason=str(exc),
        )

    # All selected videos are downloaded and validated before the first upload.
    candidate_total = len(downloaded_candidates)
    if candidate_total == 0:
        raise ContinuationError("no validated Flow result candidates to upload")

    original_nav = cu._click_draft_list_nav_entry

    def nav_with_content_menu(page: Any, selectors: Any) -> None:
        link = page.locator("a:has-text('内容管理')")
        if link.count():
            try:
                link.first.click(timeout=10_000)
                page.wait_for_timeout(1_200)
            except Exception:  # noqa: BLE001 - fall back to original navigation
                pass
        return original_nav(page, selectors)

    try:
        cu._click_draft_list_nav_entry = nav_with_content_menu
        for item in downloaded_candidates:
            candidate_index = int(item["candidate_index"])
            candidate_job_id = str(item["candidate_job_id"])
            candidate_run_dir = Path(item["run_dir"])
            candidate_title = (
                draft_title if candidate_total == 1
                else _candidate_title(draft_title, candidate_index, config)
            )
            candidate_evidence = dict(evidence)
            candidate_title_sha = title_key(
                str(binding["article_id"]),
                str(binding["source_article_sha256"]),
                candidate_title,
            )
            candidate_evidence.update({
                "draft_title": candidate_title,
                "draft_title_sha256": candidate_title_sha,
                "selected_title": candidate_title,
                "selected_title_sha256": candidate_title_sha,
                "draft_title_source": (
                    title_source if candidate_total == 1
                    else "flow_result_candidate_disambiguation"
                ),
            })
            upload_result = upload(
                root, candidate_run_dir, candidate_evidence,
                source_run_id=candidate_job_id,
                reuse_existing_page=True,
            )
            cu._write_json_atomic(candidate_run_dir / "channels_upload_report.json", upload_result)
            draft = upload_result.get("verified_draft")
            cu._write_json_atomic(candidate_run_dir / "verified_draft.json", draft or {})
            draft_ok = (
                upload_result.get("state") == DRAFT_SAVED
                and isinstance(draft, dict)
                and str(draft.get("title") or "") == candidate_title
                and bool(str(draft.get("row_text") or "").strip())
                and candidate_title in str(draft.get("row_text") or "")
            )
            if not draft_ok:
                raise ContinuationError(
                    f"candidate {candidate_index} draft was not verified after its single Save attempt"
                )

            candidate_record = {
                "candidate_index": candidate_index,
                "candidate_total": candidate_total,
                "candidate_job_id": candidate_job_id,
                "tile_index": item.get("tile_index"),
                "prompt_match_score": item.get("prompt_match_score"),
                "menu_id": item.get("menu_id"),
                "draft_title": candidate_title,
                "downloaded_mp4_path": str(item["video_path"]),
                "downloaded_mp4_sha256": item["validation"]["sha256"],
                "downloaded_resolution_label": item["downloaded"].get("selected_resolution_label"),
                "video_validation": item["validation"],
                "upload_state": upload_result.get("state"),
                "upload_job_id": upload_result.get("job_id"),
                "verified_draft": draft,
                "state": DRAFT_SAVED,
            }
            saved_candidates.append(candidate_record)
            _append_ledger(root, {
                "job_id": job_id,
                "draft_state": DRAFT_SAVED,
                "flow_submitted": True,
                "candidate_job_id": candidate_job_id,
                "candidate_index": candidate_index,
                "candidate_total": candidate_total,
                "draft_title": candidate_title,
                "downloaded_mp4_sha256": item["validation"]["sha256"],
                "verified_draft": draft,
                "created_at": datetime.now().isoformat(timespec="seconds"),
            })
    except Exception as exc:  # noqa: BLE001 - stop after one failed/unknown upload or Save
        failure_state = "FAILED_DRAFT_SAVE"
        flow_identity = dict(flow_identity or {})
        flow_identity.update({
            "flow_generation_status": (
                "PARTIAL_DRAFTS_SAVED" if saved_candidates else failure_state
            ),
            "flow_result_state": "RESULTS_LOCATED" if candidate_total > 1 else "RESULT_LOCATED",
            "flow_download_state": "DOWNLOAD_SUCCESS",
            "flow_failure_stage": "UPLOAD_OR_SAVE",
            "workflow_error": str(exc)[:1200],
            "candidate_drafts_saved_count": len(saved_candidates),
            "candidate_drafts": saved_candidates,
        })
        cu._write_json_atomic(run_dir / "flow_generation_event.json", flow_identity)
        cu._write_json_atomic(run_dir / "candidate_results.json", {
            "state": "PARTIAL_DRAFTS_SAVED" if saved_candidates else failure_state,
            "candidate_count": candidate_total,
            "drafts": saved_candidates,
            "error": str(exc),
        })
        cu._write_json_atomic(run_dir / "run_result.json", {
            "state": failure_state,
            "draft_state": failure_state,
            "job_id": job_id,
            "candidate_count": candidate_total,
            "candidate_drafts_saved_count": len(saved_candidates),
            "candidate_drafts": saved_candidates,
            "reason": str(exc),
            "automatic_publication": False,
        })
        return _result(
            failure_state, job_id=job_id,
            candidate_count=candidate_total,
            candidate_drafts_saved_count=len(saved_candidates),
            candidate_drafts=saved_candidates,
            reason=str(exc),
        )
    finally:
        cu._click_draft_list_nav_entry = original_nav

    overall_state = DRAFT_SAVED if candidate_total == 1 else "DRAFTS_SAVED"
    if not resumed:
        flow_identity = flow_capture.finalize(overall_state)
    flow_identity = dict(flow_identity or {})
    flow_identity.update({
        "flow_generation_status": overall_state,
        "flow_result_state": "RESULTS_LOCATED" if candidate_total > 1 else "RESULT_LOCATED",
        "flow_download_state": "DOWNLOAD_SUCCESS",
        "flow_failure_stage": None,
        "workflow_error": None,
        "flow_platform_error": None,
        "flow_result_candidate_count": candidate_total,
        "flow_downloaded_candidate_count": candidate_total,
        "downloaded_resolution_kind": (
            downloaded_candidates[0]["downloaded"].get("resolution_kind")
            if candidate_total == 1 else None
        ),
        "downloaded_resolution_label": (
            downloaded_candidates[0]["downloaded"].get("selected_resolution_label")
            if candidate_total == 1 else None
        ),
        "candidate_drafts_saved_count": len(saved_candidates),
        "candidate_drafts": saved_candidates,
    })
    cu._write_json_atomic(run_dir / "flow_generation_event.json", flow_identity)
    cu._write_json_atomic(run_dir / "candidate_results.json", {
        "state": overall_state,
        "candidate_count": candidate_total,
        "drafts": saved_candidates,
    })

    if candidate_total == 1:
        only = downloaded_candidates[0]
        (run_dir / "final_video_sha256.txt").write_text(
            str(only["validation"]["sha256"]) + "\n", encoding="utf-8"
        )
        cu._write_json_atomic(run_dir / "video_validation_report.json", only["validation"])
        cu._write_json_atomic(run_dir / "channels_upload_report.json", {
            "state": DRAFT_SAVED,
            "title": saved_candidates[0]["draft_title"],
            "verified_draft": saved_candidates[0]["verified_draft"],
            "job_id": saved_candidates[0]["upload_job_id"],
        })
        cu._write_json_atomic(run_dir / "verified_draft.json", saved_candidates[0]["verified_draft"])

    record = {
        "job_id": job_id,
        "frozen_run_id": binding["run_id"],
        "article_id": binding["article_id"],
        "source_article_sha256": binding["source_article_sha256"],
        "source_run_id": binding["source_run_id"],
        "flow_model": config.get("model"),
        "flow_duration": config.get("duration_seconds"),
        "flow_job_id": submission.get("flow_job_id"),
        "flow_credit_usage": submission.get("flow_credit_usage"),
        "flow_generation_event": flow_identity,
        "flow_prompt_sha256": prompt_sha256(prompt),
        "original_prompt_sha256": prompt_sha256(original_prompt),
        "downloaded_mp4_path": (
            saved_candidates[0]["downloaded_mp4_path"] if candidate_total == 1 else None
        ),
        "downloaded_mp4_sha256": (
            saved_candidates[0]["downloaded_mp4_sha256"] if candidate_total == 1 else None
        ),
        "downloaded_resolution_kind": (
            downloaded_candidates[0]["downloaded"].get("resolution_kind")
            if candidate_total == 1 else None
        ),
        "downloaded_resolution_label": (
            downloaded_candidates[0]["downloaded"].get("selected_resolution_label")
            if candidate_total == 1 else None
        ),
        "video_validation": (
            downloaded_candidates[0]["validation"] if candidate_total == 1 else None
        ),
        "draft_title": draft_title,
        "state": overall_state,
        "draft_state": DRAFT_SAVED,
        "verified_draft": (
            saved_candidates[0]["verified_draft"] if candidate_total == 1 else None
        ),
        "candidate_count": candidate_total,
        "candidate_drafts_saved_count": len(saved_candidates),
        "candidate_drafts": saved_candidates,
        "flow_submitted": True,
        **classify_states(
            submitted=True, generation_evidence=True, downloaded=True, draft_saved=True,
        ),
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    cu._write_json_atomic(run_dir / "run_result.json", record)
    return {"automatic_publication": False, **record}

def finalize_existing_draft(project_root: Path, job_id: str) -> dict[str, Any]:
    """Finalize an already-saved draft without any upload/save action."""
    root = project_root.resolve()
    run_dir = root / "outputs" / job_id
    if not run_dir.is_dir():
        raise ContinuationError("job directory missing")
    binding = json.loads((run_dir / "visual_theme_binding.json").read_text(encoding="utf-8"))
    channels = json.loads((run_dir / "channels_draft.json").read_text(encoding="utf-8"))
    event_path = run_dir / "flow_generation_event.json"
    event = json.loads(event_path.read_text(encoding="utf-8"))
    validation = json.loads((run_dir / "video_validation_report.json").read_text(encoding="utf-8"))
    config, _selectors = cu._load_config(root)
    jobs_dir = Path(str(config.get("jobs_dir") or "runtime/upload_jobs"))
    if not jobs_dir.is_absolute():
        jobs_dir = root / jobs_dir
    saved = []
    for path in jobs_dir.glob("*.json"):
        try:
            job = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if (str(job.get("state")) == DRAFT_SAVED
                and str(job.get("logical_job_id") or "") == job_id
                and isinstance(job.get("verified_draft"), dict)
                and str(job.get("title")) == str(channels.get("title") or "")):
            saved.append(job)
    if not saved:
        raise ContinuationError("no DRAFT_SAVED upload job for this job_id")
    job = max(saved, key=lambda item: str(item.get("upload_attempt") or ""))
    draft = job["verified_draft"]
    cu._write_json_atomic(run_dir / "channels_upload_report.json", job)
    cu._write_json_atomic(run_dir / "verified_draft.json", draft)
    event["flow_generation_status"] = DRAFT_SAVED
    cu._write_json_atomic(event_path, event)
    record = {
        "state": DRAFT_SAVED, "draft_state": DRAFT_SAVED,
        "automatic_publication": False, "job_id": job_id,
        "frozen_run_id": binding.get("run_id"),
        "article_id": binding.get("article_id"),
        "source_article_sha256": binding.get("source_article_sha256"),
        "source_run_id": binding.get("source_run_id"),
        "flow_model": event.get("flow_model"),
        "flow_duration": event.get("flow_duration"),
        "flow_generation_event": event,
        "flow_prompt_sha256": event.get("flow_prompt_sha256"),
        "downloaded_mp4_sha256": validation.get("sha256"),
        "video_validation": validation,
        "draft_title": job.get("title"),
        "verified_draft": draft,
        "flow_submitted": True,
        **classify_states(
            submitted=True, generation_evidence=True, downloaded=True, draft_saved=True,
        ),
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    for existing in _read_ledger(root):
        if (str(existing.get("job_id")) == job_id
                and str(existing.get("draft_state")) == DRAFT_SAVED):
            return record
    _append_ledger(root, {
        "job_id": job_id, "draft_state": DRAFT_SAVED,
        "flow_submitted": True, "verified_draft": draft,
        "draft_title": job.get("title"),
        "created_at": datetime.now().isoformat(timespec="seconds"),
    })
    cu._write_json_atomic(run_dir / "run_result.json", record)
    return record


def _result(state: str, **kwargs: Any) -> dict[str, Any]:
    return {"state": state, "automatic_publication": False, **kwargs}
