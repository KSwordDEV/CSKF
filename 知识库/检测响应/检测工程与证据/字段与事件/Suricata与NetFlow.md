# Suricata 与 NetFlow 字段表

适用系统与版本：Suricata 6.x–8.x（EVE JSON 输出，`eve.json`）与 NetFlow v5/v9、IPFIX 流记录（`nfdump` 等离线读取工具，版本随 nfdump 1.x 分支） ｜ 权限与前提：对 Suricata 日志目录（含 `eve.json`、`stats.log`）与 NetFlow 采集文件 `<NFCAP_FILE>` 有只读权限；跨引擎关联需确认传感器布点位置（镜像口/TAP）与时钟同步状态 ｜ 完整命令：Python 3 逐行 `json.loads` 解析 EVE NDJSON；`nfdump -r <NFCAP_FILE> -o extended` 读取 NetFlow 文件 ｜ 预期输出或字段样例：Suricata 行外层含 `timestamp`、`event_type`、`flow_id`、`src_ip`、`src_port`、`dest_ip`、`dest_port`、`proto`，告警子对象 `alert.signature_id`；NetFlow 记录含源/目的 IP 端口、协议、包数、字节数与首末包时间 ｜ 失败或空结果判据：JSONDecodeError 常为末尾半行；字段 KeyError 常为协议事件缺省字段；NetFlow 时间对不上常因 v5 `first/last` 是相对设备启动毫秒数或模板字段换算错误 ｜ 对应事件与日志字段：Suricata 用字符串 `event_type`（`alert`/`flow`/`http`/`dns` 等）区分记录，无 Windows 数字 `<EVENT_ID>`；NetFlow 以 flowset/template 与五元组+首末时间标识；文件占位 `<LOG_PATH>` ｜ 来源与许可：Suricata 官方手册与 NetFlow/IPFIX 标准（IETF RFC 3954 / RFC 7011），2026-12-24 取得；项目补写部分 MIT，详见文末 ｜ 证据状态：文档核对

## 适用系统与版本

- Suricata EVE JSON：`eve.json` 为 **NDJSON**（Newline-Delimited JSON，每行一个独立 JSON 对象），不是带 `[]` 的 JSON 数组。支持 Suricata 6.x、7.x、8.x 通用外层结构；部分协议子字段（尤其 `dns` 记录格式版本、TLS 指纹 JA3/JA3S 需配置启用）随版本与 `suricata.yaml` 中 `eve-log` 的开关变化。
- 辅助 Suricata 输出文件：同目录下 `fast.log`（单行告警摘要，非结构化但适合人工速览）、`stats.log`（定期统计快照，键值格式或 `stats` 事件流）。落盘文件路径占位 `<LOG_PATH>`。
- NetFlow / IPFIX：
  * NetFlow v5：固定格式老版本（无自定义模板，报文头含 `sys_uptime` 与 `unix_secs`/`unix_nsecs` 导出器时间），不支持 IPv6 与 L7 元数据。
  * NetFlow v9：模板（Template FlowSet）定义字段 ID 与长度，后续 Data FlowSet 按模板顺序编码，可带 Options Template（采样参数等）。
  * IPFIX（标准化协议，RFC 7011）：基于模板 + 企业私有字段 PEN（Private Enterprise Number），信息元素如 `flowStartMilliseconds`（152）/ `flowEndMilliseconds`（153）或 `flowStartSeconds`（150）/ `flowEndSeconds`（151）。不同厂商导出器（路由器/交换机/防火墙如 pfSense/软路由/硬件防火墙）字段集与采样率差异很大，先读导出器模板/字段表再写解析器。
- 占位符：`<LOG_PATH>`（`eve.json` 或目录路径）、`<NFCAP_FILE>`（NetFlow 二进制数据文件路径）、`<TARGET_IP>`、`<DOMAIN>`、`<HOSTNAME>`、`<EVENT_ID>`（替代标识见对应事件字段节）。

## 权限与前提

- 只读读取日志文件不需要 root（文件权限允许即可）；用 Python 在线监听管道消费时需先导出到文件，避免直接跑会改状态的服务命令。
- Suricata 字段开关前提（写在 `suricata.yaml` 的 `outputs: - eve-log:` 段）：
  * `event_type` 各子类型开关：`alert`、`flow`、`http`、`dns`、`tls`、`ssh`、`smb`、`fileinfo`、`anomaly`、`stats` 等可独立 `enabled: yes/no`；没启用对应子类型则 `eve.json` 里永远没有该类行，**没有 `alert` 行 ≠ 没有攻击流量，先看该规则是否加载和 `flow`/`http` 里是否有对应五元组流量**。
  * 告警内容开关：`payload: yes` 才会输出 `alert` 中的 `payload`（base64 编码载荷）；`packet: yes` 才输出完整包 `packet`。默认很多部署为省空间和脱敏关闭 `payload`/`packet`，字段缺失属配置预期。
  * `community-id: yes`（或对应配置键）才输出 `community_id`；未开启时不能用 `community_id` 做跨 Zeek/Suricata 关联。
  * IPS vs IDS：inline（IPS）模式下 `nfq`/`af-packet` copy-mode ips 才可能让 drop/reject 规则产生 `alert.action = "blocked"`；普通旁路镜像（IDS tap）模式看到攻击流量命中规则时 `alert.action` 仍是 `"allowed"`（流量本身没被 Suricata 拦截）。判「攻击被拦截还是仅告警」必须先看 Suricata 运行模式与规则动作（`alert` vs `drop`/`reject`）。
- NetFlow 采集前提：流记录是**流结束后或超时后导出**（非实时逐包）：非活跃超时（inactive timeout，常见 15–60 秒）或活跃超时（active timeout，常见 30 分钟）到期才发送记录，因此 NetFlow 入库天然滞后数秒至数十分钟；长连接会被活跃超时切成多条流记录。

## 完整命令

### 1. Suricata EVE 健康与告警快速计数（容错逐行解析）

```bash
python3 - <<'PY'
import json, collections

path = "<LOG_PATH>"  # 例如 /var/log/suricata/eve.json 或离线副本路径
counts = collections.Counter()
alerts = collections.Counter()
bad_lines = 0

with open(path, "r", encoding="utf-8", errors="replace") as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            bad_lines += 1   # 常见于最后一行未写完或进程被强杀
            continue
        et = e.get("event_type")
        counts[et] += 1
        if et == "alert":
            a = e.get("alert", {})
            alerts[(a.get("signature_id"), a.get("signature"), a.get("action"))] += 1

print("event_type counts:", counts.most_common(15))
print("bad_json_lines:", bad_lines)
print("top alerts (sid, signature, action):")
for k, v in alerts.most_common(10):
    print(" ", k, v)
PY
```

参数说明：用 `e.get(...)` 与 `a.get(...)` 替代硬下标避免缺字段抛 `KeyError`；`bad_lines` 计数能区分「偶发末尾截断」（通常 1 行）与「整文件格式不对」（大量失败行，例如拿成了 fast.log 文本文件）。

### 2. 按五元组与时间窗对齐 Suricata flow 事件与告警事件

```bash
python3 - <<'PY'
import json
from datetime import datetime

path = "<LOG_PATH>"  # eve.json 路径
TARGET_IP = "<TARGET_IP>"  # 例如 192.0.2.50；纯字符串比对前确认是IPv4无映射前缀

def parse_ts(s):
    # 兼容 Suricata iso8601 带 +0000（无冒号偏移）或带冒号偏移格式
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%f%z")

events = []
with open(path, "r", encoding="utf-8", errors="replace") as f:
    for line in f:
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        # 外层 ip 字段筛选目标主机流量
        if TARGET_IP not in (e.get("src_ip"), e.get("dest_ip")):
            continue
        if e.get("event_type") in ("alert", "flow"):
            events.append(e)

# 以 (src_ip, src_port, dest_ip, dest_port, proto) 五元组为键聚合
from collections import defaultdict
flows = defaultdict(list)
for e in events:
    key = (e.get("src_ip"), e.get("src_port"), e.get("dest_ip"), e.get("dest_port"), e.get("proto"))
    flows[key].append(e)

for key, items in list(flows.items())[:10]:
    alerts = [x for x in items if x.get("event_type") == "alert"]
    fl = [x.get("flow", {}) for x in items if x.get("event_type") == "flow"]
    print(key, "alerts=", [(a["alert"].get("signature_id"), a.get("timestamp")) for a in alerts], "flow_summaries=", len(fl))
PY
```

代码要点：Suricata 内部关联首选 `flow_id`（同一次 Suricata 进程生命周期内的流唯一 ID，`alert`、`http`、`dns`、`tls` 等事件共享同一 `flow_id`），但跨重启/跨文件需加传感器与时间范围；五元组用于跨工具（NetFlow/Zeek）关联，必须先统一方向（见后文陷阱）。

### 3. 用 nfdump 读取与过滤 NetFlow 文件

```bash
# 读取 NetFlow 文件并以扩展格式输出（nfdump -o extended 为内置输出格式）
nfdump -r "<NFCAP_FILE>" -o extended | head -30

# 仅过滤目的端口为 443 或源/目的包含目标 IP 的记录（nfdump 过滤器语法类似 tcpdump，在加载流记录后过滤）
nfdump -r "<NFCAP_FILE>" "host <TARGET_IP> and port 443" -o extended

# 统计 NetFlow 文件概要（包数/字节数/时间范围/采样信息若文件头记录则可见）
nfdump -r "<NFCAP_FILE>" -I
```

参数就地说明：`-r <NFCAP_FILE>` 指定输入的 NetFlow 数据文件（nfdump 文件格式，而不是原始文本 CSV）；`host <TARGET_IP>` 在 nfdump 记录过滤器中表示源或目的 IP 匹配（nfdump 过滤器语法基于自身 BPF 风格字段名，详见本机 `man nfdump`）；`-I` 输出文件信息统计（Informations/概要开关）。

### 4. NetFlow v5 时间戳换算校验公式（用 Python 静态换算示例）

```python
# 只演示换算逻辑，不连接任何网络设备
# NetFlow v5 头：sys_uptime（导出时设备运行毫秒数）、unix_secs（导出时刻 epoch 秒）、unix_nsecs（纳秒）
# 记录内：First（流首包时的 sys_uptime 毫秒值）、Last（流末包时的 sys_uptime 毫秒值）
sys_uptime_ms = 3600000          # 合成示例：设备启动 1 小时 = 3,600,000 ms
unix_secs = 1766599200           # 合成示例：导出时刻 epoch 秒
first_ms = 3599900               # 流首包时刻对应的设备 uptime ms（比导出早 100ms）
last_ms = 3600000                # 流末包时刻对应的设备 uptime ms

export_time_s = unix_secs        # 忽略 unix_nsecs 亚秒微调（高要求可再加 unix_nsecs/1e9）
first_epoch_s = export_time_s - (sys_uptime_ms - first_ms) / 1000.0
last_epoch_s = export_time_s - (sys_uptime_ms - last_ms) / 1000.0
print(first_epoch_s, last_epoch_s)  # 应为 1766599199.9 与 1766599200.0
```

代码说明：若错误地把 `First`/`Last` 直接当 epoch 秒（如把 `3599900` 当 epoch），换算出的日期会是 **1970 年 2 月前后**——看到 NetFlow 日志时间是 1970 年基本就是误把 uptime 毫秒当 epoch。

## 预期输出或字段样例

### 1. Suricata EVE JSON 外层公共字段

| 字段 | 类型 / 合成样例 | 含义与陷阱 |
| --- | --- | --- |
| `timestamp` | string / `"2026-12-24T08:10:05.123456+0000"` | 事件时间（ISO 8601，微秒精度，偏移常写 `+0000` 不带冒号；Suricata 配置 `sensor-timezone` 非 UTC 时偏移会不同，解析必须按 `%z` 偏移转 UTC 而非直接截前 19 位字符） |
| `flow_id` | integer（64 位无符号） / `18446744073709551000` 量级示例 | Suricata 内部流 ID。**精度陷阱**：64 位整数超过 JavaScript `Number.MAX_SAFE_INTEGER`（2^53−1 = 9007199254740991），在 Node.js 管道、某些 SIEM JSON 解析器或 Excel 里直接转 float 会丢低位精度导致关联失败——入库和比对前统一转**字符串**（Python `json.loads` 默认 int 无损，但导出给下游时要防再次浮点化） |
| `event_type` | string / `"alert"`、`"flow"`、`"http"`、`"dns"`、`"tls"`、`"ssh"`、`"smb"`、`"fileinfo"`、`"anomaly"`、`"stats"`、`"netflow"` | EVE 记录类型字符串（Suricata 原生 `<EVENT_ID>` 等价标识）。注意 `flow` 是 Suricata 自己的流汇总事件，`netflow` 是 Suricata 5 及以上实验/支持过的类 NetFlow 格式事件开关项（默认通常不开，与外部网络设备导出的标准 NetFlow 不是一回事） |
| `src_ip` / `src_port` / `dest_ip` / `dest_port` | string / `"192.0.2.10"`、`51234` | 流的五元组端点（流方向：`src` 为流发起侧）。对 `alert` 而言注意某些规则匹配响应包或规则方向写法，结合 `alert` 的 `direction`（若字段提供）或 `http`/`tls` 语义确认真实攻击发起方；`src_ip` 一般不带 `::ffff:` 前缀（以实际 JSON 字符串为准） |
| `proto` | string / `"TCP"`、`"UDP"` | **大写**协议字符串（与 Zeek `conn.log` 的小写 `tcp`/`udp` 对齐时记得 `.upper()`/`.lower()` 归一） |
| `app_proto` | string / `"http"`、`"tls"`、`"ssh"`、`"failed"`、`-` 或不存在 | 应用层协议识别结果字符串（识别失败常见 `failed` 或字段省略）；与 Zeek `conn.log` 的 `service` 列对应但取值集合不完全相同 |
| `pcap_cnt` | integer | 离线 `-r pcap` 回放时对应的包序号（从 1 开始），在线抓包模式一般不出现或另有用法 |
| `community_id` | string / `"1:..."` | IANA Flow Community ID（`0x01` 版本种子 + base64 哈希字符串，典型 `"1:S8d..."`），用于跨 Zeek/Suricata 直接关联五元组流；需双方开启且 `seed`（Suricata `community-id-seed` 与 Zeek `community_id_seed` 等参数）一致才生成相同值 |

### 2. `alert` 子对象（`event_type == "alert"`）关键字段

路径均为 JSON 内层级，如 `alert.signature_id`：

| 字段 | 类型 / 合成样例 | 含义与陷阱 |
| --- | --- | --- |
| `alert.signature_id` | integer / `2010935`（示例 sid） | 规则 SID（Suricata 签名编号）。库内示例强调去重按 sid：同一攻击流可能触发多条同 sid 告警（每个匹配包或多次检测），按 `signature_id` + `flow_id` 聚合可看受影响会话数而不是只看告警包数 |
| `alert.signature` | string / `"ET EXPLOIT Lab Synthetic Rule"` | 规则 `msg` 标题文本（规则更新 rev 时标题可能改字，稳定关联用 `signature_id`） |
| `alert.gid` / `alert.rev` | integer / `1` / `3` | 规则生成器 ID（普通 Suricata 规则 `gid` 常为 1）与规则修订版本号 `rev` |
| `alert.category` | string / `"Potentially Bad Traffic"` | 规则分类名（来自 `classification.config` 中 `classtype` 对应的描述文本，显示名可读但不是固定键） |
| `alert.severity` | integer / `1`、`2`、`3` | 告警优先级数字映射：**数字越小越严重**（常见 `1` = High、`2` = Medium、`3` = Low，源自规则 `priority` 或 classtype 默认优先级）。初学者常按 `severity` 越大越危险排序导致高危排在最后——排序用 `severity` 升序 |
| `alert.action` | string / `"allowed"` 或 `"blocked"` | 规则动作映射结果：普通旁路 IDS 的 `alert` 规则为 `"allowed"`（仅告警未阻断）；inline IPS 的 `drop`/`reject` 规则命中可为 `"blocked"`。不要把 `"allowed"` 理解为「误报放行」，它只是网络层未拦截 |
| `alert.metadata` | object（值常为**字符串数组**） | 规则 `metadata:` 键值，如 `{"signature_severity": ["Major"], "attack_target": ["Server"]}`；写程序取值时兼容 `list`（取首元素或全保留）与标量，不要直接当字符串正则 |
| `alert.payload` / `alert.packet` | base64 string（可选） | 开启 `payload`/`packet` 后输出：载荷或完整数据包的 Base64 文本；解码前注意流量脱敏与大小，离线明文日志注意访问控制 |
| `flow_id`、`community_id`、五元组 | 外层字段 | 用 `flow_id` 可在同一 `eve.json` 内把告警与后续的 `http`/`dns`/`tls`/`flow` 事件精确串起来（比用 `timestamp` 字符串相等匹配可靠得多——同一微秒内多个包时间戳不同，而 `flow_id` 完全一致） |

### 3. 常用协议子对象字段（均位于外层对应键下，字段可能因未识别/未提供而缺省）

| 事件 `event_type` | 子对象与常用字段（示例均为合成值） | 判读要点 |
| --- | --- | --- |
| `http` | `http.hostname`（`Host` 头主机名，如 `"<DOMAIN>"`）、`http.url`（URI 路径查询串）、`http.http_method`（`"GET"`/`"POST"`）、`http.protocol`（`"HTTP/1.1"`）、`http.status`（HTTP 状态码整数，如 `200`）、`http.http_user_agent`（User-Agent）、`http.http_referer`（Referer 头，注意 Suricata 键名为 `http_referer`）、`http.length`（HTTP 响应体长度整数，视版本） | 字段名前缀是 `http.`（如 `http.http_method` 有双 `http_`，写 KQL/JSON path 容易漏掉前缀）；未加密的明文 HTTP 才有 `http` 事件，HTTPS 加密流只有 `tls` 事件 |
| `dns` | **Suricata 6/7 存在 DNS 日志格式版本差异**（`suricata.yaml` 的 dns 输出格式配置 `version`）：平铺形态常见 `dns.type`（`"query"` 或 `"answer"`）、`dns.id`（事务 ID）、`dns.rrname`（查询或回答的域名，常**带末尾根点 `.`**，如 `"example.com."`）、`dns.rrtype`（如 `"A"`）、`dns.rcode`（如 `"NOERROR"`/`"NXDOMAIN"` 字符串，应答侧）、`dns.answers`（应答记录数组，元素含 `rrname`/`rrtype`/`rdata` 等键）；聚合/v2 形态可能含 `dns.qr`（query/response 布尔或标志）与查询/应答分组字段 | 写脚本前先用 `grep -m1 '"event_type":"dns"' <LOG_PATH>` 看实际 `dns` 对象结构（不要混用 `answers[].rdata` 与平铺 `answer` 字段）；与 Zeek `dns.log` 对比时去掉末尾 `.` 并注意 `rcode` 字符串与 Zeek `rcode_name` 对齐 |
| `tls` | `tls.sni`（TLS ClientHello SNI 域名，直连 IP 无 SNI 时不存在）、`tls.version`（协商版本字符串，如 `"TLS 1.3"`）、`tls.subject`（服务端证书 Subject DN 字符串）、`tls.issuerdn`（签发者 DN 字符串）、`tls.serial`、`tls.notbefore`/`tls.notafter`（证书有效期字符串）；开启 JA3 时 `tls.ja3` 为对象 `{"hash": "<md5>", "string": "<原始 JA3 字符串>"}`、JA3S 同理 `tls.ja3s`（注意 `hash` 是字符串字段，JA3 原始串嵌在 `tls.ja3.string`） | `ja3` 直接当字符串用会报类型错（它是对象）；TLS 1.3 加密扩展/ESNI/ECH 或客户端不发 SNI 时 `tls.sni` 缺失——SNI 规则未命中先查客户端是否真的发了 SNI（直连 IP 常无 SNI） |
| `ssh` | `ssh.client`（客户端信息对象，含 `software_version`、`protocol_version` 等）、`ssh.server`（服务端信息对象，含 `software_version`、`protocol_version` 等） | 版本字符串在嵌套子键下；提取用 `e.get('ssh',{}).get('client',{}).get('software_version')` 逐级 `.get()` |
| `smb` | `smb` 子对象：随 SMB 命令而变，常见 `id`/`command`（如 `"SMB2_COMMAND_CREATE"` 等命令名）、`status`（如 `"STATUS_SUCCESS"`）、`filename`（SMB 文件路径/名称）、`dialect`（SMB 方言版本）及共享/会话信息字段（具体键按命令与版本核对） | SMB 一个事务分请求和响应，EVE 的 `smb` 事件字段填充取决于当前事件处于请求还是响应阶段；查失败认证或特定命令时需按实际 JSON 键名判读 |
| `fileinfo` | `fileinfo.filename`、`fileinfo.magic`（libmagic 类型描述）、`fileinfo.size`（文件大小字节数）、`fileinfo.md5`/`sha1`/`sha256`（取决于哈希计算开关配置）、`fileinfo.stored`（是否已落盘存储布尔）与 `fileinfo.gaps`（文件内容是否因丢包有缺口布尔） | 哈希字段只有配置开启对应哈希计算才出现；`gaps: true` 表示文件未完整捕获，哈希不匹配预期值不一定是样本变种而是传输丢包 |

### 4. `flow` 事件（`event_type == "flow"`）字段

`flow` 是流结束（或超时/关闭导出）时写出的一条**流汇总记录**，与连接过程中产生的 `alert`/`http` 事件不是同一时间粒度：

| 字段路径 | 类型 / 合成样例 | 含义与陷阱 |
| --- | --- | --- |
| `flow.start` | string（ISO 时间） | 流第一个包时间（流开始时间，不同于本行 JSON 的 `timestamp`——`timestamp` 常是流结束/导出记录写入时间）。**做 Suricata flow 与 NetFlow/Zeek 时间对齐时，用 `flow.start` 对齐起始时刻，`flow.start + flow.age` 近似末包时刻**，不要拿 `flow` 事件的 `timestamp` 当连接开始时间 |
| `flow.age` | integer / 秒数（如 `35`） | 流持续时长（秒） |
| `flow.state` | string / `"new"`、`"established"`、`"closed"` 等 | Suricata 内部流状态字符串（新版本或特殊旁路/关闭路径还可能出现其他状态值，按实际取值过滤） |
| `flow.reason` | string / `"timeout"`、`"shutdown"`、`"unknown"` 等 | 流导出原因：`timeout` 超时老化（不表示 TCP 四次挥手完成！大量 UDP 流和长空闲 TCP 因超时导出）、`shutdown` Suricata 停止时清理导出、其他值按版本手册。把 `reason="timeout"` 当成「正常结束」是常见误判 |
| `flow.pkts_toserver` / `flow.pkts_toclient` | integer | 发往服务端方向 / 发往客户端方向的包数 |
| `flow.bytes_toserver` / `flow.bytes_toclient` | integer | 双向字节计数（Suricata 流统计口径为含 IP 头的包字节量或内部记账口径，与 Zeek `orig_bytes` 纯应用载荷口径不同——跨工具核对字节数出现固定 40–66 字节/包的偏差常因 IP/TCP 头是否计入，对齐时用包数或允许头部开销容差） |
| `flow.tcp`（TCP 流才有） | object：`tcp_flags`（十六进制字符串如 `"1b"`，两位/多位 hex 位掩码：bit `0x01` FIN、`0x02` SYN、`0x04` RST、`0x08` PSH、`0x10` ACK、`0x20` URG 等组合）、`syn`/`fin`/`rst`/`psh`（子布尔/计数标志，视版本与配置） | `tcp_flags` 是十六进制字符串（例如 `"03"` = SYN+FIN 同时置位的异常扫描包、`"02"` = 仅 SYN 无 ACK 半开连接、`"1b"` 等组合按位拆解）；不同 Suricata 版本对 `tcp_flags` 子键（汇总或 `tcp_flags_ts`/`tcp_flags_tc`）的组织不同，以实际 `flow.tcp` JSON 键为准 |

### 5. NetFlow / IPFIX 关键字段表

| 标准字段名（IPFIX 名称 / 常见编号） | NetFlow v5 对应 | 类型与示例 | 含义与陷阱 |
| --- | --- | --- | --- |
| `sourceIPv4Address`（IANA 8）/ `sourceIPv6Address`（27） | `srcaddr` | IP 地址，如 `192.0.2.10` | 流源 IP（经过 NAT 后记录的是导出器看到的 NAT 前还是 NAT 后地址取决于导出器埋点位置——边界 NAT 设备通常在一侧看到转换前、另一侧看到转换后） |
| `destinationIPv4Address`（12）/ `destinationIPv6Address`（28） | `dstaddr` | IP 地址，如 `198.51.100.20` | 流目的 IP |
| `sourceTransportPort`（7）/ `destinationTransportPort`（11） | `srcport` / `dstport` | uint16，如 `51234` / `443` | 源/目的端口（非 TCP/UDP 协议如 ICMP 时端口字段语义变 ICMP type/code 或 0，看 `PROTOCOL`） |
| `protocolIdentifier`（4） | `proto` | uint8，如 `6`（TCP）、`17`（UDP）、`1`（ICMP） | IP 协议号整数（不是 `"TCP"` 字符串，写规则用整数 6/17 或先映射名称） |
| `ingressInterface`（10）/ `egressInterface`（14） | `input` / `output` | uint16/uint32 接口 ifIndex，如 `3` | 进出接口 SNMP ifIndex（接口重命名/重启后 ifIndex 可能变，关联设备接口名需查设备 SNMP ifTable） |
| `inBytes`（1）/ `inPkts`（2） | `dOctets` / `dPkts` | uint32/uint64，如 `4096` / `6` | 该流汇总记录的入向字节/包数（v5 只计数 `IN_BYTES`/`IN_PKTS` 单向汇总，v9/IPFIX 视导出器方向字段名而定）。**采样流陷阱**：若 NetFlow 启用了采样（sampling，如每 1000 包采 1 个流样本或随机包采样），`inBytes`/`inPkts` 可能是未按采样率放大的原始观测值（有些导出器放大有些不放大）——必须查 Options Template 里的 `samplingInterval`/`samplingAlgorithm`（IPFIX IE 304/305）或设备采样配置确认统计口径，否则流量总量会被低估几个数量级 |
| `flowStartMilliseconds`（152）/ `flowEndMilliseconds`（153） | v5 `First`（22）/ `Last`（21） | 时间戳：现代字段常为 epoch 毫秒 uint64；v5 `First`/`Last` 是**设备启动以来毫秒数**（uptime） | 时间基准差异最大坑：v5 必须用导出包头的 `unix_secs`/`unix_nsecs` 和 `sys_uptime` 反推 epoch（公式见第 4 节代码），v9 也要看 `sysUpTime` 与 `FIRST_SWITCHED`（IE 22）/`LAST_SWITCHED`（IE 21）是否按 uptime 毫秒编码（NetFlow v9 继承 Cisco 传统时 `FIRST_SWITCHED`/`LAST_SWITCHED` 同样常是相对 `sysUpTime` 的毫秒值！只有显式带 `Milliseconds` 的 IE 152/153 才保证是 epoch 毫秒） |
| `postNATSourceIPv4Address`（225）等 NAT 字段（IPFIX NAT 信息元素） | v5 无 | IP/端口 | 支持 NAT 事件的导出器可提供转换前后地址端口，跨 NAT 边界追踪连接时比普通五元组更可靠 |
| 导出器时钟（非流字段，但必需） | 包头 `unix_secs`、`unix_nsecs`、`sys_uptime`、Sequence Number | 整数 | 导出器时钟偏差（路由器未同步 NTP）会整体平移所有 `First`/`Last` 换算结果；v5/v9 包头 `Sequence Number` 连续性可用来检测采集链路是否丢流（序号跳变表示 NetFlow 导出包在传输中丢失） |

### 6. 合成 Suricata 告警 EVE 行样例

```json
{"timestamp":"2026-12-24T08:10:05.123456+0000","flow_id":1972847561234567,"event_type":"alert","src_ip":"192.0.2.10","src_port":51234,"dest_ip":"198.51.100.20","dest_port":80,"proto":"TCP","community_id":"1:SynthCommunityIdPlaceholder==","app_proto":"http","alert":{"action":"allowed","gid":1,"signature_id":2100001,"rev":1,"signature":"SYNTH Lab HTTP Marker Detected","category":"Misc activity","severity":3}}
```

说明：上述 `flow_id` 若被不支持 64 位整数的 JS 解析器读入会丢失个位精度；示例中 `severity: 3` 对应低优先级（若规则 priority 设为 3）。

## 失败或空结果判据

- `json.decoder.JSONDecodeError`：先看第几行报错。若是文件**最后一行**，多为 Suricata 写入中被停止或读取在线文件时半行未落盘，可安全跳过并记录计数；若大量行报错，检查文件是否是 `fast.log`/`stats.log` 文本文件、或日志被压缩成 `.gz` 后直接按文本打开（`gzip -dc` 解压后再解析）。统计缺失时不要把报错行静默当「无告警」丢弃——必须打印 `bad_lines` 数并核对 `fast.log` 或 `stats.log` 中的告警计数对账。
- `KeyError: 'signature'` / `'alert'` / `'rcode'`：该 JSON 行 `event_type` 不是 `alert`（如 `flow` 行没有 `alert` 键），或协议字段本身缺省（如 DNS 查询事件没有 `rcode` 或 `answers`，HTTP 请求无响应状态）。所有嵌套字段用 `.get()` 链式取值并先过滤 `event_type`。
- `flow` 时间范围查不到对应连接：误用了 EVE 外层 `timestamp`（流导出时间，长连接可能晚几十分钟）而不是 `flow.start`。修正为先按外层 `timestamp` 放宽窗口读取（例如目标时段向后延长最大流时长 30–60 分钟），再按 `flow.start` 与 `flow.age` 精确过滤连接区间。
- Suricata 里某规则明明加载了却 0 条告警，且目标五元组连 `flow`/`http`/`dns` 记录都没有：
  1. 抓包层根本没看到流量：查 `stats.log` 或 `event_type=stats` 的 `stats.capture.kernel_drops`（内核丢包数）与 `kernel_packets` 比值，Linux `ethtool -S <IFACE>` 的丢包计数，以及网卡混杂模式/镜像 SPAN 方向配置是否只镜像了 TX 没镜像 RX（或只镜像了服务器侧一半流量导致 TCP 握手不完整触发 Suricata 流旁路）。
  2. `HOME_NET` 配置错误：规则方向写成 `$HOME_NET -> $EXTERNAL_NET`，而目标服务器 IP 不在 Suricata `vars.address-groups.HOME_NET` 网段内时，`->` 方向规则不会匹配；检查 `suricata.yaml` 的 `HOME_NET` 与实际网段。
  3. 规则未真正加载或被 `threshold`/`suppress` 抑制、被规则更新工具禁用：查 Suricata 启动日志中规则加载条数与 `sid` 列表、规则管理配置（如 `threshold.config` 的 `suppress` 或 `rate_filter`）以及 Suricata 规则统计计数。
- NetFlow 查询结果为空：
  * 时间窗口错误：流记录导出滞后（非活跃/活跃超时 + UDP/采集管道缓冲），用事件时间窗查刚发生几分钟内的 NetFlow 文件常常还没落盘——放宽结束时间 10–30 分钟再查。
  * 流量未被 NetFlow 导出器覆盖（如交换机只配置了部分 VLAN/接口的 NetFlow 导出，或硬件 ASIC 短流/采样漏采短连接）。
  * 模板字段解析器不匹配导出器模板版本：设备升级固件后模板 ID 或字段顺序变化，解析器输出全 0 或乱码——用 `nfdump` 工具重新导出 CSV/文本核对模板解码是否正确。
- 跨源时间对不齐（Suricata、NetFlow、Zeek 互相关联率低）：依次检查 (1) 传感器时钟是否都同步到同一 NTP（Linux 主机 `chronyc tracking`/`timedatectl`，网络设备 `show ntp status` 类只读命令）；(2) Suricata `flow.start` 与 NetFlow v5/v9 uptime 换算是否弄错基准；(3) 中间是否有 NAT 改写五元组（NAT 前后 IP/端口不同，单纯按五元组 join 必为 0）；(4) 方向是否写反（Suricata 的 `src_ip` 为流源，而有些 NetFlow 汇总按出口接口方向记录成 `in/out` 双向多条记录，匹配时同时尝试正向 `(src,dst)` 和反向 `(dst,src)` 五元组，再用端口特征判定哪端是客户端高端口/哪端是服务端口）。

## 对应事件与日志字段

Suricata 与 NetFlow 均不使用 Windows 数字事件 ID（`<EVENT_ID>` 在此数据源语境下的对应方式如下表）：

| 平台 / 文件 | 记录类型字段（替代 `<EVENT_ID>`） | 主关联键 | 时间字段与基准 | 日志文件占位 `<LOG_PATH>` |
| --- | --- | --- | --- | --- |
| Suricata EVE JSON | `event_type`（`alert`/`flow`/`http`/`dns`/`tls`/`ssh`/`smb`/`stats` 等字符串）；告警细分再取 `alert.signature_id`（整数 sid）与 `alert.rev` | `flow_id`（同实例内首选，建议字符串化防精度丢失）、`community_id`（跨引擎首选但需开启且 seed 一致）、五元组+时间窗 | 外层 `timestamp`（事件发生或流导出记录时间，ISO 8601 µs 带偏移）；`flow` 事件起始用 `flow.start` | `<LOG_PATH>`（默认常见 `/var/log/suricata/eve.json`）；统计快照 `<OUTDIR>/stats.log`；告警文本 `<OUTDIR>/fast.log` |
| NetFlow v5 / v9 / IPFIX | v5 固定格式（流汇总，无协议事件类型概念，`protocolIdentifier` 只是 IP 协议号 6/17）；v9/IPFIX 按 Template ID / FlowSet ID 标识记录结构 | 无全局流 UUID：用 `(src_ip, src_port, dst_ip, dst_port, proto)` + `ingressInterface`/`egressInterface` + 首末时间窗；v5/v9 靠包头 `Sequence Number` 查丢包 | v5：`First`/`Last` 为设备 uptime ms，结合包头 `sys_uptime`、`unix_secs` 换算；v9/IPFIX：IE 150/151 为 epoch 秒、IE 152/153 为 epoch 毫秒，IE 21/22（`LAST_SWITCHED`/`FIRST_SWITCHED`）常为 uptime ms（查模板 IE 编号区分） | `<NFCAP_FILE>`（nfdump 二进制数据文件或 `nfcapd.YYYYmmddHHMM` 文件路径占位） |

库内相关参考：[用精确整数 flow_id 关联 Suricata EVE 事件](../../../网络流量/Suricata流量检测/用精确整数%20flow_id%20关联%20Suricata%20EVE%20事件.md)、[Suricata EVE 日志分析命令卡](../../../网络流量/协议命令卡/SuricataEVE.md)、[Zeek 日志字段表](Zeek日志.md)、[跨源时间与主体对齐](跨源对齐.md)。

## 证据状态

文档核对：字段名、结构、时间戳格式与 NetFlow 时间基准说明按 Suricata 官方手册与 RFC 3954（NetFlow v5）/ RFC 7011（IPFIX 信息元素编号）整理；未在本机运行 Suricata 或采集 NetFlow 实测，示例 JSON、`flow_id`、告警 sid 与时间均为合成值。`dns` 子对象、`flow.tcp` 子键与 `smb` 子字段随版本/配置变化处已明确提示以实际 JSON 为准。

## 来源与许可

- 来源：Suricata Documentation「EVE JSON / Output Formats / Suricata.yaml Configuration」（Open Information Security Foundation — OISF），`https://docs.suricata.io/en/latest/output/eve-json-format.html`、`https://docs.suricata.io/en/latest/output/`；版本 Suricata latest（6.x–8.x 适用部分见正文说明）；取得时间 2026-12-24；许可：Suricata 文档按上游标注许可（Suricata 源码 GPL-2.0，文档许可说明见 Suricata 手册版权页）；适用条件：`eve.json` 字段受 `suricata.yaml` 的 `eve-log` 各子开关与版本影响。
- 来源：IETF RFC「RFC 3954 — Cisco Systems NetFlow Services Export Version 5」（B. Claise, IETF），`https://www.rfc-editor.org/rfc/rfc3954`；来源：IETF RFC「RFC 7011 — Specification of the IP Flow Information Export (IPFIX) Protocol」（B. Claise et al., IETF），`https://www.rfc-editor.org/rfc/rfc7011`；来源：IANA IPFIX Information Elements 注册表（IANA），`https://www.iana.org/assignments/ipfix/ipfix.xhtml`；取得时间 2026-12-24；许可：IETF RFC 文本按 IETF Trust 法律条款（BCP 78 / TLP）提供；适用条件：具体设备导出字段编码以导出器模板与厂商实现为准。
- 库内参考：本库已收录 Suricata 命令卡与 EVE 关联短示例（项目自写部分 MIT）：[SuricataEVE.md](../../../网络流量/协议命令卡/SuricataEVE.md)、[用精确整数 flow_id 关联 Suricata EVE 事件](../../../网络流量/Suricata流量检测/用精确整数%20flow_id%20关联%20Suricata%20EVE%20事件.md)。
- 本文表格、字段陷阱说明与 Python 脚本为本项目补写（原创部分 MIT，参见 [本项目自写片段说明](../../../参考资料/来源说明/本项目自写片段.md)）。
