# SMB 管理共享与 UNC 访问（R-WIN-08）

- 服务：SMB/CIFS 管理共享（ADMIN$、C$、IPC$ 等） ｜ 端口：445/tcp、139/tcp ｜ 动作：本机共享与 ACL 枚举、UNC 目录与文件读写、UNC 可执行文件调用、Linux 侧 SMB 客户端语法核对 ｜ 工具：`net`、`Get-SmbShare`、`Get-SmbShareAccess`、`Get-SmbSession`、`cmd.exe`、`smbclient`、`impacket-smbclient`、`nxc` ｜ 适用系统与版本：Windows 10 Pro 19045（PowerShell 5.1/7）、Samba client 4.25.1（WSL Kali）、Impacket 0.13.1、NetExec 1.5.1 ｜ 前提：目标 445/tcp 可达且账户获授管理共享访问；本机枚举需本机权限，读取/写入/执行 UNC 路径需要相应共享 ACL 与 NTFS 权限，通常为管理员或 Backup Operators；仅授权测试 ｜ 占位符：`<TARGET>`、`<SHARE>`、`<REMOTE_PATH>`、`<LOCAL_FILE>`、`<REMOTE_EXE>`、`<DOMAIN>`、`<USER>`、`<PASSWORD>` ｜ 证据状态：靶场实测

## 本机共享与 ACL 枚举

`net share`
条件：在 Windows 本机会话中需要列出当前共享名称、资源路径与备注时使用。
作用：输出 SMB 共享清单，常见默认管理共享包括 `ADMIN$`、`C$`、`IPC$`，还可能存在自定义共享。
`Get-SmbShare | Select-Object Name,Path,Description`
条件：PowerShell 的 SmbShare 模块可用且需要以对象方式查看共享时使用。
作用：列出共享名称、对应本地路径与描述；可据此判断管理共享是否映射到系统盘。
`Get-SmbShare -Name '<SHARE>' | Format-List Name,Path,Description`
条件：已知道共享名并需要确认其底层路径时使用。
作用：显示指定共享的 Name、Path、Description；共享名包含 `$` 时用单引号保护，避免 shell 展开。
`Get-SmbShareAccess -Name '<SHARE>'`
条件：需要查看共享级 ACL 以判断哪些账户/组可读或可写时使用。
作用：输出 AccessControlType、AccessRight、AccountName；管理共享通常向 Administrators 等组授予 Full，实际访问仍受 NTFS 与登录权限限制。
`Get-SmbSession`
条件：需要查看本机当前 SMB 客户端会话时使用；通常要求管理员权限。
作用：列出已建立的 SMB 会话；非提权会话返回 `Access is denied.`，应转授权的管理会话核对。

## UNC 路径读取与文件操作

`cmd /c dir \\<TARGET>\<SHARE>\<REMOTE_PATH>`
条件：已具备目标管理共享访问权限且网络 445/tcp 可达时使用。
作用：列出远程共享目录内容；本机隔离环境对环回管理共享读取成功，但环回可读不能证明远程网络已暴露 SMB。
`cmd /c copy /y <LOCAL_FILE> \\<TARGET>\<SHARE>\<REMOTE_PATH>`
条件：已授权写入目标共享目录且共享 ACL 与 NTFS 权限允许时使用。
作用：通过 UNC 路径复制文件，便于验证写入能力与检测文件创建痕迹；复制后应记录目标路径并按授权清理。
`cmd /c \\<TARGET>\<SHARE>\<REMOTE_PATH>\<REMOTE_EXE>`
条件：需要验证远程共享路径下可执行文件调用，且该路径和执行行为已获授权时使用。
作用：从 UNC 路径启动可执行文件；可能受 SMB 策略、安全软件或路径权限阻断，不能把一次调用成功等同于持久化或提权成功。

## Linux 侧 SMB 客户端语法

`smbclient -L <TARGET> -N`
条件：WSL/Linux 已安装 Samba client 且目标允许匿名/空会话枚举时使用。
作用：列出目标 SMB 共享；WSL 内访问 `localhost` 会因 WSL 环回隔离得到 `NT_STATUS_CONNECTION_REFUSED`，应使用可达的目标地址或 Windows 原生客户端测试。
`impacket-smbclient -h`
条件：Impacket 0.13.1 已安装且需要核对 SMB 客户端参数时使用。
作用：显示 `-inputfile`、`-outputfile`、`-hashes`、`-no-pass`、`-k`、`-aesKey`、`-dc-ip`、`-target-ip` 等选项与目标语法。
`impacket-smbclient <DOMAIN>/<USER>:<PASSWORD>@<TARGET>`
条件：已有合法凭据、目标 445/tcp 可达且账户有 SMB 访问权限时使用。
作用：连接目标 SMB 共享目录进行枚举与文件读取；认证失败、签名/加密策略不匹配或账户锁定会中止连接。
`nxc smb <TARGET> -u <USER> -p '<PASSWORD>' --shares`
条件：NetExec 1.5.1 已安装且已获授权使用有效凭据测试 SMB 时使用。
作用：使用 SMB 认证并枚举共享；批量测试需加失败阈值与账户锁定保护，避免触发监控或锁定。

判读：本机隔离环境（Windows 10 Pro 19045，非提权）中 `net share` 与 `Get-SmbShare` 列出 `ADMIN$`、`C$` 等系统共享及自定义共享；`Get-SmbShare` 确认 `C$` 指向系统盘根目录，`Get-SmbShareAccess` 显示 Administrators、Backup Operators、INTERACTIVE 被授予 Full 访问；`Get-SmbSession` 因非管理员返回 `Access is denied`。对环回管理共享执行 `dir` 能读到系统 hosts 文件，`copy /y NUL` 成功创建测试文件，通过 UNC 调用系统 `hostname.exe` 能输出主机名。WSL 内 `smbclient -L` 访问 `localhost` 得到 `NT_STATUS_CONNECTION_REFUSED`，原因是 WSL 与 Windows 的环回命名空间隔离，不是 Windows SMB 服务未启动。`impacket-smbclient -h` 与 `nxc smb --help` 的选项已核对；远程 SMB 认证未在隔离环境中执行。本机环回成功仅证明本机共享权限链路可用，远程暴露仍需从授权测试机验证 445/tcp、账户与 ACL。

## 预期输出与失败分支

- `System error 5 has occurred. Access is denied.`：当前账户不在共享 ACL 或目标管理员组、UAC 远程限制或 SMB 策略拒绝；核对共享权限与账户授权。
- `System error 53`、`System error 67` 或网络路径找不到：445/tcp 被防火墙阻断、目标 SMB 服务未运行、名称解析错误或共享名不存在；先确认网络可达与共享列表。
- `Get-SmbSession` 返回 `Access is denied.`：非管理员无法读取会话信息；使用授权管理员会话，不能据此判断没有 SMB 连接。
- `NT_STATUS_CONNECTION_REFUSED`：目标端口未监听、WSL 访问自身环回命名空间被隔离或服务被关闭；改为可达的目标地址并核对端口。
- `NT_STATUS_LOGON_FAILURE`、`STATUS_ACCESS_DENIED`：用户名/口令错误、账户锁定/禁用、目标限制 NTLM 或 SMB 签名/加密要求不匹配；停止重复尝试并核对策略。
- 通过 UNC 执行文件失败：SMB 策略阻止远程可执行、目标路径无执行权限或安全软件拦截；结合命令历史和进程日志判断，不假设已成功执行。

## 对应检测观测

- Security 日志：4624（登录类型 3）、4672（管理员权限）、5140/5145（文件共享访问与文件对象访问，需启用对应审计策略）；本机非提权会话无法读取 SMBServer 日志。
- Sysmon（若部署）：事件 3 网络连接、1 进程创建（父进程或镜像路径含 UNC）、11 文件创建；命令历史或 EDR 可补充 `cmd.exe` 复制与执行链。
- SMB Server 日志：`Microsoft-Windows-SMBServer/Operational` 与 `Microsoft-Windows-SMBServer/Security`，本机查询需要管理员权限；管理员共享的异常访问与写入是重要线索。
- 网络与流量：445/tcp 连接、SMB 协议树连接与文件操作、对 `C$`/`ADMIN$` 的异常访问；Zeek/Suricata 或防火墙日志可辅助。
- 主机文件与执行痕迹：管理共享目标目录新增文件、远程可执行文件调用、以及 `cmd.exe`/`powershell.exe` 命令行中的 UNC 路径。

## 来源与许可

- 工具版本：Windows 10 Pro 19045（PowerShell 5.1/7，隔离环境实测）、Samba client 4.25.1、Impacket 0.13.1、NetExec 1.5.1（帮助信息核对，2026-12-23）。
- Microsoft SMB、`net share`、`Get-SmbShare`、`Get-SmbShareAccess` 与 Windows 文件共享审计文档；Samba `smbclient` 与 Impacket/NetExec 的 SMB 帮助信息。
- 许可：Microsoft 文档 CC BY 4.0；Samba 按其 GPL 许可；Impacket 按其 Apache 2.0 许可；NetExec 按其仓库许可；命令按本地授权测试环境整理。
