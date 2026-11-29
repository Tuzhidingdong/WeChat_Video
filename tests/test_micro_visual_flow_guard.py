"""Durable pre-Generate marker tests."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from wechat_video.micro_visual_flow_guard import (
    PENDING_NAME, FlowGuardError, guard_before_submit, load_pending, submission_state,
)
from wechat_video.micro_visual_plan import prompt_sha256

PROMPT = "Create one 15 second 9:16 video.\nOne continuous microscopic shot: micelles.\n"


def _event(d: Path, *, job: str, run_id: str, sha: str | None = None) -> None:
    (d / "flow_generation_event.json").write_text(json.dumps({
        "job_id": job, "run_id": run_id,
        "flow_prompt_sha256": sha or prompt_sha256(PROMPT.strip()),
        "flow_generation_status": "SUBMITTED",
    }), encoding="utf-8")


def test_guard_writes_pending_then_blocks_second_submit(tmp_path: Path) -> None:
    pending = guard_before_submit(tmp_path, job_id="job", run_id="mv-1", prompt=PROMPT)
    assert pending["status"] == "PENDING"
    assert pending["flow_prompt_sha256"] == prompt_sha256(PROMPT.strip())
    assert (tmp_path / PENDING_NAME).is_file()
    assert submission_state(tmp_path, job_id="job", run_id="mv-1", prompt=PROMPT) == "pending"
    with pytest.raises(FlowGuardError, match="FLOW_SUBMISSION_PENDING"):
        guard_before_submit(tmp_path, job_id="job", run_id="mv-1", prompt=PROMPT)


def test_pending_plus_valid_event_allows_only_resume(tmp_path: Path) -> None:
    guard_before_submit(tmp_path, job_id="job", run_id="mv-1", prompt=PROMPT)
    _event(tmp_path, job="job", run_id="mv-1")
    assert submission_state(tmp_path, job_id="job", run_id="mv-1", prompt=PROMPT) == "submitted"
    with pytest.raises(FlowGuardError, match="already submitted"):
        guard_before_submit(tmp_path, job_id="job", run_id="mv-1", prompt=PROMPT)


def test_identity_mismatch_blocks(tmp_path: Path) -> None:
    guard_before_submit(tmp_path, job_id="job", run_id="mv-1", prompt=PROMPT)
    with pytest.raises(FlowGuardError, match="run_id mismatch"):
        submission_state(tmp_path, job_id="job", run_id="mv-2", prompt=PROMPT)
    with pytest.raises(FlowGuardError, match="flow_prompt_sha256 mismatch"):
        submission_state(tmp_path, job_id="job", run_id="mv-1",
                         prompt=PROMPT + "tampered\n")
    assert load_pending(tmp_path) is not None
