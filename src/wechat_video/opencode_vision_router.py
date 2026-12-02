"""Dynamic, free-only OpenCode vision routing for local screenshot diagnostics.

The model catalogue is queried from the active project's OpenCode Model API on
each call. No provider or model name is hard-coded. A screenshot is passed as
an image file through the OpenCode CLI; model output is advisory and never
performs browser actions.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode


API_PATH = "/api/model"
DEFAULT_POLICY_PATH = Path("config/opencode_vision_policy.json")
DEFAULT_REGISTRY_PATH = Path("runtime/opencode/vision_capability_registry.json")
SENSITIVE_KEYS = {
    "apikey", "accesskey", "accesstoken", "refreshtoken", "idtoken",
    "secret", "clientsecret", "appsecret", "password", "passwd",
    "authorization", "proxyauthorization", "cookie", "setcookie",
    "credential", "credentials", "privatekey", "privatekeypem",
    "headers", "auth", "authentication", "env", "environment",
}
UNAVAILABLE_STATUSES = {
    "disabled", "deprecated", "retired", "unavailable", "inactive",
    "offline", "removed", "sunset", "suspended", "blocked",
}


class VisionRoutingError(RuntimeError):
    """Raised when no currently authorized free vision model can be used."""


@dataclass(frozen=True)
class ModelCatalogSnapshot:
    models: list[dict[str, Any]]
    fetched_at: str
    snapshot_sha256: str
    project_root: str
    source: str = "live"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _safe_model_records(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not value:
        raise ValueError("OpenCode project Model API returned no model records.")
    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            raise ValueError(f"Model record {index} is not an object.")
        provider = item.get("providerID") or item.get("provider_id")
        model_id = item.get("id") or item.get("modelID")
        if not isinstance(provider, str) or not provider.strip():
            raise ValueError(f"Model record {index} has no provider identity.")
        if not isinstance(model_id, str) or not model_id.strip():
            raise ValueError(f"Model record {index} has no model identity.")
        qualified = f"{provider}/{model_id}"
        if qualified in seen:
            raise ValueError(f"Duplicate provider-qualified model ID: {qualified}")
        seen.add(qualified)
        records.append(item)
    return records


def _sanitize_records(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    removed = 0

    def clean(value: Any) -> Any:
        nonlocal removed
        if isinstance(value, dict):
            result: dict[str, Any] = {}
            for key, child in value.items():
                normalized = re.sub(r"[^a-z0-9]", "", str(key).casefold())
                sensitive = (
                    normalized in SENSITIVE_KEYS
                    or normalized.endswith((
                        "apikey", "accesstoken", "refreshtoken", "clientsecret",
                        "appsecret", "password", "credential",
                    ))
                )
                if sensitive:
                    removed += 1
                    continue
                result[key] = clean(child)
            return result
        if isinstance(value, list):
            return [clean(item) for item in value]
        return value

    return [clean(item) for item in records], removed


def _resolve_cli(cli_executable: str | None = None) -> str:
    configured = cli_executable or os.environ.get("OPENCODE_CLI_PATH", "").strip().strip('"')
    if configured:
        candidate = Path(configured).expanduser()
        if not candidate.is_file():
            raise VisionRoutingError("Configured OpenCode CLI path is not a file.")
        return str(candidate.resolve())
    executable = shutil.which("opencode")
    if not executable:
        raise VisionRoutingError("OpenCode CLI was not found on PATH.")
    return executable


def _command(executable: str, arguments: list[str]) -> list[str]:
    path = Path(executable)
    if os.name == "nt" and path.suffix.casefold() in {".cmd", ".bat"}:
        command_line = subprocess.list2cmdline([str(path), *arguments])
        return [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/s", "/c", command_line]
    return [str(path), *arguments]


def load_live_model_catalog(
    project_root: str | Path,
    *,
    cli_executable: str | None = None,
    timeout_seconds: int = 30,
) -> ModelCatalogSnapshot:
    """Query the live model list for this exact OpenCode project; never use stale cache."""
    root = Path(project_root).resolve()
    executable = _resolve_cli(cli_executable)
    query = urlencode({"location[directory]": str(root)})
    request_path = f"{API_PATH}?{query}"
    env = os.environ.copy()
    env["PWD"] = str(root)
    try:
        completed = subprocess.run(
            _command(executable, ["api", "--standalone", "GET", request_path]),
            cwd=str(root),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise VisionRoutingError(
            f"Live OpenCode model discovery failed: {type(exc).__name__}"
        ) from exc
    if completed.returncode != 0:
        raise VisionRoutingError(
            f"Live OpenCode model discovery exited with code {completed.returncode}; "
            "stale model caches are not used for dispatch."
        )
    try:
        payload = json.loads(completed.stdout or "")
    except json.JSONDecodeError as exc:
        raise VisionRoutingError("OpenCode Model API returned invalid JSON.") from exc
    raw_models = payload.get("data") if isinstance(payload, dict) else payload
    try:
        validated = _safe_model_records(raw_models)
        models, _removed = _sanitize_records(validated)
    except (TypeError, ValueError) as exc:
        raise VisionRoutingError(str(exc)) from exc
    canonical = json.dumps(
        models, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return ModelCatalogSnapshot(
        models=models,
        fetched_at=_utc_now(),
        snapshot_sha256=_sha256(canonical),
        project_root=str(root),
    )


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        result = float(value)
    elif isinstance(value, str):
        try:
            result = float(value.strip())
        except ValueError:
            return None
    else:
        return None
    if not math.isfinite(result) or result < 0:
        return None
    return result


def _cost_values(model: dict[str, Any]) -> dict[str, list[float]]:
    """Read every advertised price tier; missing price fields are unknown, not free."""
    required = ("input", "output", "cache_read", "cache_write")
    cost = model.get("cost")
    values: dict[str, list[float]] = {key: [] for key in required}

    if isinstance(cost, list):
        if not cost:
            return values
        for tier in cost:
            if not isinstance(tier, dict):
                return {key: [] for key in required}
            cache = tier.get("cache") if isinstance(tier.get("cache"), dict) else {}
            raw = {
                "input": tier.get("input"),
                "output": tier.get("output"),
                "cache_read": cache.get("read"),
                "cache_write": cache.get("write"),
            }
            for key in required:
                parsed = _number(raw[key])
                if parsed is None:
                    return {name: [] for name in required}
                values[key].append(parsed)
        return values

    if not isinstance(cost, dict):
        return values

    # Current project Model API shape.
    if any(key in cost for key in required):
        cache = cost.get("cache") if isinstance(cost.get("cache"), dict) else {}
        raw = {
            "input": cost.get("input"),
            "output": cost.get("output"),
            "cache_read": cost.get("cache_read", cache.get("read")),
            "cache_write": cost.get("cache_write", cache.get("write")),
        }
    else:
        # Compatibility with the legacy OpenCode Go cost object.
        text_cost = cost.get("text") if isinstance(cost.get("text"), dict) else {}
        input_info = text_cost.get("input") if isinstance(text_cost.get("input"), dict) else {}
        output_info = text_cost.get("output") if isinstance(text_cost.get("output"), dict) else {}
        cache = input_info.get("cache") if isinstance(input_info.get("cache"), dict) else {}
        raw = {
            "input": input_info.get("price"),
            "output": output_info.get("price"),
            "cache_read": cache.get("read"),
            "cache_write": cache.get("write"),
        }

    for key in required:
        parsed = _number(raw[key])
        if parsed is None:
            return {name: [] for name in required}
        values[key].append(parsed)
    return values


def _is_explicitly_free(model: dict[str, Any]) -> bool:
    values = _cost_values(model)
    return all(values[key] and all(value == 0.0 for value in values[key])
               for key in ("input", "output", "cache_read", "cache_write"))


def _supports_image(model: dict[str, Any]) -> bool:
    """Current capabilities.input first; legacy modalities.input second; unknown fails closed."""
    if "capabilities" in model:
        capabilities = model.get("capabilities")
        if not isinstance(capabilities, dict) or "input" not in capabilities:
            return False
        values = capabilities.get("input")
    elif "modalities" in model:
        modalities = model.get("modalities")
        if not isinstance(modalities, dict) or "input" not in modalities:
            return False
        values = modalities.get("input")
    else:
        return False
    return (
        isinstance(values, list)
        and bool(values)
        and all(isinstance(item, str) and item.strip() for item in values)
        and any("image" in item.casefold() for item in values)
    )


def _model_enabled(model: dict[str, Any]) -> bool:
    status = model.get("status")
    if isinstance(status, dict):
        status = status.get("status") or status.get("state")
    if str(status or "").strip().casefold() in UNAVAILABLE_STATUSES:
        return False
    for key in ("enabled", "active", "available", "is_enabled", "is_active", "is_available"):
        if model.get(key) is False:
            return False
    for key in ("disabled", "deprecated", "deleted", "archived", "is_disabled", "is_deprecated"):
        if model.get(key) is True:
            return False
    return True


def _identity(model: dict[str, Any]) -> tuple[str, str, str] | None:
    provider = model.get("providerID") or model.get("provider_id")
    local_id = model.get("id") or model.get("modelID")
    if not isinstance(provider, str) or not provider.strip() or provider.strip() != provider:
        return None
    if not isinstance(local_id, str) or not local_id.strip() or local_id.strip() != local_id:
        return None
    return provider, local_id, f"{provider}/{local_id}"


def _load_policy(project_root: Path, policy_path: Path | None = None) -> dict[str, Any]:
    path = policy_path or (project_root / DEFAULT_POLICY_PATH)
    if not path.is_file():
        return {
            "paid_fallback_enabled": False,
            "unknown_price_policy": "exclude",
            "roles": {
                "flow_ui_vision": {
                    "allowed_model_ids": [],
                    "min_context_tokens": 0,
                    "min_output_tokens": 0,
                }
            },
        }
    try:
        policy = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise VisionRoutingError("Vision model policy file is unreadable.") from exc
    if not isinstance(policy, dict):
        raise VisionRoutingError("Vision model policy must be a JSON object.")
    if bool(policy.get("paid_fallback_enabled", False)):
        raise VisionRoutingError("Paid vision fallback is not allowed for screenshot diagnosis.")
    return policy


def _load_registry(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"schema_version": 1, "models": {}}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"schema_version": 1, "models": {}}
    if isinstance(value, dict) and isinstance(value.get("models"), dict):
        return value
    return {"schema_version": 1, "models": {}}


def _save_registry(path: Path, registry: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(registry, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def _registry_entry(
    registry_models: dict[str, Any],
    *,
    provider: str,
    local_id: str,
    qualified_id: str,
) -> dict[str, Any]:
    exact = registry_models.get(qualified_id)
    if isinstance(exact, dict):
        stored_provider = exact.get("provider_id") or exact.get("provider")
        if stored_provider in (None, "", provider):
            return exact
        return {}

    legacy = registry_models.get(local_id)
    if not isinstance(legacy, dict):
        return {}
    stored_provider = legacy.get("provider_id") or legacy.get("provider")
    if stored_provider != provider:
        return {}
    migrated = dict(legacy)
    registry_models.pop(local_id, None)
    registry_models[qualified_id] = migrated
    return migrated


def select_vision_candidates(
    models: list[dict[str, Any]],
    policy: dict[str, Any],
    registry: dict[str, Any],
    *,
    role: str = "flow_ui_vision",
    now: float | None = None,
) -> list[dict[str, Any]]:
    """Dynamically select free image-input models; never use a hard-coded model list."""
    role_policy = (policy.get("roles") or {}).get(role, {})
    if not isinstance(role_policy, dict):
        role_policy = {}
    allowed_ids = set(role_policy.get("allowed_model_ids") or [])
    min_context = _number(role_policy.get("min_context_tokens")) or 0
    min_output = _number(role_policy.get("min_output_tokens")) or 0
    now_ts = time.time() if now is None else float(now)
    registry_models = registry.setdefault("models", {})
    candidates: list[tuple[tuple[int, int, int, int, float], dict[str, Any]]] = []

    for model in models:
        identity = _identity(model)
        if identity is None or not _model_enabled(model):
            continue
        provider, local_id, qualified_id = identity
        if allowed_ids and qualified_id not in allowed_ids:
            continue
        if not _is_explicitly_free(model) or not _supports_image(model):
            continue
        limit = model.get("limit") if isinstance(model.get("limit"), dict) else {}
        context = _number(limit.get("context") or model.get("context_length"))
        output = _number(limit.get("output") or model.get("max_output_tokens"))
        if context is not None and context < min_context:
            continue
        if output is not None and output < min_output:
            continue

        history = _registry_entry(
            registry_models,
            provider=provider,
            local_id=local_id,
            qualified_id=qualified_id,
        )
        history.update({
            "provider_id": provider,
            "model_id": local_id,
            "qualified_model_id": qualified_id,
            "metadata_image": True,
            "is_free": True,
        })
        registry_models[qualified_id] = history
        if history.get("actual_image_support") is False and int(history.get("success_count") or 0) == 0:
            continue

        cooldown = float(history.get("cooldown_until") or 0.0) > now_ts
        candidate = {
            "model_id": qualified_id,
            "provider_id": provider,
            "local_model_id": local_id,
            "name": str(model.get("name") or qualified_id),
            "context_length": context,
            "max_output_tokens": output,
        }
        order = (
            1 if cooldown else 0,
            int(history.get("consecutive_failures") or 0),
            0 if history.get("actual_image_support") is True else 1,
            int(history.get("call_count") or 0),
            float(history.get("avg_elapsed_s") or 30.0),
        )
        candidates.append((order, candidate))

    candidates.sort(key=lambda item: item[0])
    return [candidate for _order, candidate in candidates]


def _record_outcome(
    registry_path: Path,
    model_id: str,
    *,
    success: bool,
    error_class: str | None,
    elapsed_s: float,
) -> None:
    if "/" not in model_id:
        return
    provider, local_id = model_id.split("/", 1)
    registry = _load_registry(registry_path)
    models = registry.setdefault("models", {})
    entry = models.get(model_id)
    entry = dict(entry) if isinstance(entry, dict) else {
        "provider_id": provider,
        "model_id": local_id,
        "qualified_model_id": model_id,
    }
    entry["call_count"] = int(entry.get("call_count") or 0) + 1
    entry["last_called_at"] = _utc_now()
    if success:
        entry["success_count"] = int(entry.get("success_count") or 0) + 1
        entry["consecutive_failures"] = 0
        entry["actual_image_support"] = True
        entry["disabled_reason"] = None
        entry["cooldown_until"] = 0.0
        previous = float(entry.get("avg_elapsed_s") or elapsed_s)
        entry["avg_elapsed_s"] = round(0.5 * previous + 0.5 * elapsed_s, 2)
        entry["last_error_class"] = None
    else:
        entry["failure_count"] = int(entry.get("failure_count") or 0) + 1
        entry["consecutive_failures"] = int(entry.get("consecutive_failures") or 0) + 1
        entry["last_error_class"] = error_class or "UNKNOWN"
        if error_class in {"RATE_LIMIT_429", "SERVICE_503", "NETWORK_ERROR", "TIMEOUT"}:
            entry["cooldown_until"] = time.time() + 120.0
        elif error_class == "IMAGE_REJECTED":
            entry["actual_image_support"] = False
            entry["disabled_reason"] = "ACTUAL_IMAGE_REJECTED"
    models[model_id] = entry
    _save_registry(registry_path, registry)


def _classify_failure(returncode: int | None, timed_out: bool, text: str) -> str:
    lowered = (text or "").casefold()
    if timed_out:
        return "TIMEOUT"
    if "429" in lowered or "rate limit" in lowered:
        return "RATE_LIMIT_429"
    if "503" in lowered or "service unavailable" in lowered:
        return "SERVICE_503"
    if ("image" in lowered or "vision" in lowered) and any(
        term in lowered for term in ("not support", "unsupported", "does not support", "invalid image")
    ):
        return "IMAGE_REJECTED"
    if returncode not in (0, None):
        return "MODEL_ERROR"
    return "EMPTY_OUTPUT"


def _parse_cli_events(stdout: str) -> tuple[str, list[str]]:
    texts: list[str] = []
    errors: list[str] = []
    unparsed: list[str] = []
    for line in (stdout or "").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        try:
            event = json.loads(stripped)
        except json.JSONDecodeError:
            unparsed.append(stripped)
            continue
        if not isinstance(event, dict):
            continue
        part = event.get("part") if isinstance(event.get("part"), dict) else {}
        if event.get("type") == "text" and isinstance(part.get("text"), str):
            texts.append(part["text"])
        elif event.get("type") == "error":
            errors.append(str(event.get("error") or "OpenCode emitted an error event"))
    return "\n".join(texts).strip() or "\n".join(unparsed).strip(), errors


def _kill_process_tree(process: subprocess.Popen[str]) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        result = subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode != 0 and process.poll() is None:
            raise VisionRoutingError(
                "Timed-out OpenCode vision process tree could not be confirmed stopped; "
                "fallback dispatch is blocked."
            )
    else:
        process.kill()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired as exc:
        raise VisionRoutingError(
            "Timed-out OpenCode vision process did not stop; fallback dispatch is blocked."
        ) from exc

def _run_model(
    executable: str,
    project_root: Path,
    image_path: Path,
    prompt: str,
    model_id: str,
    timeout_seconds: int,
) -> tuple[str, int | None, bool, str]:
    command = _command(executable, [
        "run", "--standalone", "--format", "json",
        "--model", model_id, "--file", str(image_path), prompt,
    ])
    env = os.environ.copy()
    env["PWD"] = str(project_root)
    env["NO_COLOR"] = "1"
    env.pop("OPENCODE_PERMISSION", None)
    env["OPENCODE_CONFIG_CONTENT"] = json.dumps({
        "$schema": "https://opencode.ai/config.json",
        "permissions": [
            {"action": "*", "resource": "*", "effect": "deny"},
            {"action": "external_directory", "resource": "*", "effect": "deny"},
        ],
    }, separators=(",", ":"))

    process = subprocess.Popen(
        command,
        cwd=str(project_root),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0,
    )
    timed_out = False
    try:
        stdout, stderr = process.communicate(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_process_tree(process)
        try:
            stdout, stderr = process.communicate(timeout=5)
        except subprocess.TimeoutExpired as exc:
            raise VisionRoutingError(
                "Timed-out OpenCode process output could not be collected after stop confirmation."
            ) from exc
    combined = f"{stderr or ''}\n{stdout or ''}"
    assistant_text, errors = _parse_cli_events(stdout or "")
    if errors:
        combined += "\nOpenCode emitted an error event: " + " | ".join(errors)
        assistant_text = ""
    return assistant_text, process.returncode, timed_out, combined


def run_vision_model(
    project_root: str | Path,
    image_path: str | Path,
    prompt: str,
    *,
    cli_executable: str | None = None,
    policy_path: str | Path | None = None,
    registry_path: str | Path | None = None,
    timeout_seconds: int = 120,
) -> dict[str, Any]:
    """Call a dynamically routed free vision model with one local image file.

    The model sees only the supplied image and prompt. It has no tools,
    filesystem access, browser control, or permission to click anything.
    """
    root = Path(project_root).resolve()
    image = Path(image_path).resolve()
    if not image.is_file():
        raise VisionRoutingError(f"Vision input image does not exist: {image}")
    if not isinstance(prompt, str) or not prompt.strip():
        raise VisionRoutingError("Vision prompt is empty.")
    if not 1 <= int(timeout_seconds) <= 600:
        raise VisionRoutingError("Vision timeout must be between 1 and 600 seconds.")

    policy = _load_policy(root, Path(policy_path).resolve() if policy_path else None)
    snapshot = load_live_model_catalog(root, cli_executable=cli_executable)
    registry_file = (
        Path(registry_path).resolve() if registry_path
        else root / DEFAULT_REGISTRY_PATH
    )
    registry = _load_registry(registry_file)
    candidates = select_vision_candidates(
        snapshot.models, policy, registry, role="flow_ui_vision"
    )
    _save_registry(registry_file, registry)
    if not candidates:
        raise VisionRoutingError(
            "The live project catalogue contains no explicitly free model with image input "
            "authorized for flow_ui_vision. No stale cache or paid fallback was used."
        )

    executable = _resolve_cli(cli_executable)
    attempts: list[dict[str, Any]] = []
    for candidate in candidates:
        model_id = candidate["model_id"]
        started = time.monotonic()
        try:
            assistant_text, returncode, timed_out, diagnostic = _run_model(
                executable, root, image, prompt.strip(), model_id, int(timeout_seconds)
            )
            elapsed = round(time.monotonic() - started, 2)
            error_class = None
            success = bool(assistant_text.strip()) and returncode == 0 and not timed_out
            if not success:
                error_class = _classify_failure(returncode, timed_out, diagnostic)
            _record_outcome(
                registry_file, model_id, success=success,
                error_class=error_class, elapsed_s=elapsed,
            )
            attempts.append({
                "model_id": model_id,
                "state": "SUCCESS" if success else error_class,
                "elapsed_s": elapsed,
            })
            if success:
                return {
                    "state": "VISION_RESPONSE",
                    "model_id": model_id,
                    "catalog_source": snapshot.source,
                    "catalog_sha256": snapshot.snapshot_sha256,
                    "catalog_fetched_at": snapshot.fetched_at,
                    "image_path": str(image),
                    "assistant_text": assistant_text,
                    "attempts": attempts,
                    "automatic_browser_action": False,
                }
        except VisionRoutingError:
            # Do not dispatch another model if the previous process may still run.
            raise
        except Exception as exc:
            elapsed = round(time.monotonic() - started, 2)
            error_class = "NETWORK_ERROR" if isinstance(exc, OSError) else "MODEL_ERROR"
            _record_outcome(
                registry_file, model_id, success=False,
                error_class=error_class, elapsed_s=elapsed,
            )
            attempts.append({
                "model_id": model_id,
                "state": error_class,
                "error_type": type(exc).__name__,
                "elapsed_s": elapsed,
            })

    raise VisionRoutingError(
        "All dynamically discovered free vision candidates failed. "
        + json.dumps(attempts, ensure_ascii=False)
    )
