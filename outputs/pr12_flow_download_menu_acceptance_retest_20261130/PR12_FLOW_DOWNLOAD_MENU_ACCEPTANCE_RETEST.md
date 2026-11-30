# PR #12 Flow 下载菜单测试同步后复测：PASS

结论：**PASS**。上轮 2 项失败测试在新契约下全部通过；19 文件定向回归 173/173 通过，compileall 通过。纯本地验收：未运行 BAT、未操作浏览器、未改源码/测试。

---

## 1. 基线与隔离

| 项 | 值 |
|---|---|
| 唯一验收 HEAD | `ca53e35aa18caad85b50863c7d17bbe565fc5044`（PR #12 实时一致；父 `bf73d03e…`） |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\pr12-flow-download-menu-acceptance-retest-20261130`，detached，HEAD 同上 |
| 相对父提交变更 | 仅 `tests/test_micro_visual_root_cause_fixes.py`、`tests/test_micro_visual_upstream_and_flow_id.py`（与任务描述一致；生产源码未改） |
| venv / 导入 | 仅使用该 worktree 内 junction 的兼容 venv；`wechat_video.__file__` = `...\pr12-flow-download-menu-acceptance-retest-20261130\src\wechat_video\__init__.py` |
| 测试前/后状态 | 均 status=0（无 tracked/untracked 残留；测试生成的未跟踪 `source.mp4`（132 B，SHA `589b5cab…67eb`）已作为测试临时产物清除） |
| 原始工作区 | 全程未进入/未改动，`cb60536…` / status **37**；未使用任何私有配置、凭据、Cookie、Token、CDP 或浏览器会话 |

## 2. 定向回归

命令（19 文件，原样执行，未扩大集合）：
```
pytest -q tests/test_micro_visual_download_flow.py tests/test_micro_visual_flow_guard.py tests/test_micro_visual_planner_schema.py tests/test_micro_visual_content_summary.py tests/test_micro_visual_summary_and_cli.py tests/test_micro_visual_article_theme_pipeline.py tests/test_micro_visual_integration.py tests/test_micro_visual_pipeline_pending.py tests/test_micro_visual_identity_ledger.py tests/test_micro_visual_upstream_and_flow_id.py tests/test_micro_visual_unified_integration.py tests/test_micro_visual_continuation.py tests/test_micro_visual_root_cause_fixes.py tests/test_micro_visual_v302.py tests/test_planner_summary_contract.py tests/test_micro_visual_browser.py tests/test_micro_visual_upload_adapter.py tests/test_micro_visual_identity_preflight.py tests/test_micro_visual_upload_lifecycle.py
```
结果：**exit 0，173 项 / 173 passed / 0 failed / 0 error**。完整 stdout/stderr 与命令见证据文件。

上轮两项失败现已通过：
- `tests/test_micro_visual_upstream_and_flow_id.py::test_failed_generation_event_keeps_generation_id`（新契约显式 `failure_stage="FLOW_PLATFORM"`，并断言 `workflow_error is None`）。
- `tests/test_micro_visual_root_cause_fixes.py::test_result_locator_uses_aria_tile_and_download_menu`（替身改为可见 `role=menu` + exact `role=menuitem` 结构，仍走生产选择器）。

菜单场景覆盖（`test_micro_visual_download_flow.py` 12 项，均通过；另 `test_micro_visual_flow_guard.py`、`test_micro_visual_root_cause_fixes.py` 相关用例通过）：
- 唯一可见 720p 项成功选择一次并完成 MP4 校验；
- 延迟出现的菜单项等待成功（非固定 500ms 单次判定）；
- 隐藏的历史/重复 DOM 项不制造可见歧义；
- 活动菜单 0 项 / 2 项可见 720p 均 fail-closed，不点击任意项；
- 下载事件失败不重试 720p 点击；
- `flow_result_state=RESULT_LOCATED` 与 `download_state=DOWNLOAD_FAILED` 独立，`failure_stage=DOWNLOAD`，下载错误写入 `workflow_error` 不进 `flow_platform_error`（上轮失败测试已验证平台阶段才写 `flow_platform_error`）。

`python -m compileall -q src/wechat_video tests/test_micro_visual_download_flow.py tests/test_micro_visual_upstream_and_flow_id.py tests/test_micro_visual_root_cause_fixes.py`：**exit 0**，无输出。

## 3. 无改动与无生产声明

- 测试执行未改写任何 tracked 文件；源码/测试工作区 `git status` 前后均为 0。
- 未运行 BAT、Flow Generate/Extend/Resume、真实视频 Download、微信上传、Save、Publish、Schedule、Delete；未消耗 Flow 点数。
- 未启动/关闭/重启/切换任何 Edge、Flow 或 uploader 浏览器会话；未访问 Cookie/Token/session secrets。
- 未合并任何 PR，未覆盖其他 worktree。

**最终状态：PASS（本地定向回归复测）。** 本次不含真实生产授权，已停止，等待新的明确任务。

报告正文（不含本行）SHA-256: `d8ed1c3ee4a19dca4841a22c6f21a6028c9313664e4002ed392cc68b964b2dc3`
