# Flow TLS 故障：代理日志关联（只读）

任务目标：用现有本地日志与只读进程/配置元数据，尽量定位 `https://labs.google/flow` 的 TLS 连接在哪一段被关闭。**没有生产重试，没有第四次调用。**

## 结论：**undetermined（无法确定）**

确切原因：**本机不存在可用的代理核心日志**。代理配置 `log-level: info` 但没有 `log-path`，核心未把日志落盘；应用目录、配置目录、AppData 与 Windows 应用程序事件日志中均找到不覆盖 17:24:40 / 17:41:44 两个时间窗的代理连接日志。因此无法把客户端侧的错误与代理侧事件关联，也无法在四种故障位置之间作出区分。

唯一仍成立的证据来自上一份只读网络报告（客户端侧）：DNS 成功、TCP 443 成功、本地 `CONNECT labs.google:443` 返回 200，之后 TLS 阶段失败。这只把故障限制在「CONNECT 成功之后」，**不能**进一步归因到代理上游、中间网络或远端边缘节点。

---

## 1. 时间与基线

- 采集时区：**China Standard Time（UTC+08:00）**。
- 本报告采集时间：UTC `2026-11-29T11:06:24Z` / 本地 `2026-11-29T19:06:24+08:00`；最终复核 UTC `2026-11-29T11:08:52Z`。
- 关联窗口（机器本地时间）：生产失败约 **17:24:40**；后续只读探测约 **17:41:44**。
- 事实基线：PR HEAD `199bfb0cddf522266d46656edb23a95ee53a1bcf`；生产报告 commit `9c30b1c758693c7401774ca37df890a60de18010`；网络诊断报告 commit `1e64319425ccd56edc7fb383ef23adc2bd8aade0`。
- Flow 浏览器 PID 9656 / CDP 12050；uploader Edge 会话独立，未触碰。

## 2. 代理进程与监听端（敏感值已脱敏）

| 项 | 值 |
|---|---|
| 进程名 / PID | `sspnetCore.exe` / **14072** |
| 可执行路径 | `D:\shaoshupai\sspnet\sspnetCore.exe`（无用户名） |
| 启动时间 | `2026-11-29T17:18:29+08:00`（早于 17:24:40 失败） |
| 父进程 | `sspnetHelperService.exe`（PID 6116，启动于 `2026-11-28T14:53:30+08:00`）；命令行含 UUID 样字段，值未输出 |
| 命令行元数据 | 长度 90；无 subscription/URL 样字段；未输出完整命令行 |
| 监听端 | `127.0.0.1:16780`（已知系统代理端口）、`127.0.0.1:7328` |
| 配置目录 | `<user>\.config\mihomo\sspnet`（用相对标签代替含用户名的绝对路径） |
| 活动 profile | `<user>\.config\mihomo\sspnet\profiles\1767161468028.yaml`，SHA-256 `b36103c49b748a7a56c08c403d79693cd5b54df94022004593f194ce650fb826`，mtime `2026-11-26T12:26:46+08:00`，两次读取哈希一致 |

配置中仅提取所需的非敏感键：`log-level: info`、`mixed-port: 7890`、`external-controller: 127.0.0.1:9090`、`dns:`；**未输出订阅 URL、UUID、凭据或完整配置**。未发现 `log-path`/`log-file` 设置。

## 3. 日志位置与覆盖状态

只读检查结果（仅列名称/时间/大小，不读敏感内容）：

| 位置 | 结果 |
|---|---|
| `<user>\.config\mihomo\sspnet` 递归（含 `profiles/`） | 无 logs 目录、无日志文件；仅 profile、GeoIP/GeoSite、ASN 数据库、`FlClash.lock` |
| `D:\shaoshupai\sspnet` 递归 `*.log` | 仅 WebView2 内置诊断日志，mtime 均为 `2026-04-10`，与两个窗口无关 |
| `<user>\AppData\Roaming\PLogs` | 仅 `20261024` 两个文件，mtime 2026-10-24，与两个窗口无关 |
| `<user>\AppData\Roaming` / `AppData\Local` 范围内 17:00 之后写入的 `*.log` | 仅 OpenCode/Antigravity/浏览器 profile 的日志；无代理核心日志 |
| Windows 应用程序事件日志（`17:15`–`17:50` 窗口，匹配 sspnet/mihomo/flclash/clash/proxy） | `NO_MATCHING_EVENTS` |
| 常见 FlClash/sspnet logs 路径 | 全部不存在 |

浏览器 profile 内的 `favorites_diagnostic.log`、`settings_diagnostic.log`、`sync_diagnostic.log` 在 17:24:28 前后有写入，但它们是 Edge UI 内部诊断日志，不含代理 CONNECT/TLS 连接事件，未读取其内容。

**判定：代理日志缺失（未落盘），非轮换、非我们清空。没有启用新日志或改变 log level。**

## 4. 两个时间窗的事件时间线（机器本地时间）

| 时间（+08:00） | 事件 | 来源 |
|---|---|---|
| 2026-11-28 14:53:30 | `sspnetHelperService.exe` 启动 | 进程元数据 |
| 2026-11-29 17:18:29 | `sspnetCore.exe` PID 14072 启动，随后监听 16780 / 7328 | 进程元数据 |
| 2026-11-29 17:24:40 左右 | 第三次生产调用失败：`Page.goto: net::ERR_CONNECTION_CLOSED at https://labs.google/flow`；未点击 Generate | 既有生产报告 |
| 2026-11-29 17:24:28 | 浏览器 profile 内部诊断日志有写入（非代理日志） | 文件 mtime |
| 2026-11-29 17:41:44 | 只读网络探测采集；DNS/TCP/CONNECT 成功、TLS 失败 | 既有网络诊断报告 |
| 2026-11-29 19:06:24 | 本任务采集进程/配置/日志状态 | 本任务 |
| 2026-11-29 19:08:52 | 最终复核：配置哈希一致、PID 14072/9656/20220 均存活、配置目录无新增日志文件 | 本任务 |

**注意：两个窗口内没有任何代理核心事件可关联。** 浏览器诊断日志的 17:24:28 早于生产失败时刻约 12 秒，但内容与代理连接无关。

## 5. 四种故障位置的证据评估

| 故障位置 | 证据 | 判定 |
|---|---|---|
| 1. 本地 Chromium/client → 本地代理 | 上一报告：`Test-NetConnection 127.0.0.1:16780` 成功；curl 显式 `--proxy http://127.0.0.1:16780` 对 `labs.google:443` 得到 `CONNECT ... 200 Connection established`。本轮 PID 14072 仍监听 16780。 | **不支持**作为故障点（至少对 curl 路径成立；Edge 侧无独立代理日志，但无相反证据） |
| 2. 代理核心在打开/处理上游连接时失败 | 无代理日志；CONNECT 200 由本地代理返回，说明它接受了 CONNECT；上游拨号是否失败无记录。 | **undetermined** |
| 3. 上游代理 / 远端网络路径 | 无代理日志、无上游事件、无连接 ID 可关联。 | **undetermined** |
| 4. 远端端点/边缘或其他中间方 | 客户端侧显示 `labs.google/` 200、`www.google.com` 204、`accounts.google.com` 302，而 `/flow` TLS 失败；但没有代理日志或边缘响应可证明关闭方。 | **undetermined** |

不能把上一报告的客户端侧现象升级为「已确认代理上游失败」或「已确认远端关闭」。

## 6. 是否还能在不改设置的前提下继续诊断

- **不能从代理侧继续**：日志未落盘，没有任何已存在的连接级记录可供关联；启用日志或提高 log level 被本任务明确禁止，本轮也未执行。
- 理论上若外部已有代理客户端界面的连接历史/内存日志可导出，可能提供连接 ID 与关闭原因；但这需要用户侧另行提供，不是本轮可读取的本地文件。
- 客户端侧的已有结论仍是唯一可用边界：故障发生在 TCP/CONNECT 成功之后的 TLS 阶段；关闭方无法区分。

## 7. 只读与未变更确认

- 未运行 `run-micro-visual-unified`、BAT、`continue-micro-visual`、Flow Generate、uploader、QR 登录、草稿保存、发布或计划任务；**没有第四次生产调用**。
- 未重试 `labs.google` 或 `/flow`；没有发起任何新的连通性探测。
- 未重启/停止/终止/重装/升级 `sspnetCore.exe`、代理应用、适配器、浏览器或服务；三个相关 PID 均存活且未改。
- 未改代理规则、模式、DNS、TUN/Fake-IP、系统代理、环境变量、防火墙、路由、证书、Edge flags、log level 或任何配置；未清日志、未轮换、未截断。
- 未触碰 uploader Edge 会话、Flow 浏览器会话、Job 文件、ledger、dedup、history policy 或用户原始工作区（仍为既有的 37 项修改）。
- profile 配置 SHA-256 前后一致 `b36103c4…b826`；未提交原始日志、原始配置或代码变更。

报告正文（不含本行）SHA-256: `50f0156bb3ef26fdac8869a7e6d8e1e898bfc492272879796a32be1b997f79b0`
