# Android Developers：组件可见性、权限和 ADB 包元数据

资料由 Google / Android Developers 发布，入口为 https://developer.android.com/ 。本次只登记链接、许可核对结果和原创短例，未保存上游页面，也未批量归档正文。

2026-12-20 核对的许可涉及 Apache-2.0 和 CC-BY-2.5，具体页面的适用范围仍待确认。许可页的 All other site content 上下文将文档及其中代码列为 Apache 2.0，将其他站点内容列为 CC BY 2.5，并保留抽取源码文档等例外。尚未逐页确认页脚和例外归属；原创短例保留原页及小节定位。许可页：https://developer.android.com/license 。

选定参考页面为 https://developer.android.com/guide/topics/manifest/activity-element#exported、https://developer.android.com/about/versions/12/behavior-changes-12#exported、https://developer.android.com/training/permissions/restrict-interactions、https://developer.android.com/guide/topics/permissions/overview、https://developer.android.com/tools/adb#pm 。不收 static/**、reference/**、APK 和 SDK 二进制，也不收证书校验绕过、签名破解及密码分析材料。

组件显式导出的参考重点为 targetSdkVersion >= 31，运行时权限检查面向 API 23+；ADB 包查询示例限定 Android 12–15 实验模拟器，实际平台差异须复核。activity-element 说明 android:exported=true 允许外部启动，false 限制至同应用、同 UID 或特权系统组件，android:permission 另行限制调用方。Android 12 的 Safer component exporting 节要求：target Android 12 且带 intent filter 的 activity/service/receiver 必须显式声明 android:exported。

Restrict interactions with your app's services 节说明 service 的 android:permission 在 startService/stopService/bindService 时检查。ADB 的 Call package manager (pm) 表列出 list packages 的 -f、-i、--user 选项，以及 path package 查询。

