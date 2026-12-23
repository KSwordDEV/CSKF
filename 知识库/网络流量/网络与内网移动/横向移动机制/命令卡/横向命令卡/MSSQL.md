# MSSQL 横向路径（R-LAT-09）

- 服务：Microsoft SQL Server 认证、链接服务器、登录模拟与 `xp_cmdshell` 执行路径 ｜ 端口：1433/tcp（默认，实际端口按实例配置） ｜ 动作：连接 SQL 实例、枚举数据库与登录、检查链接服务器、测试登录模拟与命令执行条件 ｜ 工具：`impacket-mssqlclient`、`nxc` ｜ 适用系统与版本：Kali GNU/Linux Rolling（Impacket 0.13.1、NetExec 1.5.1） ｜ 前提：仅限明确授权的 SQL Server 靶场；目标端口可达；具备测试登录或域账号；SQL 身份、Windows 认证与链路访问均需授权 ｜ 占位符：`<TARGET_IP>`、`<DOMAIN>`、`<USER>`、`<PASSWORD>`、`<NTHASH>`、`<SQL_PORT>`、`<DATABASE>`、`<QUERY>`、`<LINK_NAME>`、`<LOGIN_NAME>`、`<COMMAND>` ｜ 证据状态：文档核对

## 连接与只读枚举

`impacket-mssqlclient '<DOMAIN>/<USER>:<PASSWORD>@<TARGET_IP>' -windows-auth -port <SQL_PORT>`
条件：已获得授权域账号，且目标 SQL Server 允许 Windows 认证、实例端口可达时使用。
作用：建立 Windows 认证的 TDS 会话并进入交互式 SQL Shell；连接成功后应先确认当前登录权限、数据库范围与实例名称。

`impacket-mssqlclient '<DOMAIN>/<USER>@<TARGET_IP>' -hashes :<NTHASH> -windows-auth -port <SQL_PORT>`
条件：已持有授权测试账号的有效 NTLM 哈希，且明确测试哈希认证路径时使用。
作用：以哈希方式发起 Windows 认证；认证成功后应与口令路径记录一致的目标实例和权限，失败时核对域、登录权限与认证策略。

`nxc mssql <TARGET_IP> -u <USER> -p <PASSWORD> -d <DOMAIN> --port <SQL_PORT> -q "<QUERY>"`
条件：已安装 NetExec 且目标允许 Windows 认证，需要非交互执行单条查询时使用。
作用：认证后执行指定 T-SQL 查询并返回结果；适合核对 `SELECT @@VERSION`、`SELECT IS_SRVROLEMEMBER('sysadmin')` 或数据库清单，复杂查询应保存到测试记录而非一次性拼接。

`impacket-mssqlclient '<USER>:<PASSWORD>@<TARGET_IP>' -db '<DATABASE>' -port <SQL_PORT> -command "<QUERY>"`
条件：仅使用 SQL 登录名、且目标允许 SQL 认证并已指定目标数据库时使用。
作用：以 SQL 身份连接并执行单条查询；不携带 `-windows-auth` 时不会走 Windows NTLM 认证，需与 Windows 认证结果分开记录。

## 交互式权限与执行条件

`impacket-mssqlclient '<DOMAIN>/<USER>:<PASSWORD>@<TARGET_IP>' -windows-auth -port <SQL_PORT>`
条件：需要进入交互式 SQL Shell 并逐项核对数据库、登录、模拟和链接服务器关系时使用。
作用：建立可交互会话，后续命令在本次 QC 会话内按顺序执行；退出前应清理测试产生的任何临时配置。

`enum_links`
条件：已在授权 SQL Shell 中，且需要核对当前实例的链接服务器与链接登录映射时使用。
作用：查询链接服务器列表及链路登录关系；发现链接后先确认跨实例范围是否在授权书内，禁止直接通过链路执行命令。

`use_link <LINK_NAME>`
条件：已确认 `<LINK_NAME>` 位于授权链路范围内，且需要切换到该链接服务器上下文时使用。
作用：切换当前 SQL Shell 的链路执行上下文；链路可能使用不同登录映射，后续查询结果不能自动代表原始实例权限。

`exec_as_login <LOGIN_NAME>`
条件：已通过枚举确认当前登录具备模拟权限，且 `<LOGIN_NAME>` 是授权测试登录时使用。
作用：在授权测试范围内模拟执行指定登录；模拟权限受实例配置与登录关系限制，应只核对权限边界而不修改生产对象。

`xp_cmdshell <COMMAND>`
条件：仅在明确授权的隔离 SQL Server 实例中验证 `xp_cmdshell` 已启用且具备执行权限时使用。
作用：通过 SQL Server 执行操作系统命令；`xp_cmdshell` 默认禁用，启用与执行均属于高风险测试，应记录命令、输出、时间与恢复动作。

判读：SQL 端口、认证与 Windows 工具细节见 [MSSQL 横向](../Windows横向/MSSQL横向.md)。本机已核对 Impacket 0.13.1 `mssqlclient.py -h`、交互式源码命令列表与 NetExec 1.5.1 `mssql -h`，但没有授权 SQL Server 实例，未执行真实连接、查询或 `xp_cmdshell`，因此本卡按文档核对。

## 预期输出与失败分支

- `Login failed for user`、`Authentication failed`：账号、域、口令、哈希或认证模式不匹配；核对 `-windows-auth` 与实例是否允许混合认证。
- TCP 连接失败或超时：端口错误、防火墙阻断或 SQL Server 未监听；核对 `<SQL_PORT>` 与网络路径后停止重复尝试。
- `The server principal ... is not able to access the database`：当前登录无权访问 `<DATABASE>`；使用可见数据库或授权登录验证。
- `enum_links` 无结果：可能没有链接服务器、当前账号不可见或 SQL Shell 尚未连接成功；需核对会话状态。
- `exec_as_login` 报权限错误：缺少 `IMPERSONATE` 权限或目标登录不存在；不要尝试未授权权限提升。
- `xp_cmdshell` 报未启用或权限拒绝：功能默认关闭或当前登录非 `sysadmin`；不得擅自更改未授权实例配置。

## 对应检测观测

- SQL Server：登录成功/失败、错误日志、`xp_cmdshell` 配置与执行、链路服务器访问、登录模拟与角色变更审计。
- Windows：4624/4625、4688 进程创建（启用时）、PowerShell 脚本块日志、SQL 服务账户异常进程树。
- 网络：1433/tcp 或自定义端口、异常源主机、短时多次 TDS 登录失败、跨网段链路访问。
- 端点：`impacket-mssqlclient` 命令行参数与交互历史、`nxc` 进程与临时输出文件；需结合授权运维窗口区分正常数据库管理。

## 来源与许可

- 本机核对 Kali GNU/Linux Rolling 中 Impacket 0.13.1 `mssqlclient.py -h`、`mssqlshell.py` 交互命令列表与 NetExec 1.5.1 `mssql -h`；本机未运行 SQL Server 靶场。
- Microsoft Learn：SQL Server 认证模式、链接服务器、登录模拟、`xp_cmdshell` 配置与审计文档；Impacket 按 BSD 风格许可，NetExec 按上游许可。
