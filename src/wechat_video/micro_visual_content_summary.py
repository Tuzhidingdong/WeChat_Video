"""BAT 3 only: content-only Article Summary generator.

This module deliberately produces NO Edge-TTS audio, NO WordBoundary metadata,
NO subtitles, NO Manim reading video and NO final reading-draft MP4. It keeps the
Planner's scientific text, claims, source excerpts and source identity so the
micro-visual sentence selector and the visual-theme extractor can work.

The BAT 2 reading-video generator (``article_summary.run_article_summary``) is
never imported or called from here.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from . import article_source, channels_uploader as cu

SUMMARY_TYPE = "micro_visual_content_only"
# Kept for the existing candidate scanner; the explicit type marker above is
# what distinguishes this artifact from a BAT 2 reading-video summary.
CONTENT_TYPE = "article_summary"
MANIFEST_NAME = "article_summary_manifest.json"
QA_NAME = "content_qa_report.json"


class MicroVisualContentSummaryError(RuntimeError):
    """Fail closed on any content-identity or content-evidence problem."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise MicroVisualContentSummaryError(message)


def sha256_file(path: Path) -> str:
    return cu._sha256(path)


def _sha256_text(text: str) -> str:
    import hashlib

    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _validate_micro_visual_content_contract(
    package: dict[str, Any],
    summary: dict[str, Any],
) -> None:
    """Validate only the source-backed content consumed by BAT 3.

    BAT 3 selects from claims and speech_units, then derives a fresh visual
    theme from article.md. Legacy Article Summary beat payloads (quote/image/
    stat presentation fields) are not inputs to this content-only workflow and
    must not gate it. The full Article Summary validator remains unchanged for
    BAT 2 callers.
    """
    article = package.get("article")
    if not isinstance(article, dict):
        raise article_source.ArticleSourceError("Article package metadata is missing.")
    article_id = str(article.get("article_id") or "")
    source_sha = str(package.get("markdown_sha256") or "")
    if summary.get("schema_version") != 1:
        raise article_source.ArticleSourceError("summary.json schema_version must be 1.")
    if str(summary.get("article_id") or "") != article_id:
        raise article_source.ArticleSourceError("summary.json article_id does not match article.json.")
    if str(summary.get("source_article_sha256") or "").casefold() != source_sha.casefold():
        raise article_source.ArticleSourceError("summary.json source_article_sha256 does not match article.md.")
    if not str(summary.get("summary_title") or "").strip():
        raise article_source.ArticleSourceError("summary_title is required.")
    channels_title = str(summary.get("channels_title") or "").strip()
    if not 6 <= len(channels_title) <= 16:
        raise article_source.ArticleSourceError("channels_title must contain 6-16 characters.")
    if not str(summary.get("core_thesis") or "").strip():
        raise article_source.ArticleSourceError("core_thesis is required.")

    claims = summary.get("claims")
    if not isinstance(claims, list) or not 1 <= len(claims) <= 12:
        raise article_source.ArticleSourceError("Content-only summary must contain 1-12 evidence-linked claims.")
    source_text = article_source._normalize_source_text(str(package.get("markdown") or ""))
    claim_map: dict[str, dict[str, str]] = {}
    for index, claim in enumerate(claims):
        if not isinstance(claim, dict):
            raise article_source.ArticleSourceError(f"Claim {index} must be an object.")
        claim_id = str(claim.get("claim_id") or "").strip()
        statement = str(claim.get("statement") or "").strip()
        excerpt = str(claim.get("source_excerpt") or "").strip()
        if (
            not re.fullmatch(r"[A-Za-z0-9_-]{1,24}", claim_id)
            or claim_id in claim_map
            or not statement
            or len(excerpt) < 8
        ):
            raise article_source.ArticleSourceError(
                f"Claim {index} needs a safe unique claim_id, statement, and source_excerpt."
            )
        if article_source._normalize_source_text(excerpt) not in source_text:
            raise article_source.ArticleSourceError(
                f"Claim {claim_id} source_excerpt is not an exact excerpt from article.md."
            )
        claim_map[claim_id] = {"statement": statement, "source_excerpt": excerpt}

    thesis_claim_ids = summary.get("thesis_claim_ids")
    if (
        not isinstance(thesis_claim_ids, list)
        or not thesis_claim_ids
        or not set(str(value) for value in thesis_claim_ids).issubset(claim_map)
    ):
        raise article_source.ArticleSourceError(
            "core_thesis must reference one or more valid thesis_claim_ids."
        )

    units = summary.get("speech_units")
    if not isinstance(units, list) or not 5 <= len(units) <= 8:
        raise article_source.ArticleSourceError(
            "A content-only summary must contain 5-8 speech_units."
        )
    unit_map: dict[str, dict[str, Any]] = {}
    spoken_parts: list[str] = []
    for index, unit in enumerate(units):
        if not isinstance(unit, dict):
            raise article_source.ArticleSourceError(f"speech_units[{index}] must be an object.")
        unit_id = str(unit.get("unit_id") or "").strip()
        spoken = str(unit.get("spoken_text") or "").strip()
        display = str(unit.get("display_text") or spoken).strip()
        refs = [str(value) for value in (unit.get("claim_ids") or [])]
        if (
            not re.fullmatch(r"[A-Za-z0-9_-]{1,24}", unit_id)
            or unit_id in unit_map
            or not spoken
            or not display
        ):
            raise article_source.ArticleSourceError(
                f"speech_units[{index}] requires a safe unique unit_id and spoken/display text."
            )
        if not refs or not set(refs).issubset(claim_map):
            raise article_source.ArticleSourceError(
                f"{unit_id} references missing or empty claim_ids."
            )
        try:
            requested_pause = int(unit.get("pause_after_ms", 500))
        except (TypeError, ValueError) as exc:
            raise article_source.ArticleSourceError(
                f"{unit_id} pause_after_ms must be an integer."
            ) from exc
        if isinstance(unit.get("pause_after_ms", 500), bool) or not 0 <= requested_pause <= 1000:
            raise article_source.ArticleSourceError(
                f"{unit_id} pause_after_ms must be between 0 and 1000 ms."
            )
        visual_ids = unit.get("visual_trigger_ids")
        if not isinstance(visual_ids, list) or not visual_ids or any(not str(value).strip() for value in visual_ids):
            raise article_source.ArticleSourceError(
                f"{unit_id} must include visual_trigger_ids."
            )
        unit_map[unit_id] = {
            "claim_ids": refs,
            "visual_trigger_ids": [str(value) for value in visual_ids],
        }
        spoken_parts.append(spoken)

    spoken_text = "".join(spoken_parts)
    spoken_cjk = len(re.findall(r"[\u3400-\u4dbf\u4e00-\u9fff]", spoken_text))
    if not 150 <= spoken_cjk <= 360:
        raise article_source.ArticleSourceError(
            f"Spoken script has {spoken_cjk} Chinese characters; expected 150-360 for a one-minute cut."
        )
    referenced_claims = {
        claim_id
        for unit in unit_map.values()
        for claim_id in unit["claim_ids"]
    }
    if set(claim_map) - referenced_claims:
        raise article_source.ArticleSourceError(
            "Every evidence claim must be referenced by at least one speech unit."
        )

    # Retain only beat-to-unit and claim-link integrity. BAT 3 does not consume
    # BAT 2's quote/image/stat rendering payloads, so those legacy checks stay
    # in validate_article_summary() and do not run on this content-only path.
    beats = summary.get("beats")
    if not isinstance(beats, list) or len(beats) != len(units):
        raise article_source.ArticleSourceError(
            "There must be exactly one visual beat for each speech unit."
        )
    beat_ids: set[str] = set()
    mapped_units: set[str] = set()
    for index, beat in enumerate(beats):
        if not isinstance(beat, dict):
            raise article_source.ArticleSourceError(f"beats[{index}] must be an object.")
        beat_id = str(beat.get("beat_id") or "").strip()
        unit_id = str(beat.get("unit_id") or "").strip()
        kind = str(beat.get("kind") or "").strip()
        if (
            not re.fullmatch(r"[A-Za-z0-9_-]{1,24}", beat_id)
            or beat_id in beat_ids
            or unit_id not in unit_map
            or unit_id in mapped_units
            or kind not in article_source.ALLOWED_BEAT_KINDS
            or not str(beat.get("headline") or "").strip()
        ):
            raise article_source.ArticleSourceError(
                f"beats[{index}] requires a unique beat_id, valid unit mapping, kind, and headline."
            )
        if beat_id not in unit_map[unit_id]["visual_trigger_ids"]:
            raise article_source.ArticleSourceError(
                f"{unit_id} must reference its matching beat_id in visual_trigger_ids."
            )
        refs = [str(value) for value in (beat.get("claim_ids") or unit_map[unit_id]["claim_ids"])]
        if not refs or not set(refs).issubset(set(unit_map[unit_id]["claim_ids"])):
            raise article_source.ArticleSourceError(
                f"{beat_id} has invalid claim_ids for its speech unit."
            )
        beat_ids.add(beat_id)
        mapped_units.add(unit_id)
    if mapped_units != set(unit_map):
        raise article_source.ArticleSourceError(
            "Every speech unit must map to exactly one visual beat."
        )


def validate_content_summary(
    package: dict[str, Any],
    summary: dict[str, Any],
    *,
    run_id: str | None = None,
    source_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Content-level QA. No audio/video fields are inspected or fabricated."""
    checks: list[dict[str, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"check": name, "status": "PASS" if ok else "FAIL", "detail": detail})

    article = package["article"]
    article_id = str(article.get("article_id") or "")
    source_sha = str(package.get("markdown_sha256") or "")
    check("article_id_matches_source", article_id == str(summary.get("article_id") or ""))
    check("source_article_sha256_matches", source_sha.casefold()
          == str(summary.get("source_article_sha256") or "").casefold())

    # BAT 3 validates the source-backed content it consumes, not BAT 2's
    # legacy quote/image/stat beat-rendering contract.
    try:
        _validate_micro_visual_content_contract(package, summary)
        check("micro_visual_content_contract", True)
    except Exception as exc:  # noqa: BLE001 - report as a failed content check
        check("micro_visual_content_contract", False, f"{type(exc).__name__}: {exc}")

    claims = summary.get("claims")
    claim_ids = {
        str(item.get("claim_id") or "") for item in claims
    } if isinstance(claims, list) else set()
    units = summary.get("speech_units")
    unit_ids: set[str] = set()
    units_ok = isinstance(units, list) and bool(units)
    if units_ok:
        for index, unit in enumerate(units):
            if not isinstance(unit, dict):
                units_ok = False
                break
            text = str(unit.get("spoken_text") or "").strip()
            uid = str(unit.get("unit_id") or "").strip()
            refs = unit.get("claim_ids")
            if not text or not uid or uid in unit_ids:
                units_ok = False
                break
            if not isinstance(refs, list) or not refs or not set(map(str, refs)).issubset(claim_ids):
                units_ok = False
                break
            unit_ids.add(uid)
    check("speech_units_text_complete", units_ok,
          "" if units_ok else "speech_units missing text, unique ids or claim references")

    normalized_article = article_source._normalize_source_text(
        str(package.get("markdown") or "")
    )
    excerpt_ok = bool(claims) and all(
        isinstance(item, dict)
        and len(str(item.get("source_excerpt") or "").strip()) >= 8
        and article_source._normalize_source_text(
            str(item.get("source_excerpt") or "").strip()
        ) in normalized_article
        for item in claims
    )
    check(
        "claims_have_source_excerpts",
        excerpt_ok,
        "" if excerpt_ok else "one or more claim excerpts are missing or not exact source substrings",
    )

    if source_metadata is not None:
        source_run = str(source_metadata.get("run_id") or "")
        check("source_run_id_binding", bool(source_run),
              "" if source_run else "source run_id is unavailable")
        slot1 = Path(str(source_metadata.get("slot1_path") or ""))
        expected_slot_sha = str(source_metadata.get("slot1_sha256") or "")
        check("source_slot1_sha256_binding",
              slot1.is_file() and bool(expected_slot_sha)
              and sha256_file(slot1).casefold() == expected_slot_sha.casefold(),
              "" if slot1.is_file() else f"source slot1 missing: {slot1}")

    # Explicitly record that no reading-video artifacts are part of this summary.
    check("no_reading_video_artifacts", True,
          "Edge-TTS audio / WordBoundary metadata / captions / Manim video are not generated")

    failed = [item for item in checks if item["status"] != "PASS"]
    status = "PASS" if not failed else "FAIL"
    report = {
        "schema_version": 1,
        "summary_type": SUMMARY_TYPE,
        "status": status,
        "article_id": article_id,
        "source_article_sha256": source_sha,
        "run_id": run_id,
        "source_run_id": str((source_metadata or {}).get("run_id") or "") or None,
        "source_article_sha256_matched": source_sha.casefold()
        == str(summary.get("source_article_sha256") or "").casefold(),
        "claims_excerpt_verified": excerpt_ok,
        "speech_units_text_complete": units_ok,
        "checks": checks,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    return report


def generate_content_only_summary(
    project_root: Path,
    *,
    article_dir: Path,
    summary_path: Path,
    output_root: Path,
    run_id: str | None = None,
    source_metadata: dict[str, Any] | None = None,
    planner_session_id: str | None = None,
    deps: dict[str, Any] | None = None,
) -> Path:
    """Write a content-only summary run directory and return its Path."""
    root = project_root.resolve()
    overrides = dict(deps or {})
    load_package = overrides.get("load_package", article_source.load_article_package)
    article_dir = article_dir.resolve()
    summary_path = summary_path.resolve()
    package = load_package(article_dir)
    try:
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MicroVisualContentSummaryError(f"cannot read planner summary: {exc}") from exc
    _require(isinstance(summary, dict), "planner summary must be a JSON object")

    qa = validate_content_summary(
        package, summary, run_id=run_id, source_metadata=source_metadata
    )
    if qa["status"] != "PASS":
        failed = ", ".join(item["check"] for item in qa["checks"] if item["status"] != "PASS")
        raise MicroVisualContentSummaryError(f"content QA failed: {failed}")

    # Never reuse an existing content-only summary for a fresh run.
    output_base = (output_root if output_root.is_absolute() else root / output_root).resolve()
    article_id = str(package["article"]["article_id"])
    if output_base.is_dir():
        for manifest in output_base.glob(f"*/{MANIFEST_NAME}"):
            try:
                existing = json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if (str(existing.get("article_id") or "") == article_id
                    and str(existing.get("summary_type") or "") == SUMMARY_TYPE):
                raise MicroVisualContentSummaryError(
                    f"content-only summary already exists for article {article_id}: {manifest.parent}"
                )

    stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S_%f")
    safe_id = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in article_id)[:48]
    run_dir = output_base / f"{stamp}_{safe_id}_micro_visual_content_summary"
    run_dir.mkdir(parents=True, exist_ok=False)

    # Keep the planner-adapted summary bytes unchanged: text and evidence are
    # the single source of truth for downstream selection and theme extraction.
    (run_dir / "summary.json").write_bytes(summary_path.read_bytes())
    manifest = {
        "schema_version": 1,
        "content_type": CONTENT_TYPE,
        "summary_type": SUMMARY_TYPE,
        "article_id": article_id,
        "article_title": str(package["article"].get("title") or ""),
        "source_article_sha256": str(package.get("markdown_sha256") or ""),
        "summary_sha256": sha256_file(run_dir / "summary.json"),
        "spoken_cjk_characters": int(summary.get("spoken_cjk_characters") or 0),
        "claim_count": len(summary.get("claims") or []),
        "speech_unit_count": len(summary.get("speech_units") or []),
        "beat_count": len(summary.get("beats") or []),
        "run_id": run_id,
        "source_run_id": str((source_metadata or {}).get("run_id") or "") or None,
        "source_slot1_path": str((source_metadata or {}).get("slot1_path") or "") or None,
        "source_slot1_sha256": str((source_metadata or {}).get("slot1_sha256") or "") or None,
        "planner_session_id": planner_session_id,
        "audio_state": "not_generated",
        "word_boundary_state": "not_generated",
        "reading_video_state": "not_generated",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    cu._write_json_atomic(run_dir / MANIFEST_NAME, manifest)
    cu._write_json_atomic(run_dir / QA_NAME, qa)
    return run_dir


def verify_run_binding(
    summary_run_dir: Path,
    *,
    run_id: str,
    article_id: str,
    source_article_sha256: str,
) -> dict[str, Any]:
    """Verify that a content-only summary belongs to this exact run."""
    run_dir = Path(summary_run_dir).resolve()
    manifest_path = run_dir / MANIFEST_NAME
    _require(manifest_path.is_file(), f"missing {MANIFEST_NAME} in {run_dir}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    _require(str(manifest.get("summary_type") or "") == SUMMARY_TYPE,
             "summary is not a BAT 3 content-only summary")
    _require(str(manifest.get("run_id") or "") == str(run_id), "run_id mismatch")
    _require(str(manifest.get("article_id") or "") == str(article_id), "article_id mismatch")
    _require(str(manifest.get("source_article_sha256") or "").casefold()
             == str(source_article_sha256).casefold(), "source SHA mismatch")
    qa = json.loads((run_dir / QA_NAME).read_text(encoding="utf-8"))
    _require(str(qa.get("status") or "") == "PASS", "content QA did not pass")
    _require(str(qa.get("run_id") or "") == str(run_id), "content QA run_id mismatch")
    _require(not (run_dir / "narration.wav").exists(), "unexpected narration audio")
    _require(not (run_dir / "audio_manifest.json").exists(), "unexpected audio manifest")
    _require(not (run_dir / "final.mp4").exists(), "unexpected reading video")
    return manifest
