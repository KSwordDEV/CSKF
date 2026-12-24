# ONVIF 服务与鉴权：WS-Security UsernameToken、设备信息与媒体流 URI

本页对应 R-DEEP-012「摄像头/NVR / ONVIF 服务与鉴权」，整理 ONVIF 设备管理服务、WS-Security UsernameToken/HTTP Digest 鉴权、`GetDeviceInformation`、`GetStreamUri` 以及 Profile T/S/G 的访问与能力边界，供资产识别与只读核对。材料来自 ONVIF 官方公开规范 PDF 与 Genivia gSOAP WS-Security 官方文档的静态条款核对，未运行 gSOAP、未构建客户端、未对任何摄像头或 NVR 发送请求、未做网络发现或抓包。

占位符：`<CAMERA_IP>`、`<ONVIF_ENDPOINT>`、`<USER>`、`<PASS>`、`<PROFILE_TOKEN>`、`<SOAP_BODY_FILE>`、`<PCAP_FILE>`。示例地址仅使用 `192.0.2.0/24` 与 `127.0.0.1`。

## 版本边界与 2.12/2.13 缺口

任务要求引用 ONVIF Core Specification 2.12/2.13。核查 ONVIF 官方站与 Wayback Machine 时，公开可取得的 Core PDF 为 20.12、21.12、22.12、23.12、24.12 及当前 26.06；未找到 2.12/2.13 的官方 PDF（推测路径如 `ONVIF-Core-Specification-v212.pdf`、`-v213.pdf` 返回 404，Wayback 无对应快照）。本页因此以归档的 **Core 23.12**、**Media 24.12**、**Streaming 26.06** 与 **Profile T/S/G** 官方文档核对同主题条款（见 [上游原文/README.md](上游原文/README.md)），并在涉及版本号时注明实际引用版本；2.12/2.13 的条款页码未取得，标为缺口。

## 一、鉴权与访问控制

### ONVIF Core 23.12

- **默认访问策略与用户等级**（[ONVIF-Core-Specification-23.12.pdf](上游原文/ONVIF/ONVIF-Core-Specification-23.12.pdf) §5.9.4，p29-30）：用户等级分为 Administrator、Operator、User、Anonymous；未认证请求落入 Anonymous，服务按访问类（`PRE_AUTH`、`READ_SYSTEM`、`READ_SYSTEM_SENSITIVE`、`READ_SYSTEM_SECRET`、`WRITE_SYSTEM`、`UNRECOVERABLE`、`READ_MEDIA`、`ACTUATE`）映射到用户等级。Table 7 给出默认策略，例如 `READ_SYSTEM` 允许 Administrator/Operator/User，`READ_SYSTEM_SECRET` 仅 Administrator，`WRITE_SYSTEM` 与 `UNRECOVERABLE` 仅 Administrator。
- **UsernameToken profile**（§5.9.5，p30）：原文要求“A client shall use both nonce and timestamps as defined in [WS-UsernameToken]. The server shall reject any Username Token not using both nonce and creation timestamps.”；用户凭据管理命令见 §8.4（p30 正文）。这意味着检测侧看到缺少 `Nonce` 或 `Created` 的 UsernameToken 时，规范上应由设备拒绝。
- **HTTP Digest 与哈希算法**（p29 示例）：设备可返回 `HTTP/1.1 401 Unauthorized` 与 `WWW-Authenticate: Digest ...`；示例包含 MD5/SHA-256 两种算法响应头，`algorithm`、`realm`、`qop="auth"`、`nonce`、`opaque` 字段可作观测点。
- **能力与令牌类型**（§8.1.2.3 Table 9 附近，p38）：能力字段包含 `UsernameToken`、`HttpDigest`、`X.509Token`、`SAMLToken`、`KerberosToken`、`RELToken`、`AccessPolicyConfig`、`DefaultAccessPolicy` 等，可用于判断设备实际声明的鉴权方式，而不能仅凭端口或页面标题推断。
- **WS-Discovery**（§7.2，p32）：设备默认处于 discoverable 模式，发送 Hello、监听 Probe/Resolve；可通过操作切换为 non-discoverable 以缓解 DoS；§7.3.2 的 scope 字段（p33）包含 Profile、Location、Hardware、Name、MacAddress、SerialNumber 等，是资产台账字段来源。

### gSOAP WS-Security 官方文档

[gsoap-wsse.html](上游原文/gSOAP/gsoap-wsse.html) 说明 gSOAP WS-Security 插件的 UsernameToken 用法：

- 明文口令函数 `soap_wsse_add_UsernameTokenText` 仅在 HTTPS 加密传输或更安全场景下才推荐（文档 L185-190 附近）；
- `soap_wsse_add_UsernameTokenDigest(soap, "Id", "username", "password")` 只在报文中放密码摘要，不在 XML/日志中渲染明文口令，并加入时间戳与 nonce 防重放（L187-196 附近）；
- 同一文档强调每次消息交换都必须重新生成摘要与时间戳（调用 `soap_wsse_add_UsernameTokenDigest`），否则接收方可能标记为重放（L192 附近）；
- 可配合 `soap_wsse_add_Timestamp(soap, "Time", 600)` 设置时间戳窗口（L331-335、L458-460 附近）。因此抓包中缺少时间戳/nonce 或 `Created` 时间偏离过大，是鉴权失败与回放告警的观测线索。
- 本目录未归档 gSOAP 源码（上游 GitHub 仓库仅 README 与文档入口），只归档官方 HTML 文档与 GPLv2 许可文本，见 [上游原文/README.md](上游原文/README.md)。

## 二、设备信息、媒体流与 Profile 要求

### GetDeviceInformation

Core 23.12 §8.3.1（p54）定义 `GetDeviceInformation`：空请求，响应字段为 `Manufacturer`、`Model`、`FirmwareVersion`、`SerialNumber`、`HardwareId`，访问类为 `READ_SYSTEM`。该命令适合作为只读资产核对入口，但字段本身可由设备实现填写，不能替代对固件版本、设备证书或服务的独立核对。

### GetStreamUri 与媒体访问类

Media Service 24.12（[ONVIF-Media-Service-Spec-24.12.pdf](上游原文/ONVIF/ONVIF-Media-Service-Spec-24.12.pdf)）§5.15.1（p49-51）：`GetStreamUri` 请求可用于启动 RTSP 实时流的 URI；`StreamSetup` 的合法组合表（Table 4）列出 `RTP_unicast` + UDP、HTTP（RTP over RTSP over HTTP over TCP）、RTSP（RTP over RTSP over TCP）；请求 `ProfileToken` 不存在返回 `NoProfile`，配置不完整返回 `IncompleteConfiguration`，访问类为 `READ_MEDIA`。返回 URI 的 `InvalidAfterConnect`/`InvalidAfterReboot`/`Timeout` 参数有固定建议值（p49-51）。

Streaming 26.06（[ONVIF-Streaming-Spec-26.06.pdf](上游原文/ONVIF/ONVIF-Streaming-Spec-26.06.pdf)）§5.2.2（p18）说明 RTSP 使用 TCP，默认端口 554，方法包含 REQUIRED 的 OPTIONS/DESCRIBE/SETUP/PLAY 与条件方法；§7（p35-36）定义 RTSP over WebSocket，子协议标识 `rtsp.onvif.org`，流访问类为 `READ_MEDIA`，鉴权遵循 Core 的 RTSP 鉴权要求。

### Profile T / S / G

- **Profile T v1.0**（[ONVIF_Profile_T_Specification_v1-0.pdf](上游原文/ONVIF/ONVIF_Profile_T_Specification_v1-0.pdf) §7.9，p27-29）：设备至少提供 H.264 或 H.265 的可用 Media Profile，须支持 `GetProfiles` 与 `GetStreamUri`（表中标记 MANDATORY），支持 RTSP 启动流、RTP/UDP、RTP/RTSP/HTTP/TCP，可选 RTP/RTSP/HTTPS/TCP、多播、WebSocket 与 `SetSynchronizationPoint`。
- **Profile S v1.3**（[ONVIF_Profile_S_Specification_v1-3.pdf](上游原文/ONVIF/ONVIF_Profile_S_Specification_v1-3.pdf) §7.8，p17）：设备须支持媒体 Profile 列表、`GetStreamUri` 与 RTSP 流；客户端同样须支持 `GetProfiles`/`GetStreamUri` 和 RTP/UDP 或 RTP/RTSP/HTTP/TCP。
- **Profile G v1.1**（[ONVIF_Profile_G_Specification_v1-1.pdf](上游原文/ONVIF/ONVIF_Profile_G_Specification_v1-1.pdf)）：面向录像回放/检索与媒体存储，目录与要求见 PDF 第 4-8 页；本页只列其覆盖范围，具体命令与版本子项写卡时核对。

## 三、隔离环境只读命令卡

以下命令卡只在自有或获授权的隔离环境使用，未执行，证据状态为 `文档核对`。

服务：ONVIF 设备管理/媒体服务 ｜ 端口：80/tcp、443/tcp（以 `<ONVIF_ENDPOINT>` 实际端口为准） ｜ 动作：只读查询设备信息与流 URI ｜ 工具：`curl` ｜ 适用系统与版本：`curl` 7.88+（`--digest` 与 SOAP 请求支持） ｜ 前提：已获授权的测试设备、有效凭据占位符、已知 SOAP 请求体文件 ｜ 占位符：`<ONVIF_ENDPOINT>`、`<USER>`、`<PASS>`、`<PROFILE_TOKEN>`、`<SOAP_BODY_FILE>` ｜ 证据状态：文档核对
`curl --digest -u '<USER>:<PASS>' -H 'Content-Type: application/soap+xml; charset=utf-8' --data-binary @<SOAP_BODY_FILE> <ONVIF_ENDPOINT>`
条件：`<SOAP_BODY_FILE>` 为授权测试用的只读 SOAP Envelope（例如 `GetDeviceInformation`），`<ONVIF_ENDPOINT>` 仅指向自有设备或 `192.0.2.10` 等隔离测试地址。
作用：通过 HTTP Digest 发送单次只读 SOAP 请求，观察 401 挑战与响应字段；不执行配置写入或重启。
`tshark -r <PCAP_FILE> -Y 'http.request || rtsp || wss || ws' -T fields -e ip.src -e tcp.dstport -e http.request.uri -e http.authorization -e rtsp.method -e rtsp.statuscode`
条件：`<PCAP_FILE>` 为预先在隔离环境采集并脱敏的抓包文件；`tshark` 版本需支持 RTSP/WebSocket 解析。
作用：离线核对 HTTP/RTSP/WebSocket 请求路径、方法、状态码与鉴权头是否存在；不要输出或保存明文凭据。

## 四、检测观测与核对清单

- **网络与协议信号**：UDP 3702 的 WS-Discovery（Hello/Probe/Resolve）；TCP 80/443/8000 等设备 Web 服务的 SOAP POST（SOAPAction 或 Body 中的 `GetDeviceInformation`、`GetProfiles`、`GetStreamUri`、`GetSystemLog`、`SetSystemFactoryDefault` 等）；TCP 554 的 RTSP `OPTIONS`/`DESCRIBE`/`SETUP`/`PLAY`/`TEARDOWN`；WebSocket 升级请求中的 `Sec-WebSocket-Protocol: rtsp.onvif.org`；RTP/UDP 媒体流端口。
- **鉴权与日志字段**：HTTP 401 的 `WWW-Authenticate: Digest algorithm=..., realm=..., qop="auth", nonce=..., opaque=...`；SOAP `wsse:Security` 中 `UsernameToken` 的 `Username`、`Password`（摘要）、`Nonce`、`Created` 是否存在；RTSP `WWW-Authenticate`/`Authorization`；设备 Web 访问日志中的来源 IP、User-Agent、URI、状态码、时间；NVR/VMS 的连接与拉流日志；设备若支持日志导出（`GetSystemLog`）需先核对访问类 `READ_SYSTEM_SECRET` 权限与授权。
- **识别与能力证据**：`GetDeviceInformation` 的 5 个字段；`GetServiceCapabilities` 的 `UsernameToken`/`HttpDigest`/`X.509Token` 等能力位；WS-Discovery scope 中的 `Profile`、`Hardware`、`Name`、`SerialNumber`、`MacAddress`；`GetStreamUri` 返回的 RTSP URI（仅记录 scheme/主机/路径结构，不记录凭据）；Profile T/S/G 功能列表。
- **误报边界**：VMS/手机 App/NVR 正常轮询与重连、设备重启后服务重发现、时钟偏移导致 UsernameToken `Created` 超窗或证书/摘要校验失败、NAT 映射变化、多客户端并发拉流、固件升级后能力字段变化都可能产生 401/403 或重连。不能仅凭出现 `GetStreamUri` 或 401 判定为攻击；需结合来源、账号、频率与授权范围。
- **核对清单**：1）确认 `<CAMERA_IP>`/`<ONVIF_ENDPOINT>` 属于授权清单；2）核对设备是否强制 UsernameToken 的 nonce+timestamp，或仅启用 HTTP Digest 明文口令风险；3）核对能力位与实际鉴权方式是否一致；4）核对 `GetDeviceInformation` 字段与资产台账；5）核对 `GetStreamUri` 是否被非预期来源调用、Profile 是否为未授权默认配置；6）核对时间同步与日志保留；7）ATT&CK ID 写卡时核对（本批未逐条核对 v20.2）。

## 五、缺口与适用条件

- 未取得 ONVIF Core 2.12/2.13 官方 PDF，条款以 Core 23.12、Media 24.12、Streaming 26.06 及 Profile 规范替代；不同版本的命令子集、访问类与默认策略可能微调，写卡时核对。
- 未归档 gSOAP 源码，仅归档官方 WS-Security 文档与 GPLv2 许可文本；未验证 gSOAP 插件实际生成的报文格式与各实现差异。
- 未运行 `curl`/`tshark` 示例，未对任何真实设备查询；`GetSystemLog`、`GetStreamUri` 等只读接口仍可能涉及设备信息暴露，只能在授权范围使用。
- 仅限自有或已获授权的摄像头、NVR 与隔离实验网段；不得对第三方设备发起口令猜测、重放、未授权拉流或配置修改。

## 六、来源与许可

- 来源文档/项目：ONVIF Core Specification 23.12、Media Service Specification 24.12、Streaming Specification 26.06、Profile T v1.0/S v1.3/G v1.1（ONVIF 官方 PDF，来源 URL 与归档时间见 [上游原文/README.md](上游原文/README.md)）；Genivia gSOAP WS-Security 文档（<https://www.genivia.com/doc/wsse/html/wsse.html>）与产品页，GitHub 仓库 `Genivia/gsoap` 提交 `066ab115819d6bf640673c9fd9f3794a698868ae`（仅 README/文档入口，未归档源码）。
- 取得时间：2026-12-24；归档文件与 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 许可：ONVIF 文档版权声明允许在保留声明的条件下复制、分发、发布、展示，不授予修改许可（`ONVIF/LICENSE.txt` 保存 Core 23.12 第 2 页声明原文）；gSOAP 为商业许可或 GPLv2 双许可（`gSOAP/LICENSE-GPL-2.0.txt`）。均为非 MIT 上游，**独立归档，不并入自写 MIT 内容**。
- 适用条件：仅限库内静态查阅与授权隔离环境核对；不得对第三方设备或网络实施未授权访问、凭据猜测、重放或配置变更。
- 证据状态：`文档核对`（基于官方规范与文档条款静态核对，未运行工具、未实测设备）。
