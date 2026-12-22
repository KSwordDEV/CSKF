# TCPView 与网络连接（R-WTOOL-04）

- 适用系统与版本：Windows 10/11；实测 Windows 10 专业工作站版 10.0.19045，tcpvcon 4.19。
- 前提：无（命令行版不需要交互界面）。
- 占位符：`<TOOL>`、`<OUT>`。
- 证据状态：靶场实测（宿主机 Windows 10 专业工作站版 19045；`work/redteam/lab-20261231/raw/run1b.txt` 等）。 `run4.txt:148-192`、`run3.txt:63-104`、`run3.txt:105-120`。

## tcpvcon 导出

```powershell
# -a 所有端点（监听+已建立）；-n 不做名称解析；-c 只输出一次快照
& <TOOL>\tcpvcon64.exe -a -n -c | Out-File <OUT>\tcpvcon_all.txt
```

实测（`run4.txt:148-172`）：输出 1250 行；格式为 `[TCP] <进程名>` 后跟 `PID:`、`State:`、`Local:`、`Remote:` 等缩进行。示例：`CoordinatorService.exe pid 7092 127.0.0.1 ESTABLISHED`。

## 与 netstat 对照

```powershell
# 本机系统自带：监听端口 + PID，已建立连接分开看
netstat -ano -p tcp | Select-String LISTENING
netstat -ano -p tcp | Select-String ESTABLISHED
# PowerShell 结构化查询
Get-NetTCPConnection | Select-Object LocalAddress,LocalPort,State,OwningProcess
```

实测（`run3.txt:63-104`）：`netstat` LISTENING 52 行（监听端口含 22、135、445、902、912、1026、2179、3389、5040、5985、7680、8000、47001 等）；ESTABLISHED 93 行。判读：`tcpvcon` 多了进程名，`netstat` 只给 PID，两者用 `OwningProcess` 对。

`Get-NetTCPConnection` 实测（`run3.txt:105-120`）：只输出 13 行，含 `LocalPort` 与 `OwningProcess`（如 `50052` → `8468`、`47001` → `4`）。判读：`OwningProcess 4` 是 System（SMB/445、WinRM 的 47001 等共享服务），不要误判为可疑进程。

## 失败输出与下一分支

- `tcpvcon` 输出缺少进程名 → 检查是否有管理员权限，或加 `-c` 只取单行格式。
- `netstat` 端口 445/5985/47001 看起来异常 → 先对照 `Get-NetTCPConnection` 的 `OwningProcess` 和 `Get-Process -Id`。
- 想对照远程地址的可疑程度 → 结合 `wevtutil qe Security` 和防火墙日志。

## 对应检测观测

- 入站/出站连接在 EDR 网络事件和 Windows 防火墙日志中有对应条目；监听端口新增或进程名异常（如 `svchost` 路径不对）要优先看。
- 恶意工具常复用 443/80 做加密外联，光看端口不够，需结合进程命令行与 DNS 请求。

## 来源与许可

- TCPView 官方文档；本机实测 `run4.txt:148-192`、`run3.txt:63-120`。
- 项目自行补写，许可 MIT。
