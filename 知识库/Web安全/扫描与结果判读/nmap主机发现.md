# nmap 主机发现（R-SCN-02）

- 服务：IP 主机发现（ARP/ICMP/TCP ping，不发端口扫描） ｜ 端口：—（`-PS` 仅向指定端口发 SYN 探测） ｜ 动作：判断目标主机或网段内主机是否在线 ｜ 工具：`nmap` ｜ 适用系统与版本：nmap 7.9x（Kali Rolling，核对 7.991） ｜ 前提：目标在授权范围内；记录目标清单、时间与速率上限（见 [范围与授权.md](范围与授权.md)） ｜ 占位符：`<TARGET_IP>`、`<CIDR>` ｜ 证据状态：靶场实测

## 免端口扫描的主机发现

`nmap -sn <TARGET_IP>`
条件：需要判断单个目标是否在线、不做端口扫描时使用；`-sn` 为默认行为，可省略。
作用：-sn 不发端口扫描，只用 ARP/ICMP/TCP 探测判断主机存活；跨网段依赖 ICMP/TCP，丢包会造成假阴性。
`nmap -sn -PR <TARGET_IP>`
条件：目标与本机在同一二层网段时使用，ARP 探测比 ICMP 可靠；需要 root/CAP_NET_RAW。
作用：-PR 发 ARP 请求（同网段）判断在线；跨网段无效。
`nmap -sn -PE <TARGET_IP>`
条件：目标能回 ICMP echo、需要验证 ICMP 是否被过滤时使用。
作用：-PE 用 ICMP echo 探测主机是否在线，不回包时为 down（可能被防火墙丢弃）。
`nmap -sn -PS445,8080 <TARGET_IP>`
条件：ICMP 被封禁、需要改用 TCP SYN 探测时使用。
作用：-PS 对列出的端口发 SYN；收到 SYN/ACK 或 RST 即判定在线，未列出的端口不发包。
`nmap -sn <CIDR>`
条件：对整个授权网段做主机发现时使用；先确认授权覆盖整段，速率按范围限制。
作用：逐个地址执行主机发现，输出在线主机列表与 `Nmap done: N IP addresses (M hosts up)`。

## 预期输出与失败分支

- 在线：`Nmap scan report for <主机名或 IP>`、`Host is up` 及延迟行，末尾 `Nmap done: N IP addresses (M hosts up) scanned in <耗时>`；离线为 `Host is down` 或 `Note: Host seems down`。
- 回环地址总是 `Host is up`，不需要任何探测包，前四种单主机写法在回环上无差异，因此不能用来比较 -PR/-PE/-PS 的探测效果。
- 主机发现后应保存清单，再决定扫描范围；对整个 `/24` 做 `-sn` 前确认授权覆盖整段。
- `Host is down` 但已知在线：改用 `-Pn` 跳过主机发现直接扫端口，注意 `-Pn` 会把所有地址当作在线。
- 输出只有 `Nmap done: 0 IP addresses`：所有地址均未响应，检查网段/路由/授权范围，不盲目加大速率。
- 权限错误：`-PR` 需要 root/CAP_NET_RAW；非 root 用默认 `-sn`（connect 探测）。
- 跨网段时 `-sn` 依赖 ICMP/TCP 探测，防火墙丢包会产生假阴性；`-PR`（ARP）只在同一二层网段有效。

## 对应检测观测

- 对网段内大量地址的 ICMP echo 与 TCP SYN（常见 80/443/445）探测；ICMP 不可达的网络会产生大量 ARP 请求。
- 同一来源短时间内从主机发现转为端口扫描（nmap 默认的节奏特征）。

## 来源与许可

- nmap 7.9x 实测，nmap 为 NPSL（Nmap Public Source License）；项目自行补写，MIT 许可。
- Kali Rolling 靶场核对版本 7.991。
