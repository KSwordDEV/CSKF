# IEC 61850 MMS / GOOSE / SV 变电站协议补充（R-AUDIT-67）

范围：补充 IEC 61850 的 MMS、GOOSE 与 SV（Sampled Values）报文机制、抓包与只读核查方法、异常注入前提与检测观测。

通用工控测绘、分区、检测与安全边界见既有 [测绘与分区](../测绘与分区.md)、[OT检测](../OT检测.md)、[安全边界](../安全边界.md) 与 [IEC104.md](../IEC104.md)。

安全边界：仅适用于授权实验台与隔离仿真环境，默认只读，先评估停机与保护跳闸风险，禁止对生产变电站操作或注入报文。

## 机制与材料拆解

### 1. MMS（客户端/服务器，TCP/COTP）

- [libiec61850/config/stack_config.h](上游原文/libiec61850/config/stack_config.h) 给出 MMS 协议栈可核对条款：
  - `CONFIG_COTP_MAX_TPDU_SIZE 8192`（注释“maximum COTP (ISO 8073) TPDU size - valid range is 1024 - 8192”）。
  - `CONFIG_MMS_MINIMUM_PDU_SIZE 128`、`CONFIG_MMS_MAXIMUM_PDU_SIZE 65000`、`CONFIG_MAXIMUM_TCP_CLIENT_CONNECTIONS 100`、`CONFIG_MMS_SUPPORT_TLS 1`。
  - `MMS_DEFAULT_PROFILE` 下启用的服务：`MMS_READ_SERVICE`、`MMS_WRITE_SERVICE`、`MMS_GET_NAME_LIST`、`MMS_JOURNAL_SERVICE`、`MMS_GET_VARIABLE_ACCESS_ATTRIBUTES`、`MMS_DATA_SET_SERVICE`、`MMS_STATUS_SERVICE`、`MMS_IDENTIFY_SERVICE`、`MMS_FILE_SERVICE`、`MMS_OBTAIN_FILE_SERVICE`、`MMS_DELETE_FILE_SERVICE`。
  - 第 253 行注明“support flat named variable name space required by IEC 61850-8-1 MMS mapping”；第 263 行提供 `CONFIG_MMS_RAW_MESSAGE_LOGGING 1`。
- 控制与报告侧关键项：`CONFIG_IEC61850_CONTROL_SERVICE 1`、`CONFIG_CONTROL_DEFAULT_SBO_TIMEOUT 15000`（select-before-operate 超时，单位为秒）、`CONFIG_IEC61850_REPORT_SERVICE 1`、`CONFIG_IEC61850_SETTING_GROUPS 1`、`CONFIG_IEC61850_RCB_ALLOW_ONLY_PRECONFIGURED_CLIENT 0`、`CONFIG_IEC61850_SUPPORT_USER_READ_ACCESS_CONTROL 1`。
- 第 302–305 行告警指出 `CONFIG_IEC61850_CONTROL_SERVICE` 依赖 `MMS_WRITE_SERVICE`；`MMS_JOURNAL_SERVICE` 依赖 `CONFIG_IEC61850_LOG_SERVICE`。
- 机制结论：MMS 提供读写、文件与控制服务；IEC 61850-8-1 MMS 通常运行在 TCP 102 的 COTP 之上，具体端口与 TLS 配置写卡时核对。

### 2. GOOSE（二层组播，EtherType 0x88B8）

- [libiec61850/src/goose/goose_publisher.c](上游原文/libiec61850/src/goose/goose_publisher.c) 的 `prepareGooseBuffer()` 逐字节组装以太网帧：
  - 默认目的地址取 `CONFIG_GOOSE_DEFAULT_DST_ADDRESS`（[libiec61850/config/stack_config.h](上游原文/libiec61850/config/stack_config.h) 第 122 行 `{0x01, 0x0c, 0xcd, 0x01, 0x00, 0x01}`）。
  - 可选 802.1Q 优先级标签 `0x81 0x00`，`tci1 = priority << 5` 加 VLAN-ID 高字节；默认 `CONFIG_GOOSE_DEFAULT_PRIORITY 4`、`CONFIG_GOOSE_DEFAULT_VLAN_ID 0`。
  - 写入 `/* EtherType GOOSE */ 0x88 0xB8` 与 16 位 `APPID`（默认 `CONFIG_GOOSE_DEFAULT_APPID 0x1000`），长度字段 `0x00 0x08`，缓冲区上限 `GOOSE_MAX_MESSAGE_SIZE 1518`。
- [libiec61850/src/goose/iec61850_goose.asn](上游原文/libiec61850/src/goose/iec61850_goose.asn) 定义 `IEC61850SpecificProtocol ::= CHOICE { goosePdu [APPLICATION 1] IMPLICIT IECGoosePdu }`。
- `IECGoosePdu` 字段依次为 `gocbRef`、`timeAllowedtoLive`、`datSet`、`goID`、`t`、`stNum`、`sqNum`、`simulation`（默认 FALSE）、`confRev`、`ndsCom`、`numDatSetEntries`、`allData`。
- [libiec61850/src/goose/goose_subscriber.c](上游原文/libiec61850/src/goose/goose_subscriber.c) 的 `GooseSubscriber_isValid()` 同时检查 `stateValid` 与 `Hal_getMonotonicTimeInMs() > self->invalidityTime`。
- `GooseSubscriber_create()` 默认 `dstMac` 全 FF、`appId = -1`、`isObserver = false`，需显式设置过滤条件。
- 重传节律见 `stack_config.h`：`CONFIG_GOOSE_STABLE_STATE_TRANSMISSION_INTERVAL 5000`（稳定态 5000 ms）、`CONFIG_GOOSE_EVENT_RETRANSMISSION_INTERVAL 500`、`CONFIG_GOOSE_EVENT_RETRANSMISSION_COUNT 2`。

### 3. SV / SMV（二层组播，EtherType 0x88BA）

- [libiec61850/src/sampled_values/sv_publisher.c](上游原文/libiec61850/src/sampled_values/sv_publisher.c) 定义：`CONFIG_SV_DEFAULT_DST_ADDRESS CONFIG_GOOSE_DEFAULT_DST_ADDRESS`、`CONFIG_SV_DEFAULT_PRIORITY 4`、`CONFIG_SV_DEFAULT_VLAN_ID 0`、`CONFIG_SV_DEFAULT_APPID 0x4000`、`SV_MAX_MESSAGE_SIZE 1518`。
- `preparePacketBuffer()` 写入 `/* EtherType Sampled Values */ 0x88 0xBa` 与 APPID 高/低字节；ASDU 结构含 `svID`、`smpCnt`、`smpCntLimit` 与 `confRev`。
- [libiec61850/src/sampled_values/sv_subscriber.c](上游原文/libiec61850/src/sampled_values/sv_subscriber.c) 的 `SVReceiver_startThreadless()` 以 `Ethernet_setProtocolFilter(self->ethSocket, ETH_P_SV)` 过滤协议，`SVReceiver_handleL2Message()` 进入 `parseSVMessage()`。
- `struct sSVSubscriber_ASDU` 保存 `svIdBuf`、`svId`、`smpCnt` 与 `checkDestAddr` 选项，说明订阅侧可按目的 MAC 与 APPID 双重匹配。

### 4. 抓包与只读核查（授权实验台）

- 二层组播只读抓包（不发送任何帧）：`tcpdump -ni <IFACE> -s 0 -w <PCAP_FILE> 'ether proto 0x88b8 or ether proto 0x88ba'`；条件：在已授权镜像口或实验台接口抓包，避免影响保护过程；作用：同时捕获 GOOSE 与 SV 原始帧。
- 离线帧筛选：`tshark -r <PCAP_FILE> -Y 'eth.type == 0x88b8 || eth.type == 0x88ba' -T fields -e frame.number -e eth.type -e eth.dst -e _ws.col.Info`；条件：已有抓包时核对目的 MAC、EtherType 与 APPID/报文摘要；作用：按 EtherType 区分 GOOSE（0x88b8）与 SV（0x88ba）。
- MMS 会话只读核对：`tshark -r <PCAP_FILE> -Y 'tcp.port == 102' -T fields -e frame.number -e ip.src -e ip.dst -e tcp.flags -e _ws.col.Info`；条件：核对客户端/服务器关联与读写/报告节奏；作用：提取 TCP 102 会话的报文方向与标志，COTP/MMS 细分字段名写卡时核对。

### 5. 三层协议对照表

| 协议 | 承载与目的 | 关键标识 | 主要风险核对点 |
| --- | --- | --- | --- |
| MMS | TCP/COTP 客户端—服务器，读写/报告/控制/文件服务 | TCP 102（现场写卡时核对）、COTP TPDU 8192 | 写服务与控制对象权限、文件服务与关联来源 |
| GOOSE | 二层组播，EtherType 0x88B8 | APPID 0x1000、目的 MAC `01:0c:cd:01:00:01`、VLAN 优先级 4 | `stNum`/`sqNum` 回退、`simulation` 置位、`timeAllowedToLive` 超时 |
| SV | 二层组播，EtherType 0x88BA | APPID 0x4000、目的 MAC 同 GOOSE 默认 | `smpCnt` 不连续、`svID`/`confRev` 变更、采样频率异常 |

### 6. 核查记录字段

- 实验台记录：`<IED_ID>`、`<IFACE>`、`<PCAP_FILE>`、`<VLAN_ID>`、`<APPID>`、`<GOOCB_REF>`、`<SVID>`，不填真实变电站装置名与过程层地址。
- 抓包记录：捕获接口、镜像口来源、时间同步方式、帧数与起止时间；异常样本仅存授权实验台，不并入正式库。
- 证据边界：本页未编译 libiec61850、未运行发布/订阅示例、未对真实过程层网络抓包或注入；表中默认值来自上游配置，现场以 PIXIT/ICD 与装置实际配置为准。

### 7. 与既有 OT 协议卡的分工

- [IEC104.md](../IEC104.md) 覆盖 IEC 60870-5-104 的 U/S/I 帧与总召；本页只覆盖 IEC 61850 的 MMS/GOOSE/SV，不重复总召流程。
- [OT检测.md](../OT检测.md) 覆盖通用 OT 流量检测与 Suricata 规则核验；本页提供变电站三层协议的字段与前提输入。
- [安全边界.md](../安全边界.md) 与 [测绘与分区.md](../测绘与分区.md) 规定授权实验台、只读优先级与快照回滚，本页所有抓包与核查动作以其为前提。
- 通用工控协议 fuzz 实验台见 [代码卡/协议fuzz.md](../代码卡/协议fuzz.md)，本页不提供 GOOSE/SV 注入脚本。

## 检测观测与核对清单

- 异常注入前提（用于评估风险与设卡，非操作步骤）：GOOSE/SV 注入需与订阅端处于同一二层组播域或经 R-GOOSE/R-SMV 路由（后者需 mbedTLS 支持，见 `stack_config.h` 第 163/168 行），并匹配 EtherType、APPID、VLAN、目的 MAC、GoCBRef/datSet/confRev。
- 订阅端有效性判据：按 `stNum`/`sqNum` 单调性与 `timeAllowedToLive` 判定数据有效性，因此序号回退、仿真标志置位（`simulation=TRUE`）与生命周期超时是关键观测点。
- MMS 写操作前提：客户端可建关联且 `MMS_WRITE_SERVICE` 与相应控制对象权限允许；`stack_config.h` 中 `CONFIG_GOOSE_*_WRITABLE 0` 等默认只读位与 `CONFIG_IEC61850_RCB_ALLOW_ONLY_PRECONFIGURED_CLIENT 0` 决定配置面暴露程度。
- 信号与字段：GOOSE 的 `gocbRef`、`timeAllowedtoLive`、`stNum`、`sqNum`、`simulation`、`confRev`、`numDatSetEntries`；SV 的 `svID`、`smpCnt`、`confRev`、APPID 与 `eth.dst`；tshark 具体字段路径写卡时核对。
- MMS 信号：关联建立频率、GetNameList/Read/Write/File 服务与报告控制块变更。
- 误报边界：保护动作期间 GOOSE 事件重传（500 ms 间隔、2 次）与 `stNum` 递增、SV 高频率正常采样、装置重启后的 `sqNum` 归零与工程调试 `simulation=TRUE` 均可能触发规则；需结合检修窗口、IED 台账与正常基线区分。
- 隔离与回滚：抓包与核查仅用镜像口或实验台，异常注入实验必须断电/断开过程层链路后再恢复，先执行 [安全边界](../安全边界.md) 中的快照与回滚流程。
- ATT&CK ID：写卡时核对（本批未逐条映射 technique ID；OT 检测入口见 [OT检测](../OT检测.md)）。

## 来源与许可

- 来源：mz-automation/libiec61850（https://github.com/mz-automation/libiec61850），固定 tag `v1.6.3`，提交 `852d5ec6b7b434e9c7ddd1869a1959482cbe41a8`，许可 GNU GPL v3（[上游原文/libiec61850/COPYING](上游原文/libiec61850/COPYING)）。
- 取得时间：2026-12-24；GPL 上游独立归档，不并入自写 MIT 内容。
- 适用条件：仅静态摘录用于变电站协议机制、只读核查字段与检测观测设计；不编译、不运行发布/订阅程序，不对真实过程层网络抓包或注入；现场装置支持的服务、端口、VLAN 与 APPID 以设备 PIXIT/ICD 文件为准。
- 证据状态：静态摘录。
