# 本地完整源码同步与同步后版本全量代码审查

任务编号：**LOCAL-SOURCE-SYNC-AND-FULL-AUDIT-20261129**

## 总判定
- **SOURCE_SYNC = COMPLETE**：34 个 eligible 本地源码/测试/配置/Prompt/规格文件全部进入独立同步分支，无未解决源码冲突；PR #8 后续 38 个提交未被覆盖。
- **代码审查结论：共 12 个已证实缺陷**——1 个 BLOCKER（开箱即被身份配置阻断）、3 个 HIGH（Flow 页面就绪竞态、预点击失败导致 Job 永久卡死、标题长度门禁晚于 Flow 扣费）、6 个 MEDIUM、2 个 LOW；详见第 6 节。另有若干设计风险与证据不足项，单列不计入已证实缺陷。
- 原始工作区完全未变；未运行任何 BAT/生产入口/浏览器/Generate/上传/发布；未修改 PR #8 原分支、未合并 PR。

---

## 1. 实时基线（重新核实，非历史假设）

| 项 | 本地实测 | 说明 |
|---|---|---|
| 原始工作区 HEAD | `cb60536ea2b6afc29a861f58ce5e17ad4fef2487` | 与历史基线一致 |
| 原始工作区分支 | `unified-micro-visual-bat-20261128` | 一致 |
| `git status` 项数 | **37** | 3 tracked modified + 34 untracked，与历史基线一致 |
| PR #8 HEAD | `681446f331e9a17649d40a53696057cf08a08308` | 与评论基线一致，state=open |
| 本地 HEAD 与 PR HEAD | 本地为祖先，PR 后续 38 提交 | 三方合并必要 |
| 原始工作区最终状态 | HEAD/branch/status **37** 完全不变 | 见第 7 节 |

同步分支：`sync/local-source-reconciled-20261129`，父基线 = PR HEAD `681446f…`，最终 commit `733c5d095660e0fa0eb67e90f182c38f1f9ff4aa`（已推送）。

## 2. 完整盘点与排除

只读执行 `git status --porcelain=v2 --untracked-files=all`、`git diff HEAD`、`git diff --cached`、`git ls-files`、`git status --ignored`，并对全部 608 个非运行目录文件计算 SHA-256。分类结果：

| 类别 | 数量 | 处理 |
|---|---|---|
| eligible-source（`src/**/*.py`） | 13 | 全部纳入 |
| eligible-test（`tests/**`） | 17 | 全部纳入（其中 1 个做了账号 ID 脱敏） |
| eligible-prompt（`.opencode/agents/*.md`） | 2 | exact-copy |
| eligible-config（`config/micro_visual.json`） | 1 | 三方合并 |
| eligible-spec（`docs/LITERATURE_MICRO_VISUAL_V3.0.2.md`） | 1 | 保留 PR 更新版 |
| excluded-private（`config/channels_upload.json`） | 1 | 排除：含真实 `account_id`/本机账号配置 |
| excluded-generated-report（`docs/reports/*`） | 21 | 排除：生成的运行报告/冻结产物，多含本机路径与账号信息 |
| excluded-runtime-data（`source.mp4`） | 1 | 排除：二进制视频产物 |
| 其它 ignored（`.venv/`、`assets/`、`runtime/`、`data/`、`outputs/`、`config/tools.local.json`、`private/` 等） | — | 排除：运行数据/私密数据/缓存 |

`git status --ignored` 确认 ignored 项均为运行环境/产物（`.venv/`、`assets/`、`config/tools.local.json`、`outputs/*` 等），没有遗漏的 ignored 源码。逐文件分类、SHA-256、处理方式见 `SOURCE_SYNC_MANIFEST.json`（619 条，含显式排除路径）。

**隐私检查**：对纳入的 34 个文件做高置信度密钥扫描（`sph...` 账号 ID、邮箱、Cookie、Bearer）。唯一命中为 `tests/test_micro_visual_identity_preflight.py` 中的真实账号 ID 常量，已在同步副本中替换为 `TEST_ACCOUNT_ID_REDACTED`（测试语义不变，仍作同一 fixture 字符串）。同步后重扫：`SECRET_ISSUES=[]`。远端 `config/channels_upload.json` 与 PR HEAD 版本逐字节一致，**不是**本地私密版本。

## 3. 三方同步方法（保留 PR 38 提交）

- 以 PR HEAD `681446f…` 为 ours，本地 HEAD `cb60536…` 对应 blob 为 base，本地工作文件为 theirs，使用 `git merge-file` 做逐文件三方合并。
- 本地未跟踪但 PR 已新增同路径的文件：以 PR 首次引入该路径的 commit 内容为 base，再三方比较。
- 结果统计（34 eligible）：
  - `exact-copy` **14**（PR 无同路径文件）
  - `already-present-and-up-to-date` **14**（PR 已含本地内容）
  - `three-way-merged` **1**（`config/micro_visual.json`：PR 新增 `minimize_window=true` 与本地新增 `job_id_suffix`/article/uploader 路径键取并集，无键冲突）
  - `pr-newer-preserved` **4**（PR 为本地严格超集或更新版：`docs/LITERATURE_MICRO_VISUAL_V3.0.2.md` 的 CLI 名改为统一入口；`channels_uploader.py` 增加 `--start-minimized`；`micro_visual_upload_adapter.py`、`tests/test_micro_visual_upload_adapter.py` 含更新的保存就绪契约与新增回归用例）
  - `eligible-test-redacted` **1**
- **未发生语义冲突**：最初 `git merge-file` 报 6 个冲突，逐文件 diff 后确认 5 个是 PR 严格超集/更新、1 个是纯机械并集，均已按证据解决，未丢弃任何一侧修改。
- 同步分支只提交源码类文件（commit 含 16 个有实质差异的文件：1 合并配置 + 14 新增源码/测试 + 1 脱敏测试），其余 18 个文件因 PR 已包含而入库无差异；未把运行数据/报告混入同步 commit。

## 4. 远端独立复核（机器可核验）

- 从远端 `origin/sync/local-source-reconciled-20261129` 显式 refspec fetch 到全新 detached worktree `sync-remote-verify-20261129`，HEAD `733c5d095660e0fa0eb67e90f182c38f1f9ff4aa`，status=0，与本地同步 commit 一致。
- 依据本地只读采集的 manifest 独立校验远端：34 个 eligible 文件全部存在；28 个与本地源码逐字节（CRLF/LF 归一后）一致；6 个按上述记载的合并/PR 更新/脱敏处理有意不同；`docs/reports/` 0 个；本地私密 `config/channels_upload.json` 未被上传（远端版本 = PR 版本）。
- `SOURCE_SYNC_MANIFEST.json` 记录每项的本地 HEAD、本地 SHA、PR 初始/当前 blob、最终 blob/SHA、处理方式、完成状态与排除理由。

## 5. 同步后版本的静态检查与安全测试

- 导入路径证明：`PYTHONPATH=<remote worktree>\src`，`wechat_video.__file__`/`wechat_video.cli.__file__` 均指向 `sync-remote-verify-20261129\src\wechat_video\...`。
- `compileall -q src/wechat_video`：exit 0。
- 定向 7 文件回归：`57 collected / 57 passed / 0 failed，exit 0`。首次在缺少 `.venv` 的验证 worktree 中出现 1 项 `FileNotFoundError`（测试用 `root/.venv/Scripts/python.exe`），加入只读 junction 后复跑全绿；该失败为验证环境 artifact，非源码缺陷。
- 额外运行 `tests/test_micro_visual_status_and_lifecycle.py`：`test_bat_uses_business_state_not_exit_code` 失败（`assert "read_state_message" in text`，BAT 实际调用 `wechat_video.micro_visual_status_readback`）。该失败为已证实陈旧测试断言，记为第 6 节 C8；它不在上述 7 文件定向集内，故未影响 57/57 结论。
- 未运行 BAT / 生产 CLI run 子命令 / 浏览器 / 网络 / 真实数据测试。

## 6. 全量代码审查：已证实缺陷

> 审查对象为同步分支远端版本 `733c5d0`，不是原始工作区或旧 PR checkout。每条含严重等级、位置、触发、调用链、证据、业务后果、最小修复方向、旧流程影响、测试缺口。

### A. BLOCKER

**A1 — 开箱即被账号身份配置阻断（无 `account_id`）**
- 位置：`micro_visual_upload_adapter.py:45,55-57`；`config/channels_upload.json`（同步版本无 `account_id`）；`micro_visual_pipeline.py:388-419`。
- 触发：任何使用已提交配置的真实运行。
- 调用链：`run_literature_micro_visual()` → `verify_uploader_identity()` → `config.get("account_id")` 为空 → 返回 `verified=False, reason=account_identity_not_configured` → pipeline 写 `BLOCKED_UPLOADER_IDENTITY` 并返回，早于 Flow 扣费。
- 证据：`expected_id = str(config.get("account_id") or "").strip()`；`if not expected_name or not expected_id: return {...}`；同步配置 keys 不含 `account_id`（已实测）。
- 后果：微视觉 Flow→草稿功能开箱不可用；fail-closed 不会错投账号。这也解释了此前真实运行中反复出现的身份预检失败。
- 修复：为账号专用配置提供 `account_id` 或有明确优先级的本地 override；保留“名称+ID 双匹配”门禁。
- 旧流程影响：无（旧上传器不读 `account_id`）。
- 测试缺口：`test_micro_visual_identity_preflight.py` 只断言 fail-closed，未证明生产配置必然缺 ID。

### B. HIGH

**B1 — Flow 项目页 DOM 就绪竞态：一次性查询发生在等待之前**
- 位置：`micro_visual_browser.py:321-375`（尤其 `:342-346` evaluate 项目链接、`:370` `_new_project_action`、`:280-298` `_wait_for_prompt`）。
- 触发：复用已打开的 Flow 浏览器（CDP 已连）时，首页/项目列表 DOM 尚未渲染完成或两个 Flow 标签页中存在未就绪页。
- 调用链：`FlowBrowserController.__enter__` → `pages=context.pages`（可多个）→ 未等待 DOM 就绪即 `evaluate` 查 `/project/` 链接 → 无链接则 `_new_project_action()` 一次性 `get_by_role/get_by_text` → 找不到 → 抛 `MicroVisualBrowserError("Flow home is open but no unique visible '+ New project' action was found; visible_text_entries=[]")`，发生在 Generate 之前。
- 已证实证据：第五次真实运行正是该异常（`url=https://flow.google.com/`、`visible_text_entries=[]`）；事后 CDP DOM 显示同一 URL 下存在 `button` 文本含 “New project”（无 aria-label）及 `a[aria-label="Open project"][href^="/project/"]`。说明失败瞬间查询早于 DOM 可用。
- 后果：整条真实链路无法进入项目编辑器，无法到达 Flow prompt/Generate；这是当前端到端失败的直接技术原因。
- 修复：在复用已有页面后先等待 DOM 就绪（轮询到出现 project 链接或 New project 控件，超时再失败），并在多个 Flow 页面中选择含有效控件的页；`_new_project_action` 已有按 role/文本定位，无需再加 aria-label 依赖。
- 旧流程影响：只影响新统一入口的 Flow 导航；不改变已成功旧流程的保存逻辑。
- 测试缺口：`tests/test_micro_visual_browser.py` 的替身页面同步返回控件（`_FlowHomePage.expose_new_project`），没有“延迟渲染 DOM”场景。

**B2 — 保存前失败会把 micro-visual Job 永久卡死**
- 位置：`micro_visual_upload_adapter.py:580-581,626-627,493-512`；`channels_uploader.py:4397-4399,4477-4484,3591-3597`。
- 触发：在写入 `UPLOADING`（`save_click_count=0`）之后、唯一保存点击之前的任何异常（保存按钮就绪失败、B4 的 class 误判、`_verify_browser_mouse_target` 失败等）。
- 调用链：`upload_micro_visual_run()` 写 `UPLOADING` → helper 抛错 → 宽泛 `except` 抛 `MicroVisualUploadError(FAILED_DRAFT_SAVE)` 但未落终态 → 重试时 `_resolve_upload_job_identity()` 见 `UPLOADING` 抛 `UploadUnknownError`；`reconcile_upload()` 需要从未写入的 `pre_upload_snapshot`；`record_manual_review()` 要求 `UPLOAD_UNKNOWN` 且 `save_click_count==1`，三条恢复路径全部拒绝。
- 证据：adapter 中 `job["state"]="UPLOADING"; cu._save_job(...)`；`except Exception as exc: raise MicroVisualUploadError(FAILED_DRAFT_SAVE, ...)`；job 无 `pre_upload_snapshot`；`raise UploadUnknownError("No pre-upload draft snapshot is stored; manual inspection is required.")`。
- 后果：一次无害的就绪拒绝就使源 Job 永久不可自动恢复，需人工改 JSON；即使 `save_click_count==0` 也无法重试。
- 修复：仿照旧 `upload_run_to_channels()`（`:4240-4243`），点击前失败落 `FAILED_BEFORE_SAVE`/`FAILED_PRE_SAVE` 并保存 `pre_upload_snapshot`，允许 `_safe_failed_before_upload()` 清理。
- 旧流程影响：无（旧路径已如此处理）。
- 测试缺口：`test_micro_visual_upload_adapter.py:422-438` 只验证异常，不验证落盘 Job 可恢复。

**B3 — HIGH — 完整新任务在校验草稿标题之前已提交 Flow 并扣费，标题超长则整轮假失败**
- 位置：`config/micro_visual.json:8`（`stop_before_flow_submit=true`）；`micro_visual_unified.py:518-526`（new 模式强制改 False）；`micro_visual_pipeline.py:245-276`（无长度校验）、`:359`（stop 分支被跳过）、`:434` 提交、`:467` 带原始 evidence 上传；`micro_visual_upload_adapter.py:414-426` 硬校验 `6 <= len(title) <= 16`；对照 `micro_visual_continuation.py:119-130` 有 `channels_title` 兜底。
- 触发：classifier 返回 `new`，且 `select_sentence()` 选出的句子长度不在 6–16；`draft_title_override` 全仓无写入方（只有 `pipeline.py:245` 读取）。
- 调用链：BAT → `cli.py:454 run_unified` → `full_load()` 关闭 stop → pipeline 提交 Flow（扣费）→ `:467 upload_micro_visual_run` → adapter 长度门禁抛 `BLOCKED_DRAFT_UPLOAD_ADAPTER` → pipeline 写 `flow_submitted=true, draft_state=BLOCKED_DRAFT_UPLOAD_ADAPTER` → 报告失败。
- 证据：`cfg["stop_before_flow_submit"] = False`；`if not 6 <= len(title) <= 16: raise ...`；continuation 中 `if not 6 <= len(draft_title) <= 16: ... channels_title fallback`；`micro_visual_summary_source.py:163-204` 评分反而偏好 12–28 汉字、平局偏长。
- 后果：Flow 生成成功但报告失败、无草稿、积分已消耗；下一次统一运行又因合法 event 把该 Job 判为 resumable 并经 continuation 兜底自愈，操作员看到假失败并手动重试时可能产生重复草稿。
- 修复：在 `:434` 提交前用与 continuation 相同的规则解析并校验 6–16 字标题（优先选中句，否则 `channels_title`），无合法标题则在扣费前 fail-closed，并把归一化标题传入 `:467` 的 evidence。
- 旧流程影响：无（旧直接 CLI 路径 stop_before_flow=true，continuation 已处理标题）。
- 测试缺口：`test_micro_visual_summary_and_cli.py:274-292` 的 upload fake 绕过真实标题门禁；`test_micro_visual_unified_integration.py:29` 只测 resume 路径兜底，无“真实长句走完整 new-run”用例。

### C. MEDIUM / LOW

**C1 (MEDIUM) — `account_id` 身份证据未绑定官方域名**：`micro_visual_upload_adapter.py:86-88,111-113` 只用 URL 后缀 `/platform` 与页面文本子串判断，缺少 `urlparse` 校验 `https` + `channels.weixin.qq.com`；旧 `channels_uploader.py:686-688` 有 host 校验。条件性可利用（需重定向/伪造页）；修复：两处均校验 scheme/host；测试只有官方 URL，缺跨 host 用例。

**C2 (MEDIUM) — 保存就绪真实禁用检查是死代码**：`micro_visual_upload_adapter.py:319-343` 读 `button.get("state")`，而真实 `_draft_save_button_with_info()`（`channels_uploader.py:2088-2097`）从不返回 `state`；测试用 mock 注入该字段，形成假覆盖。后果：adapter 自称的 aria-disabled/pointer-events 门限并不生效（防御纵深仍由 `_wait_for_save_ready` 提供）。修复：让 producer 输出 `state` 或删除死检查并重写测试。

**C3 (MEDIUM) — 保存就绪的 CSS class 与“advisory”契约矛盾**：`channels_uploader.py:2299-2300,2321-2322` 的 `_wait_for_save_ready` 仍把 `disabled_class_active` 当阻断，而 `micro_visual_upload_adapter.py:334-335` 与未使用的 `_resolve_clickable_save_button`（`:2609-2612`）声称 CSS-only 仅 advisory。后果：真正 enabled 但带 `disabled` class 的按钮被误拒，并触发 B2 的卡死；相关测试互相矛盾。修复：统一契约，若 advisory 则去掉 class 阻断并同步更新 `test_micro_visual_save_ready_state.py:106-123`。

**C4 (MEDIUM) — 身份预检会话随后被重启且未复验 ID**：`micro_visual_pipeline.py:388` 预验 → `micro_visual_upload_adapter.py:468` 调用 `restart_upload_browser()`（`micro_visual_upload_browser.py:59-83`）终止并重开 uploader Edge → 上传路径 `cu._ensure_account_identity()` 只校验名称，不校验 ID。后果：会话间若账号变更，同展示名不同账号可能收到草稿。修复：在上传会话内重做双因子校验或去掉预检后的重启。

**C5 (MEDIUM) — `verified_draft.title` 未证明行内确实含标题**：`channels_uploader.py:3526-3559,4047-4052` 允许仅凭 `description_signature` 匹配行，却无条件写 `verified_draft.title=title`；adapter `:604-609` 的比较是同义反复。微视觉场景因 `description=title` 影响有限，通用路径有风险。修复：在 finalize 前要求 `title in verified[0]`；测试缺口在 `test_micro_visual_upload_adapter.py:493-510` mock 掉了 finalize。

**C6 (LOW) — 身份预检使用整页子串匹配**：`micro_visual_upload_adapter.py:86-88` 把全 frame `innerText` 拼接后查名称+ID，未像旧路径那样限定账号 UI 区域，假阳性风险。修复：复用 `_account_identity_evidence()` 并加 ID 的 DOM 定位。

**C7 (MEDIUM) — `unified_reason` 写入 state JSON 但 BAT 可见消息从不展示**
- 位置：`cli.py:467-494` 构造 `message`（只附加 quarantine/ignored/superseded 数量），未用 `result["unified_reason"]`；`:501` 却写入 JSON；`micro_visual_status_readback.py:36-40` 只打印 `[state] ... {message}`；`unified.py:441-449` 的 blocked reason 含“manual clearance”等关键信息。
- 触发：任何 unified `blocked` 或 reason 含独有可操作信息且无其它数量可拼入消息的决策。
- 后果：操作员只看到“视频上传未完成，流程已安全停止”，不知道需要人工 clearance，可能重复运行或做不安全的人工干预。
- 修复：在 `cli.py` unified 分支把 `result["unified_reason"]` 附加到 message，或在 readback 中打印。旧流程无影响；测试缺口：`test_micro_visual_status_and_lifecycle.py` 未断言 reason 进入 BAT 文本。

**C8 (LOW) — 陈旧测试断言与单 BAT readback launcher 不一致（已实测失败）**
- 位置：`tests/test_micro_visual_status_and_lifecycle.py:215` 断言 `"read_state_message" in text`；`Run_Literature_Micro_Visual.bat:37` 实际调用 `python -B -m wechat_video.micro_visual_status_readback`，全仓 BAT 无 `read_state_message`。
- 实测：同步远端版本运行该测试文件得到 `test_bat_uses_business_state_not_exit_code` 失败。
- 后果：该测试掩盖真实 BAT 回读回归；属测试缺陷而非生产实现缺陷。修复：断言 `micro_visual_status_readback` / `--state-file`。旧流程无影响。

### D. 已验证无缺陷的方面
- 单次保存点击：`_click_draft_save_by_browser_mouse_once()`（`:2772`）为唯一入口，无 DOM fallback/重试；测试覆盖。
- 无任何 Publish/Send/Schedule/发布调用；`automatic_publication=False` 贯彻全链路（全仓 grep 仅见状态字段文案，无点击发布）。
- 点击后异常落 `UPLOAD_UNKNOWN` 且 `save_click_count=1`（`:2773-2784`），fail-closed 正确。
- 重复标题阻断在选文件/点击之前（`:554-560`）。
- Flow Prompt 英文与无文字约束：`micro_visual_plan.py:32-37,86-99` 与 `micro_visual_theme.py:215-218` 均含 NO_TEXT/AUDIO/分辨率/数量；`_CJK_RE` 阻断中文；证据字段泄漏检查（`:128-140`）。
- 分类器单调 `flow_submitted=true`、quarantine 不抛出、history policy 忽略基线、latest-created_at 选择、缺时间/碰撞 fail-closed（经 57 项测试与源码核对）。

### E. 设计风险 / 证据不足（不计入已证实缺陷）
- `config/micro_visual.json` 中 upstream/evidence/uploader 使用绝对路径 `E:\Agent\WeChat\...`，会让 relocated worktree 的发现证据与 processed-ID/dedup 状态分离，存在重复处理风险；但 `test_micro_visual_env_isolation.py:44-58` 明确认可外部绝对路径，属有意设计，生产根下无缺陷。
- `_job_dirs` 排除需同时具备三个报告标记；若真实 Job 目录带拷贝的不匹配 plan 且恰有三个标记会被静默丢弃——未发现此类目录，证据不足。
- `run_unified()` 的 `complete` 分支（`unified.py:509-510`）不可达（`classify_jobs` 从不返回 `action="complete"`），无害死代码。
- `created_at` 秒级精度 + tie fail-closed（`unified.py:420-429`）在异常时序下会阻断 BAT；正常时序风险低。
- `FLOW_SUBMISSION_UNKNOWN` 在 `micro_visual_status.py:92-95` 无显式分支，文案泛化；UX 缺口。

## 7. 未变更与停止声明
- 原始工作区 HEAD `cb60536…`、分支 `unified-micro-visual-bat-20261128`、status **37**，全程只读采集，未 add/commit/push/fetch/checkout/reset/clean/stash/merge/rebase，未覆盖/删除任何文件。
- 未运行 BAT / 生产 CLI run 子命令 / 浏览器 / Generate / 下载 / 上传 / 草稿保存 / 发布 / 积分消耗；未访问真实账号凭据或浏览器认证数据；未写真实 daily_runs/Job/ledger/runtime/部署目录。
- 同步与报告仅写入独立分支 `sync/local-source-reconciled-20261129` 与 `diagnostics/local-source-full-audit-20261129`，未 push 到 PR #8 原分支/main，未合并任何 PR。
- 本报告不含 Cookie/Token/账号 ID/浏览器个人数据；账号 ID 已在同步副本脱敏。

报告正文（不含本行）SHA-256: `8fa637f8445b6a99d0d704b1016af244114df14c43b2360757f44ea4cbaf30f1`
