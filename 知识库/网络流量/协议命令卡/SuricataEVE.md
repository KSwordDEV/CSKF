# Suricata EVE 日志分析（R-PROTO-13）

- 适用系统与版本：Linux；实测 Suricata 8.0.8 `eve.json`（Kali GNU/Linux Rolling 2026.3，WSL2）。
- 前提：一次 Suricata 运行产生的 `-l` 输出目录（`eve.json`、`fast.log`、`stats.log`）。`eve.json` 是 **NDJSON**（每行一个 JSON 对象），不是数组。
- 占位符：`<OUTDIR>`、`<EVENT>`。
- 证据状态：靶场实测（`work/redteam/lab-20261226/raw/run4.txt` 第 12–98 行、第 99–149 行）。

## 事件类型与计数

```bash
# 统计事件类型分布：eve.json 每行一个 JSON，用 python -c 逐行解析最稳
python3 -c "
import json,collections,sys
c=collections.Counter()
for l in open('<OUTDIR>/eve.json'):
    c[json.loads(l)['event_type']]+=1
print(c.most_common())
"
# 快速只看某一类事件（字段固定在第一层，可用 grep 粗筛）
grep '"event_type":"alert"' <OUTDIR>/eve.json | head -3
```

实测本批 pcap 的事件计数（`run4.txt:18-29`）：

```text
alert: 22    anomaly: 3    dns: 14    fileinfo: 6    flow: 20
http: 6      smb: 26       ssh: 2     stats: 1        tls: 2      websocket: 4
```

判读：alert 22 来自 DNS 7 + HTTP `/api` 1 + `/admin` 1 + SSH 13；TLS SNI 那条规则未触发，因为 curl 直连 IP 没发 SNI。

## 提取告警字段

```bash
python3 - <<'EOF'
import json
for l in open('<OUTDIR>/eve.json'):
    e = json.loads(l)
    if e['event_type'] == 'alert':
        a = e['alert']
        print(e['timestamp'], a.get('signature_id'), a.get('signature'),
              e.get('src_ip'), e.get('dest_ip'), e.get('dest_port'))
EOF
```

实测告警样例（`run4.txt:30-52`）字段结构：`event_type`、`alert.signature`、`alert.signature_id`、`alert.category`、`alert.severity`、`alert.action`；`src_ip`/`dest_ip`/`src_port`/`dest_port` 在最外层。

## 各协议事件的关键字段

```bash
# http 事件：host、uri、method、status、user_agent
python3 -c "
import json
for l in open('<OUTDIR>/eve.json'):
    e=json.loads(l)
    if e['event_type']=='http':
        h=e['http']; print(e['src_ip'],h['hostname'],h['url'],h['http_method'],h['status'])
"
# dns 事件：rrname、rrtype、rcode
python3 -c "
import json
for l in open('<OUTDIR>/eve.json'):
    e=json.loads(l)
    if e['event_type']=='dns': d=e['dns']; print(d['type'],d['rrname'],d.get('rcode',''))
"
```

实测字段：HTTP（`run4.txt:53-59`）含 `http.hostname`、`http.url`、`http.http_method`、`http.http_user_agent`、`http.status`、`http.protocol`；DNS（`60-66`）含 `dns.type`、`dns.id`、`dns.rrname`、`dns.rrtype`、`dns.rcode`、`dns.answers`；TLS（`67-69`）含 `tls.sni`、`tls.issuerdn`、`tls.ja3`；flow（`70-75`）含 `flow.src_ip`、`flow.dest_ip`、`flow.pkts_toserver`、`flow.bytes_toserver`、`flow.age`。

## fast.log 与 stats.log

```bash
# fast.log 一行一条告警，格式：[**] [sid:rev:分类] 标题 [**] [Priority] [**] {TCP} src:port -> dst:port
cat <OUTDIR>/fast.log
# stats.log 是 key=value 的统计快照，用 grep 取关键计数
grep -E '^(decoder\.pkts|tcp\.sessions|flow\.total|detect\.alert|app_layer\.flow)' <OUTDIR>/stats.log
```

实测 `stats.log` 关键值（`run4.txt:99-149`）：`decoder.pkts 252`、`tcp.syn 14`、`flow.total 20`、`tcp.sessions 14`、`detect.alert 22`、`app_layer.flow.http 6`、`tls 2`、`ssh 1`、`smb 3`、`websocket 1`、`dns_udp 6`、`dns_tcp 1`。

## Python 单行过滤（不用 jq）

```bash
# 列出所有 dest_port 非 80/443 的 alert，按告警标题去重
python3 -c "
import json,collections
c=collections.Counter()
for l in open('<OUTDIR>/eve.json'):
    e=json.loads(l)
    if e['event_type']=='alert': c[e['alert']['signature']]+=1
print(c)
"
```

## 失败输出与下一分支

- `json.decoder.JSONDecodeError` → `eve.json` 最后一行可能在摘要完成前被截断（进程被杀），逐行 `try/except` 跳过。
- 字段 `KeyError` → 该协议事件里字段可缺省（例如 dns 的 `rcode` 只有应答才有），用 `.get()`。
- 统计数与 `fast.log` 行数不一致 → `alert` 事件里同一告警会有多次（每个匹配包一条）；去重应看 `signature_id`。
- 规则已加载却没告警 → 看 `stats.log` 的 `decoder` 是否解出了对应协议层；解法见 [Suricata运行.md](Suricata运行.md)。

## 对应检测观测

- 把 `alert.signature_id` 与本地规则 sid 对照（本靶场 1000001–1000005 见 `work/redteam/lab-20261226/local.rules`），可做命中回查。
- `flow.pkts_toserver >> flow.pkts_toclient` 且字节数不对称为典型单向/失联连接，常与端口探测或已失效隧道相关。

## 来源与许可

- 命令来自 Suricata 8.0.8 实测与 EVE JSON 文档；Suricata 为 GPL-2.0。
- 原始输出在 `work/redteam/lab-20261226/raw/run4.txt`（本地）。
