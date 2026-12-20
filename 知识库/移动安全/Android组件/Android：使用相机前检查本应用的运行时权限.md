# Android：使用相机前检查本应用的运行时权限

以下 Java 方法属于自有 Activity，面向 Android API 23+，配方以 API 35 为上界，不推断未来权限变化。清单须已声明 android.permission.CAMERA，依赖 androidx.core:core，版本由宿主项目锁定。函数只查询 Activity Context 对应应用的当前相机授权状态，不弹权限窗口，也不启动相机。

```java
// 输入：系统当前授予本应用的 CAMERA 权限；返回 false 时调用方必须停止相机流程。
boolean canUseCamera() {
    // ContextCompat 在不同 API 版本上提供统一检查入口；this 是 Activity Context。
    int grant = androidx.core.content.ContextCompat.checkSelfPermission(
        this, android.Manifest.permission.CAMERA);
    // 精确比较 GRANTED；用户拒绝、撤回或尚未授权都不能继续采集。
    return grant == android.content.pm.PackageManager.PERMISSION_GRANTED;
}
```

应在用户选择相机功能时再决定是否请求权限，并在拒绝分支提供替代路径；不能长期复用一次成功的检查结果。函数检查的是本应用权限，不检查 Binder 调用方权限，不能替代导出服务的调用方授权。

出处：[Permissions overview / Runtime permissions](https://developer.android.com/guide/topics/permissions/overview#runtime)；[Restrict interactions / Check another app's permissions](https://developer.android.com/training/permissions/restrict-interactions)。代码为本库原创。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：已授权时返回 true，其他状态返回 false；调用方据此停止或继续后续独立流程。本次未编译或连接设备，未实测。

## 本地参考原文

- [Android权限概览：全文](../../参考资料/引用原文/Android权限概览/原文.html)
- Android限制跨应用交互：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Android限制跨应用交互/原文.html`；许可未核实，未公开分发。
