# Entra Connect 标识设计与匹配保护文档逐段拆解

对应归档原文（`MicrosoftDocs/entra-docs`，提交 `b38714994adddaa78114e6550c2adaa5c6c340df`，MIT 许可）：
- [`../上游原文/entra-docs/plan-connect-design-concepts.md`](../上游原文/entra-docs/plan-connect-design-concepts.md)
- [`../上游原文/entra-docs/how-to-connect-install-existing-tenant.md`](../上游原文/entra-docs/how-to-connect-install-existing-tenant.md)
- [`../上游原文/entra-docs/how-to-connect-pta-security-deep-dive.md`](../上游原文/entra-docs/how-to-connect-pta-security-deep-dive.md)
- [`../上游原文/entra-docs/how-to-connect-syncservice-features.md`](../上游原文/entra-docs/how-to-connect-syncservice-features.md)

## 1. `plan-connect-design-concepts.md`：`sourceAnchor` 与联合影响
- **L14 `## sourceAnchor`**：明确 `sourceAnchor` 一旦写入同步引擎 Metaverse 即不可更改，是本地对象与云端对象的唯一生命周期锚点。
- **L60 `## Using ms-DS-ConsistencyGuid as sourceAnchor`** 与 **L72 `### Permission required`**：解释为何新版本弃用直接绑定 `objectGUID` 而改用可写的 `mS-DS-ConsistencyGuid`（便于跨林迁移保持云端身份不断裂），同时指出同步服务账户必须拥有对该属性的写权限以回写初始值——这同时意味着**任何对 `mS-DS-ConsistencyGuid` 具备写权限的主体都能操控本地到云端的身份映射锚点**。
- **L149 `### Impact on AD FS or third-party federation configuration`**：当租户使用 AD FS 或第三方 SAML IdP 时，必须同步调整声明发行规则（Claim Issuance Rules），确保断言中发出的 `ImmutableID` 与 Entra Connect 选用的 `sourceAnchor` 属性完全一致，否则将导致大面积联合登录失败或身份错配。

## 2. `how-to-connect-install-existing-tenant.md`：软/硬匹配与 2026 硬匹配保护
- **L44 `### Hard match vs soft match`**：定义硬匹配（比对 `sourceAnchor`）与软匹配（比对 `UPN` 与主 `SMTP:`）的先后顺序及 SoA（权威源）切换规则。
- **L69 `#### Block hard match in Microsoft Entra ID`** 与 **L85 `#### Block soft match in Microsoft Entra ID`**：说明如何在租户侧显式关闭自动匹配，阻断攻击者通过篡改本地属性将本地账户强行绑定到既有云端高权限账户的路径。
- **L104 `#### Hard match security protections`**：详述 **2026-07-01** 起生效的云端硬匹配强制保护——目标云账户只要已存在 `onPremisesObjectIdentifier` 或持有/具备高权限 Entra 角色资格（assigned / eligible），云端即直接阻断硬匹配；L133 `#### Hard match scenarios and recovery paths` 给出合法迁移时的排障与恢复路径。

## 3. `how-to-connect-syncservice-features.md`：重复属性容错与租户开关
- **L75 `## Duplicate attribute resiliency`** 与 **L79 `## UserPrincipalName soft match`**：当多个本地对象出现重复 UPN/代理地址时，重复属性容错机制会隔离冲突值避免整批同步中断，但运维若忽视隔离告警会导致部分用户无法按预期登录或收件。
- **L104 `## BlockSoftMatch`**、**L122 `## Allow onPremisesObjectIdentifier updates during hard match enforcement`** 与 **L130 `## Synchronize userPrincipalName updates`**：三组租户级开关直接决定了本地目录变更能否覆盖云端登录名或绕过硬匹配校验，属于混合身份安全基线必查配置项。

## 4. `how-to-connect-pta-security-deep-dive.md`：PTA 信任链
- **L37 `## Components involved in pass-through authentication`**：列出 Entra STS、Azure Service Bus、本地 PTA Agent、Azure SQL 与本地 AD 五大参与方。
- **L74 `### Authentication agent registration`** 与 **L125 `## How pass-through authentication processes sign-in requests`**：拆解 Agent 注册时由云端签发客户端证书、建立持久化出站长连接（无需开放入站防火墙端口）并解密密码校验的完整时序；L156 `## Authentication agent operational security` 强调 PTA 宿主机应按 Tier-0 资产隔离，因为 Agent 进程直接接触明文校验流程。
