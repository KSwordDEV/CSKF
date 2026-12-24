# 4G/5G 核心网 SBA 与 N2/N3 及 EPC 信任边界（R-DEEP-038）

本长文解释 5GC 服务化架构（SBA）与参考点（N2/N3/N4）的分工、AMF/SMF/UPF/UDM 职责边界、N2/NGAP 接入与状态机、N3/GTP-U 用户面转发与校验，以及 4G EPC 的 S1AP、S11（GTPv2-C）、S6a（Diameter）信任边界，用于离线信令分析、隔离靶场配置核对与检测字段设计。

证据状态：**静态摘录**。3GPP 条款摘录自官方 TS 23.501 与 TS 23.502 的 Rel-17 V17.15.0（`hf0`）与 Rel-18 V18.12.0（`ic0`）文档，两个版本在本文引用条款的编号与标题一致；代码与日志字符串静态摘录自 Open5GS 提交 `652d50cccea4dfc55885668b4cc983d8ef485487`。未连接真实运营商网络，未对任何第三方核心网发送报文。

## 1. 范围、占位符与材料入口

- 覆盖：5GC 控制面 SBI（服务化接口）与 N2/N3 参考点、NF 服务授权（TS 23.501 §7.1.4）、注册与 PDU 会话跨面映射、UPF 的 TEID/QFI/源 IP 校验、4G EPC 的 S1AP/S11/S6a 信任差异。
- 不在范围：完整 NAS/NGAP ASN.1 编解码实现、5G AKA/ECIES 密钥推导细节（见 [SUCI/ECIES 与 IMSI Catcher](SUCI_ECIES与IMSI_catcher机制.md)）、网络切片隔离（见 [网络切片与 O-RAN 安全边界](网络切片与ORAN安全边界.md)）与 S11/PFCP 字段级展开（见 [PFCP 与 GTP 报文拆解](PFCP与GTP报文拆解.md)）。
- 占位符：`<AMF_IP>`、`<SMF_IP>`、`<UPF_IP>`、`<NRF_IP>`、`<GNB_IP>`、`<ENB_IP>`、`<PLMN>`、`<TEID>`、`<NGAP_PCAP>`、`<GTPU_PCAP>`。示例地址只使用回环、私网与文档网段（如 `192.0.2.10` 作 `<AMF_IP>`、`192.0.2.20` 作 `<UPF_IP>`、`198.51.100.30` 作 `<GNB_IP>`、`203.0.113.40` 作 `<ENB_IP>`）；PLMN 占位用 `<PLMN>`，如需字面测试号可用 3GPP 保留测试 PLMN `001-01`，不使用真实运营商 PLMN 做探测目标。
- 本地源码归档：[上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。所有 `open5gs/` 文件位于本页同目录 `上游原文/open5gs/` 下。

## 2. 机制与材料拆解

### 2.1 SBA 控制面：服务化交互与参考点的分野

5GC 控制面不是单纯用 HTTP 替换传统点到点协议，而是把网元对外能力拆成可被授权消费者调用的 NF 服务。TS 23.501 §4.2.1（General）原文：

> `Network functions within the 5GC Control Plane shall only use service-based interfaces for their interactions.`

但 §4.2.7（Reference points）同时定义了非服务化的参考点，例如：

> `N2:Reference point between the (R)AN and the AMF.`
> `N3:Reference point between the (R)AN and the UPF.`
> `N4:Reference point between the SMF and the UPF.`

因此“5GC 全 SBA”的准确含义是：**NF 之间的控制面交互走 SBI，而接入网到 AMF 的 N2、接入网到 UPF 的 N3 仍是参考点**；N4 在网元接口层面按参考点命名，其实现采用 PFCP（见 [PFCP 与 GTP 报文拆解](PFCP与GTP报文拆解.md)），不混入 SBI。§3.1 对 NF 服务的定义强调服务可被 `consumed by other authorized NFs`——授权消费者这一前提把安全重心放在服务授权而不是“内网默认可信”上。§8.2.3.1 规定控制面 SBI 协议栈：

> `The control plane protocol(s) for the service-based interfaces listed in clause 4.2.6 is defined in the TS 29.500`

TS 29.500 对应 HTTP/2 + JSON 的 SBI 实现栈；N2/NGAP 则跑在 SCTP 上（Open5GS 在 [ngap-handler.c](上游原文/open5gs/src/amf/ngap-handler.c) L345 断言 `ogs_assert(gnb->sctp.sock)`），N3 跑在 UDP 上的 GTP-U。抓包分流时不要把 HTTP/2 SBI、SCTP NGAP 与 UDP GTP-U 混在一个会话流里判断。

### 2.2 NF 服务授权（§7.1.4）与 Open5GS 的服务发现路径

TS 23.501 §7.1.4（Network Function Service Authorization）给出两层授权：发现阶段的授权检查由 NRF 完成（原文 `on a per NF granularity by NRF.`），服务调用阶段的细粒度授权由生产者 NF 按 UE、请求类型等上下文判断。该节 NOTE 同时暴露了本地静态配置的信任假设：

> `When NF discovery is performed based on local configuration, it is assumed that locally configured NFs are authorized.`

即一旦运维在配置里写死对端 NF 地址而跳过 NRF 发现，代码/部署层面默认对方已获授权，信任边界就退化成了网络可达性与静态配置正确性。

对照 [lib/sbi/path.c](上游原文/open5gs/lib/sbi/path.c)：

- `ogs_sbi_client_handler`（L91）处理 SBI 客户端收发主循环。
- `ogs_sbi_discover_and_send`（L293）执行 NRF 发现与发送；L322–328 处理 SCP（Service Communication Proxy，间接通信代理）委派配置：当 `nrf.disc` 为 `OGS_SBI_CLIENT_DELEGATED_AUTO` 或 `OGS_SBI_CLIENT_DELEGATED_YES` 时把请求交给 `NF_INSTANCE_CLIENT(ogs_sbi_self()->scp_instance)`（L324、L327）并 `ogs_assert(scp_client)`（L328）。启用 SCP 后，消费者 NF 看到的是到 SCP 的连接，真正的对端身份与 mTLS 策略需要连同 SCP 配置一起核对。
- `ogs_sbi_send_request_to_nf_instance`（L641）在 L654 调用 `ogs_sbi_client_find_by_service_name(nf_instance, service_name, api_version, ...)`（同函数也见 L360 的封装调用）按服务名和 API 版本选择客户端连接。这说明 `nfInstanceId`（NF 实例 UUID）与 `serviceName` 共同决定连接目标；审计日志若只记录 URL path 而不记录解析到的 NF 实例身份，难以还原跨 NF 调用链。

### 2.3 四个核心 NF 的职责与最小信任边界

以下条款均来自 TS 23.501 §6.2 与 TS 23.502 §5.2：

| 网元 | 标准条款与关键职责 | 信任边界要点（结合条款与实现） |
| --- | --- | --- |
| AMF | TS 23.501 §6.2.1（AMF）：N2 接口终止、NAS 信令终止、接入与移动性管理；§6.2.1 将鉴权相关安全锚点指向 SEAF（安全锚功能，规范见 TS 33.501） | AMF 是 NAS 终结点，不是 SM 负载的终结点。SM 消息封装在 N2 的 `N2 SM information` 中由 AMF 透传给目标 SMF；gNB 也可经 N2 把定位/区域信息（如 TAI）交给 AMF。AMF 必须校验 gNB 是否属于本 PLMN/TAI/S-NSSAI（见 §2.4 的 NG Setup 拒绝链）。 |
| SMF | TS 23.501 §6.2.2（SMF）：PDU 会话建立/修改/释放、UE IP 地址分配、选择和控制 UPF、发起经 AMF 转发的 N2 SM 信息 | SMF 是 N4（PFCP）会话规则的源头，决定 UPF 上存在的 F-TEID、QFI、PDR/FAR。若攻击者能直接调用 `Nsmf_PDUSession_*` 或伪造 N4 会话修改，用户面隧道端点就会被改写。 |
| UPF | TS 23.501 §6.2.3（UPF）：分组路由与转发、外部 PDU 会话连接点（N6）、`Uplink Traffic verification (SDF to QoS Flow mapping).` | UPF 虽验证上行 TEID/QFI/SDF 与源 IP（见 §2.6），但前提是 SMF 下发的 PDR/FAR 本身正确。N6 侧一旦把伪造上行包当作可信源 IP 转发，内网基于源地址的信任即失效。 |
| UDM | TS 23.501 §6.2.7（UDM）：鉴权凭据管理（生成 5G HE AKA 向量）、SUPI 与 SUCI 处理、接入授权（漫游限制等）、服务 NF 注册管理；用户数据存于 UDR | TS 23.502 §5.2.3.3（`Nudm_SubscriberDataManagement (SDM) Service`）定义订阅数据获取流程：AMF/SMF 经 `Nudm_SDM_Get` 拉取用户数据前依赖 §6.2.7 的 **serving NF registration**（`Nudm_UECM_Registration`）建立服务关系。SBA 侧若伪造 serving NF 注册或劫持 NRF 发现记录，就可能以合法服务名拉取鉴权/签约数据。 |

### 2.4 N2/NGAP：接入信任、NG Setup 拒绝条件与 CM 状态转换

N2 在 (R)AN 与 AMF 之间传输 NGAP，承载两类负载：接入网自身控制信息（NG Setup、Initial UE Message、UE Context Release、NG Reset）和给 NAS 透传的 `NAS PDU`。Open5GS [src/amf/ngap-handler.c](上游原文/open5gs/src/amf/ngap-handler.c) 展示了 AMF 对 gNB 的入口校验：

**（1）NG Setup 请求（`ngap_handle_ng_setup_request`，L320）**

函数在 L345 断言 `ogs_assert(gnb->sctp.sock)`，确认上下文绑定 SCTP socket 后再解析 `SupportedTAList`。L430–447 按顺序执行四条拒绝判断：

```c
if (amf_self()->num_of_setup_gnb >= ogs_global_conf()->max.peer) {          /* L430：并发接入 gNB 数达上限 */
    failure_cause = NGAP_CauseMisc_control_processing_overload;             /* L433 */
} else if (gnb_plmn_id_is_foreign(ta_list, num_of_ta)) {                     /* L434：PLMN 外来 */
    /* TS 38.413 8.7.1.4 */                                                 /* L435 */
    failure_cause = NGAP_CauseMisc_unknown_PLMN_or_SNPN;                    /* L438 */
} else if (!gnb_has_served_tai(ta_list, num_of_ta)) {                        /* L439：TAI 不在 amf.tai 服务范围 */
    failure_cause = NGAP_CauseMisc_unknown_PLMN_or_SNPN;                    /* L442 */
} else if (!s_nssai_is_found(ta_list, num_of_ta)) {                          /* L443：S-NSSAI 不在 amf.plmn_support */
    failure_cause = NGAP_CauseRadioNetwork_slice_not_supported;             /* L447 */
}
```

- 判断顺序决定了拒绝原因（Cause）本身会泄露配置状态：返回 `control_processing_overload` 与返回 `unknown_PLMN_or_SNPN` 对未授权接入方的信息量不同；S-NSSAI 不匹配单独归入 `radioNetwork` 组的 `slice_not_supported`（L446–447）。
- PLMN/TAI 匹配只检查广播/上报的 TAI 列表字符串与数值是否在本地配置内，**不构成对 gNB 设备身份的密码学认证**。真实 5GC 中 N2 的抗冒充依赖 TS 33.501 的网络域安全（NDS/IP，IPsec）或严格隔离的承载网与证书体系；把 N2 直接暴露到不可信网络并只靠 TAI 白名单，攻击者声明合法 PLMN/TAI 即可越过这层检查。

**（2）Initial UE Message（`ngap_handle_initial_ue_message`，L486）**

L519–533 依次提取 `RAN_UE_NGAP_ID`（L519–520）、`NAS_PDU`（L522–523）、`UserLocationInformation`（L525–526）、`FiveG_S_TMSI`（L528–529）、`UEContextRequest`（L531–532）。若缺少 `RAN_UE_NGAP_ID`，L542–545 立即发送错误指示：

```c
if (!RAN_UE_NGAP_ID) {                                                       /* L542 */
    ogs_error("No RAN_UE_NGAP_ID");
    r = ngap_send_error_indication(gnb, NULL, NULL,
            NGAP_Cause_PR_protocol, NGAP_CauseProtocol_semantic_error);       /* L545 */
}
```

注意 AMF 用 gNB 分配的 32 位 `RAN_UE_NGAP_ID` 与自身 `AMF_UE_NGAP_ID` 成对索引上下文（后续消息在 `ngap_handle_ng_reset` L5270 等流程中批量清理/重置上下文）。这带来两个观测边界：一是接入网侧可提供或伪造 `UserLocationInformation`（定位元数据来自 RAN，AMF 不能独立验证物理位置）；二是 NG Reset 会按上下文重置连接，异常高频 NG Reset 会打断大量在网会话（相关 ATT&CK 技术映射写卡时核对）。

**（3）CM 状态与 N2 的关系**

TS 23.501 §5.3.3.2.2（CM-IDLE state）原文：

> `The AMF shall enter CM-CONNECTED state for the UE whenever an N2 connection is established for this UE between the AN and the AMF. The reception of initial N2 message (e.g. N2 INITIAL UE MESSAGE) initiates the transition of AMF from CM-IDLE to CM-CONNECTED state.`

即 CM-CONNECTED 的直接触发条件是 **UE 对应 N2 信令连接建立**，由 Initial UE Message 启动，而不是等到 NAS 鉴权完成。因此抓包中看到 CM-CONNECTED 统计或 N2 连接计数上升，只代表信令通道已建立，不能直接推断已完成 5G AKA 鉴权。

### 2.5 跨面映射：SBA 调用如何变成 N2 消息与 N3 隧道

以 TS 23.502 两个主流程为例看控制面到用户面的串接（Rel-17/18 标题一致）：

1. **General Registration（§4.2.2.2.2）**：步骤 1 UE 向 AMF 发 `Registration Request`（携带 `SUCI` 或 `5G-GUTI`、`Requested NSSAI` 等）；鉴权与安全模式完成后，AMF 通过 `Nudm_UECM_Registration` 向 UDM 注册 serving AMF 并获取签约数据（UDM 返回/确认后服务授权成立）。步骤 17 为条件分支 `AMF to SMF: Nsmf_PDUSession_UpdateSMContext ().`——已有 PDU 会话需要随注册更新上下文时，AMF 才调用该 SMF 服务。说明“注册”与“会话更新”是解耦的两类 SBI 调用。
2. **UE Requested PDU Session Establishment（§4.3.2.2，非漫游/LBO 子流程 §4.3.2.2.1，SMF 选择 §4.3.2.2.3）**：AMF 根据请求的 DNN、S-NSSAI 等查询 NRF 选择 SMF（§4.3.2.2.3），再调用 `Nsmf_PDUSession_CreateSMContext` 让 SMF 建立 SM Context；SMF 随后经 `Nsmf_PDUSession_CreateSMContext` 响应/后续 `Nsmf_PDUSession_UpdateSMContext` 把 N2 SM 信息交给 AMF，由 AMF 经 N2 转发给 (R)AN。若选择失败，TS 23.501 §5.6.1（Session Management — Overview）规定：

> `If the DNN provided by the UE is not supported by the network and AMF cannot select an SMF by querying NRF, the AMF shall reject the NAS Message containing PDU Session Establishment Request from the UE with a cause indicating that the DNN is not supported unless the PCF provided the policy to perform a DNN replacement of unsupported DNNs.`

跨面数据对照（离线关联分析的锚点）：

| 层 | 关键标识 | 由谁分配/维护 | 失联或伪造的典型后果 |
| --- | --- | --- | --- |
| SBA/NF 服务层 | `nfInstanceId`、`serviceName`、`nrf` 发现记录、UE `supi`/`gpsi` | NRF、各 NF、UDM | 调用错实例、SCP 转发路径错误、未授权 NF 拉取 `Nudm_SDM_Get` 数据 |
| N2/NGAP 层 | `RAN_UE_NGAP_ID` ↔ `AMF_UE_NGAP_ID`、`AMF Pointer/Set/Region ID`、S-NSSAI、TAI | gNB 与 AMF 各自分配本地侧 ID | UE 上下文错配；伪造/泛洪 Initial UE Message 消耗 AMF UE 上下文 |
| N4/PFCP 与 N3/GTP-U 层 | PFCP `SEID`、N3 上下行 `F-TEID`（TEID + 对端 IP）、`QFI`、UE 内层 IP | SMF 分配 SEID 与 PDR/FAR 参数，经 PFCP 下发 UPF | TEID 与 UE 会话不一致导致错隧；QFI 不匹配丢包或转发失败（见 [PFCP 与 GTP 报文拆解](PFCP与GTP报文拆解.md)） |

### 2.6 N3/GTP-U：Open5GS UPF 的收包校验链与 Error Indication 副作用

TS 23.501 §4.2.7 定义 N3 位于 (R)AN 与 UPF 之间，用户面承载 GTP-U（UDP 2152）。N3 报文外层 IP 是 RAN/UPF 隧道端点地址，内层 IP 才是 UE IP；5G 场景常在 GTP-U 扩展头携带 PDU Session Container（含 QFI），字段字节布局与 Wireshark 字段名见 [PFCP 与 GTP 报文拆解](PFCP与GTP报文拆解.md)。

Open5GS [src/upf/gtp-path.c](上游原文/open5gs/src/upf/gtp-path.c) 的 `_gtpv1_u_recv_one`（L352）收包处理顺序揭示了 UPF 真正执行的边界检查：

1. **版本与长度门**：L368 检查 `gtp_h->version != OGS_GTP2_VERSION_1`（即 GTP-U version 字段必须为 1），L374 调 `ogs_gtpu_parse_header` 解析头与扩展头；L401–407 对非 `END_MARKER` 且 `pkbuf->len <= len`（载荷长度不超过头长）的包直接记录 `[DROP] Small GTPU packet(type:%d len:%d)` 并丢弃。
2. **Echo 先于隧道会话查找**：L380–399 对 `OGS_GTPU_MSGTYPE_ECHO_REQ`（type 1）直接构造并回送 Echo Response（L390 日志 `[SEND] Echo Response to [%s]`），随后 `goto cleanup`（L399）。**Echo Request/Response 不查 TEID、不要求已建立 PDU 会话**——因此仅凭 N3 口收到 Echo Response 只能证明对端 2152/UDP 有 GTP-U 实现存活，不能证明 TEID 有效；同时若 2152 暴露给不可信网络，Echo 也会被用作存活探测或反射面。
3. **TEID 查会话与 Error Indication 抑制**：L471 调 `ogs_pfcp_object_find_by_teid(header_desc.teid)` 查找本地 PFCP 会话。查不到对应会话时并非无条件回 Error Indication：L482–493 判断当前 NTP 时间超出本地 PFCP `local_recovery` 加 `pfcp.association_interval` 后才发送 Error Indication（日志 `[...] Send Error Indication [TEID:0x%x] to [...]`，L490 调 `ogs_gtp1_send_error_indication`）——这是 TS 23.527 恢复窗口（recovery time）语义的实现：UPF 重启恢复期内抑制 Error Indication，避免重启后误删仍存在的对端隧道状态。
4. **PDR 二次匹配（TEID → QFI → SDF）**：找到会话对象后还要在 L528–549 遍历 PDR 做严格匹配：L529 `header_desc.teid != pdr->f_teid.teid` 则 `continue`（并置 `teid_matched = true`，L537），L540 `pdr->qfi && pdr->qfi != header_desc.qos_flow_identifier` 则 `continue`。L560–569 注释说明为何**分类失败不乱发 Error Indication**：

> `3GPP TS 29.281 clause 7.3.1 mandates a GTP-U Error Indication only for a G-PDU "for which no EPS Bearer context, PDP context, PDU Session, MBMS Bearer context, or RAB exists".`（[gtp-path.c](上游原文/open5gs/src/upf/gtp-path.c) L560–565）

注释紧接着提醒：对已存在隧道但因 QFI/SDF 不匹配而失败的包发送 Error Indication，会按 `3GPP TS 23.007 clause 21`（L568）导致接收方删除关联承载上下文。同理，**在链路上伪造针对合法 TEID 的 Error Indication（GTP-U type 26）若绕过外围过滤，可能触发对端承载删除**——N3 的报文级攻击防护依赖网络层隔离与外层隧道源认证，而不是 GTP-U 头内认证字段（GTP-U 头没有消息认证码）。
5. **上行源 IP 防仿冒（`needs_ue_ip_check` L321–350 与 L705–729）**：L325–327 注释 `Only packets coming from the UE side`——仅当 `pdr->src_if == OGS_PFCP_INTERFACE_ACCESS`（接入侧，即来自 N3 上行方向）才启用源 IP 检查（L329–330 也兼容部分 EPC S5/S8-U 场景）；下行方向（来自 N6/DN 发往 UE）跳过此检查。开启检查时（L705–729），内层 IPv4 源地址必须等于会话 `sess->ipv4->addr`（L717）或匹配配置的 framed routes（L719 `check_framed_routes`），否则丢弃并打印：

> `ogs_error("[DROP] Source IP-%d Spoofing APN:%s SrcIf:%d DstIf:%d TEID:0x%x", ...)`（L722–723）
> `ogs_error("       SRC:%08X, UE:%08X", ...)`（L724–725）

这条日志同时把内层源地址、期望 UE 地址、APN/DNN 与外层 TEID 关联起来，是离线/在线核对“UE 仿冒内网源地址”或“终端侧 spoofing”最直接的证据字段（注意日志打印的 `SRC:%08X` 为 `be32toh` 转换后的整数 hex，需转成点分十进制再与抓包内层 IP 比对）。

### 2.7 4G EPC 对照：S1AP、S11（GTPv2-C）与 S6a（Diameter）信任边界

4G EPC 与 5GC 的网元映射为 `eNodeB ↔ gNB`、`MME ↔ AMF`、`SGW/SGW-C ↔ UPF/SMF`（EPC 控制/用户面合在 SGW，5GC 拆为 SMF/UPF）、`HSS ↔ UDM/AUSF`。核心信任差异在于：**EPC 更多依赖点到点信令链路与 Diameter/GTP-C 对端关系可信，5GC SBA 把服务发现、服务名与细粒度授权显式化**，但二者底层都依赖承载网络安全（IPsec/专线/隔离核心网）保护未加密的控制面载荷。

| 接口 | 4G EPC | 5GC | 传输与默认端口 | 信任模型关键差别 |
| --- | --- | --- | --- | --- |
| RAN–移动性管理控制面 | S1-MME（S1AP） | N2（NGAP） | SCTP，S1AP 36412 / NGAP 38412 | 都承载不透明 NAS PDU；都以对端分配的 UE 上下文 ID 索引本地状态；PLMN/TAI 白名单均非密码学身份认证 |
| RAN–用户面隧道 | S1-U（GTP-U） | N3（GTP-U） | UDP 2152 | 共用 TEID 机制；5GC N3 增加 PDU Session Container/QFI 与更细 SDF/QFI PDR 匹配 |
| 控制面会话管理 | S11（MME ↔ SGW，GTPv2-C） | Nsmf SBI + N4（PFCP） | S11 为 UDP 2123；PFCP 为 UDP 8805 | S11 是带 TEID 与 Sequence Number 的事务型 GTP-C，无 SBA 的服务级授权模型，直连对端需在网络层严格互信 |
| HSS/UDM 鉴权与签约数据 | S6a（MME ↔ HSS，Diameter） | `Nudm_SDM` / `Nudm_UECM`（HTTP/2 SBI） | S6a 为 TCP/SCTP 3868（或 Diameter over TLS） | Diameter 依赖 Realm 路由、AVP 与 `Origin-Host`/`Origin-Realm` 信任；SBA 依赖 NRF 发现授权与生产者侧逐请求授权（§7.1.4） |

**（1）S1AP（[src/mme/s1ap-handler.c](上游原文/open5gs/src/mme/s1ap-handler.c)）**

- `enb_plmn_id_is_foreign`（L37–53）用三重循环把 `tai_list[k].plmn_id` 与 `mme_self()->served_gummei[i].plmn_id[j]` 做 `memcmp(..., OGS_PLMN_ID_LEN)`（L44–46），全部不匹配返回 `true`（外来 PLMN）。这只比对 PLMN 字节，不校验 eNodeB 证书。
- `s1ap_handle_s1_setup_request`（L213）同样断言 `enb->sctp.sock`（L235）并遍历 `S1SetupRequest->protocolIEs`（L245–259）解析 `Global_ENB_ID` 与 `SupportedTAs`。
- `s1ap_find_enb_ue_by_message_ue_ids`（L55–85）：缺 `ENB_UE_S1AP_ID` 时回 `S1AP_CauseProtocol_semantic_error`（L64–70）；`*ENB_UE_S1AP_ID > 0x00ffffff`（L73）也判 `semantic_error`——`0x00ffffff`（24 位上限）正是 S1AP `ENB-UE-S1AP-ID` 的 ASN.1 值域上界；同函数 L82–85 继续检查对端 MME 侧 `MME_UE_S1AP_ID`。相比 N2/NGAP 的 32 位 `RAN_UE_NGAP_ID`（Open5GS 中未对 NGAP 侧做同样的 `0xffffff` 上限判断，见 L542），S1AP 有显式位宽门限。写过滤规则时 S1AP ID 上限应按 24 位核对，而 NGAP ID 按 32 位核对。

**（2）S11 / GTPv2-C（[src/mme/mme-s11-handler.c](上游原文/open5gs/src/mme/mme-s11-handler.c)）**

- 心跳维护：`mme_s11_handle_echo_request`（L168）与 `mme_s11_handle_echo_response`（L180）处理路径 Echo；`gtp_remote_peer_timeout`（L72）为超时回调。S11 对等体失活会触发隧道/会话路径处理，抓包里 Echo Request 间隔变化或 Echo Response 缺失是 SGW-C 不可达的早期信号。
- Create Session Response 状态竞争（`mme_s11_handle_create_session_response`，L294）：先取 `xact->create_action`（L328），随后 L335 调 `ogs_gtp_xact_commit(xact)` 提交事务，再在 L341–361 检查本地会话/UE 上下文是否还在：`!sess`（L341，日志 `"Session Context has already been removed"`）、`!enb_ue`（L346，`"ENB-S1 Context has already been removed"`）、`!mme_ue`（L351，`"MME-UE Context has already been removed"`），随后 `sgw_ue_find_by_id(mme_ue->sgw_ue_id)` 失败则 `fail_reason = "No SGW UE Context"`、`fail_cause = OGS_GTP2_CAUSE_CONTEXT_NOT_FOUND`（L356–360）。
- 信任含义：响应到达时事务已经 commit，若会话在响应在途期间因 Detach、超时或 SGW 侧删除而被清掉，MME 只能靠事后存在性检查兜底。离线审计若看到响应已回但 MME 报 `Context has already been removed`，应优先按**会话释放竞争/重复释放**排查，而不是先当成报文格式损坏。S11 头部只有 TEID 与 Sequence Number 匹配，不具备来源密码学认证，伪造 S11 响应或 Delete Session Request 在可达网络内即可干扰会话状态（相关 ATT&CK 映射写卡时核对）。

**（3）Diameter S6a（[src/mme/mme-s6a-handler.c](上游原文/open5gs/src/mme/mme-s6a-handler.c)）**

- **AVP 位置歧义**：文件头注释（L28–32）明确写出开源 Diameter 库 `freeDiameter`（源码中简称 `fd`）的一个坑：

> `/* Unfortunately fd doesn't distinguish between result-code and experimental-result-code.`（L28–29）
> ` * However, e.g. 5004 has different meaning if used in result-code than in experimental-result-code */`（L31–32）

写解析器或 Suricata/Zeek 字段映射时，`Result-Code AVP`（AVP code 268）与 `Experimental-Result-Code AVP`（AVP code 297）必须分开提取，不能把数值 5004 统一映射成一个含义；具体 AVP 名称与 3GPP 实验结果码枚举以 TS 29.272 核对（写卡时核对）。检测过滤时也应同时检查 Diameter AVP code 268 与 297。
- **HSS 身份学习与清除（`mme_s6a_update_hss_identity`，L39–65）**：当 `s6a_message->result_code == ER_DIAMETER_SUCCESS`（L45）且 `origin_host_len`/`origin_realm_len` 非零（L46–48）时，调用 `mme_ue_set_hss_identity` 把响应对端的 `Origin-Host` 与 `Origin-Realm` 保存到该 `mme_ue`（L50–54）。反之在收到 `ER_DIAMETER_UNABLE_TO_DELIVER`、`ER_DIAMETER_REALM_NOT_SERVED` 或实验错误 `OGS_DIAM_S6A_ERROR_USER_UNKNOWN`（L55–62）时调用 `mme_ue_clear_hss_identity`（L63）。这意味着：**MME 对“本用户由哪台 HSS 服务”的认知来自最近成功 Diameter 响应中的 `Origin-Host`/`Origin-Realm`**。若 Diameter 路由/DRA 层被未授权实体注入响应，伪造的成功响应可改写 MME 记录的 HSS 身份，后续鉴权请求被发往攻击者指定方向。
- **鉴权向量跨 S6a 传递（`mme_s6a_handle_aia`，L67–90）**：非成功结果在 L84 打印 `Authentication Information failed [%d]`；成功时从 E-UTRAN Vector 拷贝 XRES（L89 `mme_ue->xres_len = e_utran_vector->xres_len;`、L90 `memcpy(mme_ue->xres, e_utran_vector->xres, mme_ue->xres_len);`）。S6a `Authentication Information Answer`（AIA）携带可验证用户身份的 XRES 与 KASME（AUTN 之外的会话密钥材料），Diameter 消息本体没有应用层加密（靠 IPsec/DTLS 等传输保护），因此 S6a 链路窃听或不受信 Diameter peer 是 4G 核心网的最高价值密钥边界。
- **Cancel Location Request 强制去附着（`mme_s6a_handle_clr`，L274–330）**：代码 L288–299 注释专门记录了一类“airplane mode（飞行模式快速开关）”竞态场景并提前 return 避免误处理；L305–310 根据 `OGS_DIAM_S6A_CLR_FLAGS_REATTACH_REQUIRED` 标志把 NAS Detach 类型设为 `OGS_NAS_DETACH_TYPE_TO_UE_RE_ATTACH_REQUIRED` 或 `..._NOT_REQUIRED`；`cancellation_type` 分支含 `OGS_DIAM_S6A_CT_SUBSCRIPTION_WITHDRAWAL`（L327，签约撤销）。未经认证的 Diameter CLR 或拓扑隐藏失效下的非法 Realm 注入可触发 UE 强制去附着或重新附着（检测上对应短时间窗内批量 CLR 与 S1 Detach/跟踪区更新尖峰；ATT&CK ID 写卡时核对）。

## 3. 离线观测与核对清单

### 3.1 离线抓包过滤入口（tshark 4.6.9 语法核对）

以下显示过滤器在 `tshark` 4.6.9 空 pcap 上编译通过（退出码 0）。未连接核心网，仅核对过滤语法与协议解析器存在性：

| 观测目标 | 命令（离线 `-r`） | 字段/过滤要点 |
| --- | --- | --- |
| N2/NGAP 协议总览 | ``tshark -r <NGAP_PCAP> -Y ngap`` | `ngap.procedureCode`、`ngap.criticality`、`ngap.Cause`（字段缩写均在 `tshark` 4.6.9 `-G fields` 中存在） |
| N2 默认 SCTP 端口与 NG Setup 失败 | ``tshark -r <NGAP_PCAP> -Y "sctp.port == 38412"`` | 结合 `ngap.Cause` 与 NG Setup Failure 消息对照 §2.4 四类原因（overload / unknown_PLMN_or_SNPN / slice_not_supported） |
| 4G S1AP 与 S1-MME 端口 | ``tshark -r <NGAP_PCAP> -Y "s1ap || sctp.port == 36412"`` | `s1ap.Cause` 组与值区分 protocol/semantic_error 与 radioNetwork |
| N3/S1-U GTP-U 与 TEID | ``tshark -r <GTPU_PCAP> -Y "gtp && udp.port == 2152"`` 或 ``tshark -r <GTPU_PCAP> -Y "gtp.teid == <TEID>"`` | `gtp.message`（`FT_UINT8`：1=Echo Request，2=Echo Response，26=Error Indication，255=G-PDU，Open5GS 常量核对）；Error Indication 尖峰优先查路由/TEID 映射或伪造 |
| GTPv2-C（S11）与 TEID/序列号 | ``tshark -r <GTPU_PCAP> -Y "gtpv2 && gtpv2.teid == <TEID>"`` | `gtpv2.message_type`（32 Create Session Request、33 Response 等，见 [PFCP 与 GTP 报文拆解](PFCP与GTP报文拆解.md)）、`gtpv2.cause`；过滤表达式含括号或特殊字符时整体加引号 |
| Diameter S6a | ``tshark -r <NGAP_PCAP> -Y diameter`` | 同时提取 `diameter.Result-Code`（AVP 268，`FT_INT32`）与 `diameter.Experimental-Result-Code`（AVP 297，`FT_INT32`）、`diameter.Origin-Host` 与 `diameter.Origin-Realm`（均为 `FT_STRING`）、`diameter.cmd.code`（AIR/AIA、CLR/CLA 命令码数值写卡时核对 `tshark -G values`） |

脱敏要求：真实抓包中的 IMSI/SUPI（`00101...` 等长数字）、MSISDN、`Origin-Host` 真实域名、UE 内层 IP、精确 TAI 位置与 TEID 关联关系属于敏感元数据；离线归档前替换为 `<PLMN>`、`<SUPI>` 或截断散列，示例只写文档网段与 `001-01` 测试 PLMN。

### 3.2 信号、日志/事件字段与误报边界

| 观测信号 | 关键日志/字段锚点 | 可疑判读 | 误报边界（不应直接判攻击） |
| --- | --- | --- | --- |
| NG Setup / S1 Setup 被拒 | Open5GS `NG-Setup failure: configured gNB limit reached`（ngap-handler.c L431）、`no advertised PLMN is supported`（L436）、`no advertised TAI matches amf.tai`（L440）、`no advertised S-NSSAI matches amf.plmn_support`（L444–445）；`Cause` | 同一源 IP 短时间以多组 PLMN/S-NSSAI 尝试 NG Setup，或避开本运营商 PLMN 的陌生 gNB 身份 | 容量上限（L430 `max.peer`）命中是正常扩容瓶颈；gNB 配置错误的 PLMN/TAI/S-NSSAI 也会触发同样的拒绝日志 |
| NGAP/S1AP 协议错误 | `No RAN_UE_NGAP_ID` + `NGAP_CauseProtocol_semantic_error`（L543–545）；S1AP `No ENB_UE_S1AP_ID` / `Invalid ENB_UE_S1AP_ID` + `S1AP_CauseProtocol_semantic_error`（s1ap-handler.c L65–76） | 持续来自单个 RAN  peer 的非法 ID 与 Error Indication 突发，或伴随异常 `NG Reset`（L5270） | 核心网/gNB 版本升级期间的解析器差异、ASN.1 可选 IE 配置不一致 |
| N3 Echo 与 Error Indication | `[RECV] Echo Request from [...]`、`[SEND] Echo Response to [...]`（gtp-path.c L383/L390）；`Send Error Indication [TEID:...] to [...]`（L486–489） | 非 RAN/UPF 规划网段发来的 GTP-U Echo；大量指向有效 TEID 的 Error Indication（type 26）后紧跟会话重建 | UPF 重启后处于 recovery window（L482–493）抑制期内对外表现异常；正常 RAN 链路切换/隧道收敛也会产生少量 Error Indication |
| UPF 源 IP 防仿冒丢弃 | `[DROP] Source IP-4 Spoofing APN:... SrcIf:... DstIf:... TEID:0x...` 与下一行 `SRC:%08X, UE:%08X`（gtp-path.c L722–725） | 持续命中且源 IP 不属于该 UE 分配地址或 configured framed route | 多宿主/固定 IP 业务、代理/VPN 网关后的内层地址配置错误（应核对 SMF 是否下发了对应 framed routes） |
| PDR 分类不匹配 | PDR 匹配失败但不发 Error Indication 的日志路径（L528–569 注释对应的分类失败统计） | 特定 QFI/SDF 流持续不匹配且上行吞吐骤降 | TS 29.281 §7.3.1 与 TS 23.007 §21 规定此处故意不发 Error Indication，避免误删承载——不要因“没发 Error Indication”误判为 UPF 静默丢包故障 |
| S11 会话上下文竞争 | `Session Context has already been removed`、`ENB-S1 Context has already been removed`、`MME-UE Context has already been removed`、`No SGW UE Context`（mme-s11-handler.c L342–358）、`OGS_GTP2_CAUSE_CONTEXT_NOT_FOUND` | 伴随对端异常高频 Create/Delete Session 或来自陌生 GTP-C 地址的响应 | 用户密集去附着/重附着、无线侧弱覆盖反复重建会话时也会自然出现释放竞争 |
| Diameter S6a 身份与向量异常 | `Origin-Host`/`Origin-Realm`（对应 `mme_ue_set_hss_identity`/`clear` L50–63）、`Authentication Information failed`（L84）、CLR `cancellation_type`/`REATTACH_REQUIRED`（L305–327） | 同一 UE 的 HSS `Origin-Host` 在无迁移流程时频繁切换；非计划窗口内 CLR 突发且 `cancellation_type = SUBSCRIPTION_WITHDRAWAL`（L327）或批量 `REATTACH_REQUIRED` | 正常的 HSS/UDM 容灾切换、DRA 主备切换也会改变 `Origin-Host`；运维侧签约迁移/销户也会发 `SUBSCRIPTION_WITHDRAWAL` |

### 3.3 现场与授权核对清单（8 项）

1. **核对端口与传输协议**：确认 N2 是 SCTP 38412、N3 是 UDP 2152、N4 是 UDP 8805、SBA 是 TCP HTTP/2；误把 N2 当 TCP 或 N4 当 SBA HTTP 会导致抓包与规则全部落空。
2. **核对 NF 发现方式**：确认部署采用 NRF 发现还是本地静态配置（§7.1.4 NOTE：本地静态配置默认对端已授权）；静态配置环境必须额外核对静态文件写入权限与配置审计。
3. **核对 SCP/mTLS 终止点**：若 `ogs_sbi_discover_and_send` 走 SCP 委派（path.c L322–328），确认 TLS/mTLS 在何处终止、谁校验客户端 NF 证书与 `nfInstanceId` 绑定关系。
4. **核对 N2/S1 边界隔离**：确认 SCTP 38412/36412 仅允许规划内 gNB/eNodeB 网段接入，不靠 PLMN/TAI 列表或 `Cause` 日志充当认证机制。
5. **核对 N3/S1-U 边界隔离**：确认 UDP 2152 不对公网或办公网开放（Echo 先于 TEID 检查被应答，见 §2.6），上游边界设备限制非授权源发 GTP-U Error Indication（type 26）与 Echo Request。
6. **核对 QFI/PDR 与 Error Indication 联动**：定位用户面中断时区分“TEID 不存在触发 Error Indication”与“TEID 存在但 QFI/SDF 不匹配而不发 Error Indication”（L528–569），避免误判对端故障。
7. **核对 Diameter 解析双字段**：S6a 规则/脚本同时读取 AVP 268 与 AVP 297（mme-s6a-handler.c L28–32 注释），不要只过滤单一 result code。
8. **核对 Diameter 身份与拓扑隐藏**：确认 MME 只向受信 Realm/DRA 发送 AIR/ULR，监控同一 `IMSI`（脱敏标识）对应 `Origin-Host` 的非计划变更与非计划 CLR 风暴；所有抓包样本落盘前完成 SUPI/位置脱敏。

## 来源与许可

- 标准来源：3GPP TS 23.501 V17.15.0（Rel-17，`23501-hf0`）与 V18.12.0（Rel-18，`23501-ic0`）、TS 23.502 V17.15.0（`23502-hf0`）与 V18.12.0（`23502-ic0`），官方归档 <https://www.3gpp.org/ftp/Specs/archive/23_series/23.501/> 与 <https://www.3gpp.org/ftp/Specs/archive/23_series/23.502/>，出版页 <https://www.3gpp.org/dynareport/23501.htm>、<https://www.3gpp.org/dynareport/23502.htm>，取得与核对日期 **2026-12-24**。
  - 下载 zip 的 SHA-256（完整哈希与内部 docx 哈希见 [上游原文/README.md](上游原文/README.md)）：`23501-hf0.zip` = `26a44ebac62fb954d8be7747eaade48c9bf5949867a078bf11c6a445fc0b7ace`；`23502-hf0.zip` = `aab5b3deac98ff314cdf17d8ce684f976f94a56092361cdff1751cc2a5868718`；`23501-ic0.zip` = `800fb58a2a3a8c3eeac7084497de566fc730808923d8eea61b84d2555360debe`；`23502-ic0.zip` = `1a870d3aaf548aa5bbdb393ff5eaa330ad3af3fc8d6ca3765192c8d018524891`。
  - 版权与适用条件：规范封面印有 `No part may be reproduced except as authorized by written permission` 及 `© 2025, 3GPP Organizational Partners ... All rights reserved.` 因许可限制**未将规范全文归档进知识库**，本文只作短句原文摘录（逐字引用并标注条款号）与机制转述；Rel-17 与 Rel-18 所引条款编号及标题经本地纯文本核对一致，未逐字比对两个版本全部段落正文。引用其他规范编号（TS 29.500、TS 38.413、TS 36.413、TS 29.281、TS 29.274、TS 29.272、TS 33.501、TS 23.007、TS 23.527）处仅依据条款引用关系与 Open5GS 源码注释，未下载全文逐条核对（对应细节写卡时核对）。
- 代码来源：Open5GS 仓库 <https://github.com/open5gs/open5gs>，固定提交 `652d50cccea4dfc55885668b4cc983d8ef485487`（浅克隆归档于 2026-12-24），归档文件及行号见 §2 与 [上游原文/README.md](上游原文/README.md)。许可为 **AGPL-3.0-or-later**（文件头声明 version 3 or later，许可正文见 [上游原文/open5gs/LICENSE](上游原文/open5gs/LICENSE)）。上游源码**独立归档，不并入自写 MIT 内容**，本库仅作离线静态阅读与源码出处核对。
- 工具核对：`tshark` 4.6.9（GPL-2.0-or-later）显示过滤器在空 pcap 上编译核对通过（退出码 0），未抓取或重放真实核心网流量。
- 本文自写文字与组织结构采用 MIT。证据状态为 **静态摘录**（指对上游源码与标准短句的静态摘录核对，不代表在运行中的核心网上验证过动态行为）。安全边界：仅限自有隔离靶场、实验室仿真核心网与合法授权信令审计，不对真实第三方核心网部署执行接入、会话或鉴权干扰。
