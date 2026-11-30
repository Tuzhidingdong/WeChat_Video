# PR #12 修正后重试：私有配置已迁移，但 2 项测试失败 → 未运行 BAT

任务：在修正后的精确 HEAD 上恢复私有账号配置、重跑定向回归，全部 PASS 后才做一次真实生产。结果：**2 项定向测试失败**，按规则停止，**未运行 BAT**。实际业务结果：**BLOCKED（测试阶段）**。

---

## 1. 基线与隔离

| 项 | 值 |
|---|---|
| 请求/实际精确 HEAD | `26a71be3a34c1e34f3257762a5f840732e02b5b1`（与 PR #12 实时一致，Draft；父基线 PR #11 `f565a8b…`） |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\pr12-bat3-no-narration-run-20261130`（沿用上轮，git status 0 → checkout --detach 到新 HEAD，未 reset/clean/stash；上轮 gitignored `runtime/` 测试 fixture 保留） |
| HEAD 变更后状态 | status 仅 `M config/channels_upload.json`（本任务强制迁移的本地私有配置，未 stage/commit/push） |
| BAT SHA-256 | `de7c31aa077a71328d0bba7018682a623c8123fe69cf02f0d2a45928d3d9b476` |
| Python 导入路径 | `wechat_video.__file__` = `...\pr12-bat3-no-narration-run-20261130\src\wechat_video\__init__.py` |
| 原始工作区（前=后） | `cb60536…` / `unified-micro-visual-bat-20261128` / status **37**；全程只读，无写操作 |

## 2. 私有账号配置迁移（强制步骤，已完成）

- 首选只读来源：`C:\Users\Administrator\AppData\Local\Temp\opencode\pr11-bat3-run-20261130\config\channels_upload.json`（PR11 登录后实际生产使用的隔离 worktree）。
- 校验结果（仅记录布尔值，**不记录 ID 值**）：`schema_version=1` ✅、`account_name=成核生长` ✅、`account_id_configured=true` ✅、`allow_publish=false` ✅、`allow_schedule=false` ✅、`allow_delete=false` ✅、`allow_overwrite=false` ✅、`cdp_host=127.0.0.1` ✅。
- 源 SHA-256 = 目标 SHA-256 = `f0c839d0b3fb2fee6a0e7c09236772919cd43a942ac7770000df6d8fd8accb71`，逐字节一致。
- 目标：`...\pr12-bat3-no-narration-run-20261130\config\channels_upload.json`；未 stage/commit/push，未进入诊断分支或报告。
- 备选来源 `E:\Agent\WeChat\Video\config\channels_upload.json` 缺少 account ID，未采用。
- `config/micro_visual.json`：SHA `18f0209a8e95dd4bd13767a1564a8ef22d90959738f08bbbbcddb53377d93cad`，`stop_before_flow_submit=false`、无 `job_id_suffix`、15s/9:16/720p/1；未改 uploader/Flow profile 路径。

## 3. 定向回归（13 文件，未通过）

命令（仅指定 13 文件，未跑全集）：
```
pytest -q tests/test_micro_visual_planner_schema.py tests/test_micro_visual_content_summary.py tests/test_micro_visual_summary_and_cli.py tests/test_micro_visual_article_theme_pipeline.py tests/test_micro_visual_integration.py tests/test_micro_visual_pipeline_pending.py tests/test_micro_visual_identity_ledger.py tests/test_micro_visual_upstream_and_flow_id.py tests/test_micro_visual_unified_integration.py tests/test_micro_visual_continuation.py tests/test_micro_visual_root_cause_fixes.py tests/test_micro_visual_v302.py tests/test_planner_summary_contract.py
```
结果：**exit 1，72 项 / 70 passed / 2 failed**（进度 `...................FF...................................................`）。

失败：
```
tests/test_micro_visual_summary_and_cli.py::test_pipeline_saves_one_draft_from_independent_title_candidate
tests/test_micro_visual_summary_and_cli.py::test_configured_title_must_match_a_source_linked_candidate
```
两者断言 `result["state"] == DRAFT_SAVED`，实际均为 `FAILED`。进一步只读复现（ scratch 脚本调用同一 mock deps）得到 `result["reason"] == "'planner_summary_path'"`，即 pipeline 在 `micro_visual_pipeline.py:357`（`"planner_summary_path": prepared["planner_summary_path"]`）读取该键，而测试中 `prepare_article_source` 的替身返回值未包含该键。属**测试替身字段缺失**（开发侧本轮只补了 `run_id=run-001`，未补 `planner_summary_path`），不是已证实的生成/上传生产缺陷；但按任务规则不能改测试，失败即停止。

上轮 7 项失败中其余 5 项本轮已通过（内容 QA 文案、prompt 大小写、配置 false 语义、prepare-only 结构、uploader 重启后身份复核替身），说明本轮修复部分生效。BAT 2 共享文件（schema/article_source/daily_pipelines/article_summary/planner_summary_adapter）与 PR #11 基线一致，未改。

## 4. 未进入生产 & 结果

因定向测试未全绿，按任务第 3 节「必须全部 PASS 才进入生产」：

| 项 | 结果 |
|---|---|
| BAT 运行 | **0 次** |
| Flow Generate / Save | **0 / 0** |
| 视频 / 草稿 / `verified_draft` | 无 / 无 / 无 |
| 发布 / 定时发布 / 公开分享 | **否** |
| 额度变化 | 无 |
| exit code | 不适用（未启动 BAT） |

**结论：BLOCKED（测试阶段）。** 下一步（未实施）：请 PR #12 开发方为两个 pipeline 测试的 `prepare_article_source` 替身补上 `planner_summary_path`（及 manifest 所需字段），再重新授权；本 Agent 未改任何代码/测试/配置。

## 5. 未变更声明

未运行 BAT/生产 CLI/Flow/Generate/下载/上传/Save/发布；未修改 PR #12 源码/测试/BAT/配置模板/selector/prompt/门禁/状态判断；未 stage/commit/push 私有配置；未合并 PR #10/#11/#12；未关闭/重启浏览器或代理；原始工作区 37 项完全未变。报告与证据仅写入独立诊断分支；不含账号 ID、Cookie、Token、Profile secret 或完整会话数据。

报告正文（不含本行）SHA-256: `056599b3f019dc0b07064844ca590947c47cf4a0e5c457d77d6e5537f771192c`
