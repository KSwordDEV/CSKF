# 时间、DNS 与邮件身份欺骗检测（B-AUDIT-26）

面向 NTP 时间源异常与时钟偏移、DNS 响应异常与 rebinding 迹象、以及 SPF/DKIM/DMARC 与邮件头伪造线索的只读采集与字段核对。时间戳可信是日志关联、Kerberos 认证与取证时间线的前提；DNS 与邮件身份核对应以本地配置、离线路由/解析日志与已导出的邮件头为证据，不做生产探测。

适用系统与版本：Linux（chrony/ntpd/systemd-resolved，内核审计 4.x+）、Windows 10/11/Server 2016+（W32Time、DNS Client、Sysmon 22 需部署）、网络传感器（Zeek 5.x+、Suricata 6/7）；邮件侧适用于导出 `.eml` 或 Exchange/Microsoft 365 邮件头 ｜ 权限与前提：读取 chrony/systemd 状态与日志通常无需 root，`auditctl`/`ausearch`、私有日志与 `dumpsys` 类命令需 root/管理员；Windows 需读取 System 日志与 `HKLM\SYSTEM\CurrentControlSet\Services\W32Time`；邮件头须来自授权导出的样例，不直接翻看生产邮箱；本卡只读，不改时间源、DNS 配置、邮件网关策略或发件域 DNS 记录 ｜ 完整命令：见下节，覆盖 chrony/w32tm 状态与时间事件、时间变更审计、DNS 缓存/解析配置/Zeek 与 Sysmon 22 日志、离线邮件头与 SPF/DKIM/DMARC 记录核对 ｜ 预期输出或字段样例：`chronyc tracking` 的 `System time`/`Last offset`；`w32tm /query /status` 的 `Source`/`Offset`；`audit` `adjtimex`/`clock_settime`；Sysmon 22 `QueryName`/`QueryResults`；Zeek `dns.log` 的 `TTL`/`answers`；`Authentication-Results: ... dmarc=fail`；`dig TXT _dmarc.<DOMAIN>` 的 `v=DMARC1; p=reject` ｜ 失败或空结果判据：chrony 无 `reference` 或 `w32tm` 报时间源不可达说明同步失败而非正常；auditd 未启用时无时间变更事件需先核对规则；Sysmon 未安装无 22 事件；Zeek 未记录内网解析说明采集点未覆盖；DNS 查不到 TXT 记录可能是域未发布策略也可能被拦截，需从权威 DNS 复核；邮件无 `Authentication-Results` 说明网关未验证而非一定伪造 ｜ 对应事件与日志字段：Linux `audit` 字段 `syscall`/`comm`/`exe`/`key`、journald `chronyd`；Windows System 日志 `Microsoft-Windows-Time-Service`（37/38/50/129/134 等，语义写卡时核对）、Security 4688（`w32tm`/`tzutil`）；Sysmon 22 `QueryName`、`QueryStatus`、`QueryResults`、`Image`；Zeek `dns.log` `query`、`answers`、`TTL`、`rcode`、`qtype_name`、`id.orig_h`；邮件头 `Received`、`Authentication-Results`、`Received-SPF`、`DKIM-Signature`、`From`、`Return-Path`、`Reply-To`、`Message-ID` ｜ 来源与许可：RFC 5905、RFC 7208、RFC 6376、RFC 7489、RFC 1035；chrony/W32Time/Microsoft Learn 文档；Zeek 与 Sysmon 文档；库内自写 MIT；取得 2026-12-24；仅用于授权主机、网络传感器与已导出邮件样本 ｜ 证据状态：文档核对

## 适用系统与版本

- NTP 客户端：Linux chrony（主流发行版默认）、ntpd 与 systemd-timesyncd 行为各不相同；Windows W32Time 默认使用域层级或 `time.windows.com`，组策略/注册表可改时间源与轮询间隔。时间源异常既可能是配置漂移，也可能是内网被恶意 NTP 服务或中间人替换（NTP 本身默认不认证）。
- Windows 时间相关注册表与命令：`HKLM\SYSTEM\CurrentControlSet\Services\W32Time\Parameters`（`NtpServer`、`Type`）、`Config`、`TimeProviders`；`w32tm /query /status`、`w32tm /query /configuration`、`w32tm /monitor` 在不同版本字段略有差异。
- 时间变更审计依赖 Linux auditd 规则（`adjtimex`/`settimeofday`/`clock_settime` 系统调用与 `/etc/localtime` 等文件 watch）；规则需预先部署，本卡只查询现状与已有事件，不添加规则。
- DNS 观测：Windows 客户端可用 `Get-DnsClientCache`、`ipconfig /displaydns`、PowerShell DNS Client 日志（需启用 `Microsoft-Windows-DNS-Client/Operational`）；服务器侧需开启 DNS 调试日志或使用 Zeek `dns.log`/`dnstap` 等被动采集；Sysmon 22 事件记录进程发起的 DNS 查询（需在 Sysmon 配置中启用）。
- 邮件身份：SPF（RFC 7208）、DKIM（RFC 6376）与 DMARC（RFC 7489）记录通过 DNS 发布；接收侧网关在邮件头写入 `Authentication-Results`/`Received-SPF`。离线分析以导出邮件头与 DNS 应答为准，不修改发件域记录。

## 权限与前提

- 读取 `chronyc tracking/sources`、`timedatectl`、`systemctl status systemd-timesyncd` 一般无需 root；读取 `/var/log/chrony`、`journalctl` 需 `systemd-journal` 组或 root。
- `auditctl -l`、`ausearch` 需 root 或 `CAP_AUDIT_READ`；`auditd` 未运行或规则未覆盖时间调用时，空结果不能证明未改时间。
- Windows `Get-WinEvent` 读取 System/`Microsoft-Windows-DNS-Client/Operational`/`Microsoft-Windows-Sysmon/Operational` 建议管理员；W32Time 事件 ID 随版本有差异，需按事件模板核对语义。
- 主动 DNS 查询（`dig`/`Resolve-DnsName`）会产生网络流量，仅对授权解析器与授权域名执行；邮件头与 `.eml` 文件属于敏感数据，只输出所需字段，原始样本保存到授权证据目录。
- 本卡只读：不修改 NTP 源、系统时间、`resolv.conf`、DNS 服务器配置、SPF/DKIM/DMARC 记录或邮件规则；隔离演练（伪造 NTP 服务、DNS rebinding、伪造邮件头）仅在授权 lab 进行，原始输出留 `work/`。
- 占位符：`<DOMAIN>`、`<SELECTOR>`、`<RESOLVER_IP>`、`<START_TIME>`、`<END_TIME>`、`<LOG_PATH>`、`<EML_FILE>`、`<DNS_LOG>`、`<HOSTNAME>`、`<USER>`。

## 完整命令

### Linux：NTP 状态、偏移与时间变更审计（只读）

```bash
# 1) 本机时间与服务状态
timedatectl status
systemctl is-active chronyd ntpd systemd-timesyncd 2>/dev/null

# chrony：tracking 看 System time/Last offset/Leap status；sources 看时间源与 Reach
chronyc tracking
chronyc sources -v
chronyc sourcestats -v
# 检查配置里的 server/peer/pool/allow 与认证限制（只读）
grep -vE '^\s*#|^\s*$' /etc/chrony.conf /etc/chrony/chrony.conf 2>/dev/null

# ntpd（若使用）：
ntpq -p
ntpq -c rv

# 2) 时间变更审计现状与事件（需 root/审计权限）
auditctl -l | grep -Ei 'adjtimex|settimeofday|clock_settime|localtime|chrony'
ausearch -k time-change -ts <START_TIME> -te <END_TIME> -i 2>/dev/null | head -100
ausearch -m adjtimex,settimeofday,clock_settime -ts <START_TIME> -te <END_TIME> -i 2>/dev/null | head -100

# 3) journald 中的时间同步异常与时间跳变线索
journalctl -u chronyd -u systemd-timesyncd --since '<START_TIME>' --until '<END_TIME>' --no-pager |
  grep -Ei 'offset|step|jump|source|unreachable|leap|clock' | tail -100
journalctl -k --since '<START_TIME>' --until '<END_TIME>' --no-pager | grep -Ei 'clock|time' | tail -50
```

参数说明：`chronyc sources -v` 的 `Reach` 为八进制位图，全 0 表示近期均不可达；`ausearch -k` 按 audit 规则 key 过滤，` -ts/-te` 为时间窗，`-i` 将数值字段解释为可读文本；chrony 配置需核对是否存在未授权 `server <NTP_HOST> iburst` 或开放 `allow`。

### Windows：W32Time、时间源与 DNS 缓存（只读）

```powershell
# 1) 时间服务状态与配置
Get-Service W32Time | Select-Object Name, Status, StartType
w32tm /query /status
w32tm /query /configuration
w32tm /query /source
reg query "HKLM\SYSTEM\CurrentControlSet\Services\W32Time\Parameters" /v Type
reg query "HKLM\SYSTEM\CurrentControlSet\Services\W32Time\Parameters" /v NtpServer
tzutil /g

# 2) Time-Service 事件（System 日志；事件 ID 语义按本机事件模板核对）
Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='Microsoft-Windows-Time-Service';
  StartTime='<START_TIME>'; EndTime='<END_TIME>'} -ErrorAction SilentlyContinue |
  Select-Object TimeCreated, Id, LevelDisplayName, Message | Format-Table -Wrap

# 3) 时钟/时区被修改的进程线索（需 4688 命令行审计或 Sysmon 1）
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4688; StartTime='<START_TIME>'; EndTime='<END_TIME>'} -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match '\b(w32tm|tzutil|Set-Date|TimeZone)\b' } |
  Select-Object TimeCreated, Id, Message | Format-Table -Wrap

# 4) DNS 客户端配置、缓存与解析器历史（只读）
Get-DnsClientServerAddress -AddressFamily IPv4,IPv6 | Format-Table -AutoSize
Get-DnsClientCache | Select-Object Entry, Name, Type, Status, Data, TimeToLive | Format-Table -AutoSize
ipconfig /displaydns | Select-String -Pattern 'Record Name|A \(|AAAA \(|TTL|Data'
```

参数说明：`w32tm /query /status` 的 `Source` 与 `Last Successful Sync Time` 反映当前时间源；` Get-DnsClientCache` 的 `TimeToLive` 剩余秒数和 `Data` 可用于复核短 TTL 与异常地址，但缓存不能代替服务器/传感器日志。

### DNS 解析与 rebinding 观测（传感器与离线日志）

```bash
# Zeek dns.log：按域名过滤并查看应答、TTL、响应码与时序（文件为授权采集）
zcat <LOG_PATH>/dns.*.log.gz 2>/dev/null | \
  zeek-cut ts id.orig_h id.orig_p id.resp_h query qtype_name rcode answers TTL rejected

# 同一 query 的应答随时间变化与短 TTL 初筛（awk 合成示例，按需替换 <DNS_LOG>）
awk -F'\t' 'NR>1 && $8!="" {print $1"\t"$5"\t"$8"\t"$9"\t"$10}' <DNS_LOG> | sort -k2,2 -k1,1

# 离线 pcap 查看 DNS 应答（仅授权抓包；不主动发包）
tshark -r <PCAP_FILE> -Y 'dns.flags.response == 1' \
  -T fields -e frame.time_epoch -e ip.src -e ip.dst -e dns.qry.name -e dns.resp.name \
  -e dns.a -e dns.aaaa -e dns.resp.ttl -e dns.flags.rcode | head -100

# 授权范围内向指定解析器核对权威记录（主动查询，先确认授权）
dig @<RESOLVER_IP> +noall +answer +dnssec <DOMAIN> A
dig @<RESOLVER_IP> +short <DOMAIN> A
dig @<RESOLVER_IP> +short <DOMAIN> AAAA
```

参数说明：`zeek-cut` 按列名裁剪 `dns.log`，`TTL` 列表示应答记录的 TTL（不同 Zeek 版本字段名/顺序以 `zeek-cut -h` 或 `dns.log` 头为准）；`tshark -Y` 只做离线过滤，不发起抓包。

### 邮件身份：离线邮件头与 SPF/DKIM/DMARC 核对

```bash
# 1) 从已导出的 .eml 提取关键头字段（只打印头，不输出正文与附件）
python3 - <EML_FILE> <<'PY'
import sys, email
from email import policy
with open(sys.argv[1], 'rb') as f:
    m = email.message_from_binary_file(f, policy=policy.default)
for h in ('From','Sender','Reply-To','Return-Path','Subject','Date','Message-ID',
          'Received','Received-SPF','Authentication-Results','ARC-Authentication-Results','DKIM-Signature'):
    for v in m.get_all(h, []):
        print(f'{h}: {v}')
PY

# 2) 核对发件域的 SPF、DKIM 与 DMARC 发布记录（授权解析器，只读 TXT 查询）
dig @<RESOLVER_IP> +short TXT <DOMAIN>
dig @<RESOLVER_IP> +short TXT _dmarc.<DOMAIN>
dig @<RESOLVER_IP> +short TXT <SELECTOR>._domainkey.<DOMAIN>
dig @<RESOLVER_IP> +short TXT _dmarc.<SUBDOMAIN>
# 可选：检查 SPF 是否包含过多 DNS 查询机制、DMARC 策略与对齐方式
```

参数说明：SPF 记录以 `v=spf1` 开头，`~all`/`-all`/`+all` 策略强度不同；DMARC 记录需看 `p=`、`sp=`、`adkim=`/`aspf=`（r 宽松 / s 严格）与 `pct=`；DKIM 公钥记录以 `v=DKIM1; k=rsa; p=` 开头；实际验证结果以接收网关写入的 `Authentication-Results` 与 `Received-SPF` 为准，本机 `dig` 只核对发布记录。

## 预期输出或字段样例

```text
# chronyc tracking（合成）
Reference ID    : 0A000001 (ntp.example.internal)
System time     : 0.000032100 seconds slow of NTP time
Last offset     : +0.000032100 seconds
Leap status     : Normal

# w32tm /query /status（合成）
Source: ntp.example.internal,0x8
Stratum: 2
Last Successful Sync Time: 12/24/2026 01:20:00
Poll Interval: 15

# Zeek dns.log（合成字段）
ts=1735000000.123  id.orig_h=192.0.2.10  query=cdn.example.test  answers=192.0.2.90  TTL=1.000000
# TTL 为个位数且同一 query 短时间内 answers 变化，需结合域名用途与解析器日志复核

# 邮件头（合成）
Authentication-Results: mx.example.test;
  spf=pass smtp.mailfrom=bounce@example.test;
  dkim=fail header.d=example.test;
  dmarc=fail action=quarantine header.from=example.test
Received-SPF: fail (domain of example.test does not designate 192.0.2.25 as permitted sender)
From: "Billing" <billing@example.test>
Reply-To: <reply@example.invalid>
Return-Path: <bounce@example.test>
```

判读要点：NTP 侧关注时间源是否在白名单、`offset` 是否持续超出组织阈值（如 >1s）、是否出现 `step`/`jump`、时间源变更与未授权 NTP 服务；DNS 侧关注短 TTL（0–5s 或异常低值）、同一域名在短时间窗内应答在公网与 RFC1918/回环/链路本地地址间跳变、`rcode` 异常、未知解析器或异常查询量、与进程/主机基线不符的 `dns.log`/Sysmon 22 组合；邮件侧关注 `dmarc=fail` 或 `p=none` 仍被投递、`From` 与 `Return-Path`/`Reply-To` 域不一致、`Received` 链跳数异常/私有地址/可疑 HELO、DKIM `d=fail` 与 `h=` 头覆盖范围不足、同类伪造邮件多收件人同时命中。

## 失败或空结果判据

- `chronyc` 报 `506 Cannot talk to daemon`/`ntpq` 超时：客户端未运行或 socket/权限受限；先核对服务状态与 `/var/run/chrony` 路径，不代表时间正常。
- `chronyc tracking` 的 `Last offset` 为非零但 `Leap status: Not synchronised`：未同步，不能把偏移值当作已校准。
- `ausearch` 报 `no matches`：可能是规则未部署、时间窗内无变更或审计日志轮转/未覆盖；先用 `auditctl -l` 确认规则存在，不能据此判定无时钟篡改。
- Windows System 日志无 Time-Service 事件：日志被清除/轮转或来源名不同；核对提供程序与时间窗，并注意事件 ID 随版本可能变化（写卡时核对），必要时查 `Get-WinEvent -ListProvider Microsoft-Windows-Time-Service`。
- `Get-DnsClientCache` 为空或只有近期条目：缓存被清空/过期或当前用户/会话未产生解析；改查 DNS 服务器日志、Zeek 与 Sysmon 22，不把空缓存当作无异常。
- Zeek `dns.log` 字段缺失或为空：传感器未覆盖端口/未解析内网 DNS、`dns.log` 裁剪字段名差异或日志未轮转；核对 `zeek-cut -h`、采集接口与日志时间窗。
- DNS TXT 查询超时/`SERVFAIL`：解析器不可达或域配置异常；换授权解析器复核，避免把查询失败当作记录不存在。
- 邮件头缺少 `Authentication-Results`：接收链路未做 SPF/DKIM/DMARC 验证，或样本为未经过网关的导出；需在邮件网关/Exchange 侧核查验证日志，并保留原始 `.eml` 哈希。
- 邮件样本无法解析：编码/换行或 MIME 损坏；保留原始文件并用版本明确的解析工具复核，不修改原始证据。

## 对应事件与日志字段

- Linux 时间：`audit` 记录 `type=SYSCALL` 的 `syscall=adjtimex/settimeofday/clock_settime`、`comm`、`exe`、`key=time-change`、`success`；文件 watch 事件 `PATH`/`CWD` 指向 `/etc/localtime`、`/etc/chrony.conf`、`/etc/ntp.conf`；`journalctl -u chronyd` 的同步/step/unreachable 消息；系统日志路径占位符 `<LOG_PATH>`（如 `/var/log/audit/audit.log`、`/var/log/chrony/*`）。
- Windows 时间：System 日志 `Microsoft-Windows-Time-Service` 事件（常见 37/38/50/129/134 等，具体语义与版本映射写卡时核对）；Security 4688（`w32tm.exe`、`tzutil.exe`、`powershell.exe` 调用时间相关 cmdlet，需命令行审计）；Sysmon 1 补充完整命令行；注册表键 `HKLM\SYSTEM\CurrentControlSet\Services\W32Time\Parameters`。
- DNS：Zeek `dns.log` 字段 `ts`、`uid`、`id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p`、`proto`、`trans_id`、`query`、`qtype_name`、`rcode`、`answers`、`TTLs`、`TTL`（字段随版本）、`rejected`；Sysmon 22 `QueryName`、`QueryStatus`、`QueryResults`、`Image`、`User`；Windows DNS Client Operational 事件（需启用）与 DNS Server 调试/分析日志（需预先开启，ID 随版本核对）；离线 `tshark` DNS 字段 `dns.qry.name`、`dns.a`、`dns.aaaa`、`dns.resp.ttl`、`dns.flags.rcode`。
- 邮件：`Received`（逐跳 `from`/`by`/`with`/`for` 与时间）、`Authentication-Results`（`spf`/`dkim`/`dmarc` 的 `pass/fail/softfail/neutral/none` 与 `header.d`/`header.from`）、`Received-SPF`、`DKIM-Signature`（`d=`、`s=`、`h=`、`bh=`、`b=`）、`ARC-Authentication-Results`；Exchange/Microsoft 365 侧以消息跟踪与邮件头分析/`EmailEvents` 类记录（需授权管理员导出，字段名按租户/版本核对）为准。
- 事件与规则需统一 UTC 与 NTP 同步状态：若时间源不可信，所有时间窗与时间线都要标注时钟偏差风险。

## 检测规则方向与误报基线

- 规则方向（NTP）：时间源地址变更或指向非白名单/公网地址；`offset` 持续超阈值或突然大跳（step）；本机作为 NTP 服务向非授权网段提供响应或开放 `allow`；同一时段多主机同时出现异常偏移/时间回退；时间变更进程不在补丁/运维/域同步白名单内。
- 规则方向（DNS）：同一 `query` 在短时间内 `answers` 在公网与内网/私网地址间切换、TTL 极短（0–5s）或逐次递减到 0、同一域名由高熵子域大量查询（可结合 DGA 与隧道基线，但不要单凭 TTL 定性）；客户端使用未授权解析器或直连外部 53/853；解析器/传感器日志缺失窗口与主机进程 DNS 查询不匹配；`NXDOMAIN`/`SERVFAIL` 突增后紧跟成功解析。DNS rebinding 判定需结合浏览器/客户端访问日志、代理日志与目标地址是否落在内网/管理面。
- 规则方向（邮件）：DMARC `fail`/`quarantine`/`reject` 与 SPF `fail` 同现、`From` 显示名与认证域不符、`Return-Path`/`Reply-To` 域不一致、`Received` 链包含未知公网中继或异常 HELO、DKIM `d=` 与 `From` 域不对齐、同一模板向多收件人投递、企业域被外部 IP 直接投递。DMARC `p=none` 时告警仍需人工复核策略缺口。
- 误报基线：计划内 NTP 源迁移/机房切换、虚拟化宿主机暂停/迁移导致的时钟跳变、离线设备恢复后的首次同步；CDN/负载均衡/短 TTL 动态解析、内网 DNS 分流与 split-horizon、IPv6 过渡产生的 AAAA 差异；合法第三方邮件服务（ESP）代发、转发列表导致 SPF 失败但 DMARC 对齐通过、邮件网关重写头、测试邮件与自建发信脚本。建议建立 NTP 源与解析器白名单、域名与业务基线、授权发件域/ESP 清单及维护窗口，并用多源（服务端日志+传感器+终端事件）交叉确认。

## 来源与许可

- 来源：RFC 5905（NTPv4）<https://www.rfc-editor.org/rfc/rfc5905>、RFC 7208（SPF）<https://www.rfc-editor.org/rfc/rfc7208>、RFC 6376（DKIM）<https://www.rfc-editor.org/rfc/rfc6376>、RFC 7489（DMARC）<https://www.rfc-editor.org/rfc/rfc7489>、RFC 1035（DNS）<https://www.rfc-editor.org/rfc/rfc1035>；chrony 文档 <https://chrony-project.org/documentation.html>；Microsoft Learn Windows Time Service 与事件日志文档 <https://learn.microsoft.com/windows-server/networking/windows-time-service/>；Sysmon 文档 <https://learn.microsoft.com/sysinternals/downloads/sysmon>；Zeek 文档与 `dns.log` 字段 <https://docs.zeek.org/>；Wireshark DNS 显示过滤器参考 <https://www.wireshark.org/docs/dfref/d/dns.html>；MITRE ATT&CK T1070.006（Timestomp，仅作时间篡改相关参考）。版本：现行公开 RFC 与官方文档；取得时间：2026-12-24；许可：IETF RFC 按其文档许可，各项目/厂商文档按其许可证与条款提供，仅作事实核对与命令整理；适用条件：仅用于授权主机、DNS 解析器、网络传感器与已导出邮件样本的只读检查。
- 项目补写部分（命令组合、字段归纳、判据、规则方向与误报基线）：MIT，见 [来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)。
- 证据状态：文档核对（命令、字段、事件 ID 与邮件头字段按 RFC、官方文档与工具手册整理，未在真实主机、传感器、邮件网关或靶场运行；上线前按发行版、Windows 版本、Zeek 版本与邮件网关版本复核命令、字段与事件语义）。
