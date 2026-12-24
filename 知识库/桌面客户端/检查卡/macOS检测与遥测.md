# macOS 检测与遥测

面向 macOS 终端的统一日志、代码签名/公证/entitlements、动态库加载、Keychain 访问与 MDM 合规基线采集；只读查询，不修改系统策略、不注入进程、不读取或导出密钥原文。

适用系统与版本：macOS 12 Monterey – 15 Sequoia（Apple silicon 与 Intel；系统日志子系统与字段随版本演进，旧版 10.15–11 部分 `log show` 预测/私有数据需核对） ｜ 权限与前提：普通用户可运行 `codesign`/`spctl`/`profiles` 只读查询与部分统一日志；读取全部安全日志（含私有数据）需 root（`sudo log show --info --debug` 并解锁私有数据，或在已收集的 `.logarchive` 上离线解析）；读取 TCC 数据库与部分系统日志需「完全磁盘访问」；本卡不安装 profile、不修改 TCC/SIP/启动项、不导出 Keychain 机密 ｜ 完整命令：见下节，覆盖 `sw_vers`/`csrutil`/`systemextensionsctl`、统一日志 `log show` 按 subsystem/process 过滤、`codesign`/`spctl`/`pkgutil` 签名与公证评估、`otool`/`lsof` 动态库与加载观测、`launchctl` 与 `profiles` MDM 状态 ｜ 预期输出或字段样例：`log show --style compact` 字段 `timestamp`/`processImagePath`/`subsystem`/`category`/`eventMessage`；`codesign -dv --verbose=4` 的 `Identifier`、`TeamIdentifier`、`Authority`、`Signature`、`flags=0x... (runtime)`；`spctl --assess` 的 `accepted`/`source=Notarized Developer ID`；`profiles status -type enrollment` 的 `MDM enrollment: Yes (User Approved)` ｜ 失败或空结果判据：`log show` 报 `log: failed to open`/无输出可能是时间窗、predicate 语法或日志已轮转；无 `sudo` 时 `<private>` 字段被隐去；`profiles` 查询报 `There are no profiles`/需 root；`codesign` 报 `code object is not signed at all` 或 `valid on disk` 失败表示签名缺失/被改；`spctl` `rejected` 不等于恶意；空结果不能排除行为 ｜ 对应事件与日志字段：统一日志子系统 `com.apple.securityd`、`com.apple.TCC`、`com.apple.launchd`、`com.apple.xpc.launchd`、`com.apple.ManagedClient`、`com.apple.diskarbitration`（按版本核对）、`com.apple.EndpointSecurity`；字段 `timestamp`、`eventMessage`、`processImagePath`、`processID`、`subsystem`、`category`、`eventType`、`signingID`、`teamID`、`cdhash`；`launchd` plist 键 `Label`/`ProgramArguments`/`RunAtLoad`/`KeepAlive`；MDM `PayloadType`/`PayloadIdentifier`/`PayloadUUID`/`RemovalDisallowed` ｜ 来源与许可：Apple 开发者文档与平台安全指南、`codesign(1)`/`spctl(8)`/`log(1)`/`profiles(8)`/`launchctl(1)` 手册、统一日志与 Endpoint Security 文档；库内自写 MIT；取得 2026-12-24；仅用于授权自有或受管 Mac 终端 ｜ 证据状态：文档核对

## 适用系统与版本

- 统一日志（Unified Logging）自 macOS 10.12 起为系统主日志；`log show --style compact` 输出紧凑文本，`--predicate` 支持 NSPredicate 语法按 `subsystem`、`process`、`processImagePath`、`category`、`eventMessage` 等过滤。macOS 11+ 对私有字段默认脱敏（显示 `<private>`），需要 root 与相应配置或在 `.logarchive` 上解析。
- 代码签名与公证：macOS 10.14.5+ 要求 Developer ID 签名并公证的软件通过 Gatekeeper；`spctl --assess` 结果受系统设置「仍要打开」与 `spctl` 数据库影响。硬运行时（Hardened Runtime）与 entitlements 在 macOS 10.14+ 生效。
- `systemextensionsctl list` 用于 macOS 10.15+ 系统扩展（DriverKit/Endpoint Security/Network Extension）；内核扩展（kext）在 Apple silicon 上默认受限，需用户批准与降级安全策略。
- MDM：`profiles status -type enrollment`、`profiles list`（部分版本为 `profiles -P`/`profiles show`）用于核对登记、用户批准与已安装配置描述文件；具体子命令以本机 `man profiles`/`profiles --help` 为准。
- Apple silicon 与 Intel 在 dyld 缓存、系统扩展、签名验证细节上不同；排查时同时记录 `uname -m` 与 `sw_vers -productVersion`。

## 权限与前提

- `log show` 可读取当前用户可见日志；安全与认证子系统的私有数据通常只在 root 或离线 `.logarchive` + `--info --debug` 时完整显示；不对生产主机执行 `log config` 修改日志配置。
- `sudo profiles -P`、`profiles show -type enrollment` 等读取配置描述文件需 root；`codesign --verify --deep --strict` 只验证磁盘上对象，不证明运行中进程未被调试/注入。
- 读取 `~/Library/Keychains`、`/Library/Keychains` 与 TCC 数据库属敏感操作，需授权与「完全磁盘访问」；本卡只列元数据与日志查询，不导出私钥、通用密码、Keychain 原始条目或用户数据。
- 本卡只读：不执行 `csrutil disable`、不修改 `spctl --master-disable`、不安装/删除描述文件、不改 TCC、不 `launchctl load/unload`、不执行注入或重签名动作；样本演练仅在授权隔离 Mac/虚拟机进行。
- 占位符：`<APP_PATH>`、`<BIN_PATH>`、`<PKG_PATH>`、`<PROFILE_PATH>`、`<DOMAIN>`、`<USER>`、`<START_TIME>`、`<END_TIME>`、`<OUT_DIR>`、`<LOG_PATH>`；不写真实 Apple ID、UDID、序列号或证书私钥。

## 完整命令

```bash
# 1) 系统基线：版本、架构、SIP、安全启动与系统扩展、Gatekeeper 状态
sw_vers; uname -m
csrutil status 2>/dev/null
systemextensionsctl list 2>/dev/null
spctl --status 2>/dev/null
sysadminctl -secureTokenStatus <USER> 2>/dev/null || true

# 2) 统一日志：安全/认证、TCC 隐私提示、启动项与管理代理（时间用 'YYYY-MM-DD HH:MM:SS'）
log show --start '<START_TIME>' --end '<END_TIME>' --style compact \
  --predicate 'subsystem == "com.apple.securityd" OR subsystem == "com.apple.TCC"' | head -200
log show --start '<START_TIME>' --end '<END_TIME>' --style compact \
  --predicate '(subsystem == "com.apple.xpc.launchd" OR process == "launchd") AND (eventMessage CONTAINS[c] "spawn" OR eventMessage CONTAINS[c] "Launch")' | head -120
log show --start '<START_TIME>' --end '<END_TIME>' --style compact \
  --predicate 'subsystem == "com.apple.ManagedClient"' | head -120
# 需要 root 查看私有字段时（仍在授权主机与时间窗内）
sudo log show --start '<START_TIME>' --end '<END_TIME>' --info --debug --style compact \
  --predicate 'subsystem == "com.apple.securityd"' | head -120
# 归档保存：先 collect 再离线解析（只写授权输出目录）
log collect --start '<START_TIME>' --end '<END_TIME>' --output "<OUT_DIR>/<NAME>.logarchive" 2>/dev/null
# 如已有归档则改查：log show --archive "<OUT_DIR>/<NAME>.logarchive" --style compact --predicate '...'

# 3) 应用签名、公证、entitlements 与包签名
codesign -dv --verbose=4 "<APP_PATH>" 2>&1
codesign -d --entitlements :- "<APP_PATH>" 2>/dev/null
codesign --verify --deep --strict --verbose=4 "<APP_PATH>" 2>&1
spctl --assess --type execute --verbose=4 "<APP_PATH>" 2>&1
pkgutil --check-signature "<PKG_PATH>" 2>&1
xattr -lr "<APP_PATH>" 2>/dev/null | head -40
# 可执行文件与库依赖
otool -L "<BIN_PATH>" 2>/dev/null | head -40
# 被替换/新增的 app 与版本对照（按修改时间列出候选，不删除）
mdfind "kMDItemKind == 'Application'" 2>/dev/null | head -40

# 4) 运行中进程的加载库与环境（需 PID；权限不足时字段受限）
ps -eo pid,ppid,user,lstart,comm | grep -Ei '<APP>|frida|osascript|curl|python|bash' | head -40
lsof -nP -p <PID> 2>/dev/null | grep -Ei '\.dylib|\.so|DYLD|Inject|frida' | head -60
ps eww -p <PID> 2>/dev/null | tr ' ' '\n' | grep -E '^DYLD_|^MallocStackLogging|^__XPC' | head -20
# 动态库加载相关日志（dyld/launch 服务；按版本核对字段与子系统）
log show --last 1h --style compact --predicate 'process == "dyld" OR eventMessage CONTAINS[c] "dlopen" OR eventMessage CONTAINS[c] "Library Validation"' 2>/dev/null | head -120

# 5) 启动项与持久化位置（只读列举）
launchctl list | head -80
ls -la /Library/LaunchDaemons /Library/LaunchAgents ~/Library/LaunchAgents 2>/dev/null
ls -la /Library/Application\ Support/ 2>/dev/null | head -40
# 登录项与后台任务（macOS 13+）
sfltool dumpbtm 2>/dev/null | head -120
# 计划任务/周期脚本
ls -la /etc/periodic/*/ 2>/dev/null | head -40

# 6) Keychain 元数据与授权库（不导出密码/密钥原文）
security list-keychains
security default-keychain
security show-keychain-info ~/Library/Keychains/login.keychain-db 2>/dev/null
security authorizationdb read system.login.console 2>/dev/null | head -80
# Keychain/trustd 访问相关统一日志（可能含私有字段，仅授权主机）
log show --start '<START_TIME>' --end '<END_TIME>' --style compact \
  --predicate '(process == "securityd" OR process == "trustd" OR subsystem == "com.apple.securityd") AND (eventMessage CONTAINS[c] "SecItem" OR eventMessage CONTAINS[c] "ACL" OR eventMessage CONTAINS[c] "Keychain")' | head -120

# 7) MDM 登记、配置描述文件与合规相关状态
profiles status -type enrollment 2>&1
profiles list 2>/dev/null | head -80
sudo profiles -P 2>/dev/null | head -120
# 已安装描述文件的载荷标识（需 root；不同版本用 profiles show 核对）
sudo profiles show -type enrollment 2>/dev/null | head -80
system_profiler SPConfigurationProfileDataType 2>/dev/null | head -120
```

参数就地说明：`log show` 的 `--predicate` 使用 NSPredicate 语法，`CONTAINS[c]` 为不区分大小写包含匹配，`--info --debug` 才包含 info/debug 级别消息，`--style compact` 便于逐行检索；`log collect` 生成 `.logarchive` 供离线分析，不改变日志配置；`codesign -dv --verbose=4` 读取签名信息与 `flags`（含 `runtime` 表示硬运行时），`-d --entitlements :-` 将 entitlements plist 输出到标准输出；`spctl --assess` 按 Gatekeeper 规则评估，`--type execute` 针对可执行体；`pkgutil --check-signature` 验证安装包签名链；`lsof -p` 只读列出进程打开文件；`sfltool dumpbtm` 输出后台任务管理数据库（macOS 13+）；`profiles -P`/`profiles show` 为只读列举，不安装或移除描述文件。

## 预期输出或字段样例

合成样例（版本、SIP 与系统扩展）：

```text
ProductName: macOS
ProductVersion: 14.7
BuildVersion: 23H<BUILD>
arm64

System Integrity Protection status: enabled.
Gatekeeper status: assessments enabled
1 extension(s) enabled
com.apple.driver.<EXT>  <TEAM_ID>  [activated enabled]
```

合成样例（签名与 Gatekeeper 评估）：

```text
Identifier=<BUNDLE_ID>
Format=app bundle with Mach-O universal (arm64 x86_64)
CodeDirectory v=20500 size=<N> flags=0x10000(runtime) hashes=<N>
Authority=Developer ID Application: <ORG> (<TEAM_ID>)
Authority=Developer ID Certification Authority
Authority=Apple Root CA
TeamIdentifier=<TEAM_ID>
Runtime Version=14.0.0
Sealed Resources version=2 rules=<N> files=<N>

<APP_PATH>: accepted
source=Notarized Developer ID
origin=Developer ID Application: <ORG> (<TEAM_ID>)

<?xml version="1.0"?>
<dict><key>com.apple.security.cs.allow-jit</key><true/> ...
```

合成样例（统一日志与 MDM）：

```text
2026-12-24 08:00:00.123456+0000 0x<ID> Default 0x0 <N> <PROC>: (Security) [com.apple.securityd:keychain] SecItemCopyMatching ...
2026-12-24 08:00:05.000000+0000 0x<ID> Default 0x0 <N> <PROC>: (TCC) [com.apple.TCC:access] Prompting for access to kTCCServiceSystemPolicyAllFiles ...
2026-12-24 08:01:00.000000+0000 0x<ID> Default 0x0 <N> launchd: (launchd) [com.apple.xpc.launchd:service] <LABEL> spawned <BIN_PATH>

Enrolled via DEP: No
MDM enrollment: Yes (User Approved)
MDM server: https://<MDM_HOST>/
```

判读要点：可信应用的 `codesign` 应有完整 `Authority` 链、`TeamIdentifier` 与 `runtime` 标志；若 `flags=0x0`（无硬运行时）、`Authority=Apple Development`/`Developer ID` 签发者与组织异常、`com.apple.security.cs.allow-dyld-environment-variables` 或 `disable-library-validation` 出现在非开发/非插件场景，需复核。`spctl` 拒绝未公证/自签名应用是正常安全行为但下载来源与用户授权需核对；`DYLD_INSERT_LIBRARIES` 仅对无硬运行时或带 `allow-dyld-environment-variables` 的进程有效，观察到该环境变量或异常 `.dylib` 注入需结合父进程与文件来源。Keychain 访问由 `securityd`/`trustd` 日志与 TCC 授权共同呈现，短时大量 `SecItem` 查询或新增授权 ACL 需复核调用进程签名。MDM 未登记或 `User Approved` 为 `No` 表示监管/配置基线可能未落地；描述文件 `RemovalDisallowed=false` 或来源未知的 `PayloadIdentifier` 需与组织 MDM 清单比对。

## 失败或空结果判据

- `log show` 报 `log: invalid predicate` 或 `Expected a ...`：predicate 语法/引号错误，先简化条件逐项验证；`log show` 返回无输出可能是时间窗格式或该子系统无记录，用 `log show --last 5m --style compact | head` 验证日志通道正常。
- 字段显示 `<private>`：私有数据脱敏；需在授权环境使用 root + `--info --debug` 或在 `.logarchive` 上解析，不能把空字段当作无行为。
- 统一日志在升级/重启后已轮转：长期检测需外部采集 `.logarchive` 或 EDR 遥测；缺失属保留策略问题，不是无事件。
- `codesign --verify` 报 `code object is not signed at all`/`a sealed resource is missing or invalid`/`invalid signature`：未签名或签名后文件被修改（重签名/篡改/解包损坏）；`spctl --assess` 返回 `rejected` 时先看原因（`not notarized`、`source=Unnotarized Developer ID`、`no usable signature`），不能直接判定恶意。
- `profiles` 命令报 `There are no profiles` 或权限错误：未登记 MDM/无描述文件或需 root；`system_profiler SPConfigurationProfileDataType` 为空同理，记录为配置状态而非无风险。
- `lsof -p <PID>`/`ps eww` 权限不足或进程已退出无输出：需要 root 或缩短采样间隔；动态库观测必须以运行中进程与加载日志互证，静态 `otool -L` 仅反映声明的依赖列表。
- `security show-keychain-info` 弹出口令或报错时停止交互式输入；改用只读日志与元数据，不在卡内保存凭据。

## 对应事件与日志字段

- 统一日志字段：`timestamp`、`eventType`、`processImagePath`、`processID`、`senderImagePath`、`subsystem`、`category`、`eventMessage`、`signingID`、`teamID`、`cdhash`、`formatString`；`log show --style json` 可机读（字段随版本核对）。相关子系统：`com.apple.securityd`（Keychain/证书访问）、`com.apple.TCC`（隐私权限提示/拒绝）、`com.apple.xpc.launchd`/`com.apple.launchd`（服务与任务启动）、`com.apple.ManagedClient`（MDM/配置描述文件安装与执行）、`com.apple.diskarbitration`（外接/卷事件，按版本核对）、`com.apple.EndpointSecurity`（与已安装 ES 客户端相关，按版本核对）。
- 签名/公证/entitlements：`codesign` 输出 `Identifier`、`TeamIdentifier`、`Authority`、`CDHash`、`flags`、`Runtime Version`；entitlements 键如 `com.apple.security.app-sandbox`、`com.apple.security.cs.disable-library-validation`、`com.apple.security.cs.allow-dyld-environment-variables`、`com.apple.security.cs.allow-unsigned-executable-memory`、`get-task-allow`（开发描述文件）；`pkgutil` 输出 `Status: signed by a developer certificate issued by Apple`、`Authority` 链、`Notarization: trusted`（部分包）；`spctl` 输出 `accepted`/`rejected` 与 `source=...`。
- 持久化与 Keychain：LaunchDaemon/LaunchAgent plist 位于 `/Library/LaunchDaemons`、`/Library/LaunchAgents`、`~/Library/LaunchAgents`、`/System/Library/LaunchDaemons`，键 `Label`、`Program`/`ProgramArguments`、`RunAtLoad`、`KeepAlive`、`UserName`；`sfltool dumpbtm` 后台任务字段随版本核对；`security authorizationdb read system.login.console` 输出登录授权机制链；`security list-keychains`/`show-keychain-info` 给出钥匙串路径与锁定/超时状态。
- MDM：`profiles status -type enrollment` `MDM enrollment`/`MDM server`；`profiles -P` 列表字段 `_name`、`attribute`、`removal_disallowed`；配置描述文件 plist 字段 `PayloadType`、`PayloadIdentifier`、`PayloadUUID`、`PayloadDisplayName`、`PayloadOrganization`、`PayloadRemovalDisallowed`、`PayloadContent`；MDM 命令与安装回执在统一日志 `com.apple.ManagedClient`；设备合规查询字段以 MDM 协议与所用 MDM 平台为准。
- 日志占位符 `<LOG_PATH>`、`<OUT_DIR>`；`.logarchive`、`/var/log/system.log`、`/var/log/install.log`、`/Library/Logs/DiagnosticReports/`（崩溃报告）按授权存放，不写入正式卡。

## 检测规则方向与误报基线

- 规则方向：签名与公证——`codesign` 校验失败、`Authority` 与已知组织不一致、`TeamIdentifier` 突变、`get-task-allow=true` 出现在生产应用、`flags` 失去 `runtime`、entitlements 出现 `disable-library-validation`/`allow-dyld-environment-variables`/`allow-unsigned-executable-memory` 与异常进程组合时告警；`spctl` 拒绝并结合下载来源（quarantine 属性 `xattr -p com.apple.quarantine`，按需查看）判断。动态库——进程加载不在应用 bundle 内、位于 `~/Library`、`/tmp`、`/private/var/folders` 的 `.dylib`，或进程环境含 `DYLD_INSERT_LIBRARIES` 且目标进程带硬运行时（若仍生效需关注降级/未加固）。持久化——新增/修改 LaunchDaemon/LaunchAgent 且 `ProgramArguments` 指向用户可写目录、脚本解释器、`RunAtLoad=true`，或 `sfltool dumpbtm` 出现新后台项。Keychain/TCC——`securityd`/`trustd` 短时高频查询不同条目、`SecItem` 错误大量失败，或 `com.apple.TCC` 权限授予/拒绝事件与用户预期不符；`security authorizationdb` 异常变更需基线比对。MDM——设备未登记、`User Approved` 为 No、未知 `PayloadIdentifier`/描述文件被移除或 `RemovalDisallowed=false`、`com.apple.ManagedClient` 出现非 MDM 服务器下发的描述文件安装。
- 误报基线：开发工具（Xcode、自签/Apple Development 签名应用）、Beta/测试用途 Apple Development/Developer ID 应用、企业内部分发应用、Homebrew 安装的未公证命令行工具、IDE 调试器（`get-task-allow=true`）与远程调试都属于常见合法噪声；用户批准 TCC 弹窗、备份工具访问文件、内部分发工具的钥匙串访问频繁触发 `securityd` 日志；系统与第三方安装器（LaunchDaemon/Agents）更新会写入持久化目录。建议按用户角色（开发/普通/管理）、设备是否受管、应用来源与团队 ID 白名单建立基线，按新出现签名主体/路径/持久化项与时间窗关联告警，避免仅凭单条 `SecItem` 查询或 `spctl rejected` 告警。
- 证据要求：告警样本应同时保留 `sw_vers`、`uname -m`、`codesign`/`spctl` 输出、相关 `.logarchive` 片段、进程树与用户上下文；只在授权终端采集并脱敏序列号、UDID、Apple ID、证书与钥匙串路径中的敏感信息。

## 来源与许可

- 来源：Apple Platform Security Guide <https://support.apple.com/guide/security/welcome/web>；Apple Developer 文档 Code Signing、Hardened Runtime、Notarization、System Extensions、MDM Protocol <https://developer.apple.com/documentation/>；手册页 `codesign(1)`、`spctl(8)`、`log(1)`、`profiles(8)`、`launchctl(1)`、`security(1)`、`sfltool(1)`、`otool(1)`；macOS 统一日志与 `log show` 说明 <https://developer.apple.com/documentation/os/logging>；MITRE ATT&CK T1553.001（Gatekeeper Bypass）、T1547.015（Login Items）、T1555.001（Keychain）、T1574.006（Dynamic Linker Hijacking）。版本：现行公开文档与手册（macOS 12–15）；取得时间：2026-12-24；许可：Apple 文档与手册按其站点/软件许可条款提供，仅作事实核对；适用条件：仅用于授权自有或受管 Mac 终端的只读排查。
- 项目补写部分（命令组合、判据、检测方向与误报基线）：MIT，见 [来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)。
- 证据状态：文档核对（命令、字段与日志子系统按官方文档与手册整理，未在真实 Mac 或靶场运行；上线前按目标 macOS 版本、芯片架构与 `log show`/`profiles` 实际输出核对）。
