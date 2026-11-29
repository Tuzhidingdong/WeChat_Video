"""Adapter page-selection and fresh save-button checks (mocked, no browser)."""
from __future__ import annotations

from typing import Any

import pytest

from wechat_video.micro_visual_upload_adapter import (
    BLOCKED_DRAFT_UPLOAD_ADAPTER,
    MicroVisualUploadError,
    _assert_save_button_ready,
    _find_existing_uploaded_create_page,
)

CREATE_URL = "https://channels.weixin.qq.com/micro/content/post/create"
TITLE = "复合胶束在乳液界面横向铺展"


class _Frame:
    def __init__(self, text: str, videos: int = 0, titles: list[str] | None = None):
        self.url = CREATE_URL
        self.text = text
        self.videos = videos
        self.titles = titles or []

    def evaluate(self, script: str) -> dict[str, Any]:
        return {"text": self.text, "videos": self.videos, "titles": self.titles}


class _Page:
    def __init__(self, frames: list[_Frame] | None = None, name: str = "create"):
        self.url = "https://channels.weixin.qq.com/platform/post/create"
        self.frames = frames or []
        self.name = name


class _Ctx:
    def __init__(self, pages: list[_Page]):
        self.pages = pages


def _empty_frame() -> _Frame:
    return _Frame("视频管理/发表动态\n视频描述\n短标题\n保存草稿")


def _uploaded_frame(title: str = TITLE) -> _Frame:
    return _Frame(
        f"{title}\n转发\n赞\n评论\n封面预览\n视频描述\n保存草稿",
        videos=0,
        titles=[title],
    )


def test_empty_page_first_uploaded_page_second() -> None:
    empty = _Page([_empty_frame()], "empty")
    uploaded = _Page([_uploaded_frame()], "uploaded")
    found = _find_existing_uploaded_create_page(_Ctx([empty, uploaded]), TITLE)
    assert found is uploaded


def test_uploaded_page_first_empty_page_second() -> None:
    uploaded = _Page([_uploaded_frame()], "uploaded")
    empty = _Page([_empty_frame()], "empty")
    found = _find_existing_uploaded_create_page(_Ctx([uploaded, empty]), TITLE)
    assert found is uploaded


def test_only_empty_pages_are_not_accepted() -> None:
    empty = _Page([_empty_frame()], "empty")
    assert _find_existing_uploaded_create_page(_Ctx([empty]), TITLE) is None


def test_ambiguous_uploaded_pages_fail_closed() -> None:
    first = _Page([_uploaded_frame()], "first")
    second = _Page([_uploaded_frame()], "second")
    with pytest.raises(MicroVisualUploadError) as exc:
        _find_existing_uploaded_create_page(_Ctx([first, second]), TITLE)
    assert exc.value.state == BLOCKED_DRAFT_UPLOAD_ADAPTER
    assert "ambiguous" in str(exc.value)


def test_title_mismatch_is_not_treated_as_current_job_page() -> None:
    uploaded = _Page([_uploaded_frame("另一个标题的已上传视频")], "other-job")
    assert _find_existing_uploaded_create_page(_Ctx([uploaded]), TITLE) is None


def test_save_button_check_uses_fresh_locator_on_target_page(monkeypatch) -> None:
    import wechat_video.channels_uploader as cu

    target = _Page([_uploaded_frame()], "target")
    seen: list[Any] = []

    def fake_button(page: Any, selectors: dict[str, Any]) -> dict[str, Any]:
        seen.append(page)
        return {"enabled": True, "state": {"className": "weui-desktop-btn"}}

    monkeypatch.setattr(cu, "_draft_save_button_with_info", fake_button)
    _assert_save_button_ready(target, {}, TITLE)
    assert seen == [target]


def test_redrawn_button_uses_current_state_not_stale_element(monkeypatch) -> None:
    import wechat_video.channels_uploader as cu

    target = _Page([_uploaded_frame()], "target")
    states = [
        {"enabled": False, "state": {"className": "weui-desktop-btn_disabled"}},
        {"enabled": True, "state": {"className": "weui-desktop-btn"}},
    ]
    monkeypatch.setattr(cu, "_draft_save_button_with_info", lambda page, sel: states.pop(0))
    with pytest.raises(MicroVisualUploadError):
        _assert_save_button_ready(target, {}, TITLE)
    _assert_save_button_ready(target, {}, TITLE)  # fresh locator sees the redrawn button


def test_real_disabled_button_stays_blocked(monkeypatch) -> None:
    import wechat_video.channels_uploader as cu

    target = _Page([_uploaded_frame()], "target")
    monkeypatch.setattr(cu, "_draft_save_button_with_info", lambda page, sel: {
        "enabled": False,
        "state": {"className": "weui-desktop-btn_disabled", "disabled": ""},
    })
    with pytest.raises(MicroVisualUploadError) as exc:
        _assert_save_button_ready(target, {}, TITLE)
    assert exc.value.state == BLOCKED_DRAFT_UPLOAD_ADAPTER


def test_aria_disabled_and_pointer_events_stay_blocked(monkeypatch) -> None:
    import wechat_video.channels_uploader as cu

    target = _Page([_uploaded_frame()], "target")
    monkeypatch.setattr(cu, "_draft_save_button_with_info", lambda page, sel: {
        "enabled": True,
        "state": {"ariaDisabled": "true", "pointerEvents": "none"},
    })
    with pytest.raises(MicroVisualUploadError):
        _assert_save_button_ready(target, {}, TITLE)
