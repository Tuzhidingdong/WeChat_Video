from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from wechat_video import opencode_vision_router as vision


def _free_model(provider: str, local_id: str, *, image: bool = True) -> dict:
    return {
        "providerID": provider,
        "id": local_id,
        "name": f"{provider} visual model",
        "status": "active",
        "cost": [{
            "input": 0,
            "output": 0,
            "cache": {"read": 0, "write": 0},
        }],
        "capabilities": {
            "input": ["text", "image"] if image else ["text"],
            "output": ["text"],
        },
        "limit": {"context": 64000, "output": 4096},
    }


def _policy(allowed: list[str] | None = None) -> dict:
    return {
        "paid_fallback_enabled": False,
        "unknown_price_policy": "exclude",
        "roles": {
            "flow_ui_vision": {
                "allowed_model_ids": allowed or [],
                "min_context_tokens": 0,
                "min_output_tokens": 0,
            }
        },
    }


def test_vision_candidates_are_dynamic_free_image_models_with_qualified_ids() -> None:
    free = _free_model("provider-a", "vision-one")
    text_only = _free_model("provider-b", "text-only", image=False)
    paid = _free_model("provider-c", "paid-vision")
    paid["cost"][0]["input"] = 0.01
    unknown = _free_model("provider-d", "unknown-price")
    del unknown["cost"][0]["cache"]["write"]

    selected = vision.select_vision_candidates(
        [free, text_only, paid, unknown],
        _policy(),
        {"schema_version": 1, "models": {}},
        now=1000,
    )

    assert [item["model_id"] for item in selected] == ["provider-a/vision-one"]
    assert selected[0]["provider_id"] == "provider-a"


def test_vision_route_honours_exact_role_allowlist() -> None:
    models = [
        _free_model("provider-a", "vision-one"),
        _free_model("provider-b", "vision-two"),
    ]
    selected = vision.select_vision_candidates(
        models,
        _policy(["provider-b/vision-two"]),
        {"schema_version": 1, "models": {}},
        now=1000,
    )
    assert [item["model_id"] for item in selected] == ["provider-b/vision-two"]


def test_registry_rotation_prefers_verified_and_less_used_models() -> None:
    models = [
        _free_model("provider-a", "one"),
        _free_model("provider-b", "two"),
    ]
    registry = {
        "schema_version": 1,
        "models": {
            "provider-a/one": {
                "provider_id": "provider-a",
                "actual_image_support": True,
                "success_count": 3,
                "call_count": 20,
                "consecutive_failures": 0,
                "avg_elapsed_s": 4.0,
            }
        },
    }
    selected = vision.select_vision_candidates(
        models, _policy(), registry, now=1000
    )
    assert [item["model_id"] for item in selected] == [
        "provider-b/two", "provider-a/one"
    ]


def test_legacy_registry_entry_migrates_only_with_matching_provider() -> None:
    matching = {
        "legacy-model": {
            "provider_id": "provider-a",
            "success_count": 2,
        }
    }
    migrated = vision._registry_entry(
        matching,
        provider="provider-a",
        local_id="legacy-model",
        qualified_id="provider-a/legacy-model",
    )
    assert migrated["success_count"] == 2
    assert "legacy-model" not in matching
    assert "provider-a/legacy-model" in matching

    mismatched = {
        "legacy-model": {
            "provider_id": "provider-b",
            "success_count": 9,
        }
    }
    ignored = vision._registry_entry(
        mismatched,
        provider="provider-a",
        local_id="legacy-model",
        qualified_id="provider-a/legacy-model",
    )
    assert ignored == {}
    assert "legacy-model" in mismatched
    assert "provider-a/legacy-model" not in mismatched


def test_catalog_queries_current_project_and_strips_credentials(monkeypatch, tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    captured = {}

    payload = {
        "data": [
            {
                **_free_model("provider-a", "vision-one"),
                "options": {"apiKey": "must-not-be-retained"},
            }
        ]
    }

    class Completed:
        returncode = 0
        stdout = json.dumps(payload)
        stderr = ""

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        return Completed()

    monkeypatch.setattr(vision, "_resolve_cli", lambda _value=None: "/fake/opencode")
    monkeypatch.setattr(vision.subprocess, "run", fake_run)

    snapshot = vision.load_live_model_catalog(root)

    assert snapshot.source == "live"
    assert snapshot.project_root == str(root.resolve())
    assert snapshot.models[0]["providerID"] == "provider-a"
    assert "apiKey" not in json.dumps(snapshot.models)
    command = captured["command"]
    assert command[1:4] == ["api", "--standalone", "GET"]
    assert "location%5Bdirectory%5D=" in command[-1]
    assert str(root.resolve()).replace(":", "%3A").replace("/", "%2F") in command[-1]
    assert captured["kwargs"]["cwd"] == str(root.resolve())
    assert captured["kwargs"]["env"]["PWD"] == str(root.resolve())


def test_cli_invocation_passes_file_and_provider_qualified_model(monkeypatch, tmp_path: Path) -> None:
    image = tmp_path / "flow-card.png"
    image.write_bytes(b"not-decoded-by-this-unit-test")
    captured = {}

    class FakeProcess:
        pid = 321
        returncode = 0

        def __init__(self, command, **kwargs):
            captured["command"] = command
            captured["env"] = kwargs["env"]
            captured["stdin"] = kwargs["stdin"]

        def communicate(self, timeout=None):
            return ('{"type":"text","part":{"text":"{\\"tiles\\": []}"}}\n', "")

        def poll(self):
            return self.returncode

    monkeypatch.setattr(vision.subprocess, "Popen", FakeProcess)

    output, code, timed_out, _diagnostic = vision._run_model(
        "/fake/opencode",
        tmp_path,
        image,
        "Return a concise JSON description.",
        "provider-a/vision-one",
        30,
    )

    command = captured["command"]
    assert command[1:4] == ["run", "--standalone", "--format"]
    assert command[command.index("--model") + 1] == "provider-a/vision-one"
    assert command[command.index("--file") + 1] == str(image.resolve())
    assert captured["env"]["PWD"] == str(tmp_path.resolve())
    assert '"effect": "deny"' in captured["env"]["OPENCODE_CONFIG_CONTENT"] or '"effect":"deny"' in captured["env"]["OPENCODE_CONFIG_CONTENT"]
    assert output
    assert code == 0
    assert timed_out is False


def test_run_vision_model_falls_back_to_next_live_free_candidate(monkeypatch, tmp_path: Path) -> None:
    image = tmp_path / "flow-crop.png"
    image.write_bytes(b"image")
    models = [
        _free_model("provider-a", "rejects-images"),
        _free_model("provider-b", "works"),
    ]
    snapshot = vision.ModelCatalogSnapshot(
        models=models,
        fetched_at="2026-12-02T00:00:00+00:00",
        snapshot_sha256="a" * 64,
        project_root=str(tmp_path.resolve()),
    )
    monkeypatch.setattr(vision, "load_live_model_catalog", lambda *_a, **_k: snapshot)
    monkeypatch.setattr(vision, "_resolve_cli", lambda *_a, **_k: "/fake/opencode")
    calls = []

    def fake_run(_exe, _root, _image, _prompt, model_id, _timeout):
        calls.append(model_id)
        if model_id == "provider-a/rejects-images":
            return "", 1, False, "This model does not support image input."
        return '{"tiles":[]}', 0, False, ""

    monkeypatch.setattr(vision, "_run_model", fake_run)

    result = vision.run_vision_model(
        tmp_path,
        image,
        "Return JSON only.",
        registry_path=tmp_path / "registry.json",
    )

    assert calls == ["provider-a/rejects-images", "provider-b/works"]
    assert result["model_id"] == "provider-b/works"
    assert [attempt["state"] for attempt in result["attempts"]] == [
        "IMAGE_REJECTED", "SUCCESS"
    ]
    registry = json.loads((tmp_path / "registry.json").read_text(encoding="utf-8"))
    assert registry["models"]["provider-a/rejects-images"]["actual_image_support"] is False
    assert registry["models"]["provider-b/works"]["actual_image_support"] is True


def test_stale_catalogue_is_not_used_for_vision_dispatch(tmp_path: Path) -> None:
    # The router deliberately has no stale-cache fallback: a failed live
    # discovery raises before selecting or invoking any model.
    with pytest.raises(vision.VisionRoutingError):
        vision.load_live_model_catalog(tmp_path, cli_executable=str(tmp_path / "missing-opencode"))
