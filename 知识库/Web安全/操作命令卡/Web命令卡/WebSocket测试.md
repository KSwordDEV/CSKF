# WebSocket 握手与 Origin 测试（R-WEB-47）

- 服务：WebSocket 端点（HTTP/1.1 Upgrade） ｜ 端口：HTTP/HTTPS 目标端口 ｜ 动作：检查缺少 Cookie 的 401、错误 Origin 的 403、正确 Origin+Cookie 的 101 升级，并用 Python 客户端发送只读消息验证双向收发 ｜ 工具：curl、Python 3、websockets 17.1、jq ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2），curl 8.x、Python 3.14、websockets 17.1；服务端为隔离测试用 WebSocket 服务 ｜ 前提：拥有授权测试账号或会话 Cookie，只在自建或授权端点验证；不发送破坏性业务消息，不将真实 Cookie 写入仓库 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<WS_PATH>`、`<ALLOWED_ORIGIN>`、`<BAD_ORIGIN>`、`<SESSION_COOKIE>`、`<WS_KEY>` ｜ 证据状态：靶场实测

## 握手拒绝与升级对照

`curl -i -sS --http1.1 -m 3 -H 'Connection: Upgrade' -H 'Upgrade: websocket' -H 'Sec-WebSocket-Version: 13' -H 'Sec-WebSocket-Key: <WS_KEY>' -H 'Origin: <ALLOWED_ORIGIN>' "http://<TARGET_IP>:<PORT><WS_PATH>"`
条件：需要先确认未携带会话 Cookie 时服务端是否要求认证；`<WS_KEY>` 使用标准 Base64 的 16 字节随机值（标准 Base64 编码的 16 字节随机值），`-m 3` 防止升级后一直等待。
作用：本地靶场返回 `HTTP/1.1 401 Unauthorized` 与响应体 `auth required`；真实目标应核对状态码、`WWW-Authenticate`/业务错误和是否直接返回 HTML 登录页。
`curl -i -sS --http1.1 -m 3 -H 'Connection: Upgrade' -H 'Upgrade: websocket' -H 'Sec-WebSocket-Version: 13' -H 'Sec-WebSocket-Key: <WS_KEY>' -H 'Origin: <BAD_ORIGIN>' -H 'Cookie: <SESSION_COOKIE>' "http://<TARGET_IP>:<PORT><WS_PATH>"`
条件：需要验证服务端是否校验 WebSocket 握手的 Origin 头，排查跨站点 WebSocket 劫持（CSWSH）时使用；携带有效测试会话，但 Origin 使用非允许源。
作用：本地靶场返回 `HTTP/1.1 403 Forbidden` 与 `origin denied`；若服务端忽略 Origin 并返回 101，应进一步用浏览器同源脚本和受害会话确认跨源连接及消息读写影响。
`curl -i -sS --http1.1 -m 3 -H 'Connection: Upgrade' -H 'Upgrade: websocket' -H 'Sec-WebSocket-Version: 13' -H 'Sec-WebSocket-Key: <WS_KEY>' -H 'Origin: <ALLOWED_ORIGIN>' -H 'Cookie: <SESSION_COOKIE>' "http://<TARGET_IP>:<PORT><WS_PATH>"`
条件：需要确认正确 Origin 与有效 Cookie 时握手是否成功升级；`<ALLOWED_ORIGIN>` 必须与目标允许源一致（包括协议、主机和端口）。
作用：本地靶场返回 `HTTP/1.1 101 Switching Protocols`、`Upgrade: websocket` 和 `Sec-WebSocket-Accept`；curl 不会自动发送 WebSocket 帧，因连接保持打开通常以超时（退出码 28）结束，这属于正常现象。

## 客户端消息收发

`python3 -c 'from websockets.sync.client import connect; ws=connect("ws://<TARGET_IP>:<PORT><WS_PATH>", origin="<ALLOWED_ORIGIN>", additional_headers={"Cookie":"<SESSION_COOKIE>"}, proxy=None, legacy=True); ws.send("ping"); print(ws.recv()); ws.send("hello"); print(ws.recv()); ws.close()'`
条件：需要在握手后发送只读测试消息并确认双向收发时使用；websockets 17.1 使用 `origin`、`additional_headers` 和 `proxy=None`，`legacy=True` 避免同步直接连接的弃用警告。
作用：本地靶场按顺序输出 `pong` 和 `echo:hello`；若出现 401/403/InvalidStatus，按握手响应体定位认证或 Origin 问题；若连接后无响应，检查路径、协议版本和代理环境。
`python3 -c 'from websockets.sync.client import connect; ws=connect("ws://<TARGET_IP>:<PORT><WS_PATH>", origin="<BAD_ORIGIN>", additional_headers={"Cookie":"<SESSION_COOKIE>"}, proxy=None, legacy=True); ws.send("ping"); print(ws.recv()); ws.close()'`
条件：需要验证错误 Origin 在客户端层面被拒绝，并与 curl 的 403 结果交叉确认时使用。
作用：本地靶场抛出 `websockets.exceptions.InvalidStatus: server rejected WebSocket connection: HTTP 403`；真实目标若连接成功并收到消息，应记录为 Origin 校验缺失的候选问题并继续核对浏览器同源策略与 Cookie 属性。

## 预期输出与失败分支

- 本地靶场已验证：无 Cookie 返回 401 `auth required`；带 Cookie 但使用错误 Origin 返回 403 `origin denied`；允许 Origin+Cookie 返回 101 并可由 Python 客户端收发 `ping`/`pong`、`hello`/`echo:hello`。curl 升级成功后因不发送帧会超时退出，不能据此认为服务端出错。
- 常见失败包括目标使用 HTTPS/WSS（改用 `wss://` 并核对 `--insecure`/证书信任）、代理环境导致 WebSocket 无法直连、缺少 `Sec-WebSocket-Key` 或版本头、Cookie 已过期、Origin 包含默认端口差异，以及服务端只允许特定子协议（`Sec-WebSocket-Protocol`）。本机未安装 websocat/wscat，未执行这两个工具的检查。
- Origin 校验缺失是否构成可利用的跨站 WebSocket 劫持，取决于浏览器发送会话 Cookie 的条件（SameSite、Secure、Domain）、服务端是否校验 Origin/CSRF 令牌以及消息接口是否存在敏感读写；需在浏览器同源模型下用授权测试账号复核。
- 本卡只做握手检查和只读消息测试；不对生产业务发送变更、订阅敏感数据或高频率消息，不长时间保持连接。

## 对应检测观测

- 反向代理与 Web 访问日志中 WebSocket 路径的 101 升级、401/403 拒绝、异常 Origin、缺失 Cookie、重复握手和升级后连接时长，可作为观测点；记录 Upgrade/Connection 头与 User-Agent。
- 应用认证日志中 WebSocket 握手失败、Origin 不匹配、会话失效、同一 Cookie 来自不同来源的并发连接，以及服务端拒绝 Upgrade 的记录。
- 浏览器侧 CSP `connect-src`、Cookie SameSite/Secure 与会话审计可用于判断防护效果；WAF 对异常 WebSocket 头和短时间重复升级请求的告警可作为辅助证据。

## 来源与许可

- 项目自行补写，MIT 许可；在 Kali GNU/Linux Rolling（WSL2）本地隔离 websockets 17.1 服务上用 curl 与 websockets Python 同步客户端实测认证、Origin 拒绝、101 升级和消息收发。
- WebSocket 协议握手与 RFC 6455 头部语义参考 RFC 文档；websockets 许可按上游项目执行。卡片不包含真实 Cookie、真实域名或生产 WebSocket 地址。
