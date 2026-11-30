# PR #12 既有 Job 一次下游续作：FAILED（下载到不同结果的 JPG，被 MP4 门禁拒绝）

用户授权对**已有一次 Generate、结果已定位、下载失败**的 Job 做一次受控下游续作，**禁止再次 Generate**。所有代码测试与只读门禁通过后，执行了**唯一一次** `continue-micro-visual`。结果：`DOWNLOAD_FAILED`（`download is not a completed MP4`）。已停止，不重试、不第二次续作。

---

## 1. 基线与隔离

| 项 | 值 |
|---|---|
| 精确 HEAD | `3b3b98fefd8851d83c928d4245f8cdce9688d431`（PR #12 实时一致；下载适配基线 `6b50add2…`） |
| 隔离 worktree | `C:\Users\Administrator\AppData\Local\Temp\opencode\pr12-bat3-prodretest-20261130`（复用既有 Job 现场，未新建无证据 worktree） |
| 切换前后 status | 均仅 `M config/channels_upload.json`；私有 SHA `f0c839d0b3fb2fee6a0e7c09236772919cd43a942ac7770000df6d8fd8accb71`；未 reset/clean/stash/删除/提交私有配置 |
| Python 导入 | `wechat_video.__file__` = `...\pr12-bat3-prodretest-20261130\src\wechat_video\__init__.py` |
| 原始工作区（前=后） | `cb60536…` / `unified-micro-visual-bat-20261128` / status **37**，全程只读 |

## 2. 代码门禁

- 19 文件定向回归：**exit 0，173/173 全部 PASS**；`compileall -q src/wechat_video tests/test_micro_visual_download_flow.py tests/test_micro_visual_continuation.py`：exit 0。

## 3. 生产前只读门禁（全部通过）

- Job `20261130_100000884_0_micro_visual`：plan / draft_title.txt（SHA `fbe3d00e…fe9`）/ flow_prompt.txt（`f37c4d96…e653`）/ event（`8c40e839…c99bb`）/ binding（`783550df…be31`）/ source_evidence（`210e46ea…50a28`）均存在，job/article/prompt SHA 绑定一致：`plan.visual_prompt_sha256 == event.flow_prompt_sha256 == pending.flow_prompt_sha256 == b886c9cb…fa65c`。
- 原始 ledger 共 1 行该 Job：`flow_submitted=true`、`flow_result_state=RESULT_LOCATED`、`download_state=DOWNLOAD_FAILED`、`failure_stage=DOWNLOAD`、恰好一次 Generate；event `flow_generation_count=1`；pending 为 `PENDING`（提交事实），不是 unknown。
- 运行前无 `final.mp4` / `flow_original.mp4` / 新 MP4 / upload attempt / DRAFT_SAVED / verified_draft；download 目录 0 文件；dedup 保持不变。
- 浏览器：Flow PID 23748 / CDP 8811 与 uploader PID 20020 / CDP 2775 均存活，CDP 正常；strict `ensure_flow_session()` 复用成功；`verify_uploader_identity(config_override=...)` `verified=true`、账号名成核生长、配置 ID 匹配（仅布尔）。未启动新 Edge/窗口、未登录/扫码、未重启/关闭任何会话。
- Flow 页面为项目页 `https://flow.google.com/project/d8d339ad-…`（Nov 26 - 15:10），`flow-grid-tile-container` 9 个，其中 1 个带 `aria-label="Create microscopic video with text"`。注：页内另有非本 Job 的历史结果（可见文本含 `Tin dendrites emerge on electrode`），因此更依赖 frozen prompt 唯一匹配。

## 4. 唯一一次续作与结果

命令（仅一次）：
```
.\.venv\Scripts\python.exe -X utf8 -m wechat_video.cli continue-micro-visual --project-root . --job-id 20261130_100000884_0_micro_visual --state-file runtime/pr12_original_size_continuation_status.json
```
- **Generate：0 次**（event `flow_generation_count=1` 仍为原值，未 Resume/Reuse prompt 提交、未新建项目）。
- 结果卡片：`flow_result_state=RESULT_LOCATED`（续作报告与 ledger 均确认）。
- 下载：**失败**。实际下载到的是 `runtime/downloads/micro_visual/20261130_100000884_0_micro_visual/Tin_dendrites_emerge_on_electrode_47474310.jpg`（692,629 B，SHA `64bd28ac…319c6e3`）——**不是本 Job 的微观胶束视频**，而是页面上另一个历史/不同结果的图片。MP4 门禁正确拒绝：`download is not a completed MP4`。未获得本 Job 的 MP4，无宽高/时长/音视频/帧数可核。
- `download_state=DOWNLOAD_FAILED`、`failure_stage=DOWNLOAD`、`workflow_error="download is not a completed MP4"`（未写入 `flow_platform_error`），ledger 新增第 2 行（SHA 见证据）记录该失败。
- 上传 / Save：**0 / 0**；草稿回读无、`draft_title=null`、`verified_draft=null`；**未发布**（`automatic_publication=false`）。
- 最终 state：`DOWNLOAD_FAILED`、`success=false`、`exit_code=2`、state run_id `mv-cont-20261130222636-73bacf92`。

## 5. 根因与最小建议

续作的结果定位逻辑未能把 frozen prompt 唯一绑定到本 Job 的视频结果：页面存在多个结果卡片（其中另一个可见标题为 `Tin dendrites emerge on electrode`），续作下载了那个历史结果的 JPG，随后被 MP4 校验 fail-closed 拒绝。**防呆生效**：没有把错误结果当作成功、没有 Generate、没有上传/发布。属结果定位/下载匹配缺陷，不是分辨率菜单适配缺陷（本轮未出现 `Original size` 不匹配错误）。本 Agent 未改代码/配置。最小建议：让续作严格用 frozen prompt / event 绑定唯一结果卡片，并在下载前校验媒体类型/来源（JPG/不同标题直接拒绝且不产生下载记录）。

## 6. 停止与未变更声明

只运行一次续作命令；失败后立即停止，不再 Generate/下载/Save/续作/BAT。未修改 PR #12 源码/测试/BAT/配置/selector/prompt/门禁/台账或状态逻辑，未 stage/commit/push 私有配置，未合并 PR，未关闭/重启浏览器或代理，未修改/删除草稿。原始工作区 37 项不变。报告与证据仅写入独立诊断分支；不含账号 ID、Cookie、Token、session secrets、Profile 内容或私有配置文件。

报告正文（不含本行）SHA-256: `d23e3ccf4d67911ceb3e1979a0d52e2a7d10efa1a29f43344667a0fb2753d850`
