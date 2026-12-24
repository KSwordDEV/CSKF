# ActiveDirectory攻击面

本目录为 RED-HANDOFF 扩展研究方向「Active Directory 与域内攻击面」等专题的入口与分组索引。各专题说明用于整理机制、核对条件、观测字段与授权环境验证步骤；未归档上游原文的页面，证据状态为文档核对。

<!-- red-candidate-topics:start -->

## 扩展研究方向专题（2026-12-24）

以下专题来自 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 的扩展研究候选方向，已交付为独立说明；证据状态为文档核对。

- [域枚举与攻击路径](域枚举与攻击路径/README.md)：用户、组、计算机、信任、ACL、会话、共享与 SPN 分别从哪里枚举；BloodHound/SharpHound 采集哪些协议与权限，哪些数据靠 LDAP、SMB、WMI 或 NetSession 获得？
- [ACL 与权限继承](ACL与权限继承/README.md)：ACE 类型、继承、对象类型、GenericAll/WriteDACL/WriteOwner/ForceChangePassword/AddMember 等如何组合成路径；审计与复核要哪些事件？
- [组策略与 SYSVOL](组策略与SYSVOL/README.md)：GPO 链接、安全过滤、SYSVOL 脚本与文件、组策略首选项、本地管理员、登录脚本、计划任务如何读写；GPO 写入权限与复制关系？
- [域信任与林间关系](域信任与林间关系/README.md)：单向/双向信任、SID 过滤、SID 历史、林信任、外部信任、选择性认证、信任密钥与跨域票据如何影响边界？
- [SCCM、MECM 与终端管理](SCCM与终端管理/README.md)：站点服务器、管理点、分发点、PXE、网络访问账户、客户端策略、脚本与应用分发、凭据与日志在哪里？
- [Exchange 与协作服务](Exchange与协作服务/README.md)：Exchange 角色、EWS/OWA、Autodiscover、代理地址、邮箱权限、委派、邮箱搜索、提权与持久化材料。
- [ADFS、Entra Connect 与混合身份](ADFS与混合身份/README.md)：ADFS 签名/加密证书、令牌签名、DKM、同步账户、Seamless SSO、密码哈希同步、直通认证与连接器；混合身份的信任边界。
- [DCSync、DCShadow 与目录复制](DCSync与目录复制/README.md)：Replicating Directory Changes 权限、DRSUAPI、DCShadow 注册与复制、目录复制日志、检测与误报。
- [机器账户、RBCD 与 Shadow Credentials](机器账户与RBCD/README.md)：ms-DS-MachineAccountQuota、机器账户创建、RBCD 写入、msDS-KeyCredentialLink、证书映射与 Kerberos 交互。
- [AD 审计与检测](AD审计与检测/README.md)：4662、4624、4768、4769、5136、5137、5141、目录服务访问、复制监控、LDAP 查询、GPO 变更与 SYSVOL 监控。

<!-- red-candidate-topics:end -->

<!-- kb-navigation:start -->

- [ADCS_ESC/](ADCS_ESC/README.md)
- [LAPS与gMSA/](LAPS与gMSA/README.md)
- [域内持久化/](域内持久化/README.md)

<!-- kb-navigation:end -->
