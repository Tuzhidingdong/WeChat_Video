"""BAT 3-only planner contract: scientific evidence and draft-title candidates.

This schema intentionally contains no narration script, speech units, subtitles,
timing, pauses, audio, or storyboard beats. BAT 2 continues to use
planner_output_schema.py unchanged.
"""
from __future__ import annotations

import re
from typing import Any

_UID_RE = re.compile(r"[A-Za-z0-9_-]{1,24}")


class MicroVisualPlannerError(ValueError):
    """Raised when the BAT 3 visual-content planner output is invalid."""


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise MicroVisualPlannerError(f"{label} must be a non-empty string.")
    return value.strip()


def _ids(value: Any, label: str) -> list[str]:
    if not isinstance(value, list) or not value:
        raise MicroVisualPlannerError(f"{label} must be a non-empty list.")
    result = [_text(item, label) for item in value]
    if len(set(result)) != len(result):
        raise MicroVisualPlannerError(f"{label} contains duplicate IDs.")
    if any(not _UID_RE.fullmatch(item) for item in result):
        raise MicroVisualPlannerError(f"{label} contains an invalid ID.")
    return result


def validate_micro_visual_planner_output(
    raw: Any,
    *,
    article_id: str,
    article_sha256: str,
    paragraph_count: int,
) -> dict[str, Any]:
    """Validate claims and independent 6–16 character title candidates."""
    if not isinstance(raw, dict):
        raise MicroVisualPlannerError("Planner output must be a JSON object.")

    required = {"schema_version", "core_thesis", "thesis_claim_ids", "claims", "title_candidates"}
    if set(raw) != required:
        missing = sorted(required - set(raw))
        extra = sorted(set(raw) - required)
        raise MicroVisualPlannerError(
            f"Planner output fields mismatch; missing={missing}, unsupported={extra}."
        )
    if raw.get("schema_version") != 1:
        raise MicroVisualPlannerError("BAT 3 content schema_version must be 1.")

    core_thesis = _text(raw["core_thesis"], "core_thesis")
    claims_raw = raw["claims"]
    if not isinstance(claims_raw, list) or not 1 <= len(claims_raw) <= 12:
        raise MicroVisualPlannerError("claims must contain 1-12 source-backed claims.")

    claims: list[dict[str, Any]] = []
    claim_ids: set[str] = set()
    for index, item in enumerate(claims_raw):
        if not isinstance(item, dict) or set(item) != {"claim_id", "statement", "source_ref"}:
            raise MicroVisualPlannerError(f"claims[{index}] has an invalid structure.")
        claim_id = _text(item["claim_id"], f"claims[{index}].claim_id")
        if not _UID_RE.fullmatch(claim_id) or claim_id in claim_ids:
            raise MicroVisualPlannerError(f"claims[{index}].claim_id is invalid or duplicated.")
        statement = _text(item["statement"], f"claims[{index}].statement")
        source_ref = item["source_ref"]
        if not isinstance(source_ref, dict) or set(source_ref) != {"paragraph_index"}:
            raise MicroVisualPlannerError(f"claims[{index}].source_ref must contain paragraph_index only.")
        paragraph_index = source_ref["paragraph_index"]
        if (
            isinstance(paragraph_index, bool)
            or not isinstance(paragraph_index, int)
            or not 0 <= paragraph_index < paragraph_count
        ):
            raise MicroVisualPlannerError(f"claims[{index}].paragraph_index is outside the article.")
        claim_ids.add(claim_id)
        claims.append({
            "claim_id": claim_id,
            "statement": statement,
            "source_ref": {"paragraph_index": paragraph_index},
        })

    thesis_claim_ids = _ids(raw["thesis_claim_ids"], "thesis_claim_ids")
    if not set(thesis_claim_ids).issubset(claim_ids):
        raise MicroVisualPlannerError("thesis_claim_ids references unknown claims.")

    titles_raw = raw["title_candidates"]
    if not isinstance(titles_raw, list) or not 1 <= len(titles_raw) <= 5:
        raise MicroVisualPlannerError("title_candidates must contain 1-5 candidates.")
    titles: list[dict[str, Any]] = []
    title_ids: set[str] = set()
    title_texts: set[str] = set()
    for index, item in enumerate(titles_raw):
        if not isinstance(item, dict) or set(item) != {"title_id", "title", "claim_ids"}:
            raise MicroVisualPlannerError(f"title_candidates[{index}] has an invalid structure.")
        title_id = _text(item["title_id"], f"title_candidates[{index}].title_id")
        title = _text(item["title"], f"title_candidates[{index}].title")
        refs = _ids(item["claim_ids"], f"title_candidates[{index}].claim_ids")
        if not _UID_RE.fullmatch(title_id) or title_id in title_ids:
            raise MicroVisualPlannerError(f"title_candidates[{index}].title_id is invalid or duplicated.")
        han_count = sum(1 for ch in title if 0x3400 <= ord(ch) <= 0x4dbf or 0x4e00 <= ord(ch) <= 0x9fff)
        if not 6 <= han_count <= 16 or len(title) > 16 or any(ch.isspace() for ch in title):
            raise MicroVisualPlannerError(
                f"title_candidates[{index}].title must contain 6-16 Chinese Han characters without whitespace."
            )
        if title in title_texts:
            raise MicroVisualPlannerError("title_candidates contains duplicate title text.")
        if not set(refs).issubset(claim_ids):
            raise MicroVisualPlannerError(f"title_candidates[{index}] references unknown claims.")
        title_ids.add(title_id)
        title_texts.add(title)
        titles.append({"title_id": title_id, "title": title, "claim_ids": refs})

    return {
        "schema_version": 1,
        "core_thesis": core_thesis,
        "thesis_claim_ids": thesis_claim_ids,
        "claims": claims,
        "title_candidates": titles,
    }
