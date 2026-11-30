"""No active collection: reuse the second BAT's local discovery; capture Flow IDs."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from wechat_video import micro_visual_pipeline as pipeline
from wechat_video.micro_visual_browser import load_flow_config
from wechat_video.micro_visual_flow_identity import EVENT_NAME, FlowGenerationCapture

PROJECT_ID = "d8d339ad-f84f-4098-8383-d942e6a15b3c"
GENERATION_ID = "aaaa1111-2222-4333-8444-555555555555"
ROOT = Path(__file__).resolve().parents[1]


def test_config_and_deps_contain_no_active_collection_entry() -> None:
    config = load_flow_config(ROOT)
    forbidden = (
        "upstream_launcher_bat", "upstream_python", "upstream_launcher_command",
        "upstream_control_root", "upstream_account_key", "upstream_max_age_hours",
        "upstream_wait_timeout_seconds", "upstream_lock_wait_seconds",
        "upstream_poll_seconds", "stop_after_article_summary",
    )
    for key in forbidden:
        assert key not in config
    assert config["stop_before_flow_submit"] is False
    deps = pipeline._default_deps()
    assert "acquire_upstream" not in deps
    assert "submit" in deps  # only used when the stop flag is disabled


def test_prepare_only_stops_before_any_browser_or_flow_call(tmp_path: Path) -> None:
    called: list[str] = []

    def sentinel(name: str):
        def inner(*_args: Any, **_kwargs: Any):
            called.append(name)
            raise AssertionError(f"{name} must not be called")
        return inner

    config = {
        "model": "Omni Flash 1.2", "duration_seconds": 15, "aspect_ratio": "9:16",
        "resolution": "720p", "output_count": 1, "stop_before_flow_submit": True,
    }
    selected_article = {
        "article_id": "100000764_0", "title": "本地文章",
        "run_id": "local-run-1", "source_root": str(tmp_path / "local-run-1"),
        "slot1_path": str(tmp_path / "local-run-1" / "slot1.md"),
        "slot1_sha256": "a" * 64,
    }
    evidence = {
        "article_id": "100000764_0", "source_article_sha256": "b" * 64,
        "selected_title": "液滴薄膜铺展",
        "draft_title": "液滴薄膜铺展",
        "draft_title_sha256": "c" * 64, "selected_title_sha256": "d" * 64,
        "title_candidate_id": "T1", "selected_title_source": "title_candidates:T1",
        "claim_ids": ["c1"], "source_excerpt": "原始文本",
        "source_excerpt_references": [{"claim_id": "c1", "source_excerpt": "原始文本"}],
    }
    deps = {
        "load_config": lambda _root: config,
        "prepare_article_source": lambda *_a, **_k: {
            "state": "ARTICLE_SOURCE_READY", "job_id": "prepare-only",
            "selected_article": selected_article,
            "summary_run_dir": str(tmp_path / "summary"),
            "planner_summary_path": str(tmp_path / "summary" / "summary.json"),
            "discovery": {},
        },
        "find_candidate_summaries": lambda *_a, **_k: [{
            "summary": {
                "title_candidates": [
                    {"title_id": "T1", "title": "液滴薄膜铺展", "claim_ids": ["c1"]},
                ],
            },
            "claim_index": {
                "c1": {"statement": "液滴薄膜铺展", "source_excerpt": "原始文本"},
            },
        }],
        "select_title": lambda *_a, **_k: evidence,
        "extract_visual_theme": lambda *_a, **_k: {
            "candidates": [],
            "selected": {"subject": "suspended droplets", "action": "drift and gather",
                         "environment": "a clear liquid environment"},
        },
        "compile_visual_prompt": lambda *_a, **_k: (
            "Create one 15 second 9:16 video with Omni Flash 1.2. "
            "One continuous microscopic shot: suspended droplets drift and gather "
            "in a clear liquid environment. No visible text. "
            "Resolution: 720p. Output count: 1. "
            "Generate the video once in a single pass. Do not extend. "
            "Instrumental music only. No human voice."
        ),
        "dedup_used_keys": lambda _root: {"title": set(), "visual_prompt": set(), "scene_recipe": set()},
        "record_dedup": lambda *_a, **_k: None,
        "ensure_session": sentinel("flow_session"),
        "browser": sentinel("flow_browser"),
        "submit": sentinel("flow_generate"),
        "verify_identity": sentinel("channels_identity"),
        "flow_capture": sentinel("flow_capture"),
    }
    result = pipeline.run_literature_micro_visual(tmp_path, deps=deps)
    assert result["state"] == "STOPPED_BEFORE_FLOW_SUBMIT"
    assert result["upstream_run_id"] == "local-run-1"
    prompt_path = Path(result["flow_prompt_path"])
    assert prompt_path.is_file()
    assert prompt_path.read_text(encoding="utf-8").strip() == result["flow_prompt"]
    assert called == []


class _Response:
    def __init__(self, text: str):
        self.url = "https://flow.google.com/_/AiSandboxAngularFrontend/data/batchexecute?rpcids=x"
        self._text = text

    def text(self) -> str:
        return self._text


class _Tile:
    def __init__(self, value: str | None, media_id: str | None = None):
        self.value = value
        self.media_id = media_id

    def get_attribute(self, name: str) -> str | None:
        if name == "data-generation-id":
            return self.value
        if name == "data-media-id":
            return self.media_id
        return None


class _Tiles:
    def __init__(self, values: list[_Tile]):
        self.values = values

    def count(self) -> int:
        return len(self.values)

    def nth(self, index: int) -> _Tile:
        return self.values[index]


class _FlowPage:
    def __init__(self, *, generation_id: str | None = GENERATION_ID, listener_error: bool = False,
                 media_id: str | None = None):
        self.url = f"https://flow.google.com/project/{PROJECT_ID}"
        self.listener = None
        self.listener_error = listener_error
        self.tiles = _Tiles([_Tile(generation_id, media_id)])

    def on(self, event: str, handler: Any) -> None:
        if self.listener_error:
            raise RuntimeError("no listener support")
        if event == "response":
            self.listener = handler

    def locator(self, _selector: str) -> _Tiles:
        return self.tiles


def _capture(page: _FlowPage, tmp_path: Path) -> FlowGenerationCapture:
    config = {
        "model": "Omni Flash 1.2", "duration_seconds": 15, "aspect_ratio": "9:16",
        "resolution": "720p", "output_count": 1,
    }
    return FlowGenerationCapture(page, tmp_path / "job", config, "Create one 15 second video.")


def test_generation_id_captured_from_response_and_saved(tmp_path: Path) -> None:
    page = _FlowPage()
    capture = _capture(page, tmp_path)
    capture.install()
    page.listener(_Response(
        '{"generationId":"' + GENERATION_ID + '","cookie":"SECRET_COOKIE_VALUE",'
        '"authorization":"Bearer SECRET_TOKEN"}'
    ))
    data = capture.capture("SUBMITTED")
    event = json.loads((tmp_path / "job" / EVENT_NAME).read_text(encoding="utf-8"))
    assert data["flow_generation_id"] == GENERATION_ID
    assert data["flow_project_id"] == PROJECT_ID
    assert data["generation_id_capture_status"] == "captured"
    assert event == data
    assert "SECRET" not in json.dumps(event)


def test_failed_generation_event_keeps_generation_id(tmp_path: Path) -> None:
    page = _FlowPage()
    capture = _capture(page, tmp_path)
    capture.install()
    capture.capture("SUBMITTED")
    final = capture.finalize(
        "BLOCKED_FLOW_DOWNLOAD",
        error="Audio generation failed",
        failure_stage="FLOW_PLATFORM",
    )
    event = json.loads((tmp_path / "job" / EVENT_NAME).read_text(encoding="utf-8"))
    assert event["flow_generation_id"] == GENERATION_ID
    assert event["flow_generation_status"] == "BLOCKED_FLOW_DOWNLOAD"
    assert event["flow_platform_error"] == "Audio generation failed"
    assert event["workflow_error"] is None
    assert final["generation_id_capture_status"] == "captured"


def test_project_id_is_never_used_as_generation_id(tmp_path: Path) -> None:
    page = _FlowPage(generation_id=None)
    capture = _capture(page, tmp_path)
    capture.install()
    data = capture.capture("SUBMITTED")
    assert data["flow_generation_id"] is None
    assert data["flow_project_id"] == PROJECT_ID
    assert data["generation_id_capture_status"] == "unavailable"


def test_listener_failure_marks_capture_failed(tmp_path: Path) -> None:
    page = _FlowPage(generation_id=None, listener_error=True)
    capture = _capture(page, tmp_path)
    capture.install()
    data = capture.capture("SUBMITTED")
    assert data["generation_id_capture_status"] == "capture_failed"
    assert data["flow_generation_id"] is None


def test_media_id_is_never_promoted_to_generation_id(tmp_path: Path) -> None:
    media_id = "99999999-8888-4777-8666-555555555555"
    page = _FlowPage(generation_id=None, media_id=media_id)
    capture = _capture(page, tmp_path)
    capture.install()
    page.listener(_Response('{"mediaId":"' + media_id + '"}'))
    data = capture.capture("SUBMITTED")
    assert data["flow_generation_id"] is None
    assert data["flow_media_id"] == media_id
    assert data["generation_id_capture_status"] == "unavailable"
    assert "not promoted" in data["generation_id_capture_reason"]


def test_historical_tile_ids_do_not_contaminate_current_job(tmp_path: Path) -> None:
    historical = "77777777-6666-4555-8444-333333333333"
    page = _FlowPage(generation_id=GENERATION_ID)
    page.tiles = _Tiles([_Tile(historical), _Tile(GENERATION_ID)])
    capture = _capture(page, tmp_path)
    capture.install()
    data = capture.capture("SUBMITTED")
    assert data["flow_generation_id"] is None
    assert data["generation_id_capture_status"] == "unavailable"


def test_event_contains_full_association_metadata(tmp_path: Path) -> None:
    page = _FlowPage()
    capture = _capture(page, tmp_path)
    capture.install()
    data = capture.capture("SUBMITTED")
    for key in (
        "flow_project_id", "flow_submission_timestamp", "flow_model", "flow_duration",
        "flow_aspect_ratio", "flow_resolution", "flow_generation_count",
        "flow_prompt_sha256", "flow_generation_status", "generation_id_capture_status",
    ):
        assert key in data and data[key] is not None
