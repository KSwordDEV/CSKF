# 多级 pivot 与出口验证（R-LAT-14）

- 服务：TCP 转发、WebSocket 隧道、SSH 跳板与 SOCKS 代理 ｜ 端口：自定义本地/远端 TCP 端口 ｜ 动作：建立单跳与多级转发、验证出口响应、关闭监听并清理隧道 ｜ 工具：`socat`、`chisel`、`ssh`、`proxychains4`、`curl`、`ss` ｜ 适用系统与版本：Kali GNU/Linux Rolling（socat 1.8.1.3、chisel 1.13.0、OpenSSH 10.6p1、proxychains4） ｜ 前提：已在授权测试环境取得至少一跳可控执行点；防火墙允许相应出入站；转发目标属于授权范围；测试后关闭监听并删除临时配置 ｜ 占位符：`<LOCAL_PORT>`、`<LOCAL_HOST>`、`<NEXT_HOST>`、`<NEXT_PORT>`、`<CHISEL_SERVER>`、`<CHISEL_PORT>`、`<JUMP_USER>`、`<JUMP_HOST>`、`<JUMP_PORT>`、`<TARGET_USER>`、`<TARGET_HOST>`、`<TARGET_PORT>`、`<PRIVATE_KEY>`、`<SOCKS_PORT>`、`<PROXY_CONF>`、`<TARGET_URL>`、`<PID>` ｜ 证据状态：靶场实测

## 单跳 TCP 转发与 WebSocket 隧道

`socat TCP-LISTEN:<LOCAL_PORT>,fork,reuseaddr TCP:<NEXT_HOST>:<NEXT_PORT>`
条件：本地可监听 `<LOCAL_PORT>`，且运行 socat 的一侧能够直连 `<NEXT_HOST>:<NEXT_PORT>` 时使用。
作用：在本机监听并把每个新连接转发到下一跳目标；`fork` 支持多连接，适合快速验证链路，不加密也不做认证。
`chisel server --port <CHISEL_PORT>`
条件：在可控跳板或攻击端启动 HTTP/WebSocket 隧道服务时使用。
作用：监听指定端口等待 chisel 客户端；启动日志给出 fingerprint 与监听地址，客户端需连接同一 `<CHISEL_PORT>`。
`chisel client <CHISEL_SERVER>:<CHISEL_PORT> <LOCAL_PORT>:<NEXT_HOST>:<NEXT_PORT>`
条件：客户端可达 chisel server，且需要把本地端口映射到隧道另一侧可见目标时使用。
作用：建立 WebSocket 隧道并在本地监听 `<LOCAL_PORT>`，把请求经服务端转发到 `<NEXT_HOST>:<NEXT_PORT>`；客户端日志出现 `Listening` 即映射建立。
`curl -s <TARGET_URL>`
条件：转发建立后用于验证应用层响应；`<TARGET_URL>` 指向刚映射的本地地址或已授权目标。
作用：通过批准的入口访问 HTTP 服务，确认返回真实内容而非只确认端口开放。

判读：本机实测 socat 与 chisel 均能把本地端口转发到隔离测试 HTTP 服务并返回相同响应；chisel 客户端日志出现 `tun: proxy#...=>...: Listening` 表示本地映射建立。socat 明文转发会暴露内网目标地址与内容，chisel 的 WebSocket 流量也可能被代理日志记录；两者都要限定监听地址与测试时长。

## SSH 本地转发、跳板与 SOCKS

`ssh -N -p <JUMP_PORT> -i <PRIVATE_KEY> -L <LOCAL_PORT>:<NEXT_HOST>:<NEXT_PORT> <JUMP_USER>@<JUMP_HOST>`
条件：持有可用认证，且跳板允许本地端口转发时使用。
作用：不执行远端命令，仅建立 `-L` 本地转发；本机监听 `<LOCAL_PORT>`，经跳板访问 `<NEXT_HOST>:<NEXT_PORT>`。
`ssh -J <JUMP_USER>@<JUMP_HOST>:<JUMP_PORT> -p <TARGET_PORT> -i <PRIVATE_KEY> <TARGET_USER>@<TARGET_HOST>`
条件：需要通过一跳 SSH 跳板再连接第二跳目标时使用；第二跳端口由 `<TARGET_PORT>` 指定。
作用：`-J` 配置 ProxyJump 先登录跳板，再由跳板连接目标；可用于确认多级可达性或执行只读检查。
`ssh -N -D <SOCKS_PORT> -p <JUMP_PORT> -i <PRIVATE_KEY> <JUMP_USER>@<JUMP_HOST>`
条件：需要动态 SOCKS 代理并允许经跳板访问多个内网地址时使用。
作用：建立 SSH 动态转发并监听 `<SOCKS_PORT>`；客户端把流量指向该 SOCKS 端口，退出 SSH 后代理失效。
`proxychains4 -q -f <PROXY_CONF> curl -s <TARGET_URL>`
条件：`<PROXY_CONF>` 已按授权测试配置 SOCKS 代理，且 `<TARGET_URL>` 属于授权目标时使用。
作用：让 curl 经代理访问目标；`-q` 减少启动横幅，返回内容与直连对照可确认 DNS 与出口路径。

判读：本机实测 `ssh -L` 与 `ssh -J` 均能经跳板访问隔离测试服务；`ssh -D` 配合 `proxychains4` 的 SOCKS 配置可访问目标并返回相同内容。`ssh -G` 可先检查客户端配置；跳板侧 `AllowTcpForwarding no` 会返回通道打开失败。ligolo-ng 的 proxy/agent 命令未在本机安装二进制，按官方文档核对，机器上可用 chisel 与 SSH 验证同等转发路径。

## 退出与清理

`jobs -l`
条件：当前 shell 仍持有后台转发或隧道任务时使用。
作用：列出后台作业及 PID，确认哪些进程属于本次授权的 socat、chisel 或 ssh 转发。
`kill <PID>`
条件：确认 `<PID>` 属于本次测试启动的转发或隧道进程时使用。
作用：终止对应进程并停止本地监听；不要对系统或其他会话进程执行。
`ss -ltnp | grep <LOCAL_PORT>`
条件：关闭后需要确认本地监听端口已经释放时使用。
作用：列出监听该端口的进程；无输出表示本次监听已关闭，仍有输出则按 PID 继续停止。
`rm -f <PROXY_CONF>`
条件：测试结束且确认代理配置仅本次创建时使用。
作用：删除包含代理地址的临时配置，避免残留凭据或内网路由信息。

判读：本机测试结束后用 `jobs -l` 找到后台 PID，终止后 `ss -ltnp` 不再显示对应监听端口；代理配置文件应只存放在受控临时目录并在测试完成后删除。清理前先记录测试证据，清理动作不要误删系统 SSH 配置。

## 预期输出与失败分支

- `Address already in use`：本地 `<LOCAL_PORT>` 被占用；先通过 `ss -ltnp` 找到占用进程，换个端口或清理本次旧进程。
- `Connection refused`/`connect failed`：下一跳未监听、防火墙拒绝或转发方向写反；从转发进程所在主机验证 `curl` 直连下一跳。
- chisel 客户端持续重连：`<CHISEL_SERVER>` 不可达、端口不匹配、代理拦截 WebSocket 或 TLS 指纹限制；检查服务端监听与客户端日志。
- `Permission denied (publickey)`：SSH 私钥或认证不被接受；确认 `<PRIVATE_KEY>` 权限为 600 与目标 `authorized_keys`。
- `channel 0: open failed: administratively prohibited`：跳板关闭 `AllowTcpForwarding`；改用其他已授权路径，不要绕过访问控制。
- `proxychains4` 超时或 curl 连接失败：`<SOCKS_PORT>` 未监听、`<PROXY_CONF>` 的代理地址错误或 DNS 解析策略不匹配；先确认 SSH `-D` 仍在运行。

## 对应检测观测

- 防火墙/VPN/NAT 日志中的新增长连接、固定周期心跳与非常规外部中继地址；chisel 默认 WebSocket 路径与客户端 User-Agent 可用于特征匹配。
- SSH 日志中的 `direct-tcpip` 通道、`-L`/`-D` 对应的本地转发请求，以及跳板上的 `AllowTcpForwarding` 限制命中。
- DNS 与出口代理日志中出现的内网域名解析、长时间 SOCKS 会话，以及主机上 `socat`/`chisel`/`ssh -L` 进程与监听端口。
- 端点侧出现临时代理配置文件、后台作业和测试后删除的痕迹；命令历史可能记录转发参数。

## 来源与许可

- 工具版本：socat 1.8.1.3、chisel 1.13.0、OpenSSH 10.6p1、proxychains4、curl（Kali GNU/Linux Rolling 本地隔离环境，2026-12-23 实测）。
- socat 手册；chisel 项目文档；OpenSSH `ssh(1)`/`sshd_config(5)`；ProxyChains 配置文档；ligolo-ng 官方仓库文档（仅作方案说明，本机未安装）。
- 许可：socat GPL-2.0，chisel MIT，OpenSSH BSD，proxychains4 GPL-2.0，ligolo-ng 按其仓库许可。
