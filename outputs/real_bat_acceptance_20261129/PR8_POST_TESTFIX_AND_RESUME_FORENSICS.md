# PR #8 测试修正验收 + 两个真实 resumable Job 只读取证

任务编号：**LOCAL-PR8-POST-TESTFIX-AND-RESUME-FORENSICS-20261129**
目标 PR HEAD：**`4f2b2942860e5a3520af24ab2c2df125672f09ae`**（PR #8，state=open；评论目标 SHA 与实际最新远端 HEAD 一致，无差异）
任务性质：本地回归验收 + 只读取证，**不是生产运行授权**。

## 总判定：PASS（验收与取证完成）；续作选择 **BLOCKED**（无法客观区分，须人工决策）；生产执行 **NOT RUN**

---

## 1. 基线与隔离边界

| 项 | 值 |
|---|---|
| 评论目标 HEAD | `4f2b2942860e5a3520af24ab2c2df125672f09ae` |
| 实际验证 HEAD | `4f2b2942860e5a3520af24ab2c2df125672f09ae`（一致） |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\diag-pr8-posttestfix-20261129`，`git worktree add --detach` |
| detached 证明 | `git symbolic-ref -q HEAD` 无输出 → detached=True |
| 测试前 status | 0（干净检出，无 overlay，无从诊断分支/原工作区复制文件） |
| 测试后 status | 被跟踪文件改动 0；仅新增诊断脚本/输出 txt（不改 PR 源码、测试、配置） |
| Python | junction 指向原 `.venv`（3.12.4），未修改原虚拟环境 |
| **关键隔离措施** | 该 venv 存在指向部署目录 `E:\Agent\WeChat\Video\src` 的 editable install；所有测试运行均显式设置 `PYTHONPATH=<隔离worktree>\src`，实测 `wechat_video.__file__` 指向隔离 worktree 的 `src\wechat_video\__init__.py`，确保验证的是 PR HEAD 原生代码而非部署源码。 |
| 原始工作区（验证前=后） | HEAD `cb60536ea2b6afc29a861f58ce5e17ad4fef2487`，分支 `unified-micro-visual-bat-20261128`，status **37 项**，未 stash/reset/clean/checkout/commit/push，未覆盖/删除/整理 |
| 部署目录 / daily_runs / 历史 Job | 全程只读，未写入任何文件 |

---

## 2. 测试修正验收

### 2.1 变更范围（确认只改测试，未改生产源码）
`git diff --stat 58aab4c..4f2b294` 仅 4 个测试文件、+27/-11：
```
tests/test_micro_visual_guard_identity.py     | 18 +++++++++++++++---
tests/test_micro_visual_identity_ledger.py    | 15 +++++++++------
tests/test_micro_visual_unified.py            |  4 ++--
tests/test_micro_visual_upload_adapter.py     |  1 +
```
提交序列：`5936a2e test: define micro-visual draft title fixture` → `f9c9957 test: assert malformed historical Flow evidence is quarantined` → `98eac3c test: align quarantine classification assertions` → `4f2b294 test: quarantine conflicting submitted identity records`。生产源码零改动。

### 2.2 测试契约核对（与当前实现一致性）

| 要求 | 结果 | 证据 |
|---|---|---|
| 补充 `TITLE` 常量，修复 7 个 readiness case 的 NameError | PASS | `test_micro_visual_upload_adapter.py` 新增 `TITLE = "盐效应与界面离子调控"`；7 个 case 全部通过。 |
| 18 个 malformed pending/event 旧 Job 进入 quarantine，不被 resume/Generate/upload | PASS | `test_guard_identity_fail_closed` 改为断言 `unified_mode == "new"`、quarantined `[JOB]`、`calls.get("generate",0)==0`、`"upload" not in calls`。 |
| new-job 只通过 stub，不调用真实 pipeline | PASS | 用例内定义 `new_run()` stub 返回 `NEW_JOB_STUB`，通过 `deps={"new_run": new_run}` 注入；断言 `calls["new_run"]` 被调用。 |
| `flow_submitted=true` 不因后续 false 变为可续作 | PASS | `test_prior_flow_submitted_true_cannot_be_erased_by_later_false_ledger_row`、`test_submitted_job_never_resubmits_generate`、`test_post_submit_state_with_false_flag_is_quarantined_as_conflicting_evidence` 全部通过。 |
| 有效 event 的 Job 只续作定位/下载/上传，不再 Generate | PASS | `test_valid_pending_and_event_resume_without_generate`、`test_pending_plus_valid_event_allows_only_resume`、`test_submitted_without_video_resumes_download_without_new_generate`、`test_submitted_with_video_skips_download_and_uploads` 通过。 |
| 已 verified 草稿不重复上传 | PASS | `test_completed_job_is_not_uploaded_again`、`test_completed_job_does_not_upload`、`test_uncertain_jobs_are_reported_while_verified_drafts_remain_completed`、`test_save_confirmation_requires_verified_draft` 通过。 |
| 分类断言同步 | PASS | `PRE_SUBMISSION_EVIDENCE_INCOMPLETE`、`SUBMISSION_STATUS_UNKNOWN` 原因 "lacks positive evidence"、冲突记录 `SUBMITTED_WITHOUT_VERIFIED_CONTINUATION` 且 reason 含 "conflicts"，均与实现一致。 |

未发现测试契约仍有问题；未为通过测试修改任何源码或测试。

### 2.3 完整回归结果
命令（原样执行，10 个文件，未删减）：
```powershell
.venv\Scripts\python.exe -m pytest -q --tb=long tests/test_micro_visual_unified.py tests/test_micro_visual_unified_integration.py tests/test_micro_visual_flow_guard.py tests/test_micro_visual_identity_ledger.py tests/test_micro_visual_pipeline_pending.py tests/test_micro_visual_continuation.py tests/test_micro_visual_finalize.py tests/test_micro_visual_guard_identity.py tests/test_micro_visual_upload_adapter.py tests/test_micro_visual_save_ready_state.py
```
结果：**108 collected / 108 passed / 0 failed / 0 skipped，exit 0**。进度行 `[100%] 108 passed`。`--tb=long` 下无任何失败 traceback（stdout 仅进度点；`pytest_stderr.txt` 为空）。完整输出保留在隔离 worktree `pytest_stdout.txt` / `pytest_stderr.txt`。

附加命令（均 exit 0）：
```powershell
.venv\Scripts\python.exe -m compileall -q src/wechat_video tests/test_micro_visual_unified.py tests/test_micro_visual_unified_integration.py tests/test_micro_visual_guard_identity.py tests/test_micro_visual_upload_adapter.py tests/test_micro_visual_identity_ledger.py
.venv\Scripts\python.exe -m wechat_video.cli --help
```
compileall 无输出；`cli --help` 正常列出子命令（含 `run-micro-visual-unified`），未调用任何 run 子命令。

---

## 3. 两个真实 resumable Job 只读取证（重点）

对象（原始工作区 `C:\Users\Administrator\AppData\Local\Temp\opencode\micro-visual-phase1`，全程只读）：
- **A = `20261128_100000884_0_micro_visual_cleanup_20261128_205128`**
- **B = `20261128_100000884_0_micro_visual_nogate_20261128_202757`**

证据文件：`forensics_out.txt`、`forensics2_out.txt`、`forensics3_out.txt`、`list_jobs_out.txt`。

### 3.1 逐字段对照表

| 字段 / 证据 | A（205128） | B（202757） | 判定 |
|---|---|---|---|
| ledger 记录数 / 顺序 | 1 条，文件序 row0 | 1 条，文件序 row0 | 相同 |
| ledger `created_at` | `2026-11-28T20:55:02` | `2026-11-28T20:32:34` | A 更新 |
| ledger `draft_state` | `STOPPED_BEFORE_FLOW_SUBMIT` | 同左 | 相同 |
| ledger `flow_submitted` 三态 | 字段**不存在**（None，非 false） | 字段**不存在**（None，非 false） | 相同；均未被误判为 false |
| `micro_visual_plan.json` SHA-256 | `d1dc559d…60d10` | `83d5daf1…13b68` | 不同 |
| plan.job_id | A 的 job_id（匹配目录） | B 的 job_id（匹配目录） | 各自自洽 |
| plan.run_id（经 binding） | `mv-20261128205129-ae039b46` | `mv-20261128202758-270af5b1` | 不同 |
| plan.article_source.selected_article.article_id | `100000884_0` | `100000884_0` | **相同** |
| plan.article_source.selected_article.source_article_sha256 | `0f3456a638798e44eef071d6710bd9644b727aab619dcb05cfe0ce5f9511b7f2` | 同左 | **相同** |
| plan.article_source.upstream_acquisition.run_id（文章来源 run） | `20261124T145207-d1e7fee3` | 同左 | **相同** |
| plan.article_source.slot1_sha256 | `0f3456a6…1b7f2` | 同左 | **相同** |
| `visual_theme_binding.json` SHA-256 | `be97e2c0…5fc8` | `6cfefd53…19f0` | 不同 |
| binding.article_id | `100000884_0` | `100000884_0` | 相同 |
| binding.source_article_sha256 | `0f3456a6…1b7f2` | 同左 | 相同 |
| **binding.source_run_id** | **`20261124T145207-d1e7fee3`** | **`null`（缺失）** | **A 完整，B 缺失** |
| binding.summary_run_dir | `outputs\mv8\20261128_205330_351900_…` | `outputs\mv7\20261128_203040_883208_…` | 不同 |
| binding.summary_sha256 | `40fd0fd7…ac762`（= summary.json 实测） | `3e8b1205…5b39`（= summary.json 实测） | 各自自洽 |
| binding.visual_theme_sha256 | `5f9c9209…f3554`（= visual_theme.json 实测） | `f927461f…f47`（= visual_theme.json 实测） | 各自自洽 |
| binding.flow_prompt_sha256 | `a19fdd67…d8f2` | `6628881f…9553` | 不同 |
| `source_evidence.json` SHA-256 | `be81f58f…168` | `24024162…da5a` | 不同 |
| source_evidence.claim_ids | `["C3","C4"]` | `["C6"]` | 不同 |
| source_evidence.selected_text_source | `speech_units[1].spoken_text` | `speech_units[4].spoken_text` | 不同 |
| selected_sentence_sha256 | `fbd4725a…35db` | `2b12bcfb…0cf2` | 不同 |
| draft_title.txt SHA-256 | `0e708287…fc57` | `9593abb5…7ba` | 不同 |
| draft_title（短标题） | 氯化钾降低胶束亲水性…蜂窝状介孔聚多巴胺纳米片 | 氯化钾通过静电屏蔽和盐析…推动单胶束在乳液界面横向组装 | 不同 |
| `flow_prompt.txt` SHA-256（文件字节） | `3d051970…33b` | `3dcdca20…c9` | 不同 |
| `flow_prompt.txt` 去空白文本 SHA-256 | `a19fdd67…d8f2`（= binding.flow_prompt_sha256 = plan.visual_prompt_sha256） | `6628881f…9553`（同上对齐） | 各自自洽 |
| `flow_prompt_submitted.txt` | **MISSING** | **MISSING** | 相同 |
| pending marker `flow_submission_pending.json` | **不存在**（全库 count=0） | 同左 | 相同 |
| generation event `flow_generation_event.json` | **不存在**（全库仅 2 例，均属其它 Job） | 同左 | 相同 |
| `submission_state()` 只读判定 | `new`（pending=None，event=None） | `new`（pending=None，event=None） | 相同；均未提交 Flow |
| summary 目录文件数 | 7（含 `stage_a_session.json`、`visual_theme_raw.json/.txt`） | 4（无 stage_a_session、无 visual_theme_raw） | A 更完整 |
| `article_summary_manifest.json` SHA | `46734296…880f` | `d228186c…ad7f3` | 不同，但均含 source_run_id=`20261124T145207-d1e7fee3` |
| `content_qa_report.json` status | `PASS`，`source_article_sha256_matched=true` | `PASS`，`source_article_sha256_matched=true` | 相同 |
| planner summary SHA | `40fd0fd7…ac762`（= binding.summary_sha256） | `3e8b1205…5b39`（= binding.summary_sha256） | 各自自洽 |
| 目录/文件 mtime | `2026-11-28 20:55:02` | `2026-11-28 20:32:34` | A 更新 |
| 可验证阶段完成证据 | article summary + visual theme + prompt 构建完成；**无** pending/event/视频；止步于 Flow 提交前 | 同左 | 相同 |

全库 marker 搜索：全工作区 `flow_submission_pending.json` 0 个；`flow_generation_event.json` 仅 2 个，分别属于 `20261127_100000884_0_micro_visual_frozen_single_generation` 与 `20261128_100000884_0_micro_visual_cleanup_20261128_205646`，与 A/B 无关。

### 3.2 对评论问题的直接回答

1. **是否同一篇文章、同一 source SHA、同一 source_run_id？**
   - 同一篇文章：**是**。两者 `article_id=100000884_0`，`source_article_sha256=0f3456a638798e44eef071d6710bd9644b727aab619dcb05cfe0ce5f9511b7f2`，plan 的 `selected_article.title/local_date/published_at/canonical_url` 与 `slot1_sha256` 完全一致。
   - 文章来源 `source_run_id`：**是**（`plan.article_source.upstream_acquisition.run_id` 与 manifest 均为 `20261124T145207-d1e7fee3`）。
   - 但 **binding 层不同**：A 的 `visual_theme_binding.json.source_run_id=20261124T145207-d1e7fee3`，B 为 `null`。该差异是证据完整性差异，不改变两者同源的事实。

2. **draft_title / selected sentence / Flow prompt 是否一致？**
   - **均不一致**。draft_title.txt SHA：`0e708287…fc57` vs `9593abb5…7ba`；selected_sentence_sha256：`fbd4725a…35db` vs `2b12bcfb…0cf2`（来源分别为 `speech_units[1]` 与 `speech_units[4]`、claim C3/C4 vs C6）；flow_prompt.txt 文件 SHA：`3d051970…33b` vs `3dcdca20…c9`，去空白文本 SHA（即 binding 引用值）：`a19fdd67…d8f2` vs `6628881f…9553`。两者各自内部 SHA 链自洽，但指向不同的文案/提示词方案。

3. **哪个 Job 证据链更完整或更新？**
   - **A（205128）更完整且更新**。客观证据：① binding 含 `source_run_id=20261124T145207-d1e7fee3`，B 为 `null`；② A 的 summary 目录 7 个文件，含 `stage_a_session.json`、`visual_theme_raw.json/.txt`，B 仅 4 个；③ A ledger `created_at=2026-11-28T20:55:02`、文件 mtime `20:55:02`、run_id 时间 `20:51:29`，B 分别为 `20:32:34`、`20:32:34`、`20:27:58`；④ 两者 summary/qa/planer SHA 链均自洽，故"更完整"只体现在 ①②，"更新"体现在 ③。上述均为路径/字段/SHA/时间的客观读数。

4. **能否仅凭现有不可变证据唯一确定应续作哪一个？**
   - **不能。无法客观区分，须人工决策。** 理由：两者同时满足同一续作契约（`STOPPED_BEFORE_FLOW_SUBMIT`、`flow_submitted` 字段不存在而非 false、无 pending、无 generation event、`submission_state()==new`、必需产物齐备、qa/manifest/planner SHA 自洽），分类器对多个 resumable 明确 fail-closed 抛 `UnifiedDecisionError`，代码中没有任何对多个 resumable Job 排序或择优的规则。A 的 `source_run_id` 非空与文件更全属于完整性差异，不是实现中规定的"取消资格"条件；B 仍通过全部必需检查。按任务要求，**不得根据目录名或时间戳擅自挑选**；"A 更完整更新"是事实观察，不构成可审计的唯一选择依据。须先有明确、可审计的选择依据（人工指定，或代码级 tie-break 规则）后方可续作，本轮不做选择。

5. **与最新 daily_runs 候选的关系；直接启动新 Job 是否会重复生成同一文章？**
   - 当前 PR HEAD 只读发现（窗口 `2026-11-23`~`2026-11-29`，account_key `research_subscription`，expected Biz ID 取配置）：**1 个合格候选 / 23 个拒绝**，候选 `article_id=100000884_0`、`local_date=2026-11-25`、`source_run_id=20261124T145207-d1e7fee3`、`markdown_sha256=0f3456a638798e44eef071d6710bd9644b727aab619dcb05cfe0ce5f9511b7f2`，`slot1.md` 实测字节 SHA 与 manifest 一致。
   - 该候选与 A、B **同源同文**（同一 article_id / source SHA / source_run_id）。因此直接启动新 Job 会针对**同一篇文章**再次生成视频内容，仅 draft_title/selected sentence/visual prompt 不同，构成重复生成同一文章内容的风险。**只报告，不执行。**

### 3.3 禁止操作确认
未改动 ledger、Job 文件/目录、pending/event、视频或诊断输出；未清理、迁移、合并，未把任何 Job 标记为完成；未 materialize article package、未调用 Planner/LLM；未运行 BAT 或生产入口；未启动 Edge/微信/Flow；未 Generate、下载、上传、保存草稿或发布；未消耗积分。全部取证均为读取现有文件与只读调用分类器/guard/发现函数。

---

## 4. 原始工作区保护（前后对照）

| 项 | 验证前 | 验证后 |
|---|---|---|
| HEAD | `cb60536ea2b6afc29a861f58ce5e17ad4fef2487` | `cb60536ea2b6afc29a861f58ce5e17ad4fef2487` |
| 分支 | `unified-micro-visual-bat-20261128` | `unified-micro-visual-bat-20261128` |
| git status 项数 | **37** | **37** |

未 stash / reset / clean / checkout / commit / push；未覆盖、删除或整理任何文件。

## 5. 前置条件矩阵

| 项 | 判定 |
|---|---|
| 目标 HEAD 一致 / 全新 detached worktree / 无 overlay / PR HEAD 原生代码 | PASS |
| 测试修正与实现契约一致（5 项核对） | PASS |
| 完整回归集 108/108、compileall、CLI --help | PASS |
| 两个 Job 逐字段只读取证 | PASS |
| 唯一确定续作对象 | **BLOCKED**（无法客观区分，须人工决策） |
| 最新 daily_runs 候选与两 Job 同源、重复生成风险 | PASS（已报告，未执行） |
| 统一 BAT / Flow 生产执行 | **NOT RUN**（本任务禁止） |

报告不含 account_id、Cookie、Token、Session、浏览器个人数据或完整文章正文。

报告正文（不含本行）SHA-256: `ec055a4055028c424aebc4146a2b80b8b41b8779a958d16f9b968ee30a9a3cff`
