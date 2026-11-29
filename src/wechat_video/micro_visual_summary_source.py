"""Read-only Article Summary input adapter for the micro-visual pipeline.

This module never reads the original paper, PDF, SI, or re-runs the planner.
It only reads existing Article Summary outputs and binds a summary sentence to
the claim evidence that is already recorded there.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from .article_source import _read_json
from .planner_output_schema import _CJK_RE

SKIPPED_NO_ELIGIBLE_SUMMARY = "SKIPPED_NO_ELIGIBLE_SUMMARY"
SKIPPED_NO_VISUALLY_SUITABLE_SENTENCE = "SKIPPED_NO_VISUALLY_SUITABLE_SENTENCE"

_VISUAL_HINTS = (
    "颗粒", "液滴", "薄膜", "表面", "孔隙", "介孔", "界面", "乳", "胶束", "铺展",
    "沉积", "聚集", "组装", "液体", "通道", "形貌", "纳米片", "膜", "多相", "接触",
)
_ABSTRACT_HINTS = ("总之", "综上", "研究表明", "本文提出", "理论计算表明")


class MicroVisualSourceError(ValueError):
    """Raised when an Article Summary cannot be used as micro-visual input."""


def _text(value: Any) -> str:
    return str(value or "").strip()


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def han_count(value: str) -> int:
    """Count Chinese Han characters; punctuation, digits and Latin are excluded."""
    return len(_CJK_RE.findall(value))


def _load_required(path: Path, label: str) -> dict[str, Any]:
    if not path.is_file():
        raise MicroVisualSourceError(f"missing {label}: {path}")
    try:
        value = _read_json(path)
    except Exception as exc:  # noqa: BLE001 - fail closed on any malformed input
        raise MicroVisualSourceError(f"cannot read {label}: {exc}") from exc
    return value


def _evidence_index(summary: dict[str, Any]) -> dict[str, dict[str, str]]:
    claims = summary.get("claims")
    if not isinstance(claims, list) or not claims:
        raise MicroVisualSourceError("summary has no claims")
    index: dict[str, dict[str, str]] = {}
    for claim in claims:
        if not isinstance(claim, dict):
            raise MicroVisualSourceError("claim is not an object")
        claim_id = _text(claim.get("claim_id"))
        statement = _text(claim.get("statement"))
        excerpt = _text(claim.get("source_excerpt"))
        if not claim_id or claim_id in index or not statement or not excerpt:
            raise MicroVisualSourceError(f"invalid claim {claim_id!r}")
        index[claim_id] = {"statement": statement, "source_excerpt": excerpt}
    return index


def _is_eligible(
    manifest: dict[str, Any],
    summary: dict[str, Any],
    content_qa: dict[str, Any],
) -> bool:
    if _text(content_qa.get("status")) != "PASS":
        return False
    if content_qa.get("source_article_sha256_matched") is not True:
        return False
    if _text(manifest.get("content_type")) != "article_summary":
        return False
    article_id = _text(manifest.get("article_id"))
    if not article_id or article_id != _text(summary.get("article_id")):
        return False
    sha = _text(manifest.get("source_article_sha256"))
    if not sha or sha.casefold() != _text(summary.get("source_article_sha256")).casefold():
        return False
    try:
        _evidence_index(summary)
    except MicroVisualSourceError:
        return False
    units = summary.get("speech_units")
    return isinstance(units, list) and bool(units)


def find_candidate_summaries(
    project_root: Path,
    *,
    input_root: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Scan existing runs one level deep, mirroring _existing_article_ids().

    ``input_root`` may point to another workspace's outputs directory and is
    used read-only; pipeline outputs still go under the local project root.
    """
    outputs = (
        Path(input_root).resolve()
        if input_root is not None
        else project_root.resolve() / "outputs"
    )
    candidates: list[dict[str, Any]] = []
    if not outputs.is_dir():
        return candidates
    for manifest_path in sorted(outputs.glob("*/article_summary_manifest.json")):
        run_dir = manifest_path.parent
        try:
            manifest = _load_required(manifest_path, "article_summary_manifest.json")
            summary = _load_required(run_dir / "summary.json", "summary.json")
            content_qa = _load_required(
                run_dir / "content_qa_report.json", "content_qa_report.json"
            )
            if not _is_eligible(manifest, summary, content_qa):
                continue
        except MicroVisualSourceError:
            continue
        candidates.append({
            "run_dir": str(run_dir),
            "manifest_path": str(manifest_path),
            "article_id": _text(manifest["article_id"]),
            "source_article_sha256": _text(manifest["source_article_sha256"]),
            "summary_title": _text(summary.get("summary_title")),
            "channels_title": _text(summary.get("channels_title")),
            "core_thesis": _text(summary.get("core_thesis")),
            "article_title": _text(manifest.get("article_title")),
            "summary": summary,
            "claim_index": _evidence_index(summary),
            "content_qa": content_qa,
        })
    return candidates


def sentence_key(article_id: str, sha256: str, sentence: str) -> str:
    return hashlib.sha256(
        f"{article_id}|{sha256}|{sentence}".encode("utf-8")
    ).hexdigest()


def resolve_draft_title(
    evidence: dict[str, Any], summary: dict[str, Any]
) -> tuple[str | None, str | None]:
    """Resolve a 6-16 character Channels title before any Flow submission.

    The selected scientific sentence remains the visual/evidence source. When
    it is too long for the Channels short-title field, use only the frozen
    summary's own channels_title/summary_title; never invent or rewrite text.
    """
    selected = _text(evidence.get("draft_title") or evidence.get("selected_sentence"))
    if 6 <= len(selected) <= 16:
        return selected, "selected_summary_sentence"
    for field in ("channels_title", "summary_title"):
        candidate = _text(summary.get(field))
        if 6 <= len(candidate) <= 16:
            return candidate, field
    return None, None


def _claim_ids_for_sentence(candidate: dict[str, Any], sentence: str) -> list[str]:
    """Resolve claim IDs from the speech unit that contains this exact sentence."""
    summary = candidate["summary"]
    claim_index = candidate["claim_index"]
    for unit in summary.get("speech_units") or []:
        if not isinstance(unit, dict):
            continue
        if _text(unit.get("spoken_text")) != sentence:
            continue
        refs = [_text(x) for x in (unit.get("claim_ids") or [])]
        if refs and all(ref in claim_index for ref in refs):
            return refs
    return []


def _score(candidate: dict[str, Any], sentence: str) -> tuple[int, int]:
    han = han_count(sentence)
    visual = sum(1 for word in _VISUAL_HINTS if word in sentence)
    abstract = sum(1 for word in _ABSTRACT_HINTS if sentence.startswith(word))
    length_bonus = 2 if 12 <= han <= 28 else 0
    return (visual * 2 + length_bonus - abstract, han)


def select_sentence(
    candidate: dict[str, Any],
    *,
    used_keys: set[str] | None = None,
) -> dict[str, Any] | None:
    """Pick one complete sentence from an existing summary and bind its evidence."""
    used_keys = used_keys or set()
    options: list[tuple[tuple[int, int], str, list[str], str]] = []
    seen: set[str] = set()

    fields: list[tuple[str, str]] = []
    for index, unit in enumerate(candidate["summary"].get("speech_units") or []):
        if isinstance(unit, dict):
            fields.append((_text(unit.get("spoken_text")), f"speech_units[{index}].spoken_text"))
    fields.append((_text(candidate["summary"].get("core_thesis")), "core_thesis"))

    for sentence, source_field in fields:
        if not sentence or sentence in seen:
            continue
        seen.add(sentence)
        key = sentence_key(
            candidate["article_id"], candidate["source_article_sha256"], sentence
        )
        if key in used_keys:
            continue
        claim_ids = _claim_ids_for_sentence(candidate, sentence)
        if not claim_ids:
            continue
        options.append((_score(candidate, sentence), sentence, claim_ids, source_field))

    if not options:
        return None
    options.sort(key=lambda item: (-item[0][0], item[0][1], item[1]))
    _, sentence, claim_ids, source_field = options[0]
    evidence = [
        {"claim_id": claim_id, "source_excerpt": candidate["claim_index"][claim_id]["source_excerpt"]}
        for claim_id in claim_ids
    ]
    return {
        "article_id": candidate["article_id"],
        "source_article_sha256": candidate["source_article_sha256"],
        "selected_sentence": sentence,
        "draft_title": sentence,
        "draft_title_sha256": sentence_key(
            candidate["article_id"], candidate["source_article_sha256"], sentence
        ),
        "selected_title_sha256": sentence_key(
            candidate["article_id"], candidate["source_article_sha256"], sentence
        ),
        "selected_text_source": source_field,
        "selected_sentence_sha256": sentence_key(
            candidate["article_id"], candidate["source_article_sha256"], sentence
        ),
        "han_characters": han_count(sentence),
        "claim_ids": claim_ids,
        "source_excerpt_references": evidence,
        "source_excerpt": evidence[0]["source_excerpt"],
        "summary_title": candidate["summary_title"],
        "channels_title": candidate["channels_title"],
        "core_thesis": candidate["core_thesis"],
        "article_title": candidate["article_title"],
    }
