# NTP 与 PTP 时间基线检测（B-DEEP-087）

面向 NTPv4、chrony、NTS（RFC 8915）与 PTP（IEEE 1588-2019）的 `ntp.log`（Zeek）/`tracking`/`offset`/时间源字段基线，以及时钟偏移、跳变对 Kerberos 认证与日志时间线影响的告警规则方向。细化 [时间、DNS 与邮件身份欺骗检测](NTP与DNS邮件欺骗检测.md)（B-AUDIT-26）的时间部分，并与 [NTP 与时间同步攻击面（R-AUDIT-37）](../网络基础设施攻击面/NTP时间同步/README.md) 的协议/源码攻击面分析互补。仅做只读观测与基线核对，不修改系统时间、不改时间源配置、不向第三方 NTP 服务发送测试报文。

适用系统与版本：Linux 5.x/6.x（chrony 4.x、ntpsec/ntpd、systemd-timesyncd、linuxptp `ptp4l`/`phc2sys`/`pmc`、auditd、systemd journald）、Windows 10/11 与 Windows Server 2016+（W32Time、Kerberos 客户端、Microsoft-Windows-Time-Service 日志）、网络侧 Zeek 5/6/7（`ntp.log`）与 Suricata EVE（`app-layer` NTP 事件，字段按版本核对）、网络设备 NTP/PTP 客户端与边界时钟（Cisco/Junos/华为 NTP/PTP 状态与日志命令按型号核对） ｜ 权限与前提：读取 `chronyc tracking`/`sources` 与 `timedatectl status` 通常无需 root；读取 `/var/log/chrony`、journald 系统日志、`auditctl -l`/`ausearch` 需 root 或 `systemd-journal`/审计组权限；`chronyc` 某些命令（如 `authdata` 在部分版本）需访问本机 cmdmon 权限（本地 Unix socket `/var/run/chrony/chronyd.sock` 或 UDP cmd 端口，默认通常对本机 root 开放）；Windows `w32tm /query` 普通用户可读，`Get-WinEvent` 读 System/Security 日志建议管理员或 Event Log Readers 组；本机与 PTP grandmaster/主 NTP 源之间的网络连通需符合管理网 ACL ｜ 完整命令：见 `## 完整命令`（Linux chrony/NTS/审计/文件日志核对、PTP linuxptp 只读查询、Windows w32tm 与事件查询、Zeek `ntp.log` 与离线日志分析脚本） ｜ 预期输出或字段样例：`chronyc tracking` 的 `Reference ID`、`Stratum`、`System time`、`Last offset`、`RMS offset`、`Leap status`；`chronyc sources -v` 的 `M/S`、`Stratum`、`Reach`、`Offset`、`LastRx`；`chronyc authdata` 的 `Mode`（NTS / Symmetric key）与 `Name/IP`；`w32tm /query /status` 的 `Source`、`Offset`、`Stratum`；PTP `ptp4l` 日志的 `master offset <NS> s2 freq <PPB> path delay <NS>` 与 `pmc GET TIME_STATUS_NP` 的 `offsetFromMaster`、`grandmasterIdentity`、`stepsRemoved`；Zeek `ntp.log` 的 `ts`、`id.orig_h`、`id.resp_h`、`version`、`mode`、`stratum`、`ref_id`、`root_delay`；Kerberos 失败码 `0x25`（`KRB_AP_ERR_SKEW`） ｜ 失败或空结果判据：`chronyc` 报 `Cannot talk to daemon` 表示 chronyd 未运行或本机 socket/网络权限受限；`chronyc tracking` 的 `Leap status` 为 `Not synchronised` 或 `Reference ID` 为 `00000000`（或 `0.0.0.0`）表示当前未同步到任何源（而非“正常”）；`chronyc sources` 中 `Reach` 为 `0` 表示连续 8 个采样轮询未收到响应；Windows `w32tm` 报“没有提供时间服务的来源”或 `Source: Local CMOS Clock` 表示未与外部时间源同步；auditd 未部署时间变更规则时 `ausearch` 空结果不能排除时间被改；PTP 无 `UNCALIBRATED -> SLAVE`（IEEE 1588-2019 术语 `TIME_RECEIVER`，linuxptp 日志常写 `SLAVE`）迁移说明端口未锁定 grandmaster ｜ 对应事件与日志字段：见 `## 对应事件与日志字段`（Linux audit `clock_settime`/`adjtimex`、chronyd journald、Windows System `Time-Service` 与 `Kernel-General` Event 1、Security 4688、Kerberos 0x25、Zeek `ntp.log`、PTP 日志字段、`<LOG_PATH>`、`<EVENT_ID>`） ｜ 来源与许可：RFC 5905（本地 HTML）、RFC 8915、IEEE 1588-2019 标准说明、chrony `conf.c`/`ntp_auth.c`/`chrony.conf.example3`（本地 GPLv2）、linuxptp 文档、Zeek `ntp.md`（本地 CC BY 4.0）、Microsoft Learn W32Time/Kerberos 文档；自写 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

## 适用系统与版本

- **NTPv4（RFC 5905，本地原文 [RFC5905.html](../网络基础设施攻击面/NTP时间同步/上游原文/文档/RFC5905.html)）**：UDP/123，报头含 `LI`（Leap Indicator，2 位：`0` 无告警、`1` 最后一分钟+1 秒闰秒、`2` 最后一分钟-1 秒、`3` 不同步/unsynchronized 告警）、`VN`（版本，v4=4，兼容 v3/v2）、`Mode`（`1` 对称主动、`2` 被动、`3` client 客户端、`4` server 服务器、`5` broadcast、`6` NTP 控制报文、`7` 保留/私有）、`Stratum`（`0` 表示本包携带 Kiss-o'-Death 信息码 KoD 或未同步状态——注意正常服务器 Stratum 1–15，Stratum 0 响应可能是上游不可达或 KoD 拒绝信号，不能一概当正常时间源响应）、`Root Delay`、`Root Dispersion`、`Reference ID`（Stratum 1 为 ASCII 源标识如 `GPS`、`PTP `、LCL；Stratum ≥2 常见为上游 IPv4 地址或 4 字节哈希值）与四个时间戳（`orig_ts` 客户端发包时刻、`rx_ts` 服务器收包时刻、`tx_ts` 服务器发包时刻、`dest_ts` 客户端收包时刻——偏移与往返延迟计算公式为 `offset = ((t2 - t1) + (t3 - t4)) / 2`、`delay = (t4 - t1) - (t3 - t2)`，其中 `t1`=orig、`t2`=rx、`t3`=tx、`t4`=客户端收到 tx 的本机时间）。网络延迟不对称（非对称路由）会直接造成 NTP offset 偏差。
- **chrony 与 NTS（RFC 8915，`https://www.rfc-editor.org/rfc/rfc8915.html`）**：
  - NTS（Network Time Security）解决传统对称密钥 NTP 难以大规模分发密钥、无公钥认证的问题：客户端先连服务器的 **NTS-KE（NTS Key Establishment）服务（TCP/4460）**，通过 TLS 验证服务器证书后协商 AEAD 算法（如 `AEAD_AES_SIV_CMAC_256`）并交换初始 NTP cookie 与密钥材料；之后客户端用这些密钥在 UDP/123 NTP 报文的扩展字段中携带唯一标识（Unique Identifier）、NTS Authenticator and Encrypted Extension Fields 以及下一轮次轮换用的 cookies。抓包侧只看 NTP 端口 123 时 **NTS 流量在无解密密钥情况下无法直接伪造，但其 NTP 载荷时间戳在认证扩展字段内**——被动传感器可以观测外层 UDP/123 收发、丢包与网络时延，但不能像未认证明文 NTP 那样直接解析并信任载荷里的时间戳来判断服务器时间（NTS 外层包不是裸 NTP 结构，嗅探器会把加密扩展当普通扩展字段处理）。
  - chrony 客户端配置 `server <NTP_HOST> nts`（或 `pool` 加 `nts`）启用 NTS，配合 `ntsdumpdir <DIR>` 持久化 NTS cookies/密钥以便重启后复用；`ntsservercert`/`ntsserverkey` 用于本机作为 NTS 服务端。只读核对重点：每个授权 `server` 是否带 `nts` 或对称 `key`；未加认证的公网 `pool` 是否仍残留在内网高安全主机上。chrony 本地源码 `NAU_CheckResponseAuth()`（[ntp_auth.c](../网络基础设施攻击面/NTP时间同步/上游原文/chrony/ntp_auth.c)）明确对响应认证模式做匹配检查，`NTP_AUTH_NONE` 的请求在特定放行模式下会直接进入处理。
  - chrony `tracking` 字段：`System time`（本机时钟相对 NTP 时钟的偏差，单位秒，`slow` 表示本机慢、`fast` 表示本机快）、`Last offset`（上次测量估计的偏移）、`RMS offset`（偏移均方根，反映长期同步稳定度）、`Frequency`（本机晶振误差补偿 ppm）、`Residual freq`、`Skew`、`Root delay`、`Root dispersion`、`Update interval`、`Leap status`（`Normal`/`Insert second`/`Delete second`/`Not synchronised`）。`chronyc tracking` 的 `System time` 为**本次修正后本机与 NTP 估计之间的残余差**，而 `chronyc sources` 的 `Offset` 列带正负号（`+` 表示源比本机快/本机需调快方向，具体正负号约定以 `chronyc(1)` 手册核对：`sources -v` 同时显示 `Offset` 与 `-2sigma/+2sigma` 误差区间）——基线判断优先统一用绝对值阈值 + 方向记录。
  - chrony 日志文件（需在 `chrony.conf` 中配置 `log measurements tracking statistics` 后由 chronyd 写入，默认目录由编译/包配置决定，常见于 `/var/log/chrony/` 或 `/var/log/`）：
    - `tracking.log`：周期记录参考时钟与系统时间跟踪状态，常见表头字段为 `Date (UTC)`、`Time`、`IP address`、`St`（Stratum）、`Freq ppm`、`Skew ppm`、`Offset`、`L Co`（Leap/Status 标记）、`Offset sd`、`Rem. root`（Remaining root delay/dispersion 相关列，按实际表头核对）、`Root disp.`、`Root spread` 等——**用首行 `#` 表头按列名解析，不要写死列下标**（不同 chrony 版本列数不同）。
    - `measurements.log`：每次从源采样的 NTP 测量记录，含时间、`IP address`、`St`（源 Stratum）、`Ref ID`、`NP`/`NR`（leap/precision 或 mode 状态码列，按表头核对）、`Offset`、`Sync distance` 等。
- **PTP（IEEE 1588-2019，即 PTPv2.1；向下兼容常见 1588-2008 PTPv2）**：
  - 与 NTP 不同，PTP 面向亚微秒到毫秒级局域网精密同步（金融撮合、电信承载 SyncE/PTP、广播音视频 AES67/ST2110、5G RAN 前传），依赖硬件时间戳（PHC，PTP Hardware Clock，网卡上的独立时钟芯片）或高质量软件时间戳，主时钟为 Grandmaster（GM，IEEE 1588-2019 新术语 TimeTransmitter 对应传统 master 端口，TimeReceiver 对应传统 slave 端口；linuxptp 工具日志常沿用 master/slave 字样，检索时两套词都要搜）。
  - 端口与封装：L3 UDP 封装使用 **Event 消息端口 UDP 319**（`Sync`、`Delay_Req`、`Pdelay_Req`、`Pdelay_Resp` 等带精确时间戳的事件消息）和 **General 消息端口 UDP 320**（`Follow_Up`、`Delay_Resp`、`Announce`、`Management`、`Signaling`）；L2 二层直连封装使用 EtherType **`0x88F7`**（目的 MAC 常为 `01:1b:19:00:00:00` 组播，peer delay 消息另有组播地址约定，抓包用 `ether proto 0x88f7`）。
  - 核心消息：`Sync`（携 `originTimestamp` 与 `sequenceId`；一步钟直接携带精确发送时刻，两步钟发送时刻通过随后的 `Follow_Up` 消息的 `preciseOriginTimestamp` 下发）、`Delay_Req` / `Delay_Resp`（E2E 端到端延迟机制测链路延迟）、`Pdelay_Req`/`Pdelay_Resp`/`Pdelay_Resp_Follow_Up`（P2P peer-to-peer 透明时钟逐跳延迟机制）、`Announce`（BMCA 最佳主钟算法选举依据，含 `grandmasterIdentity` EUI-64、`grandmasterClockQuality`（`clockClass`、`clockAccuracy`、`offsetScaledLogVariance`）、`priority1`/`priority2`、`stepsRemoved`、`timeSource`、`domainNumber` 以及 UTC offset `currentUtcOffset`（TAI 与 UTC 的当前整秒差，如闰秒后 37 秒——PTP 内部时间尺度是 TAI，直接和 Unix UTC 比较必须加上 `currentUtcOffset`！这是 PTP 排障最经典的整数秒偏差来源））。
  - linuxptp 日志字段：`ptp4l` 伺服行如 `ptp4l[12345.678]: master offset -1523 s2 freq -12345 path delay 245678`——`master offset` 单位**纳秒**（`-1523` = -1.523 µs），`s0`/`s1`/`s2` 是伺服器状态（`s0` 未锁定/解锁，`s1` 跳变初始化，`s2` 锁定跟踪稳态，只有长期稳定在 `s2` 才代表 PTP 伺服收敛），`freq` 单位 ppb（十亿分之一频率调整），`path delay` 单位 ns；`phc2sys` 行 `sys offset <NS> s2 freq <PPB> delay <NS>` 表示从 PHC 同步到系统时钟的残余偏移（注意：NTP 直接对系统时钟时看 chrony offset，PTP+phc2sys 架构下系统时钟跟的是 PHC，若 chrony 同时运行必须按 chrony `refclock PHC` 或内核 PTP 单向同步设计避免双时钟源互拉）。

## 权限与前提

- 只读边界：不执行 `chronyc makestep`（立即强制跳变时钟）、`chronyc offline`/`online`、`ntpd` 参数写入、`date -s`/`Set-Date`、`w32tm /config /update`（注册表/服务重配置）、`auditctl -a`（添加审计规则）或重启 `chronyd`/`ptp4l` 服务。以下 `pmc` 仅限 `GET` 管理消息（`SET`/`ACTION` 为写操作，本卡不提供）；在 PTP 端口上发管理查询会产生少量组播/单播 PTP General（UDP/320 或 0x88F7）流量，需限制在授权时间源上执行。
- 阈值参考（建议基线起点，按业务敏感度调整）：
  - Kerberos 容忍上限：MIT krb5 与 AD 常见 `clockskew` 默认约 **300 秒（5 分钟）**（按现场 `krb5.conf` / 域组策略核对）；一旦偏移接近或超过此阈值会出现批量认证失败，因此**告警阈值必须远低于 Kerberos 上限**。
  - 分级建议（普通业务服务器）：Warning `|System time|` 或连续两次样本偏移增量 `> 50 ms`（跨机房 WAN 链路可放宽到 100–200 ms）；Critical `> 200 ms` 持续多个采样周期，或出现非 `makestep` 配置预期的时钟跳变（step），或 `Leap status` = `Not synchronised` 持续 `> 10` 分钟。金融/PTP 业务按亚微秒/微秒级基线另设（例如 PTP `|master offset| > 1 µs` 或偏离 24 小时 99 分位基线 5 倍）。
  - 网络侧告警基线：内网客户端只应向批准 `<NTP_SERVER_IP>`（或带 NTS 认证的域名）发 NTP 查询；收到非批准服务器地址发出的 UDP/123 响应、或高比例 Stratum 0 响应（KoD）属于异常信号。
- 占位符：`<NTP_SOURCE_IP>`、`<PTP_GM_IP>`、`<IFACE>`、`<LOG_PATH>`（如 `/var/log/chrony/tracking.log` 或 `/var/log/ntp.log`）、`<ZEEK_DIR>`、`<PCAP_PATH>`、`<SYSLOG_PATH>`、`<HOSTNAME>`、`<DOMAIN>`、`<EVENT_ID>`、`<START_TIME>`、`<END_TIME>`、`<PTP_UDS>`。

## 完整命令

### 1. Linux chrony / NTP / 系统状态只读检查

```bash
# 1.1 服务状态与当前系统时钟基准（记录采集时刻的 UTC 与内核时钟状态，禁止改时间）
date -u '+%Y-%m-%dT%H:%M:%S.%6N UTC'
timedatectl status 2>&1
systemctl is-active chronyd ntpd ntpsec systemd-timesyncd 2>/dev/null
systemctl is-enabled chronyd 2>/dev/null

# 1.2 chrony 核心状态（-n 避免反向 DNS 卡住或污染输出）
chronyc -n tracking 2>&1
chronyc -n sources -v 2>&1            # -v 打印列说明；^ 表示 server/peer 符号，* 为当前选中的源，? 为不可达/未同步源
chronyc -n sources -c 2>&1            # CSV 格式：源状态符号、Name/IP、Stratum、Poll、Reach、LastRx、State、Last offset、Std dev（列名按 chrony 版本核对）
chronyc -n sourcestats -v 2>&1        # NP（样本数）、NR（离群样本剔除数）、Span、Frequency、Skew、Offset、Std Dev
chronyc -n ntpdata <NTP_SOURCE_IP> 2>&1 | head -60   # 指定源的详细偏移、root delay/dispersion、refid、认证与 leap 状态（不带 IP 打印全部源）

# 1.3 认证与 NTS 配置状态（核对是否 NTS、对称密钥还是无认证）
chronyc -n authdata 2>&1 | head -60   # 查看各源认证模式：NTS / Symmetric key / None，以及密钥/NTS cookie 状态字段
grep -vE '^\s*#|^\s*$' /etc/chrony.conf /etc/chrony/chrony.conf /etc/ntp.conf 2>/dev/null | head -80
# 配置文件中 keyfile 权限（不应是 0644 全局可读）
for f in /etc/chrony.keys /etc/ntp.keys; do [ -f "$f" ] && stat -c '%a %U:%G %n' "$f"; done

# 1.4 其它 NTP 实现只读状态（ntpd/ntpsec 存在时执行；不存在会报 command not found 属正常）
ntpq -pn 2>&1 | head -30
timedatectl show-timesync 2>&1 | head -40

# 1.5 chrony 系统日志（journald）与本地 chrony 日志文件只读检索
journalctl -u chronyd --since '<START_TIME>' --until '<END_TIME>' --no-pager 2>/dev/null | tail -100
ls -l /var/log/chrony/ 2>/dev/null
# 读 tracking.log：按首行 # 表头取 Offset 列的示例（用 Python 按表头解析见第 5 节）
tail -20 /var/log/chrony/tracking.log 2>/dev/null
```

参数说明：`chronyc -n` 关闭名称解析，直接显示 IP 和数值 Ref ID（便于脚本精确匹配 `<NTP_SOURCE_IP>`）；`sources` 输出的 `M` 列含义（`^` 普通服务器、`*` 当前选定同步源、`=` 聚合同等源、`?` 未确认/未同步候选源）用于快速识别选源漂移；`Reach` 是 8 位二进制八进制显示的移位寄存器（如 `377` 表示最近 8 次全部收到回复，`0` 表示全部丢失，按八进制位解释而非十进制大小简单排序）。

### 2. Linux 时间修改审计（auditd，只读查询）

```bash
# 2.1 查看已加载的 audit 规则（不添加新规则）
sudo auditctl -l 2>&1
# 建议基线规则形态（仅作审计规则说明展示，不在本卡执行 -a 写入）：
# -a always,exit -F arch=b64 -S adjtimex -S settimeofday -S clock_settime -k time-change
# -w /etc/localtime -p wa -k time-change

# 2.2 检索近期时间调整系统调用与审计事件（-i 解析数值 syscall/uid 为人类可读名称）
sudo ausearch -k time-change -ts recent -i 2>/dev/null | tail -120
# 若未定义 time-change key，直接按系统调用名查（syscall 名解析需匹配本机架构内核）
sudo ausearch -sc adjtimex,settimeofday,clock_settime -ts recent -i 2>/dev/null | tail -120

# 2.3 检查本地时区链接（只读 readlink，时区改变不改 UTC 秒数但改变 syslog 本地时间显示）
readlink -f /etc/localtime 2>/dev/null
cat /etc/timezone 2>/dev/null
```

### 3. PTP（linuxptp）只读状态查询

```bash
# 3.1 服务进程与运行参数（确认是单步/双步、E2E/P2P、domain、时间戳模式 -H 硬件 / -S 软件）
ps -eo pid,args | grep -E 'ptp4l|phc2sys' | grep -v grep
systemctl status ptp4l phc2sys --no-pager 2>/dev/null | head -60

# 3.2 journald 中近期 ptp4l / phc2sys 伺服日志（只读）
journalctl -u ptp4l --since '<START_TIME>' --no-pager 2>/dev/null | grep -E 'master offset|TIME|role|state|port ' | tail -80
journalctl -u phc2sys --since '<START_TIME>' --no-pager 2>/dev/null | grep -E 'offset|delay' | tail -60

# 3.3 pmc 管理查询（只发 GET 查询）：
# 方式 A：若配置了本地 Unix domain socket（默认常见 /var/run/ptp4l，按 ptp4l.conf 的 uds_address 核对），走本地 socket 不占用网络组播
ls -la /var/run/*ptp* 2>/dev/null
# 方式 B：通过 PTP 网络接口发送单播管理查询（会在网络产生 PTP Management 包，仅限授权接口与授权窗口执行）
# -i <IFACE> 指定接口，-u 使用单播管理地址发送；具体 targetPortIdentity 可用 -d 指定（默认查询本机端口/全部边界）
pmc -u -i <IFACE> 'GET CURRENT_DATA_SET' 2>&1 | head -40
pmc -u -i <IFACE> 'GET PARENT_DATA_SET' 2>&1 | head -40
pmc -u -i <IFACE> 'GET TIME_STATUS_NP' 2>&1 | head -60     # linuxptp 专有扩展 TLV（非 IEEE 1588 标准必需 TLV）：offsetFromMaster/meanPathDelay/gm 状态

# 3.4 硬件时钟 PHC 状态只读读取（只读 RTC/PHC 显示，不写时钟）
ethtool -T <IFACE> 2>/dev/null                              # 查网卡是否支持硬件时间戳（hardware-transmit/receive）、PHC index
phc_ctl <IFACE> get 2>/dev/null                             # 仅当安装了 linuxptp phc_ctl 时读取 PHC 当前时间
```

参数说明：`pmc` 查询结果形如 `sending: GET CURRENT_DATA_SET` 后接属性块；`stepsRemoved` 表示从当前端口到 Grandmaster 的跳数减一（越小越接近主钟；若同一域内出现跳数异常增大说明拓扑层级变深或路由变化）；`TIME_STATUS_NP` 中的 `offsetFromMaster` 单位为**纳秒**，`meanPathDelay` 同为 ns；`grandmasterIdentity` 是 8 字节 EUI-64 十六进制串。硬件时间戳不可用退回 `-S`（软件时间戳）时，微秒级精度会退化到几十至几百微秒抖动。

### 4. Windows W32Time 与事件日志（PowerShell，只读）

在 PowerShell 中运行（读取 System/Security 日志建议以管理员或 Event Log Readers 组成员身份运行）：

```powershell
# 4.1 本机 W32Time 状态与配置（只读注册表查询与配置查看，不加 /update）
w32tm /query /status
w32tm /query /configuration

# 4.2 检查组策略是否覆盖本地 NTP 配置（GPO 优先级高于本机服务配置；查策略项而非直接改注册表）
$regPaths = @(
  'HKLM:\SOFTWARE\Policies\Microsoft\Windows\TimeProvider',
  'HKLM:\SYSTEM\CurrentControlSet\Services\W32Time\Parameters',
  'HKLM:\SYSTEM\CurrentControlSet\Services\W32Time\Config'
)
foreach ($p in $regPaths) { if (Test-Path $p) { Write-Host "== $p"; Get-ItemProperty $p | Format-List } }

# 4.3 读取 Windows 时间服务事件（ID 37/38/50/129/134 等：时钟同步状态、源变化、偏差过大告警，具体语义按目标事件 XML 模板核对）
$start = (Get-Date).ToUniversalTime().AddHours(-24)
$evtFilter = @{ LogName = 'System'; ProviderName = 'Microsoft-Windows-Time-Service'; StartTime = $start }
Get-WinEvent -FilterHashtable $evtFilter -ErrorAction SilentlyContinue |
  Select-Object -First 50 TimeCreated, Id, LevelDisplayName, ProviderName,
    @{n='Message';e={ $_.Message -replace "`r?`n", ' ' }} | Format-List

# 4.4 内核系统时间被直接修改事件（Microsoft-Windows-Kernel-General Event ID 1 记录系统时间变更，字段 OldTime/NewTime 以模板核对）
Get-WinEvent -FilterHashtable @{ LogName = 'System'; ProviderName = 'Microsoft-Windows-Kernel-General'; Id = 1; StartTime = $start } -ErrorAction SilentlyContinue |
  Select-Object -First 30 TimeCreated, Id, Message | Format-List

# 4.5 Kerberos 认证/票据中的时钟偏差错误（Security 4769/4771 的 0x25 KRB_AP_ERR_SKEW，以及 Kerberos 操作日志）
$kerbFail = Get-WinEvent -FilterHashtable @{ LogName = 'Security'; Id = 4769,4771; StartTime = $start } -ErrorAction SilentlyContinue |
  Where-Object { $_.Properties[4].Value -eq '0x25' -or $_.Properties[4].Value -eq 37 -or $_.Message -match '0x25' }
$kerbFail | Select-Object -First 30 TimeCreated, Id,
  @{n='Account';e={ $_.Properties[0].Value }}, @{n='ClientAddr';e={ $_.Properties[6].Value }} | Format-Table -AutoSize
Get-WinEvent -LogName 'Microsoft-Windows-Security-Kerberos/Operational' -MaxEvents 20 -ErrorAction SilentlyContinue |
  Where-Object { $_.Id -eq 3 -and $_.Message -match '0x25' } | Select-Object TimeCreated, Id, Message | Format-List

# 4.6 时间配置相关进程创建（4688 需安全审计策略启用进程创建审核才产生）
Get-WinEvent -FilterHashtable @{ LogName = 'Security'; Id = 4688; StartTime = $start } -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match 'w32tm|tzutil|Set-Date|SetSystemTime' } |
  Select-Object -First 30 TimeCreated, Id,
    @{n='NewProcess';e={ $_.Properties[5].Value }},
    @{n='CommandLine';e={ $_.Properties[8].Value }},
    @{n='SubjectUser';e={ $_.Properties[1].Value }} | Format-List
```

字段说明（Windows Event Property 数组下标因操作系统版本/模板有差异，稳妥做法用 `EventData` XML 按字段名取值）：上面 `Properties[...]` 数组下标适用于常见 4769/4771/4688 模板，若输出错位或取到空值，改用 `([xml]$_.ToXml()).Event.EventData.Data` 按 `Name` 属性（`TargetUserName`、`IpAddress`、`FailureCode`、`NewProcessName`、`CommandLine`、`SubjectUserName`）提取，更稳健：

```powershell
Get-WinEvent -FilterHashtable @{ LogName = 'Security'; Id = 4769,4771; StartTime = (Get-Date).AddHours(-24) } -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match '0x25' } |
  ForEach-Object {
    $xml = ([xml]$_.ToXml()).Event.EventData.Data
    [pscustomobject]@{
      TimeCreated = $_.TimeCreated.ToUniversalTime()
      EventId     = $_.Id
      TargetUser  = ($xml | Where-Object Name -eq 'TargetUserName').'#text'
      IpAddress   = ($xml | Where-Object Name -eq 'IpAddress').'#text'
      FailureCode = ($xml | Where-Object Name -eq 'FailureCode').'#text'
    }
  } | Format-Table -AutoSize
```

### 5. Zeek `ntp.log` 与 chrony `tracking.log` 离线字段解析（只读本地文件）

Zeek `ntp.log` 为 TSV（默认以 Tab 分隔，首行 `#fields` 列出列名、`#separator` 定义分隔符、`#set_separator` 等元数据）；库内转换稿 [ntp.md](../网络检测工程/Zeek官方手册/阅读/logs/ntp.md) 给出了用 `jq` 统计 `id.orig_h`/`id.resp_h` 的方法，下面给出同样适配 TSV 的 Python 脚本，避免只依赖 JSON 格式。

```python
# ntp_baseline.py —— 离线读取 Zeek ntp.log（TSV 或 JSON Lines），汇总异常 Stratum 与非批准时间源
# 用法：python3 ntp_baseline.py <ZEKK_DIR或ntp.log路径> <NTP_SERVER_IP>（参数为示例，直接修改下方路径常量也可）
import json, sys, collections
from pathlib import Path

log_arg = sys.argv[1] if len(sys.argv) > 1 else "<ZEEK_DIR>/ntp.log"
approved_servers = {p for p in sys.argv[2:] if p}   # 批准时间源 IP 集合；留空则只统计不做白名单过滤
rows = []

def parse_tsv(text):
    header = None
    for raw in text.splitlines():
        if raw.startswith("#fields"):
            header = raw.rstrip("\n").split("\t")[1:]
        elif raw.startswith("#") or not raw.strip():
            continue
        elif header:
            cols = raw.rstrip("\n").split("\t")
            yield dict(zip(header, cols))

p = Path(log_arg)
if p.is_file() and p.suffix != ".gz":
    text = p.read_text(encoding="utf-8", errors="replace")
    stripped = text.lstrip()
    if stripped.startswith("{"):
        # Zeek JSON 格式：每行一个 JSON 对象
        it = (json.loads(l) for l in text.splitlines() if l.strip().startswith("{"))
    else:
        it = parse_tsv(text)
    for r in it:
        orig_h = (r.get("id") or {}).get("orig_h") if isinstance(r.get("id"), dict) else r.get("id.orig_h")
        resp_h = (r.get("id") or {}).get("resp_h") if isinstance(r.get("id"), dict) else r.get("id.resp_h")
        stratum = r.get("stratum")
        try:
            st = int(stratum) if str(stratum).isdigit() else None
        except ValueError:
            st = None
        # 服务端响应 mode 通常含 4（server）或 Zeek 解析枚举；ts 字段记录时间用于与 30 秒外乱序窗口对照
        rows.append((orig_h, resp_h, st, r.get("ref_id", ""), r.get("ts", "")))

# 汇总响应方（id.resp_h）中未在批准白名单内的 IP；Stratum 0 或 >15 单独统计
by_server = collections.Counter((r[1], r[2]) for r in rows if r[1])
unapproved = collections.Counter(r[1] for r in rows if r[1] and approved_servers and r[1] not in approved_servers)
stratum_bad = collections.Counter(r[1] for r in rows if r[1] and (r[2] is None or r[2] == 0 or r[2] > 15))
print("== Top (server_ip, stratum) ==")
for (ip, st), c in by_server.most_common(30):
    print(f"{ip}\tstratum={st}\tcount={c}")
if approved_servers:
    print("== Unapproved responders ==")
    for ip, c in unapproved.most_common(20):
        print(f"{ip}\tcount={c}")
print("== Stratum 0 / >15 / unknown responders ==")
for ip, c in stratum_bad.most_common(20):
    print(f"{ip}\tcount={c}")
```

参数说明：Zeek 的 `id.orig_h` 与 `id.resp_h` 由流发起方向固定（`orig_h` 发起连接/请求的一端，`resp_h` 应答端），若镜像丢包严重导致 Zeek 把单向响应误判成会话起点，统计 `(server_ip, stratum)` 时应把方向判断和 NTP `mode`（client=3 / server=4）一起核对，不能盲信 `resp_h` 一定是服务器。

chrony `tracking.log` 按表头列名提取脚本（离线只读）：

```bash
python3 - <<'EOF'
# 解析 chrony tracking.log：按首行 # 注释表头定位列名（列名随 chrony 版本核对）
path = '<LOG_PATH>'   # 如 /var/log/chrony/tracking.log
header = None
samples = []
with open(path, encoding='utf-8', errors='replace') as f:
    for line in f:
        s = line.strip()
        if s.startswith('#'):
            # 常见表头行形如 "# Date (UTC) Time  IP address ... Offset ..."：按实际文件查看 # 后第一个非注释词序列
            cols = s.lstrip('#').split()
            if 'IP' in cols or 'Offset' in cols:
                header = cols
            continue
        if header and s and not s.startswith('M'):
            parts = s.split()
            # 打印原始列片段供按表头对齐；Offset 数值通常在 IP 后固定偏移列，此处仅展示包含小数偏移的行尾字段
            samples.append(parts)
print("header tokens:", header)
for row in samples[-15:]:
    print(' '.join(row))
EOF
```

## 预期输出或字段样例

以下为合成值（文档网段、合成偏移量），非真实主机输出：

1. **chrony `tracking`（正常基线）**：
   ```text
   Reference ID    : C0000201 (192.0.2.1)
   Stratum         : 3
   Ref time (UTC)  : Thu Dec 24 03:10:00 2026
   System time     : 0.000012345 seconds slow of NTP time
   Last offset     : -0.000015230 seconds
   RMS offset      : 0.000042100 seconds
   Frequency       : 12.345 ppm fast
   Residual freq   : +0.012 ppm
   Skew            : 0.234 ppm
   Root delay      : 0.005120 seconds
   Root dispersion : 0.001230 seconds
   Update interval : 64.2 seconds
   Leap status     : Normal
   ```
   判读要点：`System time` 仅约 12 微秒、`Leap status: Normal`、`Stratum: 3` 为健康状态；若 `Reference ID` 从白名单 `C0000201 (192.0.2.1)` 突然变为一个陌生公网/非内网地址，且 `Last offset` 跳变为 `-0.85 seconds`（850ms）或更大，需同时告警“时间源切换”和“大偏移”。

2. **chrony `sources -v` 关键列（合成）**：`^* 192.0.2.1  3  6  377  14   +12us[ +15us] +/-   23ms`（`M` 列 `^*` 表示服务器且为当前选定源，`S` 列 Stratum 3，`Poll` 列 6 表示 2^6=64 秒轮询间隔，`Reach` 377（八进制全 1）表示可达，`LastRx` 14 秒前收到，`Offset` `+12us` 与方括号内误差修正后估计值 `[+15us]`）。对比源 `^? 203.0.113.99 ... Reach 0`：`Reach 0` 且 `M` 为 `?` 表示源不可达；若同时主源 `*` 掉出，可能切到未认证低优先级源。

3. **chrony `authdata`（NTS 合成）**：表格行形如 `<源 IP> NTS ... NTS-KE ... Keys ...`（字段含源名称/IP、认证模式 `NTS`、密钥数量/最近使用 cookie 或 NTS-KE 结果状态列，按 chrony 版本表头核对）；若无 NTS 则 `Mode` 列显示 `S`/`Symmetric`（对称密钥）或 `N`/`None`（无认证，高安全基线告警对象）。

4. **Windows `w32tm /query /status`（合成）**：
   ```text
   Leap Indicator: 0(no warning)
   Stratum: 4 (secondary reference - syncd by (S)NTP)
   Precision: -23 (119.209ns per tick)
   Root Delay: 0.0041250s
   Root Dispersion: 0.0218000s
   ReferenceId: 0xC0000205 (source IP:  192.0.2.5)
   Last Successful Sync Time: 2026/12/24 03:08:30
   Source: 192.0.2.5
   Poll Interval: 10 (1024s)
   ```
   异常对照：`Source: Local CMOS Clock` 且 `Last Successful Sync Time` 长时间未更新或报 `unspecified`；`Leap Indicator: 3(last minute has 0 seconds ... unsynchronized)`。

5. **PTP `ptp4l` 与 `pmc`（合成）**：
   - 日志：`ptp4l[110234.512]: master offset 345 s2 freq -2104 path delay 542100`（残余偏移 345 ns，s2 锁定稳态，正常微秒级基线）；异常对照：`master offset 25000000 s1 freq ...`（25 ms 偏移且状态为 `s1` 跳变伺服，或 `s0` 反复未锁定）。
   - `pmc 'GET TIME_STATUS_NP'` 返回片段（linuxptp 扩展字段）：`gmPresent true`、`gmIdentity <GM_EUI64>`、`grandmasterClockClass 6`（clockClass 6 表示锁定到可追溯到 UTC 的一级参考源；数值越大代表时间质量降级，如 187/13 等按 IEEE 1588 clockClass 定义核对）、`gmUtcOffset 37`（TAI-UTC 偏移，若手工硬写成 0 或 17/34 旧值，会出现整秒级（如 20 秒）固定偏差——**整秒偏差但微秒以下 offset 很小是 UTC/TAI offset 配置错误的典型特征**）、`stepsRemoved 2`、`offsetFromMaster 412`、`meanPathDelay 198755`（ns）。

6. **Kerberos `0x25` 字段样例（合成）**：Security 4771 失败审核，`Account: user01@<DOMAIN>`，`Failure Code: 0x25`，`Status: 0x25`（正文同时含 `KRB_AP_ERR_SKEW`），`Client Address: ::ffff:192.0.2.50`；Linux KDC/客户端 krb5 日志正文出现 `Clock skew too great`。

## 失败或空结果判据

| 现象 | 可能原因与排查顺序 | 不能得出的结论 |
| --- | --- | --- |
| `chronyc` 报 `506 Cannot talk to daemon` | chronyd 未运行；本机 cmdmon socket `/var/run/chrony/chronyd.sock` 权限或 `chronyc` 远端连接被 ACL 拒绝（用 `chronyc -m` 本机模式/检查 socket 文件存在性，只读排查） | 不等于时间未同步（可能运行的是 ntpd 或 systemd-timesyncd），先看 `timedatectl status` |
| `tracking` 的 `Leap status: Not synchronised`，`Stratum: 0`（或未启动前 `Stratum` 显示 0/10 视初始 local stratum） | 所有源不可达（防火墙丢 UDP/123 出站或回程）、源认证失败（`key` 密码不一致或 NTS 证书链校验失败）、源自身 `stratum 16` 未同步 | 不能当作同步正常；必须查 `journalctl -u chronyd` 中的 `Selected source` / `Can't synchronise` / NTS 证书错误 |
| `chronyc sources` 显示正常但应用仍报证书时间无效/Kerberos 错误 | ① 应用所在容器有自己挂载的 `/etc/localtime` 但时钟共享宿主机，宿主机有偏差；② 虚拟机同时运行 Hyper-V/VMTools 宿主机时间同步与 guest chrony 互相拉锯导致偏移振荡；③ 时区配置错误（显示时间差整数小时但 epoch 秒一致——**Kerberos 与 TLS 校验看 epoch 秒不看时区，时区错不会导致 Kerberos 0x25**，先用 `date +%s` 与参考源 epoch 秒直接对比排除时区错觉） | 不能仅凭 `chronyc` 显示 `Normal` 排除应用容器视角时间异常或时区误解 |
| `ausearch` 查时间变更为空 | auditd 未运行；未预置 `clock_settime`/`adjtimex` 审计规则；`augenrules` 规则未加载进内核；或修改通过 `date` 命令但最终走了被允许的 syscall 却因规则过滤了 UID 被筛掉 | 空结果不等于无人改时间，交叉核对 `journalctl` 中 chronyd 的 `System clock wrong by ...` / `step` 记录与 `Kernel-General Event 1`（Windows） |
| Windows `Get-WinEvent` 读 Security 返回 `No events were found` 或拒绝访问 | 非管理员/无 Event Log Readers 权限；安全日志已满覆盖（默认大小限制）；或审计策略未开启“审核进程创建”/“审核 Kerberos 服务票证操作”（失败） | `4769` 失败为 0 可能是审计策略没开“Failure”审核（只审了 Success），先 `auditpol /get /subcategory:"Kerberos Service Ticket Operations"`（只读）核对 |
| PTP `pmc` 超时无响应 | 网口不支持或不转发 PTP General 组播（中间交换机未配置 PTP/透明时钟转发，组播被 IGMP snooping 截断）、`ptp4l` 未运行、或防火墙拦截 UDP/320 | 不等于时钟未同步；改查 `journalctl -u ptp4l` 伺服行是否有稳定 `master offset` 更新 |
| Zeek `ntp.log` 为空 | 流量未经过 Zeek 监听口、NTP 走了非标准端口（Zeek NTP analyzer 默认识别 123 端口）、或 Zeek NTP 日志在本地策略中关闭；**若内网使用 NTS，注意 NTS-KE 走 TCP/4460 不会写入 UDP `ntp.log`** | 不能用 `ntp.log` 空断言“主机未同步”，也不能在 NTS 场景下要求从 `ntp.log` 拿到 `stratum`（外层扩展字段中的 `stratum` 位置与明文 NTP 固定头位置不同——明文头仍含部分非加密头字段但解析支持依 Zeek NTS 实现版本而定，写卡时核对） |

## 对应事件与日志字段

### 1. 事件映射表（`<EVENT_ID>` 映射值与字段）

日志路径占位：`<LOG_PATH>`（本地日志文件如 `/var/log/chrony/tracking.log`、`/var/log/syslog` 或导出归档）、`<SYSLOG_PATH>`（集中 Syslog 归档）、`<ZEEK_DIR>/ntp.log`；Windows 事件用通道名 + 十进制 `<EVENT_ID>`。

| 平台 / 数据源 | `<EVENT_ID>`（事件标识） | 关键字段 | 检测规则方向 | 误报与调优 |
| --- | --- | --- | --- | --- |
| Linux chronyd（journald / `<SYSLOG_PATH>` 中 `chronyd[pid]`） | Syslog tag `chronyd`（非数字事件 ID）：关键文本如 `Selected source`（选源变化）、`Can't synchronise` / `Not synchronised`、`System clock wrong by`（跳变阈值触发）/`System clock was stepped by`（跳变记录）、`Source ... unreachable`、NTS/TLS 错误 | `timestamp`、`pid`、`message`、源 IP（消息中解析出的 `<NTP_SOURCE_IP>`）、偏移量（秒）、动作（step/slew） | ① 非维护窗口出现 `System clock ... stepped`（时钟跳变）且幅度超过阈值（如 `> 0.5 s`，排除首次启动 `makestep` 窗口）；② `Selected source` 切换到非白名单源或短时间内反复切换参考源；③ `Can't synchronise` 持续 `> 15` 分钟；④ 同一内网网段多台主机在同一分钟出现同向 `System clock wrong`（**共同上游 NTP 源异常或攻击者时间源诱导**，强证据） | 主机刚开机 `makestep` 允许阈值（如 1.0s 内或前 3 次更新）内跳变属正常快速收敛；闰秒调整（`Insert second`/`leap second`）与 leap smear 窗口；虚拟机宿主机迁移（vMotion）引起的瞬时 offset 抖动 |
| Linux auditd（`<SYSLOG_PATH>` 中 `audit` 或 `ausearch` 导出） | `type=SYSCALL`，字段 `syscall=clock_settime` / `adjtimex` / `settimeofday`（`key="time-change"` 自定义 key）、`<EVENT_ID>` 对应 `SYSCALL` 记录类型 | `syscall`、`comm`（调用进程名）、`exe`（可执行文件路径）、`pid`/`ppid`、`auid`（登录会话用户 ID，`4294967295`/`-1` 表示守护进程无登录用户）、`uid`、`key`、`arch` | ① 修改系统时间的 `exe` 不在批准白名单（正常名单：`/usr/sbin/chronyd`、`/usr/sbin/ntpd`（若启用）、`systemd-timesyncd`、授权虚拟化时间同步代理 `vmtoolsd`/`hyperv` 进程路径按现场核对）——如交互 shell `/bin/bash`、Python/Perl 脚本、临时路径 ELF 直接调 `clock_settime`；② 非管理员登录会话（`auid` 对应普通业务账号）触发时间修改；③ 时间变更发生在 TACACS/sudo 之外的提权上下文 | 运维手动 `date -s` 紧急校时（伴随 `auid` 对应实名运维账号且可关联变更单）；备份/容器工具调整（注意容器内 `CAP_SYS_TIME` 若未隔离可改宿主机时钟——容器内时间调整若修改宿主 CLOCK_REALTIME 应告警） |
| Windows System 日志 `Microsoft-Windows-Time-Service` | 常见候选 `<EVENT_ID>`：`37`、`38`、`50`、`129`、`134` 等（不同 Windows 版本 ID 含义有调整，**写规则前用 `Get-WinEvent` 取一条样本核对 Message 模板**，常见语义：时间源变化/同步失败/偏差过大） | `TimeCreated`、`Id`、`Message` 中的源地址（IP/DNS 名）、偏差值（秒）、偏移说明 | ① 反复出现时间同步失败或“偏差过大无法校正”告警；② `Source` 变为非批准 NTP 源（非域控、非 `<NTP_SOURCE_IP>`）；③ W32Time 源设置为 `Local CMOS Clock` 且非独立单机预期配置 | 域成员机默认向域控（NT5DS）同步属正常设计，不应强制要求它连公网 NTP；跨林信任或非域独立服务器时间源规划不同，按计算机角色分组建基线 |
| Windows System `Kernel-General` | `<EVENT_ID>` = `1`（系统时间更改记录，`EventData` 含 `OldTime`/`NewTime` 字段，字段名以 XML 模板核对） | `TimeCreated`（事件发生时的本机时间）、`OldTime`、`NewTime`、前后差值（用 XML 的 `SystemTime` UTC 与字段交叉核对） | 非授权时间跳变：对比 `NewTime - OldTime` 绝对差超过阈值（如 `> 10s`），且同时间段没有 `Time-Service` 正常 slew/step 解释；结合 Security 4688 查找谁启动了改时命令 | 管理员手动在控制面板/Settings 改时间、首次初始化系统时间、闰秒；Hyper-V 集成服务时间同步修正（若禁用域内 NTP 由宿主机同步属虚拟化设计，记录 VM 平台策略） |
| Windows Security / Kerberos | `Security` `<EVENT_ID>` = `4769`（Kerberos Service Ticket TGS 操作失败）、`4771`（AS-REQ 预认证失败）；`FailureCode` / `Status` = **`0x25`**（十进制 `37`，`KRB_AP_ERR_SKEW`）；`Microsoft-Windows-Security-Kerberos/Operational` 常见 `<EVENT_ID>` = `3`（Kerberos 错误，含 `Error Code` 字段，按模板核对） | `TargetUserName` / `Account Name`、`IpAddress`（格式可能带 `::ffff:` IPv6 映射前缀，归一化提取 IPv4）、`FailureCode`、`ErrorCode`、KDC 地址 | 同一源 IP（`IpAddress`）或同一账号在短时间内出现 `0x25` 失败，且该主机时间基线同时显示偏移——**确认时间偏移已经影响认证**；若多台客户端同时对某台 KDC 报 `0x25`，优先怀疑 KDC 本身时钟漂移或共同 NTP 源异常，而非逐台客户端故障 | 笔记本休眠唤醒刚开机尚未完成 NTP 同步就立刻做域认证产生零星 0x25（唤醒后 5–10 分钟内自愈为常见现象，可按唤醒事件关联抑制 10 分钟） |
| Windows 进程创建 `Security` | `<EVENT_ID>` = `4688`（需开启进程创建审核且建议开启命令行审计） | `NewProcessName`、`CommandLine`、`SubjectUserName`、`CreatorProcessName` | 非白名单账号执行 `w32tm /config`、`w32tm /resync` 加 `/manualpeerlist`（改源）、`tzutil /s`（改时区）、PowerShell `Set-Date` | 域组策略刷新或 SCCM/自动化运维脚本统一校时配置；合法运维变更工单窗口 |
| Zeek `ntp.log`（`<ZEEK_DIR>/ntp.log`，TSV 或 JSON） | Zeek `NTP::LOG`（网络事件无 Windows 事件 ID；`<EVENT_ID>` 映射为日志类型名 `ntp.log` 或 Suricata `app-layer` 协议事件 `ntp`） | `ts`、`uid`、`id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p`、`version`、`mode`、`stratum`、`poll`、`precision`、`root_delay`、`root_disp`、`ref_id`、`orig_ts`、`rx_ts`、`tx_ts`（字段释义按 Zeek 当前版本 `NTP::Info` 核对） | ① 内网主机 `id.orig_h` 向批准 `<NTP_SERVER_IP>` 以外地址发送 NTP 请求（`mode=3` 或目的端口 123）——流氓 NTP 服务器或配置漂移；② 观测到非预期源 `id.resp_h` 发来的 NTP 响应（`mode=4`），且对应客户端处于关键服务器网段；③ 响应 `stratum` 为 `0`（KoD 包）频率异常高或 `stratum > 15`；④ `root_delay` / `root_disp` 异常大（上游链路质量恶化导致同步精度下降） | 网络设备/打印机/IoT 硬编码公网 NTP（如公有云时间服务器）与内网强制 NTP 基线不符，属资产侧治理整改项而非一律当入侵；KoD 可能是上游因客户端轮询过快主动限速（poll 过快） |
| PTP 主机/网络（`ptp4l`/`phc2sys` journald 与 `pmc` 快照） | Syslog tag `ptp4l` / `phc2sys`（文本日志）；PTP 被动解析 EtherType `0x88F7` 或 UDP 319/320 `Announce`/`Sync` | `master offset`（ns）、`state`（s0/s1/s2）、`freq`（ppb）、`path delay`（ns）；`pmc` 的 `grandmasterIdentity`、`clockClass`、`clockAccuracy`、`currentUtcOffset`、`stepsRemoved`、`offsetFromMaster` | ① `grandmasterIdentity` 或 `gmIdentity` 从已批准 GM EUI-64 变成陌生值（私接 Grandmaster 或 BMCA 优先级配置被篡改抢主钟——PTP 无认证时任何更低 priority1 或更优 clockClass 的 Announce 都可能抢走主钟身份）；② `offsetFromMaster` 绝对值超阈值或 `s2 -> s0` 伺服失锁；③ `stepsRemoved` 跳变异常（拓扑层级改变）；④ `currentUtcOffset` 偏离当前已知 TAI-UTC 常数（闰秒窗口外出现突变） | GM 计划内主备切换（两台 GM EUI-64 均应在白名单内，切换窗口偏移应仍在容限内）；网络电信级边界时钟/透明时钟 P2P 与普通组播 PTP 配置混用时 BMCA 域隔离（核对 `domainNumber` 一致） |

### 2. Sigma 规则示例与 KQL

规则 1：Linux 非白名单进程直接修改系统时钟（基于 auditd `SYSCALL` 事件映射到字段的日志管道；`product: linux` 下字段名按 SIEM 转换管道核对）

```yaml
title: System Clock Modification by Non-Standard Process
id: 3b8f52c1-7d4a-4e6b-9c10-5f6a7b8c9d20
status: experimental
description: Detects clock_settime/adjtimex/settimeofday syscalls executed by binaries outside approved time synchronization daemons, based on pre-deployed auditd time-change rules.
logsource:
    product: linux
    service: auditd
detection:
    sel_time_syscall:
        syscall:
            - 'clock_settime'
            - 'adjtimex'
            - 'settimeofday'
    filter_approved_exe:
        exe:
            - '/usr/sbin/chronyd'
            - '/usr/sbin/ntpd'
            - '/lib/systemd/systemd-timesyncd'
            - '/usr/sbin/vmtoolsd'
            # 现场按发行版路径补充实际时间同步守护进程（用 readlink -f /proc/<PID>/exe 核实安装路径）
    condition: sel_time_syscall and not filter_approved_exe
falsepositives:
    - 管理员手动用 date 命令在维护窗口紧急修正时间
    - 其他发行版/自定义编译路径的时间守护进程不在 filter 列表中（先用 auditd 历史一周数据建 exe 基线白名单再上告警）
level: high
tags:
    - attack.defense_evasion
```

规则 2：PTP 参考 Grandmaster 身份突变（适用于解析 `pmc` 周期采集或 PTP `Announce` 摘要的指标日志，字段 `gmIdentity` 为采集器解析字段名，按管道核对）：

```yaml
title: PTP Grandmaster Clock Identity Changed Unexpectedly
id: 9f1e4b7a-2c6d-4a8e-b301-6c7d8e9f0a11
status: experimental
description: Detects PTP time source grandmaster identity deviating from approved set on monitored interfaces.
logsource:
    category: application   # 部署时映射到 PTP 指标/日志采集管道
detection:
    sel_gm_change:
        event_type: ptp_gm_observed   # 自定义指标事件类型名，按采集器字段替换
    filter_approved_gm:
        gmIdentity:
            - '<APPROVED_GM_EUI64_1>'  # 替换为批准 GM 的 16 位十六进制 EUI-64，如 '001122fffe334455'
            - '<APPROVED_GM_EUI64_2>'
    condition: sel_gm_change and not filter_approved_gm
falsepositives:
    - 规划内 Grandmaster 主备切换但新 GM 的 EUI-64 未录入基线表（应把主备两台 GM 都放入白名单）
level: high
tags:
    - attack.network
```

KQL（Windows Security 中检测同一客户端 IP 短时多次 `0x25` Kerberos 时钟偏差错误，表 `SecurityEvent` 字段按 Sentinel/Log Analytics 实际字段名核对）：

```kusto
SecurityEvent
| where TimeGenerated > ago(30m)
| where EventID in (4769, 4771)
| extend FailureCode = tostring(column_ifexists('FailureCode', ''))
| extend IpAddress   = tostring(column_ifexists('IpAddress', ''))
| where FailureCode =~ '0x25' or FailureCode == '37'
| extend clean_ip = replace_regex(IpAddress, @'^::ffff:', '')
| summarize fail_count = count(), accounts = make_set(tostring(column_ifexists('TargetUserName', ''))) by clean_ip, Computer
| where fail_count >= 5
| order by fail_count desc
```

时间线交叉核对方法（取证与误报甄别通用步骤）：
1. 当某主机怀疑时间被人为拨动时，**先看本机内部“时间记录器时间戳（采集端/服务器 UTC 时间）”与“日志正文里报告的本机时间”的差值**：例如远端日志服务器 `TimeGenerated`（服务器收到时刻）为 `03:00:10Z`，而客户端本地日志正文时间戳显示 `02:40:10`，两者相差约 20 分钟，说明偏移发生在客户端本机而非平台管道延迟（UDP 网络延迟达到 20 分钟极罕见）。
2. 对齐三类下游事件窗口：Kerberos `0x25` 首次出现时间、TLS/OCSP 证书有效期报错时间、以及本机时钟 step 事件时间。若时间先跳变、随后几十秒内集中爆发 `0x25` 和证书 `notBefore/notAfter` 错误，方向为“时钟偏移是因，认证/TLS 报错是果”；若 Kerberos 报错早于时钟跳变，应反查认证服务配置或证书问题。

## 来源与许可

- 来源：IETF RFC 5905（Network Time Protocol Version 4: Protocol and Algorithms Specification，https://www.rfc-editor.org/rfc/rfc5905.html ），库内归档 [RFC5905.html](../网络基础设施攻击面/NTP时间同步/上游原文/文档/RFC5905.html)（报头字段 LI/VN/Mode/Stratum/RefID 与四时间戳）；许可 IETF Trust 文档版权条款；取得时间 2026-12-24。
- 来源：IETF RFC 8915（Network Time Security for the Network Time Protocol，https://www.rfc-editor.org/rfc/rfc8915.html ），NTS-KE TCP/4460、AEAD 算法协商、cookies 与 NTS 认证/加密扩展字段说明（本文按协议规范转述，未本地归档该 RFC HTML）；许可 IETF Trust 文档版权条款；取得时间 2026-12-24。
- 来源：chrony 固定提交 `484d5c507665f6f69fe7892431328c47bcc2315a`（https://github.com/mlichvar/chrony ），库内 [conf.c](../网络基础设施攻击面/NTP时间同步/上游原文/chrony/conf.c)、[ntp_auth.c](../网络基础设施攻击面/NTP时间同步/上游原文/chrony/ntp_auth.c)、[ntp_core.c](../网络基础设施攻击面/NTP时间同步/上游原文/chrony/ntp_core.c)、[chrony.conf.example3](../网络基础设施攻击面/NTP时间同步/上游原文/chrony/examples/chrony.conf.example3)；许可 GPLv2（[COPYING](../网络基础设施攻击面/NTP时间同步/上游原文/chrony/COPYING)），独立归档不并入自写 MIT 内容；配置解析与认证模式匹配（`NAU_CheckResponseAuth`）对照上述文件，取得时间 2026-12-24。chrony `chronyc`/`chrony.conf(5)` 手册入口 https://chrony.tuxfamily.org/doc/4.6/chronyc.html （版本以本机 `man chronyc` 输出为准）。
- 来源：linuxptp 官方项目与文档（https://linuxptp.org/ 或 https://github.com/richardcochran/linuxptp ，`pmc(8)`、`ptp4l(8)`、`phc2sys(8)` 手册）；IEEE Std 1588-2019（PTPv2.1 标准文本版权归 IEEE，https://standards.ieee.org/ ，本文仅按公开字段与常数语义描述 BMCA、clockQuality、TAI/UTC offset 与消息端口，未复制标准原文）。取得时间：2026-12-24。
- 来源：Zeek 官方手册 `ntp.log` 阅读转换稿，库内 [ntp.md](../网络检测工程/Zeek官方手册/阅读/logs/ntp.md)（原始文件 [logs/ntp.rst](../网络检测工程/Zeek官方手册/上游原文/logs/ntp.rst)，上游提交 `a30a11fb6da620d61a8722d57a7f4ae8a73566f8`），The Zeek Project 版权与许可 **CC BY 4.0**（[LICENSE](../网络检测工程/Zeek官方手册/上游原文/LICENSE)）；本卡引用了其字段结构说明与基于 `id.orig_h`/`id.resp_h` 识别 NTP 客户端/服务器的统计思路（属 CC BY 4.0 允许的注明出处使用），取得了对应许可的说明页链接见该目录说明。取得时间 2026-12-24（上游文档转换稿原取得时间 2026-12-20）。
- 来源：Microsoft Learn Windows Time Service（W32Time）与 Windows Security Auditing / Kerberos 错误码（`0x25` = KRB_AP_ERR_SKEW）文档（https://learn.microsoft.com/ ），版权归 Microsoft Corporation，许可按 Microsoft Learn 各页版权条款（通常 CC BY 4.0 文本许可，引用代码/命令示例遵守 Microsoft 使用条款）；MIT Kerberos `clockskew` 说明 https://web.mit.edu/kerberos/krb5-latest/doc/ （MIT 许可说明按文档页声明）。取得时间：2026-12-24。
- 适用条件：仅用于已授权主机、网络设备与 SIEM/Zeek 日志的只读检查；不在非授权网络发送 NTP/PTP 探测或伪造时间报文，不运行 `chronyc makestep`、`w32tm /config` 等写命令。相邻阅读：[NTP 与 DNS 邮件欺骗检测](NTP与DNS邮件欺骗检测.md)、[网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。
- 本卡自写脚本、规则与正文为项目原创补写，许可 MIT。示例 IP、偏移量、MAC/EUI 均为占位符或合成值。

## 证据状态

证据状态：文档核对
