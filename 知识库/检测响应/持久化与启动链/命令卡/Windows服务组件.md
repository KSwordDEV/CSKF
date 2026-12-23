# Windows 服务组件与安装器持久化核对（R-PERS-03）

服务：IIS 模块、SQL 实例、Exchange 传输代理、MSI 修复、BITS 与计划任务安全描述符 ｜ 端口：— ｜ 动作：核对各服务组件的扩展加载点与安装器修复入口，并验证任务安全描述符隐藏的创建、查询与清理 ｜ 工具：`appcmd`、`sqlcmd`、`Get-TransportAgent`、`msiexec`、`bitsadmin`、`schtasks`、`Get-ScheduledTask`、`icacls` ｜ 适用系统与版本：Windows 10/11 x64、Windows Server 2016+、SQL Server、Exchange Server；靶场实测 Windows 10 19045 / SQL Server 2025（17.0.1000.7） ｜ 前提：IIS/Exchange 相关项需对应角色已安装；SQL 需本机实例与可登录账户；计划任务写入与 BITS 全量查询需管理员，普通用户仅只读部分键 ｜ 占位符：`<TASK_NAME>`、`<RUN_AS>`、`<CMD>`、`<PROCEDURE>`、`<PRODUCT_CODE>` ｜ 证据状态：靶场实测

## IIS 与 SQL

`C:\Windows\System32\inetsrv\appcmd.exe list module --text:name,image`
条件：IIS 已安装且可调用 appcmd 时使用。
作用：列出 globalModules 中的模块名与对应 DLL 映像路径。
`powershell -NoProfile -Command "[xml]$x = Get-Content 'C:\Windows\System32\inetsrv\config\applicationHost.config' -Raw; $x.configuration.system.webServer.globalModules.globalModule | Select-Object name, image"`
条件：无 appcmd 或需直接核对配置文件时使用。
作用：解析 applicationHost.config 并输出全局模块的 name 与 image。
`powershell -NoProfile -Command "Test-Path 'C:\Windows\System32\inetsrv\config\applicationHost.config'; Test-Path 'HKLM:\SYSTEM\CurrentControlSet\Services\W3SVC'; Test-Path 'C:\Windows\System32\inetsrv\appcmd.exe'"`
条件：快速判断本机是否安装 IIS 时使用。
作用：分别输出配置文件、W3SVC 服务键与 appcmd 是否存在。
`reg query "HKLM\SYSTEM\CurrentControlSet\Services\MSSQLSERVER" /v ImagePath`
条件：确认 SQL Server 服务的可执行路径与实例名时使用。
作用：输出 ImagePath 值，形如 sqlservr.exe -sMSSQLSERVER。
`sqlcmd -S localhost -E -W -h -1 -Q "SELECT name FROM master.sys.procedures WHERE OBJECTPROPERTY(object_id,'ExecIsStartup') = 1"`
条件：SQL Server 实例可连接且当前账户有 master 查询权限时使用。
作用：列出启动时自动执行的存储过程；无结果时输出行数提示。
`sqlcmd -S localhost -E -W -h -1 -Q "SELECT name, type_desc FROM master.sys.procedures WHERE is_ms_shipped = 0"`
条件：查找 master 库中非系统自带的存储过程时使用。
作用：列出用户创建的存储过程名与类型，默认 0 行。
`sqlcmd -S localhost -E -W -h -1 -Q "SELECT @@VERSION; SELECT DB_NAME()"`
条件：记录 SQL 版本与默认数据库时使用。
作用：输出 SQL Server 版本串与当前数据库名 master。

## Exchange、MSI 与 BITS

`powershell -NoProfile -Command "Get-ChildItem 'HKLM:\SYSTEM\CurrentControlSet\Services' | Where-Object { $_.PSChildName -match 'MSExchangeTransport' } | Select-Object -ExpandProperty PSChildName"`
条件：判断本机是否安装 Exchange 传输服务时使用。
作用：按名称匹配 MSSExchangeTransport 服务键，未安装时无输出。
`Get-TransportAgent`
条件：Exchange 管理外壳已加载且具备查看权限时使用。
作用：列出传输代理及其启用状态与优先级。
`reg query "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Installer\UserData\S-1-5-18\Products" /s`
条件：查看系统级 MSI 产品注册信息时使用。
作用：递归列出系统账户下已安装产品的 GUID 与 InstallProperties 值。
`msiexec /f <PRODUCT_CODE> /qn`
条件：授权快照主机上验证 MSI 修复入口时使用。
作用：按产品代码触发修复安装；普通用户无权执行时返回 1601/1603 等错误。
`reg query "HKLM\SYSTEM\CurrentControlSet\Services\BITS" /v ImagePath`
条件：核对 BITS 服务配置时使用。
作用：输出 ImagePath 与 svchost 参数。
`bitsadmin /list`
条件：当前用户查看 BITS 队列任务时使用。
作用：列出可见的传输作业；无管理员时只显示当前用户范围。
`powershell -NoProfile -Command "Get-BitsTransfer -AllUsers"`
条件：管理员查询所有用户的 BITS 作业时使用。
作用：列出全量 BITS 作业；非管理员返回 Access is denied。

## 计划任务安全描述符与写入边界

`schtasks /Query /TN "<TASK_NAME>" /XML`
条件：读取指定计划任务 XML（含注册信息与安全上下文）时使用。
作用：输出任务 XML；任务不存在时返回 The system cannot find the file specified.。
`schtasks /Create /TN "<TASK_NAME>" /TR "<CMD>" /SC ONCE /ST 23:59 /RU <RUN_AS> /F`
条件：在授权快照主机上创建临时任务验证时使用。
作用：创建一次性任务；普通用户返回 ERROR: Access is denied.。
`schtasks /Create /TN "<TASK_NAME>" /TR "<CMD>" /SC ONCE /ST 23:59 /RU <RUN_AS> /SD "O:SYG:SYD:(A;;FA;;;SY)(A;;FRFX;;;BA)" /F`
条件：管理员验证任务安全描述符隐藏方式时使用。
作用：以 /SD 指定自定义 SDDL 创建任务；无权限时同样返回 Access is denied.。
`powershell -NoProfile -Command "Register-ScheduledTask -TaskName '<TASK_NAME>' -Action (New-ScheduledTaskAction -Execute '<CMD>') -Trigger (New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(10)) -User '<RUN_AS>' -SDDL 'O:SYG:SYD:(A;;GA;;;SY)' -Force"`
条件：核对 Register-ScheduledTask 是否支持 SDDL 参数时使用。
作用：不支持该参数时返回 A parameter cannot be found that matches parameter name 'SDDL'。
`schtasks /Delete /TN "<TASK_NAME>" /F`
条件：回滚自建计划任务时使用。
作用：删除指定任务；不存在时返回 The system cannot find the file specified.。
`icacls "C:\Windows\System32\Tasks"`
条件：核对任务目录 ACL 时使用。
作用：输出任务目录的访问控制列表，默认 Authenticated Users 只有 CI 写权限。

## 预期输出与失败分支

- 未安装 IIS 时 `applicationHost.config`、`W3SVC`、`appcmd.exe` 均不存在；仅 `inetsrv` 目录存在也可能是残留目录。
- `sqlcmd` 查询默认返回 `(0 rows affected)`、`rc=0`；实例不存在或登录失败时返回连接错误与 `rc=1`。
- `Get-TransportAgent` 在未安装 Exchange 时不可用；服务键匹配无输出。
- `msiexec /f` 在非管理员普通用户下失败，返回错误码 `1601` 或 `1603`；`reg query` 对 UserData\S-1-5-18\Products 可返回多条产品 GUID，部分系统键读取可能因权限失败。
- `bitsadmin /list` 列出作业名、状态与所有者；`Get-BitsTransfer -AllUsers` 非管理员返回 `Access is denied. (0x80070005)`。
- 普通用户 `schtasks /Create` 返回 `ERROR: Access is denied.`、`rc=1`；`Register-ScheduledTask -SDDL` 报参数不存在；`/Query /TN` 对不存在任务返回文件未找到。

## 判读要点

- IIS 模块持久化优先比对 globalModules 与 modules 的 name/image，非默认或指向可写目录的映像需核对来源与签名。
- SQL 启动存储过程用 `OBJECTPROPERTY(object_id,'ExecIsStartup')` 判断，`master.sys.procedures` 没有名为 startup 的列。
- Exchange Transport Agent 通过管理外壳查询，需区分已安装未启用与上级目录权限不足。
- MSI 修复入口关注 Installer\UserData 下的 Products 子键与 InstallProperties；用户无权运行 msiexec 修复时只需记录。
- BITS 作业需管理员查看全量，低权视角会漏掉其他用户的作业。
- 任务 SD 隐藏通过 `/SD` 设置 SDDL 收紧读取权限，普通权限查询 XML 失败是预期现象，应结合管理员视角核对。

## 对应检测观测

- 观测点见 [Windows 启动链检测映射](../Windows启动链全景/检测映射.md)。
- 任务创建对应 Security 4698 与 TaskScheduler 106/200、System 7045；服务与模块加载查 4688 进程创建、Sysmon 7 与 11；BITS 作业查 Microsoft-Windows-BITS-Client/Operational。

## 相关

- 上级索引：[命令卡 README](README.md)；同批：[Windows 冷门启动点](Windows冷门启动点.md)、[检测映射与回滚](检测映射与回滚.md)。
- 已有命令卡：[Windows 权限维持](../../../身份权限/凭据获取与身份攻击/后渗透命令卡/Windows持久化.md)、[Windows 服务管理](../../../Windows/服务管理/README.md)。

## 来源与许可

库内出处：项目补写（MIT）；命令依据隔离靶场 Windows 10 只读枚举（SQL Server 2025 实例、MSI 注册键、任务 ACL）与失败分支验证及官方文档整理。
