# DNS 与子域枚举（R-REC-01）

- 适用系统与版本：实测 dig 9.20.31-1-Debian、dnsrecon 1.3.1、dnsenum 1.3.1、fierce（Kali Rolling 2026.3，WSL2）。
- 前提：能向目标 DNS 服务器（或递归解析器）发查询；区域传送只对配置了允许传输的权威服务器有意义，实测在本地授权靶场做，不对第三方域名做。
- 占位符：`<DNS_IP>`、`<DOMAIN>`、`<SUBDOMAINS>`。
- 证据状态：靶场实测（`work/redteam/lab-20261222/raw/run1.txt`）。

靶场：本机 named 监听 `127.0.0.1:53`，区域 `lab.local` 配置了 A/NS/MX/TXT/SRV/CNAME 与一个反向区 `10.20.30.in-addr.arpa`，且 `allow-transfer { any; }`。

## 基础记录查询

```bash
# A 记录：+short 只输出地址，适合脚本；不加时能看到 flags、TTL、status
dig @<DNS_IP> www.<DOMAIN> A +short
# 其他记录类型：分别查 MX/TXT/NS/CNAME/SRV，SRV 名字带服务前缀
dig @<DNS_IP> <DOMAIN> MX
dig @<DNS_IP> <DOMAIN> TXT +short
dig @<DNS_IP> <DOMAIN> NS +short
dig @<DNS_IP> _ldap._tcp.<DOMAIN> SRV +short
dig @<DNS_IP> blog.<DOMAIN> CNAME +short
# 反向解析：-x 只接受 IP，查的是 in-addr.arpa 区域
dig @<DNS_IP> -x <TARGET_IP> +short
```

实测输出（`run1.txt` 第 6–40 行）：

- A：`127.0.0.1`。
- MX：`lab.local. 300 IN MX 10 mail.lab.local.`，附加段给出 `mail.lab.local. A 127.0.0.1`。
- TXT：`"v=spf1 mx -all"`（`-all` 表示未列出的发信源全部拒绝）。
- SRV：`0 100 389 ldap.lab.local.`（优先级 0、权重 100、端口 389）。
- CNAME：`blog.lab.local.` 指向 `www.lab.local.`。
- 反向解析 `127.0.0.1` 无输出，因为反向区是 `10.20.30.in-addr.arpa`，与回环地址不匹配。反向查询要按目标网段对应的 in-addr.arpa 名来查，不是一律查 127.0.0.1。

dig 对 `.local` 会打印 `;; WARNING: .local is reserved for Multicast DNS`，仅提示，不影响查询。

## NXDOMAIN 与响应标志

```bash
# 查一个不存在的名字，看 status 与 ANSWER 数
dig @<DNS_IP> nonexist.<DOMAIN> A
# +norecurse 时不带 rd 标志，用于判断服务器是否提供递归
dig @<DNS_IP> www.<DOMAIN> +norecurse
# +tcp 走 TCP 53，与 UDP 结果对照（大响应或被截断时使用）
dig @<DNS_IP> +tcp www.<DOMAIN> +short
```

实测：不存在的名字返回 `status: NXDOMAIN`、`ANSWER: 0`、`AUTHORITY: 1`（SOA）；`+norecurse` 的 flags 为 `qr aa ra`（没有 `rd`）；`+tcp` 返回同样的 `127.0.0.1`。`nslookup www.lab.local 127.0.0.1` 得到 `Address: 127.0.0.1`。

## 区域传送

```bash
# AXFR 全量拉取区域；+noall +answer 只保留记录行
dig @<DNS_IP> <DOMAIN> AXFR +noall +answer
```

实测成功，输出 18 条记录（第 48–65 行）：开头和结尾各一条 SOA（版本 `2026122101`），中间是 NS/A/MX/TXT/SRV/CNAME。区域传送成功说明权威服务器对任意来源允许 AXFR；未配置 `allow-transfer` 限制时常见输出是 `Transfer failed.`，此时改用字典枚举。

## 字典枚举与工具交叉

```bash
# dnsrecon 标准枚举：SOA/NS/MX/A/TXT/SRV + DNSSEC + 版本探测
dnsrecon -d <DOMAIN> -n <DNS_IP> -t std
# dnsrecon 区域传送模式
dnsrecon -d <DOMAIN> -n <DNS_IP> -t axfr
# dnsrecon 字典爆破：-D 指定字典，-t brt
dnsrecon -d <DOMAIN> -n <DNS_IP> -t brt -D <SUBDOMAINS>
# dnsenum：先做区域传送再字典爆破
dnsenum --dnsserver <DNS_IP> --threads 5 <DOMAIN>
# fierce：区域传送优先，失败再爆破
fierce --domain <DOMAIN> --dns-servers <DNS_IP>
```

实测判读（`run1.txt` 第 83–213 行）：

- `dnsrecon -t std` 会额外打印 `ERROR No answer for DNSSEC query for lab.local`、`ERROR Recursion enabled on NS Server 127.0.0.1` 和 `Bind Version for 127.0.0.1 "9.20.31-1-Debian"`。版本行来自 CHAOS TXT 查询，是否返回取决于 named `version` 配置；它不是漏洞本身。
- `dnsrecon -t axfr` 打印 `Zone Transfer was successful!!` 并列出 10 个 A 记录与 SRV；字典爆破 `-t brt` 在 9 词字典里命中 www/mail/api/dev/vpn 共 5 条。
- `dnsenum` 在本靶场报 `unresolvable name: ns1.lab.local` 与 `AXFR record query failed: no nameservers`，原因是为回环地址监听/解析顺序的 DNS 查询路径问题；随后它用 `/usr/share/dnsenum/dns.txt` 爆破得到 blog(CNAME)/www/mail/dev/ns1/vpn/ftp。看到 AXFR failed 时先用 `dig ... AXFR` 独立确认，不要直接下「禁止传送」的结论。
- `fierce` 输出 `Zone: success` 并打印全区；区域传送成功时无需字典。
- 记录的 TTL 均为 300，CNAME 与 A 会一起出现（blog → www），整理结果时按规范名归并。

## 失败输出与下一分支

- 查询超时或 `connection refused`：确认目标 53 端口和协议（UDP/TCP）可达，再看是否是该域名实际权威服务器。
- `Transfer failed.` / `AXFR record query failed`：转字典枚举（`dnsrecon -t brt` 或 `dnsenum`）。
- 全部子域解析到同一地址：可能是泛解析，先用随机子域名测一次基线，再剔除同值命中。
- 发现 `_ldap._tcp`、`_kerberos._tcp` 等 SRV：转 [域控发现](../../../../../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/域控发现.md) 与 [LDAP 查询](LDAP查询.md)。
- 发现 Web 主机名：转 [Web 指纹](Web指纹.md) 与 [Web 利用链](../../../../../Web安全/操作命令卡/场景入口/Web利用链.md)。

## 对应检测观测

- 单个外部来源在短时间内请求大量不存在子域名（NXDOMAIN 洪峰），随后命中少量正常记录。
- 失败的 AXFR 请求：DNS 日志中 `client ... AXFR` 后跟 transfer denied；成功的 AXFR 正常业务很少出现，应单独告警。
- CHAOS TXT `version.bind` 查询（`dig @ns version.bind CH TXT`）与实际业务查询类型不同。

## 来源与许可

- dig（BIND 9.20.31-1-Debian）、dnsrecon 1.3.1、dnsenum 1.3.1、fierce 实测；工具许可按各自上游仓库。
- 靶场区域文件与脚本在 `work/redteam/lab-20261222/`（本地，被 `.gitignore` 忽略）。
