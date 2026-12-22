# masscan 快速端口（R-SCN-08）

- 适用系统与版本：Kali Linux（masscan 1.3.2，gcc 14.1.0；`run1.txt:1-8`）。
- 前提：需要 root 或 `CAP_NET_RAW`；仅在授权范围内使用，默认速率很高（本机实测用 `--rate=1000/10000` 压低）。
- 占位符：`<TARGET_IP>`、`<PORT_RANGE>`、`<OUT>`。
- 证据状态：靶场实测（`work/redteam/lab-20261233/`，`run1.txt`、`run2.txt`）。

## 基本命令与输出格式

```bash
# 列表格式 -oL；输出每行 "open tcp <port> <ip> <unix_ts>"
masscan <TARGET_IP> -p<PORT_RANGE> --rate=1000 -oL <OUT>/masscan.lst
# JSON 格式 -oJ
masscan <TARGET_IP> -p<PORT_RANGE> --rate=1000 -oJ <OUT>/masscan.json
# 只扫小端口列表（速率可以再降）
masscan <TARGET_IP> -p 53,139,389,445,8080 --rate=1000
```

实测（`run2.txt:5-65`、`run2.txt:251-411`）：root 下 `127.0.0.1 -p1-10000 --rate=10000 -oL` 进度刷屏约 50 行（`waiting 0-secs ... found=12`），`.lst` 共 12 条 `open tcp`（`445 5555 5283 7680 22 2179 5497 135 5284 8000 3389`，`run2.txt:54-65`）；这些包含 WSL2 localhost 镜像的宿主机端口。`-p 53,139,389,445,8080 --rate=1000` 只报出 `445`（`run2.txt:251-411`），与 rustscan/naabu/nmap 的同一批端口结果不一致，需要用 nmap 交叉验证（`run1.txt:77-91`）。

## 网卡、权限与失败分支

```bash
# 非 root 运行：会打印启动横幅但 found=0，不是「没有开放端口」
masscan <TARGET_IP> -p 80 --rate=100
# 明确指定 -e lo 在回环上失败：failed to detect MAC address of interface: "lo"
masscan <TARGET_IP> -p1-10000 --rate=10000 -e lo --wait 2
```

实测（`run1.txt:9-13`）：非 root 首次运行输出 `[-] FAIL: permission denied`、`need to sudo or run as root`、`[-] if:eth0:init: failed`，且脚本记录的 `rc=0`；第二次非 root 运行（`run2.txt:412-493`）打印 `Starting masscan ... found=0` 并等待结束，容易被误读为「端口关闭」。`-e lo` 在回环上直接报 `failed to detect MAC address of interface: "lo"`（`run2.txt:1-4`）。

## 失败输出与下一分支

- `found=0` 且非 root → 用 `sudo masscan` 或换 rustscan/naabu；不要直接下结论。
- 结果远少于其他工具 → 换 `--rate`、`--wait` 或用 nmap `-sT -Pn` 复核；回环下 masscan 表现不稳定。
- 扫描在远端触发大量告警 → 降 `--rate` 并改小端口范围；记录起止 UTC 时间。
- 需要 TCP 连接态探测 → masscan 是 SYN 扫描，不能替代 `-sV`；转 [nmap服务探测.md](nmap服务探测.md)。

## 对应检测观测

- 高速 SYN 扫描在 IDS 上表现为短时间内大量 SYN/无完成握手；本机 Suricata 规则 `flags:S` 阈值规则能命中（`run7.txt:29-32`）。
- `-oL`/`-oJ` 输出里的 Unix 时间戳可用于与防火墙日志对齐（`run2.txt:54-65` 的 `1797909269`）。

## 来源与许可

- masscan 1.3.2（GPL-3.0 上游）；项目自行补写，许可 MIT。原始输出：`work/redteam/lab-20261233/run1.txt`、`run2.txt`。
