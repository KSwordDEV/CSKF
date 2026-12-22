# frp 与 gost 穿透代理（R-TOOL-11）

- 服务：frp（frps/frpc）内网穿透与 gost 代理转发 ｜ 端口：frps 控制端口（示例 17000/tcp）、frps webServer 管理端口（示例 17500/tcp）、gost 监听 `<PORT>`、gost TCP 转发 `<LOCAL_PORT>` ｜ 动作：按配置启动 frp 服务端/客户端做端口映射，或用 gost 启动 HTTP/SOCKS5/TCP 代理转发 ｜ 工具：`frps`、`frpc`、`gost`、`curl` ｜ 适用系统与版本：Linux/Windows；frp 0.6x（核对 0.65.0 配置）、gost 2.12.x ｜ 前提：两端能互通；frp 服务端与客户端 token 一致；gost 认证口令含 URL 特殊字符时需 URL 编码或换简单口令 ｜ 占位符：`<HOST>`、`<PORT>`、`<LOCAL_PORT>`、`<TARGET_PORT>`、`<TARGET_IP>`、`<REMOTE_PORT>`、`<TOKEN>`、`<ADMIN_PASS>`、`<USER>`、`<PASS>` ｜ 证据状态：靶场实测

## frps / frpc 配置要点

`frps.toml`（服务端）关键项：`bindPort = 17000`（控制端口，示例值可改）、`auth.method = "token"`、`auth.token = "<TOKEN>"`、`webServer.addr = "127.0.0.1"`、`webServer.port = 17500`、`webServer.user = "admin"`、`webServer.password = "<ADMIN_PASS>"`。`webServer` 只绑回环，管理 API 暴露面更小。

`frpc.toml`（客户端）关键项：`serverAddr = "<HOST>"`、`serverPort = 17000`（与服务端 `bindPort` 一致）、`auth.method = "token"`、`auth.token = "<TOKEN>"`；每个映射用 `[[proxies]]` 段：`name = "app-http"`、`type = "tcp"`、`localIP = "127.0.0.1"`、`localPort = <TARGET_PORT>`、`remotePort = <REMOTE_PORT>`，把本地 `<TARGET_PORT>` 映射到服务端 `<REMOTE_PORT>`。

`frps -c frps.toml &`
条件：在可控公网/跳板主机启动 frp 服务端时使用；`-c` 指定 TOML 配置，`&` 后台运行。
作用：frps 按 `bindPort` 接受 frpc 连接并开启 webServer 管理 API；日志打印启动与 `login` 信息。
`frpc -c frpc.toml &`
条件：在目标侧启动 frp 客户端把内网端口映射到服务端时使用。
作用：`-c` 指定客户端配置；成功日志出现 `login to server success`、`proxy added: [app-http]`、`[app-http] start proxy success`。
`curl -s -o /dev/null -w '%{http_code}\n' http://<HOST>:<REMOTE_PORT>/api`
条件：从外部验证映射端口是否生效时使用。
作用：`-s` 静默、`-o /dev/null` 丢弃正文、`-w '%{http_code}'` 只打印状态码；返回 `200` 表示 `<REMOTE_PORT>` 已映射到目标服务。
`curl -s -u admin:<ADMIN_PASS> http://127.0.0.1:17500/api/serverinfo`
条件：在 frps 本机检查管理 API 与当前客户端数时使用。
作用：`-u` 传管理 HTTP Basic 凭据；返回 JSON 含 `bindPort` 与 `clientCounts`（当前连接的客户端数）；凭据错误返回 401。

## gost

`gost -L http://127.0.0.1:<PORT>`
条件：在受控主机启动本地 HTTP 代理监听 `<PORT>` 时使用（gost 2.x，`-L` 指定监听）。
作用：`-L 协议://监听地址`；作为 HTTP 代理接受请求并打印转发链路日志（`[http] ... -> ...`）。
`gost -L socks5://127.0.0.1:<PORT>`
条件：需要本地 SOCKS5 代理时使用。
作用：写法同上，协议为 `socks5`，可配合 proxychains 等使用。
`gost -L tcp://127.0.0.1:<LOCAL_PORT>/127.0.0.1:<TARGET_PORT>`
条件：需要把本地 `<LOCAL_PORT>` 的 TCP 连接转发到本机（gost 所在主机）`127.0.0.1:<TARGET_PORT>` 时使用。
作用：`tcp://监听/目标` 为纯 TCP 端口转发语法；日志显示监听与目标三元组。
`gost -L http://<USER>:<PASS>@127.0.0.1:<PORT>`
条件：HTTP 代理需要用户名口令认证时使用。
作用：把 `user:pass@` 写在监听地址前即启用认证；无凭据请求返回 `407`，正确凭据返回目标响应，错误凭据 `407`。
`curl -s -o /dev/null -w '%{http_code}\n' -x http://127.0.0.1:<PORT> http://<TARGET_IP>:<TARGET_PORT>/api`
条件：验证 HTTP 代理转发是否成功时使用；`-x` 指定代理地址。
作用：`-x` 走代理访问目标，只打印状态码；代理未启用认证时返回目标状态码（如 `200`），启用认证而请求未带凭据时得到 `407`。带凭据时把 `-x` 的值写成 `http://<USER>:<PASS>@127.0.0.1:<PORT>`。

## 预期输出与失败分支

- frpc 日志出现 `login to the server failed: token in login doesn't match token from configuration`（或等价的 token 不匹配提示）并退出：核对两端 `auth.token`；`loginFailExit` 默认开启，校验失败即退出。
- frps 管理 API 返回 `401 Unauthorized`：`-u` 的 `admin:<ADMIN_PASS>` 与配置中 `webServer.user`/`webServer.password` 不一致；未配置 `webServer` 时端口不监听。
- gost 报 `parse "...": net/url: invalid userinfo`：口令含 `{`、`@`、`:` 等 URL 保留字符，换简单口令或对字符做 URL 编码。
- 本地端口占用报 `address already in use`：用 `ss -lntp` 查占用者并换端口。
- 映射建立后访问 `<HOST>:<REMOTE_PORT>` 仍失败：确认 frps 防火墙/安全组放行该端口，以及目标侧 `localPort` 对应服务在监听。

## 对应检测观测

- 固定高端口或默认 frp 端口段（7000/17000 附近）上的持久出站连接；`frpc` 进程与配置文件中出现 `serverAddr`、`token`。
- frps 开启 `webServer` 时管理端口暴露为额外风险面（管理 API 可查客户端与代理列表）。
- gost 日志与代理链中出现目标三元组；目标侧只看到代理的源地址。

## 来源与许可

- frp 0.6x（fatedier），Apache-2.0；gost 2.12.x（ginuerzh），MIT；项目自行补写，MIT 许可。
- 卡片只保留配置要点、命令与判读，不含靶场目录与输出记录。
