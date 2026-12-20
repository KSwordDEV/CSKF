# iOS：区分相机授权的四种状态

这是面向 iOS 15+、Swift 5.5+、Xcode 13+ 的原创函数，依赖 AVFoundation。Info.plist 须已包含 NSCameraUsageDescription；用户主动选择拍照功能后，由主线程调用，传入 Bool 回调。函数只报告相机权限是否可用，不启动采集会话；notDetermined 分支在实际调用时可能触发系统权限提示。

```swift
import AVFoundation

func cameraAllowed(_ done: @escaping (Bool) -> Void) {
    switch AVCaptureDevice.authorizationStatus(for: .video) {
    case .authorized:
        done(true) // 用户已允许；后续仍需单独检查设备和会话配置。
    case .notDetermined:
        // 仅首次未决定时申请；回调线程不保证是主线程。
        AVCaptureDevice.requestAccess(for: .video) { allowed in
            // 统一切主线程，调用方可以在回调里安全更新界面。
            DispatchQueue.main.async { done(allowed) }
        }
    case .denied, .restricted:
        done(false) // 拒绝或系统策略限制时停止相机流程，不循环弹申请。
    @unknown default:
        done(false) // 未来状态先按不可用处理，待 SDK 升级时复核。
    }
}
```

主线程调用这一前提可让同步分支和异步分支的回调都保持在主线程。返回 true 只表示权限条件满足，设备和会话配置仍须另行检查。

出处：[Requesting authorization / Check for authorization status](https://developer.apple.com/documentation/avfoundation/requesting-authorization-to-capture-and-save-media)。例子独立编写，API 名称与状态经官方 DocC 数据核对。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：已允许或新获准时回调返回 true，其他状态返回 false。本次未编译、请求权限或连接设备，未实测。

## 本地参考原文

- Apple媒体采集授权：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Apple媒体采集授权/可读原文.md`；许可未核实，未公开分发。
