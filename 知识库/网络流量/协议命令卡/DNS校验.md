# DNS 区传送与 DNSSEC 校验（R-PROTO-16）

- 适用系统与版本：Linux；实测 dig 9.20.31-1-Debian（Kali GNU/Linux Rolling 2026.3，WSL2）。
- 前提：可访问的目标 DNS 服务器；AXFR 需要服务端 `allow-transfer` 放通。
- 占位符：`<SERVER>`、`<DOMAIN>`、`<NS>`、`<KEYFILE>`。
- 证据状态：靶场实测（`work/redteam/lab-20261226/raw/run5.txt` 第 286–330 行）。

## 区传送（AXFR）

```bash
# 直接对指定服务器要整区；成功时一次拿到 SOA 起、SOA 止的全部 RR
dig @<SERVER> <DOMAIN> AXFR
# 只看传送记录，去掉计时/统计噪声
dig @<SERVER> <DOMAIN> AXFR +noall +answer +authority
# 用 TCP 显式（AXFR 本来就是 TCP）
dig +tcp @<SERVER> <DOMAIN> AXFR
# 对多个 NS 验证哪个允许传送
for ns in $(dig @<SERVER> <DOMAIN> NS +short); do echo "== $ns"; dig @$ns <DOMAIN> AXFR +short | head -5; done
```

实测（`run5.txt:286-305`）：`AXFR size: 11 records`，首行为 `lab.local. 300 IN SOA ns1.lab.local. admin.lab.local. 2026122101 3600 600 86400 300`，其后为 `A`（ns1/www/api/mail/sip/ftp 等）、`MX`、`TXT`（`"v=lab6-test"`）、`NS`、`SRV`。

判读：AXFR 成功 = 服务器对本次源 IP 开放传送，属于配置问题（暴露内网结构）；若返回 `Transfer failed.` 或 `communications error`，可能被 `allow-transfer` 拒绝或中途断开。

## DNSSEC：DO 位与 RRSIG

```bash
# 带 DO 位查询，响应会附加 RRSIG/NSEC 等记录（若区已签名）
dig @<SERVER> <DOMAIN> +dnssec
# 只看 flags 与 answer 段是否有 RRSIG
dig @<SERVER> <DOMAIN> +dnssec +noall +answer
# 查 DNSKEY（区密钥）
dig @<SERVER> <DOMAIN> DNSKEY +short
# 查 DS（从父区到子区的信任锚）
dig @<SERVER> <DOMAIN> DS +short
# 沿链验证：+dnssec +trace 从根逐步校验
dig @127.0.0.1 <DOMAIN> +dnssec +trace
```

实测（`run5.txt:307-330`）：`+dnssec` 只显示 `flags: qr aa rd; EDNS: version: 0, flags: do`，没有 RRSIG/DNSKEY，说明**该区未签名**（仅客户端设置了 DO 位）。`+trace` 时若查询外网名会从根 NS 开始迭代（本机可达外网，`run5.txt:332-359` 显示回根 NS 的查询与 RRSIG/NSEC 记录）。

判读要点：

- 出现 `RRSIG` 且 `status: NOERROR` → 有签名，接下来用 `delv`/`dig +sigchase` 或本地验证器校验是否有效。
- 出现 `SERVFAIL` 且服务器是校验型 → 签名过期或密钥不匹配。
- `DNSKEY` 为空而 `+dnssec` 正常 → 区未启用 DNSSEC，不代表解析故障。

## 文件校验与脚本化

```bash
# 导出 AXFR 结果到文件，然后用 diff 对比两次快照找出变更记录
dig @<SERVER> <DOMAIN> AXFR > axfr.before
# 对比（忽略 SOA 序号行）
diff <(grep -v ' SOA ' axfr.before | sort) <(grep -v ' SOA ' axfr.after | sort)
# 检查某域名在区里是否有对应的 A / AAAA
grep -E '<NAME>\.' axfr.before
```

## 失败输出与下一分支

- `Transfer failed.` → 服务器拒绝 AXFR（`allow-transfer` 限制）；确认目标 IP 是否在白名单，或用 `dig @<NS>` 对每个 NS 重试。
- `communications error to ... timed out` → 服务器监听了但防火墙/中间设备阻断 53/TCP；AXFR 必须 TCP。
- `status: NXDOMAIN`（对 zone 顶点）→ 查的域名不是该服务器托管区，检查 `@<SERVER>` 与域名后缀。
- 无 RRSIG → 未签名或服务器未带 `do` 回包；确认 dig 加了 `+dnssec` 且服务端启用了 dnssec。

## 对应检测观测

- 对外部源 IP 的 AXFR 请求在 BIND 的 query log 或包层可见；应纳入 DNS 告警规则（DNS 层 `dig axfr` 检测可用 `tshark -Y 'dns.flags.opcode == 4'` 粗筛）。
- 区传送产生的全量记录可直接导出为资产清单；在红队阶段，AXFR 是子域枚举收尾手段（见 [dnsenum与fierce.md](../../Web安全/扫描与结果判读/dnsenum与fierce.md)）。

## 来源与许可

- 命令来自 dig 9.20.31 实测与 `man dig`、`man named`；BIND 为 ISC 许可。
- 靶场区文件与原始输出在 `work/redteam/lab-20261226/`（本地）。
