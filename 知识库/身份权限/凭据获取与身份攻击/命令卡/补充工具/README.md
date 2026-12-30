# 补充工具命令卡（R-TOOL）

本目录收录 `RED-HANDOFF.md`「### 三十一、命令卡：网络认证、代理与隧道补充工具」（R-TOOL-01..15）的命令卡。全部在 Kali GNU/Linux Rolling 2026.3（WSL2）本地授权靶场 `work/redteam/lab-20261230/` 上运行：KDC（88）、sshd（2222）、Flask 登录页（18080）、pyftpdlib（2121），服务只绑 `127.0.0.1`。

## 索引

| 编号 | 命令卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-TOOL-01 | [Kerbrute.md](Kerbrute.md) | `userenum`/`passwordspray`/`bruteuser`、`--delay`、错误域静默 | 靶场实测 |
| R-TOOL-02 | [medusa.md](medusa.md) | `-M ssh/ftp`、`-t`/`-f`、`-e n`、`-d` 模块列表、`-C` 报错 | 靶场实测 |
| R-TOOL-03 | [hydra.md](hydra.md) | ssh/ftp/http-post-form、401 报错、`S=`/`F=` 判据、restore 文件 | 靶场实测 |
| R-TOOL-04 | [patator与crowbar.md](patator与crowbar.md) | `-x ignore`、`FILE0`、403/401 字数差、crowbar CIDR 与 sshkey | 靶场实测 |
| R-TOOL-05 | [netcat.md](netcat.md) | `nc -l -p`/`-lvnp`、`-c` vs `-e`、ncat `--ssl`/`--ssl-verify`/`--exec`/`--sh-exec`、`-z` 差异 | 靶场实测；ncat TLS 与实现差异为文档核对 |
| R-TOOL-06 | [socat.md](socat.md) | TCP/UDP、`OPENSSL-LISTEN`、客户端 `OPENSSL` 证书校验与 mTLS、TCP4/TCP6 地址族（补写）、`EXEC`/pty、`OPEN` 写文件 | 靶场实测（原卡）；文档核对（R-KALI-139 补写） |
| R-TOOL-07 | [ligolo-ng.md](ligolo-ng.md) | proxy/agent、`session`/`ifcreate`/`route_add`/`tunnel_start`、stdin 保持 | 靶场实测 |
| R-TOOL-08 | [chisel.md](chisel.md) | `--socks5` + `11081:socks`、`--auth`、端口转发、`R:` 反连 | 靶场实测 |
| R-TOOL-09 | [proxychains.md](proxychains.md) | 配置文件、`-f`、链模式、混合协议代理与 HTTP Basic 认证核对、`-N` 非选项纠错、verbose 校验 | 靶场实测（原卡）；文档核对（R-KALI-142 补写） |
| R-TOOL-10 | [sshuttle与SSH隧道.md](sshuttle与SSH隧道.md) | `-N -L/-R/-D`、`sshuttle` nat 模式；`-x` 排除、`--dns`/`--to-ns`、多网段与 `-e` | 靶场实测（需 root）；子网/DNS 为文档核对 |
| R-TOOL-11 | [frp与gost.md](frp与gost.md) | frps/frpc toml、token 错配、gost http/socks5/tcp/认证 | 靶场实测 |
| R-TOOL-12 | [DNS隧道.md](DNS隧道.md) | `iodined`/`iodine`、`dnscat2-server`/`dnscat --ping`、stdin 保持 | 靶场实测（需 root 或 CAP_NET_ADMIN） |
| R-TOOL-13 | [端口复用.md](端口复用.md) | `sslh --ssh/--http`、`iptables -t nat -A OUTPUT -j REDIRECT` | 靶场实测（回环需 OUTPUT 链） |
| R-TOOL-14 | [ssh-audit.md](ssh-audit.md) | 算法/密钥/指纹、`-j` JSON、`--lookup`、PerSourcePenalties 现象 | 靶场实测 |
| R-TOOL-15 | [出口验证.md](出口验证.md) | `cdn-cgi/trace`、`ifconfig.me`、DNS 解析器、延迟、路由 | 靶场实测 |
| R-KALI-075 | [ncrack.md](ncrack.md) | RDP/SSH/FTP/Telnet/HTTP 口令测试、`-p` 服务列表、`-m` 服务选项、`--connection-limit` 与 `-oN` 输出 | 文档核对 |
| R-KALI-076 | [RDP口令测试.md](RDP口令测试.md) | hydra/ncrack/medusa/crowbar/patator 的 RDP/NLA 低并发口令测试、NLA 探测与锁定标记判读 | 文档核对 |
| R-KALI-077 | [SMB口令测试.md](SMB口令测试.md) | hydra/medusa/ncrack/patator 的 SMB 本地口令、空口令与匿名会话、SMBv1/v2/3 边界 | 文档核对 |
| R-KALI-078 | [数据库口令测试.md](数据库口令测试.md) | MySQL/MSSQL/PostgreSQL/Redis 口令字典测试、hydra/medusa/patator 模块与认证边界 | 文档核对 |
| R-KALI-079 | [SNMP与LDAP口令测试.md](SNMP与LDAP口令测试.md) | SNMP community（hydra/medusa，READ/写边界）与 LDAPv2/v3 简单绑定（hydra，`ldap3`/`ldap2`） | 文档核对 |

## 实测环境与证据

- 原始输出：`work/redteam/lab-20261230/raw/run1.txt`..`run17b.txt`（本地，被 `.gitignore` 忽略）。
- 工具版本：kerbrute v1.0.3、medusa 2.3、hydra 9.7、patator 1.1.0、crowbar 0.4.2、nc.traditional 1.10-50.1、ncat 7.991、socat 1.8.1.3、ligolo-ng 0.9.2-0kali1、chisel 1.13.0-0kali1、proxychains-ng 4.17、sshuttle 2.0.0、frp 0.65.0、gost 2.12.0、iodine 0.7.0、dnscat 0.07、sslh 2.3.1、ssh-audit 3.9.0、OpenSSH 10.6p1。
- 卡内口令全部用 `<PASSWORD>` 等占位符；靶场一次性口令不随卡保存。

## 相关

- 协议侧的端口连通性与隧道卡：[协议命令卡/端口连通性.md](../../../../网络流量/协议命令卡/端口连通性.md)、[协议命令卡/隧道与转发.md](../../../../网络流量/协议命令卡/隧道与转发.md)、[协议命令卡/代理出口检查.md](../../../../网络流量/协议命令卡/代理出口检查.md)
- 身份命令卡：[身份命令卡/README.md](../身份命令卡/README.md)
- 口令攻击机制：[口令攻击与凭据复用/README.md](../../口令攻击与凭据复用/README.md)

## 来源与许可

- 各工具许可按上游仓库：kerbrute BSD-3-Clause、medusa GPL-2.0、hydra AGPL-3.0、patator GPL-2.0、crowbar GPL-3.0、nmap/ncat GPL-2.0、socat GPL-2.0、ligolo-ng AGPL-3.0、chisel MIT、proxychains-ng GPL-2.0、sshuttle LGPL-2.1、frp Apache-2.0、gost MIT、iodine ISC、dnscat2 BSD-3-Clause、sslh GPL-2.0、ssh-audit MIT。

<!-- kb-navigation:start -->

- [DNS隧道.md](DNS隧道.md)
- [Kerbrute.md](Kerbrute.md)
- [RDP口令测试.md](RDP口令测试.md)
- [SMB口令测试.md](SMB口令测试.md)
- [SNMP与LDAP口令测试.md](SNMP与LDAP口令测试.md)
- [chisel.md](chisel.md)
- [frp与gost.md](frp与gost.md)
- [hydra.md](hydra.md)
- [ligolo-ng.md](ligolo-ng.md)
- [medusa.md](medusa.md)
- [ncrack.md](ncrack.md)
- [netcat.md](netcat.md)
- [patator与crowbar.md](patator与crowbar.md)
- [proxychains.md](proxychains.md)
- [socat.md](socat.md)
- [ssh-audit.md](ssh-audit.md)
- [sshuttle与SSH隧道.md](sshuttle与SSH隧道.md)
- [出口验证.md](出口验证.md)
- [数据库口令测试.md](数据库口令测试.md)
- [端口复用.md](端口复用.md)

<!-- kb-navigation:end -->
