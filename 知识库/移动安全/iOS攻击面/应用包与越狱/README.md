# iOS 应用包（IPA）、越狱、ATS 与 dylib 注入（R-AUDIT-45）

对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 第 119 行，覆盖 IPA 结构与签名、越狱环境与检测、App Transport Security（ATS）与证书固定、dylib 注入限制、Keychain 访问边界及 OWASP MASVS 对照。上游原文归档见 [上游原文/README.md](上游原文/README.md)，逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

证据状态：**文档核对**。对照 OWASP MASVS 与 MASTG 固定提交的文档、知识条目和控制条款核对 IPA 结构、代码签名、ATS/证书固定、Keychain 与越狱机制；未在真机/越狱设备运行应用、未做 dylib 注入、未运行任何检测或绕过脚本。所有示例只在授权隔离设备或模拟器上验证，不针对第三方应用执行注入或绕过。

## 1. 机制与材料拆解

### 1.1 IPA 结构与代码签名

- **IPA 结构**：[0x06a-Platform-Overview.md](上游原文/mastg/Document/0x06a-Platform-Overview.md) 第 119–139 行说明 `iOS apps are distributed in IPA (iOS App Store Package) archives. The IPA file is a ZIP-compressed archive that contains all the code and resources required to execute the app.` 顶层包含 `/Payload/`、`/Payload/Application.app`、`/iTunesArtwork`、`/iTunesMetadata.plist`、`/WatchKitSupport/WK` 等；`.app` 内含主可执行文件（如 `MyApp`）、`Info.plist`、图标、启动图、nib/storyboard、`Settings.bundle` 与 `language.lproj` 本地化资源。`Info.plist` 承载 bundle id、版本号、显示名与 ATS/权限声明，是静态核对核心。
- **签名三要素**：[0x06a-Platform-Overview.md](上游原文/mastg/Document/0x06a-Platform-Overview.md) 第 61–65 行引用 Apple Code Signing Guide，指出签名由 `A seal`（各部件校验和）、`A digital signature`（签名者对 seal 的数字签名）与 `Code requirements`（验证规则）组成。
- **现代签名与嵌套代码**：[MASTG-KNOW-0058.md](上游原文/mastg/knowledge/ios/MASVS-CODE/MASTG-KNOW-0058.md) 第 11–30 行指出应用可执行文件带有嵌入式签名，`CodeDirectory` 覆盖可执行代码页与元数据；app bundle 的资源在 `_CodeSignature/CodeResources` 中封存，frameworks、动态库与 app extensions 作为嵌套代码单独签名。加载任何二进制（启动时或运行期 `dlopen()`）前，iOS 验证签名有效性与 Team ID：`dynamic libraries loaded by a process must either be Apple-signed platform libraries or have the same Team ID as the main executable.` 动态库复制到容器后在运行时加载会失败，典型错误为 `dlopen failed: ... code signing blocked mmap() of '<path>'`。

### 1.2 越狱环境与检测

- **越狱定义与限制**：[0x06b-iOS-Security-Testing.md](上游原文/mastg/Document/0x06b-iOS-Security-Testing.md) 第 88–90 行说明 iOS bootloader 只启动 Apple 签名镜像、无法刷入自定义 ROM；越狱目的是关闭 iOS 保护（尤其是代码签名）以运行未签名代码。常见收益包括 root 文件系统访问、运行未签名分析工具、无限制调试与访问 Objective-C/Swift 运行时。
- **越狱类型**：同文件第 107–115 行区分 tethered、semi-tethered、semi-untethered、untethered 四类，差别在重启后是否保留越狱环境、是否需连接电脑或重新触发越狱应用；第 117–129 行说明 iOS 降级受 SHSH blob 签名窗口限制、公开越狱工具依赖目标 iOS 版本，测试前应核对版本与工具来源。
- **越狱检测定位**：MASVS `RESILIENCE-1` 要求 `The app validates the integrity of the platform.`（[MASVS-RESILIENCE-1.md](上游原文/owasp-masvs/controls/MASVS-RESILIENCE-1.md)）。MASTG 将越狱检测归入抗逆向纵深措施：检测文件/目录痕迹、沙箱外写入尝试或协议处理器（如 `cydia://`），但依赖动态插桩或二进制修改可绕过；MASVS 也明确无这些措施本身不构成漏洞（[11-MASVS-RESILIENCE.md](上游原文/owasp-masvs/Document/11-MASVS-RESILIENCE.md)）。本文只描述被测应用的检测点与服务端风险判断依据，不提供绕过步骤。

### 1.3 ATS 配置与证书固定

- **ATS 适用范围**：[MASTG-KNOW-0071.md](上游原文/mastg/knowledge/ios/MASVS-NETWORK/MASTG-KNOW-0071.md) 第 7–33 行说明 iOS 9 起 ATS 对 URL Loading System（典型为 `URLSession`）连接执行系统检查：默认服务器信任评估核对证书未过期、DNS 名匹配、数字签名可追溯到系统信任库；最低要求包括 TLS 1.2 及以上、AES-128/256、RSA ≥2048 或 ECC ≥256、SHA-256 及以上指纹、ECDHE 前向保密。
- **ATS 不适用场景**：同文件第 35–44 行列出：仅作用于 URL Loading System，不适用于 BSD Sockets 等低层 API；对 IP 地址、非限定主机名与 `.local` 域名不提供 ATS 保护；以及通过 `Info.plist` 例外关闭部分 ATS。
- **ATS 例外键**：同文件第 53–102 行给出 `NSAppTransportSecurity` 结构：全局键 `NSAllowsArbitraryLoads`、`NSAllowsArbitraryLoadsForMedia`、`NSAllowsArbitraryLoadsInWebContent`、`NSAllowsLocalNetworking`，以及 `NSExceptionDomains` 下的 `NSIncludesSubdomains`、`NSExceptionAllowsInsecureHTTPLoads`、`NSExceptionMinimumTLSVersion`、`NSExceptionRequiresForwardSecrecy` 等；旧 `NSTemporaryException...` 已弃用但可能仍生效。同文件第 106 行说明代码中的 `tlsMinimumSupportedProtocolVersion` 与 ATS 分别评估，不能单靠代码覆盖 ATS 阻断。
- **运行时核对**：同文件第 146–152 行说明 `nscurl` 在 macOS 上模拟 ATS 策略排列，但静态只能看到例外配置，真实协商 TLS 版本需对授权测试端点验证；macOS Tahoe 26 后 TLS 1.0/1.1 默认失败，旧例外测试需用真实 iOS 设备。
- **证书固定与手动信任**：[MASTG-KNOW-0072.md](上游原文/mastg/knowledge/ios/MASVS-NETWORK/MASTG-KNOW-0072.md) 第 16–40 行说明只要实现 `URLAuthenticationChallenge` 委托（如 `urlSession(_:didReceive:completionHandler:)`），应用就接管了部分服务器信任评估，即使最终调用 `SecTrustEvaluateWithError` 也需人工审查；证书固定可通过修改校验逻辑、替换 bundle 内证书或改 `Info.plist` 的 `NSPinnedDomains` 绕过，但会破坏代码签名需重签。第 42–73 行给出 `NSPinnedDomains` 的 `NSPinnedCAIdentities`/`NSPinnedLeafIdentities` 与 `SPKI-SHA256-BASE64` 结构，指出 pinning 只适用于 URL Loading System，不适用于 `Network`/`CFNetwork`/BSD socket；第 75–114 行说明手动 trust evaluation、WebView 仅覆盖顶层导航、原生代码与 Flutter/React Native 等跨平台框架可能绕过 ATS 的边界。

### 1.4 dylib 注入与 Keychain 访问

- **dylib 注入的系统限制**：由 [MASTG-KNOW-0058.md](上游原文/mastg/knowledge/ios/MASVS-CODE/MASTG-KNOW-0058.md) 的签名与 Team ID 校验可见，非越狱 App Store 应用运行期引入的新原生库若不在安装时 bundle 内并签名，会在 `dlopen()`/mmap 阶段被 AMFI/代码签名拦截；越狱设备通过关闭代码签名并配合注入框架（如 Frida/MobileSubstrate 语义）改变这一前提，属于抗逆向与完整性检测场景（MASVS-RESILIENCE-2 防篡改，见 [MASVS-RESILIENCE-2.md](上游原文/owasp-masvs/controls/MASVS-RESILIENCE-2.md)）。本文不提供注入命令、脚本或目标应用步骤。
- **Keychain 访问**：[MASTG-KNOW-0057.md](上游原文/mastg/knowledge/ios/MASVS-AUTH/MASTG-KNOW-0057.md) 第 7–14 行说明 Keychain 用于保存认证令牌/秘密，可用 `SecAccessControl`（如 `kSecAttrAccessibleWhenPasscodeSetThisDeviceOnly` 与 `biometryCurrentSet`）要求生物识别/口令；与 macOS/Android 不同，iOS 的 Keychain 项没有「时间性」可访问性：若没有额外安全检查（`kSecAccessControlUserPresence` 等），设备解锁后密钥即可访问。第 16–72 行示例展示 `SecAccessControlCreateWithFlags`、`SecItemAdd` 与 `SecItemCopyMatching` 的失败/成功分支；核对重点是 `kSecAttrAccessible*`、`kSecAttrAccessControl`（二者互斥）、访问组与 App Extension 共享边界（具体 entitlement 写卡时核对）。

### 1.5 MASVS 对照

| MASVS 条款 | 本专题对应要点 | 来源 |
| --- | --- | --- |
| `MASVS-NETWORK-1` | 全部网络流量符合 TLS/ATS 最佳实践，不使用宽泛 ATS 例外 | [MASVS-NETWORK-1.md](上游原文/owasp-masvs/controls/MASVS-NETWORK-1.md)、[OWASP_MASVS.yaml](上游原文/owasp-masvs/OWASP_MASVS.yaml) |
| `MASVS-NETWORK-2` | 对开发者控制的远端端点执行身份固定（证书/公钥 pinning） | [MASVS-NETWORK-2.md](上游原文/owasp-masvs/controls/MASVS-NETWORK-2.md)、[MASTG-KNOW-0072.md](上游原文/mastg/knowledge/ios/MASVS-NETWORK/MASTG-KNOW-0072.md) |
| `MASVS-RESILIENCE-1` | 校验平台完整性，检测越狱/被篡改环境 | [MASVS-RESILIENCE-1.md](上游原文/owasp-masvs/controls/MASVS-RESILIENCE-1.md)、[0x06b-iOS-Security-Testing.md](上游原文/mastg/Document/0x06b-iOS-Security-Testing.md) |
| `MASVS-RESILIENCE-2` | 防篡改机制，保护签名与代码完整性 | [MASVS-RESILIENCE-2.md](上游原文/owasp-masvs/controls/MASVS-RESILIENCE-2.md)、[MASTG-KNOW-0058.md](上游原文/mastg/knowledge/ios/MASVS-CODE/MASTG-KNOW-0058.md) |
| `MASVS-STORAGE-1`、`MASVS-AUTH-2` | 敏感数据安全存储与本地认证 | [OWASP_MASVS.yaml](上游原文/owasp-masvs/OWASP_MASVS.yaml)、[MASTG-KNOW-0057.md](上游原文/mastg/knowledge/ios/MASVS-AUTH/MASTG-KNOW-0057.md) |
| `MASVS-CODE-2` 等 | 强制更新、平台安全特性启用等整体基线 | [OWASP_MASVS.yaml](上游原文/owasp-masvs/OWASP_MASVS.yaml) |

### 1.6 证据状态与失败分支

- `codesign -dvvv` 可输出 `Authority`、`TeamIdentifier`、`CodeDirectory`、`Sealed Resources`；输出成功不等于签名有效，需核对签名链是否为 Apple 发行证书、Team ID 与主程序/嵌套 framework 是否一致。
- FairPlay 加密的 App Store 二进制在未解密状态下无法完整反汇编；解密需在授权测试设备上进行，本库不归档解密工具或步骤。
- 模拟器二进制编译为 macOS 架构，真机 App 不能直接在模拟器运行（`0x06b` 第 71–75 行）；测试环境差异需在报告中注明，不能用模拟器结果替代真机越狱/ATS 结论。
- `dlopen` 失败需区分签名拦截（`code signing blocked mmap()`）、架构不匹配、路径不存在与依赖缺失；只有签名/Team ID 类错误才指向动态加载边界。
- ATS 静态配置与运行期协商可能不一致：`nscurl` 仅在 macOS 模拟策略，且 macOS Tahoe 26 后 TLS 1.0/1.1 默认失败；旧协议例外需用真实 iOS 设备核对。
- Keychain 查询失败常见状态包括条目不存在、用户取消/认证失败、设备锁定或访问组不匹配；不能把失败直接等同于「未存储」，应核对错误码与重试流程。
- 未做真机/越狱实验前，所有检测结论只标 `文档核对`；若后续在隔离设备实测，需分别记录设备型号、iOS 版本、是否越狱与测试应用版本。

## 2. 检测观测与核对清单

| 信号 | 数据/日志/文件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| IPA 静态结构异常或未签名/重签 | `Payload/*.app/Info.plist`、`_CodeSignature/CodeResources`、`embedded.mobileprovision`、Mach-O 签名与 Team ID；`codesign -dvvv` 输出 | 开发/企业分发、TestFlight、内部测试重签为合法场景；需按分发渠道基线判断 | 写卡时核对（移动端 ATT&CK） |
| ATS 宽松配置 | `NSAppTransportSecurity` 下 `NSAllowsArbitraryLoads`、`NSAllowsArbitraryLoadsInWebContent`、`NSAllowsLocalNetworking`、`NSExceptionDomains` 各键 | 本地测试域名、媒体加载与 WebView 例外可能合理；需核对用途与审核说明 | 写卡时核对 |
| 证书固定/信任校验异常 | ATS pinning `NSPinnedDomains`、自定义 `URLSessionDelegate` 挑战处理、连接测试端点时的 TLS 握手/固定失败日志 | CDN 证书轮换、测试环境自签证书、企业代理会造成失败；区分配置错误与绕过 | 写卡时核对 |
| 越狱环境或完整性检测触发 | 设备上越狱文件/目录、沙箱外写入能力、`cydia://` 等协议处理器；应用自检日志与服务端上报状态 | 研究设备、越狱测试机、MDM 管理设备、企业侧载环境会命中；不能单凭一个文件判断 | 写卡时核对 |
| 动态库加载被拒或注入迹象 | 系统/应用日志中的 `dlopen failed`、`code signing blocked mmap()`、异常加载路径、调试器或插桩框架进程/端口 | 开发调试、企业内部分发框架、App Extension 正常加载会产生相似日志 | 写卡时核对 |
| Keychain 访问控制过弱 | `SecItemAdd`/`SecItemCopyMatching` 的 `kSecAttrAccessControl`、`kSecAttrAccessible*`、`kSecAttrAccessGroup` 与返回状态 | 应用卸载重装、设备无锁屏、备份迁移会改变可访问性；需结合威胁模型判断 | 写卡时核对（移动端 ATT&CK） |

核对清单（隔离设备/模拟器，自备测试应用与测试端点）：

- [ ] 解包自有测试 IPA，核对 `Info.plist`、签名、`CodeResources`、嵌套 framework 与 ATS 例外；不复制或分发真实第三方应用 IPA。
- [ ] 对比未越狱与授权越狱测试机的行为，记录越狱检测是本地拒绝、崩溃、上报服务端还是静默降级；不执行绕过步骤。
- [ ] 对授权测试端点核对 ATS/固定策略：TLS 版本、证书链、`NSPinnedDomains` 与手动校验分支，确认 `Network`/`CFNetwork`/WebView/跨平台框架是否绕过 ATS。
- [ ] 核对 Keychain 项的访问控制属性、访问组与 App Extension 共享范围，确认失败分支不会回退到明文存储或宽松可访问性。
- [ ] 检测信号先在测试环境确认日志字段与保留范围，再决定是否落成规则；未实测前只标 `文档核对`。

## 3. 来源与许可

- 上游仓库与固定提交（取得时间均为 2026-12-24）：
  - `OWASP/owasp-masvs`，<https://github.com/OWASP/owasp-masvs>，提交 `d582eb11914de7b0fd8d6e86a82fe71689c40c74`，许可 CC-BY-SA-4.0（[上游原文/owasp-masvs/License.md](上游原文/owasp-masvs/License.md)）；库内 [上游原文/owasp-masvs/](上游原文/owasp-masvs/) 含 OWASP_MASVS.yaml 与 5 个控制/文档文件。
  - `OWASP/mastg`，<https://github.com/OWASP/mastg>，提交 `eecafaded7676668c97a999b657908ffa3a95836`，许可 CC-BY-SA-4.0（[上游原文/mastg/License.md](上游原文/mastg/License.md)）；库内 [上游原文/mastg/](上游原文/mastg/) 含 iOS 平台概览、测试指南与 4 个知识条目。
- 许可边界：两个上游项目均为 CC-BY-SA-4.0 非 MIT 许可，**独立归档，不并入自写 MIT 内容**；原文许可与署名随目录保留。本文中文补写为项目原创、采用 MIT 许可。
- 适用条件：仅用于授权移动应用评估、自备测试应用与隔离设备/模拟器；不提供越狱工具获取、重签分发、dylib 注入或检测绕过步骤；未在真实 iOS 设备运行任何工具。
- 证据状态：**文档核对**。
- 相邻资料：现有 iOS 权限文章见 [iOS/README.md](../../iOS/README.md)，本项目总入口见 [RED-HANDOFF.md](../../../../RED-HANDOFF.md)。
