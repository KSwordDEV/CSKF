# 802.1X、EAP/EAPOL、EAP-TLS 1.3、TEAP 与 RADIUS/RadSec 机制与时序拆解（R-DEEP-032）

本页面向企业有线/无线接入审计、抓包分析与 RADIUS 检测工程，拆解 IEEE 802.1X-2020 端口接入控制、EAPOL 与 EAPOL-Key、EAP-TLS 1.3（RFC 9190）、TEAP（RFC 7170）、RADIUS（RFC 2865）、RADIUS/EAP（RFC 3579）与 RadSec（RFC 6614）的角色、报文格式、握手时序与失败分支。

证据状态：**文档核对**。RFC 2865、3579、6614、7170、9190 原文与 hostap 2.11 配置为 2026-12-24 取得并核对；IEEE 802.1X-2020 与 IEEE 802.11 的 EAPOL/4-way handshake 标准原文未归档（IEEE 订阅），相关步骤按标准编号与 hostap 配置项/公开资料整理，不冒充标准原文摘录。

## 1. 范围与占位符

- 覆盖：802.1X 角色与受控/非受控端口；EAPOL 封装与 EAP 方法协商；EAP-TLS 1.3 与 TEAP 的 TLS 隧道；RADIUS 报文与 EAP-Message/Message-Authenticator；RadSec（RADIUS/TLS）；EAP 成功后的 EAPOL-Key 4-way handshake。
- 不在范围：对真实第三方网络的认证绕过、凭据喷洒、伪造 RADIUS 服务器、真实证书/共享密钥。
- 占位符：`<SUPPLICANT_MAC>`、`<NAS_IP>`、`<RADIUS_HOST>`、`<RADIUS_PORT>`、`<SHARED_SECRET>`、`<USER>`、`<DOMAIN>`、`<CA_CERT>`、`<CLIENT_CERT>`；示例只用 `192.0.2.0/24`、`198.51.100.0/24`、`lab.test`。
- 上层导航：[机制长文目录](README.md)；上游原文：[上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 2. 角色与端口

| 角色 | 职责 | 典型接口/端口 |
| --- | --- | --- |
| Supplicant（客户端） | 发起 802.1X/EAP 认证，提供证书或内层凭据 | 终端网卡，EAPOL 在二层 |
| Authenticator / NAS（AP 或交换机） | 控制端口准入，在 Supplicant 与 RADIUS 间中继 EAP，成功后安装密钥 | 802.1X 有线端口或 WLAN；RADIUS UDP 1812（认证）/1813（计费），或 TCP 2083（RadSec） |
| Authentication Server（RADIUS/EAP 服务器） | 执行 EAP 方法（如 EAP-TLS/TEAP）、策略与授权 | `<RADIUS_HOST>:<RADIUS_PORT>`，RadSec 用 TCP/2083 |

hostapd 作为 AP 时可通过内置 EAP 服务器本地认证（`eap_user_file` 与 `ieee802_1x` 相关选项，[hostapd.conf](上游原文/hostap_2_11/hostapd/hostapd.conf) 第 1226–1238 行），也可作为 RADIUS 客户端把 EAP 转发给外部服务器（[hostapd.conf](上游原文/hostap_2_11/hostapd/hostapd.conf) 第 1547–1616 行）：

> "#auth_server_addr=127.0.0.1" / "#auth_server_port=1812" / "#auth_server_shared_secret=secret"（第 1585–1588 行）
> "# auth_server_type=TLS"（第 1606–1611 行 RADIUS/TLS 示例，端口 2083）

## 3. IEEE 802.1X-2020 与 EAPOL 时序

IEEE 802.1X-2020 定义基于端口的网络接入控制：在认证完成前只允许 EAPOL（EtherType 0x888E）等非受控流量，认证通过后打开受控端口并协商链路层密钥。流程可拆为：

1. **发起**：Supplicant 发送 EAPOL-Start（可选）或 Authenticator 发送 EAP-Request/Identity；多播地址 `01:80:C2:00:00:03`。
2. **身份与协商**：Supplicant 回复 EAP-Response/Identity，Authenticator 以 RADIUS Access-Request（内含 EAP-Message）转发给服务器；双方协商 EAP 方法（EAP-TLS=13 / 0x0D，TEAP=55）。
3. **EAP 方法交换**：服务器与 Supplicant 之间通过 Access-Challenge/Access-Request 往返多个 EAP-Request/Response；Authenticator 只做透传（RFC 3579 §2.1）。
4. **认证完成**：服务器返回 Access-Accept（带 EAP-Success 与授权属性）或 Access-Reject；Authenticator 向 Supplicant 发送 EAP-Success/Failure 并打开或保持端口关闭。EAP 失败时不得由 Authenticator 在超时后伪造 Success（RFC 3579 §2.1）。
5. **密钥建立（无线/RSN）**：Authenticator 与 Supplicant 从 MSK 导出 PMK（或使用缓存的 PMKSA），随后执行 EAPOL-Key 4-way handshake 派生 PTK/GTK（hostap `wpa_key_mgmt=WPA-EAP`，[hostapd.conf](上游原文/hostap_2_11/hostapd/hostapd.conf) 第 1855–1857 行）。

EAPOL 帧头含版本（hostap 默认 `eapol_version=1`，[wpa_supplicant.conf](上游原文/hostap_2_11/wpa_supplicant/wpa_supplicant.conf) 第 84–86 行）、类型（EAP-Packet=0、EAPOL-Start=1、EAPOL-Logoff=2、EAPOL-Key=3）与长度；故障分析时优先看 EAPOL 类型、EAP Code（1 Request/2 Response/3 Success/4 Failure）、Identifier 匹配与重传间隔。

## 4. EAP-TLS 1.3（RFC 9190）

[RFC 9190](上游原文/RFC/rfc9190.txt) 更新 RFC 5216 在 TLS 1.3 下的行为。第 2.1 节（第 184–230 行）说明 TLS 1.3 改变握手消息与轮次：

> "EAP-TLS does not encrypt significant amounts of data so this functionality is not needed."（KeyUpdate，第 218–221 行）
> "Early Data MUST NOT be used in EAP-TLS." 与 "Post-handshake authentication MUST NOT be used in EAP-TLS."（第 225–229 行）

第 2.1.1 节（第 240 行附近）要求服务器必须用证书认证、通常要求客户端证书，PSK 仅可用于恢复；完整握手始终通过 `key_share` 提供前向保密。第 2.1.9 节（第 763–784 行）说明 EAP-TLS 分片：TLS 记录可达 16645 字节，通过 EAP flags 与 TLS Message Length 分片，建议用缩短证书链与 RFC 9191 机制减少分片。第 2.3 节（第 840–874 行）规定 TLS 1.3 下用 TLS exporter 导出 `EXPORTER_EAP_TLS_Key_Material` 与 `EXPORTER_EAP_TLS_Method-Id`：

> `MSK = Key_Material(0, 63)`，`EMSK = Key_Material(64, 127)`（第 871–872 行）

Supplicant 配置示例见 [wpa_supplicant.conf](上游原文/hostap_2_11/wpa_supplicant/wpa_supplicant.conf) 第 1807–1820 行（`key_mgmt=WPA-EAP`、`eap=TLS`、`ca_cert`、`client_cert`、`private_key`）。失败现象：证书过期/链不完整、客户端证书不被服务器信任、TLS 版本或套件不匹配都会使 EAP 方法交换在 TLS Alert 处终止，表现为连续的 EAP-Request/Response 后 Access-Reject。

## 5. TEAP（RFC 7170）

[RFC 7170](上游原文/RFC/rfc7170.txt) 第 2 节（第 313–350 行）规定 TEAP 在初始 EAP Identity 交换后分为两阶段：

> "In the first phase, TEAP employs the TLS [RFC5246] handshake to provide an authenticated key exchange and to establish a protected tunnel. Once the tunnel is established, the second phase begins with the peer and server engaging in further conversations to establish the required authentication and authorization policies."

第 2 节同时说明 TEAP 使用 TLS SessionTicket 扩展与 PAC（Protected Access Credential）做会话恢复，PAC-Key 用于恢复会话。第 3.2/3.3 节定义 Phase 1 隧道建立与 Phase 2 隧道内认证；Phase 2 用 TLV 承载内层 EAP（EAP-Payload TLV）、Result/Intermediate-Result、Error、Channel-Binding、Crypto-Binding TLV（第 4.2 节，第 1218 行起；Crypto-Binding TLV 4.2.13）。部署要点：TEAP 常与内层 EAP（如 EAP-MSCHAPv2/TLS）组合，外层证书只保护隧道，内层凭据不应在隧道外明文出现；Crypto-Binding 校验失败会终止认证（RFC 7170 §5 与附录 C.7）。

## 6. RADIUS（RFC 2865）与 RADIUS/EAP（RFC 3579）

### 6.1 报文与认证器

[RFC 2865](上游原文/RFC/rfc2865.txt) 第 3 节（第 698–760 行）：

> "Exactly one RADIUS packet is encapsulated in the UDP Data field [4], where the UDP Destination Port field indicates 1812 (decimal)."（第 700–701 行）

报文头为 `Code | Identifier | Length | Authenticator | Attributes...`，Code 包括 1 Access-Request、2 Access-Accept、3 Access-Reject、11 Access-Challenge（第 759–761 行起）。Access-Request 的 Request Authenticator 为随机数，Access-Accept/Reject/Challenge 的 Response Authenticator 按 MD5(Code+Identifier+Length+Request Authenticator+Attributes+Shared Secret) 计算（RFC 2865 §3）；共享密钥由 NAS 与服务器预共享，不随报文传输。RFC 2865 第 8 节强调口令/密钥的最小暴露与分发限制。

### 6.2 EAP over RADIUS

[RFC 3579](上游原文/RFC/rfc3579.txt) §2.1（第 243–330 行）定义往返：NAS 将 EAP-Response 封装进一个或多个 EAP-Message 属性发 Access-Request；服务器必须以 Access-Challenge 携带 EAP-Message 继续会话，直至 Access-Accept 或 Access-Reject；EAP 是 lock-step，未收到合法 Response 前不得发下一 Request。§3.1（第 791–873 行）定义 EAP-Message 属性 Type=79、Length≥3、String 为完整 EAP 包（多于 253 字节时分片并按序连续放置）。§3.2（第 878–970 行）定义 Message-Authenticator 属性 Type=80、Length=18：

> "It MUST be used in any Access-Request, Access-Accept, Access-Reject or Access-Challenge that includes an EAP-Message attribute."（第 882–886 行）
> `Message-Authenticator = HMAC-MD5 (Type, Identifier, Length, Request Authenticator, Attributes)`（第 942–946 行附近，计算时该 16 字节字段置零）

收到 Message-Authenticator 但校验不匹配时必须静默丢弃；该属性用于防伪造 NAS/在线字典攻击，但不防离线抓包猜解。BlastRADIUS 一类问题促使 FreeRADIUS 在 `clients.conf` 中强调 `require_message_authenticator`（见代码卡配置拆解）。

## 7. RadSec：RADIUS over TLS（RFC 6614）

[RFC 6614](上游原文/RFC/rfc6614.txt) 第 2.1 节规定 RADIUS/TLS 默认目的端口为 **TCP/2083**，认证、计费与动态授权共用一个端口；§2.2 规定节点必须预先配置为 RADIUS/TLS，不支持在已建立连接上再协商 TLS；§2.3 要求 TCP 建连后立即 TLS 握手，必须支持 TLS ≥1.1（实现应优先 1.2/1.3）、必须证书双向认证与提供机密性/完整性的套件。RadSec 解决 UDP RADIUS 的丢包、共享 MD5 密钥与跨域转发信任问题；hostapd 也支持 `auth_server_type=TLS`（[hostapd.conf](上游原文/hostap_2_11/hostapd/hostapd.conf) 第 1606–1611 行）。失败现象：证书校验失败、端口/服务器类型误配（UDP 1812 与 TCP 2083 混用）、中间 CA 未信任或客户端证书缺失。

## 8. EAPOL-Key 4-way handshake 与整体时序

EAP 成功后，RSN 链路进入 EAPOL-Key 4-way handshake：Authenticator 发送 ANonce（消息 1），Supplicant 生成 SNonce 并回送带 MIC 的 RSN IE（消息 2），双方用 PMK 与 Nonces 派生 PTK（KCK/KEK/TK），Authenticator 发送加密的 GTK 与 Install（消息 3），Supplicant 回送 MIC ACK（消息 4）；组密钥重协商使用 2 条 EAPOL-Key 消息。hostap 侧通过 `wpa_key_mgmt` 选择 AKM（[hostapd.conf](上游原文/hostap_2_11/hostapd/hostapd.conf) 第 1854–1874 行）并在 `ieee80211w` 决定是否把 4-way handshake 纳入 PMF 保护。常见失败：Nonce 重放/消息 2 丢失导致反复重传、PMK 不一致（RADIUS 返回属性与 AP 派生差异）、客户端不信任 AP 证书导致未开始 EAP。

| 阶段 | 方向 | 关键载荷/字段 | 失败观测 |
| --- | --- | --- | --- |
| EAPOL-Start / Identity | Supplicant ↔ NAS | EAPOL 类型 1/0、EAP Code 1/2、Identity | 无响应、端口未启用 802.1X |
| EAP-TLS/TEAP 交换 | Supplicant ↔ NAS ↔ RADIUS | EAP-Message(79)、Message-Authenticator(80)、TLS 记录/分片、TEAP TLV | Access-Reject、TLS Alert、证书错误、Crypto-Binding 失败 |
| RADIUS 结果 | NAS ↔ 服务器 | Access-Accept/Reject、EAP-Success/Failure、授权属性 | 超时重传、Message-Authenticator 校验失败被静默丢弃 |
| 密钥协商 | AP ↔ Supplicant | EAPOL-Key 消息 1–4、ANonce/SNonce、RSN IE、MIC、GTK | 重传、MIC 错误、PMK 不匹配、4-way 超时 |
| 计费/审计（可选） | NAS → 服务器 | Accounting-Request UDP 1813 或 RadSec TCP 2083 | 端口/传输方式不一致、证书失败 |

## 9. 检测观测与核对清单

| 观测面 | 关键字段 | 判读用途 |
| --- | --- | --- |
| 二层 EAPOL | EtherType 0x888E、EAPOL 类型、EAP Code/Type/Identifier、源 MAC | 区分 EAP 协商、认证失败与异常高频重试；识别 EAP 方法（TLS=13、TEAP=55） |
| RADIUS 报文 | UDP/1812 或 TCP/2083、Code、Identifier、Message-Authenticator、EAP-Message(79)、User-Name/NAI、Calling-Station-Id | 关联 NAS 与服务器交互；检测缺失 Message-Authenticator 的 EAP 报文、异常 User-Name 枚举 |
| EAP 方法细节 | TLS 版本/套件、证书主题与颁发者、TEAP Phase/Result/Crypto-Binding | 区分证书过期/链错误与恶意中间人证书 |
| 4-way handshake | EAPOL-Key 消息号、Replay Counter、Nonce、MIC、Key Data 内 RSN/GTK | 识别重放、降级或不完整握手；对照 PMF 配置 |
| 主机/服务器日志 | FreeRADIUS/Windows NPS/IEEE 802.1X 事件、失败原因码、证书告警 | 与抓包互证；记录时间窗与发起终端资产 |

### 9.1 误报边界与核对清单

- [ ] EAP 超时重传多由丢包、RADIUS 不可达或证书链问题引起；结合 RADIUS 服务器与网络状态判断，不仅凭重传判攻击。
- [ ] User-Name 枚举可能来自正常认证失败；需按来源 NAS/终端基线与速率判定。
- [ ] 缺少 Message-Authenticator 的报文可能来自旧客户端/旧 NAS；RFC 3579 要求 EAP 报文必须携带，但核查时需记录设备版本与迁移状态。
- [ ] RadSec 与 RADIUS/UDP 端口不能混用；先核对 `auth_server_type`/端口/证书再判断连接失败。
- [ ] EAPOL-Key 失败需区分 PMK 不一致、Nonce 重放与客户端不信任证书；不要在未核对 AP/服务器日志前归因。
- [ ] 所有抓包和测试在自有交换机/AP、隔离 VLAN 或书面授权靶场完成；真实凭据只通过运行期环境变量注入，不写入配置或日志。
- [ ] ATT&CK 映射：本页为协议机制与时序拆解，不猜填 Technique ID；写检测卡时按具体行为核对。

## 10. 来源与许可

- 上游原文：RFC 2865（2000-06）、RFC 3579（2003-09）、RFC 6614（2012-05）、RFC 7170（2014-05）、RFC 9190（2022-02），IETF，原始地址 `https://www.rfc-editor.org/rfc/rfc<编号>.txt`，库内 [RFC 2865](上游原文/RFC/rfc2865.txt)、[RFC 3579](上游原文/RFC/rfc3579.txt)、[RFC 6614](上游原文/RFC/rfc6614.txt)、[RFC 7170](上游原文/RFC/rfc7170.txt)、[RFC 9190](上游原文/RFC/rfc9190.txt)；hostap `hostap_2_11`（标签对象 `e313f6c0a8e8a95ece631644e8356c6b4c7ca3c5`，提交 `d945ddd368085f255e68328f2d3b020ceea359af`，<https://w1.fi/hostap.git>，BSD 许可，[COPYING](上游原文/hostap_2_11/COPYING)）。均于 2026-12-24 取得并原样保存；**独立归档，不并入自写 MIT 内容**。
- 未取得：IEEE Std 802.1X-2020、IEEE 802.11 系列原文，相关机制按标准编号与公开资料、hostap 配置项核对。
- 自写部分：本库原创，采用 MIT 许可；证据状态为**文档核对**。适用条件：仅用于授权隔离靶场的接入审计、抓包分析与检测开发，不构成对第三方认证系统的测试授权。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->
