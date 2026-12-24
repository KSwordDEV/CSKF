# DNS 区传送与 DNSSEC 校验（R-PROTO-16）

- 服务：DNS 区传送（AXFR）与 DNSSEC ｜ 端口：53/tcp、53/udp ｜ 动作：尝试整区传送并核对区签名状态 ｜ 工具：`dig`、`grep`、`diff` ｜ 适用系统与版本：Linux，dig 9.20.x（BIND 9.20） ｜ 前提：可访问的目标 DNS 服务器；AXFR 需服务端 `allow-transfer` 放通 ｜ 占位符：`<SERVER>`、`<DOMAIN>`、`<NS>`、`<NAME>`、`<AXFR_BEFORE>`、`<AXFR_AFTER>` ｜ 证据状态：靶场实测

## 区传送（AXFR）

`dig @<SERVER> <DOMAIN> AXFR`
条件：向目标服务器请求整区传送时使用；需要 53/TCP 可达。
作用：直接对指定服务器要整区，成功时一次拿到 SOA 起、SOA 止的全部 RR，并在末尾打印 `XFR size: N records`。
`dig @<SERVER> <DOMAIN> AXFR +noall +answer +authority`
条件：只关心记录内容、不需要计时与统计段时使用。
作用：`+noall` 关闭全部输出，再只打开 `+answer`/`+authority`，去掉提示与统计噪声。
`dig +tcp @<SERVER> <DOMAIN> AXFR`
条件：需要显式走 TCP 时使用。
作用：`+tcp` 强制 TCP 传输（AXFR 本身即 TCP）。
`for ns in $(dig @<SERVER> <DOMAIN> NS +short); do echo "== $ns"; dig @$ns <DOMAIN> AXFR +short | head -5; done`
条件：目标有多个 NS，需要逐个确认哪台允许传送时使用。
作用：先用 `NS +short` 取 NS 列表，循环对每台执行 `dig AXFR +short`，`head -5` 只看前几条。

判读：AXFR 成功表示服务器对本次源 IP 开放传送，属于配置问题（暴露内网结构）；记录通常以 SOA 开头，其后可见 `A`、`MX`、`TXT`、`NS`、`SRV` 等类型。若返回 `Transfer failed.` 或 `communications error`，可能被 `allow-transfer` 拒绝或中途断开。

## DNSSEC：DO 位与 RRSIG

`dig @<SERVER> <DOMAIN> +dnssec`
条件：查询并观察区是否带 DNSSEC 签名时使用。
作用：`+dnssec` 在查询中置 DO 位，响应会附加 RRSIG/NSEC 等记录（若区已签名）。
`dig @<SERVER> <DOMAIN> +dnssec +noall +answer`
条件：只看 flags 与 answer 段是否有 RRSIG 时使用。
作用：`+noall +answer` 只保留答案段，配合 `+dnssec` 直接看有无 RRSIG。
`dig @<SERVER> <DOMAIN> DNSKEY +short`
条件：需要区签名密钥记录时使用。
作用：查询 DNSKEY（区密钥）。
`dig @<SERVER> <DOMAIN> DS +short`
条件：需要父区到子区的信任锚时使用。
作用：查询 DS 记录。
`dig @<SERVER> <DOMAIN> +dnssec +trace`
条件：需要从根开始逐级验证时使用；会向外网根/顶级域发起查询。
作用：`+trace` 从根 NS 开始迭代追踪，`+dnssec` 使每级响应携带签名记录。

判读：`+dnssec` 只显示 `flags: qr aa rd; EDNS: version: 0, flags: do` 而没有 RRSIG/DNSKEY，说明该区未签名（仅客户端设置了 DO 位）。`+trace` 查询外网名时会从根 NS 开始迭代，应能看到根区的 RRSIG/NSEC 记录。

判读要点：

- 出现 `RRSIG` 且 `status: NOERROR` → 有签名，接下来用 `delv`/`dig +sigchase` 或本地验证器校验是否有效。
- 出现 `SERVFAIL` 且服务器是校验型 → 签名过期或密钥不匹配。
- `DNSKEY` 为空而 `+dnssec` 正常 → 区未启用 DNSSEC，不代表解析故障。

## 文件校验与脚本化

`dig @<SERVER> <DOMAIN> AXFR > <AXFR_BEFORE>`
条件：需要留存区快照用于前后对比时使用。
作用：把 AXFR 全量结果重定向到文件；变更后再导出一份到 `<AXFR_AFTER>`。
`diff <(grep -v ' SOA ' <AXFR_BEFORE> | sort) <(grep -v ' SOA ' <AXFR_AFTER> | sort)`
条件：已有前后两份快照时使用。
作用：`grep -v ' SOA '` 去掉 SOA 序号行（避免序列号变化干扰），`sort` 对齐后由 `diff` 比较出新增与消失的记录。
`grep -E '<NAME>\.' <AXFR_BEFORE>`
条件：确认某域名在区里是否有对应记录时使用。
作用：按名字前缀检索快照，可看到其 `A` / `AAAA` 行。

## 预期输出与失败分支

- `Transfer failed.` → 服务器拒绝 AXFR（`allow-transfer` 限制）；确认源 IP 是否在白名单，或用 `dig @<NS>` 对每个 NS 重试。
- `communications error to ... timed out` → 服务器监听了但防火墙/中间设备阻断 53/TCP；AXFR 必须 TCP。
- `status: NXDOMAIN`（对 zone 顶点）→ 查的域名不是该服务器托管区，检查 `@<SERVER>` 与域名后缀。
- 无 RRSIG → 未签名或服务器未带 `do` 回包；确认 dig 加了 `+dnssec` 且服务端启用了 dnssec。

## 对应检测观测

- 对外部源 IP 的 AXFR 请求在 BIND 的 query log 或包层可见；应纳入 DNS 告警规则（DNS 层 `dig axfr` 检测可用 `tshark -Y 'dns.flags.opcode == 4'` 粗筛）。
- 区传送产生的全量记录可直接导出为资产清单；在红队阶段，AXFR 是子域枚举收尾手段（见 [dnsenum与fierce.md](../../Web安全/扫描与结果判读/dnsenum与fierce.md)）。

## 来源与许可

- 命令来自 dig 9.20.x 实测与 `man dig`、`man named`；BIND 为 ISC 许可；卡片为项目补写，MIT 许可。
