# IPv6 地址与路由检查（R-PROTO-23）

- 服务：IPv6 网络栈与地址配置 ｜ 端口：— ｜ 动作：检查 IPv6 地址、路由、邻居、监听与连通性 ｜ 工具：`ip`、`ping6`、`ss`、`curl`、`getent`、`sysctl` ｜ 适用系统与版本：Linux，iproute2 6.x、iputils（ping6）、ss（iproute2） ｜ 前提：目标系统启用了 IPv6；修改内核开关需 root ｜ 占位符：`<IFACE>`、`<ADDR>`、`<PORT>`、`<NAME>` ｜ 证据状态：靶场实测

## 查看地址与路由

`ip -6 addr show`
条件：需要查看本机 IPv6 地址与接口状态时使用。
作用：`-6` 只列 IPv6（`-4` 只列 IPv4）；回环 `lo` 通常有 `::1/128`，启用 IPv6 的网卡有 `fe80::.../64` 链路本地地址。
`ip -6 route show`
条件：判断是否有全局 IPv6 出口时使用。
作用：`::/0` 为默认路由，`fe80::/64` 为链路本地；只有链路本地路由说明没有全局 IPv6 出口。
`ip -6 neigh show`
条件：需要查看 NDP 邻居缓存（ARP 的 IPv6 版）时使用。
作用：列出已学到的邻居与状态；空表或 `FAILED` 说明邻居发现（NDP/RA）未完成。
`cat /proc/sys/net/ipv6/conf/all/disable_ipv6`
条件：核对内核是否全局禁用 IPv6 时使用。
作用：读取开关值，`0` 为启用，`1` 为禁用。

判读：若只有 `::1/128` 与链路本地 `fe80::/64` 而无 `::/0` 默认路由，说明没有全局 IPv6 地址或默认路由，外发 IPv6 不可用。

## 连通性

`ping6 -c 2 ::1`
条件：验证本机 IPv6 协议栈是否可用时使用。
作用：`-c 2` 只发 2 个 ICMPv6 回显请求，全通说明回环 IPv6 正常。
`ping6 -c 2 -I <IFACE> <ADDR>`
条件：目标为 `fe80::/10` 链路本地地址时使用。
作用：`-I` 指定出接口（链路本地地址必须带接口/scope），`<ADDR>` 填目标链路本地地址。
`curl -s -m 2 -o /dev/null -w '%{http_code}\n' 'http://[::1]:<PORT>/'`
条件：验证服务是否监听 IPv6 回环时使用。
作用：`-m 2` 超时 2 秒，`-w` 只打印 HTTP 状态码；服务只监听 IPv4 时连接失败，输出 `000`（`rc=7`）。
`ss -6 -lntp`
条件：查看监听 socket 的地址族时使用。
作用：`-6` 只看 IPv6，`-lntp` 列出 TCP 监听并显示进程；出现 `[::1]:<PORT>` 或 `[::]:<PORT>` 表示有 IPv6 监听。

## 客户端配置影响

`getent ahosts <NAME>`
条件：怀疑域名同时有 A 与 AAAA、客户端优先走 IPv6 时使用。
作用：按系统解析顺序列出地址；同时出现 A 与 AAAA 时客户端通常优先尝试 IPv6。
`curl -4 -s -o /dev/null -w '%{http_code}\n' http://<NAME>/`
条件：需要强制只走 IPv4 做对比时使用。
作用：`-4` 只解析并连接 IPv4 地址。
`curl -6 -s -o /dev/null -w '%{http_code}\n' http://<NAME>/`
条件：需要强制只走 IPv6 做对比时使用。
作用：`-6` 只解析并连接 IPv6 地址；无 IPv6 路由时失败。
`sudo sysctl -w net.ipv6.conf.<IFACE>.disable_ipv6=1`
条件：仅测试时临时禁用某接口 IPv6，需 root；用完改回 `=0`。
作用：`-w` 临时写入内核参数，立即生效但不持久。

判读：目标有 AAAA 但无 IPv6 路由时，客户端会先尝试 IPv6 再回退（延迟明显）或直接失败；是最常见的「域名能 ping 通、浏览器打不开」原因之一。

## 预期输出与失败分支

- `ping6: connect: Network is unreachable` → 无 IPv6 路由（只有存在 `::/0` 才能出网）；检查 `ip -6 route`。
- `curl: (7) Failed to connect ...` 或 `Address family for hostname not supported` → 仅 IPv6 解析但本机无 IPv6 支持；强制 `-4`。
- `ss` 里没有 `[::]` 监听 → 服务只监听 IPv4，需要设置 `listen [::]:<PORT>` 或 `bindv6only=0`。
- `neigh show` 为空但访问同网段失败 → 邻居发现（NDP/RA）未完成；检查 `ip -6 neigh` 有无 `FAILED`。

## 对应检测观测

- IPv6 流量常绕过只覆盖 IPv4 的规则与资产清单；应确认防火墙/IDS 对 `[::]:<PORT>` 的监听以及 IPv6 路由。
- 主机上 `disable_ipv6=1` 置位、或存在未登记的 `fe80::` 连接，是基线偏差，需要纳入合规检查。

## 来源与许可

- 命令来自 iproute2、ss、ping6 实测与 man 页；iproute2 为 GPL-2.0，Linux 内核；卡片为项目补写，MIT 许可。
