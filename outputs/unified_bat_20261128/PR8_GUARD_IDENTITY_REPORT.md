# PR #8 Flow Guard 身份必填校验修复报告

## 修改内容

### `src/wechat_video/micro_visual_flow_guard.py`
- 移除宽松的 `if expected and actual and actual != expected` 校验。
- 新增 `_required()`：字段必须是非空字符串，否则抛 `FlowGuardError`。
- 新增 `_expected()`：调用方传入的 job_id / run_id / Prompt SHA 为空时同样 fail-closed。
- `validate_pending()`：强制 `status == "PENDING"`，并要求 `job_id`、`run_id`、`frozen_run_id`、`flow_prompt_sha256` 全部存在且非空；校验 `frozen_run_id == run_id`，再逐项与当前 job/run_id/Prompt SHA 完全比对。
- `validate_event()`：要求 `job_id`、`run_id`、`flow_prompt_sha256` 存在且非空并完全匹配；**不**要求 event 具备只属于 pending 的 `status` / `frozen_run_id`。
- `submission_state()`：先校验调用方身份；`new | pending | submitted`，任何损坏/缺失/不匹配均抛 `FlowGuardError`，保留现场文件，不自动清理。

### `src/wechat_video/micro_visual_flow_identity.py`
- `FlowGenerationCapture` 真实 event schema 增加 `job_id` 与 `run_id`（默认由 job 目录名与传入 run_id 得到），使生产 event 能满足必填身份校验；未复用 pending 专有字段。

### 两条提交路径
- `micro_visual_pipeline.py`：新 job 首次 Generate 前调用 `guard_before_submit(job_id=..., run_id=...)`；
- `micro_visual_continuation.py`：续作 job 首次 Generate 前调用同一 guard，并向 `flow_capture` 传入 job_id/run_id。
- 统一入口分类器 `micro_visual_unified.py` 用 `submission_state()` 判定 pending/event；异常即安全阻断，不新建 job。

## 关键文件 SHA256

```
7ae771c0523a929f522879a44dd508814826c8dfb1215b19fb7f468e9aa2d413  src/wechat_video/micro_visual_flow_guard.py
d9c23703be48a7dccec9a7bfc8024fc79cecb3ba740bad7f042e625b0a93f0f3  src/wechat_video/micro_visual_flow_identity.py
273136bff593c57196506895a53892c69053aca658926155bf661ec75fcd18a3  src/wechat_video/micro_visual_pipeline.py
cbb2cd57b995046eba48f4db82dcb282e4f8a56fe5d5f54a11e7f5fa77def6f2  src/wechat_video/micro_visual_continuation.py
09b31814be4b25ef9b02c376177110c921118fc230358ae93159f2a139452e9c  config/micro_visual.json (未改)
```

## 测试

命令：
```
.venv\Scripts\python.exe -m pytest -q tests/test_micro_visual_guard_identity.py tests/test_micro_visual_flow_guard.py tests/test_micro_visual_identity_ledger.py tests/test_micro_visual_pipeline_pending.py tests/test_micro_visual_unified.py tests/test_micro_visual_unified_integration.py tests/test_micro_visual_continuation.py tests/test_micro_visual_finalize.py
```

结果：**53 passed / 0 failed**。

新增 `test_micro_visual_guard_identity.py` 连接真实分类器与真实续作代码，参数化覆盖：
- pending 缺 job_id / job_id 空 / 缺 run_id / run_id 空 / 缺 frozen_run_id / frozen 与 run_id 不一致 / 缺 Prompt SHA / status 非 PENDING；
- event 缺或空的 job_id/run_id/Prompt SHA，及三项各自不匹配；
- pending/event 相互矛盾；
- 所有异常场景断言 Flow Generate 调用次数为 **0**，且没有上传；
- 有效 pending + 有效 event 仍识别为已提交并安全续作，Generate 调用 0 次。

同时确认新任务路径（`pipeline_pending` 测试）和续作路径（`continuation` / guard identity 测试）都经过同一 `guard_before_submit()`。

本轮未运行真实 BAT、未触发 Flow Generate、未消耗积分、未操作视频号、未修改配置或既有草稿。
