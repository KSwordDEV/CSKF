# 身份命令卡（R-IDN / R-CRD / R-MS）

本目录收录 RED-HANDOFF「十一、命令卡：身份、目录与协议认证」（R-IDN-*）中已交付的命令卡。当前条目为 `靶场实测`：在 Kali GNU/Linux Rolling（WSL2）本地授权隔离靶场（DNS/LDAP/SMB/SNMP 与 OIDC/SAML/会话模拟服务，以及本地 MIT Kerberos KDC）上运行，未对域环境或外部目录执行。

## 索引

| 编号 | 命令卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-IDN-02 | [域控发现.md](域控发现.md) | `_ldap._tcp` SRV、端口复核、根 DSE `namingContexts` | 靶场实测 |
| R-IDN-03 | [Kerberos基础.md](Kerberos基础.md) | `kinit`/`klist`/`kvno`/`kdestroy`、keytab 与 ccache、无缓存/错误 realm 分支 | 靶场实测；时钟偏差分支文档核对 |
| R-IDN-04 | [票据申请与转换.md](票据申请与转换.md) | Impacket getTGT/getST、ccache 与 KIRBI 互转、本地 MIT KDC 兼容性失败分支 | 靶场实测（隔离 KDC） |
| R-IDN-05 | [Kerberoast与ASREP.md](Kerberoast与ASREP.md) | GetNPUsers AS-REP、GetUserSPNs TGS 请求、Hashcat 模式选择与无后端限制 | 靶场实测；LDAP/Kerberoast 与破解分支文档核对 |
| R-IDN-07 | [NTLM中继条件.md](NTLM中继条件.md) | `nxc`/nmap 签名措辞差异、空会话、共享可写性与 Responder 检查项 | 靶场实测；Responder/ntlmrelayx 为文档核对 |
| R-IDN-20 | [OIDC配置检查.md](OIDC配置检查.md) | OIDC discovery、JWKS 字段、授权跳转与 invalid_grant/state/redirect_uri 分支 | 靶场实测 |
| R-IDN-21 | [SAML解析.md](SAML解析.md) | 元数据 EntityID/NameIDFormat/SSO 地址、证书、断言字段与有效期 | 靶场实测 |
| R-IDN-22 | [会话检查.md](会话检查.md) | Cookie 属性、固定会话、登出后失效与 Cookie 复用检查 | 靶场实测 |
| R-IDN-23 | [Linux认证配置.md](Linux认证配置.md) | `passwd -S`/`chage`、shadow 权限、PAM 堆栈、faillock、SSSD 与 `sshd -T/-t` | 靶场实测 |

## 相关

- LDAP 查询命令卡：[LDAP查询.md](../../../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/LDAP查询.md)
- SMB 枚举命令卡：[SMB枚举.md](../../../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/SMB枚举.md)
- Web 侧身份检查：[OAuth与OIDC检查.md](../../../../Web安全/操作命令卡/Web命令卡/OAuth与OIDC检查.md)、[SAML检查.md](../../../../Web安全/操作命令卡/Web命令卡/SAML检查.md)
- 机制正文：[NTLM与认证中继](../../NTLM与认证中继/README.md)、[Kerberos攻击族](../../Kerberos攻击族/README.md)

## 来源与许可

- dig 9.20.31、nmap 7.991、ldapsearch 2.6.14、nxc、rpcclient、smbmap 实测；工具许可按各自上游仓库。
