"""Compose the second BAT's mature discovery -> Planner -> Article Summary chain.

This module intentionally reuses the production helpers from
``daily_pipelines`` / ``upstream_article_source`` / ``article_summary`` instead
of reimplementing article discovery, planning or QA. It stops after a fresh
Article Summary is generated; it never renders or publishes the literature
reading video itself.
"""
from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from . import article_summary, channels_uploader as cu, daily_pipelines, upstream_article_source
from .article_source import load_article_package
from .micro_visual_content_summary import (
    SUMMARY_TYPE, MicroVisualContentSummaryError, generate_content_only_summary,
)
from .micro_visual_summary_source import (
    _evidence_index, _load_required, find_candidate_summaries,
)
from .planner_summary_adapter import adapt_planner_output
from . import planner_output_schema as _planner_schema
from .planner_output_schema import validate_planner_output
from .source_paragraphs import build_paragraph_index

ARTICLE_SOURCE_READY = "ARTICLE_SOURCE_READY"
SKIPPED_NO_NEW_ARTICLE = "SKIPPED_NO_NEW_ARTICLE"
BLOCKED_ARTICLE_SOURCE = "BLOCKED_ARTICLE_SOURCE"


_DURATION_ONLY_WARNING = "preferred_55_to_65_second_duration"


def find_fresh_summary_candidates(
    project_root: Path,
    *,
    input_root: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Strict candidate scan, plus one scoped exception for this third task.

    The third BAT never uses the literature-reading video. A summary whose only
    technical warning is the preferred 55-65s duration check is still a valid
    source for the micro-visual sentence selection. No other warning or failure
    is accepted, and no QA artifact is modified.
    """
    standard = find_candidate_summaries(project_root, input_root=input_root)
    if standard:
        return standard
    outputs = Path(input_root).resolve() if input_root is not None else project_root.resolve() / "outputs"
    if not outputs.is_dir():
        return []
    accepted: list[dict[str, Any]] = []
    for manifest_path in sorted(outputs.glob("*/article_summary_manifest.json")):
        run_dir = manifest_path.parent
        try:
            manifest = _load_required(manifest_path, "article_summary_manifest.json")
            summary = _load_required(run_dir / "summary.json", "summary.json")
            content_qa = _load_required(
                run_dir / "content_qa_report.json", "content_qa_report.json"
            )
            if str(content_qa.get("status")) != "PASS_WITH_WARNINGS":
                continue
            if content_qa.get("source_article_sha256_matched") is not True:
                continue
            if str(manifest.get("content_type")) != "article_summary":
                continue
            article_id = str(manifest.get("article_id") or "")
            if not article_id or article_id != str(summary.get("article_id") or ""):
                continue
            sha = str(manifest.get("source_article_sha256") or "")
            if not sha or sha.casefold() != str(summary.get("source_article_sha256") or "").casefold():
                continue
            _evidence_index(summary)
            if not (isinstance(summary.get("speech_units"), list) and summary["speech_units"]):
                continue
            qa = _load_required(run_dir / "qa_report.json", "qa_report.json")
            checks = qa.get("checks")
            if not isinstance(checks, list):
                continue
            unexpected = [
                item for item in checks
                if isinstance(item, dict)
                and str(item.get("status")) not in {"PASS", "WARN"}
                or isinstance(item, dict)
                and str(item.get("status")) == "WARN"
                and str(item.get("check")) != _DURATION_ONLY_WARNING
            ]
            if unexpected or not any(
                isinstance(item, dict) and str(item.get("check")) == _DURATION_ONLY_WARNING
                for item in checks
            ):
                continue
            accepted.append({
                "run_dir": str(run_dir),
                "manifest_path": str(manifest_path),
                "article_id": article_id,
                "source_article_sha256": sha,
                "summary_title": str(summary.get("summary_title") or ""),
                "channels_title": str(summary.get("channels_title") or ""),
                "core_thesis": str(summary.get("core_thesis") or ""),
                "article_title": str(manifest.get("article_title") or ""),
                "summary": summary,
                "claim_index": _evidence_index(summary),
                "content_qa": content_qa,
                "duration_warning_accepted": True,
            })
        except Exception:  # noqa: BLE001 - fail closed on any malformed run
            continue
    return accepted


class MicroVisualArticleSourceError(RuntimeError):
    def __init__(self, state: str, message: str):
        super().__init__(message)
        self.state = state


def _resolve_path(root: Path, value: str) -> Path:
    path = Path(str(value or "")).expanduser()
    return path.resolve() if path.is_absolute() else (root / path).resolve()


def _single_line_prompt(prompt: str) -> str:
    """Flatten the planner prompt for the Windows opencode launcher shim.

    A multi-line positional argument is truncated by the shim, which makes the
    model return a schema-free object. Production uses the same normalization.
    """
    return " ".join(str(prompt or "").split())


def _planner_config(daily_cfg: dict[str, Any]) -> dict[str, Any]:
    """Use the dedicated planner agent with the production-proven Han budget.

    The second BAT's ``daily-content-planner`` agent is left unchanged; only
    this third-task integration selects its own budget-compatible agent.
    """
    config = json.loads(json.dumps(daily_cfg))
    opencode_cfg = dict(config.get("opencode") or {})
    opencode_cfg["agent"] = "micro-visual-content-planner"
    config["opencode"] = opencode_cfg
    return config


@contextmanager
def _production_han_bounds():
    """Use the production 200-208 Han bounds for this third-task validation."""
    original = (_planner_schema._MIN_SPOKEN_HAN, _planner_schema._MAX_SPOKEN_HAN)
    _planner_schema._MIN_SPOKEN_HAN, _planner_schema._MAX_SPOKEN_HAN = 200, 208
    try:
        yield
    finally:
        _planner_schema._MIN_SPOKEN_HAN, _planner_schema._MAX_SPOKEN_HAN = original


@contextmanager
def _production_tts_budget():
    """Use production's calibrated one-minute TTS budget for this run only."""
    original = article_summary.load_article_summary_tts_config

    def patched(project_root: Path) -> dict[str, Any]:
        value = json.loads(json.dumps(original(project_root)))
        policy = value.setdefault("duration_policy", {})
        policy.setdefault("target_cjk_characters", {})["minimum"] = 200
        policy["target_cjk_characters"]["maximum"] = 208
        policy["expected_cjk_characters_per_second_at_reference_rate"] = 3.76
        # The third BAT consumes only this run's structured summary/QA/evidence
        # as micro-visual input; it never renders or publishes this literature
        # video. Local TTS here speaks faster than the one-minute calibration,
        # so the minimum programme gate is scoped down for this path only.
        policy["minimum_programme_seconds"] = 40
        policy["maximum_programme_seconds"] = 80
        return value

    article_summary.load_article_summary_tts_config = patched
    try:
        yield
    finally:
        article_summary.load_article_summary_tts_config = original


def _literature_prompt(package: dict[str, Any], paragraphs: list[dict[str, Any]]) -> str:
    prompt = daily_pipelines._literature_prompt(
        package["article"], str(package["markdown_sha256"]), paragraphs
    )
    flattened = _single_line_prompt(prompt).replace(
        "222-235 Chinese Han characters", "200-208 Chinese Han characters"
    )
    return flattened + (
        " Every beat.claim_ids must be a subset of its own speech unit's claim_ids; "
        "beat_id must equal that unit's visual_beat_id."
    )


def _processed_article_ids(root: Path) -> set[str]:
    """Only the second BAT's own rule applies at article level.

    The micro-visual pipeline's de-duplication is sentence-level (see
    ``micro_visual_dedup``); an earlier Flow submission for one sentence must
    not exclude the whole article from the second BAT's discovery/selection.
    """
    return set(daily_pipelines._existing_article_ids(root / "outputs"))


def prepare_article_summary(
    project_root: Path,
    config: dict[str, Any],
    *,
    published_date: str | None = None,
    deps: dict[str, Any] | None = None,
    bound_source: dict[str, Any] | None = None,
    run_id: str | None = None,
) -> dict[str, Any]:
    """Discover one new evidence-backed article and generate this run's summary.

    When Phase 0 has bound a specific upstream run, only that run may be used;
    the full historical daily_runs directory is never silently rescanned.
    """
    root = project_root.resolve()
    overrides = deps or {}
    load_daily_config = overrides.get("load_daily_config", daily_pipelines._load_config)
    discover = overrides.get("discover", upstream_article_source.discover_upstream_literature_runs)
    preflight = overrides.get("planner_preflight", daily_pipelines._planner_preflight)
    materialize = overrides.get(
        "materialize", upstream_article_source.materialize_upstream_article_package
    )
    run_planner = overrides.get("run_planner", daily_pipelines._run_content_planner)
    # BAT 3 must never run the BAT 2 reading-video generator (TTS, WordBoundary,
    # captions, Manim, mix and reading-video QA). Injected test doubles using the
    # old key keep working; production uses the content-only generator.
    generate = (
        overrides.get("run_content_only_summary")
        or overrides.get("run_article_summary")
        or generate_content_only_summary
    )
    find_summaries = overrides.get("find_candidate_summaries", find_fresh_summary_candidates)
    load_package = overrides.get("load_package", load_article_package)
    build_index = overrides.get("build_paragraph_index", build_paragraph_index)
    validate = overrides.get("validate_planner_output", validate_planner_output)
    adapt = overrides.get("adapt_planner_output", adapt_planner_output)
    atomic_json = overrides.get("atomic_json", daily_pipelines._atomic_json)

    daily_cfg = load_daily_config(root)
    lit = daily_cfg.get("literature") or {}
    if not bool(lit.get("enabled", True)):
        raise MicroVisualArticleSourceError(SKIPPED_NO_NEW_ARTICLE, "literature pipeline is disabled")

    upstream_root = _resolve_path(
        root, str(config.get("article_upstream_daily_runs_dir") or lit.get("upstream_daily_runs_dir") or "")
    )
    evidence_root = _resolve_path(
        root,
        str(config.get("article_publication_evidence_root") or (root / "outputs")),
    )
    for label, path in (("upstream_daily_runs", upstream_root), ("publication_evidence", evidence_root)):
        if not path.is_dir():
            raise MicroVisualArticleSourceError(
                BLOCKED_ARTICLE_SOURCE, f"{label} directory is missing: {path}"
            )

    window_start, window_end, window_dates = daily_pipelines._article_date_window(
        daily_cfg, published_date
    )
    candidates, rejected = discover(
        upstream_root,
        publication_evidence_root=evidence_root,
        account_key=str(lit["upstream_account_key"]),
        account_name=str(daily_cfg["upload"]["account_name"]),
        expected_biz_id=str(lit["expected_public_account_biz_id"]),
        target_date=window_end,
        timezone_name=str(daily_cfg["timezone"]),
        target_dates=window_dates,
    )
    if bound_source is not None:
        bound_root = Path(str(bound_source.get("source_root") or "")).resolve()
        candidates = [
            item for item in candidates
            if Path(str(item.get("source_run_dir") or "")).resolve() == bound_root
        ]
    processed = _processed_article_ids(root)
    eligible = [
        item for item in candidates
        if str(item.get("article_id") or "") not in processed
    ]
    info = {
        "window_start": window_start.isoformat(),
        "window_end": window_end.isoformat(),
        "upstream_root": str(upstream_root),
        "publication_evidence_root": str(evidence_root),
        "found_article_count": len(candidates),
        "eligible_article_count": len(eligible),
        "rejected_count": len(rejected),
        "candidates": [
            {
                "article_id": str(item.get("article_id") or ""),
                "title": str(item.get("title") or ""),
                "local_date": str(item.get("local_date") or ""),
                "source_run_dir": str(item.get("source_run_dir") or ""),
                "canonical_url": str(item.get("canonical_url") or ""),
                "already_processed": str(item.get("article_id") or "") in processed,
            }
            for item in candidates
        ],
    }
    if not eligible:
        raise MicroVisualArticleSourceError(
            SKIPPED_NO_NEW_ARTICLE,
            "no published evidence-backed article that is new to the micro-visual pipeline",
        )

    selected = eligible[0]
    source_root = Path(str(selected.get("source_run_dir") or "")).resolve()
    slot1_path = source_root / "slot1.md"
    selected_source = {
        "run_id": str(selected.get("source_run_id") or source_root.name),
        "source_root": str(source_root),
        "source_run_dir": str(source_root),
        "slot1_path": str(slot1_path),
        "slot1_sha256": cu._sha256(slot1_path) if slot1_path.is_file() else None,
    }
    preflight(daily_cfg)
    package_root = _resolve_path(
        root, str(lit.get("materialized_package_root") or "runtime/upstream_article_packages")
    )
    package_dir = materialize(selected, package_root)
    package = load_package(package_dir)
    paragraphs = build_index(package["markdown"])
    attachments = [
        package_dir / "article.json",
        package_dir / "article.md",
        package_dir / "images.json",
    ]
    planner_result = run_planner(
        root,
        _planner_config(daily_cfg),
        prompt=_literature_prompt(package, paragraphs),
        attachments=attachments,
    )
    planner_metadata = planner_result.pop("_planner_run_metadata", {})
    if planner_result.get("error"):
        raise MicroVisualArticleSourceError(
            BLOCKED_ARTICLE_SOURCE,
            f"planner blocked: {planner_result.get('error')}: {planner_result.get('reason', '')}",
        )
    try:
        with _production_han_bounds():
            validated = validate(
                planner_result,
                article_id=str(package["article"]["article_id"]),
                article_sha256=str(package["markdown_sha256"]),
                image_ids=set(package["images"]),
            )
        summary = adapt(validated, package=package, paragraphs=paragraphs)
    except Exception as exc:  # noqa: BLE001 - planner contract failures fail closed
        raise MicroVisualArticleSourceError(
            BLOCKED_ARTICLE_SOURCE, f"planner output rejected: {exc}"
        ) from exc
    summary["cover_duration_ms"] = int(lit.get("cover_duration_ms", 1500))
    summary["outro_duration_ms"] = int(lit.get("outro_duration_ms", 1800))
    summary["source_line"] = "成核生长 · 文献精读"

    article_id = str(package["article"]["article_id"])
    suffix = str(config.get("job_id_suffix") or "").strip()
    job_id = f"{datetime.now().strftime('%Y%m%d')}_{article_id}_micro_visual"
    if suffix:
        job_id = f"{job_id}_{suffix}"
    planner_dir = root / "runtime" / "micro_visual_article" / job_id / "planner"
    planner_dir.mkdir(parents=True, exist_ok=True)
    summary_path = planner_dir / "summary.json"
    atomic_json(summary_path, summary)
    atomic_json(planner_dir / "planner_run_report.json", planner_metadata)

    # Keep this path short: Manim appends a deep partial_movie_files tree and
    # Windows has a 260-character path limit. Each attempt gets an isolated,
    # short root so failed attempts are never deleted or overwritten.
    outputs_root = root / "outputs"
    attempt = len(list(outputs_root.glob("mv[0-9]*"))) + 1 if outputs_root.is_dir() else 1
    summary_root = outputs_root / f"mv{attempt}"
    existing = find_summaries(root, input_root=summary_root) if summary_root.is_dir() else []
    # Only a content-only summary from THIS run may be reused; a BAT 2 reading
    # video summary is never accepted as the micro-visual content source.
    reusable = [
        item for item in existing
        if str(item.get("article_id") or "") == article_id
        and generate is generate_content_only_summary
    ]
    if len(reusable) == 1:
        summary_run_dir = Path(reusable[0]["run_dir"])
        manifest = json.loads((summary_run_dir / "article_summary_manifest.json").read_text(encoding="utf-8"))
        if (str(manifest.get("summary_type") or "") != SUMMARY_TYPE
                or (run_id is not None and str(manifest.get("run_id") or "") != str(run_id))):
            raise MicroVisualArticleSourceError(
                BLOCKED_ARTICLE_SOURCE, "existing summary is not a content-only summary of this run"
            )
        summary_reused = True
    else:
        # A partial directory from a previous failed attempt is never deleted or
        # overwritten; this attempt gets its own isolated summary output root.
        # No TTS budget patch: the content-only generator never calls Edge-TTS.
        generate_kwargs = {
            "article_dir": package_dir,
            "summary_path": summary_path,
            "output_root": summary_root,
        }
        if generate is generate_content_only_summary:
            generate_kwargs.update({
                "run_id": run_id,
                "source_metadata": selected_source,
                "planner_session_id": str(planner_metadata.get("session_id") or "") or None,
            })
        try:
            summary_run_dir = Path(generate(root, **generate_kwargs))
        except MicroVisualContentSummaryError as exc:
            raise MicroVisualArticleSourceError(BLOCKED_ARTICLE_SOURCE, str(exc)) from exc
        summary_reused = False
    candidates_from_run = find_summaries(root, input_root=summary_root)
    if len(candidates_from_run) != 1:
        raise MicroVisualArticleSourceError(
            BLOCKED_ARTICLE_SOURCE,
            f"expected exactly one freshly generated summary, got {len(candidates_from_run)}",
        )
    candidate = candidates_from_run[0]
    if str(candidate.get("article_id") or "") != article_id:
        raise MicroVisualArticleSourceError(
            BLOCKED_ARTICLE_SOURCE, "fresh summary article identity does not match selection"
        )
    return {
        "state": ARTICLE_SOURCE_READY,
        "job_id": job_id,
        "candidate": candidate,
        "selected_article": {
            **selected_source,
            "article_id": article_id,
            "title": str(selected.get("title") or ""),
            "local_date": str(selected.get("local_date") or ""),
            "published_at": str(selected.get("published_at") or ""),
            "source_run_dir": str(selected.get("source_run_dir") or ""),
            "canonical_url": str(selected.get("canonical_url") or ""),
            "source_article_sha256": str(package["markdown_sha256"]),
        },
        "planner_summary_path": str(summary_path),
        "planner_run_report_path": str(planner_dir / "planner_run_report.json"),
        "article_package_dir": str(package_dir),
        "summary_run_dir": str(summary_run_dir),
        "summary_input_root": str(summary_root),
        "summary_reused": summary_reused,
        "summary_type": SUMMARY_TYPE if generate is generate_content_only_summary else None,
        "upstream_source": bound_source,
        "discovery": info,
    }
