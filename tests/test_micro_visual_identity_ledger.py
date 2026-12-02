"""Identity-block ledger write and unified-classifier recognition."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from wechat_video import micro_visual_pipeline as pipeline
from wechat_video import micro_visual_unified as unified
from wechat_video.micro_visual_summary_source import title_key

JOB = "20261128_100000884_0_micro_visual_identity_block"


def _deps(identity: dict[str, Any]) -> dict[str, Any]:
    evidence = {
        "article_id": "100000884_0", "source_article_sha256": "a" * 64,
        "draft_title": "盐效应与界面离子调控", "selected_title": "盐效应与界面离子调控",
        "selected_title_source": "title_candidates:T1", "title_candidate_id": "T1",
        "selected_title_sha256": title_key("100000884_0", "a" * 64, "盐效应与界面离子调控"),
        "claim_ids": ["C1"],
        "source_excerpt": "原文摘要", "source_excerpt_references": [],
    }
    candidate = {
        "summary": {"claims": [{"claim_id": "C1"}],
                    "title_candidates": [{"title_id": "T1", "title": "盐效应与界面离子调控", "claim_ids": ["C1"]}]},
        "claim_index": {"C1": {"statement": "胶束在界面横向铺展。", "source_excerpt": "原文摘要"}},
        "article_id": "100000884_0", "source_article_sha256": "a" * 64,
    }
    def prepare_source(root: Path, _config: dict[str, Any], **_kw: Any) -> dict[str, Any]:
        summary_run = root / "outputs/summary-run"
        summary_run.mkdir(parents=True, exist_ok=True)
        summary = {
            "schema_version": 2, "content_type": "micro_visual_content",
            "article_id": "100000884_0", "source_article_sha256": "a" * 64,
            "core_thesis": "胶束在界面横向铺展。", "thesis_claim_ids": ["C1"],
            "claims": [{"claim_id": "C1", "statement": "胶束在界面横向铺展。", "source_excerpt": "原文摘要"}],
            "title_candidates": [{"title_id": "T1", "title": "盐效应与界面离子调控", "claim_ids": ["C1"]}],
        }
        summary_path = summary_run / "summary.json"
        summary_path.write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")
        summary_sha = __import__("hashlib").sha256(summary_path.read_bytes()).hexdigest()
        (summary_run / "article_summary_manifest.json").write_text(json.dumps({
            "schema_version": 2, "content_type": "micro_visual_content",
            "summary_type": "micro_visual_content_only",
            "run_id": identity.get("run_id", "mv-identity-test"),
            "article_id": "100000884_0", "source_article_sha256": "a" * 64,
            "summary_sha256": summary_sha,
        }), encoding="utf-8")
        (summary_run / "content_qa_report.json").write_text(json.dumps({
            "status": "PASS", "run_id": identity.get("run_id", "mv-identity-test"),
            "source_article_sha256_matched": True,
        }), encoding="utf-8")
        return {
            "state": "ARTICLE_SOURCE_READY", "job_id": JOB,
            "selected_article": {"article_id": "100000884_0", "run_id": "src-run"},
            "summary_run_dir": str(summary_run),
            "planner_summary_path": str(summary_run / "summary.json"),
            "summary_input_root": str(root / "outputs/summary-root"),
            "article_package_dir": str(root / "runtime/package"),
            "discovery": {},
        }

    return {
        "load_config": lambda _r: {
            "model": "Omni Flash 1.2", "duration_seconds": 15, "aspect_ratio": "9:16",
            "resolution": "720p", "output_count": 1, "stop_before_flow_submit": False,
        },
        "prepare_article_source": prepare_source,
        "find_candidate_summaries": lambda _r, **_k: [candidate],
        "select_title": lambda *_a, **_k: evidence,
        "dedup_used_keys": lambda _r: {"title": set(), "visual_prompt": set(), "scene_recipe": set()},
        "record_dedup": lambda *_a, **_k: None,
        "verify_identity": lambda *_a, **_k: identity,
        "extract_visual_theme": lambda *_a, **_k: {
            "schema_version": 2, "article_id": "100000884_0",
            "source_article_sha256": "a" * 64, "run_id": "mv-identity-test",
            "candidates": [
                {"candidate_id": "A", "subject": {"text": "micelles", "kind": "scientific"},
                 "action": {"text": "drift slowly", "kind": "scientific"},
                 "environment": {"text": "liquid medium", "kind": "scientific"},
                 "relationship_to_core_finding": "core_phenomenon"},
                {"candidate_id": "B", "subject": {"text": "deposits", "kind": "scientific"},
                 "action": {"text": "grow slowly", "kind": "scientific"},
                 "environment": {"text": "electrode surface", "kind": "scientific"},
                 "relationship_to_core_finding": "downstream_result"},
            ],
            "selected_candidate_id": "A",
        },
        "compile_visual_prompt": lambda *_a, **_k: "Create one 15 second 9:16 video.\n",
    }


def test_pipeline_writes_identity_block_to_main_ledger(tmp_path: Path) -> None:
    result = pipeline.run_literature_micro_visual(
        tmp_path, run_id="mv-identity-test", deps=_deps({"verified": False})
    )
    assert result["state"] == "BLOCKED_UPLOADER_IDENTITY"
    records = [json.loads(line) for line in
               (tmp_path / pipeline.LEDGER_PATH).read_text(encoding="utf-8").splitlines() if line.strip()]
    main = [r for r in records if r.get("job_id") == JOB]
    assert len(main) == 1
    assert main[0]["draft_state"] == "BLOCKED_UPLOADER_IDENTITY"
    assert main[0]["flow_submitted"] is False
    assert main[0]["run_id"] == "mv-identity-test"
    assert main[0]["source_article_sha256"] == "a" * 64
    assert (tmp_path / "outputs" / JOB / "visual_theme_binding.json").is_file()

    decision = unified.classify_jobs(tmp_path)
    assert decision.action == "resume"
    assert decision.job_id == JOB


def test_contradictory_identity_block_with_submitted_flow_stops(tmp_path: Path) -> None:
    _deps({"verified": False})
    job_dir = tmp_path / "outputs" / JOB
    job_dir.mkdir(parents=True)
    (job_dir / "micro_visual_plan.json").write_text(
        json.dumps({"job_id": JOB}), encoding="utf-8")
    for name in ("flow_prompt.txt", "visual_theme_binding.json", "source_evidence.json"):
        (job_dir / name).write_text("{}", encoding="utf-8")
    (job_dir / "visual_theme_binding.json").write_text(json.dumps({
        "run_id": "mv-1", "article_id": "100000884_0",
        "source_article_sha256": "a" * 64, "source_run_id": "src",
    }), encoding="utf-8")
    (job_dir / "flow_prompt.txt").write_text("Create one 15 second 9:16 video.\n", encoding="utf-8")
    from wechat_video.micro_visual_flow_guard import _prompt_sha
    (job_dir / "flow_generation_event.json").write_text(json.dumps({
        "job_id": JOB, "run_id": "mv-1",
        "flow_prompt_sha256": _prompt_sha("Create one 15 second 9:16 video.\n"),
        "flow_generation_status": "SUBMITTED",
    }), encoding="utf-8")
    ledger = tmp_path / unified.LEDGER_PATH
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text(json.dumps({
        "job_id": JOB, "draft_state": "BLOCKED_UPLOADER_IDENTITY", "flow_submitted": True,
    }) + "\n", encoding="utf-8")
    decision = unified.classify_jobs(tmp_path)
    assert decision.action == "new"
    assert decision.job_id is None
    assert len(decision.evidence["quarantined_jobs"]) == 1
    item = decision.evidence["quarantined_jobs"][0]
    assert item["job_id"] == JOB
    assert item["flow_submitted"] is True
    assert item["classification"] == "SUBMITTED_WITHOUT_VERIFIED_CONTINUATION"
    assert "conflicts" in item["reason"]
