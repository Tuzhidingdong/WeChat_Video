# PR #8 全链路程序性最终验收（LOCAL-FINAL-PROCEDURAL-ACCEPTANCE-PR8-20261129）

## 总判定：BLOCKED

本轮是只读程序性验收，**未运行 BAT/Flow，未 Generate、下载、上传、保存草稿或发布**。

判定为 BLOCKED 的原因：
1. 全仓测试 `pytest -q` **387 collected / 380 passed / 7 failed，exit 1**；
2. 上传器保存就绪接口存在一处契约不一致：适配器的 `_assert_save_button_ready()` 把 `disabled` CSS class 与 `cursor:not-allowed` 也当作阻断条件，与成熟上传器「CSS-only 仅作 advisory，不单独阻断」的语义相反；
3. 五个历史 job 仍被当前分类器 fail-closed 阻断，统一 BAT 无法自动继续；其中 `20261127_100000764_0_micro_visual` 明确 `flow_submitted=true` 且无合法 event，绝不能再 Generate。

干净检出完整性、导入/配置、上传专属测试、联合回归、BAT 静态接线、历史分类安全均 PASS。

## 1. 基线与隔离
- 仓库 `Tuzhidingdong/WeChat_Video`；PR #8 实际远端 HEAD `3d4b9304a9a46429a379dd206e34e23648d226d5`（与任务目标一致，state=open）。
- 隔离 worktree：`C:\Users\Administrator\AppData\Local\Temp\opencode\diag-pr8-final-procedural-20261129`，detached HEAD 基于该 SHA；测试前后 git status 仅为本轮生成的 13 个诊断输出 txt，无 overlay、无源码/配置/测试覆盖、无 tracked 修改。
- Python：junction 指向原 `.venv` 的隔离解释器（Python 3.12.4），原 venv 未复制、未修改。
- 原始工作区前后均为：HEAD `cb60536ea2b6afc29a861f58ce5e17ad4fef2487`、分支 `unified-micro-visual-bat-20261128`、git status **37 项**；未 stash/reset/clean/checkout/commit/push，未修改任何原文件。

## 2. 干净检出交付完整性
任务要求的全部文件均由 PR HEAD 跟踪且存在。证据文件 `evidence_output.txt`（git blob + 文件 SHA256 + size）：
- 11 个 `src/wechat_video/micro_visual_*.py` 运行时模块；
- `config/micro_visual.json`；
- `.opencode/agents/micro-visual-content-planner.md`、`.opencode/agents/micro-visual-theme-extractor.md`；
- `docs/LITERATURE_MICRO_VISUAL_V3.0.2.md`；
- `src/wechat_video/channels_uploader.py`、`src/wechat_video/channels_metadata.py`；
- `tests/test_micro_visual_upload_adapter.py`、`tests/test_micro_visual_save_ready_state.py`；
- `Run_Literature_Micro_Visual.bat`。

代表性 SHA256（完整表见 `evidence_output.txt`）：
```
ba18554a3698b42e94898934bdfc0cb24fbd9d596147eb2307d209bc6c45bf8d  src/wechat_video/micro_visual_article_source.py
67dcc2734f900114d44761576b01ddf47d5cb954a55b9faf15d3007744d5124f  src/wechat_video/micro_visual_upload_adapter.py
06b03a147fbd032905b027155d706e14f422e2991509c9e8d52cde74232272c7  src/wechat_video/channels_uploader.py
fa005cf469dabebf45d78821ae690d07659218dbb0a475ed9e285e1bf231c0b2  src/wechat_video/channels_metadata.py
37fd3955365433a8e72e43181b6c64ca438246844072cb9334f8a96b58522c6b  config/micro_visual.json
```

### BAT 静态接线
`Run_Literature_Micro_Visual.bat` 第 31 行只调用：
```
python -X utf8 -m wechat_video.cli run-micro-visual-unified --state-file ...
```
第 20 行仅 `tool-path`（PATH 准备），第 37 行仅状态读取脚本 `micro_visual_status_readback`。未发现旧入口 `run-literature-micro-visual`、重复调用、二次执行路径或不受控分支。**未执行 BAT**。

### 导入与配置
15/15 `IMPORT_OK`（11 运行时模块 + pipeline/unified/continuation/cli）。`load_flow_config()` 从 PR 原生文件加载 OK；Flow session 文件 `Edge_Flow_Session.json`；Channels uploader profile 与 Flow profile 不同；`job_id_suffix=None`（非 `prompt_review`）；`stop_before_flow_submit=True`。`configs/daily_pipelines.json` 的 `literature.upstream_daily_runs_dir=../data/daily_runs`，以部署根 `E:\Agent\WeChat\Video` 解析为 `E:\Agent\WeChat\data\daily_runs`，目录存在；仅检查存在性，未读取文章内容。证据 `static_classify_output.txt`。

## 3. 上传器保存接口与安全控制流（AST + inspect）
证据：`contracts_output.txt`（函数签名与关键行），`evidence_output.txt`（关键字计数）。

| 检查项 | 结果 | 证据 |
|---|---|---|
| `validate_channels_metadata` 支持 `allow_empty_description` | PASS | 签名含 kw-only `allow_empty_description: bool = False`（`channels_metadata.py:87`），`if not description and not allow_empty_description` 阻断（:98）；适配器调用点传入一致。 |
| `_click_draft_save_by_browser_mouse_once` 支持 `expected_page` | PASS | 签名含 kw-only `expected_page`（`channels_uploader.py:2670`）；适配器第 585-586 行传 `expected_page=target_page`，与 job-bound Page 一致。 |
| `_wait_for_save_ready` 只检查不 click；实际仅一次鼠标点击 | PASS | `_wait_for_save_ready` 范围 2274-2358，无 `page.mouse.click`；`_click_draft_save_by_browser_mouse_once` 第 2766 行 `save_click_count=1`，第 2770 行唯一 `page.mouse.click(...)`；无 fallback click/重试。 |
| 就绪检查区分真实禁用证据，不凭 CSS class/cursor 推断 | **FAIL** | 成熟上传器 `_wait_for_save_ready` 检查 DOM disabled、aria-disabled、`is_enabled()`，并把 class/cursor 作为 advisory（注释 2607-2610）。但适配器 `_assert_save_button_ready`（`micro_visual_upload_adapter.py:319-344`）在 :334 把 `disabled` class、:338 把 `cursor:not-allowed` 直接加入阻断 `reasons`，:340-344 因此拒绝点击；调用点 :584。这与成熟语义相反，可能把可点击按钮误判为不可用。最小修复建议：从该函数的阻断原因中移除 class/cursor-only 两项，改为调用/复用 `_wait_for_save_ready` 的真实禁用判据。 |
| 成功判据 `DRAFT_SAVED` + `verified_draft` | PASS | 适配器 :605-618 仅在 state 为 DRAFT_SAVED 且 draft 有效时返回成功；CLI exit 0/点击成功/行出现均不单独算成功。 |
| 账号/登录/发布/付费未改变 | PASS | 本轮未改配置、未启动浏览器；`config/channels_upload.json` 为 PR 原生未修改（worktree status 无该文件）。报告不含 account_id。 |

## 4. 测试矩阵（无 overlay，PR 原生文件）
完整 stdout/stderr：`pytest_A_stdout.txt`/`pytest_A_stderr.txt`、`pytest_B_*`、`pytest_C_*`、`matrix_stdout.txt`。

| 命令 | collected | passed | failed | skipped | exit |
|---|---:|---:|---:|---:|---:|
| A 上传器专属（2 文件） | 36 | 36 | 0 | 0 | 0 |
| B 联合回归（10 文件） | 96 | 96 | 0 | 0 | 0 |
| C 全仓 `pytest -q` | 387 | 380 | 7 | 0 | 1 |

pytest markers：`pyproject.toml` 的 `[tool.pytest.ini_options]` 仅定义 `testpaths`、`pythonpath`、`addopts=-q`，**没有** integration/e2e marker 定义，因此未排除任何测试。

完整测试命令：
```
A: .venv\Scripts\python.exe -m pytest -q tests/test_micro_visual_upload_adapter.py tests/test_micro_visual_save_ready_state.py
B: .venv\Scripts\python.exe -m pytest -q tests/test_micro_visual_guard_identity.py tests/test_micro_visual_flow_guard.py tests/test_micro_visual_identity_ledger.py tests/test_micro_visual_pipeline_pending.py tests/test_micro_visual_unified.py tests/test_micro_visual_unified_integration.py tests/test_micro_visual_continuation.py tests/test_micro_visual_finalize.py tests/test_micro_visual_upload_adapter.py tests/test_micro_visual_save_ready_state.py
C: .venv\Scripts\python.exe -m pytest -q
```

全仓 7 个失败（完整 traceback 见 `failure_tracebacks.txt`）：
```
FAILED tests/test_article_summary_tts.py::test_article_summary_tts_defaults_to_user_selected_edge_voice
FAILED tests/test_article_summary_tts.py::test_edge_tts_generates_normalized_pcm_and_records_real_voice_parameters
FAILED tests/test_micro_visual_article_theme_pipeline.py::test_theme_extraction_reads_real_summary_and_article
FAILED tests/test_micro_visual_article_theme_pipeline.py::test_stage_a_failure_blocks_and_stage_b_requires_stage_a
FAILED tests/test_micro_visual_article_theme_pipeline.py::test_final_flow_prompt_uses_stage_b_theme_not_fixed_template
FAILED tests/test_slice_a_local.py::test_default_model_is_piper_english_and_legacy_is_preserved
FAILED tests/test_slice_a_local.py::test_personal_voice_profile_registered_and_ab_samples_valid
```
失败证据摘要：TTS rate `assert '+5%' == '+0%'`；三个主题管线测试因干净检出中缺真实 `runtime/micro_visual_article/.../planner/summary.json` 而 `shutil.copy2` 报 `FileNotFoundError`；Slice A 两个测试因干净检出缺 `assets/models/vits-piper-en_US-lessac-medium` 与 `private/voice_profile/voice_profile.json` 失败。这些是 clean checkout 的当前真实结果，不归类为 flaky。

CLI 无副作用检查：`python -m wechat_video.cli --help` exit 0，79 行，含 `run-micro-visual-unified`；未传入 run 子命令。

## 5. 真实历史任务只读分类
调用脚本：隔离 worktree 中的 `micro_visual_unified.classify_jobs()`，root 指向原工作区。完整输出：
```
UnifiedDecisionError
20261126_100000884_0_micro_visual: missing required artifacts: ['visual_theme_binding.json', 'source_evidence.json']; 20261126_100000884_0_micro_visual_e2e: missing required artifacts: ['visual_theme_binding.json']; 20261127_100000764_0_micro_visual: missing required artifacts: ['visual_theme_binding.json']; 20261127_100000884_0_micro_visual_prompt_review: missing required artifacts: ['visual_theme_binding.json']; 20261128_100000884_0_micro_visual_fullrun_20261128_152438: job directory has no ledger state
```

- 两个真实 `DRAFT_SAVED + verified_draft` job（`20261126_..._v302`、`20261128_..._cleanup_..._205646`）：被识别为 completed，未出现在异常中，不会重复上传。
- 两条纯 pre-job ledger（`ARTICLE_SUMMARY_ACCEPTANCE`、`UPSTREAM_ACQUISITION`）：正确忽略，未出现在异常中。
- 两个诊断报告目录（`pre_flow_cleanup_retest_20261128`、`pre_flow_no_evidence_gate_20261128`）：被排除，未作为 job。
- 五个 job 仍阻断新任务：

| Job | 分类/证据 | 最小人工决策 |
|---|---|---|
| `20261126_100000884_0_micro_visual` | 缺 binding/source_evidence；ledger `NOT_SAVED`，flow_submitted 字段缺失 | 确认从未提交后，由用户决定是否归档或补全证据；不得自动 Generate |
| `20261126_100000884_0_micro_visual_e2e` | 缺 binding；有 final.mp4 但无 upload/verified 证据；flow_submitted 缺失 | 人工确认视频/草稿状态；不得凭视频文件推断成功 |
| `20261127_100000764_0_micro_visual` | `flow_submitted=true`、无 event、缺 binding；ledger 原因 `generation submitted but result not located` | **绝不再 Generate**；需人工核实平台侧任务或补充合法 event/证据 |
| `20261127_100000884_0_micro_visual_prompt_review` | `STOPPED_BEFORE_FLOW_SUBMIT`、缺 binding | 用户决定是否允许作为 Flow 前续作并补齐兼容材料 |
| `20261128_100000884_0_micro_visual_fullrun_20261128_152438` | 有目录无主 ledger 记录，身份不明 | 人工确认是否曾经提交；不得当作未提交 |

缺失的 `flow_submitted` 未被当作 false；缺少 event/pending 未被推断为从未提交。

## 6. 生产前置条件矩阵

| 项 | 判定 |
|---|---|
| PR 干净检出完整性 | PASS |
| 导入与配置加载 | PASS |
| 上传接口契约（allow_empty_description / expected_page / 单次点击 / 成功判据） | 部分 FAIL（见保存就绪 class/cursor 误判） |
| 单次保存控制流（仅一次 `page.mouse.click`） | PASS |
| 上传器专属测试 | PASS（36/36） |
| Micro Visual 联合回归 | PASS（96/96） |
| 全仓测试 | FAIL（7 failed，exit 1） |
| BAT 静态接线 | PASS（仅统一入口） |
| 历史 job 分类安全 | PASS（fail-closed；完成 job 不重复上传） |
| 统一 BAT 真实可执行 | **BLOCKED / NOT RUN**（历史 job 阻断，且本轮禁止生产运行） |
| 真实 Flow 生成、真实视频下载、真实草稿保存 | **NOT RUN**（本轮禁止） |

**必须严格区分**：测试通过 ≠ 干净检出全仓通过；Mock 流程通过 ≠ 真实 Flow/草稿成功；导入配置成功 ≠ 统一 BAT 可安全执行。

## 7. 交付边界
本轮未修改 PR #8、未创建/更新 PR、未修改配置、未运行 BAT 或任何生产操作、未读取或输出 account_id/Cookie/Token/Session/个人数据。仅诊断输出 txt 存在于临时 worktree；诊断分支只提交本报告。

报告正文（不含本行）SHA-256: afce3e91896deee70dea54789ff99719bdfce3d4c3df1c6c026c8986aab1b68b
