# Exchange 与邮件服务命令（R-WIN-24）

- 服务：Microsoft Exchange Server PowerShell 远程管理、邮箱权限与 NSPI 目录查询 ｜ 端口：443/tcp（HTTPS/PowerShell）、5985/tcp 或 5986/tcp（WinRM HTTP/HTTPS）、135/tcp（RPC）、389/636/tcp（LDAP/LDAPS） ｜ 动作：枚举邮箱与收件人、核对邮箱代理/完全访问权限、管理层角色分配与 NSPI 查询 ｜ 工具：Exchange PowerShell cmdlets（`Get-Mailbox`、`Get-Recipient`、`Get-MailboxPermission`、`Get-ManagementRoleAssignment`）、`impacket-exchanger` ｜ 适用系统与版本：Exchange Server 2016/2019 PowerShell 管理环境；Kali Linux Impacket v0.13.1（`exchanger.py`） ｜ 前提：已获授权 Exchange/邮件测试范围；具备 Exchange 远程 PowerShell 或目录查询权限；相关 HTTPS/RPC/LDAP 端口可达 ｜ 占位符：`<EXCHANGE_SERVER>`、`<DOMAIN>`、`<USER>`、`<PASSWORD>`、`<NTHASH>`、`<MAILBOX>`、`<TARGET_USER>`、`<ROLE>`、`<OUTPUT_FILE>` ｜ 证据状态：文档核对

## Exchange PowerShell 枚举与权限核对

`Get-Mailbox -Identity '<MAILBOX>' | Format-List Name,PrimarySmtpAddress,Database,ServerName`
条件：已通过授权管理员或测试账户建立 Exchange 远程 PowerShell 会话，需要核对单个邮箱属性时使用。
作用：显示邮箱名称、主 SMTP 地址、数据库与所在服务器，便于确认目标与测试范围。
`Get-Mailbox -ResultSize 100 | Select-Object Name,PrimarySmtpAddress,ServerName,RecipientTypeDetails`
条件：需要盘点可见邮箱对象时使用。
作用：限制返回数量并列出关键属性；`-ResultSize` 控制结果规模，避免无界查询。
`Get-Recipient -ResultSize 100 | Select-Object Name,RecipientType,PrimarySmtpAddress`
条件：需要枚举用户、组、联系人与资源邮箱等收件人对象时使用。
作用：从统一收件人视角查看对象类型与地址；结果受当前角色组权限限制。
`Get-MailboxPermission -Identity '<MAILBOX>' | Where-Object { $_.User -notlike 'NT AUTHORITY\SELF' }`
条件：需要核对邮箱完全访问/发送身份等代理权限时使用。
作用：过滤默认自访问项，显示其他主体的邮箱访问权限。
`Get-MailboxFolderPermission -Identity '<MAILBOX>:\Calendar' -User '<TARGET_USER>'`
条件：需要查看指定用户对目标邮箱文件夹的权限时使用。
作用：返回 Calendar 等文件夹上的权限级别；可替换文件夹名以检查其他默认文件夹。
`Get-ManagementRoleAssignment -Role '<ROLE>' -GetEffectiveUsers | Select-Object Name,EffectiveUserName,Role`
条件：需要核对指定管理角色及其有效用户时使用。
作用：显示角色指派的实际生效账户，用于审计权限范围。
`Get-ManagementRoleAssignment -Role '<ROLE>' -GetEffectiveUsers -Server '<EXCHANGE_SERVER>'`
条件：需要限定到指定 Exchange 服务器查询角色时使用。
作用：在指定服务器上下文读取角色指派；不同 Exchange 版本参数支持可能不同。
`Add-MailboxPermission -Identity '<MAILBOX>' -User '<TARGET_USER>' -AccessRights FullAccess -InheritanceType All`
条件：仅在已获书面授权的 Exchange 靶场需要验证权限授予流程时使用。
作用：给测试用户授予邮箱 FullAccess；这是修改操作，执行前保存现有权限作为基线并在测试后撤销。

## NSPI 与目录查询

`impacket-exchanger -rpc-hostname <EXCHANGE_SERVER> '<DOMAIN>/<USER>:<PASSWORD>@<EXCHANGE_SERVER>' nspi`
条件：Linux 客户端已安装 Impacket v0.13.1，已获授权测试 Exchange 账户且目标 NSPI 服务可达时使用。
作用：通过 NSPI 接口执行目录查询；`-rpc-hostname` 用于在目标地址与 RPC 主机名不同时显式指定主机名。
`impacket-exchanger -rpc-hostname <EXCHANGE_SERVER> '<DOMAIN>/<USER>@<EXCHANGE_SERVER>' nspi -hashes :<NTHASH>`
条件：已持有有效 NTLM 哈希且授权验证哈希认证路径时使用。
作用：以哈希认证访问 NSPI；成功或失败分支应记录 RPC/认证细节。
`impacket-exchanger -h`
条件：需要核对当前 Impacket 版本的 `nspi` 参数、认证方式与 `-rpc-hostname` 行为时使用。
作用：显示工具用法；不同版本参数可能有差异，执行前先核对本机帮助。

## 本机测量与判读说明

本机 Windows PowerShell 7.4.15 未加载 Exchange 管理模块，已核对 `Get-Mailbox`、`Get-ExMailbox`、`Get-Recipient`、`Set-Mailbox`、`Add-MailboxPermission`、`New-ManagementRoleAssignment` 在当前主机均不存在（模块列表只有 ActiveDirectory 1.0.1.0），这是非 Exchange 主机的环境限制；`Get-ADUser` 等基础目录命令存在。WSL Kali 已核对 Impacket v0.13.1 `exchanger.py` 存在并显示 `nspi` 子命令与 `-rpc-hostname`、`-basic` 及认证选项帮助。本机没有授权 Exchange Server，因此本卡证据按文档核对；实际命令需在授权 Exchange 靶场验证。

## 预期输出与失败分支

- `The term 'Get-Mailbox' is not recognized`：当前 PowerShell 未连接 Exchange 管理环境或未安装 Exchange 管理模块；这是普通 Windows 主机上的常见结果。
- `Connecting to remote server failed`、`WinRM cannot complete the operation`：远程 PowerShell/WinRM 端口 5985/5986 或 443 不可达、证书不匹配或账户没有远程管理权限。
- `Access is denied`、`The client does not have sufficient permission`：当前账户缺少对应管理角色或 RBAC 范围；核对角色分配与测试授权。
- `Get-MailboxPermission` 返回大量 `NT AUTHORITY\SELF`：这是默认自权限，应使用过滤条件区分真实委派；过滤后为空不代表没有其他代理。
- `impacket-exchanger` 报 `rpc_s_access_denied`、`nca_s_...` 或连接超时：NSPI/RPC 端口、认证方式、主机名或防火墙限制；确认 `-rpc-hostname` 与目标 FQDN。
- 权限授予/撤销失败：角色权限不足、对象被保护或参数版本不匹配；修改失败时应根据基线核验，避免重复操作。

## 对应检测观测

- Exchange 管理日志：Exchange 管理审计日志中的 cmdlet 调用（如 `Get-Mailbox`、`Add-MailboxPermission`、`Get-ManagementRoleAssignment`）与管理员审计事件；关注非授权账户批量枚举或权限变更。
- 目录与邮箱权限：Active Directory 4662/5136（对象属性修改）、Exchange 邮箱权限变更事件；`FullAccess`/`SendAs` 之类权限变动应在变更管理内有记录。
- 网络：443/tcp、5985/5986/tcp、135/tcp、389/636/tcp 与 NSPI 端点访问；来自异常主机的短时大量邮箱查询或 NSPI 请求需要与正常客户端流量区分。
- 端点：PowerShell 脚本块日志、Exchange 管理会话、`impacket-exchanger` Python 进程与命令行参数；关注 NSPI 工具携带的哈希/口令认证选项。

## 来源与许可

- Microsoft Exchange PowerShell cmdlets 文档：`Get-Mailbox`、`Get-Recipient`、`Get-MailboxPermission`、`Get-MailboxFolderPermission`、`Get-ManagementRoleAssignment`、`Add-MailboxPermission` 用法；Windows PowerShell 7.4.15 本机模块不存在分支已核对（2026-12-23）。
- Impacket v0.13.1（Kali Linux 本机安装）：`exchanger.py -h` 与 `nspi` 子命令参数核对（2026-12-23）；本机未运行 Exchange，实际查询需在授权靶场验证。
- 相关导航：[Windows 横向命令卡](README.md) ｜ [AD 枚举命令](AD枚举.md) ｜ [横向检测映射](../../检测映射.md) ｜ [Windows 日志分析](../../../../../检测响应/Windows日志分析/README.md) ｜ [RED-HANDOFF](../../../../../../RED-HANDOFF.md)
- 许可：Impacket 按其 BSD 风格许可；Microsoft 文档按 CC BY 4.0；本卡仅用于已授权测试与防御验证。
