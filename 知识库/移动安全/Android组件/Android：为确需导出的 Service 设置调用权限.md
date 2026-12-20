# Android：为确需导出的 Service 设置调用权限

示例面向 Android API 23–35、target 35 的自有工程及受控调用方，目标 Service 须确有跨应用调用需求。下面是 AndroidManifest.xml 内的两个局部声明：permission 放在 manifest 下，service 放在 application 下。com.example.toy 是实验包名前缀，修改后须核对合并的 AndroidManifest.xml。

```xml
<!-- signature 要求调用方与权限定义应用具有平台认可的相同签名身份；仅声明请求不会自动获权。 -->
<permission
    android:name="com.example.toy.permission.REPORT"
    android:protectionLevel="signature" />
<!-- Service 必须跨应用使用时才导出，同时要求调用方持有上述权限。 -->
<service
    android:name=".ReportService"
    android:exported="true"
    android:permission="com.example.toy.permission.REPORT" />
```

调用方还须在自己的清单声明 uses-permission，并与权限定义应用具有平台认可的相同签名身份；仅由同一开发者控制不足以满足条件。采用密钥轮换的工程，须按目标 Android 版本核对平台兼容性；更换签名身份或权限定义者也会影响兼容性。权限配置会阻断不满足条件的已有调用方。还要检查服务暴露的 Binder 方法是否需要逐方法的对象授权，尤其是读取跨租户记录时。Manifest 入口权限只决定谁可以建立这类服务交互；无需跨应用访问时，直接设 exported=false。

出处：[Restrict interactions / Services 与 custom signature permissions](https://developer.android.com/training/permissions/restrict-interactions)。示例使用平台提供的权限机制。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：未获 REPORT 权限的调用方会在服务启动或绑定入口被系统拒绝；业务对象权限仍须在方法内检查。本次只编写配置，未安装应用、发起 IPC 或进行设备操作，未实测。

## 本地参考原文

- Android限制跨应用交互：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Android限制跨应用交互/原文.html`；许可未核实，未公开分发。
