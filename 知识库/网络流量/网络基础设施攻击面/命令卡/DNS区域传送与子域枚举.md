# DNS 区域传送与子域枚举（R-NET-03）

- 服务：DNS 服务器
- 端口：53/udp、53/tcp（或自定义 `<PORT>`）
- 动作：尝试 AXFR 区域传送、用字典枚举子域并做 PTR 反查
- 工具：`dig`
- 适用系统与版本：BIND 9.20.x dig；靶场实测 9.20.31
- 前提：目标 DNS 服务器授权测试；仅在授权域名/网段执行
- 占位符：`<DNS_SERVER>`、`<PORT>`、`<ZONE>`、`<DOMAIN>`、`<TARGET_IP>`、`<WORD>` 
- 证据状态：靶场实测

## 区域传送（AXFR）

```bash
dig @<DNS_SERVER> -p <PORT> <ZONE> AXFR +noall +answer
```
条件：DNS 服务器允许向当前来源传送区域时使用；授权测试前确认范围。
作用：AXFR 请求完整区域传送，+noall +answer 只输出记录行（SOA/NS/RRSIG/DNSKEY 等）。

## 子域枚举

```bash
for name in www mail vpn dev test api ns1 dc1 git admin portal; do dig @<DNS_SERVER> -p <PORT> "$name.<DOMAIN>" A +short | sed "s/^/$name.<DOMAIN> -> /"; done
```
条件：需要用小字典快速发现常见子域及其解析结果时使用；先排除泛解析干扰。
作用：for 遍历字典名，dig 的 +short 只输出去掉头部后的地址，sed 为每条结果加上 `名字 -> ` 前缀。

```bash
dig @<DNS_SERVER> -p <PORT> random-<WORD>.<DOMAIN> A +short
```
条件：在枚举前后检查泛解析是否启用时使用。
作用：查询随机不存在名字，若返回地址说明存在 wildcard；<WORD> 替换为随机串。

```bash
dig @<DNS_SERVER> -p <PORT> -x <TARGET_IP> +short
```
条件：对已发现网段的反向解析做 PTR 枚举时使用。
作用：-x 将 IP 转换为 in-addr.arpa 反向 PTR 查询，+short 只输出主机名。

## 预期输出与失败分支

- AXFR 成功：输出完整区域记录，包括 `SOA`、`NS`、`MX`、`TXT`、`A`、`AAAA`、`DNSKEY`、`NSEC`、`RRSIG`、`*.` 泛解析等；可能包含多条 `RRSIG`。
- AXFR 被拒：`; Transfer failed.` 或 `communications error to <DNS_SERVER>#<PORT>: connection refused`。
- 子域枚举：每行 `<子域>.<域> -> <IP>` 或 `CNAME` 链末尾地址；若随机名也返回同一 IP，说明泛解析，应过滤掉与泛解析 IP 相同的结果。
- PTR：输出 `<主机名>.`；无反向区时为 NXDOMAIN 或无输出。
- 权限/授权错误：`REFUSED` 或 `SERVFAIL`；无 TCP 53 时 AXFR 无法进行（AXFR 走 TCP）。

## 对应检测观测

- DNS 服务器日志中的 `transfer of '<zone>/IN': AXFR started/ended`、高频畸形成功/失败查询。
- 大流量区传送与 DNS 枚举检测，见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。
- 横向阶段通过 DNS 反查发现内网主机，见 [横向移动机制检测映射](../../网络与内网移动/横向移动机制/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 BIND 9.20.31 工具集靶场实测及 `man dig`。
