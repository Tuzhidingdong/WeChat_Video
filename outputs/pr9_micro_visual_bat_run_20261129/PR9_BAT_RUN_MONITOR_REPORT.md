# PR #9 Micro Visual BAT 运行监控报告

任务：使用 PR #9 精确版本启动一次 `Run_Literature_Micro_Visual.bat` 并全程监控，严禁改代码；失败保留现场、不得第二次运行 BAT。

## 实际结果：**FAILED**

用户确认登录并授权继续后，运行了**唯一一次** BAT（带 `--scheduled` 以跳过交互 pause）。BAT 在**文章来源/Planner 校验阶段**安全停止：`state=BLOCKED_ARTICLE_SOURCE`、`exit_code=2`，准确原因 `planner output rejected: B06 quote is not an exact excerpt from article.md.`。**未点击 Generate、未点击 Save、未生成/下载视频、未保存草稿、未发布。** 没有第二次 BAT 调用。

---

## 1. 基线与隔离（全部实测）

| 项 | 值 |
|---|---|
| 请求精确 HEAD | `489e38febd4ff8aae7c53dbbac4d2050574a34e3` |
| PR #9 实时 HEAD | `489e38febd4ff8aae7c53dbbac4d2050574a34e3`（一致，state=open，分支 `fix/micro-visual-critical-flow-and-upload-20261129`） |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\pr9-bat-run-20261129`，detached，HEAD 同上 |
| BAT 路径 | 隔离 worktree 根目录 `Run_Literature_Micro_Visual.bat` |
| **BAT SHA-256** | `de7c31aa077a71328d0bba7018682a623c8123fe69cf02f0d2a45928d3d9b476` |
| Python 导入路径证明 | `wechat_video.__file__`、`wechat_video.cli.__file__` 均指向 `...\pr9-bat-run-20261129\src\wechat_video\...`（显式 `PYTHONPATH=<worktree>\src`） |
| 原始工作区（前=后） | HEAD `cb60536ea2b6afc29a861f58ce5e17ad4fef2487`、分支 `unified-micro-visual-bat-20261128`、git status **37 项**，tracked/untracked 清单未变 |

原始工作区全程只读：未 checkout/reset/clean/stash/pull/覆盖/移动/删除任何文件。

## 2. 隔离运行准备（私有配置，仅本地）

PR #9 自带 `config/channels_upload.json` 没有 `account_id`。按任务允许的「最小必要范围」，把本机受保护位置的私有账号配置复制到隔离 worktree：
- 源/目标 SHA-256 均为 `f0c839d0b3fb2fee6a0e7c09236772919cd43a942ac7770000df6d8fd8accb71`。
- 该文件仅在隔离运行 worktree 中被修改（git status 1 项），**未提交、未上传、未包含在诊断报告分支**（报告分支中的同名文件是 PR #9 原模板，不含账号 ID）。
- 未改任何 `.py`/`.bat`/测试/配置模板/项目源码；未从旧工作区覆盖源码。

隔离 worktree 的 `runtime\micro_visual_last_status.json` 运行前不存在（MISSING），没有需要备份的本次状态文件；未触碰原始工作区或其它运行目录的状态/Job/历史文件。

## 3. 账号身份核验经过（两次）

1. 第一次（用户说“已登录”之前）只读预检：`verified=false`、`reason=home_identity_not_confirmed`、`page_url=https://channels.weixin.qq.com/login.html`，按规则**未运行 BAT**，第一次报告记为 SKIPPED。
2. 用户确认登录并授权继续后再次只读核验：`verified=true`、`reason=identity_confirmed_on_platform_home`、`login_required=false`、`page_url=https://channels.weixin.qq.com/platform/post/create`、`identity_source=platform_home`、`visible_account_name=true`、`visible_account_id=true`、`create_page_ready=true`；账号名 `成核生长`。随后才运行 BAT。

证据：`pr9_identity_detail.txt`（第一次，已脱敏）、`pr9_identity_recheck.txt`（第二次，已脱敏）。

## 4. 运行预检（全部通过，除已解决身份项）

- 进程：uploader Edge PID **20220** / CDP 8523；Flow Edge PID **22452** / CDP 13640；代理 `sspnetCore.exe` PID **14072**；均存活、CDP 可用。
- Flow 配置：Omni Flash 1.2 / 15s / 9:16 / 720p / output_count=1；`headless=false`、`minimize_window=true`；upstream `E:\Agent\WeChat\data\daily_runs`。
- 未完成 Job：隔离 worktree 中 classifier 返回 `action=new`、`job_id=None`，无历史 Job/状态文件；不存在多个候选或归属不明任务。

## 5. 唯一 BAT 运行时间线与结果

命令（仅一次）：
```
cd <isolated-worktree> && Run_Literature_Micro_Visual.bat --scheduled
```
`--scheduled` 仅跳过 BAT 末尾的交互 `pause`，不改变业务流程。

| 阶段 | 结果 | 证据 |
|---|---|---|
| BAT 启动 / PROJECT_ROOT / PYTHONPATH | 完成，源头为该 worktree | stdout 头；导入路径证明 |
| 统一入口分类 | `unified_mode=new`，12 项 ignored=0（隔离根无历史） | state JSON |
| 实时 upstream discovery | 找到合格文章（未产生持久化产物） | 运行日志（Planner attachments=3） |
| Content Planner 调用 | 完成 1 次，tokens 24,082，cost_usd=0.0 | `production_stdout` 中 `[CONTENT PLANNER USAGE]` |
| **Planner 契约校验** | **拒绝 → BLOCKED_ARTICLE_SOURCE** | `planner output rejected: B06 quote is not an exact excerpt from article.md.` |
| Flow 页面就绪 / 项目导航 / Prompt | 未发生 | 无 pending/event |
| Generate 点击 | **0 次** | pending=0、event=0、无额度消耗 |
| 视频生成 / 下载 / 完整性 | 无 | download root 0 文件 |
| 上传 / Save 点击 / 草稿回读 | 无 | `draft_title=null`、`verified_draft=null` |
| 发布 / 定时发布 / 公开分享 | **否** | `automatic_publication=false` |

最终 state JSON（已脱敏）：
```json
{
  "state": "BLOCKED_ARTICLE_SOURCE",
  "success": false,
  "exit_code": 2,
  "automatic_publication": false,
  "reason": "planner output rejected: B06 quote is not an exact excerpt from article.md.",
  "unified_mode": "new",
  "unified_reason": "no safe unfinished job; starting a full new production run",
  "unified_run_id": "mv-20261129224514-0c66a590",
  "run_id": "mv-20261129224514-7d351d53",
  "draft_title": null,
  "verified_draft": null
}
```
状态 JSON 中另有 `unified_quarantined_jobs=[]`、`unified_ignored_history_job_ids=[]`、`unified_superseded_job_ids=[]`。

## 6. 失败的准确位置与代码证据

- ledger 仅 1 行：`{"job_id":"ARTICLE_SOURCE","created_at":"2026-11-29T22:47:12","draft_state":"BLOCKED_ARTICLE_SOURCE","error":"planner output rejected: B06 quote is not an exact excerpt from article.md."}`；ledger SHA-256 `29856342833f03a595d43e073e91bf3ec865aa199bba1f494b64ba0c7a1f5850`。
- 拒绝发生在 `src/wechat_video/article_source.py:403-406`：
  ```python
  if kind == "quote":
      quote = str(beat.get("quote") or beat.get("body") or "").strip()
      if not quote or _normalize_source_text(quote) not in source_text:
          raise ArticleSourceError(f"{beat_id} quote is not an exact excerpt from article.md.")
  ```
  经 `micro_visual_article_source.py:360` 包装为 `BLOCKED_ARTICLE_SOURCE, f"planner output rejected: {exc}"`。
- 含义：Planner 产出的 beat `B06`（`kind=quote`）的引文，经 `_normalize_source_text` 归一化后**不是 `article.md` 的原文精确子串**，因此 fail-closed。这是内容证据门禁，不是网络/CDP/selector 问题；未进入 Flow 阶段。
- `runtime/micro_visual_article`、`outputs/` 下均无本次 Planner/Article Package 产物（失败发生在落盘前）；未生成、下载、上传任何内容。
- `flow_submission_pending.json` 0 个、`flow_generation_event.json` 0 个、dedup/history policy 在隔离根不存在——未创建任何提交/去重/策略文件。
- 运行后进程：uploader PID 20220、Flow PID 22452、代理 PID 14072 均存活，CDP 均可用；浏览器清理记录显示两者均为 `reused_or_unchanged_session`，未关闭/重启。

## 7. 结论与停止声明

- 结论：**FAILED**（业务状态 `BLOCKED_ARTICLE_SOURCE`，不是 SKIPPED、不是 UPLOAD_UNKNOWN）；成功判据全部未满足：无 `DRAFT_SAVED`、无 `verified_draft=true`、无草稿回读、无 Generate/下载/上传。
- 按任务「只运行一次 BAT、不得因失败重启整条 BAT、遇错保留现场、不改代码」：**没有第二次运行**，未改任何源码/selector/超时/门禁/状态判断，未临时修代码继续。
- 不把 exit code 当业务成功；如实报告失败。最小下一步建议（未实施）：由代码维护方检查 Planner 输出的 B06 `quote` 与 `article.md` 的精确归一匹配规则；本 Agent 未改代码。
- 原始工作区前后 HEAD/分支/status 37 完全一致；未合并 PR #9 或 PR #8，未改变任何 PR 状态；未关闭/清理用户浏览器、会话、草稿或其它运行进程。
- 报告与证据已脱敏：account_id、session PID、OpenCode session id 均占位；不含 Cookie/Token/浏览器 Profile/完整文章正文。

报告正文（不含本行）SHA-256: `a4c421ee946577f4debee8ef5cba7c3b9cc7d860761fca3551ab65633d55c5e2`
