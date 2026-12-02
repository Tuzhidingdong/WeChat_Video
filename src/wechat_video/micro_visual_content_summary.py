"""BAT 3 content-only artifact writer and evidence QA.

This module stores scientific claims and title candidates only. It has no
narration, speech-unit, subtitle, pause, TTS, WordBoundary, or reading-video
contract. Flow's instrumental soundtrack is configured separately in its prompt.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from . import article_source, channels_uploader as cu

SUMMARY_TYPE = "micro_visual_content_only"
CONTENT_TYPE = "micro_visual_content"
MANIFEST_NAME = "article_summary_manifest.json"
QA_NAME = "content_qa_report.json"


class MicroVisualContentSummaryError(RuntimeError):
    """Fail closed on source identity or evidence-integrity problems."""


def _sha256_file(path: Path) -> str:
    return cu._sha256(path)


def _validate_micro_visual_content_contract(
    package: dict[str, Any],
    summary: dict[str, Any],
) -> None:
    article = package.get("article")
    if not isinstance(article, dict):
        raise article_source.ArticleSourceError("Article package metadata is missing.")
    article_id = str(article.get("article_id") or "")
    source_sha = str(package.get("markdown_sha256") or "")
    allowed_fields = {
        "schema_version", "content_type", "article_id", "source_article_sha256",
        "core_thesis", "thesis_claim_ids", "claims", "title_candidates",
    }
    extra_fields = set(summary) - allowed_fields
    if extra_fields:
        raise article_source.ArticleSourceError(
            f"BAT 3 content brief contains unsupported fields: {sorted(extra_fields)}"
        )
    if summary.get("schema_version") != 2:
        raise article_source.ArticleSourceError("BAT 3 summary schema_version must be 2.")
    if str(summary.get("content_type") or "") != CONTENT_TYPE:
        raise article_source.ArticleSourceError("summary is not a BAT 3 micro-visual content brief.")
    if str(summary.get("article_id") or "") != article_id:
        raise article_source.ArticleSourceError("summary article_id does not match article.json.")
    if str(summary.get("source_article_sha256") or "").casefold() != source_sha.casefold():
        raise article_source.ArticleSourceError("summary source SHA does not match article.md.")

    claims = summary.get("claims")
    if not isinstance(claims, list) or not 1 <= len(claims) <= 12:
        raise article_source.ArticleSourceError("Content brief must contain 1-12 evidence-linked claims.")
    source_text = article_source._normalize_source_text(str(package.get("markdown") or ""))
    claim_map: dict[str, dict[str, str]] = {}
    for index, claim in enumerate(claims):
        if not isinstance(claim, dict):
            raise article_source.ArticleSourceError(f"Claim {index} must be an object.")
        claim_id = str(claim.get("claim_id") or "").strip()
        statement = str(claim.get("statement") or "").strip()
        excerpt = str(claim.get("source_excerpt") or "").strip()
        if (
            not re.fullmatch(r"[A-Za-z0-9_-]{1,24}", claim_id)
            or claim_id in claim_map
            or not statement
            or len(excerpt) < 8
        ):
            raise article_source.ArticleSourceError(
                f"Claim {index} needs a safe unique ID, statement, and source excerpt."
            )
        if article_source._normalize_source_text(excerpt) not in source_text:
            raise article_source.ArticleSourceError(
                f"Claim {claim_id} source excerpt is not an exact excerpt from article.md."
            )
        claim_map[claim_id] = {"statement": statement, "source_excerpt": excerpt}

    core_thesis = str(summary.get("core_thesis") or "").strip()
    thesis_claim_ids = summary.get("thesis_claim_ids")
    if not core_thesis or not isinstance(thesis_claim_ids, list) or not thesis_claim_ids:
        raise article_source.ArticleSourceError("core_thesis and thesis_claim_ids are required.")
    if not set(str(value) for value in thesis_claim_ids).issubset(claim_map):
        raise article_source.ArticleSourceError("core_thesis references unknown claims.")

    titles = summary.get("title_candidates")
    if not isinstance(titles, list) or not 1 <= len(titles) <= 5:
        raise article_source.ArticleSourceError("Content brief must contain 1-5 title candidates.")
    title_ids: set[str] = set()
    title_texts: set[str] = set()
    for index, item in enumerate(titles):
        if not isinstance(item, dict):
            raise article_source.ArticleSourceError(f"title_candidates[{index}] must be an object.")
        title_id = str(item.get("title_id") or "").strip()
        title = str(item.get("title") or "").strip()
        refs = [str(value) for value in (item.get("claim_ids") or [])]
        if (
            not re.fullmatch(r"[A-Za-z0-9_-]{1,24}", title_id)
            or title_id in title_ids
            or not 6 <= sum(1 for ch in title if 0x3400 <= ord(ch) <= 0x4dbf or 0x4e00 <= ord(ch) <= 0x9fff) <= 16
            or len(title) > 16
            or any(ch.isspace() for ch in title)
            or title in title_texts
            or not refs
            or not set(refs).issubset(claim_map)
        ):
            raise article_source.ArticleSourceError(
                f"title_candidates[{index}] requires a unique 6-16 character title and valid claim links."
            )
        title_ids.add(title_id)
        title_texts.add(title)


def validate_content_summary(
    package: dict[str, Any],
    summary: dict[str, Any],
    *,
    run_id: str | None = None,
    source_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate only BAT 3's source-backed research content and draft titles."""
    checks: list[dict[str, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"check": name, "status": "PASS" if ok else "FAIL", "detail": detail})

    article = package.get("article") if isinstance(package, dict) else {}
    article = article if isinstance(article, dict) else {}
    article_id = str(article.get("article_id") or "")
    source_sha = str(package.get("markdown_sha256") or "")
    check("article_id_matches_source", article_id == str(summary.get("article_id") or ""))
    check("source_article_sha256_matches", source_sha.casefold()
          == str(summary.get("source_article_sha256") or "").casefold())

    try:
        _validate_micro_visual_content_contract(package, summary)
        check("micro_visual_content_contract", True)
    except Exception as exc:  # noqa: BLE001
        check("micro_visual_content_contract", False, f"{type(exc).__name__}: {exc}")

    claims = summary.get("claims")
    claims_ok = isinstance(claims, list) and bool(claims)
    check("claims_complete", claims_ok,
          "" if claims_ok else "claims are missing or malformed")

    titles = summary.get("title_candidates")
    titles_ok = isinstance(titles, list) and bool(titles)
    check("title_candidates_complete", titles_ok,
          "" if titles_ok else "title_candidates are missing or malformed")

    normalized_article = article_source._normalize_source_text(
        str(package.get("markdown") or "")
    )
    excerpts_ok = bool(claims) and all(
        isinstance(item, dict)
        and len(str(item.get("source_excerpt") or "").strip()) >= 8
        and article_source._normalize_source_text(
            str(item.get("source_excerpt") or "").strip()
        ) in normalized_article
        for item in claims
    )
    check(
        "claims_have_source_excerpts",
        excerpts_ok,
        "" if excerpts_ok else "one or more claim excerpts are missing or not exact source substrings",
    )

    if source_metadata is not None:
        source_run = str(source_metadata.get("run_id") or "")
        check("source_run_id_binding", bool(source_run),
              "" if source_run else "source run_id is unavailable")
        slot1 = Path(str(source_metadata.get("slot1_path") or ""))
        expected_slot_sha = str(source_metadata.get("slot1_sha256") or "")
        check(
            "source_slot1_sha256_binding",
            slot1.is_file() and bool(expected_slot_sha)
            and _sha256_file(slot1).casefold() == expected_slot_sha.casefold(),
            "" if slot1.is_file() else "source slot1 is missing",
        )

    failed = [item for item in checks if item["status"] != "PASS"]
    return {
        "schema_version": 2,
        "summary_type": SUMMARY_TYPE,
        "status": "PASS" if not failed else "FAIL",
        "article_id": article_id,
        "source_article_sha256": source_sha,
        "run_id": run_id,
        "source_run_id": str((source_metadata or {}).get("run_id") or "") or None,
        "source_article_sha256_matched": source_sha.casefold()
        == str(summary.get("source_article_sha256") or "").casefold(),
        "claims_excerpt_verified": excerpts_ok,
        "claims_complete": claims_ok,
        "title_candidates_complete": titles_ok,
        "checks": checks,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def generate_content_only_summary(
    project_root: Path,
    *,
    article_dir: Path,
    summary_path: Path,
    output_root: Path,
    run_id: str | None = None,
    source_metadata: dict[str, Any] | None = None,
    planner_session_id: str | None = None,
    deps: dict[str, Any] | None = None,
) -> Path:
    """Persist a fresh, evidence-backed BAT 3 research-content brief."""
    root = project_root.resolve()
    overrides = dict(deps or {})
    load_package = overrides.get("load_package", article_source.load_article_package)
    article_dir = article_dir.resolve()
    summary_path = summary_path.resolve()
    package = load_package(article_dir)
    try:
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MicroVisualContentSummaryError(f"cannot read planner content brief: {exc}") from exc
    if not isinstance(summary, dict):
        raise MicroVisualContentSummaryError("planner content brief must be a JSON object")

    qa = validate_content_summary(
        package, summary, run_id=run_id, source_metadata=source_metadata
    )
    if qa["status"] != "PASS":
        failed_checks = [item for item in qa["checks"] if item["status"] != "PASS"]
        failed = ", ".join(item["check"] for item in failed_checks)
        details = "; ".join(
            f"{item['check']}: {item['detail']}"
            for item in failed_checks if str(item.get("detail") or "").strip()
        )
        suffix = f"; {details}" if details else ""
        raise MicroVisualContentSummaryError(f"content QA failed: {failed}{suffix}")

    output_base = (output_root if output_root.is_absolute() else root / output_root).resolve()
    article_id = str(package["article"]["article_id"])
    if output_base.is_dir():
        for manifest_path in output_base.glob(f"*/{MANIFEST_NAME}"):
            try:
                existing = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if (
                str(existing.get("article_id") or "") == article_id
                and str(existing.get("summary_type") or "") == SUMMARY_TYPE
            ):
                raise MicroVisualContentSummaryError(
                    f"content brief already exists for article {article_id}: {manifest_path.parent}"
                )

    stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S_%f")
    safe_id = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in article_id)[:48]
    run_dir = output_base / f"{stamp}_{safe_id}_micro_visual_content"
    run_dir.mkdir(parents=True, exist_ok=False)
    (run_dir / "summary.json").write_bytes(summary_path.read_bytes())

    manifest = {
        "schema_version": 2,
        "content_type": CONTENT_TYPE,
        "summary_type": SUMMARY_TYPE,
        "article_id": article_id,
        "article_title": str(package["article"].get("title") or ""),
        "source_article_sha256": str(package.get("markdown_sha256") or ""),
        "summary_sha256": _sha256_file(run_dir / "summary.json"),
        "claim_count": len(summary.get("claims") or []),
        "title_candidate_count": len(summary.get("title_candidates") or []),
        "run_id": run_id,
        "source_run_id": str((source_metadata or {}).get("run_id") or "") or None,
        "source_slot1_path": str((source_metadata or {}).get("slot1_path") or "") or None,
        "source_slot1_sha256": str((source_metadata or {}).get("slot1_sha256") or "") or None,
        "planner_session_id": planner_session_id,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    cu._write_json_atomic(run_dir / MANIFEST_NAME, manifest)
    cu._write_json_atomic(run_dir / QA_NAME, qa)
    return run_dir


def verify_run_binding(
    summary_run_dir: Path,
    *,
    run_id: str,
    article_id: str,
    source_article_sha256: str,
) -> dict[str, Any]:
    """Verify that this content brief belongs to this exact upstream run."""
    run_dir = Path(summary_run_dir).resolve()
    manifest_path = run_dir / MANIFEST_NAME
    if not manifest_path.is_file():
        raise MicroVisualContentSummaryError(f"missing {MANIFEST_NAME} in {run_dir}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if str(manifest.get("summary_type") or "") != SUMMARY_TYPE:
        raise MicroVisualContentSummaryError("summary is not a BAT 3 scientific content brief")
    if str(manifest.get("content_type") or "") != CONTENT_TYPE:
        raise MicroVisualContentSummaryError("summary content_type is not micro_visual_content")
    if str(manifest.get("run_id") or "") != str(run_id):
        raise MicroVisualContentSummaryError("run_id mismatch")
    if str(manifest.get("article_id") or "") != str(article_id):
        raise MicroVisualContentSummaryError("article_id mismatch")
    if str(manifest.get("source_article_sha256") or "").casefold() != str(source_article_sha256).casefold():
        raise MicroVisualContentSummaryError("source SHA mismatch")
    summary_path = run_dir / "summary.json"
    if not summary_path.is_file() or _sha256_file(summary_path).casefold() != str(
        manifest.get("summary_sha256") or ""
    ).casefold():
        raise MicroVisualContentSummaryError("summary SHA mismatch")
    qa = json.loads((run_dir / QA_NAME).read_text(encoding="utf-8"))
    if str(qa.get("status") or "") != "PASS" or str(qa.get("run_id") or "") != str(run_id):
        raise MicroVisualContentSummaryError("content QA did not pass for this run")
    return manifest
