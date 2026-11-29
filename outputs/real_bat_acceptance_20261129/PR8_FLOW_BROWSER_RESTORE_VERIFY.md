# Flow 专用浏览器恢复与页面可达性验证（只读，非生产）

任务性质：仅恢复并验证 Flow 专用浏览器，**不是生产重试授权**。用户已明确同意本次操作。

## 结论摘要（对应评论的五个问题）

1. **是否重启了 Flow 专用浏览器？** 是。仅终止并重建了 Agent 创建的专用实例（PID 9656 → 新 PID 22452，CDP 12050 → 13640）；未动其他浏览器。
2. **主页和 `/flow` 分别是否能打开？** 均能。`https://labs.google/` → HTTP 200；`https://labs.google/flow` → HTTP 200 并重定向到 `https://flow.google.com/`，页面标题正常，无异常。
3. **失败发生在哪一步、具体错误？** 本轮验证无失败。此前失败为：第二次调用 `BrowserType.connect_over_cdp: Timeout 15000ms exceeded`（旧 CDP 9621）；第三次调用 `Page.goto: net::ERR_CONNECTION_CLOSED at https://labs.google/flow`（重建后 CDP 12050）。本轮在仅重启专用实例、未改网络/代理的前提下两个 URL 均加载成功，说明此前失败与专用浏览器会话状态相关。
4. **上传器 Edge 和代理是否保持原样？** 是。uploader Edge PID 20220 / CDP 8523、代理 `sspnetCore.exe` PID 14072 均存活且未被修改；其配置与进程状态未触碰。
5. **是否触发任何 Generate/生产/上传动作？** 否。没有第四次生产调用，没有 BAT/CLI 生产入口、没有登录/扫码、没有点击 Generate、没有素材选择/提交、没有下载/上传/保存草稿/发布。

---

## 1. 只读盘点（基线）

- 采集时间：UTC `2026-11-29T11:22:58Z` / 本地 `2026-11-29T19:22:58+08:00`；时区 **中国标准时间（UTC+08:00）**。
- Flow 会话文件记录：`edge_pid=9656`、`remote_debugging_port=12050`、`user_data_dir=C:\Users\Administrator\AppData\Local\Temp\opencode\micro-visual-phase1\runtime\browser\Edge_Flow_Profile`。
- PID 9656：存在，`msedge.exe`，父 PID 23380，命令行中 `user_data_dir` 与上述专用 profile 一致，`--remote-debugging-port=12050`，**无** `--proxy-server` 参数；CDP 12050 返回 `Edg/158.0.4370.45`（可用）。
- uploader Edge PID 20220：存在，`msedge.exe`，`user_data_dir=E:\Agent\WeChat\Video\runtime\edge-profile`，`--remote-debugging-port=8523`，CDP 可用。
- 代理 `sspnetCore.exe` PID 14072：存在。
- 归属判定：PID 9656 的 profile 与调试端口与 Agent 此前创建的专用实例完全一致，且不是用户正在使用的浏览器（用户浏览器 profile 不同）。满足"归属明确"条件。

## 2. 执行的唯一恢复动作

1. 再次只读确认 PID 9656 的 `user_data_dir` 与 12050 端口后，**仅按精确 PID** 终止该进程（`Stop-Process -Id 9656`），未按进程名批量结束。
2. 终止后该 profile 的进程列表为空（`[]`），确认专用实例已完全退出。
3. 用 PR HEAD 代码调用 `ensure_flow_session()`，以同一 profile 重新创建专用实例：
   - 新 PID **22452**，新 CDP 端口 **13640**，profile 同上，headed，无 `--proxy-server` 参数（使用系统默认代理，未改）。
   - CDP 13640 返回 `Edg/158.0.4370.45`，可用。
4. 未重启/修改代理、DNS、网卡、系统代理或浏览器代理配置；未动 uploader Edge PID 20220 或用户浏览器。

## 3. 页面可达性验证（仅 goto + 读取标题/URL/状态）

通过 CDP 连接新专用实例，仅执行 `page.goto()`、`page.url`、`page.title()`、`resp.status`，随后关闭页面；**未调用 `browser.close()`，专用浏览器保持运行**。

| 顺序 | 请求 URL | 结果 | HTTP | 最终 URL | 页面标题 | 耗时 | 异常 |
|---|---|---|---|---|---|---|---|
| 1 | `https://labs.google/` | 成功 | 200 | `https://labs.google/` | `Google Labs: Google's home for AI experiments` | 0.64 s | 无 |
| 2 | `https://labs.google/flow` | 成功 | 200 | `https://flow.google.com/` | `Google Flow - AI Creative Studio for Video, Images & Custom Tools` | 4.93 s | 无 |

验证时间窗：本地 `2026-11-29T19:24:14+08:00` 至 `2026-11-29T19:24:25+08:00`。

说明：`/flow` 由服务端 302 重定向到 `https://flow.google.com/`，属于正常 Flow 工作区入口；本轮没有点击任何控件、没有登录、没有提交任务。

## 4. 失败归因（证据与边界）

- 第二次生产调用的失败点是**连接旧 CDP 会话** `ws://127.0.0.1:9621/...` 超时：该会话 PID 24452 已被上一轮清理终止，属于专用实例会话失效。
- 第三次生产调用使用重建后的 CDP 12050，CDP 可用，但 `Page.goto` 报 `ERR_CONNECTION_CLOSED`；当时的只读 curl/TLS 对照显示部分 Google 端点正常、`/flow` TLS 阶段失败。
- 本轮在**仅重启专用实例**（新 CDP 13640）、未改任何网络/代理/账号配置的条件下，`/` 与 `/flow` 均 200 成功。
- 因此：此前失败与 Flow 专用浏览器会话状态有关；本轮结果证明当前专用实例可正常打开 Flow 页面。**不据此扩展到「代理/网络无问题」的普遍结论**——上一份网络诊断的客户端侧证据仍然有效，本轮只是浏览器侧可达性验证。

## 5. 未变更确认

- 未运行 `run-micro-visual-unified`、BAT、`continue-micro-visual` 或任何生产入口；**没有第四次生产调用**。
- 未登录/扫码；未点击 Generate；未选择素材；未提交任务；未下载视频；未上传微信；未保存草稿；未发布或调度。
- 未重启/修改代理核心、DNS、TUN/Fake-IP、系统代理、浏览器代理配置、网卡、路由、证书或防火墙。
- 未修改 PR 源码/测试/配置、生产目录、ledger、dedup、history policy 或任何 Job 文件。
- 最终只读复核：Flow 新 PID 22452 / CDP 13640 存活且可用；uploader PID 20220 存活；代理 PID 14072 存活；ledger SHA `52c9af93…545fd`、dedup SHA `6c5c8d71…9b129b`、policy SHA `dd0ef573…c2d94` 均与本轮开始前一致；原始工作区 HEAD `cb60536…`、status **37 项**。

报告正文（不含本行）SHA-256: `4a1f50a2d756242733316c18cab68b71dfec0eeea1fb620d02db9bb7f52c9c7e`
