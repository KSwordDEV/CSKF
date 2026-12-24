# MSSQL 权限与配置检查

核对 SQL Server 登录与密码策略（`CHECK_POLICY`/`CHECK_EXPIRATION`）、固定服务器角色与服务器级权限、`xp_cmdshell` 与 OLE/CLR 等表面区域配置（Surface Area Configuration）、`TRUSTWORTHY`/跨库所有权链、链接服务器与远程凭据映射，以及服务运行账户。全部使用只读 T-SQL 查询与 Windows 只读服务查询，不执行 `sp_configure` 修改、不启用功能。

适用系统与版本：Microsoft SQL Server 2016–2022（及兼容的 Azure SQL 托管实例部分视图；`sqlcmd` 13–18；固定角色 `sys.configurations`、`sys.linked_logins` 自 SQL Server 2005 起通用） ｜ 权限与前提：查询 `sys.configurations`、`sys.server_permissions` 全量、`xp_readerrorlog` 等需 `VIEW SERVER STATE`/`ALTER SETTINGS`/`CONTROL SERVER` 或 `sysadmin`/`securityadmin`；普通登录可查看部分元数据但受元数据可见性限制（只能看到自己及 `public` 的行） ｜ 完整命令：`sqlcmd -b -Q` 执行 `sys.sql_logins`、`sys.server_role_members`、`sys.server_permissions`、`sys.configurations`、`sys.databases`、`sys.servers`/`sys.linked_logins` 查询与只读 `xp_loginconfig`/`xp_readerrorlog`，配合 `Get-CimInstance Win32_Service` 与 `Get-WinEvent` ｜ 预期输出或字段样例：`value_in_use` 中 `xp_cmdshell`/`clr enabled`/`Ole Automation Procedures` 默认 `0`；`sysadmin` 成员限于授权管理账户 ｜ 失败或空结果判据：查询视图只返回自身行且无报错，可能是元数据可见性过滤而非无其他账号，需用 `sysadmin`/`VIEW SERVER STATE` 复核；`xp_loginconfig` 无返回或权限拒绝时记录未完成 ｜ 对应事件与日志字段：SQL Server `ERRORLOG`（`<SQL_ERRORLOG_PATH>`）中 `Login failed for user`；Windows `Application` 日志提供程序 `MSSQLSERVER` 事件 `<EVENT_ID>` `18456`（登录失败，字段含错误号与 `State` 状态码）与 SQL Server Audit `.sqlaudit` 文件（`sys.fn_get_audit_file` 字段 `action_id`、`statement`、`session_server_principal_name`、`succeeded`） ｜ 来源与许可：Microsoft Learn 官方文档（2026-12-24 核对）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- SQL Server 2016/2017/2019/2022 本地部署或 Windows Server 集群实例；Azure SQL Database 与部分托管实例不支持 `xp_cmdshell`、`xp_loginconfig` 及 `sys.configurations` 中部分本地服务器选项，检查到这些报错应按平台差异归类（不判为配置已关闭或配置异常）。
- `sqlcmd` 版本差异：ODBC 版 `sqlcmd`（13–17）与新版 Go 版 `sqlcmd`（18 及后续）在加密默认行为上不同——18 起默认加密连接；本卡统一加 `-C`（信任服务器证书），若生产要求严格证书链校验且已正确安装 CA 证书，可去掉 `-C` 改用严格验证（不要把 `-C` 当作绕过加密的开关，它仍加密只是跳过证书信任链校验）。
- 表面区域配置（Surface Area Configuration, SAC）：SQL Server 2005 的 `sac.exe` 在后续版本早已弃用，现行核对直接查 `sys.configurations`（对应 SMO `Configuration` 属性）与外围功能相关配置项。

## 权限与前提

- 全程只读。不执行 `EXEC sp_configure 'xp_cmdshell', 1`、`RECONFIGURE`、`ALTER SERVER ROLE` 或 `xp_cmdshell` 命令测试——仅核对 `value_in_use` 是否为 `0/1` 已足够判断功能开关状态。
- 口令安全：优先用 Windows 集成认证 `-E` 在域内已授权跳板机上执行；使用 SQL 登录时写 `-U <USER>` 而不写 `-P`，让 `sqlcmd` 交互提示口令，避免口令进入命令行历史与进程列表（非交互脚本可临时设 `SQLCMDPASSWORD` 环境变量，用后清除）。
- 占位符：`<TARGET_IP>`（实例地址，示例 `192.0.2.40`）、`<MSSQL_PORT>`（默认 `1433`，命名实例需注意动态端口）、`<USER>`（SQL 登录名占位符）、`<AUDIT_PATH>`（SQL Server Audit 文件目录或文件通配路径占位符，如 `<AUDIT_DIR>\*.sqlaudit`）、`<SQL_ERRORLOG_PATH>`（`ERRORLOG` 文件完整路径占位符）、`<LOG_PATH>`、`<EVENT_ID>`。
- SQL Server 审计文件（`.sqlaudit`）为二进制格式，需用 `sys.fn_get_audit_file` 读取；该函数本身只读，但大量审计文件全量扫描很慢，务必加 `TOP` 与 `WHERE` 限制。

## 完整命令

### 1. 连接方式选择（在已授权管理终端执行）

```powershell
# 方式 A：Windows 集成认证（推荐，无口令出现在命令行）。
sqlcmd -S tcp:<TARGET_IP>,<MSSQL_PORT> -E -C -b -Q "SET NOCOUNT ON; SELECT SUSER_SNAME() AS login_name, @@SERVERNAME AS server_name, SERVERPROPERTY('ProductVersion') AS product_version;"

# 方式 B：SQL 登录（不写 -P，交互式输入口令）。
sqlcmd -S tcp:<TARGET_IP>,<MSSQL_PORT> -U <USER> -C -b -Q "SET NOCOUNT ON; SELECT SUSER_SNAME() AS login_name;"
```

参数就地说明：`-S tcp:...` 明确走 TCP 并指定端口（端口号前是英文逗号）；`-E` 使用 Windows 身份验证；`-C` 信任服务器证书；`-b`（on error batch abort）遇到 SQL 错误时中止并以非零退出码退出，方便脚本判断检查是否真正执行成功（不加 `-b` 时 T-SQL 报错后 `sqlcmd` 仍可能返回 `0`）；`-Q` 执行完即退出。

### 2. 登录、角色与服务器级权限（保存为查询批处理执行，或用 -Q 单行调用）

将下列 SQL 保存到审计工作机 `<SQL_CHECK_SQL>`（纯 SELECT，不含写操作），执行：

```powershell
sqlcmd -S tcp:<TARGET_IP>,<MSSQL_PORT> -E -C -b -W -s "|" -i <SQL_CHECK_SQL> -o <SQL_CHECK_OUT>
```

`<SQL_CHECK_SQL>` 内容（`SET NOCOUNT ON` 减少 `-b` 下的输出干扰，`-W` 去尾随空格，`-s "|"` 用竖线分隔列）：

```sql
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;  -- 只读系统元数据，避免元数据查询与DDL竞争锁

-- 1) 服务器主体与登录状态：SQL 登录、Windows 登录/组与服务器角色。
SELECT principal_id, name, type_desc, is_disabled, create_date, modify_date, default_database_name
FROM sys.server_principals
WHERE type_desc IN (N'SQL_LOGIN', N'WINDOWS_LOGIN', N'WINDOWS_GROUP', N'SERVER_ROLE')
ORDER BY is_disabled, type_desc, name;

-- 2) SQL 登录口令策略与过期策略：is_policy_checked=0 表示不强制 Windows 密码复杂度/长度策略。
SELECT name, is_disabled, is_policy_checked, is_expiration_checked, create_date, modify_date
FROM sys.sql_logins
ORDER BY is_policy_checked, is_disabled, name;

-- 3) 固定服务器角色成员（重点 sysadmin、securityadmin、serveradmin、setupadmin）。
SELECT r.name AS server_role, p.name AS member_name, p.type_desc, p.is_disabled
FROM sys.server_role_members m
JOIN sys.server_principals r ON r.principal_id = m.role_principal_id
JOIN sys.server_principals p ON p.principal_id = m.member_principal_id
WHERE r.name IN (N'sysadmin', N'securityadmin', N'serveradmin', N'setupadmin',
                 N'processadmin', N'dbcreator', N'diskadmin')
ORDER BY r.name, p.name;

-- 4) 未通过角色授予的高危服务器级权限：CONTROL SERVER 等效超级管理员；注意检查 public（grantee_principal_id=0）。
SELECT ISNULL(grantee.name, N'public_or_unknown') AS grantee_name,
       perm.permission_name, perm.state_desc, perm.class_desc
FROM sys.server_permissions perm
LEFT JOIN sys.server_principals grantee ON grantee.principal_id = perm.grantee_principal_id
WHERE perm.permission_name IN (N'CONTROL SERVER', N'ALTER SETTINGS', N'ALTER ANY LOGIN',
                               N'ALTER ANY SERVER ROLE', N'SHUTDOWN', N'UNSAFE ASSEMBLY')
ORDER BY perm.permission_name, grantee_name;

-- 5) 登录审计级别：返回列 config_value 常见为 none / failure / all / success（viewable via xp_loginconfig）。
EXEC master.dbo.xp_loginconfig N'audit level';
```

参数就地说明：`SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED` 只作用于本次只读元数据会话，不修改服务器全局配置，仅防止查询期间与 DDL/系统目录更新互相阻塞（用于离线巡检脚本即可，若对脏读元数据极敏感可去掉该行）；`sys.sql_logins` 仅含 SQL Server 身份验证登录（`type = 'S'`），Windows 登录不受 SQL Server 口令策略控制；`xp_loginconfig 'audit level'` 返回结果集列名通常为 `name`/`config_value`（两列，字段值形如 `all`、`failure`、`none`），它是只读配置查看存储过程，不同于改配置的 `xp_loginconfig` 双参数写调用（双参数修改调用也不要用）。

### 3. 表面区域配置、TRUSTWORTHY 与链接服务器（SQL）

```sql
SET NOCOUNT ON;

-- 1) 表面区域配置：value_in_use 才是当前生效值（value 是配置值，若未 RECONFIGURE 二者可能不同）。
SELECT name, configuration_id, value, value_in_use
FROM sys.configurations
WHERE name IN (N'xp_cmdshell', N'Ole Automation Procedures', N'clr enabled',
               N'remote admin connections', N'remote access', N'ad hoc distributed queries',
               N'Database Mail XPs', N'scan for startup procs', N'show advanced options',
               N'cross db ownership chaining')
ORDER BY name;

-- 2) 各数据库 TRUSTWORTHY、跨库链、状态与库属主登录名（重点查用户库 is_trustworthy_on=1 且属主映射到 sysadmin）。
SELECT database_id, name, is_trustworthy_on, is_db_chaining_on, state_desc,
       SUSER_SNAME(owner_sid) AS owner_login
FROM sys.databases
ORDER BY database_id;

-- 3) 链接服务器基本信息与 RPC/数据访问开关。
SELECT server_id, name, product, provider, data_source,
       is_linked, is_data_access_enabled, is_rpc_out_enabled
FROM sys.servers
WHERE is_linked = 1
ORDER BY name;

-- 4) 链接服务器登录映射：local_principal_id=0 表示未单独映射的本地用户都走这条默认映射。
SELECT s.name AS linked_server, l.local_principal_id,
       ISNULL(p.name, N'ALL_LOCAL_OR_PUBLIC_DEFAULT') AS local_principal_name,
       l.uses_self_credential, l.remote_name
FROM sys.linked_logins l
JOIN sys.servers s ON s.server_id = l.server_id
LEFT JOIN sys.server_principals p ON p.principal_id = l.local_principal_id
ORDER BY s.name, l.local_principal_id;

-- 5) 最近 20 条登录失败记录（依赖 xp_readerrorlog 执行权限，ERRORLOG 编号 0 为当前活动日志）。
EXEC master.dbo.xp_readerrorlog 0, 1, N'Login failed', NULL, NULL, NULL, N'desc';
```

判读要点（就地说明）：

- `xp_cmdshell`、`clr enabled`、`Ole Automation Procedures`（OLE 自动化 `sp_OACreate` 系列）生产默认一般为 `0`；`value_in_use = 1` 说明具备对应权限的调用方可通过 SQL 执行操作系统命令、加载非托管程序集或创建 COM 对象——还要看谁拥有 `EXECUTE` 权限或 `sysadmin` 身份（`xp_cmdshell` 默认仅 `sysadmin` 可执行，代理账户 `##xp_cmdshell_proxy_account##` 存在与否也会影响执行账户）。
- `remote admin connections`（DAC 专用管理员连接）为 `1` 允许本机/远程专用连接（远程 DAC 仍需 `remote admin connections = 1`），主要用于紧急排障，检查是否长期开放给非必要网段。
- `is_trustworthy_on = 1`：`msdb` 默认即为 `1`（SQL Server 安装默认，支撑 Agent 作业相关机制），不要把 `msdb` 的默认值误报成篡改；但用户库若为 `1` 且其 `owner_login` 属于 `sysadmin` 固定角色，持有该库 `dbo` 的用户可借上下文切换创建存储过程冒充服务器级权限（经典 `TRUSTWORTHY` 提权链）。
- 链接服务器：`is_rpc_out_enabled = 1` 允许 `EXEC (...) AT [链接服务器]` 远程执行 T-SQL；`uses_self_credential = 0` 且 `remote_name` 非空时，所有映射到该行的本地用户都会以固定 `remote_name` 身份访问远端实例。如果该远端身份权限很高（例如远端 `sa` 或远端 `sysadmin` 成员）且 `local_principal_id = 0`，本地任何普通登录都能通过该链接服务器借高权限跳板到远端实例（横向移动与权限放大面）。

### 4. Windows 服务账户与事件日志检查（在数据库本机 PowerShell 执行）

```powershell
# 1) SQL Server 与 SQL Agent 服务的运行账户与二进制路径（重点看是否用 LocalSystem 运行）。
Get-CimInstance Win32_Service |
    Where-Object { $_.Name -like 'MSSQL*' -or $_.Name -eq 'SQLSERVERAGENT' -or $_.Name -like 'SQLAgent*' } |
    Select-Object Name, State, StartMode, StartName, PathName

# 2) Application 日志中 SQL Server 登录失败事件（MSSQLSERVER 提供程序，事件 ID 18456；命名实例提供程序名为 MSSQL$<INSTANCE>）。
Get-WinEvent -FilterHashtable @{ LogName = 'Application'; Id = 18456 } -MaxEvents 30 -ErrorAction SilentlyContinue |
    Where-Object { $_.ProviderName -like 'MSSQL*' } |
    Select-Object TimeCreated, Id, ProviderName, Message | Format-List
```

## 预期输出或字段样例

`sys.configurations` 合成样例（列分隔为 `|`）：

```text
xp_cmdshell|153|1|1
Ole Automation Procedures|...|0|0
remote admin connections|163|0|0
```

`sys.sql_logins` 风险样例（合成）：

```text
login_legacy|0|0|0|<CREATE_DATE>|<MODIFY_DATE>
login_ops|0|1|1|<CREATE_DATE>|<MODIFY_DATE>
```

第一行 `is_policy_checked = 0` 且 `is_disabled = 0` 表示该 SQL 登录不检查密码复杂度（常见于旧应用兼容性设置，需业务确认能否开启策略并轮换强口令）。

`xp_loginconfig 'audit level'` 合成输出：

```text
name        config_value
audit level all
```

`sys.linked_logins` 风险样例（合成）：

```text
linked_server|local_principal_id|local_principal_name|uses_self_credential|remote_name
LINK_REMOTE_01|0|ALL_LOCAL_OR_PUBLIC_DEFAULT|0|<REMOTE_PRIV_LOGIN>
```

含义：所有没有单独映射条目的本地登录都以固定远端账户 `<REMOTE_PRIV_LOGIN>` 连接 `LINK_REMOTE_01`。

`18456` 事件消息文本结构（合成示例）：

```text
Login failed for user '<USER>'. Reason: Password did not match that for the login provided. [CLIENT: <TARGET_IP>]
```

错误日志与 18456 中的 `Reason:` 与 `State` 对应常见原因（有把握的经典取值）：

- `Reason: Could not find a login matching the name provided.` → 登录名不存在（对应探测枚举或配置写错登录名）。
- `Reason: Password did not match that for the login provided.` → 口令错误（常见于爆破或应用旧口令重试）。
- `Reason: Server is configured for Windows authentication only.`（混合模式关闭）→ 试图用 SQL 登录连接只开 Windows 认证（仅 Windows 认证模式）的实例。
- `State` 为数字字段（如常见口令错误对应的 `State: 8` 是公开资料常见映射，但 Microsoft 官方提醒部分状态码随版本合并调整，写规则时优先匹配 `Reason` 文本或错误日志原文，不单独依赖 `State` 数值下结论）。

## 失败或空结果判据

- `sqlcmd` 报 `SQL Server Network Interfaces: Error Locating Server/Instance Specified` 或 `A network-related or instance-specific error`（HRESULT `0x800...`）→ 网络不可达、TCP 端口错误、SQL Browser UDP 1434 未放通或实例命名错误；先用 `Test-NetConnection <TARGET_IP> -Port <MSSQL_PORT>` 测 TCP 端口连通性（只测 TCP，不改系统状态）。
- `sqlcmd` 报 `Login failed for user`（或 `-b` 下退出码非 0）→ 登录凭据无效或账号被禁用（`is_disabled = 1`）；检查是否误把 Windows 域账号当作 SQL 登录（用 SQL 登录 `-U` 会尝试 SQL 认证，Windows 域用户应加 `-E` 或不加 `-U`）。
- 查 `sys.sql_logins` 只返回自己的一行，或 `sys.configurations` 空集/少行 → SQL Server 元数据可见性限制：无 `VIEW SERVER STATE` 时普通用户看不到服务器配置与别人的登录信息；必须在报告中注明「权限受限导致覆盖不全」，换持 `VIEW SERVER STATE`（或 `sysadmin`）账号重跑。
- `xp_loginconfig` 报 `The EXECUTE permission was denied on the object 'xp_loginconfig'` 或在 Azure SQL Database 报对象不存在 → 权限不足或平台不支持；改用 Windows 注册表/实例审计设置由 DBA 核对，不要尝试授予权限后继续。
- `xp_readerrorlog` 空结果 → 可能是最近 `ERRORLOG` 刚轮转且还没有登录失败（或登录审计设为只记录成功/不记录，见 `login auditing` 结果）；把 `ERRORLOG` 序号 `0` 换成 `1`（上一个归档）只读重查，或改查 Windows `Application` 日志 `18456`（注意 Windows 事件日志也可能因未配置 SQL Server 审核失败到 Windows 日志而缺记录，SQL Server 错误日志始终按 login auditing 配置记录）。
- `sys.linked_logins` 返回 0 行 → 只说明没有任何显式映射行；若 `sys.servers` 有 `is_linked = 1` 的链接服务器，默认映射行为取决于建立链接服务器时 `sp_addlinkedserver`/`sp_addlinkedsrvlogin` 的参数与 `public` 映射，需结合 `sys.servers` 和实际测试权限复核，不可直接判定「无外部连接」。

## 对应事件与日志字段

- SQL Server 错误日志 `<SQL_ERRORLOG_PATH>`：默认文件名 `ERRORLOG`（当前活动）与 `ERRORLOG.1`–`ERRORLOG.6`（历史归档，默认滚动 6 个归档加当前，实际归档数由实例启动参数 `-n` 或 SQL Server 配置决定），纯文本 UTF-16/UTF-8（SQL Server 版本与启动参数决定编码，读取用 `Get-Content` 自动或按编码处理）。文本行字段大致为日期时间、进程标签（如 `Logon`、`Server`）与消息正文：`Login failed for user '<USER>'. Reason: ... [CLIENT: <IP>]`；SQL 登录成功审计开启时记录 `Login succeeded for user '<USER>'...` 类文本（具体措辞按版本核对）。
- Windows `Application` 事件日志：提供程序 `MSSQLSERVER`（命名实例为 `MSSQL$<INSTANCE>`），`<EVENT_ID>` = `18456`（登录失败）；`Message` 字段解析出 `User`（`for user '...'` 引号内文本）、`Reason`（冒号后原因文本）与源 IP（`[CLIENT: <IP>]` 内地址）。`18454`（登录成功类审计）仅在启用了对应登录审核时产生，写规则前写卡核对目标是否产生。
- SQL Server Audit（`sys.server_audits` 配置的文件审计）：
  - 元数据表：`sys.server_audits`（`name`、`audit_file_path`、`status`）、`sys.server_audit_specifications` 与 `sys.server_audit_specification_details`（`audit_action_name` 字段是动作名称，如 `LOGIN CHANGE PASSWORD`/`SERVER ROLE MEMBER CHANGE` 等——具体动作字符串以目标 `sys.server_audit_specification_details` 实查为准）、`sys.database_audit_specification_details`（库级动作）。
  - 读取函数：`SELECT TOP (100) event_time, session_server_principal_name, database_principal_name, server_instance_name, database_name, schema_name, object_name, action_id, class_type, statement, succeeded FROM sys.fn_get_audit_file(N'<AUDIT_PATH>', DEFAULT, DEFAULT);` 字段含义：`event_time` 事件时间、`action_id` 两字符动作码（如权限/角色变更相关代码，写规则前按实查 `action_id` 与 `statement` 对应关系确认，不凭猜测写死码值）、`session_server_principal_name` 发起会话的服务器主体、`object_name` 目标对象、`statement` 执行的 SQL 语句文本、`succeeded` 是否成功（`1`/`0`）。因此检测规则建议优先匹配 `statement` 关键词与 `succeeded = 1`，比单独硬编码 `action_id` 更稳。
- 数据库服务层事件本身**不产生** Windows `Security` 日志 `4624`/`4625`（那是 Windows 操作系统登录事件）；`xp_cmdshell` 派生的子进程若在主机开启进程创建审核或 Sysmon，会表现为 SQL Server 服务进程（如 `sqlservr.exe`）派生 `cmd.exe`/`powershell.exe` 的 `4688` 或 Sysmon `1` 事件（字段 `ParentImage`、`Image`、`CommandLine`），这一主机侧关联对发现已滥用 `xp_cmdshell` 很有价值。

## 来源与许可

- 来源：Microsoft Learn 官方文档：
  - 服务器级角色与权限：<https://learn.microsoft.com/en-us/sql/relational-databases/security/authentication-access/server-level-roles>、`sys.server_role_members` <https://learn.microsoft.com/en-us/sql/relational-databases/system-catalog-views/server-role-members-transact-sql>、`sys.server_permissions` <https://learn.microsoft.com/en-us/sql/relational-databases/system-catalog-views/sys-server-permissions-transact-sql>。
  - `sys.sql_logins`（`is_policy_checked`/`is_expiration_checked`）<https://learn.microsoft.com/en-us/sql/relational-databases/system-catalog-views/sys-sql-logins-transact-sql> 与密码策略 <https://learn.microsoft.com/en-us/sql/relational-databases/security/password-policy>。
  - `sys.configurations` 与表面区域配置（外围应用配置器说明）<https://learn.microsoft.com/en-us/sql/relational-databases/system-catalog-views/sys-configurations-transact-sql>、`xp_cmdshell` <https://learn.microsoft.com/en-us/sql/relational-databases/system-stored-procedures/xp-cmdshell-transact-sql>、`xp_loginconfig` <https://learn.microsoft.com/en-us/sql/relational-databases/system-stored-procedures/xp-loginconfig-transact-sql>。
  - `TRUSTWORTHY` 数据库属性 <https://learn.microsoft.com/en-us/sql/relational-databases/databases/database-properties-dialog-box-general-page> 或 `ALTER DATABASE SET TRUSTWORTHY` <https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-database-transact-sql-set-options>；`sys.databases` <https://learn.microsoft.com/en-us/sql/relational-databases/system-catalog-views/sys-databases-transact-sql>。
  - 链接服务器与 `sys.linked_logins` <https://learn.microsoft.com/en-us/sql/relational-databases/system-catalog-views/sys-linked-logins-transact-sql>。
  - `sqlcmd` 工具参考 <https://learn.microsoft.com/en-us/sql/tools/sqlcmd/sqlcmd-utility>；`xp_readerrorlog` 错误日志 <https://learn.microsoft.com/en-us/sql/relational-databases/system-stored-procedures/xp-readerrorlog-transact-sql>；`fn_get_audit_file` <https://learn.microsoft.com/en-us/sql/relational-databases/system-functions/sys-fn-get-audit-file-transact-sql>；登录失败事件错误 `MSSQLSERVER_18456` <https://learn.microsoft.com/en-us/sql/relational-databases/errors-events/mssqlserver-18456-database-engine-error>。
  - 版本：SQL Server 2016–2022 现行文档；取得时间：2026-12-24；许可：Microsoft 文档按其站点使用条款提供，仅作事实核对；适用条件：已获授权实例只读检查，严禁在巡检中开启 `xp_cmdshell` 或执行命令执行测试。
- 项目补写部分（SQL 组合、字段判读、TRUSTWORTHY 边界与链接映射风险分析）：MIT，见 [来源及许可说明](../参考资料/来源说明/本项目自写片段.md)。
- 库内相关阅读：[数据库总览](../数据库/README.md)、[数据库证书与加密](加密配置.md)、[数据库备份与恢复验证](备份恢复.md)、[数据库日志检测规则](数据库检测规则.md)。

## 证据状态

证据状态：文档核对。系统视图列名、`sqlcmd` 参数与存储过程签名按 Microsoft Learn 核对；未在真实 SQL Server 实例执行 `sqlcmd` 或触发登录失败事件，`State` 码与部分成功登录事件语义已注明需按目标核对。
