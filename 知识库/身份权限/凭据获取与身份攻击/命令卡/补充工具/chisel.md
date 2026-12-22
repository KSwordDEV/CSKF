# chisel TCP/SOCKS 隧道（R-TOOL-08）

- 适用系统与版本：Linux；实测 chisel 1.13.0-0kali1（Kali Rolling 2026.3，WSL2）。
- 前提：监听端与服务端各自可用高端口；默认走 WebSocket/TLS，通过 `--auth` 可加认证。
- 占位符：`<HOST>`、`<PORT>`、`<LOCAL_PORT>`、`<REMOTE_PORT>`、`<TARGET_PORT>`、`<USER>`、`<PASSWORD>`。
- 证据状态：靶场实测（`work/redteam/lab-20261230/raw/run9.txt`、`run9b.txt`；反连写法见前批 `work/redteam/lab-20261226/raw/run6b.txt`）。

## 端口转发与 SOCKS

```bash
# 服务端：--socks5 允许客户端请求 SOCKS 代理；--port 为监听端口
chisel server --port <PORT> --socks5
# 客户端：本地 <LOCAL_PORT>:socks 开 SOCKS5；<LOCAL_PORT>:127.0.0.1:<TARGET_PORT> 做端口转发
chisel client <HOST>:<PORT> <LOCAL_PORT>:socks
chisel client <HOST>:<PORT> <LOCAL_PORT>:127.0.0.1:<TARGET_PORT>
```

实测（`run9b.txt` 8–17 行）：client 日志 `tun: proxy#127.0.0.1:11081=>socks: Listening`、`Connected (Latency 963.8µs)`，`curl --socks5 127.0.0.1:11081 http://127.0.0.1:18080/api` 得 200。旧写法 `chisel server --socks5` + 客户端只给 `socks5://` 会失败，必须用 `端口:socks` 语法。

## 认证与反向连接

```bash
# 服务端与客户端用同一组 --auth user:pass；不匹配握手失败
chisel server --port <PORT> --auth <USER>:<PASSWORD>
chisel client --auth <USER>:<PASSWORD> <HOST>:<PORT> <LOCAL_PORT>:127.0.0.1:<TARGET_PORT>
# 反向（agent 回连后由服务端发起到 agent 侧目标）：客户端配置 R: 前缀
chisel client <HOST>:<PORT> R:<LOCAL_PORT>:127.0.0.1:<TARGET_PORT>
```

实测：`run9b.txt` 18–26 行 `chisel_auth_http=200`；`run6b.txt`（lab6）`R:18086` 反连成功返回 200。注意 `--reverse` 是 server 侧选项，在 client 上报 `unknown flag: --reverse`（`run6.txt` 42–44 行）。

## 失败输出与下一分支

- client 报 `Connection refused` → 服务端没起或端口错，先 `nc -vz <HOST> <PORT>`。
- 认证失败：client 日志 `authentication failed`，核对 `--auth` 两端一致。
- 需要 HTTP 代理而不是 SOCKS → 用 [frp与gost.md](frp与gost.md) 的 gost。

## 对应检测观测

- long-lived TLS/WebSocket 到单一高端口的持久连接；chisel 默认 TLS 指纹非浏览器指纹。

## 来源与许可

- chisel 1.13.0-0kali1（jpillora），MIT；原始输出 `work/redteam/lab-20261230/raw/run9.txt`、`run9b.txt`、`run6b.txt`。
