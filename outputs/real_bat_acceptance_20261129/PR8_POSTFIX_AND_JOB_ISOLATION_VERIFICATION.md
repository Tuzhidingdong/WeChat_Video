# PR #8 历史 Job 隔离、Flow 防重与真实上游只读核验

任务编号：**LOCAL-FINAL-ISOLATION-AND-POSTFIX-VERIFY-PR8-20261129**
目标 PR HEAD：**`58aab4c89dba79239ed68cb03860f5d51c16af7b`**（PR #8，state=open，与评论目标 SHA 一致）
本轮为合并式本地只读复验；**未运行 BAT/Flow，未 Generate、下载、上传、保存草稿或发布，未消耗积分**。

## 总判定：FAIL（指定回归集 28 项失败）；统一 BAT 生产执行 = BLOCKED / NOT RUN

- 代码行为与真实历史数据核对：PASS（详见第 2、4 节）。
- 指定回归集：**108 collected / 80 passed / 28 failed / 0 skipped，exit 1**（第 3 节）。
- 真实 daily_runs 只读发现：PASS（第 5 节）。
- 旧 Job 不再全局阻断新 Job：在真实生产工作区，5 个不确定 Job 全部进入 `unified_quarantined_jobs`，不再作为 blocked 全局阻断；但另有 2 个 `STOPPED_BEFORE_FLOW_SUBMIT` 完整身份 Job 同时满足续作条件，分类器按设计抛出 `UnifiedDecisionError` fail-closed（不猜测、不自动启动新 Job）。

---

## 1. 基线与隔离边界

| 项 | 值 |
|---|---|
| 目标 PR HEAD（评论） | `58aab4c89dba79239ed68cb03860f5d51c16af7b` |
| 实际验证 HEAD | `58aab4c89dba79239ed68cb03860f5d51c16af7b`（一致，无差异） |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\diag-pr8-postfix-20261129`，`git worktree add --detach` |
| detached 状态 | 是（`git symbolic-ref -q HEAD` 无输出） |
| 测试前 status | 0（干净检出，无 overlay，无从诊断分支/原工作区覆盖文件） |
| 测试后 status | 0 项被跟踪文件改动；18 个未跟踪项为诊断脚本/输出 txt（不改 PR 源码、测试、配置） |
| Python 解释器 | junction 指向原 `.venv`（3.12.4），原虚拟环境未修改 |
| 原始工作区（验证前=后） | HEAD `cb60536ea2b6afc29a861f58ce5e17ad4fef2487`，分支 `unified-micro-visual-bat-20261128`，git status **37 项**，未 stash/reset/clean/checkout/commit/push |
| 部署目录 / daily_runs / 历史 Job | 全程只读，未写入任何文件；账号与浏览器配置未改 |

---

## 2. 必须核对的代码行为（PR 原生代码，inspect/源码控制流）

证据文件：`src/wechat_video/micro_visual_unified.py:55-345`、`src/wechat_video/cli.py:467-481`、`src/wechat_video/micro_visual_upload_adapter.py:319-344,454,584`、`src/wechat_video/channels_uploader.py`。

| 要求 | 结果 | 源码证据 |
|---|---|---|
| `flow_submitted=true` 单调安全，后续行写 false 不得覆盖 | PASS | `_read_ledger()` :59-81 收集 `flow_submitted_seen`，循环结束后统一把 latest 的 `flow_submitted` 置 True。 |
| `flow_submitted` 缺失/null/类型异常不得当 false | PASS | :187-194、:223-233 对非法类型 quarantine（`SUBMISSION_FLAG_INVALID`）；`quarantine()` :157-175 保留 true/false/None 三态，None 不解释为 False，并保留在 `unified_quarantined_jobs`。 |
| `STOPPED_BEFORE_FLOW_SUBMIT` + 完整身份/来源绑定、无 pending/event 冲突 → 允许续作 | PASS | :288-300 `safe_pre_submit` 分支；真实数据见第 4 节两个 `resume` Job（binding/source_evidence 齐备且 guard 非 pending）。 |
| `FAILED`/`BLOCKED_UPLOADER_IDENTITY` 仅显式 false 且无冲突才续作 | PASS | :292-298 要求 `flow_flag is False`；`None` 不进入该分支。 |
| true 但无合法 event / pending 无合法 event / event 身份不匹配 / post-submit 却记 false → 隔离且不 Generate | PASS | :243-285 缺产物、guard 异常/冲突、`pending`、`SUBMITTED_WITHOUT_VERIFIED_CONTINUATION` 均 quarantine；原因含 "never Generate this job again"。 |
| 合法 `true + event` 仅续作定位/下载/上传，绝不再次 Generate | PASS | :271-279 唯一 resumable-after-submit 分支，不含 Generate 调用。 |
| 合法 `DRAFT_SAVED + verified_draft` 识别为 completed，不重复上传 | PASS | :206-217 `_has_verified_draft()` 判定后写入 `completed`，本轮真实数据见第 4 节两个 Job。 |
| 证据不完整旧 Job 进入 `unified_quarantined_jobs` 且原 ledger/pending/event/视频/目录不改 | PASS | :148-178、:315-345 仅收集到 Decision.evidence；本轮对真实数据只读，未写回。 |
| CLI state JSON 含 `unified_reason` 与 `unified_quarantined_jobs`；BAT 最终消息提示隔离数量 | PASS（源码核对） | `cli.py:467-470` 把 quarantined 数量拼入最终消息，:479-481 写入 state JSON；`run_unified()` :357,364,397 注入 `unified_reason`/`unified_quarantined_jobs`。因禁止生产入口，未实跑 run 子命令，改以源码核对 + `cli --help`（见第 3 节）。 |
| 保存按钮修复保留：CSS class/cursor-only 仅 advisory；真实 DOM disabled/aria-disabled/is_enabled/pointer-events 拦截；仅一次 mouse click | PASS（源码核对） | `micro_visual_upload_adapter.py:334-339` 注释与 advisory 逻辑；:454 `allow_empty_description=True`；:584 `expected_page=target_page`；`channels_uploader._click_draft_save_by_browser_mouse_once()` 为唯一 `page.mouse.click` 调用点。 |

### 最小修复建议（本轮未实施，供后续 PR 处理）
- 18 个 `test_guard_identity_fail_closed[...]` 仍断言 `pytest.raises(Exception)`，但当前分类器已改为「隔离不抛出」，应改断 `decision.evidence["quarantined_jobs"]`。
- `tests/test_micro_visual_upload_adapter.py` 存在未定义名 `TITLE`（应为 fixture 参数或使用 `DRAFT_TITLE` 常量）。
- 3 个分类器测试的分类文案/原因期望未同步（期望 `JOB_STATE_UNKNOWN`/旧文案，实际 `PRE_SUBMISSION_EVIDENCE_INCOMPLETE` 与新隔离原因）。

---

## 3. 隔离 worktree 回归测试（PR 原生文件，无 overlay）

完整命令：
```powershell
.venv\Scripts\python.exe -m pytest -q tests/test_micro_visual_unified.py tests/test_micro_visual_unified_integration.py tests/test_micro_visual_flow_guard.py tests/test_micro_visual_identity_ledger.py tests/test_micro_visual_pipeline_pending.py tests/test_micro_visual_continuation.py tests/test_micro_visual_finalize.py tests/test_micro_visual_guard_identity.py tests/test_micro_visual_upload_adapter.py tests/test_micro_visual_save_ready_state.py
```
结果：**108 collected，80 passed，28 failed，0 skipped，exit 1**。完整 stdout/stderr 与失败 traceback 保留在隔离 worktree 的 `pytest_stdout.txt` / `pytest_stderr.txt`。

失败清单（28 项，原样记录）：
```
test_micro_visual_unified.py::test_copied_report_folder_cannot_satisfy_real_job_ledger
test_micro_visual_unified.py::test_failed_job_with_missing_submission_flag_is_quarantined_not_resumed
test_micro_visual_identity_ledger.py::test_contradictory_identity_block_with_submitted_flow_stops
test_micro_visual_guard_identity.py::test_guard_identity_fail_closed[pending_missing_job_id]
test_micro_visual_guard_identity.py::test_guard_identity_fail_closed[pending_empty_job_id]
test_micro_visual_guard_identity.py::test_guard_identity_fail_closed[pending_missing_run_id]
test_micro_visual_guard_identity.py::test_guard_identity_fail_closed[pending_empty_run_id]
test_micro_visual_guard_identity.py::test_guard_identity_fail_closed[pending_missing_frozen_run_id]
test_micro_visual_guard_identity.py::test_guard_identity_fail_closed[pending_frozen_mismatch]
test_micro_visual_guard_identity.py::test_guard_identity_fail_closed[pending_missing_sha]
test_micro_visual_guard_identity.py::test_guard_identity_fail_closed[pending_bad_status]
test_micro_visual_guard_identity.py::test_guard_identity_fail_closed[event_missing_job_id]
test_micro_visual_guard_identity.py::test_guard_identity_fail_closed[event_empty_job_id]
test_micro_visual_guard_identity.py::test_guard_identity_fail_closed[event_missing_run_id]
test_micro_visual_guard_identity.py::test_guard_identity_fail_closed[event_empty_run_id]
test_micro_visual_guard_identity.py::test_guard_identity_fail_closed[event_missing_sha]
test_micro_visual_guard_identity.py::test_guard_identity_fail_closed[event_empty_sha]
test_micro_visual_guard_identity.py::test_guard_identity_fail_closed[event_job_mismatch]
test_micro_visual_guard_identity.py::test_guard_identity_fail_closed[event_run_mismatch]
test_micro_visual_guard_identity.py::test_guard_identity_fail_closed[event_sha_mismatch]
test_micro_visual_guard_identity.py::test_guard_identity_fail_closed[contradiction]
test_micro_visual_upload_adapter.py::test_adapter_readiness_treats_css_only_disabled_signals_as_advisory[state0]
test_micro_visual_upload_adapter.py::test_adapter_readiness_treats_css_only_disabled_signals_as_advisory[state1]
test_micro_visual_upload_adapter.py::test_adapter_readiness_treats_css_only_disabled_signals_as_advisory[state2]
test_micro_visual_upload_adapter.py::test_adapter_readiness_still_blocks_real_disabled_states[False-state0-not enabled]
test_micro_visual_upload_adapter.py::test_adapter_readiness_still_blocks_real_disabled_states[True-state1-disabled attribute]
test_micro_visual_upload_adapter.py::test_adapter_readiness_still_blocks_real_disabled_states[True-state2-aria-disabled=true]
test_micro_visual_upload_adapter.py::test_adapter_readiness_still_blocks_real_disabled_states[True-state3-pointer-events:none]
```
关键断言：
- guard identity：`Failed: DID NOT RAISE Exception`（生产已改为 quarantine，测试仍期待异常）。
- uploader：`NameError: name 'TITLE' is not defined`。
- 分类器：`assert 'PRE_SUBMISSION_EVIDENCE_INCOMPLETE' == 'JOB_STATE_UNKNOWN'`、`assert 'missing is not False' in ...`（期望未同步）。

附加命令（均 exit 0）：
```powershell
.venv\Scripts\python.exe -m compileall -q src/wechat_video/micro_visual_unified.py src/wechat_video/cli.py tests/test_micro_visual_unified.py tests/test_micro_visual_unified_integration.py
.venv\Scripts\python.exe -m wechat_video.cli --help
```
`--help` 输出 79 行，含 `run-micro-visual-unified` 子命令；未调用任何 run 子命令。
本任务不要求重跑全仓 pytest；上次 387 项中 7 项失败已在既有报告记录，本次不作为阻塞项。

---

## 4. 真实历史 Job：只读分类验证

### 4.1 部署目录 `E:\Agent\WeChat\Video`
用隔离 worktree 的 PR `classify_jobs()` 对部署目录只读分类：`action=new`、`job_id=None`、**0 quarantined、0 completed**，原因 `no safe unfinished job; starting a full new production run`。该部署目录不存在 `runtime/micro_visual_jobs.jsonl`，`outputs/` 下也无任何 `micro_visual` Job 目录，因此这里没有可枚举的历史 Job。
> 结论：评论第 4 节设想的五个不确定 Job 等历史数据并不在部署目录，而在真实生产工作区 `C:\Users\Administrator\AppData\Local\Temp\opencode\micro-visual-phase1`（其 `runtime/micro_visual_jobs.jsonl` 26,725 字节）。下面 4.2 对该真实生产根做只读分类，以满足"列出每个历史 Job 最终分类及原因"的要求。

### 4.2 真实生产根（原始工作区）逐 Job 只读分类
方法：调用 PR 分类器自身的 `_read_ledger()`（含 `flow_submitted` 单调合并）与 `_job_dirs()` 读取真实数据；在独立 scratch 目录中为每个 Job 放入其**真实** ledger 记录与**真实** Job 目录 junction，再调用同一 `classify_jobs()` 得到逐 Job 分类；全程不写回原始工作区、不调用续作入口。证据：`perjob_classify_results.json`、`perjob_stdout.txt`、`ledger_dump.txt`。

| # | Job ID | 最终 state / flow_submitted | 分类器结果 | 分类 / 原因（摘要） |
|---|---|---|---|---|
| 1 | `20261126_100000884_0_micro_visual` | NOT_SAVED / true | quarantine | `SUBMITTED_WITHOUT_VERIFIED_CONTINUATION`：缺 `visual_theme_binding.json`、`source_evidence.json`；flow_submitted=true，结果不确定，绝不再 Generate。 |
| 2 | `20261126_100000884_0_micro_visual_e2e` | FAILED_DRAFT_SAVE / true | quarantine | `SUBMITTED_WITHOUT_VERIFIED_CONTINUATION`：缺 `visual_theme_binding.json`；flow_submitted=true，绝不再 Generate。 |
| 3 | `20261126_100000884_0_micro_visual_v302` | DRAFT_SAVED / true | **completed** | `verified_draft` 有效，识别为已完成，不重复上传。 |
| 4 | `20261127_100000764_0_micro_visual` | BLOCKED_FLOW_DOWNLOAD / true | quarantine | `SUBMITTED_WITHOUT_VERIFIED_CONTINUATION`：缺 `visual_theme_binding.json`；**flow_submitted=true 且无合法 generation event，结果不确定，绝不允许再次 Generate**（评论第 4 节重点项）。 |
| 5 | `20261127_100000884_0_micro_visual_prompt_review` | STOPPED_BEFORE_FLOW_SUBMIT / None | quarantine | `PRE_SUBMISSION_EVIDENCE_INCOMPLETE`：缺 `visual_theme_binding.json`（pre-submit 证据不完整）。 |
| 6 | `20261128_100000884_0_micro_visual_cleanup_20261128_205128` | STOPPED_BEFORE_FLOW_SUBMIT / None | **resume** | 完整身份/绑定，非 pending/event 冲突，安全 pre-submit 续作（不 Generate 新内容）。 |
| 7 | `20261128_100000884_0_micro_visual_cleanup_20261128_205646` | DRAFT_SAVED / true | **completed** | `verified_draft` 有效，识别为已完成，不重复上传。 |
| 8 | `20261128_100000884_0_micro_visual_fullrun_20261128_152438` | （无 ledger 状态）/ None | quarantine | `JOB_STATE_UNKNOWN`：job 目录无 ledger 状态，提交状态未知。 |
| 9 | `20261128_100000884_0_micro_visual_nogate_20261128_202757` | STOPPED_BEFORE_FLOW_SUBMIT / None | **resume** | 完整身份/绑定，安全 pre-submit 续作。 |
| 10 | `ARTICLE_SOURCE` | BLOCKED_ARTICLE_SOURCE / None | ignored（continue） | ledger-only pre-job 记录，无 production job 目录，不是视频 Job。 |
| 11 | `ARTICLE_SUMMARY_ACCEPTANCE` | STOPPED_AFTER_ARTICLE_SUMMARY / None | ignored（continue） | 同上。 |
| 12 | `UPSTREAM_ACQUISITION` | BLOCKED_UPSTREAM_ACQUISITION / None | ignored（continue） | 同上。 |

汇总核对（对照评论第 4 节）：
- 两个 `DRAFT_SAVED + verified_draft` Job（#3、#7）→ completed，不重复上传：PASS。
- 纯 pre-job ledger 记录（#10/#11/#12，实际 3 条）→ 被忽略，不进入队列：PASS（多于预期的 2 条，均为只读 ignore）。
- 有完整诊断报告标记而被排除的目录（实际 3 个）：`flow_and_draft_acceptance_20261128`、`pre_flow_cleanup_retest_20261128`、`pre_flow_no_evidence_gate_20261128`，均含 `EXECUTION_REPORT.md`、`ARTIFACT_SHA256.txt`、`CODE_CHANGE_SUMMARY.md`，`_job_dirs()` 排除：PASS（多于预期的 2 个）。
- 五个既有不确定 Job（#1、#2、#4、#5、#8）→ 全部进入 `unified_quarantined_jobs`，不再作为 blocked 全局阻断：PASS。
- 同一个 classifier 在**整个**真实生产根上一次性运行时，`resumable=[205128, 202757]`、`blocked=[]`，因存在 2 个 resumable 而按设计抛出 `UnifiedDecisionError: unclear which job to continue`（:310-314）。这是 fail-closed 安全行为：不会在新 Job 与旧 Job 之间猜测，也不会因缺字段误判为未提交而重新 Generate 或重复上传。新独立 Job 因此**未自动启动**，但原因不是五个不确定 Job 的全局阻断。
- 所有历史文件、ledger、pending/event、视频与目录均保持原样：PASS。

---

## 5. 真实 daily_runs 输入：只读发现

使用 PR HEAD 的 `upstream_article_source.discover_upstream_literature_runs()`，配置由部署配置读取（未硬编码日期）：
- daily_runs：`E:\Agent\WeChat\data\daily_runs`（存在）
- publication evidence：`E:\Agent\WeChat\Video\outputs`（存在）
- 日期窗口：`2026-11-23` ~ `2026-11-29`（7 天，来自 `_article_date_window()`）；timezone、account key/name、expected Biz ID 均取配置
- 结果：**1 个合格候选，23 个拒绝**
- 最新合格条目：
  - article_id：`100000884_0`
  - title：罗巍晁栋梁团队发文Adv. Mater.：盐效应反常诱导单胶束单层组装筑牢无枝晶界面
  - local_date：`2026-11-25`
  - source_run_id：`20261124T145207-d1e7fee3`
  - `slot1.md` exact-byte SHA-256 实测：`0f3456a638798e44eef071d6710bd9644b727aab619dcb05cfe0ce5f9511b7f2`（与 manifest `markdown_sha256` 一致）
- 拒绝原因摘要（前若干）：缺 `review_state.json`、缺 `delivery_result.json`、无匹配 Video evidence bundle 等；未 materialize、未调用 Planner、未生成 summary、未修改 daily_runs/outputs。证据：`latest_candidate_identity.json`、`real_verify_output.txt`。

---

## 6. 前置条件矩阵

| 项 | 判定 |
|---|---|
| 隔离 worktree / detached / 无 overlay / PR HEAD 原生文件 | PASS |
| 原始工作区 37 项状态保持不变 | PASS |
| 代码行为（单调提交标记、三态不误判、隔离、防重、completed、单次点击、CLI state 字段） | PASS（源码核对 + 真实数据分类） |
| 指定回归测试（108 项） | **FAIL**（28 failed） |
| compileall / CLI --help | PASS |
| 部署根历史 Job 分类 | PASS（new，0 阻断；该目录无历史数据） |
| 真实生产根历史 Job 分类与隔离 | PASS（5 quarantine、2 completed、2 resume→fail-closed 歧义、pre-job/诊断目录排除） |
| 真实 daily_runs 发现与 SHA | PASS（1 候选，SHA 一致） |
| 统一 BAT 生产执行 | **BLOCKED / NOT RUN** |
| 真实 Flow/下载/上传/草稿/发布 | **NOT RUN**（本轮禁止） |

本轮未运行 BAT/Flow，未调用生产入口，未 Generate、未下载、未上传、未保存草稿、未发布、未消耗积分；未修改原工作区、PR #8、部署目录、daily_runs 或任何历史 Job。报告不含 account_id、Cookie、Token、Session、浏览器个人数据或完整文章正文。

报告正文（不含本行）SHA-256: `d348d47d67ae6bf4e33de1e0c3a480a0a5f5d088cb2edd495eeb14344045f773`
