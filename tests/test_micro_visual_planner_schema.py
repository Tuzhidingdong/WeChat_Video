"""Tests for BAT 3's independent evidence-and-title planner contract."""
from __future__ import annotations

import pytest

from wechat_video.micro_visual_planner_schema import (
    MicroVisualPlannerError,
    validate_micro_visual_planner_output,
)


def _valid() -> dict:
    return {
        "schema_version": 1,
        "core_thesis": "胶束在界面横向铺展并形成单层结构。",
        "thesis_claim_ids": ["C1"],
        "claims": [
            {"claim_id": "C1", "statement": "胶束在界面横向铺展。",
             "source_ref": {"paragraph_index": 2}},
            {"claim_id": "C2", "statement": "薄膜具有约十三纳米的平均孔径。",
             "source_ref": {"paragraph_index": 4}},
        ],
        "title_candidates": [
            {"title_id": "T1", "title": "胶束界面横向铺展", "claim_ids": ["C1"]},
            {"title_id": "T2", "title": "单层介孔薄膜组装", "claim_ids": ["C1", "C2"]},
        ],
    }


def test_valid_research_brief_passes_without_narration_fields() -> None:
    raw = _valid()
    validated = validate_micro_visual_planner_output(
        raw, article_id="article-1", article_sha256="a" * 64, paragraph_count=8
    )
    assert validated["claims"][0]["source_ref"]["paragraph_index"] == 2
    assert validated["title_candidates"][1]["claim_ids"] == ["C1", "C2"]
    assert "speech_units" not in validated
    assert "spoken_text" not in validated
    assert "beats" not in validated
    assert "pause_after_ms" not in validated


@pytest.mark.parametrize("mutation", [
    lambda value: value.update({"speech_units": []}),
    lambda value: value["claims"][0]["source_ref"].update({"paragraph_index": 99}),
    lambda value: value["title_candidates"][0].update({"title": "过短"}),
    lambda value: value["title_candidates"][0].update({"claim_ids": ["UNKNOWN"]}),
    lambda value: value["thesis_claim_ids"].append("UNKNOWN"),
    lambda value: value["claims"][0].update({"statement": ""}),
])
def test_invalid_research_brief_is_rejected(mutation) -> None:
    raw = _valid()
    mutation(raw)
    with pytest.raises(MicroVisualPlannerError):
        validate_micro_visual_planner_output(
            raw, article_id="article-1", article_sha256="a" * 64, paragraph_count=8
        )
