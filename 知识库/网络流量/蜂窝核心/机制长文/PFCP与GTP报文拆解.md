# PFCP 与 GTP 报文拆解（R-DEEP-039）

本页拆解蜂窝核心用户面与控制面三类协议：GTPv1-U（3GPP TS 29.281）、GTPv2-C（3GPP TS 29.274）与 PFCP（3GPP TS 29.244，5GC N4 接口），聚焦 TEID/SEID 编号、会话建立与修改流程，以及 `tshark` 显示过滤字段。核心网网元关系与 SBA/N2/N3 边界见同目录 R-DEEP-038 条目 `4G5G核心网SBA与N2N3.md`（由主控合并后可用）。

证据状态：**文档核对**。3GPP 标准原文未归档，字段与常量以 Open5GS `v2.7.6` 与 Wireshark `770e4131e6513d1b5f956fb2ec7a39f417e7fc0c` 源码注释核对，条款号按实现注释引用；未运行核心网或抓取真实用户面流量。

## 1. 范围与占位符

- 覆盖：GTPv1-U 8/16 字节头与 PDU Session Container、GTPv2-C 12 字节头与会话信令、PFCP 16 字节头与 N4 关联/会话流程、TEID 与 SEID 的映射关系、`tshark` 过滤字段。
- 不在范围：NGAP/S1AP 完整流程、用户面加密、真实运营商网络抓包与攻击步骤。
- 占位符：`<PCAP_FILE>`、`<TEID>`、`<SEID>`、`<N4_IP>`、`<GTPU_IP>`、`<UE_IP>`；地址示例只用回环 `127.0.0.4`/`127.0.0.7` 与文档网段 `192.0.2.0/24`、`2001:db8::/32`。
- 上游原文：[上游原文/README.md](../上游原文/README.md)、[SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。

## 2. GTPv1-U（TS 29.281）：TEID 与用户面封装

GTPv1-U 头最小 8 字节：Flags(1)、Message Type(1)、Length(2)、TEID(4)；置 `E`（Extension）位时追加 Sequence Number/N-PDU Number/Next Extension Header Type 共 4 字节。Open5GS 在 [lib/gtp/v2/message.h](../上游原文/open5gs/lib/gtp/v2/message.h) 第 39–66 行同时定义 GTP-U 与 GTPv2-C 头，并注明消息类型来自 TS 29.281 Release 11：

> `#define OGS_GTPV1U_HEADER_LEN   8`（第 39 行）
> `#define OGS_GTPU_FLAGS_V 0x20`、`PT 0x10`、`E 0x04`、`S 0x02`、`PN 0x01`（第 53–57 行）
> `/* GTP-U message type, defined in 3GPP TS 29.281 Release 11 */`（第 60 行）
> `#define OGS_GTPU_MSGTYPE_ECHO_REQ 1`、`ERR_IND 26`、`END_MARKER 254`、`GPDU 255`（第 61–66 行）

5GC 中 N3/N6 用户面常见 16 字节头（Flags=`0x34` 即 V+PT+E、Type=`0xff` T-PDU），其后 4 字节扩展头携带 PDU Session Container：[lib/gtp/v1/types.h](../上游原文/open5gs/lib/gtp/v1/types.h) 第 34–70 行给出完整字节布局：

> `#define OGS_GTPV1U_5GC_HEADER_LEN 16`（第 34 行）
> `o Flags(1byte) : 0x34`、`o Message Type(1byte) : T-PDU (0xff)`、`o TEID(4byte) : 0x00000001`（第 37–40 行）
> `#define OGS_GTP1_EXTENSION_HEADER_TYPE_PDU_SESSION_CONTAINER 0x85`（第 56 行）
> `#define OGS_GTP1_EXTENSION_HEADER_PDU_TYPE_DL_PDU_SESSION_INFORMATION 0`、`..._UL_... 1`（第 62–63 行）
> `paging_policy_presence:1; reflective_qos_indicator:1; qos_flow_identifier:6;`（第 66–68 行）

TEID（Tunnel Endpoint Identifier）是 32 位本地隧道端点标识，只在一端节点内唯一：gNB/SGW 侧下行 TEID 与 UPF/SGW-U 侧上行 TEID 成对出现，由控制面通过 F-TEID（Fully Qualified TEID）交换。Wireshark 在 [packet-gtp.c](../上游原文/wireshark/epan/dissectors/packet-gtp.c) 注册 `gtp.message`（第 11892–11894 行）、`gtp.teid`（第 12258 行）与 `gtp.seq_number`（第 12237–12239 行），并默认在 UDP 2123（GTP-C）与 2152（GTP-U）端口解析（第 88–89、13424–13426 行）。

## 3. GTPv2-C（TS 29.274）：控制面会话流程

GTPv2-C 头固定 12 字节：Version:3/Piggybacked:1/TEID Presence:1/Spare:3、Message Type(1)、Length(2)、TEID(4)（无 TEID 时该 4 字节为 Sequence Number 与 Spare）。[lib/gtp/v2/message.h](../上游原文/open5gs/lib/gtp/v2/message.h) 第 40–50、69–91 行：

> `#define OGS_GTPV2C_HEADER_LEN 12`、`#define OGS_GTP2_TEID_LEN 4`（第 40–41 行）
> `ED4(uint8_t version:3;, uint8_t piggybacked:1;, uint8_t teid_presence:1;, uint8_t spare1:3;)`（第 47–50 行）
> `#define OGS_GTP2_CREATE_SESSION_REQUEST_TYPE 32`、`..._RESPONSE_TYPE 33`（第 86–87 行）
> `#define OGS_GTP2_MODIFY_BEARER_REQUEST_TYPE 34`、`..._RESPONSE_TYPE 35`（第 88–89 行）
> `#define OGS_GTP2_DELETE_SESSION_REQUEST_TYPE 36`、`..._RESPONSE_TYPE 37`（第 90–91 行）

EPC 典型会话流程：MME 向 SGW-C 发 Create Session Request（32，含 IMSI、APN、F-TEID 与 Bearer Context），SGW-C 回应 Create Session Response（33，分配 S5/S8 与 S11 侧 F-TEID）；切换或承载变更用 Modify Bearer Request/Response（34/35）更新 eNodeB 侧 S1-U TEID；Detach/承载释放用 Delete Session Request/Response（36/37）。F-TEID 的接口类型枚举见 [lib/gtp/v2/types.h](../上游原文/open5gs/lib/gtp/v2/types.h) 第 462–485 行，注释 `/* 8.22 Fully Qualified TEID (F-TEID) */`，包含 `S1_U_ENODEB_GTP_U (0)`、`S5_S8_SGW_GTP_U (4)`、`S11_MME_GTP_C (10)` 等。Wireshark 对应过滤字段见 [packet-gtpv2.c](../上游原文/wireshark/epan/dissectors/packet-gtpv2.c) 第 10115–10155 行：`gtpv2.version`、`gtpv2.flags`、`gtpv2.message_type`、`gtpv2.teid`、`gtpv2.seq`。

## 4. PFCP（TS 29.244，N4）：SEID 与会话规则

PFCP 使用 UDP 8805，头固定 16 字节：Flags 首字节含 Version:3/MP:1/SEID Presence(S):1；Message Type(1)、Length(2)、SEID(8)（S=1 时存在，否则为 4 字节 Sequence Number + 4 字节 Spare），随后是 4 字节 Sequence Number 与 Spare。[lib/pfcp/message.h](../上游原文/open5gs/lib/pfcp/message.h) 第 38–91 行：

> `/* 5.1 General format */`、`#define OGS_PFCP_HEADER_LEN 16`、`#define OGS_PFCP_SEID_LEN 8`（第 38–40 行）
> `ED4(uint8_t version:3;, uint8_t spare1:3;, uint8_t mp:1;, uint8_t seid_presence:1;)`（第 44–47 行）
> `#define OGS_PFCP_ASSOCIATION_SETUP_REQUEST_TYPE 5`、`..._RESPONSE_TYPE 6`（第 71–72 行）
> `#define OGS_PFCP_SESSION_ESTABLISHMENT_REQUEST_TYPE 50`、`..._RESPONSE_TYPE 51`（第 84–85 行）
> `#define OGS_PFCP_SESSION_MODIFICATION_REQUEST_TYPE 52`、`..._DELETION_REQUEST_TYPE 54`（第 86–89 行）

N4 流程分两层：**PFCP Association**（心跳 1/2、Association Setup 5/6、Update 7/8、Release 9/10）建立 SMF 与 UPF 之间的关联，不含 SEID；**PFCP Session**（Establishment 50/51、Modification 52/53、Deletion 54/55、Report 56/57）由 SMF 为单个 PDU 会话分配 64 位 SEID 并下发 PDR/FAR/URR/QER。SEID 在 N4 关联内唯一；F-SEID 结构（[lib/pfcp/types.h](../上游原文/open5gs/lib/pfcp/types.h) 第 574–587 行 `uint64_t seid`）把 SEID 与 IPv4/IPv6 地址绑定，用于 N4 关联切换。

PDR 匹配规则后由 FAR 的 Apply Action 决定转发、丢弃或缓冲：[lib/pfcp/types.h](../上游原文/open5gs/lib/pfcp/types.h) 第 368–389 行摘录 TS 29.244 8.2.26：

> `Bit 1 – DROP (Drop): when set to 1, this indicates a request to drop the packets.`
> `Bit 2 – FORW (Forward): ...`、`Bit 3 – BUFF (Buffer): ...`、`Bit 5 – DUPL (Duplicate): ...`

Wireshark [packet-pfcp.c](../上游原文/wireshark/epan/dissectors/packet-pfcp.c) 第 49 行 `#define UDP_PORT_PFCP 8805 /* IANA-registered */`，第 22062 行注册 `udp.port`；过滤字段包括 `pfcp.msg_type`（第 15322 行）、`pfcp.seid`（第 15447 行）、`pfcp.seqno`（第 15452 行）、`pfcp.ie_type`（第 15491 行）、`pfcp.s`（第 15352 行）。

## 5. TEID / SEID 映射与会话时序

1. UE 注册与 PDU 会话建立：AMF 经 NGAP 与 gNB 交换 N2 信息，SMF 通过 PFCP Session Establishment Request（50，新 SEID）向 UPF 下发 N3 入口 PDI 与 N6 出口 FAR，UPF 返回分配的 N3 TEID 与 N6 隧道信息（51）。
2. SMF 通过 NGAP PDU Session Resource Setup 把 UPF 的 N3 TEID 与地址经 AMF 传给 gNB；gNB 把自身上行 TEID 返回，SMF 再以 PFCP Session Modification Request（52）更新 UPF 的 FAR，形成「gNB 上/下行 TEID ↔ UPF N3 TEID ↔ N4 SEID」三元组。
3. EPS 侧对应为 S11/S5-S8 GTPv2-C 的 F-TEID 交换 + S1-U/S5-U GTPv1-U 隧道；PFCP 只用于 4G SGW-C/SGW-U 分离场景（Sxb 接口），与 5GC N4 同源。
4. 会话释放由 PFCP Session Deletion Request（54）或 GTPv2-C Delete Session Request（36）触发，TEID/SEID 应随之失效；离线复查时重点核对旧 TEID 是否仍出现在 N3 抓包中。

## 6. `tshark` 过滤字段与本地核对命令

字段来源均见第 2–4 节归档解析器，命令只用于自有离线 pcap 或隔离靶场抓包：

```bash
# 1) 只看 N4 PFCP 关联与会话建立/修改/删除（UDP 8805）
tshark -r <PCAP_FILE> -Y "udp.port == 8805 && pfcp.msg_type in {1,2,5,6,50,51,52,53,54,55}" \
  -T fields -e frame.time_relative -e ip.src -e ip.dst -e pfcp.s -e pfcp.seid -e pfcp.seqno -e pfcp.msg_type

# 2) 按 SEID 追踪单个 PFCP 会话的 IE 变化
tshark -r <PCAP_FILE> -Y "pfcp.seid == <SEID>" -T fields \
  -e pfcp.msg_type -e pfcp.ie_type -e pfcp.seqno

# 3) 只看 N3 GTP-U T-PDU 与指定 TEID，核对扩展头/QFI
tshark -r <PCAP_FILE> -Y "udp.port == 2152 && gtp.message == 0xff && gtp.teid == <TEID>" \
  -T fields -e frame.time_relative -e ip.src -e ip.dst -e gtp.teid -e gtp.seq_number -e gtp.ext

# 4) 核对 EPC GTPv2-C 会话信令与 TEID
tshark -r <PCAP_FILE> -Y "udp.port == 2123 && gtpv2.message_type in {32,33,34,35,36,37}" \
  -T fields -e frame.time_relative -e ip.src -e ip.dst -e gtpv2.teid -e gtpv2.seq -e gtpv2.message_type
```

- `pfcp.msg_type` 与 `gtpv2.message_type` 在 Wireshark 中按十进制/十六进制显示取决于版本，写卡前用 `tshark -G fields | grep -E '^(pfcp|gtp|gtpv2)\.'` 核对本机字段表。
- 若核心网使用非标准端口，需在 Wireshark 首选项或 `-d udp.port==<PORT>,pfcp` 中指定解码，不能仅按端口过滤后假定字段已解析。

## 7. 检测观测与核对清单

| 观测面 | 关键字段 | 判读用途 |
| --- | --- | --- |
| N4 PFCP 会话 | `pfcp.msg_type`、`pfcp.seid`、`pfcp.s`、`pfcp.seqno`、`pfcp.ie_type` | 关联 PDR/FAR 下发、SEID 变更、会话删除是否成对；SEID 复用或异常删除需结合 SMF 重启判断 |
| N3 GTP-U | `gtp.message`、`gtp.teid`、`gtp.seq_number`、PDU Session Container 的 QFI | 识别 T-PDU 隧道与未知 TEID 注入；QFI 与 S-NSSAI 对应关系需按配置核对 |
| EPC GTPv2-C | `gtpv2.message_type`、`gtpv2.teid`、`gtpv2.seq`、F-TEID IE | 跟踪 Create/Modify/Delete Session 与 TEID 分配是否一致 |
| 网元日志 | SMF/UPF `PFCP Association`、`Session Establishment`、`TEID` 分配记录；AMF `PDU Session` 关联 | 与抓包时间窗对齐，区分正常重建立与异常控制面行为 |

- [ ] 先确认解码端口与协议首选项，再按 `pfcp.*`/`gtp.*` 字段过滤；否则字段全为空。
- [ ] 单个 TEID/SEID 变化可能来自正常切换、SMF/UPF 重启或 UPF 池负载均衡，不单独判为攻击。
- [ ] GTP-U（User Plane）与 GTPv2-C/GTP-C（Control Plane）同用 UDP 2123/2152 时通过 Version 位与 Message Type 区分，避免把 GTPv1-C 与 GTPv2-C 混为一谈。
- [ ] 仅在自有核心网或书面授权的隔离靶场抓包；抓包含用户面 IP 与标识，离线保存需脱敏。
- [ ] ATT&CK 映射：本页为协议机制拆解，不填 Technique ID；写检测卡时按具体行为核对。

## 8. 来源与许可

- 上游原文：Open5GS `v2.7.6` / `d9d3abdd480be96fac3bc8a997e83446648763ca`（AGPL-3.0-or-later，<https://github.com/open5gs/open5gs>），库内 [open5gs/](../上游原文/open5gs/)；Wireshark `770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`（GPL-2.0-or-later，<https://github.com/wireshark/wireshark>），库内 [wireshark/](../上游原文/wireshark/)。均于 2026-12-24 取得并原样保存；**独立归档，不并入自写 MIT 内容**。
- 未取得：3GPP TS 29.281、TS 29.274、TS 29.244 标准原文（需订阅）；文中条款号按上述开源实现注释核对，不替代标准原文。
- 自写部分：本库原创，采用 MIT 许可；证据状态为**文档核对**。适用条件：仅用于授权隔离靶场的协议分析与检测开发，不提供对第三方核心网的探测或操作授权。

<!-- kb-navigation:start -->

- [上游原文/](../上游原文/README.md)

<!-- kb-navigation:end -->
