# PR #8 最新分类器复验（LOCAL-VERIFY-PR8-CLASSIFIER-20261129）

## 最终结论：PASS（仅限本验收任务）

指定完整测试 60/60 通过、exit 0；只读 `classify_jobs(original_root)` 的行为与现场证据一致，历史未完成 job 全部 fail-closed。**这不表示统一 BAT 已可真实运行**：原始工作区仍有 5 个历史 job 因缺新版产物被阻断。

## 1. 基线与隔离环境
- 验收时间：2026-11-29（UTC+8）
- 仓库：`Tuzhidingdong/WeChat_Video`；PR #8，实际远端 HEAD `9b58db485919d7794b4b7f4380be6c9f0969bca3`（`git ls-remote`、GitHub API、FETCH_HEAD 三者一致，等于任务指定 SHA）。
- 隔离 worktree：`C:\Users\Administrator\AppData\Local\Temp\opencode\diag-pr8-final-20261129`，基于远端 HEAD 的 detached worktree；原始工作区未切分支。
- 运行时快照来源：分支 `diagnostics/micro-visual-runtime-snapshot-20261129`，commit `454d0fce60da2bd0e8318e13fc7240eded33a027`。
- 报告交付分支：`diagnostics/micro-visual-runtime-snapshot-20261129`（当前远端 HEAD `35e953d68430e5382d2a241ee354dae521262b1a`）。

### 原始工作区保护
- 原始工作区 HEAD `cb60536ea2b6afc29a861f58ce5e17ad4fef2487`，分支 `unified-micro-visual-bat-20261128`，git status **37 项**，验收前后一致。
- 未 stash/reset/clean/checkout/commit/push；未修改或删除任何原文件；未运行 BAT、未启动微信/Edge/Flow、未 Generate/下载/上传/保存草稿/发布、未改账号/付费/发布配置。

## 2. Overlay 文件与 Manifest 对照

全部 overlay 文件通过 `git -C <snapshot> show 454d0fce:<path>` 提取到隔离 worktree，按快照 `DIAGNOSTIC_RUNTIME_DEPENDENCY_MANIFEST.md` 的 SHA-256 逐项核对：`mismatch []`。共 15 个文件（11 模块 + 配置/Agent/设计文档）：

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
970393db8c6820cf7e99fd98487ed10421a3c31ff0cb203c423471bb2a7b9832  docs/LITERATURE_MICRO_VISUAL_V3.0.2.md
```

`channels_metadata.py`、`channels_uploader.py`、`config/channels_upload.json` **未 overlay**：先以 PR 原生文件做 import 检查（`micro_visual_unified` / `pipeline` / `continuation` / `cli` 全部 OK）并完成全部测试，无需覆盖；因此没有把这三者作为测试输入，也未使用其做真实登录/上传/账号操作。

Python 环境：隔离 worktree 内指向原 `.venv` 的 junction；解释器 `C:\Users\Administrator\AppData\Local\Temp\opencode\diag-pr8-final-20261129\.venv\Scripts\python.exe`，Python **3.12.4**；原 venv 未复制、未修改。`PYTHONPATH` 指向隔离 worktree 的 `src`。

**明确区分**：以下测试结果来自「PR #8 原生代码 + 15 个临时 overlay 文件」，**不代表 clean checkout 已可运行**。

## 3. 完整测试

命令（原样执行）：
```
.venv\Scripts\python.exe -m pytest -q tests/test_micro_visual_guard_identity.py tests/test_micro_visual_flow_guard.py tests/test_micro_visual_identity_ledger.py tests/test_micro_visual_pipeline_pending.py tests/test_micro_visual_unified.py tests/test_micro_visual_unified_integration.py tests/test_micro_visual_continuation.py tests/test_micro_visual_finalize.py
```

stdout（完整）：
```
............................................................             [100%]
```
stderr：空。

统计：**collected 60，passed 60，failed 0，skipped 0，exit code 0**。无失败 traceback。原始输出：`pytest_full_stdout.txt`、`pytest_full_stderr.txt`、`pytest_collect.txt`（隔离 worktree）。

## 4. `classify_jobs(original_root)` 完整输出

调用脚本（隔离 worktree）：
```python
from pathlib import Path
from wechat_video.micro_visual_unified import classify_jobs
ROOT = Path(r'C:\Users\Administrator\AppData\Local\Temp\opencode\micro-visual-phase1')
try:
    print('RESULT', classify_jobs(ROOT))
except Exception as exc:
    print(type(exc).__name__)
    print(str(exc))
```
只读取，未写入或修复现场文件。完整输出：
```
UnifiedDecisionError
20261126_100000884_0_micro_visual: missing required artifacts: ['visual_theme_binding.json', 'source_evidence.json']; 20261126_100000884_0_micro_visual_e2e: missing required artifacts: ['visual_theme_binding.json']; 20261127_100000764_0_micro_visual: missing required artifacts: ['visual_theme_binding.json']; 20261127_100000884_0_micro_visual_prompt_review: missing required artifacts: ['visual_theme_binding.json']; 20261128_100000884_0_micro_visual_fullrun_20261128_152438: job directory has no ledger state
```
原始输出：`classify_full_output.txt`。

## 5. 预期语义逐项核对

| 预期 | 结果 | 证据 |
|---|---|---|
| 两个诊断报告目录识别为诊断目录，不作为 job | PASS | 最新 `_job_dirs()` 在 plan.job_id 与目录名不一致且报告标记齐全时 `continue`；完整异常中未出现 `pre_flow_cleanup_retest_20261128` / `pre_flow_no_evidence_gate_20261128`。 |
| 两条无 job 目录的 pre-job ledger 正确忽略 | PASS | `PRE_JOB_STATES` 含 `STOPPED_AFTER_ARTICLE_SUMMARY`、`BLOCKED_UPSTREAM_ACQUISITION`；且 `flow_submitted is not True`；异常中未出现 `ARTICLE_SUMMARY_ACCEPTANCE` / `UPSTREAM_ACQUISITION`。 |
| 两个 DRAFT_SAVED + verified_draft job 识别为 completed，不因新 schema 阻断 | PASS | `classify_jobs()` 在必需产物检查之前用 `_has_verified_draft()` 判定 terminal 并 `completed.append`；异常中未出现 `20261126_..._v302` / `20261128_..._cleanup_..._205646`。未重复上传。 |
| `20261127_100000764_0_micro_visual` flow_submitted=true 缺 event 必须阻断 | PASS（阻断原因是前置产物缺失） | 现场 ledger 明确 `flow_submitted=true`、`draft_state=BLOCKED_FLOW_DOWNLOAD`、`reason=generation submitted but result not located`；目录缺 `visual_theme_binding.json`，故在 guard 校验前已 fail-closed。绝不可重新 Generate。 |
| 其余历史状态不明 job 继续 fail-closed | PASS | 4 个 job 均因缺 binding/source_evidence 被阻断；`fullrun_..._152438` 因无主 ledger 记录报 `job directory has no ledger state`。缺失的 `flow_submitted` 未被当作 false，缺少 event/pending 未被推断为“从未提交”。 |
| 五个历史 job 结果与现场证据一致 | PASS | 见第 4 节异常与下表。 |

## 6. 五个历史 Job 逐项结论

| Job | 分类器结论 | 现场证据 | 建议 |
|---|---|---|---|
| `20261126_100000884_0_micro_visual` | 阻断：缺 `visual_theme_binding.json`、`source_evidence.json` | 无 event/pending/report；ledger `NOT_SAVED`，`flow_submitted` 字段缺失 | 证据不足；不可续作、不可重新 Generate |
| `20261126_100000884_0_micro_visual_e2e` | 阻断：缺 `visual_theme_binding.json` | 有 `final.mp4`，无 event/pending/upload 报告；ledger `FAILED_DRAFT_SAVE`，`flow_submitted` 缺失 | 证据不足；不得凭视频文件推断草稿已保存 |
| `20261127_100000764_0_micro_visual` | 阻断：缺 `visual_theme_binding.json` | ledger `flow_submitted=true`，明确已提交但结果未定位；无 event | 必须阻断；绝不再 Generate |
| `20261127_100000884_0_micro_visual_prompt_review` | 阻断：缺 `visual_theme_binding.json` | `STOPPED_BEFORE_FLOW_SUBMIT`，无 event/pending；`flow_submitted` 缺失 | 当前必须阻断；不可当作无未完成任务 |
| `20261128_100000884_0_micro_visual_fullrun_20261128_152438` | 阻断：`job directory has no ledger state` | 目录有 plan/flow_prompt/source_evidence，但主 ledger 无该 job_id | 身份不明，必须阻断 |

## 7. 安全与交付
- 未运行 BAT、未启动浏览器、未访问 Flow、未 Generate、未消耗积分、未上传、未保存草稿、未发布。
- 未读取或输出 Cookie、Token、Session、密码、浏览器配置或个人凭据。
- 报告 SHA-256 见本文件末尾计算值；只提交本文件到诊断分支，不改诊断快照源代码，不创建/更新 PR。

最终结论：**PASS**（验收任务本身通过；真实 BAT 仍因现场历史 job 数据被 fail-closed 阻断，不属于本轮修复范围）。

报告正文（追加本行前）SHA-256: 79451210f1fa8243b2d99d64ccc58650cf0b85d01a078646b70cceddd9bc5221
