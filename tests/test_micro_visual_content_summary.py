"""Focused tests for the BAT 3 content-only Summary generator."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from wechat_video import article_source, article_summary, tts_provider
from wechat_video.micro_visual_content_summary import (
    SUMMARY_TYPE, MicroVisualContentSummaryError, generate_content_only_summary,
    validate_content_summary, verify_run_binding,
)
from wechat_video.article_source import load_article_package

ROOT = Path(__file__).resolve().parents[1]
ARTICLE_DIR = ROOT / "runtime/upstream_article_packages/100000884_0/20261124T145207-d1e7fee3"
PLANNER_SUMMARY = (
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


def _fixture(tmp_path: Path) -> tuple[Path, Path]:
    summary = tmp_path / "planner_summary.json"
    shutil.copy2(PLANNER_SUMMARY, summary)
    return summary, tmp_path / "outputs" / "mv1"


def test_real_planner_data_produces_content_only_summary(tmp_path: Path) -> None:
    summary_path, output_root = _fixture(tmp_path)
    run_dir = generate_content_only_summary(
        ROOT, article_dir=ARTICLE_DIR, summary_path=summary_path,
        output_root=output_root, run_id=RUN_ID, source_metadata=SOURCE_META,
        planner_session_id="ses_ddec67db7ffevurJsuOnAJnKW5",
    )
    manifest = json.loads((run_dir / "article_summary_manifest.json").read_text(encoding="utf-8"))
    qa = json.loads((run_dir / "content_qa_report.json").read_text(encoding="utf-8"))
    assert manifest["summary_type"] == SUMMARY_TYPE
    assert manifest["run_id"] == RUN_ID
    assert manifest["planner_session_id"] == "ses_ddec67db7ffevurJsuOnAJnKW5"
    assert manifest["audio_state"] == "not_generated"
    assert manifest["word_boundary_state"] == "not_generated"
    assert qa["status"] == "PASS"
    assert (run_dir / "summary.json").read_bytes() == summary_path.read_bytes()
    assert not (run_dir / "audio").exists()
    assert not (run_dir / "narration.wav").exists()
    assert not (run_dir / "final.mp4").exists()
    assert not (run_dir / "audio_manifest.json").exists()
    assert verify_run_binding(
        run_dir, run_id=RUN_ID, article_id="100000884_0",
        source_article_sha256=manifest["source_article_sha256"],
    )["run_id"] == RUN_ID


def test_no_tts_or_bat2_generator_is_called(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    summary_path, output_root = _fixture(tmp_path)

    def forbidden(*_a: object, **_k: object) -> None:
        raise AssertionError("BAT 2 reading-video generator or Edge-TTS was called")

    monkeypatch.setattr(article_summary, "run_article_summary", forbidden)
    monkeypatch.setattr(tts_provider, "generate_article_summary_speech_units", forbidden)
    run_dir = generate_content_only_summary(
        ROOT, article_dir=ARTICLE_DIR, summary_path=summary_path,
        output_root=output_root, run_id=RUN_ID, source_metadata=SOURCE_META,
    )
    assert (run_dir / "summary.json").is_file()


def test_scientific_symbols_and_speech_units_text_are_preserved(tmp_path: Path) -> None:
    summary_path, output_root = _fixture(tmp_path)
    run_dir = generate_content_only_summary(
        ROOT, article_dir=ARTICLE_DIR, summary_path=summary_path,
        output_root=output_root, run_id=RUN_ID, source_metadata=SOURCE_META,
    )
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    units = summary["speech_units"]
    assert len(units) == 7
    u03 = next(item for item in units if item["unit_id"] == "U03")
    assert "cm⁻²" in u03["spoken_text"]
    assert "⁻" in u03["spoken_text"]
    assert all(item.get("spoken_text") for item in units)
    assert len(summary["claims"]) == 10
    assert all(len(str(item["source_excerpt"])) >= 8 for item in summary["claims"])


def test_claim_excerpt_mismatch_is_blocked(tmp_path: Path) -> None:
    summary_path, output_root = _fixture(tmp_path)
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
    summary_path, output_root = _fixture(tmp_path)
    data = json.loads(summary_path.read_text(encoding="utf-8"))
    data["source_article_sha256"] = "0" * 64
    summary_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    qa = validate_content_summary(load_article_package(ARTICLE_DIR), data)
    assert qa["status"] == "FAIL"
    assert any(item["check"] == "source_article_sha256_matches" for item in qa["checks"] if item["status"] == "FAIL")


def test_run_id_mismatch_blocks_binding(tmp_path: Path) -> None:
    summary_path, output_root = _fixture(tmp_path)
    run_dir = generate_content_only_summary(
        ROOT, article_dir=ARTICLE_DIR, summary_path=summary_path,
        output_root=output_root, run_id=RUN_ID, source_metadata=SOURCE_META,
    )
    with pytest.raises(MicroVisualContentSummaryError, match="run_id mismatch"):
        verify_run_binding(run_dir, run_id="another-run", article_id="100000884_0",
                           source_article_sha256="0" * 64)


def test_old_summary_is_never_reused_as_this_run(tmp_path: Path) -> None:
    summary_path, output_root = _fixture(tmp_path)
    generate_content_only_summary(
        ROOT, article_dir=ARTICLE_DIR, summary_path=summary_path,
        output_root=output_root, run_id=RUN_ID, source_metadata=SOURCE_META,
    )
    with pytest.raises(MicroVisualContentSummaryError, match="already exists"):
        generate_content_only_summary(
            ROOT, article_dir=ARTICLE_DIR, summary_path=summary_path,
            output_root=output_root, run_id="new-run", source_metadata=SOURCE_META,
        )


def test_legacy_quote_beat_does_not_gate_micro_visual_but_bat2_validator_stays_strict(
    tmp_path: Path,
) -> None:
    summary_path, output_root = _fixture(tmp_path)
    data = json.loads(summary_path.read_text(encoding="utf-8"))
    quote_beat = next(
        item for item in data["beats"]
        if isinstance(item, dict) and item.get("beat_id") == "B06"
    )
    assert quote_beat.get("kind") == "quote"
    quote_beat["quote"] = (
        "计算结果显示，Sn²⁺在2DMeso-PDA纳米片上的吸附能为−6.06 eV，"
        "显著强于其在裸Sn上的吸附能（−0.23 eV）"
    )
    summary_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    package = load_article_package(ARTICLE_DIR)

    # BAT 3 consumes verified claims and speech units, not BAT 2's quote beat.
    qa = validate_content_summary(
        package, data, run_id=RUN_ID, source_metadata=SOURCE_META
    )
    assert qa["status"] == "PASS"
    assert any(
        item["check"] == "micro_visual_content_contract"
        and item["status"] == "PASS"
        for item in qa["checks"]
    )

    # BAT 2's established validator remains strict and unchanged.
    with pytest.raises(
        article_source.ArticleSourceError,
        match="B06 quote is not an exact excerpt from article.md",
    ):
        article_source.validate_article_summary(package, data)

    # The actual BAT 3 content-only writer follows its own contract.
    run_dir = generate_content_only_summary(
        ROOT, article_dir=ARTICLE_DIR, summary_path=summary_path,
        output_root=output_root, run_id=RUN_ID, source_metadata=SOURCE_META,
    )
    persisted_qa = json.loads(
        (run_dir / "content_qa_report.json").read_text(encoding="utf-8")
    )
    assert persisted_qa["status"] == "PASS"
    assert (run_dir / "summary.json").read_bytes() == summary_path.read_bytes()


def test_micro_visual_content_contract_still_blocks_unlinked_speech_claims(
    tmp_path: Path,
) -> None:
    summary_path, _output_root = _fixture(tmp_path)
    data = json.loads(summary_path.read_text(encoding="utf-8"))
    data["speech_units"][0]["claim_ids"] = ["UNKNOWN_CLAIM"]
    qa = validate_content_summary(load_article_package(ARTICLE_DIR), data)
    assert qa["status"] == "FAIL"
    assert any(
        item["check"] == "micro_visual_content_contract"
        and item["status"] == "FAIL"
        for item in qa["checks"]
    )
