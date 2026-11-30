"""Tests for BAT 3's dedicated research-content and title pipeline."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from wechat_video import micro_visual_dedup as dedup
from wechat_video.micro_visual_article_source import (
    _micro_visual_content_prompt,
    _planner_config,
    _single_line_prompt,
)
from wechat_video.micro_visual_plan import build_micro_visual_spec
from wechat_video.micro_visual_summary_source import title_key

ARTICLE_A = "100000764_0"
ARTICLE_B = "100000884_0"
SHA_A = "a" * 64
SHA_B = "b" * 64
TITLE = "液滴薄膜铺展"
CONFIG = {
    "model": "Omni Flash 1.2",
    "duration_seconds": 15,
    "aspect_ratio": "9:16",
    "resolution": "720p",
    "output_count": 1,
}


def _evidence(article_id: str = ARTICLE_A, sha: str = SHA_A) -> dict[str, Any]:
    return {
        "article_id": article_id,
        "source_article_sha256": sha,
        "selected_title": TITLE,
        "draft_title": TITLE,
        "selected_title_sha256": title_key(article_id, sha, TITLE),
        "draft_title_sha256": title_key(article_id, sha, TITLE),
        "title_candidate_id": "T1",
        "claim_ids": ["C1"],
        "source_excerpt": "原始证据摘录",
    }


def _spec(evidence: dict[str, Any]) -> dict[str, Any]:
    return build_micro_visual_spec(evidence, CONFIG)


def _write_dedup(root: Path, records: list[dict[str, Any]]) -> None:
    path = root / dedup.DEDUP_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(json.dumps(item, ensure_ascii=False) for item in records) + "\n",
        encoding="utf-8",
    )


def test_bat3_planner_prompt_requests_content_and_titles_not_a_script() -> None:
    paragraphs = [
        {"paragraph_index": 0, "text": "液滴在多孔薄膜表面缓慢铺展并形成介孔结构。"},
        {"paragraph_index": 1, "text": "结构表征显示界面形貌发生变化。"},
    ]
    prompt = _micro_visual_content_prompt(
        {"article": {"article_id": ARTICLE_A}, "markdown_sha256": SHA_A},
        paragraphs,
        requested_title="液滴薄膜铺展",
    )
    flattened = _single_line_prompt(prompt)
    assert "title_candidates" in flattened
    assert "source_ref" in flattened
    assert "Do not write a script" in flattened
    assert "200-208" not in flattened
    assert "one-minute summary" in flattened
    assert "title candidates are draft-title metadata only" in flattened.lower()
    assert "user-requested title candidate" in flattened.lower()
    assert "液滴薄膜铺展" in flattened
    assert "paragraph_index 0" in flattened


def test_planner_config_uses_dedicated_agent_without_mutating_daily_config() -> None:
    daily = {"opencode": {"agent": "daily-content-planner"}, "literature": {"enabled": True}}
    config = _planner_config(daily)
    assert config["opencode"]["agent"] == "micro-visual-content-planner"
    assert config["literature"] == daily["literature"]
    assert daily["opencode"]["agent"] == "daily-content-planner"


def test_failed_before_flow_does_not_mark_title_used(tmp_path: Path) -> None:
    evidence = _evidence()
    key = evidence["selected_title_sha256"]
    spec = _spec(evidence)
    _write_dedup(tmp_path, [
        {"article_id": ARTICLE_A, "selected_title_sha256": key,
         "flow_submitted": False, "state": "BLOCKED_UPLOADER_IDENTITY"},
        {"article_id": ARTICLE_A, "selected_title_sha256": key,
         "flow_submitted": False, "state": "FAILED"},
    ])
    used = dedup.used_keys(tmp_path)
    assert key not in used["title"]
    assert dedup.check_duplicates(used, evidence, spec) == []


def test_submitted_title_and_scene_are_deduplicated(tmp_path: Path) -> None:
    evidence = _evidence()
    spec = _spec(evidence)
    _write_dedup(tmp_path, [{
        "article_id": ARTICLE_A,
        "selected_title_sha256": evidence["selected_title_sha256"],
        "visual_prompt_sha256": dedup.visual_prompt_sha256(spec["visual_prompt"]),
        "scene_recipe_sha256": dedup.scene_recipe_sha256(evidence, spec),
        "flow_submitted": True,
        "state": "BLOCKED_FLOW_DOWNLOAD",
    }])
    used = dedup.used_keys(tmp_path)
    assert evidence["selected_title_sha256"] in used["title"]
    reasons = dedup.check_duplicates(used, evidence, spec)
    assert "title_already_submitted" in reasons
    assert "identical_visual_prompt_already_used" in reasons
    assert "identical_scene_recipe_already_used" in reasons


def test_previous_sentence_hash_ledgers_remain_compatible(tmp_path: Path) -> None:
    evidence = _evidence()
    key = evidence["selected_title_sha256"]
    _write_dedup(tmp_path, [{
        "article_id": ARTICLE_A,
        "selected_sentence_sha256": key,
        "flow_submitted": True,
        "state": "DRAFT_SAVED",
    }])
    assert key in dedup.used_keys(tmp_path)["title"]


def test_different_articles_with_same_template_do_not_collide(tmp_path: Path) -> None:
    first, second = _evidence(ARTICLE_A, SHA_A), _evidence(ARTICLE_B, SHA_B)
    spec_a, spec_b = _spec(first), _spec(second)
    _write_dedup(tmp_path, [{
        "article_id": ARTICLE_A,
        "selected_title_sha256": first["selected_title_sha256"],
        "visual_prompt_sha256": dedup.visual_prompt_sha256(spec_a["visual_prompt"]),
        "scene_recipe_sha256": dedup.scene_recipe_sha256(first, spec_a),
        "flow_submitted": True,
        "state": "DRAFT_SAVED",
    }])
    reasons = dedup.check_duplicates(dedup.used_keys(tmp_path), second, spec_b)
    assert "identical_visual_prompt_already_used" not in reasons
    assert "identical_scene_recipe_already_used" not in reasons
    assert "title_already_submitted" not in reasons
