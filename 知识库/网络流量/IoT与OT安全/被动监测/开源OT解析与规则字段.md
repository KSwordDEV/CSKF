# 开源 OT 被动解析与规则字段（Zeek 脚本、Suricata 8.0.x 与 EVE 字段对照）

适用系统与版本：Suricata 8.0.x（规则关键字依据库内 8.0.2 手册 `79db7b1ad444c76530c6eac8702c5e01b7c24a56` 核对，配置模板参考提交 `1699232e2e7565f30823dbc2964ce0639dc382a1`）；Zeek（按 `modbus_message` 与 `base/protocols/modbus` 稳定接口核对，本地参考 Zeek 源码提交 `13366d62d5eff903623ccc9bd00491f438098b85` 与 zeek-docs `a30a11fb6da620d61a8722d57a7f4ae8a73566f8`）；离线回放主机 Linux（bash、`suricata`、`zeek`、`tshark`、`jq`） ｜ 权限与前提：只对授权采集或仿真生成的 pcap 离线回放（`suricata -r`、`zeek -r`），或在书面批准的隔离旁路传感器上加载自定义规则/脚本；不改动生产流量阻断配置 ｜ 完整命令：见下文「完整命令」 ｜ 预期输出或字段样例：见下文「预期输出或字段样例」 ｜ 失败或空结果判据：见下文「失败或空结果判据」 ｜ 对应事件与日志字段：见下文「对应事件与日志字段」 ｜ 来源与许可：见文末「来源与许可」 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-037`。把 [OT检测](../工控协议命令卡/OT检测.md) 提到的 `modbus/dnp3/enip` 规则与解析器字段补齐为可核对文档。工程侧背景见 [Modbus](../工控协议命令卡/Modbus.md)、[DNP3](../工控协议命令卡/DNP3.md)、[EtherNetIP](../工控协议命令卡/EtherNetIP.md)，本库 Suricata 导读见 [规则语法与测试导读](../../../检测响应/网络入侵检测/Suricata官方手册/规则语法与测试导读.md) 与 [EVE、文件与告警导读](../../../检测响应/网络入侵检测/Suricata官方手册/EVE、文件与告警导读.md)。

## 适用系统与版本

- Suricata 8.0.x 原生 OT 解析器：覆盖 **Modbus（`modbus`）、DNP3（`dnp3`）、EtherNet/IP 与 CIP（`enip`）**。库内上游 `suricata.yaml.in`（提交 `1699232e2e7565f30823dbc2964ce0639dc382a1`）显示这三者在配置模板中的出厂默认值均为 `enabled: no`，且 `eve-log` 的 `types` 列表里 `- modbus`、`#- dnp3`、`#- enip` 在默认模板中均被注释掉——**只写规则不开解析器或不开对应 EVE 日志类型，是「规则测试通过却看不到 OT 告警/协议事件」的最常见原因**。`suricata.yaml.in` 中未出现内置 `bacnet` 解析器（BACnet 流量用 `tshark`/`bvlc`/`bacapp` 字段或其他支持 BACnet 的探针核对，不要假设 Suricata 有 `bacnet:` 规则关键字）。
- Zeek 原生与扩展边界：Zeek 原生内置 **Modbus** 分析器（`@load base/protocols/modbus`）。Zeek 官方基础发行版**不内置 DNP3、EtherNet/IP/CIP 和 BACnet 的完整深度解析器**；DNP3/ENIP 等通常借助 Zeek Package Manager 的第三方 ICS 解析包（如 CISA/桑迪亚国家实验室维护的 ICSNPP 系列包：ICSNPP-DNP3、ICSNPP-EthernetIP 等）获得独立日志流，具体日志文件名与字段名随包版本变化（写卡时以包 README 核对），不可把下面 Modbus 字段硬套到 DNP3/ENIP。

## 权限与前提

- 离线回放权限：普通用户即可运行 `suricata -r <PCAP_FILE>` 与 `zeek -r <PCAP_FILE>`，前提是当前目录或可写输出目录有写权限、pcap 可读。实时旁路模式（`-i <IFACE>`）需 root/`CAP_NET_ADMIN`/`CAP_NET_RAW`，本卡不执行实时抓包。
- 自定义 Zeek 脚本只处理 Modbus 写/配置类功能码的记录与日志落盘，不修改流量、不向网络发包；加载到生产旁路探针前先在隔离环境用 `zeek --parse-only`（或 `-a` 仅解析脚本？标准语法检查用 `zeek --parse-only <脚本>`，部分版本亦支持 `zeek -b ...` 测试模式，按本机 `zeek --help` 核对）核对脚本编译通过，并确认不会触发 CPU/内存过载。
- 占位符：`<SURI_CONF>`（现场 Suricata YAML 路径）、`<RULES_DIR>`（自定义规则目录）、`<RULES_FILE>`、`<SURI_LOG_DIR>`（回放输出目录，必须**预先创建**，否则 Suricata 报错或退出异常——见 [OT检测](../工控协议命令卡/OT检测.md) 失败分支）、`<PCAP_FILE>`、`<ZEEK_WORK_DIR>`（预先 `mkdir` 的独立 Zeek 输出目录）、`<ZEEK_SCRIPT>`、`<OT_MODBUS_FUNC_SET>`、`<LOG_PATH>`、`<EVENT_ID>`。
- 自定义规则 SID 示例取 `1000001`–`1000099`（Suricata 本地/自定义规则惯例 `>= 1000000` 段，避免与规则集官方 SID 冲突），实际部署按组织 SID 分配表核对。

## 完整命令

### 1. Suricata 8.0.x 配置开启与规则字段对照

启用解析器与 EVE 日志（编辑 `<SURI_CONF>` 对应 YAML 段，下面是关键片段示例，合并进现有文件而非覆盖原配置）：

```yaml
# 合并到 suricata.yaml 的对应父节点下，不单独整文件替换
app-layer:
  protocols:
    modbus:
      enabled: yes
      detection-ports:
        dp: 502            # dp 为目的端口匹配列表；非标准端口（如 1502/8502）在此补充，或依赖探测
      stream-depth: 0      # 0 表示不限制 Modbus 流重组深度（上游建议长连接保持完整跟踪）
      # request-flood: 500 # 未应答请求洪泛阈值，触发 app-layer-event:modbus.flooded
    dnp3:
      enabled: yes
      detection-ports:
        dp: 20000
    enip:
      enabled: yes
      detection-ports:
        dp: 44818          # ENIP 显式消息 TCP/UDP 44818；CIP 隐式 I/O 常见 2222/udp，规则中按需另指端口
        sp: 44818

outputs:
  - eve-log:
      enabled: yes
      filetype: regular
      filename: eve.json
      types:
        - alert:
            payload: no    # 告警默认不附完整载荷，避免 OT 敏感工艺值外泄；取证需要时再按审批开启
        - flow
        - anomaly          # 协议解析异常与应用层事件类告警事件由此记录（默认已启用，子配置 applayer 默认同开）
        - modbus           # 默认模板被注释，需显式取消注释/添加
        - dnp3             # 同上
        - enip             # 同上
```

Suricata 规则关键字对照表（全部依据本地 Suricata 8.0.2 手册页核对，未杜撰语法）：

| 协议 | 规则关键字与语法（注意冒号与空格风格不同） | 字段取值/约束（已核对） | 常见写法陷阱 |
| --- | --- | --- | --- |
| Modbus | `modbus: function <值>;`；`modbus: function [!] <assigned\|unassigned\|public\|user\|reserved\|all>;`；可组合 `, subfunction <值>` 或 `, unit <值>` | 功能码数值或类别（`public` 公共已定义、`user` 用户自定义、`reserved` 保留等）；支持 `!` 否定；也支持 `unit <值>` 指定从站单元标识（串口网关后） | 写成 Snort 风格 `modbus_func:5;` 无效（Suricata 这里是带空格的 `modbus: function` 关键字）；数值功能码**不要**乱写未文档化的 `<>` 区间 |
| Modbus | `modbus: access <read\|write> [coils\|discretes\|holding\|input] [, address <值>] [, value <值>];` | 线圈 `coils`（读写）、离散输入 `discretes`（读）、保持寄存器 `holding`（读写）、输入寄存器 `input`（读）；`address`/`value`/`unit` 支持精确值、`>v`、`<v`、`a<>b`（开区间 `>a` 且 `<b`） | 手册明确注明：**Suricata 此处的 `address` 从 1 开始计数**，而 PLC 文档/PDU 常用 0 起始偏移（40001 逻辑地址 vs PDU 0），用错会偏一位 |
| Modbus（事件） | `app-layer-event:modbus.flooded;`（或其他解析器上报事件名） | `request-flood` 阈值在 `app-layer.protocols.modbus.request-flood` 配置（模板注释示例 500） | 阈值告警需按正常轮询周期调优，普通大站点短时间并发轮询也会逼近阈值 |
| DNP3 | `dnp3_func:<值>;` | `0`–`255` 整数或符号名：`read`、`write`、`select`、`operate`、`direct_operate`、`direct_operate_nr`、`confirm`、`cold_restart`、`warm_restart`、`save_config`、`enable_unsolicited`、`disable_unsolicited` 等（完整表见来源） | 下划线连接符（`direct_operate` 不是 `directOperate`）；响应方向区分：请求与 `response`/`unsolicited_response` 应结合方向 `flow:to_server` 判 |
| DNP3 | `dnp3_ind:<flag>{,<flag>...};` | 响应应用头内部指示位（internal indicator flags）：如 `class_1_events`、`class_2_events`、`class_3_events`、`need_time`、`local_control`、`device_trouble`、`device_restart` 等；多个逗号分隔为「任一命中（OR）」，需「全部命中（AND）」时写多次 `dnp3_ind` | 把 `dnp3_ind:a,b` 当作两个条件都满足是常见误读；`dnp3_ind` 只匹配响应内部状态位，请求包没有 |
| DNP3 | `dnp3_obj:<group>,<variation>;` | `<group>` 与 `<variation>` 均为 `0`–`255` 整数（如组 60 变体 1 静态模拟量输入 `dnp3_obj:60,1`） | 组号与变体号是十进制整数；模糊只想匹配某组而忽略变体时不能直接省略第二参（按 0–255 具体变体写或改用其他字段） |
| DNP3 | `dnp3_data;` 后接 `content` 等载荷选项 | 重组后的 DNP3 应用分片缓冲区（已去除每 16 字节块附带的 CRC，跨链路帧重组为完整 fragment） | 匹配跨链路帧分片需确认 TCP 流重组正常且中间无丢包 |
| ENIP / CIP | `enip_command:<值>;` | 匹配 ENIP 封装命令字段（16 位无符号整数，可用十进制整数或枚举文本，如手册示例 `enip_command:99;`（十进制 99 = 0x63 ListIdentity）或 `enip_command:list_identity;`） | 注意拼写是下划线 `enip_command`（不是 `enip.command`，后者是部分其他工具/缓冲区的写法）；写十进制数值时核对 `0x63`=99 的换算 |
| ENIP / CIP | `cip_service:<service>;` 或 `cip_service:<service>,<class>,<attribute>;` | 无符号整数（也可支持整数比较写法按 8.0.2 整数条件文档）；只给 1 个值只匹配服务码，匹配到 Attribute 必须 3 个值给齐（手册示例 `cip_service:75` 与 `cip_service:16,246,6`） | 只给服务码 `16`（Set Attribute Single）会在**任意** Class/Instance 命中——若只关心某具体类（如 Identity 类）必须补全 Class 与 Attribute 或用 `enip.cip_class` 组合 |
| ENIP / CIP | `enip.status`、`enip.protocol_version`、`enip.cip_status`、`enip.cip_class`、`enip.cip_instance`、`enip.cip_attribute`、`enip.cip_extendedstatus`（点号风格） | 整数条件（支持 `:`、比较运算，具体数值见各表）；`enip.status` 还支持枚举文本如 `invalid_cmd`（手册示例 `enip.status:invalid_cmd;`） | `enip.status` 是封装头状态字段，而 CIP 状态码是 `enip.cip_status`（8 位），两者不同层别混用 |
| ENIP / CIP | `enip.product_name`、`enip.service_name`（sticky buffer 粘滞缓冲区） | 字符串缓冲区，可配 `content` 或 `pcre`，手册说明支持 `fast_pattern` | sticky buffer 设置了当前缓冲区后，后续 `content` 默认都在该缓冲区里找，若忘了切换会漏匹配 |

三条完整自定义示例规则（只作离线基线/观测示例，`action` 为 `alert` 不阻断； SID `1000001`–`1000003`）：

```text
# 保存为 <RULES_FILE>（如 ot-local.rules）；$OT_ENG_STATIONS 与 $MODBUS_SERVER 等变量需在 vars 中先定义
# 规则 1：非授权工程站向 Modbus 服务器写单个保持寄存器（FC6）；仅 HMI 轮询 FC3 的网络应不命中
alert modbus !$OT_ENG_STATIONS any -> $MODBUS_SERVER any (msg:"OT LOCAL Modbus Write Single Register from non-engineering source"; flow:to_server,established; modbus: function 6; classtype:protocol-command-decode; sid:1000001; rev:1;)

# 规则 2：DNP3 非授权主站发起 Operate（控制执行）或 Cold Restart（冷重启）——两条分开写，下方演示 direct_operate
alert dnp3 $DNP3_CLIENT any -> $DNP3_SERVER $DNP3_PORTS (msg:"OT LOCAL DNP3 Direct Operate control attempt"; flow:to_server,established; dnp3_func:direct_operate; classtype:protocol-command-decode; sid:1000002; rev:1;)

# 规则 3：ENIP/CIP Set Attribute Single（服务码 16）写属性观测；方向限定发向 PLC/ENIP 服务端
alert enip $OT_ENG_STATIONS any -> $ENIP_SERVER any (msg:"OT LOCAL ENIP CIP Set Attribute Single request"; flow:to_server,established; cip_service:16; classtype:protocol-command-decode; sid:1000003; rev:1;)
```

在 `vars.address-groups` 与 `vars.port-groups` 中补齐上述变量示例（值只用 RFC 5737 文档网段或合成主机地址）：

```yaml
vars:
  address-groups:
    OT_ENG_STATIONS: "[192.0.2.10,192.0.2.11]"   # 仅授权工程站 IP；生产替换为真实工程站组
    MODBUS_SERVER: "$HOME_NET"                    # 生产建议进一步收敛到具体 PLC 子网而非全 HOME_NET
    DNP3_CLIENT: "$HOME_NET"                      # 若现场非工程主站均非客户端，可按主站/网关组细化
    DNP3_SERVER: "$HOME_NET"
    ENIP_SERVER: "$HOME_NET"
  port-groups:
    DNP3_PORTS: "20000"
```

规则与离线回放核验命令：

```bash
# 1) 仅测试配置与规则语法（-T）；退出码必须为 0，规则中的未知关键字/未定义变量会在此报错
suricata -T -c '<SURI_CONF>' -S '<RULES_FILE>' -l '<SURI_LOG_DIR>'
#    参数说明：-T 测试模式（不抓包）；-c 指定配置文件；-S 表示“仅加载这一个规则文件”（区别于 -s 追加规则）；
#    -l 指定日志目录（目录须事先 mkdir -p 存在）

# 2) 离线回放 pcap（-r），单线程保证离线测试顺序可复现（--runmode single）
suricata -c '<SURI_CONF>' -S '<RULES_FILE>' -r '<PCAP_FILE>' -l '<SURI_LOG_DIR>' --runmode single

# 3) 查看 flow 事件中的协议识别比例（app_proto 为 failed 或缺失说明解析器没识别出来）
jq -r 'select(.event_type=="flow") | (.app_proto // "missing")' '<SURI_LOG_DIR>/eve.json' | sort | uniq -c | sort -nr

# 4) 按 SID、协议与五元组统计告警命中（flow_id 大整数关联时小心精度，按 SID 汇总不需要 flow_id 算术）
jq -r 'select(.event_type=="alert") | [.alert.signature_id, .alert.rev, .alert.signature, (.app_proto // "-"), .src_ip, .dest_ip] | @tsv' '<SURI_LOG_DIR>/eve.json' | sort | uniq -c

# 5) 用 flow_id 精确字符串关联 alert 与 modbus 事件（jq 对超过 2^53 的整数仍会丢精度，生产 SIEM 用字符串提取）
jq -r 'select(.event_type=="modbus") | [.src_ip, .dest_ip, (.modbus.id|tostring), (.modbus.request.function_raw // .modbus.response.function_raw // -1), (.modbus.request.function_code // .modbus.response.function_code // "-")] | @tsv' '<SURI_LOG_DIR>/eve.json' | head -n 20
```

### 2. Zeek 自定义 OT 解析脚本（Modbus 写/配置类操作日志）与执行

Zeek 脚本逻辑：利用 Zeek 内置 Modbus 分析器抛出的 `modbus_message` 事件（事件签名、字段 `headers$function_code`、`headers$uid`、`headers$tid` 及 `Modbus::function_codes` 查表方式均对照库内 `znpa-umas` 脚本 [main.zeek](../PLC与SCADA平台/上游原文/znpa-umas/scripts/main.zeek) 核对），把「非周期只读白名单」的功能码写入独立日志流 `ot_modbus_ops.log`；仅观测记录，不阻断流量。

```zeek
##! 文件名：ot_modbus_ops.zeek
##! 用途：在 Zeek 原生 Modbus 事件基础上，把非只读白名单的 Modbus 功能码记录到自定义日志 ot_modbus_ops.log。
##! 说明：仅离线/旁路观测，不修改网络流量；字段命名与事件签名参照库内 znpa-umas 的 main.zeek 已核对模式。
##! 状态：文档核对（未在本机执行 Zeek 实测）。

@load base/protocols/modbus

module OT_Modbus_Ops;

export {
    # 注册自定义日志流 ID；在模块 OT_Modbus_Ops 命名空间内引用
    redef enum Log::ID += { LOG_OT_OPS };

    # 自定义日志行结构：所有字段加 &log 才会写入日志文件
    type Ops_Record: record {
        ts         : time   &log;  # 消息发生时间（network_time()，回放时为包时间戳）
        uid        : string &log;  # Zeek 连接唯一 ID，用于和 conn.log / modbus.log 对齐
        is_orig    : bool   &log;  # T 表示发起方（通常为 HMI/客户端）发出，F 表示响应方回包
        src        : addr   &log;  # 本消息实际发送方 IP
        dst        : addr   &log;  # 本消息接收方 IP
        dst_port   : port   &log;  # 接收方端口（请求侧通常为 PLC 监听端口，如 502/tcp）
        unit_id    : count  &log;  # Modbus Unit Identifier（MBAP 头最后一个字节）
        func_code  : count  &log;  # 原始功能码整数（异常响应注意 bit7 置位）
        func_name  : string &log;  # 从 Modbus::function_codes 表解析出的功能码名称
        tid        : count  &log;  # MBAP 事务标识 Transaction ID，用于配对请求与响应
    };

    # 需要重点观测的功能码集合：写线圈/寄存器(5,6,15,16)、文件记录写/读(20,21)、掩码写(22)、读写复合(23)、
    # 以及现场设备维护/编程类功能；可用 &redef 在命令行覆盖，方便不改代码调整白名单
    const watch_functions: set[count] = set( 5, 6, 15, 16, 20, 21, 22, 23 ) &redef;

    global log_ot_ops: event(rec: Ops_Record);
}

event zeek_init() &priority=5
    {
    # 在默认优先级 0 的常规事件处理之前先建好日志流，避免首条消息找不到流
    Log::create_stream(OT_Modbus_Ops::LOG_OT_OPS,
                       [$columns=Ops_Record, $ev=log_ot_ops, $path="ot_modbus_ops"]);
    }

event modbus_message(c: connection, headers: ModbusHeaders, is_orig: bool)
    {
    # 只关心我们定义的观测功能码；未列入的功能码（如常规读 1–4）交给 Zeek 自带 modbus.log
    if ( headers$function_code !in watch_functions )
        return;

    # 请求侧取 orig->resp，响应侧（服务器回包）方向反过来取 resp->orig，避免把响应源/目的写反
    local src_ip   = is_orig ? c$id$orig_h : c$id$resp_h;
    local dst_ip   = is_orig ? c$id$resp_h : c$id$orig_h;
    local dst_port = is_orig ? c$id$resp_p : c$id$orig_p;

    # Modbus::function_codes 是内置映射表；用 in 先判存在，避免遇到未知厂商功能码时索引不存在键导致运行时错误
    local func_name = headers$function_code in Modbus::function_codes ?
                      Modbus::function_codes[headers$function_code] :
                      fmt("UNKNOWN_FUNC_%d", headers$function_code);

    local rec: Ops_Record;
    rec$ts        = network_time();
    rec$uid       = c$uid;
    rec$is_orig   = is_orig;
    rec$src       = src_ip;
    rec$dst       = dst_ip;
    rec$dst_port  = dst_port;
    rec$unit_id   = headers$uid;              # 注意 Zeek ModbusHeaders 里 $uid 是单元号，c$uid 才是连接 UID
    rec$func_code = headers$function_code;
    rec$func_name = func_name;
    rec$tid       = headers$tid;

    Log::write(LOG_OT_OPS, rec);
    }
```

离线运行 Zeek 自定义脚本与日志核对（注意 Zeek 默认输出 TSV，加 `LogAscii::use_json=T` 输出 JSON 行；必须在新的独立目录运行以免覆盖已有日志）：

```bash
mkdir -p '<ZEEK_WORK_DIR>'
(
  cd '<ZEEK_WORK_DIR>' || exit 1
  # -r 离线读取 pcap（不打开网卡）；LogAscii::use_json=T 让日志一行一个 JSON；
  # 若网卡硬件卸载导致抓包校验和错误丢弃，按已确认的采集条件评估是否加 -C 忽略校验和
  zeek -r '<PCAP_FILE>' LogAscii::use_json=T '<ZEEK_SCRIPT>'

  # 自定义日志文件名是 ot_modbus_ops.log；先看第一行有哪些键，再用 jq 汇总功能码分布
  if [ -f ot_modbus_ops.log ]; then
      head -n 1 ot_modbus_ops.log | jq 'keys'
      jq -r '[.func_code, .func_name, (.is_orig|tostring)] | @tsv' ot_modbus_ops.log | sort | uniq -c | sort -nr
      # 只看请求方向（is_orig=true）的功能码，排除服务器响应重复计数
      jq -r 'select(.is_orig == true) | [.func_code, .func_name] | @tsv' ot_modbus_ops.log | sort | uniq -c | sort -nr
  else
      echo "NO_OT_MODBUS_OPS_LOG（可能无匹配功能码、Modbus 未识别或脚本未加载）"
  fi
)
```

## 预期输出或字段样例

Suricata `suricata -T` 成功输出（示意关键行）：

```text
Testing rules ...  (或规则统计行)
<配置路径> 加载完成提示 ... 无 Error 级日志
规则测试退出码: 0
```

Suricata 离线回放后 `jq` 统计样例（合成数据，自定义 SID 与占位地址）：

```text
# flow 事件 app_proto 计数（若 modbus 为 0 或 failed 偏高，先查解析器与端口）
    182 modbus
     44 dnp3
     12 enip
      3 failed

# 自定义规则命中计数
      3 1000001 1 OT LOCAL Modbus Write Single Register from non-engineering source modbus 203.0.113.15 192.0.2.31
      1 1000003 1 OT LOCAL ENIP CIP Set Attribute Single request enip 198.51.100.22 192.0.2.40
```

Suricata EVE `modbus` 事件字段结构样例（依据 Suricata 8.0.2 EVE 手册核对字段名与嵌套位置，数值为合成）：

```json
{
  "timestamp": "2026-12-24T02:15:04.123456+0000",
  "event_type": "modbus",
  "src_ip": "192.0.2.10",
  "src_port": 51000,
  "dest_ip": "192.0.2.31",
  "dest_port": 502,
  "proto": "TCP",
  "flow_id": 178901234567890,
  "app_proto": "modbus",
  "modbus": {
    "id": 7,
    "request": {
      "transaction_id": 4096,
      "protocol_id": 0,
      "unit_id": 1,
      "function_raw": 6,
      "function_code": "WrSingleReg",
      "access_type": "WRITE | HOLDING",
      "category": "PUBLIC_ASSIGNED",
      "error_flags": "NONE"
    }
  }
}
```

Zeek `ot_modbus_ops.log` JSON 行样例（按上面脚本字段定义）：

```json
{"ts": 1798000504.123456, "uid": "C9abcXYZ123", "is_orig": true, "src": "192.0.2.10", "dst": "192.0.2.31", "dst_port": "502/tcp", "unit_id": 1, "func_code": 6, "func_name": "WRITE_SINGLE_REGISTER", "tid": 4096}
```

字段对照与误报条件速查：

| 观测维度 | Suricata EVE JSON 字段（已核对） | Zeek 日志字段（Modbus 已核对 / 其余按解析器核对） | 典型误报或理解偏差条件 |
| --- | --- | --- | --- |
| 会话与协议识别 | `flow_id`、`app_proto`（`flow` 事件）或 `proto`（IP 层 `TCP`/`UDP`） | `uid` 与 `id.orig_h`/`id.orig_p`/`id.resp_h`/`id.resp_p`（`conn.log` TSV 列名含点号；Zeek JSON 常为嵌套 `id` 对象，用 `.id.orig_h // .["id.orig_h"]` 兼容两种结构） | `app_proto` 显示 `failed` 说明端口/流量不是合法协议头（扫描器探测、非标准端口混跑、抓包中途切入半流导致握手/首包缺失） |
| Modbus 功能与寻址 | `modbus.request`/`modbus.response` 下的 `function_raw`、`function_code`、`unit_id`、`transaction_id`；规则侧 `modbus: function`、`access`、`unit` | 原生 `modbus.log`（Zeek 自带字段按本机版本表头核对）与本卡自定义的 `func_code`、`func_name`、`unit_id`、`tid` | Modbus 请求和响应都走同一 TCP 流：只按 `function_raw` 统计会把响应也当成一次新请求——必须区分方向（Suricata 看 `request` 子对象或源/目的端口；Zeek 看 `is_orig`） |
| Modbus 异常响应 | `function_raw` 为请求码+0x80（如写 6 失败回 134=0x86），异常详情看手册列出的 Exception 字段（`raw`/`code`） | `modbus.log` 中异常相关列（按现场 Zeek 版本核对） | 告警里看到写功能码 `6`，但对应响应异常码非 0（如 `ILLEGAL_FUNCTION` 01、`ILLEGAL_ADDRESS` 02）：只能证明「尝试写且被拒绝」，不能证明参数被改写成功 |
| DNP3 功能与对象 | 规则 `dnp3_func`、`dnp3_obj`、`dnp3_ind`、`dnp3_data`；EVE `dnp3` 类型的 JSON 细节字段**在 8.0.2 版 `EVE事件字段格式` 文档中未展开**，写卡时以目标 8.0.x 构建实际输出的 `eve.json` 键名核对 | Zeek 原生不内置完整 DNP3 日志；用 ICSNPP-DNP3 等扩展包时，以该包文档的 `dnp3*.log` 字段为准 | 非标准主站地址（源链路地址不在主站白名单内）发起的 `select`/`operate` 更可疑；但同一站控后台切换主备机时新主站 IP 可能尚未进白名单 |
| ENIP / CIP 命令与服务 | 规则 `enip_command`、`cip_service`、`enip.cip_class`/`enip.cip_instance`/`enip.cip_attribute`、`enip.cip_status`；EVE `enip` 对象键名同上以实测输出核对 | 使用第三方 ENIP 解析包时按包文档字段核对 | ENIP 同时有 `ListIdentity`（0x63）广播/单播发现等正常管理探测流量；工程站定期身份轮询也会触发 `enip_command:99`，需限定源白名单或时间窗 |

## 失败或空结果判据

- `suricata -T` 报 `unknown keyword 'modbus_func'` 或 `failed to parse ... rule`：关键字拼写或冒号空格风格错误（对照上表把 `modbus_func:5` 改为 `modbus: function 5`）；报未定义变量（如 `$OT_ENG_STATIONS`）说明 `suricata.yaml` 的 `vars` 里没加该变量，**引用未定义变量会导致整条规则不加载**。
- `suricata -T` 通过、`eve.json` 有 `alert` 但没有 `modbus`/`dnp3`/`enip` 协议对象：两个常见原因——(1) `outputs.eve-log.types` 中对应项（`- modbus`、`- dnp3`、`- enip`）仍被注释或没加，或 `- alert` 下 `payload` 等子配置正常但协议 logger 被关；(2) 规则命中时走的是 `app-layer-event` 或通用匹配而协议事务未完整组包（如只有请求无响应且 logger 策略仅记完整事务）。检查 `app-layer.protocols.<proto>.enabled` 与 `types` 两处。
- `flow` 事件 `app_proto` 大量为 `failed` 或空：确认 `detection-ports.dp` 是否覆盖现场非标准端口（例如 Modbus 跑在 `8502/tcp` 而配置只写了 `502`）；确认抓包点能看到 TCP 三次握手（Modbus 长连接在抓包开始前已建立时，Suricata 流重组中途接管能力有限，特别是加密或状态型解析）；确认 `stream.reassembly.depth` 或 `stream-depth` 没把长流后段截断。
- Zeek 跑完没有 `ot_modbus_ops.log` 或文件只有表头：依次排查 (a) pcap 里确实没有 `{5,6,15,16,20,21,22,23}` 功能码（先 `tshark -r '<PCAP_FILE>' -Y 'modbus' -T fields -e mbtcp.modbus.func_code` —— 若字段名不确定用 `tshark -Y 'mbtcp or modbus' -V` 核对本机 Modbus 过滤名）；(b) 流量不在 `502/tcp` 上（Zeek 原生分析器靠端口或动态协议探测识别 Modbus，非标准端口未挂载分析器时不会触发 `modbus_message`）；(c) 脚本路径放错位置或模块名与文件名规范冲突导致未加载（看 Zeek stderr 报错）。
- `zeek` 报 `unknown identifier: modbus_message` 或 `Modbus::function_codes` 不存在：`@load base/protocols/modbus` 未生效或所用 Zeek 版本事件接口变化——执行 `zeek -N`（或查本机 `base/protocols/modbus` 目录）列出已加载脚本与事件名，按本机版本调整（写卡时核对）。
- DNP3 `dnp3_data` 规则离线回放不命中：DNP3 分片跨越多个链路帧或链路层确认重传干扰重组时，`dnp3_data` 看到的是重组后缓冲而非原始单包字节，单纯的单包 `content` 偏移匹配（如 `offset:`/`depth:`）可能不适用，应依赖 `dnp3_func`/`dnp3_obj` 或完整 `dnp3_data` 相对匹配。
- 性能与容量：在核心旁路链路上同时开启 `- dnp3`、`- enip`、`- modbus` 全量事务日志（且开了 `payload: yes` 或流重组 `depth: 0`）会显著增加磁盘写入与 CPU 开销；上线前先在仿真流量回放中测吞吐与丢包率（`suricata -r ... --runmode single` 不代表现场多线程实时吞吐），必要时只保留 `alert`+`flow` 而对高风险功能码按需开启协议日志。

## 对应事件与日志字段

统一对接 SIEM 时使用的日志/事件字段映射（`<LOG_PATH>` 为 Suricata `eve.json`、Zeek 各 `.log` 或 SIEM 索引路径占位符，`<EVENT_ID>` 对应下表的事件标识字段）：

| 数据源与日志文件（`<LOG_PATH>`） | `<EVENT_ID>` 对应字段与取值 | 必采关联字段 | 说明 |
| --- | --- | --- | --- |
| Suricata `eve.json` — `alert` 事件 | `<EVENT_ID>` = `alert.signature_id`（配 `alert.rev` 区分规则修订版） | `timestamp`、`src_ip`、`src_port`、`dest_ip`、`dest_port`、`proto`、`app_proto`、`flow_id`、`alert.signature`、`alert.severity`、`alert.category`、`in_iface` | 自定义 SID `1000001`–`1000003` 的 `alert` 记录仅说明规则条件命中，**不能单独证明控制写成功**，需回看响应或 PLC 审计 |
| Suricata `eve.json` — `flow` 事件 | `<EVENT_ID>` 无单一规则号，用 `event_type`（固定 `flow`）加 `app_proto` 区分（SIEM 侧记为自定义分类码） | `flow_id`、`src_ip`、`src_port`、`dest_ip`、`dest_port`、`app_proto`、`flow.start`、`flow.end`、`flow.age`、`bytes_toserver`、`bytes_toclient` | `app_proto` 为 `modbus`/`dnp3`/`enip` 说明 Suricata 应用层识别成功；`flow_id` 跨 `alert` 与 `modbus` 事件关联时按字符串处理防 64 位整数精度丢失 |
| Suricata `eve.json` — `modbus` 事件 | `<EVENT_ID>` = `modbus` 事件类型 + `modbus.request.function_raw`（或 `function_code`）作为子类型 | `modbus.id`（Suricata 内部分配的 Modbus 事务号，**不是** Modbus MBAP `transaction_id`）、`modbus.request.transaction_id`、`unit_id`、`access_type`、`error_flags` | 本页已核对 `modbus` 字段清单（`transaction_id`、`protocol_id`、`unit_id`、`function_raw`、`function_code`、`access_type`、`category`、`error_flags` 及读/写子字段）；`dnp3`/`enip` EVE 子字段因手册该节未展开，明确标「写卡时核对目标构建实际 JSON 键名」 |
| Suricata `eve.json` — `anomaly` 事件 | `<EVENT_ID>` = `anomaly.type`/`anomaly.event`（具体层级键名按目标构建 `anomaly` 输出核对） | `flow_id`、`app_proto`、`src_ip`、`dest_ip` | 应用层异常事件（`suricata.yaml.in` 说明 applayer anomaly 随 `anomaly` 默认开启）以及规则侧 `app-layer-event:modbus.flooded;` 命中的告警用于补充观测解析层异常；Modbus 畸形包、长度异常或解析失败也会落 `anomaly` 而非普通业务告警，排查「未命中自定义规则」时先看 `anomaly` |
| Zeek `conn.log` 与 `modbus.log` | `<EVENT_ID>` = 无数字 ID，用 `service`（`modbus`）或 `conn_state` / 自定义日志流名标识 | `ts`、`uid`、`id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p`、`duration`、`orig_bytes`、`resp_bytes`、`conn_state`、`missed_bytes` | `missed_bytes > 0` 表示抓包有流缺口，该连接上的功能码解析可能不完整甚至未触发 `modbus_message`；`missed_bytes` 是 Zeek 特有的高价值丢包判据 |
| Zeek 自定义 `ot_modbus_ops.log` | `<EVENT_ID>` = 固定日志类型 `ot_modbus_ops` + `func_code`（SIEM 规则映射为自定义编号） | `ts`、`uid`、`is_orig`、`src`、`dst`、`dst_port`、`unit_id`、`func_code`、`func_name`、`tid` | 按 `uid`+`tid`+`is_orig` 对齐同一条请求的响应记录；若只看到请求无响应，先看 `conn.log` 的 `missed_bytes` 与持续时间 |

ATT&CK 对应（仅按公开行为语义给出核对方向，具体版本归属写卡时核对）：未授权工业协议写/控制命令方向可对照 MITRE ATT&CK for ICS `T1692`（Unauthorized Message，含子技术按具体写命令核对，库内 [SIL与SIS架构机制](../SIS安全仪表/SIL与SIS架构机制.md) 已核对 `T1692.001` 用于 SIS 命令消息语境）、`T0859`（Valid Accounts，若涉及凭据滥用）与 `T0886`（Remote Services，远程管理会话）；纯被动解析脚本与只读检测规则本身**不产生**攻击行为映射。

## 来源与许可

- Suricata 8.0.2 官方用户手册（发布者：Open Information Security Foundation (OISF) 与 Suricata contributors）：
  - Modbus Keywords（固定提交 `79db7b1ad444c76530c6eac8702c5e01b7c24a56`）：`https://github.com/OISF/suricata/blob/79db7b1ad444c76530c6eac8702c5e01b7c24a56/doc/userguide/rules/modbus-keyword.rst`；在线文档 <https://docs.suricata.io/en/latest/rules/modbus-keyword.html>。
  - DNP3 Keywords（同固定提交）：`https://github.com/OISF/suricata/blob/79db7b1ad444c76530c6eac8702c5e01b7c24a56/doc/userguide/rules/dnp3-keywords.rst`；在线文档 <https://docs.suricata.io/en/latest/rules/dnp3-keywords.html>。
  - ENIP/CIP Keywords（同固定提交）：`https://github.com/OISF/suricata/blob/79db7b1ad444c76530c6eac8702c5e01b7c24a56/doc/userguide/rules/enip-keyword.rst`；在线文档 <https://docs.suricata.io/en/latest/rules/enip-keyword.html>。
  - EVE JSON Output / Formats（同提交）：在线文档 <https://docs.suricata.io/en/latest/output/eve/json-output.html>（本地转换稿对应 `EVE事件字段格式.md` 与 `EVE输出配置.md`，本地链接若指 `本地阅读` 目录会指向 Git 忽略的本地阅读稿，故此处用上游固定提交与官方 URL 给出出处）。
  - 上游手册许可：**CC BY-NC 4.0**（需署名、非商业使用条件，本库文档许可证说明见 [来源与许可](../../../检测响应/网络入侵检测/Suricata官方手册/来源与许可.md)）；本卡仅按手册语法事实自写归纳与示例规则，不整页复制上游手册文本；商业部署引用上游手册原文时须另行确认 CC BY-NC 4.0 的非商业条件或寻求授权。
  - 版本与取得时间：手册版本 Suricata 8.0.2（2026-12-20 取得归档，本卡 2026-12-24 核对）；适用 8.0.x 系列，具体新增/变更关键字以目标 8.0.x 小版本手册为准。
- Suricata 上游配置模板与源码（OISF/suricata，提交 `1699232e2e7565f30823dbc2964ce0639dc382a1`，GPL-2.0）：本地归档 [suricata.yaml.in](../../../检测响应/检测工程与证据/网络检测与协议日志/上游原文/suricata/suricata.yaml.in)（`modbus`/`dnp3`/`enip` 默认 `enabled: no`、默认 EVE `types` 注释状态、`request-flood` 与 `stream-depth: 0` 注释、`MODBUS_PORTS`/`DNP3_PORTS` 与 `MODBUS_*`/`DNP3_*`/`ENIP_*` 变量均据此核对），原始仓库 <https://github.com/OISF/suricata>，本卡核对时间 2026-12-24；引用配置结构，不并入自写 MIT 段。
- Zeek 上游脚本与文档：
  - Zeek `conn_main.zeek` 等本地归档：上游仓库 <https://github.com/zeek/zeek>，固定提交 `13366d62d5eff903623ccc9bd00491f438098b85`，许可 BSD-3-Clause；Zeek 官方文档选集固定提交 `a30a11fb6da620d61a8722d57a7f4ae8a73566f8`（zeek-docs，CC BY 4.0，[来源与许可](../../../网络流量/网络检测工程/Zeek官方手册/来源与许可.md)），日志格式与 `Log::create_stream`/`Log::write` 语法参考 [logging.md](../../../网络流量/网络检测工程/Zeek官方手册/阅读/frameworks/logging.md) 与 [log-formats.md](../../../网络流量/网络检测工程/Zeek官方手册/阅读/log-formats.md)；`LogAscii::use_json=T` 命令口径参考库内 [在独立目录中把已有 PCAP 转成 Zeek JSON 日志](../../Zeek日志/在独立目录中把已有%20PCAP%20转成%20Zeek%20JSON%20日志.md)（引用 Zeek 9.0.2 快速入门命令）。均于 2026-12-24 核对。
  - Zeek UMAS 自定义 Modbus 脚本范例：`znpa-umas`（Eindhoven University of Technology，BSD-3-Clause），本地原文件 [main.zeek](../PLC与SCADA平台/上游原文/znpa-umas/scripts/main.zeek)（提供 `@load base/protocols/modbus`、`modbus_message(c, headers, is_orig)`、`headers$uid`/`headers$tid`/`headers$function_code`、`Modbus::function_codes`、`Log::create_stream` 等接口的已核对参照）。本卡 `ot_modbus_ops.zeek` 为独立自写简化脚本（只按功能码过滤写日志，不复用其原始流解析代码）。
  - 第三方 ICS 解析扩展参考：Zeek Package Manager <https://packages.zeek.org/> 与 ICSNPP 系列公开仓库（如 <https://github.com/cisagov/ICSNPP-DNP3>、<https://github.com/cisagov/ICSNPP-EthernetIP>，BSD-3-Clause 类上游许可，包字段以各仓库 README 写卡时核对）；本卡未归档其源码，故不在本地链接。
- Suricata 软件许可：GPL-2.0（本卡只给配置片段与自定义规则文本，自写规则/配置说明按项目补写 MIT 发布；自定义规则本身用 Suricata 语法表达，不构成 GPL 衍生分发问题，但若打包分发基于 Suricata 预置规则改写的规则文件，须保留原规则版权与许可声明）。
- 自写部分：项目补写，MIT 许可，见 [来源及许可说明](../../../参考资料/来源说明/本项目自写片段.md)。适用条件：仅用于书面授权的离线 pcap 回放、隔离靶场与自有旁路监测传感器；自定义规则部署到生产 IPS 阻断模式前必须单独评估误阻断风险与审批。

## 证据状态

证据状态：文档核对。规则关键字、数值/地址语义、`suricata.yaml.in` 默认开关与 EVE 类型列表均对照库内固定提交的官方文档与模板静态核对；`ot_modbus_ops.zeek` 事件签名与 API 对照库内已核对的 Zeek 脚本源码核对。未在本机运行 Suricata 或 Zeek 回放实测，所有 `eve.json` 与 `.log` 示例均为合成结构示意；`dnp3`/`enip` EVE 子字段与 ICSNPP 扩展字段已如实标「写卡时核对」。
