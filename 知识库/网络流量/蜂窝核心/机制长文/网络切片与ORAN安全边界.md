# 网络切片与 O-RAN 开放接口安全边界（R-DEEP-042）

本页聚焦 5G 网络切片标识与隔离边界（S-NSSAI/NSI）、O-RAN 近实时 RIC 的 E2AP 接口，以及 F1/NG 开放接口的攻击面；5GC SBA、N2/N3 与 AMF/SMF/UPF 基础见同目录 R-DEEP-038 条目 `4G5G核心网SBA与N2N3.md`（由主控合并后可用），用户面协议与 N4 见 [PFCP与GTP报文拆解.md](PFCP与GTP报文拆解.md)。3GPP 依据为 TS 23.501/23.502/29.571，O-RAN 依据为 E2AP v1.00 与 O-RAN.WG3 接口规范。

证据状态：**静态摘录**。Open5GS `v2.7.6`、o-ran-sc/ric-plt-e2 `6.0.8` 与 Wireshark `770e4131e6513d1b5f956fb2ec7a39f417e7fc0c` 源码于 2026-12-24 取得并静态阅读；标准原文未归档，条款号按实现注释引用；未部署 RIC、未连接真实 gNB 或核心网。

## 1. 范围与占位符

- 覆盖：S-NSSAI（SST/SD）在 NAS/NGAP/F1AP 中的表示与拒绝原因、SMF 选择中的切片匹配、NSI 逻辑隔离边界；E2AP PDU 过程与 SCTP 承载参数；F1/NG 开放接口的信任边界与观测字段。
- 不在范围：5GC 基础网元拓扑、无线物理层安全、对真实运营商切片或 O-RAN 设备的测试步骤。
- 占位符：`<SST>`、`<SD>`、`<MCC>`、`<MNC>`、`<TAC>`、`<DNN>`、`<E2_NODE_ID>`、`<RIC_ID>`、`<PCAP_FILE>`；示例 PLMN `999/70`、`192.0.2.0/24`、`2001:db8::/32`。
- 上游原文：[上游原文/README.md](../上游原文/README.md)、[SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。

## 2. S-NSSAI 与 NSI 隔离边界

S-NSSAI（Single Network Slice Selection Assistance Information）由必选 SST（Slice/Service Type，1 字节）与可选 SD（Slice Differentiator，3 字节）组成，并可在漫游场景带映射 HPLMN SST/SD。Open5GS [lib/nas/5gs/types.h](../上游原文/open5gs/lib/nas/5gs/types.h) 第 54–71 行给出长度枚举与结构：

> `#define OGS_NAS_S_NSSAI_SST_LEN 1`、`#define OGS_NAS_S_NSSAI_SST_AND_SD 4`（第 55、57 行）
> `typedef struct ogs_nas_s_nssai_ie_s { uint8_t sst; ogs_uint24_t sd; uint8_t mapped_hplmn_sst; ... }`（第 65–71 行）

拒绝列表由 [lib/nas/5gs/types.h](../上游原文/open5gs/lib/nas/5gs/types.h) 第 627–632 行 `ogs_nas_rejected_s_nssai_t` 表达，包含 `cause_value:4`、`sst`、`sd`；Registration Accept 中若Requested NSSAI 与 Allowed/Rejected NSSAI 不一致，终端据此判断切片是否可用。

切片选择依赖配置一致性：AMF 的 `plmn_support.s_nssai` 声明支持的 S-NSSAI（[configs/open5gs/amf.yaml.in](../上游原文/open5gs/configs/open5gs/amf.yaml.in) 第 40–45、271–284 行），SMF 通过 `info` 向 NRF 注册 `SmfInfo(S-NSSAI, DNN, TAI)`（[configs/open5gs/smf.yaml.in](../上游原文/open5gs/configs/open5gs/smf.yaml.in) 第 58–110 行，注释「At least 1 DNN is required in S-NSSAI」）：

> `# 1. SMF sends SmfInfo(S-NSSAI, DNN, TAI) to the NRF`
> `# 3. AMF selects SMF based on S-NSSAI, DNN and TAI in SmfInfo.`

NSI（Network Slice Instance）是 S-NSSAI 在某 PLMN 中的一组具体网元实例。隔离边界应逐层核对，而不是把 S-NSSAI 当作单一防火墙：

| 层次 | 隔离对象 | 核对要点与失配后果 |
| --- | --- | --- |
| 接入/注册 | AMF `plmn_support.s_nssai`、NGAP Allowed NSSAI | 未授权 SST/SD 应在 Registration Accept 中进入 Rejected NSSAI；AMF 与 UDM 签约数据不一致会导致切片不可用 |
| 控制面选择 | NRF `SmfInfo` 的 S-NSSAI/DNN/TAI | 多个 SMF 共享同一 SST/SD 时，选择结果由 NRF 与 DNN/TAI 决定；切片间隔离退化为共享 SMF 内的会话策略隔离 |
| 用户面 | UPF `network_instance`/DNN 与 `session.subnet`（见 [upf.yaml.in](../上游原文/open5gs/configs/open5gs/upf.yaml.in) 第 49–88 行） | 不同切片共用同一 UPF 与地址池时，需靠 PDR/FAR 与 DNN 路由隔离；共用 N6 出口即存在跨切片可达性风险 |
| 传输与运维 | 切片专属 VLAN/VRF、NF 实例凭据与日志域名 | 共享底层传输或共享运维账号会削弱切片边界，不能仅凭 S-NSSAI 字段宣称强隔离 |

Wireshark 提供 `ngap.AllowedNSSAI`（[packet-ngap.c](../上游原文/wireshark/epan/dissectors/packet-ngap.c) 第 35253 行）、`ngap.S_NSSAI_element`（第 36637 行）、`ngap.s_NSSAI_element`（第 37985 行）、`ngap.GUAMI_element`（第 35633 行）与 `ngap.procedureCode`（第 38577 行）用于离线核对 Allowed/Rejected NSSAI 与 GUAMI。

## 3. O-RAN 近实时 RIC 与 E2AP

近实时 RIC（near-RT RIC）通过 E2 接口连接 E2 节点（如 gNB/CU），承载 E2AP 消息；O-RAN 的开放接口扩大了控制面参与方数量，信任边界从单一厂商设备扩展到 RIC 平台、xApp 与 E2 节点之间的消息正确性。o-ran-sc/ric-plt-e2 `6.0.8` 的 [e2ap-v01.00.00.asn](../上游原文/ric-plt-e2/RIC-E2-TERMINATION/3rdparty/asnTextFiles/e2ap-v01.00.00.asn) 第 89–111 行定义 PDU 结构：

> `E2AP-PDU ::= CHOICE { initiatingMessage InitiatingMessage, successfulOutcome SuccessfulOutcome, unsuccessfulOutcome UnsuccessfulOutcome, ... }`（第 89–93 行）
> `InitiatingMessage ::= SEQUENCE { procedureCode ..., criticality ..., value ... }`（第 95–99 行）

第 147–205 行给出关键过程及临界度：`E2setup`（`E2setupRequest`/`E2setupResponse`/`E2setupFailure`，`CRITICALITY reject`）、`ricControl`（`RICcontrolRequest`，`reject`）、`ricSubscription`（`RICsubscriptionRequest`，`reject`）、`ricIndication`（`RICindication`，`ignore`）、`reset`（`ResetRequest`，`reject`）。`E2setupRequestIEs`（第 632–638 行）与 `E2setupResponseIEs`（第 646–653 行）摘录：

> `{ ID id-GlobalE2node-ID CRITICALITY reject TYPE GlobalE2node-ID PRESENCE mandatory }`
> `{ ID id-GlobalRIC-ID CRITICALITY reject TYPE GlobalRIC-ID PRESENCE mandatory }| { ID id-RANfunctionsAccepted ... }| { ID id-RANfunctionsRejected ... }`

E2 承载参数见 [sctpThread.h](../上游原文/ric-plt-e2/RIC-E2-TERMINATION/sctpThread.h) 第 112、128–145 行：`#define SRC_PORT 36422`、`enum E2T_Internal_Counters { SCTP_ABORT_INITIATED_BY_E2NODE = 0, ... }`、`uint16_t sctpPort = SRC_PORT`；[sctpThread.cpp](../上游原文/ric-plt-e2/RIC-E2-TERMINATION/sctpThread.cpp) 第 51、1389、1582–1627 行给出 `#define E2AP_PPID 70 // as per E2GAP chapter 6.1`、`sctp_sendmsg(..., htonl(E2AP_PPID), ...)` 与 `asn_decode(nullptr, ATS_ALIGNED_BASIC_PER, &asn_DEF_E2AP_PDU, ...)`，并按 `E2AP_PDU_PR_initiatingMessage`/`successfulOutcome`/`unsuccessfulOutcome` 分派。Wireshark 在 [packet-e2ap.c](../上游原文/wireshark/epan/dissectors/packet-e2ap.c) 注册 `e2ap.procedureCode`（第 15813 行）、`e2ap.TransactionID`（第 15261 行）、`e2ap.GlobalE2node_ID`（第 15177 行）、`e2ap.GlobalRIC_ID_element`（第 15181 行）与 `e2ap.RICcontrolMessage`/`e2ap.RICindicationMessage` 等字段。

## 4. F1 / NG 开放接口攻击面

- **NG 接口（gNB ↔ AMF/UPF）**：SCTP 承载 NGAP，暴露 `ngap.procedureCode`、`ngap.AllowedNSSAI`、`ngap.GUAMI` 等字段。攻击面包括未授权/伪造 NG Setup 与 AMF 配置更新、切片标识与 TAI 不一致、GUAMI/AMF 重配置滥用、NG-U 侧 GTP-U TEID 与切片映射错配；这些均属于接口信任与配置一致性问题，检测前提是能镜像隔离靶场的 N2/N3 链路。
- **F1 接口（gNB-DU ↔ gNB-CU）**：开放 F1AP 使 DU 与 CU 可来自不同厂商，暴露 `f1ap.GlobalGNB_ID_element`（[packet-f1ap.c](../上游原文/wireshark/epan/dissectors/packet-f1ap.c) 第 50057 行）、`f1ap.PLMN_Identity`（第 50937 行）、`f1ap.SNSSAI_element`（第 51649 行）等字段。攻击面包括 F1 Setup 身份与 PLMN/切片声明不一致、CU-DU 配置更新与 UE 上下文修改越权、明文 SCTP 传输被中间人篡改（部署 TLS 时可缓解）。
- **E2 接口（E2 节点 ↔ 近实时 RIC）**：`RICcontrolRequest` 可下发控制动作，`RICsubscriptionRequest` 可请求测量/指示数据；若 E2 节点或 RIC 的身份认证、传输保护与 xApp 权限边界不足，会出现伪造 E2 节点接入、订阅越权、控制消息滥用与测量数据伪造风险。O-RAN 安全加固与 TLS/IPsec 部署要求以 O-RAN.WG3 对应规范与设备版本核对，本文不假定所有实现默认启用传输加密。

上述攻击面分析仅用于隔离靶场的架构评审与检测字段设计；不对真实第三方 RIC、gNB 或运营商接口执行探测、伪造建链或控制消息注入。

## 5. 检测观测与核对清单

| 观测面 | 关键字段 / 事件 | 判读用途 |
| --- | --- | --- |
| NGAP（N2） | `ngap.procedureCode`、`ngap.AllowedNSSAI`、`ngap.s_NSSAI_element`、`ngap.GUAMI_element` | 核对 NG Setup/Registration 中的切片允许列表与 GUAMI 是否和配置一致 |
| F1AP（F1） | `f1ap.GlobalGNB_ID_element`、`f1ap.PLMN_Identity`、`f1ap.SNSSAI_element` | 核对 DU/CU 身份、PLMN 与切片声明；跨厂商部署时重点核对版本兼容 |
| E2AP（E2） | `e2ap.procedureCode`、`e2ap.TransactionID`、`e2ap.GlobalE2node_ID`、`e2ap.GlobalRIC_ID_element`、`e2ap.RICcontrolMessage` | 跟踪 E2 Setup/Reset/Control/Subscription 成对性与节点身份；TransactionID 长期不回收或异常重试需结合 RIC 日志核对 |
| RIC / 核心网日志 | E2 Setup 接受/拒绝、RANfunctionsAccepted/Rejected、SMF 选择失败、Rejected NSSAI 原因 | 与抓包时间窗对齐，区分切片签约问题、配置失配与异常接入 |

- [ ] 先确认 SCTP 端口与 PPID（E2AP 样例为 PPID 70、SRC_PORT 36422）是否与本地部署一致；非标准端口需指定 Wireshark 解码。
- [ ] `Rejected NSSAI` 与 `RANfunctionsRejected` 常来自签约或版本能力不匹配，不直接判为攻击。
- [ ] 切片隔离强弱取决于 UPF/N6/传输与运维账号的实际共享范围，不能仅凭 S-NSSAI 一致推断强隔离。
- [ ] 仅在自有或书面授权的隔离靶场镜像 N2/F1/E2 链路；抓包可能含用户标识与测量数据，离线保存需脱敏。
- [ ] ATT&CK 映射：本页为接口与切片机制拆解，不填 Technique ID；写检测卡时按具体行为核对。

## 6. 来源与许可

- 上游原文：Open5GS `v2.7.6` / `d9d3abdd480be96fac3bc8a997e83446648763ca`（AGPL-3.0-or-later，<https://github.com/open5gs/open5gs>），库内 [open5gs/](../上游原文/open5gs/)；o-ran-sc/ric-plt-e2 `6.0.8` / `6f2315b1a63e224c25c1a7202160e75d47d8bcdf`（Apache-2.0 代码 / CC-BY-4.0 文档，<https://github.com/o-ran-sc/ric-plt-e2>），库内 [ric-plt-e2/](../上游原文/ric-plt-e2/)；Wireshark `770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`（GPL-2.0-or-later，<https://github.com/wireshark/wireshark>），库内 [wireshark/](../上游原文/wireshark/)。均于 2026-12-24 取得并原样保存；**独立归档，不并入自写 MIT 内容**。
- 未取得：3GPP TS 23.501/23.502/29.571 与 O-RAN.WG3 E2AP/F1/NG 相关标准原文（需订阅或公开下载受限）；条款号按上述实现注释与 ASN.1 核对，不替代标准原文。
- 自写部分：本库原创，采用 MIT 许可；证据状态为**静态摘录**。适用条件：仅用于授权隔离靶场的切片隔离评审与 O-RAN 接口检测字段核对，不构成对真实第三方部署的测试授权。

<!-- kb-navigation:start -->

- [上游原文/](../上游原文/README.md)

<!-- kb-navigation:end -->
