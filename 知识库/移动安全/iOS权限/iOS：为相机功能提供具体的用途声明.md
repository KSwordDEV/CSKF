# iOS：为相机功能提供具体的用途声明

示例面向 iOS 15+、Xcode 13+ 的自有应用工程；用途键自 iOS 7.0 提供。将键值放进 Info.plist 的主 dict，填写与实际相机用途相符、用户可见的文本，避免空串或笼统的“需要权限”。

```xml
<!-- 这是 dict 内的键值对；不应把另一个 dict 嵌进主 dict 后再粘贴。 -->
<key>NSCameraUsageDescription</key>
<!-- 用途按本例的离线拍照功能填写；没有该功能的应用不应沿用此声明。 -->
<string>拍摄照片以添加到你正在编辑的本地实验记录。</string>
```

这项配置会改变后续系统权限提示的说明文字。应检查构建后的应用是否仍包含此键，尤其是使用生成式 Info.plist 或多个 target 的工程。用途声明不授予相机访问权，仍须检查运行时授权状态。调用受保护相机接口时，若缺少必要用途声明，系统可能终止应用；是否真正访问硬件须由独立实验确认。示例没有添加录音功能，不能替代 NSMicrophoneUsageDescription。

出处：[NSCameraUsageDescription / Discussion](https://developer.apple.com/documentation/bundleresources/information-property-list/nscamerausagedescription)；[Requesting authorization to capture and save media](https://developer.apple.com/documentation/avfoundation/requesting-authorization-to-capture-and-save-media)。本卡为原创配置，未保存 Apple 文档原文。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：构建后的 Info.plist 包含非空用途键。本次只编写配置，未构建、安装或访问设备；实际权限弹窗与硬件行为未实测。

## 本地参考原文

- Apple媒体采集授权：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Apple媒体采集授权/可读原文.md`；许可未核实，未公开分发。
- Apple相机权限用途说明：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Apple相机权限用途说明/原文.txt`；许可未核实，未公开分发。
