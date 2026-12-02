"""Validated hand-off from Antigravity's browser capture of the public-account homepage.

The BAT 3 process never reads WeChat_control daily_runs. Antigravity performs
read-only discovery in the official public account page and writes one immutable
article package plus latest.json into this project's local intake directory.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from .article_source import ArticleSourceError, load_article_package, validate_canonical_article_url

CAPTURE_METHOD = "antigravity_browser"
SLOT1_CLASSIFICATION = "slot1_literature_translation"


class AntigravityArticleSourceError(ValueError):
    """The browser-captured latest Slot 1 package is missing or untrustworthy."""


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AntigravityArticleSourceError(f"Cannot read {path.name}: {exc}") from exc
    if not isinstance(value, dict):
        raise AntigravityArticleSourceError(f"{path.name} must be a JSON object.")
    return value


def _parse_timestamp(value: Any, label: str, *, allow_date_only: bool = False) -> datetime:
    raw = str(value or "").strip()
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AntigravityArticleSourceError(f"{label} must be an ISO-8601 date/time.") from exc
    if parsed.tzinfo is None:
        if allow_date_only and re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
            parsed = parsed.replace(tzinfo=timezone(timedelta(hours=8)))
        else:
            raise AntigravityArticleSourceError(f"{label} must include an explicit timezone.")
    return parsed.astimezone(timezone.utc)


def _normalized(value: str) -> str:
    return re.sub(r"\s+", "", str(value or "").replace("\u3000", " "))


def _account_biz(url: str, *, expected_biz_id: str, label: str) -> dict[str, list[str]]:
    parsed = urlparse(str(url or "").strip())
    if (
        parsed.scheme != "https"
        or parsed.hostname != "mp.weixin.qq.com"
        or parsed.username
        or parsed.password
    ):
        raise AntigravityArticleSourceError(f"{label} must be an observed HTTPS mp.weixin.qq.com URL.")
    query = parse_qs(parsed.query, keep_blank_values=True)
    biz_values = query.get("__biz") or []
    if len(biz_values) != 1 or biz_values[0] != expected_biz_id:
        raise AntigravityArticleSourceError(f"{label} does not unambiguously belong to the configured public account.")
    forbidden = {"token", "access_token", "auth", "code", "pass_ticket"}
    if any(key.casefold() in forbidden for key in query):
        raise AntigravityArticleSourceError(f"{label} contains an authentication-related query parameter.")
    return query


def _safe_package_dir(intake_root: Path, relative: Any) -> Path:
    raw = str(relative or "").strip()
    if not raw or Path(raw).is_absolute():
        raise AntigravityArticleSourceError("latest.json package_dir must be a non-empty relative path.")
    root = intake_root.resolve()
    package_dir = (root / raw).resolve()
    if not package_dir.is_relative_to(root) or package_dir == root:
        raise AntigravityArticleSourceError("latest.json package_dir escapes the Antigravity intake root.")
    if not package_dir.is_dir():
        raise AntigravityArticleSourceError(f"Captured article package directory is missing: {package_dir}")
    return package_dir


def _validate_package(
    package_dir: Path,
    package: dict[str, Any],
    *,
    expected_account_name: str,
    expected_biz_id: str,
    capture_id: str,
    captured_at: datetime,
    now: datetime,
    max_capture_age_hours: float,
) -> dict[str, Any]:
    article = package["article"]
    markdown = str(package["markdown"])
    source = article.get("source_provenance")
    if not isinstance(source, dict):
        raise AntigravityArticleSourceError("article.json source_provenance is missing.")

    if str(source.get("capture_method") or "") != CAPTURE_METHOD:
        raise AntigravityArticleSourceError("Source was not captured by Antigravity browser.")
    if str(source.get("capture_id") or "") != capture_id:
        raise AntigravityArticleSourceError("Capture ID differs between latest.json and article.json.")
    source_captured_at = _parse_timestamp(source.get("captured_at"), "source_provenance.captured_at")
    if source_captured_at != captured_at:
        raise AntigravityArticleSourceError("Capture timestamps differ between latest.json and article.json.")
    age_seconds = (now - captured_at).total_seconds()
    if age_seconds < -300:
        raise AntigravityArticleSourceError("Captured-at timestamp is in the future.")
    if age_seconds > max_capture_age_hours * 3600:
        raise AntigravityArticleSourceError(
            f"Antigravity article capture is stale ({age_seconds / 3600:.1f} hours old); "
            "capture the public-account homepage again."
        )

    if str(source.get("observed_account_name") or "") != expected_account_name:
        raise AntigravityArticleSourceError("Antigravity did not verify the exact public-account name.")
    if str(source.get("observed_account_biz_id") or "") != expected_biz_id:
        raise AntigravityArticleSourceError("Antigravity did not verify the expected public-account biz ID.")
    homepage_url = str(source.get("account_home_url") or "").strip()
    _account_biz(homepage_url, expected_biz_id=expected_biz_id, label="account_home_url")
    if urlparse(homepage_url).path != "/mp/profile_ext":
        raise AntigravityArticleSourceError("account_home_url is not the official public-account profile page.")
    if source.get("account_homepage_identity_verified") is not True:
        raise AntigravityArticleSourceError("Public-account homepage identity was not verified.")
    if source.get("homepage_order_newest_first") is not True:
        raise AntigravityArticleSourceError("The homepage post order was not verified as newest-first.")
    if source.get("latest_slot1_verified") is not True:
        raise AntigravityArticleSourceError("Antigravity did not confirm that the selected post is the latest Slot 1.")

    article_id = str(article.get("article_id") or "").strip()
    appmsgid = str(article.get("appmsgid") or "").strip()
    title = str(article.get("title") or "").strip()
    canonical_url = validate_canonical_article_url(article.get("canonical_url"))
    article_query = _account_biz(
        canonical_url, expected_biz_id=expected_biz_id, label="canonical_url"
    )
    observed_mid = str((article_query.get("mid") or [""])[0])
    if (
        not re.fullmatch(r"\d+", appmsgid)
        or len(article_query.get("mid") or []) != 1
        or observed_mid != appmsgid
        or article_id != f"{appmsgid}_0"
    ):
        raise AntigravityArticleSourceError(
            "article_id/appmsgid does not match the observed public article URL mid."
        )
    if not title:
        raise AntigravityArticleSourceError("Selected public article title is empty.")

    url_provenance = article.get("url_provenance")
    if not isinstance(url_provenance, dict):
        raise AntigravityArticleSourceError("article.json url_provenance is missing.")
    if str(url_provenance.get("endpoint") or "") != homepage_url:
        raise AntigravityArticleSourceError("Article URL provenance is not bound to the verified homepage.")
    if url_provenance.get("read_only") is not True:
        raise AntigravityArticleSourceError("Public article discovery must be explicitly read-only.")

    selected_time = _parse_timestamp(article.get("published_at"), "article.published_at", allow_date_only=True)
    if selected_time > captured_at + timedelta(minutes=5):
        raise AntigravityArticleSourceError("Selected article publication date is later than the capture time.")

    inspected = source.get("inspected_recent_posts")
    if not isinstance(inspected, list) or not inspected:
        raise AntigravityArticleSourceError("No recent homepage posts were recorded for latest-Slot-1 verification.")
    selected_position = source.get("selected_position")
    if type(selected_position) is not int or selected_position < 1 or selected_position > len(inspected):
        raise AntigravityArticleSourceError("source_provenance.selected_position is invalid.")

    first_slot1_position = None
    previous_time: datetime | None = None
    selected_record: dict[str, Any] | None = None
    for position, post in enumerate(inspected, start=1):
        if not isinstance(post, dict):
            raise AntigravityArticleSourceError(f"inspected_recent_posts[{position - 1}] is invalid.")
        classification = str(post.get("classification") or "")
        if classification not in {SLOT1_CLASSIFICATION, "other"}:
            raise AntigravityArticleSourceError(
                f"Post {position} has an unknown Slot 1 classification; latest article cannot be proven."
            )
        post_title = str(post.get("title") or "").strip()
        post_url = validate_canonical_article_url(post.get("canonical_url"))
        post_query = _account_biz(
            post_url, expected_biz_id=expected_biz_id,
            label=f"inspected_recent_posts[{position - 1}].canonical_url",
        )
        post_mid_values = post_query.get("mid") or []
        if not post_title or len(post_mid_values) != 1 or not re.fullmatch(r"\d+", post_mid_values[0]):
            raise AntigravityArticleSourceError(f"Post {position} has incomplete public identity.")
        post_time = _parse_timestamp(
            post.get("published_at"),
            f"inspected_recent_posts[{position - 1}].published_at",
            allow_date_only=True,
        )
        if previous_time is not None and post_time > previous_time:
            raise AntigravityArticleSourceError("Inspected homepage posts are not in newest-first date order.")
        if post_time > captured_at + timedelta(minutes=5):
            raise AntigravityArticleSourceError(f"Post {position} publication time is later than the capture time.")
        previous_time = post_time
        rationale = str(post.get("classification_reason") or "").strip()
        if not rationale:
            raise AntigravityArticleSourceError(f"Post {position} has no Slot 1 classification rationale.")
        if classification == SLOT1_CLASSIFICATION and first_slot1_position is None:
            first_slot1_position = position
        if position == selected_position:
            selected_record = post

    if first_slot1_position != selected_position:
        raise AntigravityArticleSourceError(
            "The selected post is not the first Slot 1 article in the inspected newest-first homepage list."
        )
    if not isinstance(selected_record, dict):
        raise AntigravityArticleSourceError("Selected article is absent from the inspected homepage trace.")
    selected_query = _account_biz(
        str(selected_record.get("canonical_url") or ""),
        expected_biz_id=expected_biz_id,
        label="selected homepage post URL",
    )
    if (
        str(selected_record.get("classification") or "") != SLOT1_CLASSIFICATION
        or str(selected_record.get("title") or "").strip() != title
        or str(selected_record.get("canonical_url") or "") != canonical_url
        or str((selected_query.get("mid") or [""])[0]) != appmsgid
        or _parse_timestamp(
            selected_record.get("published_at"),
            "selected homepage post published_at",
            allow_date_only=True,
        ) != selected_time
    ):
        raise AntigravityArticleSourceError("Selected homepage post does not match article.json identity.")

    evidence = source.get("slot1_classification_evidence")
    if not isinstance(evidence, list) or not evidence:
        raise AntigravityArticleSourceError("Slot 1 classification evidence is missing.")
    for excerpt in evidence:
        if len(str(excerpt or "").strip()) < 12 or _normalized(str(excerpt)) not in _normalized(markdown):
            raise AntigravityArticleSourceError("Slot 1 classification evidence is not an exact article excerpt.")

    body_capture = source.get("body_capture")
    if not isinstance(body_capture, dict) or body_capture.get("complete") is not True:
        raise AntigravityArticleSourceError("Antigravity did not confirm a complete article-body capture.")
    head_excerpt = str(body_capture.get("head_excerpt") or "").strip()
    tail_excerpt = str(body_capture.get("tail_excerpt") or "").strip()
    normalized_markdown = _normalized(markdown)
    if len(head_excerpt) < 20 or not normalized_markdown.startswith(_normalized(head_excerpt)):
        raise AntigravityArticleSourceError("body_capture.head_excerpt does not match the start of article.md.")
    if len(tail_excerpt) < 20 or not normalized_markdown.endswith(_normalized(tail_excerpt)):
        raise AntigravityArticleSourceError("body_capture.tail_excerpt does not match the end of article.md.")
    character_count = body_capture.get("character_count")
    if type(character_count) is not int or character_count != len(markdown) or character_count < 300:
        raise AntigravityArticleSourceError("body_capture.character_count does not match the complete article.md.")

    image_capture = source.get("image_capture")
    if not isinstance(image_capture, dict):
        raise AntigravityArticleSourceError("image_capture evidence is missing.")
    expected_images = image_capture.get("expected_inline_image_count")
    captured_images = image_capture.get("captured_inline_image_count")
    image_records = package.get("images") or {}
    if (
        type(expected_images) is not int or expected_images < 0
        or type(captured_images) is not int
        or expected_images != captured_images
        or captured_images != len(image_records)
    ):
        raise AntigravityArticleSourceError(
            "Article image capture is incomplete; expected and downloaded image counts differ."
        )
    markdown_image_paths = re.findall(r"!\[[^\]]*\]\(([^)\s]+)(?:\s+[^)]*)?\)", markdown)
    package_image_paths = {str(item.get("file") or "") for item in image_records.values()}
    if len(markdown_image_paths) != expected_images or set(markdown_image_paths) != package_image_paths:
        raise AntigravityArticleSourceError(
            "article.md image references do not match the locally captured images.json package."
        )

    return {
        "capture_id": capture_id,
        "captured_at": captured_at.isoformat(),
        "account_home_url": homepage_url,
        "article_id": article_id,
        "appmsgid": appmsgid,
        "title": title,
        "published_at": str(article.get("published_at") or ""),
        "canonical_url": canonical_url,
        "package_dir": str(package_dir),
        "slot1_sha256": str(package["markdown_sha256"]),
        "selected_position": selected_position,
        "inspected_recent_posts": inspected,
        "source_provenance": source,
    }


def load_latest_slot1_package(
    project_root: Path,
    *,
    intake_dir: str | Path,
    expected_account_name: str,
    expected_biz_id: str,
    max_capture_age_hours: float = 24,
    now: datetime | None = None,
    load_package=load_article_package,
) -> dict[str, Any]:
    """Load only the exact latest.json hand-off; never scan another computer's daily_runs."""
    try:
        capture_age_limit = float(max_capture_age_hours)
    except (TypeError, ValueError) as exc:
        raise AntigravityArticleSourceError("max_capture_age_hours must be a positive number.") from exc
    if not 0 < capture_age_limit < float("inf"):
        raise AntigravityArticleSourceError("max_capture_age_hours must be finite and positive.")
    root = project_root.resolve()
    intake_root = Path(intake_dir).expanduser()
    if not intake_root.is_absolute():
        intake_root = root / intake_root
    intake_root = intake_root.resolve()
    pointer_path = intake_root / "latest.json"
    if not pointer_path.is_file():
        raise AntigravityArticleSourceError(
            f"Latest Slot 1 article has not been captured. Run the prompt in "
            f"docs/ANTIGRAVITY_LATEST_SLOT1_ARTICLE_PROMPT.md and write {pointer_path}."
        )
    pointer = _read_json(pointer_path)
    if pointer.get("schema_version") != 1:
        raise AntigravityArticleSourceError("latest.json schema_version must be 1.")
    capture_id = str(pointer.get("capture_id") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,100}", capture_id):
        raise AntigravityArticleSourceError("latest.json capture_id is invalid.")
    captured_at = _parse_timestamp(pointer.get("captured_at"), "latest.json captured_at")
    package_dir = _safe_package_dir(intake_root, pointer.get("package_dir"))
    try:
        package = load_package(package_dir)
    except (ArticleSourceError, OSError) as exc:
        raise AntigravityArticleSourceError(f"Captured article package failed validation: {exc}") from exc

    expected_sha = str(pointer.get("article_markdown_sha256") or "").casefold()
    actual_sha = str(package["markdown_sha256"]).casefold()
    if not expected_sha or expected_sha != actual_sha:
        raise AntigravityArticleSourceError("latest.json SHA-256 does not match the captured article.md bytes.")
    if str(pointer.get("article_id") or "") != str(package["article"].get("article_id") or ""):
        raise AntigravityArticleSourceError("latest.json article_id does not match article.json.")

    checked_at = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    info = _validate_package(
        package_dir,
        package,
        expected_account_name=expected_account_name,
        expected_biz_id=expected_biz_id,
        capture_id=capture_id,
        captured_at=captured_at,
        now=checked_at,
        max_capture_age_hours=capture_age_limit,
    )
    return {"package_dir": package_dir, "package": package, "discovery": info}
