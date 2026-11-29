"""Mock-only contract tests for the isolated Google Flow download layer.

No browser, no network, no video encoder, and no real sleeps are used here.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest

from wechat_video import channels_uploader as cu
from wechat_video import micro_visual_browser as mvb
from wechat_video import micro_visual_download as mvdl


BLOCKED_DOWNLOAD = mvdl.BLOCKED_FLOW_DOWNLOAD
BLOCKED_PROFILE = mvb.BLOCKED_BROWSER_PROFILE

# 8-byte header (four leading bytes + b"ftypmp42"), plus media atoms in the tail.
MP4_BYTES = b"\x00\x00\x00\x18ftypmp42" + b"mdat" + b"\x00" * 64 + b"moov"


def _download_config(root: Path) -> dict[str, Any]:
    return {"_download_root": str(root / "runtime" / "downloads" / "micro_visual")}


def _write_mp4(path: Path, payload: bytes = MP4_BYTES) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return path


def _assert_download_blocked(exc_info: pytest.ExceptionInfo[Exception]) -> None:
    assert isinstance(exc_info.value, mvdl.MicroVisualDownloadError)
    assert exc_info.value.state == BLOCKED_DOWNLOAD


class FakeCDP:
    """Minimal CDP session: records ordered send/on calls, can reject commands."""

    def __init__(self, *, fail_browser: bool = False, fail_page: bool = False) -> None:
        self.calls: list[tuple[str, str]] = []
        self.sends: list[tuple[str, dict[str, Any]]] = []
        self.listeners: list[tuple[str, Any]] = []
        self.fail_browser = fail_browser
        self.fail_page = fail_page

    def send(self, method: str, params: dict[str, Any]) -> None:
        self.calls.append(("send", method))
        self.sends.append((method, params))
        if method == "Browser.setDownloadBehavior" and self.fail_browser:
            raise RuntimeError("Browser.setDownloadBehavior rejected")
        if method == "Page.setDownloadBehavior" and self.fail_page:
            raise RuntimeError("Page.setDownloadBehavior rejected")

    def on(self, event: str, handler: Any) -> None:
        self.calls.append(("on", event))
        self.listeners.append((event, handler))

    def methods(self) -> list[str]:
        return [method for kind, method in self.calls if kind == "send"]


class FakeContext:
    def __init__(self, cdp: FakeCDP) -> None:
        self.cdp = cdp
        self.sessions: list[Any] = []

    def new_cdp_session(self, page: Any) -> FakeCDP:
        self.sessions.append(page)
        return self.cdp


class FakePage:
    def __init__(self, cdp: FakeCDP) -> None:
        self.context = FakeContext(cdp)


class FakeClock:
    """Deterministic replacement for time.monotonic / sleep (no wall-clock waits)."""

    def __init__(self, *, step: float = 1.0) -> None:
        self.value = 0.0
        self.step = step
        self.sleep_calls: list[float] = []

    def monotonic(self) -> float:
        return self.value

    def sleep(self, seconds: float) -> None:
        self.sleep_calls.append(seconds)
        self.value += self.step


def _make_capture(
    monkeypatch: pytest.MonkeyPatch,
    job_dir: Path,
    *,
    cdp: FakeCDP | None = None,
    clock: FakeClock | None = None,
    sleep: Any = None,
) -> tuple[mvdl.DownloadCapture, FakeCDP]:
    cdp = cdp if cdp is not None else FakeCDP()
    page = FakePage(cdp)
    if clock is not None:
        # Replace only the module's time reference; never patch the global time module.
        monkeypatch.setattr(mvdl, "time", SimpleNamespace(monotonic=clock.monotonic))
    # The module binds sleep per instance (no module-level `_sleep` exists); inject
    # a no-op by default. Keep a module-level alias patched defensively as well.
    monkeypatch.setattr(mvdl, "_sleep", lambda _seconds: None, raising=False)
    effective_sleep = sleep if sleep is not None else (clock.sleep if clock else lambda _s: None)
    return mvdl.DownloadCapture(page, job_dir, sleep=effective_sleep), cdp


def _installed_capture(
    monkeypatch: pytest.MonkeyPatch,
    job_dir: Path,
    *,
    clock: FakeClock | None = None,
    cdp: FakeCDP | None = None,
) -> tuple[mvdl.DownloadCapture, FakeCDP]:
    capture, cdp = _make_capture(monkeypatch, job_dir, clock=clock, cdp=cdp)
    capture.install()
    return capture, cdp


def _complete(capture: mvdl.DownloadCapture, guid: str, filename: str) -> None:
    capture.on_will_begin({"guid": guid})
    capture.on_progress(
        {"guid": guid, "state": "completed", "suggestedFilename": filename}
    )


# ---------------------------------------------------------------------------
# 1. prepare_job_download_dir
# ---------------------------------------------------------------------------


def test_prepare_job_download_dir_creates_job_directory(tmp_path: Path) -> None:
    job_dir = mvdl.prepare_job_download_dir(tmp_path, _download_config(tmp_path), "job-1")

    expected = (tmp_path / "runtime" / "downloads" / "micro_visual").resolve()
    assert job_dir.is_dir()
    assert job_dir == expected / "job-1"
    assert job_dir.parent == expected


@pytest.mark.parametrize(
    "job_id",
    ["../escape", "a/b", "bad id", "", "x" * 121, ".."],
    ids=["traversal", "slash", "space", "empty", "too_long", "dot_dot"],
)
def test_prepare_job_download_dir_rejects_unsafe_job_ids(tmp_path: Path, job_id: str) -> None:
    with pytest.raises(mvdl.MicroVisualDownloadError) as exc:
        mvdl.prepare_job_download_dir(tmp_path, _download_config(tmp_path), job_id)
    _assert_download_blocked(exc)


def test_prepare_job_download_dir_rejects_root_outside_project(tmp_path: Path) -> None:
    outside = tmp_path.parent / f"outside-{tmp_path.name}"
    config = {"_download_root": str(outside)}

    with pytest.raises(mvdl.MicroVisualDownloadError) as exc:
        mvdl.prepare_job_download_dir(tmp_path, config, "job-1")
    _assert_download_blocked(exc)
    assert "escapes" in str(exc.value)
    assert not outside.exists()


# ---------------------------------------------------------------------------
# 2. DownloadCapture.install()
# ---------------------------------------------------------------------------


def test_install_uses_browser_behavior_first_and_binds_before_waiting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cdp = FakeCDP()
    job_dir = tmp_path / "job"
    capture, _ = _make_capture(monkeypatch, job_dir, cdp=cdp)

    capture.install()

    assert cdp.methods() == ["Browser.setDownloadBehavior"]
    assert cdp.sends[0][1] == {
        "behavior": "allow",
        "downloadPath": str(job_dir.resolve()),
        "eventsEnabled": True,
    }
    # send happens first; listeners are bound during install, before any wait.
    assert cdp.calls[0] == ("send", "Browser.setDownloadBehavior")
    assert [name for kind, name in cdp.calls if kind == "on"] == [
        "Browser.downloadWillBegin",
        "Browser.downloadProgress",
    ]
    assert cdp.listeners[0][1] == capture.on_will_begin
    assert cdp.listeners[1][1] == capture.on_progress
    assert capture.installed is True


def test_install_falls_back_to_page_behavior(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cdp = FakeCDP(fail_browser=True)
    job_dir = tmp_path / "job"
    capture, _ = _make_capture(monkeypatch, job_dir, cdp=cdp)

    capture.install()

    assert cdp.methods() == ["Browser.setDownloadBehavior", "Page.setDownloadBehavior"]
    assert cdp.sends[1][1] == {
        "behavior": "allow",
        "downloadPath": str(job_dir.resolve()),
    }
    assert len(cdp.listeners) == 2
    assert capture.installed is True


def test_install_fails_closed_when_both_behaviors_fail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cdp = FakeCDP(fail_browser=True, fail_page=True)
    capture, _ = _make_capture(monkeypatch, tmp_path / "job", cdp=cdp)

    with pytest.raises(mvdl.MicroVisualDownloadError) as exc:
        capture.install()

    _assert_download_blocked(exc)
    assert cdp.methods() == ["Browser.setDownloadBehavior", "Page.setDownloadBehavior"]
    assert cdp.listeners == []  # never bind listeners on a failed install
    assert capture.installed is False


def test_install_reports_cdp_session_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class BrokenPage:
        class Context:
            @staticmethod
            def new_cdp_session(_page: Any) -> None:
                raise RuntimeError("no CDP available")

        context = Context()

    capture = mvdl.DownloadCapture(BrokenPage(), tmp_path / "job", sleep=lambda _s: None)

    with pytest.raises(mvdl.MicroVisualDownloadError) as exc:
        capture.install()
    _assert_download_blocked(exc)
    assert "CDP session" in str(exc.value)


# ---------------------------------------------------------------------------
# 3. Success path
# ---------------------------------------------------------------------------


def test_wait_for_completion_returns_verified_download(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job_dir = mvdl.prepare_job_download_dir(tmp_path, _download_config(tmp_path), "job-ok")
    clock = FakeClock()
    capture, cdp = _installed_capture(monkeypatch, job_dir, clock=clock)

    capture.on_will_begin({"guid": "A"})
    capture.on_progress(
        {"guid": "A", "state": "completed", "suggestedFilename": "result.mp4"}
    )
    expected = _write_mp4(job_dir / "result.mp4")

    result = capture.wait_for_completion(timeout_seconds=0.01, stability_seconds=0.0)

    assert result["path"] == str(expected.resolve())
    assert Path(result["path"]).parent == job_dir.resolve()
    assert Path(result["path"]).is_relative_to(job_dir.resolve())
    assert result["filename"] == "result.mp4"
    assert result["guid"] == "A"
    assert result["size"] == len(MP4_BYTES)
    assert result["sha256"] == hashlib.sha256(expected.read_bytes()).hexdigest()
    assert result["sha256"] == mvdl._sha256(expected)
    assert capture.installed is True
    assert len(cdp.listeners) == 2


# ---------------------------------------------------------------------------
# 4. Failure paths
# ---------------------------------------------------------------------------


def test_canceled_event_blocks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clock = FakeClock()
    capture, _ = _installed_capture(monkeypatch, tmp_path / "job", clock=clock)
    capture.on_will_begin({"guid": "A"})
    capture.on_progress({"guid": "A", "state": "canceled"})

    with pytest.raises(mvdl.MicroVisualDownloadError) as exc:
        capture.wait_for_completion(timeout_seconds=0.01)
    _assert_download_blocked(exc)
    assert "canceled" in str(exc.value)


def test_timeout_without_completed_event_blocks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = FakeClock()
    capture, _ = _installed_capture(monkeypatch, tmp_path / "job", clock=clock)
    capture.on_will_begin({"guid": "A"})
    capture.on_progress({"guid": "A", "state": "in_progress", "receivedBytes": 10})
    _write_mp4(tmp_path / "job" / "result.mp4")

    with pytest.raises(mvdl.MicroVisualDownloadError) as exc:
        capture.wait_for_completion(timeout_seconds=0.01)
    _assert_download_blocked(exc)
    assert "no completed download event" in str(exc.value)
    assert clock.sleep_calls  # the loop actually waited (via the injected sleep)


@pytest.mark.parametrize("begins", [[], [{"guid": "B"}]], ids=["no_will_begin", "other_guid"])
def test_completed_without_matching_will_begin_blocks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, begins: list[dict[str, str]]
) -> None:
    clock = FakeClock()
    capture, _ = _installed_capture(monkeypatch, tmp_path / "job", clock=clock)
    for event in begins:
        capture.on_will_begin(event)
    capture.on_progress(
        {"guid": "A", "state": "completed", "suggestedFilename": "result.mp4"}
    )
    _write_mp4(tmp_path / "job" / "result.mp4")

    with pytest.raises(mvdl.MicroVisualDownloadError) as exc:
        capture.wait_for_completion(timeout_seconds=0.01)
    _assert_download_blocked(exc)
    assert "no completed download event" in str(exc.value)


def test_non_mp4_filename_blocks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clock = FakeClock()
    job_dir = tmp_path / "job"
    capture, _ = _installed_capture(monkeypatch, job_dir, clock=clock)
    _complete(capture, "A", "result.mov")
    _write_mp4(job_dir / "result.mov")

    with pytest.raises(mvdl.MicroVisualDownloadError) as exc:
        capture.wait_for_completion(timeout_seconds=0.01)
    _assert_download_blocked(exc)
    assert "not an MP4" in str(exc.value)


def test_file_that_existed_before_install_blocks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job_dir = tmp_path / "job"
    job_dir.mkdir(parents=True)
    _write_mp4(job_dir / "old.mp4")  # stale file predates this job's install

    capture, _ = _installed_capture(monkeypatch, job_dir, clock=FakeClock())
    _complete(capture, "A", "old.mp4")
    _write_mp4(job_dir / "old.mp4", MP4_BYTES + b"new-bytes")  # simulate overwrite

    with pytest.raises(mvdl.MicroVisualDownloadError) as exc:
        capture.wait_for_completion(timeout_seconds=0.01, stability_seconds=0.0)
    _assert_download_blocked(exc)
    assert "existed before this job" in str(exc.value)


def test_missing_file_after_completed_blocks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    capture, _ = _installed_capture(monkeypatch, tmp_path / "job", clock=FakeClock())
    _complete(capture, "A", "never-written.mp4")

    with pytest.raises(mvdl.MicroVisualDownloadError) as exc:
        capture.wait_for_completion(timeout_seconds=0.01)
    _assert_download_blocked(exc)
    assert "file is missing" in str(exc.value)


def test_unstable_size_blocks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    job_dir = tmp_path / "job"
    clock = FakeClock()
    capture, _ = _installed_capture(monkeypatch, job_dir, clock=clock)
    # The file must appear after install(), or the stale-file guard would fire first.
    path = _write_mp4(job_dir / "unstable.mp4")
    _complete(capture, "A", "unstable.mp4")

    def grow(_seconds: float) -> None:
        with path.open("ab") as handle:
            handle.write(b"x")

    # The effective `_sleep` changes the file between the two size samples.
    monkeypatch.setattr(capture, "_sleep", grow)

    with pytest.raises(mvdl.MicroVisualDownloadError) as exc:
        capture.wait_for_completion(timeout_seconds=0.01, stability_seconds=0.0)
    _assert_download_blocked(exc)
    assert "unstable or empty" in str(exc.value)


@pytest.mark.parametrize(
    "payload",
    [b"this is definitely not an mp4 file", b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64],
    ids=["bad_header", "no_media_atoms"],
)
def test_invalid_mp4_blocks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, payload: bytes
) -> None:
    job_dir = tmp_path / "job"
    capture, _ = _installed_capture(monkeypatch, job_dir, clock=FakeClock())
    _complete(capture, "A", "bad.mp4")
    _write_mp4(job_dir / "bad.mp4", payload)

    with pytest.raises(mvdl.MicroVisualDownloadError) as exc:
        capture.wait_for_completion(timeout_seconds=0.01, stability_seconds=0.0)
    _assert_download_blocked(exc)
    assert "not a readable MP4" in str(exc.value)


@pytest.mark.parametrize(
    "filename",
    ["../escape.mp4", "sub/result.mp4", "/absolute/result.mp4"],
    ids=["parent", "subdir", "absolute"],
)
def test_path_traversal_filename_blocks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, filename: str
) -> None:
    capture, _ = _installed_capture(monkeypatch, tmp_path / "job", clock=FakeClock())
    _complete(capture, "A", filename)

    with pytest.raises(mvdl.MicroVisualDownloadError) as exc:
        capture.wait_for_completion(timeout_seconds=0.01)
    _assert_download_blocked(exc)
    assert "no safe filename" in str(exc.value)


# ---------------------------------------------------------------------------
# 5. ensure_flow_session / load_flow_config
# ---------------------------------------------------------------------------


@pytest.fixture
def flow_config(tmp_path: Path) -> dict[str, Any]:
    return {
        "flow_url": "https://labs.google/flow",
        "edge_profile_dir": "runtime/Edge_Flow_Profile",
        "session_file": "runtime/Edge_Flow_Session.json",
        "headless": False,
        "model": "Omni Flash",
        "duration_seconds": 15,
        "aspect_ratio": "9:16",
        "selectors": {"prompt_input": "#prompt", "generate_button": "#generate"},
        "_download_root": str(tmp_path / "runtime" / "downloads" / "micro_visual"),
        "_upload_config": {
            "edge_profile_dir": "runtime/edge-profile",
            "session_file": "runtime/edge_session.json",
            "create_url": "https://channels.weixin.qq.com/platform/post/create",
            "headless": True,
        },
    }


def test_ensure_flow_session_maps_upload_blocked_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flow_config: dict[str, Any]
) -> None:
    def boom(*_args: Any, **_kwargs: Any) -> None:
        raise cu.UploadBlockedError("profile is still owned by another process")

    monkeypatch.setattr(cu, "ensure_edge_session", boom)

    with pytest.raises(mvb.MicroVisualBrowserError) as exc:
        mvb.ensure_flow_session(tmp_path, flow_config)
    assert exc.value.state == BLOCKED_PROFILE
    assert "owned by another process" in str(exc.value)


def test_ensure_flow_session_passes_isolated_config_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flow_config: dict[str, Any]
) -> None:
    captured: dict[str, Any] = {}

    def fake_ensure(
        project_root: Path,
        *,
        open_url: str | None = None,
        headless: bool | None = None,
        config_override: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], str]:
        captured.update(
            project_root=project_root,
            open_url=open_url,
            headless=headless,
            config_override=config_override,
        )
        return {"session": "ok"}, "ws://127.0.0.1:9222/devtools/browser/abc"

    monkeypatch.setattr(cu, "ensure_edge_session", fake_ensure)

    session, websocket_url = mvb.ensure_flow_session(tmp_path, flow_config)

    assert session == {"session": "ok"}
    assert websocket_url == "ws://127.0.0.1:9222/devtools/browser/abc"
    assert captured["project_root"] == tmp_path.resolve()
    assert captured["open_url"] == flow_config["flow_url"]
    assert captured["headless"] is False

    override = captured["config_override"]
    upload = flow_config["_upload_config"]
    assert override["edge_profile_dir"] == flow_config["edge_profile_dir"]
    assert override["edge_profile_dir"] != upload["edge_profile_dir"]
    assert override["session_file"] == flow_config["session_file"]
    assert override["session_file"] != upload["session_file"]
    assert override["create_url"] == flow_config["flow_url"]
    assert override["create_url"] != upload["create_url"]
    # Building the override must not mutate the uploader's own config.
    assert upload["edge_profile_dir"] == "runtime/edge-profile"


@pytest.fixture
def stub_upload_config(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    upload = {
        "edge_profile_dir": "runtime/edge-profile",
        "session_file": "runtime/edge_session.json",
        "create_url": "https://channels.weixin.qq.com/platform/post/create",
        "headless": True,
    }
    monkeypatch.setattr(cu, "_load_config", lambda _root: (dict(upload), {}))
    return upload


def _write_flow_config(root: Path, **overrides: Any) -> Path:
    payload: dict[str, Any] = {
        "schema_version": 1,
        "flow_url": "https://labs.google/flow",
        "edge_profile_dir": "runtime/Edge_Flow_Profile",
        "session_file": "runtime/Edge_Flow_Session.json",
        "download_root": "runtime/downloads/micro_visual",
        "model": "Omni Flash",
        "duration_seconds": 15,
        "aspect_ratio": "9:16",
    }
    payload.update(overrides)
    path = root / mvb.CONFIG_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_load_flow_config_rejects_uploader_profile(
    tmp_path: Path, stub_upload_config: dict[str, Any]
) -> None:
    _write_flow_config(tmp_path, edge_profile_dir=stub_upload_config["edge_profile_dir"])

    with pytest.raises(mvb.MicroVisualBrowserError) as exc:
        mvb.load_flow_config(tmp_path)
    assert exc.value.state == BLOCKED_PROFILE
    assert "isolated" in str(exc.value).lower()


@pytest.mark.parametrize(
    "field", ["edge_profile_dir", "session_file", "download_root"]
)
def test_load_flow_config_rejects_paths_outside_project(
    tmp_path: Path, stub_upload_config: dict[str, Any], field: str
) -> None:
    _write_flow_config(tmp_path, **{field: "../outside"})

    with pytest.raises(mvb.MicroVisualBrowserError) as exc:
        mvb.load_flow_config(tmp_path)
    assert exc.value.state == BLOCKED_PROFILE
    assert "inside the project root" in str(exc.value)


def test_load_flow_config_accepts_isolated_profile(
    tmp_path: Path, stub_upload_config: dict[str, Any]
) -> None:
    _write_flow_config(tmp_path)

    config = mvb.load_flow_config(tmp_path)

    assert config["_flow_profile"] == (tmp_path / "runtime" / "Edge_Flow_Profile").resolve()
    assert config["_flow_session_file"] == (
        tmp_path / "runtime" / "Edge_Flow_Session.json"
    ).resolve()
    assert config["_download_root"] == (
        tmp_path / "runtime" / "downloads" / "micro_visual"
    ).resolve()
    assert config["_upload_config"]["edge_profile_dir"] == stub_upload_config["edge_profile_dir"]


def test_load_flow_config_rejects_missing_config(tmp_path: Path) -> None:
    with pytest.raises(mvb.MicroVisualBrowserError) as exc:
        mvb.load_flow_config(tmp_path)
    assert exc.value.state == BLOCKED_PROFILE
    assert "missing" in str(exc.value).lower()


# ---------------------------------------------------------------------------
# 6. submit_flow_generation
# ---------------------------------------------------------------------------


def test_submit_flow_generation_fills_and_clicks_once(flow_config: dict[str, Any]) -> None:
    page = Mock()

    result = mvb.submit_flow_generation(page, flow_config, "a science prompt")

    page.fill.assert_called_once_with("#prompt", "a science prompt")
    page.click.assert_called_once_with("#generate")
    assert result == {
        "model": "Omni Flash",
        "duration_seconds": 15,
        "aspect_ratio": "9:16",
        "submitted_once": True,
    }


@pytest.mark.parametrize(
    "selectors",
    [{}, None, {"prompt_input": "#prompt"}, {"generate_button": "#generate"}],
    ids=["empty", "none", "no_button", "no_prompt"],
)
def test_submit_flow_generation_fails_closed_without_selectors(
    flow_config: dict[str, Any], selectors: Any
) -> None:
    flow_config["selectors"] = selectors
    page = Mock()

    with pytest.raises(mvb.MicroVisualBrowserError) as exc:
        mvb.submit_flow_generation(page, flow_config, "a prompt")

    assert exc.value.state == "FAILED"
    page.fill.assert_not_called()
    page.click.assert_not_called()
