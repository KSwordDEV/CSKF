# Windows LAPS 与 gMSA 凭据管理

## 标题与范围

本专题拆解 Windows Local Administrator Password Solution（Windows LAPS）与组托管服务账户（gMSA）的凭据读取权限、轮换流程、旧版/新版差异、gMSA 密码读取服务与权限条件，以及审计与加固核对点。范围限于 AD 侧的架构属性、扩展权限、策略开关、事件日志与成员主机取密前提；不给出直接读取或导出明文口令的利用命令，不对真实第三方域执行操作。

全部结论来自 Microsoft 官方文档固定提交的静态阅读，未搭建域、未执行 PowerShell cmdlet 或日志查询；证据状态为 `静态摘录`。相邻专题：[域内持久化](../域内持久化/README.md)（含 DSRM 口令备份策略交叉引用）。

## 机制与材料拆解

### 1. Windows LAPS：架构、轮换与读取权限

- **架构与组件**：[laps-concepts-overview.md](上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/laps/laps-concepts-overview.md) L34 列出受管设备侧组件 `laps.dll`（核心逻辑）、`lapscsp.dll`（CSP 配置）、`lapspsh.dll`（PowerShell cmdlet），并说明域控制器可作为受管设备备份 DSRM 账户口令；L52–L56 说明口令到期后设备生成符合长度与复杂度的新随机口令，存入 AD 或 Microsoft Entra ID 并计算到期时间；AD 存储的口令由 ACL 与可选加密保护，Entra ID 存储由 RBAC 保护。
- **轮换触发与后台周期**：同文件 L58–L63 列出四种提前轮换方式：`Reset-LapsPassword` cmdlet、Windows LAPS CSP 的 `ResetPassword` Execute 动作、在 AD 中修改口令到期时间（仅 AD）、以及受管账户认证后自动轮换；L65–L67 说明后台任务「wakes up every hour to process the currently active policy」，不是 Task Scheduler 任务且不可配置。
- **关键 AD 属性与机密标志**：[laps-technical-reference.md](上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/laps/laps-technical-reference.md) L16–L20 说明使用 AD 特性须先运行 `Update-LapsADSchema`；L22–L28 解释 `SearchFlags: 904` 由 `fRODCFilteredAttribute`、`fNEVERVALUEAUDIT`、`fCONFIDENTIAL`、`fPRESERVEONDELETE` 组成。L46–L72 的 `msLAPS-Password` 为 Unicode 明文字符串，JSON 含 `"n"`（账户名）、`"t"`（UTC 更新时间 64 位十六进制）、`"p"`（明文口令）；L74–L89 的 `msLAPS-EncryptedPassword` 为加密字节串；L110–L136 列出 `msLAPS-EncryptedDSRMPassword` 与 `msLAPS-EncryptedDSRMPasswordHistory`；L138–L157 的 `msLAPS-CurrentPasswordVersion` 仅在 Windows Server 2025 林架构可用，用于 OS 映像回滚检测。
- **扩展权限（读取/写入条件）**：[laps-technical-reference.md](上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/laps/laps-technical-reference.md) L159–L167 定义 `ms-LAPS-Encrypted-Password-Attributes` 扩展权限（`Rights guid: f3531ec6-6330-4f8e-8d39-7a671fbac605`，`Valid accesses: 48 (RIGHT_DS_READ_PROPERTY | RIGHT_DS_WRITE_PROPERTY)`），用于授予受管设备 SELF 读写加密属性的权限。因此「谁能读 LAPS 口令」取决于 AD 中对 `msLAPS-Password` / `msLAPS-EncryptedPassword` 的 ACL 与加密目标主体授权，而非仅凭是否为域管理员之外的角色。
- **旧版/新版差异**：同文件 L169–L180 给出逻辑映射：`msLAPS-PasswordExpirationTime` ↔ `ms-Mcs-AdmPwdExpirationTime`、`msLAPS-Password` ↔ `ms-Mcs-AdmPwd`；旧版 Microsoft LAPS 无 `msLAPS-EncryptedPassword`、`msLAPS-EncryptedPasswordHistory`、`msLAPS-EncryptedDSRMPassword`、`msLAPS-EncryptedDSRMPasswordHistory`。[laps-management-event-log.md](上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/laps/laps-management-event-log.md) L97 说明配置使用旧版 LAPS 策略时记录 10023 事件，可用于核对是否仍存留旧版部署。

### 2. gMSA：KDS 密钥分发与主机取密条件

- **密码派生与主机取密**：[group-managed-service-accounts-overview.md](上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/ad-ds/manage/group-managed-service-accounts/group-managed-service-accounts/group-managed-service-accounts-overview.md) L18–L20 说明 gMSA 将同一主体扩展到多台服务器，由 Windows 管理口令；Microsoft Key Distribution Service（`kdssvc.dll`）安全获取密钥，「For a gMSA, the domain controller computes the password on the key that the Key Distribution Services provides, along with other attributes of the gMSA. Member hosts can obtain the current and preceding password values by contacting a domain controller.」即 host 取密依赖 KDS 根密钥与域控制器可达，并能取得当前与前一个口令值。
- **创建与授权条件**：[manage-group-managed-service-accounts.md](上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/ad-ds/manage/group-managed-service-accounts/group-managed-service-accounts/manage-group-managed-service-accounts.md) L32 写明「Use of the gMSA is scoped to any machine that is able to use the Lightweight Directory Access Protocol (LDAP) to retrieve the gMSA's credentials」；L42–L52 列出前提：AD DS 角色、Domain Admins 或 Enterprise Admins 成员、域与林功能级别 Windows Server 2012 及以上、以及域内必须存在 KDS 根密钥（可用 `KdsSvc Operational` 事件 ID 4004 核验）。L82–L86 的 `New-ADServiceAccount -Name <gMSAName> -DNSHostName <gMSAName>.<domain> -PrincipalsAllowedToRetrieveManagedPassword <SecurityGroup>` 明确取密主体由该参数控制；L241–L246 说明在成员主机上 `Install-ADServiceAccount -Identity <gMSAName>` 安装。
- **Kerberos 与加密类型**：[group-managed-service-accounts-overview.md](上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/ad-ds/manage/group-managed-service-accounts/group-managed-service-accounts/group-managed-service-accounts-overview.md) L34 说明域控依据 `msDS-SupportedEncryptionTypes` 决定服务票据加密，建议为 MSA 配置 AES；[manage-group-managed-service-accounts.md](上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/ad-ds/manage/group-managed-service-accounts/group-managed-service-accounts/manage-group-managed-service-accounts.md) L57–L69 列出 SPN、DNS、防火墙、时钟同步与加密类型一致性的 Kerberos 前提。L16–L17 与 overview L28 均指出故障转移集群本身不支持 gMSA，但其上以服务、应用池或计划任务运行的负载可使用 gMSA。

### 3. 读取权限与轮换流程对照

| 维度 | Windows LAPS | 旧版 Microsoft LAPS | gMSA |
| --- | --- | --- | --- |
| 管理对象 | 成员计算机/域控的本地管理员口令，域控可选 DSRM 口令 | 成员计算机本地管理员口令 | 多台主机共享的服务身份口令 |
| 存储属性 | `msLAPS-Password`（明文 JSON）、`msLAPS-EncryptedPassword`、`msLAPS-EncryptedPasswordHistory`、`msLAPS-EncryptedDSRMPassword` 等 | `ms-Mcs-AdmPwd`、`ms-Mcs-AdmPwdExpirationTime`（无加密属性） | `msDS-ManagedPassword` 及密码版本相关属性（由 KDS 派生，具体字段写卡时核对） |
| 读取条件 | AD ACL 对明文/加密属性的授权；加密目标主体由策略指定；`SearchFlags: 904` 含 `fCONFIDENTIAL` 与 `fNEVERVALUEAUDIT` | AD ACL 对 `ms-Mcs-AdmPwd` 的读取权限 | 主机属于 `PrincipalsAllowedToRetrieveManagedPassword` 指定的安全组，且可联系域控与 KDS 密钥 |
| 轮换触发 | 后台每小时策略周期、到期自动轮换、`Reset-LapsPassword`、CSP ResetPassword、修改到期时间、认证后动作 | 按到期时间与受管端策略触发 | 按 `ManagedPasswordIntervalInDays`（未指定时默认 30 天，见 manage-gMSA L88）与 KDS 密钥版本自动管理 |
| 审计入口 | `Microsoft/Windows/LAPS/Operational` 10003/10004/10005/10018/10020/10021/10031/10041–10044 等 | 不共用 Windows LAPS 通道；旧版策略时 Windows LAPS 记录 10023 | `KdsSvc Operational` 4004（根密钥创建）、AD 中取密组成员变更；单次取密日志口径写卡时核对 |

表中 gMSA 密码属性与单次取密审计字段未在本次归档的 5 篇文档中逐项展开，标「写卡时核对」，不凭推测填充。

### 4. 加固核对顺序

1. 先确认部署代际：是否存在旧版 `ms-Mcs-AdmPwd` 明文属性与 10023 事件；若仍在用旧版 LAPS，规划迁移到 Windows LAPS 加密属性与 ACL 基线。
2. 再核对架构扩展与林级别：`Update-LapsADSchema` 是否执行、`msLAPS-CurrentPasswordVersion` 是否需要 Windows Server 2025 林架构、gMSA 域/林功能级别是否达到 Windows Server 2012。
3. 核对读取主体最小化：LAPS 明文/加密属性 ACL 与加密目标主体、gMSA 的 `PrincipalsAllowedToRetrieveManagedPassword` 安全组成员清单。
4. 核对策略与轮换：`PasswordAgeInDays` 等策略取值、认证后动作（10041/10042/10044）、gMSA `ManagedPasswordIntervalInDays` 与 KDS 根密钥。
5. 核对日志承接：LAPS Operational 通道是否启用，10005/10031/10043 是否有告警规则；由于 `fNEVERVALUEAUDIT` 可能导致机密属性读取不进常规审计，需以 ACL 基线核对补足。

## 检测观测与核对清单

| 对象 | 信号与日志/事件字段 | 误报边界与核对动作 |
| --- | --- | --- |
| Windows LAPS 策略周期 | `Microsoft/Windows/LAPS/Operational` 通道：10003（周期开始）、10004（成功）、10005（失败并带错误码）、10021/10022/10023（AD/Entra/旧版策略配置）、10018/10029（AD/Entra 口令更新成功）、10020（本地账户更新成功） | 正常策略轮换也会产生 10018/10020；需结合创建时间、主体与到期时间判断是否异常轮换。见 [laps-management-event-log.md](上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/laps/laps-management-event-log.md) L34–L97、L115–L131。 |
| LAPS 口令防篡改与认证后动作 | 10031（阻止外部修改口令）、10041（检测到受管账户认证）、10042（到达延迟期限）、10044（轮换成功）、10043（轮换失败） | 10031 是防护生效信号而非已入侵证据；10041 可能来自合法运维登录，须与工单和认证源 IP 联合核对。见同文件 L142–L187。 |
| LAPS 读取权限与机密属性 | 4662（对对象执行操作）及 `msLAPS-Password` / `msLAPS-EncryptedPassword` 相关 ACL 变更；`SearchFlags: 904` 中的 `fCONFIDENTIAL` 与 `fNEVERVALUEAUDIT` | L74 属性含 `fNEVERVALUEAUDIT`，读取该机密属性可能不产生常规对象访问审计，存在可见性盲区；须以 ACL 基线核对替代仅依赖日志。 |
| gMSA 取密与密钥 | `KdsSvc Operational` 事件 4004（KDS 根密钥创建）；`PrincipalsAllowedToRetrieveManagedPassword` 成员变更；成员主机对域控的 LDAP/Kerberos 访问 | 正常服务启动与周期性口令获取会产生 LDAP/Kerberos 流量；核对请求主机是否属于授权安全组，而非仅凭流量存在判定异常。事件 4004 表示密钥创建，非单次取密记录。 |
| 共享账户暴露面 | 使用 gMSA 的服务、IIS 应用池、计划任务清单；`msDS-SupportedEncryptionTypes` 与 AES 支持状态 | 多主机共享同一 gMSA 是设计行为，不能按「单账户多机登录」直接告警；重点核对主机组成员是否最小必要与离线主机是否仍保留在组中。 |

ATT&CK ID：LAPS/gMSA 凭据读取与权限滥用的具体 technique 与子技术编号在本批未逐项核对官方 ATT&CK 页面，写卡时核对（不预填 ID）。

核对清单（静态核对动作，未执行）：
1. 核对 `Update-LapsADSchema` 是否已执行、林功能级别与是否需要 Windows Server 2025 架构（`msLAPS-CurrentPasswordVersion`）。
2. 核对 `msLAPS-Password` / `msLAPS-EncryptedPassword` 的 ACL 基线、加密目标主体与是否仍存在旧版 `ms-Mcs-AdmPwd` 明文属性。
3. 核对 `Microsoft/Windows/LAPS/Operational` 通道是否开启，10005/10031/10043 等失败与阻断事件是否有告警承接。
4. 核对 gMSA 的 KDS 根密钥存在性、`PrincipalsAllowedToRetrieveManagedPassword` 安全组成员清单与主机安装状态。
5. 核对 `msDS-SupportedEncryptionTypes` 与 AES 配置，确保不因 RC4 依赖导致降级或认证失败。

### 审计前提与已知盲区

- `Microsoft/Windows/LAPS/Operational` 是独立事件通道，未启用时 10003/10018/10031 等事件均不可见；其日志默认覆盖受管设备侧而非「谁读取了口令」的每一步查询。
- `SearchFlags: 904` 中的 `fNEVERVALUEAUDIT`（[laps-technical-reference.md](上游原文/MicrosoftDocs-windowsserverdocs/WindowsServerDocs/identity/laps/laps-technical-reference.md) L22–L28）意味着对机密属性的读取可能不产生常规对象访问审计，需以 ACL 基线核对与目录服务访问审计组合覆盖。
- gMSA 的 `KdsSvc Operational` 事件 4004 核验的是 KDS 根密钥创建，不是成员主机每次取密的审计记录；「当前与前一个口令值可被成员主机获取」是设计行为，安全边界在成员主机授权而非禁止取密。
- 本专题未核对 Windows Server 2016/2019/2022/2025 各版本在 LAPS 事件编号、DSRM 备份与 gMSA 加密类型默认值上的差异，写卡时核对。

### 核对记录字段建议

每次核对记录：林与域功能级别、LAPS 架构版本与 `msLAPS-CurrentPasswordVersion` 是否存在、策略来源（GPO/Intune/CSP）与生效取值、LAPS 读取 ACL 与加密目标主体、DSRM 备份开关、gMSA 清单及各自 `PrincipalsAllowedToRetrieveManagedPassword` 安全组成员、KDS 根密钥状态与事件 4004、以及 LAPS Operational 通道开启状态。所有差异项标「与基线一致 / 待核实 / 需变更审批」，不记录明文口令或真实凭据。

## 来源与许可

- 来源项目/文档：MicrosoftDocs/windowsserverdocs（https://github.com/MicrosoftDocs/windowsserverdocs），固定提交 `db40d428522dcc1565f485823e927190b391ca67`，无 tag；归档 5 篇 Markdown + [LICENSE](上游原文/MicrosoftDocs-windowsserverdocs/LICENSE)，逐文件说明见 [上游原文/README.md](上游原文/README.md)，SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 取得时间：2026-12-24；许可 CC BY 4.0，**独立归档，不并入自写 MIT 内容**；本专题自写中文说明采用 MIT。
- 适用条件：仅用于授权隔离域环境的防御核查与教学；属性名、事件 ID 与 cmdlet 行为以目标 Windows Server 版本与林架构为准，版本差异写卡时核对。
- 证据状态：`静态摘录`。仅核对固定提交官方文档，未搭建域、未读取任何托管口令、未执行 cmdlet 或日志查询。
