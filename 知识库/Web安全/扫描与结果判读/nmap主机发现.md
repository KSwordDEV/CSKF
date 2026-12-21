# nmap 主机发现（R-SCN-02）

- 适用系统与版本：实测 nmap 7.991（Kali Rolling 2026.3，WSL2）。
- 前提：目标在授权范围内；记录目标清单、时间与速率上限（见 [范围与授权] 模板）。
- 占位符：`<TARGET_IP>`、`<CIDR>`。
- 证据状态：靶场实测（`work/redteam/lab-20261222/raw/run3.txt` 第 6–28 行）。

## 免端口扫描的主机发现

```bash
# 默认 -sn：不发端口扫描，只判断主机是否在线
nmap -sn <TARGET_IP>
# 指定方式：-PR ARP（同网段最可靠）、-PE ICMP echo、-PS 对 TCP 端口发 SYN
nmap -sn -PR <TARGET_IP>
nmap -sn -PE <TARGET_IP>
nmap -sn -PS445,8080 <TARGET_IP>
```

实测（`run3.txt` 第 6–28 行）四种写法都输出：

```text
Nmap scan report for localhost (127.0.0.1)
Host is up.
Nmap done: 1 IP address (1 host up) scanned in 0.00 seconds
```

判读：

- 回环地址总是 `Host is up`，不需要任何探测包；四种方式在 127.0.0.1 上无差异，因此不能用来比较探测方式的效果。
- 跨网段时 `-sn` 依赖 ICMP/TCP 探测，防火墙丢包会产生假阴性；`-PR`（ARP）只在同一二层网段有效。
- 主机发现后应保存清单，再决定扫描范围；对整个 `/24` 做 `-sn` 前确认授权覆盖整段。

## 失败输出与下一分支

- 目标显示 `Host is down` 但已知在线：改用 `-Pn` 跳过主机发现直接扫端口，注意 `-Pn` 会把所有地址当作在线。
- 输出只有 `Nmap done: 0 IP addresses`：所有地址均未响应，检查网段/路由/授权范围，不盲目加大速率。
- 权限错误：`-PR` 需要 root/CAP_NET_RAW；非 root 用默认 `-sn`（connect 探测）。

## 对应检测观测

- 对网段内大量地址的 ICMP echo 与 TCP SYN (常见 80/443/445) 探测；ICMP 目标不可达/不可回应的网络会产生大量 ARP 请求。
- 同一来源短时间内从主机发现转为端口扫描（nmap 默认的节奏特征）。

## 来源与许可

- nmap 7.991 实测；nmap 为 NPSL（Nmap Public Source License）。
- 靶场原始输出在 `work/redteam/lab-20261222/raw/run3.txt`（本地，被 `.gitignore` 忽略）。
