# Impacket SMBExec 远程执行（R-WIN-02）

- 服务：SMB、服务控制管理器（SCM）、命令行批处理输出回读 ｜ 端口：445/tcp（默认，可在 139/445 中选择） ｜ 动作：通过随机服务名创建临时服务执行命令，把输出写入管理共享并回读，随后删除服务与临时文件 ｜ 工具：`impacket-smbexec`（Impacket v0.13.1，Kali/WSL） ｜ 适用系统与版本：面向 Windows 10/11、Windows Server；本地在 Impacket v0.13.1 上核对帮助与 `smbexec.py` 行为 ｜ 前提：有效账户口令、NTLM 哈希或 Kerberos 票据；目标 445/tcp 可达；账户具备管理员权限、管理共享读写和 SCM 创建服务权限；仅在授权隔离环境执行并确认清理 ｜ 占位符：`<TARGET>`、`<USER>`、`<PASSWORD>`、`<DOMAIN>`、`<COMMAND>`、`<SHARE>`、`<SERVICE_NAME>`、`<LMHASH>`、`<NTHASH>` ｜ 证据状态：文档核对

## 基础命令与交互模式

`impacket-smbexec -h`
条件：Kali/WSL 已安装 Impacket 0.13.1，需要确认 SMBExec 连接、认证与交互模式参数时使用。
作用：显示 `target` 及 `-share`（默认 `C$`）、`-mode {SHARE,SERVER}`、`-service-name`、`-shell-type {cmd,powershell}`、`-hashes`、`-k`、`-no-pass`、`-dc-ip`、`-target-ip`、`-port` 等选项。
`impacket-smbexec <DOMAIN>/<USER>:<PASSWORD>@<TARGET>`
条件：目标为已授权 Windows 主机、445/tcp 可达且账户具备管理员权限时使用。
作用：进入半交互式命令行会话；每次命令会创建随机服务名、启动批处理并将输出写入共享临时文件，工具读取后删除服务与文件。
`impacket-smbexec -share <SHARE> <DOMAIN>/<USER>:<PASSWORD>@<TARGET>`
条件：默认 `C$` 不可用、被策略限制或需要改用其他可写管理共享时使用。
作用：指定输出回读使用的 SMB 共享；共享不存在、无写权限或网络访问被拒时会在创建服务前或回读阶段失败。
`impacket-smbexec -shell-type powershell <DOMAIN>/<USER>:<PASSWORD>@<TARGET>`
条件：需要在半交互会话中以 PowerShell 表达式执行命令并返回文本时使用。
作用：将输入命令编码为 UTF-16LE 后经隐藏 PowerShell 进程执行；结果仍写入共享临时文件，编码或执行策略不匹配时需检查 `-codec`。

## 模式、认证与清理控制

`impacket-smbexec -mode SERVER <DOMAIN>/<USER>:<PASSWORD>@<TARGET>`
条件：本地以 root 运行且目标可回连本机 SMB 445/tcp 的隔离实验环境使用。
作用：改由攻击端启动临时 SMB 服务接收输出并复制回本地，`SERVER` 模式需要 root 且涉及入站 445/tcp；普通授权测试通常保持默认 `SHARE` 模式。
`impacket-smbexec -service-name <SERVICE_NAME> <DOMAIN>/<USER>:<PASSWORD>@<TARGET>`
条件：需要固定服务名来核对服务创建/删除日志或避免随机名难以追踪时使用。
作用：指定 SCM 临时服务名；不指定时工具生成随机 8 位字母服务名，每次命令执行都会尝试删除对应服务。
`impacket-smbexec -hashes <LMHASH>:<NTHASH> <DOMAIN>/<USER>@<TARGET>`
条件：已取得有效 NTLM 哈希、目标允许 NTLM 认证且已获授权时使用。
作用：用 NTLM 哈希登录 SMB 与 SCM；哈希格式或凭据错误会返回登录失败，不会创建服务。
`impacket-smbexec -k -no-pass <DOMAIN>/<USER>@<TARGET>`
条件：已持有有效 Kerberos 票据、DNS/KDC 可达且目标接受 Kerberos 时使用。
作用：使用 ccache 等 Kerberos 票据认证；票据过期、SPN 不匹配或时钟偏差会在认证阶段失败。

## 预期输出与失败分支

- 成功时输出命令回显或 PowerShell 结果，并返回半交互提示符；`-mode SHARE` 下输出文件默认位于 `<SHARE>` 的 `__output_` 前缀临时文件，工具读取后会调用删除操作。
- `STATUS_LOGON_FAILURE`、`STATUS_ACCESS_DENIED`：凭据、域、哈希或权限不正确，或账户不属于目标管理员组/缺少 SCM 权限；先核对授权账户。
- `ERROR_BAD_NETPATH`、`STATUS_OBJECT_NAME_NOT_FOUND` 或共享访问失败：`-share` 不存在、共享权限或 NTFS 权限不足；确认目标共享名称与管理共享状态。
- 服务创建 `ERROR_SERVICE_EXISTS`、服务启动失败或 7045 持续出现：`-service-name` 与现有服务冲突、安全软件拦截或策略阻止；提取错误后停止重试并核对残留服务。
- 输出为空或出现 `Decoding error detected`：命令输出编码与 `-codec` 不一致、临时输出文件未生成、目标未能写共享或批处理被拦截；可显式传 `-codec` 或检查共享写入。
- `-mode SERVER` 启动失败：非 root、本机 445/tcp 被占用或被目标防火墙阻断；改用默认 `SHARE` 模式并在授权环境验证。
- 长时间运行命令或网络中断导致服务/输出文件残留：服务可能仍处于删除/停止过程中，应使用服务查询、管理共享目录检查与日志核对完成清理。

## 对应检测观测

- System 7045 与 Security 4697：临时服务创建，关注随机 8 位字母服务名、`%COMSPEC% /Q /c ...` 形式的 ImagePath、`SERVICE_DEMAND_START` 启动类型及紧随其后的删除痕迹。
- Security 4688：服务启动的 `cmd.exe` 或 `powershell.exe` 进程，命令行中常见 `echo`、重定向到 `\\<TARGET>\<SHARE>\__output_*`、写入 `%SYSTEMROOT%\<随机>.bat` 与执行后 `del`。
- Sysmon：事件 1（服务宿主派生的命令行进程）、事件 11（管理共享中的 `__output_*` 临时文件与 `%SYSTEMROOT%` 下随机 `.bat`）、事件 13（服务注册表写入）。
- Security 4624（类型 3）、4672，以及 5140/5145 共享对象访问（C$ 或其他 `<SHARE>`）；网络侧 445/tcp 与 DCE/RPC SCM 调用。
- `Microsoft-Windows-SMBServer` 与 EDR：服务相关文件写入、临时批处理创建/删除、短生命周期服务名与异常 SMB 管理共享读写。

## 来源与许可

- 工具版本与帮助：Impacket v0.13.1 `impacket-smbexec -h`（2026-12-23 在 WSL 核对）；`smbexec.py` 显示默认共享 `C$`、随机服务名、`SHARE`/`SERVER` 模式与临时输出文件机制。
- Microsoft 文档：SMB 共享、Service Control Manager、任务批处理与 Windows 安全审计事件 4624/4688/4697/7045；Sysmon 事件模型。
- 许可：Impacket 按其仓库 Apache-2.0 许可；Microsoft 文档按 CC BY 4.0；本卡仅用于已授权隔离演练与防御验证。
