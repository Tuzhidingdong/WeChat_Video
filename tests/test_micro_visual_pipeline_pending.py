"""The full new-job pipeline also writes the durable pre-Generate marker."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from wechat_video import micro_visual_pipeline as pipeline


def test_pipeline_writes_pending_before_generate(tmp_path: Path) -> None:
    import json

    def prepare_source(root: Path, *_a: Any, **_k: Any) -> dict[str, Any]:
        summary_run = root / "outputs/summary-run"
        summary_run.mkdir(parents=True, exist_ok=True)
        (summary_run / "summary.json").write_text("{}", encoding="utf-8")
        (summary_run / "article_summary_manifest.json").write_text(json.dumps({
            "summary_type": "micro_visual_content_only", "run_id": "mv-pending",
            "article_id": "100000884_0", "source_article_sha256": "a" * 64,
        }), encoding="utf-8")
        (summary_run / "content_qa_report.json").write_text(json.dumps({
            "status": "PASS", "run_id": "mv-pending",
        }), encoding="utf-8")
        return {
            "state": "ARTICLE_SOURCE_READY", "job_id": "job-pending",
            "selected_article": {"article_id": "100000884_0", "run_id": "src"},
            "summary_run_dir": str(summary_run),
            "planner_summary_path": str(summary_run / "summary.json"),
            "summary_input_root": str(root / "outputs/summary-root"),
            "article_package_dir": str(root / "runtime/package"), "discovery": {},
        }

    deps = {
        "load_config": lambda _r: {
            "model": "Omni Flash 1.2", "duration_seconds": 15, "aspect_ratio": "9:16",
            "resolution": "720p", "output_count": 1, "stop_before_flow_submit": False,
        },
        "prepare_article_source": prepare_source,
        "find_candidate_summaries": lambda _r, **_k: [{
            "summary": {"claims": [], "speech_units": []}, "claim_index": {},
            "article_id": "100000884_0", "source_article_sha256": "a" * 64,
        }],
        "select_sentence": lambda *_a, **_k: {
            "article_id": "100000884_0", "source_article_sha256": "a" * 64,
            "draft_title": "盐效应与界面离子调控", "selected_sentence": "胶束横向铺展。",
            "selected_sentence_sha256": "b" * 64, "claim_ids": ["C1"],
            "source_excerpt": "原文", "source_excerpt_references": [],
        },
        "dedup_used_keys": lambda _r: {"sentence": set(), "visual_prompt": set(), "scene_recipe": set()},
        "record_dedup": lambda *_a, **_k: None,
        "verify_identity": lambda *_a, **_k: {"verified": True, "account_name": "成核生长"},
        "extract_visual_theme": lambda *_a, **_k: {
            "schema_version": 2, "article_id": "100000884_0",
            "source_article_sha256": "a" * 64, "run_id": "mv-pending",
            "candidates": [
                {"candidate_id": "A", "subject": {"text": "micelles", "kind": "scientific"},
                 "action": {"text": "drift slowly", "kind": "scientific"},
                 "environment": {"text": "liquid medium", "kind": "scientific"},
                 "relationship_to_core_finding": "core_phenomenon"},
                {"candidate_id": "B", "subject": {"text": "deposits", "kind": "scientific"},
                 "action": {"text": "grow slowly", "kind": "scientific"},
                 "environment": {"text": "electrode surface", "kind": "scientific"},
                 "relationship_to_core_finding": "downstream_result"},
            ], "selected_candidate_id": "A",
        },
        "compile_visual_prompt": lambda *_a, **_k: "Create one 15 second 9:16 video.\n",
        "ensure_session": lambda *_a, **_k: ({}, "ws://test"),
        "browser": lambda *_a, **_k: _Browser(),
        "flow_capture": lambda *_a, **_k: _FlowCapture(),
        "submit": _raising_submit,
    }
    result = pipeline.run_literature_micro_visual(tmp_path, run_id="mv-pending", deps=deps)
    assert result["state"] == "FAILED"
    pending = tmp_path / "outputs/job-pending/flow_submission_pending.json"
    assert pending.is_file()


class _Browser:
    def __init__(self) -> None:
        self.page = None

    def __enter__(self) -> "_Browser":
        return self

    def __exit__(self, *_a: Any) -> None:
        return None


class _FlowCapture:
    def install(self) -> None:
        return None

    def capture(self, status: str, **_k: Any) -> dict[str, Any]:
        return {"flow_generation_status": status}

    def finalize(self, status: str, **_k: Any) -> dict[str, Any]:
        return {"flow_generation_status": status}


def _raising_submit(*_a: Any, **_k: Any) -> dict[str, Any]:
    raise RuntimeError("browser lost after platform accepted Generate")
