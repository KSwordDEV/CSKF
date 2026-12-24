# 证书固定配置代码卡：上游原文清单

本目录归档 [证书固定配置.md](../证书固定配置.md) 引用的移动端证书固定上游源码、官方文档与 RFC 原文。除说明中注明的摘录格式外，复制文件未修改正文；逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。取得时间均为 **2026-12-24**。

## 1. OkHttp 4.12.0（`okhttp/`）

- 来源项目：`square/okhttp`，`https://github.com/square/okhttp`。
- 固定版本：tag `parent-4.12.0`（`git clone --branch parent-4.12.0 --depth 1`），peeled commit `4984568367caaf359b82c452bd28b5e192824d1c`。
- 许可：Apache License 2.0（[okhttp/LICENSE.txt](okhttp/LICENSE.txt)）。非 MIT，**独立归档，不并入自写 MIT 内容**。

文件说明：

| 库内文件 | 上游相对路径 | 内容要点 |
| --- | --- | --- |
| [okhttp/okhttp/src/main/kotlin/okhttp3/CertificatePinner.kt](okhttp/okhttp/src/main/kotlin/okhttp3/CertificatePinner.kt) | `okhttp/src/main/kotlin/okhttp3/CertificatePinner.kt` | `CertificatePinner.check` 时机与 `SSLPeerUnverifiedException` 消息构造（第 141–200 行）、`findMatchingPins`（第 216 行）、`Pin` 类前缀与通配模式校验（第 243–304 行） |
| [okhttp/okhttp/src/test/java/okhttp3/CertificatePinnerKotlinTest.kt](okhttp/okhttp/src/test/java/okhttp3/CertificatePinnerKotlinTest.kt) | `okhttp/src/test/java/okhttp3/CertificatePinnerKotlinTest.kt` | 上游单元测试中的固定匹配、通配与异常断言用例 |
| [okhttp/LICENSE.txt](okhttp/LICENSE.txt) | `LICENSE.txt` | Apache-2.0 许可证原文 |

## 2. TrustKit（`TrustKit/`）

- 来源项目：`datatheorem/TrustKit`，`https://github.com/datatheorem/TrustKit`。
- 固定版本：commit `f0c2612a6a8c06d2be1e3488dd9ad4f75da17d24`（默认分支 `git clone --depth 1` 浅克隆）。
- 许可：MIT License（[TrustKit/LICENSE](TrustKit/LICENSE)）。该许可证与项目自写内容相容，但上游文件仍按只读原件独立归档保留版权声明。

文件说明：

| 库内文件 | 上游相对路径 | 内容要点 |
| --- | --- | --- |
| [TrustKit/TrustKit/TSKPinningValidator.m](TrustKit/TrustKit/TSKPinningValidator.m) | `TrustKit/TSKPinningValidator.m` | `evaluateTrust:forHostname:`（第 70 行起）、调用 `verifyPublicKeyPin`（第 102 行）与固定结果通知（第 138–141 行） |
| [TrustKit/TrustKit/Pinning/ssl_pin_verifier.m](TrustKit/TrustKit/Pinning/ssl_pin_verifier.m) | `TrustKit/Pinning/ssl_pin_verifier.m` | `verifyPublicKeyPin`（第 20 行起）：系统证书链评估、SPKI 哈希比对及 `TSKTrustEvaluationFailedNoMatchingPin`（第 129 行）等结果分支 |
| [TrustKit/TrustKit/public/TrustKit/TSKTrustKitConfig.h](TrustKit/TrustKit/public/TrustKit/TSKTrustKitConfig.h) | `TrustKit/public/TrustKit/TSKTrustKitConfig.h` | 全部 `kTSK*` 配置键及默认值注释：`kTSKEnforcePinning`（第 101–106 行）、`kTSKIncludeSubdomains`（第 109–112 行）、`kTSKReportUris`（第 124–155 行）、`kTSKDisableDefaultReportUri`（第 158–168 行）、`kTSKExpirationDate`（第 169–178 行，字符串 `yyyy-MM-dd`） |
| [TrustKit/TrustKitDemo/TrustKitDemo-Swift/AppDelegate.swift](TrustKit/TrustKitDemo/TrustKitDemo-Swift/AppDelegate.swift) | `TrustKitDemo/TrustKitDemo-Swift/AppDelegate.swift` | Swift 侧 `TrustKit.initSharedInstance(withConfiguration:)` 初始化示例（第 46 行） |
| [TrustKit/TrustKitDemo/TrustKitDemo-Swift/DTViewController.swift](TrustKit/TrustKitDemo/TrustKitDemo-Swift/DTViewController.swift) | `TrustKitDemo/TrustKitDemo-Swift/DTViewController.swift` | `TrustKit.sharedInstance().pinningValidator.handle(challenge, completionHandler:)` 显式处理 URLSession 认证挑战示例（第 58 行） |
| [TrustKit/LICENSE](TrustKit/LICENSE) | `LICENSE` | MIT 许可证原文 |

## 3. Android 官方网络安全配置文档（`android/`）

- 原始 URL：`https://developer.android.com/privacy-and-security/security-config`（抓取时最终页面为 Android 网络安全配置开发者文档，`security-config` 原样保存为 HTML）。
- 库内文件：[android/network-security-config.html](android/network-security-config.html)。
- 固定版本：网页文档无 git commit，以取得日期 **2026-12-24** 与文件 SHA-256 固定。
- 许可：Google Android 开发者文档（页面版权与使用条款归 Google，通常适用 CC BY 4.0 及 Android 文档许可条款；未修改原文）。非 MIT，**独立归档，不并入自写 MIT 内容**。
- 引用要点：`<pin-set expiration="yyyy-MM-dd">` 过期后禁用 pinning、不设则永久有效；过期机制可能被攻击者改日期绕过；`<pin digest="SHA-256">` 内容为 Base64 编码的 X.509 SPKI 摘要且当前仅支持 `SHA-256`；`debug-overrides` 中 user CA 默认开关说明。

## 4. RFC 7469 HPKP（`rfc/`）

- 文件：
  - [rfc/rfc7469.txt](rfc/rfc7469.txt)（原始 URL `https://www.rfc-editor.org/rfc/rfc7469.txt`）：RFC 7469 *Public Key Pinning Extension for HTTP*（2015-04，Standards Track）。
  - [rfc/rfc-editor-info-7469.html](rfc/rfc-editor-info-7469.html)（原始 URL `https://www.rfc-editor.org/info/rfc7469/`）：RFC Editor 官方状态页，核对截至 2026-12-24 该 RFC 未被其他 RFC Obsoletes。
- 补充核对：IETF datatracker API `https://datatracker.ietf.org/api/v1/doc/document/rfc7469/` 于 2026-12-24 返回 `std_level=/api/v1/name/stdlevelname/ps/`、`obsoleted_by=[]`（未另存 JSON 跟踪文件）。任务清单中的「HPKP 废弃说明」按「IETF 文本未正式废止、实际浏览器生态已废弃移除、移动端应使用 NSC/TrustKit 应用内固定」如实说明，不编造废止 RFC 号。
- 许可：IETF Trust 与作者所有，BCP 78 及 IETF Trust Legal Provisions。非 MIT，**独立归档，不并入自写 MIT 内容**。

## 核验说明

- 所有文件均小于 5 MB，未包含私钥、真实凭据或编译产物。
- [SHA256SUMS.txt](SHA256SUMS.txt) 使用 `<sha256>  <相对上游原文目录路径>`（正斜杠）格式。证据状态：`静态摘录`。
