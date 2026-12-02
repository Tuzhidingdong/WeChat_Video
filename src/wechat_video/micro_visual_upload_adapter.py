"""Narrow upload entry for an unmodified Google Flow MP4.

This module deliberately skips ONLY local content/video QA gates. It keeps every
file-integrity, identity, dedup, duplicate-title, single-save-click and
post-save draft readback protection from the existing uploader. It never writes
or fakes any QA report.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from . import channels_uploader as cu
from .channels_metadata import validate_channels_metadata
from .micro_visual_browser import load_flow_config
from .micro_visual_upload_browser import (
    UploadBrowserLifecycleError, restart_upload_browser,
)

BLOCKED_DRAFT_UPLOAD_ADAPTER = "BLOCKED_DRAFT_UPLOAD_ADAPTER"
FAILED_DRAFT_SAVE = "FAILED_DRAFT_SAVE"
DRAFT_SAVED = "DRAFT_SAVED"


class MicroVisualUploadError(RuntimeError):
    def __init__(self, state: str, message: str):
        super().__init__(message)
        self.state = state


def _resolve_uploader_session(
    root: Path,
    config: dict[str, Any],
    config_override: dict[str, Any] | None,
) -> tuple[dict[str, Any], str]:
    """Connect only to the explicitly configured, already-running uploader Edge.

    BAT 3 must never create a replacement browser when its reuse-only profile or
    session metadata is missing. The caller therefore has to supply the explicit
    authenticated-session override; all uncertainty fails closed.
    """
    if not (config_override and config_override.get("reuse_existing_only") is True):
        raise MicroVisualUploadError(
            BLOCKED_DRAFT_UPLOAD_ADAPTER,
            "reuse-only uploader session is not configured; refusing to launch a new Edge window",
        )

    effective = {**config, **config_override}
    profile_dir = cu._relative_config_path(
        root, str(effective["edge_profile_dir"])
    ).resolve()
    session_path = cu._relative_config_path(
        root, str(effective["session_file"])
    )
    if not session_path.is_file():
        raise MicroVisualUploadError(
            BLOCKED_DRAFT_UPLOAD_ADAPTER,
            "existing uploader session metadata is missing; refusing to launch a new Edge window",
        )
    try:
        recorded = cu._read_json(session_path)
        expected_headless = bool(recorded.get("headless", effective.get("headless", False)))
        return cu._validate_existing_session(
            root,
            effective,
            session_path,
            profile_dir,
            expected_headless=expected_headless,
        )
    except cu.UploadBlockedError as exc:
        raise MicroVisualUploadError(
            BLOCKED_DRAFT_UPLOAD_ADAPTER,
            "existing uploader Edge session is not reusable; refusing to launch a new Edge window: "
            + str(exc),
        ) from exc


def verify_uploader_identity(
    project_root: Path,
    *,
    config_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Confirm the account on /platform, then verify the create page in the SAME context.

    The create page does not display the account name/ID, so identity evidence
    must come from the authenticated platform home page of this same session.
    """
    root = project_root.resolve()
    config, _selectors = cu._load_config(root)
    expected_name = str(config.get("account_name") or "").strip()
    expected_id = str(config.get("account_id") or "").strip()
    home_url = str(config.get("platform_url") or "https://channels.weixin.qq.com/platform")
    create_url = str(config["create_url"])
    base = {
        "account_name": expected_name,
        "account_id": expected_id,
        "home_url": home_url,
        "create_url": create_url,
        "session_pid": None,
    }
    if not expected_name or not expected_id:
        return {**base, "verified": False, "reason": "account_identity_not_configured",
                "login_required": False}

    try:
        session, websocket = _resolve_uploader_session(
            root, config, config_override
        )
    except MicroVisualUploadError as exc:
        return {
            **base,
            "verified": False,
            "reason": "existing_uploader_session_unavailable",
            "login_required": False,
            "session_error": str(exc),
        }
    base["session_pid"] = session.get("edge_pid")
    playwright, browser, context = cu._connect_playwright(websocket)
    page = None

    def visible_text() -> str:
        chunks = []
        for frame in cu._frame_contexts(page):
            try:
                chunks.append(str(frame.evaluate(
                    "() => document.body ? document.body.innerText : ''"
                ) or ""))
            except Exception:
                continue
        return "\n".join(chunks)

    try:
        page = context.new_page()
        page.goto(home_url, wait_until="domcontentloaded", timeout=60_000)
        wait_seconds = max(2, int(config.get("ui_ready_timeout_seconds", 15)))
        deadline = time.monotonic() + wait_seconds
        home_text = ""
        home_ok = False
        while time.monotonic() < deadline:
            current_url = str(getattr(page, "url", "") or "")
            parsed_url = urlparse(current_url)
            home_text = visible_text()
            if (
                parsed_url.scheme == "https"
                and parsed_url.hostname == "channels.weixin.qq.com"
                and parsed_url.path.rstrip("/") == "/platform"
                and expected_name in home_text
                and expected_id in home_text
            ):
                home_ok = True
                break
            page.wait_for_timeout(500)
        if not home_ok:
            try:
                login_required = bool(cu._login_required_hint(page))
            except Exception:
                login_required = "/login" in str(getattr(page, "url", "") or "")
            return {
                **base, "verified": False, "reason": "home_identity_not_confirmed",
                "login_required": login_required,
                "page_url": str(getattr(page, "url", "") or ""),
                "visible_account_name": expected_name in home_text,
                "visible_account_id": expected_id in home_text,
            }

        page.goto(create_url, wait_until="domcontentloaded", timeout=60_000)
        deadline = time.monotonic() + wait_seconds
        create_ok = False
        while time.monotonic() < deadline:
            current_url = str(getattr(page, "url", "") or "")
            parsed_url = urlparse(current_url)
            create_text = visible_text()
            if (
                parsed_url.scheme == "https"
                and parsed_url.hostname == "channels.weixin.qq.com"
                and parsed_url.path.rstrip("/") == urlparse(create_url).path.rstrip("/")
                and "/login" not in parsed_url.path
                and ("短标题" in create_text or "视频描述" in create_text
                     or "保存草稿" in create_text)
            ):
                create_ok = True
                break
            page.wait_for_timeout(500)
        if not create_ok:
            return {
                **base, "verified": False, "reason": "create_page_not_ready",
                "login_required": False,
                "page_url": str(getattr(page, "url", "") or ""),
                "identity_source": "platform_home",
            }
        return {
            **base, "verified": True, "reason": "identity_confirmed_on_platform_home",
            "login_required": False,
            "page_url": str(getattr(page, "url", "") or ""),
            "identity_source": "platform_home",
            "visible_account_name": True, "visible_account_id": True,
            "create_page_ready": True,
        }
    finally:
        if page is not None:
            try:
                page.close()
            except Exception:
                pass
        playwright.stop()


def _uploaded_create_page_candidates(
    context: Any,
    expected_title: str | None = None,
) -> list[tuple[Any, list[str]]]:
    """Find creator pages that positively show an uploaded video.

    Evidence must come from the page content, never from page order or from a
    globally matched save button. An empty form has no cover preview or video
    management controls and is therefore excluded.
    """
    candidates: list[tuple[Any, list[str]]] = []
    for page in (getattr(context, "pages", None) or []):
        if "/post/create" not in str(getattr(page, "url", "") or ""):
            continue
        for frame in getattr(page, "frames", []):
            if "/post/create" not in str(getattr(frame, "url", "") or ""):
                continue
            try:
                info = frame.evaluate(r"""() => ({
                    text: (document.body?.innerText||''),
                    videos: document.querySelectorAll('video').length,
                    titles: [...document.querySelectorAll('input')]
                      .filter(e => /短标题/.test(e.getAttribute('placeholder')||''))
                      .map(e => (e.value||'').trim())
                })""")
            except Exception:
                continue
            text = str(info.get("text") or "")
            evidence: list[str] = []
            if "封面预览" in text:
                evidence.append("cover_preview")
            if "转发" in text and "评论" in text:
                evidence.append("video_management")
            if int(info.get("videos") or 0) > 0:
                evidence.append("video_element")
            if not evidence:
                continue
            if expected_title and expected_title not in [
                str(v).strip() for v in (info.get("titles") or [])
            ]:
                continue
            candidates.append((page, evidence))
    return candidates


def _find_existing_uploaded_create_page(
    context: Any,
    expected_title: str | None = None,
) -> Any | None:
    """Return the single creator page holding this job's uploaded video."""
    candidates = _uploaded_create_page_candidates(context, expected_title)
    if len(candidates) > 1:
        evidence = [item[1] for item in candidates]
        raise MicroVisualUploadError(
            BLOCKED_DRAFT_UPLOAD_ADAPTER,
            f"ambiguous uploaded create pages: {evidence}; refusing to guess",
        )
    return candidates[0][0] if candidates else None


def _target_page_is_usable(page: Any, selectors: dict[str, Any]) -> tuple[bool, str]:
    """Check that the bound Page is still open and still has the creator form."""
    if page is None:
        return False, "no target page is bound to this job"
    try:
        if bool(page.is_closed()):
            return False, "target page was closed"
    except Exception:
        pass
    form_path = str(
        selectors.get("creator_form_frame_path")
        or "/micro/content/post/create"
    )
    try:
        urls = [str(getattr(frame, "url", "") or "") for frame in page.frames]
    except Exception as exc:
        return False, f"cannot inspect target page frames: {exc}"
    if not any(item.rstrip("/").endswith(form_path.rstrip("/")) for item in urls):
        return False, "creator form frame is missing from the bound page"
    return True, ""


def _require_bound_page(binding: dict[str, Any], selectors: dict[str, Any]) -> Any:
    page = binding.get("page")
    usable, reason = _target_page_is_usable(page, selectors)
    if not usable:
        raise MicroVisualUploadError(
            BLOCKED_DRAFT_UPLOAD_ADAPTER, f"target page binding is invalid: {reason}"
        )
    return page


def _bind_upload_page(
    context: Any,
    *,
    source_run_id: str,
    upload_job_id: str,
    draft_title: str,
    lifecycle_restarted: bool,
    reuse_existing_page: bool,
    config: dict[str, Any],
    selectors: dict[str, Any],
) -> dict[str, Any]:
    """Create an explicit Page binding for one upload Job.

    The returned dict is the only Page reference used by the rest of the flow.
    Re-enumeration of ``context.pages`` is deliberately avoided after binding.
    """
    page = None
    origin = "new_page"
    if reuse_existing_page and not lifecycle_restarted:
        page = _find_existing_uploaded_create_page(context, draft_title)
        if page is not None:
            origin = "reused_uploaded_create_page"
    popups: list[Any] = []
    if page is None:
        page = context.new_page()

        def _capture_popup(candidate: Any) -> None:
            popups.append(candidate)

        registered = False
        try:
            context.on("page", _capture_popup)
            registered = True
        except Exception:
            pass
        try:
            cu._open_create_view(page, config, selectors)
        finally:
            if registered:
                try:
                    context.off("page", _capture_popup)
                except Exception:
                    pass
        origin = "new_create_page"
        usable, reason = _target_page_is_usable(page, selectors)
        if not usable:
            valid_popups = [
                candidate for candidate in popups
                if _target_page_is_usable(candidate, selectors)[0]
            ]
            if len(valid_popups) == 1:
                page = valid_popups[0]
                origin = "captured_creator_popup"
                usable, reason = True, ""
            elif len(valid_popups) > 1:
                raise MicroVisualUploadError(
                    BLOCKED_DRAFT_UPLOAD_ADAPTER,
                    "multiple creator popups were captured; refusing to guess the target page",
                )
    usable, reason = _target_page_is_usable(page, selectors)
    if not usable:
        raise MicroVisualUploadError(
            BLOCKED_DRAFT_UPLOAD_ADAPTER, f"cannot bind target page: {reason}"
        )
    return {
        "source_run_id": source_run_id,
        "upload_job_id": upload_job_id,
        "draft_title": draft_title,
        "page": page,
        "origin": origin,
        "upload_complete": False,
    }


def _wait_for_form_ready(page: Any, selectors: dict[str, Any], *, timeout_seconds: float = 25.0) -> None:
    """Wait for the creator form controls before any field fill (no fixed sleep only)."""
    deadline = time.monotonic() + max(1.0, float(timeout_seconds))
    while time.monotonic() < deadline:
        if cu._visible_element_handle(page, selectors.get("title_input") or []) is not None:
            return
        page.wait_for_timeout(500)
    raise MicroVisualUploadError(
        BLOCKED_DRAFT_UPLOAD_ADAPTER, "creator form title field never became ready; no save action was taken"
    )


def _persist_upload_failure(
    job: dict[str, Any], job_path: Path, error: BaseException, *, force_unknown: bool = False
) -> None:
    """Persist a truthful terminal state without making an unclicked Save ambiguous."""
    state = str(job.get("state") or "")
    if state in {DRAFT_SAVED, "BLOCKED_DUPLICATE_TITLE"}:
        return
    save_attempted = (
        force_unknown
        or bool(job.get("save_click_attempted"))
        or int(job.get("save_click_count") or 0) > 0
        or state in {"SAVE_REQUESTED", "UPLOAD_UNKNOWN"}
    )
    job["last_error_type"] = type(error).__name__
    job["last_error"] = str(error)[:1200]
    job["last_error_at"] = cu._now()
    if save_attempted:
        job["state"] = "UPLOAD_UNKNOWN"
        job["save_outcome_uncertain"] = True
    else:
        job["state"] = "FAILED_BEFORE_SAVE"
        job["pre_save_failure_confirmed"] = True
        job["save_outcome_uncertain"] = False
    cu._save_job(job_path, job)


def _assert_save_button_ready(page: Any, selectors: dict[str, Any], title: str) -> None:
    """Use a fresh page-scoped locator; cosmetic disabled styles are advisory."""
    button = cu._draft_save_button_with_info(page, selectors)
    if button is None:
        raise MicroVisualUploadError(
            BLOCKED_DRAFT_UPLOAD_ADAPTER, f"no visible save button on the target page for {title!r}"
        )
    # This inventory contains a fresh ElementHandle and Playwright's live
    # enabled state, but no serialized DOM-state dictionary. The full real DOM
    # readiness gate runs in channels_uploader immediately before the click.
    reasons: list[str] = []
    handle = button.get("handle")
    try:
        live_enabled = bool(button.get("enabled")) and handle is not None and bool(handle.is_enabled())
    except Exception:  # noqa: BLE001 - a detached/stale handle is not safe to act on
        live_enabled = False
    if not live_enabled:
        reasons.append("not enabled")
    if reasons:
        raise MicroVisualUploadError(
            BLOCKED_DRAFT_UPLOAD_ADAPTER,
            f"target page save button is not interactable ({', '.join(reasons)}); no click attempted",
        )


def _select_video_file_once(page: Any, selectors: dict[str, Any], path: str) -> dict[str, Any]:
    """Use a fresh page-scoped file-input locator; re-locate at most once."""
    locator = cu._video_file_input_locator(page, selectors)
    count = locator.count()
    if count != 1:
        raise MicroVisualUploadError(
            BLOCKED_DRAFT_UPLOAD_ADAPTER, f"expected one video file input, found {count}"
        )
    info = locator.first.evaluate(
        "(el) => ({type:el.type||'', accept:el.getAttribute('accept')||'', "
        "multiple:el.multiple===true, page:location.href})"
    )
    if str(info.get("type") or "").casefold() != "file":
        raise MicroVisualUploadError(
            BLOCKED_DRAFT_UPLOAD_ADAPTER, "video input is not type=file"
        )
    try:
        locator.set_input_files(path, timeout=30_000)
        return {"locator_selector": "video_file_input", "matches": count, **info}
    except Exception as exc:
        if "detached" not in str(exc).casefold():
            raise MicroVisualUploadError(
                BLOCKED_DRAFT_UPLOAD_ADAPTER, f"file selection failed: {exc}"
            ) from exc

    # A detached node may mean an upload already started. Never blindly retry.
    state = page.evaluate(r"""() => ({
        text: (document.body?.innerText||''),
        inputs: [...document.querySelectorAll('input[type=file]')].length
    })""")
    text = str(state.get("text") or "")
    if "封面预览" in text or "视频管理" in text or "上传中" in text:
        raise MicroVisualUploadError(
            BLOCKED_DRAFT_UPLOAD_ADAPTER,
            "file input detached after upload evidence appeared; refusing a second selection",
        )
    if int(state.get("inputs") or 0) != 1:
        raise MicroVisualUploadError(
            BLOCKED_DRAFT_UPLOAD_ADAPTER,
            "file input count changed after detach; refusing a second selection",
        )
    retry = cu._video_file_input_locator(page, selectors)
    if retry.count() != 1:
        raise MicroVisualUploadError(
            BLOCKED_DRAFT_UPLOAD_ADAPTER, "re-located file input is not unique"
        )
    try:
        retry.set_input_files(path, timeout=30_000)
    except Exception as exc:
        raise MicroVisualUploadError(
            BLOCKED_DRAFT_UPLOAD_ADAPTER, f"controlled file re-selection failed: {exc}"
        ) from exc
    return {"locator_selector": "video_file_input", "matches": 1, "re_located": True, **info}


def _find_existing_draft_page(context: Any) -> Any | None:
    for page in (getattr(context, "pages", None) or []):
        if "draftListManager" in str(getattr(page, "url", "") or ""):
            return page
    return None


def build_micro_visual_metadata(
    evidence: dict[str, Any],
    job_id: str,
    config: dict[str, Any],
) -> dict[str, Any]:
    # Use the already-reviewed independent title candidate; never rewrite it.
    draft = evidence.get("draft_title") or evidence.get("selected_title")
    title = str(draft or "").strip()
    if not title:
        raise MicroVisualUploadError(
            BLOCKED_DRAFT_UPLOAD_ADAPTER, "draft_title is missing or empty"
        )
    if not 6 <= len(title) <= 16:
        raise MicroVisualUploadError(
            BLOCKED_DRAFT_UPLOAD_ADAPTER,
            "draft_title must be a 6-16 character source-backed title",
        )
    # Keep the selected title verbatim; do not rewrite or decorate.
    description = title
    metadata = {
        "schema_version": 1,
        "content_type": "micro_visual",
        "job_id": job_id,
        "account_name": str(config.get("account_name") or ""),
        "title": title,
        "draft_title": title,
        "description": description,
        "source_article_id": str(evidence["article_id"]),
        "source_article_sha256": str(evidence["source_article_sha256"]),
        "selected_title_sha256": str(evidence["selected_title_sha256"]),
        "extended_link_required": False,
        "extended_link": None,
        "automatic_publication": False,
    }
    try:
        validate_channels_metadata(
            metadata,
            min_title_chars=int(config.get("title_min_chars", 6)),
            max_title_chars=int(config.get("title_max_chars", 16)),
            max_description_chars=int(config.get("description_max_chars", 1000)),
            allow_empty_description=True,
        )
    except ValueError as exc:
        raise MicroVisualUploadError(BLOCKED_DRAFT_UPLOAD_ADAPTER, str(exc)) from exc
    return metadata


def upload_micro_visual_run(
    project_root: Path,
    run_dir: Path,
    evidence: dict[str, Any],
    *,
    source_run_id: str | None = None,
    reuse_existing_page: bool = True,
    restart_browser: bool = False,
) -> dict[str, Any]:
    """Save a validated Flow MP4 as a draft and read it back exactly once."""
    root = project_root.resolve()
    run_dir = run_dir.resolve()
    if not run_dir.is_relative_to((root / "outputs").resolve()):
        raise MicroVisualUploadError(
            BLOCKED_DRAFT_UPLOAD_ADAPTER, "upload source must be under project outputs/"
        )
    final_mp4 = run_dir / "final.mp4"
    if not final_mp4.is_file() or final_mp4.stat().st_size < 100_000:
        raise MicroVisualUploadError(
            BLOCKED_DRAFT_UPLOAD_ADAPTER, "final.mp4 is missing or unexpectedly small"
        )
    job_id = run_dir.name
    config, selectors = cu._load_config(root)
    metadata = build_micro_visual_metadata(evidence, job_id, config)
    if metadata.get("account_name") != config.get("account_name"):
        raise MicroVisualUploadError(
            BLOCKED_DRAFT_UPLOAD_ADAPTER, "draft account does not match configuration"
        )

    identity_key = source_run_id or job_id
    upload_job_id, attempt = cu._resolve_upload_job_identity(root, config, identity_key)
    job_path = cu._job_path(root, config, upload_job_id)
    job: dict[str, Any] = {
        "schema_version": 1,
        "job_id": upload_job_id,
        "upload_attempt": attempt,
        "source_run_id": identity_key,
        "logical_job_id": job_id,
        "content_type": "micro_visual",
        "state": "CREATED",
        "title": metadata["title"],
        "description": metadata["description"],
        "video_path": str(final_mp4),
        "video_sha256": cu._sha256(final_mp4),
        "authorization_basis": "standing_user_instruction_draft_only",
        "qa_status": "NOT_APPLICABLE_FLOW_ORIGINAL",
        "automatic_publication": False,
        "save_click_count": 0,
        "verified_draft": None,
        "extended_link_required": False,
        "extended_link_persistence": {"state": "NOT_REQUIRED", "readback_verified": True},
    }
    cu._save_job(job_path, job)
    metadata_path = run_dir / "channels_draft.json"
    uploader_override = None
    lifecycle = None
    try:
        cu._write_json_atomic(metadata_path, metadata)
        flow_config = load_flow_config(root)
        uploader_override = flow_config.get("_uploader_config_override")
        if not isinstance(uploader_override, dict):
            raise MicroVisualUploadError(
                BLOCKED_DRAFT_UPLOAD_ADAPTER,
                "existing uploader browser session is not configured; refusing a new Edge window",
            )
        if restart_browser:
            lifecycle = restart_upload_browser(root, config, uploader_override)

        # Reconfirm identity in the same existing browser session. The normal
        # BAT 3 path never restarts or replaces the user's authenticated Edge.
        post_restart_identity = verify_uploader_identity(
            root, config_override=uploader_override
        )
        if not post_restart_identity.get("verified"):
            raise MicroVisualUploadError(
                BLOCKED_DRAFT_UPLOAD_ADAPTER,
                "Channels account identity was not reconfirmed in the existing uploader session: "
                + str(post_restart_identity.get("reason") or "unknown reason"),
            )

        websocket_url = (lifecycle or {}).get("websocket")
        if not websocket_url:
            _session, websocket_url = _resolve_uploader_session(
                root, config, uploader_override
            )
        playwright, browser, context = cu._connect_playwright(websocket_url)
    except Exception as exc:  # noqa: BLE001 - pre-save setup failures are durable and retryable
        _persist_upload_failure(job, job_path, exc)
        if isinstance(exc, MicroVisualUploadError):
            raise
        raise MicroVisualUploadError(FAILED_DRAFT_SAVE, str(exc)) from exc

    try:
        lifecycle_restarted = bool((lifecycle or {}).get("closed_pids"))
        binding = _bind_upload_page(
            context,
            source_run_id=identity_key,
            upload_job_id=upload_job_id,
            draft_title=metadata["title"],
            lifecycle_restarted=lifecycle_restarted,
            reuse_existing_page=reuse_existing_page,
            config=config,
            selectors=selectors,
        )
        create_page = binding["page"]  # never re-enumerated below this point
        video_reused = binding["origin"] == "reused_uploaded_create_page"
        job["target_page_binding"] = {
            key: value for key, value in binding.items() if key != "page"
        }
        draft_page = _find_existing_draft_page(context) if (reuse_existing_page and not lifecycle_restarted) else None
        if draft_page is None:
            draft_page = context.new_page()
            cu._open_draft_list_view(draft_page, config, selectors)
        before = cu._draft_snapshot(draft_page, selectors)
        job["pre_upload_snapshot"] = before
        job["pre_upload_snapshot_captured_at"] = cu._now()
        job["draft_list_url"] = before.get("url")
        if cu._matching_draft_entries(before, metadata["title"], selectors):
            job["state"] = "BLOCKED_DUPLICATE_TITLE"
            cu._save_job(job_path, job)
            raise MicroVisualUploadError(
                BLOCKED_DRAFT_UPLOAD_ADAPTER, "a draft with the same title already exists"
            )
        job["state"] = "PREPARED"
        job["upload_stage"] = "PREPARED"
        cu._save_job(job_path, job)
        target_page = _require_bound_page(binding, selectors)
        job["upload_stage"] = "FORM_PREPARATION"
        _wait_for_form_ready(target_page, selectors)
        cu._fill_field(target_page, selectors, "title_input", metadata["title"])
        if metadata["description"]:
            cu._fill_field(target_page, selectors, "description_input", metadata["description"])
        file_selection = None
        if not video_reused:
            job["upload_started_at"] = cu._now()
            job["upload_stage"] = "VIDEO_SELECTION"
            cu._save_job(job_path, job)
            file_selection = _select_video_file_once(target_page, selectors, str(final_mp4))
        job["file_selection"] = file_selection
        job["upload_stage"] = "WAITING_FOR_VIDEO_READY"
        cu._save_job(job_path, job)
        cu._wait_upload_ready(
            target_page, selectors,
            timeout_seconds=int(config.get("upload_timeout_seconds", 1800)),
        )
        binding["upload_complete"] = True
        # DOM re-renders invalidate Locators, not the bound Page. Never re-select
        # a Page here; just resolve a fresh Locator within the same Page.
        target_page = _require_bound_page(binding, selectors)
        job["state"] = "UPLOADING"
        job["upload_stage"] = "SAVE_READINESS"
        cu._save_job(job_path, job)
        _assert_save_button_ready(target_page, selectors, metadata["title"])
        cu._click_draft_save_by_browser_mouse_once(
            target_page, selectors, job, job_path, expected_page=target_page
        )
        after, verified, history, elapsed = cu._verify_new_draft_after_save(
            draft_page,
            config,
            selectors,
            title=metadata["title"],
            before_snapshot=before,
            description=metadata["description"],
        )
        if len(verified) == 1 and metadata["title"] not in verified[0]:
            verified = []
        cu._finalize_draft_verification(
            job,
            job_path,
            after=after,
            verified=verified,
            verification_history=history,
            title=metadata["title"],
        )
        state = str(job.get("state") or "")
        draft = job.get("verified_draft")
        if (
            state != DRAFT_SAVED
            or not isinstance(draft, dict)
            or str(draft.get("title") or "") != metadata["title"]
            or not str(draft.get("row_text") or "").strip()
            or metadata["title"] not in str(draft.get("row_text") or "")
        ):
            raise MicroVisualUploadError(
                FAILED_DRAFT_SAVE, f"draft not confirmed for this job: state={state}"
            )
        return {
            "state": DRAFT_SAVED,
            "job_id": upload_job_id,
            "verified_draft": draft,
            "video_sha256": job["video_sha256"],
            "title": metadata["title"],
            "video_reused_from_existing_page": video_reused,
            "browser_lifecycle": lifecycle,
        }
    except cu.UploadUnknownError as exc:
        _persist_upload_failure(job, job_path, exc, force_unknown=True)
        raise MicroVisualUploadError(FAILED_DRAFT_SAVE, str(exc)) from exc
    except MicroVisualUploadError as exc:
        _persist_upload_failure(job, job_path, exc)
        raise
    except Exception as exc:  # noqa: BLE001 - fail closed
        _persist_upload_failure(job, job_path, exc)
        raise MicroVisualUploadError(FAILED_DRAFT_SAVE, str(exc)) from exc
    finally:
        playwright.stop()
