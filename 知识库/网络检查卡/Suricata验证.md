# Suricata 规则验证（B-NET-13）

适用系统与版本：Suricata 6.0.x/7.0.x（`suricata -T`、`-r` 离线回放）、Scapy 2.5+（Python 3.9+）、tcpdump/tshark、jq 1.6+ ｜ 权限与前提：离线 pcap 回放与规则校验不需要网络权限；在隔离授权环境内生成测试 pcap 与规则；不得向生产流量或外部目标发包 ｜ 完整命令：`suricata -T -S <RULE_PATH>`、`suricata -r <PCAP_PATH> -l <OUT_DIR> -S <RULE_PATH>`、Scapy 构造合成包、`jq` 提取 `eve.json` 命中与误报 ｜ 预期输出或字段样例：`-T` 返回 `Configuration provided was successfully loaded`；回放后 `eve.json` 出现目标 `alert.signature_id`/`signature`；合法样本不命中 ｜ 失败或空结果判据：规则语法错误、`app-layer` 协议未识别、pcap 源目网段不匹配 `$HOME_NET`、阈值计数不足、回放后 `stats` 丢包为 0 但无 alert ｜ 对应事件与日志字段：Suricata `eve.json`（`event_type=alert`、`alert.signature`、`alert.signature_id`、`alert.category`、`alert.severity`、`src_ip`/`dest_ip`、`flow_id`）、`fast.log`、`stats.log`；规则文件 `<RULE_PATH>` ｜ 来源与许可：Suricata 官方文档（规则测试、离线模式、默认规则）、Scapy 文档、MITRE ATT&CK；文档核对 ｜ 证据状态：文档核对

## 适用系统与版本

- Suricata 7.0/6.0：`-T` 仅做配置与规则加载校验（`-T -S` 可只测指定规则）；`-r <pcap>` 离线读取 pcap；`-l` 指定日志输出目录；`-k none` 可在测试包校验和不正确时保留包。
- 默认输出文件：`eve.json`、`fast.log`、`stats.log`、`suricata.log`（`-l` 目录下），启用 `unix-command` 时额外有 `suricata-command.socket`。
- Scapy 2.5+：可用于生成合成 TCP/UDP/DNS/HTTP/TLS 测试包并写入 pcap；纯 Python 包，不需要在目标主机上运行。
- tshark 4.x 用于确认合成 pcap 的字段确实符合预期（写规则前先核对协议字段位置）。

## 权限与前提

- 仅在隔离环境或本地目录使用；测试 pcap 与规则放在 `work/` 或临时目录，原始输出留实验目录，不写入正式卡。
- 规则验证三件事分开判断：加载成功（`-T` 无错误）、命中正确（目标样本出现 alert）、误报可控（合法样本不触发）；命中率与误报率都要记录。
- 测试前先让合成 pcap 的网段与规则变量一致（`vars.address-groups` 中 `HOME_NET`/`EXTERNAL_NET` 或使用自定义变量文件），否则规则不会进入匹配分支。

## 完整命令

### 1. 规则语法与配置校验（探索性规则先测）

```bash
# 仅校验指定规则文件（不启用其它规则）：-T 测试配置，-S 指定规则文件，-c 指定配置
suricata -T -c /etc/suricata/suricata.yaml -S <RULE_PATH> -v 2>&1 | tail -20
echo "rc=$?"

# 校验主规则目录（确认新增 sid 不与已有规则冲突）
suricata -T -c /etc/suricata/suricata.yaml 2>&1 | tail -20
echo "rc=$?"
```

参数说明：`-T` 为配置/规则测试模式；`-S <file>` 只加载该规则文件；`-c` 指定 yaml；`-v` 输出更详细加载信息。退出码 `0` 且输出含 `Configuration provided was successfully loaded` 视为通过；出现 `Rule with sid X and rev Y failed to parse` 等需按规则语法修正。

```bash
# 在上述校验基础上增加一条引导规则（仅用于离线回放验证，不改系统规则目录）
cat > <TMP_RULE_PATH> <<'EOF'
alert tcp $EXTERNAL_NET any -> $HOME_NET <TARGET_PORT> (msg:"TEST-VERIFY demo hit"; \
  flow:established,to_server; content:"TEST-MARKER"; http.uri; \
  sid:9900001; rev:1;)
EOF
# -S 只加载测试规则，避免其它规则干扰命中判断；metadata/分类可按需补
suricata -T -c /etc/suricata/suricata.yaml -S <TMP_RULE_PATH> 2>&1 | tail -5
```

### 2. 合成 pcap 构造与字段核对（Scapy）

```python
# make_test_pcap.py：生成一份合成 pcap（命中样本 + 合法对照），不访问网络
from scapy.all import Ether, IP, TCP, Raw, wrpcap, sniff
import sys

pkt_hit = (Ether()/IP(src="198.51.100.20", dst="192.0.2.10")/
           TCP(sport=40000, dport=8080, flags="PA", seq=1, ack=1)/
           Raw(b"GET /TEST-MARKER?x=1 HTTP/1.1\r\nHost: test.example\r\n\r\n"))
pkt_ok  = (Ether()/IP(src="198.51.100.20", dst="192.0.2.10")/
           TCP(sport=40001, dport=8080, flags="PA", seq=1, ack=1)/
           Raw(b"GET /health HTTP/1.1\r\nHost: test.example\r\n\r\n"))
wrpcap("<PCAP_PATH>", [pkt_hit, pkt_ok])
print("wrote", len([pkt_hit, pkt_ok]), "packets")
```

条件：仅构造文档网段 `192.0.2.0/24` 与 `198.51.100.0/24`；合成包不含真实数据。
检测/噪声：写入 `<PCAP_PATH>` 的 pcap 仅用于本机离线回放，不要映射到真实网卡或用 `sendp()` 发送。

```bash
# 用 tshark 核对合成包字段（确认 URL/端口/方向符合规则预期）
tshark -r <PCAP_PATH> -Y 'http.request' -T fields -e ip.src -e ip.dst -e tcp.dstport -e http.host -e http.request.uri
python make_test_pcap.py && echo "pcap generated"
```

### 3. 离线回放与命中/误报比较

```bash
# 回放合成 pcap，日志写入独立目录；-k none 跳过校验和检查
rm -rf <OUT_DIR> && mkdir -p <OUT_DIR>
suricata -c /etc/suricata/suricata.yaml -S <TMP_RULE_PATH> -r <PCAP_PATH> -l <OUT_DIR> -k none 2>&1 | tail -15

# 提取命中签名与五元组（命中样本）
jq -r 'select(.event_type=="alert") | [.timestamp, .src_ip, .dest_ip, .dest_port, .alert.signature_id, .alert.signature] | @tsv' <OUT_DIR>/eve.json

# 核对事件统计（是否有 packet/drop/decoder 异常）
jq -r 'select(.event_type=="stats") | .stats.capture | [.kernel_packets,.kernel_drops] | @tsv' <OUT_DIR>/eve.json | tail -3
cat <OUT_DIR>/suricata.log | tail -20

# 误报测试：去掉命中样本，只回放合法对照 pcap，alert 行数应为 0
jq -r 'select(.event_type=="alert") | .alert.signature' <OUT_DIR>/eve.json | wc -l
```

判读：命中样本应出现规则 `sid`（`alert.signature_id`）；若为 0，依次核对 `-S` 是否加载、pcap 方向（`->` 右侧 `$HOME_NET` 是否为 `192.0.2.10`）、`flow:established`（单包未建连可能不匹配流状态）、`http` 解析是否识别（端口 8080 需在 `libhtp`/`app-layer` 端口配置中，或改用 `content` 匹配原始载荷）、`-k none`。

### 4. 阈值/多头规则验证与调优记录

```bash
# 构造多包样本验证 threshold 计数（同一源 10 秒内 40 个 SYN）：
# 用 Scapy 循环生成 40 个 SYN 包写入 pcap，再回放测试规则
python - <<'PY'
from scapy.all import Ether, IP, TCP, wrpcap
pkts=[]
for i in range(40):
    pkts.append(Ether()/IP(src="198.51.100.99",dst="192.0.2.10")/
                TCP(sport=40000+i,dport=80,flags="S",seq=i))
wrpcap("<SYN_PCAP>", pkts)
print("syn packets:", len(pkts))
PY
suricata -c /etc/suricata/suricata.yaml -S <TMP_RULE_PATH> -r <SYN_PCAP> -l <OUT_DIR> -k none >/dev/null 2>&1
jq -r 'select(.event_type=="alert") | [.alert.signature_id, .alert.signature] | @tsv' <OUT_DIR>/eve.json | sort | uniq -c
```

调优记录表（写入实验记录，不写入本卡）：

| 项 | 记录内容 |
| --- | --- |
| 规则 sid/rev | `sid:9900001; rev:1` 与测试后 `rev` 递增 |
| 正样本 | 合成 pcap 路径、包数、命中 1 条、`eve.json` 字段 |
| 负样本 | 合法对照 pcap、命中 0 条 |
| 调参 | 端口/方向/阈值/流状态改动前后对比 |
| 噪声 | 同规则在真实/脱敏流量上出现的来源与数量（没有真实数据时注明未测） |
| 回归 | 改规则后重跑 `suricata -T` 与两组 pcap |

## 预期输出或字段样例

`-T` 成功输出（合成）：

```text
[12345] Configuration provided was successfully loaded. Exiting.
rc=0
```

`eve.json` 命中（合成字段）：

```text
1699900000.123456  198.51.100.20  192.0.2.10  8080  9900001  TEST-VERIFY demo hit
```

误报对照计数应为：

```text
0
```

## 失败或空结果判据

- `-T` 报规则解析失败：检查引号、转义、选项分隔与 `content` 格式；半角/全角符号、续行反斜杠后多余空格都会报错；`sid` 需唯一。
- 回放 `eve.json` 无 alert：优先检查 pcap 方向与 `$HOME_NET`/`$EXTERNAL_NET` 变量、规则是否只测 `-S`、协议端口识别（HTTP 非 80/8080 需 `app-layer.protocols.http.libhtp.*.custom` 或 `stream` 配置）；必要时 `tshark -Y <条件>` 确认包确实如预期。
- 产出为 0 字节 `eve.json`：Suricata 启动失败，看 `suricata.log` 中的配置文件路径、`default-rule-path`、权限错误。
- 负样本也命中：检查规则 `content` 过宽、缺少 `flow:established`/方向约束、`pcre` 写法；调整后用同一 pcap 回归。
- 有 alert 但 `stats` 中 `kernel_drops`>0：离线回放表明缓冲区/性能不足，测试结论不可信，需增大缓冲区或拆分 pcap 重跑。
- 仅凭合成命中不能证明生产可用：必须用脱敏真实流量或靶场流量做误报回归并记录调优。

## 对应事件与日志字段

- `eve.json`：`event_type`（`alert`/`http`/`flow`/`stats`）、`timestamp`、`flow_id`、`src_ip`、`src_port`、`dest_ip`、`dest_port`、`proto`、`alert.signature`、`alert.signature_id`、`alert.category`、`alert.severity`、`alert.action`、`http.hostname`/`http.url`、`flow.stream`、`flow.pkts_toserver`/`pkts_toclient`。
- `fast.log`：一行一告警（`[**] [sid:rev] msg [**] ...` 风格，实际格式随版本）。
- `stats.log` 与 `eve.json` 的 `stats.stats.capture.kernel_packets`/`kernel_drops`、`decoder.*`、`flow.*`。
- 测试配置：`/etc/suricata/suricata.yaml`（`vars.address-groups`、`rule-files`、`default-rule-path`、`stats.enabled`、`app-layer.protocols.http`）。
- 机制与映射见 [Suricata规则结构](../检测响应/检测工程与证据/规则工程/Suricata规则结构.md)、[规则回归](../检测响应/检测工程与证据/规则工程/规则回归.md) 与 [Suricata规则与配置拆解](../检测响应/检测工程与证据/网络检测与协议日志/拆解注释/Suricata规则与配置拆解.md)。

## 来源与许可

- Suricata 官方文档（规则测试、离线模式命令行选项、EVE JSON 输出、应用层解析配置），https://docs.suricata.io/ ；版本：6.x/7.x，取得时间 2026-12-24；许可：GPL-2.0（代码）；适用条件：对应版本命令行参数与 yaml 结构。
- Scapy 文档，https://scapy.readthedocs.io/ ；版本：2.5+，取得时间 2026-12-24；许可：GPL-2.0；适用条件：`Ether`/`IP`/`TCP`/`Raw`/`wrpcap` 接口。
- Wireshark/tshark 文档，https://www.wireshark.org/docs/ ；版本：4.x，取得时间 2026-12-24；许可：GPL-2.0-or-later；适用条件：`-Y` 与 `-T fields`。
- jq 手册，https://jqlang.github.io/jq/manual/ ；版本：1.6+，取得时间 2026-12-24；许可：MIT（工具），手册按项目声明；适用条件：EVE JSON 过滤。
- 本卡为项目整理（MIT），所有命令与示例输出为合成/文档核对，未在真实靶场运行；实测需保存原始 pcap、规则、`eve.json` 与退出码后另记证据状态。
