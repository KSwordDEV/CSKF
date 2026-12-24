# DNS 隧道检测与解析器日志核查

通过 DNS 查询量、域名长度、唯一子域、TXT/NULL 等记录类型比例与 NXDOMAIN 异常，结合 OA 解析器日志和端点查询记录识别 DNS 隧道线索。只分析已授权环境的离线流量、解析器日志与端点日志，不主动查询隧道域名。

适用系统与版本：Linux（Zeek 5.x–7.x、`zeek-cut`、tshark 4.x、gawk、BIND 9.18–9.20、Unbound 1.17+、dnsmasq 2.88+）；Windows 10/11、Windows Server 2016+（PowerShell 5.1+、DNS Server 角色可选、Sysmon 22）｜ 权限与前提：读取 Zeek/PCAP 与解析器日志的只读权限；读取 `/var/log`、`journalctl -u named/unbound` 或 Windows DNS 诊断需管理员/日志组权限；端点 Sysmon 日志需管理员 ｜ 完整命令：`zeek-cut`、`awk`、`tshark -Y 'dns'`、解析器日志 awk/正则、`Get-DnsServerDiagnostics`、`Get-DnsClientCache`、`Get-WinEvent` Sysmon 22 ｜ 预期输出或字段样例：`queries=N TXT=... NULL=... NXDOMAIN=... max_len=...`、按客户端/父域的高唯一子域、长标签 `>=20/50` 字符、TXT 应答与大 `answers` ｜ 失败或空结果判据：解析器未开启查询日志、客户端走 DoH/DoT 或直连外部 DNS、日志格式/字段版本不同、NAT 后客户端不可见；空日志不等于无隧道 ｜ 对应事件与日志字段：Zeek `dns.log`（`query`、`qtype_name`、`rcode_name`、`answers`、`TTL`/`TTLs`）、BIND/Unbound/dnsmasq 查询日志、Suricata `dns` EVE、Sysmon 22（`QueryName`、`QueryType`、`QueryStatus`、`QueryResults`）、Windows DNS Server 诊断日志 ｜ 来源与许可：Zeek、Wireshark、ISC BIND、NLnet Labs Unbound、dnsmasq、Microsoft Learn 官方文档（2026-12-24 核对）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- Zeek 5.x–7.x 的 `dns.log` 含 `query`、`qtype`、`qtype_name`、`rcode`、`rcode_name`、`answers`、`TTL`/`TTLs`（字段名随版本可能为 `TTLs`）；`zeek-cut` 随 Zeek 安装，缺失时可按 `#fields` 表头用 awk 解析。`tshark` 4.x 的 DNS 显示过滤器字段见官方字段参考。
- 解析器日志：BIND 9.18–9.20 的 query log 需在 `logging` 中启用 `category queries`；Unbound 1.17+ 需 `log-queries: yes`；dnsmasq 2.88+ 需 `log-queries`/`--log-queries`；不同版本日志前缀、客户端地址位置与记录格式不同，示例脚本适配常见格式，命中为空时先查看原始行。Windows DNS Server 诊断属性与事件日志随 Server 版本变化，需在目标版本核对。
- 端点侧：sysmon 22（DNS 查询）需已部署且配置启用 DNS 查询事件；Windows DNS Client 缓存查询只反映缓存内容，不等于历史全量查询。

## 权限与前提

- 解析器日志、Zeek/PCAP、Sysmon 事件日志与 DNS Server 诊断设置读取需相应只读权限（Linux root/日志组，Windows 管理员）；`Get-DnsServerDiagnostics` 为只读查询，不修改诊断开关。
- 占位符：`<PCAP>`、`<LOG_PATH>`（Zeek `dns.log` 或解析器查询日志导出文件）、`<OUT>`、`<DOMAIN>`、`<TARGET_IP>`、`<USER>`、`<HOSTNAME>`、`<EVENT_ID>`、`<RULE_PATH>`。
- 安全边界：不向可疑域名发起主动查询或 NSLOOKUP；只在授权 DNS 服务器/客户端与离线数据上统计；日志中客户端 IP 与查询名按组织数据分级脱敏。

## 完整命令

Linux：Zeek `dns.log` 统计、PCAP 提取与解析器查询日志分析：

```bash
# 1) Zeek dns.log 扁平化为 TSV（zeek-cut 从 stdin 读取日志，按列名输出）
zeek-cut id.orig_h query qtype_name rcode_name < '<LOG_PATH>' > '<OUT>/dns_flat.tsv'
# 若无 zeek-cut，用 awk 按 #fields 表头解析后输出相同三列

# 2) 总体结构：查询量、非 A/AAAA 记录类型、NXDOMAIN、域名长度与长查询占比（awk 按 dns_flat.tsv 列）
awk -F'\t' 'BEGIN{OFS="\t"}
  {n++; if($3=="TXT") tx++; else if($3=="NULL") nu++; else if($3=="CNAME") cn++; else if($3=="MX") mx++;
   if($3!="A" && $3!="AAAA") other++;
   if($4=="NXDOMAIN") nx++; len=length($2); sum+=len; if(len>max) max=len; if(len>=50) long++}
  END{printf "queries=%d TXT=%d NULL=%d CNAME=%d MX=%d other=%d NXDOMAIN=%d avg_len=%.1f max_len=%d len>=50=%d\n",
       n, tx+0, nu+0, cn+0, mx+0, other+0, nx+0, (n?sum/n:0), max+0, long+0}' '<OUT>/dns_flat.tsv'

# 3) 按客户端 + 父域统计唯一子域、长查询、首标签长度与短时窗查询量
#    （dns_flat.tsv 列：1=id.orig_h 2=query 3=qtype_name 4=rcode_name；按你的导出顺序核对）
awk -F'\t' 'BEGIN{OFS="\t"}
  {split($2,a,"."); n=length(a); parent=(n>=2)?a[n-1]"."a[n]:$2;
   key=$1"\t"parent; cnt[key]++; uniq[key" "$2]=1;
   if(length($2)>=50) lng[key]++; split($2,b,"."); if(length(b[1])>=20) lab1[key]++}
  END{for(k in cnt){split(k,k2,"\t"); print cnt[k], lng[k]+0, lab1[k]+0, k}}' '<OUT>/dns_flat.tsv' | \
  sort -nr | head -n 40
# 唯一子域数（同一客户端+父域去重计数）
awk -F'\t' '{split($2,a,"."); n=length(a); parent=(n>=2)?a[n-1]"."a[n]:$2; print $1"\t"parent"\t"$2}' '<OUT>/dns_flat.tsv' | \
  sort -u | awk -F'\t' '{u[$1"\t"$2]++} END{for(k in u) if(u[k]>=50) print u[k],k}' | sort -nr | head -n 30

# 4) 离线 PCAP：非 A/AAAA 查询与响应列表（强制 TCP/UDP 53 解码为 DNS）
tshark -r '<PCAP>' -d udp.port==53,dns -d tcp.port==53,dns -Y 'dns' \
  -T fields -e frame.time_epoch -e ip.src -e ip.dst -e dns.flags.response \
  -e dns.qry.name -e dns.qry.type -e dns.flags.rcode \
  -E header=y -E separator='|' > '<OUT>/dns_pcap.tsv'
# 查看 TXT/NULL/CNAME 查询与应答大小（-V 输出 TXT 字段，按需截取）
tshark -r '<PCAP>' -d udp.port==53,dns -d tcp.port==53,dns \
  -Y 'dns.flags.response == 0 && (dns.qry.type == 16 || dns.qry.type == 10 || dns.qry.type == 5)' \
  -T fields -e frame.time_epoch -e ip.src -e dns.qry.name -e dns.qry.type -E header=y -E separator='|' | head -n 50
tshark -r '<PCAP>' -d udp.port==53,dns -d tcp.port==53,dns -Y 'dns.flags.response == 1' -V | \
  grep -iE 'TXT|Name:|Type: TXT|Answer' | head -n 60

# 5) 解析器查询日志统计（示例适配 BIND 9 query log；Unbound/dnsmasq 按原始日志格式改正则/字段）
#    BIND 行形如：... client @0x... <IP>#<PORT> (<name>): query: <name> IN TXT +E(0)K
awk '{q=""; qt=""; for(i=1;i<=NF;i++){ if($i=="query:"){q=$(i+1); qt=$(i+3); break} }
  if(q!=""){print q, qt}}' '<LOG_PATH>' | sort | uniq -c | sort -nr | head -n 30
# Unbound 查询日志常见形如：info: <IP> <name> <TYPE> <CLASS>；可用正则提取（先 head -n 5 核对）
# dnsmasq 行形如：query[TXT] <name> from <IP>；可用下列正则提取类型与域名
# awk 'match($0, /query\[([^]]+)\] ([^ ]+) from ([^ ]+)/, m){print m[3], m[1], m[2]}' '<LOG_PATH>' | sort | uniq -c | sort -nr | head -n 30
```

Windows：DNS 诊断状态、客户端缓存与端点查询记录（只读）：

```powershell
# 6) Windows DNS Server 诊断开关与查询日志设置（属性名随版本核对；未安装 DNS 角色会报模块不存在）
Get-DnsServerDiagnostics | Format-List
# 7) 本机 DNS 客户端缓存：长域名/非 A 记录初筛（仅当前缓存，不是全量历史）
Get-DnsClientCache | Where-Object { $_.Entry.Length -ge 50 -or $_.Type -in 16, 10, 5 } |
  Select-Object Entry, Type, Status, TimeToLive | Format-Table -AutoSize

# 8) Sysmon 22 DNS 查询：近 24 小时长域名/TXT/NXDOMAIN 初筛（只读；需 Sysmon 22 已启用）
$since = (Get-Date).AddHours(-24)
Get-WinEvent -FilterHashtable @{ LogName='Microsoft-Windows-Sysmon/Operational'; Id=22; StartTime=$since } -ErrorAction SilentlyContinue |
  ForEach-Object {
    $evt = $_; $x = [xml]$evt.ToXml(); $d = @{}
    $x.Event.EventData.Data | ForEach-Object { $d[$_.Name] = $_.InnerText }
    if ($d.QueryName.Length -ge 50 -or $d.QueryType -in '16','10','5' -or $d.QueryStatus -in '3','0x3') {
      [pscustomobject]@{ Time=$evt.TimeCreated; Image=$d.Image; Query=$d.QueryName; Type=$d.QueryType; Status=$d.QueryStatus; Results=$d.QueryResults }
    }
  } | Sort-Object Time | Format-Table -Wrap
```

参数就地说明：

- `zeek-cut` 按列名从 stdin 读取 Zeek 日志并输出所请求字段（不输出表头）；导出的 `dns_flat.tsv` 列顺序为 `id.orig_h`、`query`、`qtype_name`、`rcode_name`，后续 awk 的 `$1`–`$4` 与此对应，改动列顺序时同步修改。
- 父域取法 `a[n-1]"."a[n]` 是简化归并（取最后两段）；对多级公共后缀（如 `.co.uk`）会归并到 `co.uk`，需要按内部域名后缀表细化；唯一子域计数中 `$2` 为完整查询名，建议只对数量异常且长度较长的父域进一步分析。
- `tshark -d udp.port==53,dns -d tcp.port==53,dns` 强制按 DNS 解析 53 端口的 UDP/TCP；`dns.qry.type` 是数值类型码（`16` TXT、`10` NULL、`5` CNAME、`15` MX、`1` A、`28` AAAA），`dns.flags.rcode` 是响应码（`0` NOERROR、`3` NXDOMAIN）。
- 第 5 段 awk 针对 BIND query 格式：`$i=="query:"` 后依次是查询名、类（`IN`）、类型；若日志为其它格式（Unbound/dnsmasq/Windows），先用 `head -n 5 '<LOG_PATH>'` 看原始行再调整，不要套用空结果。
- `Get-DnsServerDiagnostics` 只读查询 DNS 服务器诊断项（如 `Queries`、`Answers`、`QueryLog`、`QueryLogFileName` 等，属性名随版本与角色状态变化）；它不会替你打开查询日志，开启诊断日志属于配置变更，需按授权流程另行执行。
- `Get-DnsClientCache` 仅返回当前缓存条目（`Entry`、`Type`、`Status`、`TimeToLive`、`Data` 等），重启或缓存过期后为空；`Type` 数值含义同 DNS 记录类型（如 16=TXT、10=NULL、5=CNAME）。需要历史查询用 Sysmon 22、解析器日志或 Zeek。

## 预期输出或字段样例

合成样例（域名、IP、数字均为占位/合成）：

```text
# 总体统计（合成）
queries=4820 TXT=35 NULL=62 CNAME=120 MX=4 other=221 NXDOMAIN=1310 avg_len=38.6 max_len=214 len>=50=846
```

```text
# 客户端+父域聚合（合成；列：查询数/长查询/首标签>=20/客户端与父域）
# 示例输出行
187 176 181 192.0.2.10<TAB><LABEL>.<DOMAIN>
 26   3   2 192.0.2.11<TAB>www.<DOMAIN>
```

```text
# 唯一子域计数（合成）
142 192.0.2.10<TAB><DOMAIN>
  4 192.168.10.20<TAB>updates.<DOMAIN>
```

```text
# tshark DNS 查询（合成）
frame.time_epoch|ip.src|dns.qry.name|dns.qry.type
1700000000.100|192.0.2.10|<RANDOM_LABEL_32>.<DOMAIN>|16
1700000001.250|192.0.2.10|<RANDOM_LABEL_40>.<DOMAIN>|10
1700000002.400|192.0.2.10|www.<DOMAIN>|1
```

```text
# BIND query log 片段（合成）
24-Dec-2026 10:00:00.123 queries: info: client @0x<HEX> 192.0.2.10#54321 (<RANDOM_LABEL>.<DOMAIN>): query: <RANDOM_LABEL>.<DOMAIN> IN TXT +E(0)K
```

```text
# Sysmon 22 初筛（合成）
Time                  Image                  Query                         Type Status Results
----                  -----                  -----                         ---- ------ -------
2026-12-24 02:00:00   C:\ProgramData\<DIR>\<BIN>.exe <RANDOM_LABEL>.<DOMAIN> 16   0      <RESPONSE_PAYLOAD>
```

判读要点与阈值起点（按组织基线调整，非固定标准）：

- 总体基线：单客户端查询速率、平均查询长度、非 A/AAAA 记录类型比例、NXDOMAIN 比例。常见隧道工具（iodine 常用 TXT/NULL/CNAME，dnscat2 常用 TXT/CNAME/MX/A，dns2tcp 常用 TXT）会表现为某一客户端在短时间窗内查询量激增、大量长随机子域（首标签 20–60 字符、总长接近 63/255 上限）、TXT/NULL/CNAME 比例显著高于常规客户端；NXDOMAIN 比例高常见于编码内容未匹配到已注册域名或轮换子域。
- 唯一子域基数：同一客户端对同一父域在 5–10 分钟内出现大量互不相同的子域（如超过 50–100 个），是比“总查询量”更有区分度的指标；正常 CDN/遥测通常子域集合较小或稳定，或属于已知业务父域。
- 方向与应答：隧道通常“查询小、应答或查询名承载数据”，关注 `answers` 数量/长度、TXT 应答负载长度、TTL 异常短/长、请求与响应的重复模式；有的工具把数据放在查询名中（高熵长标签），有的放在应答 TXT 中（大 TXT 记录）。
- 结合端点：Sysmon 22 中发起进程是否位于用户可写目录、非浏览器/非系统解析器进程；若为 `svchost.exe` 等共用 DNS 客户端进程，需借助 `Image`/`ProcessGuid` 无法直接得知查询进程时，改用 Sysmon 1 与网络日志、或解析器侧按客户端 IP 关联 DHCP/NAT 与进程代理。
- 加密 DNS（DoH/DoT）：查询经 HTTPS/443 或 TLS/853 发往外部解析器时不经过内部解析器日志，Zeek 只看 TLS 连接；需核对内部解析器策略、防火墙出站、DoH 端点域名/IP 与终端配置（`Get-DnsClientServerAddress`/`netsh winhttp show proxy` 仅辅助），不能只看 53 端口。
- 误报来源：CDN/云服务长 CNAME/子域、软件更新与遥测、邮件 SPF/DKIM/DMARC 的 TXT 查询、反垃圾/DNSBL 查询、DNSSEC 校验、安全产品信誉查询、IPv6/HTTPS/SVCB 记录、内部开发/测试域名、分解查找（reverse DNS PTR）。按父域白名单、客户端角色与历史基线降噪；规则只做线索排序。

## 失败或空结果判据

- 解析器日志为空或没有 query 行：BIND 未配置 `category queries`、Unbound 未开 `log-queries`、dnsmasq 未加 `log-queries`、Windows DNS Server 诊断/日志未启用、日志被轮转或 rsyslog/journald 限流丢弃；核对解析器配置与日志文件路径（`<LOG_PATH>`）并用 `head -n 5` 确认格式，空结果不能证明无隧道。开启日志会改变配置与磁盘占用，需另行授权。
- 内网客户端使用 DoH/DoT 或直连外部 DNS（绕过内部解析器）：内部解析器看不到查询，Zeek 53 端口也没有记录；改用防火墙/出口日志查 853/443 到已知 DoH 解析器、内部 DNS 策略拦截与终端 DNS 设置核对，并记录覆盖缺口。
- 解析器在转发模式下把查询源显示为上游/解析器自身而非终端客户端：在客户端侧解析器或 DHCP/代理/终端日志采集，或通过 NAT/DHCP 关联回溯客户端；否则按客户端聚合会集中到少数转发器，无法定位主机。
- `zeek-cut` 不存在/报错：未安装 Zeek 工具或 `<LOG_PATH>` 不是 `dns.log`；按 `#fields` 表头用 awk/python 解析，确认日志是否被压缩（先解压到临时副本），不把空 TSV 当成无查询。`#fields` 字段名在版本间可能是 `TTLs`/`TTL`，按实际表头读取。
- 第 5 段 BIND awk 无输出：日志行格式与示例不同（如 `queries: info: client ...` 中 `client` 后地址/端口格式变化、RFC 5011/后缀不同）、Unbound/dnsmasq 不是同一格式；打印原始日志 5 行并调整正则，不要用空结果下结论。
- `tshark` 解析不到 DNS：抓包被截断、非 53 端口上的自定义 DNS、TLS/443 DoH、或端口不是 53；用 `-q -z io,phs` 看协议分层，对自定义端口加 `-d tcp.port==<PORT>,dns`（仅当确认是 DNS 时），DoH 只能看 TLS 连接元数据。
- Windows `Get-DnsServerDiagnostics` 报模块/角色不存在：主机未安装 DNS Server 角色或 PowerShell 模块未加载；改在 DNS 服务器角色主机上检查，或在客户端侧用 Sysmon 22/解析器上游日志，不安装角色到非授权主机。属性名在不同版本可能不同（`Queries`/`QueryLog`/`QueryLogFileName` 等），以实际 `Format-List` 输出为准。
- Sysmon 22 查询为空：Sysmon 未启用 22、配置过滤掉了 DNS、日志轮转或查询时间窗不含事件；核对 `Get-WinEvent -ListLog 'Microsoft-Windows-Sysmon/Operational'` 与配置。`QueryStatus` 在部分版本可能为数值 `3` 或字符串 `0x3`，代码同时兼容；`QueryResults` 对负回答可能为空或 `-`。
- 日志与流量时间不一致/时区：Zeek `ts` 为 epoch UTC，BIND/Windows 日志为本地时间，Sysmon 为本地时间；聚合前统一时区，时间偏差会导致客户端/域名归并错误。
- 统计被 NAT/代理聚合：大量终端共享解析器或 NAT 出口时 `id.orig_h` 可能是解析器/网关地址而非终端；按流/端点或内部解析器分层部署采集，缺客户端映射时明确标注是“仅解析器视角”。
- 误判风险：长域名不等同于隧道（合法 CDN/反垃圾/遥测/证书域名可能超过 50 字节）；TXT 查询不等同于隧道（SPF/DKIM/邮件验证、安全信誉服务）；高 NXDOMAIN 不等同于 DGA/隧道（搜索域错误、用户输入错误域名）。必须以父域、客户端角色、时段与多指标组合判断，不发送主动探测验证。

## 对应事件与日志字段

- Zeek `dns.log`（`<LOG_PATH>`）：
  - 通用字段：`ts`、`uid`、`id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p`、`proto`、`trans_id`、`rtt`、`query`、`qclass`、`qclass_name`、`qtype`、`qtype_name`、`rcode`、`rcode_name`、`AA`、`TC`、`RD`、`RA`、`Z`、`answers`、`TTL`/`TTLs`、`rejected`。
  - 字段存在性与类型随 Zeek 版本变化；`qtype_name` 常见 `A`/`AAAA`/`TXT`/`NULL`/`CNAME`/`MX`/`PTR`/`HTTPS`/`SVCB`，`rcode_name` 常见 `NOERROR`/`NXDOMAIN`/`SERVFAIL`/`REFUSED`；`answers` 形式如 `1.2.3.4,<TXT payload>`（按现场日志核对，不写入真实内容）。
  - `weird.log` 可能含 `dns_unmatched_reply`、`bad_DNS_Truncated` 等异常事件，可作为辅助；并非所有隧道都会触发 weird 事件。
- 解析器日志（`<LOG_PATH>`）：
  - BIND 9 query log：时间戳、`client @0x... <CLIENT_IP>#<PORT> (<QUERY_NAME>): query: <QUERY_NAME> IN <TYPE> <FLAGS>`；启用方式与格式说明见 BIND 9 ARM。
  - Unbound 查询日志：时间戳、`info:`、客户端地址、查询名、类型、类（具体顺序与字段随版本/`log-queries` 配置）；dnsmasq：`query[TYPE] <NAME> from <CLIENT_IP>`（`log-queries` 开启时）。
  - Windows DNS Server：诊断日志文件（`QueryLogFileName` 配置，路径占位 `<LOG_PATH>`）或 ETW/Analytical 日志，事件号与字段需按 Server 版本核对（`<EVENT_ID>` 占位）；`Get-DnsServerDiagnostics` 仅显示开关状态。
- Suricata EVE JSON（`<LOG_PATH>`，`event_type == "dns"`）：`dns.type`（`query`/`answer`）、`dns.rrname`、`dns.rrtype`、`dns.rcode`、`dns.id`、`dns.answers`（版本字段核对）；`alert` 事件的 `alert.signature_id` 可映射 `<EVENT_ID>`。
- 端点：
  - Sysmon `Microsoft-Windows-Sysmon/Operational` 事件 `22`：`QueryName`、`QueryType`、`QueryStatus`、`QueryResults`、`Image`、`ProcessGuid`、`ProcessId`、`User`；事件 `1` 可用于关联发起进程与命令行；字段类型在事件 XML 中均为文本。
  - Linux 客户端侧可查 `systemd-resolved` 状态/日志（`journalctl -u systemd-resolved`，需配置查询日志）或 `resolvectl` 缓存状态；字段与可用性随发行版变化，非本卡默认依赖。
- 规则路径占位 `<RULE_PATH>`；日志路径占位 `<LOG_PATH>`；事件号占位 `<EVENT_ID>`。

## 来源与许可

- Zeek 官方日志文档 `dns.log`：<https://docs.zeek.org/en/master/logs/dns.html>；Zeek `zeek-cut` 工具说明见 Zeek 官方文档/仓库：<https://docs.zeek.org/>。版本：现行在线文档；取得时间：2026-12-24；许可：Zeek 为 BSD。
- Wireshark/tshark 显示过滤器与 DNS 字段参考：<https://www.wireshark.org/docs/dfref/d/dns.html>；Suricata EVE JSON 输出文档：<https://docs.suricata.io/en/latest/output/eve/json-output.html>。版本：现行在线文档；取得时间：2026-12-24；许可：Wireshark GPL-2.0-or-later（文档按站点条款），Suricata GPL-2.0（文档按上游条款）。
- ISC BIND 9 官方文档（日志分类与查询日志格式）：<https://bind9.readthedocs.io/>；NLnet Labs Unbound 文档（`log-queries`）：<https://unbound.docs.nlnetlabs.nl/>；dnsmasq 官方文档：<https://thekelleys.org.uk/dnsmasq/docs/dnsmasq-man.html>。版本：现行文档；取得时间：2026-12-24；许可：BIND 为 MPL-2.0，Unbound 为 BSD，dnsmasq 为 GPL-2.0/GPL-3.0（按上游说明）；仅引用配置项与日志格式事实。
- Microsoft Learn：`Get-DnsServerDiagnostics`（<https://learn.microsoft.com/powershell/module/dnsserver/get-dnsserverdiagnostics>）、`Get-DnsClientCache`（<https://learn.microsoft.com/powershell/module/dnsclient/get-dnsclientcache>）、Sysmon DNS 查询事件文档（<https://learn.microsoft.com/sysinternals/downloads/sysmon>）。版本：现行在线文档；取得时间：2026-12-24；许可：Microsoft 文档按站点条款；适用条件：Windows DNS Server/客户端与已部署 Sysmon 版本。
- 项目补写命令、统计脚本与阈值说明为 MIT 许可，见 [来源及许可说明](../参考资料/来源说明/本项目自写片段.md)；相关卡：[代理与隧道流量特征](流量特征.md)、[监听端口与外联异常](监听与外联.md)、[C2 通道检测对照](../后渗透检查卡/C2通道.md)、[DNS异常](../网络检查卡/DNS异常.md)。

## 证据状态

证据状态：文档核对。Zeek `dns.log` 字段、tshark 过滤字段、BIND/Unbound/dnsmasq 查询日志格式、Windows DNS 命令与 Sysmon 22 字段对照官方文档核对；未在授权解析器/客户端运行统计脚本，未采集真实或合成查询日志做阈值回归，未验证各版本事件号与字段差异。上线前需在隔离测试环境用合成 DNS 流量核对脚本输出并做误报基线。
