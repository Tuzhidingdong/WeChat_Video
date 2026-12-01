# PR #12 模糊 prompt 匹配独立验收：新逻辑 4/4 通过，聚焦 27/28（唯一失败为既有 fake 缺 `get_attribute`）

结论：本轮模糊评分与"选最高分卡片"逻辑**实现正确**。4 个新增匹配测试全部通过；下载菜单/异步绑定/720p/1K/Upscaled/下载事件/MP4/状态分类的 15 项也全部通过。聚焦命令 28 项中 **27 passed / 1 failed**，唯一失败是 `test_micro_visual_root_cause_fixes.py` 自带的旧 fake `_FakeMenuButton` 未实现 `get_attribute`，在基线 `63784d1…` 上以**完全相同**的错误失败，与本轮改动无关，属于测试 fake 未跟上既有 `_menu_for_trigger` 访问器契约。按任务规则"聚焦失败即停止全套回归"，**未运行** `tests/test_micro_visual_*.py` 全套；`compileall` exit 0。

---

## 1. 环境与隔离

| 项 | 值 |
|---|---|
| 精确 HEAD | `985cee43178cee6aa482ce5831bbdaa35fdead06`（`git rev-parse HEAD` 一致，`MATCH=True`） |
| 提交链 | `63784d1…` → `f8dd739…`（生产：模糊匹配，仅 `micro_visual_flow_result.py` +180/-62）→ `985cee4…`（新增测试文件 +234） |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\accept-pr12-985cee4-20261201`（新建、detached、精确 checkout） |
| Import 路径 | `wechat_video.__file__` = `...\accept-pr12-985cee4-20261201\src\wechat_video\__init__.py` |
| git status（前 / 后） | 前 **0** / 后 **CLEAN** |
| 运行时夹具 | 只读复制两个 gitignored 运行时路径（SHA-256 校验一致），复制后仍 CLEAN |
| 脏 `micro-visual-phase1` | 未触碰：HEAD `cb60536…`、status **37** 项不变 |
| 生产 worktree / 私有配置 | 未触碰（`pr12-bat3-prodretest-20261130` 仅用于只读复制夹具/venv） |

## 2. Commit / diff 审查

| 提交 | 文件 | + | - |
|---|---|---|---|
| `f8dd739` Rank Flow result cards by fuzzy prompt similarity | `src/wechat_video/micro_visual_flow_result.py` | 180 | 62 |
| `985cee4` Test fuzzy ranking of existing Flow result prompts | `tests/test_micro_visual_prompt_matching.py` | 234 | 0 |

累计（`63784d1..985cee4`）仅这 2 个文件。生产侧只新增 `_normalize_prompt_match`、`_prompt_similarity`、`_locate_expected_prompt_result`，并把 `locate_generation_result` 的 `expected_prompt` 分支改为委托新函数；`download_generation_result`、菜单绑定函数与下载逻辑**未改动**。

## 3. 命令与结果

| # | 命令（隔离 worktree 根目录，`PYTHONPATH=<wt>\src`、`PYTHONDONTWRITEBYTECODE=1`） | exit | 结果 |
|---|---|---|---|
| 1 | `pytest -q tests/test_micro_visual_prompt_matching.py tests/test_micro_visual_download_flow.py tests/test_micro_visual_root_cause_fixes.py` | **1** | **28 tests / 27 passed / 1 failed / 0 errors / 0 skipped** |
| 2 | `pytest -q tests/test_micro_visual_*.py` | **未运行** | 聚焦未全通过，按规则停止 |
| 3 | `python -m compileall -q src/wechat_video tests` | **0** | 无输出 |

逐文件：`prompt_matching` **4/4 PASS**；`download_flow` **15/15 PASS**；`root_cause_fixes` **8/9 PASS**（3 个参数化 title 用例 + 5 个规则用例通过）。

### 唯一失败（首个且唯一 traceback）

```
_ test_result_locator_uses_aria_tile_and_download_menu _
    located = locate_generation_result(page, {}, timeout_seconds=1)
...
src\wechat_video\micro_visual_flow_result.py:455
    bound_menu, bound_menu_id = _wait_for_menu_for_trigger(...)
src\wechat_video\micro_visual_flow_result.py:70
    controls = str(trigger.get_attribute("aria-controls") or "").split()
E   AttributeError: '_FakeMenuButton' object has no attribute 'get_attribute'
```

分类：**既有测试 fake 不完整（非本轮回归、非生产逻辑问题）**。
- 基线 `63784d1…` 的 JUnit 记录中该用例以**逐字相同**的 `AttributeError` 失败；
- `f8dd739` 未修改该测试文件，也未修改 `_menu_for_trigger`；
- 该分支从 `40d219b` 起就要求 trigger 提供 `get_attribute`（Playwright Locator 原生具备），测试 fake 一直未补。

## 4. 逐项场景确认

| 要求 | 证据 | 结果 |
|---|---|---|
| 大小写/空白/标点差异高分 | 单测 `test_prompt_similarity_normalizes_cosmetic_ui_differences`：英文大小写+破折号变体 > 0.95；独立探针：英文 1.0、中文（全角标点/空格变体）1.0 | PASS |
| 多卡相似时选最高分（非第一张、非 exact） | 单测 `test_locator_selects_highest_fuzzy_match_not_exact_only`：3 卡中选中 index **2**，`prompt_candidate_count=3`，`prompt_top_candidates[0].tile_index=2`，`more_clicks=[2]`；独立中文探针：4 卡中选 index **2** | PASS |
| 分数 < 0.70 不点 More options | 单测：2 个无关候选 → `RESULT_NOT_LOCATED`、`more_clicks==[]`；独立中文探针：best=0.053181 < 0.70，`more_clicks==[]` | PASS |
| 最高分完全并列不点 More options | 单测：两个相同候选 → `RESULT_NOT_LOCATED`、reason 含 `tied`、`more_clicks==[]`；独立中文探针：1.0/1.0 → 同样拒绝且 0 次 More options | PASS |
| `tile_index` / `menu_id` / `prompt_match_score` 与实际选中卡一致 | 单测断言 `tile_index=2`、`menu_id="selected-menu-2"`、score ≥ threshold；独立探针返回 `tile_index=2`、`menu_id="selected-menu-2"`、score=1.0、threshold=0.70 | PASS |
| 页面存在历史菜单时仍只绑定所选卡 aria 关联菜单 | fake 在点击 More options 时同时挂出 `historical-menu`（`aria-labelledby="more-options-0"`）与 `selected-menu-N`；断言 `menu_id="selected-menu-2"`，证明按 aria 关系绑定而非页面顺序 | PASS |
| 异步菜单等待 / 720p / 1K / Upscaled fail-closed / 下载事件 / MP4 / 状态分类 | `tests/test_micro_visual_download_flow.py` 15/15 PASS（含 `reveal_after_waits=2`、`visible_match_count=0/2`、隐藏菜单、无下载事件、无重复点击、moov/CDP、状态独立） | PASS |

## 5. 中文与英文评分有效性（独立探针，非提交内 fixture）

直接导入实现函数，构造中文/英文候选：

| 对比 | 归一化后 | 分数 |
|---|---|---|
| 中文原文 vs 全角标点/空格变体 | — | **1.000000** |
| 中文原文 vs 换词变体（胶体胶束→金属颗粒，横向铺展→快速移动） | — | **0.863907**（>0.70，可被选中） |
| 中文原文 vs 完全无关（城市夜景） | — | **0.053181**（拒绝） |
| 英文原文 vs 大小写/破折号变体 | — | **1.000000** |

中文候选 4 卡实测 top scores：`[{2:1.0}, {1:0.863907}, {3:0.076879}, {0:0.053181}]`，最终选中 index 2、`menu_id=selected-menu-2`、More options 仅 1 次（index 2）。归一化示例：`"  创建 一段，十五秒！  "` → `"创建一段十五秒"`；`"CREATE—A Prompt."` → `"createaprompt"`，说明 NFKC/casefold/alnum 过滤对中英文均生效。

## 6. 明确确认

- **只读验收**：未改源码/测试/配置/BAT；未 amend/force-push；未合并或变更 PR 状态；未自行修复。
- **无生产/浏览器操作**：未启动 Flow/Edge/任何浏览器、未登录/扫码、未 BAT/Generate/continuation、未真实下载/上传/Save/Publish；本任务全部为本地 fake/单元测试与函数级探针。
- 未触碰脏 `micro-visual-phase1`（37）、既有 production worktree 与私有配置、历史诊断分支/报告。

报告正文（不含本行）SHA-256: `46dc154161440f8933057c10454b066c201a245ec37f75155bdf58c71bc69ca8`