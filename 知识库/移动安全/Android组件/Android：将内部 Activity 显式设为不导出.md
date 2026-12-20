# Android：将内部 Activity 显式设为不导出

示例面向 Android 12+、targetSdkVersion 31+，以 target 35 自有工程为配方。目标 Activity 须仅供应用内部启动，没有桌面入口。将声明放进 AndroidManifest.xml 的 application 节，类名替换为项目里的内部页面。

```xml
<!-- 此页面没有跨应用入口，不应带 MAIN/LAUNCHER 过滤器。 -->
<!-- exported=false 让系统拒绝普通外部应用直接启动此页面。 -->
<activity
    android:name=".InternalReportActivity"
    android:exported="false" />
```

审查最终 merged manifest，确认依赖库或 product flavor 是否改变 exported 值。targetSdkVersion >= 31 的应用若 activity、service 或 receiver 带 intent-filter，必须显式声明 exported；桌面启动 Activity 通常需要 true，不能统一按此例关闭。发布后，已有外部深链或跨应用调用可能失效，因此须先核对调用方。false 仍有同 UID、特权系统组件等平台例外；组件可见性和业务数据授权须分别检查。

出处：[activity-element 的 android:exported](https://developer.android.com/guide/topics/manifest/activity-element#exported)；[Android 12 / Safer component exporting](https://developer.android.com/about/versions/12/behavior-changes-12#exported)。本例为原创配置，2026-12-20 核对文档。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：普通外部应用不能直接启动此内部 Activity。本次未构建、安装或启动组件，未实测。

## 本地参考原文

- [Android12行为变化：全文](../../参考资料/引用原文/Android12行为变化/原文.html)
- Android活动清单元素：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Android活动清单元素/原文.html`；许可未核实，未公开分发。
