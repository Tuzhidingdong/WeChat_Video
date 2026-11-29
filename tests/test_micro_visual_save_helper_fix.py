"""Regression tests for the Job-bound save-helper disabled-looking false rejection.

All tests are fully mocked: no browser, no upload and no real Channels request.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from wechat_video import channels_uploader as cu

CREATE = "https://channels.weixin.qq.com/micro/content/post/create"


class _Element:
    def __init__(self, *, text="保存草稿", cls="weui-desktop-btn weui-desktop-btn_default",
                 attrs=None, enabled=True):
        self.text = text
        self.attrs = dict(attrs or {})
        self.attrs.setdefault("class", cls)
        self.enabled = enabled
        self.hit_count = 0

    def is_visible(self):
        return True

    def is_enabled(self):
        return self.enabled

    def get_attribute(self, name):
        return self.attrs.get(name)

    def inner_text(self, timeout=None):
        return self.text

    def evaluate(self, expression, *args):
        if "scrollIntoView" in expression:
            self.hit_count += 1
            return None
        if "__CHANNELS_SAVE_READY__" in expression:
            cls = str(self.attrs.get("class") or "")
            node = {
                "className": cls,
                "disabledProperty": not self.enabled,
                "disabledAttribute": self.attrs.get("disabled"),
                "ariaDisabled": self.attrs.get("aria-disabled"),
                "pointerEvents": "auto", "cursor": "pointer",
                "visibility": "visible", "display": "inline-block", "opacity": "1",
            }
            return {
                "text": self.text, "className": cls,
                "disabledProperty": not self.enabled,
                "disabledAttribute": self.attrs.get("disabled"),
                "ariaDisabled": self.attrs.get("aria-disabled"),
                "pointerEvents": "auto", "cursor": "pointer",
                "visibility": "visible", "display": "inline-block", "opacity": "1",
                "rect": {"x": 100, "y": 100, "w": 120, "h": 40},
                "connected": True, "preview": True, "uploading": False,
                "video_management": True, "short_titles": ["x"], "descriptions": ["x"],
                "chain": [node],
            }
        if "getBoundingClientRect" in expression and "getComputedStyle" in expression:
            return {
                "text": self.text,
                "className": str(self.attrs.get("class") or ""),
                "disabled": self.attrs.get("disabled"),
                "ariaDisabled": self.attrs.get("aria-disabled"),
                "rect": {"x": 100, "y": 100, "w": 120, "h": 40},
                "pointerEvents": "auto",
                "cursor": "pointer",
                "opacity": "1",
                "visibility": "visible",
                "connected": True,
            }
        if "getBoundingClientRect" in expression:
            return {"x": 100, "y": 100, "w": 120, "h": 40}
        raise NotImplementedError(expression)

    def bounding_box(self):
        return {"x": 100, "y": 100, "width": 120, "height": 40}


class _Frame:
    def __init__(self, url, buttons=None):
        self.url = url
        self.buttons = list(buttons or [])

    def _candidates(self, payload):
        exact = payload.get("exact_text")
        return [
            item for item in self.buttons
            if exact is None or item.text == exact
        ]

    def evaluate(self, expression, *args):
        if "__CHANNELS_VISIBLE_ELEMENT_SCAN__" in expression:
            payload = args[0] or {}
            candidates = self._candidates(payload)
            return {
                "match_count": len(candidates),
                "items": [
                    {
                        "visible_index": index,
                        "text": item.text,
                        "attributes": dict(item.attrs),
                        "outer_html": f"<button>{item.text}</button>",
                        "rect": {"x": 100, "y": 100, "w": 120, "h": 40},
                        "disabled": not item.enabled,
                    }
                    for index, item in enumerate(candidates[:32])
                ],
            }
        if "elementFromPoint" in expression:
            return {
                "hitTag": "button",
                "hitClass": "weui-desktop-btn",
                "buttonText": "保存草稿",
                "buttonClass": "weui-desktop-btn",
                "buttonOuterHTML": "<button>保存草稿</button>",
            }
        if expression.strip() == "() => ({w: innerWidth, h: innerHeight})":
            return {"w": 1920, "h": 1080}
        raise NotImplementedError(expression)

    def evaluate_handle(self, expression, *args):
        if "__CHANNELS_VISIBLE_ELEMENT_HANDLE__" in expression:
            payload = args[0] or {}
            candidates = self._candidates(payload)
            index = int(payload.get("visible_index", -1))
            element = candidates[index] if 0 <= index < len(candidates) else None
            return SimpleNamespace(as_element=lambda: element)
        raise NotImplementedError(expression)


class _Mouse:
    def __init__(self):
        self.clicks = []

    def click(self, x, y, **kwargs):
        self.clicks.append((x, y))


class _Page:
    def __init__(self, buttons=None, *, on_wait=None, url="https://channels.weixin.qq.com/platform/post/create"):
        self.url = url
        self.form_frame = _Frame(CREATE, buttons if buttons is not None else [_Element()])
        self.frames = [_Frame("https://channels.weixin.qq.com/platform/post/create"), self.form_frame]
        self.main_frame = self.frames[0]
        self.mouse = _Mouse()
        self.wait_calls = []
        self.on_wait = on_wait
        self.context = SimpleNamespace(pages=[])

    def evaluate(self, expression, *args):
        if expression.strip() == "() => ({w: innerWidth, h: innerHeight})":
            return {"w": 1920, "h": 1080}
        raise NotImplementedError(expression)

    def is_closed(self):
        return False

    def wait_for_timeout(self, milliseconds):
        self.wait_calls.append(milliseconds)
        if self.on_wait is not None:
            self.on_wait(milliseconds)


def _selectors():
    return {"draft_save_button_text": ["存草稿", "保存草稿"],
            "creator_form_frame_path": "/micro/content/post/create"}


def _click(page, *, expected_page=True, monkeypatch=None):
    if monkeypatch is not None:
        monkeypatch.setattr(cu, "_save_job", lambda *_a, **_k: None)
    job = {"state": "PREPARED"}
    kwargs = {"expected_page": page if expected_page else None}
    cu._click_draft_save_by_browser_mouse_once(
        page, _selectors(), job, SimpleNamespace(), **kwargs
    )
    return job


def test_correct_page_enabled_button_is_clicked_once_with_diagnostics(monkeypatch):
    page = _Page()
    job = _click(page, monkeypatch=monkeypatch)
    assert len(page.mouse.clicks) == 1
    assert job["state"] == "SAVE_REQUESTED"
    diag = job["save_button_state_diagnostics"]
    assert diag["blockers"] == []
    assert diag["target"]["frame_url"] == CREATE
    assert diag["state"]["className"] == "weui-desktop-btn weui-desktop-btn_default"
    assert diag["state"]["preview"] is True
    assert diag["state"]["short_titles"] == ["x"]


def test_blank_page_disabled_button_does_not_interfere(monkeypatch):
    good = _Page()
    blank = _Page([_Element(cls="weui-desktop-btn weui-desktop-btn_disabled")])
    blank.context.pages = [good, blank]
    job = _click(good, monkeypatch=monkeypatch)
    assert len(good.mouse.clicks) == 1
    assert blank.mouse.clicks == []
    assert job["save_button_state_diagnostics"]["state"]["className"] == (
        "weui-desktop-btn weui-desktop-btn_default"
    )


def test_helper_does_not_select_other_context_page(monkeypatch):
    good = _Page()
    other = _Page()
    good.context.pages = [other, good]
    _click(good, monkeypatch=monkeypatch)
    assert len(good.mouse.clicks) == 1
    assert other.mouse.clicks == []


def test_helper_refuses_foreign_page_object(monkeypatch):
    page = _Page()
    other = _Page()
    monkeypatch.setattr(cu, "_save_job", lambda *_a, **_k: None)
    job = {"state": "PREPARED"}
    with pytest.raises(cu.UploadBlockedError, match="different from the Job-bound Page"):
        cu._click_draft_save_by_browser_mouse_once(
            page, _selectors(), job, SimpleNamespace(), expected_page=other
        )
    assert page.mouse.clicks == []
    diag = job["save_button_rejection_diagnostics"]
    assert diag["same_page_object"] is False
    assert diag["target_page_id"] == id(page)
    assert diag["expected_page_id"] == id(other)


def test_real_disabled_button_blocks_with_rejection_evidence(monkeypatch):
    page = _Page([_Element(enabled=False)])
    monkeypatch.setattr(cu, "_save_job", lambda *_a, **_k: None)
    job = {"state": "PREPARED"}
    with pytest.raises(cu.UploadBlockedError, match="readiness timed out"):
        cu._click_draft_save_by_browser_mouse_once(
            page, _selectors(), job, SimpleNamespace(), expected_page=page
        )
    assert page.mouse.clicks == []
    diag = job["save_button_rejection_diagnostics"]
    assert "playwright_not_enabled" in diag["blockers"]
    assert diag["last_state"]["disabledProperty"] is True


def test_aria_disabled_blocks_even_when_playwright_enabled(monkeypatch):
    page = _Page([_Element(attrs={"aria-disabled": "true"})])
    monkeypatch.setattr(cu, "_save_job", lambda *_a, **_k: None)
    job = {"state": "PREPARED"}
    with pytest.raises(cu.UploadBlockedError, match="aria_disabled"):
        cu._click_draft_save_by_browser_mouse_once(
            page, _selectors(), job, SimpleNamespace(), expected_page=page
        )
    assert page.mouse.clicks == []


def test_transient_disabled_then_enabled_is_allowed_within_bounded_wait(monkeypatch):
    button = _Element(enabled=False)

    def flip(_ms):
        # The helper waits 400ms after scrollIntoView; recover only after the
        # first bounded recheck has observed the disabled state.
        if len(page.wait_calls) >= 2:
            button.enabled = True

    page = _Page([button], on_wait=flip)
    job = _click(page, monkeypatch=monkeypatch)
    assert len(page.mouse.clicks) == 1
    assert page.wait_calls == [400, 500]


def test_dom_redraw_reacquires_fresh_button(monkeypatch):
    old = _Element(enabled=False)
    new = _Element(enabled=True)

    def redraw(_ms):
        if len(page.wait_calls) >= 2:
            page.form_frame.buttons = [new]

    page = _Page([old], on_wait=redraw)
    job = _click(page, monkeypatch=monkeypatch)
    assert len(page.mouse.clicks) == 1
    assert job["save_button_state_diagnostics"]["blockers"] == []


def test_multiple_buttons_are_refused_without_click(monkeypatch):
    page = _Page([_Element(), _Element()])
    monkeypatch.setattr(cu, "_save_job", lambda *_a, **_k: None)
    job = {"state": "PREPARED"}
    with pytest.raises(cu.UploadBlockedError, match="More than one"):
        cu._click_draft_save_by_browser_mouse_once(
            page, _selectors(), job, SimpleNamespace(), expected_page=page
        )
    assert page.mouse.clicks == []


def test_always_unavailable_stops_after_bounded_rechecks(monkeypatch):
    page = _Page([_Element(enabled=False)])
    monkeypatch.setattr(cu, "_save_job", lambda *_a, **_k: None)
    job = {"state": "PREPARED"}
    with pytest.raises(cu.UploadBlockedError, match="readiness timed out"):
        cu._click_draft_save_by_browser_mouse_once(
            page, _selectors(), job, SimpleNamespace(), expected_page=page
        )
    assert page.mouse.clicks == []
    assert "playwright_not_enabled" in job["save_button_rejection_diagnostics"]["blockers"]


def test_legacy_caller_without_expected_page_keeps_class_block(monkeypatch):
    page = _Page([_Element(cls="weui-desktop-btn weui-desktop-btn_disabled")])
    monkeypatch.setattr(cu, "_save_job", lambda *_a, **_k: None)
    job = {"state": "PREPARED"}

    monkeypatch.setattr(
        cu, "_wait_for_stable_save_button",
        lambda _page, _sel: ({
            "handle": page.form_frame.buttons[0],
            "enabled": True,
            "attributes": page.form_frame.buttons[0].attrs,
        }, {"className": "weui-desktop-btn weui-desktop-btn_disabled"}),
    )
    with pytest.raises(cu.UploadBlockedError, match="disabled-looking"):
        cu._click_draft_save_by_browser_mouse_once(
            page, _selectors(), job, SimpleNamespace()
        )
    assert page.mouse.clicks == []
