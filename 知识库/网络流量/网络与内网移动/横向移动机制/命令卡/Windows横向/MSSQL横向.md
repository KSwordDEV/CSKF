# MSSQL 横向命令（R-WIN-23）

- 服务：Microsoft SQL Server 认证、查询与横向执行（TDS/RPC） ｜ 端口：1433/tcp（SQL Server 默认端口，实际端口按实例配置） ｜ 动作：使用 Windows 或 SQL 身份连接、枚举数据库与登录、检查链路服务器、测试 `xp_cmdshell` 与模拟执行条件 ｜ 工具：`impacket-mssqlclient`、`sqlcmd`、`Invoke-Sqlcmd` ｜ 适用系统与版本：Kali Linux Impacket v0.13.1（`mssqlclient.py`）；Windows 10/11/Server 的 `sqlcmd.exe`；PowerShell SQLServer 模块（如已安装） ｜ 前提：已获授权 SQL Server 测试范围；目标 1433/tcp 或自定义端口可达；具备测试账户与相应数据库/实例权限 ｜ 占位符：`<SQL_SERVER>`、`<SQL_PORT>`、`<DOMAIN>`、`<USER>`、`<PASSWORD>`、`<NTHASH>`、`<DB_NAME>`、`<QUERY>`、`<LINKED_SERVER>`、`<COMMAND>`、`<OUTPUT_FILE>` ｜ 证据状态：文档核对

## Impacket mssqlclient 连接与查询

`impacket-mssqlclient '<USER>:<PASSWORD>@<SQL_SERVER>' -db '<DB_NAME>'`
条件：已获授权 SQL 登录名和口令，需要以 SQL 身份查询指定数据库时使用。
作用：建立 TDS 会话并进入交互式 SQL Shell；不携带 `-windows-auth` 时按 SQL 身份认证。
`impacket-mssqlclient '<DOMAIN>/<USER>:<PASSWORD>@<SQL_SERVER>' -windows-auth -db '<DB_NAME>'`
条件：已获授权 Windows 域账户，目标 SQL Server 允许 Windows 认证时使用。
作用：使用 NTLM Windows 认证连接；目标主机可能是域内 SQL Server 或测试实例。
`impacket-mssqlclient '<DOMAIN>/<USER>@<SQL_SERVER>' -hashes :<NTHASH> -windows-auth`
条件：已持有有效 NTLM 哈希且授权验证哈希认证路径时使用。
作用：通过哈希代替明文口令进行 Windows 认证；输出中不应保存明文凭据。
`impacket-mssqlclient '<USER>:<PASSWORD>@<SQL_SERVER>' -port <SQL_PORT> -db '<DB_NAME>' -command "<QUERY>"`
条件：SQL 实例使用非默认端口，或需要非交互执行单条查询时使用。
作用：按指定端口连接并在认证后执行单条查询；`<SQL_PORT>` 需为目标实例实际端口。
`impacket-mssqlclient '<USER>:<PASSWORD>@<SQL_SERVER>' -db '<DB_NAME>' -command "SELECT IS_SRVROLEMEMBER('sysadmin')"`
条件：需要快速核对当前数据库登录是否为实例管理员角色时使用。
作用：返回是否具备 `sysadmin` 成员资格，为后续授权操作判断权限边界。

## mssqlclient 交互式检查

`enum_db`
条件：已通过 `impacket-mssqlclient` 成功连接进入 SQL Shell，且只在已授权测试实例运行。
作用：枚举当前实例可见数据库。
`enum_users`
条件：已进入 SQL Shell，需要核对当前数据库用户与映射关系时使用。
作用：枚举当前数据库用户与映射关系。
`enum_logins`
条件：已进入 SQL Shell，需要核对实例登录名及登录属性时使用。
作用：枚举实例登录名及登录属性。
`enum_impersonate`
条件：已进入 SQL Shell，仅核对授权测试实例的模拟关系时使用。
作用：检查当前登录可模拟的用户。
`enum_links`
条件：已进入 SQL Shell，需要检查链接服务器与链路登录映射时使用。
作用：通过 `sp_linkedservers` 与链路登录映射检查链接服务器；发现链路后先确认跨实例授权范围。
`use_link <LINKED_SERVER>`
条件：已进入 SQL Shell，且链接服务器属于授权测试范围时使用。
作用：切换至指定链接服务器上下文；对链路的任何操作都必须有明确授权。
`exec_as_login <USER>`
条件：已进入 SQL Shell，需要核对指定授权登录的模拟执行上下文时使用。
作用：在执行上下文中模拟指定登录；需要相应权限且应限制于授权测试账户。
`exec_as_user <USER>`
条件：已进入 SQL Shell，需要核对当前数据库内指定授权用户的模拟上下文时使用。
作用：在当前数据库上下文中模拟指定数据库用户；用于核对权限边界。
`enable_xp_cmdshell`
条件：仅在授权的隔离 SQL Server 实例需要验证 `xp_cmdshell` 配置流程时使用。
作用：尝试启用 SQL Server 高级选项和 `xp_cmdshell`；这是配置修改，测试后应恢复基线。
`xp_cmdshell '<COMMAND>'`
条件：仅在明确授权的测试实例验证 SQL Server 命令执行路径时使用。
作用：通过 SQL Server 执行操作系统命令；命令输出与执行痕迹应保留为证据。
`SELECT @@VERSION`
条件：已进入 SQL Shell，需要确认实例版本、操作系统与补丁基线时使用。
作用：查询 SQL Server 版本、操作系统与补丁信息。
`SELECT SERVERPROPERTY('InstanceName'), SERVERPROPERTY('IsIntegratedSecurityOnly')`
条件：已进入 SQL Shell，需要核对实例名与认证模式属性时使用。
作用：读取实例名与认证模式属性，辅助判断 Windows 认证路径。

## Windows 原生命令与查询

`sqlcmd -S <SQL_SERVER> -d '<DB_NAME>' -E -Q "<QUERY>"`
条件：Windows 主机已安装 `sqlcmd.exe`，且使用当前 Windows 身份访问授权 SQL Server 时使用。
作用：以集成认证执行查询；`-E` 表示信任连接。
`sqlcmd -S <SQL_SERVER> -d '<DB_NAME>' -U '<USER>' -P '<PASSWORD>' -Q "<QUERY>"`
条件：需要 SQL 身份执行查询且目标允许 SQL 认证时使用。
作用：以 SQL 登录名执行指定查询；口令不要写入批处理脚本或版本库。
`Invoke-Sqlcmd -ServerInstance '<SQL_SERVER>' -Database '<DB_NAME>' -Query "<QUERY>"`
条件：PowerShell 已安装 `SqlServer` 模块且需要结构化查询输出时使用。
作用：通过 PowerShell 执行 T-SQL；占位符应按目标实例填入实际服务器名。
`Get-SqlInstance -ServerInstance '<SQL_SERVER>'` 或 `Get-Service -Name MSSQL* -ComputerName '<SQL_SERVER>'`
条件：需要只读核对实例/服务名称和状态时使用。
作用：查看 SQL Server 实例或服务清单；远程服务查询需要相应权限与防火墙放行。

## 本机测量与判读说明

本机 WSL Kali 已核对 Impacket v0.13.1 `mssqlclient.py -h`：支持 `-db`、`-windows-auth`、`-command`、`-file`、`-port`、`-hashes`、`-k`、`-dc-ip` 等；其交互式 Shell 源码中已核对 `enum_db`、`enum_users`、`enum_logins`、`enum_impersonate`、`enum_links`、`use_link`、`exec_as_login`、`exec_as_user`、`enable_xp_cmdshell`、`xp_cmdshell` 等命令。本机没有运行授权 SQL Server 实例，未执行真实连接、查询或命令执行；本卡证据按文档核对。`sqlcmd.exe` 与 `Invoke-Sqlcmd` 当前主机存在性未作为实测成功依据，执行前应确认本机安装。

## 预期输出与失败分支

- `Login failed for user`、`Authentication failed`：SQL/Windows 账户、域、口令、哈希或认证模式不匹配；核对 `-windows-auth` 与实例认证设置。
- `ERROR: TCP connect failed`、`Connection refused` 或超时：1433/tcp 或自定义端口被防火墙阻断、SQL Browser/实例未监听；核对 `<SQL_SERVER>` 与端口。
- `The server principal ... is not able to access the database`：当前登录无权访问 `<DB_NAME>`；使用可见数据库或授权账户重试。
- `xp_cmdshell` 报 `is disabled` 或权限错误：未启用功能或当前登录非 `sysadmin`；不要把失败当作不存在配置风险。
- 链接服务器报 `Server is not configured for DATA ACCESS`、登录映射缺失：`enum_links` 结果与目标配置不一致；仅记录，不修改未授权实例。
- `sqlcmd` 报 `Sqlcmd: Error: Microsoft ODBC Driver ...`：本机缺少 ODBC 驱动或 `sqlcmd` 版本不兼容；改用 Impacket 或安装对应客户端。

## 对应检测观测

- SQL Server：登录成功/失败审计、错误日志（18456/18452 等）、`xp_cmdshell` 启用与执行、`sysadmin` 角色变更、链接服务器访问；SQL Server Audit/Extended Events 可记录查询与权限使用。
- Windows：SQL 服务账户或调用账户的 4624/4625、4688（进程创建，开启审计策略时）、PowerShell 脚本块日志、`sqlcmd`/`sqlservr` 进程和临时命令输出文件。
- 网络：1433/tcp 或自定义端口的连接基线；来自异常主机的短时多连接、TDS 登录失败、跨网段 SQL 访问需要复核。
- 端点：Impacket `mssqlclient` 命令行参数（尤其 `-command`、`-file`、`-windows-auth`）、`Invoke-Sqlcmd` 调用与命令历史；检测需结合授权运维窗口区分正常数据库管理。

## 来源与许可

- Impacket v0.13.1（Kali Linux 本机安装）：`mssqlclient.py -h` 与 `mssqlshell.py` 交互命令列表核对（2026-12-23）。
- Microsoft SQL Server 文档：`sqlcmd`、`Invoke-Sqlcmd`、登录认证模式、`xp_cmdshell`、链接服务器与 SQL Server Audit；本机未运行 SQL Server，实际执行需在授权实例验证。
- 相关导航：[Windows 横向命令卡](README.md) ｜ [Windows Impacket PSExec](impacket-PSExec.md) ｜ [横向检测映射](../../检测映射.md) ｜ [Windows 日志分析](../../../../../检测响应/Windows日志分析/README.md) ｜ [RED-HANDOFF](../../../../../../RED-HANDOFF.md)
- 许可：Impacket 按其 BSD 风格许可；Microsoft 文档按 CC BY 4.0；本卡仅用于已授权测试与防御验证。
