# PR #12 异步菜单绑定修复独立验收：聚焦 14/15，剩余 1 个为遗留诊断断言陈旧

结论：异步子菜单绑定修复**有效**（`test_original_size_item_waits_for_async_menu_render` 从上轮失败转为通过），4 个错误文案断言也已对齐；聚焦文件现为 **15 tests / 14 passed / 1 failed**。唯一剩余失败是 `tests L344` 的**遗留旧诊断断言**（`"page_exact_role_matches" in str(exc.value)`），非生产行为回归：该用例的 fail-closed 语义全部正确（state=DOWNLOAD_FAILED、`page.clicks == ["Download"]`、未点击任何 Upscaled）。聚焦未全通过，按任务**未运行全套回归**，未自行修复。

---

## 1. 环境与隔离

| 项 | 值 |
|---|---|
| 精确 HEAD | `4dc20ebdc6475af0e97d3a2a699bb8d7adc9dc19`（与目标一致，HEAD 校验 `True`） |
| 提交链 | `4d453648…` → `40d219b…`（生产：等待 trigger 绑定菜单渲染，仅 src +50/-3）→ `4dc20eb…`（测试：断言对齐，仅 tests +4/-4）；`4d453648…` 为 `4dc20eb…` 祖先（merge-base --is-ancestor exit 0） |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\accept-pr12-4dc20eb-20261201`（新建、detached、精确 checkout） |
| Import 路径 | `wechat_video.__file__` = `...\accept-pr12-4dc20eb-20261201\src\wechat_video\__init__.py` |
| git status（前 / 后） | 前 **0** / 后 **CLEAN** |
| 脏工作区 | `micro-visual-phase1` 全程未触碰（HEAD `cb60536…`，status **37** 不变） |
| 生产 worktree / 私有配置 | `pr12-bat3-prodretest-20261130` 未触碰 |

## 2. Commit / diff 审查（父 `4d453648…` → 目标 HEAD）

| 文件 | + | - |
|---|---|---|
| `src/wechat_video/micro_visual_flow_result.py` | 50 | 3 |
| `tests/test_micro_visual_download_flow.py` | 4 | 4 |

与任务描述一致：仅这 2 个文件。生产侧新增 `_wait_for_menu_for_trigger(..., timeout_ms)`，下载路径在 `item.click()` 后经该函数等待并按 `id / aria-labelledby` 绑定分辨率子菜单；两条 More options 结果卡入口同样改用该等待；仅重试 `matched_menus=0`，缺少可及性关系或匹配到多个仍立即 fail-closed；未见页面级 Download/Original size 搜索，未见唯一项选择/Upscaled 排除/下载监听/MP4 校验改动。

## 3. 命令与结果

| 命令 | exit | 结果 |
|---|---|---|
| `pytest -q tests/test_micro_visual_download_flow.py` | **1** | **15 tests / 14 passed / 1 failed / 0 errors / 0 skipped**（JUnit XML） |
| `pytest -q tests/test_micro_visual_*.py` | **未运行** | 聚焦未全通过，按任务停止 |
| `python -m compileall -q src/wechat_video tests` | **0** | 无输出 |

## 4. 菜单与下载场景逐项证据（聚焦 15 项）

| 场景 | 用例 | 结果 |
|---|---|---|
| 异步子菜单延迟出现（reveal_after_waits=2，至少两次 wait 后渲染） | test_original_size_item_waits_for_async_menu_render | **PASS**：`page.wait_calls >= 2`、`DOWNLOAD_SUCCESS`、`clicks.count("720p Original size") == 1`；绑定仍只连到刚点击的 Download menuitem（子菜单 `aria-labelledby="download-item"` 对应 trigger `id="download-item"`） |
| 历史卡片菜单隔离 | test_download_ignores_another_historical_cards_open_menu | **PASS**：另插入 `historical-menu`，仍只在 `target-menu` 点击 Download |
| legacy 720p Original size | test_download_uses_legacy_720p_original_size_after_listener | **PASS**：`clicks == ["Download","720p Original size"]`，监听先于点击注册 |
| 新版 1K Original size | test_new_1k_original_size_label_is_selected_and_reported | **PASS**：在 1K/2K/4K 中仅选 `1K Original size` |
| Upscaled-only 拒绝 | test_upscaled_only_menu_fails_closed_without_selecting_upscale | **PASS**：`expected exactly one Original size option... visible_match_count=0`，未点击 Upscaled |
| 0 个 Original size | test_download_fails_closed_when_original_size_item_is_absent | **PASS**：同上，count=0 |
| 多个 Original size | test_multiple_original_size_labels_fail_closed | **PASS**：同上，count=2 |
| 活动菜单内重复 Original size | test_download_fails_closed_when_active_menu_has_duplicate_original_size_items | **FAIL**（仅 L344 诊断断言，见第 5 节） |
| 无下载事件 | test_download_fails_closed_without_browser_download_event | **PASS** |
| 无重复点击 | test_no_duplicate_720p_click | **PASS** |
| 陈旧文件不作为当前结果 | test_stale_file_is_not_current_result | **PASS** |
| MP4 校验（moov 非尾部仍有效） | test_moov_not_at_end_is_still_valid | **PASS** |
| CDP 已保存文件在 save_as 异常时仍被接受 | test_cdp_saved_file_is_accepted_when_save_as_raises | **PASS** |
| 状态分类（生成/下载状态独立） | test_generation_and_download_states_remain_independent | **PASS** |
| 下载错误不写入 flow_platform_error | test_download_error_is_not_recorded_as_flow_platform_error | **PASS** |

隐藏菜单由 `_FakePage.hidden_resolution_menus` 建模，进而在上述唯一性/拒绝场景中被覆盖（不可见菜单被剔除）。

## 5. 唯一失败的定位与分类

- 用例：`test_download_fails_closed_when_active_menu_has_duplicate_original_size_items`（tests L332-345）
- 失败断言位置：**tests L344**，`assert "page_exact_role_matches" in str(exc.value)`
- 实际：`str(exc.value)` = `expected exactly one Original size option in the selected card's menu; visible_match_count=2`
- 该用例其余断言均通过：`pytest.raises(match=...)`（L338 已对齐新文案）、`exc.value.state == DOWNLOAD_FAILED`（L342）、`page.clicks == ["Download"]`（L343，即未点击任何 Original/Upscaled）。
- 生产位置：`src/wechat_video/micro_visual_flow_result.py:170-174`（`_wait_for_scoped_menu_item` 统一下发统一文案，附带的诊断仅由旧版页面级 `_wait_for_unique_visible_menu_item`（L243-252）产出）。
- 分类：**测试期望陈旧（遗留诊断断言）**。作用域化下载路径不再附带页面级 `diagnostics={...page_exact_role_matches...}`，而测试 L344 仍要求该键出现。行为语义 fail-closed 正确、状态与点击均符合预期，**非生产行为回归**、非 fake 的 Playwright 语义问题、非异步绑定问题。

## 6. 明确确认

- 未进行任何浏览器或生产操作：未启动 Flow/Edge/任何浏览器、未登录/扫码、未运行 BAT、未 Generate、未执行 continuation、未真实下载/上传/Save/Publish。
- 只读验收：未改源码/测试/配置/BAT、未 amend/force-push、未合并或变更 PR 状态；未触碰脏 `micro-visual-phase1`（37）、既有 production worktree、私有配置与既有诊断分支；未自行修复。
- 本轮仅代码验收，不含真实 Flow 生产复测授权。

报告正文（不含本行）SHA-256: `279eac5d7b8072cac178a155ef01b93a9731c481c842f42666ed535261ce2ccf`