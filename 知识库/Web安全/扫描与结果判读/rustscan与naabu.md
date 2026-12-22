# rustscan 与 naabu（R-SCN-09）

- 服务：快速端口发现（rustscan 批量连接探测、naabu 端口扫描） ｜ 端口：`<PORT_RANGE>` ｜ 动作：高速枚举开放端口，并将结果交给 nmap 做服务识别 ｜ 工具：`rustscan`、`naabu`、`nmap` ｜ 适用系统与版本：rustscan 2.x（核对 2.3.0）、naabu（ProjectDiscovery，2.x）、nmap 7.9x；Kali Linux ｜ 前提：目标在授权范围内；rustscan 发现后通常接 nmap 做服务识别；naabu 用 SYN/连接探测，需相应权限 ｜ 占位符：`<TARGET_IP>`、`<PORT_RANGE>` ｜ 证据状态：靶场实测

## rustscan 快速枚举与管道调用 nmap

`rustscan -a <TARGET_IP> --range <PORT_RANGE> --no-banner -g`
条件：需要快速获取开放端口列表，且授权允许短时间大量连接时使用；`<PORT_RANGE>` 如 `1-10000`。
作用：-a 指定目标，--range 设定端口范围，--no-banner 去掉横幅，-g 输出简洁的 `<TARGET_IP> -> [<端口>,...]` 列表。
`rustscan -a <TARGET_IP> --range 1-1000 --no-banner -- -sV -Pn`
条件：发现端口后希望自动调用 nmap 做版本探测时使用；`--` 之后的参数原样传给 nmap。
作用：rustscan 逐个打印 `Open <TARGET_IP>:<port>` 后以 `nmap -vvv -p <port> -<ipversion> <ip> -sV -Pn` 形式调用 nmap（需本机已装 nmap）；`-sV` 版本识别、`-Pn` 跳过主机发现。

## naabu 常用参数与输出

`naabu -host <TARGET_IP> -top-ports 100 -silent`
条件：先扫常用前 100 端口做快速摸底时使用。
作用：-host 指定目标，-top-ports 100 仅扫 naabu 频率最高的 100 个端口，-silent 只输出结果。
`naabu -host <TARGET_IP> -p <PORT_RANGE> -silent -json`
条件：需要机器可读输出（逐行 JSON）时使用；`<PORT_RANGE>` 如 `1-10000`。
作用：-p 指定端口范围，-json 输出每行一个 JSON 对象，字段含 `ip`、`timestamp`、`port`、`protocol`、`tls`。
`naabu -host <TARGET_IP> -p 1-1000 -exclude-ports 199,4000,6060 -silent`
条件：已知某些本机/噪声端口会干扰结果时使用（例如扫描机上 amass 等引擎的监听端口）。
作用：-exclude-ports 从扫描范围中排除指定端口；注意 `-p 1-1000` 之外的端口（如 5432）不会被扫到。
`naabu -host <TARGET_IP> -p 1-2000 -rate 1000 -silent`
条件：需要显式限制速度（每端口每秒请求数）以降低对目标压力时使用。
作用：-rate 设置每秒发包速率；速率过高时结果可能波动，应按授权上限从小速率逐步加。

## 与 nmap 交叉验证

`nmap -sT -Pn -p 53,139,389,445,953,5432,8080 <TARGET_IP>`
条件：naabu/rustscan 结果与预期端口集合不一致，或需要确认服务名时使用；显式列出待复核端口。
作用：-sT 连接扫描、-Pn 跳过主机发现，-p 指定端口清单；输出 `PORT STATE SERVICE` 行，可与发现工具的端口集合逐项比对。

## 预期输出与失败分支

- rustscan `-g` 输出形如 `<TARGET_IP> -> [53,139,389,445,8080,...]`；`-- -sV -Pn` 时先列 `Open <TARGET_IP>:<port>`，再打印 `Running script "nmap -vvv ..."` 并执行 nmap，输出带 ANSI 颜色码，重定向后需去色再解析。
- naabu `-silent` 每行 `<主机>:<端口>`；`-json` 字段 `ip`/`timestamp`/`port`/`protocol`/`tls`，可直接导入时间线。
- `-top-ports 100` 的端口集合不等于全部端口（可能漏掉不在 top-N 的监听端口）；报告里要写清「发现工具的端口集合」与「服务探测的端口集合」不同。
- `-exclude-ports` 生效后对应端口不出现；若端口在 `-p` 范围之外自然不会出现，排查「漏报」时先核对范围。
- rustscan/nmap 输出带 ANSI 色码 → 用 `--color=never`（工具支持时）或重定向后用 `sed` 去色。
- 端口集合不一致 → 以 nmap 显式端口扫描复核；对范围结果和列表结果分开记录。
- `-rate` 太高导致结果波动 → 降到较低值并记录耗时；见 [速率与告警控制.md](速率与告警控制.md)。
- naabu 需要特定库（pcap）或权限失败 → 看 stderr；换 rustscan 或退到 nmap `-sT`。
- rustscan 提示 `File limit higher than batch size` → 可忽略或调高文件描述符限制；以实际输出端口为准。

## 对应检测观测

- rustscan 会在极短时间内发起大量连接（多个端口），目标日志出现集中 `connection reset`/未完成握手；IDS 上表现为端口扫描告警。
- naabu 的 SYN 扫描（默认）与 rustscan 的 connect 扫描在日志里的可见性不同：连接扫描会在服务端留下完整握手与 RST，SYN 扫描只有在主机侧抓包/连接跟踪级别才看得到。

## 来源与许可

- rustscan 2.x（GPL-3.0）、naabu（ProjectDiscovery，MIT 系）；Kali Rolling 靶场实测（核对 rustscan 2.3.0）；项目自行补写，MIT 许可。
