# DNS 隧道与异常查询检测（B-NET-02）

从 Zeek `dns.log` 与 Suricata EVE JSON 提取长域名、高频 TXT/NULL 查询、高熵编码标签与查询量突增特征，给出 Suricata 规则方向与判据、误报和调优。只做离线分析与规则编写，不主动解析恶意域名或发起隧道连接。

适用系统与版本：Zeek 6.x–7.x、Suricata 8.0.2、jq、awk、Python 3.x ｜ 权限与前提：DNS 日志或离线 PCAP 的读取权限；规则命中需启用 Suricata `dns` 应用协议解析与 `dns.query`  sticky buffer ｜ 完整命令：`zeek-cut`、`jq`、`awk`、`suricata -T/-r`、`python3` ｜ 预期输出或字段样例：`query`、`qtype_name`、`rcode_name`、`dns.rrname`、`dns.rrtype`、`dns.rcode`；长标签/高熵/高频 TXT 告警 ｜ 失败或空结果判据：`dns.log` 无记录先核对解析器是否被动镜像或 DNS 日志开启；规则 `suricata -T` 报未知关键字需按版本调整 ｜ 对应事件与日志字段：Zeek `dns.log`、Suricata `event_type=dns`；DNS Server 日志事件号写卡时核对；`<LOG_PATH>`、`<RULE_PATH>`、`<EVENT_ID>` ｜ 来源与许可：Zeek、Suricata 官方文档（2026-12-24 核对）＋项目自写规则 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- Zeek 6.x–7.x 的 `dns.log`（字段 `query`、`qtype_name`、`rcode_name`、`answers`）；Suricata 8.0.2 的 EVE `dns` 事件与 `dns.query` 规则关键字。
- 库内参考：[Book of Zeek：离线处理、conn.log、dns.log 与字段定义](../参考资料/来源说明/Book%20of%20Zeek：离线处理、conn.log、dns.log%20与字段定义.md)、[Zeek协议日志与日志框架](../参考资料/来源说明/Zeek协议日志与日志框架.md)、[Suricata 8.0.2：EVE JSON 输出与字段格式](../参考资料/来源说明/Suricata%208.0.2：EVE%20JSON%20输出与字段格式.md)、[tcpdump 与 libpcap 过滤表达式官方手册](../参考资料/来源说明/tcpdump%20与%20libpcap%20过滤表达式官方手册.md)。
- Windows DNS Server 的审计日志可作为补充，但事件号与字段随版本不同，写卡时核对，不直接套用本卡 Suricata 规则。

## 权限与前提

- 只读分析 `<LOG_PATH>` 中的历史日志或 `<PCAP_PATH>`，输出统计表到 `<OUT>`；不向真实递归解析器发送测试查询。
- 占位符：`<LOG_PATH>`、`<PCAP_PATH>`、`<OUT>`、`<RULE_PATH>`、`<TARGET_IP>`、`<DOMAIN>`、`<EVENT_ID>`。
- 规则 SID 使用本地自定义段（示例 9002xxx），部署前避免与现有规则集冲突。

## 完整命令

Zeek 与 Suricata 日志离线筛查：

```bash
# 1) 裁切 dns.log 关键字段并去掉 # 注释行。
zeek-cut ts id.orig_h id.resp_h query qtype_name rcode_name < <LOG_PATH>/dns.log |
    grep -v '^#' > <LOG_PATH>/dns_fields.tsv

# 2) 长域名、TXT/NULL 与异常返回码初筛（列序对应上面的 zeek-cut）。
awk -F'\t' 'length($4) >= 60 || $5=="TXT" || $5=="NULL" || $6=="NXDOMAIN" {print}' <LOG_PATH>/dns_fields.tsv |
    head -50

# 3) 按源 IP 统计每分钟查询量与唯一域名数，识别突增与高频唯一子域。
awk -F'\t' '{min=substr($1,1,16); k=$2"\t"min; n[k]++; q[k"\t"$4]=1}
            END {for (k in n) print k, "queries="n[k]}' <LOG_PATH>/dns_fields.tsv |
    sort -k3,3nr | head -30

# 4) Suricata EVE JSON 中筛出 dns 事件的查询名、类型与返回码。
jq -r 'select(.event_type=="dns") | select(.dns.type=="query") |
       [.timestamp,.src_ip,.dest_ip,.dns.rrname,.dns.rrtype,.dns.rcode] | @tsv' <LOG_PATH>/eve.json |
    head -50

# 5) 高熵标签计算示例（仅对域名标签做字符分布统计，不解析IP、不联网）。
python3 - <<'PY'
import math, sys
from collections import Counter
def entropy(s):
    return -sum(c / len(s) * math.log2(c / len(s)) for c in Counter(s).values())
for line in sys.stdin:
    q = line.strip().split('\t')[0]
    labels = q.split('.')
    if not labels:
        continue
    top = max(labels, key=entropy)
    if len(top) >= 20 and entropy(top) >= 4.2:
        print(f"{q}\tlabel={top}\tlen={len(top)}\tentropy={entropy(top):.2f}")
PY
```

Suricata 规则样例（写入 `<RULE_PATH>/dns_tunnel.rules`，语法按 Suricata 8.0.2）：

```suricata
# 长编码标签（连续 30 字符以上字母数字/Base32/Base64 类标签叠加至少两层子域）。
alert dns $HOME_NET any -> any any (msg:"SUSPICIOUS DNS long encoded labels"; dns.query; content:"."; pcre:"/(?:[A-Za-z0-9_-]{30,}\.){2,}/i"; threshold:type limit, track by_src, count 1, seconds 60; sid:9002001; rev:1;)

# 高频 TXT 查询（可能是 DNS 隧道数据回传），按源 IP 阈值触发。
alert dns $HOME_NET any -> any any (msg:"SUSPICIOUS DNS TXT high frequency"; dns.query; dns.opcode; content:"0"; pcre:"/[A-Za-z0-9+\/=]{40,}/"; threshold:type threshold, track by_src, count 20, seconds 60; sid:9002002; rev:1;)

# 异常 NULL 记录类型查询（部分隧道工具使用 NULL 记录承载数据）。
alert dns $HOME_NET any -> any any (msg:"SUSPICIOUS DNS NULL record query"; dns.query; pcre:"/\x00/"; sid:9002003; rev:1;)

# 非授权解析器直连 53/853（需按实际内部 DNS 网段调整 EXTERNAL_DNS）。
alert dns $HOME_NET any -> ![$DNS_SERVERS] any (msg:"SUSPICIOUS DNS direct outbound query"; threshold:type limit, track by_src, count 1, seconds 300; sid:9002004; rev:1;)
```

```bash
# 规则语法与加载校验（不产生告警动作）。
suricata -T -S <RULE_PATH>/dns_tunnel.rules
suricata -r <PCAP_PATH> -l <OUT> -S <RULE_PATH>/dns_tunnel.rules
```

参数就地说明：`zeek-cut` 列名取自 `#fields`，`awk` 按列号裁切，版本差异需先核对；`jq` 的 `select(.dns.type=="query")` 只看查询事件，避免把权威应答重复计入；`pcre` 中 `(?:[A-Za-z0-9_-]{30,}\.){2,}` 匹配至少两层超长标签，`threshold:type threshold, track by_src, count 20, seconds 60` 表示同一源 60 秒内第 20 次命中才告警，`type limit` 用于长域名类只报一次；`suricata -T` 只做规则测试加载。

## 预期输出或字段样例

```text
<TS>  <CLIENT_IP>  <RESOLVER_IP>  a1b2c3d4e5f6g7h8.i9j0k1l2m3n4o5p6.<DOMAIN>  TXT  NOERROR
<TS>  <CLIENT_IP>  <RESOLVER_IP>  <RANDOM_40_CHAR_LABEL>.<DOMAIN>              A    NXDOMAIN
```

```text
<TS>  <CLIENT_IP>  <RESOLVER_IP>  <RANDOM_40_CHAR_LABEL>.<DOMAIN>  TXT  NOERROR
```

```text
<DOMAIN>\tlabel=<RANDOM_40_CHAR_LABEL>\tlen=40\tentropy=4.87
```

判读要点：
- 单条长域名不等于隧道；需要组合特征：同一可注册域下大量唯一子域、子域标签长度与香农熵显著高于基线、TXT/NULL 占比上升、固定小间隔高频查询、NXDOMAIN 比例突增或响应体积异常。
- 编码识别：Base32 常见 `[A-Z2-7]{16,}` 且长度多为 8 的倍数，Base64/Base64URL 常见大小写混排与 `=`/`-`/`_` 结尾，十六进制为 `[0-9a-f]{32,}`；与合法 CDN/DNSSEC 记录区分。
- 直连外部解析器（绕过内部 DNS）通常伴随加密 DNS（DoT 853/tcp、DoH 443/tcp）或 UDP 53，需与 [流量基线](流量基线.md) 和防火墙策略对照。

## 失败或空结果判据

- `dns.log` 不存在或为空 → 未开启 DNS 日志、抓包点不在 DNS 路径上或仅捕获加密 DNS；先核对捕获取证点与 `zeek -r` 输出。
- `zeek-cut` 输出列错位 → `dns.log` 版本字段顺序不同，先读 `head -2 <LOG_PATH>/dns.log` 的 `#fields`；`answers` 等列表字段含逗号，避免用简单 `awk` 列号切分。
- `jq` 报 `parse error` → `eve.json` 含非 JSON 行或文件被截断；先核对文件完整性。
- `suricata -T` 报 `unknown keyword "dns.opcode"` 或 `dns.query` → 规则关键字与 Suricata 版本不匹配，按本机 `--build-info` 与文档调整（可将 opcode 条件移除后用 `rrtype` 字段代替）。
- 第 3 条 NULL 规则用 `pcre:"/\x00/"` 在文本域名上通常不会命中，因为 NULL 类型应匹配 `dns.rrtype` 字段而非查询名中的 NUL 字节；部署前按 Suricata 8.0.2 实际 EVE 字段与规则关键字核对并改写，不要直接上线该条。
- 规则零命中 → 不代表无隧道，可能是加密 DNS、域名走内部解析器但日志未导出，或阈值过高；结合被动 DNS 与端点进程网络日志核对。

## 判据、误报与调优

- 判据：单个源 IP 在 10 分钟窗口内对同一可注册域的唯一子域数、查询频率、平均标签熵、TXT/NULL 占比同时超过该网段基线 P99，且未命中已知合法服务清单，判为高可疑；单项偏离仅作线索。
- 误报：CDN 与云服务动态子域、反垃圾/信誉查询、DNSSEC 相关记录、安全厂商沙箱探测、软件更新与遥测域名；终端基线中合法高熵域名（如对象存储 URL）应建白名单。
- 调优：先以 `threshold:type limit` 低噪声规则收集候选域，再对候选域做时间窗聚合与白名单收敛；把阈值改为按网段基线计算的分位数，避免固定长度/固定次数在大网环境中产生大量误报；加密 DNS 盲区需通过网络策略与主机遥测补齐。

## 对应事件与日志字段

- Zeek `dns.log`（`<LOG_PATH>`）：`ts`、`uid`、`id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p`、`proto`、`trans_id`、`query`、`qclass`、`qclass_name`、`qtype`、`qtype_name`、`rcode`、`rcode_name`、`AA`、`TC`、`RD`、`RA`、`Z`、`answers`、`TTLs`、`rejected`。
- Suricata EVE JSON（`<LOG_PATH>/eve.json`）：`event_type="dns"`、`timestamp`、`src_ip`、`src_port`、`dest_ip`、`dest_port`、`proto`、`dns.type`（`query`/`answer`）、`dns.id`、`dns.rrname`、`dns.rrtype`、`dns.rcode`、`dns.rdata`、`dns.opcode`、`dns.flags`、`alert.signature_id`、`alert.signature`。
- 主机侧与 DNS 服务：Windows DNS Server 日志与 Sysmon 22（DNS query，字段 `QueryName`、`QueryType`、`InitiatedByProcessId`）<EVENT_ID> 写卡时核对；`<EVENT_ID>` 与 `<LOG_PATH>` 统一作为关联占位符。

## 来源与许可

- 来源：Zeek Project，Book of Zeek `dns.log` 字段 <https://docs.zeek.org/en/current/logs/dns.html>；Open Information Security Foundation，Suricata 8.0.2 EVE JSON 与 DNS 规则关键字 <https://docs.suricata.io/en/suricata-8.0.2/rules/dns-keywords.html>；库内登记见 [Book of Zeek：离线处理、conn.log、dns.log 与字段定义](../参考资料/来源说明/Book%20of%20Zeek：离线处理、conn.log、dns.log%20与字段定义.md)、[Suricata 8.0.2：EVE JSON 输出与字段格式](../参考资料/来源说明/Suricata%208.0.2：EVE%20JSON%20输出与字段格式.md)。版本：Zeek 6.x–7.x、Suricata 8.0.2；取得时间：2026-12-24；许可：Zeek 与 Suricata 文档许可见库内登记说明、Suricata 文档单独许可待核对，仅作事实核对；本卡自写规则采用 MIT；适用条件：授权 DNS 日志与 PCAP 的离线分析与规则设计。
- 项目补写部分：MIT，见 [来源及许可说明](../参考资料/来源说明/本项目自写片段.md)。
- 库内相关：[流量基线](流量基线.md)、[TLS指纹](TLS指纹.md)、[SMB检测](SMB检测.md)。

## 证据状态

证据状态：文档核对。字段名、规则关键字与判据按官方文档核对，规则未在隔离靶场用真实隧道流量验证。
