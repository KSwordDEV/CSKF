# dnsenum 与 fierce（R-SCN-11）

- 服务：DNS 记录枚举与子域爆破、区域传送检查 ｜ 端口：53/udp、53/tcp ｜ 动作：枚举域记录与子域，检查是否允许 AXFR ｜ 工具：`dnsenum`、`fierce`、`dig` ｜ 适用系统与版本：dnsenum 1.3.x、fierce（Kali 打包版）；被测为 BIND 9.x 等支持 AXFR 的权威 DNS（Kali Rolling） ｜ 前提：DNS 可达，只对授权域或靶场做 ｜ 占位符：`<TARGET_IP>`、`<DOMAIN>` ｜ 证据状态：靶场实测

## dnsenum

`dnsenum --dnsserver <TARGET_IP> --threads 5 <DOMAIN>`
条件：需要一次完成 A/NS/MX 查询、区域传送尝试、字典爆破与反向网段扫描时使用；`<TARGET_IP>` 指向目标域权威/递归服务器或本地解析器。
作用：--dnsserver 指定 DNS 服务器，--threads 5 设并发；内部依次做 A/NS/MX 查询、对 NS 表列出的服务器尝试 AXFR、内置字典爆破与 class C 反向网段遍历。

## fierce

`fierce --domain <DOMAIN> --dns-servers <TARGET_IP>`
条件：需要先尝试区域传送、失败后再字典爆破时使用。
作用：--domain 指定目标域，--dns-servers 指定 DNS；输出 NS/SOA 与子域清单，AXFR 成功时打印 `Zone: success` 并列出全区记录，失败时自动转字典模式。
`dig @<TARGET_IP> <DOMAIN> AXFR`
条件：dnsenum 报 `AXFR record query failed` 时，用它独立复核区域传送是否真的被拒绝。
作用：`@` 指定服务器，`AXFR` 请求整区传送；返回以 SOA 开始、SOA 结束的全部记录即成功，`Transfer failed.` 或 `communications error` 为失败。

## 预期输出与失败分支

- dnsenum 输出分段标题如 `Host's addresses`、`Name Servers`、`Mail (MX) Servers`，随后 `Brute forcing with ...` 列出字典命中的子域（A/AAAA/CNAME 记录，常见名如 `www`、`mail`、`dev`、`ns1`、`vpn`、`ftp` 等）。
- 区域传送段打印 `unresolvable name: ... at /usr/bin/dnsenum line ... thread ...` 与 `AXFR record query failed: no nameservers`：这是 dnsenum 解析 NS 名称的路径问题（NS 返回回环或内网地址时常见），**不是**目标禁止 AXFR；是否允许区域传送以 `dig` 或 dnsrecon `-t axfr` 的结果为准。
- 反向网段段（`class C netranges`）在没有对应公网网段时为空，内网域属正常。
- fierce 输出 `NS:`、`SOA:` 与 `Zone: success`，随后列出 SOA/NS/A/MX/TXT/SRV/CNAME 全部记录；看到 `Zone: success` 后不必再爆破。未出现 `Zone: success` 时看输出后半段是否经字典列出子域。
- dnsenum `AXFR record query failed`：先用上面的 `dig` 复核，成功则工具报告可忽略。
- fierce 区域传送失败：记录失败的 NS 与返回码，改 dnsrecon 的 `-t brt` 字典爆破。
- 字典爆破命中全指向同一地址：泛解析，先用随机词子域做基线再过滤。
- 拿到子域清单：转 [DNS 与子域](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/DNS与子域.md) 整理，再交给 [Web 指纹](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/Web指纹.md)。

## 对应检测观测

- dnsenum 默认使用内置字典（`/usr/share/dnsenum/dns.txt`）中的高频子域，产生成串 NXDOMAIN。
- fierce 先发 AXFR 再发字典查询，DNS 日志里两类请求相邻出现。
- 大数据量 TCP 53 响应（成功 AXFR）。

## 来源与许可

- 项目自行补写，MIT 许可；dnsenum 1.3.1、fierce 在 Kali Rolling 靶场实测。
- 工具许可按各自上游仓库。
