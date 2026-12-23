# Exchange 与混合身份（R-LAT-08）

- 服务：Exchange NSPI/邮箱权限、ADFS 联合身份与 Entra Connect 同步 ｜ 端口：443/tcp、5985/tcp、5986/tcp、135/tcp、389/tcp、636/tcp ｜ 动作：查询目录与邮箱权限、核对 ADFS 依赖方信任和同步连接器 ｜ 工具：`impacket-exchanger`、Exchange PowerShell cmdlets、ADFS PowerShell、Entra Connect PowerShell ｜ 适用系统与版本：Exchange Server 2016/2019、Windows Server ADFS 与 Entra Connect 管理环境；Kali GNU/Linux Rolling（Impacket 0.13.1） ｜ 前提：仅限明确授权的 Exchange 与混合身份靶场；具备管理或目录查询权限；相关模块、端口与证书链可用 ｜ 占位符：`<TARGET_IP>`、`<DOMAIN>`、`<USER>`、`<PASSWORD>`、`<RPC_HOSTNAME>`、`<MAILBOX>`、`<RELYING_PARTY>`、`<CONNECTOR_NAME>` ｜ 证据状态：文档核对

## Exchange 与混合身份枚举

`impacket-exchanger -rpc-hostname <RPC_HOSTNAME> '<DOMAIN>/<USER>:<PASSWORD>@<TARGET_IP>' nspi`
条件：Linux 客户端已安装授权使用的 Impacket 0.13.1，且目标 Exchange NSPI 与 RPC 端口可达时使用。
作用：通过 NSPI 执行目录查询，适用于核对地址列表、收件人与邮件相关属性；`-rpc-hostname` 用于目标地址与 RPC 服务主机名不一致的情况，失败时需核对主机名与 RPC 端口。

`Get-Mailbox -Identity '<MAILBOX>' | Format-List Name,PrimarySmtpAddress,ServerName`
条件：已建立 Exchange 远程 PowerShell 会话，且当前测试账号具备读取邮箱对象的角色权限时使用。
作用：查看指定邮箱的名称、主 SMTP 地址和所在服务器，确认目标对象与测试范围；模块未加载或非 Exchange 主机上会直接报命令不存在。

`Get-MailboxPermission -Identity '<MAILBOX>' | Where-Object { $_.User -notlike 'NT AUTHORITY\SELF' }`
条件：需要核对邮箱代理访问权限、完全访问权限等非默认权限时使用。
作用：过滤默认自访问项并列出其他主体的邮箱权限；过滤后为空只说明没有非默认条目可读，需结合角色权限与 Exchange 管理日志复核。

`Get-AdfsProperties | Select-Object HostName,DisplayName,EnableAutoCertificateRollover`
条件：在已安装 ADFS PowerShell 模块的授权联邦服务器上执行，且账号具备读取 ADFS 配置权限时使用。
作用：读取联合身份服务基础属性，用于核对联合服务名称、显示名称和证书轮换设置；读取配置不代表存在配置缺陷。

`Get-AdfsRelyingPartyTrust | Where-Object { $_.Identifier -like '*<RELYING_PARTY>*' } | Select-Object Name,Identifier,Enabled`
条件：需要检查 ADFS 中指定依赖方信任及启用状态时使用。
作用：筛选联合身份验证信任列表与标识符，辅助核对应用接入范围；`<RELYING_PARTY>` 应填写授权范围内的应用标识或名称片段。

`Get-ADSyncConnector | Where-Object { $_.Name -like '*<CONNECTOR_NAME>*' }`
条件：在已安装 Entra Connect 管理模块的同步服务器上执行，且需要查询同步连接器配置时使用。
作用：筛选指定连接器并查看同步拓扑中的连接器信息；仅查询配置，不执行同步或修改连接器属性。

`Get-ADSyncScheduler | Select-Object SyncCycleEnabled,NextSyncCyclePolicyType,NextSyncCycleStartTimeInUTC`
条件：需要核对同步计划状态与下一轮同步时间时使用。
作用：读取 Entra Connect 同步计划设置；计划属性需结合服务器时区与产品版本解释，未安装模块时会报命令不存在。

判读：Exchange 权限与 NSPI 细节见 [Exchange 命令](../Windows横向/Exchange命令.md)；混合身份中的登录、令牌与 Graph 查询路径可参考 [ROADtools](../../../../../云与容器/云SaaS红队/命令卡/云工具命令卡/ROADtools.md) 和 [身份日志读取](../../../../../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/身份日志读取.md)。本机未加载 Exchange、ADFS、Entra Connect 模块，仅核对 Impacket 0.13.1 的 `exchanger.py` 与 `nspi` 帮助，因此本卡按文档核对。

## 预期输出与失败分支

- `The term 'Get-Mailbox' is not recognized` 或 ADFS/ADSync cmdlet 不存在：当前主机未安装对应管理模块或不在管理服务器；这是环境限制，不是目标防护结论。
- Exchange 远程 PowerShell 连接失败：WinRM/HTTPS 端口、证书信任、权限和会话配置不满足；核对 5985/5986 或 443 与 Subject 名称。
- `impacket-exchanger` 报 `rpc_s_access_denied`、连接超时或 NSPI 错误：检查 `<RPC_HOSTNAME>`、目标地址、认证方式及 TCP 135/RPC 动态端口。
- `Get-MailboxPermission` 返回大量 `NT AUTHORITY\SELF`：属于默认自权限，使用过滤条件区分真实代理；过滤后为空需检查读取权限。
- `Get-AdfsProperties` 访问拒绝：当前账号缺少 ADFS 服务器本地管理或委派权限；核对执行主机和角色。
- 连接器名称筛选为空：确认 `<CONNECTOR_NAME>` 与显示名称匹配，或先无筛选列出连接器再核对。

## 对应检测观测

- Exchange：管理审计日志中的 cmdlet 调用、邮箱权限变动（FullAccess/SendAs）、NSPI 连接与异常收件人查询。
- 域控/ADFS：4624/4625/4768/4769 认证、ADFS 管理事件与联合身份信任配置变更。
- Entra Connect：同步服务事件、连接器配置读取、同步周期异常与管理员操作日志。
- 网络：443、5985/5986、135 与 LDAP/LDAPS 访问，来自非管理网段的 Exchange、ADFS、同步服务器连接。

## 来源与许可

- 本机核对 Kali GNU/Linux Rolling 中 Impacket 0.13.1 `exchanger.py` 的 `nspi` 与 `-rpc-hostname` 帮助；Windows PowerShell 7.4.15 中核对 Exchange/ADFS/ADSync 模块缺失的失败分支。
- Microsoft Learn：Exchange 远程 PowerShell、`Get-Mailbox`、`Get-MailboxPermission`、ADFS `Get-AdfsProperties`/`Get-AdfsRelyingPartyTrust`、Entra Connect `Get-ADSyncConnector`/`Get-ADSyncScheduler` 文档。
