# TCPView 与网络连接（R-WTOOL-04）

- 服务：本机 TCP/UDP 网络连接与监听端点（TCPView / tcpvcon） ｜ 端口：本机全部 TCP 监听与已建立端口（含 135、445、3389、5985、47001 等系统服务端口） ｜ 动作：导出网络连接快照，与 netstat、Get-NetTCPConnection 对照定位进程 ｜ 工具：`tcpvcon64.exe`、`netstat`、`Get-NetTCPConnection`、`Get-Process` ｜ 适用系统与版本：Windows 10/11；TCPView 4.x（核对 4.19） ｜ 前提：命令行版无需交互界面；输出缺少进程名时用管理员会话重试 ｜ 占位符：`<TOOL>`、`<OUT>`、`<PID>` ｜ 证据状态：靶场实测

## tcpvcon 导出

`& <TOOL>\tcpvcon64.exe -a -n -c | Out-File <OUT>\tcpvcon_all.txt`
条件：需要一次性的全量端点快照并落盘时使用。
作用：`-a` 显示所有端点（监听与已建立），`-n` 不做名称解析，`-c` 只输出一次快照，`Out-File` 写入文件。

## 与 netstat 对照

`netstat -ano -p tcp | Select-String LISTENING`
条件：用系统自带工具只看 TCP 监听端口及对应 PID。
作用：`-a` 显示所有连接与监听，`-n` 不解析名称，`-o` 显示 PID，`-p tcp` 限定协议；`Select-String` 过滤 `LISTENING` 行。
`netstat -ano -p tcp | Select-String ESTABLISHED`
条件：只看已建立的 TCP 连接时使用。
作用：过滤 `ESTABLISHED` 行，末列 PID 可与 `tcpvcon` 的进程名对照。
`Get-NetTCPConnection | Select-Object LocalAddress,LocalPort,State,OwningProcess`
条件：需要结构化对象、便于按状态或端口继续筛选时使用。
作用：输出本地地址、本地端口、状态与所属进程 PID。
`Get-Process -Id <PID>`
条件：从 `OwningProcess` 或 `netstat -o` 拿到 PID 后，确认它是哪个进程、路径是否正常。
作用：`-Id` 按 PID 取进程对象（`ProcessName`、`Path` 等）；`OwningProcess` 为 4 时是 System 进程，对应 SMB 445、WinRM 47001 等共享服务，不要误判为可疑进程。

## 预期输出与失败分支

- `tcpvcon -a -n -c` 输出以 `[TCP] <进程名>` 或 `[UDP] <进程名>` 为段头，后跟缩进的 `PID:`、`State:`、`Local:`、`Remote:` 等行；快照行数随主机活动与连接数变化。
- `netstat -ano -p tcp`：`LISTENING` 行为本地监听端口（常见 135、445、3389、5985、47001 等系统服务），`ESTABLISHED` 行为已建立连接，末列为 PID。
- 判读：`tcpvcon` 比 `netstat` 多了进程名，`netstat` 只给 PID，两者按 PID 对照。
- `tcpvcon` 输出缺少进程名 → 检查是否有管理员权限，或加 `-c` 只取单行格式。
- `netstat` 中 445/5985/47001 等端口看起来异常 → 先对照 `Get-NetTCPConnection` 的 `OwningProcess` 与 `Get-Process -Id <PID>`。
- 想评估远端地址的可疑程度 → 结合 `wevtutil qe Security` 与防火墙日志。

## 对应检测观测

- 入站/出站连接在 EDR 网络事件和 Windows 防火墙日志中有对应条目；监听端口新增或进程名异常（如 `svchost` 路径不对）要优先看。
- 恶意工具常复用 443/80 做加密外联，光看端口不够，需结合进程命令行与 DNS 请求。

## 来源与许可

- TCPView 官方文档与 `tcpvcon` 帮助；`netstat`、`Get-NetTCPConnection` 为 Windows 内置命令。
- 项目自行补写，许可 MIT。
