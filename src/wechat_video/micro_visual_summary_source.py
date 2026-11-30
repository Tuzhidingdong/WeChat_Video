"""Read-only adapter for BAT 3 scientific content briefs and title candidates."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

SUMMARY_TYPE = "micro_visual_content_only"
CONTENT_TYPE = "micro_visual_content"
SKIPPED_NO_ELIGIBLE_SUMMARY = "SKIPPED_NO_ELIGIBLE_SUMMARY"
SKIPPED_NO_VISUALLY_SUITABLE_TITLE = "SKIPPED_NO_VISUALLY_SUITABLE_TITLE"

_VISUAL_HINTS = (
    "颗粒", "液滴", "薄膜", "表面", "孔隙", "介孔", "界面", "乳", "胶束", "铺展",
    "沉积", "聚集", "组装", "液体", "通道", "形貌", "纳米片", "膜", "多相", "接触",
)
_ABSTRACT_HINTS = ("总之", "综上", "研究表明", "本文提出", "理论计算表明")


class MicroVisualSourceError(ValueError):
    """Raised when a BAT 3 content brief cannot be used."""


def _text(value: Any) -> str:
    return str(value or "").strip()


def title_key(article_id: str, sha256: str, title: str) -> str:
    return hashlib.sha256(
        f"{article_id}|{sha256}|{title}".encode("utf-8")
    ).hexdigest()


def _load_required(path: Path, label: str) -> dict[str, Any]:
    if not path.is_file():
        raise MicroVisualSourceError(f"missing {label}: {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MicroVisualSourceError(f"cannot read {label}: {exc}") from exc
    if not isinstance(value, dict):
        raise MicroVisualSourceError(f"{label} must be a JSON object")
    return value


def _evidence_index(summary: dict[str, Any]) -> dict[str, dict[str, str]]:
    claims = summary.get("claims")
    if not isinstance(claims, list) or not claims:
        raise MicroVisualSourceError("content brief has no claims")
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
    if _text(manifest.get("content_type")) != CONTENT_TYPE:
        return False
    if _text(manifest.get("summary_type")) != SUMMARY_TYPE:
        return False
    if int(summary.get("schema_version") or 0) != 2:
        return False
    if _text(content_qa.get("status")) != "PASS":
        return False
    if content_qa.get("source_article_sha256_matched") is not True:
        return False
    article_id = _text(manifest.get("article_id"))
    if not article_id or article_id != _text(summary.get("article_id")):
        return False
    sha = _text(manifest.get("source_article_sha256"))
    if not sha or sha.casefold() != _text(summary.get("source_article_sha256")).casefold():
        return False
    if not _text(manifest.get("summary_sha256")):
        return False
    try:
        _evidence_index(summary)
    except MicroVisualSourceError:
        return False
    titles = summary.get("title_candidates")
    if not isinstance(titles, list) or not titles:
        return False
    return True


def find_candidate_summaries(
    project_root: Path,
    *,
    input_root: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Scan only fresh BAT 3 content briefs; BAT 2 reading summaries are excluded."""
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
            summary_path = run_dir / "summary.json"
            summary = _load_required(summary_path, "summary.json")
            content_qa = _load_required(run_dir / "content_qa_report.json", "content_qa_report.json")
            if not _is_eligible(manifest, summary, content_qa):
                continue
            digest = hashlib.sha256(summary_path.read_bytes()).hexdigest()
            if digest.casefold() != _text(manifest.get("summary_sha256")).casefold():
                continue
            candidates.append({
                "run_dir": str(run_dir),
                "manifest_path": str(manifest_path),
                "article_id": _text(manifest["article_id"]),
                "source_article_sha256": _text(manifest["source_article_sha256"]),
                "core_thesis": _text(summary.get("core_thesis")),
                "article_title": _text(manifest.get("article_title")),
                "summary": summary,
                "claim_index": _evidence_index(summary),
                "content_qa": content_qa,
            })
        except (OSError, MicroVisualSourceError, ValueError):
            continue
    return candidates


def resolve_draft_title(
    evidence: dict[str, Any],
    summary: dict[str, Any],
) -> tuple[str | None, str | None]:
    """Resolve the already-reviewed independent title candidate for Channels."""
    selected = _text(evidence.get("draft_title") or evidence.get("selected_title"))
    if 6 <= len(selected) <= 16:
        return selected, _text(evidence.get("selected_title_source")) or "title_candidate"
    for item in summary.get("title_candidates") or []:
        if isinstance(item, dict):
            title = _text(item.get("title"))
            if 6 <= len(title) <= 16:
                return title, f"title_candidates:{_text(item.get('title_id'))}"
    return None, None


def _title_score(candidate: dict[str, Any], title: str, claim_ids: list[str]) -> tuple[int, int]:
    claims = candidate["claim_index"]
    evidence_text = " ".join(claims[cid]["statement"] for cid in claim_ids if cid in claims)
    visual = sum(1 for word in _VISUAL_HINTS if word in title or word in evidence_text)
    abstract = sum(1 for word in _ABSTRACT_HINTS if title.startswith(word))
    return (visual * 2 - abstract, len(title))


def select_title(
    candidate: dict[str, Any],
    *,
    used_keys: set[str] | None = None,
) -> dict[str, Any] | None:
    """Choose a 6–16 character title candidate and bind it to source claims."""
    used_keys = used_keys or set()
    options: list[tuple[tuple[int, int], dict[str, Any]]] = []
    seen: set[str] = set()
    for item in candidate["summary"].get("title_candidates") or []:
        if not isinstance(item, dict):
            continue
        title = _text(item.get("title"))
        title_id = _text(item.get("title_id"))
        claim_ids = [_text(value) for value in (item.get("claim_ids") or [])]
        if (
            not title_id or title in seen or not 6 <= len(title) <= 16
            or not claim_ids or not set(claim_ids).issubset(candidate["claim_index"])
        ):
            continue
        seen.add(title)
        key = title_key(candidate["article_id"], candidate["source_article_sha256"], title)
        if key in used_keys:
            continue
        evidence = [
            {"claim_id": cid, "source_excerpt": candidate["claim_index"][cid]["source_excerpt"]}
            for cid in claim_ids
        ]
        options.append((_title_score(candidate, title, claim_ids), {
            "article_id": candidate["article_id"],
            "source_article_sha256": candidate["source_article_sha256"],
            "title_candidate_id": title_id,
            "selected_title": title,
            "draft_title": title,
            "selected_title_sha256": key,
            "draft_title_sha256": key,
            "selected_title_source": f"title_candidates:{title_id}",
            "claim_ids": claim_ids,
            "source_excerpt_references": evidence,
            "source_excerpt": evidence[0]["source_excerpt"],
            "core_thesis": candidate["core_thesis"],
            "article_title": candidate["article_title"],
        }))
    if not options:
        return None
    options.sort(key=lambda item: (-item[0][0], item[0][1], item[1]["selected_title"]))
    return options[0][1]
