"""Business-status to user-visible-message mapping for the third BAT.

Exit code 0 is NOT proof that a draft was saved. Only DRAFT_SAVED together with
a verified draft and a title match is treated as a successful save.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

STOPPED_BEFORE_FLOW_SUBMIT = "STOPPED_BEFORE_FLOW_SUBMIT"
DRAFT_SAVED = "DRAFT_SAVED"
INVALID_STATE_MESSAGE = (
    "[STOP] 状态文件缺失、损坏或不属于本次运行；不要将 exit code 视为草稿保存成功。"
)


def read_state_message(path: str | Path) -> str:
    """BAT-facing reader: never trusts an incomplete or foreign state file."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return INVALID_STATE_MESSAGE
    if not isinstance(data, dict):
        return INVALID_STATE_MESSAGE
    if not str(data.get("run_id") or "").strip():
        return INVALID_STATE_MESSAGE
    if not str(data.get("state") or "").strip():
        return INVALID_STATE_MESSAGE
    message = str(data.get("message") or "").strip()
    if not message or not isinstance(data.get("success"), bool):
        return INVALID_STATE_MESSAGE
    return message


def classify_micro_visual_result(result: dict[str, Any] | None) -> dict[str, Any]:
    result = result or {}
    state = str(result.get("state") or "UNKNOWN")
    draft = result.get("verified_draft")
    title = str(result.get("draft_title") or "")
    draft_ok = (
        isinstance(draft, dict)
        and bool(str(draft.get("title") or "").strip())
        and bool(str(draft.get("row_text") or "").strip())
        and (not title or str(draft.get("title")) == title)
    )

    if state == DRAFT_SAVED and draft_ok:
        return {
            "state": state, "success": True, "exit_code": 0,
            "message": "视频号草稿保存成功，草稿箱验证已通过。",
        }
    if state == DRAFT_SAVED:
        return {
            "state": state, "success": False, "exit_code": 2,
            "message": "保存状态异常：DRAFT_SAVED 但缺少有效的草稿箱验证证据。",
        }
    if state == STOPPED_BEFORE_FLOW_SUBMIT:
        return {
            "state": state, "success": False, "exit_code": 0,
            "message": "内容准备完成，已按配置停止在 Flow 提交前；尚未生成视频、上传视频或保存草稿。",
        }
    if state in {"FAILED_DRAFT_SAVE", "UPLOAD_UNKNOWN"}:
        return {
            "state": state, "success": False, "exit_code": 2,
            "message": "视频保存结果待确认或未完成，请检查视频号草稿箱。",
        }
    if state in {"BLOCKED_UPLOADER_IDENTITY", "BLOCKED_DRAFT_UPLOAD_ADAPTER"}:
        return {
            "state": state, "success": False, "exit_code": 2,
            "message": "视频上传未完成，流程已安全停止。",
        }
    if state in {
        "BLOCKED_FLOW_15S_UNAVAILABLE", "BLOCKED_FLOW_QUOTA", "BLOCKED_BROWSER_PROFILE",
        "BLOCKED_FLOW_DOWNLOAD", "FAILED",
    }:
        return {
            "state": state, "success": False, "exit_code": 2,
            "message": "Flow 视频生成或下载失败，未完成视频制作。",
        }
    if state in {"SKIPPED_NO_NEW_ARTICLE", "SKIPPED_NO_ELIGIBLE_SUMMARY", "BLOCKED_ARTICLE_SOURCE"}:
        return {
            "state": state, "success": False, "exit_code": 2,
            "message": "未找到合格文章或来源校验失败，流程停止；未回退使用旧文章。",
        }
    if state == "SKIPPED_NO_VISUALLY_SUITABLE_SENTENCE":
        return {
            "state": state, "success": False, "exit_code": 2,
            "message": "未找到合格的视觉科学句子，流程停止。",
        }
    return {
        "state": state, "success": False, "exit_code": 2,
        "message": f"流程未成功，状态：{state}。",
    }
