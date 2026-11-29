"""Fail-closed identity validation for pending/event, through the real unified path."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

import pytest

from wechat_video import micro_visual_continuation as cont
from wechat_video import micro_visual_unified as unified
from wechat_video.micro_visual_flow_guard import PENDING_NAME, EVENT_NAME
from wechat_video.micro_visual_plan import prompt_sha256

JOB = "job-guard"
RUN_ID = "mv-guard"
PROMPT = "Create one 15 second 9:16 video.\nOne continuous microscopic shot: micelles.\n"
SHA = prompt_sha256(PROMPT.strip())


def _valid_pending() -> dict[str, Any]:
    return {"schema_version": 1, "status": "PENDING", "job_id": JOB, "run_id": RUN_ID,
            "frozen_run_id": RUN_ID, "flow_prompt_sha256": SHA,
            "created_at": "2026-11-29T00:00:00"}


def _valid_event() -> dict[str, Any]:
    return {"job_id": JOB, "run_id": RUN_ID, "flow_prompt_sha256": SHA,
            "flow_generation_status": "SUBMITTED",
            "flow_submission_timestamp": "2026-11-29T00:00:00"}


def _setup(root: Path, *, pending: dict[str, Any] | None,
           event: dict[str, Any] | None, submitted: bool = False,
           final: bool = False) -> Path:
    d = root / "outputs" / JOB
    d.mkdir(parents=True, exist_ok=True)
    (d / "micro_visual_plan.json").write_text(json.dumps({
        "job_id": JOB, "draft_title": "盐效应与界面离子调控",
    }), encoding="utf-8")
    (d / "flow_prompt.txt").write_text(PROMPT, encoding="utf-8")
    (d / "visual_theme_binding.json").write_text(json.dumps({
        "job_id": JOB, "run_id": RUN_ID, "article_id": "100000884_0",
        "source_article_sha256": "a" * 64, "source_run_id": "src",
        "flow_prompt_sha256": SHA,
    }), encoding="utf-8")
    (d / "source_evidence.json").write_text(json.dumps({
        "article_id": "100000884_0", "source_article_sha256": "a" * 64,
        "selected_sentence_sha256": "b" * 64,
    }), encoding="utf-8")
    (d / "draft_title.txt").write_text("盐效应与界面离子调控\n", encoding="utf-8")
    if pending is not None:
        (d / PENDING_NAME).write_text(json.dumps(pending), encoding="utf-8")
    if event is not None:
        (d / EVENT_NAME).write_text(json.dumps(event), encoding="utf-8")
    if final:
        (d / "final.mp4").write_bytes(b"x" * 200_000)
    ledger = root / unified.LEDGER_PATH
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text(json.dumps({
        "job_id": JOB, "draft_state": "FAILED", "flow_submitted": submitted,
    }) + "\n", encoding="utf-8")
    return d


def _deps(tmp: Path, calls: dict[str, Any]) -> dict[str, Any]:
    class Browser:
        def __init__(self) -> None:
            self.page = None

        def __enter__(self) -> "Browser":
            return self

        def __exit__(self, *_a: Any) -> None:
            return None

    class Capture:
        def __init__(self, *_a: Any, **_k: Any) -> None:
            pass

        def install(self) -> None:
            pass

    class FlowCapture:
        def __init__(self, *_a: Any, **_k: Any) -> None:
            pass

        def install(self) -> None:
            pass

        def capture(self, status: str, **_kw: Any) -> dict[str, Any]:
            return {"flow_generation_status": status, "job_id": JOB, "run_id": RUN_ID}

        def finalize(self, status: str, **_kw: Any) -> dict[str, Any]:
            return {"flow_generation_status": status, "job_id": JOB, "run_id": RUN_ID}

    def submit(*_a: Any, **_k: Any) -> dict[str, Any]:
        calls["generate"] = calls.get("generate", 0) + 1
        return {"flow_job_id": "flow", "flow_credit_usage": {}}

    def locate(*_a: Any, **_k: Any) -> dict[str, Any]:
        calls["locate"] = True
        return {"state": "RESULT_LOCATED"}

    def download(*_a: Any, **_k: Any) -> dict[str, Any]:
        calls["download"] = True
        p = tmp / "downloaded.mp4"
        p.write_bytes(b"y" * 200_000)
        return {"path": str(p), "sha256": "c" * 64}

    def upload(_root: Path, run_dir: Path, evidence: dict[str, Any], **_kw: Any) -> dict[str, Any]:
        calls["upload"] = True
        return {"state": "DRAFT_SAVED", "title": evidence["draft_title"],
                "verified_draft": {"title": evidence["draft_title"], "row_text": "草稿"}}

    return {
        "verify_identity": lambda *_a, **_k: {"verified": True},
        "ensure_session": lambda *_a, **_k: ({}, "ws://test"),
        "browser": lambda *_a, **_k: Browser(),
        "submit": submit,
        "flow_capture": FlowCapture,
        "locate_result": locate,
        "prepare_dir": lambda *_a, **_k: tmp / "downloads",
        "capture": lambda *_a, **_k: Capture(),
        "download_result": download,
        "upload": upload,
    }


def _patch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cont, "load_flow_config", lambda _r: {
        "model": "Omni Flash 1.2", "duration_seconds": 15, "aspect_ratio": "9:16",
        "resolution": "720p", "output_count": 1, "result_locate_timeout_seconds": 10,
    })
    monkeypatch.setattr(cont, "validate_video", lambda _p, _c: {"status": "PASS", "sha256": "c" * 64})


def _mutate(base: dict[str, Any], fn: Callable[[dict[str, Any]], None]) -> dict[str, Any]:
    value = dict(base)
    fn(value)
    return value


def _drop(key: str) -> Callable[[dict[str, Any]], None]:
    def fn(d: dict[str, Any]) -> None:
        d.pop(key, None)
    return fn


def _empty(key: str) -> Callable[[dict[str, Any]], None]:
    def fn(d: dict[str, Any]) -> None:
        d[key] = ""
    return fn


PENDING_CASES = [
    "pending_missing_job_id", "pending_empty_job_id", "pending_missing_run_id",
    "pending_empty_run_id", "pending_missing_frozen_run_id",
    "pending_frozen_mismatch", "pending_missing_sha", "pending_bad_status",
]
EVENT_CASES = [
    "event_missing_job_id", "event_empty_job_id", "event_missing_run_id",
    "event_empty_run_id", "event_missing_sha", "event_empty_sha",
    "event_job_mismatch", "event_run_mismatch", "event_sha_mismatch",
]


@pytest.mark.parametrize("case", PENDING_CASES + EVENT_CASES + ["contradiction"])
def test_guard_identity_fail_closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                    case: str) -> None:
    pending: dict[str, Any] | None = _valid_pending()
    event: dict[str, Any] | None = None
    submitted = False
    if case == "pending_missing_job_id":
        pending = _mutate(pending, _drop("job_id"))
    elif case == "pending_empty_job_id":
        pending = _mutate(pending, _empty("job_id"))
    elif case == "pending_missing_run_id":
        pending = _mutate(pending, _drop("run_id"))
    elif case == "pending_empty_run_id":
        pending = _mutate(pending, _empty("run_id"))
    elif case == "pending_missing_frozen_run_id":
        pending = _mutate(pending, _drop("frozen_run_id"))
    elif case == "pending_frozen_mismatch":
        pending = _mutate(pending, lambda d: d.update(frozen_run_id="mv-other"))
    elif case == "pending_missing_sha":
        pending = _mutate(pending, _drop("flow_prompt_sha256"))
    elif case == "pending_bad_status":
        pending = _mutate(pending, lambda d: d.update(status="COMPLETED"))
    else:
        event = _valid_event()
        if case == "event_missing_job_id":
            event = _mutate(event, _drop("job_id"))
        elif case == "event_empty_job_id":
            event = _mutate(event, _empty("job_id"))
        elif case == "event_missing_run_id":
            event = _mutate(event, _drop("run_id"))
        elif case == "event_empty_run_id":
            event = _mutate(event, _empty("run_id"))
        elif case == "event_missing_sha":
            event = _mutate(event, _drop("flow_prompt_sha256"))
        elif case == "event_empty_sha":
            event = _mutate(event, _empty("flow_prompt_sha256"))
        elif case == "event_job_mismatch":
            event = _mutate(event, lambda d: d.update(job_id="other-job"))
        elif case == "event_run_mismatch":
            event = _mutate(event, lambda d: d.update(run_id="mv-other"))
        elif case == "event_sha_mismatch":
            event = _mutate(event, lambda d: d.update(flow_prompt_sha256="f" * 64))
        elif case == "contradiction":
            event = _mutate(event, lambda d: d.update(flow_prompt_sha256="f" * 64))
        submitted = case != "contradiction"
    _setup(tmp_path, pending=pending, event=event, submitted=submitted)
    _patch(monkeypatch)
    calls: dict[str, Any] = {}

    def new_run(_root: Path, *, deps: dict[str, Any], run_id: str) -> dict[str, Any]:
        # This stub represents an independent new Job. Never execute the real
        # generation pipeline while testing malformed historical evidence.
        calls["new_run"] = run_id
        return {"state": "NEW_JOB_STUB", "job_id": "independent-new-job", "run_id": run_id}

    result = unified.run_unified(
        tmp_path, deps={**_deps(tmp_path, calls), "new_run": new_run}
    )
    assert result["unified_mode"] == "new", case
    assert result["unified_job_id"] == "independent-new-job", case
    assert calls.get("new_run"), case
    quarantined = result["unified_quarantined_jobs"]
    assert [item["job_id"] for item in quarantined] == [JOB], case
    assert calls.get("generate", 0) == 0, case
    assert "upload" not in calls, case

def test_valid_pending_and_event_resume_without_generate(tmp_path: Path,
                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(tmp_path, pending=_valid_pending(), event=_valid_event(),
           submitted=True, final=True)
    _patch(monkeypatch)
    calls: dict[str, Any] = {}
    result = unified.run_unified(tmp_path, deps=_deps(tmp_path, calls))
    assert result["unified_mode"] == "resume"
    assert result["state"] == "DRAFT_SAVED"
    assert calls.get("generate", 0) == 0
    assert calls.get("upload") is True
