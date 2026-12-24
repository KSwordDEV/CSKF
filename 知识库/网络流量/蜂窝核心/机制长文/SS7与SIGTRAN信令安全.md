# SS7 与 SIGTRAN 信令安全机制（R-DEEP-044）

本页整理传统 SS7 信令网（ITU-T Q.700 系列：MTP、SCCP、TCAP、ISUP、MAP、CAP）与基于 IP 的 SIGTRAN 适配层（M3UA/RFC 4666、SUA/RFC 3868、SCTP/RFC 9260）的协议分层、信任链与公开报告所述影响条件。**本页与 5G SBA（HTTP/2 + JSON、NRF/NF 服务化接口，见同目录 R-DEEP-038 条目 `4G5G核心网SBA与N2N3.md`）属于不同代际的控制面体系**：SS7/SIGTRAN 面向 2G/3G 电路域与漫游互联，SBA 面向 5GC 核心网内部，二者只在互通网关与信令防火墙处相交。

证据状态：**来源报告**。协议字段、端口与架构摘录来自本目录归档的 IETF RFC 原文（`上游原文/RFC/`）；ITU-T Q.700 系列、3GPP TS 29.002（MAP）、TS 29.078（CAP）原文未取得、未归档，仅按标准编号与公开资料描述其职责；影响条件按公开报告与行业通报归纳的类别陈述，**未逐篇核对具体报告原文**，不给出针对真实运营商网络的攻击步骤。

## 1. 范围与占位符

- 覆盖：SS7 分层与 MAP/ISUP/CAP 定位；SIGTRAN SG/ASP/AS 架构与 M3UA/SUA 消息类；SCTP 关联与安全扩展；信令网互联/漫游信任链；公开报告的影响条件与检测观测。
- 不在范围：真实运营商信令网地址与点码、对第三方网络的接入或探测步骤、具体漏洞利用载荷、2G/3G 空口 IMSI 捕获（见同目录 `SUCI_ECIES与IMSI_catcher机制.md`）。
- 占位符：`<STP_IP>`、`<SG_IP>`、`<ASP_IP>`、`<OPC>`、`<DPC>`、`<ROUTING_CONTEXT>`、`<SCCP_GT>`、`<PCAP_FILE>`；地址示例只用文档网段 `192.0.2.0/24`、`198.51.100.0/24` 与回环 `127.0.0.1`。
- 上游原文：[上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 2. SS7 分层与 ITU-T Q.7xx 职责

传统 SS7 信令栈自下而上为：MTP1（物理层）、MTP2（链路层，含 FISU/LSSU/MSU 与 FCS）、MTP3（网络层，按 OPC/DPC/SIO 路由，负责信令网管理与拥塞）、SCCP（面向连接/无连接子层，提供全局码 GT 寻址与 SSN）、TCAP（事务处理，承载 MAP/CAP/INAP 的对话与组件）、以及用户部分（ISUP 负责呼叫建立与中继释放；MAP 负责位置更新、鉴权、漫游与短信路由；CAP 负责智能网计费与业务控制）。对应标准编号为 ITU-T Q.700–Q.716（MTP）、Q.711–Q.716（SCCP）、Q.771–Q.775（TCAP）、Q.761–Q.767（ISUP）、Q.1051/Q.1053（MAP，3GPP 侧为 TS 29.002）、Q.1200 系列（INAP/CAP，3GPP 侧为 TS 29.078）。

> 原文未取得：ITU-T Q.700 系列与 3GPP TS 29.002/29.078 为付费/授权标准，本库未归档全文，也不复制其条款正文；上文分层职责按公开标准目录与 RFC 4666/3868 的规范性引用整理。

RFC 4666 的规范性引用直接列出了这些上层协议：`ITU-T Recommendations Q.761 to Q.767, "Signalling System No.7 (SS7) - ISDN User Part (ISUP)"`（[rfc4666.txt](上游原文/RFC/rfc4666.txt) 第 6467–6468 行附近）。M3UA 对它们的承载方式为「MTP3-User 适配」：

> `The list of these protocol layers includes but is not limited to ISDN User Part (ISUP) [1,2,3], Signalling Connection Control Part (SCCP) [4,5,6], and Telephone User Part (TUP) [13]. TCAP [14,15,16] or RANAP [16] messages are transferred transparently by the M3UA protocol as SCCP payload, as they are SCCP-User protocols.`（RFC 4666 §1.3.1，第 474–484 行）

## 3. SIGTRAN：SG / ASP / AS 与 M3UA、SUA

SIGTRAN 把 SS7 上层协议封装到 IP 传输上，典型角色为信令网关（SG，连接 TDM/SS7 侧与 IP 侧）、应用服务器进程（ASP，实际运行业务/信令逻辑）与应用服务器（AS，一组 ASP 的逻辑集合）。SG 侧在 MTP3 与 SCTP 之间做适配；ASP 侧通过 SCTP 关联注册、激活并接收信令流量。M3UA 承载 MTP3-User（ISUP/SCCP/TCAP 透明载荷），SUA 承载 SCCP-User（TCAP 等）：

> `In this architecture, the SCCP and SUA layers interface in the SG. Interworking between the SCCP and SUA layers is needed to provide for the transfer of the user messages as well as the management messages.`（RFC 3868 §1.3.1，第 328–334 行；同节图示给出 `SEP or STP — SG（SCCP+SUA）— ASP（SUA）` 的 IP 侧分层）

### 3.1 M3UA（RFC 4666，2006-09）

- 消息头固定 8 字节：Version(8)、Reserved(8)、Message Class(8)、Message Type(8)、Message Length(32)，全部按网络字节序（§3.1，第 1526–1543 行）。
- 消息类：`0 Management (MGMT)`、`1 Transfer`（`1 Payload Data (DATA)`）、`2 SS7 Signalling Network Management (SSNM)`（`1 DUNA`、`2 DAVA`、`3 DAUD`、`4 SCON`、`5 DUPU`、`6 DRST`）、`3 ASP State Maintenance (ASPSM)`（`1 ASPUP`、`2 ASPDN`、`3 BEAT`、`4 ASPUP ACK`、`5 ASPDN ACK`、`6 BEAT ACK`）、`4 ASP Traffic Maintenance (ASPTM)`（`1 ASPAC`、`2 ASPIA`、`3 ASPAC ACK`、`4 ASPIA ACK`）、`9 Routing Key Management (RKM)`（§3.1.2，第 1553–1652 行）。
- 路由键与路由上下文决定信令流向：Routing Key 是一组 SS7 参数（如 DPC、DPC/OPC、DPC/OPC/SI 等），Routing Context 是与之 1:1 关联的 4 字节整数，用于 ASPAC/ASPIA 中区分同一 SCTP 关联上的多个 AS：

> `A Routing Key is essentially a set of SS7 parameters used to filter SS7 messages, whereas the Routing Context parameter is a 4-octet value (integer) that is associated to that Routing Key in a 1:1 relationship.`（RFC 4666 §1.4.2.1，第 761–765 行）

- 传输与端口：推荐使用 SCTP（无冗余要求的背靠背场景可用 TCP）；SCTP DATA 块 PPID 为 `3`；IANA 注册 SCTP（及 UDP/TCP）端口 `2905`（§1.3.1 第 486–504 行；§7.1 第 6340–6356 行；§7.2 第 6359–6364 行）。
- 安全：`Implementations MUST follow the normative guidance of RFC3788 [11] on the integration and usage of security mechanisms in SIGTRAN protocols.`（§6，第 6319–6322 行）。RFC 3788 即 SIGTRAN 安全考虑，本身未归档在本目录。

### 3.2 SUA（RFC 3868，2004-10）

- 消息头同样为 Version/Reserved/Message Class/Message Type/Message Length（8 字节）+ Message Data；且明确 `Note that the 'data' portion of SUA messages SHALL contain SCCP-User data, not the encapsulated SCCP message.`（§3.1，第 1074–1093 行）。
- 消息类：`0 MGMT`、`2 Signalling Network Management (SNM)`、`3 ASPSM`、`4 ASPTM`、`7 Connectionless Messages`、`8 Connection-Oriented Messages`、`9 Routing Key Management (RKM)`（§3.1.2，第 1102–1126 行）。
- PPID 为 `4`，IANA 注册 SCTP 端口 `14001`（§7.1 第 6741–6758 行；§7.2 第 6760–6765 行）；安全考虑沿用 RFC 3788（§6，第 6733–6737 行）。

### 3.3 SCTP（RFC 9260，2022-06）

- 关联建立用四路握手 + State Cookie 抵御同步攻击，且不支持类似 TCP 的半开状态（§1.5.1，第 605–629 行）；用户消息在流内按 Stream Sequence Number 有序交付（§1.5.2，第 631–652 行）。
- 公共头 12 字节：Source Port、Destination Port、Verification Tag、CRC32c Checksum；`A packet containing an INIT chunk MUST have a zero Verification Tag`（§3.1，第 861–907 行）。
- 安全：`SCTP-AUTH [RFC4895] MAY be used`（完整性但非机密性）；机密性可用 DTLS（RFC 6083）或 ESP（RFC 4303），移动场景遮蔽 IP/端口时 `ESP SHOULD be used`（§12.2.2–12.2.3，第 6029–6069 行）。

## 4. 信任链与边界

1. **互联信任**：SS7 传统设计假设运营商间信令网互信，MAP 操作（位置更新、Send Routing Info、鉴权参数下发）以 GT/SSN 路由，缺少端到端来源认证。SG 把 SS7 侧 MTP3 路由键映射到 IP 侧 SCTP 关联，映射配置（Routing Key/Context）即信任边界。
2. **SIGTRAN 边界**：M3UA/SUA 的 ASPSM/ASPTM 只做 ASP 状态与流量激活管理，本身不认证对端；SCTP 关联以 IP/端口与 Verification Tag 标识，未启用 SCTP-AUTH/DTLS/IPsec 时，IP 可达即可能被冒充为合法 ASP。RFC 4666 §6 与 RFC 3868 §6 均把安全要求指向 RFC 3788。
3. **网关与协议转换**：SG 在 SCCP/SUA 间互通、在 MTP3/M3UA 间适配；互通点需要按 Routing Context、GT/SSN 与 ASP 身份做最小授权，避免把整个 SS7 路由域暴露给单一 ASP。
4. **漫游与跨网**：MAP 的鉴权三元组/五元组、SMS 路由与 CAMEL/CAP 业务均在互联链路上传递；2G/3G 空口与核心网鉴权细节见 `SUCI_ECIES与IMSI_catcher机制.md` 与 `SIM_eSIM_RSP与OTA机制.md`。
5. **与 5G 的区分**：5G SBA 使用 TLS/mTLS、OAuth2 与 NRF 发现，信令面不经过 SS7；但 4G/5G 与 2G/3G 互操作时仍可能通过 MSC/SGSN 或短信互通网关回到 MAP/Diameter。Diameter（RFC 6733）不在本页范围。

## 5. 公开报告的影响条件（来源报告）

公开报告与行业通报（GSMA 协调披露、运营商公告、安全会议公开材料）反复提及的 SS7 风险类别可归纳为：位置信息泄露（MAP 位置类操作）、短信拦截或重定向（SM-RP/SMS 路由）、呼叫转移/补充业务篡改（ISUP/MAP 补充业务）、拒绝服务（大量信令或异常路由导致网元过载）。**这些影响的成立条件**通常包括：攻击者能够向目标网络信令域发送消息（经由互联、漫游伙伴或已失陷的 SG/ASP）、目标网元接受来自该来源的 MAP/ISUP 操作、相关业务未启用信令防火墙过滤或异常检测、以及目标处于 2G/3G 或依赖 MAP 互通的场景。以上为类别性归纳，**具体事件、运营商与报告数字须回到公开报告原文核对**，本页不复制报告正文，也不提供可对真实网络执行的步骤。

## 6. 检测观测与核对清单

- 传输层：SCTP 端口 `2905`（M3UA）、`14001`（SUA）；SCTP INIT/COOKIE-ECHO/COOKIE-ACK、ABORT、SHUTDOWN 事件；未启用 SCTP-AUTH/DTLS 的明文关联。抓包过滤示例（仅自有离线 pcap）：

```bash
# 仅看自有抓包中的 M3UA/SUA 关联与管理消息
tshark -r <PCAP_FILE> -Y "sctp.port == 2905 || sctp.port == 14001" \
  -T fields -e frame.time_relative -e ip.src -e ip.dst -e sctp.srcport -e sctp.dstport \
  -e sctp.chunk_type -e sctp.ppi
```

- 适配层：M3UA Message Class/Type（`ASPSM` 0x03、`ASPTM` 0x04、`SSNM` 0x02、`Transfer` 0x01、`RKM` 0x09）与 Routing Context 变化；SUA 的 SNM/Connectionless/Connection-Oriented/RKM 类；异常 ASPUP/ASPDN、频繁 BEAT 丢失、未知 Routing Context 或未授权 ASP 的激活请求。
- 应用层：MAP 操作码（位置更新、路由查询、短信类）、ISUP 呼叫建立/释放异常、TCAP 对话突发；需在信令防火墙/STP 日志中核对源 GT/OPC、目的 GT/DPC 与 SSN。
- 日志与事件字段：SG/STP 的关联建立日志、ASP 状态变更、Routing Key/Context 配置变更、防火墙拒绝计数；运营商侧关注未知 OPC/DPC、非签约漫游伙伴、非常规时段的位置类查询。
- 误报边界：正常互联扩容、ASP 主备切换与心跳、路由键调整、漫游用户正常位置更新、短信高峰期都会产生类似管理消息与查询峰值；需以资产清单与业务基线（GT/SSN 白名单、既有 ASP IP 列表）区分。
- ATT&CK 映射：本页为机制与观测整理，不凭猜测填写 Technique ID；写检测卡时按具体行为（信令网探测、位置跟踪、短信拦截等）核对编号。

## 7. 与相邻材料的关系

- 5G 服务化架构、N2/N3 与 NRF/NF：同目录 R-DEEP-038 条目 `4G5G核心网SBA与N2N3.md`（主控合并后可用）。
- 4G/5G 用户面与控制面隧道：同目录 [PFCP与GTP报文拆解.md](PFCP与GTP报文拆解.md)。
- 2G/3G 身份与空口鉴权：[SUCI_ECIES与IMSI_catcher机制.md](SUCI_ECIES与IMSI_catcher机制.md)、[SIM_eSIM_RSP与OTA机制.md](SIM_eSIM_RSP与OTA机制.md)。

## 来源与许可

- 上游原文（IETF RFC，原样保存）：RFC 4666（M3UA，2006-09）、RFC 3868（SUA，2004-10）、RFC 9260（SCTP，2022-06），来自 IETF RFC Editor，2026-12-24 取得；文件见 [上游原文/RFC/](上游原文/RFC/rfc4666.txt)，校验见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。IETF 文档适用 RFC Editor 的 Trust Legal Provisions/BCP 78；**独立归档，不并入自写 MIT 内容**。
- 未取得：ITU-T Q.700 系列、3GPP TS 29.002/29.078、RFC 3788 全文（仅引用编号与条款），未归档、未复制。
- 自写部分：本库原创，MIT 许可；证据状态为**来源报告**（协议机制基于归档 RFC 静态摘录，影响条件基于公开报告类别归纳，未实测、未逐篇核对报告原文）。适用条件：仅用于授权隔离靶场、信令防火墙/检测规则开发与协议教学；不用于真实运营商信令网探测或干扰。
