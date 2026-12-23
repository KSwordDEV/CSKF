# Impacket PSExec 远程执行（R-WIN-01）

- 服务：SMB、服务控制管理器（SCM）、RemCom 命名管道 ｜ 端口：445/tcp（默认，可用 `-port` 指定） ｜ 动作：通过 ADMIN$ 上传 RemCom 二进制、创建并启动服务、经命名管道执行命令与回传输出、尝试删除服务与上传文件 ｜ 工具：`impacket-psexec`（Impacket v0.13.1，Kali/WSL） ｜ 适用系统与版本：面向 Windows 10/11、Windows Server；本地在 Windows 10 Pro 19045 与 Impacket v0.13.1 帮助信息上核对 ｜ 前提：持有有效账户口令、NTLM 哈希或 Kerberos 票据；目标 445/tcp 可达；账户具备目标管理员权限并可操作 SMB 管理共享与 SCM；仅在授权隔离环境执行并核对清理 ｜ 占位符：`<TARGET>`、`<USER>`、`<PASSWORD>`、`<DOMAIN>`、`<COMMAND>`、`<PORT>`、`<SERVICE_NAME>`、`<REMOTE_BINARY>`、`<LMHASH>`、`<NTHASH>` ｜ 证据状态：文档核对

## 参数与认证核对

`impacket-psexec -h`
条件：Kali/WSL 已安装 Impacket 0.13.1，需要确认远程目标语法、认证和连接参数时使用。
作用：显示 `target [command ...]` 以及 `-port`、`-service-name`、`-remote-binary-name`、`-hashes`、`-k`、`-no-pass`、`-dc-ip`、`-target-ip`、`-codec` 等选项；本次仅在 WSL 中执行帮助核对。
`impacket-psexec <DOMAIN>/<USER>:<PASSWORD>@<TARGET> <COMMAND>`
条件：目标为已授权 Windows 主机、445/tcp 可达、账户具备管理员权限且使用口令认证时使用。
作用：登录目标 SMB 与 SCM，上传 RemCom 服务二进制并创建服务，通过 `\RemCom_communicaton` 等命名管道发送命令、读取标准输出和错误输出；命令结束后尝试卸载服务并删除上传文件。
`impacket-psexec -port <PORT> <DOMAIN>/<USER>:<PASSWORD>@<TARGET> <COMMAND>`
条件：目标 SMB 没有使用默认 445/tcp，或隔离环境中显式固定端口时使用。
作用：指定目标 SMB 端口；端口不可达、防火墙丢弃或 SMB 未监听时在连接阶段报错，不会进入服务创建与命令执行阶段。

## 哈希、Kerberos 与清理控制

`impacket-psexec -hashes <LMHASH>:<NTHASH> <DOMAIN>/<USER>@<TARGET> <COMMAND>`
条件：已取得有效 NTLM 哈希、目标允许 NTLM 认证且获得授权时使用。
作用：使用 NTLM 哈希代替明文口令认证；需要提供 `LMHASH:NTHASH` 格式，格式错误或哈希不匹配会返回登录失败。
`impacket-psexec -k -no-pass <DOMAIN>/<USER>@<TARGET> <COMMAND>`
条件：已持有有效 Kerberos 票据（例如 ccache）、DNS/KDC 可达且目标接受 Kerberos 认证时使用。
作用：使用 Kerberos 认证并跳过口令提示；票据缺失、SPN/主机名不匹配或时钟偏差会导致认证失败。
`impacket-psexec -service-name <SERVICE_NAME> -remote-binary-name <REMOTE_BINARY> <DOMAIN>/<USER>:<PASSWORD>@<TARGET> <COMMAND>`
条件：隔离测试需要固定服务名或远端二进制名，以便对照 7045、文件写入与清理日志时使用。
作用：覆盖默认服务名与远端二进制名；测试后应核对服务已被删除、管理共享中无残留二进制，若工具异常退出导致未清理则人工删除并记录。

## 预期输出与失败分支

- 成功时通常先输出认证 Banner 和命令回显，末行出现类似 `Process <COMMAND> finished with ErrorCode: 0, ReturnCode: 0` 的返回信息；`ReturnCode` 非零表示远端命令执行返回非零，不等同于传输失败。
- `Connection refused`、`Connection timed out` 或 `No route to host`：目标 445/tcp 不可达、端口被 `-port` 指错或防火墙阻断；先核对网络与 SMB 监听，不要反复猜测凭据。
- `STATUS_LOGON_FAILURE`、`STATUS_ACCESS_DENIED` 或 `rpc_s_access_denied`：口令、域、哈希或 Kerberos 票据不匹配，或账户缺少目标管理员/SMB/SCM 权限；确认授权账户与凭据来源。
- `Pipe not ready, aborting`、`RemComSvc` 创建失败或服务启动超时：可能被终端安全软件拦截、服务名冲突、目标服务控制策略受限或上传二进制无法执行；记录原始错误并检查服务状态。
- 命令结束但服务或上传文件仍存在：`installService.uninstall()` 或删除文件过程失败（连接中断、权限变化、进程被终止）；立即在授权环境检查并清理，不能当作无痕完成。
- `-codec` 相关解码错误：目标控制台代码页与默认 UTF-8 不一致；核对目标代码页后显式传入 `-codec`，或改用可输出的 ASCII 编码进行验证。
- 远端命令存在交互输入、长期运行或输出未关闭：服务可能等待管道，工具会阻塞；设置合理超时并在隔离环境确认目标进程状态后清理。

## 对应检测观测

- Security 4624（登录类型 3，网络登录）、4672（管理员特权分配）、4688（新进程创建，关注 `RemComSvc.exe` 与 `cmd.exe` 的完整命令行）；若启用命令行审计，服务二进制路径和 `/c <COMMAND>` 会出现在 4688。
- Security 4697 与 System 7045：服务安装事件，关注服务名（默认与 `-service-name` 指定值）、ImagePath 指向的管理共享二进制及启动类型；失败或残留时也会留下记录。
- System 7036、7040、7045：服务状态变化与配置；任务后异常残留可结合服务控制管理器日志和 `sc query` 核对。
- Sysmon：事件 1 进程创建（`services.exe` 创建服务二进制或服务进程派生 `cmd.exe`）、事件 11（写入 `ADMIN$` 的临时可执行文件）、事件 17/18（命名管道创建与连接，关注 `RemCom_communicaton`、`RemCom_stdout*`、`RemCom_stderr*`）、事件 13（服务注册表键写入）。
- 网络与 SMB：445/tcp 会话、SMB 共享访问（Security 5140/5145，关注 ADMIN$ 与 IPC$）、与目标之间的 DCE/RPC SCM 调用（135/tcp 及动态端口）。
- 若部署 EDR：服务创建、远程可执行文件落盘、命名管道与短生命周期服务通常会产生独立告警，需与授权测试窗口和账户对应。

## 来源与许可

- 工具版本与帮助：Impacket v0.13.1 `impacket-psexec -h`（2026-12-23，在 WSL 中核对）；参考源码 `psexec.py` 与 `serviceinstall.py` 的参数、管道命名及清理逻辑。
- Microsoft 文档：SMB 管理共享、Service Control Manager、Windows 安全审计事件 4624/4688/4697/7045；Sysmon 进程/文件/命名管道事件模型。
- 许可：Impacket 按其仓库 Apache-2.0 许可；Microsoft 文档按其 CC BY 4.0 条款；本卡按本地授权隔离测试环境整理，仅用于已授权演练与防御验证。
