# 横向命令卡

本目录是横向移动机制的命令卡入口，覆盖已授权测试环境中的 Windows/AD 横向深化路径（NTLM 中继、强制认证、Kerberos 委派与中继、ADCS、ACL/BloodHound、GPO/SYSVOL、SCCM、Exchange/混合身份、MSSQL、远程执行通道、会话与凭据重用、Diamond/Sapphire、跨域信任、DCShadow、混合身份链、令牌会话、密钥材料）以及 Linux、容器、Kubernetes、云与 SaaS、多级跳板、Linux 到 AD、macOS 和 VPN/设备会话场景。每张卡按“服务、端口、动作、工具、适用版本、前提、占位符、证据状态”单行卡头组织，命令单元给出条件和作用，末尾给出预期输出与失败分支、对应检测观测和来源许可。R-LAT-01..11 与 R-LAT-15..23/25/27 基于本机帮助与文档核对，R-LAT-12/13/14/24/26 在隔离环境完成本地实测。

## 命令卡索引

| 编号 | 文件 | 适用场景 | 关键工具 | 证据状态 |
| --- | --- | --- | --- | --- |
| R-LAT-01 | [NTLM中继](NTLM中继.md) | NTLM 捕获与中继、LDAP/LDAPS 中继与本地管理员枚举 | `nxc`、`impacket-ntlmrelayx` | 文档核对 |
| R-LAT-02 | [强制认证](强制认证.md) | EFSRPC/Print Spooler/DFSCoerce 等强制认证与 DHCPv6 触发链 | `coercer`、`printerbug`、`mitm6`、`impacket-ntlmrelayx` | 文档核对 |
| R-LAT-03 | [Kerberos委派](Kerberos委派.md) | 非约束/约束/RBCD 查询、S4U2Self/S4U2Proxy、Silver/Golden 票据与 ccache 校验 | `impacket-findDelegation`、`impacket-getST`、`impacket-ticketer`、`klist` | 文档核对 |
| R-LAT-04 | [ADCS_ESC](ADCS_ESC.md) | ADCS 模板枚举、证书申请、证书认证与中继测试 | `certipy-ad` | 文档核对 |
| R-LAT-05 | [ACL与BloodHound](ACL与BloodHound.md) | BloodHound 关系图采集、LDAP 图采集与 DACL 只读核对 | `bloodhound-python`、`nxc`、`impacket-dacledit` | 文档核对 |
| R-LAT-06 | [GPO与SYSVOL](GPO与SYSVOL.md) | GPO 权限/报告、SYSVOL 文件与组策略首选项线索检查 | PowerShell GroupPolicy、`nxc` | 文档核对 |
| R-LAT-07 | [SCCM](SCCM.md) | SCCM 站点线索、集合查询与设备集合成员规则核对 | NetExec、PowerShell ConfigurationManager、CIM/WMI | 文档核对 |
| R-LAT-08 | [Exchange与混合身份](Exchange与混合身份.md) | Exchange NSPI/邮箱权限、ADFS 信任与 Entra Connect 连接器查询 | `impacket-exchanger`、Exchange/ADFS/ADSync PowerShell | 文档核对 |
| R-LAT-09 | [MSSQL](MSSQL.md) | MSSQL Windows/哈希认证、链接服务器、登录模拟与 `xp_cmdshell` 条件 | `impacket-mssqlclient`、`nxc` | 文档核对 |
| R-LAT-10 | [远程执行通道](远程执行通道.md) | SMB 共享、WinRM、RDP、计划任务与 ATExec 远程执行通道 | `nxc`、`evil-winrm`、`xfreerdp`、`schtasks`、`impacket-atexec` | 文档核对 |
| R-LAT-11 | [会话与凭据重用](会话与凭据重用.md) | 本机令牌/凭据管理器、登录会话、NTLM 哈希与 Kerberos 票据重用 | `whoami`、`cmdkey`、`runas`、`nxc`、`impacket-psexec` | 文档核对 |
| R-LAT-12 | [Linux与容器横向](Linux与容器横向.md) | SSH 私钥与 agent 转发、sudo 规则、Docker socket、Kubernetes ServiceAccount 令牌 | `ssh`、`ssh-add`、`sudo`、`docker`、`kubectl`、`curl` | 靶场实测 |
| R-LAT-13 | [云与SaaS横向](云与SaaS横向.md) | AWS STS/IAM/S3、GCP 项目与服务账号、Azure 登录状态、SaaS API 与元数据服务 | `aws`、`gcloud`、`az`、`curl`、`jq` | 靶场实测 |
| R-LAT-14 | [多级pivot](多级pivot.md) | 端口转发、反向隧道、SSH 动态代理、ProxyChains 与退出清理 | `socat`、`chisel`、`ssh`、`proxychains4` | 靶场实测 |
| R-LAT-15 | [Diamond与Sapphire](Diamond与Sapphire.md) | 票据伪造、S4U2Self/S4U2Proxy、PAC 与 Sapphire 票据链 | `impacket-ticketer`、`impacket-getST`、`impacket-describeTicket` | 文档核对 |
| R-LAT-16 | [跨域信任](跨域信任.md) | 域信任枚举、信任密钥、跨域票据申请与成员枚举 | PowerShell AD、`nltest`、`ldapsearch`、`impacket-ticketer`、`impacket-getST` | 文档核对 |
| R-LAT-17 | [Kerberos中继](Kerberos中继.md) | IPv6/DNS 中继、krbrelayx 与 ADCS/LDAP 中继路径 | `krbrelayx`、`mitm6`、`impacket-ntlmrelayx` | 文档核对 |
| R-LAT-18 | [强制认证工具族](强制认证工具族.md) | 多协议强制认证方法扫描与触发工具族对照；`impacket-rpcdump` 端点枚举（R-KALI-186 补写） | `coercer`、`impacket-rpcdump`、`printerbug`、`mitm6`、`impacket-ntlmrelayx` | 文档核对；文档核对（R-KALI-186 补写） |
| R-LAT-19 | [ADCS扩展与CA持久化](ADCS扩展与CA持久化.md) | ADCS 模板/CA 权限、证书申请认证与 CA 持久化面核对 | `certipy-ad`、`certutil` | 文档核对 |
| R-LAT-20 | [DCShadow](DCShadow.md) | 临时域控注册、属性推送与目录修改观测 | `mimikatz`、`impacket-secretsdump`、`repadmin`、PowerShell AD | 文档核对 |
| R-LAT-21 | [混合身份链](混合身份链.md) | AD FS、Entra Connect 与混合同步凭据/配置核对 | AD FS/ADSync PowerShell、`impacket-secretsdump`、`az` | 文档核对 |
| R-LAT-22 | [令牌与会话](令牌与会话.md) | 令牌解码、Graph/API 请求、Cookie 与 CLI 访问令牌核对 | `roadtx`、`curl`、`az` | 文档核对 |
| R-LAT-23 | [密钥材料](密钥材料.md) | DPAPI 备份密钥、本地 hive、DCSync、keytab、gMSA/LAPS 与自动登录 | `impacket-dpapi`、`impacket-secretsdump`、`impacket-getTGT`、`klist`、`reg` | 文档核对 |
| R-LAT-24 | [Linux到AD](Linux到AD.md) | Kerberos 票据/keytab、LDAP 查询、SPN 枚举、SMB/WinRM 与 SSSD | `kinit`、`klist`、`kvno`、`ldapsearch`、`nxc`、`impacket-*`、`evil-winrm` | 靶场实测 |
| R-LAT-25 | [macOS横向](macOS横向.md) | Keychain、MDM/描述文件、SSH/SMB 与 AD 绑定查询 | `security`、`profiles`、`dsconfigad`、`ssh`、`smbutil` | 文档核对 |
| R-LAT-26 | [Kubernetes横向](Kubernetes横向.md) | Pod/Secret/RBAC 枚举、ServiceAccount 令牌、日志、exec/port-forward 与云身份联动 | `kubectl`、`curl`、`jq` | 靶场实测 |
| R-LAT-27 | [VPN与设备会话](VPN与设备会话.md) | VPN 隧道/路由核对、设备 SSH/API 只读查询、会话复用与清理 | `wg`、`openvpn`、`ssh`、`curl` | 文档核对 |

## 判读要点

- 横向路径成立需要同时满足身份可用、网络可达和目标授权，不要因为单个命令成功就跳过后续权限验证。
- Linux 侧优先确认当前身份与可读凭证：`ssh -G` 看客户端选项，`ssh-add -l` 看 agent，`sudo -n -l` 看无口令规则，Docker socket 与 kubeconfig 的权限决定容器/Kubernetes 落点。
- 云侧以调用者身份为起点：先确认 `sts get-caller-identity` 或项目/订阅上下文，再枚举角色信任、策略模拟与对象存储；跨账号 AssumeRole 失败时结合信任策略与错误消息区分权限拒绝与配置错误。
- Kubernetes 侧先跑 `auth can-i --list` 与 `--as` 查询，再决定读取 Secret、签发 Token 或进入容器；`exec` 和 `port-forward` 依赖 API 升级能力与 Pod 状态。
- 多级 pivot 每增加一跳都要记录入口、出站策略、DNS 解析与关闭动作；测试结束按 [多级pivot](多级pivot.md) 清理本地监听、隧道进程和临时文件。
- Linux 到 AD 要区分 ccache、keytab、GSSAPI 与 LDAP/SMB/WinRM 四条链路；SSSD 未安装或域控不可达时只保留失败分支，不把本地模拟输出当作域控证据。
- AD/Windows 侧先区分只读枚举与状态变更：BloodHound 采集、ACL 读取、GPO/SYSVOL 查询相对低风险；ADCS 申请、SCCM 成员规则、`xp_cmdshell`、计划任务和凭据导出涉及修改或持久化，只能在授权靶场最小化执行并准备恢复。
- 强制认证与 NTLM 中继需要监听端、目标回连和名称解析同时成立；触发成功不等于中继或提权成功，应结合 SMB 签名、LDAP signing/channel binding、EPA 和时钟偏差逐项判读。
- 远程执行通道先核对端口、认证与目标权限，再评估执行路径；失败时记录错误类型并控制认证失败次数，避免账号锁定和附带影响。
- 哈希或 Kerberos 票据重用前先确认 ccache 主体、SPN、有效期与域控时钟偏差；凭据导出仅限明确授权的测试域控/主机，并安全清理输出文件。

## 相关导航

- [横向移动机制总览](../../README.md)
- [横向检测映射](../../检测映射.md)
- [信息收集命令卡](../信息收集/README.md)
- [横向判据](../判据/README.md)
- [工具差异](../工具差异/README.md)
- [Windows 横向命令卡](../Windows横向/README.md)
- [控制通道与远程任务](../../../../控制通道与远程任务/README.md)
- [云工具命令卡](../../../../../云与容器/云SaaS红队/命令卡/云工具命令卡/README.md)
- [Kubernetes 命令卡](../../../../../云与容器/容器与云原生/命令卡/K8s命令卡/README.md)
- [凭据获取与身份攻击](../../../../../身份权限/凭据获取与身份攻击/README.md)
- [身份命令卡](../../../../../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/README.md)
- [Sigma 规则](../../../../../检测响应/Sigma规则/README.md)
- [Suricata 流量检测](../../../../../检测响应/Suricata流量检测/README.md)
- [数据契约](../../../../../../项目文档/数据契约.md)
- [RED-HANDOFF](../../../../../../RED-HANDOFF.md)

<!-- kb-navigation:start -->

- [ACL与BloodHound.md](ACL与BloodHound.md)
- [ADCS_ESC.md](ADCS_ESC.md)
- [ADCS扩展与CA持久化.md](ADCS扩展与CA持久化.md)
- [DCShadow.md](DCShadow.md)
- [Diamond与Sapphire.md](Diamond与Sapphire.md)
- [Exchange与混合身份.md](Exchange与混合身份.md)
- [GPO与SYSVOL.md](GPO与SYSVOL.md)
- [Kerberos中继.md](Kerberos中继.md)
- [Kerberos委派.md](Kerberos委派.md)
- [Kubernetes横向.md](Kubernetes横向.md)
- [Linux与容器横向.md](Linux与容器横向.md)
- [Linux到AD.md](Linux到AD.md)
- [MSSQL.md](MSSQL.md)
- [NTLM中继.md](NTLM中继.md)
- [SCCM.md](SCCM.md)
- [VPN与设备会话.md](VPN与设备会话.md)
- [macOS横向.md](macOS横向.md)
- [云与SaaS横向.md](云与SaaS横向.md)
- [令牌与会话.md](令牌与会话.md)
- [会话与凭据重用.md](会话与凭据重用.md)
- [多级pivot.md](多级pivot.md)
- [密钥材料.md](密钥材料.md)
- [强制认证.md](强制认证.md)
- [强制认证工具族.md](强制认证工具族.md)
- [混合身份链.md](混合身份链.md)
- [跨域信任.md](跨域信任.md)
- [远程执行通道.md](远程执行通道.md)

<!-- kb-navigation:end -->
