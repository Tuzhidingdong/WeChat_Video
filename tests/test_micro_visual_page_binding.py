"""End-to-end Page identity tests for the third-task upload adapter (mocked)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from wechat_video import channels_uploader as cu
from wechat_video import micro_visual_upload_adapter as adapter

FORM = "https://channels.weixin.qq.com/micro/content/post/create"
TITLE = "复合胶束在乳液界面横向铺展"


class _Frame:
    def __init__(self, url: str):
        self.url = url


class _Page:
    def __init__(self, name: str, *, form: bool = True):
        self.name = name
        self.closed = False
        self.frames = [
            _Frame("https://channels.weixin.qq.com/platform/post/create"),
            *([_Frame(FORM)] if form else []),
        ]

    def is_closed(self) -> bool:
        return self.closed


class _Ctx:
    def __init__(self, pages: list[_Page] | None = None):
        self.pages = list(pages or [])
        self.listeners: list[Any] = []

    def new_page(self) -> _Page:
        page = _Page(f"page-{len(self.pages) + 1}")
        self.pages.append(page)
        return page

    def on(self, event: str, handler: Any) -> None:
        if event == "page":
            self.listeners.append(handler)

    def off(self, event: str, handler: Any) -> None:
        if handler in self.listeners:
            self.listeners.remove(handler)

    def emit_page(self, page: _Page) -> None:
        for handler in list(self.listeners):
            handler(page)


def _evidence() -> dict[str, Any]:
    return {
        "article_id": "100000884_0",
        "source_article_sha256": "a" * 64,
        "draft_title": TITLE,
        "selected_sentence": TITLE,
        "draft_title_sha256": "b" * 64,
        "selected_sentence_sha256": "b" * 64,
        "claim_ids": ["C1"],
        "source_excerpt": "证据摘录",
    }


def _patch_common(monkeypatch, calls: dict[str, Any], context: _Ctx, *, finder_page: _Page | None,
                  open_creates_popup: bool = False) -> None:
    config = {
        "account_name": "成核生长", "title_min_chars": 6, "title_max_chars": 16,
        "description_max_chars": 1000,
        "create_url": "https://channels.weixin.qq.com/platform/post/create",
        "upload_timeout_seconds": 5,
        "jobs_dir": "runtime/upload_jobs",
    }
    monkeypatch.setattr(cu, "_load_config", lambda root: (config, {}))
    monkeypatch.setattr(cu, "_resolve_upload_job_identity", lambda root, cfg, sid: (sid, 1))
    monkeypatch.setattr(cu, "_save_job", lambda path, record: None)
    monkeypatch.setattr(cu, "_write_json_atomic", lambda path, value: None)
    monkeypatch.setattr(cu, "ensure_edge_session", lambda root, **kw: ({}, "ws"))
    monkeypatch.setattr(cu, "_connect_playwright", lambda ws: (
        type("PW", (), {"stop": lambda self: None})(), object(), context
    ))
    monkeypatch.setattr(adapter, "restart_upload_browser", lambda root, cfg, override: {
        "closed_pids": [], "new_pid": None, "websocket": "ws",
    })
    monkeypatch.setattr(adapter, "_find_existing_draft_page", lambda ctx: None)
    monkeypatch.setattr(cu, "_open_draft_list_view", lambda page, cfg, sel: None)
    monkeypatch.setattr(cu, "_draft_snapshot", lambda page, sel: {"entries": []})
    monkeypatch.setattr(cu, "_matching_draft_entries", lambda snap, title, sel: [])

    def find(context_arg, title):
        calls["finder"] = finder_page
        return finder_page

    monkeypatch.setattr(adapter, "_find_existing_uploaded_create_page", find)

    def open_create(page, cfg, sel):
        calls["opened"] = page
        if open_creates_popup:
            page.frames = [_Frame("https://channels.weixin.qq.com/platform/post/create")]
            popup = _Page("popup-creator")
            context.emit_page(popup)
            calls["popup"] = popup

    monkeypatch.setattr(cu, "_open_create_view", open_create)

    def record_page(name):
        def wrapper(page, *args, **kwargs):
            calls[name] = page
            return None
        return wrapper

    monkeypatch.setattr(cu, "_fill_field", record_page("fill"))
    monkeypatch.setattr(adapter, "_wait_for_form_ready", lambda *_a, **_k: None)
    monkeypatch.setattr(cu, "_wait_upload_ready", record_page("wait"))
    monkeypatch.setattr(cu, "_click_draft_save_by_browser_mouse_once", record_page("click"))

    def file_locator(page, sel):
        calls["file_select"] = page
        locator = type("Loc", (), {
            "count": lambda self: 1,
            "first": property(lambda self: self),
            "evaluate": lambda self, script: {"type": "file", "accept": "video/*", "multiple": False},
            "set_input_files": lambda self, path, **kw: None,
        })()
        return locator

    monkeypatch.setattr(cu, "_video_file_input_locator", file_locator)
    monkeypatch.setattr(adapter, "_select_video_file_once", lambda page, sel, path: (
        calls.__setitem__("file_select", page) or {"matches": 1}
    ))

    def save_info(page, sel):
        calls["save_info"] = page
        return {"enabled": True, "state": {}}

    monkeypatch.setattr(cu, "_draft_save_button_with_info", save_info)
    monkeypatch.setattr(cu, "_verify_new_draft_after_save", lambda *a, **kw: ({}, [TITLE + " row"], [], 1))
    monkeypatch.setattr(cu, "_finalize_draft_verification", lambda job, path, **kw: job.update({
        "state": "DRAFT_SAVED", "verified_draft": {"title": TITLE, "row_text": TITLE + " row"},
    }))


def _run(tmp_path: Path, context: _Ctx, calls: dict[str, Any], *, reuse: bool = True,
         lifecycle: bool = False) -> dict[str, Any]:
    run_dir = tmp_path / "outputs" / "micro-job"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "final.mp4").write_bytes(b"x" * 200_000)
    return adapter.upload_micro_visual_run(
        tmp_path, run_dir, _evidence(), source_run_id="micro-job",
        reuse_existing_page=reuse, restart_browser=lifecycle,
    )


@pytest.mark.parametrize("order", [("blank", "uploaded"), ("uploaded", "blank")])
def test_blank_and_uploaded_pages_keep_bound_target(tmp_path: Path, monkeypatch, order) -> None:
    blank = _Page("blank-form", form=True)
    uploaded = _Page("uploaded-video")
    pages = [blank, uploaded] if order[0] == "blank" else [uploaded, blank]
    context = _Ctx(pages)
    calls: dict[str, Any] = {}
    _patch_common(monkeypatch, calls, context, finder_page=uploaded)
    result = _run(tmp_path, context, calls)
    assert result["state"] == "DRAFT_SAVED"
    for stage in ("fill", "wait", "save_info", "click"):
        assert calls[stage] is uploaded


def test_same_title_pages_still_use_bound_target(tmp_path: Path, monkeypatch) -> None:
    blank = _Page("blank-form")
    uploaded = _Page("uploaded-video")
    context = _Ctx([blank, uploaded])
    calls: dict[str, Any] = {}
    _patch_common(monkeypatch, calls, context, finder_page=uploaded)
    _run(tmp_path, context, calls)
    assert calls["click"] is uploaded
    assert calls["click"] is not blank


def test_popup_is_captured_and_bound(tmp_path: Path, monkeypatch) -> None:
    context = _Ctx([])
    calls: dict[str, Any] = {}
    _patch_common(monkeypatch, calls, context, finder_page=None, open_creates_popup=True)
    _run(tmp_path, context, calls, reuse=False)
    assert calls["popup"] is calls["click"]
    assert calls["click"] is not calls["opened"]


def test_target_page_closed_fails_closed(tmp_path: Path, monkeypatch) -> None:
    uploaded = _Page("uploaded-video")
    context = _Ctx([uploaded])
    calls: dict[str, Any] = {}
    _patch_common(monkeypatch, calls, context, finder_page=uploaded)
    original_wait = cu._wait_upload_ready

    def close_after_wait(page, *args, **kwargs):
        original_wait(page, *args, **kwargs)
        page.closed = True

    monkeypatch.setattr(cu, "_wait_upload_ready", close_after_wait)
    with pytest.raises(adapter.MicroVisualUploadError):
        _run(tmp_path, context, calls)
    assert "click" not in calls


def test_real_disabled_button_blocks_click(tmp_path: Path, monkeypatch) -> None:
    uploaded = _Page("uploaded-video")
    context = _Ctx([uploaded])
    calls: dict[str, Any] = {}
    _patch_common(monkeypatch, calls, context, finder_page=uploaded)
    monkeypatch.setattr(cu, "_draft_save_button_with_info", lambda page, sel: {
        "enabled": False, "state": {"className": "weui-desktop-btn_disabled"},
    })
    with pytest.raises(adapter.MicroVisualUploadError):
        _run(tmp_path, context, calls)
    assert "click" not in calls


def test_browser_restart_rebinds_new_page_without_reuse(tmp_path: Path, monkeypatch) -> None:
    old = _Page("old-page")
    context = _Ctx([old])
    calls: dict[str, Any] = {}
    _patch_common(monkeypatch, calls, context, finder_page=old)

    def lifecycle_with_restart(root, cfg, override):
        return {"closed_pids": [1, 2], "new_pid": 3, "websocket": "ws"}

    monkeypatch.setattr(adapter, "restart_upload_browser", lifecycle_with_restart)
    _run(tmp_path, context, calls, reuse=True, lifecycle=True)
    assert "finder" not in calls  # helper exists but must not be used on restart path
    assert calls["click"] is not old
    assert calls["click"] in context.pages
    assert calls["click"] is not context.pages[-1]  # draft page, not the creator page
