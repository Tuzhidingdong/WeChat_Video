from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from wechat_video import channels_uploader as cu
from wechat_video import micro_visual_browser as flow


def _flow_config(tmp_path: Path, *, headless: bool = False) -> dict[str, Any]:
    return {
        "flow_url": "https://labs.google/flow",
        "edge_profile_dir": "runtime/browser/Edge_Flow_Profile",
        "session_file": "runtime/browser/Edge_Flow_Session.json",
        "headless": headless,
        "minimize_window": True,
        "ui_ready_timeout_seconds": 1,
        "_upload_config": {
            "edge_profile_dir": "runtime/edge-profile",
            "session_file": "runtime/edge-session.json",
            "create_url": "https://channels.weixin.qq.com",
        },
        "selectors": {
            "flow_ready": '[role="textbox"][aria-label="What do you want to create?"]',
            "prompt_input": '[role="textbox"][aria-label="What do you want to create?"]',
            "generate_button": 'button[aria-label="Start generation"]',
        },
    }


def test_flow_profile_is_configured_to_start_minimized(tmp_path: Path) -> None:
    config = _flow_config(tmp_path)
    edge = flow.flow_edge_config(tmp_path, config)
    assert edge["headless"] is False
    assert edge["start_minimized"] is True
    assert edge["edge_profile_dir"] == config["edge_profile_dir"]
    assert edge["session_file"] == config["session_file"]


def test_flow_headless_mode_does_not_add_minimize_flag(tmp_path: Path) -> None:
    config = _flow_config(tmp_path, headless=True)
    edge = flow.flow_edge_config(tmp_path, config)
    assert edge["headless"] is True
    assert edge["start_minimized"] is False


def test_flow_existing_session_is_attached_without_launching_edge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = (tmp_path / "existing-flow-profile").resolve()
    session_path = tmp_path / "existing-flow-session.json"
    session_path.write_text("{}", encoding="utf-8")
    config = _flow_config(tmp_path)
    config.update({
        "reuse_existing_only": True,
        "_flow_profile": profile,
        "_flow_session_file": session_path,
    })
    calls: list[dict[str, Any]] = []

    monkeypatch.setattr(flow.cu, "_read_json", lambda _path: {"headless": False})
    monkeypatch.setattr(
        flow.cu,
        "_validate_existing_session",
        lambda root, cfg, saved_session, saved_profile, *, expected_headless: (
            calls.append({
                "root": root,
                "config": cfg,
                "session_path": saved_session,
                "profile": saved_profile,
                "expected_headless": expected_headless,
            }) or ({"edge_pid": 23748}, "ws://127.0.0.1:8811/devtools/browser/existing")
        ),
    )
    monkeypatch.setattr(
        flow.cu, "ensure_edge_session",
        lambda *_a, **_k: pytest.fail("must not launch or open a replacement Edge window"),
    )
    minimized: list[int] = []
    monkeypatch.setattr(
        flow, "_minimize_process_windows", lambda pid: minimized.append(pid) or 1
    )

    session, websocket = flow.ensure_flow_session(tmp_path, config)

    assert session["edge_pid"] == 23748
    assert websocket.endswith("/existing")
    assert len(calls) == 1
    assert calls[0]["profile"] == profile
    assert calls[0]["session_path"] == session_path
    assert minimized == []  # reuse-only must not manipulate the user's existing window


def test_flow_missing_existing_session_fails_without_opening_edge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _flow_config(tmp_path)
    config.update({
        "reuse_existing_only": True,
        "_flow_profile": tmp_path / "missing-profile",
        "_flow_session_file": tmp_path / "missing-session.json",
    })
    monkeypatch.setattr(
        flow.cu, "ensure_edge_session",
        lambda *_a, **_k: pytest.fail("must not open a new Edge window"),
    )

    with pytest.raises(flow.MicroVisualBrowserError, match="refusing to open a new Edge window"):
        flow.ensure_flow_session(tmp_path, config)


@pytest.mark.parametrize("start_minimized", [True, False])
def test_edge_launch_uses_start_minimized_only_when_opted_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, start_minimized: bool,
) -> None:
    launch: dict[str, Any] = {}
    profile = (tmp_path / "flow-profile").resolve()

    monkeypatch.setattr(cu, "_load_config", lambda _root: ({
        "edge_profile_dir": "flow-profile",
        "session_file": "runtime/flow-session.json",
        "create_url": "https://flow.google.com/",
        "edge_start_timeout_seconds": 2,
    }, {}))
    monkeypatch.setattr(cu, "_relative_config_path", lambda root, value: Path(root) / value)
    monkeypatch.setattr(cu, "_profile_processes", lambda _profile: [])
    monkeypatch.setattr(cu, "_find_edge_executable", lambda _config: Path("msedge.exe"))
    monkeypatch.setattr(cu, "_choose_port", lambda: 41237)
    monkeypatch.setattr(cu, "_cdp_version", lambda _port: {
        "browser_version": "Edg/test",
        "websocket_url": "ws://127.0.0.1:41237/devtools/browser/test",
    })
    monkeypatch.setattr(cu, "_listener_pid", lambda _port: 7654)
    monkeypatch.setattr(cu, "_process_details", lambda _pid: {
        "command_line": [
            "msedge.exe", f"--user-data-dir={profile}",
            "--remote-debugging-address=127.0.0.1",
            "--remote-debugging-port=41237",
        ],
        "executable": "msedge.exe",
        "creation_time": 123.0,
    })
    monkeypatch.setattr(cu, "_uses_profile", lambda _cmd, _profile: True)
    monkeypatch.setattr(cu, "_is_headless_command", lambda _cmd: False)
    monkeypatch.setattr(cu.subprocess, "Popen", lambda args, **_kwargs: launch.update(args=args))

    cu.ensure_edge_session(
        tmp_path, open_url="https://labs.google/flow", headless=False,
        config_override={"start_minimized": start_minimized},
    )
    assert ("--start-minimized" in launch["args"]) is start_minimized


def test_existing_flow_session_is_minimized_without_touching_uploader(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[int] = []
    monkeypatch.setattr(
        flow.cu, "ensure_edge_session",
        lambda *_args, **_kwargs: ({"edge_pid": 22452}, "ws://127.0.0.1:13640/devtools/browser/x"),
    )
    monkeypatch.setattr(flow, "_minimize_process_windows", lambda pid: calls.append(pid) or 1)

    flow.ensure_flow_session(tmp_path, _flow_config(tmp_path))

    assert calls == [22452]


def test_headless_flow_session_skips_window_minimization(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[int] = []
    monkeypatch.setattr(
        flow.cu, "ensure_edge_session",
        lambda *_args, **_kwargs: ({"edge_pid": 22452}, "ws://127.0.0.1:13640/devtools/browser/x"),
    )
    monkeypatch.setattr(flow, "_minimize_process_windows", lambda pid: calls.append(pid) or 1)

    flow.ensure_flow_session(tmp_path, _flow_config(tmp_path, headless=True))

    assert calls == []


class _Locator:
    def __init__(self, items: list[Any] | None = None, *, on_click=None):
        self.items = list(items or [])
        self.on_click = on_click

    def count(self) -> int:
        return len(self.items)

    def nth(self, index: int) -> "_Locator":
        # Preserve the underlying action when Playwright-like locators are
        # narrowed with nth()/first()/last().
        return _Locator([self.items[index]], on_click=self.on_click)

    @property
    def first(self) -> "_Locator":
        return self.nth(0)

    @property
    def last(self) -> "_Locator":
        return self.nth(len(self.items) - 1)

    def is_visible(self) -> bool:
        return bool(self.items and self.items[0])

    def click(self, **_kwargs: Any) -> None:
        if self.on_click:
            self.on_click()


class _FlowHomePage:
    def __init__(
        self, *, expose_new_project: bool = True, expose_after_waits: int = 0,
    ):
        self.url = "https://flow.google.com/"
        self.prompt_visible = False
        self.expose_new_project = expose_new_project
        self.expose_after_waits = expose_after_waits
        self.wait_calls = 0
        self.new_project_clicks = 0

    def locator(self, selector: str) -> _Locator:
        if "What do you want to create?" in selector:
            return _Locator([self.prompt_visible] if self.prompt_visible else [])
        return _Locator([])

    def evaluate(self, script: str) -> Any:
        if "querySelectorAll('a')" in script:
            return None
        return [{"tag": "button", "aria_label": "New project"}]

    def get_by_role(self, role: str, *, name: Any) -> _Locator:
        if (
            role == "button" and self.expose_new_project
            and self.wait_calls >= self.expose_after_waits
            and "new project" in name.pattern.lower()
        ):
            return _Locator([True], on_click=self._click_new_project)
        return _Locator([])

    def get_by_text(self, *_args: Any, **_kwargs: Any) -> _Locator:
        return _Locator([])

    def _click_new_project(self) -> None:
        self.new_project_clicks += 1
        self.url = "https://flow.google.com/project/new-project-id"
        self.prompt_visible = True

    def wait_for_timeout(self, _milliseconds: int) -> None:
        self.wait_calls += 1


class _Context:
    def __init__(self, page: _FlowHomePage):
        self.pages = [page]

    def new_page(self) -> _FlowHomePage:
        page = _FlowHomePage()
        self.pages.append(page)
        return page


class _Playwright:
    def stop(self) -> None:
        return None


def test_flow_controller_creates_project_before_waiting_for_prompt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    page = _FlowHomePage()
    context = _Context(page)
    monkeypatch.setattr(flow.cu, "_connect_playwright", lambda _ws: (_Playwright(), object(), context))

    with flow.FlowBrowserController("ws://test", _flow_config(tmp_path)) as controller:
        assert controller.page is page
        assert page.new_project_clicks == 1
        assert page.url.endswith("/project/new-project-id")


def test_flow_controller_waits_for_delayed_project_list_dom(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    page = _FlowHomePage(expose_after_waits=2)
    context = _Context(page)
    monkeypatch.setattr(flow.cu, "_connect_playwright", lambda _ws: (_Playwright(), object(), context))

    with flow.FlowBrowserController("ws://test", _flow_config(tmp_path)) as controller:
        assert controller.page is page
        assert page.new_project_clicks == 1
        assert page.wait_calls >= 2
        assert page.url.endswith("/project/new-project-id")


def test_flow_controller_refuses_to_choose_between_multiple_open_projects(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = _FlowHomePage()
    first.url = "https://flow.google.com/project/project-one"
    second = _FlowHomePage()
    second.url = "https://flow.google.com/project/project-two"
    context = _Context(first)
    context.pages.append(second)
    monkeypatch.setattr(flow.cu, "_connect_playwright", lambda _ws: (_Playwright(), object(), context))

    with pytest.raises(flow.MicroVisualBrowserError, match="multiple Flow project pages"):
        with flow.FlowBrowserController("ws://test", _flow_config(tmp_path)):
            pytest.fail("ambiguous project tabs must fail closed before selecting a prompt target")
    assert first.new_project_clicks == 0
    assert second.new_project_clicks == 0


def test_flow_controller_reports_missing_new_project_action_without_generating(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    page = _FlowHomePage(expose_new_project=False)
    context = _Context(page)
    monkeypatch.setattr(flow.cu, "_connect_playwright", lambda _ws: (_Playwright(), object(), context))

    with pytest.raises(flow.MicroVisualBrowserError, match="no unique visible"):
        with flow.FlowBrowserController("ws://test", _flow_config(tmp_path)):
            pytest.fail("controller must fail before prompt submission")
    assert page.new_project_clicks == 0
