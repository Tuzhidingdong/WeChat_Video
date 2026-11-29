# PR #8 最新分类器验证与 5 个历史 Job 提交证据核查

## 基线
- 仓库：`Tuzhidingdong/WeChat_Video`
- PR #8：`unified-micro-visual-bat-20261128`，远端 HEAD `5dcb9871217ae25da8e5969d5125f74b477f983c`（API 与 FETCH_HEAD 一致）。
- 隔离验证 worktree：`C:\Users\Administrator\AppData\Local\Temp\opencode\diag-pr8-latest-20261129`，以 `5dcb987` 分离 HEAD 建立；运行时依赖从快照 commit `454d0fce60da2bd0e8318e13fc7240eded33a027` 复制；`.venv` 为原虚拟环境的目录 junction，未复制、未修改。
- 原始工作区保持 37 项未提交状态，未执行 checkout/reset/clean/stash/commit/push，未改 job/ledger/event/pending/配置。

## 1. 测试（最新 PR 代码 + 快照运行时依赖）

完整命令（原样执行）：
```
.venv\Scripts\python.exe -m pytest -q tests/test_micro_visual_guard_identity.py tests/test_micro_visual_flow_guard.py tests/test_micro_visual_identity_ledger.py tests/test_micro_visual_pipeline_pending.py tests/test_micro_visual_unified.py tests/test_micro_visual_unified_integration.py tests/test_micro_visual_continuation.py tests/test_micro_visual_finalize.py
```

结果：**60 collected，59 passed，1 failed，0 skipped，exit code 1**。

失败项（真实输出）：
```
FAILED tests/test_micro_visual_unified.py::test_unidentified_plan_mismatch_is_not_silently_ignored
E   AssertionError: Regex pattern did not match.
E   Expected regex: 'no ledger state'
E   Actual message: "possibly-corrupt-job: missing required artifacts: ['flow_prompt.txt', 'visual_theme_binding.json', 'source_evidence.json']"
```
原因：最新 PR 代码先做必需产物校验，旧测试期望的是 `no ledger state`；属于 PR head 测试与校验顺序不一致。本轮未修改生产代码或测试。输出文件：`test_pr8_latest_output.txt`（隔离 worktree）。

## 2. 运行时依赖 SHA256

以下运行于隔离 worktree，11 个运行时模块与配置/Agent/3 个 tracked 修改副本均来自快照 commit：

```
6d3a27d0c91759c6827e47404385d87d0eeb8be36a9f29383a7e642fe1d88213  src/wechat_video/micro_visual_article_source.py
a8e4941c57448fa1e2cdff6d1d1ce3533d360dd8b7e1cfc872a740088ed15c47  src/wechat_video/micro_visual_browser_lifecycle.py
ee6030423c0592910e3f27f7b42712bcfe02096c3b2dcd3f14dad28c18c77480  src/wechat_video/micro_visual_content_summary.py
fafa48f4c3a9396900c03c8e3eed1eaa27efd75254579fe53ea803e328ff4f5e  src/wechat_video/micro_visual_dedup.py
72e236d77661f800c8d4e5f7b91a8d51ec59c3aa2ff66aee6d4625f76bc103be  src/wechat_video/micro_visual_download.py
a6ac018510394fa422ed584ed034095d8526ecbf6f9765522a231703c41cb532  src/wechat_video/micro_visual_flow_result.py
b3a046d9f602c98a7f2545bf4e560aae4335c6ff7b920d6beac37efd670cc4cc  src/wechat_video/micro_visual_plan.py
685568fdc18bc1e36b112e7cc2f62651e9d0e3aab6c1e568b9536bc44315493a  src/wechat_video/micro_visual_status.py
9d55c0bc42cecf8e431d55c16490573f51814501e5b4f693e58ce3d7ed5b8e05  src/wechat_video/micro_visual_summary_source.py
5059366c0116409ba112356c41b46b312b35aee4f9cea08457b144a769f543f9  src/wechat_video/micro_visual_upload_adapter.py
18c3049fdc6b1bf27a947189e061744c548ac59d3330e5ba715ac094f5dc0a11  src/wechat_video/micro_visual_upload_browser.py
09b31814be4b25ef9b02c376177110c921118fc230358ae93159f2a139452e9c  config/micro_visual.json
dc7b8283bd7e299ceaa69b42884f6f98fef768a15839c5a2cdc224b000c17b30  .opencode/agents/micro-visual-content-planner.md
7e661351e62d75c4731e54ad8537b225adaa9f69c5f13166fe574e35c51c7f5f  .opencode/agents/micro-visual-theme-extractor.md
f0c839d0b3fb2fee6a0e7c09236772919cd43a942ac7770000df6d8fd8accb71  config/channels_upload.json
fa005cf469dabebf45d78821ae690d07659218dbb0a475ed9e285e1bf231c0b2  src/wechat_video/channels_metadata.py
06b03a147fbd032905b027155d706e14f422e2991509c9e8d52cde74232272c7  src/wechat_video/channels_uploader.py
```

## 3. 五个历史 Job 的 Flow 提交证据

证据文件存在性来自只读扫描；关键词检索只统计文件与命中次数，不输出 Cookie/Token/Session/凭据内容。原始数据见隔离 worktree 的 `history_evidence_output.txt`。

| Job | 产物存在 | ledger | 明确提交/下载/草稿证据 | 建议 |
|---|---|---|---|---|
| `20261126_100000884_0_micro_visual` | `flow_prompt.txt`、`micro_visual_plan.json` | `draft_state=NOT_SAVED`，`flow_submitted` 字段缺失，无 run_id/时间 | 无 event/pending/report；无 Generate、任务 ID、下载、草稿关键词证据 | **必须阻断**：提交状态证据不足，且缺 binding/source_evidence，不可续作、不可据此新建 |
| `20261126_100000884_0_micro_visual_e2e` | `final.mp4`、`flow_prompt.txt`、`micro_visual_plan.json` | `FAILED_DRAFT_SAVE`，`flow_submitted` 字段缺失 | 有视频文件，但无 event/pending/report、无任务 ID/下载报告/草稿验证证据 | **必须阻断**：视频存在不足以证明草稿状态；提交状态未知，不可重复 Generate |
| `20261127_100000764_0_micro_visual` | `flow_prompt.txt`、`micro_visual_plan.json` | `BLOCKED_FLOW_DOWNLOAD`，`flow_submitted=true`，created_at `2026-11-27T12:24:51`，原因 `generation submitted but result not located: More options control hidden` | ledger 明确已提交；无 event/pending/report、无 video、无草稿证据 | **必须阻断**：已提交且结果未定位，绝不能再 Generate；当前缺 event，无法安全续作下载 |
| `20261127_100000884_0_micro_visual_prompt_review` | `flow_prompt.txt`、`micro_visual_plan.json` | `STOPPED_BEFORE_FLOW_SUBMIT`，`flow_submitted` 字段缺失，created_at `2026-11-27T18:31:27` | 无 event/pending/report、无 Generate/下载/草稿证据；停止状态与未提交一致 | **必须阻断**（当前缺 binding）；若补齐兼容材料，才可考虑作为 Flow 前续作候选 |
| `20261128_100000884_0_micro_visual_fullrun_20261128_152438` | `flow_prompt.txt`、`micro_visual_plan.json`、`source_evidence.json`（在目录内） | 主 ledger **无对应记录** | 无 event/pending/report、无任务 ID/下载/草稿证据；无法确认是否提交 | **必须阻断**：身份不明，不能当作未提交，也不能据此新建 |

结论：仅凭 `flow_generation_event.json` 不存在，不能认定这些 job 从未提交 Generate。`20261127_100000764_0_micro_visual` 的 ledger 明确 `flow_submitted=true`，是已提交但结果未定位；其余 job 的提交状态均为证据不足或状态字段缺失。

## 4. 最新真实分类器输出

隔离 worktree 中使用最新 PR 代码，仅调用 `classify_jobs(original_project_root)`：

```
UnifiedDecisionError
20261126_100000884_0_micro_visual: missing required artifacts: ['visual_theme_binding.json', 'source_evidence.json']; 20261126_100000884_0_micro_visual_e2e: missing required artifacts: ['visual_theme_binding.json']; 20261127_100000764_0_micro_visual: missing required artifacts: ['visual_theme_binding.json']; 20261127_100000884_0_micro_visual_prompt_review: missing required artifacts: ['visual_theme_binding.json']; 20261128_100000884_0_micro_visual_fullrun_20261128_152438: missing required artifacts: ['visual_theme_binding.json']
```

完整输出见隔离 worktree `classify_latest_output.txt`。五个 job 均因缺 `visual_theme_binding.json`（部分还缺 `source_evidence.json`）被判为必需产物缺失，统一入口整体 fail-closed，不会新建 job、不会 Generate。

## 5. 保护确认

- 原始工作区 HEAD `cb60536ea2b6afc29a861f58ce5e17ad4fef2487`，分支 `unified-micro-visual-bat-20261128`，git status 仍 **37 项**；未 checkout/reset/clean/stash/commit/push，未改任何 job、ledger、event、pending 或配置。
- PR #8 head 仍为 `5dcb9871217ae25da8e5969d5125f74b477f983c`，state=open，未创建 PR、未合并。
- 未运行 BAT、CLI 生产入口、Flow Generate、下载、上传、草稿保存或公开发布。
