"""Close only browser instances that THIS job started, never the user's Edge.

Ownership is decided by a before/after session-file identity change (PID +
session_started_at). A reused browser keeps the same identity and is left alone.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

CLEANUP_LOG = "runtime/micro_visual_browser_cleanup.jsonl"


def read_session_identity(path: Path) -> dict[str, Any]:
    if not path or not Path(path).is_file():
        return {}
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {
        "pid": data.get("edge_pid") or data.get("pid"),
        "started_at": data.get("session_started_at"),
        "creation_time": data.get("process_creation_time"),
        "profile": str(data.get("user_data_dir") or ""),
        "port": data.get("remote_debugging_port"),
        "executable": str(data.get("edge_executable") or ""),
    }


def _same_identity(before: dict[str, Any], after: dict[str, Any]) -> bool:
    return bool(before) and bool(after) and (
        before.get("pid") == after.get("pid")
        and before.get("started_at") == after.get("started_at")
    )


def _process_matches(identity: dict[str, Any], probe: Callable[[int], dict[str, Any]]) -> tuple[bool, str]:
    pid = identity.get("pid")
    if not pid:
        return False, "no_pid"
    info = probe(int(pid))
    if not info.get("exists"):
        return False, "process_not_running"
    profile = str(identity.get("profile") or "")
    command_line = str(info.get("command_line") or "")
    executable = str(identity.get("executable") or "")
    observed_executable = str(info.get("executable") or "")
    if executable and observed_executable and Path(executable).name.lower() != Path(observed_executable).name.lower():
        return False, "executable_mismatch"
    if profile and profile not in command_line:
        return False, "profile_mismatch"
    port = identity.get("port")
    if port and f"--remote-debugging-port={port}" not in command_line:
        return False, "port_mismatch"
    creation = identity.get("creation_time")
    if creation and info.get("create_time"):
        try:
            if abs(float(info["create_time"]) - float(creation)) > 2.0:
                return False, "creation_time_mismatch"
        except (TypeError, ValueError):
            return False, "creation_time_unreadable"
    return True, "owned_by_this_job"


def _default_probe(pid: int) -> dict[str, Any]:
    try:
        import psutil
        process = psutil.Process(pid)
        with process.oneshot():
            return {
                "exists": True,
                "command_line": " ".join(process.cmdline() or []),
                "executable": process.exe(),
                "create_time": process.create_time(),
            }
    except Exception:  # noqa: BLE001 - any probe failure means "do not terminate"
        return {"exists": False, "command_line": "", "create_time": None}


def _default_terminator(pid: int, *, graceful_seconds: float = 5.0) -> dict[str, Any]:
    try:
        import psutil
        process = psutil.Process(pid)
        process.terminate()
        try:
            process.wait(timeout=graceful_seconds)
            return {"closed": True, "method": "terminate"}
        except psutil.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)
            return {"closed": True, "method": "kill_after_timeout"}
    except Exception as exc:  # noqa: BLE001
        return {"closed": False, "error": f"{type(exc).__name__}: {exc}"}


class BrowserLifecycle:
    """Track job-owned browser sessions and close only those at the end."""

    def __init__(
        self,
        root: Path,
        session_paths: dict[str, Path],
        *,
        deps: dict[str, Any] | None = None,
    ) -> None:
        self.root = Path(root).resolve()
        self.session_paths = {key: Path(value) for key, value in session_paths.items()}
        self.deps = dict(deps or {})
        self.results: list[dict[str, Any]] = []

    def snapshot(self) -> dict[str, dict[str, Any]]:
        return {
            label: read_session_identity(path)
            for label, path in self.session_paths.items()
        }

    def close_owned(self, before: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
        after = self.snapshot()
        probe = self.deps.get("probe", _default_probe)
        terminator = self.deps.get("terminator", _default_terminator)
        for label, identity in after.items():
            if _same_identity(before.get(label, {}), identity) or not identity:
                self.results.append({
                    "label": label, "pid": identity.get("pid"), "closed": False,
                    "reason": "reused_or_unchanged_session",
                })
                continue
            owned, reason = _process_matches(identity, probe)
            if not owned:
                self.results.append({
                    "label": label, "pid": identity.get("pid"), "closed": False,
                    "reason": reason,
                })
                continue
            outcome = terminator(int(identity["pid"]))
            self.results.append({
                "label": label, "pid": identity.get("pid"),
                "profile": identity.get("profile"),
                "closed": bool(outcome.get("closed")),
                "method": outcome.get("method"),
                "error": outcome.get("error"),
                "reason": "owned_by_this_job",
            })
        self._write_log()
        return self.results

    def _write_log(self) -> None:
        path = self.root / CLEANUP_LOG
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({
                "at": datetime.now().isoformat(timespec="seconds"),
                "results": self.results,
            }, ensure_ascii=False) + "\n")
