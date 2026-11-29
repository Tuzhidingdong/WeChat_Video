"""One BAT entry: resume a safe unfinished Micro Visual job or start a full new one."""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .micro_visual_browser import load_flow_config
from .micro_visual_flow_guard import FlowGuardError, submission_state
from .micro_visual_continuation import (
    continue_micro_visual_run, finalize_existing_draft,
)
from .micro_visual_pipeline import run_literature_micro_visual

LEDGER_PATH = "runtime/micro_visual_jobs.jsonl"
JOB_MARKER = "micro_visual_plan.json"
# States where a real job directory exists and downstream work can safely resume.
RESUMABLE_STATES = {
    "STOPPED_BEFORE_FLOW_SUBMIT", "FAILED", "FLOW_SUBMISSION_UNKNOWN",
    "BLOCKED_FLOW_DOWNLOAD", "FAILED_DRAFT_SAVE", "FAILED_VIDEO_VALIDATION",
    # Uploader identity is checked again on every resume; once the user fixes
    # login/account, the original job continues from the Flow stage.
    "BLOCKED_UPLOADER_IDENTITY",
}
# Real jobs that need a human/platform condition cleared; never auto-restarted.
MANUAL_BLOCK_STATES = {
    "BLOCKED_FLOW_15S_UNAVAILABLE",
    "BLOCKED_FLOW_QUOTA", "BLOCKED_BROWSER_PROFILE",
    "BLOCKED_DRAFT_UPLOAD_ADAPTER", "UPLOAD_UNKNOWN",
}
# Ledger-only records from stages that never created a job directory.
PRE_JOB_STATES = {
    "CONFIG_FAILURE", "BLOCKED_ARTICLE_SOURCE", "SKIPPED_NO_NEW_ARTICLE",
    "SKIPPED_NO_ELIGIBLE_SUMMARY", "SKIPPED_NO_VISUALLY_SUITABLE_SENTENCE",
    # Legacy records created before a production job directory existed.
    "STOPPED_AFTER_ARTICLE_SUMMARY", "BLOCKED_UPSTREAM_ACQUISITION",
}


class UnifiedDecisionError(RuntimeError):
    """Ambiguous, corrupt or unsafe job state: stop, never guess."""


@dataclass(frozen=True)
class Decision:
    action: str  # resume | complete | new | blocked
    job_id: str | None
    reason: str
    evidence: dict[str, Any]


def _read_ledger(root: Path) -> tuple[dict[str, dict[str, Any]], list[str]]:
    path = root / LEDGER_PATH
    if not path.is_file():
        return {}, []
    latest: dict[str, dict[str, Any]] = {}
    flow_submitted_seen: set[str] = set()
    corrupted: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            corrupted.append("ledger has an unparseable line")
            continue
        if not isinstance(record, dict) or not str(record.get("job_id") or "").strip():
            corrupted.append("ledger record lacks job_id")
            continue
        job_id = str(record["job_id"])
        # Submission is a monotonic safety fact. A later retry/error row must
        # never erase an earlier positive record that Flow was submitted.
        if record.get("flow_submitted") is True:
            flow_submitted_seen.add(job_id)
        latest[job_id] = record
    for job_id in flow_submitted_seen:
        latest[job_id]["flow_submitted"] = True
    return latest, corrupted


def _job_dirs(root: Path) -> dict[str, Path]:
    """Return job candidates, excluding only positively identified report folders.

    A copied plan by itself is not enough to declare a folder harmless. Only a
    folder with multiple explicit acceptance-report markers is excluded; any
    other malformed or identity-mismatched folder remains a candidate and is
    quarantined rather than silently disappearing.
    """
    outputs = root / "outputs"
    found: dict[str, Path] = {}
    report_markers = {
        "EXECUTION_REPORT.md", "ARTIFACT_SHA256.txt", "CODE_CHANGE_SUMMARY.md",
    }
    if not outputs.is_dir():
        return found
    for path in sorted(outputs.iterdir()):
        marker = path / JOB_MARKER
        if not path.is_dir() or not marker.is_file():
            continue
        try:
            plan = json.loads(marker.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            found[path.name] = path
            continue
        if isinstance(plan, dict):
            plan_job_id = str(plan.get("job_id") or "").strip()
            if plan_job_id and plan_job_id != path.name:
                present_markers = sum((path / name).is_file() for name in report_markers)
                if present_markers == len(report_markers):
                    # Positively identified diagnostic output containing a copied plan.
                    continue
        found[path.name] = path
    return found


def _has_verified_draft(record: dict[str, Any] | None) -> bool:
    """A persisted, read-back verified draft is terminal evidence."""
    if not isinstance(record, dict):
        return False
    draft = record.get("verified_draft")
    return (
        isinstance(draft, dict)
        and bool(str(draft.get("title") or "").strip())
        and bool(str(draft.get("row_text") or "").strip())
    )


def classify_jobs(root: Path) -> Decision:
    """Classify actionable jobs while isolating incomplete historical jobs.

    Quarantined entries are never resumed, uploaded or submitted again. Their
    evidence remains untouched and is returned to the caller for visibility.
    Corrupt ledger lines still block globally because their job identities and
    possible submission state cannot be established.
    """
    root = root.resolve()
    ledger, corrupted = _read_ledger(root)
    dirs = _job_dirs(root)
    if corrupted:
        raise UnifiedDecisionError("; ".join(corrupted))

    resumable: list[str] = []
    blocked: list[str] = []
    completed: list[str] = []
    quarantined: list[dict[str, Any]] = []

    def quarantine(
        job_id: str,
        record: dict[str, Any] | None,
        reason: str,
        *,
        classification: str | None = None,
    ) -> None:
        flow_submitted = (
            record.get("flow_submitted")
            if isinstance(record, dict) and "flow_submitted" in record
            else None
        )
        status = classification or (
            "SUBMITTED_WITHOUT_VERIFIED_CONTINUATION"
            if flow_submitted is True
            else "PRE_SUBMISSION_EVIDENCE_INCOMPLETE"
            if str((record or {}).get("draft_state") or "") == "STOPPED_BEFORE_FLOW_SUBMIT"
            else "INCOMPLETE_JOB_EVIDENCE"
            if flow_submitted is False
            else "JOB_STATE_UNKNOWN"
        )
        quarantined.append({
            "job_id": job_id,
            "draft_state": str((record or {}).get("draft_state") or "") or None,
            # Preserve the tri-state value; None is not interpreted as False.
            "flow_submitted": flow_submitted,
            "classification": status,
            "reason": reason,
        })

    for job_id in sorted(set(ledger) | set(dirs)):
        record = ledger.get(job_id)
        job_dir = dirs.get(job_id)
        state = str((record or {}).get("draft_state") or "")

        if job_dir is None:
            if state in PRE_JOB_STATES:
                flow_flag = record.get("flow_submitted")
                if (flow_flag is not True and flow_flag is not False and flow_flag is not None
                        and "flow_submitted" in record):
                    quarantine(
                        job_id, record,
                        f"invalid flow_submitted value {flow_flag!r}; refusing to infer submission state",
                        classification="SUBMISSION_FLAG_INVALID",
                    )
                elif flow_flag is True:
                    quarantine(
                        job_id, record,
                        "pre-job state conflicts with flow_submitted=true; submission status requires manual investigation",
                    )
                # These named upstream-only states have no production job
                # directory by definition; they are not video jobs.
                continue
            quarantine(job_id, record, "ledger record has no matching production job directory")
            continue

        # A verified, terminal draft is complete even when its historical job
        # predates today's binding/source-evidence/event schema. Never re-upload it.
        if state == "DRAFT_SAVED":
            if _has_verified_draft(record):
                completed.append(job_id)
            else:
                quarantine(
                    job_id, record,
                    "DRAFT_SAVED lacks a valid read-back verified_draft; never upload this job again automatically",
                    classification="DRAFT_SAVED_UNVERIFIED",
                )
            continue

        if record is None:
            quarantine(job_id, None, "job directory has no ledger state; submission status is unknown")
            continue

        flow_flag = record.get("flow_submitted")
        if ("flow_submitted" in record
                and flow_flag is not True
                and flow_flag is not False
                and flow_flag is not None):
            quarantine(
                job_id, record,
                f"invalid flow_submitted value {flow_flag!r}; refusing to infer submission state",
                classification="SUBMISSION_FLAG_INVALID",
            )
            continue

        try:
            plan = json.loads((job_dir / JOB_MARKER).read_text(encoding="utf-8"))
            if not isinstance(plan, dict) or str(plan.get("job_id") or "").strip() != job_id:
                raise ValueError("plan job_id does not match directory identity")
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            quarantine(job_id, record, f"job identity invalid: {exc}")
            continue

        required = ["flow_prompt.txt", "visual_theme_binding.json", "source_evidence.json"]
        missing = [name for name in required if not (job_dir / name).is_file()]
        if missing:
            reason = f"missing required artifacts: {missing}"
            if record.get("flow_submitted") is True:
                reason += "; flow_submitted=true, historical result is uncertain; never Generate this job again"
            quarantine(job_id, record, reason)
            continue
        try:
            binding = json.loads((job_dir / "visual_theme_binding.json").read_text(encoding="utf-8"))
            prompt_file = job_dir / "flow_prompt_submitted.txt"
            if not prompt_file.is_file():
                prompt_file = job_dir / "flow_prompt.txt"
            prompt = prompt_file.read_text(encoding="utf-8").strip()
            guard_state = submission_state(
                job_dir, job_id=job_id,
                run_id=str(binding.get("run_id") or ""), prompt=prompt,
            )
        except (OSError, json.JSONDecodeError, FlowGuardError, ValueError) as exc:
            quarantine(job_id, record, f"submission evidence invalid: {exc}")
            continue

        if guard_state == "pending":
            quarantine(
                job_id, record,
                "FLOW_SUBMISSION_PENDING: a durable pre-Generate marker exists without a verified generation event; do not retry Generate for this job",
                classification="FLOW_SUBMISSION_PENDING",
            )
        elif guard_state == "submitted":
            if state == "BLOCKED_UPLOADER_IDENTITY" or record.get("flow_submitted") is not True:
                quarantine(
                    job_id, record,
                    f"submitted Flow evidence conflicts with ledger state {state!r} or flow_submitted flag",
                )
                continue
            # A valid event is the only path to continuation after submission.
            resumable.append(job_id)
        elif record.get("flow_submitted") is True:
            quarantine(
                job_id, record,
                "flow_submitted=true without a valid generation event; historical result is uncertain; never Generate this job again",
                classification="SUBMITTED_WITHOUT_VERIFIED_CONTINUATION",
            )
        elif state in MANUAL_BLOCK_STATES:
            blocked.append(job_id)
        elif state in RESUMABLE_STATES:
            # Only an explicit pre-submit stop, or a pre-submit failure state
            # with an explicit False flag, may continue toward Generate. States
            # that imply post-submit work require the verified-event branch above.
            safe_pre_submit = (
                state == "STOPPED_BEFORE_FLOW_SUBMIT"
                or (
                    state in {"FAILED", "BLOCKED_UPLOADER_IDENTITY"}
                    and flow_flag is False
                )
            )
            if safe_pre_submit:
                resumable.append(job_id)
            else:
                quarantine(
                    job_id, record,
                    "this state lacks positive evidence that Generate was not submitted; cannot resume toward Generate automatically",
                    classification="SUBMISSION_STATUS_UNKNOWN",
                )
        else:
            quarantine(job_id, record, f"unknown job state {state!r}")

    if len(resumable) > 1 or len(blocked) > 1 or (resumable and blocked):
        raise UnifiedDecisionError(
            "unclear which job to continue; resumable=" + ",".join(resumable)
            + " blocked=" + ",".join(blocked)
        )
    quarantine_evidence = {"quarantined_jobs": quarantined}
    if blocked:
        job_id = blocked[0]
        return Decision(
            "blocked", job_id,
            f"job {job_id} needs manual clearance before continuation",
            {
                "job_id": job_id,
                "state": str(ledger[job_id].get("draft_state") or ""),
                **quarantine_evidence,
            },
        )
    if resumable:
        job_id = resumable[0]
        reason = "one safe unfinished job found"
        if quarantined:
            reason += f"; {len(quarantined)} uncertain historical job(s) isolated"
        return Decision("resume", job_id, reason, {
            "job_id": job_id,
            "state": str(ledger[job_id].get("draft_state") or ""),
            "flow_submitted": ledger[job_id].get("flow_submitted"),
            **quarantine_evidence,
        })

    reason = "no safe unfinished job; starting a full new production run"
    if quarantined:
        reason += f"; {len(quarantined)} uncertain historical job(s) isolated without modifying their evidence"
    return Decision("new", None, reason, {
        "completed_jobs": completed,
        **quarantine_evidence,
    })

def run_unified(
    project_root: Path,
    *,
    deps: dict[str, Any] | None = None,
    classify: Callable[[Path], Decision] = classify_jobs,
) -> dict[str, Any]:
    root = project_root.resolve()
    decision = classify(root)
    overrides = dict(deps or {})
    generated_run_id: str | None = None
    quarantined_jobs = list(decision.evidence.get("quarantined_jobs") or [])
    if decision.action == "blocked":
        return {
            "state": "FAILED", "automatic_publication": False,
            "reason": decision.reason,
            "unified_mode": "blocked", "unified_reason": decision.reason,
            "unified_job_id": decision.job_id,
            "unified_quarantined_jobs": quarantined_jobs,
        }
    if decision.action == "resume":
        resume_override = overrides.get("resume")
        if resume_override is not None:
            result = resume_override(root, decision.job_id)
        else:
            result = continue_micro_visual_run(root, decision.job_id, deps=overrides)
    elif decision.action == "complete":
        result = overrides.get("finalize", finalize_existing_draft)(root, decision.job_id)
    else:
        # Explicit full-production mode: keep the frozen config file untouched,
        # but do not stop at Flow for this run.
        generated_run_id = f"mv-{datetime.now().strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:8]}"
        mode_deps = dict(overrides)
        base_load = mode_deps.get("load_config") or load_flow_config

        def full_load(path: Path) -> dict[str, Any]:
            cfg = dict(base_load(path))
            cfg["stop_before_flow_submit"] = False
            return cfg

        mode_deps["load_config"] = full_load
        result = overrides.get("new_run", run_literature_micro_visual)(
            root, deps=mode_deps, run_id=generated_run_id
        )
    result = dict(result or {})
    result["unified_mode"] = decision.action
    result["unified_reason"] = decision.reason
    result["unified_job_id"] = (
        result.get("job_id") or decision.job_id
    ) if decision.action != "new" else result.get("job_id")
    result["unified_run_id"] = result.get("run_id") or generated_run_id
    result["unified_quarantined_jobs"] = quarantined_jobs
    return result
