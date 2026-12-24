# 上游原文：Android 无障碍、覆盖层与安全文档（MASTG + Android Developers + Google Play）

本目录保存 Android 无障碍服务滥用、覆盖层攻击与权限边界相关上游材料：`OWASP/mastg` 仓库的 6 个测试/知识/规则文件（含 `License.md`），以及 Android Developers 与 Google Play 官方文档页面 HTML。所有材料固定到下列提交或抓取日期，仅用于离线核对机制与条款。

## 来源与固定信息

| 来源 | URL / 仓库 | 版本或抓取日期 | 许可/权利说明 |
| --- | --- | --- | --- |
| OWASP MASTG | <https://github.com/OWASP/mastg> | 提交 `eecafaded7676668c97a999b657908ffa3a95836`，取得 2026-12-24 | `CC-BY-SA-4.0`（`owasp-mastg/License.md`）；**独立归档，不并入自写 MIT 内容** |
| Android Developers（无障碍服务指南） | <https://developer.android.com/guide/topics/ui/accessibility/service> | 抓取 2026-12-24 | 官方文档（版权归 Google；页面未声明开放许可） |
| Android Developers（`AccessibilityService` 参考） | <https://developer.android.com/reference/android/accessibilityservice/AccessibilityService> | 抓取 2026-12-24 | 同上 |
| Android Developers（`NotificationListenerService` 参考） | <https://developer.android.com/reference/android/service/notification/NotificationListenerService> | 抓取 2026-12-24 | 同上 |
| Android Developers（权限总览） | <https://developer.android.com/guide/topics/permissions/overview> | 抓取 2026-12-24 | 同上 |
| Android Developers（Tapjacking） | <https://developer.android.com/privacy-and-security/risks/tapjacking> | 抓取 2026-12-24 | 同上 |
| Google Play Console Help（AccessibilityService 政策） | <https://support.google.com/googleplay/android-developer/answer/10964491> | 抓取 2026-12-24 | 官方政策页面（版权归 Google；页面未声明开放许可） |

官方文档页面为托管文档，不是 Git 仓库，没有 commit/tag，以抓取日期固定；版权归 Google，**独立归档，不并入自写 MIT 内容**，仅作离线核对与引用，不再分发。

## 文件说明

`owasp-mastg/`（6 个源文件 + 许可）：

| 相对路径 | 用途 |
| --- | --- |
| `License.md` | CC-BY-SA-4.0 许可全文 |
| `knowledge/android/MASVS-PLATFORM/MASTG-KNOW-0143.md` | Android 14+ 无障碍数据敏感性（`isAccessibilityTool`、`accessibilityDataSensitive`、Android 17 Advanced Protection） |
| `knowledge/android/MASVS-PLATFORM/MASTG-KNOW-0022.md` | 覆盖层攻击类型（tapjacking、Cloak & Dagger、Toast Overlay）与防护/检测 API |
| `tests/android/MASVS-PLATFORM/MASTG-TEST-0035.md` | 覆盖层攻击测试：`filterTouchesWhenObscured`、`FLAG_WINDOW_IS_OBSCURED` 与 API 级别差异 |
| `tests-beta/android/MASVS-PLATFORM/MASTG-TEST-0403.md` | 无障碍数据敏感性 API 静态检查（布局属性与 `setAccessibilityDataSensitive` 调用） |
| `tests-beta/android/MASVS-PLATFORM/MASTG-TEST-0404.md` | 运行时验证：Hook 与 UI hierarchy 核对敏感视图的保护状态 |
| `rules/mastg-android-accessibility-data-sensitive.yaml` | Semgrep 规则：检测 `setAccessibilityDataSensitive(2/NO)`、`setFilterTouchesWhenObscured` 与 XML 属性 |

`android-*.html` / `googleplay-accessibility-policy.html`：

| 文件 | 用于核对的条款 |
| --- | --- |
| `android-accessibility-service-guide.html` | 创建 `AccessibilityService`、清单 `BIND_ACCESSIBILITY_SERVICE` 权限、`onAccessibilityEvent`、`android:canRetrieveWindowContent`/`canPerformGestures`、`typeAllMask` 资源开销提示 |
| `android-accessibility-service-reference.html` | `dispatchGesture`、`getRootInActiveWindow`、`getWindows`、`performGlobalAction`、`onAccessibilityEvent`、`takeScreenshot` 等 API 参考 |
| `android-notification-listener.html` | `NotificationListenerService` 声明方式（`BIND_NOTIFICATION_LISTENER_SERVICE` + `SERVICE_INTERFACE`）、`onNotificationPosted`、`cancelNotification` |
| `android-permissions-overview.html` | 安装时/运行时/特殊权限分类与 protection level 说明；`BIND_ACCESSIBILITY_SERVICE` 的具体风险分级见 `MASTG-KNOW-0017.md`（未单独复制，正文标「写卡时核对」） |
| `android-tapjacking.html` | Tapjacking 定义、全遮挡/部分遮挡、`setFilterTouchesWhenObscured(true)` 与 `android:filterTouchesWhenObscured="true"` |
| `googleplay-accessibility-policy.html` | Google Play 限制 `AccessibilityService` API 与 `isAccessibilityTool`，禁用其他用途声明；要求显著披露与同意 |

未取得并排除的材料：未收录任何 Android 银行木马/间谍软件样本、APK、控制端配置或真实 C2 地址；动态行为分析只描述隔离实验环境下的观测面与遥测字段，不提供样本获取或规避检测步骤。

## 校验

`SHA256SUMS.txt` 为本目录全部 13 个上游文件（不含本 README 与 `SHA256SUMS.txt`）的 SHA-256，路径相对本目录。复验方式（在 `上游原文/` 目录下）：

```text
# Git Bash / Linux
sha256sum -c SHA256SUMS.txt

# 仅 Python 的 Windows 环境
python -c "import hashlib,pathlib; root=pathlib.Path('.'); lines=[l.split('  ',1) for l in pathlib.Path('SHA256SUMS.txt').read_text(encoding='utf-8').splitlines()]; bad=[p for h,p in lines if hashlib.sha256((root/p).read_bytes()).hexdigest()!=h]; print(len(lines),'files; mismatches:',len(bad))"
```

生成时间为 2026-12-24；未安装 APK、未启用真实无障碍服务、未运行任何恶意样本。
