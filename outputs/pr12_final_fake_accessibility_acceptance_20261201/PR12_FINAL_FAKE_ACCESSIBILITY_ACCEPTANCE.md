# PR #12 旧结果定位 fake accessibility 语义补全独立验收：聚焦 28/28，全套 339 项无新增失败

结论：本轮唯一改动（`tests/test_micro_visual_root_cause_fixes.py` 补齐 `_FakeMenuButton.get_attribute`、`_FakeMenu` 的 `id/aria-labelledby` 以及显式归属关系）**有效**。上轮唯一失败 `test_result_locator_uses_aria_tile_and_download_menu` 现已通过。聚焦命令 **28 tests / 28 passed / 0 failed / 0 errors / 0 skipped**（exit 0）；全套 `tests/test_micro_visual_*.py` **339 tests / 324 passed / 15 failed**（exit 1），与基线 `63784d1…` / `4d45364…` 对照**新增失败 0**，本轮修复了该基线 fake 失败 1 项；`compileall` exit 0。**无生产代码改动**，未放松菜单 aria 绑定约束。

---

## 1. 环境与隔离

| 项 | 值 |
|---|---|
| 精确 HEAD | `f5a32be057615af790f00ea6058ab6682d3c0915`（`git rev-parse HEAD` 一致，`MATCH=True`） |
| 父提交 | `985cee43178cee6aa482ce5831bbdaa35fdead06` |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\accept-pr12-f5a32be-20261201`（新建、detached、精确 checkout） |
| Import 路径 | `wechat_video.__file__` = `...\accept-pr12-f5a32be-20261201\src\wechat_video\__init__.py` |
| git status（前 / 后） | 前 **0** / 后 **CLEAN** |
| 运行时夹具 | 只读复制两个 gitignored 运行时路径，SHA-256 校验一致，复制后仍 CLEAN |
| 脏 `micro-visual-phase1` | 未触碰：HEAD `cb60536ea2b6afc29a861f58ce5e17ad4fef2487`、status **37** 项不变 |
| 生产 worktree / 私有配置 | 未触碰（仅只读复用 venv 与两个夹具） |

## 2. Commit / diff 审查

本轮 `f5a32be`（"Complete menu accessibility attributes in result locator fake"）仅：

| 文件 | + | - |
|---|---|---|
| `tests/test_micro_visual_root_cause_fixes.py` | 21 | 2 |

实际改动仅补 fake 契约：`_FakeMenuButton.get_attribute('id') -> 'fake-more-options-trigger'`；`_FakeMenu` 增加 `menu_id` / `aria-labelledby` / `get_attribute`；打开的 Download 菜单显式设置 `aria-labelledby='fake-more-options-trigger'`。**无生产代码、无 fuzzy matching 测试、无配置/BAT 改动。**

累计（`63784d1..f5a32be`）仅 3 个文件：`src/wechat_video/micro_visual_flow_result.py` +180/-62、`tests/test_micro_visual_prompt_matching.py` +234、`tests/test_micro_visual_root_cause_fixes.py` +21/-2。

## 3. 命令与结果

| # | 命令（隔离 worktree 根目录，`PYTHONPATH=<wt>\src`、`PYTHONDONTWRITEBYTECODE=1`） | exit | 结果 |
|---|---|---|---|
| 1 | `pytest -q tests/test_micro_visual_prompt_matching.py tests/test_micro_visual_download_flow.py tests/test_micro_visual_root_cause_fixes.py` | **0** | **28 tests / 28 passed / 0 failed / 0 errors / 0 skipped** |
| 2 | `pytest -q tests/test_micro_visual_*.py`（31 文件，聚焦全通过后运行） | **1** | **339 tests / 324 passed / 15 failed / 0 errors / 0 skipped**；新增失败 **0**（见第 5 节） |
| 3 | `python -m compileall -q src/wechat_video tests` | **0** | 无输出 |

聚焦逐文件：`prompt_matching` **4/4 PASS**；`download_flow` **15/15 PASS**；`root_cause_fixes` **9/9 PASS**（含本轮修复的 `test_result_locator_uses_aria_tile_and_download_menu`）。

## 4. Fuzzy / 菜单绑定关键要求逐项确认

| 要求 | 证据 | 结果 |
|---|---|---|
| 中英文大小写/空白/标点变体相似度 | `test_prompt_similarity_normalizes_cosmetic_ui_differences` PASS；独立探针（同一实现）：英文大小写/破折号变体 1.0，中文全角标点/空格变体 1.0 | PASS |
| 多候选取最高分卡片（非第一张、非 exact） | `test_locator_selects_highest_fuzzy_match_not_exact_only` PASS：3 卡选中 index **2**，`more_clicks=[2]`；独立中文 4 卡探针：top `[{2,1.0},{1,0.863907},{3,0.076879},{0,0.053181}]`，选中 index **2** | PASS |
| `< 0.70` 不点 More options | `test_locator_fails_closed_when_all_prompt_scores_are_too_low` PASS：`more_clicks==[]`；独立探针 best=0.053181 → `RESULT_NOT_LOCATED`、`more_clicks==[]` | PASS |
| 最高分并列不任意选择 | `test_locator_fails_closed_on_exactly_tied_top_candidates` PASS：`RESULT_NOT_LOCATED`、reason 含 `tied`、`more_clicks==[]`；独立探针 1.0/1.0 同样拒绝 | PASS |
| `tile_index` / `menu_id` / `score` 与实际最高候选一致 | 单测断言 `tile_index=2`、`menu_id="selected-menu-2"`、score ≥ threshold、`top[0].tile_index==2`；独立探针返回一致 | PASS |
| 历史卡片菜单隔离，仍通过明确 aria 关系绑定 | fake 点击 More options 时同时存在 `historical-menu`（归属 other trigger）与 `selected-menu-N`（归属 `more-options-N`）；返回 `menu_id="selected-menu-2"`，且生产 `_menu_for_trigger` 仍按 `aria-controls/aria-labelledby` 绑定、无页面级回退 | PASS |
| 原下载流程 15 个场景全部通过 | `tests/test_micro_visual_download_flow.py` **15/15 PASS**（异步菜单、历史卡隔离、720p、1K、Upscaled-only/缺失/重复 fail-closed、隐藏菜单、无下载事件、无重复点击、陈旧文件、moov/CDP、状态独立、下载错误不记平台错误） | PASS |

## 5. 基线旧 fake 测试单独结果 & “未放松生产约束”检查

| 用例 | 基线 `63784d1` | 本 HEAD `f5a32be` | 说明 |
|---|---|---|---|
| `tests.test_micro_visual_root_cause_fixes::test_result_locator_uses_aria_tile_and_download_menu` | FAIL：`AttributeError: '_FakeMenuButton' object has no attribute 'get_attribute'` @ `micro_visual_flow_result.py:70` | **PASS** | 本轮仅补齐 fake 的 Playwright accessibility 契约（`get_attribute`、`id/aria-labelledby`） |

生产约束未放松：`_menu_for_trigger` 仍要求显式 aria 关系、缺失/模糊仍 fail-closed，重试只限 `matched_menus=0`；`download_generation_result` 仍按 scoped menuitem 选唯一 Original size、排除 Upscaled、监听先于点击、MP4 校验不变。本轮 diff 无生产代码变更。

## 6. 全套回归对照（无新增失败）

| 指标 | `4d45364` 基线 | `63784d1` 基线 | `f5a32be` 目标 |
|---|---|---|---|
| tests / passed / failed | 335 / 314 / 21 | 335 / 319 / 16 | 339 / 324 / 15 |
| 新增 vs `63784d1` | — | — | **0** |
| 修复 vs `63784d1` | — | — | **1**（上述旧 fake 用例） |

15 个失败（与基线同项同文案）：`micro_visual_download` 2（config 校验文案）、`micro_visual_env_isolation` 2（reuse_existing_only / 外部 root）、`micro_visual_guard_identity` 1（FAILED_DRAFT_SAVE）、`micro_visual_page_binding` 7（`KeyError: 'selected_title_sha256'`）、`micro_visual_page_selection` 2（save button not interactable）、`micro_visual_unified` 1（本机 `FileNotFoundError [WinError 2]`）。均与本轮/本 PR 模糊匹配改动无关。

## 7. 明确确认

- 只读验收：未改源码/测试/配置/BAT；未 amend/force-push；未合并/变更 PR。
- 无浏览器/生产操作：未启动 Flow/Edge/任何浏览器、未登录/扫码、未 BAT/Generate/continuation、未真实下载/上传/Save/Publish。
- 未触碰脏 `micro-visual-phase1`（37）、既有 production worktree、私有配置、历史诊断分支。

报告正文（不含本行）SHA-256: `043614a0f299ff02891bafdd0d59cad0d1a1d3d6dd3609b6e83ce5994a5272ed`