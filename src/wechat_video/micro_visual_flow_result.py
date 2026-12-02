"""Locate a Flow generation result and download only that result.

The result tile is identified by its aria-label (not by body text or <video>).
Its Download action lives in a hover-only More options menu. Generation state,
result-location state and download state are kept separate.
"""
from __future__ import annotations

import re
import time
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from .micro_visual_download import _sha256

RESULT_TILE_SELECTOR = 'flow-grid-tile-container[aria-label="Create microscopic video with text"]'
GENERIC_TILE_SELECTOR = 'flow-grid-tile-container'
RESULT_LOCATED = "RESULT_LOCATED"
RESULTS_LOCATED = "RESULTS_LOCATED"
RESULT_NOT_LOCATED = "RESULT_NOT_LOCATED"
DOWNLOAD_SUCCESS = "DOWNLOAD_SUCCESS"
DOWNLOAD_FAILED = "DOWNLOAD_FAILED"

# Flow has used both the legacy "720p Original size" label and the newer
# "1K Original size" label. Match only the native/original-size choice; never
# match an upscaled option such as "2K Upscaled" or "4K Upscaled".
ORIGINAL_SIZE_MENU_ITEM = re.compile(
    r"^(?:(?:\d+(?:\.\d+)?\s*[kK]|\d{3,4}\s*[pP])\s+)?Original\s+size$",
    re.IGNORECASE,
)


class FlowResultError(RuntimeError):
    def __init__(self, state: str, message: str):
        super().__init__(message)
        self.state = state



def _visible_menu_item_matches(page: Any, name: Any) -> tuple[list[Any], int]:
    """Return exact, visible menu items only from visible menu containers."""
    matches: list[Any] = []
    visible_menu_count = 0
    try:
        menus = page.get_by_role("menu")
        for menu_index in range(int(menus.count())):
            menu = menus.nth(menu_index)
            try:
                if not menu.is_visible():
                    continue
                visible_menu_count += 1
                items = menu.get_by_role("menuitem", name=name, exact=True)
                for item_index in range(int(items.count())):
                    item = items.nth(item_index)
                    if item.is_visible():
                        matches.append(item)
            except Exception:  # noqa: BLE001 - transient menus are retried by caller
                continue
    except Exception:  # noqa: BLE001 - missing menu role fails closed
        return [], visible_menu_count
    return matches, visible_menu_count


def _menu_for_trigger(page: Any, trigger: Any) -> tuple[Any, str]:
    """Resolve only the menu explicitly owned by this More options button.

    Flow renders menus in a portal, so descendant scoping is not reliable.
    Use the accessibility relationship (aria-controls / aria-labelledby);
    never fall back to a page-wide visible-menu search.
    """
    controls = str(trigger.get_attribute("aria-controls") or "").split()
    trigger_id = str(trigger.get_attribute("id") or "").strip()
    labelledby = {trigger_id} if trigger_id else set()
    if controls:
        candidates = controls
    elif trigger_id:
        candidates = [""]
    else:
        raise FlowResultError(
            DOWNLOAD_FAILED,
            "More options button has no stable menu accessibility relationship",
        )

    matches = []
    if controls:
        for menu_id in candidates:
            menu = page.locator(
                f'[role="menu"][id="{menu_id.replace(chr(34), "")}"]'
            )
            if menu.count() == 1 and menu.first.is_visible():
                matches.append((menu.first, menu_id))
    else:
        menus = page.get_by_role("menu")
        for index in range(int(menus.count())):
            menu = menus.nth(index)
            try:
                if not menu.is_visible():
                    continue
                owner_ids = set(str(menu.get_attribute("aria-labelledby") or "").split())
                if owner_ids & labelledby:
                    menu_id = str(menu.get_attribute("id") or "").strip()
                    if menu_id:
                        matches.append((menu, menu_id))
            except Exception:
                continue
    if len(matches) != 1:
        raise FlowResultError(
            DOWNLOAD_FAILED,
            "could not uniquely bind the opened Flow menu to its More options button; "
            f"matched_menus={len(matches)}",
        )
    return matches[0]


def _wait_for_menu_for_trigger(
    page: Any,
    trigger: Any,
    *,
    timeout_ms: int = 8000,
) -> tuple[Any, str]:
    """Wait for the menu explicitly owned by a trigger to become visible.

    Only a temporarily missing association (zero matching visible menus) is
    retried. Missing accessibility ownership and ambiguous associations still
    fail immediately; retries never broaden the lookup to page-wide menu items.
    """
    timeout_ms = max(1, int(timeout_ms))
    deadline = time.monotonic() + timeout_ms / 1000.0
    last_error: FlowResultError | None = None
    while True:
        try:
            return _menu_for_trigger(page, trigger)
        except FlowResultError as exc:
            if "matched_menus=0" not in str(exc):
                raise
            last_error = exc

        remaining_ms = int((deadline - time.monotonic()) * 1000)
        if remaining_ms <= 0:
            detail = str(last_error) if last_error else "menu did not appear"
            raise FlowResultError(
                DOWNLOAD_FAILED,
                f"timed out waiting for the trigger-bound Flow menu; {detail}",
            ) from last_error
        wait_ms = min(100, max(1, remaining_ms))
        try:
            page.wait_for_timeout(wait_ms)
        except Exception:  # noqa: BLE001 - support limited Playwright wrappers
            time.sleep(min(0.05, wait_ms / 1000.0))


def _wait_for_scoped_menu_item(
    menu: Any, name: Any, *, timeout_ms: int = 8000, label: str | None = None
) -> Any:
    """Wait for one exact item inside the menu bound to the selected result card."""
    deadline = time.monotonic() + max(1, int(timeout_ms)) / 1000.0
    while True:
        try:
            items = menu.get_by_role("menuitem", name=name, exact=True)
            visible = [
                items.nth(index) for index in range(int(items.count()))
                if items.nth(index).is_visible()
            ]
        except Exception:
            visible = []
        if len(visible) == 1:
            return visible[0]
        if time.monotonic() >= deadline:
            break
        time.sleep(0.05)
    raise FlowResultError(
        DOWNLOAD_FAILED,
        f"expected exactly one {label or repr(name)} in the selected card's menu; "
        f"visible_match_count={len(visible)}",
    )


def _menu_item_diagnostics(page: Any, name: Any) -> dict[str, Any]:
    """Collect menu labels/counts only; never capture prompt or credential data."""
    try:
        page_matches = int(
            page.get_by_role("menuitem", name=name, exact=True).count()
        )
    except Exception:
        page_matches = -1
    snapshot: dict[str, Any] = {}
    script = """() => {
      const visible = (el) => {
        const rect = el.getBoundingClientRect();
        const style = getComputedStyle(el);
        return rect.width > 0 && rect.height > 0 &&
          style.visibility !== 'hidden' && style.display !== 'none';
      };
      const menus = [...document.querySelectorAll('[role="menu"]')].filter(visible);
      return {
        visible_menu_count: menus.length,
        visible_menus: menus.slice(0, 8).map((menu, index) => ({
          index,
          items: [...menu.querySelectorAll('[role="menuitem"]')]
            .filter(visible).slice(0, 20)
            .map(item => (item.innerText || item.getAttribute('aria-label') || '')
              .trim().slice(0, 120))
        }))
      };
    }"""
    try:
        value = page.evaluate(script)
        if isinstance(value, dict):
            snapshot = value
    except Exception as exc:  # noqa: BLE001 - diagnostics must not mask the failure
        snapshot = {"dom_snapshot_error": type(exc).__name__}
    matches, visible_menu_count = _visible_menu_item_matches(page, name)
    return {
        "page_exact_role_matches": page_matches,
        "visible_menu_count": visible_menu_count,
        "visible_match_count": len(matches),
        **snapshot,
    }


def _wait_for_unique_visible_menu_item(
    page: Any,
    name: Any,
    *,
    timeout_ms: int = 8000,
    diagnostic_label: str | None = None,
) -> Any:
    """Wait for exactly one visible exact-name/pattern item in a visible role=menu."""
    timeout_ms = max(1, int(timeout_ms))
    deadline = time.monotonic() + timeout_ms / 1000.0
    last_count = 0
    while True:
        matches, _visible_menu_count = _visible_menu_item_matches(page, name)
        last_count = len(matches)
        if last_count == 1:
            return matches[0]
        if time.monotonic() >= deadline:
            break
        try:
            page.wait_for_timeout(min(200, max(1, int((deadline - time.monotonic()) * 1000))))
        except Exception:  # noqa: BLE001 - fallback for limited Playwright wrappers
            time.sleep(0.05)

    diagnostics = _menu_item_diagnostics(page, name)
    item_label = diagnostic_label or repr(name)
    if last_count > 1:
        reason = f"ambiguous visible {item_label} items in active Flow menus"
    else:
        reason = f"{item_label} did not become visible in an active Flow menu"
    raise FlowResultError(
        DOWNLOAD_FAILED,
        f"{reason}; visible_match_count={last_count}; diagnostics={diagnostics}",
    )


PROMPT_MATCH_MIN_SCORE = 0.70
PROMPT_MATCH_TIE_EPSILON = 1e-6


def _normalize_prompt_match(value: str) -> str:
    """Normalize cosmetic UI differences without discarding prompt wording."""
    normalized = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return "".join(character for character in normalized if character.isalnum())


def _prompt_similarity(expected: str, candidate: str) -> float:
    """Score two prompts using ordered text and character-trigram overlap."""
    left = _normalize_prompt_match(expected)
    right = _normalize_prompt_match(candidate)
    if not left or not right:
        return 0.0

    sequence_score = SequenceMatcher(None, left, right, autojunk=False).ratio()
    if min(len(left), len(right)) < 3:
        ngram_score = sequence_score
    else:
        left_grams = {left[index:index + 3] for index in range(len(left) - 2)}
        right_grams = {right[index:index + 3] for index in range(len(right) - 2)}
        denominator = len(left_grams) + len(right_grams)
        ngram_score = (
            2.0 * len(left_grams & right_grams) / denominator
            if denominator else 0.0
        )
    length_score = min(len(left), len(right)) / max(len(left), len(right))
    return round(
        0.65 * sequence_score + 0.25 * ngram_score + 0.10 * length_score,
        6,
    )


def _locate_expected_prompt_result(
    page: Any,
    config: dict[str, Any],
    *,
    timeout_seconds: float,
    expected_prompt: str,
) -> dict[str, Any]:
    """Fuzzy-rank visible cards; retain every candidate tied for the best accepted score."""
    deadline = time.monotonic() + max(1.0, float(timeout_seconds))
    tiles = page.locator(GENERIC_TILE_SELECTOR)
    while time.monotonic() < deadline:
        count = int(tiles.count())
        if count > 0:
            break
        try:
            page.wait_for_timeout(300)
        except Exception:
            time.sleep(0.3)
    else:
        return {"state": RESULT_NOT_LOCATED, "reason": "no result tiles became visible"}

    candidates: list[dict[str, Any]] = []
    unreadable_indices: list[int] = []
    textbox_selector = "[role='textbox'][aria-label='What do you want to create?']"
    for index in range(count):
        tile = tiles.nth(index)
        try:
            tile.hover(timeout=8000)
            page.wait_for_timeout(200)
            tile.get_by_role("button", name="Reuse prompt").click(timeout=8000)
            page.wait_for_timeout(300)
            box = page.locator(textbox_selector)
            candidate_prompt = str(box.first.inner_text() or "").strip()
            if not candidate_prompt:
                unreadable_indices.append(index)
                continue
            candidates.append({
                "index": index,
                "score": _prompt_similarity(expected_prompt, candidate_prompt),
            })
        except Exception:
            unreadable_indices.append(index)

    if not candidates:
        return {
            "state": RESULT_NOT_LOCATED,
            "reason": (
                "no result card exposed a readable Reuse prompt; "
                f"tiles={count}; unreadable_indices={unreadable_indices[:20]}"
            ),
        }

    ranked = sorted(candidates, key=lambda item: (-item["score"], item["index"]))
    best = ranked[0]
    best_score = float(best["score"])
    top_scores = [
        {"tile_index": item["index"], "score": item["score"]}
        for item in ranked[:5]
    ]
    if best_score < PROMPT_MATCH_MIN_SCORE:
        return {
            "state": RESULT_NOT_LOCATED,
            "reason": (
                "best result-card prompt similarity is below the acceptance threshold; "
                f"best_score={best_score:.6f}; threshold={PROMPT_MATCH_MIN_SCORE:.2f}; "
                f"top_candidates={top_scores}"
            ),
        }
    accepted_candidates = [
        item for item in ranked
        if float(item["score"]) >= PROMPT_MATCH_MIN_SCORE
    ]
    if len(accepted_candidates) > 1:
        # The user explicitly prefers reviewing every sufficiently matching
        # result rather than having the program choose one. Include every card
        # that clears the minimum threshold, not only cards tied for first.
        accepted_candidates = sorted(
            accepted_candidates, key=lambda item: item["index"]
        )
        return {
            "state": RESULTS_LOCATED,
            "reason": (
                "all result cards meeting the prompt similarity threshold "
                "will be processed as separate drafts for manual review"
            ),
            "tile_selector": GENERIC_TILE_SELECTOR,
            "tile_total_count": count,
            "prompt_match_method": "normalized_sequence_and_char_trigram",
            "prompt_match_score": best_score,
            "prompt_match_threshold": PROMPT_MATCH_MIN_SCORE,
            "prompt_candidate_count": len(candidates),
            "accepted_candidate_count": len(accepted_candidates),
            "prompt_top_candidates": top_scores,
            "result_candidates": [
                {
                    "tile_index": int(item["index"]),
                    "prompt_match_score": float(item["score"]),
                    "prompt_match_threshold": PROMPT_MATCH_MIN_SCORE,
                    "prompt_match_method": "normalized_sequence_and_char_trigram",
                    "prompt_candidate_count": len(candidates),
                    "tile_total_count": count,
                    "candidate_rank": rank,
                    "candidate_total": len(accepted_candidates),
                }
                for rank, item in enumerate(accepted_candidates, start=1)
            ],
        }

    matched_index = int(best["index"])
    tile = tiles.nth(matched_index)
    try:
        tile.hover(timeout=8000)
        menu_button = tile.locator('button[aria-label="More options"]')
        if menu_button.count() != 1 or not menu_button.first.is_visible():
            return {
                "state": RESULT_NOT_LOCATED,
                "reason": f"best-matched tile {matched_index} has no unique visible More options control",
                "prompt_match_score": best_score,
                "prompt_top_candidates": top_scores,
            }
        menu_button = menu_button.first
        menu_button.click(timeout=8000)
        bound_menu, bound_menu_id = _wait_for_menu_for_trigger(
            page,
            menu_button,
            timeout_ms=int(config.get("download_menu_item_timeout_ms", 5000)),
        )
        _wait_for_scoped_menu_item(
            bound_menu,
            "Download",
            timeout_ms=int(config.get("download_menu_item_timeout_ms", 5000)),
            label="Download",
        )
    except Exception as exc:  # noqa: BLE001 - keep menu binding fail-closed
        return {
            "state": RESULT_NOT_LOCATED,
            "reason": f"best-matched tile menu could not be safely bound: {exc}",
            "prompt_match_score": best_score,
            "prompt_top_candidates": top_scores,
        }

    return {
        "state": RESULT_LOCATED,
        "tile_selector": GENERIC_TILE_SELECTOR,
        "tile_index": matched_index,
        "tile_aria": tile.get_attribute("aria-label"),
        "menu_id": bound_menu_id,
        "download_menu_item": "Download",
        "menu_scope": "trigger_aria_relationship",
        "prompt_match_method": "normalized_sequence_and_char_trigram",
        "prompt_match_score": best_score,
        "prompt_match_threshold": PROMPT_MATCH_MIN_SCORE,
        "prompt_candidate_count": len(candidates),
        "prompt_top_candidates": top_scores,
        "tile_total_count": count,
        "candidate_rank": 1,
        "candidate_total": 1,
    }


def open_result_candidate_menu(
    page: Any,
    config: dict[str, Any],
    candidate: dict[str, Any],
    *,
    expected_prompt: str,
) -> dict[str, Any]:
    """Revalidate one tied candidate, then open only that card's Download menu."""
    try:
        tile_index = int(candidate["tile_index"])
        expected_tile_count = int(candidate.get("tile_total_count") or 0)
        expected_score = float(candidate.get("prompt_match_score") or 0.0)
    except (KeyError, TypeError, ValueError):
        return {
            "state": RESULT_NOT_LOCATED,
            "reason": "candidate is missing a valid tile index or prompt score",
        }

    tiles = page.locator(GENERIC_TILE_SELECTOR)
    tile_count = int(tiles.count())
    if tile_index < 0 or tile_index >= tile_count or (
        expected_tile_count and tile_count != expected_tile_count
    ):
        return {
            "state": RESULT_NOT_LOCATED,
            "reason": (
                "result grid changed after candidate ranking; "
                f"expected_tiles={expected_tile_count}; actual_tiles={tile_count}"
            ),
        }

    textbox_selector = "[role='textbox'][aria-label='What do you want to create?']"
    try:
        tile = tiles.nth(tile_index)
        tile.hover(timeout=8000)
        page.wait_for_timeout(200)
        tile.get_by_role("button", name="Reuse prompt").click(timeout=8000)
        page.wait_for_timeout(300)
        box = page.locator(textbox_selector)
        candidate_prompt = str(box.first.inner_text() or "").strip()
        current_score = _prompt_similarity(expected_prompt, candidate_prompt)
    except Exception as exc:  # noqa: BLE001 - a changed card must not be guessed
        return {
            "state": RESULT_NOT_LOCATED,
            "reason": f"could not revalidate tied result card {tile_index}: {exc}",
        }

    if (
        current_score < PROMPT_MATCH_MIN_SCORE
        or abs(current_score - expected_score) > PROMPT_MATCH_TIE_EPSILON
    ):
        return {
            "state": RESULT_NOT_LOCATED,
            "reason": (
                f"candidate card {tile_index} changed after ranking; "
                f"ranked_score={expected_score:.6f}; current_score={current_score:.6f}"
            ),
        }

    try:
        # Reacquire the tile after Reuse prompt updates the composer DOM.
        tile = page.locator(GENERIC_TILE_SELECTOR).nth(tile_index)
        tile.hover(timeout=8000)
        menu_button = tile.locator('button[aria-label="More options"]')
        if menu_button.count() != 1 or not menu_button.first.is_visible():
            return {
                "state": RESULT_NOT_LOCATED,
                "reason": f"tied result card {tile_index} has no unique visible More options control",
            }
        menu_button = menu_button.first
        menu_button.click(timeout=8000)
        bound_menu, bound_menu_id = _wait_for_menu_for_trigger(
            page,
            menu_button,
            timeout_ms=int(config.get("download_menu_item_timeout_ms", 5000)),
        )
        _wait_for_scoped_menu_item(
            bound_menu,
            "Download",
            timeout_ms=int(config.get("download_menu_item_timeout_ms", 5000)),
            label="Download",
        )
    except Exception as exc:  # noqa: BLE001 - retain strict card/menu association
        return {
            "state": RESULT_NOT_LOCATED,
            "reason": f"candidate card {tile_index} menu could not be safely bound: {exc}",
        }

    return {
        **candidate,
        "state": RESULT_LOCATED,
        "tile_selector": GENERIC_TILE_SELECTOR,
        "tile_aria": tile.get_attribute("aria-label"),
        "menu_id": bound_menu_id,
        "download_menu_item": "Download",
        "menu_scope": "trigger_aria_relationship",
    }


def locate_generation_result(
    page: Any,
    config: dict[str, Any],
    *,
    timeout_seconds: float = 300,
    expected_prompt: str | None = None,
) -> dict[str, Any]:
    """Find this job's result tile and confirm its card-bound Download menu.

    With an expected prompt, every visible card's Reuse prompt is scored.
    A unique best candidate is returned with its card-bound menu open. If the
    highest score is tied, every tied top candidate is returned for separate
    download/upload review; lower-scoring candidates are excluded.
    """
    if expected_prompt:
        return _locate_expected_prompt_result(
            page,
            config,
            timeout_seconds=timeout_seconds,
            expected_prompt=expected_prompt,
        )

    deadline = time.monotonic() + max(1.0, float(timeout_seconds))
    last_reason = "no result tile"
    while time.monotonic() < deadline:
        tiles = page.locator(RESULT_TILE_SELECTOR)
        count = tiles.count()
        if count == 1:
            tile = tiles.first
            tile.hover(timeout=8000)
            menu = tile.locator('button[aria-label="More options"]')
            if menu.count() == 1 and menu.first.is_visible():
                menu_button = menu.first
                menu_button.click(timeout=8000)
                try:
                    bound_menu, bound_menu_id = _wait_for_menu_for_trigger(
                        page,
                        menu_button,
                        timeout_ms=int(config.get("download_menu_item_timeout_ms", 5000)),
                    )
                    _wait_for_scoped_menu_item(
                        bound_menu, "Download",
                        timeout_ms=int(config.get("download_menu_item_timeout_ms", 5000)),
                        label="Download",
                    )
                except FlowResultError as exc:
                    last_reason = str(exc)
                else:
                    return {
                        "state": RESULT_LOCATED,
                        "tile_selector": RESULT_TILE_SELECTOR,
                        "tile_label": "Create microscopic video with text",
                        "menu_id": bound_menu_id,
                        "download_menu_item": "Download",
                        "menu_scope": "trigger_aria_relationship",
                    }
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
    """Follow the real UI: Download -> unique Original size -> MP4 validation.

    Original-size labels may include a platform tier (for example 720p or 1K).
    Upscaled choices are never selected. Each action is scoped to a visible
    role=menu, and the listener is registered before the single resolution click.
    """
    if located.get("state") != RESULT_LOCATED:
        raise FlowResultError(DOWNLOAD_FAILED, "no confirmed result to download")
    job_dir: Path = capture.job_dir
    before_files = {p.name for p in job_dir.iterdir() if p.is_file()}
    menu_timeout_ms = int(config.get("download_menu_item_timeout_ms", 8000))
    menu_id = str(located.get("menu_id") or "").strip()
    if not menu_id:
        raise FlowResultError(
            DOWNLOAD_FAILED,
            "located result is missing its card-bound menu identity; refusing page-wide Download",
        )
    bound_menu = page.locator(f'[role="menu"][id="{menu_id.replace(chr(34), "")}"]')
    if bound_menu.count() != 1 or not bound_menu.first.is_visible():
        raise FlowResultError(
            DOWNLOAD_FAILED,
            "the selected result card's bound Download menu is no longer present",
        )
    bound_menu = bound_menu.first
    item = _wait_for_scoped_menu_item(
        bound_menu, "Download", timeout_ms=menu_timeout_ms, label="Download"
    )
    item.click(timeout=10000)

    # Download opens a submenu. Bind that submenu to the exact Download
    # menuitem that was clicked, rather than searching every visible menu.
    resolution_menu, resolution_menu_id = _wait_for_menu_for_trigger(
        page, item, timeout_ms=menu_timeout_ms
    )
    resolution = _wait_for_scoped_menu_item(
        resolution_menu,
        ORIGINAL_SIZE_MENU_ITEM,
        timeout_ms=menu_timeout_ms,
        label="Original size option",
    )
    try:
        selected_resolution_label = str(resolution.inner_text()).strip()
    except Exception:  # noqa: BLE001 - use the accessible label when text is unavailable
        try:
            selected_resolution_label = str(
                resolution.get_attribute("aria-label") or "Original size"
            ).strip()
        except Exception:
            selected_resolution_label = "Original size"

    timeout_ms = int(float(config.get("download_timeout_seconds", 180)) * 1000)
    try:
        with page.expect_download(timeout=timeout_ms) as download_info:
            resolution.click(timeout=10000)
        download = download_info.value
    except Exception as exc:  # noqa: BLE001 - fail closed, never retry the click
        raise FlowResultError(
            DOWNLOAD_FAILED, f"no browser download after selecting Original size: {exc}"
        ) from exc

    filename = Path(download.suggested_filename or "flow_original_size.mp4").name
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
        "resolution_kind": "ORIGINAL_SIZE",
        "selected_resolution_label": selected_resolution_label,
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
        "download_state": (
            DOWNLOAD_SUCCESS if downloaded else
            DOWNLOAD_FAILED if generation_evidence else "NOT_ATTEMPTED"
        ),
        "draft_state": "DRAFT_SAVED" if draft_saved else "NOT_SAVED",
    }
