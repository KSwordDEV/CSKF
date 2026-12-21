# 信息收集命令卡（R-REC）

本目录收录 RED-HANDOFF「二、命令卡：基础信息收集」（R-REC-*）中已交付的命令卡。当前条目均为 `靶场实测`：在 Kali GNU/Linux Rolling 2026.3（WSL2）的本地授权靶场（Web 靶场 `127.0.0.1:8080`，第二批靶场 `127.0.0.1` 的 53/389/445/161，目录 `work/redteam/lab-20261221/` 与 `work/redteam/lab-20261222/`）上运行，未对环境外目标执行。

## 索引

| 编号 | 命令卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-REC-01 | [DNS与子域.md](DNS与子域.md) | `dig` 记录查询、NXDOMAIN、AXFR、dnsrecon/dnsenum/fierce 枚举 | 靶场实测 |
| R-REC-02 | [TLS证书.md](TLS证书.md) | `openssl s_client`/`x509`、SAN、自签校验、`curl --resolve` | 靶场实测 |
| R-REC-03 | [端口与服务.md](端口与服务.md) | `nmap -sT`/`-sS`/`-sV`、速率与输出保存、伪造指纹误识别 | 靶场实测 |
| R-REC-04 | [Web指纹.md](Web指纹.md) | 响应头指纹、whatweb、ffuf/gobuster/dirsearch 目录枚举 | 靶场实测 |
| R-REC-05 | [SMB枚举.md](SMB枚举.md) | `smbclient`、`smbmap`、`rpcclient`、nxc、enum4linux、NetBIOS 工具 | 靶场实测 |
| R-REC-06 / R-IDN-01 | [LDAP查询.md](LDAP查询.md) | `ldapsearch` 根 DSE、匿名与绑定、base/scope/filter、证书与组查询 | 靶场实测 |
| R-REC-08 | [SNMP与时间.md](SNMP与时间.md) | `snmpwalk`/`snmpget` 数字 OID、MIB 缺失、onesixtyone、时间查询 | 靶场实测；NTP 两条为文档核对 |

## 相关

- 上级：[横向移动机制](../../README.md)
- Web 侧详细命令卡：[Web 操作命令卡](../../../../../Web安全/操作命令卡/README.md)
- 扫描结果判读：[扫描与结果判读](../../../../../Web安全/扫描与结果判读/README.md)

## 来源与许可

- openssl 3.6.5、curl 8.22.0、nmap 7.991、whatweb 0.6.4、ffuf 2.3.0、gobuster、dirsearch 实测；工具许可按各自上游仓库。
