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


def validate(record: dict[str, Any], *, job_id: str, run_id: str, prompt_sha: str,
             label: str) -> None:
    for key, expected in (("job_id", job_id), ("run_id", run_id),
                          ("flow_prompt_sha256", prompt_sha)):
        actual = str(record.get(key) or "")
        if expected and actual and actual != str(expected):
            raise FlowGuardError(f"{label} {key} mismatch: {actual} != {expected}")
    if not str(record.get("flow_prompt_sha256") or ""):
        raise FlowGuardError(f"{label} lacks flow_prompt_sha256")


def submission_state(
    run_dir: Path, *, job_id: str, run_id: str, prompt: str
) -> str:
    """new | pending | submitted | conflict."""
    run_dir = Path(run_dir)
    pending = load_pending(run_dir)
    event = load_event(run_dir)
    prompt_sha = _prompt_sha(prompt)
    if pending is not None:
        validate(pending, job_id=job_id, run_id=run_id, prompt_sha=prompt_sha,
                 label=PENDING_NAME)
        if event is None:
            return "pending"
        validate(event, job_id=job_id, run_id=run_id, prompt_sha=prompt_sha,
                 label=EVENT_NAME)
        return "submitted"
    if event is not None:
        # Legacy jobs saved before the pending marker existed.
        validate(event, job_id=job_id, run_id=run_id, prompt_sha=prompt_sha,
                 label=EVENT_NAME)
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
    if state == "conflict":
        raise FlowGuardError("Flow submission evidence is inconsistent")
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
