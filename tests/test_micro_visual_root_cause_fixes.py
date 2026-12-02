"""Regression tests for the first-generation root-cause fixes."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from wechat_video.micro_visual_flow_result import (
    RESULT_LOCATED, RESULT_NOT_LOCATED, RESULT_TILE_SELECTOR,
    classify_states, locate_generation_result,
)
from wechat_video.micro_visual_summary_source import title_key
from wechat_video.micro_visual_plan import (
    MicroVisualPlanError, build_micro_visual_spec, build_visual_prompt,
)

HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
CONFIG = {
    "model": "Omni 1.2 Flash", "duration_seconds": 15, "aspect_ratio": "9:16",
    "resolution": "720p", "output_count": 1,
}


def _evidence(sentence: str, domain: str = "A") -> dict[str, Any]:
    return {
        "article_id": f"ART-{domain}",
        "source_article_sha256": "abc123" * 10,
        "selected_title": sentence,
        "selected_title_source": "title_candidates:T1",
        "title_candidate_id": "T1",
        "selected_title_sha256": title_key(f"ART-{domain}", "abc123" * 10, sentence),
        "claim_ids": ["C1", "C2"],
        "source_excerpt_references": [
            {"claim_id": "C1", "source_excerpt": "原文证据句子EXCERPT-A"},
            {"claim_id": "C2", "source_excerpt": "另一条原文证据EXCERPT-B"},
        ],
        "source_excerpt": "原文证据句子EXCERPT-A",
        "article_title": "论文标题不应进入画面",
        "core_thesis": "核心论点不应进入画面",
    }


@pytest.mark.parametrize("sentence", [
    "复合胶束在乳液界面横向铺展，再聚合，得到约4纳米厚的蜂窝状纳米片。",
    "颗粒在清液中缓慢漂移并沿边界形成薄膜。",
    "液滴在多孔薄膜表面铺展并形成开放孔道。",
])
def test_flow_prompt_never_contains_the_selected_title_candidate(sentence: str) -> None:
    spec = build_micro_visual_spec(_evidence(sentence), CONFIG)
    assert sentence not in spec["final_prompt"]
    assert HAN.search(spec["final_prompt"]) is None


def test_evidence_metadata_never_enters_flow_prompt() -> None:
    ev = _evidence("液滴在多孔薄膜表面铺展并形成开放孔道。")
    spec = build_micro_visual_spec(ev, CONFIG)
    for leaked in (
        ev["article_id"], ev["source_article_sha256"], ev["source_excerpt"],
        ev["article_title"], ev["core_thesis"], *ev["claim_ids"],
    ):
        assert leaked not in spec["final_prompt"]
    assert spec["evidence_metadata"]["claim_ids"] == ["C1", "C2"]
    assert spec["evidence_metadata"]["selected_title_source"] == "title_candidates:T1"


def test_visual_prompt_is_english_only_and_has_no_display_text() -> None:
    visual = build_visual_prompt(CONFIG)
    assert HAN.search(visual) is None
    assert "DISPLAY_TEXT_START" not in visual


def test_incomplete_config_fails_closed() -> None:
    with pytest.raises(MicroVisualPlanError):
        build_micro_visual_spec(_evidence("液滴缓慢铺展。"), {})


def test_different_domains_follow_same_rules() -> None:
    first = build_micro_visual_spec(_evidence("颗粒在界面聚集。", "A"), CONFIG)
    second = build_micro_visual_spec(_evidence("液滴在表面铺展。", "B"), CONFIG)
    assert first["visual_prompt"] == second["visual_prompt"]
    assert first["prompt_builder_sha256"] == second["prompt_builder_sha256"]
    assert first["final_prompt"] == second["final_prompt"]


class _FakeLocator:
    def __init__(self, count: int, visible: bool = True, download_items: int = 1):
        self.count_value = count
        self.visible = visible
        self.download_items = download_items
        self.hovered = False
        self.clicked = 0
        self.menu_open = False

    def locator(self, selector: str):
        assert selector == RESULT_TILE_SELECTOR
        return _FakeTile(self)

    def wait_for_timeout(self, ms: int) -> None:
        return None

    def get_by_role(self, role: str, name: str | None = None, exact: bool = False):
        if role == "menu":
            menus = (
                [_FakeMenu(
                    ["Download"] * self.download_items,
                    menu_id="fake-download-menu",
                    labelledby="fake-more-options-trigger",
                )]
                if self.menu_open else []
            )
            return _FakeRoleItems(menus)
        if role == "menuitem":
            names = ["Download"] * self.download_items if self.menu_open else []
            matches = [
                _FakeMenuItem()
                for item_name in names
                if (item_name == name if exact else str(name) in item_name)
            ]
            return _FakeRoleItems(matches)
        raise AssertionError(role)


class _FakeTile:
    def __init__(self, owner: _FakeLocator):
        self.owner = owner
        self.count_ = owner.count_value

    def count(self) -> int:
        return self.count_

    @property
    def first(self) -> "_FakeTile":
        return self

    def hover(self, timeout: int | None = None) -> None:
        self.owner.hovered = True

    def locator(self, selector: str):
        return _FakeMenuButton(self.owner)


class _FakeMenuButton:
    def __init__(self, owner: _FakeLocator):
        self.owner = owner

    def get_attribute(self, name: str) -> str | None:
        return "fake-more-options-trigger" if name == "id" else None

    def count(self) -> int:
        return 1

    @property
    def first(self) -> "_FakeMenuButton":
        return self

    def is_visible(self) -> bool:
        return self.owner.visible

    def click(self, timeout: int | None = None) -> None:
        self.owner.clicked += 1
        self.owner.menu_open = True


class _FakeMenuItem:
    def is_visible(self) -> bool:
        return True


class _FakeRoleItems:
    def __init__(self, items: list[Any]):
        self.items = items

    def count(self) -> int:
        return len(self.items)

    def nth(self, index: int) -> Any:
        return self.items[index]


class _FakeMenu:
    def __init__(
        self,
        item_names: list[str],
        visible: bool = True,
        *,
        menu_id: str = "fake-download-menu",
        labelledby: str = "fake-more-options-trigger",
    ):
        self.item_names = item_names
        self.visible = visible
        self.menu_id = menu_id
        self.labelledby = labelledby

    def is_visible(self) -> bool:
        return self.visible

    def get_attribute(self, name: str) -> str | None:
        return {"id": self.menu_id, "aria-labelledby": self.labelledby}.get(name)

    def get_by_role(self, role: str, *, name: str, exact: bool = False) -> _FakeRoleItems:
        assert role == "menuitem"
        matches = [
            _FakeMenuItem()
            for item_name in self.item_names
            if (item_name == name if exact else name in item_name)
        ]
        return _FakeRoleItems(matches)


def test_result_locator_uses_aria_tile_and_download_menu() -> None:
    page = _FakeLocator(1)
    located = locate_generation_result(page, {}, timeout_seconds=1)  # type: ignore[arg-type]
    assert located["state"] == RESULT_LOCATED
    assert page.hovered and page.clicked == 1
    assert locate_generation_result(_FakeLocator(0), {}, timeout_seconds=1)["state"] == RESULT_NOT_LOCATED  # type: ignore[arg-type]


def test_lifecycle_states_are_independent() -> None:
    states = classify_states(submitted=True, generation_evidence=True,
                             downloaded=False, draft_saved=False)
    assert states["flow_submission_state"] == "SUBMITTED"
    assert states["flow_generation_state"] == "GENERATED_WITH_EVIDENCE"
    assert states["download_state"] == "DOWNLOAD_FAILED"
    assert states["draft_state"] == "NOT_SAVED"
