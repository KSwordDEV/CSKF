# IPv6 地址、路由与连通性检查（R-NET-03）

- 服务：IPv6 网络栈 / HTTP 目标
- 端口：不固定（例如 `<PORT>`）
- 动作：检查 IPv6 地址、路由、邻居、监听与回路/外部连通性
- 工具：`ip`、`ping6`/`ping`、`curl`、`ss`、`nmap`
- 适用系统与版本：iproute2 与 iputils；靶场实测 Kali Rolling 2026.3
- 前提：本机或授权目标启用 IPv6；仅检查授权网段
- 占位符：`<PORT>`
- 证据状态：靶场实测

## 地址与路由

```bash
ip -6 addr show
```
条件：确认接口的 IPv6 地址（loopback、link-local、全局地址）时使用。
作用：-6 只显示 IPv6 地址信息，show 列出各接口。

```bash
ip -6 route show
```
条件：确认是否存在全局 IPv6 路由或仅有 link-local 路由时使用。
作用：-6 显示 IPv6 路由表。

```bash
cat /proc/sys/net/ipv6/conf/all/disable_ipv6
```
条件：确认内核是否禁用 IPv6 时使用；`0` 表示启用，`1` 表示禁用。
作用：读取 `all` 命名空间的 IPv6 禁用开关。

```bash
cat /proc/net/if_inet6
```
条件：从内核表确认各接口 IPv6 地址与 scope/prefix 时使用。
作用：读取内核 `if_inet6` 接口地址表，不依赖 ip 命令。

## 连通性与邻接

```bash
ping6 -c 1 -W 1 ::1
```
条件：确认本机 IPv6 回环协议栈是否工作时使用。
作用：-c 指定发送次数，-W 指定等待秒数，::1 为 IPv6 loopback。

```bash
ping -6 -c 1 -W 1 2001:db8::1
```
条件：验证 IPv6 外部/文档网段是否可达时使用；无路由时返回 Network is unreachable。
作用：-6 强制 IPv6，-c 次数，-W 超时。

```bash
curl -g 'http://[::1]:<PORT>/'
```
条件：访问监听在 IPv6 回环的 HTTP 服务时使用。
作用：-g 关闭 URL 中 globbing，使 `[::1]` 字面量可用，URL 指定端口与路径。

```bash
ip -6 neigh show
```
条件：查看 IPv6 邻居发现缓存与二层地址时使用。
作用：-6 neighbor 表显示已解析的邻居。

## 监听与扫描

```bash
ss -ltn | grep <PORT>
```
条件：确认服务是否监听在 IPv6 地址（如 `[::1]:<PORT>`）时使用。
作用：-l 仅监听，-t TCP，-n 数字显示，grep 过滤端口。

```bash
nmap -6 -sT -Pn -p <PORT> ::1
```
条件：对 IPv6 回环目标做 TCP 连接探测时使用。
作用：-6 启用 IPv6，-sT TCP 连接扫描，-Pn 跳过发现，-p 指定端口。

## 预期输出与失败分支

- 地址：`inet6 ::1/128 scope host`、`inet6 fe80::.../64 scope link`；`if_inet6` 每行 `<32位hex地址> <接口索引> <前缀长度> <scope> <flags> <接口名>`。
- 路由：只有 `fe80::/64 dev <接口>` 时说明无全局 IPv6 路由；`2001:db8::1` 会返回 `ping: connect: Network is unreachable`。
- 回环：`ping6 ::1` 收到 1 个包、0% loss；本地 IPv6 HTTP 服务返回正文。
- 监听：`ss -ltn` 显示 `[::1]:<PORT> LISTEN`；`nmap -6` 显示 `<PORT>/tcp open`。
- 邻居：`ip -6 neigh show` 无输出表示尚未缓存邻居。
- IPv6 被禁用：`ping6`/`curl` 返回 `Network is unreachable` 或 `Address family not supported`；先检查 `disable_ipv6`。

## 对应检测观测

- 主机 IPv6 地址/路由变更、IPv6 监听端口与邻居表异常。
- IPv6 隧道/扫描与异常出站，见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。
- 内网横向的 IPv6 探测模式，见 [横向移动机制检测映射](../../网络与内网移动/横向移动机制/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 Kali Rolling 2026.3 的系统工具靶场实测及 `man ip-address`、`man ping`、`man ss`。
