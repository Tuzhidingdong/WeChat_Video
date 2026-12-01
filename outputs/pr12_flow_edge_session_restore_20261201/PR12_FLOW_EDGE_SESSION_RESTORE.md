# PR #12 Flow Edge 会话恢复报告：`FLOW_SESSION_RESTORED`

**最终状态：`FLOW_SESSION_RESTORED`**。仅恢复浏览器会话并只读验证；**未执行续作、未 Generate/Locate/Download/Upload/Save/Publish**。

## 1. 固定版本与环境

| 项 | 值 |
|---|---|
| Repo / PR | `Tuzhidingdong/WeChat_Video#12`（Open/Draft） |
| PR 远端 HEAD | `f5a32be057615af790f00ea6058ab6682d3c0915` |
| 生产 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\pr12-bat3-prodretest-20261130` |
| worktree HEAD / status | `f5a32be057615af790f00ea6058ab6682d3c0915` / 仅 ` M config/channels_upload.json` |
| 私有配置 SHA-256 | `f0c839d0b3fb2fee6a0e7c09236772919cd43a942ac7770000df6d8fd8accb71` |
| import path | `...\pr12-bat3-prodretest-20261130\src\wechat_video\__init__.py`（`PYTHONPATH=<worktree>\src`） |

## 2. 原 Flow Profile / Session（只读盘点）

| 项 | 值 |
|---|---|
| 原 Flow Profile | `C:\Users\Administrator\AppData\Local\Temp\opencode\pr10-bat3-run-20261130\runtime\browser\Edge_Flow_Profile`（存在） |
| 原 session metadata | `...\pr10-bat3-run-20261130\runtime\browser\Edge_Flow_Session.json`（存在） |
| session SHA（恢复前） | `d543dd0e64559540bae2e8555f7baf69dde0febbd7fe15f2619ef2532f956311` |
| session SHA（恢复后） | `a3c735381b96fafeae39a832a6440e8dcf5502a082c3685d30edc1b5637e4743` |
| 记录的旧 PID / 端口 | `23748` / `8811`（旧记录；恢复前 PID 不存在，8811 无监听） |
| user_data_dir_fingerprint | `5392280f1bcb79023a6db1f108efa6a6b0fb2f9af9fbe3fa58dfd671dbf186c3`（前后不变） |
| 原项目 ID（event） | `d8d339ad-f84f-4098-8383-d942e6a15b3c` |

恢复前检查：无任何 msedge 进程使用该 Flow Profile；所有运行中的 msedge 均为 uploader profile（`pr11-bat3-run-20261130\runtime\edge-profile`），未触碰。8811 端口空闲。

## 3. 恢复动作（授权范围内）

- 使用已安装 Microsoft Edge + **同一绝对 `--user-data-dir`**（`Edge_Flow_Profile`）+ 原 loopback CDP `127.0.0.1:8811` 启动 **1 个** Flow Edge。
- 未使用 `--inprivate`/临时 Profile/复制 Profile；未删除 Singleton 锁文件；未清理 Profile 数据；未关闭/重启 uploader Edge。
- 打开官方原项目 URL：`https://flow.google.com/project/d8d339ad-f84f-4098-8383-d942e6a15b3c`。
- 透明说明：第一次启动时仓库现有 `ensure_edge_session` 选择了非 8811 端口（6810, pid 3308），与“必须使用原 CDP 端口 8811”不符；我立即仅终止该刚启动的 Flow 进程（3308），确认 8811 空闲后，使用现有 session 管理逻辑在 8811 重新启动（pid 1380）。未触碰 uploader，未改 Profile 数据。
- `Edge_Flow_Session.json` 由现有 session 管理逻辑更新（PID/creation time/port/timestamps）；未手工改写登录态/指纹/认证字段。指纹前后不变。

启动后 cmdline（脱敏，无 secret）：包含 `--user-data-dir=C:\Users\Administrator\AppData\Local\Temp\opencode\pr10-bat3-run-20261130\runtime\browser\Edge_Flow_Profile`、`--remote-debugging-address=127.0.0.1`、`--remote-debugging-port=8811`、原项目 URL。

## 4. 只读验收

| 检查 | 结果 |
|---|---|
| Edge PID / creation time | `1380` / `1796130437.3865795`（本次真实值） |
| CDP 8811 监听 | `127.0.0.1:8811` LISTEN，OwningProcess=1380 |
| `/json/version` | 响应正常（Browser/Protocol-Version/User-Agent 存在） |
| Playwright/CDP 接入 | 成功连接现有 context |
| 页面 URL | `https://flow.google.com/project/d8d339ad-f84f-4098-8383-d942e6a15b3c` |
| 项目 ID 匹配 | **是**（URL 含 `d8d339ad-f84f-4098-8383-d942e6a15b3c`） |
| 登录态 | 已登录工作区（页面标题 `Google Flow – Nov 26 - 15:10`，存在 Flow workspace 提示；无 Google sign-in/login 重定向） |
| 用户可见 | 已 bring_to_front，窗口句柄存在 |

## 5. Job 产物 SHA 前后对照（必须不变）

| 文件 | 期望/前 | 后 | 不变 |
|---|---|---|---|
| `flow_generation_event.json` | `7c29a0a5214368d8ea6d86ee556aa475ed3274e09df0e83c7b11b8ac5177b105` | 同左 | ✓ |
| `runtime/micro_visual_jobs.jsonl` | `66c696cae1ccf1ae4be898576ce355dc07eb76b1cbd4950a2ab2c02b20fae549` | 同左 | ✓ |
| `micro_visual_plan.json` | `1e48cbca2f0e7c762faafdd817f84b61665b45596d53b68900af7030aaf16707` | 同左 | ✓ |
| `source_evidence.json` | `210e46eaab3a2083509fee885f20336336932750a1b8a78631500a28d07fb77f` | 同左 | ✓ |
| `visual_theme_binding.json` | `783550dfac087e1b408381b902277cd22c0470429f03ab73f6d104ee42ffbe31` | 同左 | ✓ |
| `flow_prompt.txt` | `f37c4d9647c3f12ed011ba754c8970958e3b5b8d3ae35a81302a01613267c653` | 同左 | ✓ |
| `draft_title.txt` | `fbe3d00ef21144f115d3beecc9bc92c0e220547c50222b9797f66643e8899fe9` | 同左 | ✓ |

## 6. 动作边界

Generate / Locate / More options / Download / Upload / Save / Publish / Schedule / Share / Delete / continuation / BAT / Planner / 代码或 Job 内容修改：**全部 0**。未触碰 `micro-visual-phase1` 与 uploader Edge/Profile。

报告正文（不含本行）SHA-256: `317a91783c186798ee16fa3fd7de00b5f37a46c0385e197c714bc8e5133a1875`