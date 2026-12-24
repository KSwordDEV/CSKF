# Suricata EVE 日志分析（R-PROTO-13）

- 服务：Suricata 日志（EVE JSON） ｜ 端口：— ｜ 动作：统计事件类型、提取 alert/http/dns 字段、读取 fast.log 与 stats.log ｜ 工具：`python3`、`grep`、`cat` ｜ 适用系统与版本：Linux，Suricata 7.x–8.x（eve.json NDJSON） ｜ 前提：一次 Suricata 运行产生的 `-l` 输出目录（`eve.json`、`fast.log`、`stats.log`）；`eve.json` 是 NDJSON（每行一个 JSON 对象），不是数组 ｜ 占位符：`<OUTDIR>`、`<EVENT>` ｜ 证据状态：靶场实测

## 事件类型与计数

`python3 -c "import json,collections; c=collections.Counter(json.loads(l)['event_type'] for l in open('<OUTDIR>/eve.json')); print(c.most_common())"`
条件：需要统计 eve.json 中各事件类型的数量时使用。
作用：逐行 `json.loads` 取 `event_type` 计数，`most_common()` 按数量降序输出。
`grep '"event_type":"<EVENT>"' <OUTDIR>/eve.json | head -3`
条件：只需要粗略看某类事件的原始行时使用。
作用：字段固定在第一层，可直接字符串匹配；`head -3` 只看前 3 条（事件类型如 `alert`、`http`、`dns`）。

判读：常见 `event_type` 有 `alert`、`anomaly`、`dns`、`fileinfo`、`flow`、`http`、`smb`、`ssh`、`stats`、`tls`、`websocket`；各类型计数应与 `stats.log` 的 `detect.alert`、`app_layer.flow.*` 对得上。TLS SNI 规则未触发时先确认客户端是否真的发送了 SNI（直连 IP 不发 SNI）。

## 提取告警字段

`python3 -c "import json; [print(e['timestamp'], e['alert'].get('signature_id'), e['alert'].get('signature'), e.get('src_ip'), e.get('dest_ip'), e.get('dest_port')) for e in map(json.loads, open('<OUTDIR>/eve.json')) if e['event_type']=='alert']"`
条件：需要列出告警的时间、sid、标题与五元组时使用。
作用：筛 `event_type=='alert'`，从 `alert` 对象取 `signature_id`/`signature`，`src_ip`/`dest_ip`/`dest_port` 在最外层，用 `.get()` 容忍缺省字段。

判读：告警字段结构为 `event_type`、`alert.signature`、`alert.signature_id`、`alert.category`、`alert.severity`、`alert.action`；`src_ip`/`dest_ip`/`src_port`/`dest_port` 在最外层。

## 各协议事件的关键字段

`python3 -c "import json; [print(e['src_ip'], e['http']['hostname'], e['http']['url'], e['http']['http_method'], e['http']['status']) for e in map(json.loads, open('<OUTDIR>/eve.json')) if e['event_type']=='http']"`
条件：提取 HTTP 事件关键字段时使用。
作用：筛 `event_type=='http'`，从 `http` 对象取 `hostname`、`url`、`http_method`、`status`。
`python3 -c "import json; [print(d['type'], d['rrname'], d.get('rcode','')) for d in (e['dns'] for e in map(json.loads, open('<OUTDIR>/eve.json')) if e['event_type']=='dns')]"`
条件：提取 DNS 事件关键字段时使用。
作用：筛 `event_type=='dns'`，从 `dns` 对象取 `type`、`rrname`、`rcode`（`rcode` 仅应答才有，用 `.get()`）。

判读：HTTP 事件含 `http.hostname`、`http.url`、`http.http_method`、`http.http_user_agent`、`http.status`、`http.protocol`；DNS 事件含 `dns.type`、`dns.id`、`dns.rrname`、`dns.rrtype`、`dns.rcode`、`dns.answers`；TLS 事件含 `tls.sni`、`tls.issuerdn`、`tls.ja3`；flow 事件含 `flow.src_ip`、`flow.dest_ip`、`flow.pkts_toserver`、`flow.bytes_toserver`、`flow.age`。

## fast.log 与 stats.log

`cat <OUTDIR>/fast.log`
条件：需要快速浏览告警摘要时使用。
作用：fast.log 一行一条告警，格式为 `[**] [sid:rev:分类] 标题 [**] [Priority] [**] {TCP} src:port -> dst:port`。
`grep -E '^(decoder\.pkts|tcp\.sessions|flow\.total|detect\.alert|app_layer\.flow)' <OUTDIR>/stats.log`
条件：需要从统计快照中取关键计数时使用。
作用：stats.log 是 `key=value` 形式的统计快照，`grep -E` 只保留包解码、TCP 会话、流总数、告警数与应用层协议计数行。

判读：`detect.alert` 为匹配告警数，`app_layer.flow.*` 为各协议流数（如 `http`、`tls`、`ssh`、`smb`、`websocket`、`dns_udp`/`dns_tcp`）。

## Python 单行过滤（不用 jq）

`python3 -c "import json,collections; c=collections.Counter(e['alert']['signature'] for e in map(json.loads, open('<OUTDIR>/eve.json')) if e['event_type']=='alert'); print(c)"`
条件：环境没有 jq、需要按告警标题去重计数时使用。
作用：用 `collections.Counter` 按 `alert.signature` 聚合，输出每条规则标题的命中次数。

## 预期输出与失败分支

- `json.decoder.JSONDecodeError` → `eve.json` 最后一行可能在摘要完成前被截断（进程被杀），逐行 `try/except` 跳过。
- 字段 `KeyError` → 该协议事件里字段可缺省（例如 dns 的 `rcode` 只有应答才有），用 `.get()`。
- 统计数与 `fast.log` 行数不一致 → `alert` 事件里同一告警会有多次（每个匹配包一条）；去重应看 `signature_id`。
- 规则已加载却没告警 → 看 `stats.log` 的 `decoder` 是否解出了对应协议层；解法见 [Suricata运行.md](Suricata运行.md)。

## 对应检测观测

- 把 `alert.signature_id` 与本地规则 sid 对照（自定义规则常用 1000000–1999999 范围），可做命中回查。
- `flow.pkts_toserver >> flow.pkts_toclient` 且字节数不对称为典型单向/失联连接，常与端口探测或已失效隧道相关。

## 来源与许可

- 命令来自 Suricata 8.x 实测与 EVE JSON 文档；Suricata 为 GPL-2.0；卡片为项目补写，MIT 许可。
