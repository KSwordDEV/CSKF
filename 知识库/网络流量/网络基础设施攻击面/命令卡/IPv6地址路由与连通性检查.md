# IPv6 地址、路由与连通性检查（R-NET-03）

- 服务：IPv6 网络栈 / HTTP 目标 ｜ 端口：不固定（例如 `<PORT>`） ｜ 动作：检查 IPv6 地址、路由、邻居、监听与回路/外部连通性；补写 IPv6 目标扫描、路径与 AAAA 解析 ｜ 工具：`ip`、`ping6`/`ping`、`curl`、`ss`、`nmap`、`traceroute6`、`dig` ｜ 适用系统与版本：iproute2、iputils（Kali Rolling 2026.3 核对）；curl 8.x、Nmap 7.9x ｜ 前提：本机或授权目标启用 IPv6；仅检查授权网段；`nmap -sS` 需 root/CAP_NET_RAW，`-p-` 全端口扫描需单独授权 ｜ 占位符：`<PORT>`、`<IPv6_TARGET>`、`<IFACE>`、`<DOMAIN>`、`<HOPS>` ｜ 证据状态：靶场实测（原卡）；文档核对（R-KALI-018 补写）

## 地址与路由

`ip -6 addr show`
条件：确认接口的 IPv6 地址（loopback、link-local、全局地址）时使用。
作用：`-6` 只显示 IPv6 地址信息，`show` 列出各接口。
`ip -6 route show`
条件：确认是否存在全局 IPv6 路由或仅有 link-local 路由时使用。
作用：`-6` 显示 IPv6 路由表。
`cat /proc/sys/net/ipv6/conf/all/disable_ipv6`
条件：确认内核是否禁用 IPv6 时使用；`0` 表示启用，`1` 表示禁用。
作用：读取 `all` 命名空间的 IPv6 禁用开关。
`cat /proc/net/if_inet6`
条件：从内核表确认各接口 IPv6 地址与 scope/prefix 时使用。
作用：读取内核 `if_inet6` 接口地址表，不依赖 ip 命令。

## 连通性与邻接

`ping6 -c 1 -W 1 ::1`
条件：确认本机 IPv6 回环协议栈是否工作时使用。
作用：`-c` 指定发送次数，`-W` 指定等待秒数，`::1` 为 IPv6 loopback。
`ping -6 -c 1 -W 1 2001:db8::1`
条件：验证 IPv6 外部/文档网段是否可达时使用；无路由时返回 `Network is unreachable`。
作用：`-6` 强制 IPv6，`-c` 次数，`-W` 超时。
`curl -g 'http://[::1]:<PORT>/'`
条件：访问监听在 IPv6 回环的 HTTP 服务时使用。
作用：`-g` 关闭 URL 中 globbing，使 `[::1]` 字面量可用，URL 指定端口与路径。
`ip -6 neigh show`
条件：查看 IPv6 邻居发现缓存与二层地址时使用。
作用：`-6 neighbor` 表显示已解析的邻居。

## 监听与扫描

`ss -ltn | grep <PORT>`
条件：确认服务是否监听在 IPv6 地址（如 `[::1]:<PORT>`）时使用。
作用：`-l` 仅监听，`-t` TCP，`-n` 数字显示，`grep` 过滤端口。
`nmap -6 -sT -Pn -p <PORT> ::1`
条件：对 IPv6 回环目标做 TCP 连接探测时使用。
作用：`-6` 启用 IPv6，`-sT` TCP 连接扫描，`-Pn` 跳过发现，`-p` 指定端口。

## IPv6 目标扫描与路径（R-KALI-018 补写）

`nmap -6 -sS -p- --open <IPv6_TARGET>`
条件：已获授权、需要对 IPv6 目标做全端口 SYN 扫描并只看开放端口时使用；`-sS` 需 root/CAP_NET_RAW，全端口扫描量大。
作用：`-6` 启用 IPv6，`-sS` SYN 扫描，`-p-` 覆盖 1–65535，`--open` 只输出开放端口；IPv6 无 ARP，主机发现与 IPv4 行为不同，通常配合 `-Pn` 或先确认路由。

`nmap -6 -sV -Pn -p <PORT> <IPv6_TARGET>`
条件：需要对已确认开放的 IPv6 端口做服务/版本识别时使用；比全端口扫描温和。
作用：`-6` IPv6、`-sV` 版本探测、`-Pn` 跳过发现、`-p` 指定端口；版本识别会产生额外探针，按授权范围限制。

`traceroute6 <IPv6_TARGET>`
条件：需要观察 IPv6 路径与跳数、定位过滤/黑洞时使用；链路可能过滤 ICMP/UDP，结果不完整不代表单跳。
作用：默认用 UDP/ICMP 逐步增加跳数；`-n` 不解析名称、`-m <HOPS>` 限制最大跳数（按 iputils 版本核对），需要相应权限。

`ping6 -I <IFACE> <IPv6_TARGET>`
条件：目标为 link-local 地址或需要指定出接口/源地址时使用；全局地址通常不需要 `-I`。
作用：`-I` 指定接口（或源地址），link-local 目标需带 zone/接口；`-c 1 -W 1` 可限制次数与超时；无路由时返回 `Network is unreachable`。

`dig <DOMAIN> AAAA +short`
条件：需要从 DNS 取得目标域名的 IPv6 地址、再决定扫描目标时使用。
作用：只查询 AAAA 记录并输出地址；`+short` 去掉段与统计，CDN/多地址会返回多行，需逐个核对授权范围。

## 预期输出与失败分支

- 地址：`inet6 ::1/128 scope host`、`inet6 fe80::.../64 scope link`；`if_inet6` 每行 `<32位hex地址> <接口索引> <前缀长度> <scope> <flags> <接口名>`。
- 路由：只有 `fe80::/64 dev <接口>` 时说明无全局 IPv6 路由；`2001:db8::1` 会返回 `ping: connect: Network is unreachable`。
- 回环：`ping6 ::1` 收到 1 个包、0% loss；本地 IPv6 HTTP 服务返回正文。
- 监听：`ss -ltn` 显示 `[::1]:<PORT> LISTEN`；`nmap -6` 显示 `<PORT>/tcp open`。
- 邻居：`ip -6 neigh show` 无输出表示尚未缓存邻居。
- IPv6 被禁用：`ping6`/`curl` 返回 `Network is unreachable` 或 `Address family not supported`；先检查 `disable_ipv6`。
- `nmap -6 -sS` 非 root 会报权限错误（或退回连接扫描）；`-p-` 全端口扫描请求量大，必须确认授权与速率，`--open` 只影响输出不代表只发少量包。
- link-local 目标需要 zone/接口（如 `fe80::1%<IFACE>`），`ping6 -I <IFACE>` 与 `traceroute6` 的接口选项按 iputils 版本核对；漏写 zone 会得到 `Invalid argument`/不可达。
- `traceroute6` 依赖 ICMPv6/UDP 返回，路径中间过滤时只显示部分跳或星号；无输出不能推断目标只有一跳，需结合 `-I`/`-T`（若版本支持）与目标侧日志。
- `dig AAAA +short` 可能返回多个地址、CDN 地址或过期记录；扫描前逐个对照授权清单，不能把 DNS 结果直接当作可扫范围。
- 旧版 nmap 或缺少 IPv6 支持时 `-6` 报错；记录 `nmap --version`，不要用 IPv4 的回退结果代替 IPv6 结论。

## 对应检测观测

- 主机 IPv6 地址/路由变更、IPv6 监听端口与邻居表异常。
- IPv6 全端口 SYN、服务版本探针、ICMPv6 echo 与 traceroute 的逐跳 TTL/ICMPv6 超时可在流量日志/IDS 中看到；`-p-` 会形成明显的端口扫描序列。
- `dig AAAA` 只产生 DNS 查询，不直接触达目标；随后对返回地址的扫描才进入网络流量，需把 DNS 与扫描日志按时间窗关联。
- IPv6 隧道/扫描与异常出站，见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。
- 内网横向的 IPv6 探测模式，见 [横向移动机制检测映射](../../网络与内网移动/横向移动机制/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 Kali Rolling 2026.3 的系统工具靶场实测及 `man ip-address`、`man ping`、`man ss`。
- R-KALI-018 补写（`文档核对`）：nmap 7.9x `-6 -sS/-sV/-p-`、iputils `ping6 -I`/`traceroute6`、`dig AAAA +short`；未在本机运行 IPv6 扫描或路径探测。取得 2027-01-02 UTC。
