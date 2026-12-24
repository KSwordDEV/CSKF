# MSF 载荷与监听检测

适用系统与版本：Windows 10/11（PowerShell 5.1/7.x、Sysmon 13+、Zeek/Suricata 日志）、Linux（iproute2 `ss`、lsof、Zeek/Suricata 日志） ｜ 权限与前提：对 `<SAMPLE_PATH>` 只读；Windows 查看进程与监听端口需管理员，Linux 查看其他用户进程命令行需 root；仅授权隔离环境 ｜ 完整命令：见下文「完整命令」 ｜ 预期输出或字段样例：见下文「预期输出或字段样例」 ｜ 失败或空结果判据：见下文「失败或空结果判据」 ｜ 对应事件与日志字段：见下文「对应事件与日志字段」 ｜ 来源与许可：见文末「来源与许可」 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-BIN-06`；静态能力线索见 [静态特征](静态特征.md)，内存与线程观测见 [内存检测](内存检测.md)、[加载器检测](加载器检测.md)，网络侧映射见 [检测映射-C2网络](../检测响应/免杀与终端规避/代码卡/检测映射-C2网络.md)。

## 适用系统与版本

- Metasploit 载荷形态随版本与 Malleable C2 Profile 变化很大；默认端口、默认 User-Agent、固定 URI 等只能作为弱线索，**不得作为单一判定条件**。
- 通用可迁移判据：小而孤立的 PE/ELF loader、导入表中网络与内存 API 组合、进程创建与监听端口的时间邻近、周期性小流量回连、父进程与可执行文件不匹配。
- 本节仅给防守侧核对命令，不提供载荷生成、监听启动或利用步骤；所有示例值均为合成值。

## 权限与前提

- `<SAMPLE_PATH>` 为隔离目录中的只读样本；`<LOG_PATH>` 为导出或本机网络日志路径（如 Zeek `conn.log`/`http.log` 或 Suricata `eve.json`）。
- Windows `Get-NetTCPConnection` 与 `Get-CimInstance Win32_Process` 需要管理员权限获取完整进程信息；Linux `ss -tunap` 的进程名在非 root 下会被隐藏。
- 端口 4444 等常见默认端口也常被合法测试工具占用，命中后需核对进程签名、路径、启动时间与网络对端。

## 完整命令

Windows（监听端口与进程归属、载荷静态线索）：

```powershell
# 1) 监听端口到进程的映射；-ErrorAction SilentlyContinue 跳过权限不足的条目
Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
  Select-Object LocalAddress,LocalPort,OwningProcess,
    @{n='ProcessName';e={(Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).ProcessName}},
    @{n='Path';e={(Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).Path}} |
  Where-Object { $_.LocalPort -in @(4444,4445,5555,8080,<CUSTOM_PORT>) } |
  Format-Table -AutoSize

# 2) 可疑进程与父进程、命令行交叉核对
Get-CimInstance Win32_Process | Where-Object { $_.Name -match '<SYNTH_PROCESS_PATTERN>' } |
  Select-Object ProcessId,ParentProcessId,Name,ExecutablePath,CommandLine | Format-List

# 3) 样本侧通用静态线索：网络/内存/线程 API 与可疑字符串
strings -a -n 5 '<SAMPLE_PATH>' | Select-String -Pattern 'WSAStartup|socket|connect|VirtualAlloc|CreateThread|meterpreter|/metasploit' -CaseSensitive:$false
```

Linux（监听端口、进程与连接统计）：

```bash
# -t 仅 TCP、-u 仅 UDP、-l 仅监听、-n 不解析名称、-p 显示进程
ss -tulnp | grep -E ':(4444|4445|5555|<CUSTOM_PORT>)\b' || true
lsof -nP -iTCP -sTCP:LISTEN | grep -E ':(4444|4445|5555|<CUSTOM_PORT>)\b' || true

# 样本字符串线索（仅作初筛）
strings -a -n 5 '<SAMPLE_PATH>' | grep -iE 'WSAStartup|socket|connect|mmap|mprotect|pthread_create|meterpreter' || true
```

网络日志侧（以 Suricata `eve.json` 或 Zeek 日志为例，`<LOG_PATH>` 指向实际文件）：

```bash
# 1) 导出事件时间与字节量，观察周期性小流量与固定目的端口
jq -c 'select(.event_type=="flow") | {ts:.timestamp, src:.src_ip, dst:.dest_ip, dport:.dest_port,
  sent:.flow.bytes_toserver, recv:.flow.bytes_toclient, dur:.flow.duration}' '<LOG_PATH>' |
  grep -E ':(4444|4445|5555|<CUSTOM_PORT>)' || true

# 2) HTTP 请求头与 URI 节奏（Malleable C2 可完全改写这些字段）
jq -c 'select(.event_type=="http") | {ts:.timestamp, host:.http.hostname, uri:.http.url,
  ua:.http.user_agent, method:.http.http_method}' '<LOG_PATH>' | head -n <LINE_LIMIT>
```

## 预期输出或字段样例

```text
# Get-NetTCPConnection（合成值）
LocalAddress : 0.0.0.0    LocalPort : 4444    OwningProcess : <TARGET_PID>
ProcessName  : <SYNTH_PROCESS>    Path : <SYNTH_EXE_PATH>

# ss -tulnp（合成值）
LISTEN 0 128 0.0.0.0:<CUSTOM_PORT> 0.0.0.0:* users:(("<SYNTH_PROCESS>",pid=<TARGET_PID>,fd=<FD>))

# eve.json flow（合成值）
{"ts":"<SYNTH_TS>","src":"<CLIENT_IP>","dst":"<TARGET_IP>","dport":4444,
 "sent":<SYNTH_BYTES_SENT>,"recv":<SYNTH_BYTES_RECV>,"dur":<SYNTH_DURATION>}
```

判读基线：把「端口监听进程」与「同进程外连」分别核对——反向会话通常不监听本地端口，而是周期性向 `<TARGET_IP>:<CUSTOM_PORT>` 发起连接；结合 `Get-CimInstance Win32_Process` 的 `ParentProcessId`、Sysmon 1/3/8/10 与网络日志的到达间隔、字节量分布共同判断。字符串 `meterpreter` 只存在于未裁剪的默认载荷中，缺此字符串不能排除。

## 失败或空结果判据

- `Get-NetTCPConnection` 空结果或大量 `OwningProcess` 为空：权限不足或仅检查了 IPv4；以管理员复核，并用 `netstat -ano` 交叉验证。
- 端口匹配无输出：反向会话、随机端口或 Malleable C2 隐藏了默认端口；改用证书/SNI、JA3/JA4、连接间隔与进程树关联，不写成「无载荷」。
- `strings` 无网络 API 名：加壳或动态解析导入表，转 [加壳识别](加壳识别.md) 与 [静态特征](静态特征.md) 复查。
- `jq` 报 `Cannot index ... with ...`：日志不是 Suricata `eve.json` 结构（可能是 Zeek TSV）；改用 `zeek-cut` 或从 `jq` 路径查询前先用 `head -n 1 '<LOG_PATH>'` 核对格式。
- 命中 4444 端口的进程为合法测试/代理服务：核对进程签名、可执行路径与授权工单，按误报记录调优排除列表。

## 对应事件与日志字段

- Sysmon 1（进程创建）、3（网络连接）、8（远程线程）、10（进程访问）：`Image`、`ParentProcessId`、`DestinationIp`、`DestinationPort`、`TargetImage`、`GrantedAccess`。
- Windows Security 4688、5156（Windows 筛选平台连接允许）：`NewProcessName`、`ProcessCommandLine`、`SourceAddress`、`DestAddress`、`DestPort`、`ApplicationName`。
- Suricata `eve.json`（`<LOG_PATH>`）：`event_type`、`timestamp`、`src_ip`、`dest_ip`、`dest_port`、`flow.bytes_toserver`、`flow.bytes_toclient`、`http.url`、`http.user_agent`、`tls.ja3`/`tls.ja4`；字段随 Suricata 版本核对。
- Zeek `conn.log`/`http.log`/`ssl.log`（`<LOG_PATH>`）：`id.orig_h`、`id.resp_p`、`orig_bytes`、`resp_bytes`、`duration`、`user_agent`、`ja3`/`ja4`；`<EVENT_ID>` 对网络日志不适用。

## 来源与许可

来源：项目补写，对照 Microsoft Learn `Get-NetTCPConnection`/`Get-CimInstance` 文档、Suricata `eve.json` 输出文档、Zeek `conn.log`/`http.log` 字段文档、Sysmon 事件文档与 [检测映射-C2网络](../检测响应/免杀与终端规避/代码卡/检测映射-C2网络.md)；版本写卡时核对；取得时间 2026-12-24；许可：原创补写部分 MIT，引用上游文档按各自原许可；适用条件：仅授权隔离环境的防守侧核对，默认端口与字符串为弱指标，需与进程链、连接节奏及现场基线交叉确认，不提供载荷生成或监听配置步骤。

## 证据状态

证据状态：文档核对
