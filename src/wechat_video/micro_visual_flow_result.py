"""Locate a Flow generation result and download only that result.

The result tile is identified by its aria-label (not by body text or <video>).
Its Download action lives in a hover-only More options menu. Generation state,
result-location state and download state are kept separate.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from .micro_visual_download import _sha256

RESULT_TILE_SELECTOR = 'flow-grid-tile-container[aria-label="Create microscopic video with text"]'
GENERIC_TILE_SELECTOR = 'flow-grid-tile-container'
RESULT_LOCATED = "RESULT_LOCATED"
RESULT_NOT_LOCATED = "RESULT_NOT_LOCATED"
DOWNLOAD_SUCCESS = "DOWNLOAD_SUCCESS"
DOWNLOAD_FAILED = "DOWNLOAD_FAILED"


class FlowResultError(RuntimeError):
    def __init__(self, state: str, message: str):
        super().__init__(message)
        self.state = state


def locate_generation_result(
    page: Any,
    config: dict[str, Any],
    *,
    timeout_seconds: float = 300,
    expected_prompt: str | None = None,
) -> dict[str, Any]:
    """Find this job's result tile and confirm its Download menu item exists.

    When ``expected_prompt`` is supplied, tiles are identified by their Reuse
    prompt text instead of by a hard-coded aria-label, so historical tiles
    cannot be mistaken for the current generation.
    """
    deadline = time.monotonic() + max(1.0, float(timeout_seconds))
    last_reason = "no result tile"
    import re

    while time.monotonic() < deadline:
        tiles = page.locator(GENERIC_TILE_SELECTOR if expected_prompt else RESULT_TILE_SELECTOR)
        count = tiles.count()
        if expected_prompt:
            normalized_expected = re.sub(r"\n\s*\n", "\n", expected_prompt.strip())
            matched_index = None
            for index in range(count):
                tile = tiles.nth(index)
                try:
                    tile.hover(timeout=8000)
                    page.wait_for_timeout(300)
                    tile.get_by_role("button", name="Reuse prompt").click(timeout=8000)
                    page.wait_for_timeout(400)
                    box = page.locator("[role='textbox'][aria-label='What do you want to create?']")
                    text = re.sub(r"\n\s*\n", "\n", box.first.inner_text()).strip()
                    if text == normalized_expected:
                        matched_index = index
                        break
                except Exception:
                    continue
            if matched_index is None:
                last_reason = "no tile matched the expected prompt"
                page.wait_for_timeout(2000)
                continue
            tile = tiles.nth(matched_index)
            try:
                tile.hover(timeout=8000)
                menu = tile.locator('button[aria-label="More options"]')
                if menu.count() != 1 or not menu.first.is_visible():
                    last_reason = "More options control hidden"
                    page.wait_for_timeout(2000)
                    continue
                menu.first.click(timeout=8000)
                item = page.get_by_role("menuitem", name="Download")
                if item.count() == 1:
                    return {
                        "state": RESULT_LOCATED,
                        "tile_selector": GENERIC_TILE_SELECTOR,
                        "tile_index": matched_index,
                        "tile_aria": tile.get_attribute("aria-label"),
                        "download_menu_item": "Download",
                    }
                last_reason = "Download menu item missing"
            except Exception as exc:
                last_reason = f"tile interaction failed: {exc}"
        elif count == 1:
            tile = tiles.first
            tile.hover(timeout=8000)
            menu = tile.locator('button[aria-label="More options"]')
            if menu.count() == 1 and menu.first.is_visible():
                menu.first.click(timeout=8000)
                item = page.get_by_role("menuitem", name="Download")
                if item.count() == 1:
                    return {
                        "state": RESULT_LOCATED,
                        "tile_selector": RESULT_TILE_SELECTOR,
                        "tile_label": "Create microscopic video with text",
                        "download_menu_item": "Download",
                    }
                last_reason = "Download menu item missing"
            else:
                last_reason = "More options control hidden"
        elif count > 1:
            last_reason = f"ambiguous result tiles: {count}"
        page.wait_for_timeout(2000)
    return {"state": RESULT_NOT_LOCATED, "reason": last_reason}


def download_generation_result(
    page: Any,
    capture: Any,
    located: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any]:
    """Follow the real UI: Download -> 720p Original size -> Playwright download.

    The download listener is registered before selecting 720p, which is the
    action that actually starts the browser download.
    """
    if located.get("state") != RESULT_LOCATED:
        raise FlowResultError(DOWNLOAD_FAILED, "no confirmed result to download")
    job_dir: Path = capture.job_dir
    before_files = {p.name for p in job_dir.iterdir() if p.is_file()}
    item = page.get_by_role("menuitem", name="Download")
    if item.count() != 1:
        raise FlowResultError(DOWNLOAD_FAILED, "download menu item is no longer unique")
    item.first.click(timeout=10000)
    page.wait_for_timeout(500)

    resolution = page.get_by_role("menuitem", name="720p Original size")
    if resolution.count() != 1:
        raise FlowResultError(DOWNLOAD_FAILED, "720p Original size option is not unique")

    timeout_ms = int(float(config.get("download_timeout_seconds", 180)) * 1000)
    try:
        with page.expect_download(timeout=timeout_ms) as download_info:
            resolution.first.click(timeout=10000)
        download = download_info.value
    except Exception as exc:  # noqa: BLE001 - fail closed, never retry the click
        raise FlowResultError(
            DOWNLOAD_FAILED, f"no browser download after selecting 720p: {exc}"
        ) from exc

    filename = Path(download.suggested_filename or "flow_720p.mp4").name
    if not filename.lower().endswith(".mp4") or filename.endswith(".crdownload"):
        raise FlowResultError(DOWNLOAD_FAILED, "download is not a completed MP4")
    target = (job_dir / filename).resolve()
    if target.parent != job_dir.resolve():
        raise FlowResultError(DOWNLOAD_FAILED, "download path escaped the job directory")
    if not target.exists():
        try:
            download.save_as(str(target))
        except Exception:  # noqa: BLE001 - CDP may already have saved the file
            pass
    if not target.exists():
        new_files = [
            p for p in job_dir.iterdir()
            if p.is_file() and p.name not in before_files
            and p.suffix.lower() == ".mp4" and not p.name.endswith(".crdownload")
        ]
        if len(new_files) != 1:
            raise FlowResultError(DOWNLOAD_FAILED, "no unique new MP4 in the job directory")
        target = new_files[0].resolve()

    first = target.stat().st_size
    page.wait_for_timeout(int(float(config.get("size_stability_seconds", 1)) * 1000))
    second = target.stat().st_size
    if first <= 0 or first != second:
        raise FlowResultError(DOWNLOAD_FAILED, "downloaded file size is unstable or empty")
    if not getattr(capture, "_mp4_ok", lambda _: True)(target):
        raise FlowResultError(DOWNLOAD_FAILED, "downloaded file is not a readable MP4")
    return {
        "state": DOWNLOAD_SUCCESS,
        "path": str(target),
        "filename": filename,
        "guid": "",
        "size": second,
        "sha256": _sha256(target),
    }


def classify_states(
    *, submitted: bool, generation_evidence: bool, downloaded: bool, draft_saved: bool
) -> dict[str, str]:
    """Separate the four independent lifecycle states."""
    return {
        "flow_submission_state": "SUBMITTED" if submitted else "NOT_SUBMITTED",
        "flow_generation_state": (
            "GENERATED_WITH_EVIDENCE" if generation_evidence else
            "SUBMITTED_UNVERIFIED" if submitted else "NOT_SUBMITTED"
        ),
        "download_state": DOWNLOAD_SUCCESS if downloaded else DOWNLOAD_FAILED,
        "draft_state": "DRAFT_SAVED" if draft_saved else "NOT_SAVED",
    }
