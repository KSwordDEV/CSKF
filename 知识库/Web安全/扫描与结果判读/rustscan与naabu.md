# rustscan 与 naabu（R-SCN-09）

- 适用系统与版本：Kali Linux；rustscan 2.3.0、naabu（ProjectDiscovery）；`run1.txt:14-76`。
- 前提：目标在授权范围内；rustscan 快速发现后通常接 nmap 做服务识别；naabu 用 SYN/连接探测，需相应权限。
- 占位符：`<TARGET_IP>`、`<PORT_RANGE>`、`<OUT>`。
- 证据状态：靶场实测（`work/redteam/lab-20261233/`，`run1.txt`、`run5.txt`）。

## rustscan 快速枚举与管道调用 nmap

```bash
# -g 输出简洁列表
rustscan -a <TARGET_IP> --range 1-10000 --no-banner -g
# 发现端口后直接调用 nmap 做服务扫描
rustscan -a <TARGET_IP> --range 1-1000 --no-banner -- -sV -Pn
```

实测（`run1.txt:14-16`）：`-g` 输出 `127.0.0.1 -> [53,139,199,389,445,953,5432,8080]`；带 `-- -sV -Pn` 时先列 `Open 127.0.0.1:<port>`，随后打印 `Running script "nmap -vvv -p <port> -<ipversion> <ip> -sV -Pn"`（模板占位）并执行 Nmap 7.991（`run1.txt:17-48`），提示 `File limit higher than batch size -b 10140`。输出里的 ANSI 颜色码要重定向后清理再解析。

## naabu 常用参数与输出

```bash
# 常用前 100 端口
naabu -host <TARGET_IP> -top-ports 100 -silent
# 指定范围并输出 JSON（每行一个对象）
naabu -host <TARGET_IP> -p 1-10000 -silent -json
# 排除已知噪声端口
naabu -host <TARGET_IP> -p 1-1000 -exclude-ports 199,4000,6060 -silent
# 显式限速（每端口每秒）
naabu -host <TARGET_IP> -p 1-2000 -rate 1000 -silent
```

实测（`run1.txt:49-57`）：`-top-100` 返回 7 个端口（`445,53,199,389,5432,139,8080`），没有 `953`（rndc）；JSON 输出字段为 `ip/timestamp/port/protocol/tls`（`run1.txt:58-69`，如 `{"ip":"127.0.0.1","timestamp":"2026-12-22T03:13:29.783993489Z","port":445,"protocol":"tcp","tls":false}`）；`-exclude-ports 199,4000,6060` 生效，输出只剩 5 个端口（`run1.txt:70-76`，但 5432 因为范围是 1-1000 也未出现）。限速实测（`run5.txt:76-88`）：`-p 1-2000` 时 `-rate 100` 用 14.31 秒，`-rate 1000` 用 2.16 秒。

## 与 nmap 交叉验证

实测（`run1.txt:77-91`）：同机 `nmap -sT -Pn -p 53,139,389,445,953,5432,8080 127.0.0.1` 全部开放，服务名 `domain/netbios-ssn/ldap/microsoft-ds/rndc/postgresql/http-proxy`。naabu/top-100 漏掉的 953 在显式端口列表中能看到，报告里要写清「发现工具的端口集合」与「服务探测的端口集合」不同。

## 失败输出与下一分支

- rustscan/nmap 输出带 ANSI 色码 → 用 `--color=never`（若支持）或重定向后用 `sed` 去色。
- 端口集合不一致 → 以 nmap 显式端口扫描复核；对范围结果和列表结果分开记录。
- `-rate` 太高导致结果波动 → 降到 100 并记录耗时；见 [速率与告警控制.md](速率与告警控制.md)。
- naabu 需要特定库或权限失败 → 看 stderr；换 rustscan 或退到 nmap `-sT`。

## 对应检测观测

- rustscan 会在极短时间内发起大量连接（多个端口），目标日志出现集中 `connection reset` / 未完成握手；IDS 上表现为端口扫描告警。
- naabu 的 SYN 扫描（默认）与 rustscan 的 connect 扫描在日志里的可见性不同：连接扫描会在服务端留下完整握手与 RST，SYN 扫描只有在 lsof/netstat 级别的观测里出现。

## 来源与许可

- rustscan 2.3.0（GPL-3.0）、naabu（ProjectDiscovery，MIT 系）；项目自行补写，许可 MIT。原始输出：`work/redteam/lab-20261233/run1.txt`、`run5.txt`。
