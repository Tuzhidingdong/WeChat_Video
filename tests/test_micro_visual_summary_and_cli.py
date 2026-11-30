"""BAT 3 title/evidence selection and Flow draft integration tests."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from wechat_video.micro_visual_pipeline import run_literature_micro_visual
from wechat_video.micro_visual_plan import build_flow_prompt
from wechat_video.micro_visual_summary_source import (
    SKIPPED_NO_ELIGIBLE_SUMMARY,
    SKIPPED_NO_VISUALLY_SUITABLE_TITLE,
    find_candidate_summaries,
    select_title,
    title_key,
)
from wechat_video.micro_visual_upload_adapter import DRAFT_SAVED

ARTICLE_ID = "article-1234"
SOURCE_SHA = "a" * 64
TITLE_A = "颗粒界面成膜"
TITLE_B = "液滴薄膜铺展"
TITLE_C = "未来研究方向"
CORE_THESIS = "本文研究液滴铺展行为。"
DRAFT_TITLE = TITLE_B
CLAIMS = [
    {
        "claim_id": "c1",
        "statement": "颗粒在界面上组装成膜",
        "source_excerpt": "原文片段一：颗粒在界面上组装成膜。",
    },
    {
        "claim_id": "c2",
        "statement": "液滴在介孔薄膜表面铺展",
        "source_excerpt": "原文片段二：液滴于介孔薄膜表面缓慢铺展。",
    },
]
TITLE_CANDIDATES = [
    {"title_id": "T1", "title": TITLE_A, "claim_ids": ["c1"]},
    {"title_id": "T2", "title": TITLE_B, "claim_ids": ["c1", "c2"]},
]
FLOW_CONFIG = {
    "model": "Omni Flash 1.2",
    "duration_seconds": "15",
    "aspect_ratio": "9:16",
    "resolution": "720p",
    "output_count": 1,
}
FAKE_MP4 = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2\x00\x00\x00\x08mdat"


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _write_summary_run(
    root: Path,
    *,
    summary: dict[str, Any] | None = None,
    manifest: dict[str, Any] | None = None,
) -> Path:
    run_dir = root / "outputs" / "run-001"
    _write_json(run_dir / "summary.json", {
        "schema_version": 2,
        "content_type": "micro_visual_content",
        "article_id": ARTICLE_ID,
        "source_article_sha256": SOURCE_SHA,
        "core_thesis": CORE_THESIS,
        "thesis_claim_ids": ["c1"],
        "claims": [dict(item) for item in CLAIMS],
        "title_candidates": [dict(item) for item in TITLE_CANDIDATES],
        **(summary or {}),
    })
    manifest_value = {
        "schema_version": 2,
        "content_type": "micro_visual_content",
        "summary_type": "micro_visual_content_only",
        "article_id": ARTICLE_ID,
        "source_article_sha256": SOURCE_SHA,
        "article_title": "颗粒界面形成机制研究",
        "summary_sha256": hashlib.sha256((run_dir / "summary.json").read_bytes()).hexdigest(),
        "run_id": "run-001",
    }
    manifest_value.update(manifest or {})
    _write_json(run_dir / "article_summary_manifest.json", manifest_value)
    _write_json(run_dir / "content_qa_report.json", {
        "status": "PASS",
        "source_article_sha256_matched": True,
        "run_id": "run-001",
    })
    return run_dir


def _make_deps(root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    calls: dict[str, Any] = {}
    config = dict(FLOW_CONFIG)

    class Capture:
        def __init__(self, job_dir: Path):
            self.job_dir = job_dir
            self.job_dir.mkdir(parents=True, exist_ok=True)

        def install(self):
            calls["capture_installed"] = True

        def wait_for_completion(self, *, timeout_seconds: float, stability_seconds: float = 1):
            path = self.job_dir / "flow_result.mp4"
            path.write_bytes(FAKE_MP4)
            return {
                "path": str(path),
                "filename": path.name,
                "guid": "fake-guid",
                "size": len(FAKE_MP4),
                "sha256": hashlib.sha256(FAKE_MP4).hexdigest(),
            }

    class Browser:
        page = object()

        def __enter__(self):
            calls["browser_entered"] = True
            return self

        def __exit__(self, *_args):
            calls["browser_exited"] = True
            return False

    def prepare_source(project_root: Path, _cfg: dict[str, Any], **_kwargs):
        candidates = find_candidate_summaries(project_root)
        if not candidates:
            return {
                "state": "ARTICLE_SOURCE_READY",
                "job_id": "20261130_empty_micro_visual",
                "selected_article": {"article_id": ARTICLE_ID},
                "summary_run_dir": str(project_root / "outputs" / "empty"),
                "summary_input_root": str(project_root / "outputs" / "empty"),
            }
        item = candidates[0]
        return {
            "state": "ARTICLE_SOURCE_READY",
            "job_id": "20261130_article-1234_micro_visual",
            "selected_article": {"article_id": ARTICLE_ID, "source_article_sha256": SOURCE_SHA},
            "planner_summary_path": str(Path(item["run_dir"]) / "summary.json"),
            "summary_run_dir": item["run_dir"],
            "summary_input_root": str(Path(item["run_dir"]).parent),
            "article_package_dir": str(project_root),
            "discovery": {
                "mode": "test_fixture",
                "summary_run_dir": item["run_dir"],
            },
        }

    def upload(_project_root: Path, _run_dir: Path, evidence: dict[str, Any]):
        calls["upload_evidence"] = evidence
        title = str(evidence["draft_title"])
        return {
            "state": DRAFT_SAVED,
            "title": title,
            "verified_draft": {
                "title": title,
                "row_text": title + " 草稿",
                "draft_list_url": "https://example.invalid/drafts",
            },
        }

    def flow_capture(*_args, **_kwargs):
        class Result:
            def install(self):
                pass
            def capture(self, status, **_kw):
                return {"flow_generation_status": status}
            def finalize(self, status, **_kw):
                return {"flow_generation_status": status}
        return Result()

    deps = {
        "load_config": lambda _root: dict(config),
        "prepare_article_source": prepare_source,
        "find_candidate_summaries": lambda project_root, input_root=None:
            find_candidate_summaries(project_root, input_root=input_root),
        "dedup_used_keys": lambda _root: {"title": set(), "visual_prompt": set(), "scene_recipe": set()},
        "record_dedup": lambda *_args, **_kwargs: None,
        "select_title": select_title,
        "extract_visual_theme": lambda *_args, **_kwargs: {"selected": {}},
        "compile_visual_prompt": lambda *_args, **_kwargs: (
            "Create one 15 second 9:16 microscopic shot. No visible text. "
            "Resolution: 720p. Instrumental music only. No human voice."
        ),
        "verify_identity": lambda *_args, **_kwargs: {"verified": True, "account_name": "成核生长", "account_id": "test-account-id"},
        "ensure_session": lambda *_args, **_kwargs: ({}, "ws://flow.invalid"),
        "browser": lambda *_args, **_kwargs: Browser(),
        "flow_capture": flow_capture,
        "submit": lambda _page, _cfg, prompt: calls.update({"submitted_prompt": prompt}) or {
            "flow_job_id": "flow-1", "flow_credit_usage": 1
        },
        "locate_result": lambda *_args, **_kwargs: {"state": "RESULT_LOCATED"},
        "prepare_dir": lambda project_root, _cfg, job_id: (
            project_root / "downloads" / job_id
        ),
        "capture": lambda _page, job_dir: Capture(job_dir),
        "download_result": lambda _page, capture, _located, _cfg:
            capture.wait_for_completion(timeout_seconds=30, stability_seconds=0),
        "upload": upload,
    }
    return deps, calls


def test_candidate_scan_accepts_only_bat3_content_briefs(tmp_path: Path) -> None:
    run_dir = _write_summary_run(tmp_path)
    candidates = find_candidate_summaries(tmp_path)
    assert len(candidates) == 1
    assert candidates[0]["run_dir"] == str(run_dir)
    assert set(candidates[0]["claim_index"]) == {"c1", "c2"}

    legacy = tmp_path / "outputs" / "legacy"
    _write_json(legacy / "summary.json", {"speech_units": [{"spoken_text": "legacy narration"}]})
    _write_json(legacy / "article_summary_manifest.json", {
        "content_type": "article_summary", "article_id": ARTICLE_ID,
    })
    assert len(find_candidate_summaries(tmp_path)) == 1


def test_title_selection_binds_candidate_to_source_claims(tmp_path: Path) -> None:
    _write_summary_run(tmp_path)
    candidate = find_candidate_summaries(tmp_path)[0]
    evidence = select_title(candidate)
    assert evidence is not None
    assert evidence["selected_title"] == DRAFT_TITLE
    assert evidence["title_candidate_id"] == "T2"
    assert evidence["selected_title_sha256"] == title_key(ARTICLE_ID, SOURCE_SHA, DRAFT_TITLE)
    assert evidence["claim_ids"] == ["c1", "c2"]
    assert evidence["source_excerpt_references"] == [
        {"claim_id": "c1", "source_excerpt": CLAIMS[0]["source_excerpt"]},
        {"claim_id": "c2", "source_excerpt": CLAIMS[1]["source_excerpt"]},
    ]


def test_title_selection_rejects_unlinked_candidates(tmp_path: Path) -> None:
    _write_summary_run(tmp_path, summary={
        "title_candidates": [
            {"title_id": "T1", "title": TITLE_A, "claim_ids": ["missing-claim"]},
        ]
    })
    candidate = find_candidate_summaries(tmp_path)[0]
    assert select_title(candidate) is None


def test_bat3_flow_prompt_uses_no_scientific_title_or_narration(tmp_path: Path) -> None:
    evidence = {
        "article_id": ARTICLE_ID,
        "source_article_sha256": SOURCE_SHA,
        "selected_title": DRAFT_TITLE,
        "draft_title": DRAFT_TITLE,
        "core_thesis": CORE_THESIS,
        "article_title": "颗粒界面形成机制研究",
        "claim_ids": ["c1"],
        "source_excerpt": CLAIMS[0]["source_excerpt"],
    }
    prompt = build_flow_prompt(evidence, FLOW_CONFIG)
    assert DRAFT_TITLE not in prompt
    assert CORE_THESIS not in prompt
    assert "Instrumental music only" in prompt
    assert "no human voice" in prompt.casefold()


def test_pipeline_saves_one_draft_from_independent_title_candidate(tmp_path: Path) -> None:
    _write_summary_run(tmp_path)
    deps, calls = _make_deps(tmp_path)
    result = run_literature_micro_visual(tmp_path, deps=deps, run_id="run-001")

    assert result["state"] == DRAFT_SAVED
    assert result["automatic_publication"] is False
    assert result["draft_title"] == DRAFT_TITLE
    assert result["verified_draft"]["title"] == DRAFT_TITLE
    assert calls["browser_entered"] and calls["browser_exited"]
    assert DRAFT_TITLE not in calls["submitted_prompt"]
    assert "Instrumental music only" in calls["submitted_prompt"]
    record = json.loads((tmp_path / "runtime" / "micro_visual_jobs.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert record["selected_title"] == DRAFT_TITLE
    assert record["selected_title_sha256"] == title_key(ARTICLE_ID, SOURCE_SHA, DRAFT_TITLE)


def test_configured_title_must_match_a_source_linked_candidate(tmp_path: Path) -> None:
    _write_summary_run(tmp_path)
    deps, calls = _make_deps(tmp_path)
    deps["load_config"] = lambda _root: {**FLOW_CONFIG, "draft_title_override": TITLE_A}
    result = run_literature_micro_visual(tmp_path, deps=deps, run_id="run-001")

    assert result["state"] == DRAFT_SAVED
    assert result["draft_title"] == TITLE_A
    assert calls["upload_evidence"]["claim_ids"] == ["c1"]
    assert calls["upload_evidence"]["title_candidate_id"] == "T1"


def test_pipeline_skips_when_title_claim_binding_is_invalid(tmp_path: Path) -> None:
    _write_summary_run(tmp_path, summary={
        "title_candidates": [
            {"title_id": "T1", "title": TITLE_A, "claim_ids": ["missing-claim"]},
        ]
    })
    deps, calls = _make_deps(tmp_path)
    result = run_literature_micro_visual(tmp_path, deps=deps)
    assert result["state"] == SKIPPED_NO_VISUALLY_SUITABLE_TITLE
    assert "submitted_prompt" not in calls
    assert "upload_evidence" not in calls


def test_pipeline_skips_when_no_eligible_content_brief(tmp_path: Path) -> None:
    deps, calls = _make_deps(tmp_path)
    result = run_literature_micro_visual(tmp_path, deps=deps)
    assert result["state"] == SKIPPED_NO_ELIGIBLE_SUMMARY
    assert "submitted_prompt" not in calls
