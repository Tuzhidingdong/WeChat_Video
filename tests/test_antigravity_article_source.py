from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

import pytest

from wechat_video.antigravity_article_source import (
    AntigravityArticleSourceError,
    load_latest_slot1_package,
)

BIZ_ID = "MzIyMjY1ODkwMA=="
CAPTURE_ID = "capture_20261202_080000"
CAPTURED_AT = "2026-12-02T08:00:00+08:00"
HOME_URL = (
    "https://mp.weixin.qq.com/mp/profile_ext?"
    + urlencode({"action": "home", "__biz": BIZ_ID})
)
PREVIOUS_URL = (
    "https://mp.weixin.qq.com/s?"
    + urlencode({"__biz": BIZ_ID, "mid": "100000998", "idx": "1", "sn": "previous"})
)


def _selected_url(biz_id: str = BIZ_ID) -> str:
    return "https://mp.weixin.qq.com/s?" + urlencode({
        "__biz": biz_id, "mid": "100000999", "idx": "1", "sn": "selected"
    })


ARTICLE_TITLE = "研究论文揭示界面组装的新机制"


def _make_capture(
    project_root: Path,
    *,
    capture_time: str = CAPTURED_AT,
    previous_classification: str = "other",
    selected_biz_id: str = BIZ_ID,
    pointer_sha_override: str | None = None,
) -> Path:
    intake = project_root / "runtime" / "antigravity_article_intake"
    package_dir = intake / "captures" / CAPTURE_ID
    package_dir.mkdir(parents=True)

    article_markdown = (
        "# " + ARTICLE_TITLE + "\n\n"
        "本文是一篇围绕已发表科学论文展开的研究进展解读，介绍研究问题、实验方法和主要发现。\n\n"
        "研究团队通过系统实验考察了材料界面处的结构变化，并比较了不同条件下的观测结果。\n\n"
        "文章进一步讨论了实验数据所支持的物理图像，同时明确说明了结果适用的条件与局限。\n\n"
        "这些内容对应原始研究论文中的实验观察、数据分析和讨论，而不是面向大众的泛化科普内容。\n\n"
        "研究结果为理解界面过程提供了新的证据，但仍需要在文中所述的边界条件内解读。\n\n"
        "以上结论均以原文报告的实验结果为依据，不能扩展为未被验证的普遍规律。\n\n"
        "文中还逐项讨论了不同实验条件下数据之间的联系，并说明哪些现象可以由已有证据支持。\n\n"
        "对于仍存在不确定性的部分，文章保留了原研究作者的限定表述，没有把推测写成确定结论。"
    )
    article_path = package_dir / "article.md"
    article_path.write_text(article_markdown, encoding="utf-8")
    markdown_sha = hashlib.sha256(article_path.read_bytes()).hexdigest()

    inspected_posts = [
        {
            "title": "实验室研究团队介绍",
            "published_at": "2026-12-01T10:00:00+08:00",
            "canonical_url": PREVIOUS_URL,
            "classification": previous_classification,
            "classification_reason": "该文介绍团队信息，没有围绕一篇研究论文展开解读。",
        },
        {
            "title": ARTICLE_TITLE,
            "published_at": "2026-11-30T09:30:00+08:00",
            "canonical_url": _selected_url(selected_biz_id),
            "classification": "slot1_literature_translation",
            "classification_reason": "正文包含原始研究论文的实验方法、结果和讨论。",
        },
    ]
    source_provenance = {
        "capture_method": "antigravity_browser",
        "capture_id": CAPTURE_ID,
        "captured_at": capture_time,
        "account_home_url": HOME_URL,
        "observed_account_name": "成核生长",
        "observed_account_biz_id": BIZ_ID,
        "account_homepage_identity_verified": True,
        "homepage_order_newest_first": True,
        "latest_slot1_verified": True,
        "selected_position": 2,
        "inspected_recent_posts": inspected_posts,
        "slot1_classification_evidence": [
            "本文是一篇围绕已发表科学论文展开的研究进展解读",
            "研究团队通过系统实验考察了材料界面处的结构变化",
        ],
        "body_capture": {
            "complete": True,
            "character_count": len(article_markdown),
            "head_excerpt": article_markdown[:55],
            "tail_excerpt": article_markdown[-55:],
        },
        "image_capture": {
            "expected_inline_image_count": 0,
            "captured_inline_image_count": 0,
        },
    }
    article = {
        "schema_version": 1,
        "account_name": "成核生长",
        "editorial_slot": 1,
        "article_type": "literature_translation",
        "editorial_pillar_id": "literature_manuscript",
        "publication_status": "PUBLISHED",
        "appmsgid": "100000999",
        "article_id": "100000999_0",
        "title": ARTICLE_TITLE,
        "published_at": "2026-11-30T09:30:00+08:00",
        "canonical_url": _selected_url(),
        "canonical_url_verified": True,
        "url_provenance": {
            "endpoint": HOME_URL,
            "field_path": "Antigravity /browser: visible official homepage post link",
            "verified_at": capture_time,
            "read_only": True,
        },
        "source_provenance": source_provenance,
    }
    (package_dir / "article.json").write_text(
        json.dumps(article, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (package_dir / "images.json").write_text(
        json.dumps({"images": []}, ensure_ascii=False), encoding="utf-8"
    )

    pointer_sha = pointer_sha_override or markdown_sha
    pointer = {
        "schema_version": 1,
        "capture_id": CAPTURE_ID,
        "captured_at": capture_time,
        "article_id": "100000999_0",
        "package_dir": f"captures/{CAPTURE_ID}",
        "article_markdown_sha256": pointer_sha,
    }
    intake.mkdir(parents=True, exist_ok=True)
    (intake / "latest.json").write_text(
        json.dumps(pointer, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return intake


def _load(project_root: Path, *, now: datetime | None = None):
    return load_latest_slot1_package(
        project_root,
        intake_dir="runtime/antigravity_article_intake",
        expected_account_name="成核生长",
        expected_biz_id=BIZ_ID,
        now=now or datetime(2026, 12, 2, 8, 5, tzinfo=timezone(timedelta(hours=8))),
    )


def test_loads_latest_slot1_package_from_antigravity_capture(tmp_path: Path) -> None:
    _make_capture(tmp_path)

    result = _load(tmp_path)

    assert result["discovery"]["capture_id"] == CAPTURE_ID
    assert result["discovery"]["selected_position"] == 2
    assert result["discovery"]["article_id"] == "100000999_0"
    assert result["package"]["article"]["account_name"] == "成核生长"
    assert result["package"]["markdown_sha256"] == hashlib.sha256(
        (result["package_dir"] / "article.md").read_bytes()
    ).hexdigest()


def test_rejects_if_an_older_post_is_also_classified_as_slot1(tmp_path: Path) -> None:
    _make_capture(tmp_path, previous_classification="slot1_literature_translation")

    with pytest.raises(AntigravityArticleSourceError, match="first Slot 1"):
        _load(tmp_path)


def test_rejects_a_capture_older_than_the_freshness_window(tmp_path: Path) -> None:
    old_capture = (datetime(2026, 12, 1, 7, 0, tzinfo=timezone(timedelta(hours=8)))).isoformat()
    _make_capture(tmp_path, capture_time=old_capture)

    with pytest.raises(AntigravityArticleSourceError, match="stale"):
        _load(
            tmp_path,
            now=datetime(2026, 12, 2, 8, 5, tzinfo=timezone(timedelta(hours=8))),
        )


def test_rejects_a_public_article_url_for_another_account(tmp_path: Path) -> None:
    _make_capture(tmp_path, selected_biz_id="ANOTHER_PUBLIC_ACCOUNT")

    with pytest.raises(AntigravityArticleSourceError, match="configured public account"):
        _load(tmp_path)


def test_rejects_a_markdown_sha_mismatch(tmp_path: Path) -> None:
    _make_capture(tmp_path, pointer_sha_override="0" * 64)

    with pytest.raises(AntigravityArticleSourceError, match="SHA-256"):
        _load(tmp_path)


def test_rejects_missing_latest_capture_without_falling_back_to_daily_runs(tmp_path: Path) -> None:
    (tmp_path / "data" / "daily_runs").mkdir(parents=True)

    with pytest.raises(AntigravityArticleSourceError, match="has not been captured"):
        _load(tmp_path)


def test_prepare_article_summary_uses_local_antigravity_capture_and_planner(tmp_path: Path) -> None:
    from wechat_video.micro_visual_article_source import (
        ARTICLE_SOURCE_READY,
        prepare_article_summary,
    )

    _make_capture(tmp_path)
    planner_calls: list[dict[str, object]] = []

    def run_planner(_root, _config, *, prompt, attachments):
        planner_calls.append({"prompt": prompt, "attachments": attachments})
        return {
            "schema_version": 1,
            "core_thesis": "以原始实验结果为依据的科学结论",
            "thesis_claim_ids": ["C1"],
            "claims": [
                {
                    "claim_id": "C1",
                    "statement": "研究团队比较了不同实验条件下的界面结构变化",
                    "source_ref": {"paragraph_index": 1},
                }
            ],
            "title_candidates": [
                {"title_id": "T1", "title": "界面结构变化", "claim_ids": ["C1"]}
            ],
            "_planner_run_metadata": {"session_id": "planner-test"},
        }

    def generate(_root, *, article_dir, summary_path, output_root):
        assert article_dir.name == CAPTURE_ID
        assert summary_path.is_file()
        run_dir = output_root / "summary-run"
        run_dir.mkdir(parents=True)
        return run_dir

    def atomic_json(path: Path, value: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")

    def find_summaries(_root, *, input_root):
        return [{
            "article_id": "100000999_0",
            "run_dir": str(input_root / "summary-run"),
        }]

    daily_config = {
        "literature": {
            "enabled": True,
            "expected_public_account_biz_id": BIZ_ID,
        },
        "upload": {"account_name": "成核生长"},
        "opencode": {"agent": "daily-content-planner"},
    }
    prepared = prepare_article_summary(
        tmp_path,
        {"article_antigravity_intake_dir": "runtime/antigravity_article_intake"},
        deps={
            "load_daily_config": lambda _root: daily_config,
            "planner_preflight": lambda _config: None,
            "run_planner": run_planner,
            "validate_micro_visual_planner_output": lambda result, **_kwargs: result,
            "adapt_micro_visual_content": lambda _result, **_kwargs: {
                "schema_version": 2,
                "article_id": "100000999_0",
                "source_article_sha256": "validated-by-source-test",
            },
            "run_content_only_summary": generate,
            "find_candidate_summaries": find_summaries,
            "atomic_json": atomic_json,
        },
    )

    assert prepared["state"] == ARTICLE_SOURCE_READY
    assert prepared["selected_article"]["article_id"] == "100000999_0"
    assert prepared["selected_article"]["acquisition_mode"] == "antigravity_browser_homepage"
    assert prepared["discovery"]["capture_id"] == CAPTURE_ID
    assert len(planner_calls) == 1
    assert "runtime/antigravity_article_intake" in str(
        tmp_path / "runtime" / "antigravity_article_intake" / "latest.json"
    )
    assert all(path.is_file() for path in planner_calls[0]["attachments"])
