# OT 协议流量检测与 Suricata 规则核验（R-OT-11）

服务：OT 流量检测 ｜ 端口：按数据源（pcap、Suricata 规则文件） ｜ 动作：用协议层次统计、Suricata 规则测试与离线回放、EVE 告警汇总核验工控协议的检测覆盖 ｜ 工具：`tshark`、`suricata`、`jq` ｜ 适用系统与版本：TShark 4.6.9、Suricata 8.0.8、jq 1.7+；Suricata 预置 modbus/dnp3/enip 规则 ｜ 前提：仅授权实验台或隔离仿真环境；默认只读，先评估停机与工艺影响，禁止直接对生产系统操作 ｜ 占位符：`<PCAP_FILE>`、`<SURI_CONFIG>`、`<SURI_DIR>`、`<RULES_FILE>` ｜ 证据状态：靶场实测

## 协议层次与规则核验

`tshark -r <PCAP_FILE> -q -z io,phs | sed -n '1,40p'`
条件：需要确认抓包中各工控协议（mbtcp、s7comm、dnp3、iec60870_104、enip、bvlc/bacnet）帧数与字节数时使用。
作用：-q 不打印逐包，-z io,phs 输出协议层次统计，sed 限制输出行数。
`tshark -r <PCAP_FILE> -Y 'modbus.func_code==43' -T fields -e frame.number -e modbus.mei -e modbus.object_id -e modbus.object_str_value`
条件：需要单独查看设备标识类请求/响应的检测判据（MEI、对象 ID、对象字符串）时使用。
作用：按功能码过滤后提取 MEI 与对象字段，用作 Suricata 规则字段核对。
`suricata -T -c <SURI_CONFIG> -l <SURI_DIR>`
条件：在回放或部署前校验 Suricata 配置与规则文件语法时使用；-T 只做配置测试。
作用：-T 测试模式，-c 指定 YAML 配置，-l 指定日志目录；退出码 0 表示配置与规则可加载。
`suricata -c <SURI_CONFIG> -r <PCAP_FILE> -l <SURI_DIR> --runmode single`
条件：需要把工控 pcap 离线回放到 Suricata 并生成 EVE 日志时使用；日志目录需预先存在。
作用：-r 读取 pcap 离线处理，-l 输出目录，--runmode single 单线程回放，适合规则回归验证。
`jq -r 'select(.event_type=="alert") | [.alert.signature_id,.alert.signature,.app_proto] | @tsv' <SURI_DIR>/eve.json | sort | uniq -c`
条件：需要按规则 SID 与 app_proto 统计命中次数、核对规则是否生效时使用。
作用：jq 过滤 alert 事件，输出 SID、签名与 app_proto，sort/uniq -c 汇总计数。
`jq -r 'select(.event_type=="flow") | .app_proto' <SURI_DIR>/eve.json | sort | uniq -c`
条件：需要查看 Suricata 把哪些会话识别为 modbus/dnp3/enip 以及 failed/null 比例时使用。
作用：筛选 flow 事件的 app_proto 并计数，可发现解析器未识别或握手失败的流量。
## 预期输出与失败分支

- `io,phs` 输出各协议层次（例如 modbus 8 帧、s7comm 8 帧、dnp3 10 帧、iec60870_104 7 帧、enip 2 帧、bvlc/bacnet 18 帧），帧数偏少说明抓包不完整。
- `suricata -T` 退出码 0 且无 `Error`；规则 YAML 路径写错会在 stderr 报配置加载错误。
- `-l` 目录不存在时 Suricata 报 `The logging directory ... doesn't exist` 并以 0 退出，不生成 eve.json；需先建目录。
- EVE 中 `alert` 统计形如 `10 <SID> ... modbus`；`flow` 的 `app_proto` 为 `failed` 或 `null` 说明解析器未覆盖或会话未完成。
- 回放中若某协议无告警，先确认 `app-layer.protocols` 中该解析器已启用且 detection-ports 覆盖目标端口。
## 判读要点

- 规则基线：Suricata 预置 `modbus-events.rules`、`dnp3-events.rules`、`enip-events.rules`；S7comm、IEC 104、OPC UA 若需检测覆盖，应基于 tshark 字段与协议规范编写自定义规则并标注差异。
- 告警需区分合法工程站轮询与异常来源；只读/写功能码、异常长度、非标准单元 ID 是常用判据。
- 检测规则与 Suricata 配置方法见 [Suricata配置](../../协议命令卡/Suricata配置.md) 与 [suricata.yaml配置机制](../../../检测响应/网络入侵检测/Suricata官方手册/本地阅读/章节/安全部署/suricata.yaml配置机制.md)。
## 对应检测观测

- Suricata 规则字段（Modbus、DNP3、ENIP 与 CIP）见 [Modbus字段](../../../检测响应/网络入侵检测/Suricata官方手册/本地阅读/章节/规则语法/Modbus字段.md)、[DNP3字段](../../../检测响应/网络入侵检测/Suricata官方手册/本地阅读/章节/规则语法/DNP3字段.md)、[ENIP与CIP字段](../../../检测响应/网络入侵检测/Suricata官方手册/本地阅读/章节/规则语法/ENIP与CIP字段.md)。
- 检测映射与验证方法见 [网络检测与协议日志](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md) 与 [隔离实验规范](../../../检测响应/检测工程与证据/隔离实验规范/检测映射.md)。
- EVE 日志字段见 [SuricataEVE](../../协议命令卡/SuricataEVE.md) 与 [Suricata流量检测](../../Suricata流量检测/README.md)。
## 相关

- [安全边界.md](安全边界.md)、[测绘与分区.md](测绘与分区.md)、[协议fuzz.md](代码卡/协议fuzz.md)。
- [协议命令卡索引](../../协议命令卡/README.md)。
## 来源与许可

- 项目自行补写，MIT 许可；命令依据 TShark 4.6.9、Suricata 8.0.8、jq 与本地工控流量回放靶场实测。
