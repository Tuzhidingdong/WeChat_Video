"""Persistent pre-Generate intent marker shared by both Micro Visual entries.

The marker is written BEFORE the Generate click. If a crash happens after the
platform accepted the request but before the generation event is saved, the
next run must never assume Generate did not happen.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import channels_uploader as cu
from .micro_visual_plan import prompt_sha256

PENDING_NAME = "flow_submission_pending.json"
EVENT_NAME = "flow_generation_event.json"


class FlowGuardError(RuntimeError):
    pass


def _load(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FlowGuardError(f"cannot read {path.name}: {exc}") from exc
    if not isinstance(value, dict):
        raise FlowGuardError(f"{path.name} is not a JSON object")
    return value


def load_pending(run_dir: Path) -> dict[str, Any] | None:
    return _load(Path(run_dir) / PENDING_NAME)


def load_event(run_dir: Path) -> dict[str, Any] | None:
    return _load(Path(run_dir) / EVENT_NAME)


def _prompt_sha(prompt: str) -> str:
    return prompt_sha256(str(prompt).strip())


def _required(record: dict[str, Any], key: str, label: str) -> str:
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise FlowGuardError(f"{label} {key} is missing or empty")
    return value.strip()


def _expected(name: str, value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        raise FlowGuardError(f"caller identity {name} is missing; refusing to guard submission")
    return text


def validate_pending(
    record: dict[str, Any], *, job_id: str, run_id: str, prompt_sha: str
) -> None:
    """Every pending field must be present, non-empty and match this job."""
    expected_job, expected_run, expected_sha = (
        _expected("job_id", job_id), _expected("run_id", run_id),
        _expected("flow_prompt_sha256", prompt_sha),
    )
    status = _required(record, "status", PENDING_NAME)
    if status != "PENDING":
        raise FlowGuardError(f"{PENDING_NAME} status is {status!r}, expected PENDING")
    actual_job = _required(record, "job_id", PENDING_NAME)
    actual_run = _required(record, "run_id", PENDING_NAME)
    frozen_run = _required(record, "frozen_run_id", PENDING_NAME)
    actual_sha = _required(record, "flow_prompt_sha256", PENDING_NAME)
    if frozen_run != actual_run:
        raise FlowGuardError(
            f"{PENDING_NAME} frozen_run_id mismatch: {frozen_run} != {actual_run}"
        )
    if actual_job != expected_job:
        raise FlowGuardError(f"{PENDING_NAME} job_id mismatch: {actual_job} != {expected_job}")
    if actual_run != expected_run:
        raise FlowGuardError(f"{PENDING_NAME} run_id mismatch: {actual_run} != {expected_run}")
    if actual_sha != expected_sha:
        raise FlowGuardError(
            f"{PENDING_NAME} flow_prompt_sha256 mismatch: {actual_sha} != {expected_sha}"
        )


def validate_event(
    record: dict[str, Any], *, job_id: str, run_id: str, prompt_sha: str
) -> None:
    """Required event identity fields must be present, non-empty and match."""
    expected_job, expected_run, expected_sha = (
        _expected("job_id", job_id), _expected("run_id", run_id),
        _expected("flow_prompt_sha256", prompt_sha),
    )
    actual_job = _required(record, "job_id", EVENT_NAME)
    actual_run = _required(record, "run_id", EVENT_NAME)
    actual_sha = _required(record, "flow_prompt_sha256", EVENT_NAME)
    if actual_job != expected_job:
        raise FlowGuardError(f"{EVENT_NAME} job_id mismatch: {actual_job} != {expected_job}")
    if actual_run != expected_run:
        raise FlowGuardError(f"{EVENT_NAME} run_id mismatch: {actual_run} != {expected_run}")
    if actual_sha != expected_sha:
        raise FlowGuardError(
            f"{EVENT_NAME} flow_prompt_sha256 mismatch: {actual_sha} != {expected_sha}"
        )


def submission_state(
    run_dir: Path, *, job_id: str, run_id: str, prompt: str
) -> str:
    """new | pending | submitted. Any malformed evidence raises FlowGuardError."""
    run_dir = Path(run_dir)
    # Validate caller identity even when no evidence file exists.
    _expected("job_id", job_id)
    _expected("run_id", run_id)
    if not str(prompt or "").strip():
        raise FlowGuardError("caller prompt is empty; refusing to guard submission")
    pending = load_pending(run_dir)
    event = load_event(run_dir)
    prompt_sha = _prompt_sha(prompt)
    if pending is not None:
        validate_pending(pending, job_id=job_id, run_id=run_id, prompt_sha=prompt_sha)
        if event is None:
            return "pending"
        validate_event(event, job_id=job_id, run_id=run_id, prompt_sha=prompt_sha)
        return "submitted"
    if event is not None:
        # Legacy jobs saved before the pending marker existed.
        validate_event(event, job_id=job_id, run_id=run_id, prompt_sha=prompt_sha)
        return "submitted"
    return "new"


def guard_before_submit(
    run_dir: Path, *, job_id: str, run_id: str, prompt: str
) -> dict[str, Any]:
    """Write the durable intent marker; only then may the caller click Generate."""
    run_dir = Path(run_dir)
    state = submission_state(run_dir, job_id=job_id, run_id=run_id, prompt=prompt)
    if state == "pending":
        raise FlowGuardError(
            "FLOW_SUBMISSION_PENDING: Generate may have been accepted by the platform; "
            "verify manually. Never submit again."
        )
    if state == "submitted":
        raise FlowGuardError("Flow already submitted for this job; never submit again")
    from datetime import datetime

    pending = {
        "schema_version": 1,
        "status": "PENDING",
        "job_id": job_id,
        "frozen_run_id": run_id,
        "run_id": run_id,
        "flow_prompt_sha256": _prompt_sha(prompt),
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "policy": "written_before_generate_click; never auto-retry when event is absent",
    }
    run_dir.mkdir(parents=True, exist_ok=True)
    cu._write_json_atomic(run_dir / PENDING_NAME, pending)
    return pending
