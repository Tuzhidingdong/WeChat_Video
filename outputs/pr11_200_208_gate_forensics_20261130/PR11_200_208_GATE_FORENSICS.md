# `200–208` 汉字门槛只读取证

任务：查明 PR #11 上次真实运行为何报 `Planner output has 209 Chinese Han characters; expected 200-208.`。**未修代码、未重跑 BAT/Planner、未调用模型/API、未启动浏览器/Flow/上传。** 结论：**已证实**门槛来源。

---

## 结论（先答六问）

1. **200/208 定义在哪**：`src/wechat_video/micro_visual_article_source.py:149-157` 的上下文管理器 `_production_han_bounds()`，在调用 `validate_planner_output()` 期间把 `planner_output_schema._MIN_SPOKEN_HAN/_MAX_SPOKEN_HAN` **运行时改为 200/208**，退出后恢复。文件 SHA-256 `ba18554a3698b42e94898934bdfc0cb24fbd9d596147eb2307d209bc6c45bf8d`，Git blob `0410dafde879b4313259f1673edb143a99a7b085`。
2. **实际抛错函数与调用链**：`planner_output_schema.py:237-240` `validate_planner_output()` → `_fail(...)` 抛出，经 `micro_visual_article_source.py:350-361` 包成 `planner output rejected: ...`（`BLOCKED_ARTICLE_SOURCE`）→ 统一入口写 state。证据：当次 stdout 的错误文本与该 `_fail` 模板逐字一致。
3. **当时加载的文件**：运行前预检已记录模块导入来自 `...\pr11-bat3-run-20261130\src\wechat_video\...`；本次只读 inspect 复核 `validate_planner_output.__code__.co_filename` 与 `_production_han_bounds.__wrapped__.__code__.co_filename` 均指向该 worktree 的源码，且无 shadow 拷贝。**限定**：失败进程内未单独打印 `module.__file__`，但错误文本中的 `200-208` 只能由上述运行时补丁产生（静态常量为 222/235），且全仓 grep 无第二处来源。
4. **209 的输入与口径**：Planner session `ses_dd594f86dffe9nBkBdcQ52KZUQ` 的 7 个 `speech_units[].spoken_text` 拼接，正则 `[\u3400-\u4dbf\u4e00-\u9fff]` 计数；逐 unit 为 32/27/31/28/36/26/29 = **209**。与代码同一字段、同一正则；不含 display_text、空白或标点。
5. **三个口径**：Prompt = 200–208（agent 文件 + prompt 改写）；Planner schema 默认常量 = 222–235（被上下文管理器覆盖为 200–208）；BAT 3 内容 QA = 150–360。不存在真正冲突：Planner schema 校验先失败，150–360 阶段未到达；222–235 是 BAT 2 默认，BAT 3 有意覆盖。
6. **根因分类**：**代码门禁（生产专用运行时覆盖）+ Planner 输出超预算 1 字**。不是导入污染、不是历史残留配置、不是证据不足。Prompt 与覆盖后的 schema 均为 200–208，彼此一致。

---

## 1. 取证范围与命令

- 只读检查隔离 worktree `C:\Users\Administrator\AppData\Local\Temp\opencode\pr11-bat3-run-20261130`（HEAD `f565a8b1b383ced17b9111a0ca570d1341f31f96`，状态仅本地私有配置 1 项）。
- grep 精确串 `200-208` / `expected 200`：命中 2 个文件共 4 行（见第 2 节）。
- 只读 `import/inspect`（`PYTHONDONTWRITEBYTECODE=1`，未写 pycache），检查模块 `__file__`、函数 `co_filename`、常量、`.pth`、shadow 拷贝。
- 复核当次 stdout/stderr、state JSON、ledger、Planner session 原始输出（只读 OpenCode DB `mode=ro`，仅该 session）、报告中证据文件。
- 未运行测试集、BAT、Planner、Flow；未改任何状态/ledger/session/profile/browser。

## 2. 200/208 的定义位置（精确）

`src/wechat_video/micro_visual_article_source.py`（Git blob `0410daf…b085`，文件 SHA-256 `ba18554a…bf8d`）：
```
149: @contextmanager
150: def _production_han_bounds():
151:     """Use the production 200-208 Han bounds for this third-task validation."""
152:     original = (_planner_schema._MIN_SPOKEN_HAN, _planner_schema._MAX_SPOKEN_HAN)
153:     _planner_schema._MIN_SPOKEN_HAN, _planner_schema._MAX_SPOKEN_HAN = 200, 208
154:     try:
155:         yield
156:     finally:
157:         _planner_schema._MIN_SPOKEN_HAN, _planner_schema._MAX_SPOKEN_HAN = original
```
同文件：
```
161: def _production_tts_budget():   # 把 TTS 目标也设为 200–208（:168-170）
186: def _literature_prompt(...):    # :190-192 把 prompt 中 "222-235" 替换为 "200-208"
350:     with _production_han_bounds():
351:         validated = validate(planner_result, ...)
358:     except Exception as exc:
359:         raise MicroVisualArticleSourceError(
360:             BLOCKED_ARTICLE_SOURCE, f"planner output rejected: {exc}"
```

`src/wechat_video/planner_output_schema.py`（Git blob `d91680fdfa173b8cdf88db935bdb4f108af6cfd2`，文件 SHA-256 `693a7cab96e2d79837b1db3c992c61b9caa4297698d0662c578f083c98fad271`）：
```
17: _CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
18: _MIN_SPOKEN_HAN = 222
19: _MAX_SPOKEN_HAN = 235
82: def validate_planner_output(...):
237:     spoken = "".join(unit["spoken_text"] for unit in units)
238:     han = len(_CJK_RE.findall(spoken))
239:     if not _MIN_SPOKEN_HAN <= han <= _MAX_SPOKEN_HAN:
240:         _fail(f"Planner output has {han} Chinese Han characters; expected {_MIN_SPOKEN_HAN}-{_MAX_SPOKEN_HAN}.")
```
**这解释了用户复核时的疑惑**：静态常量是 222–235，但 BAT 3 在调用校验时以上下文管理器临时覆盖为 200–208。错误文案中的 `200-208` 是在 `with` 块内按覆盖后的模块常量格式化出来的。

Prompt 侧：`.opencode/agents/micro-visual-content-planner.md:21,25` 明确写 `200-208`；`_literature_prompt()` 又把通用 prompt 中的 `222-235` 替换为 `200-208`，三者一致。

## 3. 调用链（与当次日志对应）

```
Run_Literature_Micro_Visual.bat
 → cli.py run_unified (unified_mode=new)
 → micro_visual_unified.run_unified → new_run=run_literature_micro_visual
 → micro_visual_article_source.prepare_article_summary (approx.)
 → run_planner(... prompt=_literature_prompt(...))        # stdout: [CONTENT PLANNER USAGE], tokens 25,935
 → with _production_han_bounds(): validate_planner_output(planner_result, ...)
 → validate_planner_output: han=209, bounds=(200,208) → _fail(...)
 → micro_visual_article_source.py:358-361 → MicroVisualArticleSourceError(BLOCKED_ARTICLE_SOURCE, "planner output rejected: ...")
 → unified/cli → state JSON: state=BLOCKED_ARTICLE_SOURCE, exit_code=2
```
当次 stdout 原文（证据 `pr11_bat_run_stdout.txt`）：
```
"reason": "planner output rejected: Planner output has 209 Chinese Han characters; expected 200-208.",
"state": "BLOCKED_ARTICLE_SOURCE",
```
ledger 单行：`{"job_id":"ARTICLE_SOURCE","created_at":"2026-11-30T11:08:48","draft_state":"BLOCKED_ARTICLE_SOURCE","error":"planner output rejected: Planner output has 209 Chinese Han characters; expected 200-208."}`，SHA-256 `f44ee9b749ff7574964be6c0f4f27b071ca12528f876082b27eecab2272e0e9c`。

## 4. 运行时导入解析（静态 + inspect，已限定说明）

只读 inspect 实测（本次，非失败进程内打印）：
- `wechat_video.__file__`、`wechat_video.planner_output_schema.__file__`、`wechat_video.micro_visual_article_source.__file__`、`wechat_video.micro_visual_content_summary.__file__` 均指向 `<pr11 worktree>\src\wechat_video\...`。
- `validate_planner_output.__code__.co_filename` = `<pr11 worktree>\src\wechat_video\planner_output_schema.py`，`co_firstlineno=82`；`mva.validate_planner_output` 与模块内为同一函数（`__module__=wechat_video.planner_output_schema`）。
- `_production_han_bounds.__wrapped__.__code__.co_filename` = `<pr11 worktree>\src\wechat_video\micro_visual_article_source.py`，首行 149（`@contextmanager` 包装，故直接取 `__wrapped__`）。
- 静止常量复核：`_MIN=222`、`_MAX=235`、`_CJK_RE=[\u3400-\u4dbf\u4e00-\u9fff]`。
- `.pth`：`__editable__.wechat_video_slice_a-0.1.0.pth` 一行，指向 `E:\Agent\WeChat\Video\src`（遗留部署树），但 `sys.path` 顺序中 `<pr11 worktree>\src` 位于其前（预检记录的 `IMPORT=` 亦证实），未发生遮蔽；`runtime/`、`outputs/` 下无同名模块 shadow 拷贝。

**证据等级**：模块来源为静态 inspect + 运行前预检证明；失败进程内未捕获 `module.__file__` 打印，但错误文案 `200-208` 是运行时已被覆盖的强证据，且 grep 未发现第二处可产生该文案的代码。故「门槛来自 `_production_han_bounds`」为**高置信已证实**，「失败进程逐字节加载路径」限定为**预检+静态证据支持、无进程内直接证据**。

## 5. 209 的逐 unit 复算

来源：本次 Planner session（只读 DB），7 个 `speech_units[].spoken_text`；用 `_CJK_RE` 同款正则逐条计数：

| unit | 汉字数 | spoken_text（节选） |
|---|---|---|
| U01 | 32 | 各向同性软胶束为何堆成多层？引入氯化钾，实现单层介孔聚多巴胺可控组装… |
| U02 | 27 | 纳米片横…微米，平均孔径约13纳米，厚…纳米，呈蜂窝状开放孔道… |
| U03 | 31 | 电流密度每平方厘米…毫安时，涂层锡对称电池循环超…794小时，裸锡只…37小时… |
| U04 | 28 | 原位观察中，裸锡30 min后出现明显枝晶，涂层电极始终保持致密平滑沉积… |
| U05 | 36 | 电荷屏蔽与盐析协同降低胶束亲水性，增强界面亲和力，驱动单胶束横向铺展、单层组装… |
| U06 | 26 | 计算显示，锡离子在介孔PDA纳米片上的吸附能为−6.06 eV，显著强于裸锡的−0.23 eV… |
| U07 | 29 | 核心是均化离子通量、官能团增强亲和并抑制析氢，引导均匀致密沉积… |
| **合计** | **209** | 与当次错误一致，超出上限 1 字 |

计数口径一致：同一字段（`spoken_text`，非 `display_text`）、同一 Unicode 区间、拼接后计数、空白/标点/ASCII 数字不计。证据文件 `pr11_run_evidence_out.txt`（已脱敏）。

## 6. 三口径对照与“冲突”解释

| 口径 | 范围 | 位置 | 是否实际生效 |
|---|---|---|---|
| ① Prompt 约束 | 200–208 | `.opencode/agents/micro-visual-content-planner.md:21,25`；`_literature_prompt()` :190-192 改写 | 是，随 prompt 发给 Planner |
| ② Planner schema 默认常量 | 222–235（静止）→ 200–208（BAT 3 覆盖） | `planner_output_schema.py:18-19`；`micro_visual_article_source.py:150-157` | 实际执行为 200–208（覆盖） |
| ③ BAT 3 内容 QA | 150–360 | `micro_visual_content_summary.py:165-167`（blob `af90a80c…`） | 未到达（②先失败） |

所谓 222–235 / 150–360 与 200–208 的“冲突”并不存在：222–235 是 BAT 2 通用默认，BAT 3 有意局部覆盖；150–360 是更下游的内容 QA，Planner schema 校验先失败，流程未进入该阶段。

## 7. 根因与最小建议

- **根因**：BAT 3 有意把 Planner 输出预算设为 200–208（prompt 与运行时 schema 覆盖一致），本次 Planner 产出 209 字，超上限 1 → schema 校验 fail-closed。**不是**导入污染、历史残留配置、Prompt/代码不一致或证据不足。
- **最小修复方向（本任务未实施）**：若产品接受 209，应同时调整 prompt 文本、agent 文档与 `_production_han_bounds()` 的上限（不得只改代码或只改 prompt，避免再次不一致）；若坚持 200–208，则属 Planner 约束遵循问题，应在 Planner 侧稳定控制字数或增加一次受控的确定性强修订，而不是放宽 validator。无论哪种，都不要改 `planner_output_schema.py` 的 BAT 2 默认 222–235。

## 8. 只读与未变更声明

未修代码/测试/BAT/prompt/配置/selector/validator/门禁；未运行测试集、BAT、Planner、Flow、浏览器自动化、Generate/上传/Save/发布；未清理/覆盖现场，未改 session DB、ledger、profile、浏览器进程或草稿；原始工作区仍 37 项未触碰。报告与证据仅写入独立诊断分支；敏感信息（账号 ID、路径细节、session secret）已脱敏。

报告正文（不含本行）SHA-256: `7968862455a0277e19b55b0ee885ce46c5b06dfe2d9d1e88e69e795730e2273d`
