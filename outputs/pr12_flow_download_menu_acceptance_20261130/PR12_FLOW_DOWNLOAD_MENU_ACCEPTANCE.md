# PR #12 Flow 下载菜单唯一定位与状态分层：本地验收报告

结论：**FAILED（定向测试 2 项失败）**。代码审查显示实现符合任务口径，但两项测试为旧契约/旧替身，需开发侧更新；本 Agent 未改代码/测试、未运行 BAT、未操作任何浏览器。

---

## 1. 基线与隔离

| 项 | 值 |
|---|---|
| 验收 HEAD | `bf73d03e68ffbe5fdb5c491c53b07a9bf1983c9c`（PR #12 实时一致，保持 Draft/Open） |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\pr12-flow-download-menu-acceptance-20261130`，detached，status=0（无 overlay） |
| venv / 导入 | junction 复用原 `.venv`；`wechat_video.__file__` 指向该 worktree 的 `src/wechat_video/__init__.py` |
| 原始工作区 | 全程未进入/未改动，仍 37 项未提交状态（本任务不需要私有配置、CDP 或凭据） |
| 变更文件（vs 父 `968fad0…`） | `micro_visual_flow_identity.py`、`micro_visual_flow_result.py`、`micro_visual_pipeline.py`、`tests/test_micro_visual_download_flow.py` |
| 关键文件 SHA-256 | `micro_visual_flow_result.py` `524975fee9b7e9dbed9993e48c3aeb4b91d6c393a345590d4c7d493665403bd4`；`micro_visual_pipeline.py` `20fd72ac1fcfeabe09a5b63b1e1f4957fe43fa785a181b6b5be9e900a900419e`；`micro_visual_flow_identity.py` `24b090622d19273ecb72d5c4fa4cac294fe5f0e29e378678c576cc08ba20ec5e`；`tests/test_micro_visual_download_flow.py` `283fcc2d4c85dba2fabdad15d95f6a0725c569bbbf6c63eacaf1ea85b47f7ca2` |

## 2. 定向测试

命令（19 文件，原样执行，未扩大集合）：
```
pytest -q tests/test_micro_visual_download_flow.py tests/test_micro_visual_flow_guard.py tests/test_micro_visual_planner_schema.py tests/test_micro_visual_content_summary.py tests/test_micro_visual_summary_and_cli.py tests/test_micro_visual_article_theme_pipeline.py tests/test_micro_visual_integration.py tests/test_micro_visual_pipeline_pending.py tests/test_micro_visual_identity_ledger.py tests/test_micro_visual_upstream_and_flow_id.py tests/test_micro_visual_unified_integration.py tests/test_micro_visual_continuation.py tests/test_micro_visual_root_cause_fixes.py tests/test_micro_visual_v302.py tests/test_planner_summary_contract.py tests/test_micro_visual_browser.py tests/test_micro_visual_upload_adapter.py tests/test_micro_visual_identity_preflight.py tests/test_micro_visual_upload_lifecycle.py
```
- 首次收集失败：缺少运行数据 fixture（article.md / legacy planner summary）；从既有 worktree 复制**运行数据**（非源码）到 gitignored `runtime/` 后重跑，未改任何源码/测试。
- 结果：**exit 1，173 项 / 171 passed / 2 failed**。

失败：
```
tests/test_micro_visual_upstream_and_flow_id.py::test_failed_generation_event_keeps_generation_id
tests/test_micro_visual_root_cause_fixes.py::test_result_locator_uses_aria_tile_and_download_menu
```
代表错误：
- `assert event["flow_platform_error"] == "Audio generation failed"` → 实际为 `None`。新实现按任务要求把非平台错误写入 `workflow_error`，不再填入 `flow_platform_error`；该测试期望与新契约直接冲突。
- `assert located["state"] == RESULT_LOCATED` → 实际 `RESULT_NOT_LOCATED`；测试使用旧 `_FakeLocator(1)` 替身，未适配新的结果卡片/菜单定位逻辑。

`compileall -q src/wechat_video tests/test_micro_visual_download_flow.py`：**exit 0**，无输出。

## 3. 代码审查（静态，逐项对应任务要求）

审查文件：`micro_visual_flow_result.py`、`micro_visual_flow_identity.py`、`micro_visual_pipeline.py` 的 diff（完整 diff 见脱敏证据）。

1. **菜单唯一定位**：`_visible_menu_item_matches()`（:30-51）只从可见 `role=menu` 容器内用 `get_by_role("menuitem", name=name, exact=True)` 取项，并逐个 `is_visible()` 过滤；`_wait_for_unique_visible_menu_item()`（:97-127）带超时轮询，0 项或 >1 项分别抛 `DOWNLOAD_FAILED` 并 fail-closed；没有全页面 `first/last` 猜选。**符合任务要求。**
2. **等待机制**：`timeout_ms` 轮询（:103-127），非单次固定 500ms。**符合。**
3. **诊断分层**：`_menu_item_diagnostics()`（:54-95）记录 `page_exact_role_matches`（全页面 exact 匹配数）、`visible_menu_count`（可见菜单数）、`visible_match_count`，并附可见菜单项标签（:73-78）；错误文本含这些计数；未发现记录 Prompt/Cookie/Token/账号秘密。**符合。**
4. **流程顺序**：`locate_generation_result()`（:130-224）按「结果卡片 → More options → Download → 720p Original size」；`download_generation_result()`（:227-298）在唯一 720p 项点击前注册下载监听，单点击，随后 MP4 完整性/大小稳定性校验（`first==second`、`>0`、可读 MP4、路径在 job 目录内）。**符合。**
5. **状态分层**：`flow_identity.py` 新增 `flow_result_state`、`flow_download_state`、`flow_failure_stage`、`workflow_error`（:66-70、:193-215），`finalize()` 仅在 `failure_stage=="FLOW_PLATFORM"` 时写 `flow_platform_error`，其它错误写入 `workflow_error`。`pipeline.py` 在结果定位成功后设 `generation_evidence=True`、`flow_result_state=RESULT_LOCATED`（:465-470），下载失败设 `download_state=DOWNLOAD_FAILED`、`failure_stage=DOWNLOAD`（:588-590），并用 `generation_evidence`/`downloaded_ok` 独立分类状态（:608-612）。**符合任务要求，不会把下载错误归类为 Flow 生成失败或“没有生成证据”。**

**审查结论**：本轮实现与任务第 2 节口径一致；2 项失败均属测试期望/替身未同步，不是已证实的生产实现缺陷。按规则不修改测试，失败即停止。

## 4. 停止与未变更声明

未运行 BAT/Generate/Extend/Resume/真实 Download/上传/Save/Publish/Schedule/Delete；未创建 Edge 窗口/Profile/Flow 项目或浏览器会话；未连接/操作任何真实浏览器或 CDP；未读取/输出任何私有凭据或配置；未修改任何源码/测试/配置；未合并 PR；未覆盖其他 worktree。报告与证据仅写入独立诊断分支。

**最终状态：FAILED（定向测试 2 项失败）。** 下一步需开发侧同步两项测试到新契约后重新验收；本 Agent 未自行修复。

报告正文（不含本行）SHA-256: `cc353677de472b8da01068a09ec673b464643d9ec6916929a38f675504420503`
