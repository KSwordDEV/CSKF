# nmap 端口扫描方式（R-SCN-03）

- 适用系统与版本：实测 nmap 7.991（Kali Rolling 2026.3）。
- 前提：目标在授权范围内；记录开始时间、扫描参数与速率上限。
- 占位符：`<TARGET_IP>`、`<PORT_RANGE>`。
- 证据状态：靶场实测（`raw/run1.txt` 的 `nmap_ports` 段，靶场 `work/redteam/lab-20261221/`）。

## 连接扫描（非 root 可用）

```bash
# -sT 完成三次握手（不需要原始套接字权限）；-p 指定端口范围；--min-rate 限制发包速率下限
nmap -sT -p <PORT_RANGE> --min-rate 5000 <TARGET_IP>
```

实测（`nmap -sT -p 1-10000 --min-rate 5000 127.0.0.1`）：

```text
Not shown: 9999 closed tcp ports (conn-refused)
PORT     STATE SERVICE
8080/tcp open  http-proxy

Nmap done: 1 IP address (1 host up) scanned in 0.55 seconds
```

判读：

- `closed (conn-refused)`：目标主机在线、端口无监听；`filtered` 才是丢包。
- 本机回环 0.55 秒不代表远端速度；远端按授权限速，`--min-rate` 只是下限、不限制上限，更常用 `--max-rate` 或 `-T3`。
- `SERVICE` 列的 `http-proxy` 来自 nmap 端口映射，不是协议探测结果。

## SYN 扫描（root）

```bash
# 需要 CAP_NET_RAW/root；不完成握手，日志中服务端看不到完整连接建立
sudo nmap -sS -p <PORT_RANGE> --max-rate 1000 -oN scan_sS.nmap <TARGET_IP>
```

半开连接仍需服务端 SYN 日志/中间设备记录；对无日志的环境更隐蔽，但不能规避授权边界。

## UDP 的边界

```bash
# UDP 无握手、响应慢，只扫已知 UDP 服务端口；--max-retries 控制重传
sudo nmap -sU --top-ports 20 --max-retries 1 <TARGET_IP>
```

实测未覆盖 UDP；`-sU` 结果常为 `open|filtered`，需要结合服务响应确认，不应据此下结论。

## 保存与复核

```bash
# -oN 文本结果；-oX XML 便于后续处理
nmap -sT -p <PORT_RANGE> -oN scan.nmap -oX scan.xml <TARGET_IP>
```

保存时间戳、参数与目标清单，便于复测和日志比对。

## 失败输出与下一分支

- `Host seems down`：先 `-Pn` 确认；仍无响应则目标不可达或被过滤。
- 全端口 `filtered`：缩小范围、换源端口或检查是否有防火墙；只有授权范围内才调整策略。
- 命令报 `You requested a scan type which requires root privileges`：改用 `-sT` 或经授权使用 `sudo`。

## 对应检测观测

- 单源到大量端口的 SYN/RST 序列；目标访问日志中 `-sT` 表现为大量无后续的 TCP 连接。
- 开放服务判读见 [nmap服务探测.md](nmap服务探测.md)。

## 来源与许可

- nmap 7.991 实测；nmap 为 NPSL（Nmap Public Source License）。
