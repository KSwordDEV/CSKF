# dig 排查 DNS（R-PROTO-15）

- 服务：DNS 查询与排查 ｜ 端口：53/udp、53/tcp（`-p <PORT>` 可指定） ｜ 动作：指定服务器与记录类型查询、判读应答状态与连接错误、区传送与 DNSSEC 粗查 ｜ 工具：`dig` ｜ 适用系统与版本：Linux，dig 9.18–9.20（BIND） ｜ 前提：可访问的 DNS 服务器；`+trace` 需能访问外网根/顶级域 ｜ 占位符：`<SERVER>`、`<DOMAIN>`、`<NAME>`、`<TYPE>`、`<PORT>`、`<QUERIES>` ｜ 证据状态：靶场实测

## 基本查询与指定服务器

`dig @<SERVER> <NAME> +short`
条件：需要向指定服务器查询某名字、只看答案值时使用。
作用：`@` 指定服务器，`+short` 只输出答案值，默认查 A。
`dig @<SERVER> <NAME> <TYPE> +short`
条件：需要查询其他记录类型时使用。
作用：`<TYPE>` 可为 `A`、`AAAA`、`MX`、`TXT`、`NS`、`SRV`、`SOA`、`CNAME`，`+short` 只输出值。
`dig @<SERVER> <NAME> +norecurse`
条件：查权威服务器上的记录、不需要递归时使用。
作用：`+norecurse` 不带 RD 位；头部出现 `flags: qr aa ra` 说明返回的是权威应答（aa）且服务器支持递归（ra）。
`dig @<SERVER> <NAME> +tcp`
条件：UDP 应答被截断或需要验证 TCP 53 可达时使用。
作用：`+tcp` 强制用 TCP（默认先 UDP，截断才回退）。
`dig -f <QUERIES> @<SERVER> +short`
条件：需要批量查询时使用。
作用：`-f` 读取查询文件，每行一个 `name type`，`+short` 只输出答案。

判读：查 `.local` 结尾的名字时 dig 会打印 `WARNING: .local is reserved for Multicast DNS`，但仍会请求指定服务器，应忽略警告看实际应答（`NOERROR` 且 ANSWER 段为空、AUTHORITY 为 SOA，或直接得到 A 记录）。MX 应答形如 `MX 10 mail.<DOMAIN>`（附加段带 A），TXT 形如 `"v=..."`，SRV 形如 `SRV 0 100 5060 sip.<DOMAIN>`。

## 状态判读

- `status: NOERROR` + ANSWER > 0：正常命中。
- `status: NXDOMAIN`：域名不存在。
- `status: SERVFAIL`：服务器无法解析/配置错误（例如查询不存在的区）；也常见于上游超时。
- `SERVFAIL` 并不代表网络不通，要再加上游或 `+trace` 判定。

## 连接错误

`dig @<SERVER> -p <PORT> <NAME> +short`
条件：怀疑端口未监听或被防火墙拦截时，对一个未监听端口试连。
作用：`-p` 指定非 53 端口；返回 `communications error to <SERVER>#<PORT>: connection refused` 说明端口未监听或防火墙 REJECT（收到 RST），超时无应答则是被 DROP。

## 区传送与 DNSSEC（细节见 DNS校验.md）

`dig @<SERVER> <DOMAIN> AXFR`
条件：测试服务器是否对当前来源开放区传送时使用。
作用：请求 AXFR 整区传送，成功时输出 `XFR size: N records` 及全部记录。
`dig @<SERVER> <DOMAIN> +dnssec`
条件：需要带 DNSSEC 记录（DO 位）查询时使用。
作用：`+dnssec` 置 DO 位，响应附加 RRSIG/NSEC（若区已签名）。
`dig @<SERVER> <DOMAIN> +trace`
条件：需要从根开始逐级迭代追踪时使用；会向外网发起查询。
作用：`+trace` 绕过本机递归设置，从根 NS 逐级查询并显示每级应答。

判读：`+dnssec` 只出现 `EDNS: flags: do` 而无 RRSIG 说明区未签名；`+trace` 正常应能看到根区 NS 列表与 RRSIG/NSEC 记录。细节见 [DNS校验.md](DNS校验.md)。

## 失败输出与下一分支

- `connection refused` → 服务器端口没开或防火墙 RST；确认 `ss -lunp | grep :53`。
- `communications error ... timed out` → 包被丢；检查路由和防火墙；`dig +time=2 +tries=1` 缩短等待。
- `couldn't get address for ...` / `is not a legal name (empty label)` → 名字语法错误（如连续两个点 `..`）。
- `dig: ... no servers could be reached` → 未指定服务器且 `/etc/resolv.conf` 无可用 nameserver。
- `status: REFUSED` → 服务器拒绝该查询（`allow-query` 限制或非本机维护的区）。

## 对应检测观测

- 外部主机对本网 DNS 发起 AXFR 属高危信号；对本机日志中 `query`/`xfr` 做关联。
- 连续 NXDOMAIN 与高频不同子域（如 `a1.<DOMAIN>`、`a2.<DOMAIN>`）是 DNS 隧道/子域爆破特征；`rcode` 统计可用 `tshark -z dns` 或 Zeek。

## 来源与许可

- 命令来自 dig 9.20.x 实测与 `man dig`；BIND 为 ISC 许可；卡片为项目补写，MIT 许可。
