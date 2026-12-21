# dnsenum 与 fierce（R-SCN-11）

- 适用系统与版本：实测 dnsenum 1.3.1、fierce（Kali Rolling 2026.3，WSL2）。
- 前提：DNS 可达，只对授权域/靶场做。
- 占位符：`<DNS_IP>`、`<DOMAIN>`。
- 证据状态：靶场实测（`work/redteam/lab-20261222/raw/run1.txt` 第 141–213 行）。

## dnsenum

```bash
# 指定 DNS 服务器与线程数；内部依次做 A/NS/MX 查询、区域传送、字典爆破、反向网段
dnsenum --dnsserver <DNS_IP> --threads 5 <DOMAIN>
```

实测输出（`run1.txt` 141–191 行）：

- Host's addresses：`lab.local. 300 IN A 127.0.0.1`；Name Servers：`ns1.lab.local.`；Mail (MX) Servers：`mail.lab.local.`。
- 区域传送段打印 `unresolvable name: ns1.lab.local at /usr/bin/dnsenum line 892 thread 1.` 与 `AXFR record query failed: no nameservers`。在 loopback 靶场里这是 dnsenum 解析 NS 名称的路径问题，**不是**目标禁止 AXFR。判断是否允许区域传送要以 `dig ... AXFR` 或 dnsrecon `-t axfr` 的结果为准。
- 字典爆破用内置 `/usr/share/dnsenum/dns.txt`，得到 `blog`(CNAME www)、`www`、`mail`、`dev`、`ns1`、`vpn`、`ftp`；按 ASN/网段段 `lab.local class C netranges` 为空（内网域没有公网网段）。

## fierce

```bash
# 区域传送优先，失败再做字典；--dns-servers 指定 DNS
fierce --domain <DOMAIN> --dns-servers <DNS_IP>
```

实测（`run1.txt` 193–213 行）：`NS: ns1.lab.local.`、`SOA: ns1.lab.local. (127.0.0.1)`、`Zone: success`，随后打印全区所有记录（SOA/NS/A/MX/TXT/SRV/A/CNAME）。看到 `Zone: success` 后不必再爆破；若区域传送失败 fierce 会自动改走字典（未见 `Zone: success` 时看输出后半段是否列出子域）。

## 失败输出与下一分支

- dnsenum `AXFR record query failed`：先用 `dig @<DNS_IP> <DOMAIN> AXFR` 确认，成功则工具报告可忽略。
- fierce 区域传送失败：记录失败的 NS 与返回码，改 dnsrecon `-t brt` 字典爆破。
- 字典爆破命中全指向同一地址：泛解析，先做随机语言义子域基线再过滤。
- 拿到子域清单：转 [DNS 与子域](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/DNS与子域.md) 整理，再交给 [Web 指纹](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/Web指纹.md)。

## 对应检测观测

- dnsenum 默认请求 `/usr/share/dnsenum/dns.txt` 中的高频子域，产生成串 NXDOMAIN。
- fierce 先发 AXFR 再发字典查询，DNS 日志里两类请求相邻出现。
- 大数据量 TCP 53 响应（成功 AXFR）。

## 来源与许可

- dnsenum 1.3.1、fierce 实测；许可按各自上游仓库。
- 靶场输出在 `work/redteam/lab-20261222/raw/run1.txt`（本地，被 `.gitignore` 忽略）。
