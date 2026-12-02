"""V3.0.2 no-text + draft-title contract tests."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from wechat_video.micro_visual_plan import build_micro_visual_spec
from wechat_video.micro_visual_upload_adapter import (
    build_micro_visual_metadata, upload_micro_visual_run,
)

TITLE = "复合胶束在乳液界面横向铺展"
CONFIG = {
    "model": "Omni Flash 1.2", "duration_seconds": 15, "aspect_ratio": "9:16",
    "resolution": "720p", "output_count": 1,
}


def _evidence() -> dict[str, Any]:
    return {
        "article_id": "100000884_0",
        "source_article_sha256": "a" * 64,
        "selected_title": TITLE,
        "draft_title": TITLE,
        "draft_title_sha256": "d" * 64,
        "selected_title_sha256": "d" * 64,
        "selected_title_source": "title_candidates:T1",
        "title_candidate_id": "T1",
        "claim_ids": ["C4"],
        "source_excerpt": "原文证据摘录",
        "source_excerpt_references": [{"claim_id": "C4", "source_excerpt": "原文证据摘录"}],
        "core_thesis": "不应进入 Flow 的论点",
        "article_title": "不应进入 Flow 的论文标题",
    }


def test_no_text_constraints_are_explicit() -> None:
    prompt = build_micro_visual_spec(_evidence(), CONFIG)["final_prompt"]
    for phrase in (
        "No visible text", "No typography", "No captions or subtitles",
        "No title cards", "No labels or annotations",
        "No letters, words, numbers or symbols",
        "No logos, watermarks or UI overlays", "No pseudo-text or decorative glyphs",
    ):
        assert phrase in prompt
    assert TITLE not in prompt
    assert "不应进入 Flow" not in prompt


def test_draft_title_is_verbatim_without_extra_copy() -> None:
    metadata = build_micro_visual_metadata(
        _evidence(), "job", {"account_name": "成核生长", "title_min_chars": 6,
                             "title_max_chars": 16, "description_max_chars": 1000}
    )
    assert metadata["title"] == TITLE
    assert metadata["draft_title"] == TITLE
    assert metadata["description"] == TITLE
    for extra in ("#", "【", "😀", "原文：", "视频文字："):
        assert extra not in metadata["title"]
        assert extra not in metadata["description"]


def test_existing_uploaded_create_page_is_found() -> None:
    from wechat_video import micro_visual_upload_adapter as adapter

    class _Frame:
        url = "https://channels.weixin.qq.com/micro/content/post/create"

        def evaluate(self, script: str):
            return {"text": "封面预览\n保存草稿", "videos": 0}

    class _Page:
        url = "https://channels.weixin.qq.com/platform/post/create"

        def __init__(self, frames):
            self.frames = frames

    class _Ctx:
        pages = [_Page([]), _Page([_Frame()])]

    found = adapter._find_existing_uploaded_create_page(_Ctx())
    assert found is _Ctx.pages[1]
    assert adapter._find_existing_draft_page(type("C", (), {"pages": []})()) is None


def test_uploader_fills_actual_title_field(monkeypatch, tmp_path: Path) -> None:
    import wechat_video.channels_uploader as cu
    from wechat_video import micro_visual_upload_adapter as adapter

    run_dir = tmp_path / "outputs" / "job-1"
    run_dir.mkdir(parents=True)
    (run_dir / "final.mp4").write_bytes(b"x" * 120_000)
    filled: list[tuple[str, str]] = []

    monkeypatch.setattr(cu, "_load_config", lambda root: ({
        "account_name": "成核生长", "account_id": "test-account-id",
        "title_min_chars": 6, "title_max_chars": 16,
        "description_max_chars": 1000,
        "create_url": "https://channels.weixin.qq.com/platform/post/create",
    }, {}))
    uploader_override = {
        "edge_profile_dir": "existing-uploader-profile",
        "session_file": "existing-uploader-session.json",
        "reuse_existing_only": True,
    }
    monkeypatch.setattr(
        adapter, "load_flow_config",
        lambda root: {"_uploader_config_override": uploader_override},
    )
    monkeypatch.setattr(
        adapter, "_resolve_uploader_session",
        lambda root, cfg, override: (
            lifecycle_order.append("reuse_existing_session")
            or ({"edge_pid": 20220}, "ws://existing-uploader")
        ),
    )
    monkeypatch.setattr(cu, "_resolve_upload_job_identity", lambda root, cfg, sid: (sid, 1))
    monkeypatch.setattr(cu, "_job_path", lambda root, cfg, jid: tmp_path / f"{jid}.json")
    monkeypatch.setattr(cu, "_save_job", lambda path, record: None)
    monkeypatch.setattr(cu, "_write_json_atomic", lambda path, value: None)
    monkeypatch.setattr(cu, "ensure_edge_session", lambda root, **kwargs: ({}, "ws"))
    pw = type("PW", (), {"stop": lambda self: None})()
    context = type("Ctx", (), {"new_page": lambda self: object()})()
    monkeypatch.setattr(cu, "_connect_playwright", lambda ws: (pw, object(), context))
    monkeypatch.setattr(cu, "_open_create_view", lambda page, cfg, sel: None)
    monkeypatch.setattr(cu, "_open_draft_list_view", lambda page, cfg, sel: None)
    monkeypatch.setattr(cu, "_draft_snapshot", lambda page, sel: {"entries": []})
    monkeypatch.setattr(cu, "_matching_draft_entries", lambda snap, title, sel: [])
    set_video_calls = []
    monkeypatch.setattr(cu, "_set_video_file", lambda page, sel, path: set_video_calls.append(path))
    monkeypatch.setattr(
        adapter, "_find_existing_uploaded_create_page",
        lambda ctx, expected_title=None: object(),
    )
    monkeypatch.setattr(adapter, "_assert_save_button_ready", lambda page, sel, title: None)
    monkeypatch.setattr(adapter, "_bind_upload_page", lambda context, **kwargs: {
        "source_run_id": kwargs["source_run_id"],
        "upload_job_id": kwargs["upload_job_id"],
        "draft_title": kwargs["draft_title"],
        "page": context.new_page(),
        "origin": "new_create_page",
        "upload_complete": False,
    })
    monkeypatch.setattr(adapter, "_require_bound_page", lambda binding, sel: binding["page"])
    lifecycle_order: list[str] = []
    monkeypatch.setattr(
        adapter, "restart_upload_browser",
        lambda root, cfg, override: (
            lifecycle_order.append("restart")
            or {"closed_pids": [], "new_pid": None, "websocket": "ws"}
        ),
    )
    identity_checks: list[dict[str, Any]] = []
    monkeypatch.setattr(
        adapter, "verify_uploader_identity",
        lambda root, config_override=None: (
            lifecycle_order.append("identity_recheck")
            or identity_checks.append({"root": root, "config_override": config_override})
            or {
                "verified": True,
                "account_name": "成核生长",
                "account_id": "test-account-id",
                "reason": "identity_confirmed_on_platform_home",
            }
        ),
    )
    monkeypatch.setattr(
        adapter, "_select_video_file_once",
        lambda page, sel, path: {"locator_selector": "video_file_input", "matches": 1},
    )
    monkeypatch.setattr(cu, "_wait_upload_ready", lambda page, sel, **kwargs: None)
    monkeypatch.setattr(cu, "_fill_field", lambda page, sel, key, value: filled.append((key, value)))
    monkeypatch.setattr(adapter, "_wait_for_form_ready", lambda *_a, **_k: None)
    monkeypatch.setattr(cu, "_click_draft_save_by_browser_mouse_once", lambda *args, **kwargs: None)
    monkeypatch.setattr(cu, "_verify_new_draft_after_save", lambda *a, **kw: ({}, [TITLE + " row"], [], 1))
    monkeypatch.setattr(cu, "_finalize_draft_verification", lambda job, path, **kw: job.update({
        "state": "DRAFT_SAVED", "verified_draft": {"title": TITLE, "row_text": TITLE + " row"},
    }))

    result = upload_micro_visual_run(tmp_path, run_dir, _evidence())
    assert result["state"] == "DRAFT_SAVED"
    assert filled == [("title_input", TITLE), ("description_input", TITLE)]
    assert set_video_calls == []  # existing uploaded video was reused
    assert result["verified_draft"]["title"] == TITLE
    assert len(identity_checks) == 1
    assert identity_checks[0]["config_override"] == uploader_override
    assert lifecycle_order == ["identity_recheck", "reuse_existing_session"]
