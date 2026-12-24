# iOS 检测遥测（B-AUDIT-31）

面向越狱/调试/重签名检测遥测、描述文件与企业证书异常、MDM 合规上报字段以及告警与证据要求的只读核对卡。覆盖 macOS 主机上的 IPA/应用包签名与描述文件离线检查、授权测试设备的日志线索、MDM 查询结果字段与服务端遥测事件设计；移动应用加固基线见 B-MOB-05。

适用系统与版本：iOS/iPadOS 15+（Managed Device Attestation、Declarative Device Management 等能力随 iOS/macOS 版本不同，以 Apple 平台文档为准）、macOS 12+ 分析主机（`codesign`、`security`、`plutil`、`profiles`、Xcode Command Line Tools）、MDM 服务器/配置（协议字段按 Apple MDM 文档）、`libimobiledevice` 工具（版本按本机安装核对，仅授权测试设备） ｜ 权限与前提：离线分析 IPA/`.app`、描述文件与 MDM 导出数据需授权；读取 MDM 查询结果与设备清单需管理平台只读权限；`codesign`/`security cms`/`plutil` 在本机只读解析，不修改签名或描述文件；`libimobiledevice` 设备通信仅限已授权、已信任的测试设备与时间窗；本卡不越狱、不注入调试器、不重签名、不安装/移除设备描述文件或证书 ｜ 完整命令：见下节，覆盖 `codesign`/`security cms`/`plutil` 离线校验签名与 entitlements/描述文件、`profiles` 本地只读查看（授权管理主机）、`ideviceinfo`/`idevicesyslog` 授权测试设备只读线索、MDM 查询字段核对清单与服务端事件字段样例 ｜ 预期输出或字段样例：`codesign -dv` 的 `Identifier`/`TeamIdentifier`/`Authority`；`get-task-allow` 布尔值；`security cms -D` 的 `ExpirationDate`/`ProvisionedDevices`/`TeamIdentifier`/`Entitlements`；MDM `InstalledApplicationList` 的 `Identifier`/`Version`/`IsValidated`；`ProfileList` 的 `PayloadIdentifier`/`PayloadDisplayName`/`IsManaged`；`CertificateList`/`ProvisioningProfileList` 条目；遥测 `jailbreak_indicators[]`、`debugger_detected`、`pinning_result` ｜ 失败或空结果判据：未安装 Xcode CLT 时 `codesign`/`security` 不可用；IPA 未解包或应用为 App Store 加密二进制导致部分资源不可见；`get-task-allow` 缺失需按签名配置与 entitlements 核对，不等于一定安全；MDM 查询超时/设备离线导致无回报，不能当作合规；未越狱设备也可能出现调试/代理/证书固定失败；`security cms` 解析失败可能为描述文件损坏或非 CMS 格式，需保留原件 ｜ 对应事件与日志字段：应用安全遥测 `event_type`、`bundle_id`、`team_id`、`cdhash`、`signing_authority`、`get_task_allow`、`profile_uuid`、`mdm_enrollment_id`、`is_supervised`、`jailbreak_indicators[]`、`debugger_detected`、`pinning_result`、`os_version`、`build`、`device_id_hash`、`recorded_at`；MDM `DeviceInformation`/`InstalledApplicationList`/`ProfileList`/`CertificateList`/`ProvisioningProfileList`/`SecurityInfo` 字段；设备日志 `idevicesyslog`/统一日志中的调试、签名、TLS/信任、描述文件相关条目（占位符 `<LOG_PATH>`、`<PCAP_FILE>`） ｜ 来源与许可：Apple Developer 文档（MDM 协议与查询、配置描述文件、Managed Device Attestation、设备管理、App Attest/DeviceCheck、iOS 安全、代码签名）、macOS `codesign`/`security`/`plutil`/`profiles` 手册页、libimobiledevice 文档、OWASP MASVS/MASVS-RESILIENCE 与 MASTG（按其许可引用）；库内自写 MIT；取得 2026-12-24；仅用于授权应用包、授权测试设备与授权 MDM 管理环境 ｜ 证据状态：文档核对

## 适用系统与版本

- 应用签名与描述文件：iOS 应用包通常为 `.app`（目录）或 IPA（zip，内含 `Payload/<APP_NAME>.app` 与签名材料）。`codesign -dv --verbose=4` 读取 `Identifier`、`TeamIdentifier`、`Authority`（证书链）、`CDHash`、`Timestamp`、`flags`（如 `runtime`、`library-validation`、`ad-hoc`）；`codesign -d --entitlements :-` 输出 entitlements plist；`security cms -D -i <APP>.app/embedded.mobileprovision` 解码描述文件（plist）。描述文件类型包括 Development、Ad Hoc、App Store、Enterprise（In-House）与 Development/Distributions；关键字段含 `TeamIdentifier`、`ExpirationDate`、`ProvisionedDevices`、`ProvisionsAllDevices`、`Entitlements`（`get-task-allow`、`application-identifier`、`com.apple.developer.team-identifier` 等）、`Name`、`UUID`、证书列表。
- entitlements 与调试：发布版 App Store 应用通常 `get-task-allow=false`；`true` 意味着可被调试器附加/签名配置为开发或分发测试用途。其他敏感 entitlement 如 `com.apple.developer.associated-domains`、`keychain-access-groups`、`com.apple.developer.authentication-services.autofill-credential-provider`、`com.apple.developer.networking.multicast` 等需与业务白名单核对；越权/重复使用企业证书或滥用 entitlements 常见于侧载/重签名分发。
- 设备侧完整性：iOS 越狱常伴随文件系统写入越狱路径、安装 Cydia/Sileo/Zebra/包管理器或越狱工具（unc0ver、palera1n、Taurine、Dopamine 等名称随版本变化）、SSH 服务、非 App Store 来源应用、注入动态库（Substrate/Substitute/ElleKit/TweakInject/Frida gadget）与调试器附加；现代 iOS 沙箱、代码签名、PAC/PPL/SSV（Signed System Volume）等机制限制越狱，但检测仍需结合多源遥测，不能依赖单一路径存在。
- 调试与重签名：Debugger 附加可由应用调用 `ptrace(PT_DENY_ATTACH)` 或检测 `sysctl` `kinfo_proc.kp_proc.p_flag & P_TRACED`、检测 `getppid()`/环境可疑变量/`dyld` 镜像等实现；重签名应用常见签名 TeamIdentifier 与发布基线不符、`Authority` 为个人/企业开发者证书而非 Apple Distribution/App Store 证书、描述文件与签名 entitlements 不一致、`get-task-allow=true`、存在未授权 `.mobileprovision`。
- MDM 与声明式管理：Apple MDM 通过 `DeviceInformation`、`InstalledApplicationList`、`ProfileList`、`CertificateList`、`ProvisioningProfileList`、`SecurityInfo`、`AccountList` 等查询获取设备状态；`Managed Device Attestation`（iOS 16+/macOS 13+ 等受支持设备）可用于向 MDM 证明硬件/系统完整性；Declarative Device Management 提供状态订阅（status report）与声明式配置。具体查询响应字段与支持版本以 Apple MDM 协议文档及所用 MDM 产品为准，部分字段需设备监督（Supervised）或安装 MDM 描述文件后才可用。

## 权限与前提

- 离线核对在分析主机进行，不安装 IPA 到生产用户设备、不导出签名私钥；样本需获授权并保留原件与哈希；`codesign`、`security`、`plutil` 来自 macOS 系统，避免使用未知来源工具解析敏感样本。
- `libimobiledevice` 设备通信：仅对归属组织且已授权的测试设备执行 `idevicepair`/`ideviceinfo`/`idevicesyslog`，会记录设备 UDID/序列号等标识，需最小化保存并哈希化；不越狱、不安装系统描述文件、不修改信任设置。
- MDM 数据：通过 MDM 管理平台只读导出查询结果与合规报表；生产设备清单与员工信息属于敏感数据，只保留分析所需字段（`bundle_id`、版本、描述文件标识、合规布尔值、哈希化设备 ID），原始报表保存在授权平台/`work/`。
- 应用内遥测：仅采集完整性与安全事件所需字段，设备标识使用应用实例 ID/哈希，不采集用户内容、通讯录、位置、剪贴板、钥匙串明文或账号凭据；遥测传输使用 TLS（建议证书固定/mTLS），设置保留期与访问控制，遵守隐私政策与平台审核要求。
- 本卡只读：不越狱、不附加调试器、不重签名、不在生产设备安装企业证书/描述文件、不修改 MDM 策略；越狱/调试/重签名检测验证仅在授权自有测试应用与隔离设备/模拟环境进行，记录变更、原始输出与恢复步骤。
- 占位符：`<IPA_FILE>`、`<APP_BUNDLE>`、`<PROFILE_FILE>`、`<BUNDLE_ID>`、`<TEAM_ID>`、`<CDHASH>`、`<UDID>`、`<MDM_ENROLLMENT_ID>`、`<DEVICE_SERIAL_HASH>`、`<TIMESTAMP>`、`<NONCE>`、`<LOG_PATH>`、`<PCAP_FILE>`、`<MDM_QUERY_JSON>`。

## 完整命令

### 离线 IPA/应用包：签名、entitlements 与描述文件核对（macOS，只读）

```bash
# 1) 样本哈希与解包（解包产物写入授权证据目录，不改动原件）
shasum -a 256 <IPA_FILE>
mkdir -p <WORK_DIR>/ipa_unpacked
unzip -q <IPA_FILE> -d <WORK_DIR>/ipa_unpacked
APP_BUNDLE="<WORK_DIR>/ipa_unpacked/Payload/<APP_NAME>.app"

# 2) 签名与证书链核对（TeamIdentifier/Authority/CDHash/flags 与发布基线比对）
codesign -dv --verbose=4 "$APP_BUNDLE" 2>&1
codesign --verify --deep --strict --verbose=2 "$APP_BUNDLE" 2>&1
# 逐项查看签名证书摘要（不含私钥）
codesign -d --verbose=4 "$APP_BUNDLE" 2>&1 | grep -E 'Identifier|TeamIdentifier|Authority|CDHash|Timestamp|flags'

# 3) entitlements 输出（重点看 get-task-allow、team-identifier、关联域与钥匙串组）
codesign -d --entitlements :- "$APP_BUNDLE" 2>/dev/null
codesign -d --entitlements :- "$APP_BUNDLE" 2>/dev/null | \
  grep -E 'get-task-allow|team-identifier|application-identifier|associated-domains|keychain-access-groups' -A2

# 4) 描述文件解码与关键字段（embedded.mobileprovision 为 CMS 签名 plist）
security cms -D -i "$APP_BUNDLE/embedded.mobileprovision" 2>/dev/null | plutil -p -
security cms -D -i "$APP_BUNDLE/embedded.mobileprovision" 2>/dev/null | \
  plutil -extract ExpirationDate raw - 2>/dev/null || true
security cms -D -i "$APP_BUNDLE/embedded.mobileprovision" 2>/dev/null | \
  plutil -extract TeamIdentifier.0 raw - 2>/dev/null || true

# 5) 应用二进制架构、FairPlay 加密与链接库线索（仅列信息）
file "$APP_BUNDLE/<APP_NAME>" 2>/dev/null
otool -L "$APP_BUNDLE/<APP_NAME>" 2>/dev/null | head -40
ls -l "$APP_BUNDLE" | grep -Ei 'embedded.mobileprovision|_CodeSignature|Frameworks|PlugIns' | head -40
```

参数说明：`codesign -dv --verbose=4` 输出到 stderr，故加 `2>&1`；`--deep --strict` 递归校验嵌套代码（可能因 App 自身规则或未签名资源报错，需结合团队基线判断）；`security cms -D` 解码 CMS 签名包装的描述文件并交给 `plutil` 打印/取值；`otool -L` 只列动态库依赖，不执行二进制；FairPlay 加密的 App Store 二进制无法直接做静态明文分析，需以签名、entitlements、MDM 与运行时遥测为准。

### 本地描述文件与证书清单（授权管理主机 / macOS，只读）

```bash
# 查看本机已安装配置描述文件与描述文件类型（仅授权管理主机；不要在生产个人终端随意导出）
profiles list -type configuration 2>/dev/null | head -80
profiles show -type configuration 2>/dev/null | head -120
profiles show -type provisioning 2>/dev/null | head -80

# 描述文件目录与服务端导出文件核对（字段样例；路径按 macOS 版本与本机实际情况核对）
sudo profiles -P 2>/dev/null | head -80 || true
```

参数说明：macOS 的 `profiles` 命令输出可能随 macOS 版本变化且部分操作需要管理员权限；本卡只用读取/列出与展示类子命令，不执行安装/移除（`profiles -I/-R`）；目标 iOS 设备上的描述文件通常经 MDM `ProfileList`/`ProvisioningProfileList` 查询获得，不在本机强制导出。

### 授权测试设备：只读信息与日志线索（`libimobiledevice`，仅授权设备）

```bash
# 1) 已配对设备与基础信息（只读；记录授权与时间窗）
idevice_id -l
ideviceinfo -u <UDID> -k ProductType
ideviceinfo -u <UDID> -k ProductVersion
ideviceinfo -u <UDID> -k BuildVersion
ideviceinfo -u <UDID> -k ActivationState
ideviceinfo -u <UDID> -k IsSupervised 2>/dev/null || true

# 2) 读取授权设备系统日志（只读；输出到授权证据目录，避免打印个人数据）
idevicesyslog -u <UDID> 2>/dev/null | head -200 > <LOG_PATH>/ios_syslog_sample.log
idevicesyslog -u <UDID> 2>/dev/null | grep -Ei 'jailbreak|substrate|ellekit|cydia|sileo|frida|debug|amfi|cs_malloc|codesign|provision|profile' | head -200

# 3) 安装应用清单线索（若 MDM 未接入，可在授权测试设备上通过 libimobiledevice 查询）
ideviceinstaller -u <UDID> -l 2>/dev/null | head -100 || true
```

参数说明：`libimobiledevice` 命令名与参数随版本有差异（如 `ideviceinstaller` 部分发行版需单独安装），使用前以 `--help`/手册页核对；`IsSupervised` 等字段并非所有 iOS 版本/配对方式都返回，缺失时以 MDM 查询结果为准；日志与清单含设备标识与应用列表，需哈希化/脱敏后入库，原始输出留授权证据目录。

### 网络侧：证书固定失败与 TLS 异常观测（授权采集）

```bash
# 离线 pcap 中 TLS 握手/告警与证书链线索（不在生产网络解密用户流量）
tshark -r <PCAP_FILE> -Y 'tls.alert_message || tls.handshake.type == 11' \
  -T fields -e frame.time_epoch -e ip.src -e ip.dst -e tls.handshake.extensions_server_name \
  -e tls.alert_message.level -e tls.alert_message.desc -e tls.handshake.certificate | head -100

# 查看服务器证书主题/颁发者/有效期（授权目标，只做 TLS 握手元数据核对）
openssl s_client -connect <HOST>:443 -servername <SNI> -showcerts </dev/null 2>/dev/null |
  openssl x509 -noout -subject -issuer -dates -fingerprint -sha256
```

参数说明：`tls.alert_message.desc` 的 `unknown_ca`/`bad_certificate`/`certificate_unknown` 可用于与应用侧 `pinning_result=fail` 对齐；`openssl s_client` 为主动连接，仅在授权目标与网络执行，不用于探测无关第三方主机；iOS ATS（App Transport Security）默认要求 TLS 1.2+ 与可信证书，例外需在 Info.plist 中声明并与基线核对。

### MDM 查询结果字段核对与服务端遥测样例（离线 JSON/文本）

```bash
# 1) 从 MDM 导出的查询结果中裁剪关键字段（字段名按所用 MDM API/报表调整；占位合成）
jq -c '.[]? | {serial_hash:.SerialNumberHash, supervised:.IsSupervised, os:.OSVersion,
  build:.BuildVersion, apps:[(.InstalledApplicationList // [])[] | {id:.Identifier, ver:.Version, valid:.IsValidated}],
  profiles:[(.ProfileList // [])[] | {id:.PayloadIdentifier, name:.PayloadDisplayName, managed:.IsManaged,
  removal_disallowed:.PayloadRemovalDisallowed}],
  certs:[(.CertificateList // [])[] | {cn:.CommonName, identity:.IsIdentity}],
  provisioning:[(.ProvisioningProfileList // [])[] | {uuid:.UUID, name:.Name, expires:.ExpirationDate}]}' \
  <MDM_QUERY_JSON> | head -100
```

```text
# 服务端应用安全遥测事件样例（合成占位，不含真实标识）
{
  "event_type": "ios_integrity_check",
  "recorded_at": "<TIMESTAMP>",
  "device_id_hash": "<DEVICE_SERIAL_HASH>",
  "os_version": "17.x",
  "build": "<BUILD>",
  "bundle_id": "<BUNDLE_ID>",
  "team_id": "<TEAM_ID>",
  "cdhash": "<CDHASH>",
  "signing_authority": ["Apple Distribution: <ORG> (<TEAM_ID>)"],
  "get_task_allow": false,
  "profile_uuid": "<PROFILE_UUID>",
  "mdm_enrollment_id": "<MDM_ENROLLMENT_ID>",
  "is_supervised": true,
  "jailbreak_indicators": [],
  "debugger_detected": false,
  "pinning_result": "pass",
  "peer_host": "api.example.invalid",
  "error_code": null
}
```

参数说明：`<MDM_QUERY_JSON>` 字段结构取决于 MDM 产品/API 的包装格式，`jq` 路径需按实际导出调整；MDM 查询（`DeviceInformation`/`InstalledApplicationList`/`ProfileList`/`CertificateList`/`ProvisioningProfileList`/`SecurityInfo`）需设备在线并能响应命令，超时/离线设备无结果需记录覆盖缺口；遥测事件仅保留安全判定所需字段，UDID/序列号以哈希化标识替代。

## 预期输出或字段样例

```text
# codesign -dv --verbose=4（合成）
Executable=<APP_NAME>
Identifier=<BUNDLE_ID>
Format=app bundle with Mach-O thin (arm64)
CodeDirectory v=20500 size=... flags=0x10000(runtime) hashes=...
Signature size=...
Authority=Apple Distribution: <ORG> (<TEAM_ID>)
Authority=Apple Worldwide Developer Relations Certification Authority
Authority=Apple Root CA
TeamIdentifier=<TEAM_ID>
Timestamp=<TIMESTAMP>
CDHash=<CDHASH>

# entitlements（合成）
[Key]
    application-identifier = <TEAM_ID>.<BUNDLE_ID>
    com.apple.developer.team-identifier = <TEAM_ID>
[Bool]
    get-task-allow = false

# embedded.mobileprovision 解码字段（合成）
{
  "Name" => "iOS Team Distribution Profile <PROFILE_NAME>",
  "TeamIdentifier" => ["<TEAM_ID>"],
  "TeamName" => "<ORG>",
  "UUID" => "<PROFILE_UUID>",
  "ExpirationDate" => <DATE>,
  "ProvisionedDevices" => ["<UDID_HASH>", ...],
  "Entitlements" => {"application-identifier" => "<TEAM_ID>.<BUNDLE_ID>", "get-task-allow" => 0}
}

# ideviceinfo（合成）
ProductType: iPhoneXX,1
ProductVersion: 17.x
BuildVersion: <BUILD>
ActivationState: Activated
```

判读要点：`Authority` 出现非 Apple 签发链、自定义企业证书与发布基线不符、`TeamIdentifier` 不一致、`CDHash` 与已发布构建不符、`get-task-allow=true`（发布包）、描述文件 `ProvisionedDevices` 包含非测试名单、`ExpirationDate` 过期或与签名证书不匹配、出现不明企业/开发描述文件均需复核重签名或侧载分发；越狱线索关注 `jailbreak_indicators` 多源命中（越狱路径/越狱包管理器应用/注入库/SSH/非预期系统分区写入日志）与 MDM 上报的非受管状态变化，避免仅凭单一字符串命中定性；调试线索关注生产包 `debugger_detected=true`、`get-task-allow=true` 与调试器/`ptrace` 相关日志；证书固定失败需与证书轮换、企业代理、系统时间、网络环境结合判断；MDM 合规关注 `IsSupervised` 不符合基线、OS 版本低于最低版本、越狱/调试/未知描述文件/未知企业证书上报、Managed Device Attestation 失败或旧设备不支持证明能力（需按策略分层）。

## 失败或空结果判据

- `codesign`/`security`/`plutil` 命令不存在或报错：未安装 Xcode Command Line Tools 或系统版本不支持；安装受信任 CLT 后重试，不在 IPA 原始文件上直接修改。
- `codesign --verify` 报 `code object is not signed at all`/`invalid signature`：IPA 解包不完整、签名被篡改、二进制为模拟器/未签名测试构建；保留原件与哈希，核对发布渠道与基线，勿直接交付生产用户。
- `codesign -d --entitlements :-` 无输出或报错：应用无 entitlements、签名格式差异或工具语法/版本不同；核对 `codesign -dv` 与描述文件中的 `Entitlements`，以多源比对为准。
- `security cms -D` 解析失败：`embedded.mobileprovision` 缺失（App Store 重打包/剥离）、文件损坏或格式非 CMS；保留原始文件，结合签名与 MDM 结果判断，不把缺描述文件直接等同于恶意。
- `profiles` 命令无输出/需权限：macOS 版本差异或权限不足；改用 MDM 查询设备侧 `ProfileList`/`ProvisioningProfileList`，本机检查只作辅助。
- `ideviceinfo`/`idevicesyslog` 连接失败/无设备：未配对、UDID 错误、设备锁屏/未信任或版本兼容问题；按授权流程在测试设备重试，未授权设备不做操作。
- `idevicesyslog` 日志无相关内容：日志级别/保留窗口不包含、应用未触发检测或设备重启清空日志；需依赖服务端遥测与 MDM 查询补充，空日志不能证明未越狱/未调试。
- `jq` 裁剪后字段为空：MDM 报表结构/字段名与 Apple 原始查询响应不同（包装层差异）或设备未返回该查询；先查看原始 JSON 结构再调整路径，不把空字段当作合规通过。
- MDM 查询超时/设备离线：无回报窗口本身是合规缺口；记录设备 ID 哈希、查询时间与失败原因，设置重试与告警，不默认视为合规。
- 证书 pin 失败/无法握手：可能为合法证书轮换、企业代理、用户网络环境、系统时间偏差或 ATS 配置；在授权环境复现并保留抓包/日志，勿为排查在生产应用绕过 pinning。
- 隔离验证注意：仅在自有测试应用与授权隔离设备/模拟器演练越狱/调试/重签名检测上报，保存测试包签名信息、配置、原始日志、遥测 payload 哈希与还原/清理记录；不向生产设备安装测试描述文件，不收集员工个人数据。

## 对应事件与日志字段

- 应用安全遥测事件：`event_type`（`ios_integrity_check`/`jailbreak_detected`/`debugger_detected`/`pinning_result`/`profile_anomaly`）、`recorded_at`、`device_id_hash`、`os_version`、`build`、`bundle_id`、`team_id`、`cdhash`、`signing_authority[]`、`get_task_allow`、`profile_uuid`、`mdm_enrollment_id`、`is_supervised`、`jailbreak_indicators[]`、`debugger_detected`、`pinning_result`、`peer_host`、`error_code`、`app_version`；遥测传输/存储路径与时间窗占位符 `<LOG_PATH>`、`<TIMESTAMP>`、`<NONCE>`。
- 签名与描述文件（离线/主机侧）：`codesign -dv` 字段 `Identifier`、`TeamIdentifier`、`Authority`、`CDHash`、`Timestamp`、`flags`；entitlements 键 `application-identifier`、`com.apple.developer.team-identifier`、`get-task-allow`、`com.apple.developer.associated-domains`、`keychain-access-groups`；描述文件字段 `Name`、`UUID`、`TeamIdentifier`、`TeamName`、`ExpirationDate`、`ProvisionedDevices`、`ProvisionsAllDevices`、`Entitlements`；MDM 上报的 `ProvisioningProfileList` 条目字段（按 Apple MDM 文档核对）。
- MDM 查询与合规字段（按 Apple MDM 协议文档与所用 MDM 产品核对）：`DeviceInformation`（`DeviceName`、`OSVersion`、`BuildVersion`、`ModelName`、`ModelNumber`、`SerialNumber`、`IsSupervised`、`IsDeviceLocked` 等，敏感字段需哈希化/最小化）；`InstalledApplicationList`（`Identifier`、`Name`、`Version`、`ShortVersion`、`IsValidated` 等）；`ProfileList`（`PayloadDisplayName`、`PayloadIdentifier`、`PayloadType`、`PayloadUUID`、`PayloadOrganization`、`PayloadRemovalDisallowed`、`IsManaged` 等）；`CertificateList`（`CommonName`、`IsIdentity`、`Data` 等，避免存完整证书私密信息）；`ProvisioningProfileList`（`Name`、`UUID`、`ExpirationDate` 等）；`SecurityInfo`（设备安全状态字段随版本/MDM 实现核对）；Managed Device Attestation 返回的设备证明/证书链信息（字段与流程按 Apple 文档核对）。
- 网络与设备日志：TLS alert 字段 `tls.alert_message.level`/`tls.alert_message.desc`、SNI `tls.handshake.extensions_server_name`、证书链 `tls.handshake.certificate`；iOS 系统日志（`idevicesyslog`/统一日志）中越狱工具、注入库、AMFI/代码签名、描述文件安装、信任评估与网络失败相关条目（消息格式随 iOS 版本变化，以实际日志为准）；日志路径占位符 `<LOG_PATH>`、网络抓包 `<PCAP_FILE>`。

## 检测规则方向与误报基线

- 规则方向：发布应用包签名 `TeamIdentifier`/`Authority`/`CDHash` 与基线不符、`get-task-allow=true`、过期/不匹配描述文件、`ProvisionedDevices` 含非测试设备、未知企业证书或描述文件 UUID；设备越狱指标多源命中（越狱路径/包管理器应用/注入库/SSH/非预期系统分区写入/越狱工具残留）+ MDM `IsSupervised` 变化或越狱上报；生产包出现 `debugger_detected=true`、调试器附加/`ptrace` 相关日志、异常注入库；证书固定连续失败且目标主机/证书链异常，或与非预期代理/描述文件同时出现；MDM 设备离线/查询长期无回报（合规缺口）、OS 低于最低版本、非受管设备接入企业资源、Managed Device Attestation 失败或降级；企业证书被用于非企业应用或跨组织分发（需与企业证书/应用白名单比对）。
- 误报基线：TestFlight/开发/Ad Hoc 测试包与内部测试人员设备（`get-task-allow=true`/`ProvisionedDevices` 含测试设备）、企业内部分发应用使用 In-House 证书、系统 OTA/证书轮换导致固定证书短暂失败、用户/管理员安装合法 MDM/VPN/代理描述文件、员工更换设备或设备离线导致 MDM 查询超时、老旧设备不支持 Attestation/Declarative 管理、iOS 版本升级后字段枚举或日志格式变化、网络环境变化（企业代理/强制门户）导致 TLS 失败。建议以发布渠道与签名/证书白名单、MDM 受管设备与非受管 BYOD 策略、测试设备清单、变更窗口与风险分层建模；规则命中输出关联证据（签名/描述文件/设备日志/网络记录），处置前人工复核，避免仅凭单一越狱路径或单次 pin 失败封禁设备。

## 来源与许可

- 来源：Apple Developer 文档：MDM 协议与查询（DeviceInformation、InstalledApplicationList、ProfileList、CertificateList、ProvisioningProfileList、SecurityInfo 等）<https://developer.apple.com/documentation/devicemanagement>、配置描述文件参考 <https://developer.apple.com/documentation/devicemanagement/configuration-profile>、Managed Device Attestation <https://developer.apple.com/documentation/devicemanagement/managed-device-attestation>、Device Management/Declarative Device Management <https://developer.apple.com/documentation/devicemanagement>、App Attest/DeviceCheck <https://developer.apple.com/documentation/devicecheck>、iOS 安全与代码签名文档 <https://support.apple.com/guide/security/welcome/web>；macOS 手册页 `codesign(1)`、`security(1)`、`plutil(1)`、`profiles(8)`；libimobiledevice 项目文档 <https://libimobiledevice.org/>；OWASP MASVS（RESILIENCE 控制组）<https://owasp.org/www-project-mobile-app-security/> 与 MASTG <https://mas.owasp.org/>（按其许可引用，不复制原文）。版本：现行 Apple 开发者文档与 macOS 工具；取得时间：2026-12-24；许可：Apple 文档按其条款/CC BY 等许可提供、libimobiledevice 按其许可证（LGPL 等）提供、OWASP 文档按其许可提供，仅作事实核对与命令整理；适用条件：仅用于授权 iOS 应用包、授权测试设备与授权 MDM 管理环境的只读检查与遥测接入。
- 项目补写部分（命令组合、字段归纳、判据、规则方向与遥测事件设计）：MIT，见 [来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)。
- 证据状态：文档核对（命令、签名/描述文件字段、MDM 查询字段与判定逻辑按 Apple 官方文档、macOS 手册页与公开资料整理，未在真实设备、应用包或 MDM 环境运行；上线前按目标 iOS/macOS 版本、MDM 产品实现、签名证书与企业分发策略复核命令、字段与合规判定）。
