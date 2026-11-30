# PR #12 BAT 3（无口播稿）任务报告：定向测试失败，未运行 BAT

任务：PR #12 新结构的一次性真实生产授权，先跑指定针对性回归再决定是否启动 BAT。结果：**7 项定向测试失败**，按任务规则（任意失败即停止、不得改代码/测试使其通过）**没有运行 BAT**。实际业务结果：**BLOCKED（测试阶段）**。

---

## 1. 基线与隔离

| 项 | 值 |
|---|---|
| 精确 HEAD | `cdf8ef61eee032e53055f032053ebc32400864a7`（与 PR #12 实时一致，state=open，Draft；父基线 PR #11 `f565a8b…`） |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\pr12-bat3-no-narration-run-20261130`，detached，HEAD 同上 |
| git status | 0 项（测试失败后仍未改源码/配置；运行数据 fixture 位于 gitignored 的 `runtime/`，不计入 status） |
| BAT SHA-256 | `de7c31aa077a71328d0bba7018682a623c8123fe69cf02f0d2a45928d3d9b476` |
| 关键源码 SHA | `config/micro_visual.json` `18f0209a8e95dd4bd13767a1564a8ef22d90959738f08bbbbcddb53377d93cad`；`micro_visual_planner_schema.py` `250cae85…c8c4e`；`micro_visual_content_summary.py` `8862078f…fdd2`；`micro_visual_pipeline.py` `30cbbb2e…5f3` |
| Python 导入路径 | `wechat_video.__file__` = `...\pr12-bat3-no-narration-run-20261130\src\wechat_video\__init__.py`（非旧安装树） |
| venv | 在隔离 worktree 建 junction 指向原 `.venv`，未修改旧源码树 |
| 原始工作区（前=后） | HEAD `cb60536ea2b6afc29a861f58ce5e17ad4fef2487`、分支 `unified-micro-visual-bat-20261128`、status **37**；未 checkout/reset/clean/stash/pull/覆盖/移动/删除/写入 |

## 2. BAT 2 共享文件未改（静态证据）

以 PR #11 HEAD 为基线逐文件比对 Git blob，均未变化：
- `planner_output_schema.py` blob `d91680fd…b085`，file SHA `693a7cab96e2d7…`
- `article_source.py` blob `19dba1da…b4`
- `daily_pipelines.py` blob `ecf1acba…38`
- `article_summary.py` blob `ec83e1f7…3c`
- `planner_summary_adapter.py` blob `ca85d064…10f95`，file SHA `32bc65e0…fd2`

## 3. 配置预读（仅记录，未改）

`config/micro_visual.json`（file SHA `18f0209a…d93cad`）：`stop_before_flow_submit=false`（符合任务预期）、无 `job_id_suffix`（None）、`model=Omni Flash 1.2`、`duration_seconds=15`、`aspect_ratio=9:16`、`resolution=720p`、`output_count=1`。

## 4. 指定测试命令与结果

命令（仅指定 13 个文件，未跑全集）：
```
pytest -q tests/test_micro_visual_planner_schema.py tests/test_micro_visual_content_summary.py tests/test_micro_visual_summary_and_cli.py tests/test_micro_visual_article_theme_pipeline.py tests/test_micro_visual_integration.py tests/test_micro_visual_pipeline_pending.py tests/test_micro_visual_identity_ledger.py tests/test_micro_visual_upstream_and_flow_id.py tests/test_micro_visual_unified_integration.py tests/test_micro_visual_continuation.py tests/test_micro_visual_root_cause_fixes.py tests/test_micro_visual_v302.py tests/test_planner_summary_contract.py
```

- 首次运行 exit 2：收集阶段 `test_micro_visual_content_summary.py` 因缺少运行数据 fixture `runtime/upstream_article_packages/100000884_0/20261124T145207-d1e7fee3/article.md` 而 `FileNotFoundError`。这是**运行数据**而非源码；为让指定测试可收集，我从既有隔离 worktree 复制了该 article package（article.md SHA `0f3456a6…1b7f2`，与基线一致）及另一项历史 planner summary fixture 到新 worktree 的 gitignored `runtime/` 下。**未改任何源码/测试/配置**；复制后 git status 仍 0。
- 再次运行：**exit 1，95 项 / 88 passed / 7 failed**。原始完整输出见证据文件 `pr12_test_stdout.txt`（脱敏后附）。

失败清单（7 项）：
```
tests/test_micro_visual_content_summary.py::test_legacy_narration_fields_are_rejected_from_content_brief
tests/test_micro_visual_summary_and_cli.py::test_bat3_flow_prompt_uses_no_scientific_title_or_narration
tests/test_micro_visual_summary_and_cli.py::test_pipeline_saves_one_draft_from_independent_title_candidate
tests/test_micro_visual_summary_and_cli.py::test_configured_title_must_match_a_source_linked_candidate
tests/test_micro_visual_upstream_and_flow_id.py::test_config_and_deps_contain_no_active_collection_entry
tests/test_micro_visual_upstream_and_flow_id.py::test_prepare_only_stops_before_any_browser_or_flow_call
tests/test_micro_visual_v302.py::test_uploader_fills_actual_title_field
```

关键断言/异常（均为测试期望与当前实现的契约差异或测试替身问题；详见证据文件）：
1. `test_config_and_deps_contain_no_active_collection_entry`：断言 `config["stop_before_flow_submit"] is True`，实际为 `False`——与任务说明中「PR12 已设 false」一致，属测试陈旧/与 PR12 配置契约不一致。
2. `test_bat3_flow_prompt_uses_no_scientific_title_or_narration`：`assert "No human voice" in prompt` 失败；实际 prompt 中为小写 `no human voice`，属大小写敏感断言不一致。
3. `test_legacy_narration_fields_are_rejected_from_content_brief`：期望异常文案 `unsupported fields`，实际 `content QA failed: micro_visual_content_contract`。
4/5. `test_pipeline_saves_one_draft_from_independent_title_candidate`、`test_configured_title_must_match_a_source_linked_candidate`：`result["state"] == FAILED`，未达 `DRAFT_SAVED`。
6. `test_prepare_only_stops_before_any_browser_or_flow_call`：`KeyError: 'summary'`（`micro_visual_pipeline.py:278`，`candidate["summary"]`）——测试替身返回值与新 title 契约不一致。
7. `test_uploader_fills_actual_title_field`：`MicroVisualUploadError`：`Channels account identity was not reconfirmed after browser restart: account_identity_not_configured`——测试替身未覆盖新增的重启后身份复验路径。

## 5. 停止与业务结果

按任务第 2 节「任意测试失败：停止，不运行 BAT；不得修改代码/测试使其通过」：

| 项 | 结果 |
|---|---|
| BAT 是否运行 | **否**（0 次） |
| Flow Generate / Save | **0 / 0** |
| 视频 / 草稿 / `verified_draft` | 无 / 无 / 无 |
| 发布 / 定时发布 / 公开分享 | **否** |
| 额度变化 | 无 |
| exit code | 不适用（未启动 BAT） |

**结论：BLOCKED（测试阶段），不是生产结果。** 最小下一步（未实施）：由 PR #12 开发方核对上述 7 项测试与实现的契约（尤其 `stop_before_flow_submit=false`、prompt 文案大小写、title candidate 数据结构、重启后身份复验替身），修好后重新授权；本 Agent 未改代码/测试。

## 6. 未变更声明

未运行 BAT/生产 CLI run 子命令/Flow/Generate/下载/上传/Save/发布；未修改 PR #12 源码/测试/BAT/配置/selector/prompt/门禁/状态判断；未合并 PR #10/#11/#12；未关闭/重启浏览器或代理；原始工作区 37 项完全未变。报告与证据仅写入独立诊断分支；账号 ID、路径、session 等敏感值已脱敏。

报告正文（不含本行）SHA-256: `0cfeae8a6679912da6e599d370ea0d48b12f62a2d5bed888838b6b483d295d74`
