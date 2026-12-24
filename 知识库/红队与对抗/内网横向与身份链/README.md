# 内网横向与身份链

本目录为 RED-HANDOFF 扩展研究方向「内网横向与身份链深化」等专题的入口与分组索引。各专题说明用于整理机制、核对条件、观测字段与授权环境验证步骤；未归档上游原文的页面，证据状态为文档核对。

<!-- red-candidate-topics:start -->

## 扩展研究方向专题（2026-12-24）

以下专题来自 [RED-HANDOFF.md](../../../RED-HANDOFF.md) 的扩展研究候选方向，已交付为独立说明；证据状态为文档核对。

- [Kerberos 攻击族](Kerberos攻击族深化/README.md)：AS-REP/Kerberoast、无约束/约束委派、RBCD、S4U2Self/U2U、跨域/信任、Golden/Silver/Diamond/Sapphire 票据的前提与日志。
- [ADCS ESC 与证书链](../../身份权限/凭据获取与身份攻击/ActiveDirectory攻击面/ADCS_ESC/README.md)：ESC1–ESC15 及后续变体、模板权限、CA 配置、主体映射、注册服务、补救与检测。
- [ACL 与 BloodHound 路径](ACL与攻击路径/README.md)：ACE 权限与继承、GenericAll/WriteDACL/WriteOwner/ForceChangePassword/AddMember/WriteKeyCredentialLink 的组合与复核。
- [域信任与林边界](域信任与林边界/README.md)：单向/双向信任、SID 过滤、SID History、外部/林信任、选择性认证、信任密钥与跨域票据。
- [GPO、SYSVOL 与 GPP](GPO与SYSVOL/README.md)：GPO 写入/链接/安全过滤、SYSVOL 脚本、GPP cpassword、本地管理员策略与变更日志。
- [SCCM/MECM 与终端管理](SCCM与终端管理/README.md)：站点/管理点/分发点、网络访问账户、PXE、客户端推送、策略、服务账号与接管前提。
- [Exchange、ADFS 与 Entra Connect](Exchange与混合身份/README.md)：邮箱委派/EWS、ADFS 签名/加密证书与 DKM、同步账户、直通认证与混合身份信任链。
- [NTLM 中继与强制认证](NTLM中继与强制认证/README.md)：SMB/LDAP(S)/HTTP/ADCS 目标、签名/EPA、PetitPotam/PrinterBug/DFSCoerce 类触发链、日志与修复。
- [数据服务与远程执行横向](数据服务横向/README.md)：MSSQL（xp_cmdshell、linked server、模拟）、WinRM/WMI/DCOM/SMB/RDP Restricted Admin/SCCM 的通道差异与日志。
- [跨环境横向与 pivot](跨环境横向/README.md)：Linux/SSH、K8s/容器、云跨账号/SaaS 令牌、网络设备/VPN、多级代理与 DNS/路由边界。

<!-- red-candidate-topics:end -->
