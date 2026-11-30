# PR #12 身份预检替身修复后回归重测：PASS

任务：仅在精确 HEAD 上跑 17 个定向测试，全绿后对配置指向的现有 Edge 会话做只读核验。**明确不含生产授权。** 结果：**17 项测试全部 PASS，浏览器只读核验 PASS**。未运行 BAT/Generate/上传/Save/发布。实际结果：**PASS（测试与只读核验）**。

---

## 1. 基线与私有配置

| 项 | 值 |
|---|---|
| PR #12 实时 HEAD | `968fad0618516c89ee46a157276e522c48dd0de0`（与任务精确 SHA 一致，state=open/Draft；父 `180d3c3e…`） |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\pr12-bat3-no-narration-run-20261130`，沿用并 detach 到新 HEAD；未 reset/clean/stash/强制 checkout |
| porcelain status | 切换前后均仅 `M config/channels_upload.json`，无其它修改/未跟踪文件 |
| 私有配置 SHA | `f0c839d0b3fb2fee6a0e7c09236772919cd43a942ac7770000df6d8fd8accb71`（前后一致）；账号名成核生长、ID 已配置、四项安全开关 false、cdp_host 127.0.0.1；未 stage/commit/push |
| BAT SHA-256 | `de7c31aa077a71328d0bba7018682a623c8123fe69cf02f0d2a45928d3d9b476` |
| 关键源文件 SHA | `micro_visual_browser.py` `346f6f7bfbca8d8da2a9c45dcbcb8f30b749acd2f68f07a0844768854a8d8a4f`；`micro_visual_upload_adapter.py` `96021348566fdbd0b0a55cccbb76d0a792a1babe43c22f27cebcf625561a3620`；`tests/test_micro_visual_identity_preflight.py` `b13e48f7286cb1660db8c99b0d3ddc1b223dd21e67fd7dfb7188bb41037e75c1` |
| Python 导入路径 | `wechat_video.__file__` = `...\pr12-bat3-no-narration-run-20261130\src\wechat_video\__init__.py` |
| 原始工作区（前=后） | `cb60536…` / `unified-micro-visual-bat-20261128` / status **37**，全程只读 |

## 2. 17 文件定向回归：全部 PASS

命令（原样执行，未扩大集合、未改测试）：
```
pytest -q tests/test_micro_visual_planner_schema.py tests/test_micro_visual_content_summary.py tests/test_micro_visual_summary_and_cli.py tests/test_micro_visual_article_theme_pipeline.py tests/test_micro_visual_integration.py tests/test_micro_visual_pipeline_pending.py tests/test_micro_visual_identity_ledger.py tests/test_micro_visual_upstream_and_flow_id.py tests/test_micro_visual_unified_integration.py tests/test_micro_visual_continuation.py tests/test_micro_visual_root_cause_fixes.py tests/test_micro_visual_v302.py tests/test_planner_summary_contract.py tests/test_micro_visual_browser.py tests/test_micro_visual_upload_adapter.py tests/test_micro_visual_identity_preflight.py tests/test_micro_visual_upload_lifecycle.py
```
结果：**exit 0，158 项全部通过（158 dots，0 failed，0 error，0 skipped）**。上一轮 8 项 identity preflight 失败已修复；前几轮 browser/upload adapter 10 项、pipeline 2 项、配置/prompt 等失败均保持通过。完整 stdout/stderr/命令见证据。

重点契约经测试覆盖（本轮全绿）：strict reuse-only resolver、账号名+ID 双匹配、官方 HTTPS origin、登录重定向、create 页可用性、ID 未配置提前拒绝、`ensure_edge_session()` 未被调用。

## 3. 现有 Edge 会话只读核验（仅配置目标）

配置实际值：Flow `reuse_existing_only=true`、uploader `uploader_reuse_existing_only=true`、`minimize_window=false`、`stop_before_flow_submit=false`；`_uploader_config_override` 键为 `edge_profile_dir`、`reuse_existing_only`、`session_file`。

| 目标 | Profile / Session | PID / CDP | 进程创建时间 | 页面证据 |
|---|---|---|---|---|
| Flow | `pr10-bat3-run-20261130\runtime\browser\Edge_Flow_Profile` + `Edge_Flow_Session.json` | 23748 / 8811（session 与进程一致） | 2026-11-30 10:04 | 单标签 `https://flow.google.com/?pli=1`，标题 Google Flow（已登录工作区） |
| uploader | `pr11-bat3-run-20261130\runtime\edge-profile` + `edge_session.json` | 20020 / 2775（session 与进程一致） | 2026-11-30 10:55 | 单标签 `https://channels.weixin.qq.com/platform`，标题「视频号助手」 |

- strict `ensure_flow_session()` 只读复用成功：`pid=23748`、`port=8811`、`CDP Edg/158.0.4370.45`，未启动 Edge。
- 真实 `verify_uploader_identity(root, config_override=cfg["_uploader_config_override"])`：`verified=true`、`reason=identity_confirmed_on_platform_home`、账号名可见 ✅、配置 ID 匹配 ✅（仅布尔，不记录 ID）、`create_page_ready=true`、`page_url=.../platform/post/create`、`identity_source=platform_home`。
- 其它 Profile 仍存在（如部署树 8523、PR10 5363），按任务规则不构成阻断；未切换、未修改配置、未选择其它会话。
- **未启动新 Edge / 新窗口；未 restart/terminate/close/minimize/移动/重置任何窗口或代理；未要求登录/扫码；未访问 Cookie/Token/localStorage/session secrets。** 仅通过既有 CDP 读 URL/title，未新建 tab（身份核验在同一 context 内由函数完成，原有窗口/页面保持不变）。

## 4. 严格禁止的生产动作

| 项 | 结果 |
|---|---|
| BAT | **0 次** |
| Flow Generate | **0 次** |
| 上传 / Save | **0 / 0** |
| Publish / schedule / share | **0 / 0 / 0** |
| 草稿修改/删除 | 否 |

无论测试与身份核验是否通过，均按要求停止，等待新的明确生产任务。

## 5. 未变更声明

未修改 PR #12 源码/测试/BAT/配置模板/selector/prompt/门禁/状态判断；未 stage/commit/push 私有配置；未合并 PR #10/#11/#12；未关闭/重启任何浏览器或代理；原始工作区 37 项完全未变。报告与证据仅写入独立诊断分支；不含账号 ID、Cookie、Token、Profile secret 或会话内容。

报告正文（不含本行）SHA-256: `705360f20f4be599bdbe97f5157ca4a5481df76cfca79ef54dbcf84dcd82d12e`
