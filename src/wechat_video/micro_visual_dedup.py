"""Persistent cross-job de-duplication for literature micro-visual jobs.

Three independent keys are tracked:

* title identity: ``(article_id, source_article_sha256, selected_title_sha256)``
  (the existing ``selected_title_sha256`` already hashes that triple);
* ``visual_prompt_sha256`` -- the exact prompt handed to Flow;
* ``scene_recipe_sha256`` -- a structured, deterministic scene plan.

A key only becomes ``used`` when Flow was actually submitted (credits spent) or
the draft was saved. A failure before Flow never marks a sentence as consumed.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .micro_visual_plan import VISUAL_SCENE, COMPOSITION, AUDIO

DEDUP_PATH = "runtime/micro_visual_dedup.jsonl"
LEGACY_LEDGER_PATH = "runtime/micro_visual_jobs.jsonl"
DRAFT_SAVED = "DRAFT_SAVED"


class MicroVisualDedupError(RuntimeError):
    pass


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def visual_prompt_sha256(prompt: str) -> str:
    return _sha256_text(str(prompt or ""))


def scene_recipe(evidence: dict[str, Any], spec: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build a deterministic, structured scene plan for de-duplication only.

    Scientific text is never sent to Flow; this recipe is ledger evidence and
    is hashed locally so different claims/sentences produce different keys even
    though the visual prompt template is deliberately text-free and constant.
    """
    recipe = {
        "article_id": str(evidence.get("article_id") or ""),
        "source_article_sha256": str(evidence.get("source_article_sha256") or ""),
        "claim_ids": [str(item) for item in (evidence.get("claim_ids") or [])],
        "selected_title_sha256": str(evidence.get("selected_title_sha256") or ""),
        "visual_scene": VISUAL_SCENE,
        "composition": COMPOSITION,
        "audio": AUDIO,
    }
    if spec is not None:
        recipe["visual_prompt_sha256"] = visual_prompt_sha256(
            str(spec.get("visual_prompt") or "")
        )
    return recipe


def scene_recipe_sha256(evidence: dict[str, Any], spec: dict[str, Any] | None = None) -> str:
    return _sha256_text(
        json.dumps(scene_recipe(evidence, spec), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    )


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    records: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise MicroVisualDedupError(f"corrupt dedup record in {path}: {exc}") from exc
        if isinstance(value, dict):
            records.append(value)
    return records


def _is_used(record: dict[str, Any]) -> bool:
    return bool(record.get("used")) or bool(record.get("flow_submitted")) or (
        str(record.get("state") or record.get("draft_state") or "") == DRAFT_SAVED
    )


def used_keys(project_root: Path) -> dict[str, set[str]]:
    """Load all consumed keys from the persistent ledger and the legacy ledger."""
    root = project_root.resolve()
    keys: dict[str, set[str]] = {
        "title": set(),
        "visual_prompt": set(),
        "scene_recipe": set(),
    }
    for path in (root / DEDUP_PATH, root / LEGACY_LEDGER_PATH):
        for record in _read_jsonl(path):
            if not _is_used(record):
                continue
            title = str(
                record.get("selected_title_sha256")
                or record.get("selected_sentence_sha256")  # legacy ledger compatibility
                or record.get("dedup_key")
                or ""
            )
            if title:
                keys["title"].add(title)
            visual = str(record.get("visual_prompt_sha256") or "")
            if visual:
                article = str(record.get("article_id") or "")
                composite = str(record.get("visual_prompt_composite") or "")
                if not composite:
                    composite = f"{article}|{visual}" if article else visual
                keys["visual_prompt"].add(composite)
            recipe = str(record.get("scene_recipe_sha256") or "")
            if recipe:
                keys["scene_recipe"].add(recipe)
    return keys


def check_duplicates(
    used: dict[str, set[str]],
    evidence: dict[str, Any],
    spec: dict[str, Any],
) -> list[str]:
    """Fail-closed checks performed BEFORE any Flow generation."""
    reasons: list[str] = []
    title = str(evidence.get("selected_title_sha256") or "")
    if title and title in used.get("title", set()):
        reasons.append("title_already_submitted")
    prompt_hash = visual_prompt_sha256(str(spec.get("visual_prompt") or ""))
    article = str(evidence.get("article_id") or "")
    composite = f"{article}|{prompt_hash}" if article else prompt_hash
    if composite in used.get("visual_prompt", set()):
        reasons.append("identical_visual_prompt_already_used")
    recipe_hash = scene_recipe_sha256(evidence, spec)
    if recipe_hash in used.get("scene_recipe", set()):
        reasons.append("identical_scene_recipe_already_used")
    return reasons


def record_decision(project_root: Path, record: dict[str, Any]) -> dict[str, Any]:
    """Append one decision. Failed-before-Flow records are not marked as used."""
    root = project_root.resolve()
    path = root / DEDUP_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = dict(record)
    entry.setdefault("recorded_at", datetime.now().isoformat(timespec="seconds"))
    visual = str(entry.get("visual_prompt_sha256") or "")
    article = str(entry.get("article_id") or "")
    if visual and not entry.get("visual_prompt_composite"):
        entry["visual_prompt_composite"] = (
            f"{article}|{visual}" if article else visual
        )
    entry["used"] = _is_used(entry)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        handle.flush()
    return entry
