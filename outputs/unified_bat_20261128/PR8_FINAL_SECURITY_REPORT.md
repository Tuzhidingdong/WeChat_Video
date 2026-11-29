# PR #8 最后两项安全修复报告

## 问题 1：BLOCKED_UPLOADER_IDENTITY 写入主 ledger

`src/wechat_video/micro_visual_pipeline.py` 身份预检失败分支现在在写 dedup 记录之外，**同步写入主 ledger** `runtime/micro_visual_jobs.jsonl`，包含 `job_id`、`draft_state=BLOCKED_UPLOADER_IDENTITY`、`flow_submitted=false`、`run_id`、article/source 身份、Prompt SHA、原因与时间。

`src/wechat_video/micro_visual_unified.py`：`BLOCKED_UPLOADER_IDENTITY` 从人工阻塞改为**可续作**状态。下次 BAT 会识别原 job，`continue_micro_visual_run()` 每次都重新执行 uploader identity preflight；身份仍失败则停止、不 Generate；身份恢复后从 Flow 阶段继续，不重跑文章/Summary/Planner/Stage A/B。若该状态同时有 `flow_submitted=true`，校验 Flow event；合法 event 与预检状态矛盾时停止。

## 问题 2：Generate 前的持久化标记

新增公共模块 `src/wechat_video/micro_visual_flow_guard.py`：

- `guard_before_submit()` 在点击 Generate **之前**原子写入 `outputs/<job_id>/flow_submission_pending.json`，含 job_id、frozen run_id、提交 Prompt SHA、created_at、`status=PENDING`；
- `submission_state()` 统一判定 `new | pending | submitted`；
- pending 存在且 event 缺失 → **FLOW_SUBMISSION_PENDING**，明确阻塞、禁止再次 Generate、禁止新建 job；
- pending + 有效 event → 校验 job_id/run_id/Prompt SHA 后按已提交任务续作；
- event 存在但 pending 缺失（历史任务）→ 校验 event 身份，无法证明则停止；
- 任何身份/Prompt 不匹配都抛 `FlowGuardError`，统一入口转为明确阻塞。

两条提交路径都调用同一 guard：
- 新 job：`micro_visual_pipeline.run_literature_micro_visual()` 在 `deps["submit"]` 之前调用；
- 续作 job：`micro_visual_continuation.continue_micro_visual_run()` 在未提交分支的 `submit()` 之前调用。

## 状态机摘要

| 本地状态 | 行为 |
|---|---|
| pending 存在、event 缺失 | 阻塞：提交结果不确定，人工核实，不 Generate、不新 job |
| pending + event 且身份一致 | 已提交：有 final.mp4 则校验上传；否则只读定位下载；不 Generate |
| event 存在、pending 缺失 | 历史兼容：校验 event 身份后按已提交续作；否则停止 |
| 无 pending/event、STOPPED/FAILED/BLOCKED_UPLOADER_IDENTITY | 可续作，提交前先写 pending |
| DRAFT_SAVED + verified_draft | 完成，不重复上传 |
| 其他 BLOCKED_* / UPLOAD_UNKNOWN | 人工阻塞，识别但不自动重试 |

## 关键文件 SHA256

```
33c2a574924a5d9739754967b9255da4a2c8ba51f7d33571c8abb9250c3b4f18  src/wechat_video/micro_visual_pipeline.py
f86a9d9496aa9b839bced4ac5a718dbd8d1b5fb40173dbab7fa873a355f8bb7c  src/wechat_video/micro_visual_continuation.py
a9f50c20b2418e3e95fe6cbb70a89c908e796d5a920d8d6fd482ecddead59f82  src/wechat_video/micro_visual_unified.py
d2203d707bf11702cce2732ee9ff9bc54ac4a38a43cfd7d6d00de9fa6d200b23  src/wechat_video/micro_visual_flow_guard.py
09b31814be4b25ef9b02c376177110c921118fc230358ae93159f2a139452e9c  config/micro_visual.json (未改)
```

## 测试

```
.venv\Scripts\python.exe -m pytest -q tests/test_micro_visual_identity_ledger.py tests/test_micro_visual_pipeline_pending.py tests/test_micro_visual_unified.py tests/test_micro_visual_unified_integration.py tests/test_micro_visual_continuation.py tests/test_micro_visual_finalize.py tests/test_micro_visual_flow_guard.py
```

结果：**34 passed / 0 failed**。测试连接真实分类器、真实 pipeline/continuation 与共享 guard，断言 Generate 调用次数；覆盖身份阻塞 ledger、身份仍失败/恢复、Generate 抛异常后 pending 存在、pending 无 event 拦截、pending+event 续作、SHA/run_id 不匹配阻塞、新 job 与续作 job 均受 guard 保护。

未运行真实 Flow、未消耗积分、未操作视频号、未改配置或既有草稿。
