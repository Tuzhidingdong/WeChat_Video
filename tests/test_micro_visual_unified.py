"""Mock-based tests for the single unified BAT entry."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from wechat_video import micro_visual_unified as unified
from wechat_video.micro_visual_plan import prompt_sha256

PROMPT = "Create one 15 second 9:16 video.\nOne continuous microscopic shot: test.\n"


def _job(root: Path, job_id: str, *, state: str = "STOPPED_BEFORE_FLOW_SUBMIT",
         flow_submitted: bool | None = None, event: bool = False,
         verified: bool = False, artifacts: bool = True,
         created_at: str | None = None) -> Path:
    d = root / "outputs" / job_id
    d.mkdir(parents=True, exist_ok=True)
    if artifacts:
        (d / "micro_visual_plan.json").write_text(json.dumps({"job_id": job_id}), encoding="utf-8")
        (d / "flow_prompt.txt").write_text(PROMPT, encoding="utf-8")
        (d / "visual_theme_binding.json").write_text(json.dumps({
            "run_id": "mv-test", "article_id": "100000884_0",
            "source_article_sha256": "a" * 64, "source_run_id": "src-run",
        }), encoding="utf-8")
        (d / "source_evidence.json").write_text("{}", encoding="utf-8")
    if event:
        (d / "flow_generation_event.json").write_text(json.dumps({
            "job_id": job_id, "run_id": "mv-test",
            "flow_prompt_sha256": prompt_sha256(PROMPT.strip()),
            "flow_generation_status": "SUBMITTED",
        }), encoding="utf-8")
    ledger = root / unified.LEDGER_PATH
    ledger.parent.mkdir(parents=True, exist_ok=True)
    record: dict[str, Any] = {"job_id": job_id, "draft_state": state}
    if created_at is not None:
        record["created_at"] = created_at
    if flow_submitted is not None:
        record["flow_submitted"] = flow_submitted
    if verified:
        record["verified_draft"] = {"title": "标题", "row_text": "标题 2026-11-28"}
    with ledger.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return d


def test_cli_writes_terminal_state_on_failure(tmp_path: Path) -> None:
    import os
    import subprocess

    root = Path(__file__).resolve().parents[1]
    state = tmp_path / "state.json"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(root / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [str(root / ".venv/Scripts/python.exe"), "-X", "utf8", "-m", "wechat_video.cli",
         "run-micro-visual-unified", "--project-root", str(tmp_path),
         "--state-file", str(state)],
        cwd=tmp_path, env=env, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=180,
    )
    assert proc.returncode == 2
    data = json.loads(state.read_text(encoding="utf-8"))
    assert data["state"] != "RUNNING"
    assert data["exit_code"] == 2
    assert data["unified_mode"] in {"error", "new"}
    assert "原因" in data["message"] or "失败" in data["message"]


def test_bat_uses_single_unified_entry() -> None:
    root = Path(__file__).resolve().parents[1]
    bat = (root / "Run_Literature_Micro_Visual.bat").read_text(encoding="utf-8")
    assert "run-micro-visual-unified" in bat
    assert "run-literature-micro-visual" not in bat


def test_no_unfinished_job_starts_full_mode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _job(tmp_path, "done", state="DRAFT_SAVED", flow_submitted=True, verified=True, event=True)
    calls: dict[str, Any] = {}
    def finalize(_r: Path, j: str) -> dict[str, Any]:
        calls["finalize"] = j
        return {"state": "DRAFT_SAVED"}
    monkeypatch.setattr(unified, "finalize_existing_draft", finalize)
    monkeypatch.setattr(unified, "continue_micro_visual_run",
                        lambda *_a, **_k: pytest.fail("must not resume a completed job"))

    def new_run(_root: Path, *, deps: dict[str, Any], run_id: str) -> dict[str, Any]:
        cfg = deps["load_config"](_root)
        calls["stop_before_flow_submit"] = cfg["stop_before_flow_submit"]
        calls["run_id"] = run_id
        return {"state": "DRAFT_SAVED", "job_id": "new-job", "run_id": run_id,
                "verified_draft": {"title": "t", "row_text": "r"}}

    monkeypatch.setattr(unified, "run_literature_micro_visual", new_run)
    result = unified.run_unified(tmp_path, deps={
        "load_config": lambda _r: {"stop_before_flow_submit": True},
    })
    assert result["unified_mode"] == "new"
    assert calls["stop_before_flow_submit"] is False
    assert calls["run_id"].startswith("mv-")
    assert result["unified_run_id"] == calls["run_id"]
    assert result["unified_job_id"] == "new-job"


def test_stopped_job_resumes_original(tmp_path: Path) -> None:
    _job(tmp_path, "stopped")
    result = unified.run_unified(tmp_path, deps={
        "resume": lambda _r, j: {"state": "DRAFT_SAVED", "job_id": j,
                                  "verified_draft": {"title": "t", "row_text": "r"}},
        "new_run": lambda *_a, **_k: pytest.fail("must not create a new job"),
    })
    assert result["unified_mode"] == "resume"
    assert result["unified_job_id"] == "stopped"


def test_submitted_job_never_resubmits_generate(tmp_path: Path) -> None:
    _job(tmp_path, "submitted", state="FAILED", flow_submitted=True, event=True)
    captured: dict[str, Any] = {}

    def resume(_root: Path, job_id: str) -> dict[str, Any]:
        captured["job"] = job_id
        return {"state": "DRAFT_SAVED", "verified_draft": {"title": "t", "row_text": "r"}}

    result = unified.run_unified(tmp_path, deps={"resume": resume})
    assert result["unified_mode"] == "resume"
    assert captured["job"] == "submitted"


def test_downloaded_job_resumes_without_upstream(tmp_path: Path) -> None:
    _job(tmp_path, "downloaded", state="FAILED", flow_submitted=True, event=True)
    (tmp_path / "outputs/downloaded/final.mp4").write_bytes(b"x" * 1000)
    result = unified.run_unified(tmp_path, deps={
        "resume": lambda _r, j: {"state": "DRAFT_SAVED", "job_id": j,
                                  "verified_draft": {"title": "t", "row_text": "r"}},
    })
    assert result["unified_job_id"] == "downloaded"


def test_completed_job_is_not_uploaded_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _job(tmp_path, "complete", state="DRAFT_SAVED", flow_submitted=True, event=True, verified=True)
    calls: dict[str, Any] = {}
    def finalize(_r: Path, j: str) -> dict[str, Any]:
        calls["finalize"] = j
        return {"state": "DRAFT_SAVED", "verified_draft": {"title": "t", "row_text": "r"}}
    monkeypatch.setattr(unified, "finalize_existing_draft", finalize)
    monkeypatch.setattr(unified, "continue_micro_visual_run",
                        lambda *_a, **_k: pytest.fail("must not upload again"))
    def new_run(_root: Path, *, deps: dict[str, Any], run_id: str) -> dict[str, Any]:
        return {"state": "DRAFT_SAVED", "job_id": "new-job", "run_id": run_id,
                "verified_draft": {"title": "t", "row_text": "r"}}
    monkeypatch.setattr(unified, "run_literature_micro_visual", new_run)
    result = unified.run_unified(tmp_path, deps={
        "load_config": lambda _r: {"stop_before_flow_submit": True},
    })
    assert result["unified_mode"] == "new"
    assert "finalize" not in calls
    assert "resume" not in calls


def test_legacy_completed_job_is_terminal_without_current_schema_artifacts(
        tmp_path: Path) -> None:
    d = _job(tmp_path, "legacy-done", state="DRAFT_SAVED",
             flow_submitted=True, event=False, verified=True)
    # This historical success predates the binding/source-evidence requirements.
    (d / "visual_theme_binding.json").unlink()
    (d / "source_evidence.json").unlink()
    # Old event schema has a matching Prompt SHA but no job_id/run_id.
    (d / "flow_generation_event.json").write_text(json.dumps({
        "flow_prompt_sha256": prompt_sha256(PROMPT.strip()),
        "flow_submission_timestamp": "2026-11-28T22:00:00",
        "flow_generation_status": "SUBMITTED",
    }), encoding="utf-8")

    decision = unified.classify_jobs(tmp_path)
    assert decision.action == "new"
    assert "legacy-done" in decision.evidence["completed_jobs"]


def test_legacy_pre_job_ledger_states_do_not_block_new_run(tmp_path: Path) -> None:
    ledger = tmp_path / unified.LEDGER_PATH
    ledger.parent.mkdir(parents=True, exist_ok=True)
    records = [
        {"job_id": "ARTICLE_SUMMARY_ACCEPTANCE",
         "draft_state": "STOPPED_AFTER_ARTICLE_SUMMARY",
         "article_summary_sha256": "a" * 64},
        {"job_id": "UPSTREAM_ACQUISITION",
         "draft_state": "BLOCKED_UPSTREAM_ACQUISITION"},
    ]
    ledger.write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8",
    )

    decision = unified.classify_jobs(tmp_path)
    assert decision.action == "new"


def test_report_folder_with_copied_plan_is_not_a_job(tmp_path: Path) -> None:
    outputs = tmp_path / "outputs"
    for folder, copied_job in (
        ("pre_flow_cleanup_retest_20261128", "20261128_real_completed_job"),
        ("pre_flow_no_evidence_gate_20261128", "20261128_real_preflow_job"),
    ):
        d = outputs / folder
        d.mkdir(parents=True)
        (d / "micro_visual_plan.json").write_text(
            json.dumps({"job_id": copied_job}), encoding="utf-8")
        (d / "EXECUTION_REPORT.md").write_text("diagnostic report", encoding="utf-8")
        (d / "ARTIFACT_SHA256.txt").write_text("diagnostic hashes", encoding="utf-8")
        (d / "CODE_CHANGE_SUMMARY.md").write_text("diagnostic changes", encoding="utf-8")

    decision = unified.classify_jobs(tmp_path)
    assert decision.action == "new"


def test_copied_report_folder_cannot_satisfy_real_job_ledger(tmp_path: Path) -> None:
    outputs = tmp_path / "outputs"
    report = outputs / "pre_flow_no_evidence_gate_20261128"
    report.mkdir(parents=True)
    (report / "micro_visual_plan.json").write_text(
        json.dumps({"job_id": "20261128_real_preflow_job"}), encoding="utf-8")
    ledger = tmp_path / unified.LEDGER_PATH
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text(json.dumps({
        "job_id": "20261128_real_preflow_job",
        "draft_state": "STOPPED_BEFORE_FLOW_SUBMIT",
    }) + "\n", encoding="utf-8")

    decision = unified.classify_jobs(tmp_path)
    assert decision.action == "new"
    quarantined = decision.evidence["quarantined_jobs"]
    item = next(x for x in quarantined if x["job_id"] == "20261128_real_preflow_job")
    assert item["flow_submitted"] is None
    assert item["classification"] == "PRE_SUBMISSION_EVIDENCE_INCOMPLETE"


def test_pre_job_state_with_flow_submitted_true_is_quarantined(tmp_path: Path) -> None:
    ledger = tmp_path / unified.LEDGER_PATH
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text(json.dumps({
        "job_id": "ARTICLE_SUMMARY_ACCEPTANCE",
        "draft_state": "STOPPED_AFTER_ARTICLE_SUMMARY",
        "flow_submitted": True,
    }) + "\n", encoding="utf-8")

    decision = unified.classify_jobs(tmp_path)
    assert decision.action == "new"
    item = decision.evidence["quarantined_jobs"][0]
    assert item["job_id"] == "ARTICLE_SUMMARY_ACCEPTANCE"
    assert item["flow_submitted"] is True
    assert item["classification"] == "SUBMITTED_WITHOUT_VERIFIED_CONTINUATION"


def test_unidentified_plan_mismatch_is_not_silently_ignored(tmp_path: Path) -> None:
    d = tmp_path / "outputs" / "possibly-corrupt-job"
    d.mkdir(parents=True)
    (d / "micro_visual_plan.json").write_text(
        json.dumps({"job_id": "different-job-id"}), encoding="utf-8")
    decision = unified.classify_jobs(tmp_path)
    assert decision.action == "new"
    item = decision.evidence["quarantined_jobs"][0]
    assert item["job_id"] == "possibly-corrupt-job"
    assert item["classification"] == "JOB_STATE_UNKNOWN"


def test_matching_plan_directory_without_ledger_still_blocks(tmp_path: Path) -> None:
    d = tmp_path / "outputs" / "orphan-production-job"
    d.mkdir(parents=True)
    (d / "micro_visual_plan.json").write_text(
        json.dumps({"job_id": "orphan-production-job"}), encoding="utf-8")
    (d / "flow_prompt.txt").write_text(PROMPT, encoding="utf-8")
    (d / "visual_theme_binding.json").write_text(
        json.dumps({"run_id": "mv-orphan"}), encoding="utf-8")
    (d / "source_evidence.json").write_text("{}", encoding="utf-8")
    decision = unified.classify_jobs(tmp_path)
    assert decision.action == "new"
    item = decision.evidence["quarantined_jobs"][0]
    assert item["job_id"] == "orphan-production-job"
    assert "no ledger state" in item["reason"]


def test_incomplete_job_is_quarantined_without_mutating_it_or_blocking_new_run(
        tmp_path: Path) -> None:
    d = _job(tmp_path, "broken", state="FAILED", flow_submitted=None, artifacts=False)
    ledger_path = tmp_path / unified.LEDGER_PATH
    ledger_before = ledger_path.read_bytes()
    decision = unified.classify_jobs(tmp_path)
    assert decision.action == "new"
    item = decision.evidence["quarantined_jobs"][0]
    assert item["job_id"] == "broken"
    assert item["flow_submitted"] is None
    assert "matching production job directory" in item["reason"]

    def new_run(_root: Path, *, deps: dict[str, Any], run_id: str) -> dict[str, Any]:
        return {"state": "NEW_RUN", "job_id": "fresh-job", "run_id": run_id}

    result = unified.run_unified(tmp_path, deps={"new_run": new_run})
    assert result["unified_mode"] == "new"
    assert result["unified_job_id"] == "fresh-job"
    assert result["unified_quarantined_jobs"] == decision.evidence["quarantined_jobs"]
    assert ledger_path.read_bytes() == ledger_before
    assert (d / "micro_visual_plan.json").exists() is False


def test_submitted_without_event_is_quarantined_and_never_resumed(tmp_path: Path) -> None:
    _job(tmp_path, "unsafe", state="FAILED", flow_submitted=True)
    decision = unified.classify_jobs(tmp_path)
    assert decision.action == "new"
    item = decision.evidence["quarantined_jobs"][0]
    assert item["job_id"] == "unsafe"
    assert item["flow_submitted"] is True
    assert item["classification"] == "SUBMITTED_WITHOUT_VERIFIED_CONTINUATION"
    assert "never Generate this job again" in item["reason"]


def test_multiple_unfinished_jobs_resume_the_most_recent(tmp_path: Path) -> None:
    _job(tmp_path, "one", created_at="2026-11-29T08:00:00")
    _job(tmp_path, "two", created_at="2026-11-29T09:00:00")
    calls: list[str] = []

    def resume(_root: Path, job_id: str) -> dict[str, Any]:
        calls.append(job_id)
        return {"state": "STOPPED_BEFORE_FLOW_SUBMIT", "job_id": job_id}

    result = unified.run_unified(tmp_path, deps={"resume": resume})
    assert result["unified_mode"] == "resume"
    assert result["unified_job_id"] == "two"
    assert calls == ["two"]
    assert result["unified_superseded_job_ids"] == ["one"]


def test_multiple_unfinished_jobs_without_reliable_dates_still_stop(tmp_path: Path) -> None:
    _job(tmp_path, "one", created_at="2026-11-29T08:00:00")
    _job(tmp_path, "two")
    with pytest.raises(unified.UnifiedDecisionError, match="missing/invalid created_at"):
        unified.classify_jobs(tmp_path)


def test_latest_manual_block_prevents_resuming_an_older_job(tmp_path: Path) -> None:
    _job(tmp_path, "older-safe", created_at="2026-11-29T08:00:00")
    _job(tmp_path, "newer-quota-block", state="BLOCKED_FLOW_QUOTA",
         created_at="2026-11-29T09:00:00")
    decision = unified.classify_jobs(tmp_path)
    assert decision.action == "blocked"
    assert decision.job_id == "newer-quota-block"
    assert decision.evidence["superseded_job_ids"] == ["older-safe"]


def test_invalid_history_policy_fails_closed(tmp_path: Path) -> None:
    policy = tmp_path / unified.HISTORY_POLICY_PATH
    policy.parent.mkdir(parents=True, exist_ok=True)
    policy.write_text("{not json", encoding="utf-8")
    with pytest.raises(unified.UnifiedDecisionError, match="history policy is unreadable"):
        unified.classify_jobs(tmp_path)


def test_history_baseline_ignores_all_preexisting_jobs_without_deleting_them(
        tmp_path: Path) -> None:
    old = _job(tmp_path, "old-job", state="STOPPED_BEFORE_FLOW_SUBMIT")
    done = _job(tmp_path, "old-completed", state="DRAFT_SAVED", verified=True)
    ledger_path = tmp_path / unified.LEDGER_PATH
    ledger_before = ledger_path.read_bytes()
    old_plan_before = (old / "micro_visual_plan.json").read_bytes()

    policy = unified.initialize_history_policy(tmp_path)
    assert policy["policy"] == "ignore_preexisting_history"
    assert set(policy["ignored_job_ids"]) == {"old-job", "old-completed"}
    assert policy["ignored_job_count"] == 2
    assert ledger_path.read_bytes() == ledger_before
    assert (old / "micro_visual_plan.json").read_bytes() == old_plan_before
    assert (done / "micro_visual_plan.json").is_file()

    # A second initialization is idempotent and does not absorb later jobs.
    new = _job(tmp_path, "new-job", created_at="2026-11-29T10:00:00")
    repeated = unified.initialize_history_policy(tmp_path)
    assert repeated == policy
    decision = unified.classify_jobs(tmp_path)
    assert decision.action == "resume"
    assert decision.job_id == "new-job"
    assert decision.evidence["ignored_history_job_ids"] == ["old-completed", "old-job"]
    assert new.is_dir()


def test_prior_flow_submitted_true_cannot_be_erased_by_later_false_ledger_row(
        tmp_path: Path) -> None:
    _job(tmp_path, "ever-submitted", state="FAILED", flow_submitted=True, event=False)
    ledger = tmp_path / unified.LEDGER_PATH
    with ledger.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({
            "job_id": "ever-submitted",
            "draft_state": "FAILED",
            "flow_submitted": False,
            "error": "later diagnostic row",
        }) + "\n")

    decision = unified.classify_jobs(tmp_path)
    assert decision.action == "new"
    item = decision.evidence["quarantined_jobs"][0]
    assert item["job_id"] == "ever-submitted"
    assert item["flow_submitted"] is True
    assert item["classification"] == "SUBMITTED_WITHOUT_VERIFIED_CONTINUATION"


def test_uncertain_jobs_are_reported_while_verified_drafts_remain_completed(
        tmp_path: Path) -> None:
    _job(tmp_path, "unknown-no-event", state="FAILED", flow_submitted=True, event=False)
    _job(tmp_path, "verified-draft", state="DRAFT_SAVED",
         flow_submitted=True, verified=True, event=False)

    decision = unified.classify_jobs(tmp_path)
    assert decision.action == "new"
    assert decision.evidence["completed_jobs"] == ["verified-draft"]
    assert [item["job_id"] for item in decision.evidence["quarantined_jobs"]] == [
        "unknown-no-event"
    ]



def test_failed_job_with_missing_submission_flag_is_quarantined_not_resumed(
        tmp_path: Path) -> None:
    _job(tmp_path, "failed-unknown", state="FAILED", flow_submitted=None)
    decision = unified.classify_jobs(tmp_path)
    assert decision.action == "new"
    item = decision.evidence["quarantined_jobs"][0]
    assert item["job_id"] == "failed-unknown"
    assert item["flow_submitted"] is None
    assert item["classification"] == "SUBMISSION_STATUS_UNKNOWN"
    assert "lacks positive evidence" in item["reason"]


def test_failed_job_with_explicit_false_and_no_pending_marker_can_resume(
        tmp_path: Path) -> None:
    _job(tmp_path, "failed-before-submit", state="FAILED", flow_submitted=False)
    decision = unified.classify_jobs(tmp_path)
    assert decision.action == "resume"
    assert decision.job_id == "failed-before-submit"


def test_post_submit_state_with_false_flag_is_quarantined_as_conflicting_evidence(
        tmp_path: Path) -> None:
    _job(tmp_path, "download-state-conflict", state="BLOCKED_FLOW_DOWNLOAD",
         flow_submitted=False, event=False)
    decision = unified.classify_jobs(tmp_path)
    assert decision.action == "new"
    item = decision.evidence["quarantined_jobs"][0]
    assert item["job_id"] == "download-state-conflict"
    assert item["flow_submitted"] is False
    assert item["classification"] == "SUBMISSION_STATUS_UNKNOWN"
    assert "lacks positive evidence" in item["reason"]
