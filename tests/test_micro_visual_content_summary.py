"""Focused tests for BAT 3's evidence-only content brief."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from wechat_video.article_source import load_article_package
from wechat_video.micro_visual_content_summary import (
    CONTENT_TYPE,
    SUMMARY_TYPE,
    MicroVisualContentSummaryError,
    generate_content_only_summary,
    validate_content_summary,
    verify_run_binding,
)

ROOT = Path(__file__).resolve().parents[1]
ARTICLE_DIR = ROOT / "runtime/upstream_article_packages/100000884_0/20261124T145207-d1e7fee3"
LEGACY_PLANNER_SUMMARY = (
    ROOT / "runtime/micro_visual_article/"
    "20261128_100000884_0_micro_visual_identity_fix_20261128_161543/planner/summary.json"
)
RUN_ID = "mv-test-content-only"
SOURCE_META = {
    "run_id": "20261124T145207-d1e7fee3",
    "slot1_path": str(ARTICLE_DIR / "article.md"),
    "slot1_sha256": __import__("hashlib").sha256(
        (ARTICLE_DIR / "article.md").read_bytes()
    ).hexdigest(),
}


def _brief_fixture(tmp_path: Path) -> tuple[Path, Path]:
    legacy = json.loads(LEGACY_PLANNER_SUMMARY.read_text(encoding="utf-8"))
    claims = [
        {
            "claim_id": str(item["claim_id"]),
            "statement": str(item["statement"]),
            "source_excerpt": str(item["source_excerpt"]),
        }
        for item in legacy["claims"]
    ]
    first_id = claims[0]["claim_id"]
    second_id = claims[1]["claim_id"] if len(claims) > 1 else first_id
    brief = {
        "schema_version": 2,
        "content_type": CONTENT_TYPE,
        "article_id": legacy["article_id"],
        "source_article_sha256": legacy["source_article_sha256"],
        "core_thesis": legacy.get("core_thesis") or claims[0]["statement"],
        "thesis_claim_ids": [first_id],
        "claims": claims,
        "title_candidates": [
            {"title_id": "T1", "title": "复合胶束横向铺展", "claim_ids": [first_id, second_id]},
            {"title_id": "T2", "title": "介孔薄膜界面组装", "claim_ids": [first_id]},
        ],
    }
    summary_path = tmp_path / "planner_content_brief.json"
    summary_path.write_text(json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary_path, tmp_path / "outputs" / "mv1"


def test_real_source_evidence_produces_content_only_brief(tmp_path: Path) -> None:
    summary_path, output_root = _brief_fixture(tmp_path)
    run_dir = generate_content_only_summary(
        ROOT,
        article_dir=ARTICLE_DIR,
        summary_path=summary_path,
        output_root=output_root,
        run_id=RUN_ID,
        source_metadata=SOURCE_META,
        planner_session_id="session-test",
    )
    manifest = json.loads((run_dir / "article_summary_manifest.json").read_text(encoding="utf-8"))
    qa = json.loads((run_dir / "content_qa_report.json").read_text(encoding="utf-8"))
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))

    assert manifest["content_type"] == CONTENT_TYPE
    assert manifest["summary_type"] == SUMMARY_TYPE
    assert manifest["run_id"] == RUN_ID
    assert manifest["claim_count"] == len(summary["claims"])
    assert manifest["title_candidate_count"] == 2
    assert qa["status"] == "PASS"
    assert (run_dir / "summary.json").read_bytes() == summary_path.read_bytes()
    assert "speech_units" not in summary
    assert "spoken_text" not in json.dumps(summary, ensure_ascii=False)
    assert not (run_dir / "narration.wav").exists()
    assert not (run_dir / "audio_manifest.json").exists()
    assert not (run_dir / "final.mp4").exists()
    assert verify_run_binding(
        run_dir,
        run_id=RUN_ID,
        article_id=manifest["article_id"],
        source_article_sha256=manifest["source_article_sha256"],
    )["run_id"] == RUN_ID


def test_content_brief_does_not_require_or_write_narration_fields(tmp_path: Path) -> None:
    summary_path, output_root = _brief_fixture(tmp_path)
    brief = json.loads(summary_path.read_text(encoding="utf-8"))
    for old_field in ("speech_units", "spoken_text", "display_text", "beats", "pause_after_ms"):
        brief.pop(old_field, None)
    summary_path.write_text(json.dumps(brief, ensure_ascii=False), encoding="utf-8")

    package = load_article_package(ARTICLE_DIR)
    qa = validate_content_summary(package, brief, run_id=RUN_ID, source_metadata=SOURCE_META)
    assert qa["status"] == "PASS"

    run_dir = generate_content_only_summary(
        ROOT, article_dir=ARTICLE_DIR, summary_path=summary_path,
        output_root=output_root, run_id=RUN_ID, source_metadata=SOURCE_META,
    )
    result = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    assert not ({"speech_units", "spoken_text", "display_text", "beats", "pause_after_ms"} & set(result))


def test_legacy_narration_fields_are_rejected_from_content_brief(tmp_path: Path) -> None:
    summary_path, output_root = _brief_fixture(tmp_path)
    data = json.loads(summary_path.read_text(encoding="utf-8"))
    data["speech_units"] = [{"unit_id": "U1", "spoken_text": "旧口播稿"}]
    summary_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(MicroVisualContentSummaryError, match="unsupported fields"):
        generate_content_only_summary(
            ROOT, article_dir=ARTICLE_DIR, summary_path=summary_path,
            output_root=output_root, run_id=RUN_ID, source_metadata=SOURCE_META,
        )
    assert not output_root.exists()


def test_claim_excerpt_mismatch_is_blocked(tmp_path: Path) -> None:
    summary_path, output_root = _brief_fixture(tmp_path)
    data = json.loads(summary_path.read_text(encoding="utf-8"))
    data["claims"][0]["source_excerpt"] = "这段文本不存在于原文之中，故意伪造证据。"
    summary_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(MicroVisualContentSummaryError, match="content QA failed"):
        generate_content_only_summary(
            ROOT, article_dir=ARTICLE_DIR, summary_path=summary_path,
            output_root=output_root, run_id=RUN_ID, source_metadata=SOURCE_META,
        )
    assert not output_root.exists()


def test_source_sha_mismatch_is_blocked(tmp_path: Path) -> None:
    summary_path, _output_root = _brief_fixture(tmp_path)
    data = json.loads(summary_path.read_text(encoding="utf-8"))
    data["source_article_sha256"] = "0" * 64
    package = load_article_package(ARTICLE_DIR)
    qa = validate_content_summary(package, data)
    assert qa["status"] == "FAIL"
    assert any(
        item["check"] == "source_article_sha256_matches"
        for item in qa["checks"] if item["status"] == "FAIL"
    )


def test_run_id_mismatch_blocks_binding(tmp_path: Path) -> None:
    summary_path, output_root = _brief_fixture(tmp_path)
    run_dir = generate_content_only_summary(
        ROOT, article_dir=ARTICLE_DIR, summary_path=summary_path,
        output_root=output_root, run_id=RUN_ID, source_metadata=SOURCE_META,
    )
    with pytest.raises(MicroVisualContentSummaryError, match="run_id mismatch"):
        verify_run_binding(
            run_dir, run_id="another-run", article_id="100000884_0",
            source_article_sha256="0" * 64,
        )


def test_old_content_brief_is_never_reused_as_this_run(tmp_path: Path) -> None:
    summary_path, output_root = _brief_fixture(tmp_path)
    generate_content_only_summary(
        ROOT, article_dir=ARTICLE_DIR, summary_path=summary_path,
        output_root=output_root, run_id=RUN_ID, source_metadata=SOURCE_META,
    )
    with pytest.raises(MicroVisualContentSummaryError, match="already exists"):
        generate_content_only_summary(
            ROOT, article_dir=ARTICLE_DIR, summary_path=summary_path,
            output_root=output_root, run_id="new-run", source_metadata=SOURCE_META,
        )


def test_title_must_have_valid_claim_binding(tmp_path: Path) -> None:
    summary_path, output_root = _brief_fixture(tmp_path)
    data = json.loads(summary_path.read_text(encoding="utf-8"))
    data["title_candidates"][0]["claim_ids"] = ["UNKNOWN_CLAIM"]
    summary_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(MicroVisualContentSummaryError, match="content QA failed"):
        generate_content_only_summary(
            ROOT, article_dir=ARTICLE_DIR, summary_path=summary_path,
            output_root=output_root, run_id=RUN_ID, source_metadata=SOURCE_META,
        )
