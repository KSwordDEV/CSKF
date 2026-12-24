# Android 运行时篡改与证书固定绕过检测（B-AUDIT-30）

面向 Android 应用完整性（重打包/签名不一致）、调试与 root/Frida 等运行时篡改遥测、证书固定（pinning）失败与网络异常日志的检测接入点与隐私边界。覆盖离线 APK/构建产物核对、授权测试设备只读线索、应用内检测事件字段、服务端 Play Integrity/Key Attestation 校验与检测规则方向；应用加固与基线见 B-MOB 相关条目。

适用系统与版本：Android 8.0+（API 26+，Play Integrity API 需在 Google Play 分发的应用、设备具备 Play 服务；Key Attestation 需 Android 7.0+/硬件支持）、Android Studio/构建工具 `apksigner` 与 `apkanalyzer`（Android SDK Build-Tools/command-line tools，版本按本机安装核对）、授权测试设备 ADB；分析主机 Linux/macOS/Windows ｜ 权限与前提：离线核对 APK/IPA 与构建配置不连接设备；ADB 只读检查仅限已授权、已开启 USB 调试的测试设备/实验终端，需用户确认授权与数据保留；Play Integrity/Key Attestation 的服务端校验需要应用后端与 Google API 凭据（由后端持有，不下发客户端）；本卡不修改 APK、不注入/安装 Frida、不重打包、不绕过 pinning 对生产应用发起测试 ｜ 完整命令：见下节，覆盖 `apksigner`/`apkanalyzer` 离线签名与 manifest/安全配置核对、授权设备只读属性/包/进程/端口线索、应用日志与网络日志字段、服务端判定字段样例 ｜ 预期输出或字段样例：`apksigner verify` 的签名方案与证书 SHA-256；`android:debuggable="false"`；`ro.boot.verifiedbootstate=green`/`ro.boot.flash.locked=1`；`network_security_config` 中 `pin-set`/`certificates src="system"`；`logcat` 中应用事件 `pinning_result=fail`、`tamper_signal=root|hook|debugger`；Play Integrity `deviceIntegrity.deviceRecognitionVerdict=["MEETS_DEVICE_INTEGRITY"]`、`appIntegrity.appRecognitionVerdict=PLAY_RECOGNIZED` ｜ 失败或空结果判据：`apksigner` 未找到需安装 Build-Tools；`getprop` 为空可能是属性名随版本/厂商变化；`ss`/`ps` 权限不足看不到其他进程；`logcat` 缓冲区已轮转或应用发布禁用日志，需服务端遥测补充；Play Integrity/Key Attestation 返回错误（`NETWORK_ERROR`、`INVALID_PACKAGE_NAME`、`API_NOT_AVAILABLE`）不能当作设备可信或不可信，需按错误码区分并重试/降级合规策略；证书 pin 失败也可能因证书合法轮换或用户网络代理导致，不能单凭失败定性 ｜ 对应事件与日志字段：应用遥测事件 `event_type`、`apk_signing_cert_sha256`、`device_integrity_verdict`、`root_indicators[]`、`hook_indicators[]`、`debuggable`、`pinning_result`、`peer_host`、`error_code`、`recorded_at`；服务端 Play Integrity 判定字段、Key Attestation 授权证书扩展字段（`attestationSecurityLevel`、`verifiedBootState`、`deviceLocked`、`osVersion` 等）；设备只读属性 `ro.boot.verifiedbootstate`、`ro.boot.flash.locked`、`ro.debuggable`、`ro.secure`；网络侧 TLS 握手失败/证书错误与代理/VPN 状态；日志路径占位符 `<LOG_PATH>`、`<PCAP_FILE>` ｜ 来源与许可：Android Developers（Play Integrity API、Key Attestation、Network Security Configuration、APK Signature Scheme、ADB/`logcat`、`apksigner`、`apkanalyzer`）、OWASP MASVS/MASVS-RESILIENCE 与 MASTG（按其许可引用，不复制原文）、Google 支持文档、MITRE ATT&CK Mobile 相关项（写卡时核对）；库内自写 MIT；取得 2026-12-24；仅用于授权应用、测试设备与隔离实验环境 ｜ 证据状态：文档核对

## 适用系统与版本

- 签名与打包：Android 7.0+ 要求 APK Signature Scheme v2+，Android 9+ 支持 v3（密钥轮换），Android 11+ 支持 v4（`.idsig` 文件，用于增量安装/校验）。`apksigner verify --verbose --print-certs` 输出签名方案、证书 DN、SHA-256 与校验结果；`apkanalyzer manifest print`/`apk summary` 读取二进制 manifest 与包信息。重打包常伴随签名证书变化、版本号/包名伪装、`android:debuggable="true"`、多入口或注入额外组件。
- 构建与安全配置：`AndroidManifest.xml` 中 `android:debuggable`、`android:allowBackup`、`android:usesCleartextTraffic`、`networkSecurityConfig` 与 `android:exported` 需与发布基线核对；Network Security Configuration（`res/xml/network_security_config.xml` 或 manifest 指向的 XML）定义 `<domain-config><pin-set>`（`<pin digest="SHA-256">` 与 `expiration`）和 `<trust-anchors>`（`system`/`user`/`<certificates src="@raw/..."/>`）。发布版本应仅信任系统 CA 或固定 pin，禁止 `debug-overrides` 在生产放宽。
- 运行时完整性：Google Play Integrity API 在服务端返回 `requestDetails`、`appIntegrity`（`appRecognitionVerdict`：`PLAY_RECOGNIZED`/`UNRECOGNIZED_VERSION`/`UNEVALUATED`；`packageName`、`certificateSha256Digest`、`versionCode`）、`deviceIntegrity`（`deviceRecognitionVerdict`：`MEETS_DEVICE_INTEGRITY`/`MEETS_BASIC_INTEGRITY`/`MEETS_STRONG_INTEGRITY`/`MEETS_VIRTUAL_INTEGRITY` 等）、`accountDetails`；必须由后端向 Google 验证 token，不能只在客户端判断。签名/设备完整性判定与设备是否通过 CTS、是否 root、是否模拟器相关，但不同 Android 版本与设备支持不同，需按官方文档核对字段。
- Key Attestation：应用生成硬件支持的 RSA/EC 密钥（`KeyGenParameterSpec.Builder(...).setAttestationChallenge(...)` 或 `setAttestationChallenge` API），证书链中携带 Android Key Attestation 扩展（ASN.1 结构，含 `attestationVersion`、`attestationSecurityLevel`（Software/TrustedEnvironment/StrongBox）、`keymasterVersion`、`keymasterSecurityLevel`、`verifiedBootState`（Verified/SelfSigned/Unverified/Green/Yellow/Orange/Red 等枚举）、`deviceLocked`、`verifiedBootHash`、`osVersion` 等，具体字段随 Android/Keymaster 版本略有差异）；服务端需校验证书链到 Google 根、challenge 匹配、包名/签名摘要与应用一致。
- root/Frida 等动态环境：常见线索包括 root 管理应用/残留（`su` 可执行文件、Magisk/KernelSU/APatch 管理包、修改的 `ro.boot`/`ro.debuggable` 属性）、hook 框架（Frida `frida-server`/`frida-agent`/`gum-js-loop`、端口 27042 默认监听、Xposed/LSPosed/Substrate、`/data/local/tmp` 可疑二进制、进程 maps 中注入库）、调试器（`adb`、`jdwp`、`debuggerd`）、模拟器/虚拟化特征（属性、硬件、传感器）；具体检测点与误报需结合设备基线与隐私要求。Android 系统对应用沙箱的隔离仍有效，但 root/自定义内核可能破坏完整性假设。

## 权限与前提

- 离线 APK 核对在分析主机进行，不安装到生产用户设备；分析原始 APK/IPA 与签名材料需授权，不导出私钥；`apksigner`/`apkanalyzer` 来自受信任 Android SDK，路径加入 `PATH` 或使用 `<SDK_PATH>/build-tools/<VERSION>/`。
- 测试设备只读检查：仅对归属组织、已授权且可擦除的实验设备执行 ADB 命令；先记录设备序列号哈希、系统版本、采集时间与操作者；不安装/卸载应用、不修改系统分区、不推送 Frida/root 工具、不清除数据；原始输出与截图留在 `work/` 或授权证据存储。
- 应用内遥测接入需遵循最小必要与告知同意：仅采集完整性与安全事件、必要设备/应用元数据（版本、签名摘要、包名、完整性判定），设备标识使用不可逆哈希/应用实例 ID，不采集 IMEI/MAC/通讯录/短信/定位/账号明文；遥测上传使用 TLS（建议证书固定或 mTLS）并设置保留期、访问控制与跨境/合规评估。避免在日志中记录用户输入、令牌、Cookie 或个人身份信息。
- 本卡不提供绕过检测或规避 pinning 的操作步骤；仅说明检测接入点、被动观测与规则方向。证书固定绕过验证只在自有实验应用与隔离网络进行，记录变更、抓包、日志与恢复步骤。
- 占位符：`<APK_FILE>`、`<PACKAGE>`、`<TAG>`、`<APK_SHA256>`、`<CERT_SHA256>`、`<APP_VERSION>`、`<PID>`、`<DEVICE_SERIAL_HASH>`、`<LOG_PATH>`、`<PCAP_FILE>`、`<TIMESTAMP>`、`<NONCE>`。

## 完整命令

### 离线 APK 签名、manifest 与网络安全配置核对（只读）

```bash
# 1) 计算 APK 哈希并核对签名方案与签名证书
sha256sum <APK_FILE>
apksigner verify --verbose --print-certs <APK_FILE>

# 2) 包名、版本、debuggable 与 manifest 关键属性（apkanalyzer 路径按本机 SDK 版本核对）
apkanalyzer apk summary <APK_FILE>
apkanalyzer manifest print <APK_FILE> | grep -Ei 'package=|versionCode|versionName|debuggable|usesCleartextTraffic|networkSecurityConfig|exported|allowBackup'

# 3) 解出网络安全配置（路径以 manifest 中 networkSecurityConfig 指向为准）
unzip -p <APK_FILE> res/xml/network_security_config.xml | head -120
# 二进制 XML 可直接用 aapt2 dump xmltree（路径与语法随 Build-Tools 版本核对）
aapt2 dump xmltree <APK_FILE> --file res/xml/network_security_config.xml 2>/dev/null | head -120

# 4) 核对应用内原生库/附加 dex 与签名基线是否一致（只列清单，不执行）
unzip -l <APK_FILE> | grep -Ei '\.(so|dex)$|META-INF/|assets/'
```

参数说明：`apksigner verify --verbose --print-certs` 输出各签名方案结果与证书 SHA-256（与发布基线 `<CERT_SHA256>` 比对）；`apkanalyzer manifest print` 输出合并后的明文 manifest；`aapt2 dump xmltree` 将二进制 XML 展开，字段名随 Build-Tools 版本略有差异；不要在生产设备上安装或运行不信任 APK。

### 授权测试设备：只读完整性/动态环境线索（ADB，仅授权设备）

```bash
# 1) 设备与系统属性（只读；属性名随厂商/版本变化）
adb devices -l
adb shell getprop ro.build.version.release
adb shell getprop ro.build.version.sdk
adb shell getprop ro.boot.verifiedbootstate
adb shell getprop ro.boot.flash.locked
adb shell getprop ro.debuggable
adb shell getprop ro.secure
adb shell getprop ro.adb.secure
adb shell getprop sys.oem_unlock_allowed
adb shell getprop ro.build.type

# 2) 应用安装来源、签名与版本（只读 dumpsys；不导出用户数据）
adb shell dumpsys package <PACKAGE> | grep -Ei 'versionName|versionCode|firstInstallTime|lastUpdateTime|signatures|pkgFlags|DEBUGGABLE|INSTALLER'
adb shell pm list packages -f | grep -i '<PACKAGE>' || true

# 3) root/管理应用与常见注入环境线索（只读枚举；仅授权测试设备）
adb shell pm list packages | grep -Ei 'magisk|kernelsu|apatch|superuser|supersu|topjohnwu|frida|xposed|lsposed' || true
adb shell ls -l /system/bin/su /system/xbin/su /sbin/su 2>/dev/null || true
adb shell ps -A 2>/dev/null | grep -Ei 'frida|gum-js-loop|gum|gdb|gdbserver|xposed|lsposed|substrate|magisk' || true

# 4) Frida 默认端口与进程映射中的注入库线索（需 root 才能看其他进程 maps；权限不足时记录缺口）
adb shell ss -lntp 2>/dev/null | grep -E ':(27042|27043)\b' || true
adb shell cat /proc/<PID>/maps 2>/dev/null | grep -Ei 'frida|gadget|gum-js-loop|libgadget|xposed|substrate|lsposed' || true

# 5) 代理/VPN 与用户 CA 迹象（只读；用户证书目录访问需授权/root）
adb shell settings get global http_proxy
adb shell settings get global global_http_proxy_host
adb shell dumpsys connectivity 2>/dev/null | grep -Ei 'VPN|Proxy|transports' | head -40
adb shell ls /data/misc/user/0/cacerts-added 2>/dev/null | head -20 || true
```

参数说明：`ro.boot.verifiedbootstate=green` 与 `ro.boot.flash.locked=1` 表示已验证启动并锁定 bootloader（厂商实现差异）；`ro.debuggable=1` 或 `ro.build.type=userdebug/eng` 为高风险环境；`pm list packages` 中 root/框架管理应用名可被改名或隐藏，只能作为线索；`ss`/`maps` 读不到其他进程多为权限/Android 版本限制，不代表未注入；`cacerts-added` 非空表示用户安装过 CA，可结合网络配置判断是否会被信任（`network_security_config` 只信任 `system` 时用户 CA 不生效）。

### 应用日志与网络侧观测（授权采集）

```bash
# 1) 导出应用安全事件日志（仅授权设备与时间窗；避免输出用户输入/令牌）
adb logcat -d -v threadtime -s '<TAG>' | tail -200 > <LOG_PATH>/android_security_events.log
adb logcat -d -v threadtime | grep -Ei 'pin|pinning|SSLHandshake|CertificateException|CertPathValidator|cleartext|proxy|tamper|integrity' | tail -200

# 2) 离线 TLS/证书固定失败观测（若在授权网络抓包；不主动中间人生产应用）
tshark -r <PCAP_FILE> -Y 'tls.alert_message || tls.handshake.type == 11' \
  -T fields -e frame.time_epoch -e ip.src -e ip.dst -e tls.handshake.extensions_server_name \
  -e tls.alert_message.level -e tls.alert_message.desc -e tls.handshake.certificate | head -100
```

参数说明：`adb logcat -s <TAG>` 只读取指定应用自定义安全事件 tag；若应用在 release 关闭日志输出或缓冲区已覆盖，需依赖服务端上报遥测；`tls.alert_message.desc` 中 `bad_certificate`/`certificate_unknown`/`unknown_ca` 可与应用侧 `pinning_result` 对照；抓包文件来自预先授权的镜像/测试环境，不在生产网络对用户流量解密。

### 服务端完整性判定字段核对（合成样例与校验要点）

```text
# 应用上报/后端记录的安全事件 JSON（合成占位，不含真实标识）
{
  "event_type": "integrity_check",
  "recorded_at": "<TIMESTAMP>",
  "app_version": "<APP_VERSION>",
  "package_name": "<PACKAGE>",
  "apk_signing_cert_sha256": "<CERT_SHA256>",
  "apk_sha256": "<APK_SHA256>",
  "device_id_hash": "<DEVICE_SERIAL_HASH>",
  "debuggable": false,
  "verified_boot_state": "green",
  "bootloader_locked": true,
  "root_indicators": [],
  "hook_indicators": [],
  "play_integrity": {
    "requestHash": "<NONCE>",
    "appIntegrity": {"appRecognitionVerdict": "PLAY_RECOGNIZED", "versionCode": 123, "certificateSha256Digest": ["<CERT_SHA256>"]},
    "deviceIntegrity": {"deviceRecognitionVerdict": ["MEETS_DEVICE_INTEGRITY"]}
  },
  "pinning_result": "pass",
  "peer_host": "api.example.invalid",
  "error_code": null
}
```

校验要点：`requestHash`/`nonce` 必须由后端生成并与本次会话绑定、一次性使用，防止重放；Play Integrity token 由服务端调用 Google API 解密验证，核对 `packageName`、`certificateSha256Digest`、`versionCode` 与当前应用一致，并检查 `requestHash`/时间戳；Key Attestation 需在服务端校验证书链、challenge、包名/签名摘要、安全级别与 `verifiedBootState`/`deviceLocked`；`pinning_result=fail` 需结合时间、目标主机与证书轮换/网络环境判断，不可单凭客户端上报的 root 标志直接封禁，需分级处置并保护隐私。

## 预期输出或字段样例

```text
# apksigner verify（合成）
Verifies
Verified using v2 scheme (APK Signature Scheme v2): true
Verified using v3 scheme (APK Signature Scheme v3): true
Signer #1 certificate DN: CN=<APP_NAME>, O=<ORG>, C=<COUNTRY>
Signer #1 certificate SHA-256 digest: <CERT_SHA256>

# apkanalyzer manifest print 片段（合成）
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="<PACKAGE>"
  android:versionCode="123" android:versionName="<APP_VERSION>" android:debuggable="false">
  <application android:networkSecurityConfig="@xml/network_security_config" ...>

# network_security_config.xml 片段（合成）
<network-security-config>
  <domain-config cleartextTrafficPermitted="false">
    <domain includeSubdomains="true">api.example.invalid</domain>
    <pin-set expiration="2027-01-01">
      <pin digest="SHA-256"><BASE64_SPKI_PIN_1></pin>
      <pin digest="SHA-256"><BASE64_SPKI_PIN_2></pin>
    </pin-set>
    <trust-anchors>
      <certificates src="system"/>
    </trust-anchors>
  </domain-config>
</network-security-config>

# adb getprop（合成）
[ro.boot.verifiedbootstate]: [green]
[ro.boot.flash.locked]: [1]
[ro.debuggable]: [0]
[ro.secure]: [1]

# 应用安全事件日志（合成）
<TIMESTAMP> <PID> <PID> I <TAG>: integrity_check pinning_result=pass play_integrity_app=PLAY_RECOGNIZED device=MEETS_DEVICE_INTEGRITY root_hits=0
```

判读要点：签名证书 SHA-256 与发布基线不符、出现 v1/v2/v3 校验失败或未预期签名者需优先排查重打包；`debuggable=true` 出现在发布包或生产分发版本属配置错误/调试包泄漏；`appRecognitionVerdict=UNRECOGNIZED_VERSION` 与 `PLAY_RECOGNIZED` 混合说明安装来源异常或版本不匹配（需结合包名与签名摘要）；`deviceRecognitionVerdict` 缺少 `MEETS_DEVICE_INTEGRITY` 需结合 root/模拟器/定制 ROM 检测与人工复核；`root_indicators`/`hook_indicators` 出现 Frida 默认端口、`frida-agent`/`gadget` 映射、Magisk 管理等需结合设备基线与多源证据；同一时间窗内大量设备出现 pinning 失败并伴随未知代理/用户 CA/SNI 异常，可能是中间人/代理环境或证书轮换配置问题；正常证书轮换也会导致旧 pin 批量失败，需以变更记录核对。

## 失败或空结果判据

- `apksigner` 报 `Missing android.util.jar`/命令不存在：Android SDK Build-Tools 未安装或未加入 `PATH`；安装受信任 SDK 后重试，不从未知来源下载签名校验工具。
- `apksigner verify` 报 `DOES NOT VERIFY`：可能确为篡改/重打包、签名方案不完整或 APK 被截断；先核对原始哈希与来源，再与发布基线证书比对；`WARNING: META-INF/... not protected by signature` 需结合文件类型判断可忽略范围。
- `apkanalyzer`/`aapt2` 报解析错误：工具版本与 APK 新特性不匹配、APK 损坏或非 APK 文件；改用匹配的 Build-Tools 版本复核，记录工具版本。
- `unzip -p` 找不到 `network_security_config.xml`：可能使用自定义文件名、仅由库注入或未配置（依赖系统默认）；从 manifest 的 `android:networkSecurityConfig` 定位实际资源 ID，并用 `aapt2 dump xmltree` 展开。
- ADB `error: device unauthorized`/`no devices found`：未授权 USB 调试或连接问题；联系设备持有人完成授权，不使用未授权设备。
- `adb shell` 返回 `Permission denied`/空结果：非 root/系统限制；属性不存在、`ps` 只见本进程、`ss` 无权限等属正常限制，改由 MDM/EDR/设备管理平台或应用内检测补充，不把空结果当作无 root/Frida。
- `logcat` 为空：应用 release 禁用日志、日志缓冲区被清空/轮转或 tag 不匹配；改查服务端遥测与网络侧日志，并保留时间窗。
- Play Integrity/Key Attestation 失败或返回错误码：网络/Play 服务不可用、包名/项目配置错误、token 过期或被篡改；服务端按官方错误码重试/降级，不能将验证失败直接视为设备可信或恶意；需审计后端验证日志中的 `requestHash` 与判定原因。
- 证书 pin 失败日志不一定是攻击：需核对 pin 更新时间、证书轮换、代理/企业 VPN、系统时间（证书有效期判断依赖设备时间）、应用版本；在隔离实验应用验证检测路径与日志完整性，保留原始输出与清理记录。

## 对应事件与日志字段

- 应用遥测事件（自定义/接入点）：`event_type`（`integrity_check`/`pinning_result`/`root_detected`/`hook_detected`/`debugger_detected`/`network_security`）、`recorded_at`、`app_version`、`package_name`、`apk_signing_cert_sha256`、`apk_sha256`、`device_id_hash`、`os_version`、`sdk_int`、`debuggable`、`verified_boot_state`、`bootloader_locked`、`root_indicators[]`、`hook_indicators[]`、`pinning_result`、`pinning_host`、`error_code`、`tls_alert`、`proxy_detected`、`vpn_detected`；日志/采集路径占位符 `<LOG_PATH>`、网络观测 `<PCAP_FILE>`。
- Play Integrity API 服务端响应字段：`requestDetails.requestHash`/`timestampMillis`/`requestPackageName`；`appIntegrity.appRecognitionVerdict`、`packageName`、`certificateSha256Digest[]`、`versionCode`；`deviceIntegrity.deviceRecognitionVerdict[]`；`accountDetails.appLicensingVerdict`（可选）；错误码如 `API_NOT_AVAILABLE`、`APP_NOT_INSTALLED`、`PLAY_STORE_NOT_FOUND`、`NETWORK_ERROR`、`PLAY_SERVICES_NOT_FOUND`、`TOO_MANY_REQUESTS`、`INVALID_PACKAGE_NAME`（以官方错误码文档为准）。
- Key Attestation 证书扩展字段（ASN.1 解析后的可读项）：`attestationVersion`、`attestationSecurityLevel`、`keymasterVersion`、`keymasterSecurityLevel`、`attestationChallenge`、`uniqueId`、`softwareEnforced`/`teeEnforced`（含 `purpose`、`algorithm`、`keySize`、`digest` 等授权项）、`verifiedBootState`、`deviceLocked`、`verifiedBootHash`、`osVersion`（以 Android Key Attestation 文档与具体证书解析结果核对）。
- 设备与系统侧：`getprop` 属性 `ro.boot.verifiedbootstate`、`ro.boot.flash.locked`、`ro.debuggable`、`ro.secure`、`ro.adb.secure`、`ro.build.type`、`sys.oem_unlock_allowed`；`dumpsys package` 的 `versionName`、`versionCode`、`firstInstallTime`、`lastUpdateTime`、`signatures`、`pkgFlags`、`INSTALLER`、`DEBUGGABLE`；`logcat` 中 `TAG` 安全事件、`SSLHandshakeException`/`CertificateException`/`CertPathValidatorException`/`NetworkSecurityConfig` 相关异常（格式随 Android 版本与日志级别不同）；`adb shell ps`/`ss`/`/proc/<PID>/maps` 线索；网络侧 TLS alert 与代理/VPN 状态。
- 平台/MDM/EDR 日志：Android Enterprise/设备管理平台的应用安装与合规事件、设备完整性/证明结果、网络访问日志；如接入 SIEM，统一事件时间 UTC，保留原始 payload 哈希与设备标识哈希，避免存储完整个人数据。

## 检测规则方向与误报基线

- 规则方向：签名证书 SHA-256 与发布基线不符或 `apksigner` 验证失败；发布包 `debuggable=true`、`ro.debuggable=1`、`ro.secure=0`；Play Integrity `deviceRecognitionVerdict` 不含 `MEETS_DEVICE_INTEGRITY`/`MEETS_STRONG_INTEGRITY`（按应用风险分级策略）、`appRecognitionVerdict=UNRECOGNIZED_VERSION`/`UNEVALUATED`、证书摘要/包名/版本 mismatch；Key Attestation `verifiedBootState` 非 Verified（Orange/Yellow/Red）、`deviceLocked=false`、证书链不信任/挑战不匹配/软件级 attestation；同一设备/应用短时间内反复 `pinning_result=fail`、pin 失败涉及非预期主机或伴随用户 CA/代理/VPN 迹象、`cleartextTraffic` 阻断事件异常；root/hook 指标组合（Frida 默认端口 + maps 注入库 + root 管理包 + 属性异常）多源命中；遥测端上报的时间跳跃或重复 nonce/重放特征；大量设备同时上报同一异常签名或版本。
- 误报基线：企业 MDM 管理的合法改机/测试设备、开发者选项/USB 调试在受控测试终端开启、模拟器/云真机测试环境（如进入 `MEETS_VIRTUAL_INTEGRITY` 相关判定）、系统 OTA/证书轮换导致 pin 短暂失败、用户安装企业代理/抓包工具但应用策略未信任用户 CA（可能出现连接失败与日志告警）、老旧/无 GMS 设备无法返回 Play Integrity 结果、设备厂商属性命名差异、Android 版本升级导致字段枚举变化、内部调试签名包分发给测试人员。建议按应用发布渠道与签名基线、设备管理归属、风险分层（仅阻断高风险资金/敏感操作，其余收集证据/告警）、变更窗口与错误码分类建模，避免仅凭单一 root 标志或 pin 失败自动封禁。

## 来源与许可

- 来源：Android Developers Play Integrity API <https://developer.android.com/google/play/integrity>、Play Integrity 错误码与 verdict 文档 <https://developer.android.com/google/play/integrity/verdicts>；Android Key Attestation <https://developer.android.com/privacy-and-security/security-key-attestation>；Network Security Configuration <https://developer.android.com/privacy-and-security/security-config>；APK Signature Scheme v2/v3/v4 与 `apksigner` <https://developer.android.com/tools/apksigner>、<https://developer.android.com/tools/apkanalyzer>；Android Debug Bridge <https://developer.android.com/tools/adb>；`logcat` <https://developer.android.com/tools/logcat>；OWASP MASVS（RESILIENCE 控制组）<https://owasp.org/www-project-mobile-app-security/> 与 MASTG <https://mas.owasp.org/>（按其 CC BY-SA 等许可引用，不改写原文）；MITRE ATT&CK Mobile 相关技术（如重打包/动态分析规避，具体编号写卡时核对）。版本：现行 Android 官方文档与工具文档；取得时间：2026-12-24；许可：Android/Google 文档按 CC BY 4.0 等条款提供、OWASP 文档按其许可提供，仅作事实核对与命令整理；适用条件：仅用于授权应用构建产物、授权测试设备与隔离实验环境的安全检测接入与核对。
- 项目补写部分（命令组合、事件字段设计、判据、规则方向与隐私边界说明）：MIT，见 [来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)。
- 证据状态：文档核对（命令、属性、API 字段与判定逻辑按 Android/Google 官方文档、OWASP 公开资料整理，未在真实设备、应用或服务端运行；上线前按目标 Android 版本、Play Integrity/Key Attestation 支持情况、设备厂商差异与 SDK 工具版本复核命令、字段与判定策略）。
