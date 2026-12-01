"""Real-UI-step tests for Flow download: card menu -> Download -> Original size."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from wechat_video.micro_visual_download import DownloadCapture
from wechat_video.micro_visual_flow_result import (
    DOWNLOAD_FAILED,
    FlowResultError,
    RESULT_LOCATED,
    classify_states,
    download_generation_result,
)


class _FakeElement:
    def __init__(self, owner: "_FakePage", name: str, on_click=None, visible: bool = True):
        self.owner = owner
        self.name = name
        self.on_click = on_click
        self.visible = visible

    def is_visible(self) -> bool:
        return self.visible

    def click(self, timeout: int | None = None) -> None:
        self.owner.clicks.append(self.name)
        if self.on_click:
            self.on_click()

    def inner_text(self) -> str:
        return self.name

    def get_attribute(self, name: str) -> str | None:
        if name == "aria-label":
            return self.name
        if name == "id":
            return "download-item" if self.name == "Download" else "resolution-item"
        return None


class _FakeItems:
    def __init__(self, items: list[Any]):
        self.items = items

    def count(self) -> int:
        return len(self.items)

    def nth(self, index: int) -> Any:
        return self.items[index]

    @property
    def first(self) -> Any:
        return self.items[0]


class _FakeMenu:
    def __init__(
        self, owner: "_FakePage", items: list[str], *, visible: bool = True,
        menu_id: str = "target-menu", labelledby: str = "",
    ):
        self.owner = owner
        self.item_names = list(items)
        self.visible = visible
        self.menu_id = menu_id
        self.labelledby = labelledby

    def is_visible(self) -> bool:
        return self.visible

    def get_attribute(self, name: str) -> str | None:
        return {"id": self.menu_id, "aria-labelledby": self.labelledby}.get(name)

    def get_by_role(self, role: str, *, name: str, exact: bool = False) -> _FakeItems:
        assert role == "menuitem"
        items = []
        for item_name in self.item_names:
            matches = (
                bool(name.fullmatch(item_name)) if exact else bool(name.search(item_name))
            ) if isinstance(name, re.Pattern) else (
                item_name == name if exact else name in item_name
            )
            if matches:
                items.append(_FakeElement(
                    self.owner,
                    item_name,
                    on_click=self.owner._click_menu_item(item_name),
                ))
        return _FakeItems(items)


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
    def __init__(
        self,
        *,
        mp4: bytes,
        source_dir: Path,
        filename: str = "flow_original_size.mp4",
        fail: bool = False,
        resolution_items: list[str] | None = None,
        hidden_resolution_menus: int = 0,
        reveal_after_waits: int = 0,
    ):
        self.clicks: list[str] = []
        self.events: list[str] = []
        self.fail = fail
        self.wait_calls = 0
        self.reveal_after_waits = reveal_after_waits
        self.pending_resolution_items = list(
            resolution_items if resolution_items is not None else ["720p Original size"]
        )
        self.hidden_resolution_menus = hidden_resolution_menus
        self.menus = [_FakeMenu(self, ["Download"], menu_id="target-menu")]
        source_dir.mkdir(parents=True, exist_ok=True)
        self.source = source_dir / "source.mp4"
        self.source.write_bytes(mp4)
        self.download = _FakeDownload(self.source)
        self.download.suggested_filename = filename

    def _click_menu_item(self, name: str):
        if name == "Download":
            def switch() -> None:
                self.menus = []
                if self.reveal_after_waits == 0:
                    self._show_resolution_menus()
            return switch
        return None

    def _show_resolution_menus(self) -> None:
        self.menus = [_FakeMenu(
            self, self.pending_resolution_items, menu_id="resolution-menu",
            labelledby="download-item",
        )]
        self.menus.extend(
            _FakeMenu(self, ["720p Original size"], visible=False)
            for _ in range(self.hidden_resolution_menus)
        )

    def get_by_role(self, role: str, *, name: str | None = None, exact: bool = False):
        if role == "menu":
            return _FakeItems(self.menus)
        if role == "menuitem":
            names = [
                item
                for menu in self.menus
                for item in menu.item_names
                if (
                    (bool(name.fullmatch(item)) if exact else bool(name.search(item)))
                    if isinstance(name, re.Pattern)
                    else (item == name if exact else str(name) in item)
                )
            ]
            names.extend(
                ["720p Original size"] * self.hidden_resolution_menus
                if name == "720p Original size" or (
                    isinstance(name, re.Pattern) and name.fullmatch("720p Original size")
                ) else []
            )
            return _FakeItems([_FakeElement(self, item) for item in names])
        raise AssertionError(role)

    def locator(self, selector: str):
        match = re.search(r'\[id="([^"]+)"\]', selector)
        menu_id = match.group(1) if match else ""
        return _FakeItems([menu for menu in self.menus if menu.menu_id == menu_id])

    def expect_download(self, timeout: int) -> _FakeContext:
        if self.fail:
            raise RuntimeError("timeout")
        return _FakeContext(self)

    def evaluate(self, script: str) -> dict[str, Any]:
        visible = [menu for menu in self.menus if menu.visible]
        return {
            "visible_menu_count": len(visible),
            "visible_menus": [
                {"index": i, "items": menu.item_names}
                for i, menu in enumerate(visible)
            ],
        }

    def wait_for_timeout(self, ms: int) -> None:
        self.wait_calls += 1
        if (
            self.reveal_after_waits
            and self.wait_calls >= self.reveal_after_waits
            and all("720p Original size" not in menu.item_names for menu in self.menus)
        ):
            self._show_resolution_menus()


class _FakeCapture:
    def __init__(self, job_dir: Path):
        self.job_dir = job_dir
        self.installed = True

    @staticmethod
    def _mp4_ok(path: Path) -> bool:
        return path.read_bytes()[:12][4:8] == b"ftyp"


def _mp4() -> bytes:
    return b"\x00\x00\x00\x18ftypmp42" + b"x" * 120


def _config(**overrides: Any) -> dict[str, Any]:
    return {
        "download_timeout_seconds": 5,
        "download_menu_item_timeout_ms": 30,
        "size_stability_seconds": 0,
        **overrides,
    }


def test_download_uses_legacy_720p_original_size_after_listener(tmp_path: Path) -> None:
    page = _FakePage(source_dir=tmp_path, mp4=_mp4())
    result = download_generation_result(
        page, _FakeCapture(tmp_path), {"state": RESULT_LOCATED, "menu_id": "target-menu"}, _config()
    )
    assert page.events == ["listener_registered"]
    assert page.clicks == ["Download", "720p Original size"]
    assert result["state"] == "DOWNLOAD_SUCCESS"
    assert result["sha256"]
    assert result["selected_resolution_label"] == "720p Original size"
    assert result["resolution_kind"] == "ORIGINAL_SIZE"
    assert (tmp_path / "flow_original_size.mp4").is_file()


def test_download_ignores_another_historical_cards_open_menu(tmp_path: Path) -> None:
    page = _FakePage(source_dir=tmp_path, mp4=_mp4())
    # A second visible menu belongs to a different historical result card.
    # The current job must still click Download only in target-menu.
    page.menus.insert(0, _FakeMenu(page, ["Download"], menu_id="historical-menu"))
    result = download_generation_result(
        page, _FakeCapture(tmp_path),
        {"state": RESULT_LOCATED, "menu_id": "target-menu"}, _config()
    )
    assert result["state"] == "DOWNLOAD_SUCCESS"
    assert page.clicks == ["Download", "720p Original size"]


def test_original_size_item_waits_for_async_menu_render(tmp_path: Path) -> None:
    page = _FakePage(source_dir=tmp_path, mp4=_mp4(), reveal_after_waits=2)
    result = download_generation_result(
        page, _FakeCapture(tmp_path), {"state": RESULT_LOCATED, "menu_id": "target-menu"}, _config()
    )
    assert page.wait_calls >= 2
    assert result["state"] == "DOWNLOAD_SUCCESS"
    assert page.clicks.count("720p Original size") == 1


def test_new_1k_original_size_label_is_selected_and_reported(tmp_path: Path) -> None:
    page = _FakePage(
        source_dir=tmp_path,
        mp4=_mp4(),
        filename="flow_1k.mp4",
        resolution_items=["1K Original size", "2K Upscaled", "4K Upscaled"],
        hidden_resolution_menus=2,
    )
    result = download_generation_result(
        page, _FakeCapture(tmp_path), {"state": RESULT_LOCATED, "menu_id": "target-menu"}, _config()
    )
    assert result["state"] == "DOWNLOAD_SUCCESS"
    assert page.clicks == ["Download", "1K Original size"]
    assert result["resolution_kind"] == "ORIGINAL_SIZE"
    assert result["selected_resolution_label"] == "1K Original size"
    assert result["filename"] == "flow_1k.mp4"



def test_upscaled_only_menu_fails_closed_without_selecting_upscale(tmp_path: Path) -> None:
    page = _FakePage(source_dir=tmp_path, mp4=_mp4(), resolution_items=["2K Upscaled", "4K Upscaled"])
    with pytest.raises(FlowResultError, match=r"expected exactly one Original size option.*visible_match_count=0"):
        download_generation_result(
            page, _FakeCapture(tmp_path), {"state": RESULT_LOCATED, "menu_id": "target-menu"}, _config()
        )
    assert page.clicks == ["Download"]


def test_multiple_original_size_labels_fail_closed(tmp_path: Path) -> None:
    page = _FakePage(
        source_dir=tmp_path,
        mp4=_mp4(),
        resolution_items=["720p Original size", "1K Original size", "2K Upscaled"],
    )
    with pytest.raises(FlowResultError, match=r"expected exactly one Original size option.*visible_match_count=2"):
        download_generation_result(
            page, _FakeCapture(tmp_path), {"state": RESULT_LOCATED, "menu_id": "target-menu"}, _config()
        )
    assert page.clicks == ["Download"]


def test_download_fails_closed_when_original_size_item_is_absent(tmp_path: Path) -> None:
    page = _FakePage(source_dir=tmp_path, mp4=_mp4(), resolution_items=[])
    with pytest.raises(FlowResultError, match=r"expected exactly one Original size option.*visible_match_count=0") as exc:
        download_generation_result(
            page, _FakeCapture(tmp_path), {"state": RESULT_LOCATED, "menu_id": "target-menu"}, _config()
        )
    assert exc.value.state == DOWNLOAD_FAILED
    assert page.clicks == ["Download"]


def test_download_fails_closed_when_active_menu_has_duplicate_original_size_items(tmp_path: Path) -> None:
    page = _FakePage(
        source_dir=tmp_path,
        mp4=_mp4(),
        resolution_items=["720p Original size", "720p Original size"],
    )
    with pytest.raises(FlowResultError, match=r"expected exactly one Original size option.*visible_match_count=2") as exc:
        download_generation_result(
            page, _FakeCapture(tmp_path), {"state": RESULT_LOCATED, "menu_id": "target-menu"}, _config()
        )
    assert exc.value.state == DOWNLOAD_FAILED
    assert page.clicks == ["Download"]
    assert "page_exact_role_matches" in str(exc.value)


def test_download_fails_closed_without_browser_download_event(tmp_path: Path) -> None:
    page = _FakePage(source_dir=tmp_path, mp4=_mp4(), fail=True)
    with pytest.raises(FlowResultError) as exc:
        download_generation_result(
            page, _FakeCapture(tmp_path), {"state": RESULT_LOCATED, "menu_id": "target-menu"}, _config()
        )
    assert exc.value.state == DOWNLOAD_FAILED
    assert page.clicks == ["Download"]


def test_stale_file_is_not_current_result(tmp_path: Path) -> None:
    stale = tmp_path / "old_run.mp4"
    stale.write_bytes(b"old")
    page = _FakePage(source_dir=tmp_path, mp4=_mp4(), filename="flow_new.mp4")
    result = download_generation_result(
        page, _FakeCapture(tmp_path), {"state": RESULT_LOCATED, "menu_id": "target-menu"}, _config()
    )
    assert result["filename"] == "flow_new.mp4"
    assert stale.read_bytes() == b"old"


def test_no_duplicate_720p_click(tmp_path: Path) -> None:
    page = _FakePage(source_dir=tmp_path, mp4=_mp4())
    download_generation_result(
        page, _FakeCapture(tmp_path), {"state": RESULT_LOCATED, "menu_id": "target-menu"}, _config()
    )
    assert page.clicks.count("720p Original size") == 1


def test_moov_not_at_end_is_still_valid(tmp_path: Path) -> None:
    path = tmp_path / "moov_early.mp4"
    path.write_bytes(b"\x00\x00\x00\x18ftypmp42moov" + b"x" * 5000)
    assert DownloadCapture._mp4_ok(path)


def test_cdp_saved_file_is_accepted_when_save_as_raises(tmp_path: Path) -> None:
    page = _FakePage(source_dir=tmp_path, mp4=_mp4(), filename="cdp_saved.mp4")

    def save_then_raise(target: str) -> None:
        Path(target).write_bytes(_mp4())
        raise RuntimeError("artifact already consumed by CDP")

    page.download.save_as = save_then_raise  # type: ignore[assignment]
    result = download_generation_result(
        page, _FakeCapture(tmp_path), {"state": RESULT_LOCATED, "menu_id": "target-menu"}, _config()
    )
    assert result["state"] == "DOWNLOAD_SUCCESS"
    assert result["filename"] == "cdp_saved.mp4"
    assert result["sha256"]


def test_generation_and_download_states_remain_independent() -> None:
    states = classify_states(
        submitted=True,
        generation_evidence=True,
        downloaded=False,
        draft_saved=False,
    )
    assert states["flow_submission_state"] == "SUBMITTED"
    assert states["flow_generation_state"] == "GENERATED_WITH_EVIDENCE"
    assert states["download_state"] == DOWNLOAD_FAILED

    no_result = classify_states(
        submitted=True,
        generation_evidence=False,
        downloaded=False,
        draft_saved=False,
    )
    assert no_result["flow_generation_state"] == "SUBMITTED_UNVERIFIED"
    assert no_result["download_state"] == "NOT_ATTEMPTED"


def test_download_error_is_not_recorded_as_flow_platform_error(tmp_path: Path) -> None:
    from wechat_video.micro_visual_flow_identity import FlowGenerationCapture

    page = type("Page", (), {"url": "https://flow.google.com/project/test"})()
    capture = FlowGenerationCapture(
        page,
        tmp_path,
        {"model": "Omni Flash 1.2", "duration_seconds": 15, "aspect_ratio": "9:16",
         "resolution": "720p", "output_count": 1},
        "test prompt",
    )
    event = capture.finalize(
        "FAILED",
        error="720p item absent",
        result_state="RESULT_LOCATED",
        download_state="DOWNLOAD_FAILED",
        failure_stage="DOWNLOAD",
    )
    assert event["flow_generation_status"] == "FAILED"
    assert event["flow_platform_error"] is None
    assert event["flow_result_state"] == "RESULT_LOCATED"
    assert event["flow_download_state"] == "DOWNLOAD_FAILED"
    assert event["flow_failure_stage"] == "DOWNLOAD"
    assert event["workflow_error"] == "720p item absent"
