# WPA 离线测试痕迹

适用系统与版本：Linux（wpa_supplicant 2.x、NetworkManager、auditd/systemd journal、内核 cfg80211/mac80211）、AP/OpenWrt `hostapd` 2.x 日志、通用企业无线控制器 syslog、离线抓包 `tshark` 4.x ｜ 权限与前提：仅检查自有/授权无线环境、AP 日志、授权主机审计与授权抓包文件；不在线破解口令、不发送认证或 PMKID 请求帧；读取 `/var/log/audit` 或运行 `auditctl -l` 需要 root 或相应审计读取权限 ｜ 完整命令：`tshark -r <CAPTURE_FILE> -Y "eapol.type == 3"`（EAPOL Key 帧）、`-Y "wlan.fc.type_subtype == 0x0000"` + `-V` 检查 PMKID/RSN、`tshark ... -z io,stat` 或 Python 统计握手重传与超时、AP 日志 `grep -Ei "pmkid|eapol|4-way|handshake|timeout|wpa"`、主机侧 `journalctl -u wpa_supplicant -u NetworkManager`、`auditctl -l` 与 `ausearch -k <AUDIT_KEY>` 进程/文件审计、`ss`/`lsof` 与哈希核对捕获产物 ｜ 预期输出或字段样例：EAPOL-Key 帧时间间隔与重发计数、Association Request 中的 PMKID 字段、同一 STA/源 MAC 对多个不同 BSSID 的短时间关联尝试但未完成握手、AP `hostapd` 的 `EAPOL-Key timeout`/`WPA: 4-Way Handshake failed`、wpa_supplicant `CTRL-EVENT-ASSOC-REJECT`/`CTRL-EVENT-DISCONNECTED`、捕获文件（`.pcapng`/`.cap`/`.hc22000` 等）与离线测试进程执行事件 ｜ 失败或空结果判据：正常漫游/PMK 缓存/客户端省电重连也产生 PMKID 或多次握手；PMF 开启时伪造帧在 AP 侧不触发握手失败日志；EAPOL 过滤需覆盖 WPA/WPA2 的 Key 类型，WPA3 SAE 抓包不一定有传统 4-way 前两次明文 nonce 形态；日志未开启 debug 级别时不记录 PMKID 细节；空日志不等于无离线测试（破解本身完全离线，抓包之后不再有网络流量） ｜ 对应事件与日志字段：AP/hostapd syslog（`<LOG_PATH>`，`<EVENT_ID>` 厂商特定写卡时核对）：`sta_mac`、`bssid`、`event`（`eapol_key_timeout`、`assoc_reject` 等）、`reason`、失败次数；RADIUS `Acct-Status-Type`、`Calling-Station-Id`、认证结果属性；Linux auditd `EXECVE`（`argc`/`a0`…、`exe`、`comm`、`pid`、`ppid`、`uid`、`tty`、`key`）与 `PATH`/`SYSCALL`（文件 `name`、`nametype`、`op`），wpa_supplicant journal 事件文本 ｜ 来源与许可：IEEE 802.11-2020（EAPOL-Key、4-Way Handshake、RSN PMKID 信息元素）、IEEE 802.11i/WPA2 密钥交换说明、`hostapd`/`wpa_supplicant` 上游日志字符串与配置说明、Wireshark `eapol` 显示过滤参考、Linux `auditctl(8)`/`ausearch(8)` 与 `journalctl(1)` 手册（2026-12-24 取得与核对）；工具按原许可（GPL），本卡补写 MIT ｜ 证据状态：文档核对

WPA 口令离线猜测本身不产生新的网络流量，其设备侧与主机侧可观测痕迹分为三段：**抓包阶段**（旁路监听 EAPOL、被动嗅探或诱导重连造成的握手帧突增/重传）、**PMKID 收集阶段**（Association Request 携带 PMKID 或首个 EAPOL-Key 中包含 PMKID，随后客户端未完成后续握手即离开）、**离线分析与捕获留存阶段**（捕获文件生成、哈希/格式转换工具与离线破解程序在分析主机上的进程和文件审计）。背景参考 [WPA离线测试命令卡](../网络流量/无线与射频安全/命令卡/无线命令卡/WPA离线测试.md) 与 [检测观测](../网络流量/无线与射频安全/命令卡/无线命令卡/检测观测.md)。

## 适用系统与版本

- 网络侧：WPA2-PSK 4-Way Handshake（EAPOL Key 类型 `eapol.type == 3`，Message 1 含 ANonce，Message 2 含 SNonce 与 MIC，客户端 PMKID 收集常借助 RSN PMKID 缓存请求或首个 EAPOL-Key 帧中携带的 PMKID）；WPA3-SAE 使用 SAE 提交/确认认证帧（Authentication 子类型 `0x000b` 中 SAE 认证算法序号 `wlan.fixed.auth_alg` 等，具体字段名以本机 `tshark -G fields` 核对），离线字典猜测针对 SAE 握手捕获同样存在，但日志表现与 WPA2 不同。
- AP 侧：`hostapd`（含 OpenWrt 无线驱动日志）2.x 的 `syslog` 输出，企业控制器北向 syslog；日志级别低于 `info`/`notice` 时部分 `EAPOL-Key timeout` 不输出，字段措辞按 `hostapd` 版本与厂商二次封装核对。
- 主机侧：Linux `auditd` 2.8+、`systemd` journal、`wpa_supplicant` 2.10+；Windows 主机若作为离线分析终端，可用 `Security` 日志 4688（需启用进程创建审计且配置命令行审计）或 Sysmon Event ID 1 观测离线工具进程，用 PowerShell `Get-WinEvent` 查询。

## 权限与前提

- 仅采集和检索自有 AP 与授权测试客户端数据；抓包与终端日志含 MAC、SSID、EAPOL 握手材料（可用于离线口令验证），应按敏感认证材料保护：限制读取权限、只保留授权时间窗、报告中不粘贴完整握手哈希或 MIC 值。
- 占位符：`<CAPTURE_FILE>`、`<AP_LOG_FILE>`、`<LOG_PATH>`、`<BSSID>`、`<STA_MAC>`、`<AUDIT_KEY>`、`<AUDIT_RULE_FILE>`（只读检查配置）、`<START_TIME>`、`<END_TIME>`、`<WATCH_DIR>`（授权留存目录）、`<EVENT_ID>`。
- 本卡 `auditctl -l`、`ausearch` 均为只读查询；如需在隔离靶场配置目录审计监视（`auditctl -w <WATCH_DIR> -p wa -k <AUDIT_KEY>`），仅在靶场授权快照内执行并记录回滚，不在生产主机上直接添加规则。

## 完整命令

1. 抓包侧：EAPOL 帧分布、重传与 PMKID 检查（离线只读）：

```bash
# 确认捕获链路层与协议层次
capinfos <CAPTURE_FILE>
tshark -r <CAPTURE_FILE> -q -z io,phs

# 列出所有 EAPOL 帧（eapol.type==3 为 Key 消息；时间间隔用于观察握手重传突发）
tshark -r <CAPTURE_FILE> -Y "eapol" \
  -T fields -E header=y -E separator=$'\t' \
  -e frame.number -e frame.time_epoch -e wlan.bssid -e wlan.sa -e wlan.da \
  -e eapol.type -e eapol.len -e wlan.fc.retry

# 在 Association Request 详细解码中查找 PMKID（PMKID List / PMKID Count），避免依赖不同版本子字段名
tshark -r <CAPTURE_FILE> -Y "wlan.fc.type_subtype == 0x0000" -V 2>/dev/null |
  grep -Ei -B2 -A2 "PMKID|PMKID Count" | head -n 80

# 观察短时间窗内大量 EAPOL 或 Association Request（子类型 0x0000）而无对应完成会话
tshark -r <CAPTURE_FILE> -Y "eapol.type == 3" -T fields -e frame.time_epoch |
  awk '{b=int($1/10)*10; c[b]++} END {for (b in c) if (c[b] > 20) print "10s_bucket=" b, "eapol_key_frames=" c[b]}' | sort -n
```

按源 MAC 统计「发关联/PMKID 请求但未完成 4 次握手」特征（离线启发式脚本）：

```bash
python3 - <CAPTURE_FILE> <<'PY'
import collections, subprocess, sys

capture_file = sys.argv[1]
# 提取 EAPOL-Key 帧源/目的地址与时间；Message 2 常由 STA 发往 BSSID，因此统计每个源 MAC 对多个目的 BSSID 的 EAPOL Key 活动
out = subprocess.run([
    'tshark', '-r', capture_file, '-Y', 'eapol.type == 3',
    '-T', 'fields', '-e', 'frame.time_epoch', '-e', 'wlan.sa', '-e', 'wlan.da'
], capture_output=True, text=True, check=True).stdout

by_pair = collections.Counter()
times = collections.defaultdict(list)
for line in out.splitlines():
    p = line.split('\t')
    if len(p) == 3 and p[1]:
        t, sa, da = float(p[0]), p[1], p[2]
        by_pair[(sa, da)] += 1
        times[(sa, da)].append(t)

# 汇总单个源地址在 60 秒内接触的不同 BSSID 数：>3 且每个 BSSID 只有 1~3 个 Key 帧时提示异常探测模式
by_src_60s = collections.defaultdict(set)
for (sa, da), ts_list in times.items():
    t0 = min(ts_list)
    by_src_60s[(sa, int(t0 // 60))].add(da)
for (sa, win), dsts in sorted(by_src_60s.items()):
    if len(dsts) >= 3:
        print(f'window_min={win} src={sa} distinct_bssid_targets={len(dsts)} note="check_roaming_vs_pmkid_collection"')
PY
```

2. AP / `hostapd` 侧日志与配置核对：

```bash
# 只读核对 hostapd 的日志级别与 WPA/PMF 配置（路径按发行版或 OpenWrt /etc/config/wireless 调整）
grep -E "^(logger_syslog|logger_syslog_level|logger_stdout|wpa=|wpa_key_mgmt|ieee80211w|wpa_strict_rekey|wpa_group_rekey)" <HOSTAPD_CONF> 2>/dev/null

# 检索握手失败、EAPOL 超时、PMKID 与认证拒绝日志
grep -Ei "PMKID|EAPOL-Key|4-Way Handshake|handshake failed|timeout|authentication failed|ASSOC-REJECT|group key handshake" <AP_LOG_FILE> |
  awk -F' ' '{print substr($0, 1, 220)}' | tail -n 100

# 用 Python 聚合 hostapd 常见行格式 "<mac> ..." 的同一 STA 在 60 秒内的超时次数（模板需按现场日志格式微调）
python3 - <AP_LOG_FILE> <<'PY'
import collections, re, sys
cnt = collections.Counter()
rx = re.compile(r'([0-9a-f]{2}(?::[0-9a-f]{2}){5}).*(?:EAPOL-Key timeout|4-Way Handshake failed|handshake failed)', re.I)
with open(sys.argv[1], encoding='utf-8', errors='replace') as f:
    for line in f:
        m = rx.search(line)
        if m:
            cnt[m.group(1).lower()] += 1
for mac, n in cnt.most_common(20):
    if n >= 5:  # 阈值按基线调整
        print(f'sta_mac={mac} handshake_fail_events={n}')
PY
```

3. 主机与离线测试工具审计（Linux auditd / journal / Windows 进程事件）：

```bash
# 只读查看当前已加载的 audit 规则与按关键字检索 EXECVE（需 root/审计组权限）
sudo auditctl -l
sudo ausearch -k <AUDIT_KEY> -ts "<START_TIME>" -te "<END_TIME>" --format text 2>/dev/null |
  grep -Ei "aircrack|hashcat|hcxdumptool|hcxpcapngtool|wifite|reaver|bully" | head -n 80

# 若未配置 audit 规则，可检索 systemd 命令历史不可用（history 不可靠），改用文件时间戳与 EDR 遥测交叉核对
sudo find /var/log /var/crash /tmp <WATCH_DIR> -maxdepth 3 -type f \
  \( -name "*.pcap" -o -name "*.pcapng" -o -name "*.cap" -o -name "*22000*" \) \
  -newermt "<START_TIME>" ! -newermt "<END_TIME>" -printf "%TY-%Tm-%Td %TH:%TM %s %p\n" 2>/dev/null

# 客户端侧 wpa_supplicant 关联拒绝与握手超时日志（排查本机是否受到重连诱导）
journalctl -u wpa_supplicant -u NetworkManager --since "<START_TIME>" --until "<END_TIME>" --no-pager |
  grep -Ei "CTRL-EVENT-ASSOC-REJECT|WPA:.*timeout|EAPOL|4-Way|GTK|DISCONNECTED|PMK"
```

Windows 分析终端（PowerShell，查询本地进程创建日志）：

```powershell
# 4688 仅在启用 Audit Process Creation 且开启 Include command line 时含命令行；字段名以 Event XML 为准
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4688; StartTime=(Get-Date).AddDays(-1)} -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match 'aircrack|hashcat|hcxpcapngtool|hcxdumptool|wifite' } |
  Select-Object -First 40 TimeCreated, Id, @{N='CommandLine';E={ if ($_.Message -match 'New Process Name:\s*(\S+)') { $Matches[1] } else { '' } }}

# Sysmon Event ID 1 含 Image、CommandLine、ParentImage、Hashes、User（更稳定的进程审计来源）
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Sysmon/Operational'; Id=1} -MaxEvents 2000 -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match 'aircrack|hashcat|hcxpcapngtool|hcxdumptool' } |
  Select-Object -First 40 TimeCreated, Id, Message
```

参数要点：`tshark -Y "eapol"` 覆盖 EAPOL 协议所有子类型，`eapol.type == 3` 精确取 Key 帧；`-V` 为详细协议树解码（输出体积大，管道接 `grep -m` 可提前终止）；`ausearch --format text` 将 `auditd` 多字段记录转为可读文本，若原始审计规则关闭了 `-k` 键则改用 `-sc execve` 并按路径过滤；`find -newermt` 依据 mtime 筛选，不能证明文件是在该时段首次创建（文件可被改名/复制后保留旧时间）。

## 预期输出或字段样例

EAPOL 字段输出（合成值）：

```text
frame.number	frame.time_epoch	wlan.bssid	wlan.sa	wlan.da	eapol.type	eapol.len	wlan.fc.retry
501	1735095000.000000	02:00:00:00:00:10	02:00:00:00:00:10	02:00:00:00:00:20	3	95	0
502	1735095000.000900	02:00:00:00:00:10	02:00:00:00:00:20	02:00:00:00:00:10	3	121	0
503	1735095000.101000	02:00:00:00:00:10	02:00:00:00:00:10	02:00:00:00:00:20	3	95	1
504	1735095000.202000	02:00:00:00:00:10	02:00:00:00:00:10	02:00:00:00:00:20	3	95	1
```

`-V | grep PMKID` 输出片段（合成示意）：

```text
        Tag: RSN Information
            Tag Number: RSN Information (48)
            ...
            PMKID Count: 1
            PMKID: <32_HEX_BYTES_SYNTHETIC>
```

AP `hostapd` syslog 样例（合成值；`hostapd` 常输出 `<STA_MAC>: <message>` 或 syslog tag `hostapd:`）：

```text
<AP_TS> <HOSTNAME> hostapd: wlan0: STA 02:00:00:00:00:20 IEEE 802.11: associated (aid 2)
<AP_TS> <HOSTNAME> hostapd: wlan0: STA 02:00:00:00:00:20 WPA: 4-Way Handshake failed - pre-shared key may be incorrect
<AP_TS> <HOSTNAME> hostapd: wlan0: STA 02:00:00:00:00:20 WPA: EAPOL-Key timeout
<AP_TS> <HOSTNAME> hostapd: wlan0: STA 02:00:00:00:00:21 IEEE 802.11: deauthenticated due to local deauth request
```

auditd `EXECVE` / Sysmon 1 字段样例（合成）：

```text
type=EXECVE msg=audit(1735095200.100:1234): argc=4 a0="hcxpcapngtool" a1="-o" a2="dump.hc22000" a3="capture.pcapng" comm="hcxpcapngtool" exe="/usr/bin/hcxpcapngtool" uid=1000 pid=8421 key="wifi_cap_audit"
# Sysmon 1（JSON 归一化示意）：
{"EventID":1,"Image":"C:\\Tools\\<TOOL>.exe","CommandLine":"<TOOL>.exe -m 22000 input.hc22000 <DICT_FILE>","User":"<HOST>\\<USER>","Hashes":"SHA256=<SHA256_HEX>","ParentImage":"C:\\Windows\\System32\\cmd.exe","UtcTime":"<UTC_TS>"}
```

判读基线（组合信号，不单凭一条日志定性）：

- **可疑组合 A（诱导握手抓包）**：同一 `bssid` 附近出现突发 deauth（见 [解除认证与注入](解除认证与注入.md)）后数秒内大量 STA 重新关联，同时多个 STA 在极短间隔内反复重发 EAPOL-Key（如 Message 1/2 在 100 ms 级别重传多次）且随后 AP 报 `4-Way Handshake failed`/`EAPOL-Key timeout`；正常密码输错也会失败，因此“多 STA 同时失败 + 前置 deauth 突发 + 重连后立刻散开或停止”比单 STA 失败更可信。
- **可疑组合 B（PMKID 收集）**：同一源地址在 60 秒内对多个不同 `bssid`（尤其是非漫游覆盖组内的跨楼层/跨信道 AP，或不在正常终端位置轨迹上的多个信道）发起带 PMKID 的 Association Request，每次关联后只有极少 EAPOL-Key 交换、不进入 `RADIUS Access-Request` 完成态或立刻断开；注意 WPA2-PSK 客户端关联时带 PMKID 并不一定触发标准 4-way（若 PMKID 命中缓存可直接跳至会话密钥安装），因此「PMKID 出现在非漫游客户端 + 多目标扫描式序列」比单帧含 PMKID 更有意义。
- **主机侧铁证**：分析机上出现 `hcxdumptool`/`hcxpcapngtool`/`aircrack-ng`/`hashcat`（模式 `-m 22000`/`-m 2500` 等）在测试时间窗外的进程执行事件、生成 `.hc22000`/`.22000` 哈希文件或大体积抓包文件、USB 无线网卡接入日志与测试人员变更单对不上，属于直接的终端取证证据；单纯“某分析人员曾打开过该文件”不能定性为未授权行为，需对照授权任务单与时间窗。

## 失败或空结果判据

- 把「有 PMKID」直接当成攻击：支持 802.11r/PMKSA 缓存的正常客户端在漫游或重关联时会携带 PMKID，部分手机/笔记本 Wi-Fi 驱动也会在首次连接时发送 PMKID；误报排除必须看目标 BSSID 数量、地理跨度、漫游组归属与是否重复失败。
- `tshark -Y "eapol.type == 3"` 无输出但确认有握手：检查捕获是否开启了 WPA 解密解密显示（解密后部分 EAPOL 仍保留）或链路层是否为 radiotap/802.11；用 `tshark -r <CAPTURE_FILE> -Y "eapol"` 核对 `eapol.type` 实际取值与输出列对齐（制表符分隔导致空列位移）。
- AP 日志无 `EAPOL-Key timeout`：可能是 AP 仅开启 `warning` 日志级别（`logger_syslog_level` 数值越大级别越细，`hostapd` 中 0=verbose debug 到 4=error，具体级别编号以 `hostapd.conf` 注释为准），或日志已被 syslog 速率限制（`rsyslog` `imjournal`/`imudp` rate limit 丢弃）丢弃；核对 AP 本地环形缓冲区与 syslog 服务器接收量。
- `auditctl -l` 为空或 `ausearch` 无记录：审计规则未配置 execve 追踪或 `-w` 目录监视、audit 日志达到磁盘容量后暂停记录（检查 `/var/log/audit/audit.log` 尾部 `audit daemon` 消息与 `systemctl status auditd`）、系统未安装 auditd（部分容器与精简系统无 auditd）；此时只能依赖 EDR/终端遥测、文件元数据与网络侧证据，空结果不能解释为未发生测试。
- WPA3-SAE 与 OWE/开放网络不适用：SAE 认证帧不表现为 `eapol.type == 3` 的前导 4-way，需改为分析 Authentication 帧（`0x000b`）中的 SAE 交换序列与失败状态码；WPA 离线口令测试针对预共享密钥网络，企业 802.1X 网络抓包得到 4-way 不能直接用 WPA-PSK 字典离线破解，此类告警阈值应区分 `wpa_key_mgmt` 类型。
- 数据脱敏失误：脚本若把 PMKID/MIC/nonce 原样贴入公开工单，会扩大离线口令破解材料的暴露面；报告只保留 MAC 哈希化标识、计数与时间戳，原始握手包存入受限证据库。

## 对应事件与日志字段

- 802.11/EAPOL 捕获字段（无数字 `<EVENT_ID>`）：`frame.time_epoch`、`wlan.bssid`、`wlan.sa`、`wlan.da`、`eapol.type`（`3` = Key）、`wlan.fc.retry`、`wlan.fc.type_subtype`（`0x0000` Assoc Request、`0x000b` Authentication）、`-V` 文本中的 `PMKID Count`/`PMKID`。映射到 SIEM 时用采集器自定义 `event_id`（如 `<EVENT_ID>`），并记录 `capture_sensor`、`channel`、包计数。
- AP/`hostapd` 与控制器 syslog（`<LOG_PATH>`）：字段 `timestamp`、`hostname`/`ap_name`、`interface`（如 `wlan0`）、`sta_mac`、`bssid`、`subsystem`（`WPA`/`IEEE 802.11`/`WPA2`）、事件文本（`EAPOL-Key timeout`、`4-Way Handshake failed`、`associated`、`deauthenticated`）、`reason_code`（若带）；厂商 `<EVENT_ID>` 写卡时核对。WPA 失败与认证失败关键字应按 AP 实际模板做正则而非仅依赖英文短语（非英文固件或厂商二次封装措辞可能改变）。
- RADIUS（FreeRADIUS/Windows NPS，`<LOG_PATH>`）：`User-Name`、`Calling-Station-Id`、`Called-Station-Id`、`NAS-IP-Address`、`Acct-Status-Type`（`1` Start、`2` Stop、`3` Interim-Update）、`Acct-Authentic`（`1` RADIUS、`2` Local 等按 RFC 属性定义）、认证结果 `Access-Reject` 计数；PSK 网络的 AP 本地握手失败通常不触发 RADIUS Access-Request，因此「抓包有握手失败但 RADIUS 无请求」在 PSK 下是正常现象，在企业 802.1X 下则提示握手在 4-way 前就中断。
- Linux auditd（`/var/log/audit/audit.log` 或 `ausearch`）：`type=EXECVE`/`type=SYSCALL`/`type=PATH`，字段 `msg=audit(<epoch>.<ms>:<serial>)`（`serial` 可跨多行关联同一次事件）、`pid`、`ppid`、`uid`、`gid`、`comm`、`exe`、`argc`、`a0`–`aN`（参数常十六进制编码，需 `ausearch --format text` 或 `aureport` 解码）、文件字段 `name`、`nametype`（`CREATE`/`NORMAL`/`DELETE`）、`key`（`<AUDIT_KEY>`）；`<EVENT_ID>` 对应 audit 记录 `type`（如 `1300` = SYSCALL、`1302` = EXECVE——为 Linux audit 消息类型号，需与 Windows Event ID 区分标注）。无 auditd 时 Windows 对应 4688（`NewProcessName`、`CommandLine`、`ProcessId`、`CreatorProcessId`、`SubjectUserName`）与 Sysmon 1（`Image`、`CommandLine`、`ParentCommandLine`、`Hashes`、`ProcessGuid`）。

## 来源与许可

来源：项目补写，依据 IEEE 802.11-2020（RSN PMKID、EAPOL-Key 与 4-Way Handshake 超时重传、802.11w PMF、WPA3 SAE 认证帧）、Linux `hostapd`/`wpa_supplicant` 上游配置与日志格式说明（`hostapd.conf` 中 `logger_syslog_level`/`wpa_key_mgmt`/`ieee80211w` 注释）、Wireshark/tshark 显示过滤与 `-V` 解码文档、`auditctl(8)`/`ausearch(8)` Linux 手册、Microsoft Process Creation Auditing（事件 4688）与 Sysmon Event ID 1 文档；参考工具版本口径 `tshark` 4.6.x、`auditctl`（audit 2.8+）、`esptool`/本卡不涉；本卡命令未在真实无线靶场执行（本机 Windows 无 `tshark`/`iw`），取自官方/上游手册核对；取得时间 2026-12-24；许可：项目原创补写 MIT，Wireshark GPL-2.0，Linux 内核 audit ABI 按内核文档许可，`hostapd` BSD 类许可；适用条件：仅用于授权无线检测、自有 AP 审计与授权终端日志分析，未在真实环境验证具体厂商 syslog 模板。

证据状态：文档核对

## 证据状态

证据状态：文档核对
