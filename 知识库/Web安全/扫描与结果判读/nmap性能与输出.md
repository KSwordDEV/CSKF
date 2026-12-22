# nmap 性能与输出（R-SCN-07）

- 服务：nmap 扫描性能调优与结果输出 ｜ 端口：`<PORT_RANGE>`（如 1-2000） ｜ 动作：调整时序/速率/重试并同时保存文本、XML、grep 格式输出 ｜ 工具：`nmap` ｜ 适用系统与版本：nmap 7.9x（Kali Rolling，核对 7.991） ｜ 前提：目标在授权范围内；调整速率前确认授权允许 ｜ 占位符：`<TARGET_IP>`、`<PORT_RANGE>` ｜ 证据状态：靶场实测

## 速率、重试与端口范围

`nmap -sT -p <PORT_RANGE> -T4 --min-rate 2000 --max-retries 1 <TARGET_IP>`
条件：需要缩短扫描时间且授权允许较高速率时使用；-sT 为连接扫描，无需 root。
作用：-T4 提高时序模板（缩短超时、加速发包），--min-rate 2000 保证每秒至少发 2000 个包（只保证下限、不限上限），--max-retries 1 限制端口重传次数，-p 指定端口范围。
`nmap -sT --top-ports 20 <TARGET_IP>`
条件：只关心最常用端口、不需要全端口扫描时使用。
作用：--top-ports 20 只扫 nmap 频率最高的 20 个端口，耗时远小于全范围。

## 输出格式与后续处理

`nmap -sT -p 445,8080 -oN out_nmap.nmap -oX out_nmap.xml -oG out_nmap.gnmap <TARGET_IP>`
条件：需要同一轮扫描同时得到人读、XML 与 grep 友好三种输出时使用；端口列表按实际目标替换。
作用：-oN 普通文本、-oX XML（解析/归档）、-oG greppable 单行（grep/awk 汇总）；各文件路径可自行指定。

## 预期输出与失败分支

- `-p <PORT_RANGE>` 范围内无监听时输出 `Not shown: N closed tcp ports (conn-refused)`，随后列出开放的 `PORT STATE SERVICE` 行；`closed (conn-refused)` 表示主机在线但端口无监听，`filtered` 才是被丢包/过滤。
- `--top-ports 20` 只报告常用端口中的开放项，其余以 `Not shown: ... closed` 汇总；未扫的端口不在结论内。
- `-oN`：人类可读表；`-oX`：XML，头含 `<nmaprun scanner="nmap" args="..." start="..." version="...">`、`<scaninfo type="connect" .../>`、`<host><status state="up" reason="..."/>`；`-oG`：`Host: <TARGET_IP> Status: Up` 与 `Ports: 445/open/tcp//microsoft-ds///, 8080/open/tcp//http-proxy///` 这类单行，首行 `# Nmap ... scan initiated ...` 记录完整命令参数。
- XML 的 `start="<unix_ts>"` 为 Unix 时间戳，与 `startstr` 对应；转换时统一用 UTC。
- 所有输出文件都可以用 `nmap --resume <file>` 继续中断的扫描，或直接解析 XML 生成多主机表。
- 回环/本机核对的完成时间不能外推到远端；报告只记录参数与结果，不用本机耗时判断远端速度。
- 扫描耗时长/被限速：降 `-T`、增大 `--max-retries` 或不使用 `--min-rate`；先确认为「慢」还是「被过滤」。
- `-oX` 文件为空：检查磁盘权限与路径是否存在（跨系统挂载目录注意写权限）；写当前目录再复制。
- 结果被防火墙打断（大量 filtered）：记录「可能被过滤」，降低并发后用单端口 `-sT` 复核。
- 需要合并多主机结果：转 [结果合并](结果合并.md) 方向，按 `主机:端口/协议/服务/版本/证据文件` 列。

## 对应检测观测

- 高 `--min-rate` 产生的外发 SYN/连接数在边界防火墙日志里呈尖峰，常触发扫描告警。
- `-T4` 比默认 `-T3` 更短超时，服务端日志中会出现更多「连接未完成即断开」。
- 建议在授权测试前把参数（`-T`、`--min-rate`、`--top-ports`）写进范围与授权记录，事后可对应日志时间。

## 来源与许可

- nmap 7.9x 实测，nmap 为 NPSL；项目自行补写，MIT 许可。
- Kali Rolling 靶场核对版本 7.991。
