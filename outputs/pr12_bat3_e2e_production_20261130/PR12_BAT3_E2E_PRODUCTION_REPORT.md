# PR #12 BAT 3 真实端到端报告：FAILED（Flow 提交失败，未生成视频/草稿）

用户授权一次真实生产。所有测试与预检通过后运行了**唯一一次** BAT；Flow 提交了一次 Generate，但 Flow 返回 `720p Original size option is not unique`，未生成视频、未下载、未保存草稿、未发布。已停止，不重跑。

---

## 1. 基线与保护

| 项 | 值 |
|---|---|
| 精确 HEAD | `968fad0618516c89ee46a157276e522c48dd0de0`（与 PR #12 实时一致，Draft；与任务一致） |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\pr12-bat3-no-narration-run-20261130`，detached，HEAD 同上 |
| BAT SHA-256 | `de7c31aa077a71328d0bba7018682a623c8123fe69cf02f0d2a45928d3d9b476` |
| Python 导入路径 | `wechat_video.__file__` = `...\pr12-bat3-no-narration-run-20261130\src\wechat_video\__init__.py` |
| 私有配置 | 本 worktree `config/channels_upload.json`，SHA `f0c839d0b3fb2fee6a0e7c09236772919cd43a942ac7770000df6d8fd8accb71`；账号名成核生长、ID 已配置、四项安全开关 false、cdp_host 127.0.0.1；未 stage/commit/push |
| 原始工作区（前=后） | `cb60536…` / `unified-micro-visual-bat-20261128` / status **37**，全程只读 |

## 2. 门禁（全部通过后才运行 BAT）

- 17 文件定向回归：**exit 0，158/158 全部 PASS**。
- 配置：`stop_before_flow_submit=false`、无 `prompt_review` 后缀、15s/9:16/720p/output_count=1；Flow/uploader 均 strict reuse-only，`minimize_window=false`。
- 账号：`verify_uploader_identity(config_override=...)` `verified=true`、`identity_confirmed_on_platform_home`、账号名可见 ✅、配置 ID 匹配 ✅、create 页可用。
- 浏览器：Flow 既有 PID 23748/CDP 8811（单标签 `flow.google.com/?pli=1`，已登录工作区）；uploader 既有 PID 20020/CDP 2775（`/platform`，视频号助手）；session/profile/创建时间与进程一致。未启动新 Edge/窗口，未重启/关闭/最小化，未要求登录。
- 内容/Job：上游窗口 2026-11-24..2026-11-30，1 个合格候选（article_id `100000884_0`，local_date 2026-11-25，source_run_id `20261124T145207-d1e7fee3`，markdown/slot1 SHA `0f3456a638798e44eef071d6710bd9644b727aab619dcb05cfe0ce5f9511b7f2`）；classifier `action=new`、`job_id=None`；运行前无 pending/event/ledger。

## 3. 唯一 BAT 运行

| 阶段 | 结果 |
|---|---|
| Planner（content + theme） | 两个 Planner 均完成：content tokens 18,003、theme tokens 21,308，cost_usd=0.0；content brief 为 evidence-only（8 claims、4 title candidates，无 `speech_units` 旧字段） |
| 新 Job | `20261130_100000884_0_micro_visual`；title candidate「盐效应驱动单层组装」（9 汉字，符合 6–16）；draft_title.txt SHA `00c4dd46131a605195901aad914074ba16ca532c8750222f8f850de4f9402f8d`；Flow prompt SHA `7f9374d6dd44644526447fd8499acfd3ec339c5bfebc2c1c6fed280c0bf606ef`；plan SHA `6d0db02418f023e27e82277db6634e71ffc0d48546428abfcd3d58dd4c0d62a6`；source_evidence SHA `5754977b12cfbc83507ea51b37d61e4d6918359e88d46d612c4779d2e053ae74`；visual_theme_binding SHA `1563448a5d83398d07bf7ea5065b720b994cdc70c3741bc24ed3c61cb714f553` |
| **Flow Generate** | **提交 1 次**：pending marker 写入（17:58:27），generation event 记录提交时间 17:58:30、`flow_generation_count=1`、`flow_generation_status=FAILED`、`flow_platform_error="720p Original size option is not unique"`、`flow_project_id=d8d339ad-…`；未取得 generation id（`generation_id_capture_status=unavailable`）。**未再次点击/提交。** |
| 额度变化 | `flow_refund_status=null`，无法可靠读取；不声称已消耗或已退还 |
| 视频下载/完整性 | 无（download 目录 0 文件） |
| uploader 身份复验 / 上传 / Save | **未发生**（Save=0） |
| 草稿列表 readback / `verified_draft` | 无 / null |
| 发布 / 定时发布 / 公开分享 | **否**（`automatic_publication=false`） |

最终 state JSON：`state=FAILED`、`success=false`、`exit_code=2`、`reason="720p Original size option is not unique"`、`unified_run_id=mv-20261130175231-f0237a88`、state `run_id=mv-20261130175231-efb582bf`。ledger 仅 1 行该 Job 记录：`draft_state=FAILED`、`flow_submitted=true`、`error=720p Original size option is not unique`，SHA `30fe8810cd66ae06add8002593b7ef97bd9592ec736fc682b24d0b4cf3b5a61d`；dedup SHA `85d5e5d24d841cb54e29b4925439240a1c08266e49a227e28de47fc69f57f3de`。

## 4. 根因与结论

失败发生在 Flow 侧分辨率选项设置阶段：平台报 `720p Original size option is not unique`（720p 的 “Original size” 选项不唯一），属 Flow 页面/选择器契约问题；不是文章内容、身份、去重或下载问题。Generate 已提交一次且状态失败，按任务规则**绝不第二次 Generate、不重跑 BAT**。

成功判据（DRAFT_SAVED + verified_draft=true + 后台草稿逐字匹配 + 未发布）均未满足 → **FAILED**。最小修复方向（未实施）：由开发方检查 Flow 720p/“Original size” 选项的定位逻辑，处理多匹配时 fail-closed 的准确诊断，或按平台实际 DOM 消歧；不要放宽为随机选第一个。

## 5. 停止与未变更声明

只运行一次 BAT；失败后立即停止；未修改 PR #12 源码/测试/BAT/配置/selector/prompt/门禁/状态判断；未 stage/commit/push 私有配置；未合并 PR #10/#11/#12；未关闭/重启任何浏览器/代理或操作用户窗口；未修改/删除草稿；原始工作区 37 项完全未变。报告与证据仅写入独立诊断分支；不含账号 ID、Cookie、Token、session secrets、Profile 内容或私有配置文件。

报告正文（不含本行）SHA-256: `c7ee1e460b1b373fbd968234f768b9a040f017afe88d1ada60059e4fb3bb0340`
