# masscan 快速端口（R-SCN-08）

- 服务：端口扫描（SYN 半开扫描，快速普查） ｜ 端口：`<PORT_RANGE>`（如 1-65535 或 `53,139,389,445,8080` 列表） ｜ 动作：高速 SYN 发现开放端口并输出列表/JSON，必要时排查权限与网卡问题 ｜ 工具：`masscan`、`nmap` ｜ 适用系统与版本：masscan 1.3.x（Kali Rolling，核对 1.3.2）；Linux（需 root 或 CAP_NET_RAW） ｜ 前提：需要 root 或 `CAP_NET_RAW`；仅在授权范围内使用；默认速率很高，需显式用 `--rate` 压低 ｜ 占位符：`<TARGET_IP>`、`<PORT_RANGE>`、`<OUT>` ｜ 证据状态：靶场实测

## 基本命令与输出格式

`masscan <TARGET_IP> -p<PORT_RANGE> --rate=1000 -oL <OUT>/masscan.lst`
条件：需要把开放端口存为列表格式供后续解析/合并时使用；需 root 或 CAP_NET_RAW，速率按授权上限设。
作用：-p 指定端口范围（与值之间无空格），--rate 设每秒发包数上限，-oL 输出 `open tcp <port> <ip> <unix_ts>` 列表文件。
`masscan <TARGET_IP> -p<PORT_RANGE> --rate=1000 -oJ <OUT>/masscan.json`
条件：需要 JSON 输出供脚本处理或与时间线对齐时使用。
作用：-oJ 输出 JSON 数组，每个元素含 ip、timestamp、ports（port/proto/status）等字段。
`masscan <TARGET_IP> -p 53,139,389,445,8080 --rate=1000`
条件：只关心少量已知端口、需要再降速率时使用。
作用：-p 用逗号列端口；未指定 -oX/-oJ/-oL 时结果只打印到屏幕。速率仍以授权为准，可按需改小 `--rate`。

## 网卡、权限与失败分支

`masscan <TARGET_IP> -p 80 --rate=100`
条件：非 root 环境试跑或排查权限问题时使用（用于观察失败现象，不作为扫描手段）。
作用：非 root 时可能只打印启动横幅并以 `found=0` 结束，或直接报权限错误；`found=0` 不能当成「没有开放端口」。
`masscan <TARGET_IP> -p1-10000 --rate=10000 -e lo --wait 2`
条件：在回环/指定网卡上核对 `-e` 指定接口的行为时使用。
作用：-e 强制指定发包网卡，--wait 2 设等待时间；回环接口 lo 无 MAC 地址，会报 `failed to detect MAC address of interface: "lo"`，回环环境应改用 nmap 复核。

## 预期输出与失败分支

- `-oL` 文件每行 `open tcp <port> <ip> <unix_ts>`，开头可能有 `#masscan` 注释行；`-oJ` 为 JSON 数组。
- 非 root 首次运行：`[-] FAIL: permission denied`、`need to sudo or run as root`、`[-] if:<网卡>:init: failed`；另一种表现是打印 `Starting masscan ... found=0` 后正常结束，易被误读为端口关闭 → 用 `sudo masscan` 或换 rustscan/naabu，不要直接下结论。
- `-e lo`：`failed to detect MAC address of interface: "lo"`。
- 结果远少于其他工具（例如只报出 `445`，而 nmap/naabu 报出更多开放端口）→ masscan 在回环/NAT 环境表现不稳定，需用 nmap `-sT -Pn` 交叉验证，并在报告中写清两种工具的端口集合不同。
- 进度行 `waiting 0-secs ... found=N` 属正常进度输出，可重定向到 stderr 或忽略。
- 扫描在远端触发大量告警 → 降 `--rate` 并改小端口范围；记录起止 UTC 时间。
- 需要 TCP 连接态探测或服务版本 → masscan 是 SYN 扫描，不能替代 `-sV`；转 [nmap服务探测.md](nmap服务探测.md)。

## 对应检测观测

- 高速 SYN 扫描在 IDS 上表现为短时间内大量 SYN/无完成握手；Suricata 的 `flags:S` 阈值规则能命中。
- `-oL`/`-oJ` 输出里的 Unix 时间戳可用于与防火墙日志对齐。

## 来源与许可

- masscan 1.3.x（GPL-3.0 上游）；项目自行补写，MIT 许可。
- Kali Rolling 靶场实测（核对 1.3.2）。
