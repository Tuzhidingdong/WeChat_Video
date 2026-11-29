"""Tests for upstream article integration and cross-job de-duplication."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from wechat_video import micro_visual_dedup as dedup
from wechat_video.micro_visual_article_source import (
    ARTICLE_SOURCE_READY,
    SKIPPED_NO_NEW_ARTICLE,
    MicroVisualArticleSourceError,
    _planner_config,
    _production_han_bounds,
    find_fresh_summary_candidates,
    _production_tts_budget,
    _single_line_prompt,
    prepare_article_summary,
)
from wechat_video import planner_output_schema as _schema
from wechat_video.micro_visual_plan import build_micro_visual_spec

ARTICLE_A = "100000764_0"
ARTICLE_B = "100000884_0"
SHA_A = "a" * 64
SHA_B = "b" * 64
SENTENCE = "液滴在多孔薄膜表面缓慢铺展并形成介孔结构。"
CONFIG = {
    "model": "Omni Flash 1.2", "duration_seconds": 15,
    "aspect_ratio": "9:16", "resolution": "720p", "output_count": 1,
}


def _evidence(article_id: str = ARTICLE_A, sha: str = SHA_A) -> dict[str, Any]:
    return {
        "article_id": article_id,
        "source_article_sha256": sha,
        "selected_sentence": SENTENCE,
        "draft_title": SENTENCE,
        "selected_sentence_sha256": dedup._sha256_text(f"{article_id}|{sha}|{SENTENCE}"),
        "claim_ids": ["c1"],
        "source_excerpt": "原始摘录",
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


def test_failed_before_flow_does_not_mark_sentence_used(tmp_path: Path) -> None:
    evidence, spec = _evidence(), None
    spec = _spec(evidence)
    key = evidence["selected_sentence_sha256"]
    _write_dedup(tmp_path, [
        {"article_id": ARTICLE_A, "selected_sentence_sha256": key, "flow_submitted": False,
         "state": "BLOCKED_UPLOADER_IDENTITY"},
        {"article_id": ARTICLE_A, "selected_sentence_sha256": key, "flow_submitted": False,
         "state": "FAILED"},
    ])
    used = dedup.used_keys(tmp_path)
    assert key not in used["sentence"]
    assert dedup.check_duplicates(used, evidence, spec) == []


def test_submitted_failure_and_saved_draft_mark_sentence_used(tmp_path: Path) -> None:
    evidence = _evidence()
    spec = _spec(evidence)
    key = evidence["selected_sentence_sha256"]
    _write_dedup(tmp_path, [{
        "article_id": ARTICLE_A,
        "selected_sentence_sha256": key,
        "visual_prompt_sha256": dedup.visual_prompt_sha256(spec["visual_prompt"]),
        "scene_recipe_sha256": dedup.scene_recipe_sha256(evidence, spec),
        "flow_submitted": True, "state": "BLOCKED_FLOW_DOWNLOAD",
    }])
    used = dedup.used_keys(tmp_path)
    assert key in used["sentence"]
    reasons = dedup.check_duplicates(used, evidence, spec)
    assert "sentence_already_submitted" in reasons
    assert "identical_visual_prompt_already_used" in reasons
    assert "identical_scene_recipe_already_used" in reasons


def test_different_article_with_same_visual_prompt_is_allowed(tmp_path: Path) -> None:
    first = _evidence(ARTICLE_A, SHA_A)
    _write_dedup(tmp_path, [{
        "article_id": ARTICLE_A,
        "selected_sentence_sha256": first["selected_sentence_sha256"],
        "visual_prompt_sha256": dedup.visual_prompt_sha256(_spec(first)["visual_prompt"]),
        "scene_recipe_sha256": dedup.scene_recipe_sha256(first, _spec(first)),
        "flow_submitted": True, "state": "DRAFT_SAVED",
    }])
    second = _evidence(ARTICLE_B, SHA_B)
    used = dedup.used_keys(tmp_path)
    reasons = dedup.check_duplicates(used, second, _spec(second))
    assert "identical_visual_prompt_already_used" not in reasons
    assert "identical_scene_recipe_already_used" not in reasons
    assert "sentence_already_submitted" not in reasons


def test_record_decision_keeps_failure_unused(tmp_path: Path) -> None:
    evidence = _evidence()
    spec = _spec(evidence)
    entry = dedup.record_decision(tmp_path, {
        "article_id": ARTICLE_A,
        "selected_sentence_sha256": evidence["selected_sentence_sha256"],
        "visual_prompt_sha256": dedup.visual_prompt_sha256(spec["visual_prompt"]),
        "scene_recipe_sha256": dedup.scene_recipe_sha256(evidence, spec),
        "flow_submitted": False,
        "state": "FAILED_DRAFT_SAVE",
    })
    assert entry["used"] is False
    assert dedup.used_keys(tmp_path)["sentence"] == set()


DAILY_CFG = {
    "timezone": "Asia/Shanghai",
    "upload": {"account_name": "成核生长"},
    "literature": {
        "enabled": True, "upstream_account_key": "research_subscription",
        "expected_public_account_biz_id": "BIZ", "lookback_days": 7,
        "materialized_package_root": "runtime/upstream_article_packages",
        "outro_duration_ms": 1800,
    },
}
MICRO_CFG = {
    "article_upstream_daily_runs_dir": "daily",
    "article_publication_evidence_root": "outputs",
}


def _deps(*, found: list[dict[str, Any]], processed: bool = False):
    calls: dict[str, Any] = {"planner": 0, "generate": 0}
    upstream = Path("daily"); upstream.mkdir(exist_ok=True)
    (Path("outputs")).mkdir(exist_ok=True)

    def discover(*args: Any, **kwargs: Any):
        calls["discover_args"] = args
        calls["discover_kwargs"] = kwargs
        return found, []

    def materialize(candidate: dict[str, Any], _root: Path) -> Path:
        pkg = Path("runtime/upstream_article_packages") / candidate["article_id"]
        pkg.mkdir(parents=True, exist_ok=True)
        (pkg / "article.md").write_text("# article", encoding="utf-8")
        return pkg

    def load_package(package_dir: Path) -> dict[str, Any]:
        if processed:
            # Simulate the legacy ledger marking this article as processed.
            pass
        return {
            "article": {"article_id": found[0]["article_id"]},
            "markdown": "# article\n\n段落。",
            "markdown_sha256": found[0]["markdown_sha256"],
            "images": set(),
        }

    def plan(_root: Path, _cfg: dict[str, Any], *, prompt: str, attachments: list[Path]):
        calls["planner"] += 1
        return {"claims": [], "speech_units": []}

    def adapt(_validated: Any, *, package: Any, paragraphs: Any) -> dict[str, Any]:
        return {
            "article_id": found[0]["article_id"],
            "source_article_sha256": found[0]["markdown_sha256"],
            "claims": [{"claim_id": "c1", "statement": "陈述", "source_excerpt": "段落。"}],
            "speech_units": [{"unit_id": "u1", "spoken_text": SENTENCE, "claim_ids": ["c1"]}],
        }

    def generate(_root: Path, *, article_dir: Path, summary_path: Path, output_root: Path) -> Path:
        calls["generate"] += 1
        run = output_root / f"20260101_{found[0]['article_id']}_article_summary"
        run.mkdir(parents=True, exist_ok=True)
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        (run / "summary.json").write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")
        (run / "article_summary_manifest.json").write_text(json.dumps({
            "content_type": "article_summary",
            "article_id": found[0]["article_id"],
            "source_article_sha256": found[0]["markdown_sha256"],
        }, ensure_ascii=False), encoding="utf-8")
        (run / "content_qa_report.json").write_text(json.dumps({
            "status": "PASS", "source_article_sha256_matched": True,
        }, ensure_ascii=False), encoding="utf-8")
        return run

    return {
        "load_daily_config": lambda _root: DAILY_CFG,
        "discover": discover,
        "planner_preflight": lambda _cfg: None,
        "materialize": materialize,
        "load_package": load_package,
        "build_paragraph_index": lambda _text: [],
        "run_planner": plan,
        "validate_planner_output": lambda value, **_kwargs: value,
        "adapt_planner_output": adapt,
        "run_article_summary": generate,
    }, calls


def test_planner_prompt_is_single_line_for_windows_shim() -> None:
    prompt = "line one\nline two\n  line three  "
    flattened = _single_line_prompt(prompt)
    assert "\n" not in flattened
    assert flattened == "line one line two line three"


def test_planner_config_uses_dedicated_agent_without_mutating_daily_config() -> None:
    config = _planner_config(DAILY_CFG)
    assert config["opencode"]["agent"] == "micro-visual-content-planner"
    assert config is not DAILY_CFG


def test_duration_only_qa_warning_is_accepted_without_modifying_artifacts(tmp_path: Path) -> None:
    run = tmp_path / "run1"
    run.mkdir()
    (run / "article_summary_manifest.json").write_text(json.dumps({
        "content_type": "article_summary", "article_id": ARTICLE_A,
        "source_article_sha256": SHA_A,
    }), encoding="utf-8")
    (run / "summary.json").write_text(json.dumps({
        "article_id": ARTICLE_A, "source_article_sha256": SHA_A,
        "claims": [{"claim_id": "c1", "statement": "s", "source_excerpt": "e"}],
        "speech_units": [{"unit_id": "u1", "spoken_text": SENTENCE, "claim_ids": ["c1"]}],
    }), encoding="utf-8")
    (run / "content_qa_report.json").write_text(json.dumps({
        "status": "PASS_WITH_WARNINGS", "source_article_sha256_matched": True,
    }), encoding="utf-8")
    (run / "qa_report.json").write_text(json.dumps({"checks": [
        {"check": "portrait_resolution", "status": "PASS"},
        {"check": "preferred_55_to_65_second_duration", "status": "WARN"},
    ]}), encoding="utf-8")
    candidates = find_fresh_summary_candidates(tmp_path.parent, input_root=tmp_path)
    assert len(candidates) == 1
    assert candidates[0]["duration_warning_accepted"] is True
    assert json.loads((run / "content_qa_report.json").read_text(encoding="utf-8"))[
        "status"
    ] == "PASS_WITH_WARNINGS"


def test_production_han_bounds_are_scoped_and_restored() -> None:
    before = (_schema._MIN_SPOKEN_HAN, _schema._MAX_SPOKEN_HAN)
    with _production_han_bounds():
        assert (_schema._MIN_SPOKEN_HAN, _schema._MAX_SPOKEN_HAN) == (200, 208)
    assert (_schema._MIN_SPOKEN_HAN, _schema._MAX_SPOKEN_HAN) == before


def test_production_tts_budget_is_scoped_and_restored(tmp_path: Path) -> None:
    from wechat_video import article_summary as summary_module
    original = summary_module.load_article_summary_tts_config
    summary_module.load_article_summary_tts_config = lambda _root: {
        "duration_policy": {
            "target_cjk_characters": {"minimum": 222, "maximum": 235},
            "expected_cjk_characters_per_second_at_reference_rate": 4.2,
            "minimum_programme_seconds": 58,
            "maximum_programme_seconds": 62,
        }
    }
    try:
        with _production_tts_budget():
            patched = summary_module.load_article_summary_tts_config(tmp_path)
            assert patched["duration_policy"]["target_cjk_characters"] == {
                "minimum": 200, "maximum": 208,
            }
            assert patched["duration_policy"][
                "expected_cjk_characters_per_second_at_reference_rate"
            ] == 3.76
            assert patched["duration_policy"]["minimum_programme_seconds"] == 40
            assert patched["duration_policy"]["maximum_programme_seconds"] == 80
    finally:
        summary_module.load_article_summary_tts_config = original
    assert summary_module.load_article_summary_tts_config is original


def test_source_skips_when_no_new_article(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    candidate = {"article_id": ARTICLE_B, "title": "old", "markdown_sha256": SHA_B,
                 "local_date": "2026-01-01"}
    deps, calls = _deps(found=[candidate])
    produced = tmp_path / "outputs" / "existing_reading_draft"
    produced.mkdir(parents=True, exist_ok=True)
    (produced / "article_summary_manifest.json").write_text(
        json.dumps({"article_id": ARTICLE_B}), encoding="utf-8"
    )
    with pytest.raises(MicroVisualArticleSourceError) as exc:
        prepare_article_summary(tmp_path, MICRO_CFG, deps=deps)
    assert exc.value.state == SKIPPED_NO_NEW_ARTICLE
    assert calls["planner"] == 0
    assert calls["generate"] == 0


def test_flow_submission_for_one_sentence_does_not_exclude_whole_article(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    candidate = {"article_id": ARTICLE_A, "title": "article", "markdown_sha256": SHA_A,
                 "local_date": "2026-11-25", "source_run_dir": str(tmp_path / "run-a")}
    deps, calls = _deps(found=[candidate])
    ledger = tmp_path / "runtime/micro_visual_jobs.jsonl"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text(json.dumps({"article_id": ARTICLE_A, "flow_submitted": True}) + "\n", encoding="utf-8")
    result = prepare_article_summary(tmp_path, MICRO_CFG, deps=deps)
    assert result["state"] == "ARTICLE_SOURCE_READY"
    assert calls["planner"] == 1


def test_discovery_uses_second_bat_rules_and_newest_first(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    newest = {"article_id": ARTICLE_A, "title": "newest", "markdown_sha256": SHA_A,
              "local_date": "2026-11-27", "source_run_dir": str(tmp_path / "run-new")}
    older = {"article_id": ARTICLE_B, "title": "older", "markdown_sha256": SHA_B,
             "local_date": "2026-11-21", "source_run_dir": str(tmp_path / "run-old")}
    deps, calls = _deps(found=[newest, older])
    result = prepare_article_summary(tmp_path, MICRO_CFG, deps=deps)
    assert result["selected_article"]["article_id"] == ARTICLE_A
    assert result["selected_article"]["title"] == "newest"
    kwargs = calls["discover_kwargs"]
    assert kwargs["account_key"] == "research_subscription"
    assert kwargs["account_name"] == "成核生长"
    assert kwargs["expected_biz_id"] == "BIZ"
    assert Path(str(kwargs["publication_evidence_root"])).name == "outputs"
    assert kwargs["target_dates"] and len(kwargs["target_dates"]) == 7
    assert calls["discover_args"][0].name == "daily"
    assert calls["planner"] == 1


def test_source_generates_and_consumes_fresh_summary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    candidate = {"article_id": ARTICLE_A, "title": "new", "markdown_sha256": SHA_A,
                 "local_date": "2026-01-01"}
    deps, calls = _deps(found=[candidate])
    result = prepare_article_summary(tmp_path, MICRO_CFG, deps=deps)
    assert result["state"] == ARTICLE_SOURCE_READY
    assert result["selected_article"]["article_id"] == ARTICLE_A
    assert calls["planner"] == 1 and calls["generate"] == 1
    assert result["summary_reused"] is False
    assert Path(result["planner_summary_path"]).is_file()
    assert result["candidate"]["summary"]["speech_units"][0]["spoken_text"] == SENTENCE
    assert Path(result["summary_input_root"]).is_dir()
