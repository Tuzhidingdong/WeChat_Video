# PR #12 Flow Original size 分辨率菜单适配：本地验收 PASS

结论：**PASS**。19 文件定向测试 173/173 通过，compileall 通过，静态审查确认实现符合任务要求。纯本地验收：未运行 BAT/Flow/上传/Save/发布，未操作任何浏览器，未改源码/测试。

---

## 1. 基线与隔离

| 项 | 值 |
|---|---|
| 唯一验收 HEAD | `6b50add29a9d80cd591b7bd1076e0af20dcca129`（PR #12 实时一致；父 `ca53e35a…`） |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\pr12-flow-original-size-acceptance-20261130`，detached，HEAD 同上 |
| git status | 测试前/后均 **0**（无 tracked 修改；worktree 根目录无遗留 `source.mp4`） |
| venv / 导入 | junction 复用原 `.venv`；`wechat_video.__file__` = `...\pr12-flow-original-size-acceptance-20261130\src\wechat_video\__init__.py` |
| 原始工作区 | 全程未进入/未改动，仍 37 项；未读取私有配置、凭据、Cookie、Token 或 CDP |
| 变更文件（vs 父） | `src/wechat_video/micro_visual_flow_result.py`、`src/wechat_video/micro_visual_pipeline.py`、`tests/test_micro_visual_download_flow.py` |
| 关键 SHA-256 | 待见证据 `key_sha.txt`（从实际 checkout 计算） |

## 2. 定向回归

命令（19 文件，原样执行，未扩大集合）：
```
pytest -q tests/test_micro_visual_download_flow.py tests/test_micro_visual_flow_guard.py tests/test_micro_visual_planner_schema.py tests/test_micro_visual_content_summary.py tests/test_micro_visual_summary_and_cli.py tests/test_micro_visual_article_theme_pipeline.py tests/test_micro_visual_integration.py tests/test_micro_visual_pipeline_pending.py tests/test_micro_visual_identity_ledger.py tests/test_micro_visual_upstream_and_flow_id.py tests/test_micro_visual_unified_integration.py tests/test_micro_visual_continuation.py tests/test_micro_visual_root_cause_fixes.py tests/test_micro_visual_v302.py tests/test_planner_summary_contract.py tests/test_micro_visual_browser.py tests/test_micro_visual_upload_adapter.py tests/test_micro_visual_identity_preflight.py tests/test_micro_visual_upload_lifecycle.py
```
结果：**exit 0，173 项 / 173 passed / 0 failed / 0 error**。完整 stdout/stderr 见证据。

`python -m compileall -q src/wechat_video tests/test_micro_visual_download_flow.py tests/test_micro_visual_upstream_and_flow_id.py tests/test_micro_visual_root_cause_fixes.py`：**exit 0**。

新增/关键场景（来自 `test_micro_visual_download_flow.py` 14 项及跨文件用例，均实际执行并通过）：
- `test_download_uses_legacy_720p_original_size_after_listener`：旧 `720p Original size` 唯一可见成功，监听在先；
- `test_new_1k_original_size_label_is_selected_and_reported`：`1K Original size` 成功选中一次，标签逐字上报；
- `test_upscaled_only_menu_fails_closed_without_selecting_upscale`、`test_download_fails_closed_when_original_size_item_is_absent`、`test_multiple_original_size_labels_fail_closed`、`test_download_fails_closed_when_active_menu_has_duplicate_original_size_items`：Upscaled-only 0 项、多个 Original size 均 fail-closed，不点击分辨率项；
- `test_original_size_item_waits_for_async_menu_render`：延迟出现菜单等待成功；
- `test_no_duplicate_720p_click`、`test_generation_and_download_states_remain_independent`、`test_download_error_is_not_recorded_as_flow_platform_error`：单次点击、状态分层与错误归类；
- 隐藏历史菜单、Download 事件失败、MP4 校验等用例均通过。

## 3. 代码审查（非仅看测试数字）

审查 diff（父 → 验收 HEAD）：

1. **分辨率语义匹配**：`ORIGINAL_SIZE_MENU_ITEM` 正则（`flow_result.py:23-29`）匹配可选前缀 `720p/1K/…` + `Original size`，不匹配 `2K Upscaled` / `4K Upscaled`；`download_generation_result()` 用 `_wait_for_unique_visible_menu_item(page, ORIGINAL_SIZE_MENU_ITEM, ...)`，仍限可见 `role=menu`、带超时、0/多项 fail-closed、诊断计数由 `diagnostic_label="Original size option"` 表达。**符合要求。**
2. **真实标签上报**：选中后读 `resolution.inner_text()`（失败回退 aria-label），返回 `resolution_kind="ORIGINAL_SIZE"`、`selected_resolution_label=<真实标签>`；下载文件名默认 `flow_original_size.mp4`。**不把 `1K Original size` 伪装为 720p。**
3. **台账字段**：`micro_visual_pipeline.py` 成功路径写入 `downloaded_resolution_kind`/`downloaded_resolution_label`；失败路径（含下载失败）写入 `downloaded_mp4_path/sha256=None` 与同样两个分辨率字段，便于区分“计划 720p”与“实际选项”。**符合要求。**
4. **保持既有门禁**：等待、隐藏菜单隔离、下载监听先于唯一一次分辨率点击、MP4 校验（`.mp4`、非 `.crdownload`、路径在 job 目录、大小稳定、moov at end 兼容）、状态分层均未削弱。
5. **临时产物**：测试 MP4 fixture 使用 pytest `tmp_path`，测试后 worktree 根目录无 `source.mp4`，git status=0。**符合要求。**

未发现已证实缺陷；所有审查结论基于当前 HEAD 源码与测试证据，未接触真实 Flow UI。

## 4. 停止与未变更声明

未运行 BAT / Flow Generate/Extend/Resume / 真实视频 Download / 上传 / Save / Publish / Schedule / Delete；未消耗 Flow 点数；未启动/关闭/重启/切换任何 Edge、Flow、uploader 会话；未修改任何源码/测试/配置；未合并任何 PR。报告与证据仅写入独立诊断分支。

**最终状态：PASS（本地定向验收）。** 本次不含真实生产授权，已停止，等待新的明确任务。

报告正文（不含本行）SHA-256: `279fd62bfcd01f134184ab0e7c1cf24b4c7a37457c8ad43e8442600b16bb5d77`
