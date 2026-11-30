"""Mock-only contract tests for the narrow micro-visual draft upload adapter.

No browser, no network and no real draft is involved: every ``channels_uploader``
dependency is replaced with a recording stub. The tests also pin the two safety
regressions: existing uploader validation still requires qa_report.json, and
``ensure_edge_session`` gained only an additive ``config_override`` parameter.
"""
from __future__ import annotations

import inspect
import json
from pathlib import Path
from typing import Any

import pytest

from wechat_video import channels_uploader as cu
from wechat_video import micro_visual_upload_adapter as adapter
from wechat_video.channels_uploader import UploadBlockedError
from wechat_video.micro_visual_upload_adapter import (
    BLOCKED_DRAFT_UPLOAD_ADAPTER,
    FAILED_DRAFT_SAVE,
    MicroVisualUploadError,
    build_micro_visual_metadata,
    upload_micro_visual_run,
)


QA_FILES = {"qa_report.json", "content_qa_report.json"}
TITLE = "盐效应与界面离子调控"


# --------------------------------------------------------------------------- #
# Shared fixtures / helpers
# --------------------------------------------------------------------------- #

def _config() -> dict[str, Any]:
    return {
        "account_name": "成核生长",
        "create_url": "https://channels.weixin.qq.com/platform/post/create",
        "edge_profile_dir": "runtime/edge-profile",
        "session_file": "runtime/edge_session.json",
        "jobs_dir": "runtime/upload_jobs",
        "title_min_chars": 6,
        "title_max_chars": 16,
        "description_max_chars": 1000,
    }


def _evidence(**overrides: Any) -> dict[str, Any]:
    evidence: dict[str, Any] = {
        "channels_title": "成核临界半径之谜",   # 8 chars
        "summary_title": "临界半径决定成核",     # 8 chars
        "article_title": "晶核尺寸决定因素",     # 8 chars
        "core_thesis": "临界半径由界面代价与体相收益的竞争决定。",
        "selected_sentence": "当晶核半径超过临界值时，体相收益压过界面代价。",
        "draft_title": "复合胶束在乳液界面横向铺展",
        "draft_title_sha256": "d" * 64,
        "selected_title_sha256": "d" * 64,
        "article_id": "article-2026-001",
        "source_article_sha256": "a" * 64,
        "selected_sentence_sha256": "b" * 64,
    }
    evidence.update(overrides)
    return evidence


def _make_run(root: Path, *, name: str = "flow-run-1", size: int = 120_000) -> Path:
    run_dir = root / "outputs" / name
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "final.mp4").write_bytes(b"x" * size)
    return run_dir


def _assert_no_qa_reports(run_dir: Path) -> None:
    for name in QA_FILES:
        assert not (run_dir / name).exists(), f"adapter wrote {name}"


def _assert_no_qa_writes(rec: dict[str, Any]) -> None:
    assert all(Path(path).name not in QA_FILES for path, _ in rec["written"])


class _FakePage:
    def __init__(self, name: str):
        self.name = name


class _FakeContext:
    def __init__(self) -> None:
        self.pages: list[_FakePage] = []

    def new_page(self) -> _FakePage:
        page = _FakePage(f"page-{len(self.pages) + 1}")
        self.pages.append(page)
        return page


class _FakePlaywright:
    def __init__(self) -> None:
        self.stopped = False

    def stop(self) -> None:
        self.stopped = True


def _ok_finalize(rec: dict[str, Any]):
    def finalize(job, job_path, *, after, verified, verification_history, title):
        rec["finalize_calls"].append({
            "title": title,
            "verified": list(verified),
            "after": after,
        })
        job["state"] = adapter.DRAFT_SAVED
        job["verified_draft"] = {
            "title": title,
            "row_text": verified[0] if verified else f"row {title}",
        }
        rec["finalized_jobs"].append(dict(job))

    return finalize


def _install_upload_patches(
    monkeypatch,
    *,
    config: dict[str, Any] | None = None,
    matching: list[str] | tuple[str, ...] = (),
    finalize=None,
    save_click=None,
    verify_result=None,
) -> dict[str, Any]:
    """Replace every ``cu.*`` dependency used by ``upload_micro_visual_run``."""
    monkeypatch.setattr(adapter, "_assert_save_button_ready", lambda page, sel, title: None)
    monkeypatch.setattr(
        adapter, "verify_uploader_identity",
        lambda *_a, **_k: {"verified": True, "account_name": "成核生长", "account_id": "fixture"},
    )
    monkeypatch.setattr(adapter, "_bind_upload_page", lambda context, **kwargs: {
        "source_run_id": kwargs["source_run_id"],
        "upload_job_id": kwargs["upload_job_id"],
        "draft_title": kwargs["draft_title"],
        "page": context.new_page(),
        "origin": "new_create_page",
        "upload_complete": False,
    })
    monkeypatch.setattr(adapter, "_require_bound_page", lambda binding, sel: binding["page"])
    restart_calls: list[dict[str, Any]] = []
    def restart_browser(root, cfg, override):
        restart_calls.append({"root": root, "config": cfg, "override": override})
        return {"closed_pids": [], "new_pid": None, "websocket": "ws"}
    monkeypatch.setattr(adapter, "restart_upload_browser", restart_browser)
    monkeypatch.setattr(
        adapter, "load_flow_config",
        lambda _root: {"_uploader_config_override": {
            "edge_profile_dir": "existing-profile",
            "session_file": "existing-session.json",
            "reuse_existing_only": True,
        }},
    )
    monkeypatch.setattr(
        adapter, "_resolve_uploader_session",
        lambda root, cfg, override: ({"edge_pid": 20220}, "ws://existing-uploader"),
    )
    monkeypatch.setattr(
        adapter, "_select_video_file_once",
        lambda page, sel, path: {"locator_selector": "video_file_input", "matches": 1},
    )
    monkeypatch.setattr(cu, "_wait_upload_ready", lambda page, sel, **kwargs: None)
    cfg = dict(config or _config())
    selectors = {"draft_status_texts": ["草稿"]}
    rec: dict[str, Any] = {
        "config": cfg,
        "load_config_calls": [],
        "written": [],
        "save_job_calls": [],
        "finalize_calls": [],
        "finalized_jobs": [],
        "fill_calls": [],
        "save_clicks": [],
        "verify_calls": [],
        "restart_calls": restart_calls,
        "pages": [],
        "pw": _FakePlaywright(),
    }

    def load_config(root):
        rec["load_config_calls"].append(root)
        return cfg, selectors

    monkeypatch.setattr(cu, "_load_config", load_config)
    monkeypatch.setattr(
        cu,
        "_resolve_upload_job_identity",
        lambda root, config_arg, job_id: (job_id, 1),
    )
    monkeypatch.setattr(
        cu,
        "_job_path",
        lambda root, config_arg, job_id: Path(root) / "runtime" / "upload_jobs" / f"{job_id}.json",
    )

    def save_job(path, job):
        rec["save_job_calls"].append((Path(path), dict(job)))

    def write_json(path, value):
        rec["written"].append((Path(path), dict(value)))

    monkeypatch.setattr(cu, "_save_job", save_job)
    monkeypatch.setattr(cu, "_write_json_atomic", write_json)
    monkeypatch.setattr(
        cu,
        "ensure_edge_session",
        lambda root, *, open_url=None, config_override=None: (
            {"session": "fake"}, "ws://127.0.0.1:9222/devtools/browser/fake"
        ),
    )

    context = _FakeContext()

    def connect_playwright(websocket_url):
        rec["websocket_url"] = websocket_url
        return rec["pw"], object(), context

    monkeypatch.setattr(cu, "_connect_playwright", connect_playwright)
    monkeypatch.setattr(cu, "_open_create_view", lambda page, cfg_arg, sel: None)
    monkeypatch.setattr(cu, "_open_draft_list_view", lambda page, cfg_arg, sel: None)
    monkeypatch.setattr(
        cu,
        "_draft_snapshot",
        lambda page, sel: {"view_type": "draft_list", "view_verified": True, "entries": []},
    )
    monkeypatch.setattr(cu, "_matching_draft_entries", lambda snapshot, title, sel: list(matching))
    monkeypatch.setattr(cu, "_set_video_file", lambda page, sel, path: None)

    def fill_field(page, sel, key, value):
        rec["fill_calls"].append((key, value))

    monkeypatch.setattr(cu, "_fill_field", fill_field)
    monkeypatch.setattr(adapter, "_wait_for_form_ready", lambda *_a, **_k: None)

    def default_save_click(page, sel, job, job_path, **kwargs):
        rec["save_clicks"].append(page.name)
        rec.setdefault("expected_pages", []).append(kwargs.get("expected_page"))
        job["save_click_count"] = int(job.get("save_click_count") or 0) + 1

    monkeypatch.setattr(
        cu,
        "_click_draft_save_by_browser_mouse_once",
        save_click or default_save_click,
    )

    def verify(page, cfg_arg, sel, *, title, before_snapshot, description):
        rec["verify_calls"].append({"title": title, "description": description})
        if verify_result is not None:
            return verify_result
        row_text = f"row {title}"
        return {"url": "https://channels.weixin.qq.com/platform/post/draftListManager", "entries": [row_text]}, [row_text], [], 1.0

    monkeypatch.setattr(cu, "_verify_new_draft_after_save", verify)

    finalize_dispatch = finalize or _ok_finalize(rec)

    def finalize_wrapper(job, job_path, **kwargs):
        finalize_dispatch(job, job_path, **kwargs)

    monkeypatch.setattr(cu, "_finalize_draft_verification", finalize_wrapper)
    return rec


# --------------------------------------------------------------------------- #
# 1. build_micro_visual_metadata
# --------------------------------------------------------------------------- #

def test_metadata_title_is_exactly_draft_title() -> None:
    evidence = _evidence()
    metadata = build_micro_visual_metadata(evidence, "flow-run-1", _config())
    assert metadata["title"] == evidence["draft_title"]
    assert metadata["draft_title"] == evidence["draft_title"]
    assert metadata["description"] == evidence["draft_title"]
    assert evidence["core_thesis"] not in metadata["description"]
    assert evidence["article_title"] not in metadata["description"]


def test_metadata_never_fabricates_extra_fields() -> None:
    metadata = build_micro_visual_metadata(_evidence(), "flow-run-1", _config())
    assert set(metadata) == {
        "schema_version",
        "content_type",
        "job_id",
        "account_name",
        "title",
        "draft_title",
        "description",
        "source_article_id",
        "source_article_sha256",
        "selected_title_sha256",
        "extended_link_required",
        "extended_link",
        "automatic_publication",
    }
    assert metadata["content_type"] == "micro_visual"
    assert metadata["extended_link_required"] is False
    assert metadata["automatic_publication"] is False


@pytest.mark.parametrize(
    "overrides, expected_message",
    [
        ({"draft_title": ""}, "draft_title is missing or empty"),
        ({"draft_title": "短"}, "draft_title must be a 6-16 character"),
        ({"draft_title": "x" * 30}, "draft_title must be a 6-16 character"),
    ],
)
def test_metadata_fails_closed_without_fabricating_title(
    overrides: dict[str, Any], expected_message: str
) -> None:
    with pytest.raises(MicroVisualUploadError) as excinfo:
        build_micro_visual_metadata(_evidence(**overrides), "job", _config())
    assert excinfo.value.state == BLOCKED_DRAFT_UPLOAD_ADAPTER
    assert expected_message in str(excinfo.value)


# --------------------------------------------------------------------------- #
# Existing uploader session reuse (no browser launch)
# --------------------------------------------------------------------------- #

def test_reuse_existing_uploader_session_attaches_to_recorded_cdp(
    tmp_path: Path, monkeypatch,
) -> None:
    profile = tmp_path / "authenticated-profile"
    session_file = tmp_path / "authenticated-session.json"
    session_file.write_text("{}", encoding="utf-8")
    validated: list[dict[str, Any]] = []

    monkeypatch.setattr(cu, "_read_json", lambda _path: {"headless": False})

    def validate(root, config, saved_session, saved_profile, *, expected_headless):
        validated.append({
            "root": root,
            "config": config,
            "session_file": saved_session,
            "profile": saved_profile,
            "expected_headless": expected_headless,
        })
        return {"edge_pid": 20220}, "ws://127.0.0.1:8523/devtools/browser/already-open"

    monkeypatch.setattr(cu, "_validate_existing_session", validate)
    monkeypatch.setattr(
        cu, "ensure_edge_session",
        lambda *_a, **_k: pytest.fail("reuse-only mode must never launch a replacement browser"),
    )
    override = {
        "edge_profile_dir": str(profile),
        "session_file": str(session_file),
        "reuse_existing_only": True,
    }

    session, websocket = adapter._resolve_uploader_session(
        tmp_path, {"platform_url": "https://channels.weixin.qq.com/platform"}, override
    )

    assert session["edge_pid"] == 20220
    assert websocket.endswith("/already-open")
    assert len(validated) == 1
    assert validated[0]["profile"] == profile.resolve()
    assert validated[0]["session_file"] == session_file
    assert validated[0]["expected_headless"] is False


def test_missing_existing_uploader_session_never_launches_edge(
    tmp_path: Path, monkeypatch,
) -> None:
    override = {
        "edge_profile_dir": str(tmp_path / "authenticated-profile"),
        "session_file": str(tmp_path / "missing-session.json"),
        "reuse_existing_only": True,
    }
    monkeypatch.setattr(
        cu, "ensure_edge_session",
        lambda *_a, **_k: pytest.fail("missing session must not open a new browser window"),
    )

    with pytest.raises(MicroVisualUploadError, match="refusing to launch a new Edge window"):
        adapter._resolve_uploader_session(
            tmp_path, {"platform_url": "https://channels.weixin.qq.com/platform"}, override
        )


@pytest.mark.parametrize("override", [None, {"reuse_existing_only": False}])
def test_uploader_session_resolution_without_explicit_reuse_only_never_launches_edge(
    tmp_path: Path, monkeypatch, override: dict[str, Any] | None,
) -> None:
    monkeypatch.setattr(
        cu, "ensure_edge_session",
        lambda *_a, **_k: pytest.fail("micro-visual must never launch a replacement Edge window"),
    )

    with pytest.raises(MicroVisualUploadError, match="reuse-only uploader session is not configured"):
        adapter._resolve_uploader_session(
            tmp_path, {"platform_url": "https://channels.weixin.qq.com/platform"}, override
        )


# --------------------------------------------------------------------------- #
# 2. upload_micro_visual_run happy path
# --------------------------------------------------------------------------- #

def test_upload_happy_path_returns_draft_saved_with_matching_verified_draft(
    tmp_path: Path, monkeypatch
) -> None:
    run_dir = _make_run(tmp_path)
    rec = _install_upload_patches(monkeypatch)
    evidence = _evidence()

    result = upload_micro_visual_run(tmp_path, run_dir, evidence)

    assert result["state"] == adapter.DRAFT_SAVED
    assert result["job_id"] == run_dir.name
    assert result["title"] == evidence["draft_title"]
    draft = result["verified_draft"]
    assert isinstance(draft, dict)
    assert draft["title"] == result["title"]
    assert draft["row_text"] == f"row {result['title']}"
    assert result["video_sha256"] == cu._sha256(run_dir / "final.mp4")

    assert rec["finalize_calls"][0]["title"] == evidence["draft_title"]
    assert rec["finalized_jobs"][0]["state"] == adapter.DRAFT_SAVED
    assert rec["finalized_jobs"][0]["verified_draft"]["title"] == result["title"]
    assert rec["save_clicks"] == ["page-1"]
    # The save helper must receive the Job-bound Page explicitly, so it cannot
    # re-select another page from the browser context.
    assert len(rec["expected_pages"]) == 1
    assert getattr(rec["expected_pages"][0], "name", None) == "page-1"
    assert rec["pw"].stopped
    assert rec["restart_calls"] == []

    _assert_no_qa_reports(run_dir)
    _assert_no_qa_writes(rec)


# --------------------------------------------------------------------------- #
# 3. Fail-closed upload paths
# --------------------------------------------------------------------------- #

def test_missing_final_mp4_fails_closed(tmp_path: Path, monkeypatch) -> None:
    run_dir = tmp_path / "outputs" / "flow-missing"
    run_dir.mkdir(parents=True)
    rec = _install_upload_patches(monkeypatch)

    with pytest.raises(MicroVisualUploadError) as excinfo:
        upload_micro_visual_run(tmp_path, run_dir, _evidence())

    assert excinfo.value.state == BLOCKED_DRAFT_UPLOAD_ADAPTER
    assert rec["written"] == []
    _assert_no_qa_reports(run_dir)


def test_small_final_mp4_fails_closed(tmp_path: Path, monkeypatch) -> None:
    run_dir = _make_run(tmp_path, name="flow-small", size=99_999)
    rec = _install_upload_patches(monkeypatch)

    with pytest.raises(MicroVisualUploadError) as excinfo:
        upload_micro_visual_run(tmp_path, run_dir, _evidence())

    assert excinfo.value.state == BLOCKED_DRAFT_UPLOAD_ADAPTER
    assert rec["written"] == []
    _assert_no_qa_reports(run_dir)


def test_run_dir_outside_outputs_fails_closed(tmp_path: Path, monkeypatch) -> None:
    run_dir = tmp_path / "elsewhere" / "flow-outside"
    run_dir.mkdir(parents=True)
    (run_dir / "final.mp4").write_bytes(b"x" * 120_000)
    rec = _install_upload_patches(monkeypatch)

    with pytest.raises(MicroVisualUploadError) as excinfo:
        upload_micro_visual_run(tmp_path, run_dir, _evidence())

    assert excinfo.value.state == BLOCKED_DRAFT_UPLOAD_ADAPTER
    assert rec["written"] == []
    _assert_no_qa_reports(run_dir)


def test_duplicate_draft_title_fails_closed(tmp_path: Path, monkeypatch) -> None:
    run_dir = _make_run(tmp_path, name="flow-duplicate")
    rec = _install_upload_patches(monkeypatch, matching=["旧草稿 成核临界半径之谜"])

    with pytest.raises(MicroVisualUploadError) as excinfo:
        upload_micro_visual_run(tmp_path, run_dir, _evidence())

    assert excinfo.value.state == BLOCKED_DRAFT_UPLOAD_ADAPTER
    assert rec["finalize_calls"] == []
    assert rec["save_clicks"] == []
    assert rec["pw"].stopped
    _assert_no_qa_reports(run_dir)
    _assert_no_qa_writes(rec)


def test_account_mismatch_fails_closed(tmp_path: Path, monkeypatch) -> None:
    run_dir = _make_run(tmp_path, name="flow-account")
    rec = _install_upload_patches(monkeypatch)

    wrong_metadata = dict(build_micro_visual_metadata(_evidence(), run_dir.name, _config()))
    wrong_metadata["account_name"] = "另一个账号"
    monkeypatch.setattr(
        adapter,
        "build_micro_visual_metadata",
        lambda evidence_arg, job_id, config_arg: wrong_metadata,
    )

    with pytest.raises(MicroVisualUploadError) as excinfo:
        upload_micro_visual_run(tmp_path, run_dir, _evidence())

    assert excinfo.value.state == BLOCKED_DRAFT_UPLOAD_ADAPTER
    assert "account" in str(excinfo.value)
    assert rec["finalize_calls"] == []
    _assert_no_qa_reports(run_dir)
    _assert_no_qa_writes(rec)


def test_existing_uploader_identity_failure_stops_before_page_binding_or_upload(
    tmp_path: Path, monkeypatch,
) -> None:
    run_dir = _make_run(tmp_path, name="flow-post-restart-identity-failure")
    rec = _install_upload_patches(monkeypatch)
    monkeypatch.setattr(
        adapter, "verify_uploader_identity",
        lambda *_a, **_k: {"verified": False, "reason": "home_identity_not_confirmed"},
    )

    with pytest.raises(MicroVisualUploadError, match="not reconfirmed in the existing uploader session"):
        upload_micro_visual_run(tmp_path, run_dir, _evidence())

    failed_job = rec["save_job_calls"][-1][1]
    assert failed_job["state"] == "FAILED_BEFORE_SAVE"
    assert failed_job["pre_save_failure_confirmed"] is True
    assert failed_job["save_click_count"] == 0
    assert not failed_job.get("upload_started_at")
    assert cu._safe_failed_before_upload(failed_job)
    assert rec["pw"].stopped is False
    assert rec["save_clicks"] == []
    assert rec["restart_calls"] == []


def test_failure_before_save_is_persisted_as_retryable_with_snapshot(
    tmp_path: Path, monkeypatch,
) -> None:
    run_dir = _make_run(tmp_path, name="flow-pre-save-failure")

    def fail_readiness(page, selectors, title):
        raise MicroVisualUploadError(BLOCKED_DRAFT_UPLOAD_ADAPTER, "save button not ready")

    rec = _install_upload_patches(monkeypatch)
    monkeypatch.setattr(adapter, "_assert_save_button_ready", fail_readiness)

    with pytest.raises(MicroVisualUploadError):
        upload_micro_visual_run(tmp_path, run_dir, _evidence())

    failed_job = rec["save_job_calls"][-1][1]
    assert failed_job["state"] == "FAILED_BEFORE_SAVE"
    assert failed_job["pre_save_failure_confirmed"] is True
    assert isinstance(failed_job["pre_upload_snapshot"], dict)
    assert failed_job["save_click_count"] == 0
    assert not failed_job.get("save_click_attempted")
    assert cu._safe_failed_before_upload(failed_job)
    assert rec["save_clicks"] == []


def test_upload_unknown_error_from_uploader_fails_closed(tmp_path: Path, monkeypatch) -> None:
    run_dir = _make_run(tmp_path, name="flow-unknown")

    def raise_unknown(page, sel, job, job_path, **kwargs):
        raise cu.UploadUnknownError("save outcome uncertain; do not retry")

    rec = _install_upload_patches(monkeypatch, save_click=raise_unknown)

    with pytest.raises(MicroVisualUploadError) as excinfo:
        upload_micro_visual_run(tmp_path, run_dir, _evidence())

    assert excinfo.value.state == FAILED_DRAFT_SAVE
    assert "save outcome uncertain" in str(excinfo.value)
    assert rec["finalize_calls"] == []
    assert rec["pw"].stopped
    _assert_no_qa_reports(run_dir)
    _assert_no_qa_writes(rec)


def test_readback_row_without_exact_title_is_not_marked_saved(
    tmp_path: Path, monkeypatch,
) -> None:
    run_dir = _make_run(tmp_path, name="flow-row-without-title")

    def unknown_finalize(job, job_path, *, after, verified, verification_history, title):
        job["state"] = "UPLOAD_UNKNOWN"
        job["verified_draft"] = None
        job["post_upload_snapshot"] = after
        job["verification_history"] = verification_history
        job["verified_matches"] = list(verified)

    rec = _install_upload_patches(
        monkeypatch,
        verify_result=(
            {"url": "https://channels.weixin.qq.com/platform/post/draftListManager",
             "entries": ["仅含其他描述内容"]},
            ["仅含其他描述内容"],
            [],
            1.0,
        ),
        finalize=unknown_finalize,
    )

    with pytest.raises(MicroVisualUploadError) as excinfo:
        upload_micro_visual_run(tmp_path, run_dir, _evidence())

    assert excinfo.value.state == FAILED_DRAFT_SAVE
    failed_job = rec["save_job_calls"][-1][1]
    assert failed_job["state"] == "UPLOAD_UNKNOWN"
    assert failed_job["verified_draft"] is None


def test_finalize_leaving_state_not_draft_saved_fails_closed(tmp_path: Path, monkeypatch) -> None:
    run_dir = _make_run(tmp_path, name="flow-bad-state")

    def bad_finalize(job, job_path, **kwargs):
        job["state"] = "UPLOAD_UNKNOWN"
        job["verified_draft"] = {"title": kwargs["title"], "row_text": "row"}

    rec = _install_upload_patches(monkeypatch, finalize=bad_finalize)

    with pytest.raises(MicroVisualUploadError) as excinfo:
        upload_micro_visual_run(tmp_path, run_dir, _evidence())

    assert excinfo.value.state == FAILED_DRAFT_SAVE
    assert rec["pw"].stopped
    _assert_no_qa_reports(run_dir)
    _assert_no_qa_writes(rec)


def test_finalize_without_verified_draft_fails_closed(tmp_path: Path, monkeypatch) -> None:
    run_dir = _make_run(tmp_path, name="flow-no-draft")

    def missing_draft(job, job_path, **kwargs):
        job["state"] = adapter.DRAFT_SAVED
        job.pop("verified_draft", None)

    rec = _install_upload_patches(monkeypatch, finalize=missing_draft)

    with pytest.raises(MicroVisualUploadError) as excinfo:
        upload_micro_visual_run(tmp_path, run_dir, _evidence())

    assert excinfo.value.state == FAILED_DRAFT_SAVE
    _assert_no_qa_reports(run_dir)
    _assert_no_qa_writes(rec)


def test_finalize_with_non_dict_verified_draft_fails_closed(tmp_path: Path, monkeypatch) -> None:
    run_dir = _make_run(tmp_path, name="flow-non-dict-draft")

    def non_dict_draft(job, job_path, **kwargs):
        job["state"] = adapter.DRAFT_SAVED
        job["verified_draft"] = "row text only"

    rec = _install_upload_patches(monkeypatch, finalize=non_dict_draft)

    with pytest.raises(MicroVisualUploadError) as excinfo:
        upload_micro_visual_run(tmp_path, run_dir, _evidence())

    assert excinfo.value.state == FAILED_DRAFT_SAVE
    _assert_no_qa_reports(run_dir)
    _assert_no_qa_writes(rec)


def test_finalize_with_other_title_verified_draft_fails_closed(
    tmp_path: Path, monkeypatch
) -> None:
    """A readback for a different draft must never be reported as this run's save."""
    run_dir = _make_run(tmp_path, name="flow-wrong-title")

    def mismatched_draft(job, job_path, **kwargs):
        job["state"] = adapter.DRAFT_SAVED
        job["verified_draft"] = {"title": "另一个完全不同的标题", "row_text": "row"}

    rec = _install_upload_patches(monkeypatch, finalize=mismatched_draft)

    with pytest.raises(MicroVisualUploadError) as excinfo:
        upload_micro_visual_run(tmp_path, run_dir, _evidence())

    assert excinfo.value.state == FAILED_DRAFT_SAVE
    _assert_no_qa_reports(run_dir)
    _assert_no_qa_writes(rec)


# --------------------------------------------------------------------------- #
# 4. No skip_qa switch, no QA report generation
# --------------------------------------------------------------------------- #

def test_upload_signature_has_no_skip_qa_parameter() -> None:
    assert "skip_qa" not in inspect.signature(upload_micro_visual_run).parameters


def test_adapter_never_writes_qa_reports_on_success_or_failure(
    tmp_path: Path, monkeypatch
) -> None:
    success_dir = _make_run(tmp_path, name="flow-no-qa-ok")
    success_rec = _install_upload_patches(monkeypatch)
    assert upload_micro_visual_run(tmp_path, success_dir, _evidence())["state"] == adapter.DRAFT_SAVED
    _assert_no_qa_reports(success_dir)
    _assert_no_qa_writes(success_rec)

    failure_dir = _make_run(tmp_path, name="flow-no-qa-fail")
    failure_rec = _install_upload_patches(monkeypatch, matching=["旧草稿"])
    with pytest.raises(MicroVisualUploadError):
        upload_micro_visual_run(tmp_path, failure_dir, _evidence())
    _assert_no_qa_reports(failure_dir)
    _assert_no_qa_writes(failure_rec)


# --------------------------------------------------------------------------- #
# 5. Regression: additive ensure_edge_session(config_override=...)
# --------------------------------------------------------------------------- #

def _edge_config() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "account_name": "成核生长",
        "edge_profile_dir": "runtime/edge-profile",
        "session_file": "runtime/edge_session.json",
        "create_url": "https://channels.weixin.qq.com/platform/post/create",
        "headless": True,
        "edge_start_timeout_seconds": 5,
    }


class _PopenRecorder:
    def __init__(self, calls: dict[str, Any]):
        self.calls = calls

    def __call__(self, args, **kwargs):
        self.calls["popen"].append({"args": list(args), "kwargs": dict(kwargs)})
        return object()


def _install_edge_patches(monkeypatch, config: dict[str, Any]):
    calls: dict[str, Any] = {
        "load_config": [],
        "popen": [],
        "cdp": [],
        "validate": [],
        "profile_processes": [],
        "find_edge": [],
    }
    loaded = dict(config)

    def load_config(root):
        calls["load_config"].append(root)
        return loaded, {}

    def validate_existing(*args, **kwargs):
        calls["validate"].append((args, kwargs))
        raise AssertionError("a fresh launch must not validate an existing session")

    def profile_processes(profile_dir):
        calls["profile_processes"].append(profile_dir)
        return []

    executable = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")

    def find_edge(config_arg):
        calls["find_edge"].append(config_arg)
        return executable

    def cdp_version(port):
        calls["cdp"].append(port)
        return {
            "browser_version": "Edge/140.0",
            "websocket_url": f"ws://127.0.0.1:{port}/devtools/browser/abc",
        }

    monkeypatch.setattr(cu, "_load_config", load_config)
    monkeypatch.setattr(cu, "_validate_existing_session", validate_existing)
    monkeypatch.setattr(cu, "_profile_processes", profile_processes)
    monkeypatch.setattr(cu, "_find_edge_executable", find_edge)
    monkeypatch.setattr(cu, "_choose_port", lambda: 9222)
    monkeypatch.setattr(cu.subprocess, "Popen", _PopenRecorder(calls))
    monkeypatch.setattr(cu, "_cdp_version", cdp_version)
    monkeypatch.setattr(cu, "_listener_pid", lambda port: 4242)
    monkeypatch.setattr(
        cu,
        "_process_details",
        lambda pid: {
            "pid": pid,
            "executable": str(executable),
            "command_line": [
                str(executable),
                "--headless=new",
                "--remote-debugging-port=9222",
                "--remote-debugging-address=127.0.0.1",
            ],
            "creation_time": 1000.0,
        },
    )
    monkeypatch.setattr(cu, "_uses_profile", lambda command, profile_dir: True)
    monkeypatch.setattr(cu, "_is_headless_command", lambda command: True)
    return calls, loaded


def test_ensure_edge_session_without_override_uses_configured_values(
    tmp_path: Path, monkeypatch
) -> None:
    base = _edge_config()
    calls, loaded = _install_edge_patches(monkeypatch, base)

    session, websocket_url = cu.ensure_edge_session(tmp_path)

    assert calls["load_config"] == [tmp_path.resolve()]
    assert calls["validate"] == []
    assert len(calls["popen"]) == 1
    args = calls["popen"][0]["args"]
    profile = (tmp_path / base["edge_profile_dir"]).resolve()
    assert f"--user-data-dir={profile}" in args
    assert args[-1] == base["create_url"]

    session_path = tmp_path / base["session_file"]
    assert session_path.is_file()
    saved = json.loads(session_path.read_text(encoding="utf-8"))
    assert saved["user_data_dir"] == str(profile)
    assert saved["headless"] is True
    assert saved["remote_debugging_port"] == 9222
    assert session["remote_debugging_port"] == 9222
    assert websocket_url == "ws://127.0.0.1:9222/devtools/browser/abc"
    # Default behavior is unchanged: the loaded config is not mutated.
    assert loaded == base


def test_ensure_edge_session_override_replaces_profile_session_and_url(
    tmp_path: Path, monkeypatch
) -> None:
    base = _edge_config()
    calls, loaded = _install_edge_patches(monkeypatch, base)
    override = {
        "edge_profile_dir": "runtime/flow-edge-profile",
        "session_file": "runtime/flow_edge_session.json",
        "create_url": "https://example.test/flow/create",
    }

    session, websocket_url = cu.ensure_edge_session(tmp_path, config_override=override)

    assert calls["load_config"] == [tmp_path.resolve()]
    assert calls["validate"] == []
    assert len(calls["popen"]) == 1
    args = calls["popen"][0]["args"]
    flow_profile = (tmp_path / override["edge_profile_dir"]).resolve()
    base_profile = (tmp_path / base["edge_profile_dir"]).resolve()
    assert f"--user-data-dir={flow_profile}" in args
    assert f"--user-data-dir={base_profile}" not in args
    assert args[-1] == override["create_url"]
    assert args[-1] != base["create_url"]

    assert (tmp_path / override["session_file"]).is_file()
    assert not (tmp_path / base["session_file"]).exists()
    saved = json.loads((tmp_path / override["session_file"]).read_text(encoding="utf-8"))
    assert saved["user_data_dir"] == str(flow_profile)
    assert session["remote_debugging_port"] == 9222
    assert websocket_url == "ws://127.0.0.1:9222/devtools/browser/abc"
    # The additive override must not mutate the config returned by _load_config.
    assert loaded == base


# --------------------------------------------------------------------------- #
# 6. Regression: adapter readiness trusts real browser state
# --------------------------------------------------------------------------- #

class _SaveReadinessHandle:
    def __init__(self, state: dict[str, Any], *, enabled: bool = True):
        self.state = dict(state)
        self.enabled = enabled

    def evaluate(self, _script: str) -> dict[str, Any]:
        return dict(self.state)

    def is_enabled(self) -> bool:
        return self.enabled


class _SaveReadinessPage:
    def wait_for_timeout(self, milliseconds: int) -> None:
        import time
        time.sleep(max(1, int(milliseconds)) / 1000.0)


def _save_readiness_state(**overrides: Any) -> dict[str, Any]:
    return {
        "connected": True,
        "disabledProperty": False,
        "disabledAttribute": None,
        "ariaDisabled": None,
        "pointerEvents": "auto",
        "preview": True,
        "video_management": True,
        "uploading": False,
        "short_titles": [TITLE],
        "descriptions": ["desc"],
        "chain": [],
        "rect": {"w": 120, "h": 36},
        **overrides,
    }


def _run_final_save_readiness_gate(
    monkeypatch: pytest.MonkeyPatch,
    state: dict[str, Any],
    *,
    enabled: bool = True,
):
    target = {
        "handle": _SaveReadinessHandle(state, enabled=enabled),
        "enabled": enabled,
        "frame_url": "https://channels.weixin.qq.com/platform/post/create",
        "text": "存草稿",
        "attributes": {},
    }
    monkeypatch.setattr(cu, "_draft_save_button_with_info", lambda _page, _selectors: target)
    return cu._wait_for_save_ready(
        _SaveReadinessPage(),
        {},
        expected_title=TITLE,
        expected_description="desc",
        poll_ms=10,
        timeout_seconds=1,
    )


@pytest.mark.parametrize(
    "state",
    [
        {"className": "weui-desktop-btn weui-desktop-btn_disabled", "cursor": "pointer"},
        {"className": "weui-desktop-btn", "cursor": "not-allowed"},
        {
            "className": "weui-desktop-btn_disabled",
            "cursor": "not-allowed",
            "pointerEvents": "auto",
        },
    ],
)
def test_final_save_gate_treats_css_only_disabled_appearance_as_advisory(
    monkeypatch: pytest.MonkeyPatch, state: dict[str, Any]
) -> None:
    observed_state = _save_readiness_state(**state)
    _target, _state, diagnostics = _run_final_save_readiness_gate(
        monkeypatch, observed_state
    )
    assert diagnostics["blockers"] == []


@pytest.mark.parametrize(
    "enabled,state,expected_reason",
    [
        (False, {}, "playwright_not_enabled"),
        (True, {"disabledProperty": True}, "real_disabled_attribute"),
        (True, {"disabledAttribute": ""}, "real_disabled_attribute"),
        (True, {"ariaDisabled": "true"}, "aria_disabled"),
        (True, {"pointerEvents": "none"}, "pointer_events_none"),
    ],
)
def test_final_save_gate_still_blocks_real_non_interactable_states(
    monkeypatch: pytest.MonkeyPatch,
    enabled: bool,
    state: dict[str, Any],
    expected_reason: str,
) -> None:
    observed_state = _save_readiness_state(**state)
    with pytest.raises(UploadBlockedError, match=expected_reason):
        _run_final_save_readiness_gate(
            monkeypatch, observed_state, enabled=enabled
        )


# --------------------------------------------------------------------------- #
# 7. Regression: existing uploader rules are unchanged
# --------------------------------------------------------------------------- #

def test_existing_upload_validation_still_rejects_raw_flow_run_without_qa_report(
    tmp_path: Path,
) -> None:
    run_dir = _make_run(tmp_path, name="flow-raw-no-qa")
    config = {
        "title_min_chars": 6,
        "title_max_chars": 16,
        "description_max_chars": 1000,
    }

    with pytest.raises(UploadBlockedError, match="qa_report.json"):
        cu._validate_run_for_upload(tmp_path, run_dir, config)

    _assert_no_qa_reports(run_dir)
