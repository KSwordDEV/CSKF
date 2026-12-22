# IPv6 地址与路由检查（R-PROTO-23）

- 适用系统与版本：Linux；实测 iproute2（ip/ping6）、ss（Kali GNU/Linux Rolling 2026.3，WSL2）。
- 前提：目标系统启用了 IPv6（WSL2 回环 `lo` 有 `::1/128`，`eth0` 有 `fe80::...` 链路本地）；高权限命令用 root。
- 占位符：`<IFACE>`、`<ADDR>`。
- 证据状态：靶场实测（`work/redteam/lab-20261226/raw/run6.txt` 第 111–128 行）。

## 查看地址与路由

```bash
# 简要地址表（可用 -6 仅 IPv6、-4 仅 IPv4）
ip -6 addr show
# 路由表：::/0 为默认路由，fe80::/64 为链路本地
ip -6 route show
# 邻居缓存（ARP 的 IPv6 版）；NDP 邻居发现用 -6 neigh
ip -6 neigh show
# IPv6 是否启用与内核开关（0=启用，1=禁用）
cat /proc/sys/net/ipv6/conf/all/disable_ipv6
```

实测（`run6.txt:111-117`）：

```text
lo   UNKNOWN  ::1/128
eth0 UP       fe80::.../64
default via ... dev eth0 (如有)
```

本机仅有 `::1/128` 与链路本地 `fe80::/64`（`run6.txt:116-117` 路由表只有 `fe80::/64`），说明没有全局 IPv6 地址或默认路由，因此外发 IPv6 不可用。

## 连通性

```bash
# 回环 IPv6 ping（-c 限次）
ping6 -c 2 ::1
# 链路本地地址 ping 需要指定接口（-I）
ping6 -c 2 -I <IFACE> <FE80::ADDR>
# 用 curl 走 IPv6；若服务只监听 IPv4 会得到连接拒绝
curl -s -m 2 -o /dev/null -w '%{http_code}\n' 'http://[::1]:18080/'
# 查看监听 socket 的地址族（-6 只看 IPv6）
ss -6 -lntp
```

实测（`run6.txt:118-128`）：`ping6 ::1` 2/2 通；`ss -lntp` 中 `[::1]:953` 出现在 named 的 socket 上；`curl 'http://[::1]:18080/'` 返回 `code 000 rc=7`（nginx 只监听 IPv4）。

## 浏览器/客户端配置影响

```bash
# 检查解析结果是不是同时有 A 与 AAAA：有 AAAA 时客户端优先 IPv6，可能连不上
getent ahosts <NAME>
# 强制只走 IPv4（curl -4）或只走 IPv6（curl -6）
curl -4 -s -o /dev/null -w '%{http_code}\n' http://<NAME>/
curl -6 -s -o /dev/null -w '%{http_code}\n' http://<NAME>/
# 临时禁用某接口 IPv6（需 root，谨慎；仅测试）
sudo sysctl -w net.ipv6.conf.<IFACE>.disable_ipv6=1
```

判读：目标有 AAAA 但无 IPv6 路由时，客户端会先尝试 IPv6 再回退（Delay 明显）或直接失败；是最常见的「域名能 ping 通、浏览器打不开」原因之一。

## 失败输出与下一分支

- `ping6: connect: Network is unreachable` → 无 IPv6 路由（只有 `::/0` 时才能出网）；检查 `ip -6 route`。
- `curl: (7) Failed to connect ... Address family for hostname not supported` → 仅 IPv6 解析但本机无 IPv6 支持；强制 `-4`。
- `ss` 里没有 `[::]` 监听 → 服务只监听 IPv4，需要设置 `listen [::]:port` 或 `bindv6only=0`。
- `neigh show` 为空但访问同网段失败 → 邻居发现（NDP/RA）未完成；检查 `ip -6 neigh` 有无 `FAILED`。

## 对应检测观测

- IPv6 流量常绕过只覆盖 IPv4 的规则与资产清单；应确认防火墙/IDS 对 `:::port` 的监听以及 IPv6 路由。
- 主机上 `disable_ipv6=1` 置位、或存在未登记的 `fe80::` 连接，是基线偏差，需要纳入合规检查。

## 来源与许可

- 命令来自 iproute2、ss、ping6 实测与本机 man 页；iproute2 为 GPL-2.0，Linux 内核。
- 原始输出在 `work/redteam/lab-20261226/raw/run6.txt`（本地）。
