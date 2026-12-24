# 上游原文说明：HAP 与 Matter 配对信任链

本目录为 R-DEEP-011「HAP 与 Matter 配对信任链」的静态归档，保存 Project CHIP connectedhomeip 的证书、PASE 与设备证明验证源码，以及 HAP-NodeJS 的 Pair-Setup / Pair-Verify 配件侧实现。全部内容仅做静态阅读与 SHA-256 校验；未编译、未烧录、未启动任何 Matter/HAP 设备或控制器，未执行配对、签发证书、验签或网络发现。

取得日期：2026-12-24。证据状态：`静态摘录`。

## 上游项目与固定版本

### Project CHIP connectedhomeip（Matter 参考实现）

- 仓库：<https://github.com/project-chip/connectedhomeip>
- 分支与提交：`master`，提交 `6db853dbb9a1a9d3fc319df7264664f370dee31a`；提交时间：`2026-12-24T01:51:07Z`；仓库内 `SPECIFICATION_VERSION` 为 `1.2.0`
- 许可：Apache License 2.0（根目录 `LICENSE`），另有 `NOTICE`。**独立归档，不并入自写 MIT 内容**。
- 归档文件（6 个源文件 + `LICENSE`、`NOTICE`）：
  - `connectedhomeip/LICENSE`、`connectedhomeip/NOTICE`
  - `src/credentials/CHIPCert.h`：Matter 证书类型枚举 `CertType`（RCAC/ICAC/NOC，L115-120）、TLV 证书解析与 X.509 转换接口
  - `src/credentials/CHIPCertToX509.cpp`：`DecodeChipCert`（L659/L667）与 `ConvertChipCertToX509Cert`（L640）实现，用于解析 TLV 证书并转成 X.509 DER
  - `src/credentials/CHIPCertFromX509.cpp`：`ConvertX509CertToChipCert`（L554）实现，用于把标准 X.509 证书编码为 Matter TLV 证书
  - `src/credentials/FabricTable.cpp`：`FabricTable::ValidateIncomingNOCChain`（L315 起）与 `VerifyCredentials`，校验 NOC/ICAC/RCAC 链、用途、节点与 Fabric 标识
  - `src/credentials/attestation_verifier/DefaultDeviceAttestationVerifier.cpp`：`DefaultDACVerifier::VerifyAttestationInformation`（L500 起）校验 DAC→PAI→PAA 链、认证声明（CD）签名与固件/设备信息
  - `src/protocols/secure_channel/PASESession.cpp`：PASE 会话（SPAKE2+）参数协商、凭证验证与密钥派生（`WaitForPairing`、`Pair`、`DeriveSecureSession` 等）
- 说明：Matter 的 NOC 操作链与设备证明链是两条不同信任链；`DefaultDeviceAttestationVerifier.cpp` 包含公开的测试/官方 CD 签发公钥常量（仅用于验证，不是私钥），本批未使用它们签发任何证书。

### HAP-NodeJS（HomeKit Accessory Protocol 配件侧实现）

- 仓库：<https://github.com/homebridge/HAP-NodeJS>
- 分支与提交：`master`，提交 `2bfda69e09697e643abca8106a663ce7a8e91dfb`；提交时间：`2026-12-19T08:55:02-06:00`；`package.json` 版本 `2.4.0`
- 许可：Apache License 2.0（根目录 `LICENSE`）。**独立归档，不并入自写 MIT 内容**。
- 归档文件（4 个源文件 + `LICENSE`）：
  - `HAP-NodeJS/LICENSE`
  - `src/lib/HAPServer.ts`：`/pair-setup`（L545 起，`handlePairSetupM1`/`M3`/`M5`）与 `/pair-verify`（L770 起，`handlePairVerifyM1`/`M3`）路由；包含 HKDF-SHA512 标签、ChaCha20-Poly1305 加解密与 Ed25519 验签
  - `src/lib/util/srp.ts`：配件侧 SRP-6a 服务端实现（`SRPServer`，SHA-512，L29 起）
  - `src/lib/util/hapCrypto.ts`：Curve25519 密钥与共享密钥、Ed25519 签名/验签（L99-131）、HKDF（L140-141）、ChaCha20-Poly1305（L175 起）
  - `src/lib/util/tlv.ts`：HAP TLV8 编码/解码，供配对消息与加密子载荷使用

## 文件与校验

全部归档文件见 `SHA256SUMS.txt`，共 13 个文件，格式为 64 位小写 SHA-256、两个空格、相对本目录路径（UTF-8，LF 换行）。在本目录可用 PowerShell 复核：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  $actual = (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower()
  "{0}  {1}" -f ($(if ($hash -eq $actual) { 'OK  ' } else { 'FAIL' })), $path
}
```

## 适用条件与缺口

- 仅用于分析自有或已获授权的 Matter/HomeKit 测试设备与隔离实验网段；不得对第三方设备发起配对、证书签发、冒充或重放。
- 上游未归档苹果 HAP 官方规范 PDF；HAP 流程细节以 HAP-NodeJS 源码（Apache-2.0）为依据，固件版本差异与 HAP 规范版本号需在写卡时核对。任务所称“HAP v2”按“HAP 配对协议版本 2”理解并在此说明，避免与 HAP-NodeJS 包版本 `2.4.0` 混淆。
- Matter 设备证明的 PAA 信任库、CD 吊销检查与具体厂商 DAC/PAI 证书不在本目录；`DefaultDACVerifier` 的测试信任锚仅作源码阅读，不代表生产信任配置。
- 未运行 Matter 控制器或 HAP 配件，PASE/CASE 与 Pair-Setup/Pair-Verify 线上报文、mDNS 服务名与超时行为未做动态验证。
