# PR #8 历史基线重置与最新 Job 续作策略验收

任务编号：**LOCAL-PR8-HISTORY-RESET-AND-LATEST-RESUME-POLICY-20261129**
目标 PR HEAD：**`199bfb0cddf522266d46656edb23a95ee53a1bcf`**（PR #8，state=open；评论目标 SHA 与实际最新远端 HEAD 一致）
用户授权口径：现有历史全部退出自动续作/自动选择集合，以后遇到历史优先复用最近一次。本轮只做基线初始化与验收，**不是生产运行授权**。

## 总判定：PASS；生产执行 NOT RUN

基线已在真实运行根一次性创建，全部旧数据逐字节不变；回归全绿；最新候选选择策略与 fail-closed 行为均验证通过。

---

## 1. 基线与隔离边界

| 项 | 值 |
|---|---|
| 评论目标 HEAD | `199bfb0cddf522266d46656edb23a95ee53a1bcf` |
| 实际验证 HEAD | `199bfb0cddf522266d46656edb23a95ee53a1bcf`（一致，无差异） |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\diag-pr8-histpolicy-20261129`，`git worktree add --detach` |
| detached 证明 | `git symbolic-ref -q HEAD` 无输出 |
| 测试前 status | 0（无 overlay，无从原工作区/诊断分支复制文件） |
| 测试后 status | 被跟踪文件改动 0；仅诊断脚本/输出文件 |
| **导入路径证明** | 显式 `$env:PYTHONPATH=<worktree>\src`；`wechat_video.__file__` = `C:\Users\Administrator\AppData\Local\Temp\opencode\diag-pr8-histpolicy-20261129\src\wechat_video\__init__.py`，确认不是 venv editable install 指向的部署源码 |
| 原始工作区（前=后） | HEAD `cb60536ea2b6afc29a861f58ce5e17ad4fef2487`，分支 `unified-micro-visual-bat-20261128`，status **37 项**；未 stash/reset/clean/checkout/commit/push，未整理覆盖 |

---

## 2. 新代码核对

`git diff --stat 4f2b294..199bfb0` 仅 3 文件：`src/wechat_video/cli.py`（+26/-1）、`src/wechat_video/micro_visual_unified.py`（+181/-26）、`tests/test_micro_visual_unified.py`（+72）。本轮 Agent 未修改任何源码/测试。

| 要求 | 结果 | 源码证据 |
|---|---|---|
| `initialize_history_policy(root)` 一次性、幂等、原子创建；corrupt ledger 拒绝；已有基线绝不覆盖 | PASS | `micro_visual_unified.py:145-185`：`path.is_file()` 直接 `_load_history_policy()` 返回（不覆盖）；`_read_ledger()` 的 corrupted 非空则 raise；用 `path.open("x")` 原子创建，`FileExistsError` 时回读已有基线。 |
| CLI `initialize-micro-visual-history-policy --project-root` | PASS | `cli.py:305` 注册子命令，:420 `initialize_history_policy(args.project_root.resolve())`；`--help` exit 0，含 `--project-root` 选项。 |
| `classify_jobs()` 忽略基线 ID | PASS | `:225-226` 载入 policy，`:265` 遍历 `(set(ledger) | set(dirs)) - set(ignored_history)`。 |
| 多个候选按最新 `created_at` 选择；较旧进 `superseded_job_ids` | PASS | `:395-432` 解析 `_created_at_timestamp()`，排序取 `dated[-1]`，`superseded=dated[:-1]` 的 job_id。 |
| 时间缺失/碰撞 fail-closed，不按目录名猜 | PASS | `:415-429` 缺时间 raise `missing/invalid created_at`；时间戳重复 raise `created_at collision`。 |
| 最新候选为 manual-block 则阻塞，不回退旧 Job | PASS | `:439-449` 选中的 `blocked` 直接返回 `Decision("blocked", ...)`；较旧候选仅列为 superseded。 |
| verified 草稿终态不重复上传 | PASS | 沿用 `:206-217` `DRAFT_SAVED + _has_verified_draft()` → completed；回归测试通过。 |
| CLI 最终状态/state JSON 回报忽略数与较旧候选数 | PASS | `cli.py:483-492` 拼入消息（含较旧候选数量），:504-505 写入 state JSON；`micro_visual_unified.py:500-501,535-536` 注入 `unified_ignored_history_job_ids` / `unified_superseded_job_ids`。 |
| 旧 Job 文件不删除；重复初始化不吸收新 Job | PASS | 基线仅写策略文件；scratch 复验见第 3 节 s1。 |

---

## 3. 完整回归与静态检查

命令（原样执行，10 文件未删减，`PYTHONPATH` 指向隔离 worktree）：
```powershell
$env:PYTHONPATH = "<DETACHED_WORKTREE>\src"
.venv\Scripts\python.exe -m pytest -q --tb=long tests/test_micro_visual_unified.py tests/test_micro_visual_unified_integration.py tests/test_micro_visual_flow_guard.py tests/test_micro_visual_identity_ledger.py tests/test_micro_visual_pipeline_pending.py tests/test_micro_visual_continuation.py tests/test_micro_visual_finalize.py tests/test_micro_visual_guard_identity.py tests/test_micro_visual_upload_adapter.py tests/test_micro_visual_save_ready_state.py
```
结果：**108 collected / 108 passed / 0 failed / 0 skipped，exit 0**；`--tb=long` 无失败 traceback（`pytest_stderr.txt` 为空）。

```powershell
.venv\Scripts\python.exe -m compileall -q src/wechat_video tests/test_micro_visual_unified.py tests/test_micro_visual_unified_integration.py
```
exit 0，无输出。

```powershell
.venv\Scripts\python.exe -m wechat_video.cli --help
```
exit 0，含 `initialize-micro-visual-history-policy` 子命令。

```powershell
.venv\Scripts\python.exe -m wechat_video.cli initialize-micro-visual-history-policy --help
```
exit 0；usage 含 `[--project-root PROJECT_ROOT]`。

### 独立 scratch root 合成 Job 验证（仅调用 `initialize_history_policy` / `classify_jobs`，无 pipeline/Generate/上传）
证据：`scratch_policy_results.json`、`scratch_policy_stdout.txt`。

| 场景 | 结果 |
|---|---|
| s1 基线冻结旧 Job | 初始化 `ignored_job_ids=["old-job"]`、`count=1`；初始化后 `action=new`、`1 pre-policy historical job(s) ignored`；新增 `new-job` 后 `action=resume/new-job`、`old-job` 仍在 ignored；再次初始化 `ignored_job_ids` 仍仅 `["old-job"]`（不吸收新 Job）。 |
| s2 两个合法 resumable、时间不同 | `action=resume`，选中 `newer-safe`（`2026-11-28T20:55:02`），`superseded_job_ids=["older-safe"]`（`2026-11-20T08:00:00`）。 |
| s3 较新为 MANUAL_BLOCK | `action=blocked`，job=`newer-quota`（`BLOCKED_FLOW_QUOTA`），`superseded_job_ids=["older-safe"]`，未回退续作较旧 Job。 |
| s4a 缺 created_at | `UnifiedDecisionError: cannot determine most recent unfinished job; missing/invalid created_at for no-date-1`（fail-closed）。 |
| s4b 时间戳碰撞 | `UnifiedDecisionError: cannot determine most recent unfinished job; created_at collision for tie-1,tie-2`（fail-closed）。 |
| s5 `flow_submitted=true` 旧 Job | `action=new`、quarantined `["submitted-job"]`，未进入续作。 |
| s6 无效基线（schema_version=999） | `UnifiedDecisionError: history policy has an invalid schema or ignored_job_ids`（fail-closed）。 |

---

## 4. 实际 BAT 运行根判定（写入前只读确认）

- 统一入口：`C:\Users\Administrator\AppData\Local\Temp\opencode\micro-visual-phase1\Run_Literature_Micro_Visual.bat`（存在；部署目录 `E:\Agent\WeChat\Video` 下**没有**该 unified BAT，部署目录其它 BAT 也未引用 `run-micro-visual-unified`）。
- BAT 内 `set "PROJECT_ROOT=%~dp0"` → 运行根 = BAT 自身目录，即 `C:\Users\Administrator\AppData\Local\Temp\opencode\micro-visual-phase1\`；`pushd "%PROJECT_ROOT%"`；`set "PYTHONPATH=%PROJECT_ROOT%src;%PYTHONPATH%"`。
- BAT 调用 `.venv\Scripts\python.exe -m wechat_video.cli run-micro-visual-unified --state-file ...`，**未传 `--project-root`**。
- CLI `_project_root()` = `Path(__file__).resolve().parents[2]`（`cli.py:51-52`）。只读实测：在 BAT 的 PYTHONPATH 下，`wechat_video.cli.__file__` = `...\micro-visual-phase1\src\wechat_video\cli.py`，`_project_root()` = `C:\Users\Administrator\AppData\Local\Temp\opencode\micro-visual-phase1`；在隔离 worktree PYTHONPATH 下则 = 隔离 worktree（符合预期）。
- **结论：真实运行根确认为 `C:\Users\Administrator\AppData\Local\Temp\opencode\micro-visual-phase1`，与评论给出的根一致；未向部署目录或任何其它目录写基线。**

---

## 5. 一次性历史基线初始化（唯一获准写入）

写入前只读确认：ledger 存在、两个重点 Job 目录与 5 个关键文件均存在、policy 文件**不存在**、ledger 未损坏（corrupted=0）、历史 ID 并集 12 个。随后从隔离 worktree 执行唯一获准命令（`PYTHONPATH` 指向隔离 worktree，导入路径已证明）：
```powershell
$env:PYTHONPATH = "<DETACHED_WORKTREE>\src"
.venv\Scripts\python.exe -m wechat_video.cli initialize-micro-visual-history-policy --project-root "C:\Users\Administrator\AppData\Local\Temp\opencode\micro-visual-phase1"
```
exit 0，stderr 空。

### 5.1 policy 文件
- 路径：`C:\Users\Administrator\AppData\Local\Temp\opencode\micro-visual-phase1\runtime\micro_visual_history_policy.json`
- **SHA-256：`dd0ef573b33079305ec98d35ec10b1231c95fc6e82c6fa5820f89fb58e7c2d94`**
- gitignored：`.gitignore:12:runtime/`（`git check-ignore -v` 确认）；原工作区 status 仍为 37 项。
- `initialized_at`：`2026-11-29T08:16:04+00:00`；`schema_version=1`；`policy=ignore_preexisting_history`；`ignored_job_count=12`。
- `ledger_sha256`：`b14d181b5afb33f2b21238c6b93f890c35e18787d9f261b9964a71cd00715864`
- `job_directory_names_sha256`：`64d6d67090110605e5da537d9daa86a25c08701f0f1fb8dc0941d3805ed8232c`

`ignored_job_ids`（12 项完整清单）：
```
20261126_100000884_0_micro_visual
20261126_100000884_0_micro_visual_e2e
20261126_100000884_0_micro_visual_v302
20261127_100000764_0_micro_visual
20261127_100000884_0_micro_visual_prompt_review
20261128_100000884_0_micro_visual_cleanup_20261128_205128
20261128_100000884_0_micro_visual_cleanup_20261128_205646
20261128_100000884_0_micro_visual_fullrun_20261128_152438
20261128_100000884_0_micro_visual_nogate_20261128_202757
ARTICLE_SOURCE
ARTICLE_SUMMARY_ACCEPTANCE
UPSTREAM_ACQUISITION
```
覆盖写入前 ledger ID（11）与 job 目录 ID（9）的全部并集（12）。

### 5.2 初始化前后逐字节不变证据
- ledger SHA：前 `b14d181b…15864` = 后 `b14d181b…15864`，MATCH。
- A `205128` 五文件 SHA：plan `d1dc559d…d10`、binding `be97e2c0…fc8`、evidence `be81f58f…168`、prompt `3d051970…33b`、title `0e708287…fc57`，全部 MATCH。
- B `202757` 五文件 SHA：plan `83d5daf1…b68`、binding `6cfefd53…19f0`、evidence `24024162…da5a`、prompt `3dcdca20…c9`、title `9593abb5…7ba`，全部 MATCH。
- 目录清单 SHA：前 `64d6d670…232c` = 后 `64d6d670…232c`，MATCH。
- 除新增 policy 文件外，未删除、移动、重命名或改写任何旧 ledger / Job 目录 / 视频 / Prompt / 文章证据 / pending/event / 草稿证据。

### 5.3 初始化后只读分类
用 PR HEAD 的 `classify_jobs()` 对真实根只读分类：
- `action=new`，`job_id=None`
- reason：`no safe unfinished job; starting a full new production run; 12 pre-policy historical job(s) ignored without deleting their files`
- `ignored_history_job_ids` = 上述 12 项；`superseded_job_ids=[]`；`quarantined_jobs=[]`
- `ALL_PRE_IDS_IGNORED=True`；`A_IGNORED=True`；`B_IGNORED=True`；`NO_OLD_RESUMABLE=True`
- 幂等复查：`_load_history_policy()` 回读的 ID 集合与写入一致。

证据：`policy_init_stdout.txt`、`prewrite_check_out.txt`、`postwrite_check_out.txt`。

---

## 6. 禁止操作确认与结论

未运行任何 BAT 或生产入口；未启动 Edge/微信/Flow；未登录或做身份预检；未执行 Planner/LLM 或 materialize；未 Generate、下载、上传、保存草稿或发布；未消耗积分；未删除/移动/改写任何历史 Job、ledger、pending/event、MP4 或草稿证据；未修改 PR 源码/测试/配置。唯一写入为上述 gitignored policy 文件。

| 前置条件 | 判定 |
|---|---|
| 目标 HEAD / detached / 无 overlay / 导入路径证明 | PASS |
| 新代码（初始化、CLI、忽略基线、最新选择、fail-closed、manual-block、verified 终态、state JSON） | PASS |
| 完整回归 108/108、compileall、两个 CLI --help | PASS |
| scratch 合成 Job 7 场景 | PASS |
| 实际 BAT 运行根判定 | PASS（workspace，与评论一致） |
| 一次性基线初始化 + 12 ID 覆盖 + 旧数据逐字节不变 + 分类 ignored | PASS |
| 统一 BAT / Flow 生产执行 | **NOT RUN** |

报告不含 account_id、Cookie、Token、Session、浏览器个人数据或完整文章正文。

报告正文（不含本行）SHA-256: `b580a6fcc2e125d9e259cccc4393681fe827fdb843a07e0afc59fe058308d2c0`
