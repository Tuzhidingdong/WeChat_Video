"""Environment-isolation readiness tests (read-only inputs, isolated profiles)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from wechat_video import channels_uploader as cu
from wechat_video.micro_visual_browser import load_flow_config
from wechat_video.micro_visual_summary_source import find_candidate_summaries


def _write_configs(tmp_path: Path, extra: dict[str, Any] | None = None) -> None:
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config/selectors.yaml").write_text("title_input: '#title'\n", encoding="utf-8")
    (tmp_path / "config/channels_upload.json").write_text(json.dumps({
        "schema_version": 1,
        "edge_profile_dir": "runtime/edge-profile",
        "session_file": "runtime/edge_session.json",
        "create_url": "https://channels.weixin.qq.com/platform/post/create",
        "account_name": "成核生长",
        "safety": {
            "allow_publish": False, "allow_schedule": False, "allow_delete": False,
            "allow_overwrite": False, "cdp_host": "127.0.0.1",
        },
    }), encoding="utf-8")
    cfg = {
        "schema_version": 1,
        "flow_url": "https://labs.google/flow",
        "edge_profile_dir": "runtime/browser/Edge_Flow_Profile",
        "session_file": "runtime/browser/Edge_Flow_Session.json",
        "download_root": "runtime/downloads/micro_visual",
        "model": "Omni Flash 1.2",
        "duration_seconds": 15,
        "aspect_ratio": "9:16",
    }
    if extra:
        cfg.update(extra)
    (tmp_path / "config/micro_visual.json").write_text(json.dumps(cfg), encoding="utf-8")


def test_load_flow_config_resolves_readonly_input_and_uploader_override(tmp_path: Path) -> None:
    external_outputs = tmp_path.parent / "external_outputs"
    external_outputs.mkdir(exist_ok=True)
    _write_configs(tmp_path, {
        "article_summary_input_root": str(external_outputs),
        "uploader_edge_profile_dir": str(tmp_path.parent / "uploader_profile"),
        "uploader_session_file": str(tmp_path.parent / "uploader_session.json"),
    })
    cfg = load_flow_config(tmp_path)
    assert cfg["_article_summary_input_root"] == external_outputs.resolve()
    assert cfg["_uploader_config_override"] == {
        "edge_profile_dir": str(tmp_path.parent / "uploader_profile"),
        "session_file": str(tmp_path.parent / "uploader_session.json"),
    }
    assert cfg["_flow_profile"] != cfg["_upload_config"]["edge_profile_dir"]


def test_load_flow_config_rejects_missing_input_root(tmp_path: Path) -> None:
    _write_configs(tmp_path, {"article_summary_input_root": str(tmp_path / "missing")})
    with pytest.raises(Exception):
        load_flow_config(tmp_path)


def test_find_candidate_summaries_reads_external_root(tmp_path: Path) -> None:
    external = tmp_path.parent / "external_outputs"
    run = external / "20261125_200949_100000884_0_article_summary"
    run.mkdir(parents=True, exist_ok=True)
    (run / "article_summary_manifest.json").write_text(json.dumps({
        "content_type": "article_summary", "article_id": "100000884_0",
        "source_article_sha256": "abc123",
    }), encoding="utf-8")
    (run / "summary.json").write_text(json.dumps({
        "article_id": "100000884_0", "source_article_sha256": "abc123",
        "claims": [{"claim_id": "C1", "statement": "statement", "source_excerpt": "excerpt"}],
        "speech_units": [{"spoken_text": "一句话说明现象。", "claim_ids": ["C1"]}],
    }), encoding="utf-8")
    (run / "content_qa_report.json").write_text(json.dumps({
        "status": "PASS", "source_article_sha256_matched": True,
    }), encoding="utf-8")
    candidates = find_candidate_summaries(tmp_path, input_root=external)
    assert len(candidates) == 1
    assert candidates[0]["article_id"] == "100000884_0"
    assert not (tmp_path / "outputs").exists()
