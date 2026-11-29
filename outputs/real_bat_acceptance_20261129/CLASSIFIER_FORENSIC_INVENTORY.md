# 统一 BAT 分类器故障：只读现场盘点

基线：工作区 `C:\Users\Administrator\AppData\Local\Temp\opencode\micro-visual-phase1`，分支 `unified-micro-visual-bat-20261128`，HEAD `cb60536ea2b6afc29a861f58ce5e17ad4fef2487`。本轮只读；未运行 BAT、未改代码/配置/状态/产物。

## 一、工作区修改盘点

`git status --short` 共 37 项：3 项 tracked 修改 + 34 项未跟踪路径。

### Tracked 修改

| 文件 | 当前 SHA256 | diff 摘要 |
|---|---|---|
| `config/channels_upload.json` | `f0c839d0b3fb2fee6a0e7c09236772919cd43a942ac7770000df6d8fd8accb71` | 新增非敏感 `account_id="sph2Wunsevdg194"`；`headless: true → false`。无凭据/Cookie/Token 变更。 |
| `src/wechat_video/channels_metadata.py` | `fa005cf469dabebf45d78821ae690d07659218dbb0a475ed9e285e1bf231c0b2` | `validate_channels_metadata()` 新增 `allow_empty_description=False` 参数；描述为空时按该开关决定放行。 |
| `src/wechat_video/channels_uploader.py` | `06b03a147fbd032905b027155d706e14f422e2991509c9e8d52cde74232272c7` | `ensure_edge_session()` session 校验/启动细节；新增 `_SAVE_READY_JS`、`_wait_for_save_ready()`、`_save_button_state_diagnostics()`、`_resolve_clickable_save_button()`；改动 `_verify_browser_mouse_target()` 与 `_click_draft_save_by_browser_mouse_once()` 的点击前就绪/诊断逻辑。总计 +381/-16。 |

判断：`channels_metadata.py` 与 `channels_uploader.py` 的改动属于**视频号草稿保存/保存按钮就绪与浏览器会话**功能，不影响文章发现、Planner、Stage A/B、Flow 提交或分类器；但属于未提交的工作区修改。

### 未跟踪路径（不删除、不移动）

```
.opencode/agents/micro-visual-content-planner.md
.opencode/agents/micro-visual-theme-extractor.md
config/micro_visual.json
docs/LITERATURE_MICRO_VISUAL_V3.0.2.md
docs/reports/
source.mp4
src/wechat_video/micro_visual_article_source.py
src/wechat_video/micro_visual_browser_lifecycle.py
src/wechat_video/micro_visual_content_summary.py
src/wechat_video/micro_visual_dedup.py
src/wechat_video/micro_visual_download.py
src/wechat_video/micro_visual_flow_result.py
src/wechat_video/micro_visual_plan.py
src/wechat_video/micro_visual_status.py
src/wechat_video/micro_visual_summary_source.py
src/wechat_video/micro_visual_upload_adapter.py
src/wechat_video/micro_visual_upload_browser.py
tests/test_micro_visual_content_summary.py
tests/test_micro_visual_download.py
tests/test_micro_visual_download_flow.py
tests/test_micro_visual_env_isolation.py
tests/test_micro_visual_identity_preflight.py
tests/test_micro_visual_integration.py
tests/test_micro_visual_page_binding.py
tests/test_micro_visual_page_selection.py
tests/test_micro_visual_root_cause_fixes.py
tests/test_micro_visual_save_helper_fix.py
tests/test_micro_visual_save_ready_state.py
tests/test_micro_visual_status_and_lifecycle.py
tests/test_micro_visual_summary_and_cli.py
tests/test_micro_visual_upload_adapter.py
tests/test_micro_visual_upload_lifecycle.py
tests/test_micro_visual_upstream_and_flow_id.py
tests/test_micro_visual_v302.py
```

## 二、历史 job 目录盘点

原始数据见 `inventory_data.json`。标记说明：plan marker = `micro_visual_plan.json`。

| 目录名 | plan marker / plan.job_id | ledger / state / flow_submitted | binding | source_evidence | flow_prompt | pending | event | verified_draft |
|---|---|---|---|---|---|---|---|---|
| `20261126_100000884_0_micro_visual` | 有 / 同名 | 有 / `NOT_SAVED` / null | 无 | 无 | 有 | 无 | 无 | 无 |
| `20261126_100000884_0_micro_visual_e2e` | 有 / 同名 | 有 / `FAILED_DRAFT_SAVE` / null | 无 | 有 | 有 | 无 | 无 | 无 |
| `20261126_100000884_0_micro_visual_v302` | 有 / 同名 | 有 / `DRAFT_SAVED` / null | 无 | 无 | 有 | 无 | 无 | **有** / `复合胶束在乳液界面横向铺展` |
| `20261127_100000764_0_micro_visual` | 有 / 同名 | 有 / `BLOCKED_FLOW_DOWNLOAD` / **true** | 无 | 有 | 有 | 无 | 无 | 无 |
| `20261127_100000884_0_micro_visual_prompt_review` | 有 / 同名 | 有 / `STOPPED_BEFORE_FLOW_SUBMIT` / null | 无 | 有 | 有 | 无 | 无 | 无 |
| `20261128_100000884_0_micro_visual_cleanup_20261128_205646` | 有 / 同名 | 有 / `DRAFT_SAVED` / **true** | 有 | 有 | 有 | 无 | 有（旧 schema） | **有** / `盐效应与界面离子调控` |
| `20261128_100000884_0_micro_visual_fullrun_20261128_152438` | 有 / 同名 | **无** | 无 | 有 | 有 | 无 | 无 | 无 |
| `pre_flow_cleanup_retest_20261128` | 有 / `20261128_..._205646`（复制品） | 命中被复制的 job id / `DRAFT_SAVED` / true | 有 | 无 | 无 | 无 | 无 | 有 |
| `pre_flow_no_evidence_gate_20261128` | 有 / `20261128_..._202757` | 有 / `STOPPED_BEFORE_FLOW_SUBMIT` / null | 有 | 有 | 有 | 无 | 无 | 无 |

分类：
- **真正生产 job 且已完成**：`..._v302`（旧版草稿已保存）、`..._cleanup_..._205646`（本次成功草稿，event prompt SHA 与当前 Prompt 一致）。
- **缺少续作材料的历史 job**：`20261126_..._micro_visual`、`..._e2e`、`..._v302`、`20261127_100000764_0_micro_visual`、`..._prompt_review`、`..._fullrun...`（后者连主 ledger 记录都缺失）。其中 `BLOCKED_FLOW_DOWNLOAD` + `flow_submitted=true` 却没有 event/pending，属于真实数据缺陷，不能自动续作。
- **被误认为 job 的验收报告目录**：`pre_flow_cleanup_retest_20261128`、`pre_flow_no_evidence_gate_20261128`；它们因保存过 `micro_visual_plan.json` 副本而被 `JOB_MARKER` 识别为 job，但并非生产 job 目录。
- `flow_submitted` 为 null 的旧 ledger 记录表示字段缺失，不等于 false。

## 三、ledger-only 记录盘点

| job_id | 最新 draft_state | flow_submitted | verified_draft | run_id | 判断 |
|---|---|---|---|---|---|
| `ARTICLE_SUMMARY_ACCEPTANCE` | `STOPPED_AFTER_ARTICLE_SUMMARY` | null（缺失） | 无 | 无 | 记录字段含 `article_summary_run_dir`、`article_summary_sha256`、`upstream_run_id`、`created_at`，无 job 目录；可确认为 **pre-job / 旧版摘要阶段记录**，但当前 `PRE_JOB_STATES` 不含该状态，故被分类器判为“无 job 目录”。 |
| `UPSTREAM_ACQUISITION` | `BLOCKED_UPSTREAM_ACQUISITION` | null（缺失） | 无 | 无 | 记录仅含 `created_at`、`error`、`job_id`、`draft_state`；可确认为 **pre-job 采集阻断记录**，但当前 `PRE_JOB_STATES` 不含该状态，也被判为“无 job 目录”。 |

## 四、11 月 28 日历史 event 盘点

文件：`outputs/20261128_100000884_0_micro_visual_cleanup_20261128_205646/flow_generation_event.json`

| 项目 | 值 |
|---|---|
| 所在 job 目录 | `20261128_100000884_0_micro_visual_cleanup_20261128_205646` |
| ledger state | `DRAFT_SAVED`，`flow_submitted=true` |
| plan.job_id | `20261128_100000884_0_micro_visual_cleanup_20261128_205646` |
| binding.run_id | `mv-20261128205646-927b777d` |
| event.run_id | **不存在** |
| event.job_id | **不存在** |
| event.flow_prompt_sha256 | `d9cfdcfdd97abbd5e1739f08e78da51930533b37ae54bf5eee3383a3c63f2a43` |
| 当前实际 Prompt SHA | `d9cfdcfdd97abbd5e1739f08e78da51930533b37ae54bf5eee3383a3c63f2a43`（`flow_prompt_submitted.txt` 去尾部换行） |
| pending | 不存在（历史任务建于 pending 机制之前） |
| verified_draft | 有效：`title=盐效应与界面离子调控`，`row_text=盐效应与界面离子调控 2026年11月28日 22:35`，`draft_list_url=https://channels.weixin.qq.com/platform/post/draftListManager` |

结论：该 event 是**旧 schema 产物**，缺少新的必填 `job_id`/`run_id`，但 Prompt SHA 与当前提交 Prompt 完全一致，草稿已真实保存并回读。属于「旧数据安全兼容」问题，不是草稿保存失败。未补字段、未重写、未删除。

## 五、重新验证分类器

只读执行 `wechat_video.micro_visual_unified.classify_jobs(ROOT)`，完整异常：

```
UnifiedDecisionError
20261126_100000884_0_micro_visual: missing required artifacts: ['visual_theme_binding.json', 'source_evidence.json']; 20261126_100000884_0_micro_visual_e2e: missing required artifacts: ['visual_theme_binding.json']; 20261126_100000884_0_micro_visual_v302: missing required artifacts: ['visual_theme_binding.json', 'source_evidence.json']; 20261127_100000764_0_micro_visual: missing required artifacts: ['visual_theme_binding.json']; 20261127_100000884_0_micro_visual_prompt_review: missing required artifacts: ['visual_theme_binding.json']; 20261128_100000884_0_micro_visual_cleanup_20261128_205646: submission evidence invalid: flow_generation_event.json job_id is missing or empty; 20261128_100000884_0_micro_visual_fullrun_20261128_152438: missing required artifacts: ['visual_theme_binding.json']; ARTICLE_SUMMARY_ACCEPTANCE: ledger record has no job directory; UPSTREAM_ACQUISITION: ledger record has no job directory; pre_flow_cleanup_retest_20261128: missing required artifacts: ['flow_prompt.txt', 'source_evidence.json']; pre_flow_no_evidence_gate_20261128: job directory has no ledger state
```

原始输出：`classify_error.txt`。未修改任何状态以使分类器通过。

## 六、根因区分

### 真实数据缺陷
- 多个历史 job 缺 `visual_theme_binding.json` / `source_evidence.json`；`20261127_100000764_0_micro_visual` 的 `flow_submitted=true` 却无 event/pending；`fullrun_..._152438` 无 ledger 记录。
- 两个验收报告目录含 `micro_visual_plan.json` 副本，是现场数据，不是生产 job。

### 当前分类器的兼容性缺陷（只读判断，未修）
- `PRE_JOB_STATES` 未覆盖旧状态 `STOPPED_AFTER_ARTICLE_SUMMARY`、`BLOCKED_UPSTREAM_ACQUISITION`，导致 pre-job 记录被误判为“无目录 job”。
- `JOB_MARKER` 仅凭 `micro_visual_plan.json` 判定 job 目录，未排除验收报告目录。
- `required` 清单强制要求新版 binding/source_evidence，早期 job 从未生成这些文件。
- `validate_event()` 强制 job_id/run_id，但 11-28 的成功 event 是旧 schema，且已有有效 verified_draft 与匹配 Prompt SHA；当前无历史兼容路径。
- `flow_submitted` 缺失（null）与 `draft_state=DRAFT_SAVED` 并存的旧记录无法被识别为已完成。

### 本地工作区修改
- 3 项 tracked 修改（上传/账号配置与草稿保存逻辑），34 项未跟踪交付物；均非本轮产生，未 stash/reset/checkout/commit/push。

### 无法确定身份的现场数据
- `20261128_100000884_0_micro_visual_fullrun_20261128_152438`：目录像 job 但无 ledger 记录，不能确认是否提交过 Flow。
- `pre_flow_cleanup_retest_20261128`、`pre_flow_no_evidence_gate_20261128`：目录内 plan.job_id 指向其他 job，属于报告产物，不能当作独立 job 续作。

本轮完成后停止，未运行 BAT、未执行生产操作。


## 七、补充：三个易混淆目录的顶层证据

以下为只读盘点，仅包含诊断元数据；不含 Cookie、Token、密码、浏览器 session、完整环境变量或文章原文件。

### `outputs/pre_flow_cleanup_retest_20261128`
- 完整实际目录名：`pre_flow_cleanup_retest_20261128`
- `micro_visual_plan.json` 中的 `job_id`：`20261128_100000884_0_micro_visual_cleanup_20261128_205646`（指向另一个生产 job，非本目录身份）。
- 顶层文件：`ARTIFACT_SHA256.txt`、`BAT_STATUS_READBACK.md`、`CODE_CHANGE_SUMMARY.md`、`EXECUTION_REPORT.md`、`FINAL_FLOW_PROMPT.txt`、`SOURCE_PROVENANCE.md`、`STAGE_A_RESULT.json`、`STAGE_A_RESULT_RAW.txt`、`STAGE_A_SESSION.md`、`collect.py`、`content_manifest.json`、`content_summary.json`、`final_status.json`、`micro_visual_plan.json`、`previous_status.json`、`run_bat.py`、`run_result.json`、`stage_a_normalized.json`、`stage_a_session.json`、`visual_theme_binding.json`。
- 子目录：`LOGS`。
- ledger：命中被复制的 plan.job_id，`draft_state=DRAFT_SAVED`、`flow_submitted=true`、`verified_draft` 有效（标题 `盐效应与界面离子调控`）——这是被引用 job 的状态，不是本目录自身的状态。
- binding 有；source_evidence 无；flow event 无；pending 无；verified_draft 文件无；`flow_prompt.txt` 无；`final.mp4` 无。
- 判断：**验收产物目录**。证据：目录名与 plan.job_id 不一致；顶层以报告/SHA/脚本为主；缺少 job 必需的 source_evidence 与 flow_prompt；其 ledger 命中只因复制了别的 job 的 plan。

### `outputs/pre_flow_no_evidence_gate_20261128`
- 完整实际目录名：`pre_flow_no_evidence_gate_20261128`
- `micro_visual_plan.json` 中的 `job_id`：`20261128_100000884_0_micro_visual_nogate_20261128_202757`。
- 顶层文件：`ARTIFACT_SHA256.txt`、`CODE_CHANGE_SUMMARY.md`、`EXECUTION_REPORT.md`、`FINAL_FLOW_PROMPT.txt`、`PIPELINE_TRACE.md`、`SOURCE_PROVENANCE.md`、`collect.py`、`content_manifest.json`、`content_qa.json`、`content_summary.json`、`final_status.json`、`flow_prompt.txt`、`micro_visual_plan.json`、`planner_report.json`、`planner_summary.json`、`previous_status.json`、`run_bat.py`、`run_result.json`、`source_evidence.json`、`visual_theme.json`、`visual_theme_binding.json`。
- 子目录：`LOGS`。
- ledger：有对应记录，`draft_state=STOPPED_BEFORE_FLOW_SUBMIT`、`flow_submitted=null`（字段缺失）、无 verified_draft。
- binding 有；source_evidence 有；flow event 无；pending 无；`flow_prompt.txt` 有；`final.mp4` 无。
- 判断：**验收产物目录，但被复制的生产元数据较完整**。证据：目录名与 plan.job_id 不一致；顶层含验收报告/collect.py/run_bat.py；其被引用的 job `20261128_..._202757` 本身是此前一次真实 BAT 的中间产物，但本目录不是生产 job 目录。

### `outputs/20261128_100000884_0_micro_visual_fullrun_20261128_152438`
- 完整实际目录名：`20261128_100000884_0_micro_visual_fullrun_20261128_152438`
- `micro_visual_plan.json` 中的 `job_id`：`20261128_100000884_0_micro_visual_fullrun_20261128_152438`（与目录名一致）。
- 顶层文件：`draft_title.txt`、`flow_prompt.txt`、`micro_visual_plan.json`、`source_evidence.json`。
- 子目录：无。
- ledger：**无对应记录**（主 ledger 中没有该 job_id），因此 `draft_state`、`flow_submitted` 均不可得。
- binding 无；source_evidence 有；flow event 无；pending 无；verified_draft 无；`flow_prompt.txt` 有；`final.mp4` 无。
- 判断：**身份不明的历史目录**。它具备部分生产 job 文件且 plan.job_id 与目录名一致，但缺少主 ledger 记录、binding 与提交证据，不能确认是否提交过 Flow 或是否曾保存草稿；不能自动续作，也不能据此新建 job。

其他无法确定身份的现场数据已在第二、三、五节列明：`ARTICLE_SUMMARY_ACCEPTANCE`、`UPSTREAM_ACQUISITION`（pre-job ledger 记录无目录），以及多个缺 binding/source_evidence 的历史 job 目录。本盘点不补造、不推断、不修复。
