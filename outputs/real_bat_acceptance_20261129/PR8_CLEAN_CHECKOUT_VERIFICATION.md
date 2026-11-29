# PR #8 干净检出验证（LOCAL-VERIFY-PR8-CLEAN-CHECKOUT-20261129）

## 最终结论：PASS

在 **无任何 overlay** 的干净 detached worktree 中，PR #8 原生跟踪文件足以完成导入、静态配置加载和指定完整测试（60/60，exit 0）。未运行 BAT/Flow，未启动浏览器，未上传或保存草稿。

## 1. 基线与环境
- 验收时间：2026-11-29（UTC+8）
- 仓库：`Tuzhidingdong/WeChat_Video`；PR #8，任务目标与实际远端 HEAD 均为 `6500c6b7f386460373ca74ea414c80f5e1520303`（`git ls-remote`、GitHub API、FETCH_HEAD、worktree HEAD 一致），state=open。
- 隔离 worktree：`C:\Users\Administrator\AppData\Local\Temp\opencode\diag-pr8-clean-20261129`，基于该 PR HEAD 的 **detached** worktree；未从诊断分支、原工作区或其他目录复制任何 `.py` / JSON / prompt / 配置 / 测试文件覆盖进去。
- Python：隔离 worktree 内指向原 `.venv` 的 junction；解释器 `C:\Users\Administrator\AppData\Local\Temp\opencode\diag-pr8-clean-20261129\.venv\Scripts\python.exe`，Python **3.12.4**；原 venv 未复制、未修改。
- 报告交付分支：`diagnostics/micro-visual-runtime-snapshot-20261129`。

### 原始工作区保护
验收前后均为：HEAD `cb60536ea2b6afc29a861f58ce5e17ad4fef2487`、分支 `unified-micro-visual-bat-20261128`、git status **37 项**。未 stash/reset/clean/checkout/commit/push，未修改或删除任何文件。

## 2. 15 个运行时/配置/规格文件跟踪证据

全部由当前 PR HEAD 跟踪且存在（`git ls-tree HEAD -- <path>` 有 blob），未从外部补文件。SHA-256 为工作树文件原始字节。

| 路径 | git blob | 文件 SHA256 | size |
|---|---|---|---|
| `src/wechat_video/micro_visual_article_source.py` | `0410dafde879b4313259f1673edb143a99a7b085` | `ba18554a3698b42e94898934bdfc0cb24fbd9d596147eb2307d209bc6c45bf8d` | 20694 |
| `src/wechat_video/micro_visual_browser_lifecycle.py` | `cc0df7803aa391bd159454d8acac7846bc602b0f` | `4cbca1841db5f2a73ba86042e9291a0b2f9c7ad130f5348641294964cdba4477` | 6295 |
| `src/wechat_video/micro_visual_content_summary.py` | `7003ea8c40f43befd18682f450dff258b1021d48` | `5d010ad413bf3cfd0a5618daa5e4a3f8c8bb842f3b64dcebaea5c1983d1baa4b` | 11193 |
| `src/wechat_video/micro_visual_dedup.py` | `09d0d22e814bd29001ac8a945d8d568787e7b24d` | `bebe28ea916d285bab52538b8f7da7d4a5ab98df343a26fe06a3244689d2cebb` | 6270 |
| `src/wechat_video/micro_visual_download.py` | `cd8100087a359c77f6db88e85dbda91019b98c02` | `0201c2900ddec64646ad6d6056232c0a23bbfaafdfc42f044096da6e8c1d9498` | 7435 |
| `src/wechat_video/micro_visual_flow_result.py` | `e3941f311bd3981f49550b4f1506e5124d78fd8a` | `7eb1c54c8609e5dc72a04eadabbb95f6a5aaf30c0adba5a92afe6cbf79399b73` | 8643 |
| `src/wechat_video/micro_visual_plan.py` | `3f91081d0c5c55cfdf78d734a5f0a0072f3cd54b` | `82a59f844785b6626dc8be12d4a7bbfa2173cfbd5873452500105ca95f09f92f` | 6488 |
| `src/wechat_video/micro_visual_status.py` | `e7a11d53d51f8d5e028489e188ddcac398d1d402` | `46c413f6ac9ca14963c3d0ddeb3253d9ae03eb5f5d2da65eb47b00288fea0286` | 4026 |
| `src/wechat_video/micro_visual_summary_source.py` | `b274e1cd516bf66bc5d4d446dbd96b2a704b6af9` | `90c724c0a0f0ec44b6f34d19d1463ca34d3ee3ab39b8af44f1bc03c25edb09d6` | 9222 |
| `src/wechat_video/micro_visual_upload_adapter.py` | `b4f0de08bfb4b3c755253e4f1c047712dde0436d` | `67dcc2734f900114d44761576b01ddf47d5cb954a55b9faf15d3007744d5124f` | 26076 |
| `src/wechat_video/micro_visual_upload_browser.py` | `bba72ba61d77bac5ac085e4481492ce552487f26` | `4ad34e2051ea8567129eee8d96e90bd8e4dbb8c175320bcd74c66f11f7a7bf4c` | 3317 |
| `config/micro_visual.json` | `c8181f1685e4c115c9170a774601534ff841ade2` | `37fd3955365433a8e72e43181b6c64ca438246844072cb9334f8a96b58522c6b` | 1201 |
| `.opencode/agents/micro-visual-content-planner.md` | `c4bba4abe28b19017a776f02fb50075215480d53` | `4bfd795d7508a36f94f31ce1aba8c5a25bc5c58e74615bd8aa5991764d0d27a6` | 1591 |
| `.opencode/agents/micro-visual-theme-extractor.md` | `5f2d276371f60ce5add6736dbf572fac5ea57f3d` | `2bb95b7ecfb5ecc1e674a6427cfbe73d7d89b01d7d314a647dcf755b94fc61c7` | 5645 |
| `docs/LITERATURE_MICRO_VISUAL_V3.0.2.md` | `e77abe22b828d096e063b962926bc31ccada973f` | `28b9b4ed17fe0b0d37ae9cc6a9dc2c6c31103e66512080818f26708ab097e225` | 4947 |

原始证据：`tracked_files_evidence.txt`（隔离 worktree）。

### PR 原生文件 vs 本地未提交修改的边界
`channels_metadata.py`、`channels_uploader.py`、`config/channels_upload.json` 的原始工作区修改**未复制到本次 worktree**，也未用于任何登录/上传/账号操作；本轮使用的是 PR HEAD 原生版本。因此本结果只适用于该干净检出，不把本地未提交修改当作 PR 内容。报告不发布 account_id、会话、Cookie、Token 或个人凭据。

## 3. 导入与配置静态检查

原生导入检查（15 个目标模块全部 `IMPORT_OK`）：
`micro_visual_article_source`、`micro_visual_browser_lifecycle`、`micro_visual_content_summary`、`micro_visual_dedup`、`micro_visual_download`、`micro_visual_flow_result`、`micro_visual_plan`、`micro_visual_status`、`micro_visual_summary_source`、`micro_visual_upload_adapter`、`micro_visual_upload_browser`、`micro_visual_pipeline`、`micro_visual_unified`、`micro_visual_continuation`、`cli`。

`load_flow_config(worktree_root)` 结果：
- `CONFIG_OK True`（从 PR 原生 `config/micro_visual.json` 加载并完成路径解析，未启动浏览器）
- Flow session 路径：`...\diag-pr8-clean-20261129\runtime\browser\Edge_Flow_Session.json`
- `UPLOAD_PROFILE_DIFFERENT True`（Flow profile 与 Channels uploader profile 不同）
- `job_id_suffix = None`（**不是** `prompt_review`）
- `stop_before_flow_submit = True`
- 上游目录来源：`configs/daily_pipelines.json` 的 `literature.upstream_daily_runs_dir = ../data/daily_runs`
- 以实际部署根 `E:\Agent\WeChat\Video` 解析：`E:\Agent\WeChat\data\daily_runs`，`exists=True`（只检查目录存在，未列举或读取文章内容）
- 未调用 `verify_uploader_identity`，未检查真实登录。

原始证据：`static_checks_output.txt`。

## 4. 完整指定测试（无 overlay）

完整命令：
```
.venv\Scripts\python.exe -m pytest -q tests/test_micro_visual_guard_identity.py tests/test_micro_visual_flow_guard.py tests/test_micro_visual_identity_ledger.py tests/test_micro_visual_pipeline_pending.py tests/test_micro_visual_unified.py tests/test_micro_visual_unified_integration.py tests/test_micro_visual_continuation.py tests/test_micro_visual_finalize.py
```
解释器：`C:\Users\Administrator\AppData\Local\Temp\opencode\diag-pr8-clean-20261129\.venv\Scripts\python.exe`（Python 3.12.4）。

stdout（完整）：
```
............................................................             [100%]
```
stderr：空。

统计：**collected 60，passed 60，failed 0，skipped 0，exit code 0**。无失败测试、无 traceback。原始证据：`pytest_stdout.txt`、`pytest_stderr.txt`、`run_tests_stdout.txt`。

CLI 无副作用帮助检查：
```
.venv\Scripts\python.exe -m wechat_video.cli --help
```
exit 0，输出 79 行，包含 `run-micro-visual-unified` 子命令；未传入任何实际 run 子命令。证据：`cli_help_stdout.txt`、`cli_help_stderr.txt`。

## 5. 清洁性与安全复核
- 隔离 worktree HEAD `6500c6b7f386460373ca74ea414c80f5e1520303`，detached（无分支名）。
- 测试前 git status：0 项。测试后：7 项，**均为本轮生成的诊断输出 txt**（`cli_help_stderr.txt`、`cli_help_stdout.txt`、`pytest_stderr.txt`、`pytest_stdout.txt`、`run_tests_stdout.txt`、`static_checks_output.txt`、`tracked_files_evidence.txt`），无 `.py`/JSON/prompt/配置 overlay，无 tracked 修改，无测试外部文件写入生产路径。
- 未运行 BAT、未启动 Edge/微信/Flow、未 Generate、未下载、未上传、未保存草稿、未发布、未消耗积分。
- 未修改账号/付费/发布配置；未读取或输出 Cookie、Token、Session、密码或浏览器 profile 内容。

## 6. 交付边界
本轮是干净检出的只读/测试验收，**PASS 只表示 PR #8 当前 HEAD 的原生跟踪文件自洽且测试通过**，不表示已完成真实 Flow 视频生成或草稿保存，也不表示统一 BAT 的现场历史 job 阻断已解除。

报告正文（追加本行前）SHA-256: 1aeaad7d6b9c4b1a5ce2c3de2b469aafe5a079870470f5ccf08f782a4bde8a91
