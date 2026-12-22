# chisel TCP/SOCKS 隧道（R-TOOL-08）

- 服务：chisel TCP/SOCKS 隧道 ｜ 端口：服务端监听 `<PORT>`（自定义，默认同为 TCP） ｜ 动作：建立 SOCKS5 代理、本地端口转发、认证连接与反向隧道 ｜ 工具：`chisel` ｜ 适用系统与版本：Linux/Windows；chisel 1.13.x（Kali 包 1.13.0-0kali1） ｜ 前提：监听端与客户端之间 `<HOST>:<PORT>` 可达；两端各自可用高端口；默认走 WebSocket/TLS，可用 `--auth` 加认证 ｜ 占位符：`<HOST>`、`<PORT>`、`<LOCAL_PORT>`、`<TARGET_IP>`、`<TARGET_PORT>`、`<USER>`、`<PASS>` ｜ 证据状态：靶场实测

## 端口转发与 SOCKS

`chisel server --port <PORT> --socks5`
条件：在可控主机启动 chisel 服务端并允许客户端请求 SOCKS 代理时使用。
作用：`--port` 指定监听端口；`--socks5` 允许客户端使用 `socks` 代理模式。服务端启动后打印监听地址与 `proxy#...=>socks` 相关日志。
`chisel client <HOST>:<PORT> <LOCAL_PORT>:socks`
条件：在客户端本地开一个 SOCKS5 入口、经服务端出网时使用。
作用：`<LOCAL_PORT>:socks` 让 chisel 在本地监听 `<LOCAL_PORT>` 作为 SOCKS5 代理；连接成功输出 `Connected (Latency ...)` 与 `tun: proxy#127.0.0.1:<LOCAL_PORT>=>socks: Listening`。旧写法在服务端用 `--socks5`、客户端只给 `socks5://` 会失败，必须用 `端口:socks` 语法。
`chisel client <HOST>:<PORT> <LOCAL_PORT>:<TARGET_IP>:<TARGET_PORT>`
条件：把本地 `<LOCAL_PORT>` 转发到服务端可见的 `<TARGET_IP>:<TARGET_PORT>` 时使用。
作用：`<LOCAL_PORT>:<TARGET_IP>:<TARGET_PORT>` 是本地端口到目标地址的 TCP 转发；目标地址相对服务端（能访问到目标的一侧）而言。

## 认证与反向连接

`chisel server --port <PORT> --auth <USER>:<PASS>`
条件：需要客户端认证的服务端时使用；服务端与客户端要用同一组 `--auth`。
作用：`--auth user:pass` 启用简单认证；客户端不带或带错凭据时握手失败，日志出现 `authentication failed`。
`chisel client --auth <USER>:<PASS> <HOST>:<PORT> <LOCAL_PORT>:<TARGET_IP>:<TARGET_PORT>`
条件：连接启用认证的服务端并建立本地转发时使用。
作用：`--auth` 放在服务端地址之前；认证通过后建立与无认证时相同的转发。
`chisel client <HOST>:<PORT> R:<LOCAL_PORT>:<TARGET_IP>:<TARGET_PORT>`
条件：需要反向隧道（在服务端侧监听，转发到客户端侧本地目标）时使用。
作用：`R:` 前缀表示反向转发，在服务端开 `<LOCAL_PORT>` 并转到客户端所在主机的 `<TARGET_IP>:<TARGET_PORT>`。`--reverse` 是服务端选项，写在 client 上会报 `unknown flag: --reverse`。

## 预期输出与失败分支

- 客户端报 `Connection refused`：服务端未启动或 `<HOST>:<PORT>` 写错，先 `nc -vz <HOST> <PORT>`。
- 客户端日志 `authentication failed`：核对两端 `--auth` 的用户名与口令完全一致。
- 本地端口占用：报 `bind: address already in use`，换 `<LOCAL_PORT>` 或先查占用。
- 需要 HTTP 代理而不是 SOCKS：改用 gost（见 [frp与gost.md](frp与gost.md)）。
- 反向转发未监听：确认服务端已启用 `--socks5`/对应能力且客户端 `R:` 语法正确。

## 对应检测观测

- 到单一高端口的持久 TLS/WebSocket 连接；chisel 默认 TLS 指纹非浏览器指纹。
- 进程命令行含 `chisel server`/`chisel client`，以及 `--socks5`、`R:`、`--auth` 等特征参数。

## 来源与许可

- chisel 1.13.x（jpillora），MIT；项目自行补写，MIT 许可。
- 卡片只保留命令与判读，不含靶场输出记录。
