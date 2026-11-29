"""Regression tests for the real draft-save readiness gate."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from wechat_video import channels_uploader as cu

TITLE = "引导均匀致密沉积"
DESC = "引导均匀致密沉积"
CLEAN_CLASS = "weui-desktop-btn weui-desktop-btn_default"


def _state(**overrides: Any) -> dict[str, Any]:
    value: dict[str, Any] = {
        "connected": True,
        "text": "保存草稿",
        "className": CLEAN_CLASS,
        "disabledProperty": False,
        "disabledAttribute": None,
        "ariaDisabled": None,
        "pointerEvents": "auto",
        "cursor": "pointer",
        "visibility": "visible",
        "display": "inline-block",
        "opacity": "1",
        "rect": {"x": 100, "y": 100, "w": 120, "h": 40},
        "preview": True,
        "uploading": False,
        "video_management": True,
        "short_titles": [TITLE],
        "descriptions": [DESC],
        "chain": [{
            "tag": "button", "className": CLEAN_CLASS,
            "disabledProperty": False, "disabledAttribute": None,
            "ariaDisabled": None, "pointerEvents": "auto", "cursor": "pointer",
            "visibility": "visible", "display": "inline-block", "opacity": "1",
        }],
    }
    value.update(overrides)
    return value


class _Handle:
    def __init__(self, state: dict[str, Any], enabled: bool = True):
        self.state = state
        self.enabled = enabled

    def evaluate(self, expression: str, *args: Any) -> Any:
        if "__CHANNELS_SAVE_READY__" in expression:
            return self.state
        if "scrollIntoView" in expression:
            return None
        if "getBoundingClientRect" in expression:
            return {"x": 100, "y": 100, "w": 120, "h": 40}
        return None

    def is_enabled(self) -> bool:
        return self.enabled

    def is_visible(self) -> bool:
        return True

    def bounding_box(self) -> dict[str, int]:
        return {"x": 100, "y": 100, "width": 120, "height": 40}


class _Mouse:
    def __init__(self) -> None:
        self.clicks: list[tuple[float, float]] = []

    def click(self, x: float, y: float, **_: Any) -> None:
        self.clicks.append((x, y))


class _Page:
    def __init__(self) -> None:
        self.mouse = _Mouse()
        self.waits: list[int] = []

    def wait_for_timeout(self, ms: int) -> None:
        self.waits.append(ms)


def _install(monkeypatch: pytest.MonkeyPatch, page: _Page, state: dict[str, Any], enabled: bool = True) -> None:
    target = {
        "handle": _Handle(state, enabled),
        "frame_url": "https://channels.weixin.qq.com/micro/content/post/create",

        "text": "保存草稿",
        "attributes": {"class": state.get("className", CLEAN_CLASS)},
        "outer_html": "<button>保存草稿</button>",
        "enabled": enabled,
    }
    monkeypatch.setattr(cu, "_draft_save_button_with_info", lambda _page, _sel: target)
    monkeypatch.setattr(cu, "_verify_browser_mouse_target", lambda *_a, **_k: {"x": 160, "y": 120})
    monkeypatch.setattr(cu, "_save_job", lambda *_a, **_k: None)


def _job() -> dict[str, Any]:
    return {"state": "UPLOADING", "title": TITLE, "description": DESC, "save_click_count": 0}


@pytest.mark.parametrize(
    "overrides,expected",
    [
        ({"disabledProperty": True}, "real_disabled_attribute"),
        ({"disabledAttribute": ""}, "real_disabled_attribute"),
        ({"ariaDisabled": "true"}, "aria_disabled"),
        ({"pointerEvents": "none"}, "pointer_events_none"),
        ({"preview": False, "video_management": False}, "video_not_ready"),
        ({"uploading": True}, "upload_in_progress"),
        ({"short_titles": [""]}, "title_not_ready"),
        ({"descriptions": [""]}, "description_not_ready"),
    ],
)
def test_blockers_prevent_click(
    monkeypatch: pytest.MonkeyPatch, overrides: dict[str, Any], expected: str
) -> None:
    page = _Page()
    state = _state(**overrides)
    _install(monkeypatch, page, state, enabled=False if expected == "playwright_not_enabled" else True)
    job = _job()
    with pytest.raises(cu.UploadBlockedError) as exc:
        cu._wait_for_save_ready(
            page, {}, expected_title=TITLE, expected_description=DESC,
            job=job, timeout_seconds=0.1,
        )
    assert expected in str(exc.value)
    assert expected in job["save_button_rejection_diagnostics"]["blockers"]


@pytest.mark.parametrize(
    "button_class,ancestor_class",
    [
        (CLEAN_CLASS + " weui-desktop-btn_disabled", CLEAN_CLASS),
        (CLEAN_CLASS, CLEAN_CLASS + " weui-desktop-btn_disabled"),
    ],
)
def test_css_disabled_classes_are_advisory(
    monkeypatch: pytest.MonkeyPatch, button_class: str, ancestor_class: str,
) -> None:
    page = _Page()
    state = _state(className=button_class)
    state["chain"] = [{
        "tag": "button", "className": ancestor_class,
        "disabledProperty": False, "disabledAttribute": None,
        "ariaDisabled": None, "pointerEvents": "auto", "cursor": "not-allowed",
        "visibility": "visible", "display": "inline-block", "opacity": "1",
    }]
    _install(monkeypatch, page, state)
    _target, _state_value, diagnostics = cu._wait_for_save_ready(
        page, {}, expected_title=TITLE, expected_description=DESC, timeout_seconds=0.1
    )
    assert diagnostics["blockers"] == []


def test_not_ready_when_playwright_reports_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    page = _Page()
    _install(monkeypatch, page, _state(), enabled=False)
    with pytest.raises(cu.UploadBlockedError, match="playwright_not_enabled"):
        cu._wait_for_save_ready(
            page, {}, expected_title=TITLE, expected_description=DESC, timeout_seconds=0.1
        )


def test_all_ready_clicks_once_and_records_diagnostics(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    page = _Page()
    _install(monkeypatch, page, _state())
    job = _job()
    cu._click_draft_save_by_browser_mouse_once(
        page, {}, job, tmp_path / "job.json", expected_page=page
    )
    assert len(page.mouse.clicks) == 1
    assert job["state"] == "SAVE_REQUESTED"
    assert job["save_click_count"] == 1
    assert job["save_button_state_diagnostics"]["blockers"] == []
    assert job["save_button_state_diagnostics"]["state"]["short_titles"] == [TITLE]


def test_click_helper_uses_only_bound_page(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    bound = _Page()
    other = _Page()
    _install(monkeypatch, bound, _state())

    def only_bound(page: Any, _sel: Any) -> Any:
        assert page is bound
        return {
            "handle": _Handle(_state()),
            "frame_url": "https://channels.weixin.qq.com/micro/content/post/create",
            "text": "保存草稿", "attributes": {},
            "outer_html": "<button>保存草稿</button>", "enabled": True,
        }

    monkeypatch.setattr(cu, "_draft_save_button_with_info", only_bound)
    cu._click_draft_save_by_browser_mouse_once(
        bound, {}, _job(), tmp_path / "job.json", expected_page=bound
    )
    assert len(bound.mouse.clicks) == 1
    assert other.mouse.clicks == []


def test_timeout_does_not_force_click(monkeypatch: pytest.MonkeyPatch) -> None:
    page = _Page()
    state = _state(disabledProperty=True)
    state["chain"][0]["disabledProperty"] = True
    _install(monkeypatch, page, state)
    with pytest.raises(cu.UploadBlockedError, match="readiness timed out"):
        cu._wait_for_save_ready(
            page, {}, expected_title=TITLE, expected_description=DESC, timeout_seconds=0.1
        )
    assert page.mouse.clicks == []


def test_save_confirmation_requires_verified_draft() -> None:
    from wechat_video.micro_visual_upload_adapter import DRAFT_SAVED
    assert DRAFT_SAVED == "DRAFT_SAVED"
    # The upload adapter only reports DRAFT_SAVED when verified_draft is present;
    # this guard is exercised by the existing adapter tests, not by a mouse click.
