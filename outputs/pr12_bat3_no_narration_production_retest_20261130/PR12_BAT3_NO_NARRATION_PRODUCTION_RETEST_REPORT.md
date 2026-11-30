# PR #12 BAT 3 独立重跑：FAILED（结果已定位，但下载分辨率菜单不匹配）

用户授权本轮一次真实生产。所有测试与只读预检通过后运行了**唯一一次** BAT。本次比上轮走得更远：Flow 结果卡片已唯一定位（生成证据成立），但下载阶段的分辨率菜单不再出现 `720p Original size`，实际只显示 `1K Original size / 2K Upscaled / 4K Upscaled`，fail-closed 停止。**无视频下载、无草稿、未发布。** 已停止，不重跑 BAT、不第二次 Generate/Save。

---

## 1. 基线与隔离

| 项 | 值 |
|---|---|
| 精确 HEAD | `ca53e35aa18caad85b50863c7d17bbe565fc5044`（与 PR #12 实时一致，Draft；父 `bf73d03e…`） |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\pr12-bat3-prodretest-20261130`（新建 detached worktree） |
| 为何新建 | 原生产 worktree `pr12-bat3-no-narration-run-20261130` 除私有配置外还有未跟踪 `source.mp4`（上轮测试产物）。按任务规则不得清理或删除，改用任务允许的新 worktree；私有配置从受保护本地配置安全复制，未提交 Git |
| 新 worktree 状态 | 切换前后均仅 `M config/channels_upload.json`；私有 SHA `f0c839d0b3fb2fee6a0e7c09236772919cd43a942ac7770000df6d8fd8accb71`，账号名成核生长、ID 已配置、四项安全开关 false、cdp_host 127.0.0.1；未输出 ID |
| BAT SHA-256 | `de7c31aa077a71328d0bba7018682a623c8123fe69cf02f0d2a45928d3d9b476` |
| Python 导入 | `wechat_video.__file__` = `...\pr12-bat3-prodretest-20261130\src\wechat_video\__init__.py` |
| 原始工作区（前=后） | `cb60536…` / `unified-micro-visual-bat-20261128` / status **37**，全程只读 |

## 2. 门禁（全部通过）

- 19 文件定向回归：**exit 0，173/173 全部 PASS**；`compileall -q src/wechat_video tests/test_micro_visual_download_flow.py tests/test_micro_visual_upstream_and_flow_id.py tests/test_micro_visual_root_cause_fixes.py`：exit 0。
- 配置：`stop_before_flow_submit=false`、15s/9:16/720p/1；Flow/uploader 均 strict reuse-only、`minimize_window=false`；安全开关全 false。
- 会话：Flow 既有 PID 23748 / CDP 8811、uploader PID 20020 / CDP 2775，均存活且 CDP 正常；session/profile/创建时间与进程一致；strict `ensure_flow_session()` 复用成功；`verify_uploader_identity(config_override=...)` `verified=true`、`identity_confirmed_on_platform_home`、账号名与配置 ID 均匹配（仅布尔）；未启动新 Edge/窗口，未重启/关闭/最小化，未要求登录。
- 内容/Job：上游窗口 2026-11-24..2026-11-30，1 个新鲜候选（article_id `100000884_0`，local_date 2026-11-25，source_run_id `20261124T145207-d1e7fee3`，markdown/slot1 SHA `0f3456a6…1b7f2`）；新 worktree 中 classifier `action=new`、`job_id=None`，无 pending/event/ledger。上轮失败 Job 的记录保留在**旧 worktree** `...pr12-bat3-no-narration-run-20261130`（SHA `30fe8810…a61d`），未被清理、未被重试；本轮是独立新 worktree 中的新运行。

## 3. 唯一 BAT 运行与失败点

- Planner：content tokens 16,595（8 claims、5 title candidates、无 `speech_units` 旧字段），theme tokens 20,713；均为本轮新鲜生成。
- 新 Job：`20261130_100000884_0_micro_visual`；标题候选「盐效应驱动单胶束单层组装」；`micro_visual_plan.json` SHA `1e48cbca…16707`；`flow_prompt.txt` SHA `f37c4d96…e653`；`source_evidence.json` SHA `210e46ea…50a28`；`visual_theme_binding.json` SHA `783550df…7be31`。
- **Flow Generate 提交 1 次**：pending `mv-20261130210115-6ec8e27d`（21:04:24）、generation event 提交 21:04:25、`flow_generation_count=1`、`flow_project_id=d8d339ad-…`。结果卡片**唯一定位成功**：`flow_result_state=RESULT_LOCATED`。
- **下载失败**：`download_state=DOWNLOAD_FAILED`、`failure_stage=DOWNLOAD`、`workflow_error="'720p Original size' did not become visible in an active Flow menu; visible_match_count=0; diagnostics={'page_exact_role_matches': 0, 'visible_menu_count': 2, 'visible_match_count': 0, 'visible_menus': [{'index':0,'items':['Favourite','Reuse prompt','Animate','Add to prompt','Download','Copy','Rename','Share','Set project cover','Flag output','Move to bin']},{'index':1,'items':['1K Original size','2K Upscaled','4K Upscaled']}]}"`。
- **根因**：Flow 平台当前分辨率菜单的“原始尺寸”选项标签为 `1K Original size`，而非配置/代码要求的 `720p Original size`；exact name 匹配 0 项，按新 fail-closed 逻辑不点击任何项。不是结果定位失败，也不是身份/证据/去重问题。`flow_platform_error=null`（按分层契约，下载错误进入 `workflow_error`，不冒充平台错误）——状态分层修复生效。
- 视频下载：**无 MP4 文件**；`flow_refund_status=null`，额度变化无法可靠读取；未重试 720p 点击。
- 上传 / Save：**0 / 0**；草稿列表回读无、`draft_title=null`、`verified_draft=null`；**未发布**（`automatic_publication=false`）。

最终：`state=FAILED`、`exit_code=2`、`unified_run_id=mv-20261130210115-6ec8e27d`、state `run_id=mv-20261130210115-89b67e13`。ledger 仅 1 行（SHA `a02e8b7b…3db`）含上述分层字段；dedup SHA `1a28b13d…64e`。

## 4. 结论与最小建议

成功判据（DRAFT_SAVED + verified_draft=true + 后台草稿逐字匹配 + 未发布）均未满足 → **FAILED**（结果已定位、下载阶段失败）。最小修复方向（本 Agent 未实施）：开发方需让分辨率选项按当前 Flow DOM 实际标签（`1K Original size` 等）或按稳定语义定位，而不是硬编码 `720p Original size`；配置/代码需同步，并在无匹配时保留现有 fail-closed 与分层诊断。本轮已停止，不再运行任何生产动作。

## 5. 未变更声明

只运行一次 BAT；未修改 PR #12 源码/测试/BAT/配置/selector/prompt/门禁/状态逻辑；未 stage/commit/push 私有配置；未合并任何 PR；未关闭/重启任何浏览器/代理或操作用户窗口；未修改/删除草稿；原始工作区 37 项完全未变。报告与证据仅写入独立诊断分支；不含账号 ID、Cookie、Token、session secrets、Profile 内容或私有配置文件。

报告正文（不含本行）SHA-256: `c91643b291b99b5ef07ca6a4f0c6a554dbfcc06eb78070c9bf359ceded4f64c8`
