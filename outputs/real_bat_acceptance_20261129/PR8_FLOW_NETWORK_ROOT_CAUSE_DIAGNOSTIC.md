# PR #8 Flow 网络故障只读根因诊断

任务编号：**LOCAL-PR8-FLOW-NETWORK-ROOT-CAUSE-DIAGNOSTIC-20261129**
目标：查明第三次生产调用在 `Page.goto https://labs.google/flow` 出现 `net::ERR_CONNECTION_CLOSED` 的真实故障位置。**只诊断，不生产续作。**

## 结论：故障定位在 TCP 建立之后的 TLS 握手阶段；关闭方尚无法唯一区分

证据链（见第 2/3/4 节）：
- DNS **成功**（返回 fake-ip `198.18.0.5`，来自本地 TUN 的 DNS `198.18.0.2`）；
- 到 `198.18.0.5:443` 的 **TCP 443 成功**（经 `sspnet` 接口，源 `198.18.0.1`）；
- 本机代理 `127.0.0.1:16780` **有监听且可用**，显式 CONNECT `labs.google:443` 返回 **200 Connection established**；
- 但随后 TLS 握手未完成：curl 报 `SSL/TLS connection timeout`（exit 28，无 `ALPN: server accepted`），OpenSSL SNI 报 `unexpected eof while reading`，Edge 报 `ERR_CONNECTION_CLOSED`；
- 同一主机的 `https://labs.google/` 在默认与代理两种路径下均返回 **HTTP 200**，`www.google.com`/`accounts.google.com` 正常。

按任务判定标准：属于「**TCP 成功但 TLS handshake 中被关闭 / 上游阶段关闭**」；由于没有代理日志或网络设备响应，**尚无法区分是代理上游、中间网络还是目标边缘节点关闭**。不能写成「本机网络被拦截」或「Google 封锁账号」。

采集时间：**UTC `2026-11-29T09:41:44Z`** / 本地 `2026-11-29T17:41:44+08:00`，时区 **China Standard Time**。
事实基线：PR HEAD `199bfb0cddf522266d46656edb23a95ee53a1bcf`；第三次运行报告 commit `9c30b1c758693c7401774ca37df890a60de18010`；Flow Edge PID 9656 / CDP 12050（CDP version endpoint 正常）；失败异常 `Page.goto: net::ERR_CONNECTION_CLOSED at https://labs.google/flow`，未点击 Generate。

---

## 1. 安全边界确认（全程只读）

- 未运行 `run-micro-visual-unified`、BAT、`continue-micro-visual`、Flow Generate 或任何生产入口；**没有第四次生产调用**。
- 未调用 `ensure_flow_session()`；未重建/关闭/重启 Edge；未修改或清理 Flow/Channels profile、Session、Cookie、登录态；未触碰 PID 9656 或 uploader 会话。
- 未点击 Generate、未下载、未上传、未保存草稿、未发布、未消耗积分。
- 未修改代理、PAC、DNS、Fake-IP、路由、网卡、虚拟网卡、TUN、Firewall、hosts、证书或 Edge policy；未关闭 FlClash/代理或虚拟网卡；未切换直连/代理规则；未执行 `netsh winsock reset` / `ipconfig /flushdns` / 网络重置 / 重启。
- 未修改 PR 代码、测试、配置或生产目录；所有临时输出写入 scratch 目录 `C:\Users\Administrator\AppData\Local\Temp\opencode\realrun-diag-artifacts-20261129`。
- 未收集或发布 Cookie、Token、代理认证信息、账号标识、浏览器个人数据、完整 PAC 内容或其他秘密；报告仅保留代理类型/主机/端口、DNS 结果与必要错误信息。

## 2. DNS 与 TCP 443 对照

| 项 | 结果 |
|---|---|
| `Resolve-DnsName labs.google -Type A` | `198.18.0.5`（**fake-ip 段**） |
| `Resolve-DnsName labs.google -Type AAAA` | 仅返回 SOA，无 AAAA 地址 |
| `Resolve-DnsName www.google.com -Type A`（对照） | `198.18.0.81`（fake-ip 段） |
| `accounts.google.com` A（curl 实测解析） | `198.18.0.80` |
| DNS Server（`sspnet` 接口） | `198.18.0.2`（本地 TUN/fake-ip DNS）；另有物理网卡 DNS `210.77.16.1`、`121.195.186.1`、`101.7.8.9`、`159.226.8.7`、`202.106.0.20`、`202.106.196.115` |
| `Test-NetConnection labs.google -Port 443 -InformationLevel Detailed` | `RemoteAddress=198.18.0.5`、`TcpTestSucceeded=True`、`SourceAddress=198.18.0.1`、`InterfaceAlias=sspnet` |
| 直接 `TNC 198.18.0.5 -Port 443` | `TcpTestSucceeded=True` |
| 对照 `TNC www.google.com -Port 443` / `198.18.0.81` | 均 `TcpTestSucceeded=True` |

**判定：DNS 解析成功；TCP 443 到解析地址（含 fake-ip）全部成功。**

## 3. 代理状态（脱敏）

| 项 | 结果 |
|---|---|
| WinINET `HKCU\...\Internet Settings` | `ProxyEnable=1`，`ProxyServer=127.0.0.1:16780`（本机端口），`AutoConfigURL=<unset>` |
| `netsh winhttp show proxy` | 直接访问（没有代理服务器） |
| 进程环境 `HTTP_PROXY`/`HTTPS_PROXY`/`ALL_PROXY` | 全部 `<unset>` |
| `NO_PROXY`/`no_proxy` | `<set>`（值已省略） |
| `Get-NetTCPConnection -LocalPort 16780 -State Listen` | `LocalAddress=127.0.0.1`、`OwningPID=14072`、进程名 `sspnetCore.exe` |
| `Test-NetConnection 127.0.0.1 -Port 16780` | `TcpTestSucceeded=True` |
| Flow Edge PID 9656 命令行（仅提取所需字段） | `user_data_dir=C:\Users\Administrator\AppData\Local\Temp\opencode\micro-visual-phase1\runtime\browser\Edge_Flow_Profile`；`remote_debugging_port=12050`；`--proxy-server` **absent** → 使用系统默认代理（WinINET `127.0.0.1:16780`）；`--proxy-bypass-list` absent |
| uploader Edge PID 20220 | 仍存在（未触碰） |

**判定：本机代理端口有监听、连接正常；Flow Edge 未配置显式代理参数，走系统默认代理。**

## 4. 最小 HTTPS / TLS 对照（每目标最多一次默认 + 一次现有代理）

curl 版本：`curl 8.7.1 (x86_64-pc-win32) libcurl/8.7.1 Schannel`（支持 HTTPS-proxy；`HTTP(S)_PROXY` 未设置，默认请求不读 env 代理；curl 读取了 `no_proxy`）。

| 目标 | 默认网络栈 | 经现有代理 `127.0.0.1:16780` |
|---|---|---|
| `https://labs.google/` | TCP→TLS 完成，ALPN server accepted http/1.1，**HTTP/1.1 200 OK**，`server: Google Frontend` | `CONNECT labs.google:443` → **200 Connection established**，TLS 完成，**HTTP/1.1 200 OK** |
| `https://labs.google/flow` | `Trying 198.18.0.5:443` → `Connected to labs.google (198.18.0.5) port 443` → `ALPN: curl offers http/1.1` → **`SSL/TLS connection timeout`**，curl exit 28，无 server ALPN | `CONNECT` → **200 Connection established** → `ALPN offers` → **`SSL/TLS connection timeout`**，curl exit 28 |
| `https://www.google.com/generate_204` | TCP→TLS 完成，**HTTP/1.1 204 No Content** | CONNECT 200 → TLS 完成 → **204** |
| `https://accounts.google.com/` | TCP→TLS 完成，**HTTP/1.1 302 Moved Temporarily**，`Server: GSE` | CONNECT 200 → TLS 完成 → **302** |

OpenSSL TLS SNI（已安装 `D:\Anaconda\Library\bin\openssl.exe`）：
```
openssl s_client -connect labs.google:443 -servername labs.google -brief
exit=1
error:0A000126:SSL routines:ssl3_read_n:unexpected eof while reading
```
即 **TLS 握手在读阶段被 EOF 关闭**，与 curl 的 TLS timeout 和 Edge 的 `ERR_CONNECTION_CLOSED` 一致。

原始（已脱敏）输出保留在 scratch：`netdiag_dns_tcp.txt`、`netdiag_proxy.txt`、`netdiag_process.txt`、`netdiag_curl_summary.txt`、`curl_default_*.txt`、`curl_proxy_*.txt`、`netdiag_openssl.txt`。

## 5. 定位边界与不成立的归因

**可以确定的：**
1. 不是 DNS 失败（解析到 fake-ip，且 TCP 443 连通）。
2. 不是本机代理端口无监听或代理连接失败（监听存活，CONNECT 200）。
3. 不是「TCP 443 不通」（全部成功）。
4. 不是「HTTPS 整体不可用或 Flow 应用层页面失败」——`labs.google/` 返回 200，说明同主机 HTTPS 可完成；`/flow` 失败发生在 TLS 阶段，尚未到 HTTP 应用层。
5. 与浏览器登录态、Generate、上传无关（本轮完全未触碰）。

**无法确定的（必须保留）：**
- `labs.google/` 成功而 `/flow` 失败：TLS 阶段尚看不到 HTTP 路径，不能据此断言是「路径规则拦截」；两次 `/flow` 请求都是同批次的第二个连接，也可能是连接状态/时序相关。
- CONNECT 由本地代理返回 200，但**代理上游、中间网络、目标边缘节点**哪一方在 TLS 阶段关闭连接，现有证据无法区分；未取得代理日志或网络设备响应。
- 因此准确表述为：**TCP 建立后 TLS 握手阶段连接被关闭，关闭方尚无法区分代理上游 / 中间网络 / 目标边缘节点**。不得写成「本机网络被拦截」或「Google 封锁账号」。

## 6. 下一步最小建议（未执行）

1. 若可获得代理客户端（PID 14072 对应的 `sspnetCore.exe`）的连接日志，查 `labs.google:443` 的 CONNECT 之后上游返回/关闭原因——这是区分关闭方的最小充分证据。
2. 在网络恢复后，于同一用户上下文对 `https://labs.google/flow` 做一次单发 curl（避免本轮的连发时序影响）以复核 TLS 是否仍失败。
3. 其它 Google 目标与 `labs.google/` 均正常，不建议改动代理、DNS、TUN、证书或 Edge 配置；未经授权不做任何有状态网络操作。

## 7. 状态确认

- 全程只读；没有生产调用、没有第四次调用；没有更改代理/网卡/配置/浏览器/代码。
- PID 9656（Flow Edge）与 PID 20220（uploader Edge）均未被启动、终止或修改；CDP 12050 仍健康。
- 原始工作区 37 项未提交状态、PR 源码、诊断分支既有报告均未改动。

报告正文（不含本行）SHA-256: `76c409bc6af042b2bf96dbaa9963dc31e1e2ff98c539e0aa382f82e24779890d`
