"""Tests for business-status text and job-owned browser cleanup."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from wechat_video import channels_uploader as cu
from wechat_video.micro_visual_browser_lifecycle import BrowserLifecycle
from wechat_video.micro_visual_status import (
    INVALID_STATE_MESSAGE, classify_micro_visual_result, read_state_message,
)

ROOT = Path(__file__).resolve().parents[1]
BAT = ROOT / "Run_Literature_Micro_Visual.bat"

VALID_DRAFT = {"title": "引导均匀致密沉积", "row_text": "引导均匀致密沉积 2026-11-27 21:40"}


class _NullContext:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _result(state: str, **extra: Any) -> dict[str, Any]:
    value: dict[str, Any] = {"state": state, "automatic_publication": False}
    value.update(extra)
    return value


def test_stop_before_flow_with_zero_exit_is_not_success() -> None:
    status = classify_micro_visual_result(_result("STOPPED_BEFORE_FLOW_SUBMIT"))
    assert status["exit_code"] == 0
    assert status["success"] is False
    assert "尚未生成视频" in status["message"]


def test_flow_failure_is_not_success() -> None:
    for state in ("BLOCKED_FLOW_DOWNLOAD", "BLOCKED_FLOW_QUOTA", "FAILED"):
        status = classify_micro_visual_result(_result(state))
        assert status["success"] is False
        assert status["exit_code"] != 0


def test_downloaded_but_not_uploaded_is_not_success() -> None:
    status = classify_micro_visual_result(_result("BLOCKED_DRAFT_UPLOAD_ADAPTER"))
    assert status["success"] is False
    assert "上传未完成" in status["message"]


def test_uploaded_but_not_saved_is_not_success() -> None:
    status = classify_micro_visual_result(_result("FAILED_DRAFT_SAVE"))
    assert status["success"] is False
    assert "待确认或未完成" in status["message"]


def test_upload_unknown_is_not_success() -> None:
    status = classify_micro_visual_result(_result("UPLOAD_UNKNOWN"))
    assert status["success"] is False
    assert status["exit_code"] != 0


def test_draft_saved_without_verified_draft_is_not_success() -> None:
    status = classify_micro_visual_result(_result("DRAFT_SAVED", verified_draft=None))
    assert status["success"] is False
    assert "缺少有效" in status["message"]


def test_draft_saved_with_verified_draft_is_success() -> None:
    status = classify_micro_visual_result(_result(
        "DRAFT_SAVED", verified_draft=VALID_DRAFT, draft_title=VALID_DRAFT["title"]
    ))
    assert status["success"] is True
    assert status["exit_code"] == 0
    assert "草稿箱验证已通过" in status["message"]


def test_cli_writes_business_state_file_for_bat(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from wechat_video import cli

    monkeypatch.setattr(
        cli, "run_literature_micro_visual",
        lambda *_a, **_k: _result("STOPPED_BEFORE_FLOW_SUBMIT"),
    )
    state_path = tmp_path / "state.json"
    exit_code = cli.main([
        "run-literature-micro-visual", "--project-root", str(tmp_path),
        "--state-file", str(state_path),
    ])
    data = json.loads(state_path.read_text(encoding="utf-8"))
    assert exit_code == 0
    assert data["state"] == "STOPPED_BEFORE_FLOW_SUBMIT"
    assert data["success"] is False
    assert "尚未生成视频" in data["message"]


def test_stale_success_state_is_replaced_before_early_exception(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from wechat_video import cli

    state_path = tmp_path / "state.json"
    state_path.write_text(json.dumps({
        "run_id": "old-run", "state": "DRAFT_SAVED", "success": True,
        "message": "视频号草稿保存成功，草稿箱验证已通过。",
    }), encoding="utf-8")

    def boom(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("early business failure")

    monkeypatch.setattr(cli, "run_literature_micro_visual", boom)
    exit_code = cli.main([
        "run-literature-micro-visual", "--project-root", str(tmp_path),
        "--state-file", str(state_path),
    ])
    assert exit_code != 0
    data = json.loads(state_path.read_text(encoding="utf-8"))
    assert data["state"] == "RUNNING"
    assert data["run_id"] != "old-run"
    assert "尚未确定" in read_state_message(state_path)
    assert "成功" not in read_state_message(state_path)


def test_running_state_alone_is_never_success(tmp_path: Path) -> None:
    path = tmp_path / "s.json"
    path.write_text(json.dumps({
        "run_id": "r1", "state": "RUNNING", "success": False,
        "message": "本次运行已启动，业务结果尚未确定。",
    }), encoding="utf-8")
    message = read_state_message(path)
    assert "尚未确定" in message
    assert "成功" not in message


def test_missing_or_corrupt_state_is_rejected(tmp_path: Path) -> None:
    assert read_state_message(tmp_path / "missing.json") == INVALID_STATE_MESSAGE
    corrupt = tmp_path / "corrupt.json"
    corrupt.write_text("{broken", encoding="utf-8")
    assert read_state_message(corrupt) == INVALID_STATE_MESSAGE


def test_state_without_run_id_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "s.json"
    path.write_text(json.dumps({
        "state": "DRAFT_SAVED", "success": True, "message": "成功",
    }), encoding="utf-8")
    assert read_state_message(path) == INVALID_STATE_MESSAGE


def test_valid_draft_saved_state_message(tmp_path: Path) -> None:
    path = tmp_path / "s.json"
    path.write_text(json.dumps({
        "run_id": "r2", "state": "DRAFT_SAVED", "success": True,
        "message": "视频号草稿保存成功，草稿箱验证已通过。",
    }), encoding="utf-8")
    assert "草稿保存成功" in read_state_message(path)


class _WaitPage:
    def wait_for_timeout(self, _ms: int) -> None:
        return None


def test_same_title_old_draft_cannot_be_verified_as_new(monkeypatch: pytest.MonkeyPatch) -> None:
    old = "复合胶束在乳液界面横向铺展 2026年11月27日 10:11"
    before = {"entries": [old], "draft_count": 1, "view_type": "draft_list", "view_verified": True}
    after = {"entries": [old], "draft_count": 1, "view_type": "draft_list", "view_verified": True, "url": "x"}
    monkeypatch.setattr(cu, "_open_draft_list_view", lambda *_a, **_k: None)
    monkeypatch.setattr(cu, "_draft_snapshot", lambda *_a, **_k: after)
    _, verified, history, _ = cu._verify_new_draft_after_save(
        _WaitPage(), {"draft_verify_initial_settle_seconds": 0, "draft_verify_timeout_seconds": 0.2,
                   "draft_verify_poll_interval_seconds": 0.1, "draft_list_url": "x"},
        {"draft_save_button_text": ["保存草稿"]},
        title="复合胶束在乳液界面横向铺展", before_snapshot=before,
    )
    assert verified == []
    assert history[-1]["preexisting_title_match_count"] == 1


def test_new_draft_row_is_verified_after_save(monkeypatch: pytest.MonkeyPatch) -> None:
    old = "复合胶束在乳液界面横向铺展 2026年11月27日 10:11"
    new = "引导均匀致密沉积 2026年11月27日 21:40"
    before = {"entries": [old], "draft_count": 1, "view_type": "draft_list", "view_verified": True}
    after = {"entries": [new, old], "draft_count": 2, "view_type": "draft_list", "view_verified": True, "url": "x"}
    monkeypatch.setattr(cu, "_open_draft_list_view", lambda *_a, **_k: None)
    monkeypatch.setattr(cu, "_draft_snapshot", lambda *_a, **_k: after)
    _, verified, _, _ = cu._verify_new_draft_after_save(
        _WaitPage(), {"draft_verify_initial_settle_seconds": 0, "draft_verify_timeout_seconds": 0.2,
                   "draft_verify_poll_interval_seconds": 0.1, "draft_list_url": "x"},
        {"draft_save_button_text": ["保存草稿"]},
        title="引导均匀致密沉积", before_snapshot=before,
    )
    assert verified == [new]


def test_finalize_without_verified_row_raises_unknown(tmp_path: Path) -> None:
    job = {"state": "SAVE_REQUESTED", "save_click_count": 1}
    with pytest.raises(cu.UploadUnknownError):
        cu._finalize_draft_verification(
            job, tmp_path / "job.json", after=None, verified=[],
            verification_history=[], title="引导均匀致密沉积",
        )
    assert job["state"] == "UPLOAD_UNKNOWN"
    assert job.get("verified_draft") is None


def test_bat_uses_business_state_not_exit_code() -> None:
    text = BAT.read_text(encoding="utf-8")
    assert "--state-file" in text
    assert "-m wechat_video.micro_visual_status_readback" in text
    assert "不要将 exit code 视为草稿保存成功" in text
    assert "draft saved and read back" not in text
    stop = classify_micro_visual_result(_result("STOPPED_BEFORE_FLOW_SUBMIT"))
    success = classify_micro_visual_result(_result(
        "DRAFT_SAVED", verified_draft=VALID_DRAFT, draft_title=VALID_DRAFT["title"]
    ))
    assert stop["message"] == "内容准备完成，已按配置停止在 Flow 提交前；尚未生成视频、上传视频或保存草稿。"
    assert success["message"] == "视频号草稿保存成功，草稿箱验证已通过。"


ID = {
    "edge_pid": 4242,
    "edge_executable": "msedge.exe",
    "session_started_at": "2026-11-27T20:00:00+00:00",
    "process_creation_time": 1000.0,
    "user_data_dir": r"E:\tmp\profile",
    "remote_debugging_port": 9222,
}


def _write(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def _lifecycle(tmp_path: Path, calls: list[str]):
    flow = tmp_path / "flow_session.json"
    uploader = tmp_path / "uploader_session.json"
    _write(flow, ID)
    _write(uploader, ID)
    probe = lambda pid: {
        "exists": True,
        "command_line": f"msedge.exe --user-data-dir={ID['user_data_dir']} --remote-debugging-port={ID['remote_debugging_port']}",
        "create_time": ID["process_creation_time"],
    }
    terminator = lambda pid: (calls.append(f"terminate:{pid}"), {"closed": True, "method": "terminate"})[1]
    return BrowserLifecycle(tmp_path, {"flow": flow, "uploader": uploader},
                            deps={"probe": probe, "terminator": terminator}), flow, uploader


def test_created_flow_browser_is_closed(tmp_path: Path) -> None:
    calls: list[str] = []
    life, flow, _ = _lifecycle(tmp_path, calls)
    before = life.snapshot()
    new = dict(ID, edge_pid=5555, session_started_at="2026-11-27T21:00:00+00:00")
    _write(flow, new)
    results = life.close_owned(before)
    assert calls == ["terminate:5555"]
    assert results[0]["closed"] is True


def test_created_uploader_browser_is_closed(tmp_path: Path) -> None:
    calls: list[str] = []
    life, _, uploader = _lifecycle(tmp_path, calls)
    before = life.snapshot()
    new = dict(ID, edge_pid=6666, session_started_at="2026-11-27T21:01:00+00:00")
    _write(uploader, new)
    life.close_owned(before)
    assert calls == ["terminate:6666"]


@pytest.mark.parametrize("scenario", ["flow_fail", "upload_fail", "python_exception", "user_cancel"])
def test_cleanup_runs_for_all_exit_paths(tmp_path: Path, scenario: str) -> None:
    calls: list[str] = []
    life, flow, uploader = _lifecycle(tmp_path, calls)
    before = life.snapshot()
    with pytest.raises(RuntimeError, match="original failure") if scenario == "python_exception" else _NullContext():
        try:
            if scenario == "python_exception":
                _write(flow, dict(ID, edge_pid=7777, session_started_at="2026-11-27T22:00:00+00:00"))
                raise RuntimeError("original failure")
            if scenario == "user_cancel":
                pass
            else:
                target = flow if scenario == "flow_fail" else uploader
                _write(target, dict(ID, edge_pid=7777, session_started_at="2026-11-27T22:00:00+00:00"))
        finally:
            results = life.close_owned(before)
    if scenario == "user_cancel":
        assert calls == []
        assert all(r["reason"] == "reused_or_unchanged_session" for r in results)
    else:
        assert calls == ["terminate:7777"]
    assert (tmp_path / "runtime/micro_visual_browser_cleanup.jsonl").is_file()


def test_reused_user_browser_is_never_closed(tmp_path: Path) -> None:
    calls: list[str] = []
    life, _, _ = _lifecycle(tmp_path, calls)
    before = life.snapshot()
    results = life.close_owned(before)
    assert calls == []
    assert all(r["reason"] == "reused_or_unchanged_session" for r in results)


@pytest.mark.parametrize(
    "probe_change,expected_reason",
    [
        ({"create_time": 9999.0}, "creation_time_mismatch"),
        ({"command_line": "msedge.exe --user-data-dir=other --remote-debugging-port=9222"}, "profile_mismatch"),
        ({"executable": "other-browser.exe"}, "executable_mismatch"),
    ],
)
def test_ownership_mismatch_refuses_to_close(
    tmp_path: Path, probe_change: dict[str, Any], expected_reason: str
) -> None:
    flow = tmp_path / "flow.json"
    _write(flow, ID)
    calls: list[str] = []
    base = {
        "exists": True,
        "command_line": "msedge.exe --user-data-dir=" + ID["user_data_dir"] + " --remote-debugging-port=9222",
        "executable": "msedge.exe",
        "create_time": ID["process_creation_time"],
    }
    base.update(probe_change)
    life = BrowserLifecycle(tmp_path, {"flow": flow}, deps={
        "probe": lambda pid: base,
        "terminator": lambda pid: (calls.append(str(pid)), {"closed": True})[1],
    })
    before = life.snapshot()
    _write(flow, dict(ID, edge_pid=7777, session_started_at="new"))
    results = life.close_owned(before)
    assert calls == []
    assert results[0]["reason"] == expected_reason


def test_profile_data_is_not_deleted(tmp_path: Path) -> None:
    calls: list[str] = []
    life, flow, _ = _lifecycle(tmp_path, calls)
    before = life.snapshot()
    _write(flow, dict(ID, edge_pid=8888, session_started_at="2026-11-27T23:00:00+00:00"))
    life.close_owned(before)
    assert flow.is_file()
    assert json.loads(flow.read_text(encoding="utf-8"))["user_data_dir"] == ID["user_data_dir"]


def test_cleanup_error_is_diagnosed_without_masking_state(tmp_path: Path) -> None:
    flow = tmp_path / "flow.json"
    _write(flow, ID)
    life = BrowserLifecycle(tmp_path, {"flow": flow}, deps={
        "probe": lambda pid: {"exists": True, "command_line": f"--user-data-dir={ID['user_data_dir']} --remote-debugging-port=9222", "create_time": 1000.0},
        "terminator": lambda pid: {"closed": False, "error": "AccessDenied"},
    })
    before = life.snapshot()
    _write(flow, dict(ID, edge_pid=9999, session_started_at="2026-11-28T00:00:00+00:00"))
    results = life.close_owned(before)
    assert results[0]["closed"] is False
    assert results[0]["error"] == "AccessDenied"
    original = classify_micro_visual_result(_result("DRAFT_SAVED", verified_draft=VALID_DRAFT, draft_title=VALID_DRAFT["title"]))
    assert original["success"] is True
