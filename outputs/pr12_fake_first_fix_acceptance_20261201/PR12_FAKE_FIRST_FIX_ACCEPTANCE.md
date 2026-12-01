# PR #12 fake `.first` 修复独立验收：聚焦文件 10 通过 / 5 失败，全为文案陈旧 + 异步绑定缺口

结论：`.first` 修复**有效且最小**（仅 4 行，测试 fake 内），12 项 `AttributeError` 全部消除；聚焦文件 `tests/test_micro_visual_download_flow.py` 现为 **15 tests / 10 passed / 5 failed**。5 个失败中 **4 个为测试期望文案陈旧**（生产 fail-closed 行为正确），**1 个为异步子菜单出现/绑定缺口**（生产代码在点击 Download 后未等待子菜单渲染即绑定）。未自行修复、未改任何代码。

---

## 1. 环境与隔离

| 项 | 值 |
|---|---|
| 精确 HEAD | `4d45364828f18ade55b75532ef456aefe64b9c6a`（与目标一致；父 `446f477b…`） |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\accept-pr12-4d45364-20261201`（新建、detached、精确 checkout，HEAD 校验一致） |
| Import 路径 | `wechat_video.__file__` = `...\accept-pr12-4d45364-20261201\src\wechat_video\__init__.py`（指向该 worktree） |
| git status（前 / 后） | 前 **0** / 后 **CLEAN** |
| 原始脏 worktree | `micro-visual-phase1` 全程未触碰，HEAD `cb60536…`，status **37** 不变 |
| 生产 worktree / 私有配置 | `pr12-bat3-prodretest-20261130` 未触碰（仍仅 `M config/channels_upload.json`） |

## 2. 本轮 commit diff 审查（父 → HEAD）

仅 1 个文件、+4 行，符合任务范围：

```
diff --git a/tests/test_micro_visual_download_flow.py b/tests/test_micro_visual_download_flow.py
index 5d5f6d0..9d55f7e 100644
--- a/tests/test_micro_visual_download_flow.py
+++ b/tests/test_micro_visual_download_flow.py
@@ -53,6 +53,10 @@ class _FakeItems:
     def nth(self, index: int) -> Any:
         return self.items[index]

+    @property
+    def first(self) -> Any:
+        return self.items[0]
+
 
 class _FakeMenu:
```

确认：只改测试 fake 的 `.first`（属性而非方法，返回首个匹配元素），未触碰生产代码、其他测试、配置、BAT。

## 3. 命令与结果

| 命令 | exit | 结果 |
|---|---|---|
| `pytest -q tests/test_micro_visual_download_flow.py` | **1** | **15 tests / 10 passed / 5 failed / 0 errors / 0 skipped**（JUnit XML；pytest 9.2.0） |
| `python -m compileall -q src/wechat_video tests` | **0** | 无输出 |

聚焦测试未全通过，按要求**未运行** `pytest -q tests/test_micro_visual_*.py`，未进行修复，证据记录后停止。

## 4. 15 个用例逐项状态

| # | 用例 | 结果 |
|---|---|---|
| 1 | test_download_uses_legacy_720p_original_size_after_listener | PASS |
| 2 | test_download_ignores_another_historical_cards_open_menu（历史卡片隔离） | PASS |
| 3 | test_original_size_item_waits_for_async_menu_render | **FAIL** |
| 4 | test_new_1k_original_size_label_is_selected_and_reported（1K） | PASS |
| 5 | test_upscaled_only_menu_fails_closed_without_selecting_upscale | **FAIL** |
| 6 | test_multiple_original_size_labels_fail_closed | **FAIL** |
| 7 | test_download_fails_closed_when_original_size_item_is_absent | **FAIL** |
| 8 | test_download_fails_closed_when_active_menu_has_duplicate_original_size_items | **FAIL** |
| 9 | test_download_fails_closed_without_browser_download_event | PASS |
| 10 | test_stale_file_is_not_current_result | PASS |
| 11 | test_no_duplicate_720p_click | PASS |
| 12 | test_moov_not_at_end_is_still_valid | PASS |
| 13 | test_cdp_saved_file_is_accepted_when_save_as_raises | PASS |
| 14 | test_generation_and_download_states_remain_independent | PASS |
| 15 | test_download_error_is_not_recorded_as_flow_platform_error | PASS |

补充说明：历史卡片菜单隔离、legacy 720p、1K Original size、下载事件/陈旧文件/重复点击/MP4/CDP/状态分类均通过；upscaled-only 拒绝用例本身**未选择 Upscaled、正确 fail-closed**（见 5.2）。

## 5. 5 个失败的定位与分类

### 5.1 异步子菜单出现/绑定（生产逻辑缺口，非文案）

- 用例：`test_original_size_item_waits_for_async_menu_render`（tests L271-279）
- 断言位置：tests L274（`download_generation_result(...)` 在用例断言前即抛错；L276-278 未执行）
- 实际错误：`FlowResultError: could not uniquely bind the opened Flow menu to its More options button; matched_menus=0`
- 生产位置：`src/wechat_video/micro_visual_flow_result.py:106`（`_menu_for_trigger`）
- 机制：fake 用 `reveal_after_waits=2` 建模“子菜单在 2 次 `wait_for_timeout` 后才出现”（tests L272；`_FakePage._click_menu_item`/`wait_for_timeout` 见 L145-152、L207-214）。生产 `download_generation_result` 在 `item.click()`（L354）后**立即**调用 `_menu_for_trigger`（L358），此时 `page.menus` 为空 → `get_by_role("menu")` 计数 0 → `matched_menus=0`。即**生产缺少“子菜单渲染前等待/重试”**，不是 fake 的 Playwright 语义问题（`aria-labelledby="download-item"` 关系建模正确，一旦菜单出现即可唯一绑定）。
- 分类：**异步菜单出现/绑定逻辑问题（生产代码）**。

### 5.2 测试期望文案陈旧（生产行为正确）

四例断言均为 `pytest.raises(match=...)` regex 未匹配，实际均正确 fail-closed（`DOWNLOAD_FAILED`，未选择任何 Upscaled、未下载）：

| 用例 | 断言位置 | 期望 regex | 实际文案 | 生产位置 |
|---|---|---|---|---|
| test_upscaled_only_menu_fails_closed_without_selecting_upscale | tests L302 | `Original size option did not become visible` | `expected exactly one Original size option in the selected card's menu; visible_match_count=0` | `micro_visual_flow_result.py:133-137` |
| test_multiple_original_size_labels_fail_closed | tests L315 | `ambiguous visible Original size option` | 同上，`visible_match_count=2` | 同上 |
| test_download_fails_closed_when_original_size_item_is_absent | tests L324 | `did not become visible` | 同上，`visible_match_count=0` | 同上 |
| test_download_fails_closed_when_active_menu_has_duplicate_original_size_items | tests L338 | `ambiguous visible` | 同上，`visible_match_count=2` | 同上 |

生产 `_wait_for_scoped_menu_item` 统一下发统一文案（L131-137），而用例仍写旧表述（`did not become visible` / `ambiguous visible`）。
分类：**测试期望文案陈旧**；状态与 fail-closed 语义无回归。

## 6. 明确确认

- 未进行任何浏览器或生产操作：未启动 Flow/Edge/任何浏览器、未登录/扫码、未运行 BAT、未 Generate、未执行 continuation、未下载/上传/Save/Publish。
- 未修改源码/测试/配置/BAT；未 amend、未 force-push；未合并或变更 PR 状态；未触碰脏 `micro-visual-phase1`（37）、既有 production worktree 与私有配置；未触碰任何既有诊断分支。
- 本轮仅只读验收 + 发布本报告。

报告正文（不含本行）SHA-256: `1c9ba8aaaa13a8d1c03715472fa75cad0ecdee11ef6650d3bdb63f29dc21205d`