"""Adapter for BAT 3's evidence-only scientific content brief."""
from __future__ import annotations

from typing import Any

from .micro_visual_planner_schema import MicroVisualPlannerError
from .source_paragraphs import extract_source_excerpt


def adapt_micro_visual_content(
    validated: dict[str, Any],
    *,
    package: dict[str, Any],
    paragraphs: list[dict[str, Any]],
) -> dict[str, Any]:
    """Attach exact source excerpts and program-owned article identity."""
    article = package.get("article")
    if not isinstance(article, dict):
        raise MicroVisualPlannerError("Article package metadata is missing.")
    article_id = str(article.get("article_id") or "")
    article_sha = str(package.get("markdown_sha256") or "")
    markdown = str(package.get("markdown") or "")
    if not article_id or not article_sha:
        raise MicroVisualPlannerError("Article identity and source SHA are required.")

    claims: list[dict[str, str]] = []
    for item in validated["claims"]:
        excerpt = extract_source_excerpt(paragraphs, item["source_ref"]["paragraph_index"])
        if not excerpt or excerpt not in markdown:
            raise MicroVisualPlannerError(
                f"{item['claim_id']} source paragraph is not an exact excerpt from article.md."
            )
        claims.append({
            "claim_id": str(item["claim_id"]),
            "statement": str(item["statement"]),
            "source_excerpt": excerpt,
        })

    return {
        "schema_version": 2,
        "content_type": "micro_visual_content",
        "article_id": article_id,
        "source_article_sha256": article_sha,
        "core_thesis": str(validated["core_thesis"]),
        "thesis_claim_ids": list(validated["thesis_claim_ids"]),
        "claims": claims,
        "title_candidates": [
            {
                "title_id": str(item["title_id"]),
                "title": str(item["title"]),
                "claim_ids": list(item["claim_ids"]),
            }
            for item in validated["title_candidates"]
        ],
    }
