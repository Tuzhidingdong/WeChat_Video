# PR #12 Flow 结果卡片/菜单绑定修复：本地验收 FAIL

结论：**FAIL**。在精确 HEAD `63160f8a485f62608f8b6091ab3860325bf84862` 上，`pytest -q tests/test_micro_visual_*.py` 为 **28 failed / 307 passed**（335 tests，exit 1），其中本次提交涉及的 `tests/test_micro_visual_download_flow.py` **12 项全部因新引入的正则错误失败**，包括要求单列确认的历史卡片菜单隔离用例。未修改任何源码/测试，未做浏览器/生产操作。

---

## 1. 基线与隔离

| 项 | 值 |
|---|---|
| 精确被测 HEAD | `63160f8a485f62608f8b6091ab3860325bf84862`（`Model Flow Download submenu ownership in tests`） |
| 分支 | `refactor/bat3-visual-content-no-narration-20261130`（目标提交取自该分支） |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\accept-pr12-63160f8-20261130`（新建、detached、status 0），未切换/修改任何既有 worktree |
| 原始工作区 | `C:\Users\Administrator\AppData\Local\Temp\opencode\micro-visual-phase1`：`cb60536…` / `unified-micro-visual-bat-20261128` / status **37**，前后不变 |
| 既有生产 worktree | `pr12-bat3-prodretest-20261130` 仅 `M config/channels_upload.json`，前后不变；私有配置 SHA `f0c839d0…accb71` 未变 |
| 取证方式 | 本机 `github.com` Git 传输不可达（连接超时/重置）；经 GitHub API 仅读取元数据与 blob，按 SHA-256/SHA-1 逐一校验后写入对象库：242 个 blob、24 个子树、1 个根树 `c15157dd…cf`，提交对象 SHA 与 `63160f8a…` 逐字节一致。未改任何既有 worktree 的 HEAD/索引/文件。 |

## 2. 测试前置（非源码/测试改动）

全新检出缺少两个未跟踪的运行时测试数据；从既有 `pr12-bat3-prodretest-20261130` 原样复制并校验哈希到隔离 worktree（不计入 git status，因 `runtime/*` 被忽略）：

- `runtime/upstream_article_packages/100000884_0/20261124T145207-d1e7fee3/`（8 文件，逐文件 SHA-256 一致）
- `runtime/micro_visual_article/20261128_100000884_0_micro_visual_identity_fix_20261128_161543/planner/summary.json`（SHA `29d8d60a…9bc48`）

未编辑任何源码、测试、配置、BAT、选择器或提示词。

## 3. 命令与结果

| # | 命令（在隔离 worktree 执行） | exit | 结果 |
|---|---|---|---|
| 1 | `pytest -q tests/test_micro_visual_*.py` | **1** | 30 个匹配文件；**335 tests，307 passed，28 failed，0 errors，0 skipped**（JUnit XML 计数；pytest 9.2.0 不自行展开 glob，按 shell 语义展开为文件列表传入） |
| 2 | `python -m compileall -q src/wechat_video tests` | **0** | 无输出，编译通过 |

Python：`...\pr12-bat3-prodretest-20261130\.venv\Scripts\python.exe`（pytest 9.2.0），`PYTHONPATH=<worktree>\src`。

### 失败分布（28）

| 文件 | failed |
|---|---|
| `tests/test_micro_visual_download_flow.py`（本次提交涉及） | **12** |
| `tests/test_micro_visual_page_binding.py` | 7 |
| `tests/test_micro_visual_download.py` | 2 |
| `tests/test_micro_visual_env_isolation.py` | 2 |
| `tests/test_micro_visual_page_selection.py` | 2 |
| `tests/test_micro_visual_guard_identity.py` | 1 |
| `tests/test_micro_visual_root_cause_fixes.py` | 1 |
| `tests/test_micro_visual_unified.py` | 1 |

其余 16 项失败在基线 `3b3b98fefd8851d83c928d4245f8cdce9688d431` 同环境同样存在（相关源码/测试与基线无差异），非本次提交引入；本次引入的 12 项失败均在 download_flow。

### 要求逐项确认的结果

- 历史卡片菜单隔离用例 `test_download_ignores_another_historical_cards_open_menu`：**FAIL**（同一正则错误）。
- legacy 720p / 1K Original size / upscaled-only 拒绝 / 重复与隐藏/异步菜单用例：**均 FAIL**（同一正则错误）。
- 续作分类测试（`tests/test_micro_visual_continuation.py`）：通过；`test_micro_visual_download_flow.py` 中 12 项全部失败。
- compileall：PASS。

## 4. 首个可复现 traceback

```
____ test_download_uses_legacy_720p_original_size_after_listener ____
tests\test_micro_visual_download_flow.py:242: in test_download_uses_legacy_720p_original_size_after_listener
    result = download_generation_result(
        page, _FakeCapture(tmp_path), {"state": RESULT_LOCATED, "menu_id": "target-menu"}, _config()
    )
src\wechat_video\micro_visual_flow_result.py:344: in download_generation_result
    bound_menu = page.locator(f'[role="menu"][id="{menu_id.replace(chr(34), "")}"]')
tests\test_micro_visual_download_flow.py:188: in locator
    match = re.search(r'\\[id="([^"]+)"\\]', selector)
D:\Anaconda\Lib\re\__init__.py:177: in search
    return _compile(pattern, flags).search(string)
...
>           raise source.error("unbalanced parenthesis")
E           re.error: unbalanced parenthesis at position 13
```

根因（仅诊断，未改代码）：本次提交在测试 fake 的 `_FakePage.locator` 中把正则写成 `r'\\[id="([^"]+)"\\]'`，多转义了一层反斜杠，导致 `re.search` 编译即抛 `re.error`；全部依赖该 locator 的 download_flow 用例在调用源码 `page.locator(...)` 时立刻失败。相对基线 `3b3b98fe…` 的变更范围是 `src/wechat_video/micro_visual_flow_result.py`；本次目标提交相对其父提交仅改 `tests/test_micro_visual_download_flow.py`（10 insertions / 3 deletions）。相对 `3b3b98fe…` 的总 diff 仅两个文件：`src/wechat_video/micro_visual_flow_result.py` 与 `tests/test_micro_visual_download_flow.py`（合计 163 insertions / 29 deletions），未涉及其它代码、测试或配置，范围符合预期；但测试侧该正则使验收 FAIL。

## 5. 硬边界确认

未启动/连接 Flow 或任何浏览器，未启动 Edge、未登录/扫码、未运行 BAT、未 Generate、未执行 continuation 命令、未下载、未上传、未 Save、未发布、未改 PR 状态、未合并 PR、未修改源码/测试/配置/BAT、未 amend/force-push、未触碰既有 worktree。全部动作仅为 API 只读取证、git 对象写入、新建隔离 worktree、运行 pytest/compileall、发布本报告。

报告正文（不含本行）SHA-256: `c82ba6ff819405f65110f76cc03cb0571a038d471fb785c8d2d840eb819f2f9f`
