# dnsrecon 记录与区域传送（R-SCN-10）

- 服务：DNS 枚举（SOA/NS/MX/A/TXT/SRV、DNSSEC、区域传送、字典爆破） ｜ 端口：53/udp、53/tcp ｜ 动作：枚举域记录与子域，检测 AXFR 与版本绑定 ｜ 工具：`dnsrecon` ｜ 适用系统与版本：dnsrecon 1.3.x（Kali Rolling，核对 1.3.1）；被测为 BIND 9.x 等权威/递归 DNS ｜ 前提：能向目标权威或递归 DNS 发查询；区域传送只用于授权靶场或自己控制的域 ｜ 占位符：`<TARGET_IP>`、`<DOMAIN>`、`<SUBDOMAINS>` ｜ 证据状态：靶场实测

## 标准枚举

`dnsrecon -d <DOMAIN> -n <TARGET_IP> -t std`
条件：需要一次查全 SOA/NS/A/MX/TXT/SRV、DNSSEC 与版本绑定时使用。
作用：-d 目标域，-n 指定 DNS 服务器，-t std 标准枚举；输出每类记录一行，并对 zone 做 DNSSEC 与 CHAOS TXT `version.bind` 查询。

## 区域传送模式

`dnsrecon -d <DOMAIN> -n <TARGET_IP> -t axfr`
条件：仅在对授权域验证是否允许任意来源区域传送时使用。
作用：-t axfr 对 NS 列出的每个服务器尝试 AXFR；成功打印 `Has port 53 TCP Open` 与 `Zone Transfer was successful!!` 并逐条列出 NS/A/TXT/SRV 记录，失败为 `Zone Transfer Failed!` 或超时。

## 字典爆破

`dnsrecon -d <DOMAIN> -n <TARGET_IP> -t brt -D <SUBDOMAINS>`
条件：区域传送被拒或不可用时，用自定义字典做子域爆破；字典每行一个前缀。
作用：-t brt 启用爆破，-D 指定字典文件；结果末尾给出 `N Records Found`。

## 预期输出与失败分支

- 标准枚举：`SOA <ns> <ip>`、`NS <ns> <ip>`、`MX <mx> <ip>`、`A <domain> <ip>`、`TXT <domain> v=spf1 ...` 等行；有服务记录时另见 `SRV _ldap._tcp.<DOMAIN> ... 389`、`SRV _sip._tcp.<DOMAIN> ... 5060`。
- `ERROR No answer for DNSSEC query for <DOMAIN>`：没查回 DNSKEY/DS，常见于未签名内网区，不表示查询失败，记录「未签名」即可。
- `ERROR Recursion enabled on NS Server <TARGET_IP>`：提示该 NS 接受任意来源递归，是开放递归的线索。
- `Bind Version for <TARGET_IP> "<版本>"`：来自 CHAOS TXT `version.bind`，能返回说明 named 未关闭版本暴露。
- 区域传送成功：`Zone Transfer was successful!!` 并列出全区记录（NS、TXT、A、SRV 等）；失败：`Zone Transfer Failed!` 或超时，转 `-t brt` 字典爆破或 `-t std`。
- 字典爆破：命中前缀返回 A 记录，未命中不返回记录；若配了泛解析，先用随机词测一个基线地址再过滤同值结果。
- `Could not resolve domain` / 连接超时：确认 `-n` 指定的是该域权威服务器或可用递归服务器，域名拼写与 TCP/UDP 53 可达。
- 拿到主机名列表：转 [DNS 与子域](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/DNS与子域.md) 与 [Web 指纹](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/Web指纹.md)。

## 对应检测观测

- 短时间大量 NXDOMAIN 与查询不同子域（字典爆破特征）。
- AXFR 请求与随后一次成功的 TCP 53 大量数据传输。
- 对 `version.bind`（CHAOS 类）的 TXT 查询。

## 来源与许可

- dnsrecon 1.3.x（GPLv3 上游）；项目自行补写，MIT 许可。
- Kali Rolling 靶场实测（核对 1.3.1）。
