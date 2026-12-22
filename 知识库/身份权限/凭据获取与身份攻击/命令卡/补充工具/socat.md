# socat 转发与中继（R-TOOL-06）

- 服务：socat TCP/UDP 转发、TLS 包装、监听执行命令与文件读写 ｜ 端口：`<PORT>`（本地监听）、`<HOST>:<TARGET_PORT>`（转发目标） ｜ 动作：TCP/UDP 端口转发、TLS 终止/包装、监听执行命令与写文件验证 ｜ 工具：`socat`、`curl` ｜ 适用系统与版本：Linux；socat 1.8.x（Kali 包 1.8.1.3） ｜ 前提：授权范围内；两端可互通，`&` 启动的进程需记录 PID 以便结束 ｜ 占位符：`<PORT>`、`<HOST>`、`<TARGET_PORT>`、`<CERT>`、`<KEY>`、`<FILE>`、`<PID>` ｜ 证据状态：靶场实测

## TCP / UDP 转发

`socat TCP-LISTEN:<PORT>,reuseaddr,fork TCP:<HOST>:<TARGET_PORT> &`
条件：需要把本地 `<PORT>` 的 TCP 连接转发到 `<HOST>:<TARGET_PORT>` 时使用；`&` 后台运行。
作用：`TCP-LISTEN` 监听、`reuseaddr` 允许地址复用、`fork` 为每个连接派生子进程以支持并发；后半段是目标地址。启动后用 `echo $!` 记 PID，结束时 `kill <PID>`。
`socat UDP-LISTEN:<PORT>,reuseaddr,fork UDP:<HOST>:<TARGET_PORT> &`
条件：需要 UDP 端口转发时使用。
作用：语法与 TCP 相同；目标端口无监听时日志报 `E read(...): Connection refused`，属目标侧未提供服务。

## TLS 包装

`socat OPENSSL-LISTEN:<PORT>,reuseaddr,fork,cert=<CERT>,key=<KEY>,verify=0 TCP:<HOST>:<TARGET_PORT> &`
条件：需要把明文 HTTP/TCP 后端包装为 TLS 服务时使用；`verify=0` 表示不要求客户端证书。
作用：`OPENSSL-LISTEN` 启用 TLS 监听、`cert=`/`key=` 指定服务端证书与私钥；`verify=0` 关闭对客户端的证书校验，缺少它时无客户端证书会报 `E SSL_accept(): error:...:SSL routines::peer did not return a certificate`。
`curl -sk -o /dev/null -w '%{http_code}\n' https://<HOST>:<PORT>/api`
条件：验证 TLS 包装后的服务是否可达时使用；`-k` 跳过服务端证书校验（自签场景）。
作用：`-s` 静默、`-o /dev/null` 丢弃正文、`-w '%{http_code}'` 只打印 HTTP 状态码。返回 `200` 说明 TLS 握手与转发成功；握手失败或证书不匹配得 `000`。

## 执行命令与写文件

`socat TCP-LISTEN:<PORT>,reuseaddr,fork EXEC:'/bin/sh',pty,stderr`
条件：需要让连接对端与交互式 shell 交互时使用（仅限授权靶场，属攻击性用法）。
作用：`EXEC:` 把程序绑定到连接的标准输入输出，`pty` 分配伪终端，`stderr` 把错误输出也送回连接；用 `/bin/sh` 连接后即为交互 shell。
`socat TCP-LISTEN:<PORT>,reuseaddr,fork EXEC:/bin/cat`
条件：只需要回显连接内容（功能验证）时使用。
作用：`EXEC:/bin/cat` 不加 pty，连接发送的数据被原样回显，便于确认转发链路无误。
`socat OPEN:<FILE>,creat,append -`
条件：需要验证以追加方式向文件写入数据时使用；`-` 表示标准输入/输出。
作用：`OPEN:` 打开文件，`creat` 不存在则创建，`append` 追加模式；常与监听端 `EXEC:` 组合或直接用管道喂数据验证写权限与内容。

## 预期输出与失败分支

- `E SSL_accept(): error:...:SSL routines::peer did not return a certificate`：服务端未设 `verify=0` 且客户端未提供证书；按场景补 `verify=0` 或配置客户端证书。
- 用 `curl --cacert` 访问自签或主机名不匹配的服务得 `000`：证书校验失败；可签发匹配 `<HOST>` 的证书，靶场验证用 `-k`。
- `E read(...): Connection refused`（UDP）：目标端口无监听，先确认目标服务。
- 交互 shell 连接后立即断开或没有回显：检查 PTY 与 `stderr` 选项；仅验证连通时改用 `/bin/cat`。
- 进程结束用 `kill <PID>`；`&` 启动时用 `echo $!` 记 PID，多个监听端口注意区分。
- 目标端口或监听端口被占：报 `bind ... Address already in use`，换端口并用 `ss -lntp` 核对。

## 对应检测观测

- 进程命令行含 `socat` 与 `LISTEN`、`OPENSSL-LISTEN`、`EXEC` 等在进程审计/EDR 中直接可见。
- TLS 包装会让抓包失去明文，需看证书主题、SNI 与连接时长；新出现的监听端口可由 `ss -lntp` 发现。

## 来源与许可

- socat 1.8.x（Gerhard Rieger），GPL-2.0；项目自行补写，MIT 许可。
- 卡片只保留命令与判读，不含靶场输出记录。
