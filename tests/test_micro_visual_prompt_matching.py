"""Tests for fuzzy Flow result-card prompt matching."""
from __future__ import annotations

from typing import Any

from wechat_video.micro_visual_flow_result import (
    GENERIC_TILE_SELECTOR,
    RESULT_LOCATED,
    RESULTS_LOCATED,
    RESULT_NOT_LOCATED,
    PROMPT_MATCH_MIN_SCORE,
    _prompt_similarity,
    locate_generation_result,
    open_result_candidate_menu,
)


EXPECTED = (
    "Create a detailed microscopic visualization of colloidal micelles spreading "
    "laterally across an oil-water interface, forming a continuous monolayer. "
    "Show gradual particle motion, realistic nanoscale morphology, soft laboratory "
    "lighting, a clean neutral background, and no labels, captions, narration, "
    "or readable text. Use a single continuous 15-second shot."
)


class _Items:
    def __init__(self, items: list[Any]):
        self.items = items

    def count(self) -> int:
        return len(self.items)

    def nth(self, index: int) -> Any:
        return self.items[index]

    @property
    def first(self) -> Any:
        return self.items[0]


class _MenuItem:
    def is_visible(self) -> bool:
        return True


class _Menu:
    def __init__(self, menu_id: str, labelledby: str):
        self.menu_id = menu_id
        self.labelledby = labelledby

    def is_visible(self) -> bool:
        return True

    def get_attribute(self, name: str) -> str | None:
        return {
            "id": self.menu_id,
            "aria-labelledby": self.labelledby,
        }.get(name)

    def get_by_role(self, role: str, *, name: str, exact: bool = False) -> _Items:
        assert role == "menuitem"
        assert name == "Download"
        return _Items([_MenuItem()])


class _ReusePrompt:
    def __init__(self, page: "_Page", index: int):
        self.page = page
        self.index = index

    def click(self, timeout: int | None = None) -> None:
        self.page.current_prompt = self.page.prompts[self.index]
        self.page.reuse_clicks.append(self.index)


class _MoreOptions:
    def __init__(self, page: "_Page", index: int):
        self.page = page
        self.index = index

    def count(self) -> int:
        return 1

    @property
    def first(self) -> "_MoreOptions":
        return self

    def is_visible(self) -> bool:
        return True

    def get_attribute(self, name: str) -> str | None:
        return f"more-options-{self.index}" if name == "id" else None

    def click(self, timeout: int | None = None) -> None:
        self.page.more_clicks.append(self.index)
        # Keep another card's menu visible to prove the opened menu is selected
        # through aria-labelledby, not through page-wide menu ordering. The
        # historical menu belongs to a different trigger; two visible menus
        # claiming the same trigger would correctly be treated as ambiguous.
        self.page.menus = [
            _Menu("historical-menu", "more-options-historical"),
            _Menu(f"selected-menu-{self.index}", f"more-options-{self.index}"),
        ]


class _Tile:
    def __init__(self, page: "_Page", index: int):
        self.page = page
        self.index = index

    def hover(self, timeout: int | None = None) -> None:
        self.page.hovered.append(self.index)

    def get_by_role(self, role: str, *, name: str, exact: bool = False) -> _ReusePrompt:
        assert role == "button"
        assert name == "Reuse prompt"
        return _ReusePrompt(self.page, self.index)

    def locator(self, selector: str) -> _MoreOptions:
        assert selector == 'button[aria-label="More options"]'
        return _MoreOptions(self.page, self.index)

    def get_attribute(self, name: str) -> str | None:
        return f"result-tile-{self.index}" if name == "aria-label" else None


class _TileList(_Items):
    def __init__(self, page: "_Page"):
        super().__init__([_Tile(page, index) for index in range(len(page.prompts))])


class _Textbox:
    def __init__(self, page: "_Page"):
        self.page = page

    @property
    def first(self) -> "_Textbox":
        return self

    def inner_text(self) -> str:
        return self.page.current_prompt


class _Page:
    def __init__(self, prompts: list[str]):
        self.prompts = prompts
        self.current_prompt = ""
        self.reuse_clicks: list[int] = []
        self.more_clicks: list[int] = []
        self.hovered: list[int] = []
        self.menus: list[_Menu] = []
        self.wait_calls = 0

    def locator(self, selector: str) -> Any:
        if selector == GENERIC_TILE_SELECTOR:
            return _TileList(self)
        if selector == "[role='textbox'][aria-label='What do you want to create?']":
            return _Textbox(self)
        raise AssertionError(f"unexpected selector: {selector}")

    def get_by_role(self, role: str) -> _Items:
        assert role == "menu"
        return _Items(self.menus)

    def wait_for_timeout(self, milliseconds: int) -> None:
        self.wait_calls += 1


def test_prompt_similarity_normalizes_cosmetic_ui_differences() -> None:
    candidate = (
        "CREATE A detailed microscopic visualization of colloidal micelles spreading "
        "laterally across an oil-water interface — forming a continuous monolayer. "
        "Show gradual particle motion, realistic nanoscale morphology, soft laboratory "
        "lighting, a clean neutral background, and no labels, captions, narration, "
        "or readable text. Use a single continuous 15-second shot."
    )
    assert _prompt_similarity(EXPECTED, candidate) > 0.95


def test_locator_selects_highest_fuzzy_match_not_exact_only() -> None:
    weaker = "A cinematic landscape with mountains and clouds."
    best = EXPECTED.replace(
        "colloidal micelles",
        "colloidal micellar assemblies",
    ) + " Keep the camera stable."
    page = _Page([
        "A cinematic landscape with mountains and clouds.",
        weaker,
        best,
    ])

    result = locate_generation_result(
        page,
        {"download_menu_item_timeout_ms": 50},
        timeout_seconds=1,
        expected_prompt=EXPECTED,
    )

    assert result["state"] == RESULT_LOCATED
    assert result["tile_index"] == 2
    assert result["prompt_match_method"] == "normalized_sequence_and_char_trigram"
    assert result["prompt_match_score"] >= result["prompt_match_threshold"]
    assert result["prompt_candidate_count"] == 3
    assert result["prompt_top_candidates"][0]["tile_index"] == 2
    assert page.reuse_clicks == [0, 1, 2]
    assert page.more_clicks == [2]
    assert result["menu_id"] == "selected-menu-2"


def test_locator_fails_closed_when_all_prompt_scores_are_too_low() -> None:
    page = _Page([
        "A cinematic landscape with mountains and clouds.",
        "A close-up of a metal surface under blue lighting.",
    ])

    result = locate_generation_result(
        page, {}, timeout_seconds=1, expected_prompt=EXPECTED
    )

    assert result["state"] == RESULT_NOT_LOCATED
    assert "below the acceptance threshold" in result["reason"]
    assert page.more_clicks == []


def test_locator_returns_all_candidates_at_or_above_threshold_for_manual_review() -> None:
    candidate_a = EXPECTED.replace("colloidal micelles", "colloidal micellar assemblies")
    candidate_b = EXPECTED.replace(
        "soft laboratory lighting", "soft diffused laboratory lighting"
    )
    unrelated = "A cinematic landscape with mountains and clouds."
    page = _Page([candidate_a, candidate_b, unrelated])

    result = locate_generation_result(
        page, {}, timeout_seconds=1, expected_prompt=EXPECTED
    )

    assert result["state"] == RESULTS_LOCATED
    assert len(result["result_candidates"]) == 2
    assert result["accepted_candidate_count"] == 2
    assert [item["tile_index"] for item in result["result_candidates"]] == [0, 1]
    scores = [item["prompt_match_score"] for item in result["result_candidates"]]
    assert all(PROMPT_MATCH_MIN_SCORE <= score <= 1.0 for score in scores)
    assert scores[0] != scores[1]  # not limited to exact top-score ties
    assert result["prompt_top_candidates"][0]["tile_index"] == 1
    assert page.more_clicks == []

    opened = [
        open_result_candidate_menu(page, {}, item, expected_prompt=EXPECTED)
        for item in result["result_candidates"]
    ]
    assert all(item["state"] == RESULT_LOCATED for item in opened)
    assert [item["tile_index"] for item in opened] == [0, 1]
    assert [item["menu_id"] for item in opened] == [
        "selected-menu-0", "selected-menu-1"
    ]
    assert page.more_clicks == [0, 1]
