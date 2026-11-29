"""Real-UI-step tests for Flow download: Hover -> More -> Download -> 720p."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from wechat_video.micro_visual_download import DownloadCapture
from wechat_video.micro_visual_flow_result import (
    FlowResultError, RESULT_LOCATED, download_generation_result,
)


class _FakeElement:
    def __init__(self, owner: "_FakePage", name: str):
        self.owner = owner
        self.name = name

    def click(self, timeout: int | None = None) -> None:
        self.owner.clicks.append(self.name)


class _FakeElements:
    def __init__(self, owner: "_FakePage", names: list[str]):
        self.owner = owner
        self.names = names

    def count(self) -> int:
        return len(self.names)

    @property
    def first(self) -> _FakeElement:
        return _FakeElement(self.owner, self.names[0])


class _FakeDownload:
    def __init__(self, path: Path):
        self.suggested_filename = path.name
        self._path = path

    def save_as(self, target: str) -> None:
        Path(target).write_bytes(self._path.read_bytes())


class _FakeContext:
    def __init__(self, page: "_FakePage"):
        self._page = page

    def __enter__(self) -> "_FakeContext":
        self._page.events.append("listener_registered")
        return self

    def __exit__(self, *args: Any) -> None:
        return None

    @property
    def value(self) -> _FakeDownload:
        return self._page.download


class _FakePage:
    def __init__(self, *, mp4: bytes, filename: str = "flow_720p.mp4", fail: bool = False):
        self.clicks: list[str] = []
        self.events: list[str] = []
        self.fail = fail
        self.source = Path("source.mp4")
        self.source.write_bytes(mp4)
        self.download = _FakeDownload(self.source)
        self.download.suggested_filename = filename
        self.filename = filename

    def get_by_role(self, role: str, name: str) -> _FakeElements:
        if role == "menuitem" and name == "Download":
            return _FakeElements(self, ["Download"])
        if role == "menuitem" and name == "720p Original size":
            return _FakeElements(self, ["720p Original size"])
        return _FakeElements(self, [])

    def expect_download(self, timeout: int) -> _FakeContext:
        if self.fail:
            raise RuntimeError("timeout")
        return _FakeContext(self)

    def wait_for_timeout(self, ms: int) -> None:
        return None


class _FakeCapture:
    def __init__(self, job_dir: Path):
        self.job_dir = job_dir
        self.installed = True

    @staticmethod
    def _mp4_ok(path: Path) -> bool:
        return path.read_bytes()[:12][4:8] == b"ftyp"


def _mp4() -> bytes:
    return b"\x00\x00\x00\x18ftypmp42" + b"x" * 120


def _config() -> dict[str, Any]:
    return {"download_timeout_seconds": 5, "size_stability_seconds": 0}


def test_download_requires_720p_after_listener(tmp_path: Path) -> None:
    page = _FakePage(mp4=_mp4())
    capture = _FakeCapture(tmp_path)
    result = download_generation_result(
        page, capture, {"state": RESULT_LOCATED}, _config()
    )
    assert page.events == ["listener_registered"]
    assert page.clicks == ["Download", "720p Original size"]
    assert result["state"] == "DOWNLOAD_SUCCESS"
    assert result["sha256"]
    assert (tmp_path / "flow_720p.mp4").is_file()


def test_download_fails_closed_without_browser_download_event(tmp_path: Path) -> None:
    page = _FakePage(mp4=_mp4(), fail=True)
    capture = _FakeCapture(tmp_path)
    with pytest.raises(FlowResultError) as exc:
        download_generation_result(page, capture, {"state": RESULT_LOCATED}, _config())
    assert exc.value.state == "DOWNLOAD_FAILED"
    assert page.clicks == ["Download"]  # no 720p click after listener failure


def test_stale_file_is_not_current_result(tmp_path: Path) -> None:
    stale = tmp_path / "old_run.mp4"
    stale.write_bytes(b"old")
    page = _FakePage(mp4=_mp4(), filename="flow_new.mp4")
    capture = _FakeCapture(tmp_path)
    result = download_generation_result(page, capture, {"state": RESULT_LOCATED}, _config())
    assert result["filename"] == "flow_new.mp4"
    assert stale.read_bytes() == b"old"  # unrelated old file untouched


def test_no_duplicate_720p_click(tmp_path: Path) -> None:
    page = _FakePage(mp4=_mp4())
    capture = _FakeCapture(tmp_path)
    download_generation_result(page, capture, {"state": RESULT_LOCATED}, _config())
    assert page.clicks.count("720p Original size") == 1


def test_moov_not_at_end_is_still_valid(tmp_path: Path) -> None:
    path = tmp_path / "moov_early.mp4"
    path.write_bytes(b"\x00\x00\x00\x18ftypmp42moov" + b"x" * 5000)
    assert DownloadCapture._mp4_ok(path)


def test_cdp_saved_file_is_accepted_when_save_as_raises(tmp_path: Path) -> None:
    page = _FakePage(mp4=_mp4(), filename="cdp_saved.mp4")

    def save_then_raise(target: str) -> None:
        Path(target).write_bytes(_mp4())
        raise RuntimeError("artifact already consumed by CDP")

    page.download.save_as = save_then_raise  # type: ignore[assignment]
    result = download_generation_result(page, _FakeCapture(tmp_path), {"state": RESULT_LOCATED}, _config())
    assert result["state"] == "DOWNLOAD_SUCCESS"
    assert result["filename"] == "cdp_saved.mp4"
    assert result["sha256"]
