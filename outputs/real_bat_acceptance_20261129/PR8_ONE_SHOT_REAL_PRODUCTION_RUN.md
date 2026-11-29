# PR #8 一次性真实 Micro Visual 全链路运行报告

任务编号：**LOCAL-PR8-ONE-SHOT-REAL-MICRO-VISUAL-PRODUCTION-20261129**
目标 PR HEAD / 实际 HEAD：`199bfb0cddf522266d46656edb23a95ee53a1bcf`（一致）
真实运行根：`C:\Users\Administrator\AppData\Local\Temp\opencode\micro-visual-phase1`

## 最终结论：FAILED

用户扫码登录后授权继续，共发生 **三次** 生产入口调用：
1. 第一次：`BLOCKED_UPLOADER_IDENTITY`（账号身份预检未通过，安全停止，未 Generate）；
2. 第二次（扫码登录后续作）：`FAILED`——`BrowserType.connect_over_cdp: Timeout 15000ms exceeded`，失效的 Flow CDP 会话 `ws://127.0.0.1:9621/...`；
3. 第三次（用户要求重试 Flow 浏览器后）：`FAILED`——`Page.goto: net::ERR_CONNECTION_CLOSED at https://labs.google/flow`，网络层无法访问 Flow 站点；浏览器会话本身已修复且健康。

三次均**未点击 Flow Generate、未消耗任何 Flow credits、未生成新视频、未下载视频、未保存草稿、未发布**。报告按规则省略 account_id、Cookie、Token、Session、浏览器个人数据与完整文章正文。

---

## 1. 基线与导入路径证明

| 项 | 值 |
|---|---|
| 目标 PR HEAD | `199bfb0cddf522266d46656edb23a95ee53a1bcf` |
| 隔离 worktree HEAD | `199bfb0cddf522266d46656edb23a95ee53a1bcf`（一致） |
| detached | 是（`git symbolic-ref -q HEAD` 无输出） |
| worktree git status | 生产调用前 **0**（诊断脚本全部移至 worktree 外的 scratch 目录）；生产调用后 **0** |
| `wechat_video.__file__` | `C:\Users\Administrator\AppData\Local\Temp\opencode\diag-pr8-realrun-20261129\src\wechat_video\__init__.py` |
| `wechat_video.cli.__file__` | `C:\Users\Administrator\AppData\Local\Temp\opencode\diag-pr8-realrun-20261129\src\wechat_video\cli.py` |
| venv | junction 指向原 `.venv`，未修改 |

唯一生产调用（仅此一次，未运行旧工作区 BAT，未复制真实数据到 worktree）：
```powershell
$env:PYTHONPATH = "<DETACHED_WORKTREE>\src"
$LOCAL_TOOL_PATH = & .venv\Scripts\python.exe -X utf8 -m wechat_video.cli tool-path
if ($LOCAL_TOOL_PATH) { $env:PATH = "$LOCAL_TOOL_PATH;$env:PATH" }
.venv\Scripts\python.exe -X utf8 -m wechat_video.cli run-micro-visual-unified --project-root "C:\Users\Administrator\AppData\Local\Temp\opencode\micro-visual-phase1" --state-file "C:\Users\Administrator\AppData\Local\Temp\opencode\micro-visual-phase1\runtime\micro_visual_last_status.json"
```
`tool-path` 本次返回空（不影响运行）；CLI 正常启动并完成到身份预检阶段。stdout/stderr 保存在 scratch（`production_stdout.txt` / `production_stderr.txt`，stderr 为空）。

## 2. 原始工作区保护（运行前=运行后）

| 项 | 运行前 | 运行后 |
|---|---|---|
| branch | `unified-micro-visual-bat-20261128` | 同左 |
| HEAD | `cb60536ea2b6afc29a861f58ce5e17ad4fef2487` | 同左 |
| git status 项数 | **37** | **37** |

未 checkout/reset/stash/clean/commit/push，未覆盖或清理 37 项未提交修改。

## 3. 运行前硬性检查（全部只读，全部通过）

1. PR HEAD 与 worktree HEAD 一致、status=0、导入路径属于 detached worktree（见第 1 节）。
2. 原始工作区基线 37 项（见第 2 节）。
3. `runtime/micro_visual_history_policy.json` SHA-256 = **`dd0ef573b33079305ec98d35ec10b1231c95fc6e82c6fa5820f89fb58e7c2d94`**（与期望完全一致）。
4. `ignored_job_count=12`，12 个 ID 与基线清单完全一致；含 A `20261128_100000884_0_micro_visual_cleanup_20261128_205128` 与 B `20261128_100000884_0_micro_visual_nogate_20261128_202757`（均 True）。
5. 运行前 `classify_jobs(project_root)`（PR 当前代码只读）：`action=new`、`job_id=None`、reason `no safe unfinished job; starting a full new production run; 12 pre-policy historical job(s) ignored without deleting their files`；evidence：`ignored_history_job_ids` = 12 项，`quarantined_jobs=[]`、`superseded_job_ids=[]`、`completed_jobs=[]`。无基线后新 Job 需要竞争。
6. 运行前 ledger SHA `b14d181b5afb33f2b21238c6b93f890c35e18787d9f261b9964a71cd00715864`（26,725 B）、dedup SHA `34f839d760de6936b96c6fa39ca391f2ca15d74478b70369e8f8bc13c7246584`（1,297 B）、outputs 顶层目录 36 个、outputs 全文件清单 SHA `74d1d9a069050fa9164641a34f58e8585e936d7201eab5500c3f73228ea75739`。
7. Flow 配置（运行根 `config/micro_visual.json`）：**Omni Flash 1.2 / 15s / 9:16 / 720p / output_count=1**，`flow_url=https://labs.google/flow`，`headless=false`；配置文件未改写。`stop_before_flow_submit` 配置项为 `true`，但 `run_unified()` 在 new 模式下内部覆盖为 `False` 以允许完整链路（既有实现）。
8. 上传目标账号配置 `upload.account_name` = **成核生长**；实际账号身份由运行中的 uploader preflight 校验（见第 5 节），未绕过、未切换账号、未改 Profile/Session。
9. 文章输入由当前 PR 代码实时 upstream discovery 获得：目录 `E:\Agent\WeChat\data\daily_runs`，evidence `E:\Agent\WeChat\Video\outputs`，窗口 `2026-11-23`~`2026-11-29`（7 天），account_key `research_subscription`。结果 **1 个合格候选 / 23 个拒绝**：
   - article_id `100000884_0`
   - title 罗巍晁栋梁团队发文Adv. Mater.：盐效应反常诱导单胶束单层组装筑牢无枝晶界面
   - local_date `2026-11-25`，source_run_id `20261124T145207-d1e7fee3`
   - `markdown_sha256` = slot1.md 实测 SHA = `0f3456a638798e44eef071d6710bd9644b727aab619dcb05cfe0ce5f9511b7f2`
   - 未复用旧 visual_prompt / 旧 Planner summary / 旧主题。
10. 运行前未调用 Planner 预热、未提前创建 Job、未提前点击 Flow。

## 4. 完整阶段记录

| 阶段 | 结果 | 证据 |
|---|---|---|
| 统一入口分类 | new，12 历史 ID ignored | stdout JSON；Decision（第 3 节） |
| 实时 upstream discovery | 1 合格候选（见第 3 节） | `discovery_check_out.txt` |
| 新 Article Package + Planner content-only summary | 完成 | `outputs/mv10/20261129_165028_994538_100000884_0_micro_visual_content_summary/summary.json` SHA `4a3882a49c36068c44cf2ded1798c7d4457ebc2b1d65f35f006a09d106c37e94`；`runtime/micro_visual_article/20261129_100000884_0_micro_visual_prompt_review/planner/summary.json` 同 SHA；`content_qa_report.json` SHA `56879bada639a5764017109126eeaf248f4d7442e0a536264d62d0ea99c22845` |
| Content Planner 调用统计 | 2 次（content planner + theme extractor），tokens 25,347 / 25,602，cost_usd=0.0 | `production_stdout.txt` |
| Theme Planner | 完成 | `.../visual_theme.json` SHA `b736ca2d3bff7cdb5a81b3712c039fbc99a7b4f1bd153313e21e408132e8929b`；`visual_theme_raw.json/.txt` SHA `ee91553de84df020ee6a9a17b22e684ddf0a8eca66851d365f89a5277ace25c7`；`stage_a_session.json` SHA `223b0925c9c9cb0dbbbc4ea8fd4a4e198af5138318e4ba9f90a86a614598cafa` |
| draft_title 选取 | 完成（仅写入标题字段，未送入 Flow prompt） | 见第 6 节 |
| Flow Prompt（全新、英文） | 完成 | `flow_prompt.txt` SHA `dcb68291ad03944373366a77d5ade889abc4c5f6d9b210008354c35b242f9c68` |
| dedup 检查 | 通过（未拦截），新记录已追加 | dedup 新行（第 7 节） |
| **uploader identity preflight** | **失败 → 安全停止** | state `BLOCKED_UPLOADER_IDENTITY`，reason `Channels account identity preflight failed before Flow generation`（第 5 节） |
| durable pending marker | **未创建**（全库 `flow_submission_pending.json` count=0） | `postrun_result.txt` |
| Flow Generate | **未点击** | 无 pending、无 generation event、无新 credits 证据 |
| generation event 身份校验 | 未发生（全库仅 2 个旧 event，均属历史 Job） | `postrun_result.txt` |
| 视频定位/下载/完整性验证 | 未发生（download root 仅 5 个旧 MP4，无本轮新文件） | `final_evidence_result.txt` |
| 草稿保存 / 列表回读 | 未发生 | state.draft_title=null、verified_draft=null |
| Publish / Send / Schedule / 发布 | **否**（state.automatic_publication=false，全库无 publish/published 文件命中） | state JSON；`final_evidence_result.txt` |

**新 Job / run_id**：
- job_id：`20261129_100000884_0_micro_visual_prompt_review`
- run_id（ledger 与 binding）：`mv-20261129164823-0e85d833`
- 最终 state 中的 `run_id`：`mv-20261129164823-b40b5965`（统一入口外层 run_id，与 pipeline 内部 run_id 不同，均如实记录）
- 新 Job 目录 5 文件 SHA：`micro_visual_plan.json`=`488199cfbb80cf029f34339403b09a34b1b977654744c42d4e3a12df341b40ca`、`visual_theme_binding.json`=`637238dd25da9b79b2ae3d24623f76dab60fcd38a58f1c64e8a4ff65cd366e69`、`source_evidence.json`=`91ed5be8ae7ec945c693ad7ad83800f78c09ba9737b990028a5f1f50a7ac0a9f`、`flow_prompt.txt`=`dcb68291ad03944373366a77d5ade889abc4c5f6d9b210008354c35b242f9c68`、`draft_title.txt`=`47a71fb8e5b16aa57f170387f8e94b8b216bd404d9bdbbaa17b6bc59b08ba932`
- binding 身份一致：`article_id=100000884_0`、`source_run_id=20261124T145207-d1e7fee3`、`source_article_sha256=0f3456a6…1b7f2`、`summary_sha256=4a3882a4…37e94`、`visual_theme_sha256=b736ca2d…8929b`、`flow_prompt_sha256=47d9bb8d…5e3`（与 plan.visual_prompt_sha256 一致）

## 5. 阻断阶段准确证据（uploader identity）

state 中 `identity` 字段（已按规则省略 account_id / session_pid）：
- `account_name`：成核生长
- `home_url`：https://channels.weixin.qq.com/platform
- `create_url`：https://channels.weixin.qq.com/platform/post/create
- `verified`：**false**
- `reason`：**`home_identity_not_confirmed`**
- `login_required`：false
- `page_url`：https://channels.weixin.qq.com/login.html
- `visible_account_name`：false；`visible_account_id`：false

准确状态：`state=BLOCKED_UPLOADER_IDENTITY`、`success=false`、`exit_code=2`、`draft_title=null`、`verified_draft=null`。
CLI 退出码 2；stdout 消息：`[统一入口:new] 视频上传未完成，流程已安全停止；历史基线 12 个初始化 Job 已停止参与自动选择；原始文件保留，不删除、不续作`。
按任务规则：身份无法核实 → **立即停止**，未尝试其他账号、未登录、未绕过身份校验、未重试、未再次调用生产入口。
浏览器清理（state.browser_cleanup）：uploader 浏览器（本 Job 拥有）已 terminate；flow 浏览器为 reused/unchanged，未关闭。

## 6. 标题、账号、保存动作

- `draft_title`（plan 与 draft_title.txt）：盐析降低胶束亲水性，静电排斥减弱，进而在液滴界面铺展成单层…（完整值见 job 目录文件；标题仅用于视频号标题字段，未进入 Flow prompt）
- 上传目标账号名称：成核生长（配置值；实际身份校验未通过，见第 5 节）
- 保存动作：**未发生**（identity 预检失败发生在 Generate 之前，未到上传阶段）
- 草稿列表回读：**未发生**（无草稿可回读）
- `DRAFT_SAVED + verified_draft`：**未达成**（均为 null）；CLI exit 0 不算成功，本次 exit 2

## 7. 历史数据变更核对（append-only，无改写/删除）

| 数据 | 运行前 | 运行后 | 性质 |
|---|---|---|---|
| `runtime/micro_visual_jobs.jsonl` | SHA `b14d181b…15864`，26,725 B | SHA `ed43c4f54e5aabe4de4434139078d4aeb2baddf41e8e4afd41c06188fea87b3e`，27,875 B | **仅追加 1 行**本轮 Job：`job_id=20261129_100000884_0_micro_visual_prompt_review`、`created_at=2026-11-29T16:52:46`、`draft_state=BLOCKED_UPLOADER_IDENTITY`、`flow_submitted=false`、`run_id=mv-20261129164823-0e85d833`、`reason=Channels account identity preflight failed before Flow generation` |
| `runtime/micro_visual_dedup.jsonl` | SHA `34f839d7…6584`，1,297 B | SHA `6c5c8d7136c470c1ddc7d65a48fb91e8de61dc00a239b7dca3400f807f5b129b`，1,891 B | **仅追加 1 行**本轮记录：`selected_sentence_sha256=0cd76e81334aafe4b310cd0293b7da6c79fffb8cd8b833fb799c02846657d9a5`、`visual_prompt_sha256=47d9bb8d…5e3`、`scene_recipe_sha256=8ee6541bc7dee695c77598e53b6db44c723d5e3cc6e7fbfb8174f11213180906`、`flow_submitted=false`、`state=BLOCKED_UPLOADER_IDENTITY`、`used=false`（未消耗 credits/未保存草稿，故未标记 used） |
| `runtime/micro_visual_history_policy.json` | SHA `dd0ef573…c2d94` | SHA `dd0ef573…c2d94`（951 B，未变） | **完全不变** |
| 旧 Job 目录 / 旧视频 / pending / event / 草稿证据 | — | — | **未删除、移动、改写、清理或合并**；A/B 等 12 个 ID 仍被 ignored |
| 新增目录 | — | `outputs/20261129_100000884_0_micro_visual_prompt_review`、`outputs/mv10/20261129_165028_994538_100000884_0_micro_visual_content_summary`、`runtime/micro_visual_article/20261129_100000884_0_micro_visual_prompt_review/planner/` | 本轮新 Job 产物，**未删除** |

outputs 全文件清单 SHA 由 `74d1d9a0…75739` 变为 `a12144026a9dcfa7cac34a9df071453a91e9909fc74b1dd46883e000115fb077`，差异仅来自上述新增目录（另有一个更早遗留目录 `20261127_100000764_0_micro_visual_source_summary_120542` 在本次比对清单中出现，为运行前已存在、本轮未写入）。

## 8. 禁止操作确认

- Publish / Send / Schedule / 发布：**否**
- 第二次 Generate / 自动重试 / 增加 output_count：**否**（Generate 一次都未发生）
- 绕过 Flow guard / dedup / 身份校验 / 草稿 readback：**否**
- 清除或改写 history policy / 旧 ledger / 旧 Job / dedup ledger / 旧视频：**否**（仅追加本轮记录）
- 修改账号 / Profile / Session / 付款 / Flow 参数 / 发布设置：**否**
- 修改 PR 源码 / 测试 / 配置 / 热修后继续：**否**
- 覆盖原始工作区 37 项修改：**否**
- 伪报成功：**否**（如上如实报告两次调用的真实结果）

---

## 9. 扫码登录后继续（第二次生产入口调用）

用户明确要求「打开浏览器，我扫码登录后继续」。操作与结果：

1. 用 PR HEAD 代码调用 `channels-session --project-root E:\Agent\WeChat\Video`，在专用 Edge profile `E:\Agent\WeChat\Video\runtime\edge-profile` 打开 `https://channels.weixin.qq.com/login.html`；返回 `account_verified=false`，等待用户扫码。
2. 用户确认「已登录」后，只读复核 session：`edge_pid=20220`、CDP `127.0.0.1:8523`、`_listener_pid=20220`、`_cdp_version` 可用、profile 指纹/命令行校验均通过。`channels-inspect` 因期望 headless 会话而报「recorded CDP session is invalid」（工具语义不匹配，非登录失败），未据此判定身份。
3. 用户授权继续，执行**第二次** `run-micro-visual-unified`（同一真实运行根、同一 state 文件、同一 detached worktree 与 PYTHONPATH）。结果：
   - `unified_mode=resume`，`unified_job_id=20261129_100000884_0_micro_visual_prompt_review`（第一次运行创建的 Job 满足显式 `flow_submitted=false` 的安全续作条件）；
   - `state=FAILED`，`exit_code=2`，`success=false`，`draft_title=null`，`verified_draft=null`；
   - 准确错误：`BrowserType.connect_over_cdp: Timeout 15000ms exceeded`（`<ws connecting> ws://127.0.0.1:9621/devtools/browser/dc4e0940-0eb1-4414-9948-7a41852ed87b` → `<ws connected>` 后超时），属于**失效的 Flow CDP 会话**，发生在 Flow 提交前；未点击 Generate。
   - `state.run_id=mv-20261129171455-a2f4164e`。
4. 浏览器清理：flow 浏览器 PID 24452（本 Job 拥有）已 terminate；uploader 浏览器 PID 20220 为 reused/unchanged（扫码登录会话保留）。
5. ledger 再次**仅追加 1 行**：`job_id=20261129_100000884_0_micro_visual_prompt_review`、`created_at=2026-11-29T17:15:25`、`draft_state=FAILED`、`flow_submitted=false`、上述 CDP 错误；ledger SHA 变为 `bba97aea0adbf0fcda37dc0f874da666e7df2334e4505d6343d4e26c5666d9b8`，size 28,295 B。
6. dedup SHA `6c5c8d7136c470c1ddc7d65a48fb91e8de61dc00a239b7dca3400f807f5b129b`（未变）；policy SHA `dd0ef573b33079305ec98d35ec10b1231c95fc6e82c6fa5820f89fb58e7c2d94`（未变）。
7. 新 Job 目录新增 `draft_title_effective.txt`（SHA `5b94980cf5bbb370974b6bda06cf42d53c4899406047d314e50179858538d90d`）与 `uploader_identity.json`（SHA `e001930cb59cbe347e747d4b7a10638b36373594ae2933db017a18c8f335164b`，内容未读取、未发布，避免 account_id 泄露）。
8. 全库 `flow_submission_pending.json` count=0；`flow_generation_event.json` 仍仅 2 个旧 event；无本轮新下载目录；无草稿、无发布。
9. 原始工作区前后仍为 `cb60536…` / 37 项；隔离 worktree status=0。

**当前状态：未成功生成视频，未保存草稿。**

---

## 10. 重试 Flow 浏览器（第三次生产入口调用）

用户要求「重试flow浏览器」。操作与结果：

1. 只读确认 Flow 会话失效：`runtime/browser/Edge_Flow_Session.json` 记录 `edge_pid=24452`、port `9621`，CDP 端点无响应；该 profile 无存活进程。
2. 用 PR HEAD 代码调用 `micro_visual_browser.ensure_flow_session()`（project_root=真实运行根）重建 Flow 浏览器：新 `edge_pid=9656`、port `12050`、headed、`user_data_dir=C:\Users\Administrator\AppData\Local\Temp\opencode\micro-visual-phase1\runtime\browser\Edge_Flow_Profile`；`_cdp_version(12050)` 正常返回 `Edg/158.0.4370.45` 与新 websocket。Flow 会话已修复。
3. 执行第三次 `run-micro-visual-unified`（同一 detached worktree / PYTHONPATH / 真实运行根，命令行与第 0 节一致）。结果：
   - `unified_mode=resume`、`unified_job_id=20261129_100000884_0_micro_visual_prompt_review`；
   - `state=FAILED`、`exit_code=2`、`success=false`、`draft_title=null`、`verified_draft=null`；
   - 准确错误：`Page.goto: net::ERR_CONNECTION_CLOSED at https://labs.google/flow`（`navigating to "https://labs.google/flow", waiting until "domcontentloaded"`）——**网络层无法访问 Flow 站点**，浏览器连接已不再报错；发生在 Flow 提交前，未点击 Generate。
   - `state.run_id=mv-20261129172440-58a7252b`。
4. 浏览器清理：flow 浏览器 PID 9656 与 uploader 浏览器 PID 20220 均为 `reused_or_unchanged_session`（未被本次终止）；Flow CDP 12050 仍健康。
5. ledger 再追加 1 行：`created_at=2026-11-29T17:24:58`、`draft_state=FAILED`、`flow_submitted=false`、上述 `ERR_CONNECTION_CLOSED` 错误；ledger SHA `52c9af93aaeafe429d87e13f90a3b9d10ce748907cb41897693fe48aa0c545fd`，size 28,620 B。
6. dedup SHA `6c5c8d7136c470c1ddc7d65a48fb91e8de61dc00a239b7dca3400f807f5b129b`（未变）；policy SHA `dd0ef573b33079305ec98d35ec10b1231c95fc6e82c6fa5820f89fb58e7c2d94`（未变）。
7. `flow_submission_pending.json` count=0；`flow_generation_event.json` 仍仅 2 个旧 event；无本轮下载目录；无草稿、无发布。
8. 原始工作区仍为 `cb60536…` / 37 项；隔离 worktree status=0；未运行 BAT、未热修代码。

**当前阻断为网络层（无法连接 `https://labs.google/flow`），浏览器会话与账号登录均已就绪。未再发起第四次调用。**

报告正文（不含本行）SHA-256: `359f4a455d65662d90ba2c283e6df8aa243a1821d31ada25d4e0fa445b32eb3c`
