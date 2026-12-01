# PR #12 后续本地验收 — 测试正则修正：**FAIL**（聚焦文件先失败，已停止）

结论：**FAIL**。精确 HEAD `446f477bf04a1ce7ea01194b3c147b17e9c17a48` 仅把测试 fake 的 selector 正则由 `r'\\[id="([^"]+)"\\]'` 改为 `r'\[id="([^"]+)"\]'`，原 `re.error` 已消失；但随即暴露第二个缺陷：`_FakeItems` 没有 `.first` 属性，源码 `download_generation_result()` 在 `page.locator(...).first` 处抛出 `AttributeError`。聚焦文件先失败，按要求**停止生产验收**，未运行全量 glob、未自修、未改任何源码/测试。

---

## 1. 基线与隔离

| 项 | 值 |
|---|---|
| 精确被测 HEAD | `446f477bf04a1ce7ea01194b3c147b17e9c17a48`（`Fix test selector regex escaping`） |
| 分支 | `refactor/bat3-visual-content-no-narration-20261130` |
| 父提交 | `63160f8a485f62608f8b6091ab3860325bf84862` |
| 变更范围 | 仅 `tests/test_micro_visual_download_flow.py` 1 行（1 insertion / 1 deletion）；无源码/配置/BAT 改动 |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\accept-pr12-446f477-20261201`（新建、detached、status **0**），未切换/修改既有 worktree |
| 原始工作区 | `micro-visual-phase1`：`cb60536…` / `unified-micro-visual-bat-20261128` / status **37**，前后不变 |
| 生产 worktree | `pr12-bat3-prodretest-20261130` 仍仅 `M config/channels_upload.json`，未触碰 |

## 2. 命令与结果（按要求顺序）

| # | 命令（隔离 worktree） | exit | 结果 |
|---|---|---|---|
| 1 | `pytest -q tests/test_micro_visual_download_flow.py` | **1** | **15 tests，3 passed，12 failed，0 errors，0 skipped**（pytest 9.2.0；JUnit XML 计数） |
| 2 | `pytest -q tests/test_micro_visual_*.py` | **未运行** | 按交付要求“聚焦文件失败则停止生产验收”，故有意跳过 |
| 3 | `python -m compileall -q src/wechat_video tests` | **0** | 无输出，编译通过 |

Python：`...\pr12-bat3-prodretest-20261130\.venv\Scripts\python.exe`，`PYTHONPATH=<worktree>\src`。

## 3. 首个可复现 traceback

```
____ test_download_uses_legacy_720p_original_size_after_listener ____
tests\test_micro_visual_download_flow.py:242: in test_download_uses_legacy_720p_original_size_after_listener
    result = download_generation_result(
        page, _FakeCapture(tmp_path), {"state": RESULT_LOCATED, "menu_id": "target-menu"}, _config()
    )
src\wechat_video\micro_visual_flow_result.py:345: in download_generation_result
    bound_menu = page.locator(f'[role="menu"][id="{menu_id.replace(chr(34), "")}"]')
>   if bound_menu.count() != 1 or not bound_menu.first.is_visible():
E       AttributeError: '_FakeItems' object has no attribute 'first'
```

## 4. 要求逐项确认

- 原 `re.error: unbalanced parenthesis`：**已修复**，本轮未出现。
- 新的历史卡片菜单隔离用例 `test_download_ignores_another_historical_cards_open_menu`：**FAIL**（同一 `AttributeError`）。
- legacy 720p / 1K Original size / upscaled-only 拒绝 / 重复、隐藏、异步菜单用例：**全部 FAIL**（同一 `AttributeError`）。
- 聚焦文件中通过的 3 项：`test_moov_not_at_end_is_still_valid`、`test_generation_and_download_states_remain_independent`、`test_download_error_is_not_recorded_as_flow_platform_error`（状态分类/MP4 校验相关）。
- `tests/test_micro_visual_continuation.py` 的续作分类测试：本轮**未运行**（因聚焦文件失败已停止；上一轮 HEAD `63160f8…` 的全量运行中该类通过）。
- 编译：PASS。

## 5. 根因（仅诊断，未改代码）

本次修正只改了正则，`_FakePage.locator()` 现在能正确返回 `_FakeItems([target-menu])`，但 fake 的 `_FakeItems` 仍只实现 `count()` / `nth()`，缺少 Playwright Locator 的 `.first` 属性。新源码在 `_menu_for_trigger()`（第 89 行）与 `download_generation_result()`（第 345、350 行）使用 `.first`，因此 fake 在第一个门禁即抛 `AttributeError`。这是上一轮验收报告中已提出的第二个问题（本轮提交的 diff 未包含该项修复）。如需继续，应由代码侧在测试 fake 的 `_FakeItems` 增加 `first` 属性后重新提交；本 Agent 未自修。

## 6. 停止与边界声明

聚焦文件失败后立即停止，未运行全量 pytest，未修改源码/测试/配置/BAT，未 amend/force-push，未启动 Flow/Edge/浏览器、未登录/扫码、未运行 BAT、未 Generate、未执行 continuation、未下载/上传/Save/发布，未合并或变更 PR 状态，未触碰既有 worktree/私有配置。全部动作仅为新建隔离 worktree、运行只读测试与静态编译、发布本报告。

报告正文（不含本行）SHA-256: `6cf9da737745d70c5954240d25a08a94177e38ffbbde6e199891a86aa4f3bdcc`
