# dig 排查 DNS（R-PROTO-15）

- 适用系统与版本：Linux；实测 dig 9.20.31-1-Debian（Kali GNU/Linux Rolling 2026.3，WSL2）。
- 前提：可访问的 DNS 服务器（靶场 `127.0.0.1:53` 为自建 BIND 9.20.31）。
- 占位符：`<SERVER>`、`<DOMAIN>`、`<NAME>`、`<TYPE>`。
- 证据状态：靶场实测（`work/redteam/lab-20261226/raw/run5.txt` 第 1–30 行、第 54–359 行、第 390–408 行）。

## 基本查询与指定服务器

```bash
# @ 指定服务器；+short 只输出答案值；默认查 A
dig @<SERVER> <NAME> +short
# 指定记录类型：A AAAA MX TXT NS SRV SOA CNAME
dig @<SERVER> <NAME> MX +short
# 不递归（查权威区上的记录）：+norecurse
dig @<SERVER> <NAME> +norecurse
# 强制 TCP（默认先 UDP，截断才回退）：+tcp
dig @<SERVER> <NAME> +tcp
# 批量文件查询（每行 name type）
dig -f queries.txt @<SERVER> +short
```

实测要点：

- 查 `lab.local` 时 dig 会打印 `WARNING: .local is reserved for Multicast DNS`，但仍然请求指定服务器并得到 `NOERROR`、ANSWER: 0、AUTHORITY 为 SOA（`run5.txt:3-27`）。判读：`.local` 是 mDNS 保留域，要忽略该警告看实际应答。
- 查 `api.lab.local` 得 A `127.0.0.1`（`run5.txt:185-208`，`+tcp` 也相同）。
- `+norecurse` 的头部 `flags: qr aa ra` 说明服务器返回权威应答（aa）；`ra` 表示服务器支持递归（`run5.txt:210-239`）。
- MX/TXT/SRV 联合查询（`run5.txt:54-155`）：`MX 10 mail.lab.local`（附加段带 A）、`TXT "v=lab6-test"`、`SRV 0 100 5060 sip.lab.local`、`SOA ns1.lab.local. admin.lab.local. 2026122101 3600 600 86400 300`。

## 状态判读

- `status: NOERROR` + ANSWER > 0：正常命中。
- `status: NXDOMAIN`：域名不存在（`run5.txt:241-264`）。
- `status: SERVFAIL`：服务器无法解析/配置错误（查不存在的区 `example.com` 在本机配置下返回 SERVFAIL，`run5.txt:266-284`）；也常见于上游超时。
- `SERVFAIL` 并不代表网络不通，要再加上游或 `+trace` 判定。

## 连接错误

```bash
# 指定不存在的端口（应报 connection refused）
dig @127.0.0.1 -p 5399 <NAME> +short
```

实测（`run5.txt:361-367`）：`;; communications error to 127.0.0.1#5399: connection refused`。判读：端口未监听或防火墙 REJECT（收到 RST）；若超时无应答则是被 DROP。

## 区传送与 DNSSEC（细节见 DNS校验.md）

```bash
# 请求 AXFR 整区传送；记录被截断或允许时一次拿全
dig @<SERVER> <DOMAIN> AXFR
# 带 DNSSEC 记录（DO 位）
dig @<SERVER> <DOMAIN> +dnssec
# 从根开始逐级迭代追踪（会发外网查询）
dig @<SERVER> <DOMAIN> +trace
```

实测：`dig @127.0.0.1 lab.local AXFR` 返回 `XFR size: 11 records`（含 SOA/MX/TXT/NS/SRV 和 6 条 A，`run5.txt:286-305`）；`+dnssec` 只出现 `EDNS: flags: do`，无 RRSIG（本靶场区未签名，`run5.txt:307-330`）；`+trace` 从 127.0.0.1 往上查根 NS 列表（本机外网可达，`run5.txt:332-359`）。

## 失败输出与下一分支

- `connection refused` → 服务器端口没开或防火墙 RST；确认 `ss -lunp | grep :53`。
- `communications error ... timed out` → 包被丢；检查路由和防火墙；`dig +time=2 +tries=1` 缩短等待。
- `couldn't get address for ...` / `is not a legal name (empty label)` → 名字语法错误（如 `nonexist..lab.local`），`run5.txt:370-371` 实测到该报错。
- `dig: ... no servers could be reached` → 未指定服务器且 `/etc/resolv.conf` 无可用 nameserver。
- `status: REFUSED` → 服务器拒绝该查询（配置 `allow-query` 限制或非本机维护的区）。

## 对应检测观测

- 外部主机对本网 DNS 发起 AXFR 属高危信号；对本机日志中 `query`/`xfr` 做关联。
- 连续 NXDOMAIN 与高频不同子域（如 `a1.example`、`a2.example`）是 DNS 隧道/子域爆破特征；`rcode` 统计可用 `tshark -z dns` 或 Zeek。

## 来源与许可

- 命令来自 dig 9.20.31-1-Debian 实测与 `man dig`；BIND 为 ISC 许可。
- 靶场区文件在 `work/redteam/lab-20261226/`，原始输出在 `raw/run5.txt`（本地）。
