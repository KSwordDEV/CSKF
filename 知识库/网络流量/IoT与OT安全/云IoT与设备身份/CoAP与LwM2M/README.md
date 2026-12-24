# CoAP/DTLS 与 LwM2M 1.1：云 IoT 设备身份、引导与只读观测

## 范围与边界

本页面向库内 R-DEEP-009「云 IoT 与设备身份」专题，整理 CoAP over DTLS（RFC 7252 §9）与 LwM2M 1.1.1 Core（Bootstrap Interface、Security Object 安全模式）在设备接入云平台时的身份与凭据边界。材料全部来自公开源码与标准文档的静态阅读：Eclipse Californium `3.12.1`、Eclipse Wakaama、RFC 7252 与 OMA LwM2M Core 1.1.1。未编译或启动任何 CoAP/DTLS 客户端、服务端，未连接真实 IoT 平台，所有命令卡均为只读核对草稿，未执行。

隔离实验仅使用回环（`127.0.0.1`）或文档网段（`192.0.2.0/24`），占位符写作 `<COAP_HOST>`、`<PSK_IDENTITY>`、`<PSK_KEY>`、`<ENDPOINT_NAME>`、`<PCAP_FILE>`。

## 协议基线：RFC 7252 第 9 节

RFC 7252 第 9 节把 CoAP 的安全绑定定义为 DTLS，并列出四种部署模式（[rfc7252.txt](上游原文/文档/rfc7252.txt) L3759-3814）：

- **NoSec**：禁用 DTLS，走普通 UDP，对应 `coap` scheme 与默认端口 5683；协议本身不提供认证与授权。
- **PreSharedKey**：启用 DTLS，预共享密钥列表并绑定可通信节点，对应 `coaps` 与 DTLS 端口 5684。
- **RawPublicKey**：启用 DTLS，设备持有无证书的非对称密钥对（RPK），通过带外方式验证身份。
- **Certificate**：启用 DTLS，设备持有 X.509 证书链并由信任锚验证。

第 9.1.3 节给出各模式强制实现的密码套件与算法约束：PSK 模式要求 `TLS_PSK_WITH_AES_128_CCM_8`（L3954-3958），RPK 模式要求 `TLS_ECDHE_ECDSA_WITH_AES_128_CCM_8`、P-256 曲线与 SHA-256（L3990-3997）。`coaps` URI 的默认端口与 DTLS 要求见 RFC 7252 §6.2（L3337-3348）。原文明确 CoAP 自身不提供认证/授权原语，所需授权应由通信安全或对象安全承担（L3808-3826）。

Californium 的协议常量与默认端口在 [CoAP.java](上游原文/Californium/californium-core/src/main/java/org/eclipse/californium/core/coap/CoAP.java) L55-92：`PROTOCOL_DTLS`、`COAP_SECURE_URI_SCHEME`、`DEFAULT_COAP_PORT = 5683`、`DEFAULT_COAP_SECURE_PORT = 5684`。消息类型、token 与选项结构由 [Message.java](上游原文/Californium/californium-core/src/main/java/org/eclipse/californium/core/coap/Message.java) 承载，是抓包解码时识别 CON/NON、ACK/RST 与选项长度的依据。

## DTLS 实现与默认值

Californium 的 DTLS 配置集中在 [DtlsConfig.java](上游原文/Californium/scandium-core/src/main/java/org/eclipse/californium/scandium/config/DtlsConfig.java)：

- `DTLS_CLIENT_AUTHENTICATION_MODE` 默认 `CertificateAuthenticationMode.NEEDED`（L468-471），即证书类密码套件下服务端默认要求客户端证书；
- `DTLS_VERIFY_SERVER_CERTIFICATES_SUBJECT` 默认 `true`（L476-477）；
- `DTLS_CERTIFICATE_TYPES` 默认按偏好支持 `RAW_PUBLIC_KEY` 与 `X_509`（L484-487）；
- `DTLS_CIPHER_SUITES` 默认列表由 `CipherSuite.getCipherSuites(false, true)` 在运行时计算（L895-901），具体集合依赖本机 JCE 与 JDK 版本，静态归档无法给出固定清单。

[DTLSConnector.java](上游原文/Californium/scandium-core/src/main/java/org/eclipse/californium/scandium/DTLSConnector.java) 是 DTLS 连接器入口（类声明见 L262，构造函数见 L572），`processDatagram`（L1979 起）、`processRecords`（L2063 起）与 `processRecord`（L2194 起）负责把 UDP 数据报拆为 DTLS 记录、驱动握手与发送告警；`AlertDescription.CLOSE_NOTIFY`、`NO_RENEGOTIATION`、`UNKNOWN_PSK_IDENTITY` 等告警处理见 L747、L2611、L3027 等。检测侧可据此把 DTLS 告警、重传和握手失败关联到对端与连接上下文；但应用负载在 `SIGNANDENCRYPT`/启用加密套件后不可直接读取。

## LwM2M 1.1.1 引导与安全模式

LwM2M Core 1.1.1 的引导接口位于 6.1 节（[OMA HTML](上游原文/文档/LwM2M_Core_V1_1_1.html)）：

- 6.1.3.3（Client Initiated Bootstrap）：客户端先持有 Bootstrap-Server Account，向预置 Bootstrap URI 发送 `Bootstrap-Request`，服务端通过 Write/Delete 配置 Bootstrap Information，最后必须发送 `Bootstrap-Finish`（客户端响应 2.04 Changed）；未在 `EXCHANGE_LIFETIME` 内收到 `Bootstrap-Finish` 视为引导失败。客户端回滚失败引导、保留 Bootstrap-Server Account 超时规则在 6.1.3.3 Step #3。
- 6.1.5（Bootstrap Security）：引导阶段依赖预置的 DTLS/TLS 或 OSCORE 安全凭据认证 Bootstrap-Server；具体配置写入 Security Object。
- 安全模式字段实际位于附录 E.1 Security Object（Resource 2 `Security Mode`）：`0` PSK、`1` RPK、`2` Certificate、`3` NoSec、`4` Certificate with EST；Resource 3/4/5 分别保存客户端公钥或身份、服务端公钥或信任锚、密钥。任务所称“§7 安全模式”在 1.1.1 HTML 中第 7 章标题实际为“Identifiers and Resources”，本页按附录 E.1 引用，避免章节号误引。

Wakaama 的编译期常量与引导状态机可作源码参照：

- [liblwm2m.h](上游原文/wakaama/include/liblwm2m.h) L273-276 定义 `LWM2M_SECURITY_MODE_PRE_SHARED_KEY=0`、`RAW_PUBLIC_KEY=1`、`CERTIFICATE=2`、`NONE=3`；引导/服务端模式编译开关见 L83-103，引导回调接口见 L818-939。
- [bootstrap.c](上游原文/wakaama/core/bootstrap.c)：`prv_requestBootstrap`（L74 起）在 `bootstrapServer->sessionH == NULL` 时调用 `lwm2m_connect_server(...)`（L126-129），随后以 CoAP POST 发送 `/bs` 路径（`/` 与 `URI_BOOTSTRAP_SEGMENT`，L137-144），进入 `STATE_BS_INITIATED`/`STATE_BS_PENDING` 状态（L34-45、L152）；`bootstrap_start`、`bootstrap_step`、`bootstrap_handleFinish`、`bootstrap_handleCommand` 分别见 L512、L589、L620、L749，服务端模式 `bootstrap_handleRequest` 见 L1031。引导失败会把状态置为 `STATE_BS_FAILING`。
- [registration.c](上游原文/wakaama/core/registration.c)：注册失败路径中 `prv_handleRegistrationSequenceFailure` 在满足条件时把 `contextP->state` 置为 `STATE_BOOTSTRAP_REQUIRED`（L530-559），说明已注册设备可回退到引导流程；注册状态 `STATE_REG_HOLD_OFF`、`STATE_REG_PENDING`、`STATE_REGISTERED` 见 L506-663。
- [object_security.c](上游原文/wakaama/examples/client/common/object_security.c)：文件头注释说明示例对象仅实现 NoSec（L43），结构体保存 `securityMode`、`serverPublicKey`、`secretKey` 等（L52-72），读取回调见 L74-93。该示例不能代表 PSK/RPK/Certificate 的生产接线。

## 机制拆解要点

| 层次 | 关注对象 | 静态结论 | 核对位置 |
| --- | --- | --- | --- |
| 传输 | `coap`/`coaps`、UDP 5683/5684 | 端口与 scheme 区分是否启用 DTLS；NoSec 仅依赖网络隔离 | RFC 7252 L3337-3348；CoAP.java L79-92 |
| DTLS | 证书/PSK/RPK、告警 | 证书套件默认要求客户端证书并校验服务端 subject；套件列表运行时决定 | DtlsConfig.java L468-487、L895-901 |
| 引导 | Bootstrap-Request/Write/Finish | 引导需预置 DTLS/OSCORE 凭据；失败应保留旧 Security Object 或回退 | OMA 6.1.3.3、6.1.5、附录 E.1；wakaama bootstrap.c L74-152 |
| 注册 | Register/Update + fallback | 注册失败可进入 `STATE_BOOTSTRAP_REQUIRED`，认证前不能把设备视为可信资产 | registration.c L530-663 |
| 身份 | Security Object Resource 2/3/4/5 | 模式 0～4 与公钥/密钥字段决定设备身份；示例对象只演示 NoSec | OMA E.1；liblwm2m.h L273-276 |

## 隔离仿真端点与只读命令卡

仿真拓扑建议：一个本机回环或私网命名空间内的服务器进程监听 `<COAP_HOST>:5683`/`:5684`，一个客户端使用隔离网络命名空间；仅用于抓包和状态核对，不连接外部平台。以下命令卡全部只读，未执行，证据状态为 `文档核对`。

服务：CoAP/DTLS 端点 ｜ 端口：5683/udp、5684/udp ｜ 动作：本地监听与流量只读核对 ｜ 工具：`ss`、`nmap`、`tcpdump`、`tshark` ｜ 适用系统与版本：Linux（`ss`/`tcpdump`/`tshark` 语法随发行版版本核对） ｜ 前提：仅自有隔离主机，具备本地抓包权限 ｜ 占位符：`<COAP_HOST>`、`<PCAP_FILE>` ｜ 证据状态：文档核对
`ss -lunp | grep -E ':(5683|5684)\b'`
条件：在仿真端点主机上仅查看 UDP 监听套接字。
作用：确认是否存在 CoAP/DTLS 监听及对应进程名，不发送任何报文。
`nmap -sU -p 5683,5684 <COAP_HOST>`
条件：`<COAP_HOST>` 仅指向自建回环或隔离实验地址。
作用：以 UDP 探测端口可达性；无响应不代表服务不存在（CoAP 可能不返回 ICMP 端口不可达）。
`tcpdump -nn -r <PCAP_FILE> 'udp port 5683 or udp port 5684'`
条件：`<PCAP_FILE>` 为预先在隔离环境采集的本地抓包文件。
作用：离线筛选 CoAP/DTLS 流量，核对源/目的端口与握手重传；不实时抓取第三方流量。
`tshark -r <PCAP_FILE> -Y 'coap || dtls' -T fields -e ip.src -e udp.srcport -e coap.type -e coap.code -e dtls.handshake.type -e dtls.alert_message.desc`
条件：`tshark` 版本支持 `coap`/`dtls` 解析器，文件来自授权隔离环境。
作用：抽取 CoAP 类型/方法与 DTLS 握手/告警字段；加密负载与 PSK 身份不在此命令中解密。

## 检测观测与核对清单

- **网络与传输信号**：UDP 5683（明文 CoAP）与 5684（DTLS）；客户端/服务端端口对、连接方向、DTLS 握手重传与 `HelloVerifyRequest` 交互；`AlertDescription` 中的认证失败、未知 PSK 身份、过期/关闭通知。缺失 DTLS 而直接出现 `coaps` 语义或安全对象声明为 PSK/RPK/Cert 但流量落 5683 属高风险配置异常。
- **协议字段**：CoAP `CON/NON`、方法（GET/POST/PUT/DELETE）、URI 路径（`/bs`、`/rd`、Object/Resource 路径）、Content-Format、Observe 选项；引导阶段的 Write/Delete 目标 URI 与 `Bootstrap-Finish` 响应码 `2.04`；注册/更新请求中的 Endpoint Client Name `<ENDPOINT_NAME>` 与 Lifetime/Transport 参数。
- **日志与设备侧证据**：网关/防火墙连接日志、DTLS 告警计数、LwM2M 客户端调试日志（`STATE_BS_FAILING`、`State BOOTSTRAP_REQUIRED`、`STATE_REG_PENDING`/`STATE_REGISTERED`）、Security Object Resource 2/3/4/5 的配置快照、证书/PSK 指纹与签发者字段。日志前提是设备或网关已开启对应记录；未开启时只能观测到连接与重传。
- **误报边界**：DTLS 重传、NAT 映射刷新、设备重启后重新引导、固件升级后的证书更新、运营商/云侧切换 Bootstrap-Server 都可能产生重复引导或新握手；不能仅凭“出现引导/重连”判定异常。加密流量下无法从抓包直接读出安全模式，需结合设备配置与注册日志。Wakaama 示例 `object_security.c` 只实现 NoSec，示例日志不代表真实设备行为。
- **核对清单**：1）确认 `<COAP_HOST>` 只位于隔离网段；2）核对 scheme/端口与 Security Object 声明是否一致；3）检查 DTLS 是否启用、证书/PSK 身份是否与资产台账一致；4）确认引导成功以 `Bootstrap-Finish` 为终止条件；5）对异常重引导、证书轮换、未知 Endpoint Name 记录时间线；6）ATT&CK ID 写卡时核对（本批未逐条核对 v20.2，不在此硬填）。

## 缺口

- 未取得 OMA LwM2M Transport 1.1.1 规范，传输绑定与 SMS/OSCORE 细节未展开。
- 未运行 DTLS 握手、未核对 Californium 在本机 JCE 下的实际密码套件集合，也未验证 Wakaama 与 Californium 的互操作。
- 未核对 1.1.1 之后版本对 Security Mode 4（Certificate with EST）的字段差异；`bootstrap.c` 的服务端模式仅在定义 `LWM2M_BOOTSTRAP_SERVER_MODE` 时编译。

## 来源与许可

- 来源项目/文档：Eclipse Californium `3.12.1`（<https://github.com/eclipse-californium/californium>，提交 `953406f3fcf2d1180dff32dfd724a0a0e3b6bcb2`）；Eclipse Wakaama（<https://github.com/eclipse-wakaama/wakaama>，提交 `94ff56f77a2d24a5890e0e703809a47633aa7d4b`，标签 `snapshot/2026-05-26`）；RFC 7252（IETF）；OMA-TS-LightweightM2M_Core-V1_1_1-20190617-A（Open Mobile Alliance）。
- 取得时间：2026-12-24；固定版本与文件清单见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 许可：Californium 为 EDL-1.0 OR EPL-2.0；Wakaama 为 EPL-2.0 OR BSD-3-Clause；RFC 7252 受 IETF Trust 文档条款约束；OMA 规范受 OMA 使用条款约束。上述均为非 MIT 上游，**独立归档，不并入自写 MIT 内容**。
- 适用条件：仅限入库静态查阅与授权隔离环境核对；不得据本文对真实第三方 IoT 平台、设备或云服务进行探测、注册、引导注入或凭据猜测。
- 证据状态：`静态摘录`（全部材料来自固定版本源码与公开标准静态阅读，未编译、未运行、未实测）。
