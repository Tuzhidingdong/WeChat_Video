"""Third-task-only browser lifecycle restart for the Channels uploader.

This module never touches the daily Edge profile or the Google Flow profile.
It only restarts Edge processes whose command line proves they own the
configured uploader profile directory.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from . import channels_uploader as cu


class UploadBrowserLifecycleError(RuntimeError):
    def __init__(self, state: str, message: str):
        super().__init__(message)
        self.state = state


def _profile_dir(root: Path, override: dict[str, Any] | None) -> Path:
    config, _ = cu._load_config(root)
    if override:
        config = {**config, **override}
    return cu._relative_config_path(root, str(config["edge_profile_dir"])).resolve()


def restart_upload_browser(
    root: Path,
    config: dict[str, Any],
    override: dict[str, Any] | None,
    *,
    timeout_seconds: float = 30,
) -> dict[str, Any]:
    """Close only the uploader-profile Edge, then relaunch it with the same profile."""
    profile = _profile_dir(root, override)
    pids_before = cu._profile_processes(profile)
    if not pids_before:
        return {
            "profile": str(profile), "closed_pids": [], "new_pid": None,
            "reused_existing": False, "note": "no uploader-profile process to close",
        }

    psutil = cu._load_psutil()
    for pid in pids_before:
        try:
            process = psutil.Process(pid)
            command = cu._process_cmdline(process)
        except Exception as exc:  # noqa: BLE001 - fail closed on uncertain ownership
            raise UploadBrowserLifecycleError(
                "BLOCKED_BROWSER_PROFILE", f"cannot verify process {pid}: {exc}"
            ) from exc
        if not cu._uses_profile(command, profile):
            raise UploadBrowserLifecycleError(
                "BLOCKED_BROWSER_PROFILE",
                f"refusing to close pid {pid}: profile ownership not proven",
            )
    for pid in pids_before:
        try:
            psutil.Process(pid).terminate()
        except psutil.NoSuchProcess:
            pass
        except Exception as exc:  # noqa: BLE001
            raise UploadBrowserLifecycleError(
                "BLOCKED_BROWSER_PROFILE", f"cannot terminate uploader pid {pid}: {exc}"
            ) from exc

    deadline = time.monotonic() + max(1.0, float(timeout_seconds))
    while time.monotonic() < deadline:
        remaining = [pid for pid in pids_before if psutil.pid_exists(pid)]
        if not remaining:
            break
        time.sleep(0.25)
    remaining = [pid for pid in pids_before if psutil.pid_exists(pid)]
    if remaining:
        raise UploadBrowserLifecycleError(
            "BLOCKED_BROWSER_PROFILE", f"uploader profile processes did not exit: {remaining}"
        )

    session, websocket = cu.ensure_edge_session(
        root, open_url=str(config["create_url"]), config_override=override
    )
    return {
        "profile": str(profile),
        "closed_pids": pids_before,
        "new_pid": session["edge_pid"],
        "cdp_port": session["remote_debugging_port"],
        "websocket": websocket,
        "reused_existing": False,
    }
