# PR #12 最后一处过时诊断断言修复独立验收：聚焦 15/15 全通过，全套 335 项无新增失败

结论：本轮唯一改动（把 `page_exact_role_matches` 旧诊断断言替换为 `visible_match_count=2`）**有效且范围正确**。聚焦文件 `tests/test_micro_visual_download_flow.py` 现为 **15 tests / 15 passed / 0 failed / 0 errors / 0 skipped**（exit 0），异步菜单延迟出现、历史卡片隔离、720p/1K、Upscaled-only/缺失/重复项的 fail-closed 全部逐项通过。因聚焦全通过，按要求继续运行全套 `tests/test_micro_visual_*.py`：**335 tests / 319 passed / 16 failed**（exit 1），但以 `4d45364…` 为基线对照，这 16 项**全部是基线已有的同项同文案失败**，本轮与前一提交合计**新增失败 0 项**，并修复基线中的 5 项聚焦失败。`compileall` exit 0。未改代码；未启动任何浏览器或生产操作。

---

## 1. 环境与隔离

| 项 | 值 |
|---|---|
| 精确 HEAD | `63784d185e21e480d3eb229c6507ce0a4436faaf`（`git rev-parse HEAD` 与目标逐字符一致，`MATCH=True`） |
| 父提交 | `4dc20ebdc6475af0e97d3a2a699bb8d7adc9dc19` |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\accept-pr12-63784d1-20261201`（新建、detached、精确 checkout） |
| Import 路径 | `wechat_video.__file__` = `...\accept-pr12-63784d1-20261201\src\wechat_video\__init__.py`（确认为隔离 worktree，非其他工作区） |
| git status（前 / 后） | 前 **0** / 后 **CLEAN** |
| 基线对照 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\baseline-pr12-4d45364-full-20261201`（新建、detached 于 `4d453648…`，仅用于比较，status 前 0 / 后 CLEAN） |
| 脏工作区 `micro-visual-phase1` | 全程未触碰：HEAD `cb60536ea2b6afc29a861f58ce5e17ad4fef2487`、status **37** 项保持不变 |
| 生产 worktree / 私有配置 | `pr12-bat3-prodretest-20261130` 未改动（仅读取其 venv 解释器与运行时夹具） |
| 运行时夹具 | 从生产 worktree **只读复制**两个被 `.gitignore` 覆盖的路径（`runtime/upstream_article_packages/100000884_0/20261124T145207-d1e7fee3` 目录、`runtime/micro_visual_article/20261128_…/planner/summary.json`），逐文件 SHA-256 校验一致；复制后 worktree 仍为 CLEAN |

## 2. Commit / diff 审查

本轮提交 `63784d1`（"Assert scoped duplicate count instead of page-wide diagnostics"）相对父 `4dc20eb`：

| 文件 | + | - |
|---|---|---|
| `tests/test_micro_visual_download_flow.py` | 1 | 1 |

实际 patch 仅一行，且只在该用例内：

```diff
-    assert "page_exact_role_matches" in str(exc.value)
+    assert "visible_match_count=2" in str(exc.value)
```

`git show --name-only 63784d1` 仅列出该测试文件；**无生产代码、配置、BAT、其他测试改动**。与任务描述"只替换该旧断言、不改生产代码和其他测试逻辑"完全一致。

PR 分支自上一轮已验收 HEAD `4d453648…` 起的累计 diff（`4d45364..63784d1`，用于完整性）仅 2 个文件：

| 文件 | + | - |
|---|---|---|
| `src/wechat_video/micro_visual_flow_result.py` | 50 | 3 |
| `tests/test_micro_visual_download_flow.py` | 5 | 5 |

## 3. 命令与结果

| # | 命令（在隔离 worktree 根目录，`PYTHONPATH=<wt>\src`、`PYTHONDONTWRITEBYTECODE=1`） | exit | 结果 |
|---|---|---|---|
| 1 | `pytest -q tests/test_micro_visual_download_flow.py` | **0** | **15 tests / 15 passed / 0 failed / 0 errors / 0 skipped**（JUnit XML） |
| 2 | `pytest -q tests/test_micro_visual_*.py`（30 个文件，聚焦全通过后才运行） | **1** | **335 tests / 319 passed / 16 failed / 0 errors / 0 skipped**；无新增失败（见第 4 节） |
| 3 | `python -m compileall -q src/wechat_video tests` | **0** | 无 stdout/stderr 输出 |
| 4 | 基线对照：同一全套命令 @ `4d453648…` | **1** | **335 tests / 314 passed / 21 failed**；与目标失败的差集为：新增 0、修复 5 |

聚焦轮次无 traceback（全部通过）。全套首个 traceback（逐行模式，供定位）：

```
E   AssertionError: assert 'inside the project root' in 'edge_profile_dir may be external only when reuse_existing_only=true and an absolute path is configured'
C:\...\accept-pr12-63784d1-20261201\tests\test_micro_visual_download.py:571: AssertionError
```

## 4. 聚焦 15 项逐项确认

全部 PASS。用例名与关键断言（断言均来自实际运行的测试文件）：

| # | 场景 | 用例 | 关键断言 / 结果 |
|---|---|---|---|
| 1 | legacy 720p Original size（监听先于点击） | `test_download_uses_legacy_720p_original_size_after_listener` | PASS；`events == ["listener_registered"]`、`clicks == ["Download","720p Original size"]`、`DOWNLOAD_SUCCESS`、sha256 非空、`resolution_kind=ORIGINAL_SIZE`、文件落盘 |
| 2 | 历史卡片已展开菜单隔离 | `test_download_ignores_another_historical_cards_open_menu` | PASS；插入 `historical-menu` 后仍 `clicks == ["Download","720p Original size"]`、`DOWNLOAD_SUCCESS` |
| 3 | 异步子菜单延迟出现 | `test_original_size_item_waits_for_async_menu_render` | PASS；`reveal_after_waits=2`、`wait_calls >= 2`、`DOWNLOAD_SUCCESS`、仅点击 1 次 Original size |
| 4 | 新版 1K Original size | `test_new_1k_original_size_label_is_selected_and_reported` | PASS；在 1K/2K/4K 中仅点 `1K Original size`、报告 `ORIGINAL_SIZE`、文件名正确 |
| 5 | Upscaled-only fail-closed | `test_upscaled_only_menu_fails_closed_without_selecting_upscale` | PASS；`expected exactly one Original size option.*visible_match_count=0`，`clicks == ["Download"]`（未点 Upscaled） |
| 6 | 多个 Original size fail-closed | `test_multiple_original_size_labels_fail_closed` | PASS；`visible_match_count=2`，`clicks == ["Download"]` |
| 7 | 缺失 Original size fail-closed | `test_download_fails_closed_when_original_size_item_is_absent` | PASS；`visible_match_count=0`、`state=DOWNLOAD_FAILED`、`clicks == ["Download"]` |
| 8 | 活动菜单内重复 Original size fail-closed | `test_download_fails_closed_when_active_menu_has_duplicate_original_size_items` | PASS；`visible_match_count=2`（match 与显式断言双确认）、`state=DOWNLOAD_FAILED`、`clicks == ["Download"]` |
| 9 | 无浏览器下载事件 | `test_download_fails_closed_without_browser_download_event` | PASS；`DOWNLOAD_FAILED`、仅点击 Download |
| 10 | 陈旧文件不作为当前结果 | `test_stale_file_is_not_current_result` | PASS；返回 `flow_new.mp4`，旧文件字节未变 |
| 11 | 无重复点击 | `test_no_duplicate_720p_click` | PASS；`clicks.count("720p Original size") == 1` |
| 12 | MP4 moov 非尾部仍有效 | `test_moov_not_at_end_is_still_valid` | PASS；`_mp4_ok` 为真 |
| 13 | CDP 已保存文件在 save_as 抛错时仍接受 | `test_cdp_saved_file_is_accepted_when_save_as_raises` | PASS；`DOWNLOAD_SUCCESS`、sha256 非空 |
| 14 | 生成/下载状态独立 | `test_generation_and_download_states_remain_independent` | PASS（`classify_states` 组合断言） |
| 15 | 下载错误不记为 Flow 平台错误 | `test_download_error_is_not_recorded_as_flow_platform_error` | PASS |

隐藏菜单（`hidden_resolution_menus`）在 #4 中建模为 2 个不可见菜单并被正确剔除；异步绑定仍只连接刚点击的 Download menuitem（子菜单 `aria-labelledby="download-item"` ↔ trigger `id="download-item"`）。

## 5. 全套 16 个失败：均为基线已有，新增 0

对照方式：在全新 worktree 精确 checkout `4d453648…`（本轮改动与上一轮生产改动之前），用**完全相同**的命令、环境与运行时夹具运行 30 个 `test_micro_visual_*.py`，再与目标 HEAD 的失败集合做差集。

| 指标 | `4d45364…`（基线） | `63784d1…`（目标） |
|---|---|---|
| tests | 335 | 335 |
| passed | 314 | 319 |
| failed | 21 | 16 |
| 新增失败 | — | **0** |
| 修复失败 | — | **5**（即聚焦文件中的 5 项） |
| 同项同文案失败 | — | **16** |

16 个失败按文件归类（目标与基线消息逐字一致）：

| 文件 | 数量 | 实际错误 / 位置 |
|---|---|---|
| `tests.test_micro_visual_download` | 2 | `assert 'inside the project root' in 'edge_profile_dir/session_file may be external only when reuse_existing_only=true ...'` @ `tests/test_micro_visual_download.py:571`（配置校验文案漂移） |
| `tests.test_micro_visual_env_isolation` | 2 | 配置字典多出 `reuse_existing_only: True` @ `:54`；`len([]) == 0` @ `:84`（外部根扫描） |
| `tests.test_micro_visual_guard_identity` | 1 | `FAILED_DRAFT_SAVE != DRAFT_SAVED` @ `:242` |
| `tests.test_micro_visual_page_binding` | 7 | `KeyError: 'selected_title_sha256'` @ `src/wechat_video/micro_visual_upload_adapter.py:530` |
| `tests.test_micro_visual_page_selection` | 2 | `MicroVisualUploadError: target page save button is not interactable (not enabled)` @ `src/wechat_video/micro_visual_upload_adapter.py:433` |
| `tests.test_micro_visual_root_cause_fixes` | 1 | `AttributeError: '_FakeMenuButton' object has no attribute 'get_attribute'` @ `src/wechat_video/micro_visual_flow_result.py:70`（该测试自带 fake 未实现 `get_attribute`，基线同样失败） |
| `tests.test_micro_visual_unified` | 1 | `FileNotFoundError: [WinError 2]` @ `subprocess.py:1538`（本机环境命令缺失） |

分类说明：这些失败分布在配置校验、上传页绑定/Save 按钮、guard 状态、CLI 子进程与另一测试文件的旧 fake 上，**与本轮唯一改动（1 行测试断言）无因果关系**；且它们在 `4d45364…` 基线中已同项同文案存在，因此不是本 PR 链引入的回归，也不属于本轮验收范围。`test_micro_visual_root_cause_fixes` 中的 `_FakeMenuButton.get_attribute` 属于该测试 fake 未跟上生产 `_menu_for_trigger` 的访问器契约（Playwright Locator 本身具备 `get_attribute`），是基线遗留的 fake 完整性问题。

## 6. 明确确认

- **只读验收**：未修改源码、测试、配置或 BAT；未 commit/amend/force-push 到 PR 分支；未合并、未变更 PR 状态；未自行修复任何失败。
- **无浏览器/生产操作**：未启动 Flow、Edge 或任何浏览器；未登录/扫码；未运行 BAT；未 Generate；未执行 continuation；未真实下载/上传/Save/Publish。全套测试均为本地 fake/单元测试。
- **未触碰**：脏 `micro-visual-phase1`（HEAD `cb60536…`、37 项不变）、既有 production worktree、私有配置、既有诊断分支与历史报告。
- 本轮仅沿用生产 worktree 的 venv 解释器并只读复制两个 gitignored 运行时夹具（SHA-256 一致），隔离 worktree 前后 status 均 0/CLEAN。

报告正文（不含本行）SHA-256: `41eb9f61b3513a4bd87c76b4c731456ff567187ac8345e23f81fda0d9193b963`