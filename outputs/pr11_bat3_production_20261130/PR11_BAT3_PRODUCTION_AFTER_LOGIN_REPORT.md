# PR #11 BAT 3 真实生产报告（账号登录后的一次性运行）

任务：用户确认已登录视频号账号后，承接原一次性授权运行 PR #11 `Run_Literature_Micro_Visual.bat`。结果：**FAILED**（内容契约校验失败），Generate 0、Save 0，未运行第二次。

---

## 1. 精确基线与保护

| 项 | 值 |
|---|---|
| 精确 HEAD | `f565a8b1b383ced17b9111a0ca570d1341f31f96`（与 PR #11 实时一致，PR state=open；父基线 PR #10 `11360c84…`，PR #10 未合并） |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\pr11-bat3-run-20261130`（沿用此前现场，未清理），detached |
| BAT SHA-256 | `de7c31aa077a71328d0bba7018682a623c8123fe69cf02f0d2a45928d3d9b476` |
| 变更源码 SHA | `src/wechat_video/planner_summary_adapter.py` `32bc65e08830bfd21c4efd25e3459074b1de346a38c1f37df34d9d069b4274e8`；`tests/test_planner_summary_contract.py` `1b43248cb5d416f6dad8f15c93465ae8abcea08e4b2216f83042922075d4deac` |
| Python 导入路径 | `wechat_video.__file__` / `wechat_video.cli.__file__` 均来自该 worktree 的 `src` |
| 原始工作区（前=后） | `cb60536…` / `unified-micro-visual-bat-20261128` / status **37** |

## 2. 唯一针对性回归（此前已 PASS，本轮沿用）

`pytest -q tests/test_planner_summary_contract.py::test_bat3_adapter_does_not_apply_legacy_quote_presentation_gate` → exit 0、1 passed。本轮未再跑测试（任务要求只跑一次唯一回归，未做全集）。

## 3. 账号登录后的只读预检（全部通过）

- **视频号身份**：复核 `verify_uploader_identity()` → `verified=true`、`reason=identity_confirmed_on_platform_home`、账号 `成核生长`、`visible_account_name/id=true`、`create_page_ready=true`、`page_url=.../platform/post/create`。
- **浏览器**：uploader Edge PID 20220 / CDP 8523 存活；Flow 专用 Edge PID 23748 / CDP 8811 存活；复用既有 profile，未重开/重启/关闭。
- **Flow 页面**：单标签 `https://flow.google.com/?pli=1`、标题 `Google Flow – AI creative studio for video, images and custom tools`，非登录页、无项目歧义。
- **代理**：`sspnetCore.exe` PID 24200 存活；Job 分类 `action=new`、`job_id=None`；HEAD/BAT/源码 SHA/导入路径匹配。

证据：`pr11_identity_recheck2.txt`（脱敏后附）。

## 4. 唯一 BAT 运行时间线

| 阶段 | 结果 | 证据 |
|---|---|---|
| BAT 启动 | 完成（源头为该 worktree） | stdout 头；导入路径证明 |
| 统一入口分类 | `unified_mode=new` | state JSON |
| 实时上游发现 | 找到合格文章（article_id `100000884_0`） | Planner attachments=3；article.md SHA 见下 |
| Content Planner | 完成 1 步，tokens 25,935，cost_usd=0.0 | `[CONTENT PLANNER USAGE]` `ses_dd594f86dffe9nBkBdcQ52KZUQ` |
| **BAT 3 内容 QA** | **拒绝 → BLOCKED_ARTICLE_SOURCE** | `Planner output has 209 Chinese Han characters; expected 200-208.` |
| 视觉主题 / Flow prompt / Generate / 下载 / 上传 / Save / 草稿回读 | 均未发生 | 见第 6 节 |

最终 state：`state=BLOCKED_ARTICLE_SOURCE`、`success=false`、`exit_code=2`、`automatic_publication=false`、`draft_title=null`、`verified_draft=null`；`unified_run_id=mv-20261130110623-719af990`，state `run_id=mv-20261130110623-1f2dbb49`。

## 5. 精确失败原因（内容字数超上限 1 字）

- 失败位置：`planner output rejected: Planner output has 209 Chinese Han characters; expected 200-208.`（Planner 内容契约校验，Generate 之前）。
- 从本次 Planner session（只读 OpenCode DB `session_part`，type=text）重算：7 个 speech unit 的 `spoken_text` 拼接后汉字数 **209**，与校验结果一致；各 unit 汉字数为 32/27/31/28/36/26/29（合计 209）。
- 说明本次 Planner 输出满足了原 B06 引文门禁（PR #11 修复生效，未再出现 `B06 quote is not an exact excerpt`），但在 200–208 汉字预算上多出 1 字，被 fail-closed 拒绝。属 Planner 输出契约违反，不是本 Agent 可改代码解决的问题。
- article.md SHA-256 `0f3456a638798e44eef071d6710bd9644b727aab619dcb05cfe0ce5f9511b7f2`，与既有基线一致，未被修改。

## 6. 动作计数与业务结果

| 项 | 结果 |
|---|---|
| Generate 点击 / 额度 | **0 次 / 无消耗**（无 pending、无 generation event） |
| 视频生成 / 下载 / 完整性 | 无（download 文件 0） |
| 上传 / Save 点击 | **0 / 0** |
| 草稿 / `verified_draft` / 列表回读 | 无 / 无 / 未发生 |
| 发布 / 定时发布 / 公开分享 | **否**（`automatic_publication=false`） |
| 新 Job 产物 | 无 `runtime/micro_visual_article`；ledger 仅 1 行 `ARTICLE_SOURCE` 失败记录（SHA `f44ee9b7…e0e9c`） |

成功判据 1（HEAD）、2（回归）满足，3–9 因内容 QA 失败均未满足 → **FAILED**。

## 7. 停止与未变更声明

- 只运行一次 BAT；失败后停止，**没有第二次 BAT、没有再次 Generate/Save**、没有重试或热修。
- 未修改 PR #11 / PR #10 源码/测试/BAT/配置/selector/prompt/门禁/状态判断；未合并任何 PR。
- 未重开/重启/关闭 Flow、uploader、代理或其它用户浏览器会话；未修改/删除已有草稿。
- 原始工作区仍 37 项、HEAD/分支未变；私有账号配置仅本地留在隔离 worktree，未提交/上传。
- 报告已脱敏：账号 ID、session PID、Planner session id、OpenCode 路径均占位/省略；不含 Cookie/Token/浏览器 Profile/完整文章正文。

报告正文（不含本行）SHA-256: `6524334ac25e644948389e0b55b379839eb4e9ece2a9c101b6e76978f1238bce`
