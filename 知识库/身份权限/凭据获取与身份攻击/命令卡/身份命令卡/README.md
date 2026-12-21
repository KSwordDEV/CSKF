# 身份命令卡（R-IDN / R-CRD / R-MS）

本目录收录 RED-HANDOFF「十一、命令卡：身份、目录与协议认证」（R-IDN-*）中已交付的命令卡。当前条目为 `靶场实测`：在 Kali GNU/Linux Rolling 2026.3（WSL2）本地授权靶场（`work/redteam/lab-20261222/` 的 DNS/LDAP/SMB/SNMP 服务）上运行，未对域环境或外部目录执行。

## 索引

| 编号 | 命令卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-IDN-02 | [域控发现.md](域控发现.md) | `_ldap._tcp` SRV、端口复核、根 DSE `namingContexts` | 靶场实测 |
| R-IDN-07 | [NTLM中继条件.md](NTLM中继条件.md) | `nxc`/nmap 签名措辞差异、空会话、共享可写性与 Responder 检查项 | 靶场实测；Responder/ntlmrelayx 为文档核对 |

## 相关

- LDAP 查询命令卡：[LDAP查询.md](../../../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/LDAP查询.md)
- SMB 枚举命令卡：[SMB枚举.md](../../../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/SMB枚举.md)
- 机制正文：[NTLM与认证中继](../../NTLM与认证中继/README.md)

## 来源与许可

- dig 9.20.31、nmap 7.991、ldapsearch 2.6.14、nxc、rpcclient、smbmap 实测；工具许可按各自上游仓库。
