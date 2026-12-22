# frp 与 gost 穿透代理（R-TOOL-11）

- 适用系统与版本：Linux；实测 frp 0.65.0（`frps`/`frpc` 二进制放 `work/redteam/lab-20261230/`，未入 git）、gost 2.12.0（`/tmp/lab10/bin/gost`）。
- 前提：两端能互通；frp 服务端与客户端 token 一致；gost 认证口令含 URL 特殊字符时要 URL 编码或换简单口令。
- 占位符：`<HOST>`、`<PORT>`、`<TOKEN>`、`<TARGET_PORT>`、`<REMOTE_PORT>`、`<USER>`、`<PASSWORD>`。
- 证据状态：靶场实测（`work/redteam/lab-20261230/raw/run7.txt`、`run7b.txt`）。

## frps / frpc

```toml
# frps.toml 服务端
bindPort = 17000
auth.method = "token"
auth.token = "<TOKEN>"
webServer.addr = "127.0.0.1"
webServer.port = 17500
webServer.user = "admin"
webServer.password = "<ADMIN_PASSWORD>"
```

```toml
# frpc.toml 客户端：把本地 127.0.0.1:<TARGET_PORT> 映射到服务端 <REMOTE_PORT>
serverAddr = "<HOST>"
serverPort = 17000
auth.method = "token"
auth.token = "<TOKEN>"
[[proxies]]
name = "lab-http"
type = "tcp"
localIP = "127.0.0.1"
localPort = <TARGET_PORT>
remotePort = <REMOTE_PORT>
```

```bash
frps -c frps.toml &
frpc -c frpc.toml &
curl -s -o /dev/null -w '%{http_code}\n' http://<HOST>:<REMOTE_PORT>/api
# frps 内置管理 API 可查客户端数
curl -s -u admin:<ADMIN_PASSWORD> http://127.0.0.1:17500/api/serverinfo
```

实测（`run7.txt` 20–36 行）：`frp_http=200`；frpc 日志 `proxy added: [lab-http]`、`[lab-http] start proxy success`；`/api/serverinfo` 返回 JSON 含 `"bindPort":17000`、`"clientCounts":1`。token 错配时 frpc 日志 `[E] ... token in login doesn't match token from configuration` 并退出（`loginFailExit` 默认开启）。

## gost

```bash
# HTTP 代理 / SOCKS5 / TCP 转发 三种监听
gost -L http://127.0.0.1:<PORT>
gost -L socks5://127.0.0.1:<PORT>
gost -L tcp://127.0.0.1:<LOCAL_PORT>/127.0.0.1:<TARGET_PORT>
# 带认证的 HTTP 代理：地址里写 user:pass@
gost -L http://<USER>:<PASSWORD>@127.0.0.1:<PORT>
# 验证：无认证得到 407；带正确口令 200；错误口令 407
curl -s -o /dev/null -w '%{http_code}\n' -x http://127.0.0.1:<PORT> http://127.0.0.1:<TARGET_PORT>/api
```

实测（`run7.txt` 1–15、`run7b.txt` 1–11 行）：`gost_http=200`、`gost_socks=200`、`gost_tcp=200`；日志 `[http] 127.0.0.1:34780 -> http://127.0.0.1:18081 -> 127.0.0.1:18080`。口令若含 `{`/`@` 等字符会报 `parse "...": net/url: invalid userinfo`，换成 `-D` 调试可看 `-L http://label:pass@...` 的实际解析。

## 失败输出与下一分支

- frpc `login to the server failed: token in login doesn't match` → 核对两端 `auth.token`。
- gost `invalid userinfo` → 口令换为不含 URL 保留字符的值，或在配置里写认证字段。
- 本地端口占用 `address already in use` → `ss -lntp` 查占用者。

## 对应检测观测

- 固定高端口上的持久出站连接；frp 的 `webServer` 管理端口与默认 17000/7000 端口段；gost 日志中的转发三元组。

## 来源与许可

- frp 0.65.0（fatedier），Apache-2.0；gost 2.12.0（ginuerzh），MIT；原始输出 `work/redteam/lab-20261230/raw/run7.txt`、`run7b.txt`。
