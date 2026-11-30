# PR12 BAT 3 真实生产授权任务：预检 4.3 失败，停止（2026-11-30）

- 被测版本：repo `Tuzhidingdong/WeChat_Video`，PR #12（保持 Open/Draft，未合并），分支 `refactor/bat3-visual-content-no-narration-20261130`，精确 HEAD `ca53e35aa18caad85b50863c7d17bbe565fc5044`（开局重新读取 PR head 一致；现有 worktree 原 HEAD 为 `968fad06…`，已安全 checkout 到目标 SHA）
- 隔离 worktree：`C:/Users/Administrator/AppData/Local/Temp/opencode/pr12-bat3-no-narration-run-20261130`
- 结论：第 3 节定向回归全过、第 4.1/4.2 配置与会话预检通过；但 4.3 数据/Job 去重预检失败——唯一合格文章正是上次失败 Job 的同一篇，按停止条件 **未运行 BAT、未 Flow Generate、未下载、未上传、未 Save**。仅此一轮，未做任何重试。

## 1. 隔离 worktree 与源码版本
- 执行前：`HEAD=968fad0618516c89ee46a157276e522c48dd0de0`，branch `HEAD`，`git status --porcelain=v1` 仅一项 `M config/channels_upload.json`（SHA `F0C839D0B3FB2FEE6A0E7C09236772919CD43A942AC7770000DF6D8FD8ACCB71`，schema_version=1，account_name=成核生长，account_id 非空，allow_publish/schedule/delete/overwrite 全 false，cdp_host=127.0.0.1；未输出 account_id 值）
- 私有配置已先备份（SHA 一致）；checkout `--detach ca53e35…` 后私有配置 SHA 不变、无丢失；`git rev-parse HEAD` 与目标完全相等
- `wechat_video.__file__` = 该 worktree 的 `src/wechat_video/__init__.py`；BAT `Run_Literature_Micro_Visual.bat` SHA `DE7C31AA077A71328D0BBA7018682A623C8123FE69CF02F0D2A45928D3D9B476`；模块 `__init__.py` SHA `110529C0DAAA819EA77485F730C6BD96A9D17DDD5841A65BAAF73DFE6232779D`
- 原始 dirty 工作区 `C:/Users/Administrator/AppData/Local/Temp/opencode/micro-visual-phase1`：开始 `HEAD=cb60536ea2b6afc29a861f58ce5e17ad4fef2487`、branch `unified-micro-visual-bat-20261128`、37 项 status；结束时复核仍为 37 项、HEAD/branch 不变；全程未在其内执行测试或写操作

## 2. 定向回归（第 3 节，全过）
| 命令 | 退出码 | 结果 |
|---|---:|---|
| 19 个指定测试文件 `python -m pytest -q ...` | 0 | 173 passed（日志 `evidence/.../logs/directed_19_pytest.log`） |
| `python -m compileall -q src/wechat_video tests/test_micro_visual_download_flow.py tests/test_micro_visual_upstream_and_flow_id.py tests/test_micro_visual_root_cause_fixes.py` | 0 | 无输出/通过 |

测试运行后 `git status --porcelain=v1` 新增 `?? source.mp4`（132 bytes，SHA `589B5CABED06E96101A73BC90A0CB79B290915EACA6D03E0256EADD08EC967EB`），由 `tests/test_micro_visual_download_flow.py:115` 生成的测试夹具，非生产代码修改；未删除、未提交。

## 3. 生产前只读预检
### 4.1 实际生效配置（通过）
`config/micro_visual.json` SHA `355CFCB299F8AC13634B0679544AB07249A80FC40CDC04140D6C8D88EA4F8E4B`；`stop_before_flow_submit=false`、`duration_seconds=15`、`aspect_ratio=9:16`、`resolution=720p`、`output_count=1`、`reuse_existing_only=true`、`uploader_reuse_existing_only=true`、`minimize_window=false`。安全开关全 false（channels_upload.json 见上）。

### 4.2 现有浏览器会话（通过）
- Flow：session `...pr10-bat3-run-20261130\runtime\browser\Edge_Flow_Session.json` SHA `ED88FAEE…7FE`，PID 23748、port 8811，CDP `/json` 显示 Flow 项目页 `https://flow.google.com/project/d8d339ad-...`
- Uploader：session `...pr11-bat3-run-20261130\runtime\edge_session.json` SHA `95ADD03A…9FC`，PID 20020、port 2775，CDP `/json` 显示 `https://channels.weixin.qq.com/platform`
- 未启动/关闭/重启/最小化任何 Edge；仅复用配置指向的会话
- uploader identity（带 pipeline override `reuse_existing_only=true`，只读）：`verified=true`、`visible_account_name=true`、`create_page_ready=true`、`session_pid=20020`；报告仅记布尔值，不输出 account_id

### 4.3 本次数据与 Job 去重（失败 → STOP）
只读上游发现（窗口 2026-11-24..2026-11-30）：
- `found=1`、`rejected=23`、`eligible=1`
- 唯一合格文章：`article_id=100000884_0`，`source=E:\Agent\WeChat\data\daily_runs\2026-11-24\research_subscription\20261124T145207-d1e7fee3`
- `runtime/micro_visual_jobs.jsonl` 中已有 Job `20261130_100000884_0_micro_visual`（同一 `article_id=100000884_0`），状态 `flow_submitted=true`、`flow_generation_state=SUBMITTED_UNVERIFIED`、`download_state=DOWNLOAD_FAILED`、`draft_state=FAILED`、`flow_platform_error="720p Original size option is not unique"`
- `runtime/micro_visual_dedup.jsonl` 同 Job 记录 `used=true`、`state=FAILED`、`selected_title_sha256=1b12c8c6…`、`visual_prompt_composite=100000884_0|7a26ee…`
- 最新状态 `runtime/micro_visual_last_status.json`：`state=FAILED`、`unified_job_id=20261130_100000884_0_micro_visual`
- 23 条被拒原因示例：缺 `review_state.json`/`delivery_result.json`、无绑定本文章的图片证据包等；无 11-30 新文章可用

按任务 4.3“不能复用上次失败生产的 Job/旧标题/旧视觉主题作为新输入；没有新的合格文章/标题则 STOP，不得重放旧任务”，当前唯一合格文章正是失败 Job 的同一篇，无法证明可安全产生独立新 Job，故停止。

## 4. 未执行项与边界
- 未运行 `Run_Literature_Micro_Visual.bat`；BAT 次数 0、Flow Generate 次数 0、下载 0、上传 0、Save 0
- 未登录/重登/扫码、未清 Cookie/Local Storage、未开新 Edge；未发布/定时/删除/覆盖草稿
- 未修改任何源码/测试/BAT/配置/Prompt/selector/门禁/台账/状态；未提交产品代码；未合并 PR #10/#11/#12
- 未输出 Cookie/Token/账号密码/浏览器用户目录或其他凭据（报告仅含布尔值与 SHA）
- 原始 dirty 工作区与历史 Job `20261130_100000884_0_micro_visual` 均保留原状，未重试、未删改台账或 guard

## 5. 结论与后续
本轮最终状态：**BLOCKED**（4.3 数据/Job 去重预检），非 DRAFT_SAVED/FAILED/SKIPPED/UPLOAD_UNKNOWN 的生产结果。授权仅限这一轮，未进行第二轮。需有新的、未提交的合格上游文章且能绑定全新 job_id/标题 hash 后，再重新指派。