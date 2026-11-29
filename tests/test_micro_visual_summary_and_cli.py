"""Offline tests for the summary -> Flow draft micro-visual pipeline.

Only tmp_path, monkeypatch and in-process fakes are used: no browser, no network,
no real video rendering and no dependency on the repository's outputs/ directory.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Callable

import pytest

from wechat_video import cli
from wechat_video.micro_visual_download import MicroVisualDownloadError
from wechat_video.micro_visual_pipeline import run_literature_micro_visual
from wechat_video.micro_visual_plan import (
    COMPOSITION_REQUIREMENT,
    MUSIC_REQUIREMENT,
    VISUAL_REQUIREMENT,
    build_flow_prompt,
)
from wechat_video.micro_visual_summary_source import (
    SKIPPED_NO_ELIGIBLE_SUMMARY,
    SKIPPED_NO_VISUALLY_SUITABLE_SENTENCE,
    find_candidate_summaries,
    han_count,
    sentence_key,
    select_sentence,
    resolve_draft_title,
)
from wechat_video.micro_visual_upload_adapter import DRAFT_SAVED, FAILED_DRAFT_SAVE

ARTICLE_ID = "article-1234"
SOURCE_SHA = "a" * 64
OTHER_SHA = "b" * 64

SENTENCE_A = "总之，研究表明颗粒在界面上组装成膜。"
SENTENCE_B = "液滴在多孔薄膜表面缓慢铺展并形成介孔结构。"
SENTENCE_C = "未来研究方向仍有待进一步探索。"
CORE_THESIS = "本文研究液滴铺展行为。"

CLAIMS: list[dict[str, str]] = [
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

SPEECH_UNITS: list[dict[str, Any]] = [
    {"unit_id": "u1", "spoken_text": SENTENCE_A, "claim_ids": ["c1"]},
    {"unit_id": "u2", "spoken_text": SENTENCE_B, "claim_ids": ["c1", "c2"]},
    {"unit_id": "u3", "spoken_text": SENTENCE_C, "claim_ids": ["claim-does-not-exist"]},
]

FLOW_CONFIG: dict[str, str] = {
    "model": "flow-veo-3",
    "duration_seconds": "15",
    "aspect_ratio": "9:16",
}
DRAFT_TITLE = "颗粒界面观察"
FAKE_MP4 = (
    b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2"
    b"\x00\x00\x00\x08mdat"
    b"\x00\x00\x00\x00"
)


# ---------------------------------------------------------------------------
# Fixture helpers
# ---------------------------------------------------------------------------
def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _write_summary_run(
    root: Path,
    *,
    run_id: str = "run-001",
    manifest: dict[str, Any] | None = None,
    summary: dict[str, Any] | None = None,
    content_qa: dict[str, Any] | None = None,
) -> Path:
    """Create a synthetic QA-PASSed article-summary run beneath tmp_path/outputs/."""
    manifest_value: dict[str, Any] = {
        "schema_version": 1,
        "content_type": "article_summary",
        "article_id": ARTICLE_ID,
        "source_article_sha256": SOURCE_SHA,
        "article_title": "颗粒界面形成机制研究",
    }
    manifest_value.update(manifest or {})

    summary_value: dict[str, Any] = {
        "schema_version": 1,
        "article_id": ARTICLE_ID,
        "source_article_sha256": SOURCE_SHA,
        "summary_title": DRAFT_TITLE,
        "channels_title": DRAFT_TITLE,
        "core_thesis": CORE_THESIS,
        "speech_units": [dict(unit) for unit in SPEECH_UNITS],
        "claims": [dict(claim) for claim in CLAIMS],
    }
    summary_value.update(summary or {})

    qa_value: dict[str, Any] = {
        "status": "PASS",
        "source_article_sha256_matched": True,
        "upload_eligible": True,
    }
    qa_value.update(content_qa or {})

    run_dir = root / "outputs" / run_id
    _write_json(run_dir / "article_summary_manifest.json", manifest_value)
    _write_json(run_dir / "summary.json", summary_value)
    _write_json(run_dir / "content_qa_report.json", qa_value)
    return run_dir


def _one_candidate(root: Path) -> dict[str, Any]:
    _write_summary_run(root)
    candidates = find_candidate_summaries(root)
    assert len(candidates) == 1
    return candidates[0]


def _one_evidence(root: Path) -> dict[str, Any]:
    evidence = select_sentence(_one_candidate(root))
    assert evidence is not None
    return evidence


class _StateError(RuntimeError):
    def __init__(self, state: str, message: str = "injected failure") -> None:
        super().__init__(message)
        self.state = state


class _FakeCapture:
    """Minimal DownloadCapture stand-in with install()/wait_for_completion()."""

    def __init__(
        self,
        page: Any,
        job_dir: Path,
        calls: dict[str, Any],
        downloaded: dict[str, Any],
        fail_stage: str | None,
        fail_state: str,
    ) -> None:
        self.page = page
        self.job_dir = Path(job_dir)
        self._calls = calls
        self._downloaded = downloaded
        self._fail_stage = fail_stage
        self._fail_state = fail_state
        self.installed = False

    def install(self) -> None:
        self._calls["install"] = True
        if self._fail_stage == "capture.install":
            raise MicroVisualDownloadError("install blocked", state=self._fail_state)
        self.installed = True

    def wait_for_completion(
        self, *, timeout_seconds: float, stability_seconds: float = 1.0
    ) -> dict[str, Any]:
        assert self.installed, "capture.install() must run first"
        self._calls["wait"] = {
            "timeout_seconds": timeout_seconds,
            "stability_seconds": stability_seconds,
        }
        if self._fail_stage == "capture.wait":
            raise MicroVisualDownloadError("download blocked", state=self._fail_state)
        return dict(self._downloaded)


class _FakeBrowser:
    def __init__(self, calls: dict[str, Any]) -> None:
        self._calls = calls
        self.page = object()

    def __enter__(self) -> "_FakeBrowser":
        self._calls["browser_entered"] = True
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        self._calls["browser_exited"] = True
        return False


def _make_deps(
    root: Path,
    *,
    upload_impl: Callable[[Path, Path, dict[str, Any]], dict[str, Any]] | None = None,
    fail_stage: str | None = None,
    fail_state: str = "FAILED",
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build fully injected pipeline deps plus a call-recording dict."""
    calls: dict[str, Any] = {}
    config = dict(FLOW_CONFIG)
    config.update({"download_timeout_seconds": 30, "size_stability_seconds": 0})

    def load_config(project_root: Path) -> dict[str, Any]:
        calls["load_config"] = project_root
        if fail_stage == "load_config":
            if fail_state == "FAILED":
                raise RuntimeError("boom")
            raise _StateError(fail_state)
        return dict(config)

    def ensure_session(project_root: Path, cfg: dict[str, Any]) -> tuple[dict, str]:
        calls["ensure_session"] = (project_root, cfg)
        if fail_stage == "ensure_session":
            if fail_state == "FAILED":
                raise RuntimeError("boom")
            raise _StateError(fail_state)
        return ({"session": "fake"}, "ws://flow.invalid/devtools")

    def browser(websocket: str, cfg: dict[str, Any]) -> _FakeBrowser:
        calls["browser"] = (websocket, cfg)
        return _FakeBrowser(calls)

    def prepare_dir(project_root: Path, cfg: dict[str, Any], job_id: str) -> Path:
        calls["prepare_dir"] = job_id
        job_dir = project_root / "downloads" / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        mp4_path = job_dir / "flow_result.mp4"
        mp4_path.write_bytes(FAKE_MP4)
        calls["downloaded"] = {
            "path": str(mp4_path),
            "filename": mp4_path.name,
            "guid": "fake-guid-1",
            "size": mp4_path.stat().st_size,
            "sha256": hashlib.sha256(FAKE_MP4).hexdigest(),
        }
        return job_dir

    def submit(page: Any, cfg: dict[str, Any], prompt: str) -> dict[str, Any]:
        calls["submit_prompt"] = prompt
        if fail_stage == "submit":
            if fail_state == "FAILED":
                raise RuntimeError("boom")
            raise _StateError(fail_state)
        return {"flow_job_id": "flow-job-1", "flow_credit_usage": 1}

    def capture(page: Any, job_dir: Path) -> _FakeCapture:
        calls["capture"] = job_dir
        return _FakeCapture(
            page, job_dir, calls, calls["downloaded"], fail_stage, fail_state
        )

    def locate_result(page: Any, cfg: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
        calls["locate_result"] = True
        if fail_stage == "locate_result":
            raise _StateError(fail_state)
        return {"state": "RESULT_LOCATED", "tile_label": "Create microscopic video with text"}

    def download_result(page: Any, capture_obj: Any, located: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
        calls["download_result"] = True
        if fail_stage == "download_result":
            raise _StateError(fail_state)
        return capture_obj.wait_for_completion(timeout_seconds=30, stability_seconds=0)

    def upload(project_root: Path, run_dir: Path, evidence: dict[str, Any]) -> dict[str, Any]:
        calls["upload"] = (project_root, run_dir, evidence)
        if fail_stage == "upload":
            if fail_state == "FAILED":
                raise RuntimeError("boom")
            raise _StateError(fail_state)
        if upload_impl is not None:
            return upload_impl(project_root, run_dir, evidence)
        return {
            "state": DRAFT_SAVED,
            "job_id": "upload-job-1",
            "title": DRAFT_TITLE,
            "verified_draft": {
                "title": DRAFT_TITLE,
                "row_text": DRAFT_TITLE + " 草稿",
                "draft_list_url": "https://example.invalid/platform/post/list",
            },
            "video_sha256": hashlib.sha256(FAKE_MP4).hexdigest(),
        }

    def flow_capture(page, run_dir, cfg, prompt, **kwargs):
        class _Capture:
            def install(self):
                calls.setdefault("flow_capture_events", []).append("installed")

            def capture(self, status, **kw):
                calls.setdefault("flow_capture_events", []).append(status)
                return {
                    "flow_generation_id": "11111111-1111-4111-8111-111111111111",
                    "flow_project_id": "22222222-2222-4222-8222-222222222222",
                    "generation_id_capture_status": "captured",
                    "flow_generation_status": status,
                }

            def finalize(self, status, **kw):
                calls.setdefault("flow_capture_events", []).append(status)
                return {
                    "flow_generation_id": "11111111-1111-4111-8111-111111111111",
                    "flow_project_id": "22222222-2222-4222-8222-222222222222",
                    "generation_id_capture_status": "captured",
                    "flow_generation_status": status,
                }

        return _Capture()

    def prepare_article_source(
        project_root: Path, cfg: dict[str, Any], *, published_date: str | None = None,
        bound_source: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        calls["prepare_article_source"] = project_root
        if fail_stage == "prepare_article_source":
            raise RuntimeError("boom")
        candidates = find_candidate_summaries(project_root)
        if not candidates:
            empty_root = project_root / "outputs" / "empty_source_summary"
            empty_root.mkdir(parents=True, exist_ok=True)
            return {
                "state": "ARTICLE_SOURCE_READY",
                "job_id": "20260101_empty_micro_visual",
                "selected_article": {"article_id": ARTICLE_ID},
                "summary_run_dir": str(empty_root),
                "summary_input_root": str(empty_root),
                "discovery": {"found_article_count": 0},
            }
        candidate = candidates[0]
        input_root = Path(candidate["run_dir"]).parent
        return {
            "state": "ARTICLE_SOURCE_READY",
            "job_id": f"20260101_{ARTICLE_ID}_micro_visual",
            "candidate": candidate,
            "selected_article": {"article_id": ARTICLE_ID},
            "planner_summary_path": str(Path(candidate["run_dir"]) / "summary.json"),
            "article_package_dir": str(project_root),
            "summary_run_dir": str(candidate["run_dir"]),
            "summary_input_root": str(input_root),
            "discovery": {"found_article_count": 1},
        }

    def verify_identity(project_root: Path, *, config_override=None) -> dict[str, Any]:
        calls["verify_identity"] = (project_root, config_override)
        if fail_stage == "verify_identity":
            raise RuntimeError("boom")
        return {"verified": True, "account_name": "成核生长"}

    def dedup_used_keys(project_root: Path) -> dict[str, set[str]]:
        return {"sentence": set(), "visual_prompt": set(), "scene_recipe": set()}

    def record_dedup(project_root: Path, record: dict[str, Any]) -> None:
        calls.setdefault("dedup_records", []).append(record)

    deps = {
        "load_config": load_config,
        "flow_capture": flow_capture,
        "prepare_article_source": prepare_article_source,
        "verify_identity": verify_identity,
        "extract_visual_theme": lambda *_a, **_k: {
            "candidates": [],
            "selected": {"subject": "suspended droplets", "action": "drift and gather",
                         "environment": "a clear liquid environment"},
        },
        "compile_visual_prompt": lambda *_a, **_k: (
            "Create one 15 second 9:16 video with Omni Flash 1.2. "
            "One continuous microscopic shot: suspended droplets drift and gather "
            "in a clear liquid environment. No visible text. "
            "Resolution: 720p. Output count: 1. "
            "Generate the video once in a single pass. Do not extend. "
            "Instrumental music only. No human voice."
        ),
        "dedup_used_keys": dedup_used_keys,
        "record_dedup": record_dedup,
        "ensure_session": ensure_session,
        "browser": browser,
        "prepare_dir": prepare_dir,
        "capture": capture,
        "submit": submit,
        "locate_result": locate_result,
        "download_result": download_result,
        "upload": upload,
    }
    return deps, calls


def _last_ledger_record(root: Path) -> dict[str, Any]:
    lines = (root / "runtime" / "micro_visual_jobs.jsonl").read_text(
        encoding="utf-8"
    ).splitlines()
    assert lines, "ledger must contain at least one record"
    return json.loads(lines[-1])


# ---------------------------------------------------------------------------
# 1. Candidate discovery
# ---------------------------------------------------------------------------
def test_find_candidate_summaries_accepts_qa_passed_bound_summary(tmp_path: Path) -> None:
    run_dir = _write_summary_run(tmp_path)
    candidates = find_candidate_summaries(tmp_path)

    assert len(candidates) == 1
    candidate = candidates[0]
    assert candidate["run_dir"] == str(run_dir)
    assert candidate["manifest_path"] == str(
        run_dir / "article_summary_manifest.json"
    )
    assert candidate["article_id"] == ARTICLE_ID
    assert candidate["source_article_sha256"] == SOURCE_SHA
    assert candidate["summary_title"] == DRAFT_TITLE
    assert candidate["channels_title"] == DRAFT_TITLE
    assert candidate["core_thesis"] == CORE_THESIS
    assert candidate["article_title"] == "颗粒界面形成机制研究"
    assert set(candidate["claim_index"]) == {"c1", "c2"}
    assert candidate["claim_index"]["c1"]["source_excerpt"] == CLAIMS[0]["source_excerpt"]
    assert candidate["claim_index"]["c2"]["statement"] == CLAIMS[1]["statement"]
    assert candidate["content_qa"]["status"] == "PASS"


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param(
            {"manifest": {"source_article_sha256": OTHER_SHA}},
            id="wrong-source-sha",
        ),
        pytest.param(
            {"summary": {"article_id": "article-9999"}},
            id="mismatched-article-id",
        ),
        pytest.param(
            {"content_qa": {"status": "REVIEW"}},
            id="content-qa-not-pass",
        ),
        pytest.param(
            {"content_qa": {"source_article_sha256_matched": False}},
            id="sha-not-confirmed",
        ),
        pytest.param(
            {"content_qa": {"source_article_sha256_matched": "true"}},
            id="sha-confirmed-as-string",
        ),
        pytest.param({"manifest": {"content_type": "fact_card"}}, id="not-summary"),
        pytest.param({"summary": {"claims": []}}, id="missing-claims"),
        pytest.param(
            {"summary": {"claims": [{"claim_id": "c1", "statement": "只有陈述"}]}},
            id="claim-without-source-excerpt",
        ),
        pytest.param(
            {"summary": {"claims": [{"claim_id": "c1", "source_excerpt": "片段"}]}},
            id="claim-without-statement",
        ),
        pytest.param(
            {"summary": {"claims": [CLAIMS[0], dict(CLAIMS[0])]}},
            id="duplicate-claim-id",
        ),
        pytest.param({"summary": {"speech_units": []}}, id="no-speech-units"),
    ],
)
def test_find_candidate_summaries_rejects_ineligible_runs(
    tmp_path: Path, overrides: dict[str, Any]
) -> None:
    _write_summary_run(tmp_path, **overrides)
    assert find_candidate_summaries(tmp_path) == []


def test_find_candidate_summaries_skips_runs_with_missing_files(tmp_path: Path) -> None:
    run_dir = tmp_path / "outputs" / "broken-run"
    _write_json(run_dir / "article_summary_manifest.json", {"article_id": ARTICLE_ID})
    assert find_candidate_summaries(tmp_path) == []


# ---------------------------------------------------------------------------
# 2. Sentence selection and evidence binding
# ---------------------------------------------------------------------------
def test_select_sentence_returns_sentence_with_complete_evidence(tmp_path: Path) -> None:
    candidate = _one_candidate(tmp_path)
    evidence = select_sentence(candidate)

    assert evidence is not None
    assert evidence["selected_sentence"] == SENTENCE_B
    assert evidence["selected_sentence_sha256"] == sentence_key(
        ARTICLE_ID, SOURCE_SHA, SENTENCE_B
    )
    assert evidence["han_characters"] == han_count(SENTENCE_B)
    assert evidence["claim_ids"] == ["c1", "c2"]
    assert evidence["source_excerpt_references"] == [
        {"claim_id": "c1", "source_excerpt": CLAIMS[0]["source_excerpt"]},
        {"claim_id": "c2", "source_excerpt": CLAIMS[1]["source_excerpt"]},
    ]
    assert evidence["source_excerpt"] == CLAIMS[0]["source_excerpt"]
    assert evidence["article_id"] == ARTICLE_ID
    assert evidence["source_article_sha256"] == SOURCE_SHA
    assert evidence["summary_title"] == DRAFT_TITLE


def test_select_sentence_honours_used_keys_dedup(tmp_path: Path) -> None:
    candidate = _one_candidate(tmp_path)
    selected_b = sentence_key(ARTICLE_ID, SOURCE_SHA, SENTENCE_B)

    evidence = select_sentence(candidate, used_keys={selected_b})
    assert evidence is not None
    assert evidence["selected_sentence"] == SENTENCE_A
    assert evidence["selected_sentence_sha256"] == sentence_key(
        ARTICLE_ID, SOURCE_SHA, SENTENCE_A
    )

    selected_a = sentence_key(ARTICLE_ID, SOURCE_SHA, SENTENCE_A)
    assert select_sentence(candidate, used_keys={selected_a, selected_b}) is None


def test_resolve_draft_title_uses_frozen_channels_title_when_sentence_is_too_long(
    tmp_path: Path,
) -> None:
    candidate = _one_candidate(tmp_path)
    evidence = select_sentence(candidate)
    assert evidence is not None
    assert len(evidence["draft_title"]) > 16

    title, source = resolve_draft_title(evidence, candidate["summary"])

    assert title == DRAFT_TITLE
    assert source == "channels_title"
    assert evidence["selected_sentence"] == SENTENCE_B


def test_resolve_draft_title_fails_when_frozen_summary_has_no_valid_title() -> None:
    title, source = resolve_draft_title(
        {"draft_title": SENTENCE_B, "selected_sentence": SENTENCE_B},
        {"channels_title": "一个明确超过十六个字符的标题", "summary_title": "另一个明显超过限制的标题"},
    )
    assert title is None
    assert source is None


def test_select_sentence_returns_none_without_resolvable_claim_ids(tmp_path: Path) -> None:
    _write_summary_run(
        tmp_path,
        summary={
            "speech_units": [
                {"unit_id": "x1", "spoken_text": SENTENCE_A, "claim_ids": ["missing-1"]},
                {"unit_id": "x2", "spoken_text": SENTENCE_B, "claim_ids": ["missing-2"]},
                {"unit_id": "x3", "spoken_text": SENTENCE_C, "claim_ids": []},
            ]
        },
    )
    candidate = find_candidate_summaries(tmp_path)[0]
    assert select_sentence(candidate) is None


@pytest.mark.parametrize(
    "value,expected",
    [
        ("颗粒123，。！ABC 薄膜42%", 4),
        ("液滴在薄膜表面铺展。", 9),
        ("12345，。！？abcXYZ", 0),
    ],
)
def test_han_count_excludes_punctuation_digits_and_latin(value: str, expected: int) -> None:
    assert han_count(value) == expected


# ---------------------------------------------------------------------------
# 3. Flow prompt assembly
# ---------------------------------------------------------------------------
def test_build_flow_prompt_is_text_free_and_contains_fixed_blocks(tmp_path: Path) -> None:
    evidence = _one_evidence(tmp_path)
    prompt = build_flow_prompt(evidence, FLOW_CONFIG)

    assert evidence["draft_title"] not in prompt
    assert "15 second 9:16 video with flow-veo-3." in prompt
    assert VISUAL_REQUIREMENT in prompt
    assert COMPOSITION_REQUIREMENT in prompt
    assert MUSIC_REQUIREMENT in prompt
    assert "Instrumental music only." in prompt
    assert "No visible text" in prompt
    assert "No captions or subtitles" in prompt
    assert "No title cards" in prompt


def test_build_flow_prompt_has_no_chinese_or_evidence_leak(tmp_path: Path) -> None:
    evidence = _one_evidence(tmp_path)
    prompt = build_flow_prompt(evidence, FLOW_CONFIG)
    import re as _re
    _han = _re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
    assert _han.search(prompt) is None
    for value in (
        evidence["article_id"], evidence["source_article_sha256"],
        evidence["core_thesis"], evidence["article_title"],
        *evidence["claim_ids"],
    ):
        assert value not in prompt


@pytest.mark.parametrize(
    "config",
    [
        {},
        {"model": "flow-veo-3"},
        {"model": "flow-veo-3", "duration_seconds": "15"},
    ],
)
def test_build_flow_prompt_requires_model_duration_and_aspect(config: dict[str, str]) -> None:
    with pytest.raises(ValueError, match="Flow model"):
        build_flow_prompt({"selected_sentence": SENTENCE_B}, config)


# ---------------------------------------------------------------------------
# 4. Pipeline orchestration with injected deps
# ---------------------------------------------------------------------------
def test_pipeline_reaches_draft_saved_with_injected_deps(tmp_path: Path) -> None:
    _write_summary_run(tmp_path)
    deps, calls = _make_deps(tmp_path)

    result = run_literature_micro_visual(tmp_path, deps=deps)

    assert result["state"] == DRAFT_SAVED
    assert result["automatic_publication"] is False
    assert result["draft_title"] == DRAFT_TITLE
    assert result["verified_draft"]["title"] == DRAFT_TITLE
    assert calls["load_config"] == tmp_path
    assert calls["browser_entered"] is True and calls["browser_exited"] is True
    assert calls["install"] is True
    assert calls["wait"]["timeout_seconds"] == 30
    assert calls["wait"]["stability_seconds"] == 0
    # The article-specific Stage B prompt (injected above) must reach Flow; the
    # old fixed template is no longer authoritative.
    assert calls["submit_prompt"].startswith(deps["compile_visual_prompt"]({}, FLOW_CONFIG))
    assert "suspended droplets drift and gather" in calls["submit_prompt"]
    assert "Resolution: 720p" in calls["submit_prompt"]
    assert "Instrumental music only" in calls["submit_prompt"]

    job_id = result["job_id"]
    assert calls["prepare_dir"] == job_id
    run_dir = tmp_path / "outputs" / job_id
    assert (run_dir / "final.mp4").read_bytes() == FAKE_MP4
    assert (run_dir / "flow_original.mp4").read_bytes() == FAKE_MP4
    assert (run_dir / "draft_title.txt").read_text(encoding="utf-8").strip() == DRAFT_TITLE
    plan = json.loads((run_dir / "micro_visual_plan.json").read_text(encoding="utf-8"))
    assert plan["draft_title"] == DRAFT_TITLE
    assert plan["draft_title_source"] == "channels_title"
    source_evidence = json.loads((run_dir / "source_evidence.json").read_text(encoding="utf-8"))
    assert source_evidence["selected_sentence"] == SENTENCE_B
    assert source_evidence["selected_title_sha256"] == sentence_key(ARTICLE_ID, SOURCE_SHA, DRAFT_TITLE)
    assert (run_dir / "flow_prompt.txt").read_text(encoding="utf-8").strip() == calls["submit_prompt"]
    assert (run_dir / "final_video_sha256.txt").read_text(encoding="utf-8").strip() == hashlib.sha256(FAKE_MP4).hexdigest()
    assert json.loads((run_dir / "upload_result.json").read_text(encoding="utf-8"))["state"] == DRAFT_SAVED
    assert json.loads((run_dir / "run_result.json").read_text(encoding="utf-8"))["state"] == DRAFT_SAVED

    record = _last_ledger_record(tmp_path)
    assert record["draft_state"] == DRAFT_SAVED
    assert record["flow_submitted"] is True
    assert record["dedup_key"] == sentence_key(ARTICLE_ID, SOURCE_SHA, SENTENCE_B)
    assert record["verified_draft"]["title"] == DRAFT_TITLE


def test_pipeline_skips_when_no_eligible_summary(tmp_path: Path) -> None:
    deps, calls = _make_deps(tmp_path)
    result = run_literature_micro_visual(tmp_path, deps=deps)

    assert result == {
        "state": SKIPPED_NO_ELIGIBLE_SUMMARY,
        "automatic_publication": False,
        "reason": "no QA-passed summary from this run",
    }
    assert "submit_prompt" not in calls
    assert not (tmp_path / "runtime").exists()


def test_pipeline_skips_when_no_sentence_has_resolvable_claims(tmp_path: Path) -> None:
    _write_summary_run(
        tmp_path,
        summary={
            "speech_units": [
                {"unit_id": "x1", "spoken_text": SENTENCE_A, "claim_ids": ["missing"]},
                {"unit_id": "x2", "spoken_text": SENTENCE_B, "claim_ids": ["missing"]},
            ]
        },
    )
    deps, calls = _make_deps(tmp_path)
    result = run_literature_micro_visual(tmp_path, deps=deps)

    assert result == {
        "state": SKIPPED_NO_VISUALLY_SUITABLE_SENTENCE,
        "automatic_publication": False,
    }
    assert "submit_prompt" not in calls


def test_pipeline_blocks_before_identity_or_flow_when_summary_has_no_valid_title(
    tmp_path: Path,
) -> None:
    _write_summary_run(
        tmp_path,
        summary={
            "channels_title": "一个明显超过十六个字符的频道标题",
            "summary_title": "另一个同样超出标题限制的摘要标题",
        },
    )
    deps, calls = _make_deps(tmp_path)

    result = run_literature_micro_visual(tmp_path, deps=deps)

    assert result["state"] == SKIPPED_NO_VISUALLY_SUITABLE_SENTENCE
    assert "6-16 character" in result["reason"]
    assert "verify_identity" not in calls
    assert "submit_prompt" not in calls
    assert not (tmp_path / "outputs/20260101_article-1234_micro_visual").exists()


def test_pipeline_dedups_a_previously_submitted_summary(tmp_path: Path) -> None:
    _write_summary_run(tmp_path)
    first = run_literature_micro_visual(tmp_path, deps=_make_deps(tmp_path)[0])
    assert first["state"] == DRAFT_SAVED

    second = run_literature_micro_visual(tmp_path, deps=_make_deps(tmp_path)[0])
    assert second["state"] == SKIPPED_NO_ELIGIBLE_SUMMARY
    assert second["automatic_publication"] is False


def test_pipeline_returns_failed_draft_save_when_upload_reports_failure(tmp_path: Path) -> None:
    _write_summary_run(tmp_path)
    deps, calls = _make_deps(
        tmp_path,
        upload_impl=lambda root, run_dir, evidence: {
            "state": FAILED_DRAFT_SAVE,
            "title": DRAFT_TITLE,
            "verified_draft": None,
        },
    )
    result = run_literature_micro_visual(tmp_path, deps=deps)

    assert result["state"] == FAILED_DRAFT_SAVE
    assert result["automatic_publication"] is False
    assert result["verified_draft"] is None
    assert calls["submit_prompt"]
    assert _last_ledger_record(tmp_path)["draft_state"] == FAILED_DRAFT_SAVE


@pytest.mark.parametrize(
    "stage,state",
    [
        ("load_config", "BLOCKED_BROWSER_PROFILE"),
        ("ensure_session", "BLOCKED_BROWSER_PROFILE"),
        ("submit", "BLOCKED_FLOW_15S_UNAVAILABLE"),
        ("submit", "BLOCKED_FLOW_QUOTA"),
        ("capture.install", "BLOCKED_FLOW_DOWNLOAD"),
        ("capture.wait", "BLOCKED_FLOW_DOWNLOAD"),
        ("upload", "BLOCKED_DRAFT_UPLOAD_ADAPTER"),
        ("submit", "FAILED"),
    ],
)
def test_pipeline_produces_all_non_success_states(
    tmp_path: Path, stage: str, state: str
) -> None:
    _write_summary_run(tmp_path)
    deps, _ = _make_deps(tmp_path, fail_stage=stage, fail_state=state)
    result = run_literature_micro_visual(tmp_path, deps=deps)

    assert result["state"] == state
    assert result["automatic_publication"] is False
    assert _last_ledger_record(tmp_path)["draft_state"] == state


@pytest.mark.parametrize(
    "verified_draft",
    [None, {"title": "另一个标题"}],
    ids=["missing-verified-draft", "mismatched-verified-draft"],
)
def test_pipeline_should_not_claim_success_without_matching_verified_draft(
    tmp_path: Path, verified_draft: dict[str, str] | None
) -> None:
    _write_summary_run(tmp_path)
    deps, _ = _make_deps(
        tmp_path,
        upload_impl=lambda root, run_dir, evidence: {
            "state": DRAFT_SAVED,
            "title": DRAFT_TITLE,
            "verified_draft": verified_draft,
        },
    )
    result = run_literature_micro_visual(tmp_path, deps=deps)
    assert result["state"] == FAILED_DRAFT_SAVE


# ---------------------------------------------------------------------------
# 5. CLI exit code contract
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "result,expected_exit",
    [
        pytest.param(
            {
                "state": DRAFT_SAVED,
                "draft_title": DRAFT_TITLE,
                "verified_draft": {"title": DRAFT_TITLE, "row_text": DRAFT_TITLE + " row"},
            },
            0,
            id="saved-with-matching-draft",
        ),
        pytest.param(
            {"state": DRAFT_SAVED, "draft_title": DRAFT_TITLE, "verified_draft": None},
            2,
            id="saved-without-verified-draft",
        ),
        pytest.param(
            {
                "state": DRAFT_SAVED,
                "draft_title": DRAFT_TITLE,
                "verified_draft": {"title": "另一个标题"},
            },
            2,
            id="saved-with-mismatched-draft",
        ),
        pytest.param(
            {
                "state": DRAFT_SAVED,
                "draft_title": DRAFT_TITLE,
                "verified_draft": {"title": ""},
            },
            2,
            id="saved-with-empty-draft-title",
        ),
        pytest.param(
            {"state": SKIPPED_NO_ELIGIBLE_SUMMARY}, 2, id="skipped-no-summary"
        ),
        pytest.param(
            {"state": SKIPPED_NO_VISUALLY_SUITABLE_SENTENCE},
            2,
            id="skipped-no-sentence",
        ),
        pytest.param({"state": "BLOCKED_FLOW_DOWNLOAD"}, 2, id="blocked"),
        pytest.param({"state": FAILED_DRAFT_SAVE}, 2, id="failed-draft-save"),
    ],
)
def test_cli_exit_code_for_micro_visual_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, result: dict[str, Any], expected_exit: int
) -> None:
    calls: dict[str, Any] = {}

    def fake_run(
        project_root: Path, *, published_date: str | None = None, **_kwargs: Any
    ) -> dict[str, Any]:
        calls["project_root"] = project_root
        calls["published_date"] = published_date
        return dict(result)

    monkeypatch.setattr(cli, "run_literature_micro_visual", fake_run)

    exit_code = cli.main([
        "run-literature-micro-visual",
        "--project-root",
        str(tmp_path),
        "--published-date",
        "2026-11-26",
    ])

    assert exit_code == expected_exit
    assert calls["project_root"] == tmp_path
    assert calls["published_date"] == "2026-11-26"
