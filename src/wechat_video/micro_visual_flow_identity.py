"""Passive Flow generation-ID capture and event logging.

No extra Generate request is made: this module only observes responses the
browser already receives during the single real submission, and reads the
resulting page DOM. It never records cookies, authorization headers, form
values or any credential material.
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

from . import channels_uploader as cu
from .micro_visual_plan import prompt_sha256

EVENT_NAME = "flow_generation_event.json"
UUID_RE = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I
)
GENERATION_ID_KEYS = (
    "generationId", "generation_id", "videoGenerationId", "video_generation_id",
)
MEDIA_ID_KEYS = ("mediaId", "media_id")
GENERATION_ID_ATTRIBUTES = (
    "data-generation-id", "generation-id", "data-generationid", "data-video-generation-id",
)


class FlowGenerationCapture:
    """Capture one generation identity for one Micro Visual job."""

    def __init__(
        self,
        page: Any,
        run_dir: Path,
        config: dict[str, Any],
        prompt: str,
        *,
        job_id: str | None = None,
        run_id: str | None = None,
        deps: dict[str, Any] | None = None,
    ) -> None:
        self.page = page
        self.run_dir = Path(run_dir)
        self.config = config
        self.prompt = prompt
        self.deps = dict(deps or {})
        self.generation_responses: list[str] = []
        self.media_responses: list[str] = []
        self.listener_installed = False
        self.errors: list[str] = []
        self.data: dict[str, Any] = {
            "job_id": str(job_id or self.run_dir.name),
            "run_id": str(run_id or "") or None,
            "flow_generation_id": None,
            "flow_media_id": None,
            "flow_project_id": self._project_id(),
            "flow_submission_timestamp": None,
            "flow_model": config.get("model"),
            "flow_duration": config.get("duration_seconds"),
            "flow_aspect_ratio": config.get("aspect_ratio"),
            "flow_resolution": config.get("resolution"),
            "flow_generation_count": config.get("output_count"),
            "flow_prompt_sha256": prompt_sha256(prompt),
            "flow_generation_status": "SUBMITTED",
            "flow_platform_error": None,
            "flow_result_state": "NOT_LOCATED",
            "flow_download_state": "NOT_ATTEMPTED",
            "flow_failure_stage": None,
            "workflow_error": None,
            "flow_refund_status": None,
            "generation_id_capture_status": "unavailable",
            "generation_id_capture_reason": "no generation ID observed yet",
            "generation_id_source": None,
        }

    def _project_id(self) -> str | None:
        match = UUID_RE.search(str(getattr(self.page, "url", "") or ""))
        return match.group(0) if match else None

    def install(self) -> None:
        """Register a passive response listener before the single submission."""
        try:
            self.page.on("response", self._on_response)
            self.listener_installed = True
        except Exception as exc:  # noqa: BLE001 - fake/limited page objects
            self.errors.append(f"listener_install: {type(exc).__name__}")

    def _on_response(self, response: Any) -> None:
        url = str(getattr(response, "url", "") or "")
        if "batchexecute" not in url:
            return
        try:
            text = str(response.text() or "")
        except Exception:
            return
        for key in GENERATION_ID_KEYS:
            for match in re.finditer(r'"' + re.escape(key) + r'"\s*:\s*"([^"]+)"', text):
                value = match.group(1)
                if UUID_RE.fullmatch(value) and value != self.data.get("flow_project_id"):
                    self.generation_responses.append(value)
        for key in MEDIA_ID_KEYS:
            for match in re.finditer(r'"' + re.escape(key) + r'"\s*:\s*"([^"]+)"', text):
                value = match.group(1)
                if UUID_RE.fullmatch(value) and value != self.data.get("flow_project_id"):
                    self.media_responses.append(value)

    def _dom_ids(self) -> tuple[list[str], list[str]]:
        """Only explicit generation-id attributes qualify as a generation ID."""
        generation: list[str] = []
        media: list[str] = []
        try:
            tiles = self.page.locator("flow-grid-tile-container")
            for index in range(min(int(tiles.count()), 16)):
                tile = tiles.nth(index)
                for name in GENERATION_ID_ATTRIBUTES:
                    value = tile.get_attribute(name)
                    if value:
                        generation.extend(
                            item.group(0) for item in UUID_RE.finditer(str(value))
                        )
                for name in ("data-media-id", "media-id"):
                    value = tile.get_attribute(name)
                    if value:
                        media.extend(item.group(0) for item in UUID_RE.finditer(str(value)))
        except Exception as exc:  # noqa: BLE001
            self.errors.append(f"dom_tiles: {type(exc).__name__}")
        return generation, media

    def capture(
        self,
        status: str,
        *,
        submitted_at: str | None = None,
        error: str | None = None,
        refund_status: str | None = None,
    ) -> dict[str, Any]:
        """Resolve and persist the identity immediately after submission."""
        try:
            dom_generation, dom_media = self._dom_ids()
        except Exception as exc:  # noqa: BLE001
            self.errors.append(f"capture: {type(exc).__name__}")
            dom_generation, dom_media = [], []
        project_id = self.data.get("flow_project_id")

        def distinct(values: list[str]) -> list[str]:
            out: list[str] = []
            for value in values:
                if value and value != project_id and value not in out:
                    out.append(value)
            return out

        generation_ids = distinct(dom_generation + self.generation_responses)
        media_ids = distinct(dom_media + self.media_responses)
        generation_id = generation_ids[0] if len(generation_ids) == 1 else None
        media_id = media_ids[0] if media_ids else None
        if len(generation_ids) > 1:
            capture_status = "unavailable"
            reason = "multiple explicit generation IDs observed; refusing to guess"
        elif generation_id:
            capture_status = "captured"
            reason = "explicit generation-id field observed in batchexecute response or page DOM"
        elif self.errors:
            capture_status = "capture_failed"
            reason = "; ".join(self.errors[-3:])
        else:
            capture_status = "unavailable"
            reason = (
                "no explicit generation-id field observed"
                + ("; only media-id observed, not promoted" if media_id else "")
            )
        self.data.update({
            "flow_generation_id": generation_id,
            "flow_media_id": media_id,
            "flow_submission_timestamp": submitted_at or datetime.now().isoformat(timespec="seconds"),
            "flow_generation_status": status,
            "flow_platform_error": error,
            "flow_refund_status": refund_status,
            "generation_id_capture_status": capture_status,
            "generation_id_capture_reason": reason,
            "generation_id_source": (
                "explicit_generation_id_field" if generation_id else None
            ),
        })
        self._write()
        return dict(self.data)

    def finalize(
        self,
        status: str,
        *,
        error: str | None = None,
        refund_status: str | None = None,
        result_state: str | None = None,
        download_state: str | None = None,
        failure_stage: str | None = None,
    ) -> dict[str, Any]:
        """Persist the outcome without labelling download errors as platform errors."""
        self.data["flow_generation_status"] = status
        if result_state is not None:
            self.data["flow_result_state"] = str(result_state)
        if download_state is not None:
            self.data["flow_download_state"] = str(download_state)
        if failure_stage is not None:
            self.data["flow_failure_stage"] = str(failure_stage)
        if error is not None:
            if failure_stage == "FLOW_PLATFORM":
                self.data["flow_platform_error"] = str(error)[:1200]
            else:
                self.data["workflow_error"] = str(error)[:1200]
        if refund_status is not None:
            self.data["flow_refund_status"] = refund_status
        self._write()
        return dict(self.data)

    def _write(self) -> None:
        self.run_dir.mkdir(parents=True, exist_ok=True)
        cu._write_json_atomic(self.run_dir / EVENT_NAME, self.data)
