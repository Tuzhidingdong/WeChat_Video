"""Flow prompt builder for Literature Micro-Visual V3.0.2.

V3.0.2 removes all on-screen text from Flow. The selected summary sentence is
used only as a We Channels draft title, never as Flow input.

Three products:
* ``visual_prompt`` / ``final_prompt`` -- English-only visual scene + no-text rules.
* ``evidence_metadata`` -- internal ledger data, NEVER sent to Flow.
* ``draft_title`` -- comes from the summary selector, used by the upload adapter.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")

VISUAL_SCENE = (
    "One continuous microscopic scene in a clear liquid environment. "
    "Translucent suspended forms drift slowly and gather gently along a soft "
    "fluid boundary, forming a thin porous sheet with open channels. "
    "Dark-field macro photography, shallow depth of field, delicate light "
    "scattering, subtle motion, cinematic science-documentary texture. "
    "No diagrams, no charts, no lattice, no molecular models, no people."
)
COMPOSITION = (
    "Keep the main subject in the upper-center and leave the lower third clean "
    "and uncluttered."
)
NO_TEXT_RULES = (
    "No visible text. No typography. No captions or subtitles. No title cards. "
    "No labels or annotations. No letters, words, numbers or symbols. "
    "No logos, watermarks or UI overlays. No pseudo-text or decorative glyphs. "
    "Do not display, transcribe, translate or paraphrase any text of any language."
)
AUDIO = (
    "Instrumental music only. Generate only a gentle instrumental background "
    "score, continuous through the video. No vocals, no singing, no lyrics, "
    "no human voice, no speech, no dialogue, no narration, no chanting, "
    "no sound effects, no ambience."
)

# Backward-compatible aliases used by existing tests/callers.
VISUAL_REQUIREMENT = VISUAL_SCENE
COMPOSITION_REQUIREMENT = COMPOSITION
MUSIC_REQUIREMENT = AUDIO


class MicroVisualPlanError(ValueError):
    """Raised when the no-text prompt boundary is unsafe."""


def builder_version_sha256() -> str:
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def build_visual_prompt(config: dict[str, Any]) -> str:
    model = str(config.get("model") or "").strip()
    duration = str(config.get("duration_seconds") or "").strip()
    aspect = str(config.get("aspect_ratio") or "").strip()
    if not model or not duration or not aspect:
        raise MicroVisualPlanError("Flow model, duration and aspect ratio must be configured")
    visual = (
        f"Create one {duration} second {aspect} video with {model}.\n"
        f"{VISUAL_SCENE}\n{COMPOSITION}\n{NO_TEXT_RULES}"
    )
    if _CJK_RE.search(visual):
        raise MicroVisualPlanError("visual_prompt must not contain Chinese text")
    return visual


def build_evidence_metadata(evidence: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "article_id", "source_article_sha256", "claim_ids",
        "source_excerpt_references", "source_excerpt", "selected_text_source",
        "selected_sentence", "selected_sentence_sha256", "selected_title_sha256",
        "draft_title_sha256", "draft_title_source",
    )
    metadata = {key: evidence.get(key) for key in keys}
    if not metadata.get("selected_title_sha256"):
        metadata["selected_title_sha256"] = metadata.get("selected_sentence_sha256")
    return metadata


def compose_final_prompt(visual_prompt: str, config: dict[str, Any]) -> str:
    if _CJK_RE.search(visual_prompt):
        raise MicroVisualPlanError("visual_prompt must not contain Chinese text")
    resolution = str(config.get("resolution") or "720p").strip()
    output_count = str(config.get("output_count") or 1).strip()
    lines = [
        visual_prompt,
        f"Resolution: {resolution}. Output count: {output_count}.",
        AUDIO,
    ]
    prompt = "\n".join(lines)
    if _CJK_RE.search(prompt):
        raise MicroVisualPlanError("Flow prompt must not contain any Chinese text")
    return prompt


def build_micro_visual_spec(
    evidence: dict[str, Any],
    config: dict[str, Any],
    *,
    visual_prompt: str | None = None,
) -> dict[str, Any]:
    """Build no-text prompt products and validate the evidence boundary.

    ``visual_prompt`` is the article-specific theme compiled by Stage B. When
    omitted (legacy callers/tests only) the generic fixed template is used.
    """
    if visual_prompt is None:
        # Legacy path only: build_visual_prompt is the bare scene; constraints
        # are appended by compose_final_prompt below.
        visual_prompt = build_visual_prompt(config)
        final_prompt = compose_final_prompt(visual_prompt, config)
    else:
        # Stage B already compiled the article-specific scene together with all
        # fixed video constraints; do not append them a second time.
        if not isinstance(visual_prompt, str) or not visual_prompt.strip():
            raise MicroVisualPlanError("article-specific visual prompt is empty")
        final_prompt = visual_prompt
    if _CJK_RE.search(final_prompt):
        raise MicroVisualPlanError("Flow prompt contains Chinese text")
    evidence_metadata = build_evidence_metadata(evidence)

    forbidden = [
        str(evidence.get("selected_sentence") or ""),
        str(evidence.get("article_title") or ""),
        str(evidence.get("summary_title") or ""),
        str(evidence.get("core_thesis") or ""),
        str(evidence.get("article_id") or ""),
        str(evidence.get("source_article_sha256") or ""),
        str(evidence.get("source_excerpt") or "")[:24],
    ]
    forbidden.extend(str(x) for x in (evidence.get("claim_ids") or []))
    for value in forbidden:
        if value and value in final_prompt:
            raise MicroVisualPlanError("evidence or summary text leaked into the Flow prompt")
    return {
        "visual_prompt": visual_prompt,
        "evidence_metadata": evidence_metadata,
        "final_prompt": final_prompt,
        "prompt_builder_sha256": builder_version_sha256(),
    }


def build_flow_prompt(evidence: dict[str, Any], config: dict[str, Any]) -> str:
    """Backward-compatible wrapper returning only the validated final prompt."""
    return build_micro_visual_spec(evidence, config)["final_prompt"]


def prompt_sha256(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()
