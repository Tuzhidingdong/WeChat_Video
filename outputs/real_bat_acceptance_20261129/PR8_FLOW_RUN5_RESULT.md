# 第五次真实重试结果：失败（Flow 项目页未定位到 Prompt），已停止

授权：此前未被使用的「再重试一次」授权，最多一次生产入口调用、至多一次 Generate。本轮只调用一次，失败后立即停止，**没有第六次调用**。

## 最终结论：**失败（未到 Generate）**

- 定向测试全部通过，生产入口启动并续作目标 Job；
- Flow 停在项目列表页 `https://flow.google.com/`（pathname `/`），未进入 `/project/`，配置的 Prompt 输入框不存在；
- **未点击 Generate、未生成视频、未下载、未保存草稿、未发布**；
- 已通过 CDP 采集真实 DOM，定位到明确的 selector/DOM 不匹配点（见第 5 节）。

---

## 1. 代码基线、隔离与测试

| 项 | 值 |
|---|---|
| 评论目标 / 实际 PR HEAD | `681446f331e9a17649d40a53696057cf08a08308`（一致，PR state=open） |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\diag-pr8-head681446-20261129`，detached，HEAD 同上 |
| worktree 状态 | 测试前/后均 **0**（无 overlay，未改源码/测试/配置） |
| 导入路径证明 | `wechat_video.__file__`、`wechat_video.cli.__file__` 均指向该 worktree 的 `src\wechat_video\...` |
| 原始工作区 | HEAD `cb60536ea2b6afc29a861f58ce5e17ad4fef2487`、分支 `unified-micro-visual-bat-20261128`、status **37 项**，未触碰 |

定向回归（7 文件，`PYTHONPATH=<worktree>\src`）：**57 collected / 57 passed / 0 failed，exit 0**；compileall exit 0。唯一此前失败的 `test_flow_controller_creates_project_before_waiting_for_prompt` 现通过。

## 2. 运行前只读检查（全部通过）

- Flow 专用 Edge PID **22452** / CDP **13640** 存活，profile 为 `...\micro-visual-phase1\runtime\browser\Edge_Flow_Profile`，CDP version `Edg/158.0.4370.45`。
- uploader Edge PID **20220** / CDP **8523** 存活；配置账号 `成核生长`（本次未扫码、未替换账号）。
- 代理 `sspnetCore.exe` PID **14072** 存活。
- policy SHA `dd0ef573b33079305ec98d35ec10b1231c95fc6e82c6fa5820f89fb58e7c2d94`，`ignored_job_count=12`；目标 Job 不在 ignored 集合。
- ledger SHA `911969f1b787fbf912cfce1aa675dc1db8f02120fa4f80a2e08c368cd744a422`；dedup SHA `6c5c8d7136c470c1ddc7d65a48fb91e8de61dc00a239b7dca3400f807f5b129b`。
- 目标 Job `20261129_100000884_0_micro_visual_prompt_review` ledger 共 4 行，均 `flow_submitted=false`；Job 目录 5 个关键文件 SHA 与既有记录一致；无 pending、无本 Job generation event（全库 pending=0，event 仅 2 个旧 Job）。
- `classify_jobs()` 只读返回 `action=resume`、`job_id=20261129_100000884_0_micro_visual_prompt_review`、`superseded=[]`、`quarantined=[]`、12 项 ignored，唯一选择目标 Job。

## 3. 窗口最小化策略（已验证）

- 真实运行根 `config/micro_visual.json`：`headless=false`（未显式写 `minimize_window`，代码默认 `True`）→ `flow_edge_config.start_minimized=True`。
- 调用新 HEAD 代码的 `ensure_flow_session()`：复用现有 Flow PID **22452** / CDP **13640**，**未重启**；`session.headless=false`。
- Win32 `IsIconic(MainWindowHandle)` 实测（调用前后一致）：
  - Flow PID 22452：`IS_ICONIC=True`（已最小化），HWND 137072，标题为 Google Flow 页面。
  - uploader PID 20220：`IS_ICONIC=False`（未被最小化/关闭），HWND 265778。
- 未最小化或关闭 uploader、用户自己的 Edge 或其它窗口。运行后复核 Flow 仍 `IS_ICONIC=True`、uploader 仍 `IS_ICONIC=False`。

## 4. 唯一生产调用与结果

命令（唯一一次；未运行 BAT、未并行任务）：
```
PYTHONPATH=<worktree>\src python -m wechat_video.cli run-micro-visual-unified --project-root C:\Users\Administrator\AppData\Local\Temp\opencode\micro-visual-phase1 --state-file ...\runtime\micro_visual_last_status.json
```

| 项 | 值 |
|---|---|
| `unified_mode` / `unified_job_id` | `resume` / `20261129_100000884_0_micro_visual_prompt_review` |
| 本次 `state.run_id` | `mv-20261129200136-0acb3557`（pipeline run_id 仍为 `mv-20261129164823-0e85d833`） |
| `state` / `success` / exit | `FAILED` / `false` / **2** |
| `reason` | `Flow project page did not expose the configured prompt input before timeout; url=https://flow.google.com/; visible_text_entries=[]` |
| Generate 是否提交 | **否**（无 pending、无 generation event） |
| 视频生成/下载 | **无**（无本轮视频文件、无新下载目录） |
| 草稿保存 | **无**（`draft_title=null`、`verified_draft=null`，无 `DRAFT_SAVED`） |
| 发布 | **否**（`automatic_publication=false`，无 Publish/发表/群发/定时发布） |

ledger 仅追加 1 行：`created_at=2026-11-29T20:02:28`、`draft_state=FAILED`、`flow_submitted=false`、上述错误；ledger SHA 变为 `dad4d111f97dd1913804d617544bda4afe66993df6d39133c03500ab7b3399a1`；dedup 与 policy 未变。flow/uploader/proxy 三个 PID 均存活，CDP 均可用。

## 5. DOM 证据与确定的不匹配点（CDP 只读采集，未点击、未导航）

采集时间本地 `2026-11-29T20:03:11+08:00`；通过 CDP 连接 PID 22452 / 13640，发现 2 个页面，URL 均为 `https://flow.google.com/`：

- `TARGET_URL=https://flow.google.com/`，`pathname=/`（**未进入 `/project/`**），标题为 Google Flow 页面（正常）。
- 配置的 `flow_ready` / `prompt_input` selector 均为 `[role="textbox"][aria-label="What do you want to create?"]`，实测 **count=0、visible=False**。
- **New project 控件不匹配**：真实 DOM 中存在 `<button>`，文本为 `add\nNew project`，但 **`aria-label` 为 null**；`document.querySelectorAll('button[aria-label="New project"]').length = 0`。因此任何基于 `button[aria-label="New project"]` 的定位都找不到该按钮，点击动作未发生，页面停留在项目列表页。
- 真实 DOM 还包含 `a[aria-label="Open project"][href="/project/d8d339ad-…"]`（已有项目链接）以及多个按钮（Product help、More options、Try it now!、Sort projects、Edit project title、Delete project 等）；`inputs=[]`、`textareas=[]`、`contenteditables=[]`、`[role="textbox"]=[]`。
- 生产失败时的 `visible_text_entries=[]` 与事后 DOM 中可见控件不一致；两个 CDP 页面都在 `flow.google.com/`，推测失败瞬间检查的页面/时机与事后采集不同。**不据此猜测，仅记录差异**。
- 截图尝试：`page.screenshot()` 因 `waiting for fonts to load` 超时（15s）失败，未生成截图文件；未发布该截图。DOM 文本含 Google Account 链接，报告已省略其中账号标识。

**确定的不匹配点**：新代码寻找的 “New project” 按钮依赖 `aria-label="New project"`，而当前真实 Flow DOM 的该按钮没有 aria-label，只有可见文本 “New project”；因此 New project 未被点击，页面未进入项目编辑器，prompt selector 自然为 0。这是 selector/DOM 契约不匹配，不是网络或 Generate 问题。

## 6. 交 ChatGPT 的最小修复建议（本 Agent 未改代码）

1. 让 `_new_project_action` 同时支持按可见文本定位（如 `get_by_role("button", name="New project")` 或 text 匹配），不再只依赖 `button[aria-label="New project"]`。
2. 或优先复用真实存在的 `a[aria-label="Open project"][href^="/project/"]` 进入已有项目编辑器，再等待 prompt selector。
3. 排查为何生产失败时 `visible_text_entries=[]` 而事后 DOM 有控件（两个 CDP 页面的选择/等待时机），避免检查到非目标页面。
4. 保持 `headless=false` + 专用窗口最小化策略不变（本轮验证通过）。

## 7. 严格停止与未变更确认

- 未执行第六次生产调用；未重试、未盲点控件、未猜 selector；未改任何源码/配置/测试，未合并 PR。
- 未重启/终止 Flow Edge、uploader Edge 或代理；未改代理/DNS/TUN/网卡/系统配置；未登录扫码、未关闭用户浏览器。
- 未改 Job、ledger（仅程序追加 1 行）、dedup、history policy、历史文件或任何生产数据；未发布视频。
- 原始工作区仍 37 项；隔离 worktree status=0。

报告正文（不含本行）SHA-256: `a697c1b3ffa8b7349cb2961ef0868ecc62dd9646c3f16bb093d2618dd0065c2c`
