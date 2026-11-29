"""Per-job CDP download isolation for Google Flow results.

No global Downloads scanning, no nearest-mtime guessing, no retry.
"""
from __future__ import annotations

import hashlib
import re
import time
from pathlib import Path
from typing import Any, Callable

BLOCKED_FLOW_DOWNLOAD = "BLOCKED_FLOW_DOWNLOAD"
JOB_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,120}$")


class MicroVisualDownloadError(RuntimeError):
    def __init__(self, message: str, state: str = BLOCKED_FLOW_DOWNLOAD):
        super().__init__(message)
        self.state = state


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def prepare_job_download_dir(project_root: Path, config: dict[str, Any], job_id: str) -> Path:
    if not JOB_ID_RE.fullmatch(job_id):
        raise MicroVisualDownloadError(f"invalid job_id {job_id!r}")
    root = Path(config["_download_root"]).resolve()
    project = project_root.resolve()
    if not root.is_relative_to(project):
        raise MicroVisualDownloadError("download root escapes the project")
    job_dir = (root / job_id).resolve()
    if job_dir.parent != root:
        raise MicroVisualDownloadError("download directory escapes the job root")
    job_dir.mkdir(parents=True, exist_ok=True)
    return job_dir


def _set_browser_download_behavior(cdp: Any, path: Path) -> None:
    cdp.send(
        "Browser.setDownloadBehavior",
        {"behavior": "allow", "downloadPath": str(path), "eventsEnabled": True},
    )


def _set_page_download_behavior(cdp: Any, path: Path) -> None:
    cdp.send("Page.setDownloadBehavior", {"behavior": "allow", "downloadPath": str(path)})


def _bind_events(cdp: Any, capture: "DownloadCapture") -> None:
    cdp.on("Browser.downloadWillBegin", capture.on_will_begin)
    cdp.on("Browser.downloadProgress", capture.on_progress)


class DownloadCapture:
    """Records CDP download events belonging to exactly one job."""

    def __init__(
        self,
        page: Any,
        job_dir: Path,
        *,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.page = page
        self.job_dir = job_dir
        self.events: list[dict[str, Any]] = []
        self.installed = False
        self._sleep = sleep
        self._cdp = None
        self._preexisting: set[str] = set()
        self.started_at = time.monotonic()

    def install(self) -> None:
        if self.job_dir.exists():
            self._preexisting = {item.name for item in self.job_dir.iterdir() if item.is_file()}
        self.job_dir.mkdir(parents=True, exist_ok=True)
        # Browser.download* events are only delivered on a browser-level CDP
        # session. Fall back to a page session when no browser handle exists
        # (unit tests) or the browser command is unsupported.
        self._cdp = None
        browser = getattr(getattr(self.page, "context", None), "browser", None)
        if browser is not None:
            try:
                self._cdp = browser.new_browser_cdp_session()
            except Exception:
                self._cdp = None
        if self._cdp is None:
            try:
                self._cdp = self.page.context.new_cdp_session(self.page)
            except Exception as exc:  # noqa: BLE001
                raise MicroVisualDownloadError(f"cannot open CDP session: {exc}") from exc
        try:
            _set_browser_download_behavior(self._cdp, self.job_dir)
        except Exception:
            try:
                _set_page_download_behavior(self._cdp, self.job_dir)
            except Exception as exc:  # noqa: BLE001
                raise MicroVisualDownloadError(
                    f"download behavior was not confirmed by CDP: {exc}"
                ) from exc
        _bind_events(self._cdp, self)
        self.installed = True

    def on_will_begin(self, params: dict[str, Any]) -> None:
        self.events.append({"type": "willBegin", **dict(params or {})})

    def on_progress(self, params: dict[str, Any]) -> None:
        self.events.append({"type": "progress", **dict(params or {})})

    @staticmethod
    def _mp4_ok(path: Path) -> bool:
        try:
            data = path.read_bytes()
            if len(data) < 12 or data[4:8] != b"ftyp":
                return False
            # 'moov' is not always at the very end; scan the whole file.
            return b"moov" in data or b"mdat" in data
        except OSError:
            return False

    def wait_for_completion(
        self,
        *,
        timeout_seconds: float,
        stability_seconds: float = 1.0,
    ) -> dict[str, Any]:
        if not self.installed:
            raise MicroVisualDownloadError("download capture was not installed")
        deadline = time.monotonic() + max(1.0, float(timeout_seconds))
        completed: dict[str, Any] | None = None
        while time.monotonic() < deadline:
            begins = [e for e in self.events if e["type"] == "willBegin"]
            for event in self.events:
                if event["type"] != "progress":
                    continue
                state = str(event.get("state") or "")
                guid = str(event.get("guid") or "")
                if state == "canceled" and any(
                    str(begin.get("guid") or "") == guid for begin in begins
                ):
                    raise MicroVisualDownloadError("download was canceled")
                if state == "completed" and any(
                    str(begin.get("guid") or "") == guid for begin in begins
                ):
                    completed = event
                    break
            if completed is not None:
                break
            self._sleep(0.5)
        if completed is None:
            raise MicroVisualDownloadError("no completed download event for this job")
        filename = str(completed.get("suggestedFilename") or "")
        if not filename or Path(filename).name != filename:
            raise MicroVisualDownloadError("completed event has no safe filename")
        if not filename.lower().endswith(".mp4"):
            raise MicroVisualDownloadError("completed download is not an MP4")
        if filename in self._preexisting:
            raise MicroVisualDownloadError("refusing a file that existed before this job")
        path = (self.job_dir / filename).resolve()
        if path.parent != self.job_dir.resolve():
            raise MicroVisualDownloadError("download escaped the job directory")
        if not path.is_file():
            raise MicroVisualDownloadError("completed download file is missing")
        first = path.stat().st_size
        self._sleep(max(0.0, float(stability_seconds)))
        second = path.stat().st_size
        if first <= 0 or first != second:
            raise MicroVisualDownloadError("downloaded file size is unstable or empty")
        if not self._mp4_ok(path):
            raise MicroVisualDownloadError("downloaded file is not a readable MP4")
        return {
            "path": str(path),
            "filename": filename,
            "guid": str(completed.get("guid") or ""),
            "size": second,
            "sha256": _sha256(path),
        }
