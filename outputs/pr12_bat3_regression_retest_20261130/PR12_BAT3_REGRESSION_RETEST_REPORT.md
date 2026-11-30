# PR #12 修复后定向回归重测：8 项失败 → 停止

任务：仅在精确 HEAD 上跑 17 个定向测试并（全绿时）做现有 Edge 会话只读核验。**明确不含生产授权。** 结果：**8 项测试失败**，按规则停止；未做浏览器会话核验步骤（第 5 节仅在全绿时执行），未运行任何生产动作。

---

## 1. 基线与私有配置保护

| 项 | 值 |
|---|---|
| PR #12 实时 HEAD | `180d3c3ed13df417dfda2207bce6462bd9be5b78`（与任务精确 SHA 一致，state=open/Draft） |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\pr12-bat3-no-narration-run-20261130`，沿用并 detach 到新 HEAD；未 reset/clean/stash/强制 checkout |
| porcelain status | 切换前后均仅 `M config/channels_upload.json`，无其它修改/未跟踪文件 |
| 私有配置 SHA | `f0c839d0b3fb2fee6a0e7c09236772919cd43a942ac7770000df6d8fd8accb71`（切换前后一致），账号名成核生长、ID 已配置、四项安全开关 false、cdp_host 127.0.0.1；未 stage/commit/push |
| BAT SHA-256 | `de7c31aa077a71328d0bba7018682a623c8123fe69cf02f0d2a45928d3d9b476` |
| 关键源文件 SHA | `micro_visual_browser.py` `346f6f7bfbca8d8da2a9c45dcbcb8f30b749acd2f68f07a0844768854a8d8a4f`；`micro_visual_upload_adapter.py` `96021348566fdbd0b0a55cccbb76d0a792a1babe43c22f27cebcf625561a3620`；`tests/test_micro_visual_upload_adapter.py` `5c7957ddf698e020d5ad785b82575f792637b4510411dcdad6e45f930be39c71` |
| Python 导入路径 | `wechat_video.__file__` = `...\pr12-bat3-no-narration-run-20261130\src\wechat_video\__init__.py` |
| 原始工作区（前=后） | `cb60536…` / `unified-micro-visual-bat-20261128` / status **37**，全程只读 |

## 2. 17 文件定向回归结果

命令（原样执行，未扩大集合、未改测试）：
```
pytest -q tests/test_micro_visual_planner_schema.py tests/test_micro_visual_content_summary.py tests/test_micro_visual_summary_and_cli.py tests/test_micro_visual_article_theme_pipeline.py tests/test_micro_visual_integration.py tests/test_micro_visual_pipeline_pending.py tests/test_micro_visual_identity_ledger.py tests/test_micro_visual_upstream_and_flow_id.py tests/test_micro_visual_unified_integration.py tests/test_micro_visual_continuation.py tests/test_micro_visual_root_cause_fixes.py tests/test_micro_visual_v302.py tests/test_planner_summary_contract.py tests/test_micro_visual_browser.py tests/test_micro_visual_upload_adapter.py tests/test_micro_visual_identity_preflight.py tests/test_micro_visual_upload_lifecycle.py
```
结果：**exit 1，158 项 / 150 passed / 8 failed / 0 skipped**。实际 import path 见第 1 节。完整 stdout/stderr/命令见证据文件。

失败清单（全部在 `test_micro_visual_identity_preflight.py`）：
```
test_home_name_and_id_match_create_has_no_account_name
test_home_name_mismatch_blocks
test_home_id_mismatch_blocks
test_home_identity_is_rejected_outside_exact_official_https_origin[http://channels.weixin.qq.com/platform]
test_home_identity_is_rejected_outside_exact_official_https_origin[https://channels.weixin.qq.com.evil.example/platform]
test_home_identity_is_rejected_outside_exact_official_https_origin[https://evil.example/platform]
test_home_redirect_to_login_blocks
test_create_page_failure_blocks_after_home_success
```

代表错误：`assert False is True`（期望 `verified=true`）；`assert 'existing_uploader_session_unavailable' == 'home_identity_not_confirmed'`、`== 'create_page_not_ready'`。即本轮新增的「reuse-only 未显式开启即 fail-closed」逻辑被触发：测试替身配置未提供 `reuse_existing_only=true`，`verify_uploader_identity()` 早期返回 `existing_uploader_session_unavailable`，未进入账号名/ID/来源域检查。属测试替身与新严格门禁不一致；按规则不改测试，失败即停止。

上轮 10 项失败（browser/upload adapter）本轮已全部通过，说明本轮修复生效；但 identity preflight 8 项回归。

## 3. 未执行的部分与结果

按任务第 4 节「任意失败立即停止」及第 6 节严格禁止：

| 项 | 结果 |
|---|---|
| Edge 会话只读核验（第 5 节） | **未执行**（仅在 17 测试全绿时才做） |
| 新 Edge / 新窗口 / 重启 / 关闭 / 最小化 | **否**（本轮未启动或操作任何浏览器/代理） |
| BAT | **0 次** |
| Flow Generate | **0 次** |
| 上传 / Save / Publish / schedule / share | **0 / 0 / 0 / 0 / 0** |
| 视频 / 草稿 / 已发布内容 | 未生成、未保存、未修改或删除 |

**结论：FAILED（定向回归阶段）。** 最小下一步（未实施）：请 PR #12 开发方为 `test_micro_visual_identity_preflight.py` 的替身配置补上 `reuse_existing_only=true`（及 uploader session 元数据），使其能进入账号名/ID/来源域断言；本 Agent 未改任何代码/测试/配置。

## 4. 未变更声明

未修改 PR #12 源码/测试/BAT/配置模板/selector/prompt/门禁/状态判断；未 stage/commit/push 私有配置；未合并 PR #10/#11/#12；未关闭/重启任何浏览器或代理；原始工作区 37 项完全未变。报告与证据仅写入独立诊断分支；不含账号 ID、Cookie、Token、Profile secret 或会话内容。

报告正文（不含本行）SHA-256: `a1c19ea43ba24eeef8490c20e7000a9029485c9516c80016cdaa31bc6ba85c46`
