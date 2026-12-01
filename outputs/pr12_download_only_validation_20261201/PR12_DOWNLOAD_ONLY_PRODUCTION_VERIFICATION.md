# PR #12 一次性真实 Flow 下载验证报告（仅下载，未上传/Save）：`DOWNLOAD_FAILED`

**最终状态：`DOWNLOAD_FAILED`（失败阶段：结果卡片定位 `locate`）。**
未发生下载：More options 点击 **0**、Download 点击 **0**、Original size 点击 **0**、浏览器下载事件 **0**、新 MP4 文件 **0**。Generate 点击 **0**；上传/Save/Publish **0**。按一次性授权，失败后立即停止，**未重试、未二次定位、未重新点菜单**。

---

## 1. 精确代码与私有环境

| 项 | 值 |
|---|---|
| 唯一代码 HEAD | `63784d185e21e480d3eb229c6507ce0a4436faaf`（生产 worktree checkout 后 `rev-parse HEAD` 一致；PR #12 远端 head 同为该 SHA） |
| 生产 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\pr12-bat3-prodretest-20261130`（detached） |
| 切换前 HEAD / status | `3b3b98fefd8851d83c928d4245f8cdce9688d431`；`git status --porcelain -uall` 仅 ` M config/channels_upload.json` |
| 切换后 HEAD / status | `63784d18…`；仍仅 ` M config/channels_upload.json` |
| 私有 config SHA-256 | `f0c839d0b3fb2fee6a0e7c09236772919cd43a942ac7770000df6d8fd8accb71`（与授权值一致，原样保留；未输出内容/凭据） |
| Python 导入路径 | `...\pr12-bat3-prodretest-20261130\src\wechat_video\__init__.py`（显式 `PYTHONPATH=<worktree>\src`，覆盖 venv 内指向主工作区的 editable `.pth`） |
| 脏 worktree `micro-visual-phase1` | 未触碰：HEAD `cb60536ea2b6afc29a861f58ce5e17ad4fef2487`、status 37 项不变 |

## 2. Job / Prompt / Source / Event 绑定门禁（全部通过）

Job：`20261130_100000884_0_micro_visual`；article_id：`100000884_0`。

| 检查 | 结果 | 证据 |
|---|---|---|
| plan / event 的 job_id | PASS | 均为 `20261130_100000884_0_micro_visual` |
| article_id | PASS | `source_evidence.json` = `100000884_0` |
| prompt SHA 一致性 | PASS | `sha256(flow_prompt.txt.strip())` = `b886c9cb16fd5a7350298336c3765a5ce7875806810a37eda1b69f94526fa65c`，与 plan `visual_prompt_sha256`、event `flow_prompt_sha256`、ledger `visual_prompt_sha256` 全部相同 |
| title 绑定 | PASS | `sha256("100000884_0|0f3456a6…|盐效应驱动单胶束单层组装")` = `4893525dc3db040d6efac13606f15994f1f38e093aba7b5c0cb27f78bfdc8bda`，与 ledger `selected_title_sha256` / dedup_key 相同 |
| source SHA | PASS | `0f3456a638798e44eef071d6710bd9644b727aab619dcb05cfe0ce5f9511b7f2`（evidence 与 ledger 一致） |
| 历史 Generate 次数 | PASS | event `flow_generation_count = 1`；`flow_submission_pending.json` 在提交前写入（21:04:24 < 提交 21:04:25） |
| 项目身份 | PASS | event `flow_project_id = d8d339ad-f84f-4098-8383-d942e6a15b3c`，与当前唯一页面 URL 一致 |
| 时长/画幅 | PASS | `15s`、`9:16` |
| 前次状态为下载失败 | PASS | ledger `download_state = DOWNLOAD_FAILED`、`failure_stage = DOWNLOAD`；历史错误 JPG 仅作旧文件留存 |
| 无 `final.mp4` / `flow_original.mp4` | PASS | 原 job 输出目录不存在这两个文件，也无任何 MP4 |
| 本次新目录 | PASS | `outputs/pr12_download_only_validation_20261201/<job_id>/` 运行前不存在 |

## 3. 浏览器会话与页面匹配（复用，无新建/导航）

| 检查 | 结果 |
|---|---|
| `load_flow_config` | PASS；`reuse_existing_only = true` |
| Flow session 文件 | 存在；`ensure_flow_session` 验证现有会话成功（`session_reused = true`，headless=false，记录端口 8811） |
| 连接方式 | 直接 `channels_uploader._connect_playwright(websocket_url)` → `connect_over_cdp`；**未使用** `FlowBrowserController.__enter__` |
| 页面数量 | 恰好 **1** 个现存页面 |
| 页面 URL | `https://flow.google.com/project/d8d339ad-f84f-4098-8383-d942e6a15b3c`（项目 ID 完全匹配） |
| `flow_ready` 输入框 | 可见（唯一匹配） |
| 结果卡数量 | 9 张（页面既有历史卡片） |
| 新建页面 / goto / 选择其他项目 | **0** |
| Cookie/token/websocket | 未记录、未写入报告 |

## 4. 唯一下载动作的结果

| 步骤 | 结果 |
|---|---|
| `locate_generation_result(page, config, expected_prompt=frozen_prompt)` | 300 秒超时后返回 `RESULT_NOT_LOCATED`，`reason = "no tile matched the expected prompt"` |
| 结果卡唯一定位 | **未定位成功**（300 秒内对 9 张卡片做多轮 Reuse prompt 文本比对，始终未匹配冻结 prompt） |
| 是否打开 More options | **0**（只有匹配成功后才进入该分支，未到达） |
| Download 点击 | **0** |
| Original size 点击 | **0** |
| 浏览器下载事件（`Browser.downloadWillBegin`） | **0** |
| 下载文件名 / 大小 / SHA-256 | **N/A（无下载）** |
| 实际分辨率菜单标签 | **N/A（未到达子菜单）** |
| MP4 ffprobe 校验 | **N/A（无文件）** |
| 上传 / Save / Publish | **0 / 0 / 0** |
| Generate（本轮） | **0**（历史总计仍为 1） |

失败细节：`located = {"state": "RESULT_NOT_LOCATED", "reason": "no tile matched the expected prompt"}`；定位阶段耗时 308.86 秒（脚本总耗时）。失败后立即断开 CDP，未做任何重试或额外 UI 操作。页面 composer 可能保留了最后一次 Reuse prompt 的文本，但**未提交 Generate**。

## 5. 只读性与产物

| 项 | 结果 |
|---|---|
| 原 job 产物是否被改写 | **否**：`flow_prompt.txt`、`flow_generation_event.json`、`micro_visual_plan.json`、`source_evidence.json`、`visual_theme_binding.json`、`runtime/micro_visual_jobs.jsonl` 运行前后 SHA-256 全部相同 |
| event / ledger | 未清空、未覆盖、未写入 |
| 历史错误 JPG | 未读取冒充本次结果；mtime 仍为 `2026-11-30T22:27:07` |
| 本次独立目录 | `outputs/pr12_download_only_validation_20261201/20261130_100000884_0_micro_visual/`，仅含 `verification_state.json`；无 MP4 |
| 生产 worktree status | 仍仅 ` M config/channels_upload.json`（私有文件 SHA 不变） |
| 代码修改 | **0**（未改源码/测试/配置/BAT） |

## 6. 命令与退出码

| 命令 | exit | 结果 |
|---|---|---|
| 只读就绪探测（config/session/页面/flow_ready/tile） | 0 | 1 页、项目匹配、flow_ready 可见、9 tiles |
| 绑定门禁脚本（job/prompt/title/source/event） | 0 | 11 项全部 PASS |
| `python pr12_download_only_run.py`（唯一一次定位+下载） | **3** | `DOWNLOAD_FAILED` @ `locate`；未下载 |

## 7. 结论与边界

- 本轮**未能完成真实下载验证**：失败发生在结果卡定位阶段，冻结 prompt 未能在现有 9 张卡片中匹配到对应结果。
- 由于授权仅允许一次下载、且明确禁止失败后重试/重复定位，本次**停止**；没有第二次尝试。
- 未违反边界：无新 Generate / Extend / Resume / 新项目 / 新 prompt；无上传、Save、草稿、Publish、Schedule、分享、删除；未运行 BAT / Planner / 文章发现；未运行 `continue-micro-visual`；未触碰 `micro-visual-phase1`（37 项）、未泄露 Cookie/token/websocket、未输出私有配置内容。

报告正文（不含本行）SHA-256: `289282a553223b3d81698cbfb976b28581cdf8e4b6730b3ce6e13989722a3b69`