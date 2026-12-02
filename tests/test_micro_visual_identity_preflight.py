"""Focused tests for the two-step Channels identity preflight."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from wechat_video import channels_uploader as cu
from wechat_video import micro_visual_upload_adapter as adapter

HOME = "https://channels.weixin.qq.com/platform"
CREATE = "https://channels.weixin.qq.com/platform/post/create"
LOGIN = "https://channels.weixin.qq.com/login.html"
NAME = "成核生长"
CHANNELS_ID = "TEST_ACCOUNT_ID_REDACTED"


class _Frame:
    def __init__(self, page: "_Page") -> None:
        self.page = page

    def evaluate(self, _expression: str) -> str:
        return self.page.text_for_url()


class _Page:
    def __init__(self, home_text: str, create_text: str) -> None:
        self.home_text = home_text
        self.create_text = create_text
        self.url = ""
        self.goto_calls: list[str] = []
        self.closed = False
        self.frames = [_Frame(self)]

    def goto(self, url: str, **_kwargs: Any) -> None:
        self.url = url
        self.goto_calls.append(url)

    def text_for_url(self) -> str:
        if self.url.rstrip("/").endswith("/platform"):
            return self.home_text
        if self.url == CREATE:
            return self.create_text
        return ""

    def wait_for_timeout(self, _ms: int) -> None:
        return None

    def close(self) -> None:
        self.closed = True


class _Context:
    def __init__(self, page: _Page) -> None:
        self.page = page
        self.new_page_calls = 0

    def new_page(self) -> _Page:
        self.new_page_calls += 1
        return self.page


class _PW:
    def stop(self) -> None:
        return None


def _install(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    home_text: str,
    create_text: str,
    *,
    home_url: str = HOME,
    hint: bool = False,
) -> tuple[_Page, _Context, list[str]]:
    page = _Page(home_text, create_text)
    context = _Context(page)
    calls: list[str] = []
    config = {
        "account_name": NAME, "account_id": CHANNELS_ID,
        "platform_url": HOME, "create_url": CREATE,
        "ui_ready_timeout_seconds": 15,
    }
    profile_dir = tmp_path / "authenticated-profile"
    session_file = tmp_path / "authenticated-session.json"
    profile_dir.mkdir(parents=True, exist_ok=True)
    session_file.write_text("{}", encoding="utf-8")
    config_override = {
        "edge_profile_dir": str(profile_dir),
        "session_file": str(session_file),
        "reuse_existing_only": True,
    }

    def fake_load(_root: Path):
        return config, {}

    def fake_read_json(_path: Path):
        return {"headless": False}

    def fake_validate_existing(
        _root: Path,
        effective_config: dict[str, Any],
        saved_session: Path,
        saved_profile: Path,
        *,
        expected_headless: bool,
    ):
        # Model a valid, already-running browser session. The test exercises
        # the real reuse-only resolver and identity checks, not launch fallback.
        assert effective_config["reuse_existing_only"] is True
        assert saved_session == session_file
        assert saved_profile == profile_dir.resolve()
        assert expected_headless is False
        calls.append("session:" + str(effective_config["platform_url"]))
        return {"edge_pid": 4242}, "ws"

    def fake_connect(_ws: Any):
        return _PW(), object(), context

    monkeypatch.setattr(adapter.cu, "_load_config", fake_load)
    monkeypatch.setattr(adapter.cu, "_read_json", fake_read_json)
    monkeypatch.setattr(adapter.cu, "_validate_existing_session", fake_validate_existing)
    monkeypatch.setattr(
        adapter.cu, "ensure_edge_session",
        lambda *_a, **_k: pytest.fail("identity preflight must never launch a new Edge window"),
    )
    monkeypatch.setattr(adapter.cu, "_connect_playwright", fake_connect)
    monkeypatch.setattr(adapter.cu, "_login_required_hint", lambda _p: hint)
    counter = {"n": 0}

    def monotonic() -> float:
        counter["n"] += 1
        return float(counter["n"])

    monkeypatch.setattr(adapter.time, "monotonic", monotonic)
    if home_url != HOME:
        # Simulate a redirect to the login page by overriding goto target for home.
        original_goto = page.goto

        def redirected(url: str, **kwargs: Any) -> None:
            original_goto(home_url if url == HOME else url, **kwargs)

        page.goto = redirected  # type: ignore[method-assign]
    return page, context, calls


def _run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **kwargs: Any):
    page, context, calls = _install(tmp_path, monkeypatch, **kwargs)
    result = adapter.verify_uploader_identity(
        tmp_path,
        config_override={
            "edge_profile_dir": str(tmp_path / "authenticated-profile"),
            "session_file": str(tmp_path / "authenticated-session.json"),
            "reuse_existing_only": True,
        },
    )
    return result, page, context, calls


def test_home_name_and_id_match_create_has_no_account_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    result, page, context, calls = _run(
        tmp_path, monkeypatch,
        home_text=f"视频号助手\n{NAME}\n视频号ID:{CHANNELS_ID}\n",
        create_text="视频描述\n短标题\n保存草稿",
    )
    assert result["verified"] is True
    assert result["identity_source"] == "platform_home"
    assert result["visible_account_name"] is True
    assert result["visible_account_id"] is True
    assert result["account_id"] == CHANNELS_ID
    assert page.goto_calls == [HOME, CREATE]
    assert context.new_page_calls == 1
    assert calls == ["session:" + HOME]
    assert "成核生长" not in page.create_text


def test_home_name_mismatch_blocks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    result, page, *_ = _run(
        tmp_path, monkeypatch,
        home_text=f"其他账号\n视频号ID:{CHANNELS_ID}", create_text="短标题",
    )
    assert result["verified"] is False
    assert result["reason"] == "home_identity_not_confirmed"
    assert page.goto_calls == [HOME]


def test_home_id_mismatch_blocks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    result, page, *_ = _run(
        tmp_path, monkeypatch,
        home_text=f"{NAME}\n视频号ID:other-id", create_text="短标题",
    )
    assert result["verified"] is False
    assert result["reason"] == "home_identity_not_confirmed"
    assert page.goto_calls == [HOME]


@pytest.mark.parametrize(
    "home_url",
    [
        "http://channels.weixin.qq.com/platform",
        "https://channels.weixin.qq.com.evil.example/platform",
        "https://evil.example/platform",
    ],
)
def test_home_identity_is_rejected_outside_exact_official_https_origin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, home_url: str,
) -> None:
    result, page, *_ = _run(
        tmp_path, monkeypatch,
        home_text=f"{NAME}\n视频号ID:{CHANNELS_ID}",
        create_text="视频描述\n短标题\n保存草稿",
        home_url=home_url,
    )
    assert result["verified"] is False
    assert result["reason"] == "home_identity_not_confirmed"
    assert page.goto_calls == [home_url]


def test_home_redirect_to_login_blocks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    result, page, *_ = _run(
        tmp_path, monkeypatch, home_text="扫码登录", create_text="短标题",
        home_url=LOGIN, hint=True,
    )
    assert result["verified"] is False
    assert result["login_required"] is True
    assert result["reason"] == "home_identity_not_confirmed"


def test_create_page_failure_blocks_after_home_success(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    result, page, *_ = _run(
        tmp_path, monkeypatch,
        home_text=f"{NAME}\n{CHANNELS_ID}", create_text="",
    )
    assert result["verified"] is False
    assert result["reason"] == "create_page_not_ready"
    assert page.goto_calls == [HOME, CREATE]


def test_missing_config_id_blocks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    page, context, _ = _install(
        tmp_path, monkeypatch, f"{NAME}\n{CHANNELS_ID}", "短标题"
    )

    def no_id(_root: Path):
        return {"account_name": NAME, "platform_url": HOME, "create_url": CREATE}, {}

    monkeypatch.setattr(adapter.cu, "_load_config", no_id)
    result = adapter.verify_uploader_identity(
        tmp_path,
        config_override={
            "edge_profile_dir": str(tmp_path / "authenticated-profile"),
            "session_file": str(tmp_path / "authenticated-session.json"),
            "reuse_existing_only": True,
        },
    )
    assert result["verified"] is False
    assert result["reason"] == "account_identity_not_configured"
    assert context.new_page_calls == 0
    assert page.goto_calls == []
