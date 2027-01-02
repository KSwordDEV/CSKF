# 信息收集命令卡（R-REC）

本目录收录 RED-HANDOFF「二、命令卡：基础信息收集」（R-REC-*）中已交付的命令卡。当前条目主体为 `靶场实测`（R-REC-09 的广播类 NSE 补写、R-REC-02 的 TLS 套件枚举补写为 `文档核对`）：在 Kali GNU/Linux Rolling 2026.3（WSL2）的本地授权靶场（Web 靶场 `127.0.0.1:8080`，第二批靶场 `127.0.0.1` 的 53/389/445/161，目录 `work/redteam/lab-20261221/` 与 `work/redteam/lab-20261222/`；R-REC-07/09/10/11/12/13/14 另在 `work/redteam/lab-20261232/` 对 Kali 本机与 Windows 宿主 `172.27.96.1` 实测）上运行，未对环境外目标执行。
本目录收录 RED-HANDOFF「二、命令卡：基础信息收集」（R-REC-*）中已交付的命令卡。当前条目主体为 `靶场实测`（R-REC-09 的广播类 NSE 补写、R-REC-14 的归档清理补写为 `文档核对`）：在 Kali GNU/Linux Rolling 2026.3（WSL2）的本地授权靶场（Web 靶场 `127.0.0.1:8080`，第二批靶场 `127.0.0.1` 的 53/389/445/161，目录 `work/redteam/lab-20261221/` 与 `work/redteam/lab-20261222/`；R-REC-07/09/10/11/12/13/14 另在 `work/redteam/lab-20261232/` 对 Kali 本机与 Windows 宿主 `172.27.96.1` 实测）上运行，未对环境外目标执行。

## 索引

| 编号 | 命令卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-REC-01 | [DNS与子域.md](DNS与子域.md) | `dig` 记录查询、NXDOMAIN、AXFR、dnsrecon/dnsenum/fierce 枚举 | 靶场实测 |
| R-REC-02 | [TLS证书.md](TLS证书.md) | `openssl s_client`/`x509`、SAN、自签校验、`curl --resolve`；补写 nmap `ssl-enum-ciphers`、`-tls1_2` 与 testssl.sh | 靶场实测（原卡）+ 文档核对（R-KALI-019 补写） |
| R-REC-03 | [端口与服务.md](端口与服务.md) | `nmap -sT`/`-sS`/`-sV`、速率与输出保存、伪造指纹误识别 | 靶场实测 |
| R-REC-04 | [Web指纹.md](Web指纹.md) | 响应头指纹、whatweb、ffuf/gobuster/dirsearch 目录枚举 | 靶场实测 |
| R-REC-05 | [SMB枚举.md](SMB枚举.md) | `smbclient`、`smbmap`、`rpcclient`、nxc、enum4linux、NetBIOS 工具 | 靶场实测 |
| R-REC-06 / R-IDN-01 | [LDAP查询.md](LDAP查询.md) | `ldapsearch` 根 DSE、匿名与绑定、base/scope/filter、证书与组查询 | 靶场实测 |
| R-REC-08 | [SNMP与时间.md](SNMP与时间.md) | `snmpwalk`/`snmpget` 数字 OID、MIB 缺失、onesixtyone 列表/输出、braa 只读批量查询（补写）、时间查询 | 靶场实测；NTP 与 R-KALI-151 补写为文档核对 |
| R-REC-07 | [远程管理端口.md](远程管理端口.md) | 135/139/445/3389/5985/5986 探测、`filtered` 与超时判读、端口归属与 RDP 配置 | 靶场实测 |
| R-REC-09 | [邻接主机.md](邻接主机.md) | `ip route`/`ip neigh`/`arp -a`、网关与 NAT 网段推断、小范围邻居发现；广播类 NSE 预扫描 | 靶场实测；广播类 NSE 为文档核对 |
| R-REC-10 | [Windows本机查询.md](Windows本机查询.md) | `ver`/`wmic os`/`whoami /all`/`Get-HotFix`/服务/共享/会话/端口 | 靶场实测 |
| R-REC-11 | [Linux本机查询.md](Linux本机查询.md) | `uname`/`id`/`systemctl`/`ss`/`findmnt`、`sudo -n -l` 与缺失 `last` 的分支 | 靶场实测 |
| R-REC-12 | [凭据位置搜索.md](凭据位置搜索.md) | `cmdkey /list`、PSReadLine 历史、`.ssh`/`.aws`、`/etc/shadow` 权限前提与超时 | 靶场实测 |
| R-REC-13 | [云凭证位置.md](云凭证位置.md) | IMDS 超时判读、`aws sts get-caller-identity`/`aws configure list`、CLI 凭证路径与 docker.sock | 靶场实测 |
| R-REC-14 | [证据保存.md](证据保存.md) | UTC 时间戳文件头、SHA-256 清单与篡改校验、两系统时区对齐；补写批量产物清单、tar 归档与 `-cdd` 目录清理 | 靶场实测（原卡）+ 文档核对（R-KALI-688 补写） |
| R-KALI-155 | [明文远程服务.md](明文远程服务.md) | Telnet/FTP 明文登录与只读探查、`lftp` 与 `tftp`/`atftp` 下载参数和退出码核对 | 文档核对（R-KALI-155） |

## 相关

- 上级：[横向移动机制](../../README.md)
- Web 侧详细命令卡：[Web 操作命令卡](../../../../../Web安全/操作命令卡/README.md)
- 扫描结果判读：[扫描与结果判读](../../../../../Web安全/扫描与结果判读/README.md)

## 来源与许可

- openssl 3.6.5、curl 8.22.0、nmap 7.991、whatweb 0.6.4、ffuf 2.3.0、gobuster、dirsearch 实测；工具许可按各自上游仓库。

<!-- kb-navigation:start -->

- [DNS与子域.md](DNS与子域.md)
- [LDAP查询.md](LDAP查询.md)
- [Linux本机查询.md](Linux本机查询.md)
- [SMB枚举.md](SMB枚举.md)
- [SNMP与时间.md](SNMP与时间.md)
- [TLS证书.md](TLS证书.md)
- [Web指纹.md](Web指纹.md)
- [Windows本机查询.md](Windows本机查询.md)
- [云凭证位置.md](云凭证位置.md)
- [凭据位置搜索.md](凭据位置搜索.md)
- [端口与服务.md](端口与服务.md)
- [证据保存.md](证据保存.md)
- [远程管理端口.md](远程管理端口.md)
- [邻接主机.md](邻接主机.md)

<!-- kb-navigation:end -->
