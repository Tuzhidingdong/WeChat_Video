"""Mocked tests for uploader browser restart and file-input selection."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from wechat_video import channels_uploader as cu
from wechat_video import micro_visual_upload_adapter as adapter
from wechat_video.micro_visual_upload_browser import (
    UploadBrowserLifecycleError, _profile_dir, restart_upload_browser,
)

PROFILE = Path(r"C:\tmp\uploader-profile")


class _FakeProcess:
    def __init__(self, pid: int, cmd: list[str]):
        self.pid = pid
        self._cmd = cmd
        self.terminated = False

    def cmdline(self) -> list[str]:
        return self._cmd

    def terminate(self) -> None:
        self.terminated = True


class _FakePsutil:
    NoSuchProcess = type("NoSuchProcess", (Exception,), {})
    ZombieProcess = type("ZombieProcess", (Exception,), {})
    AccessDenied = type("AccessDenied", (Exception,), {})

    def __init__(self, processes: dict[int, _FakeProcess]):
        self.processes = processes

    def Process(self, pid: int) -> _FakeProcess:
        return self.processes[pid]

    def pid_exists(self, pid: int) -> bool:
        return pid in self.processes and not self.processes[pid].terminated


def _patch_lifecycle(monkeypatch, processes: dict[int, _FakeProcess]) -> None:
    fake = _FakePsutil(processes)
    monkeypatch.setattr(cu, "_load_psutil", lambda: fake)
    monkeypatch.setattr(cu, "_profile_processes", lambda profile: sorted(processes))
    monkeypatch.setattr(cu, "_process_cmdline", lambda process: process.cmdline())
    monkeypatch.setattr(cu, "_uses_profile", lambda cmd, profile: True)
    monkeypatch.setattr(cu, "ensure_edge_session", lambda root, **kw: (
        {"edge_pid": 999, "remote_debugging_port": 9444}, "ws://new"
    ))


def test_restart_closes_only_profile_processes(monkeypatch) -> None:
    processes = {
        11: _FakeProcess(11, ["msedge.exe", f"--user-data-dir={PROFILE}"]),
        22: _FakeProcess(22, ["msedge.exe", "--user-data-dir=C:\\daily"]),
    }
    _patch_lifecycle(monkeypatch, {11: processes[11]})
    monkeypatch.setattr(cu, "_relative_config_path", lambda root, value: PROFILE)
    monkeypatch.setattr(cu, "_load_config", lambda root: ({"edge_profile_dir": str(PROFILE)}, {}))
    result = restart_upload_browser(Path(r"C:\tmp"), {"create_url": "https://x"}, None)
    assert result["closed_pids"] == [11]
    assert result["new_pid"] == 999
    assert processes[11].terminated
    assert 22 not in processes or not processes[22].terminated


def test_restart_fails_closed_when_ownership_uncertain(monkeypatch) -> None:
    p = _FakeProcess(11, ["msedge.exe"])
    _patch_lifecycle(monkeypatch, {11: p})
    monkeypatch.setattr(cu, "_uses_profile", lambda cmd, profile: False)
    monkeypatch.setattr(cu, "_relative_config_path", lambda root, value: PROFILE)
    monkeypatch.setattr(cu, "_load_config", lambda root: ({"edge_profile_dir": str(PROFILE)}, {}))
    with pytest.raises(UploadBrowserLifecycleError) as exc:
        restart_upload_browser(Path(r"C:\tmp"), {"create_url": "https://x"}, None)
    assert exc.value.state == "BLOCKED_BROWSER_PROFILE"
    assert not p.terminated


class _FakeLocator:
    def __init__(self, count: int = 1, info: dict[str, Any] | None = None, error: Exception | None = None):
        self._count = count
        self._info = info or {"type": "file", "accept": "video/*", "multiple": False, "page": "create"}
        self._error = error
        self.set_calls = 0
        self.first = self

    def count(self) -> int:
        return self._count

    def evaluate(self, script: str) -> dict[str, Any]:
        return self._info

    def set_input_files(self, path: str, **kwargs) -> None:
        self.set_calls += 1
        if self._error:
            raise self._error


class _FakePage:
    def __init__(self, locator: _FakeLocator, text: str = "", inputs: int = 1):
        self.locator = locator
        self.text = text
        self.inputs = inputs

    def evaluate(self, script: str) -> dict[str, Any]:
        return {"text": self.text, "inputs": self.inputs}


def test_file_input_success_uses_fresh_locator(monkeypatch) -> None:
    loc = _FakeLocator()
    monkeypatch.setattr(cu, "_video_file_input_locator", lambda page, sel: loc)
    page = _FakePage(loc)
    result = adapter._select_video_file_once(page, {}, "C:\\movie.mp4")
    assert result["type"] == "file"
    assert loc.set_calls == 1


def test_file_input_ambiguous_fails_closed(monkeypatch) -> None:
    monkeypatch.setattr(cu, "_video_file_input_locator", lambda page, sel: _FakeLocator(count=2))
    with pytest.raises(adapter.MicroVisualUploadError):
        adapter._select_video_file_once(_FakePage(_FakeLocator(count=2)), {}, "C:\\movie.mp4")


def test_detached_after_upload_evidence_fails_closed(monkeypatch) -> None:
    loc = _FakeLocator(error=Exception("element is detached"))
    monkeypatch.setattr(cu, "_video_file_input_locator", lambda page, sel: loc)
    page = _FakePage(loc, text="封面预览\n视频管理", inputs=1)
    with pytest.raises(adapter.MicroVisualUploadError) as exc:
        adapter._select_video_file_once(page, {}, "C:\\movie.mp4")
    assert "refusing a second selection" in str(exc.value)
    assert loc.set_calls == 1


def test_detached_without_evidence_allows_one_controlled_relocate(monkeypatch) -> None:
    first = _FakeLocator(error=Exception("element is detached"))
    second = _FakeLocator()
    locators = [first, second]
    monkeypatch.setattr(cu, "_video_file_input_locator", lambda page, sel: locators.pop(0))
    page = _FakePage(first, text="", inputs=1)
    result = adapter._select_video_file_once(page, {}, "C:\\movie.mp4")
    assert result["re_located"] is True
    assert first.set_calls == 1 and second.set_calls == 1
