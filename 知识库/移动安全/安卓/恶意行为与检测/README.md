# Android 无障碍服务滥用、银行木马与移动恶意样本动态行为（R-AUDIT-66）

对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 第 122 行，覆盖 Android 无障碍服务权限与滥用面、覆盖层/短信/通知拦截、银行木马常见行为链、样本隔离动态分析与检测遥测。上游原文归档见 [上游原文/README.md](上游原文/README.md)，逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

证据状态：**文档核对**。对照 OWASP MASTG 固定提交的 Android 平台知识/测试/规则与 2026-12-24 抓取的 Android Developers、Google Play 官方文档核对 API、权限、政策与检测字段；未安装或运行任何银行木马/恶意 APK，未在设备上启用无障碍服务，未执行动态行为分析。样本行为链只作为隔离实验观测模型，不提供样本获取、传播或规避检测步骤。

## 1. 机制与材料拆解

### 1.1 无障碍服务权限与滥用面

- **服务声明与绑定权限**：[android-accessibility-service-guide.html](上游原文/android-accessibility-service-guide.html) 的示例清单要求 `android:permission="android.permission.BIND_ACCESSIBILITY_SERVICE"`，并展示 `android:accessibilityEventTypes="typeAllMask"`、`android:accessibilityFlags="flagDefault|flagRequestFingerprintGestures|flagRequestAccessibilityButton"`、`android:canRetrieveWindowContent="true"`、`android:canPerformGestures="true"` 与 `android:settingsActivity`。指南说明必须通过 `BIND_ACCESSIBILITY_SERVICE` 严格限制只有系统可以绑定服务，并提醒 `using typeAllMask can be resource intensive`，因为系统会把所有 accessibility event 通知给应用。
- **事件与界面操作能力**：[android-accessibility-service-reference.html](上游原文/android-accessibility-service-reference.html) 列出 `onAccessibilityEvent`、`onInterrupt`、`getRootInActiveWindow`、`getWindows`、`performGlobalAction`、`dispatchGesture`、`takeScreenshot` 等 API；`dispatchGesture` 可向触摸屏派发手势，`getRootInActiveWindow`/`getWindows` 可读取活动窗口与节点层级，`performGlobalAction` 执行全局动作。这些能力组合后等价于「读取屏幕内容 + 模拟用户点击 + 读取/操作其他应用界面」。
- **权限风险定位**：[MASTG-KNOW-0143.md](上游原文/owasp-mastg/knowledge/android/MASVS-PLATFORM/MASTG-KNOW-0143.md) 与 [MASTG-TEST-0403.md](上游原文/owasp-mastg/tests-beta/android/MASVS-PLATFORM/MASTG-TEST-0403.md) 写明：`Malware often tricks users into enabling its accessibility service so it can capture typed credentials or one-time codes, read sensitive data shown on screen, or tap buttons such as payment confirmations on the user's behalf.` 测试关注应用是否正确配置无障碍数据敏感性，以及任何启用的 accessibility service 是否可读取敏感视图。
- **Android 14+ 缓解与平台政策**：[MASTG-KNOW-0143.md](上游原文/owasp-mastg/knowledge/android/MASVS-PLATFORM/MASTG-KNOW-0143.md) 说明 Android 14（API 34）引入无障碍数据敏感性：应用可在 `AccessibilityServiceInfo` 配置 `android:isAccessibilityTool="true"`，或对 `View` 设置 `android:accessibilityDataSensitive` / `setAccessibilityDataSensitive`（`ACCESSIBILITY_DATA_SENSITIVE_AUTO`/`YES`/`NO`）与 Jetpack Compose `isSensitiveData`；非 accessibility tool 的无障碍服务不能读取这些视图或执行动作，Android 16（API 36）起还拦截 `AccessibilityService.dispatchGesture` 注入的模拟触摸，Android 17 的 Advanced Protection 将 `AccessibilityService` API 限制为经认证的 accessibility tools。[googleplay-accessibility-policy.html](上游原文/googleplay-accessibility-policy.html) 说明 Google Play 仅允许以帮助残障人士为主要目的的服务声明 `isAccessibilityTool`，其他用途需显著披露与同意且可能被拒/被 Play Protect 拦截。检测核对时要把这些官方保护点与旧版 Android 的暴露面分开。

### 1.2 覆盖层、通知与短信拦截

- **覆盖层攻击**：[MASTG-KNOW-0022.md](上游原文/owasp-mastg/knowledge/android/MASVS-PLATFORM/MASTG-KNOW-0022.md) 将屏幕覆盖分为 tapjacking、Cloak & Dagger（滥用 `SYSTEM_ALERT_WINDOW` 与/或 `BIND_ACCESSIBILITY_SERVICE` 影响 Android 5.0–7.1）、Toast Overlay（CVE-2017-0752，Android 8.0 修复），并列举 MazorBot、BankBot、MysteryBot 等利用覆盖层攻击银行类应用。防护 API 包括 `HIDE_OVERLAY_WINDOWS`/`setHideOverlayWindows(boolean)`、`android:filterTouchesWhenObscured`/`setFilterTouchesWhenObscured(boolean)`、`onFilterTouchEventForSecurity`；检测 API 包括 `FLAG_WINDOW_IS_OBSCURED` 与 `FLAG_WINDOW_IS_PARTIALLY_OBSCURED`。
- **Tapjacking 官方定义**：[android-tapjacking.html](上游原文/android-tapjacking.html) 说明攻击者通过覆盖层遮挡 UI 诱使用户点击安全相关控件，分为全遮挡与部分遮挡；缓解方式为 `View.setFilterTouchesWhenObscured(true)` 或布局属性 `android:filterTouchesWhenObscured="true"`。测试用例 [MASTG-TEST-0035.md](上游原文/owasp-mastg/tests/android/MASVS-PLATFORM/MASTG-TEST-0035.md) 补充从 Android 8.0（API 26）起 `SYSTEM_ALERT_WINDOW` 的 `TYPE_APPLICATION_OVERLAY` 窗口始终位于 `TYPE_SYSTEM_OVERLAY`/`TYPE_SYSTEM_ALERT` 之上，因此旧版 PoC 不能直接套用到新版本。
- **通知监听**：[android-notification-listener.html](上游原文/android-notification-listener.html) 要求 `NotificationListenerService` 在清单中声明 `android.permission.BIND_NOTIFICATION_LISTENER_SERVICE` 并带 `SERVICE_INTERFACE` intent filter，核心回调为 `onNotificationPosted(StatusBarNotification sbn, RankingMap rankingMap)`；可读取应用通知内容（包括推送中的验证码/交易提醒等，取决于通知可见性设置），并可通过 `cancelNotification` 等方法操作通知。合法的智能手表/耳机伴侣应用与被滥用监听在 API 层面相同，需按包来源、权限组合与用户启用意图判断。
- **短信/通话权限**：[android-permissions-overview.html](上游原文/android-permissions-overview.html) 区分安装时权限、运行时权限、特殊权限（`appop`）与 protection level；`RECEIVE_SMS`、`READ_SMS`、`SEND_SMS`、`READ_PHONE_STATE` 属于危险运行时权限，`BIND_ACCESSIBILITY_SERVICE`/`SYSTEM_ALERT_WINDOW` 属特殊高敏面（具体权限分级表与 API 级别差异「写卡时核对」）。短信验证码拦截的滥用面包括申请上述运行时权限、默认短信角色或读取通知内验证码；应用侧缓解包括 SMS Retriever API 与无障碍数据敏感性。

### 1.3 银行木马常见行为链（隔离分析模型）

下表只用于在授权隔离环境中设计遥测与判断，不是攻击步骤：

| 阶段 | 典型可观察行为 | 隔离观测手段 |
| --- | --- | --- |
| 初始安装与诱导 | 侧载/伪装应用请求启用无障碍、通知监听、悬浮窗或短信权限；界面提示用户到系统设置开启 | 记录安装来源、首启界面、权限请求时序；自建无害模拟 APK 复现权限提示 |
| 保持运行与隐藏 | 请求忽略电池优化、前台服务/自启动、隐藏桌面图标、禁用自身通知 | `dumpsys package`、`dumpsys activity services`、`adb shell cmd package resolve-activity` |
| 前台应用监控 | 通过 `AccessibilityEvent` 的 `TYPE_WINDOW_STATE_CHANGED`/`TYPE_WINDOW_CONTENT_CHANGED` 识别 `<TARGET_PACKAGE>`，读取节点文本 | 记录事件类型、包名/类名、时间戳；用自建测试 Activity 观察触发条件 |
| 凭据与验证码采集 | 读取无障碍节点、悬浮窗钓鱼、监听 `NotificationListenerService` 通知、拦截/读取短信 OTP | 记录覆盖窗口生命周期、通知回调、短信权限调用与 UI 节点访问；隔离环境不外传 |
| 自动操作 | 使用 `dispatchGesture`/`performGlobalAction` 模拟点击确认/转账/授权按钮 | 对比 Android 14/16/17 保护开关与用户手势来源（模拟手势 vs 真实触摸） |
| 外传与指令 | 通过 HTTP(S)、WebSocket、消息队列或云 API 访问 `<C2_HOST>:<C2_PORT><URI>` 拉取指令/上传数据 | 隔离代理/PCAP/DNS 日志记录域名、SNI、请求周期与数据量；不连接真实外部地址 |

行为判断要结合系统版本（Android 14/16/17 保护差异）、权限组合、前台包名和网络五元组，不单凭某个权限存在就判为恶意；`MASTG-KNOW-0143.md` 明确指出 accessibility tool 声明受 Play 政策限制，非工具类应用申请该声明本身是审查线索。

### 1.4 样本隔离动态分析环境

- **环境边界**：使用一次性干净模拟器/测试机与自建测试 APK，不插入个人 SIM、不登录个人账号、不安装真实网银/通讯应用；网络接入隔离虚拟网段（`10.0.0.0/8`、`172.16.0.0/12`、`192.168.0.0/16` 或本地回环模拟端点），配置本地 DNS/代理与本地模拟 C2 接收器，禁止出公网。分析前后做快照/恢复，产物只保留脱敏日志与截图。
- **只读查询示例**（在隔离模拟器/测试设备上执行）：

```bash
# 查看已启用无障碍服务与系统调试状态
adb shell settings get secure enabled_accessibility_services
adb shell dumpsys accessibility
# 查看通知监听器与通知服务状态（脱敏截取）
adb shell settings get secure enabled_notification_listeners
adb shell dumpsys notification --noredact
# 查看悬浮窗 appop、包权限与当前窗口层级
adb shell appops get <PACKAGE_NAME> SYSTEM_ALERT_WINDOW
adb shell dumpsys package <PACKAGE_NAME> | grep -E "requested permissions|install permissions|runtime permissions"
adb shell dumpsys window windows | grep -E "mCurrentFocus|Window #|Application Overlay"
# 采集事件日志与网络/DNS 日志（输出另存隔离主机）
adb logcat -b events -d > <EVENT_LOG_FILE>
```

- **动态观测点**：无障碍事件（`TYPE_WINDOW_STATE_CHANGED`、`TYPE_VIEW_CLICKED` 等可能被 `onAccessibilityEvent` 处理的事件）、`AccessibilityNodeInfo` 节点读取、`dispatchGesture` 手势注入、通知回调 `onNotificationPosted`、短信权限使用、悬浮窗创建与销毁、包安装/隐藏图标/电池优化豁免、后台网络连接。未实际执行前，事件字段名与日志格式标「写卡时核对」。

## 2. 检测观测与核对清单

| 信号 | 日志/事件/查询字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| 非系统应用启用无障碍服务且声明读取窗口/手势 | `settings secure enabled_accessibility_services`、`dumpsys accessibility`、服务清单 `android:canRetrieveWindowContent`/`canPerformGestures`、`isAccessibilityTool` | TalkBack、Switch Access、语音控制、密码管理器与测试自动化工具（UIAutomator/Appium）可能合法使用；需按包来源、商店签名和用户启用记录收敛 | 写卡时核对（移动端 ATT&CK） |
| 覆盖层窗口与触控过滤缺失 | `dumpsys window` 的 `TYPE_APPLICATION_OVERLAY`/悬浮窗、`appops get <PACKAGE_NAME> SYSTEM_ALERT_WINDOW`、应用内 `FLAG_WINDOW_IS_OBSCURED` 检查结果 | 聊天气泡、录屏、画中画、系统提示与合法悬浮窗会产生相同窗口类型；需结合前台应用与窗口内容 | 写卡时核对 |
| 通知监听器读取/取消通知 | `settings secure enabled_notification_listeners`、`dumpsys notification`、服务声明 `BIND_NOTIFICATION_LISTENER_SERVICE` 与 `onNotificationPosted` 触发 | 手表/手环伴侣、车机通知同步、自动化工具会合法监听；关注是否同时申请无障碍/短信/悬浮窗等高敏组合 | 写卡时核对 |
| 短信/通话危险权限组合或默认短信角色 | `dumpsys package <PACKAGE_NAME>` 的 runtime permissions、`role`/默认短信应用状态、权限授予审计 | 短信备份、双因素验证、通讯录类应用可合法持有；按应用功能与实际调用判断 | 写卡时核对 |
| 银行/支付类前台包监控与模拟手势 | 无障碍事件时间序列（包名/类名/事件类型）、`dispatchGesture` 调用记录、Android 16+ 模拟触摸拦截日志 | 用户真实触摸、无障碍工具正常导航与测试脚本也会触发；需关联目标包与自动化链路 | 写卡时核对 |
| 复合并发外传与隐藏/保持运行 | 安装来源、隐藏图标/前台服务/电池优化豁免、DNS/SNI/代理日志与 `<C2_HOST>:<C2_PORT><URI>` 周期访问 | 正常企业 MDM、推送保活、统计 SDK 也会周期性联网；需按证书、域名基线与数据内容判断 | 写卡时核对 |

核对清单（隔离环境、自建测试 APK、无个人数据）：

- [ ] 固定 Android API 级别（至少覆盖 14、16 与更低版本对照）、厂商 ROM、安全补丁与测试 APK 哈希；记录无障碍/通知/悬浮窗/短信权限初始状态。
- [ ] 用 MASTG 规则与动态 Hook 对照验证 `setAccessibilityDataSensitive`、`setFilterTouchesWhenObscured`、`filterTouchesWhenObscured` 与 UI hierarchy 中 `isAccessibilityDataSensitive` 的实际值（测试方法见 [MASTG-TEST-0404.md](上游原文/owasp-mastg/tests-beta/android/MASVS-PLATFORM/MASTG-TEST-0404.md)）。
- [ ] 在隔离网络抓取 DNS/代理/PCAP，确认样本是否外传、外传字段与周期；不把本地模拟端点流量当作真实 C2 证据。
- [ ] 记录每个信号对应的误报场景（合法辅助工具、MDM、系统 UI、测试自动化），检测规则先在测试机校准再落卡。
- [ ] 不运行未知来源样本于联网主机；分析结束后恢复快照、删除样本与未脱敏日志，不保存真实账号、真实短信或真实 C2 地址。

## 3. 来源与许可

- 上游仓库与固定提交（取得时间均为 2026-12-24）：
  - `OWASP/mastg`，<https://github.com/OWASP/mastg>，提交 `eecafaded7676668c97a999b657908ffa3a95836`，许可 CC-BY-SA-4.0（[上游原文/owasp-mastg/License.md](上游原文/owasp-mastg/License.md)）；库内选取 6 个知识/测试/规则文件与许可证，见 [上游原文/README.md](上游原文/README.md)。
- 官方文档页面（抓取日期 2026-12-24，非 Git 仓库无 commit/tag）：
  - Android Developers：Create an accessibility service <https://developer.android.com/guide/topics/ui/accessibility/service>、`AccessibilityService` <https://developer.android.com/reference/android/accessibilityservice/AccessibilityService>、`NotificationListenerService` <https://developer.android.com/reference/android/service/notification/NotificationListenerService>、Permissions overview <https://developer.android.com/guide/topics/permissions/overview>、Tapjacking <https://developer.android.com/privacy-and-security/risks/tapjacking>；Google Play：Use of the AccessibilityService API <https://support.google.com/googleplay/android-developer/answer/10964491>。
- 许可：MASTG 为 CC-BY-SA-4.0 非 MIT 许可，**独立归档，不并入自写 MIT 内容**；Android Developers 与 Google Play 页面版权归 Google，页面未声明开放许可，**独立归档，不并入自写 MIT 内容**，仅作离线核对与引用。本文中文补写为项目原创、采用 MIT 许可。
- 适用条件：仅用于授权移动安全评估、恶意样本隔离分析与自建测试应用；不提供真实恶意 APK、真实 C2 地址、样本获取/传播或规避检测步骤；未运行任何样本或无障碍服务。
- 证据状态：**文档核对**。
- 相邻资料：[安卓目录](../README.md)、[权限模型](../权限模型/README.md)、[应用加固与检测](../应用加固与检测/README.md)、[逆向分析](../逆向分析/README.md)。
