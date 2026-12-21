# 扫描与结果判读

本目录收录 RED-HANDOFF「四、命令卡：扫描工具与结果判读」（R-SCN-*）中已实测/已交付的命令卡，以及把扫描输出转成可复核结论的方法。当前条目均为 `靶场实测`：在 Kali GNU/Linux Rolling 2026.3（WSL2）本地授权靶场（`work/redteam/lab-20261221/` 的 Web 服务 `127.0.0.1:8080` 与 `work/redteam/lab-20261222/` 的 DNS/LDAP/SMB/SNMP 服务）上运行，未扫描任何外部目标。

## 索引

| 编号 | 命令卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-SCN-02 | [nmap主机发现.md](nmap主机发现.md) | `-sn`、`-PR`/`-PE`/`-PS` 探测方式与回环局限 | 靶场实测 |
| R-SCN-03 | [nmap端口扫描.md](nmap端口扫描.md) | `-sT`/`-sS` 端口范围、速率、输出保存 | 靶场实测 |
| R-SCN-04 | [nmap服务探测.md](nmap服务探测.md) | `-sV` 强度、超时、版本误识别 | 靶场实测 |
| R-SCN-05 | [nmap脚本.md](nmap脚本.md) | NSE 分类与 `--script-args`、pre/post 脚本混入、无输出判读 | 靶场实测 |
| R-SCN-06 | [nmap系统识别.md](nmap系统识别.md) | `-O`/`--osscan-guess`、缺 open+closed 端口导致不可靠、traceroute | 靶场实测 |
| R-SCN-07 | [nmap性能与输出.md](nmap性能与输出.md) | `-T`、`--min-rate`、`--top-ports`、`-oN/-oX/-oG` | 靶场实测 |
| R-SCN-10 | [dnsrecon.md](dnsrecon.md) | `-t std`/`axfr`/`brt`、DNSSEC 与递归错误行、版本绑定 | 靶场实测 |
| R-SCN-11 | [dnsenum与fierce.md](dnsenum与fierce.md) | 字典爆破、AXFR 失败误报、fierce 区域传送 | 靶场实测 |
| R-SCN-18 | [SMB共享枚举.md](SMB共享枚举.md) | `smbmap` 匿名/认证权限对比、enum4linux、nxc | 靶场实测 |
| R-SCN-19 | [SNMP枚举.md](SNMP枚举.md) | `onesixtyone`、数字 OID、MIB 缺失、错误 community 超时 | 靶场实测 |
| R-SCN-20 | [NetBIOS与RPC.md](NetBIOS与RPC.md) | `nbtscan`/`nmblookup`、`rpcclient` 各命令、NetBIOS 禁用判读 | 靶场实测 |
| R-EXTRA | [中间件版本线索.md](../操作命令卡/中间件版本线索.md) | 伪造 `Server` 头交叉核对方法 | 靶场实测 |

## 判读原则

- 工具结论只是线索，必须能回到原始响应或原始包核对；例如 `nmap -sV` 与 `whatweb` 被伪造 `Server: nginx/1.24.0` 误导，但 `-sV` 的 `http-server-header` 脚本同时给出了真实的 `Werkzeug/3.1.9 Python/3.14.8`。
- 保存命令原文、退出码、原始输出与时间；同一结论至少有两个独立来源时再升级为「已确认」。
- 错误行要分清「客户端问题」与「服务端问题」：`dnsrecon` 的 DNSSEC 错误、MIB 缺失、dnsenum 的 `AXFR failed` 都可能由客户端环境引起；nmap NSE 参数缺失会静默跳过脚本。
- 详细判读示例见 [中间件版本线索.md](../操作命令卡/中间件版本线索.md)。

## 相关

- 上级：[Web安全](../README.md)
- 网络侧信息收集：[DNS与子域.md](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/DNS与子域.md)、[LDAP查询.md](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/LDAP查询.md)、[SMB枚举.md](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/SMB枚举.md)、[SNMP与时间.md](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/SNMP与时间.md)
- 检测观测：[Suricata流量检测](../../检测响应/Suricata流量检测/README.md)

## 来源与许可

- nmap 7.991、dnsrecon 1.3.1、dnsenum 1.3.1、fierce、smbmap v1.10.7、enum4linux 0.9.1、nxc、rpcclient（Samba 4.25.1）、onesixtyone、net-snmp 5.9.5.2 实测；工具许可按各自上游仓库。
