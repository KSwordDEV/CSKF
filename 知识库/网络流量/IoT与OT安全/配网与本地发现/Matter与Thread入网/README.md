# Matter 与 Thread 入网、DAC/NOC 链与入网窗口观测（R-DEEP-008）

本页面向授权设备入网审计与检测工程，拆解 Matter 1.4 Core Spec §4 Commissioning 对应的 SDK 实现（connectedhomeip v1.4.2.0）、Thread 1.4 对应的 OpenThread 参考实现（`thread-reference-20250612`）以及 Zigbee 3.0 信任中心入网的可观测窗口，重点核对 PAA→PAI→DAC、CD 与 NOC 的验证链与入网窗口字段。

证据状态：**静态摘录**。内容来自 connectedhomeip 与 OpenThread 源码静态阅读及官方公开页核对，仅做入网窗口观测字段设计，未运行真实 Matter/Thread/Zigbee 控制器或设备，亦未做入网重放/仿冒。Matter 1.4 Core Spec、Thread 1.4 与 Zigbee 3.0 规范全文未取得（需 CSA / Thread Group 成员下载），本页只给出章节定位与源码可核对事实，不伪造规范条款原文。所有示例限定自有授权设备与隔离射频环境；占位符为 `<DEVICE_DISCRIMINATOR>`、`<PASSCODE>`、`<JOINER_ID>`、`<PSKd>`、`<FABRIC_ID>`、`<NODE_ID>`、`<WINDOW_SEC>`。

## 1. 范围与占位符

- 覆盖：Matter 入网窗口与 PAKE 校验器、设备证明（PAA/PAI/DAC、CD、attestation nonce）与 NOCSRElements 验证、Thread MeshCoP Joiner/Commissioner 事件、Zigbee 3.0 信任中心入网观测面、检测字段与核对清单。
- 不在范围：真实第三方设备入网、凭据提取、证书伪造或入网重放利用。
- 上层导航：[配网与本地发现](../README.md)；上游原文：[上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 2. 机制与材料拆解

### 2.1 Matter 入网窗口（connectedhomeip v1.4.2.0）

Matter 1.4 Core Spec §4 Commissioning 定义设备发现、PASE 建立、设备证明与操作证书配置流程；本页以 SDK 实现作为可核对依据。[AdministratorCommissioningLogic.cpp](上游原文/connectedhomeip-v1.4.2.0/src/app/clusters/administrator-commissioning-server/AdministratorCommissioningLogic.cpp) 第 33–74 行 `OpenCommissioningWindow` 检查窗口是否已被占用、超时上下限与 PAKE 校验器反序列化：

> `VerifyOrReturnError(!commissionMgr.IsCommissioningWindowOpen(), ClusterStatusCode::ClusterSpecificFailure(StatusCode::kBusy));`
> `VerifyOrReturnError(commissioningTimeout <= commissionMgr.MaxCommissioningTimeout(), Status::InvalidCommand);`
> `VerifyOrReturnError(commissioningTimeout >= commissionMgr.MinCommissioningTimeout(), Status::InvalidCommand);`
> `VerifyOrReturnError(verifier.Deserialize(pakeVerifier) == CHIP_NO_ERROR, ...)`

第 78–97 行 `OpenBasicCommissioningWindow` 同样检查 `kBusy` 与 `commissioningTimeout` 上下限，并调用 `OpenBasicCommissioningWindowForAdministratorCommissioningCluster`。因此「窗口已开时返回 kBusy」「超时越界返回 InvalidCommand」是蓝队可核对的正常失败分支，不代表攻击；窗口开启时长由 `<WINDOW_SEC>` 表示且受设备实现上下限约束。

### 2.2 DAC/NOC 验证链拆解

[DeviceAttestationConstructor.cpp](上游原文/connectedhomeip-v1.4.2.0/src/credentials/DeviceAttestationConstructor.cpp) 第 32–33、73–144、153–168、191–205 行定义 AttestationElements 与 NOCSRElements 的 TLV 标签：`kCertificationDeclarationTagId = 1`、`kAttestationNonceTagId = 2`、`kCsrNonce = 2`；`DeconstructAttestationElements` 要求 CD、attestationNonce 与 timestamp 均存在（`allTagsNeededPresent`），`ConstructAttestationElements` 要求 nonce 长度等于 `kExpectedAttestationNonceSize`。

[DefaultDeviceAttestationVerifier.cpp](上游原文/connectedhomeip-v1.4.2.0/src/credentials/attestation_verifier/DefaultDeviceAttestationVerifier.cpp) 第 432–449 行 `DefaultDACVerifier::VerifyAttestationInformation` 要求 attestationElements、attestationChallenge、attestationSignature、DAC DER 与 attestationNonce 均非空；第 556–565 行检查 DAC 当前有效并按 `ValidateCertificateChain(paaDerBuffer, paiDerBuffer, dacDerBuffer, ...)` 验证 **PAA → PAI → DAC** 证书链；第 666–728 行核对 CD 的 formatVersion、VID/PID 与 DAC/PAI 的 VID/PID 及授权 PAA SKID；第 801–852 行 `CsaCdKeysTrustStore` 以 CSA CD 根证书校验 CD 签名公钥。第 751–782 行 `VerifyNodeOperationalCSRInformation` 对 NOCSRElements 调用 `DeconstructNOCSRElements` 并用 DAC 公钥 `ValidateAttestationSignature(dacPublicKey, nocsrElementsBuffer, attestationChallengeBuffer, signature)`，把设备证明绑定到本次入网挑战。

[CHIPCertFromX509.cpp](上游原文/connectedhomeip-v1.4.2.0/src/credentials/CHIPCertFromX509.cpp) 第 86–135、196–258 行显示 Matter 证书由 X.509 转换为紧凑 TLV 时检查 EC 公钥算法与曲线、Authority/Subject Key Identifier 及 KeyUsage 位。由此可把入网凭证链拆为两条：**设备证明链**（PAA→PAI→DAC + CSA 签名 CD + 本次 attestation nonce）与**操作凭证链**（委托人签发 NOC，绑定 `<FABRIC_ID>`/`<NODE_ID>` 与 DAC 公钥签名的 CSR）；两者分别防止伪设备入网与跨织构公钥误用。

### 2.3 Thread 1.4 入网与 Commissioner 事件

Thread 1.4 规范对应 OpenThread 参考实现标签 `thread-reference-20250612`。[joiner.cpp](上游原文/openthread-thread-reference-20250612/src/core/meshcop/joiner.cpp) 第 109–173 行 `Joiner::Start` 以 `<PSKd>` 配置 `Tmf::SecureAgent`、绑定 Joiner UDP 端口、调用 `PrepareJoinerFinalizeMessage`，并在设置 `<JOINER_ID>` discerner 时用 `SteeringData::CalculateHashBitIndexes(mDiscerner, filterIndexes)` 生成引导数据过滤位；第 59–90 行 `SetIdFromIeeeEui64`/`SetDiscerner` 说明 Joiner ID 可来自 EUI-64 或 discerner。

[commissioner.cpp](上游原文/openthread-thread-reference-20250612/src/core/meshcop/commissioner.cpp) 第 86–109 行 `SignalJoinerEvent` 通过 `otJoinerCallback` 上报 `joinerInfo` 与 Joiner ID，第 125–128 行在连接/结束事件时停止 `mJoinerSessionTimer` 并发出 `kJoinerEventConnected`/`kJoinerEventEnd`；第 47–54 行维护 `mJoinerExpirationTimer` 与 `mJoinerSessionTimer`。[joiner_router.cpp](上游原文/openthread-thread-reference-20250612/src/core/meshcop/joiner_router.cpp) 负责 Joiner Router 的 DTLS 会话中继。蓝队应把「steering data 广播 → Joiner 连接事件 → 会话结束/过期」作为窗口时间线。

### 2.4 Zigbee 3.0 信任中心入网（观测面说明）

Zigbee 3.0 信任中心入网需经信任中心允许加入（permit-join）窗口，新设备通过信任中心获得网络密钥与链路密钥；规范全文未取得，本页不摘录条款原文，仅给出与 Matter/Thread 对齐的观测字段：信任中心 permit-join 窗口起止、加入设备 IEEE/EUI-64、网络密钥更新或分发事件、父节点与重入网标志。所有核对仅限自有授权网关与隔离射频环境。

## 3. 检测观测与核对清单

### 3.1 信号、日志与事件字段

| 协议/观测面 | 关键字段 | 用途 |
| --- | --- | --- |
| Matter  commissioner 日志 | `OpenCommissioningWindow`/`OpenBasicCommissioningWindow`、`<WINDOW_SEC>`、`kBusy`/`InvalidCommand`、`PAKEPasscodeVerifier` 存在性、`<DEVICE_DISCRIMINATOR>` | 确认窗口开启、上限校验与是否被重复占用 |
| Matter 设备证明日志 | `CD` VID/PID/deviceType、`paaSKID`、`dacDer`/`paiDer`/`paaDer` 校验结果、`attestationNonce`、`attestationChallenge`、`NOCSRElements` 签名结果、`<FABRIC_ID>`/`<NODE_ID>` | 关联 PAA→PAI→DAC + CD 与 NOCSR 签名，核对入网挑战绑定 |
| Thread  Commissioner 日志 | `otJoinerCallback` 事件（`kJoinerEventConnected`/`kJoinerEventEnd`）、`<JOINER_ID>`、discerner、steering data 哈希位、`mJoinerSessionTimer`/`mJoinerExpirationTimer` | 建立 Joiner 会话时间线与过期原因 |
| Zigbee  信任中心日志 | permit-join 窗口起止、设备 EUI-64、父节点、密钥分发/更新事件、重入网标志 | 与工单核对允许加入窗口是否按时关闭 |
| 网络/射频侧 | mDNS 服务实例名、Thread MLE/MeshCoP 报文时间、Zigbee 信标与加入请求速率 | 交叉验证窗口内是否存在异常高频入网尝试 |

日志脱敏：不落盘 `<PASSCODE>`、`<PSKd>`、网络密钥、DAC/CD 私钥或完整二维码引导串；只记录哈希、SKID、结果码与布尔标志。

### 3.2 判据与误报边界

| 可疑信号 | 判读要点 | 常见误报 |
| --- | --- | --- |
| 窗口被反复打开或返回 `kBusy` | 核对操作主体、`<WINDOW_SEC>` 与后续设备证明结果 | 用户重复点击配网、自动化重新入网 |
| DAC 链或 CD VID/PID 校验失败 | 按 `MapError(chainValidationResult)` 记录错误类别，区分过期、链断裂与 VID/PID 不匹配 | 开发样机使用测试 PAA/CD、设备时钟异常导致有效期判定失败 |
| 多次 Joiner 连接但未完成会话 | 关联 `<JOINER_ID>`、steering data 与 session/expiration timer 事件 | 弱射频导致重连、电池设备反复唤醒 |
| permit-join 窗口外出现加入请求 | 核对信任中心日志与网关重启记录 | 网关时钟漂移或管理命令延迟生效 |

ATT&CK 映射：本页仅描述入网机制与观测字段，不凭猜测填 Technique ID；**写卡时核对**具体行为与最终编号。

### 3.3 核对清单

- [ ] 记录每次入网窗口起止、发起主体、`<WINDOW_SEC>` 与关闭结果，窗口结束后复核不再接受新入网。
- [ ] 设备证明核对覆盖 PAA→PAI→DAC 链、CD 签名公钥与 VID/PID、attestation nonce/challenge 与 NOCSR 签名。
- [ ] Thread 侧记录 `kJoinerEventConnected`/`kJoinerEventEnd`、discerner 与会话过期定时器。
- [ ] Zigbee 侧记录 permit-join 窗口与密钥分发事件，不在窗口外保留允许加入状态。
- [ ] 日志不记录 `<PASSCODE>`、`<PSKd>` 或网络密钥明文；证书只保留 SKID、序列号与校验结果。
- [ ] 所有观测仅限自有授权设备与隔离射频环境；规范条款原文未取得时注明来源缺口。

## 蓝队检查卡

- [Matter与Thread入网检查卡.md](Matter与Thread入网检查卡.md)：Matter 入网窗口、DAC/NOC 证明失败、Thread Joiner 会话与 Zigbee permit-join 的日志导出、离线统计、规则方向与覆盖缺口（B-DEEP-007，文档核对）。

## 4. 来源与许可

- 上游原文：connectedhomeip `v1.4.2.0`（标签对象 `06523c22640ceb8b89f9a11ff2325a4481a178a3`，<https://github.com/project-chip/connectedhomeip>，Apache-2.0）、OpenThread `thread-reference-20250612`（标签对象 `0a46eb7a0b4230ca9fc7f10609f70da5d6925a7f`，检出提交 `8a19434b8ae56ed5ffbc931d3f1aa212823633c6`，<https://github.com/openthread/openthread>，BSD 3-Clause），均于 2026-12-24 取得并原样保存；Matter 官方页（<https://csa-iot.org/all-solutions/matter/>）与 Thread Group 官方页（<https://www.threadgroup.org/What-is-Thread/Thread-Benefits>）同日抓取 HTML 保存，规范全文未取得。非 MIT 上游**独立归档，不并入自写 MIT 内容**。详见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 自写部分：本库原创，采用 MIT 许可；证据状态为**静态摘录**。适用条件：仅用于授权设备入网审计、证书链核对与日志字段设计；不构成对第三方设备或协议的测试授权。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->
