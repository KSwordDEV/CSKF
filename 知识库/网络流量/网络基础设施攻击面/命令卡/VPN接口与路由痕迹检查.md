# VPN 接口与路由痕迹检查（R-NET-02）

- 服务：本机 VPN/隧道接口与路由
- 端口：不固定（本机网络栈）
- 动作：检查 tun/wg/tap 接口、路由、DNS 与相关套接字
- 工具：`ip`、`ss`、`cat`
- 适用系统与版本：iproute2、procps；靶场实测 Kali Rolling 2026.3
- 前提：本地主机可读取网络配置与套接字信息；仅检查自有或授权主机
- 占位符：`<VPN_PORT>`、`<PROXY_PORT>`
- 证据状态：靶场实测

## 接口与路由

```bash
ip link show | grep -E 'tun|wg|tap'
```
条件：快速确认是否存在活动 VPN/隧道的虚拟网卡时使用。
作用：ip link show 列出全部接口，grep -E 按 tun/wg/tap 关键字过滤。

```bash
ip route show
```
条件：检查默认路由是否被 VPN 接管、是否存在隧道网段路由时使用。
作用：ip route show 显示 IPv4 路由表（默认网关、直连网段、linkdown 接口）。

```bash
cat /etc/resolv.conf
```
条件：确认当前 DNS 解析器是否指向 VPN/内网 DNS 时使用。
作用：读取系统解析器配置；WSL/Linux 发行版可能由网络管理器或 WSL 自动生成。

```bash
ss -tunap | grep -E '<VPN_PORT>|<PROXY_PORT>'
```
条件：查看 VPN/代理相关监听与连接套接字时使用；-p 查看进程归属可能需要 root。
作用：-t TCP，-u UDP，-n 数字显示，-a 全部状态，-p 显示进程，grep 按端口过滤。

## 预期输出与失败分支

- 无隧道：`ip link show | grep -E 'tun|wg|tap'` 无输出。
- 有隧道：出现 `wg0`/`tun0` 等接口，标志含 `POINTOPOINT`、`UP`、`LOWER_UP`。
- 路由：`default via <网关> dev <接口>`；未接管的 VPN 不影响默认路由，接管后默认指向 tun/wg。
- DNS：`nameserver <DNS>`；VPN 建立后可能变为内网 DNS。
- 套接字：`LISTEN`/`ESTABLISHED`/`TIME-WAIT` 行显示本地与远端地址、进程。
- 权限不足：无 `-p` 时仅显示端口，不显示进程；连接信息可能被隐藏。

## 对应检测观测

- 主机端新增虚拟网卡、默认路由与 DNS 变更的进程审计。
- 隧道建立/断开与代理连接模式，见 [C2 流量与协议特征检测映射](../../控制通道与远程任务/C2流量与协议特征/检测映射.md)。
- 网络配置变更与异常流量日志，见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 iproute2/iputils 在 Kali Rolling 上的靶场实测及 `man ip`、`man ss`。
