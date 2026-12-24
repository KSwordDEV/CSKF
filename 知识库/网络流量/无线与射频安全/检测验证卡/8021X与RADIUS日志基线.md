# 802.1X 与 RADIUS 日志基线检测卡（EAP 类型、RADIUS 报文与 PMF/OWE）

适用系统与版本：企业 Wi-Fi/有线 802.1X 网络中的 AP/无线控制器（NAS）、FreeRADIUS 3.2.x（库内参考 3.2.9）、Windows NPS（Server 2016–2025 文档口径）与 RadSec（TCP/2083）；日志分析主机 Linux（bash、`journalctl`、grep/awk/sort、openssl、`tshark` 4.x、`jq`）与 Windows PowerShell 5.1/7.x（`Get-WinEvent`） ｜ 权限与前提：读取 RADIUS/NPS 认证日志需对应系统管理员或日志组权限（如 Linux `systemd-journal` 组或 FreeRADIUS 日志目录读取权）；抓包仅限授权网络或离线 pcap；严禁用本卡命令伪造 RADIUS 服务器、发起认证字典攻击或修改生产 FreeRADIUS/NPS 配置 ｜ 完整命令：见下文「完整命令」 ｜ 预期输出或字段样例：见下文「预期输出或字段样例」 ｜ 失败或空结果判据：见下文「失败或空结果判据」 ｜ 对应事件与日志字段：见下文「对应事件与日志字段」 ｜ 来源与许可：见文末「来源与许可」 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-042`，补 B-RF-04 在 RADIUS/EAP 侧的字段空白。协议时序与报文字段机制见 [8021X_EAP_EAPOL与RADIUS](../机制长文/8021X_EAP_EAPOL与RADIUS.md)，PMF/OWE 位与握手见 [OWE与PMF80211w](../机制长文/OWE与PMF80211w.md)，完整 FreeRADIUS/hostapd 配置拆解见 [hostapd_FreeRADIUS企业认证配置](../代码卡/hostapd_FreeRADIUS企业认证配置.md)，Rogue AP 侧射频映射见 [RogueAP与WIDS告警映射](../检测映射/RogueAP与WIDS告警映射.md)。

## 适用系统与版本

- RADIUS 基础与扩展标准：RFC 2865（RADIUS 认证，UDP 1812）、RFC 2866（计费，UDP 1813）、RFC 3579（RADIUS 中的 EAP：属性 Type 79 `EAP-Message` 与 Type 80 `Message-Authenticator`）、RFC 2868/2869 隧道与 NAS 属性（常用 `Tunnel-Private-Group-Id` Type 81 下发 VLAN）、RFC 6614（RADIUS/TLS RadSec，默认 TCP 2083）。以上 RFC 原文均已在库内 [机制长文](../机制长文/8021X_EAP_EAPOL与RADIUS.md) 归档核对。
- RADIUS 报文 Code（RFC 2865 §3 已核对值）：
  - `1` = Access-Request（接入请求，客户端/终端身份与凭据请求，经 NAS 转发至 RADIUS 服务器）
  - `2` = Access-Accept（认证通过并返回授权属性，如 VLAN `Tunnel-Private-Group-Id`、会话超时等）
  - `3` = Access-Reject（认证拒绝，应配合服务器侧拒绝原因定位）
  - `11` = Access-Challenge（挑战/继续 EAP 交换，EAP 协商过程中常见，本身不是失败）
  - `4` = Accounting-Request / `5` = Accounting-Response（计费与在线时长/上下线记录，UDP 1813；`Acct-Status-Type` 属性区分 Start=1、Stop=2、Interim-Update=3 等）
- 核心 RADIUS 属性（Type 编号固定，日志字段名在不同导出格式下略有差异）：

| 属性名 | Type | 含义与基线核对点 |
| --- | --- | --- |
| `User-Name` | 1 | 用户标识/NAI（如 `<USER>@<DOMAIN>`）。内部隧道方法（如 TTLS/PEAP）外层常是匿名身份（`anonymous`），内层真实用户名只在 EAP 解密后的服务器日志可见 |
| `NAS-IP-Address` | 4 | 接入设备（AP/AC/交换机）的 IP 地址；和 `NAS-Identifier`（Type 32）一起核对请求是否来自台账内合法 NAS（`NAS-IP-Address` 报文内自报，与 UDP 源 IP 可能因 NAT/接口不同而不同） |
| `NAS-Port` / `NAS-Port-Type` | 5 / 61 | NAS 物理/逻辑端口与端口类型（`NAS-Port-Type` 为 19 常表示 Wireless IEEE 802.11，15 常表示 Ethernet；端口类型枚举以 RFC 2865/2869 核对） |
| `Called-Station-Id` | 30 | 通常携带被连 AP 的 BSSID 或 BSSID+SSID 格式（`BSSID:SSID`，不同厂商格式不同，写卡时核对） |
| `Calling-Station-Id` | 31 | 发起认证终端的 MAC（通常 AA:BB:CC:DD:EE:FF 或连字符格式），用于关联终端台账与漫游轨迹；注意客户端随机 MAC（私有地址）会使同一终端 MAC 变化 |
| `Service-Type` | 6 | 服务类型（Framed-User / Login-User 等） |
| `Acct-Status-Type` | 40 | 计费包类型（Start=1 / Stop=2 / Interim-Update=3 等），用于把 RADIUS 认证日志与实际上线时长、分配 IP（`Framed-IP-Address` Type 8，ACCT 包更常见）关联 |
| `EAP-Message` | 79 | 封装的完整 EAP 报文（可拆成多个 Type 79 属性，每段最大 253 字节；判读 EAP Type 码：EAP-TLS = `13`（0x0D）、EAP-TTLS = `21`、PEAP = `25`、TEAP = `55`，数值按 RFC 及 IANA EAP Type 分配核对） |
| `Message-Authenticator` | 80 | HMAC-MD5 完整性校验值（固定 16 字节属性值，属性总长 Length=18）。RFC 3579 §3.2 要求：**任何携带 `EAP-Message` 的 Access-Request/Accept/Reject/Challenge 报文都必须携带 `Message-Authenticator`**；服务器端校验失败时**静默丢弃**（在日志上表现为请求突然消失或 `client ... no Message-Authenticator` 丢弃提示，而不是正常 Access-Reject） |
| `Tunnel-Private-Group-Id` | 81 | 动态 VLAN 分配属性：Access-Accept 返回该属性为授权 VLAN ID/名（配合 `Tunnel-Type` Type 64 = VLAN 值 13 与 `Tunnel-Medium-Type` Type 65 = IEEE-802 值 6 判断是否为有效 VLAN 下发，RFC 2868 口径） |

- PMF 与 OWE 基线（无线侧对照）：
  - PMF（802.11w）在 RSN Capabilities 中用 MFPC（Management Frame Protection Capable，位 7）与 MFPR（Required，位 6）表示；企业强制 PMF 基线对应 hostapd `ieee80211w=2`（`wpa_key_mgmt` 常用 `WPA-EAP` 或 WPA3-Enterprise 的 `WPA-EAP-SHA256`），抓包侧 `wlan.rsn.capabilities.mfpc == 1 && wlan.rsn.capabilities.mfpr == 1`。
  - OWE（Enhanced Open，RFC 8110）的 AKM 套件选择器为 `00-0F-AC:18`（十进制 `18`），关联时必须携带 Diffie-Hellman Parameter 元素（Element ID 255 扩展元素，扩展号 `wlan.ext_tag.number == 32`）；OWE **只加密不认证身份**，OWE 成功不等于完成 802.1X 认证，OWE Transition Mode 下开放 BSS 与 OWE BSS 配对广播属设计行为而非降级攻击。

## 权限与前提

- Linux FreeRADIUS 日志位置因发行版与打包方式而异（常见 `/var/log/freeradius/radius.log`、`/var/log/radius/radius.log`，或 systemd `journalctl -u freeradius`/`freeradius.service`，个别发行版单元名为 `radiusd`）；**先只读探测实际日志位置**，不修改 FreeRADIUS 配置去「为了核对而临时开 debug」（`freeradius -X` 调试模式会在控制台输出内层认证细节，存在泄露敏感信息风险且干扰现有运行实例，**不要在生产运行实例上直接跑 `freeradius -X`**）。
- `freeradius -XC -d <RADB_DIR>` 是只读配置语法检查（`-C` 配置检查、`-X` 详细输出配合用于测试模式——**以 `freeradius --help` 本机参数说明核对**：库内 [配置卡](../代码卡/hostapd_FreeRADIUS企业认证配置.md) 核对的是 `freeradius -XC -d <RADB_DIR>` 用于离线配置目录 `<RADB_DIR>` 的语法检查，输出 `Configuration appears to be OK` 并退出 0；不要在正承载业务的生产实例运行目录上做可能改变状态的操作，只在复制的配置目录副本上执行）。
- 占位符：`<RADIUS_LOG_FILE>`（FreeRADIUS 文本日志副本路径）、`<LOG_PATH>`（通用日志路径占位符）、`<RADB_DIR>`（FreeRADIUS 配置目录副本路径）、`<PCAP_FILE>`、`<SERVER_CERT>`、`<CA_CERT>`、`<EVTX_FILE>`（Windows NPS Security 日志导出副本）、`<RADIUS_HOST>`、`<START_TIME>`/`<END_TIME>`（日志检索起止时间）、`<SHARED_SECRET>`（共享密钥占位说明，不在任何命令行里明文填写）、`<EVENT_ID>`。示例 IP 仅用 RFC 5737 文档网段。

## 完整命令

### 1. Linux FreeRADIUS 与系统日志只读检索

```bash
# 1) 定位实际日志位置（只读检查文件是否存在与 journald 单元名；2>/dev/null 屏蔽无权限目录报错）
ls -l /var/log/freeradius/radius.log /var/log/radius/radius.log 2>/dev/null
systemctl list-unit-files 2>/dev/null | grep -Ei 'freeradius|radiusd'

# 2) 用 journalctl 按时间窗只读查询 FreeRADIUS 服务日志（--no-pager 不进入交互分页器）
journalctl -u freeradius --since "<START_TIME>" --until "<END_TIME>" --no-pager 2>/dev/null | tail -n 80

# 3) 从已导出的 FreeRADIUS 文本日志中提取成功与失败认证行并统计原因关键词
#    FreeRADIUS 默认文本日志常见形态包含 "Login OK" 或 "Login incorrect" / "Auth: Login"（具体字符串随版本与策略模块定制）
grep -Ei 'Login OK|Login incorrect|Access-Reject|reject|Message-Authenticator|dropping' '<RADIUS_LOG_FILE>' \
  | awk '{print $5, $6, $7}' | sort | uniq -c | sort -nr | head -n 30

# 4) 统计失败最多的 Calling-Station-Id / 用户名模式（FreeRADIUS 日志括号内通常形如 [user] (from client <NAS_SHORTNAME> ...)）
#    先打印前 5 条原始行核对格式，确认列位后再用 awk 提取，避免盲取列号
head -n 5 '<RADIUS_LOG_FILE>'
grep -i 'Login incorrect' '<RADIUS_LOG_FILE>' | sed -E 's/.*\[([^]]+)\].*/\1/' | sort | uniq -c | sort -nr | head -n 20

# 5) 离线只读配置语法检查（在复制到临时目录的配置副本 <RADB_DIR> 上运行，不触碰运行中实例目录）
#    -C 检查配置，-d 指定配置根目录，<RADB_DIR> 内须含 clients.conf 与 mods-enabled/ 等相对结构
freeradius -XC -d '<RADB_DIR>' 2>&1 | tail -n 25

# 6) 核对 RADIUS 服务器证书有效期、主题与证书链（只读 openssl 命令，不输出私钥）
openssl x509 -in '<SERVER_CERT>' -noout -subject -issuer -dates -serial -ext subjectAltName
openssl verify -CAfile '<CA_CERT>' '<SERVER_CERT>'
```

PowerShell 按用户/客户端聚合登录失败与成功（对文本日志副本 `<RADIUS_LOG_FILE>` 或导出文件执行，避免直连生产盘）：

```powershell
# 用 Select-String 流式筛选 Login OK / Login incorrect 行并提取方括号中的用户名
$lines = Select-String -Path '<RADIUS_LOG_FILE>' -Pattern 'Login OK|Login incorrect' -Encoding UTF8
$stats = $lines | ForEach-Object {
    if ($_.Line -match '\[([^\]]+)\]') {
        [PSCustomObject]@{
            Result = $(if ($_.Line -match 'Login OK') { 'OK' } else { 'FAIL' })
            User   = $Matches[1]
        }
    }
}
$stats | Group-Object User, Result | Sort-Object Count -Descending | Select-Object -First 20 Count, Name
```

### 2. 离线 pcap 中 RADIUS、EAPOL 与 PMF/OWE 字段核对（tshark）

```bash
# 1) RADIUS 报文基本流（按 UDP 1812/1813 或 TCP 2083 端口粗筛，兼容抓包未识别 RADIUS 的情况）
tshark -r '<PCAP_FILE>' -Y 'udp.port == 1812 || udp.port == 1813 || tcp.port == 2083' -T fields \
  -e frame.time -e ip.src -e ip.dst -e udp.srcport -e udp.dstport -e tcp.dstport -e _ws.col.Protocol -e _ws.col.Info \
  | head -n 60

# 2) 用 radius.code 过滤（1=Access-Request, 2=Access-Accept, 3=Access-Reject, 11=Access-Challenge；
#    radius.code 是 Wireshark RADIUS 标准字段，若本机提示字段不存在先跑第 4 步核对）
tshark -r '<PCAP_FILE>' -Y 'radius.code == 3' -T fields -e frame.time_epoch -e ip.src -e ip.dst -e _ws.col.Info 2>/dev/null \
  | head -n 40

# 3) 统计 RADIUS 应答与请求的时间与配对概况（Info 列含 Code 与 Identifier，例如 "Access-Request(1) (id=42)" 字样，格式以本机 tshark 输出为准）
tshark -r '<PCAP_FILE>' -Y 'radius' -T fields -e frame.number -e ip.src -e ip.dst -e _ws.col.Info | head -n 50

# 4) 若不确定本机 RADIUS 各 AVP 的 display filter 字段名，用 -G fields 按名称查（只读列出字段名表，不抓包）
tshark -G fields | grep -i 'radius' | grep -Ei 'code|identifier|user.name|calling|called|nas|message' | head -n 40

# 5) EAPOL 与 802.1X 二层帧（EtherType 0x888E）：统计 EAP 方法号与握手异常（eapol 字段 eapol.type 在本库已核对；
#    EAP Type 字段名用第 4 步同样方式查 `tshark -G fields | grep -E '^eap\.'`）
tshark -r '<PCAP_FILE>' -Y 'eapol' -T fields -e frame.time -e wlan.sa -e wlan.da -e eapol.type -e _ws.col.Info | head -n 40

# 6) PMF 基线核对：Beacon/Probe Response 中 RSN 宣告的 MFPC/MFPR 位与 AKM 列表
#    字段名均在本库 WiFi指纹与信道观测.md / WIDS_WIPS与RogueAP机制.md 已核对
tshark -r '<PCAP_FILE>' -Y 'wlan.fc.type_subtype == 0x0008' -T fields \
  -e wlan.bssid -e wlan.ssid -e wlan.rsn.akms.type -e wlan.rsn.capabilities.mfpc -e wlan.rsn.capabilities.mfpr \
  | awk -F'\t' '!seen[$1]++' | head -n 30

# 7) OWE 基线核对：AKM 含 18（OWE）的 Beacon 与关联请求中 DH Parameter 扩展元素（ext_tag.number 32）出现情况
tshark -r '<PCAP_FILE>' -Y 'wlan.rsn.akms.type == 18' -T fields -e wlan.bssid -e wlan.ssid -e wlan.rsn.capabilities.mfpr | head -n 20
tshark -r '<PCAP_FILE>' -Y 'wlan.ext_tag.number == 32' -T fields -e frame.time -e wlan.sa -e wlan.bssid -e wlan.tag.number -e wlan.ext_tag.number | head -n 20
```

### 3. Windows NPS 日志只读核对（Security 6272 / 6273）

Windows NPS（Network Policy Server）在启用网络策略审核后，会在本机 Security 事件日志写入 `6272`（NPS 允许访问，对应 RADIUS Access-Accept）与 `6273`（NPS 拒绝访问，对应 RADIUS Access-Reject）：

```powershell
# 在离线导出的 <EVTX_FILE>（Security.evtx 副本）上按事件 ID 读取 NPS 允许/拒绝事件，只输出可读摘要，不伪造未确认的 XML 字段键名
Get-WinEvent -Path '<EVTX_FILE>' -FilterXPath "*[System[Provider[@Name='Microsoft-Windows-Security-Auditing'] and (EventID=6272 or EventID=6273)]]" -MaxEvents 200 -ErrorAction Stop |
    ForEach-Object {
        # 从 Message 文本中提取形如 `Key = "Value"` 或 `Key: Value` 的属性（NPS 事件消息体内按属性名列出 RADIUS 字段）
        $pairs = @{}
        foreach ($m in [regex]::Matches($_.Message, '([A-Za-z][A-Za-z0-9 -]+)\s*[=:]\s*"?([^"\r\n]+)"?')) {
            $pairs[$m.Groups[1].Value.Trim()] = $m.Groups[2].Value.Trim()
        }
        [PSCustomObject]@{
            TimeCreated = $_.TimeCreated
            EventId     = $_.Id              # 6272=允许，6273=拒绝
            RecordId    = $_.RecordId
            RawMessage  = ($_.Message -replace "`r?`n", ' ')  # 保留原始可读文本供精确提取 NAS/用户/CallingStationId
        }
    } | Format-List

# 如果记录在本机（仅限已授权且确认安全的离线核对），可用 Get-WinEvent -LogName Security 加时间窗读取，不修改任何策略
```

参数就地说明：`journalctl --no-pager` 保证脚本不挂起；`sed -E 's/.*\[([^]]+)\].*/\1/'` 贪婪匹配最后一个 `[...]`（FreeRADIUS 日志常先出现模块编号如 `(123) ...` 再出现 `[user]`，若格式不同请先 `head` 核对）；`openssl x509 -noout -dates` 只打印证书主题/颁发者/起止日期，绝不打印私钥内容；`tshark -G fields` 离线查询内置字段注册表（与是否有 pcap 无关），是确认 `radius.code`、RADIUS AVP 字段名（Wireshark 对 RADIUS 属性字段命名存在版本差异，例如带 `radius.attr` 或直接 AVP 子字段名）最可靠的方法；PowerShell `-FilterXPath` 中 Provider 名称限定为 `Microsoft-Windows-Security-Auditing` 避免误取应用日志中同名自定义 ID（不同来源的事件 ID 数字可能相同，必须同时核对 ProviderName / 日志通道）。

## 预期输出或字段样例

合成示例（文档网段 `192.0.2.0/24`、`198.51.100.0/24` 与 RFC 3849/5737 类保留 IPv6 前缀 `2001:db8::`）：

```text
# FreeRADIUS 文本日志样例（合成行）
Tue Dec 24 02:10:01 2026 : Auth: (12) Login OK: [<USER>@lab.test] (from client <NAS_SHORTNAME> port 0 cli 02-00-5e-00-53-11)
Tue Dec 24 02:10:19 2026 : Auth: (14) Login incorrect: [<USER>@lab.test] (from client <NAS_SHORTNAME> port 0 cli 02-00-5e-00-53-11)

# 第 4 步失败用户名 Top 统计
      3 <USER>@lab.test
```

```text
# openssl x509 证书检查样例
subject=CN = radius.lab.test
issuer=CN = <SYNTH_CA_NAME>
notBefore=Nov  1 00:00:00 2026 GMT
notAfter=Nov  1 23:59:59 2028 GMT
serial=0A3F0000000000000001（合成十六进制序号）
# 下面一行是 openssl verify 的输出（文件名替换为实际路径占位）
<SERVER_CERT>: OK
```

`openssl x509 -noout -dates` 等只输出证书元数据字段；随后执行的 `openssl verify -CAfile <CA_CERT> <SERVER_CERT>` 验证通过时打印 `<SERVER_CERT>: OK` 并以退出码 0 结束，失败则打印具体错误原因（如 `error ... unable to get local issuer certificate` 或 `certificate has expired`）并非零退出。

```text
# tshark RADIUS Info 列样例（合成）
1  192.0.2.10  192.0.2.20  Access-Request(1) (id=42)
2  192.0.2.20  192.0.2.10  Access-Challenge(11) (id=42)
3  192.0.2.10  192.0.2.20  Access-Request(1) (id=43)
4  192.0.2.20  192.0.2.10  Access-Accept(2) (id=43)

# PMF Beacon 基线提取（bssid ssid_hex akms mfpc mfpr；wlan.ssid 输出为十六进制字节串）
02:00:5e:00:53:01 6c61625f656170 1 1 1
# 判读：akms=1（802.1X/WPA-EAP）且 mfpc=1 mfpr=1 表示支持并强制 PMF；若某企业 SSID 原本 mfpr=1 突然变为 0，且未见变更单，需警惕配置降级或伪造 AP。
```

```text
# Windows NPS 6272 合成 PowerShell 摘要（只示意输出列，不绑定未核对的内部字段键名）
TimeCreated : 2026-12-24 02:10:02
EventId     : 6272
RawMessage  : Network Policy Server granted access to a user. User Name: <USER> ... NAS-IP-Address = 192.0.2.10 Calling-Station-Id = 02:00:5E:00:53:11 ...
```

判读要点：
- `Access-Request -> Access-Challenge(11) -> Access-Request -> Access-Accept(2)` 是 **EAP 认证成功的典型往返序列**，中间的 Challenge 是继续交换证书/TLS 分片/内层口令，不是拒绝。只有最终以 `Access-Accept` 结束才算认证通过；以 `Access-Reject` 结束才是明确拒绝。
- 从 pcap 提取的 `id=<Identifier>` 配对要注意：RADIUS `Identifier` 只有 1 字节（0–255），同一 NAS 在高并发下会复用 Identifier；所以不能用「同一个 Identifier 的任何后续包」当配对响应——必须按「四元组（NAS IP/端口、服务器 IP/端口）+ Identifier + Request Authenticator（请求头 16 字节随机数，响应 Authenticator 由其计算得出）」或「同一 TCP 流（RadSec）+ 时间顺序窗口」配对。
- `Access-Accept` 中的 `Tunnel-Private-Group-Id` 决定终端落地哪个 VLAN：如果终端认证成功（显示连上 Wi-Fi）却拿不到预期网段 DHCP 地址，优先查 NPS/FreeRADIUS Access-Accept 是否下发了错误的 VLAN 属性，而不是直接判网络故障。

## 失败或空结果判据

- **在 RADIUS 日志里看到大量 Access-Request 却没有对应的 Accept/Reject 记录**：
  - `Message-Authenticator` 缺失或校验失败：RFC 3579 规定服务器必须静默丢弃，所以日志可能只有一条底层 `Dropping packet without response because of error: ... Message-Authenticator` 或完全无响应日志（取决于 FreeRADIUS 版本与日志级别）。配合 pcap 检查是否带 Type 80 属性；
  - NAS 共享密钥不一致：请求 Authenticator 计算对不上，服务器报 `Received packet from <IP> with invalid Request Authenticator! (Shared secret is incorrect?)` 后丢弃；
  - 请求来自未在 `clients.conf` 注册的 NAS IP：FreeRADIUS 记录 `Ignoring request to auth address ... bound to ...` 或 `Unknown client`，不是返回标准 Access-Reject；
  - 服务器负载过高或 EAP 会话超时（`timer_expire` 默认示例 60 秒）：上游 NAS 已经因超时重传新 Identifier，旧会话过期清理。
- **`journalctl -u freeradius` 无日志**：
  - 单元名是 `radiusd` 而非 `freeradius`（RHEL/CentOS 系常见）——先跑第 1 步 `systemctl list-unit-files` 确认真实单元名；
  - FreeRADIUS 配置为写本地文件 `/var/log/radius/radius.log` 而不输出到 stdout/syslog，journald 自然为空；
  - 当前用户不在 `systemd-journal`/`adm` 组（报权限拒绝提示），用授权账号或只读导出日志副本查询。
- **pcap 过滤 `radius` 为空**：
  - 使用了 RadSec（RADIUS over TLS，TCP/2083）：流量已加密，抓包只能看到 `tcp.port == 2083` 的 TLS 握手与应用数据，看不到 RADIUS 明文 Code/属性——RadSec 下字段核对应改查 FreeRADIUS 服务端日志/计费日志（RadSec 解密在 RADIUS 服务器完成）；
  - 非标准端口（如某些 NAS 配 `1645`/`1646` 旧默认端口做认证/计费）：先用 `udp.port == 1645 || udp.port == 1646` 确认端口，再用 `radius` 或 `udp.port` 过滤（Wireshark 默认端口解码通常含 1645/1646，但自定义端口需在 tshark 中用 `--enable-protocol` 或 decode-as `-d udp.port==<PORT>,radius` 指定，参数名以本机 `tshark --help` 核对）。
- **用户反馈连不上网但 RADIUS 显示 Access-Accept 成功**：
  - 认证成功后的 **EAPOL-Key 4-way handshake 失败**（PMK 不一致、AP 与终端 PMF 位配置不一致、密钥重传超时）——查 EAPOL 帧 `eapol.type == 3`（Key 消息）是否停在消息 1/2 反复重传，或 AP 日志中的 4-way timeout；
  - 下发了错误的 VLAN ID（`Tunnel-Private-Group-Id` 对应的 VLAN 在该 AP 上联口未放通），认证成功但二层网络不通；
  - 客户端证书/根证书时间过期导致握手失败通常发生在 Access-Accept 之前（表现为 `Login incorrect` 或 TLS 告警 `certificate expired`）；反过来若 Access-Accept 后仍掉线，不应继续怀疑口令错误。
- **EAP 方法类型与基线不符**：
  - 现场基线只允许 EAP-TLS（13），抓包或服务器日志却频繁出现内层 MSCHAPv2/PEAP（25）或 GTC/MD5：可能是某组策略回退兼容配置、旧设备不支持证书，或伪造 RADIUS 服务器诱导弱认证；先核对 FreeRADIUS `eap` 模块中启用的方法与 `default_eap_type`（只读配置副本），不要直接推断为攻击成功。
  - 看到 OWE（AKM 18）但误以为是「开放网络没加密」或「已做企业认证」：按 OWE 定义它加密但不认证 AP/用户身份，检测上不能拿「OWE 关联成功」替代 802.1X 审计记录。

## 对应事件与日志字段

| 日志来源（`<LOG_PATH>` 为日志路径或 SIEM 数据源占位符） | `<EVENT_ID>` 对应字段与取值 | 必采/核对字段与关联键 | 误报与调优说明 |
| --- | --- | --- | --- |
| FreeRADIUS 文本日志（`<LOG_PATH>` 如 `<RADIUS_LOG_FILE>`） | Linux FreeRADIUS 默认无数字事件 ID；`<EVENT_ID>` 用日志消息类别标识（`Login OK`、`Login incorrect`、或 SIEM 映射编号） | 时间戳、RADIUS 请求序号（如日志行开头 `(12)` 括号内编号）、`User-Name`（方括号内）、NAS `shortname`（`from client <NAS_SHORTNAME>`）、客户端 MAC（`cli ...`）、拒绝原因详情（`rlm_...` 模块消息行，需把紧邻的前后行拼合查看） | 单次 `Login incorrect` 极常见（用户输错密码、证书过期、手机自动重连）；检测应基于「同一 `Calling-Station-Id` 短时间失败大量不同 `User-Name`（密码喷洒/枚举）」或「同一 `User-Name` 被大量不同来源 MAC 同时尝试」，而非单次失败。阈值在考试/集中入职首日或 AP 故障重连潮期间会大幅升高 |
| FreeRADIUS 计费明细（若开启 detail 模块，`<LOG_PATH>` 指向 `radacct` detail 文件） | `Acct-Status-Type`（Type 40：`1` Start、`2` Stop、`3` Interim-Update、`7` Accounting-On、`8` Accounting-Off）作为 `<EVENT_ID>` 取值 | `User-Name`、`Acct-Session-Id`（Type 44，把同一登录会话的多条计费记录串起来的主键）、`Calling-Station-Id`、`Called-Station-Id`、`NAS-IP-Address`、`NAS-Port`、`Framed-IP-Address`、`Acct-Session-Time` | 计费 Stop 丢失常见于 NAS 断电/重启或计费服务器不可达；只看到 Start 无 Stop 不代表终端一直在线，需结合 Interim-Update 超时判断 |
| RADIUS 网络报文 / pcap（`tshark` 输出或探针结构化日志） | RADIUS Code（1 Access-Request / 2 Access-Accept / 3 Access-Reject / 11 Access-Challenge / 4 Acct-Request / 5 Acct-Response）作为 `<EVENT_ID>`（1/2/3/11 等已按 RFC 2865 核对） | `ip.src`/`ip.dst`（或四元组含端口）、`radius.code`、RADIUS `Identifier`（1 字节，通过 `tshark -G fields` 查本机具体字段名）、属性 Type 79 `EAP-Message` 与 Type 80 `Message-Authenticator` 是否存在（字段名写卡时以本机 `-G fields` 核对） | 含有 EAP-Message 而缺少 Message-Authenticator 是合规/安全基线违规（未满足 RFC 3579），但在全网迁移老 AP 阶段可能大量存在——按 NAS 型号/固件版本分批整改与告警抑制，勿一刀切阻断生产 |
| Windows NPS Security 事件（`<LOG_PATH>` 如导出的 `Security.evtx` 或 SIEM 索引） | `<EVENT_ID>` = Windows 事件 ID：`6272`（NPS granted access，对应 Access-Accept）、`6273`（NPS denied access，对应 Access-Reject）、`6274`（NPS discarded access request，如 RADIUS 代理丢弃或处理异常，字段以事件文本核对） | 日志通道 `Security`、Provider `Microsoft-Windows-Security-Auditing`、字段从 EventData/Message 提取：`UserName`/`Account Name`（用户）、`Client IP Address`（NAS 或代理 IP）、`NAS IP Address` / `NAS Identifier`、`Called Station ID`、`Calling Station ID`（终端 MAC）、`Network Policy Name`（命中的策略名，便于判断被哪条策略放行或拒绝）、`RADIUS Server` 信息（代理时）；**EventData 精确键名随 NPS 版本变化，写卡时先用 `$_.ToXml()` 打印一个真实授权测试事件核对键名** | `6272`/`6273` 与 Linux RADIUS 日志一样按「来源 MAC 离散度 × 账号离散度 × 时间窗」做聚合检测；VPN/有线 802.1X/Wi-Fi 共用一台 NPS 时，`NAS-Port-Type` 或 `Policy Name` 不同，基线要分开建 |
| AP / 无线控制器本地日志与无线审计（`<LOG_PATH>`） | 厂商日志事件码（记为 `<EVENT_ID>`，具体编码写卡时核对厂商日志参考手册） | `bssid`/`ap_mac`、`sta_mac`、`ssid`、`channel`、802.1X/EAP 结果与失败原因（如 EAP timeout、4-way handshake timeout、deauth reason code）、PMF/RSN 协商结果 | 无线侧 `4-way handshake timeout` 配合 RADIUS `Access-Accept` 是定位「认证过了但密钥协商失败」的金标准组合，比单看 RADIUS 日志误判为「口令错」准确得多 |

ATT&CK 参考（按行为方向核对版本）：凭据猜测/喷洒方向对照 MITRE ATT&CK `T1110`（Brute Force）或其凭据喷洒子技术 `T1110.003`（Password Spraying，编号为常见稳定编号，正式引用时以本库 ATT&CK 归档版本核对）；非法私接伪造 RADIUS/无线接入源方向需结合具体证据核对 `T1557`（Adversary-in-the-Middle）等编号，不强行给纯被动审计规则绑定攻击技术号。

## 来源与许可

- IETF RFC 原文（IETF Trust / RFC Editor，RFC 文本自由公开分发许可，标准引用规范署名）：
  - RFC 2865《Remote Authentication Dial In User Service (RADIUS)》（2000-06）：<https://www.rfc-editor.org/rfc/rfc2865.txt>，库内归档 [rfc2865.txt](../机制长文/上游原文/RFC/rfc2865.txt)（核对 Code 1/2/3/11、UDP 1812、Type 1/4/5/6/30/31 等报文与属性定义；取回日期与许可见机制长文）。
  - RFC 3579《RADIUS (Remote Authentication Dial In User Service) Support For Extensible Authentication Protocol (EAP)》（2003-09）：<https://www.rfc-editor.org/rfc/rfc3579.txt>，库内 [rfc3579.txt](../机制长文/上游原文/RFC/rfc3579.txt)（核对 Type 79 `EAP-Message` 分片长度 253、Type 80 `Message-Authenticator` Length=18 及「含 EAP-Message 时必须携带且校验不匹配静默丢弃」表述）。
  - RFC 2866（RADIUS Accounting，UDP 1813，`Acct-Status-Type`）、RFC 2868/2869（Tunnel 属性 `Tunnel-Private-Group-Id` 81 等）与 RFC 6614《RADIUS over TLS (RadSec)》（TCP 2083）：<https://www.rfc-editor.org/rfc/rfc2866.txt>、<https://www.rfc-editor.org/rfc/rfc2868.txt>、<https://www.rfc-editor.org/rfc/rfc6614.txt>；核对时间 2026-12-24。部分 RFC（如 2865 相关属性表）由后续 RFC（如 RFC 5176/updates）更新状态，属性取值枚举以 RFC Editor 官方数据库与 IANA RADIUS 注册表（<https://www.iana.org/assignments/radius-types/radius-types.xhtml>，公开注册表引用）核对。
  - RFC 8110（OWE）库内 [rfc8110.txt](../机制长文/上游原文/RFC/rfc8110.txt)（AKM 18、DH 组 19 与状态码 77 等已在 [OWE与PMF80211w](../机制长文/OWE与PMF80211w.md) 核对）。
- hostap `2.11`（提交 `d945ddd368085f255e68328f2d3b020ceea359af`，BSD 许可）与 FreeRADIUS `3.2.9`（`release_3_2_9`，提交 `23811c830f1230ad466b3fc597e5676c045f8e0c`，GPL-2.0）：本地归档与拆解见 [hostapd_FreeRADIUS企业认证配置](../代码卡/hostapd_FreeRADIUS企业认证配置.md)（核对 `ieee80211w`、`wpa_key_mgmt`、`require_message_authenticator`、`limit_proxy_state`、`proto = tls` RadSec 与 `freeradius -XC -d` 配置校验命令）；上游仓库 <https://w1.fi/hostap.git> 与 <https://github.com/freeradius/freeradius-server>，取得/核对时间 2026-12-24。IEEE 802.11 与 IEEE 802.1X 标准原文未归档（订阅制），PMF 位机制按标准编号、公开资料与 hostap 代码核对。
- Microsoft Windows NPS 事件参考（Microsoft Learn，文档 CC BY 4.0）：Network Policy Server `6272`/`6273` 安全审计事件说明 <https://learn.microsoft.com/windows/security/threat-protection/auditing/>（事件库子页按 `audit-...` 核对）及 FreeRADIUS 官方配置文档 <https://www.freeradius.org/documentation/freeradius-server/>，取得时间 2026-12-24。具体 NPS 6272 XML EventData 字段名提示「写卡时核对」以避免不同 Server 版本差异。
- 工具：OpenSSL 3.x（Apache-2.0，<https://www.openssl.org/docs/>）、`journalctl`（systemd，GPL-2.0+，<https://www.freedesktop.org/software/systemd/man/journalctl.html>）、Wireshark `tshark`（GPL-2.0，<https://www.wireshark.org/docs/>）、GNU grep/sed/awk（GPL-3.0+），均于 2026-12-24 按官方文档核对。
- 适用条件：仅用于授权企业网络的身份认证日志审计、802.1X/EAP 协议排障与离线流量核对；不得在命令行或配置卡中写入真实 `<SHARED_SECRET>`、私钥或生产用户口令，不得在办公/生产 RADIUS 实例上跑 `freeradius -X` 或未经授权抓解密认证报文。示例地址均为文档网段，用户名均为 `<USER>` 占位。
- 自写正文：项目补写，MIT 许可，见 [来源及许可说明](../../../参考资料/来源说明/本项目自写片段.md)。

## 证据状态

证据状态：文档核对。RFC 属性编号、报文 Code、Message-Authenticator 规则、hostap/FreeRADIUS 配置项、tshark 无线字段（`eapol.type`、`wlan.rsn.akms.type`、`wlan.rsn.capabilities.mfpc/mfpr`、`wlan.ext_tag.number`）均对照库内已核对原文与手册核对；RADIUS 属性在 tshark 中的精确 display filter 子字段名提示用 `tshark -G fields` 现场确认，NPS 6272 XML 键名标「写卡时核对」。未在 FreeRADIUS/NPS 服务或真实无线环境执行命令实测。
