# PR #10 BAT 3 真实生产报告（Google 登录后的一次性运行）

任务：用户完成 Google 登录后，承接原授权运行**唯一一次** PR #10 `Run_Literature_Micro_Visual.bat`。未重开浏览器、未再次登录、未改代码。

## 结论：**FAILED**

唯一一次 BAT 在**内容来源校验（BAT 3 内容 QA）**处安全停止：`state=BLOCKED_ARTICLE_SOURCE`、`exit_code=2`，原因 `planner output rejected: B06 quote is not an exact excerpt from article.md.`。**Generate 点击 0 次、Save 0 次，无视频、无草稿、未发布。** 没有第二次 BAT 调用。

---

## 1. 精确基线与保护

| 项 | 值 |
|---|---|
| 精确 HEAD | `11360c84cc10bf1cadc0453b3fa2ce127780c9e5`（与实时一致，PR #10 Draft） |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\pr10-bat3-run-20261130`（沿用此前现场，未清理） |
| BAT SHA-256 | `de7c31aa077a71328d0bba7018682a623c8123fe69cf02f0d2a45928d3d9b476` |
| 变更源码 SHA | `src/wechat_video/micro_visual_content_summary.py` `52120ae989526d5d19158cc8ac388df2e423e513005101b562291e6520f1f8d8`；`tests/test_micro_visual_content_summary.py` `318062db9a0528b9884e6a3a81a2504b1f6e87c2656cbffc0de28dec830e5dfb` |
| Python 导入路径 | `wechat_video.__file__` / `wechat_video.cli.__file__` 均来自该 worktree 的 `src` |
| 原始工作区（前=后） | HEAD `cb60536ea2b6afc29a861f58ce5e17ad4fef2487`、分支 `unified-micro-visual-bat-20261128`、status **37** |

## 2. 启动前只读预检（全部通过）

采集时间 `2026-11-30T10:30:36+08:00`。

- **Flow 专用浏览器（既有窗口，未重开/未重启）**：PID **23748**、CDP **8811**、profile `...\pr10-bat3-run-20261130\runtime\browser\Edge_Flow_Profile`，PID `ALIVE`、CDP `Edg/158.0.4370.45` 正常；未触碰 uploader PID 20220。
- **Flow 页面**：单标签页，`https://flow.google.com/?pli=1`，标题 `Google Flow – AI creative studio for video, images and custom tools`，页面含 `New project` 按钮、`Last modified`、PRO 等控件；`login=false`，**不是登录页/错误页/空白页**，无多项目标签页歧义，可执行 Generate（本次未点击）。
- **微信视频号身份**：`verified=true`、`reason=identity_confirmed_on_platform_home`、账号 `成核生长`、`visible_account_name/id=true`、`create_page_ready=true`。
- **代理**：`sspnetCore.exe` PID **24200**，实际映像 `D:\shaoshupai\sspnet\sspnetCore.exe`（按真实映像核对，非仅凭旧 PID）。
- **Job**：`classify_jobs()` → `action=new`、`job_id=None`，无未完成/未知任务。
- **源码/导入**：HEAD、BAT SHA、两个变更文件 SHA、导入路径全部匹配；隔离 status 仅本地私有配置 1 项（未提交/未上传）。

## 3. 唯一 BAT 运行时间线

| 阶段 | 结果 | 证据 |
|---|---|---|
| BAT 启动 | 完成（源头为该 worktree） | stdout 头；导入路径证明 |
| 统一入口分类 | `unified_mode=new` | state JSON |
| 实时上游发现 | 找到合格文章（article_id `100000884_0`，见第 4 节） | Planner attachments=3 |
| Content Planner | 完成 1 步，tokens 29,686，cost_usd=0.0 | `[CONTENT PLANNER USAGE]` `ses_dd5b56575ffeaokXTyCnGgzLI9` |
| **BAT 3 内容 QA** | **拒绝 → BLOCKED_ARTICLE_SOURCE** | `planner output rejected: B06 quote is not an exact excerpt from article.md.` |
| 视觉主题 / Flow prompt / Flow 导航 | 未发生 | 无 pending/event |
| Generate / 下载 / 上传 / Save / 草稿回读 | 均未发生 | 见第 5 节 |

最终 state：`state=BLOCKED_ARTICLE_SOURCE`、`success=false`、`exit_code=2`、`automatic_publication=false`、`draft_title=null`、`verified_draft=null`；`unified_run_id=mv-20261130103057-cc5a85f8`，state `run_id=mv-20261130103057-e8837ddc`。

## 4. 文章来源与内容 SHA

article package：`runtime/upstream_article_packages/100000884_0/20261124T145207-d1e7fee3/`
- `article.md` SHA-256 `0f3456a638798e44eef071d6710bd9644b727aab619dcb05cfe0ce5f9511b7f2`（与前次运行同一原文）
- `article.json` `bdabb4b4…2017c9`、`images.json` `15537bd8…743743`、5 张图片 SHA 均已记录（证据文件）

## 5. B06 具体失败证据（PR #10 新契约仍未通过）

从本次 Planner session（只读 OpenCode DB `session_part`，type=text）取得 B06：
```json
{"beat_id":"B06","unit_id":"U06","kind":"quote","headline":"开放通道与官能团协同","claim_ids":["C5"],
 "quote":"蜂窝状开放介孔通道均化离子通量，丰富的─OH和─NH₂官能团增强Sn²⁺亲和力并加速离子传输，同时抑制析氢反应"}
```
- 用项目实际 `_normalize_source_text()`（仅去空白）检查：`norm(quote) in norm(article.md)` = **False**。
- 与 article.md 最长公共子串仅 26 字：`蜂窝状开放介孔通道均化离子通量，丰富的─OH和─NH`，之后 quote 为 `₂`，原文为 LaTeX `$_2$` 形式；且整句为机制性改写/拼接，并非 article.md 的逐字引文。
- 说明 PR #10 改动（`micro_visual_content_summary.py`）改变了 B06 的取法（由 DFT 引文变为机制概述），但仍未满足“exact excerpt”门禁；失败发生在 Generate 之前，fail-closed 正确。

## 6. 动作计数与业务结果

| 项 | 结果 |
|---|---|
| Generate 点击 / 次数 | **否 / 0** |
| Flow 额度变化 | 无（未提交 Generate） |
| 视频生成 / 下载 / 完整性 | 无（pending=0、event=0、download 文件 0） |
| 上传 / Save 点击 / 草稿回读 | 无（`draft_title=null`、`verified_draft=null`） |
| 发布 / 定时发布 / 公开分享 | **否**（`automatic_publication=false`） |
| 新 Job 产物 | 无 `runtime/micro_visual_article`；ledger 仅 1 行 `ARTICLE_SOURCE` 失败记录（SHA `856460a2…4fb32`） |

成功判据 1（HEAD）满足，其余（内容 QA 通过、Generate/下载、上传/Save、DRAFT_SAVED+verified_draft、草稿回读、未发布中的前六项）均不满足 → **FAILED**。

## 7. 未变更声明与停止

- 只运行一次 BAT；失败后停止，**没有第二次 BAT、没有再次 Generate/Save**、没有重试或热修。
- 未改 PR #10 源码/测试/BAT/配置/selector/prompt/门禁/状态判断；未合并 PR #10 或 PR #8。
- 未重开/重启/关闭 Flow、uploader、代理或其它用户浏览器会话；未修改/删除已有草稿。
- 原始工作区仍 37 项、HEAD/分支未变；私有账号配置仅本地留在隔离 worktree，未提交/上传。
- 报告已脱敏：账号 ID、session PID、Planner session id、OpenCode 路径均已占位/省略；不含 Cookie/Token/浏览器 Profile/完整文章正文。

报告正文（不含本行）SHA-256: `87cfdb9c92d4ff2a645ca1e7bdf314b24d9fb8336131dccfa9ad7a1a432a7ff8`
