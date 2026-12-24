# IMS / VoLTE 与 SIP 注册呼叫机制（R-DEEP-045）

本页拆解 IMS（IP 多媒体子系统）架构、SIP 注册与呼叫建立、IMS AKA 鉴权、VoLTE 承载标识（QCI/5QI）与媒体加密（SRTP/DTLS-SRTP），并补充 RCS 的公开协议轮廓。内容以归档的 IETF RFC 原文摘录与 3GPP TS 23.228 / TS 24.229（Rel-20，条款引用、全文未归档）对照整理，用于授权隔离靶场的 SIP/IMS 流量分析与检测字段核对。

证据状态：**静态摘录**。RFC 3261、3310、3711、5764 原文已归档并摘录；3GPP TS 23.228/24.229 仅作条款号引用与短句转述，未复制全文；GSMA RCC.07（RCS）未取得；AMR/EVS 编解码与 QCI/5QI 取值以公开资料说明，具体取值写规则时需对照 TS 23.203/23.501 原文核对。未在现网或实验室实测。

## 1. 范围与占位符

- 覆盖：IMS 参考架构与 CSCF/HSS/AS 角色；SIP REGISTER/INVITE/事务/摘要认证；IMS AKA 与 P-CSCF 安全协商；VoLTE 的 QCI/5QI 与 AMR；SRTP 与 DTLS-SRTP；RCS 公开轮廓；Zeek `analyzer.log` 的空白与 SIP 观测字段。
- 不在范围：真实运营商 IMS 地址与用户标识、对第三方 SIP 系统的扫描或注册劫持步骤、3GPP 规范全文复制、RCS 商用配置细节。
- 占位符：`<SIP_DOMAIN>`、`<PRIVATE_USER_ID>`、`<PUBLIC_USER_URI>`、`<PCSCF_IP>`、`<UE_IP>`、`<PCAP_FILE>`、`<IMPI>`、`<IMPU>`；地址示例只用文档网段 `192.0.2.0/24`、`2001:db8::/32` 与回环 `127.0.0.1`。
- 上游原文：[上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 2. IMS 架构与 3GPP 条款定位

TS 23.228 §4.0 定义 IM CN 子系统由信令与媒体网元组成，基于 IETF 会话控制能力（SIP/RTP），通过 IP-CAN（GPRS/EPC/5GS 等）承载：

> `The IP Multimedia CN subsystem comprises all CN elements for provision of multimedia services. ... IP multimedia services are based on an IETF defined session control capability which, along with multimedia transport capabilities, utilises the IP-Connectivity Access Network`（TS 23.228 §4.0，转述）

核心角色（TS 23.228 §4.0 参考架构与 §4.6/§4.7/§4.7a；TS 23.002）：P-CSCF 是 UE 的首个 SIP 接触点，负责安全关联、头域校验与策略；I-CSCF 是归属网入口，向 HSS 查询并选择 S-CSCF；S-CSCF 执行注册与业务触发，经 ISC 接口（§4.2.4）调用 AS（应用服务器，如 VoLTE 的 MMTel/语音连续性）；HSS 保存用户签约与鉴权向量；IBCF/TrGW 处理网间边界与媒体转换。TS 23.228 的架构说明在 §4.0 还给出对 CS 域与其他 IP 多媒体网络的接口，以及 NB-IoT 场景下 Mb 参考点传输压缩 RTP 的注记（引 TS 26.114）。

SIP 消息在 UE 与 P-CSCF 之间走受保护端口（TS 33.203 定义，未归档）；P-CSCF 把 REGISTER 转发给 I-CSCF，再由 I-CSCF 选择 S-CSCF（TS 23.228 §W.4.1 讨论初始注册时的 PLMN 变更订阅）。VoLTE 的媒体面由 SIP/SDP 协商，AMR 系列编解码与速率控制细节见 TS 26.114（未归档）。

## 3. SIP 注册、呼叫与摘要认证（RFC 3261）

SIP 用地址记录（AoR）与联系地址（Contact）分离用户身份与当前位置，注册就是把 AoR 绑定到一个或多个 Contact，并写入 registrar 的位置服务：

> `REGISTER requests add, remove, and query bindings. A REGISTER request can add a new binding between an address-of-record and one or more contact addresses.`（RFC 3261 §10.2，[rfc3261.txt](上游原文/RFC/rfc3261.txt) 第 3154–3160 行）
>
> `SIP network elements consult an abstract service known as a location service, which provides address bindings for a particular domain.`（RFC 3261 §10.1，第 3094–3097 行）

呼叫由 INVITE 发起，经代理转发到 UAS，UAS 以 2xx 接受后建立会话（§13.1，第 4303–4319 行）；初始 INVITE 的构造在 §13.2.1（第 4351 行起），要求携带 `Allow` 等头域。SIP 事务分 INVITE 与非 INVITE 两类客户端状态机（§17.1，第 6920–6935 行），重传与超时由事务层处理。

认证：UAS 可用 401（Unauthorized）挑战 UAC，响应须带 `WWW-Authenticate`；代理挑战用 407（Proxy Authentication Required）（§22.2，第 10906–10920 行）。RFC 3261 的摘要方案基于 HTTP Digest，Basic 认证已不推荐用于 SIP。注册劫持在 §26.1.1（第 13034 行起）明确为安全考虑：registrar 依据 REGISTER 的 `From` 与 `To` 判断是否允许修改 AoR 绑定，若缺少对 `From` 身份的认证即可被伪造。

## 4. IMS AKA 与 P-CSCF 安全协商

IMS AKA 把 SIM/ISIM 的 AKA 引入 HTTP Digest：ISIM 与 AuC 预共享密钥 `K`，AuC 生成认证向量 AV（`RAND`、`AUTN`、`XRES`、`IK`、`CK`）：

> `The authentication vector contains a random challenge RAND, network authentication token AUTN, expected authentication result XRES, a session key for integrity check IK, and a session key for encryption CK.`（RFC 3310 §2，[rfc3310.txt](上游原文/RFC/rfc3310.txt) 第 200–205 行）

- 挑战：`nonce` 扩展为 `base64(RAND || AUTN || server data)`（§3.2，第 304–320 行）。
- 客户端：先从 `nonce` 取 `RAND`/`AUTN` 验证网络并检查 SQN 范围，再运行 AKA 得到 `RES`，`The resulting AKA RES parameter is treated as a "password"` 参与摘要计算（§3.3，第 372–383 行）；SQN 失步时用 `auts` 指令重同步（§3.4，第 384–400 行）。

3GPP TS 24.229 的 UE 注册流程（条款引用）：初始 REGISTER 的 `Authorization` 头中 `username` 取私有用户标识（IMPI）、`realm` 取归属网域名、`uri` 取归属网 SIP URI、`nonce`/`response` 置空，并带 `Security-Client` 声明支持的 IPsec/TLS 安全机制（§5.1.1.2.2）；收到 401 后再次注册，携带上次 nonce 与响应值，并回显 `Security-Verify`（§5.1.1.4.2）。P-CSCF 校验 `Security-Verify` 与先前 `Security-Server`、`Security-Client` 与先前 `Security-Client` 是否一致，不一致视为潜在中间人并返回 4xx；转发前删除并存储 `Security-Client`、删除 `Security-Verify`，并添加 `integrity-protected=tls-yes`；收到 401 时插入含 `tls`（RFC 3329）或 `mediasec` 的 `Security-Server`（TS 24.229 §5.2.2）。

## 5. VoLTE 承载与媒体加密

- 承载标识：E-UTRAN 下 IMS 信令的 QCI 按 TS 23.203 clause 6.1.7（TS 23.228 §E.2.1.1）；5GS 下 IMS 信令的 5QI 按 TS 23.501 clause 5.7（TS 23.228 §Y.2.1.1）。公开资料通常把 IMS 信令 QCI 5/5QI 5、VoLTE 语音 QCI 1/5QI 1 作为常见取值，但**具体取值与运营商配置以 TS 23.203/23.501 原文为准**，本库未归档。
- 语音编解码：VoLTE 使用 AMR-NB/AMR-WB（RTP 载荷类型动态协商，SDP `rtpmap` 标明 `AMR`/`AMR-WB`），编解码速率适配与 ECN 见 TS 26.114（未归档；TS 23.228 §4.22 引用）。
- SRTP：SRTP 是 RTP 的 profile，SRTCP 认证强制；发送端按加密上下文、包索引、主密钥/盐派生会话密钥（RFC 3711 §3、§3.3，[rfc3711.txt](上游原文/RFC/rfc3711.txt) 第 254–286、578–600 行）；重放保护用滑动窗口，窗口大小至少 64（§3.3.2，第 795–812 行）。
- DTLS-SRTP：点对点媒体会话，每个 RTP/RTCP 流在同一源/目的端口对做 DTLS 握手，密钥材料送入 SRTP（RFC 5764 §3，[rfc5764.txt](上游原文/RFC/rfc5764.txt) 第 175–200 行）；DTLS 扩展 `use_srtp` 协商保护配置（§4.1，第 268–290 行）；通过 TLS exporter 导出双向主密钥/盐，标签 `EXTRACTOR-dtls_srtp`（§4.2，第 536–560 行）；SDP 中用 `fingerprint` 绑定证书（§8）。
- 信令面与媒体面分离：SIP/TLS 保护信令，媒体面可为 RTP/SAVP（SRTP）或 UDP/DTLS-SRTP；检测时不要把 SRTP 密文误判为异常，重点看协商是否被降级为明文 RTP。

## 6. RCS（GSMA RCC.07）公开轮廓

RCS（Rich Communication Services）由 GSMA RCC.07 定义，基于 IMS/SIP 提供增强消息、聊天、文件传输、能力发现与群组；消息与会话常配合 MSRP（RFC 4975）承载，能力发现用 SIP OPTIONS/XML 或 Presence 机制。**上游原文未取得（GSMA RCC.07 为会员/授权文档，本库未归档）**，上述为公开资料轮廓，不涉及具体运营商配置与私有扩展；写检测规则时需以公开规范或运营商文档核对。

## 7. Zeek 观测空白与 SIP 检测要点

库内 [Zeek `analyzer.log` 手册](../../网络检测工程/Zeek官方手册/阅读/logs/analyzer.md) 只给出 DPD（动态协议识别）问题与 HTTP-on-443 一类示例，**没有 SIP 异常/解析告警的专门示例**。SIP 分析器在 Zeek 中通常写入 `sip.log`（`method`、`uri`、`request_from`、`request_to`、`status_code`、`user_agent` 等字段，具体字段名以所用 Zeek 版本脚本为准），而 `analyzer.log` 主要记录协议识别失败、端口与协议不符等。检测设计可分开两层：

- 协议识别层：非标准端口上的 SIP、SIP over TLS（5061/自定义端口）未解密时的连接特征、SIP 与 RTP 端口不匹配、`analyzer.log` 中 `SIP` 相关解析异常。
- 应用层：REGISTER 绑定突变、401/407 挑战频次、`From`/`To` 与认证身份不一致、`Contact`/`Via` 地址异常、异常 `Max-Forwards`/`CSeq`、OPTIONS 扫描、INVITE 洪泛与异常状态码分布、SDP 中媒体加密属性缺失或降级。

日志/事件字段：`sip.log` 的请求方法、状态码、`From`/`To`/`Call-ID`/`CSeq`、`User-Agent`、源/目的 IP 与端口；P-CSCF/S-CSCF 侧注册绑定、鉴权失败、`Security-Verify` 不匹配、`integrity-protected` 标记；HSS 侧鉴权向量请求频次；媒体面 SDP 协商的 `m=` 行与 `crypto`/`fingerprint` 属性。

误报边界：正常 REGISTER 刷新与多设备绑定、NAT 重绑定导致 Contact 变化、UDP 重传、正常 401/407 挑战、漫游切换、呼叫转移与多段振铃、合法 OPTIONS 能力探测、运营商网间互联流量都可能呈现类似特征；应以用户/终端基线、注册周期与资产清单区分。

## 8. 核对清单与 ATT&CK

- 注册：检查 REGISTER 的 `Authorization` 是否使用 IMS AKA（`algorithm=AKAv1-MD5` 等）或 SIP digest；`Security-Client`/`Security-Verify` 是否成对且一致；同一 AoR 的 Contact 数量与来源 IP 是否突变。
- 呼叫：INVITE 的 `From`/`P-Asserted-Identity` 与认证身份是否一致；是否经过预期 CSCF 链；SDP 是否协商 SRTP/DTLS-SRTP；媒体端口是否与 SDP 一致。
- 媒体：RTP 是否明文、SRTP 认证失败/重放、DTLS 证书指纹变化、AMR 载荷类型异常。
- ATT&CK 映射：本页为机制与观测整理，不凭猜测填写 Technique ID；写检测卡时按具体行为（如注册劫持、凭据滥用、信令拒绝服务）核对编号。

## 来源与许可

- 上游原文（IETF RFC，原样保存）：RFC 3261（SIP，2002-06）、RFC 3310（HTTP Digest AKA，2002-09）、RFC 3711（SRTP，2004-03）、RFC 5764（DTLS-SRTP，2010-05），来自 IETF RFC Editor，2026-12-24 取得；文件见 [上游原文/RFC/](上游原文/RFC/rfc3261.txt)，校验见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。IETF 文档适用 RFC Editor 的 Trust Legal Provisions/BCP 78；**独立归档，不并入自写 MIT 内容**。
- 未归档/未取得：3GPP TS 23.228/24.229（Rel-20）仅作条款号引用与短句转述，全文未入库；TS 33.203、TS 23.203、TS 23.501、TS 26.114 未归档；GSMA RCC.07 未取得。
- 自写部分：本库原创，MIT 许可；证据状态为**静态摘录**（RFC 条款与行号来自归档原文，3GPP 条款为编号引用，未实测）。适用条件：仅用于授权隔离靶场、SIP/IMS 检测规则开发与协议教学；不用于真实运营商网络探测或注册劫持。
