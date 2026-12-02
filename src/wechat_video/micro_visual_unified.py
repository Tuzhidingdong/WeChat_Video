"""One BAT entry: resume a safe unfinished Micro Visual job or start a full new one."""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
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
HISTORY_POLICY_PATH = "runtime/micro_visual_history_policy.json"
HISTORY_POLICY_SCHEMA = 1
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
    "SKIPPED_NO_ELIGIBLE_SUMMARY", "SKIPPED_NO_VISUALLY_SUITABLE_TITLE",
    # Legacy records created before the title-candidate contract existed.
    "SKIPPED_NO_VISUALLY_SUITABLE_SENTENCE",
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


def _load_history_policy(root: Path) -> dict[str, Any]:
    """Load the one-time pre-existing-history baseline, if initialized."""
    path = root / HISTORY_POLICY_PATH
    if not path.is_file():
        return {"schema_version": HISTORY_POLICY_SCHEMA, "ignored_job_ids": []}
    try:
        policy = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise UnifiedDecisionError(f"history policy is unreadable: {exc}") from exc
    if not isinstance(policy, dict):
        raise UnifiedDecisionError("history policy must be a JSON object")
    ids = policy.get("ignored_job_ids")
    if (
        policy.get("schema_version") != HISTORY_POLICY_SCHEMA
        or policy.get("policy") != "ignore_preexisting_history"
        or not isinstance(ids, list)
        or any(not isinstance(item, str) or not item.strip() for item in ids)
        or len(ids) != len(set(ids))
    ):
        raise UnifiedDecisionError("history policy has an invalid schema or ignored_job_ids")
    return policy


def initialize_history_policy(root: Path) -> dict[str, Any]:
    """Freeze all currently known jobs as ignored history without deleting them.

    This is an explicit, idempotent one-time migration. A pre-existing policy is
    never overwritten, and corrupt ledger data prevents initialization.
    """
    root = root.resolve()
    path = root / HISTORY_POLICY_PATH
    if path.is_file():
        return _load_history_policy(root)

    ledger_path = root / LEDGER_PATH
    ledger_bytes = ledger_path.read_bytes() if ledger_path.is_file() else b""
    ledger, corrupted = _read_ledger(root)
    if corrupted:
        raise UnifiedDecisionError(
            "cannot initialize history baseline while ledger is corrupt: "
            + "; ".join(corrupted)
        )
    dirs = _job_dirs(root)
    ignored_job_ids = sorted(set(ledger) | set(dirs))
    directory_manifest = "\n".join(sorted(dirs)).encode("utf-8")
    policy = {
        "schema_version": HISTORY_POLICY_SCHEMA,
        "policy": "ignore_preexisting_history",
        "initialized_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "ignored_job_ids": ignored_job_ids,
        "ignored_job_count": len(ignored_job_ids),
        "ledger_sha256": hashlib.sha256(ledger_bytes).hexdigest(),
        "job_directory_names_sha256": hashlib.sha256(directory_manifest).hexdigest(),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(policy, ensure_ascii=False, indent=2) + "\n"
    try:
        with path.open("x", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
    except FileExistsError:
        # Another initializer won the race. Never overwrite its frozen baseline.
        return _load_history_policy(root)
    return policy


def _created_at_timestamp(record: dict[str, Any]) -> float | None:
    """Parse the ledger's authoritative creation time for deterministic recency."""
    raw = record.get("created_at")
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        value = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).timestamp()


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
    history_policy = _load_history_policy(root)
    ignored_history = sorted(set(history_policy.get("ignored_job_ids") or []))
    if corrupted:
        raise UnifiedDecisionError("; ".join(corrupted))

    resumable: list[tuple[str, dict[str, Any]]] = []
    blocked: list[tuple[str, dict[str, Any]]] = []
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

    for job_id in sorted((set(ledger) | set(dirs)) - set(ignored_history)):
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
            resumable.append((job_id, record))
        elif record.get("flow_submitted") is True:
            quarantine(
                job_id, record,
                "flow_submitted=true without a valid generation event; historical result is uncertain; never Generate this job again",
                classification="SUBMITTED_WITHOUT_VERIFIED_CONTINUATION",
            )
        elif state in MANUAL_BLOCK_STATES:
            blocked.append((job_id, record))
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
                resumable.append((job_id, record))
            else:
                quarantine(
                    job_id, record,
                    "this state lacks positive evidence that Generate was not submitted; cannot resume toward Generate automatically",
                    classification="SUBMISSION_STATUS_UNKNOWN",
                )
        else:
            quarantine(job_id, record, f"unknown job state {state!r}")

    # Prefer the most recent safely actionable historical job. Never guess when
    # multiple candidates have missing or colliding ledger timestamps.
    candidates: list[tuple[str, str, dict[str, Any]]] = [
        (job_id, "resume", record) for job_id, record in resumable
    ] + [
        (job_id, "blocked", record) for job_id, record in blocked
    ]
    superseded_job_ids: list[str] = []
    selected: tuple[str, str, dict[str, Any]] | None = None
    if len(candidates) == 1:
        selected = candidates[0]
    elif len(candidates) > 1:
        dated: list[tuple[float, str, str, dict[str, Any]]] = []
        missing_dates: list[str] = []
        for job_id, action, record in candidates:
            timestamp = _created_at_timestamp(record)
            if timestamp is None:
                missing_dates.append(job_id)
            else:
                dated.append((timestamp, job_id, action, record))
        if missing_dates:
            raise UnifiedDecisionError(
                "cannot determine most recent unfinished job; missing/invalid created_at for "
                + ",".join(sorted(missing_dates))
            )
        dated.sort(key=lambda item: item[0])
        if len({item[0] for item in dated}) != len(dated):
            collisions = [
                item[1] for item in dated
                if sum(other[0] == item[0] for other in dated) > 1
            ]
            raise UnifiedDecisionError(
                "cannot determine most recent unfinished job; created_at collision for "
                + ",".join(sorted(set(collisions)))
            )
        latest = dated[-1]
        selected = (latest[1], latest[2], latest[3])
        superseded_job_ids = [item[1] for item in dated[:-1]]

    quarantine_evidence = {
        "quarantined_jobs": quarantined,
        "ignored_history_job_ids": ignored_history,
        "superseded_job_ids": superseded_job_ids,
    }
    if selected and selected[1] == "blocked":
        job_id, _action, record = selected
        return Decision(
            "blocked", job_id,
            f"most recent unfinished job {job_id} needs manual clearance before continuation",
            {
                "job_id": job_id,
                "state": str(record.get("draft_state") or ""),
                **quarantine_evidence,
            },
        )
    if selected and selected[1] == "resume":
        job_id, _action, record = selected
        reason = "one safe unfinished job found"
        if len(candidates) > 1:
            reason = (
                f"selected most recent safe unfinished job {job_id}; "
                f"{len(superseded_job_ids)} older unfinished job(s) superseded for automatic selection"
            )
        if quarantined:
            reason += f"; {len(quarantined)} uncertain historical job(s) isolated"
        if ignored_history:
            reason += f"; {len(ignored_history)} pre-policy historical job(s) ignored"
        return Decision("resume", job_id, reason, {
            "job_id": job_id,
            "state": str(record.get("draft_state") or ""),
            "flow_submitted": record.get("flow_submitted"),
            **quarantine_evidence,
        })

    reason = "no safe unfinished job; starting a full new production run"
    if quarantined:
        reason += f"; {len(quarantined)} uncertain historical job(s) isolated without modifying their evidence"
    if ignored_history:
        reason += f"; {len(ignored_history)} pre-policy historical job(s) ignored without deleting their files"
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
    ignored_history_job_ids = list(decision.evidence.get("ignored_history_job_ids") or [])
    superseded_job_ids = list(decision.evidence.get("superseded_job_ids") or [])
    if decision.action == "blocked":
        return {
            "state": "FAILED", "automatic_publication": False,
            "reason": decision.reason,
            "unified_mode": "blocked", "unified_reason": decision.reason,
            "unified_job_id": decision.job_id,
            "unified_quarantined_jobs": quarantined_jobs,
            "unified_ignored_history_job_ids": ignored_history_job_ids,
            "unified_superseded_job_ids": superseded_job_ids,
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
    result["unified_ignored_history_job_ids"] = ignored_history_job_ids
    result["unified_superseded_job_ids"] = superseded_job_ids
    return result
