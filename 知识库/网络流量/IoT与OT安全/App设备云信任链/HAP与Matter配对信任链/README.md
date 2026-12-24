# HAP 与 Matter 配对信任链：Pair-Setup/Pair-Verify 与 DAC→NOC/ICAC 证书链

本页对应 R-DEEP-011「App-设备-云信任链 / HAP 与 Matter 配对信任链」，与 R-DEEP-010 的消费级云端-本地密钥流程互补但正文不重复：本页聚焦 **HomeKit HAP 配件侧 Pair-Setup / Pair-Verify** 与 **Matter 设备证明链 + 操作证书链** 两条密码学信任链。材料来自 Project CHIP `connectedhomeip` 与 `HAP-NodeJS` 固定提交的静态阅读，未编译、未烧录、未启动任何设备、控制器或配对流程，也未进行 mDNS/网络发现。

占位符：`<ACCESSORY_ID>`、`<CONTROLLER_ID>`、`<SETUP_CODE>`、`<FABRIC_ID>`、`<NODE_ID>`、`<DEVICE_IP>`；示例地址仅用 `192.0.2.0/24` 或 `127.0.0.1`。

## 一、HAP：Pair-Setup 与 Pair-Verify

### Pair-Setup（M1～M6）

HAP-NodeJS 的 HTTP 路由在 [HAPServer.ts](上游原文/HAP-NodeJS/src/lib/HAPServer.ts)：`/pair-setup` 绑定 `handlePairSetup`（L545 起），配对消息使用 `application/pairing+tlv8`（L157-168），状态机按 `PairingStates.M1/M3/M5` 分派（L574-580）。

- **M1/M2**：`handlePairSetupM1`（L596 起）创建 `SRPServer`，参数为随机 salt、`Buffer.from('Pair-Setup')`、配件 PIN（来自 `<SETUP_CODE>` 对应的配置）和 32 字节随机数（L600-602），响应携带 salt 与 `srpServer.computeB()`（L612）。
- **SRP-6a 细节**：[srp.ts](上游原文/HAP-NodeJS/src/lib/util/srp.ts) 文件头说明采用 SHA-512 的 SRP-6a；`H()` 为 SHA-512（L29-30），`k = H(PAD(N) | PAD(g))`（L83-88），verifier `v = g^x mod N`、`x = H(s | H(I | ":" | p))`（L91-98），服务端会话密钥 `K = H(PAD(S))`（L145-150），控制器证明 `M1 = H(H(N) xor H(g) | H(I) | s | A | PAD(B) | K)`（L154-163），服务端证明 `M2 = H(A | M1 | K)`（L167-174）。`SRPServer` 类见 L188 起。
- **M3/M4**：`handlePairSetupM3`（L616 起）要求 `A` 与 `M1` 非空，调用 `srpServer.setA(A)` 与 `checkM1(M1)`；PIN 错误时返回 `TLVErrorCode.AUTHENTICATION` 并结束配对（L635-647），成功时返回 `M4` 与 `M2`（L650-651）。
- **M5/M6**：`handlePairSetupM5`（L652 起）取 SRP 会话密钥 `S_private`，以 HKDF-SHA512、salt `Pair-Setup-Encrypt-Salt`、info `Pair-Setup-Encrypt-Info` 派生 32 字节 `outputKey`（L665-668），对 `PS-Msg05` 用 ChaCha20-Poly1305 解密并验证（L670-676）。解密出的 TLV 含控制器用户名、长期公钥（LTPK）与证明。`handlePairSetupM5_2`（L708 起）再用 HKDF-SHA512、salt `Pair-Setup-Controller-Sign-Salt`、info `Pair-Setup-Controller-Sign-Info` 派生密钥，拼接 `outputKey || clientUsername || clientLTPK` 后用 `ed25519Verify` 校验控制器证明（L718-724）。`handlePairSetupM5_3`（L733 起）继续生成配件侧证明与返回 M6（实现细节见同文件后续段落）。

### Pair-Verify（M1～M4）

`handlePairVerify` 绑定 `/pair-verify`（L770 起），按 M1/M3 分派（L797-799）：

- `handlePairVerifyM1`（L807 起）要求客户端 Curve25519 公钥为 32 字节（L810-815）；配件生成临时 Curve25519 密钥对，与客户端公钥生成共享密钥（L820-824）；以配件 Ed25519 私钥对 `publicKey || accessoryUsername || clientPublicKey` 签名得到 `serverProof`（L827-830）；再用 HKDF-SHA512、salt `Pair-Verify-Encrypt-Salt`、info `Pair-Verify-Encrypt-Info` 派生会话加密密钥（L831-834），以 ChaCha20-Poly1305 加密 `PV-Msg02` 并把密文、公钥、标签返回（L838-855）。
- `handlePairVerifyM3`（L846 起）用会话密钥解密并验证 `PV-Msg03`（L873-883），从本地已配对记录取客户端 LTPK；若未找到该用户名则拒绝“自认为已配对”的客户端（L907-914 附近），随后对 `clientPublicKey || clientUsername || accessoryPublicKey` 用客户端 LTPK 验签，成功后才建立本次会话的加密层。
- 密码原语集中在 [hapCrypto.ts](上游原文/HAP-NodeJS/src/lib/util/hapCrypto.ts)：Curve25519 生成与共享密钥（L66-96）、Ed25519 签名/验签（L99-131）、HKDF（L140-141）、ChaCha20-Poly1305 加解密与 AEAD（L175 起）。TLV8 编码/解码见 [tlv.ts](上游原文/HAP-NodeJS/src/lib/util/tlv.ts)。

## 二、Matter：设备证明链与操作证书链

### HAP 与 Matter 对照

| 维度 | HAP（HomeKit） | Matter（connectedhomeip） |
| --- | --- | --- |
| 配网/配对算法 | Pair-Setup 的 SRP-6a（SHA-512）+ HKDF-SHA512 + Ed25519 | PASE 的 SPAKE2+（设置码/PBKDF2 参数）+ 会话密钥派生 |
| 配对消息载体 | HTTP `/pair-setup`、`/pair-verify`，TLV8 编码 | Matter 交换/安全通道消息，TLV 字段与 PBKDFParam 消息 |
| 长期身份 | 控制器 LTPK（Ed25519 公钥）与配件长期密钥 | 操作证书 NOC 对应的节点公钥与 Fabric 根 |
| 设备/厂商证明 | 配对码与配件身份（LTPK） | DAC←PAI←PAA 证书链 + CD 认证声明 |
| 操作信任 | Pair-Verify 后建立会话加密层（Curve25519 + HKDF + ChaCha20-Poly1305） | NOC←ICAC←RCAC 操作证书链（FabricTable 校验） |
| 本批归档证据 | `HAP-NodeJS/src/lib/HAPServer.ts`、`util/srp.ts`、`util/hapCrypto.ts`、`util/tlv.ts` | `CHIPCert*`、`FabricTable.cpp`、`DefaultDeviceAttestationVerifier.cpp`、`PASESession.cpp` |

Matter 在一次配网中包含两条不同信任链，二者不能混用：

1. **设备证明链（DAC → PAI → PAA）**：由设备证明私钥（DAC）签署证明信息，厂商中间证书 PAI 与服务端信任的 PAA 根证书构成验证链；认证声明（CD）另由 CSA 的 CD 签发链验证。实现入口见 [DefaultDeviceAttestationVerifier.cpp](上游原文/connectedhomeip/src/credentials/attestation_verifier/DefaultDeviceAttestationVerifier.cpp) 的 `DefaultDACVerifier::VerifyAttestationInformation`（L500 起）：先校验证书链（L656 附近调用 `ValidateCertificateChain(paa..., pai..., dac...)`），再校验 CD 签名（L694 附近 `ValidateCertificationDeclarationSignature`）与 CD 负载（L697 附近 `ValidateCertificateDeclarationPayload`），并有吊销检查入口 `CheckForRevokedDACChain`（L895 起）。
2. **操作证书链（NOC ← ICAC ← RCAC）**：配网完成后设备加入 Fabric，操作证书 NOC 由中间 CA（ICAC，可选）或根 CA（RCAC）签发。[FabricTable.cpp](上游原文/connectedhomeip/src/credentials/FabricTable.cpp) 的 `FabricTable::ValidateIncomingNOCChain`（L315 起）建立 `ValidationContext`，要求数字签名用途与服务端认证用途，调用 `VerifyCredentials` 校验 NOC/ICAC/RCAC、返回节点/Fabric 标识与根公钥；校验失败时普通错误折叠为 `CHIP_ERROR_UNSUPPORTED_CERT_FORMAT`（L351-360 附近），已有 Fabric 更新时还要求 Fabric ID 一致；失败日志包含 `Failed NOC chain validation`，成功日志为 `NOC chain validation successful`（L344-348 附近）。

### 证书格式与编解码

- [CHIPCert.h](上游原文/connectedhomeip/src/credentials/CHIPCert.h) 的 `CertType` 枚举（L115-120）定义 `kRoot = 0x01`（RCAC）、`kICA = 0x02`（ICAC）、`kNode = 0x03`（NOC）；证书可由 X.509 与 Matter TLV 互转（`ConvertX509CertToChipCert`、`ConvertChipCertToX509Cert`，L541-558）。
- [CHIPCertToX509.cpp](上游原文/connectedhomeip/src/credentials/CHIPCertToX509.cpp) 的 `DecodeChipCert`（L659/L667）与 `ConvertChipCertToX509Cert`（L640）解析 TLV 证书并生成 X.509 DER；字段与扩展转换集中在 `DecodeConvertDN`（L49 起）等函数。
- [CHIPCertFromX509.cpp](上游原文/connectedhomeip/src/credentials/CHIPCertFromX509.cpp) 的 `ConvertX509CertToChipCert`（L554 起）实现反向转换，包含 DN、有效期、公钥、扩展与 ECDSA 签名 DER→raw 转换（`ConvertECDSASignatureDERToRaw`，L396 起）。证书用途校验的调用上下文见 `FabricTable.cpp` 的 `ValidationContext`（要求 `kDigitalSignature` 与 `kServerAuth`，L337-341）；完整的 `ChipCertificateSet::ValidateCert` 实现位于未归档的 `CHIPCert.cpp`，本页不据此下结论，写卡时核对。

### PASE 会话（SPAKE2+）

[PASESession.cpp](上游原文/connectedhomeip/src/protocols/secure_channel/PASESession.cpp) 实现配网会话：文件头说明使用 SPAKE2+ 构造 pA/pB/cB/cA（L21-27），上下文常量 `kSpake2pContext = "CHIP PAKE V1 Commissioning"`（L105）；`WaitForPairing`（L208 起）校验 PBKDF salt 长度、保存 verifier 与 salt；`Pair`（L255 起）由设置 PIN `<SETUP_CODE>` 生成 verifier；PBKDF 参数与 Msg1/Msg2/Msg3 处理分别见 `SendPBKDFParamRequest`/`HandlePBKDFParamRequest`（L340-462）、`SendPBKDFParamResponse`/`HandlePBKDFParamResponse`（L463-623）、`SendMsg1`/`HandleMsg1_and_SendMsg2`/`HandleMsg2_and_SendMsg3`/`HandleMsg3`（L624-856）；完成后 `DeriveSecureSession`（L310 起）调用 `mSpake2p.GetKeys` 派生会话密钥。失败时 `OnFailureStatusReport`（L857 起）记录状态。PASE 用于配网阶段（基于设置码），与 CASE（基于操作证书）不同；CASE 源码不在本批归档范围。

## 三、检测观测与核对清单

### 观测数据源与字段表

| 数据源 | HAP 侧 | Matter 侧 | 前提/盲区 |
| --- | --- | --- | --- |
| mDNS/发现 | `_hap._tcp` 服务与 TXT | `_matterc._udp`、`_matter._tcp` | 只在同广播域可见，跨网段需 mDNS 中继 |
| HTTP/配对端点 | `/pair-setup`、`/pair-verify`、`/pairings`，`application/pairing+tlv8` | 不以 HAP HTTP 端点表达，走 Matter 消息 | 需在授权网段抓包或查看设备日志 |
| 会话/传输 | Curve25519 共享密钥 + HKDF + ChaCha20-Poly1305 加密层 | PASE→CASE 加密会话（CASE 源码未归档） | 负载加密，无法直接读出内容 |
| 证书/身份 | LTPK 指纹、配对列表、`add/remove/list-pairings` 事件 | DAC/PAI/PAA、CD、NOC/ICAC/RCAC、Fabric/Node ID | 证书元数据可从设备/控制器管理面获取 |
| 错误/日志 | `TLVErrorCode`、HTTP 429、配对步骤 debug 日志 | `AttestationVerificationResult`、NOC 链错误、状态报告 | 依赖日志级别与持久化，生产环境可能关闭 debug |

### 观测要点

- **发现与网络信号**：HAP 配件通过 mDNS 发布 `_hap._tcp`，配对走 HTTP `/pair-setup`、`/pair-verify`、`/pairings` 且 Content-Type 为 `application/pairing+tlv8`（见 `HAPServer.ts` L157-168、L502-507）；Matter 配网/操作常见服务名为 `_matterc._udp`、`_matter._tcp`，默认通信端口常见为 UDP 5540（具体实现与固件差异写卡时核对）。异常长时配对、频繁 `/pair-setup` 重试、来自非预期主机的 `/pair-verify` 或 `/pairings` 请求值得记录。
- **配对事件与错误字段**：HAP 侧关注 `TLVErrorCode.AUTHENTICATION`、`UNKNOWN`、`MAX_TRIES`、`UNAVAILABLE`、HTTP 429 `TOO_MANY_REQUESTS`（`HAPServer.ts` L48-51、L162-168、L548-570），以及事件 `add-pairing`/`remove-pairing`/`list-pairings`（L232-308）和配件侧 debug 日志中的 `Pair-Setup`/`Pair-Verify` 步骤、错误原因；Matter 侧关注 `VerifyAttestationInformation` 的 `AttestationVerificationResult`（PAA 不受信任、DAC 链/CD 失败等，见 `DeviceAttestationVerifier.cpp`/`DefaultDeviceAttestationVerifier.cpp`）、`Failed NOC chain validation`、`CHIP_ERROR_WRONG_CERT_TYPE`、`CHIP_ERROR_WRONG_NODE_ID`、`CHIP_ERROR_UNSUPPORTED_CERT_FORMAT` 以及会话超时/失败状态报告。
- **证书与密钥证据**：HAP 关注配对列表中的控制器 LTPK 指纹、`add-pairing` 添加的新控制器公钥、配对次数与失败计数；Matter 关注 DAC/PAI/PAA 证书主题与签发者、CD 中的 vendor/product/device 信息、NOC/ICAC/RCAC 的 Fabric ID/Node ID。证书有效期分支与 `ValidateCert` 的完整实现位于未归档的 `CHIPCert.cpp`，本批只归档了 `CHIPCert.h` 中的 `CertType` 与转换接口，写卡时核对。
- **误报边界**：设备恢复出厂/重新配网、同一配件被多个家庭控制器添加/移除、合法 `add-pairing`/`remove-pairing`、Matter 测试设备使用测试 PAA/CD 信任锚、时钟偏移导致证书有效期告警、HAP 配对重试与 UI 重试都会产生配对失败或新配对记录。不能把单个 M3 认证失败直接判为攻击；需结合设备归属、控制器身份与时间线。`DefaultDeviceAttestationVerifier.cpp` 中的测试/官方 CD 公钥常量仅用于验证，不构成私钥泄露。

### 核对步骤

1. 确认设备属于自有或获授权测试范围，测试网段与生产网段隔离。
2. 核对 mDNS 服务类型与配对端点是否出现在预期网段，记录出现时间与来源主机。
3. 核对 HAP 配对列表与控制器 LTPK 指纹是否与台账一致，检查意外新增的控制器。
4. 核对 Matter 设备证明结果（DAC/PAI/PAA 与 CD）与操作证书 Fabric/Node 标识。
5. 核对失败日志、错误码、重试次数与时间线，区分合法重试与持续失败。
6. ATT&CK ID 写卡时核对（本批未逐条核对 v20.2）。

## 四、缺口与适用条件

- 未归档苹果 HAP 官方规范 PDF，HAP 配对步骤与标签字符串以 HAP-NodeJS 源码（Apache-2.0）为准；HAP 各版本与固件实现差异需写卡时核对。
- 未归档 Matter CASE 会话、PAA 信任库/吊销实现与完整设备证明测试向量；`DefaultDACVerifier` 默认配置与生产信任锚选择未做运行验证。
- 未运行任何配对或证书验证程序，未抓取 mDNS/DTLS/UDP 流量；所有错误码与日志文本来自源码字符串，实际格式受构建/日志配置影响。
- 仅限自有或已获授权设备与隔离测试网段；不得对第三方设备发起配对、冒充、证书记录替换或重放。

## 五、来源与许可

- 来源项目：Project CHIP connectedhomeip（<https://github.com/project-chip/connectedhomeip>，提交 `6db853dbb9a1a9d3fc319df7264664f370dee31a`，`SPECIFICATION_VERSION` 1.2.0）；HAP-NodeJS（<https://github.com/homebridge/HAP-NodeJS>，提交 `2bfda69e09697e643abca8106a663ce7a8e91dfb`，包版本 2.4.0）。
- 取得时间：2026-12-24；归档文件与 SHA-256 见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 许可：两项目均为 Apache License 2.0，保留 `LICENSE` 与 `NOTICE`（独立归档，不并入自写 MIT 内容）。
- 适用条件：仅限库内静态查阅与授权隔离环境核对；不得用于未授权设备配对、证书伪造或身份冒充。
- 证据状态：`静态摘录`（未编译、未运行、未抓包、未实测）。

蓝队检测交付（B-DEEP-012）：[配对事件检测映射.md](配对事件检测映射.md)（配对事件、日志字段与规则方向）、[配对只读检查卡.md](配对只读检查卡.md)（被动只读核对命令与判据）。
