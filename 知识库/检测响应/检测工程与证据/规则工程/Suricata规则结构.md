# Suricata 规则结构与编写

适用系统与版本：Suricata 7.x / 8.x（`suricata` CLI；语法按所用发行版手册核对） ｜ 权限与前提：对 `<CONFIG_PATH>`、`<RULE_PATH>`、`<PCAP_PATH>` 只读；离线 pcap 回放无需抓包权限，实时抓包需 `CAP_NET_RAW`/`CAP_NET_ADMIN` 或管理员权限 ｜ 完整命令：`suricata -c <CONFIG_PATH> -T -S <RULE_PATH>`、`suricata -c <CONFIG_PATH> -S <RULE_PATH> -r <PCAP_PATH> -l <LOG_DIR>` ｜ 预期输出或字段样例：`-T` 输出 `Configuration done` 且退出码 0；命中在 `<LOG_DIR>/eve.json` 产生 `event_type:"alert"` 记录 ｜ 失败或空结果判据：`-T` 报规则解析错误须先修正；`eve.json` 无 alert 时先区分未命中、规则未加载、流量未被解码与阈值抑制 ｜ 对应事件与日志字段：EVE JSON `timestamp`、`event_type`、`alert.signature_id`、`alert.signature`、`alert.cat`、`src_ip`、`dest_ip`、`proto`、`flow_id`、`pcap_cnt`、`alert.metadata`；`<LOG_PATH>` 为 `<LOG_DIR>/eve.json` ｜ 来源与许可：Suricata 官方手册（GPL-2.0-or-later）库内原文，2026-12-24，详见文末 ｜ 证据状态：文档核对

## 完整命令

先做配置与规则语法校验，再对隔离环境生成的合成 pcap 做离线回放，避免在生产接口上试错。

```bash
# 1) 仅加载本条规则文件并校验配置与语法；-S 覆盖 yaml 中的 rule-files
suricata -c <CONFIG_PATH> -T -S <RULE_PATH>

# 2) 离线回放合成 pcap，-l 指定日志目录，EVE JSON 输出到 <LOG_DIR>/eve.json
suricata -c <CONFIG_PATH> -S <RULE_PATH> -r <PCAP_PATH> -l <LOG_DIR>

# 3) 读取告警并按 sid 过滤，验证命中细节
jq -c 'select(.event_type=="alert" and .alert.signature_id==<SID>)' <LOG_DIR>/eve.json
```

参数说明：`-c <CONFIG_PATH>` 指定 `suricata.yaml`；`-T` 测试配置与规则加载；`-S <RULE_PATH>` 只加载该规则文件（`-s` 则是在 yaml 规则之外追加加载）；`-r <PCAP_PATH>` 离线 pcap 回放；`-l <LOG_DIR>` 日志输出目录。更多参数查 `suricata --help` 与 [命令行选项与单元测试](../../网络入侵检测/Suricata官方手册/本地阅读/章节/规则管理与测试/命令行选项与单元测试.md)。

规则模板（示例仅匹配合成 HTTP 标记，不含真实攻击载荷）：

```suricata
alert http $HOME_NET any -> $EXTERNAL_NET any (
    msg:"LAB SYNTH HTTP marker observed";
    flow:established,to_server;
    http.method; content:"GET";
    http.uri; content:"<SYNTH_URI_MARKER>"; fast_pattern;
    threshold:type limit, track by_src, count 1, seconds 60;
    classtype:bad-unknown;
    metadata:created_at 2026_12_24, mitre_technique_id T1071;
    sid:<SID>; rev:1;
)
```

规则结构要点：
- `action`：`alert`、`pass`、`drop`、`reject` 等；IDS 模式只用 `alert`，IPS 模式才启用阻断动作。
- `header`：`协议 源IP 源端口 方向 目的IP 目的端口`，方向 `->` 为单向、`<>` 为双向；`HOME_NET`/`EXTERNAL_NET` 由 `suricata.yaml` 定义，应核对与真实网段一致。
- `options`：`msg`、`flow`、`content`、`fast_pattern`、`pcre`、`threshold`/`detection_filter`、`flowbits`/`xbits`、`classtype`、`sid`、`rev`、`metadata`；`content` 需放在对应 sticky buffer（如 `http.uri`、`http.header`、`http.request_body`）之后，避免误匹配整包。

## 预期输出或字段样例

`-T` 成功示例：`[i] - Loading signatures...`、`[i] Configuration done`，退出码 0。合成正例回放后 `eve.json` 告警字段样例：

```json
{"timestamp":"2026-12-24T00:00:00.000000+0000","event_type":"alert","src_ip":"192.0.2.10","dest_ip":"198.51.100.10","proto":"TCP","flow_id":<FLOW_ID>,"alert":{"signature_id":<SID>,"signature":"LAB SYNTH HTTP marker observed","cat":"bad-unknown","severity":3,"metadata":{"mitre_technique_id":["T1071"]}}}
```

地址为文档网段；合成负例回放输出无 `event_type:"alert"` 记录，退出码仍为 0。

## 失败或空结果判据

- `-T` 报 `error parsing signature` / `unknown keyword`：核对当前 Suricata 版本是否支持该关键字（例如部分应用协议缓冲区在不同大版本间有变化），以及 `sid` 是否在本地规则集中重复。
- `eve.json` 无告警：按序核对四项——规则是否被 `-S`/yaml 加载（启动日志的 `rules` 计数）、`HOME_NET` 与源/目的方向是否反了、pcap 中协议是否被正确解析（查看 `event_type:"http"` 或 `flow` 记录）、是否被 `threshold`/`suppress` 抑制。
- `stats.log` 中 `decode.*` 或 `app-layer.*` 异常计数升高：先排查解码器与流量封装，再判断规则是否失配。
- 实时抓包报权限错误：改用离线 pcap 回放或为抓包进程配置最小能力，不在生产网卡上试错。

## 对应事件与日志字段

- 告警主日志：`<LOG_PATH>` = `<LOG_DIR>/eve.json`，`event_type:"alert"`；关联字段 `alert.signature_id`、`alert.signature`、`alert.gid`、`alert.rev`、`alert.severity`、`alert.metadata`、`flow_id`、`src_ip`、`src_port`、`dest_ip`、`dest_port`、`proto`、`pcap_cnt`、`timestamp`。
- 协议辅助记录：`event_type:"http"`（含 `http.url`、`http.method`、`http.hostname`）、`event_type:"dns"`、`event_type:"flow"`、`event_type:"fileinfo"`，用 `flow_id` 与五元组对齐。
- 与主机日志关联时以 UTC 时间戳和 IP/端口为主键，Linux auditd `connect`/`execve` 或 Windows Sysmon 3/22、4624 的时间与主体字段须先做时区与时钟偏差校准。

## 性能与误报控制

- 用 `fast_pattern` 指定最具区分度的 `content` 作为预过滤项；纯 `pcre`、过短内容（1–2 字节）、无预过滤的通用头部会拖慢匹配并触发性能告警。
- 用 `flow:established,to_server`、sticky buffer 与 `dsize`/`ttl` 等廉价条件收窄范围；高频协议上避免 `any -> any` 加宽泛内容。
- 对扫描器、内部补丁服务器、备份任务等正常高相似流量使用 `threshold:type limit, track by_src` 或按资产分组的 `suppress`，不要把整条规则降级或删除；同时记录调优前后命中数与漏报复核。
- 启用规则前用合成正例、合成负例与业务高峰 pcap 三段回放，分别验证命中、不命中与告警量上限。

## 来源与许可

- 来源：Suricata 官方手册 `Rules Format`、`Command Line Options`、`EVE JSON Format`、`Thresholding` 等章节（Open Information Security Foundation，<https://docs.suricata.io/>），库内原文见 [Suricata 官方手册](../../网络入侵检测/Suricata官方手册/README.md)，取得时间 2026-12-24，许可 GPL-2.0-or-later（以各上游文件声明为准）。
- 库内关联：[规则结构与方向](../../网络入侵检测/Suricata官方手册/本地阅读/章节/规则语法/规则结构与方向.md)、[规则内告警阈值](../../网络入侵检测/Suricata官方手册/本地阅读/章节/规则语法/规则内告警阈值.md)、[用一条 Suricata 规则识别本地 HTTP 实验标记](../../Suricata流量检测/用一条%20Suricata%20规则识别本地%20HTTP%20实验标记.md)。
- 适用条件：选项与缓冲区名称随 Suricata 版本演进，本文命令与模板按 7.x/8.x 手册核对；本文补写部分许可 MIT，仅面向授权隔离环境中的规则开发与离线回放。
