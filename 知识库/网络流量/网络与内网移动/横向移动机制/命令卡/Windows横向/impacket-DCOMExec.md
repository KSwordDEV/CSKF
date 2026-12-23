# Impacket DCOMExec 远程执行（R-WIN-05）

- 服务：DCOM/RPC、SMB 输出回读 ｜ 端口：135/tcp 与动态 RPC 端口、445/tcp（回读输出时） ｜ 动作：通过 `ShellWindows`、`ShellBrowserWindow` 或 `MMC20` COM 对象远程执行命令，经 SMB 共享读取并删除临时输出文件 ｜ 工具：`impacket-dcomexec`（Impacket v0.13.1，Kali/WSL） ｜ 适用系统与版本：面向 Windows 7/10、Windows Server 2012R2 及以上；本地在 Impacket v0.13.1 上核对帮助与源码逻辑 ｜ 前提：有效账户口令、NTLM 哈希或 Kerberos 票据；目标 135/tcp、动态 RPC 与 445/tcp 可达；账户具备远程 DCOM 激活权限和共享访问权限；仅在授权隔离环境执行并核对输出文件清理 ｜ 占位符：`<TARGET>`、`<USER>`、`<PASSWORD>`、`<DOMAIN>`、`<COMMAND>`、`<SHARE>`、`<OBJECT>`、`<MAJOR_VERSION>`、`<MINOR_VERSION>`、`<LMHASH>`、`<NTHASH>`、`<AUTHFILE>` ｜ 证据状态：文档核对

## 三种 DCOM 对象与对应命令

`impacket-dcomexec -h`
条件：Kali/WSL 已安装 Impacket 0.13.1，需要确认 DCOM 对象、共享输出、静默与认证参数时使用。
作用：显示 `target [command ...]` 以及 `-object {ShellWindows,ShellBrowserWindow,MMC20}`、`-share`（默认 `ADMIN$`）、`-nooutput`、`-silentcommand`、`-shell-type`、`-com-version`、`-A`、`-hashes`、`-k`、`-no-pass`、`-dc-ip` 等选项。
`impacket-dcomexec -object ShellWindows <DOMAIN>/<USER>:<PASSWORD>@<TARGET>`
条件：目标为已授权 Windows 主机、DCOM 激活与 SMB 可达，且需要验证默认 `ShellWindows` 路径时使用。
作用：通过 `ShellWindows` CLSID `9BA05972-F6A8-11CF-A442-00A0C90A8F39` 创建 COM 对象并调用 `Document.Application.ShellExecute`；无命令参数时进入半交互式 shell，输出写入默认 `ADMIN$` 下随机 `__` 前缀临时文件。
`impacket-dcomexec -object ShellBrowserWindow <DOMAIN>/<USER>:<PASSWORD>@<TARGET>`
条件：需要验证 Windows 10/Server 2012R2 上 `ShellBrowserWindow` 对象与默认 `ShellWindows` 的行为差异时使用。
作用：通过 `ShellBrowserWindow` CLSID `C08AFD90-F2A1-11D1-8455-00A0C91F3880` 调用 `ShellExecute`；同样依赖 SMB 回读输出，结束时会尝试删除远程 `__` 临时文件。
`impacket-dcomexec -object MMC20 <DOMAIN>/<USER>:<PASSWORD>@<TARGET>`
条件：需要验证 `MMC20.Application` 对象以及 `ExecuteShellCommand` 执行路径时使用。
作用：通过 `MMC20` CLSID `49B2791A-B1AE-4C90-9B8E-E860BA07F889` 调用 `Document.ActiveView.ExecuteShellCommand`；该路径与 `ShellExecute` 的参数拆分和回显行为不同，应单独核对输出与失败分支。

## 参数控制与认证

`impacket-dcomexec -object <OBJECT> <DOMAIN>/<USER>:<PASSWORD>@<TARGET> <COMMAND>`
条件：已确认目标系统上所选 COM 对象可激活，且只需执行单条命令时使用。
作用：向指定 `<OBJECT>`（`ShellWindows`、`ShellBrowserWindow` 或 `MMC20`）提交 `<COMMAND>` 并回读输出；对象激活失败时更换对象逐一验证，不能把单个对象失败当作 DCOM 整体不可用。
`impacket-dcomexec -share <SHARE> <DOMAIN>/<USER>:<PASSWORD>@<TARGET> <COMMAND>`
条件：默认 `ADMIN$` 不可写、被安全策略限制或需要改用其他可写共享时使用。
作用：指定输出回读共享；共享不存在、无写权限或访问被拒时可能出现命令已启动但无回显。
`impacket-dcomexec -nooutput <DOMAIN>/<USER>:<PASSWORD>@<TARGET> <COMMAND>`
条件：只需要远程触发命令、不要求回显且希望避免额外 SMB 连接时使用。
作用：跳过输出文件回读，不建立 SMB 连接；无法获得命令返回码或标准输出，需要目标侧日志佐证。
`impacket-dcomexec -silentcommand -object <OBJECT> <DOMAIN>/<USER>:<PASSWORD>@<TARGET> <COMMAND>`
条件：需要直接提交命令、不经过 `cmd.exe` 且不需要输出时使用。
作用：跳过 `cmd.exe` 包装与输出回读；`MMC20` 的 `ExecuteShellCommand` 会直接接收命令，`dir`、`cd` 等需要 shell 解析的命令不能按预期工作。
`impacket-dcomexec -com-version <MAJOR_VERSION>:<MINOR_VERSION> <DOMAIN>/<USER>:<PASSWORD>@<TARGET> <COMMAND>`
条件：较旧 Windows 版本 DCOM 版本协商异常、需要显式指定 COM 版本时使用。
作用：设置 `MAJOR_VERSION:MINOR_VERSION` 形式的 DCOM 版本（例如 5.7）；版本错误会导致激活或接口调用失败。
`impacket-dcomexec -hashes <LMHASH>:<NTHASH> <DOMAIN>/<USER>@<TARGET> <COMMAND>`
条件：已取得有效 NTLM 哈希、目标允许 NTLM 认证且已获授权时使用。
作用：使用 NTLM 哈希进行 DCOM 与 SMB 认证；格式或哈希错误会在认证阶段失败。
`impacket-dcomexec -k -no-pass <DOMAIN>/<USER>@<TARGET> <COMMAND>`
条件：已持有有效 Kerberos 票据、DNS/KDC 可达且目标接受 Kerberos 时使用。
作用：使用 ccache 等 Kerberos 票据认证；票据过期、SPN/主机名不匹配或时钟偏差会导致认证失败。
`impacket-dcomexec -A <AUTHFILE> <DOMAIN>/<USER>@<TARGET> <COMMAND>`
条件：已准备 smbclient/mount.cifs 风格认证文件并希望避免在命令行写口令时使用。
作用：从认证文件读取凭据；认证文件格式或权限错误会导致认证失败。

## 预期输出与失败分支

- 成功时输出命令回显或半交互提示符，随后工具尝试删除 `<SHARE>` 下的 `__<timestamp>` 类临时输出文件；不涉及服务和计划任务创建，重点核对残留输出文件。
- `DCOM error`、`0x800706BA` 或 `RPC server is unavailable`：135/tcp 或动态 RPC 被阻断、DCOM/RPC 服务异常或名称解析失败；先检查网络和 DCOM 端点映射。
- `STATUS_ACCESS_DENIED`、`0x80070005`：账户缺少远程 DCOM 激活权限、目标 DCOM 权限策略限制或共享访问被拒；确认授权账户与目标 DCOM 配置。
- `Invalid object`：`-object` 取值不是 `ShellWindows`、`ShellBrowserWindow` 或 `MMC20`；按字典值重新指定。
- 单个对象激活失败而其他对象可能成功：`ShellWindows`、`ShellBrowserWindow` 与 `MMC20` 的 CLSID、接口和系统版本支持不同；记录具体对象并核对系统版本。
- `-silentcommand` 下命令无输出或未按 shell 语法执行：该模式绕过 `cmd.exe` 且不产出回显；涉及目录切换、重定向或管道时应去掉该选项后测试。
- 工具中断后临时输出文件残留：检查目标 `<SHARE>` 下的 `__*` 临时文件并删除，确认无残留。

## 对应检测观测

- Security 4688：DCOM 宿主进程派生的 `cmd.exe`/`powershell.exe`，关注父进程（`explorer.exe`、`mmc.exe` 或其他 DCOM 宿主，视对象与系统版本而定）、命令行与启动时间；Security 4624 类型 3、4672。
- Sysmon：事件 1（进程创建，关注 DCOM 宿主 `explorer.exe`/`mmc.exe` 的子进程）、事件 11（`ADMIN$` 中 `__` 前缀临时输出文件）、事件 3（135 与动态 RPC、445 网络连接）。
- 网络侧：135/tcp 端点映射与动态 RPC 会话、445/tcp SMB 访问（Security 5140/5145），以及短生命周期 `ADMIN$` 临时文件读写。
- `Microsoft-Windows-DistributedCOM`：10000/10001/10016 等 DCOM 激活、权限或安全错误可为失败分支提供对应证据；异常成功的远程激活需结合网络与进程日志判读。
- EDR：DCOM 触发的宿主进程子进程、`MMC20`/`ShellWindows` 对象激活与异常管理共享输出文件组合；测试结束核对共享目录无残留。

## 来源与许可

- 工具版本与帮助：Impacket v0.13.1 `impacket-dcomexec -h`（2026-12-23 在 WSL 核对）；`dcomexec.py` 显示三个对象 CLSID、`ShellExecute`/`ExecuteShellCommand` 分支、`ADMIN$` 默认共享、输出文件删除与静默模式限制。
- Microsoft 文档：DCOM、`ShellWindows`、`ShellBrowserWindow`、`MMC20.Application` 与 Windows 安全审计事件；Sysmon 事件模型。
- 许可：Impacket 按其仓库 Apache-2.0 许可；Microsoft 文档按 CC BY 4.0；本卡仅用于已授权隔离演练与防御验证。
