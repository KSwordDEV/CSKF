# nmap 端口扫描方式（R-SCN-03）

- 服务：TCP/UDP 端口扫描（连接扫描、SYN 半开扫描、UDP 扫描） ｜ 端口：`<PORT_RANGE>` ｜ 动作：发现目标开放/关闭/过滤的端口，并保存扫描结果 ｜ 工具：`nmap` ｜ 适用系统与版本：nmap 7.9x（Kali Rolling，核对 7.991） ｜ 前提：目标在授权范围内；记录开始时间、扫描参数与速率上限 ｜ 占位符：`<TARGET_IP>`、`<PORT_RANGE>` ｜ 证据状态：靶场实测

## 连接扫描（非 root 可用）

`nmap -sT -p <PORT_RANGE> --min-rate 5000 <TARGET_IP>`
条件：无 root 权限或希望完成三次握手时使用；--min-rate 为发包下限，需按授权速率调整。
作用：-sT 完成三次握手（不需原始套接字权限），-p 指定端口范围，--min-rate 设每秒最少发包数。

## SYN 扫描（root）

`sudo nmap -sS -p <PORT_RANGE> --max-rate 1000 -oN scan_sS.nmap <TARGET_IP>`
条件：有 root/CAP_NET_RAW 且授权允许半开扫描时使用。
作用：-sS 只发 SYN、不完成握手（半开），--max-rate 1000 限制每秒发包上限，-oN 保存文本结果。

## UDP 的边界

`sudo nmap -sU --top-ports 20 --max-retries 1 <TARGET_IP>`
条件：需 root；只对已知常用 UDP 服务端口做粗筛时使用；未覆盖时可留作待验证项。
作用：-sU 发 UDP 探针，--top-ports 20 只选 20 个常用 UDP 端口，--max-retries 控制重传；UDP 无握手、响应慢，结果多为 `open|filtered`，需结合服务响应确认，不能据此下结论。

## 保存与复核

`nmap -sT -p <PORT_RANGE> -oN scan.nmap -oX scan.xml <TARGET_IP>`
条件：需要留存可复测、可解析的扫描结果时使用。
作用：-oN 保存文本结果，-oX 保存 XML 便于后续处理；保存时间戳、参数与目标清单，便于复测和日志比对。

## 预期输出与失败分支

- 关闭端口汇总：`Not shown: N closed tcp ports (conn-refused)`；随后 `PORT STATE SERVICE` 行，如 `8080/tcp open http-proxy`。
- `closed (conn-refused)`：目标主机在线、端口无监听；`filtered` 才是丢包/被防火墙过滤；`open|filtered` 是 UDP 或无响应场景的不确定状态，需追加验证。
- `SERVICE` 列的 `http-proxy` 来自 nmap 端口映射表，不是协议探测结果；真实服务名与版本看 `-sV`（见 [nmap服务探测.md](nmap服务探测.md)）。
- 回环/本机扫描的耗时（秒级完成）不代表远端速度；远端按授权限速，`--min-rate` 只是下限、不限制上限，更常用 `--max-rate` 或 `-T3`。
- 半开连接仍需服务端 SYN 日志/中间设备记录；对无日志的环境更隐蔽，但不能规避授权边界。
- `Host seems down`：先 `-Pn` 确认；仍无响应则目标不可达或被过滤。
- 全端口 `filtered`：缩小范围、换源端口或检查是否有防火墙；只有授权范围内才调整策略。
- 命令报 `You requested a scan type which requires root privileges`：改用 `-sT` 或经授权使用 `sudo`。

## 对应检测观测

- 单源到大量端口的 SYN/RST 序列；目标访问日志中 `-sT` 表现为大量无后续的 TCP 连接。
- 开放服务判读见 [nmap服务探测.md](nmap服务探测.md)。

## 来源与许可

- nmap 7.9x 实测，nmap 为 NPSL（Nmap Public Source License）；Kali Rolling 靶场核对版本 7.991；项目自行补写，MIT 许可。
