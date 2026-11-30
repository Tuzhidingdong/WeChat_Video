# PR #12 现有浏览器复用核对报告：定向测试失败 → 未运行生产

任务：在 reuse-only 新 HEAD 上做隔离回归与真实会话只读盘点，全部通过后才能运行一次 BAT 3。结果：**17 文件回归 10 项失败**，按规则**未运行 BAT**。实际业务结果：**BLOCKED（测试阶段）**。另完成只读浏览器盘点，供开发侧核对配置。

---

## 1. 基线与私有配置

| 项 | 值 |
|---|---|
| 精确 HEAD | `98146c6d3706af89024598b31ff5192339c60a48`（与 PR #12 实时一致，Draft；父基线 PR #11 `f565a8b…`） |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\pr12-bat3-no-narration-run-20261130`，沿用并 detach 到新 HEAD；未 reset/clean/stash/强制覆盖 |
| 状态 | 仅 `M config/channels_upload.json`；SHA `f0c839d0b3fb2fee6a0e7c09236772919cd43a942ac7770000df6d8fd8accb71`（切换前后一致） |
| 私有配置校验（仅布尔） | `schema_version=1` ✅、`account_name=成核生长` ✅、`account_id_configured=true` ✅、`allow_publish/allow_schedule/allow_delete/allow_overwrite=false` ✅、`cdp_host=127.0.0.1` ✅；未 stage/commit/push |
| BAT SHA-256 | `de7c31aa077a71328d0bba7018682a623c8123fe69cf02f0d2a45928d3d9b476` |
| Python 导入 | `wechat_video.__file__` = `...\pr12-bat3-no-narration-run-20261130\src\wechat_video\__init__.py` |
| 原始工作区 | `cb60536…` / `unified-micro-visual-bat-20261128` / status **37**，前后不变，全程只读 |

## 2. 定向回归（17 文件）：失败

命令（原样，未扩大集合、未改测试）：
```
pytest -q tests/test_micro_visual_planner_schema.py tests/test_micro_visual_content_summary.py tests/test_micro_visual_summary_and_cli.py tests/test_micro_visual_article_theme_pipeline.py tests/test_micro_visual_integration.py tests/test_micro_visual_pipeline_pending.py tests/test_micro_visual_identity_ledger.py tests/test_micro_visual_upstream_and_flow_id.py tests/test_micro_visual_unified_integration.py tests/test_micro_visual_continuation.py tests/test_micro_visual_root_cause_fixes.py tests/test_micro_visual_v302.py tests/test_planner_summary_contract.py tests/test_micro_visual_browser.py tests/test_micro_visual_upload_adapter.py tests/test_micro_visual_identity_preflight.py tests/test_micro_visual_upload_lifecycle.py
```
结果：**exit 1，155 项 / 145 passed / 10 failed**（进度行 72 dots[46%] + 66 dots/F[92%] + 11 dots[100%]）。实际 import path 见第 1 节。完整 stdout/stderr 见证据。

失败清单（10 项，均在 `test_micro_visual_browser.py` / `test_micro_visual_upload_adapter.py`）：
```
test_flow_controller_reports_missing_new_project_action_without_generating
test_metadata_never_fabricates_extra_fields
test_upload_happy_path_returns_draft_saved_with_matching_verified_draft
test_adapter_never_writes_qa_reports_on_success_or_failure
test_adapter_readiness_treats_css_only_disabled_signals_as_advisory[state0/1/2]
test_adapter_readiness_still_blocks_real_disabled_states[True-state1/state2/state3]
```
代表错误：`assert {...} == {...}` 中 `Extra items in the right set: 'selected_sentence_sha256'`（metadata 字段）；`MicroVisualUploadError: draft not confirmed for this job: state=DRAFT_SAVED`；`target page save button is not interactable (not enabled); no click attempted`。这些与新增的 reuse-only/严格身份复验改动相关，属测试期望与当前实现契约差异或替身未覆盖新路径；**按规则不改测试**，失败即停止。

## 3. 现有浏览器只读盘点（psutil + CDP，未启动/操作任何窗口）

采集时间约 `2026-11-30 15:30 +08:00`。共枚举到 **80 个 msedge 进程**；以下为带 `--user-data-dir` / `--remote-debugging-port` 的关键实例：

| 用途线索 | Profile（脱敏为目录名） | PID / CDP | 进程创建时间 | 当前页面 |
|---|---|---|---|---|
| Flow（配置目标） | `pr10-bat3-run-20261130\runtime\browser\Edge_Flow_Profile` | 23748 / 8811（session JSON 记录一致） | 2026-11-30 10:04 | `https://flow.google.com/?pli=1`，标题 Google Flow（已登录工作区） |
| uploader（配置目标） | `pr11-bat3-run-20261130\runtime\edge-profile` | 20020 / 2775（session JSON 记录一致） | 2026-11-30 10:55 | `https://channels.weixin.qq.com/platform`，标题「视频号助手」 |
| 其它 uploader 候选 | `E:\Agent\WeChat\Video\runtime\edge-profile` | 20220 / 8523 | 2026-11-29 17:12 | 两个 tab：`/platform/post/create` 与 `/login.html` |
| 其它 uploader 候选 | `pr10-bat3-run-20261130\runtime\edge-profile` | 2052 / 5363 | 2026-11-30 09:46 | `https://channels.weixin.qq.com/platform` |
| 本 worktree（非空目录） | `pr12-bat3-no-narration-run-20261130\runtime\edge-profile` | 9924 / 9817 | 2026-11-30 15:33 | `https://channels.weixin.qq.com/login.html`（未登录） |

- PR12 生效配置指向：`edge_profile_dir/session_file` = PR10 Flow profile/session；`uploader_edge_profile_dir/session_file` = PR11 uploader profile/session；`reuse_existing_only=true`、`uploader_reuse_existing_only=true`、`minimize_window=false`、`stop_before_flow_submit=false`。
- 配置指向的 Flow 与 uploader 目标均在进程盘点中**实际存在**，session JSON 的 PID/端口/创建时间与运行进程一致，页面分别为已登录 Flow 工作区与视频号助手主页。
- **但存在多个已登录候选**（PR11 2775、部署树 8523、PR10 5363），按任务第 5 节「若多个候选都符合或身份无法唯一确认，停止并报告歧义；不得随意选择」。本轮未做最终唯一性判定（且测试已失败），如实报告。
- 代理：`sspnetCore.exe` PID 24200（另有 sspnet.exe / sspnetHelperService.exe），未改动。
- **未启动新 Edge 窗口；未 restart/terminate/close/minimize/移动任何现有窗口；未要求登录/扫码；未访问 Cookie/Token/localStorage/session secrets。** CDP 仅连接既有端点读取 URL/title，未新建替代浏览器。

## 4. 未进入生产与结果

按任务第 4 节「任意失败立即停止，不做生产」：

| 项 | 结果 |
|---|---|
| BAT 运行 | **0 次** |
| Flow Generate / Save | **0 / 0** |
| 视频 / 草稿 / `verified_draft` | 无 / 无 / 无 |
| 发布 / 定时发布 / 公开分享 | **否** |
| 额度变化 | 无 |
| exit code | 不适用（未启动 BAT） |

**结论：BLOCKED（测试阶段）。** 最小下一步（未实施）：开发侧修正上述 10 项测试与 reuse-only/严格身份复验契约（或明确这些是产品代码缺陷并修实现），并在配置中消除多候选歧义（明确唯一 uploader profile/session）；之后重新授权。本 Agent 未改代码/测试/配置。

## 5. 未变更声明

未运行 BAT/生产 CLI/Flow/Generate/下载/上传/Save/发布；未修改 PR #12 源码/测试/BAT/配置模板/selector/prompt/门禁/状态判断；未 stage/commit/push 私有配置；未合并 PR #10/#11/#12；未关闭/重启任何浏览器或代理；原始工作区 37 项完全未变。报告与证据仅写入独立诊断分支；不含账号 ID、Cookie、Token、Profile secret 或完整会话数据。

报告正文（不含本行）SHA-256: `3fb9c7854b6689d95e2a898df66965d8aa21a16fe13117680e88ebc770092b44`
