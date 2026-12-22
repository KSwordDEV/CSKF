# DNS 与子域枚举（R-REC-01）

- 服务：DNS（权威服务器/递归解析器） ｜ 端口：53/udp、53/tcp ｜ 动作：枚举基础记录、子域与区域传送 ｜ 工具：`dig`、`nslookup`、`dnsrecon`、`dnsenum`、`fierce` ｜ 适用系统与版本：BIND 9.20.x（dig）、dnsrecon 1.3.x、dnsenum 1.3.x、fierce（Kali Rolling 验证） ｜ 前提：能向目标 DNS 服务器或递归解析器发查询；区域传送只对配置了允许传输的权威服务器有意义，仅在授权范围内对自有域名做 ｜ 占位符：`<TARGET_IP>`、`<DOMAIN>`、`<SUBDOMAINS>` ｜ 证据状态：靶场实测

## 基础记录查询

`dig @<TARGET_IP> www.<DOMAIN> A +short`
条件：已知目标 DNS 服务器地址且需要查询某主机 A 记录时使用。
作用：`@` 指定服务器，`A` 为记录类型，`+short` 只输出地址，适合脚本；去掉 `+short` 可看到 flags、TTL 与 status。
`dig @<TARGET_IP> <DOMAIN> MX`
条件：查询邮件交换记录，判断是否存在邮件服务时使用。
作用：MX 类型输出优先级与邮件主机，ADDITIONAL 段常附带该主机的 A 记录。
`dig @<TARGET_IP> <DOMAIN> TXT +short`
条件：提取 TXT 记录（SPF、验证串、版本说明等）时使用。
作用：`+short` 只输出去掉引号外的原始字符串，如 `"v=spf1 mx -all"`（`-all` 表示未列出的发信源全部拒绝）。
`dig @<TARGET_IP> <DOMAIN> NS +short`
条件：确认域的权威服务器列表时使用。
作用：NS 类型返回该域的授权名称服务器。
`dig @<TARGET_IP> _ldap._tcp.<DOMAIN> SRV +short`
条件：判断域内是否提供 LDAP/Kerberos 等目录服务时使用；SRV 名字带服务前缀。
作用：SRV 输出 `优先级 权重 端口 目标`，如 `0 100 389 ldap.<DOMAIN>.`。
`dig @<TARGET_IP> blog.<DOMAIN> CNAME +short`
条件：确认某主机名是否为别名时使用。
作用：CNAME 类型返回规范名；CNAME 与目标的 A 记录会一起出现，整理结果时按规范名归并。
`dig @<TARGET_IP> -x <TARGET_IP> +short`
条件：查询目标网段对应的反向解析（PTR）时使用；`-x` 后只接受 IP。
作用：把 IP 转成 in-addr.arpa 名字查询；反向区与目标网段不匹配时无输出属正常，不是服务器异常。

判读：记录的 TTL 反映缓存时间；正向与反向要分别按各自区域查询。dig 对 `.local` 会打印 `;; WARNING: .local is reserved for Multicast DNS`，仅提示，不影响查询。

## NXDOMAIN 与响应标志

`dig @<TARGET_IP> nonexist.<DOMAIN> A`
条件：需要确认不存在的名字返回什么状态、与正常名字对照时使用。
作用：不存在的名字应返回 `status: NXDOMAIN`、`ANSWER: 0`、`AUTHORITY: 1`（SOA）；正常名字为 `NOERROR`。
`dig @<TARGET_IP> www.<DOMAIN> +norecurse`
条件：判断服务器是否提供递归解析时使用。
作用：`+norecurse` 请求不带 RD 标志，响应 flags 为 `qr aa ra`（没有 `rd`）；`ra` 表示是否支持递归。
`dig @<TARGET_IP> +tcp www.<DOMAIN> +short`
条件：UDP 响应被截断或需与 TCP 结果对照时使用。
作用：`+tcp` 改走 TCP 53，输出应与 UDP 查询一致。
`nslookup www.<DOMAIN> <TARGET_IP>`
条件：需要用不同客户端交叉验证解析结果时使用。
作用：第二个参数指定 DNS 服务器，输出中的 `Address:` 行即解析结果。

## 区域传送

`dig @<TARGET_IP> <DOMAIN> AXFR +noall +answer`
条件：目标为权威服务器且怀疑允许任意来源 AXFR 时使用（仅限授权范围）。
作用：AXFR 全量拉取区域，`+noall +answer` 只保留记录行；成功时首尾各一条 SOA（序列号见 SOA 记录），中间是 NS/A/MX/TXT/SRV/CNAME；输出 `Transfer failed.` 表示未允许传送，改用字典枚举。

## 字典枚举与工具交叉

`dnsrecon -d <DOMAIN> -n <TARGET_IP> -t std`
条件：需要一次性做标准记录枚举（SOA/NS/MX/A/TXT/SRV + DNSSEC + 版本探测）时使用。
作用：`-d` 目标域、`-n` 指定 DNS 服务器、`-t std` 标准枚举类型。
`dnsrecon -d <DOMAIN> -n <TARGET_IP> -t axfr`
条件：需要工具化验证区域传送时使用。
作用：`-t axfr` 对每个 NS 尝试区域传送。
`dnsrecon -d <DOMAIN> -n <TARGET_IP> -t brt -D <SUBDOMAINS>`
条件：区域传送失败、需要字典爆破子域时使用。
作用：`-t brt` 字典爆破，`-D` 指定子域字典文件。
`dnsenum --dnsserver <TARGET_IP> --threads 5 <DOMAIN>`
条件：需要用另一工具交叉验证子域与区域传送时使用。
作用：先做区域传送再字典爆破，`--dnsserver` 指定服务器，`--threads` 指定并发。
`fierce --domain <DOMAIN> --dns-servers <TARGET_IP>`
条件：需要区域传送优先、失败再爆破的第三工具交叉时使用。
作用：`--domain` 目标域，`--dns-servers` 指定 DNS 服务器。

判读：`dnsrecon -t std` 会额外打印 `ERROR No answer for DNSSEC query for <DOMAIN>`、`ERROR Recursion enabled on NS Server <TARGET_IP>` 和 `Bind Version for <TARGET_IP> "<版本>"`；版本行来自 CHAOS TXT 查询，是否返回取决于 named 的 `version` 配置，不是漏洞本身。`dnsrecon -t axfr` 打印 `Zone Transfer was successful!!` 并列出记录；`dnsenum` 可能因解析路径问题报 `unresolvable name: ns1.<DOMAIN>` 与 `AXFR record query failed: no nameservers`，随后仍会用内置字典爆破，看到 AXFR failed 时先用 `dig ... AXFR` 独立确认，不要直接下「禁止传送」的结论；`fierce` 输出 `Zone: success` 并打印全区，区域传送成功时无需字典。

## 预期输出与失败分支

- 查询超时或 `connection refused`：确认目标 53 端口和协议（UDP/TCP）可达，再看是否是该域名的实际权威服务器。
- `Transfer failed.` / `AXFR record query failed`：先用 `dig ... AXFR` 复核，再转字典枚举（`dnsrecon -t brt` 或 `dnsenum`）；区域传送成功说明权威服务器对任意来源允许 AXFR。
- 全部子域解析到同一地址：可能是泛解析，先用随机子域名测一次基线，再剔除同值命中。
- 发现 `_ldap._tcp`、`_kerberos._tcp` 等 SRV：转 [域控发现](../../../../../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/域控发现.md) 与 [LDAP 查询](LDAP查询.md)。
- 发现 Web 主机名：转 [Web 指纹](Web指纹.md) 与 [Web 利用链](../../../../../Web安全/操作命令卡/场景入口/Web利用链.md)。

## 对应检测观测

- 单个外部来源在短时间内请求大量不存在子域名（NXDOMAIN 洪峰），随后命中少量正常记录。
- 失败的 AXFR 请求：DNS 日志中 `client ... AXFR` 后跟 transfer denied；成功的 AXFR 正常业务很少出现，应单独告警。
- CHAOS TXT `version.bind` 查询（`dig @ns version.bind CH TXT`）与实际业务查询类型不同。

## 来源与许可

- dig（BIND 9.20.x）、dnsrecon 1.3.x、dnsenum 1.3.x、fierce 实测；工具许可按各自上游仓库；项目补写部分许可 MIT。
