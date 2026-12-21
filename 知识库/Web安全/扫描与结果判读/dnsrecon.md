# dnsrecon 记录与区域传送（R-SCN-10）

- 适用系统与版本：实测 dnsrecon 1.3.1（Kali Rolling 2026.3，WSL2）。
- 前提：能向目标权威/递归 DNS 发查询；区域传送只用于授权靶场或自己控制的域。
- 占位符：`<DNS_IP>`、`<DOMAIN>`、`<SUBDOMAINS>`。
- 证据状态：靶场实测（`work/redteam/lab-20261222/raw/run1.txt` 第 83–138 行）。

## 标准枚举

```bash
# -t std：查 SOA/NS/A/MX/TXT/SRV、DNSSEC 与版本绑定
dnsrecon -d <DOMAIN> -n <DNS_IP> -t std
```

实测输出（`run1.txt` 83–98 行）：

- `SOA ns1.lab.local 127.0.0.1`、`NS ns1.lab.local 127.0.0.1`、`MX mail.lab.local 127.0.0.1`、`A lab.local 127.0.0.1`、`TXT lab.local v=spf1 mx -all`。
- `SRV _ldap._tcp.lab.local ldap.lab.local 127.0.0.1 389`、`SRV _sip._tcp.lab.local sip.lab.local 127.0.0.1 5060`。
- 错误行 `ERROR No answer for DNSSEC query for lab.local` 表示没查回 DNSKEY/DS，常见于未签名的内网区，不表示查询失败。
- `ERROR Recursion enabled on NS Server 127.0.0.1` 提示该 NS 接受递归，是开放递归的线索。
- `Bind Version for 127.0.0.1 "9.20.31-1-Debian"` 来自 CHAOS TXT `version.bind`；能返回说明 named 未关闭版本暴露。

## 区域传送模式

```bash
# -t axfr：对 NS 列出的每个服务器尝试 AXFR
dnsrecon -d <DOMAIN> -n <DNS_IP> -t axfr
```

实测（`run1.txt` 101–126 行）：`127.0.0.1 Has port 53 TCP Open`、`Zone Transfer was successful!!`，随后逐条列出 `NS`、`TXT`、10 个 `A` 记录与 `SRV _ldap._tcp.lab.local ldap 389 100 no_ip`。看到 `Zone Transfer was successful!!` 即确认目标权威服务器对查询来源允许 AXFR；失败输出通常是 `Zone Transfer Failed!` 或超时，此时转字典爆破。

## 字典爆破

```bash
# -t brt -D 指定字典；每行一个前缀
dnsrecon -d <DOMAIN> -n <DNS_IP> -t brt -D <SUBDOMAINS>
```

实测（`run1.txt` 128–138 行）：字典含 `www dev api vpn mail admin test git cloud` 9 词，命中 `www/mail/api/dev/vpn` 5 条，最后 `5 Records Found`。未命中的 admin/test/git/cloud 说明不存在的子域不会返回 A。若真实环境配了泛解析，应先用随机词测一个基线地址，再过滤同值结果。

## 失败输出与下一分支

- `No answer for DNSSEC query`：不是失败，记录「未签名」即可。
- 区域传送失败：转字典爆破（`-t brt`）或标准枚举。
- `Could not resolve domain` / 连接超时：确认 `-n` 指定的是该域权威服务器或可用递归服务器，域名拼写与 TCP/UDP 53 可达。
- 拿到主机名列表：转 [DNS 与子域](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/DNS与子域.md) 与 [Web 指纹](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/Web指纹.md)。

## 对应检测观测

- 短时间大量 NXDOMAIN 与查询不同子域（字典爆破特征）。
- AXFR 请求与随后一次成功的 TCP 53 大量数据传输。
- 对 `version.bind`（CHAOS 类）的 TXT 查询。

## 来源与许可

- dnsrecon 1.3.1 实测；许可按上游仓库（GPLv3）。
- 靶场区域与输出在 `work/redteam/lab-20261222/`（本地，被 `.gitignore` 忽略）。
