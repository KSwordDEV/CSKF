# Apple Developer：相机用途声明与 AVFoundation 授权状态

资料由 Apple Inc. 发布，授权文章为 https://developer.apple.com/documentation/avfoundation/requesting-authorization-to-capture-and-save-media 。本库只保留地址、核对摘要和原创卡，未保存或改写原页正文，未落盘 HTML 或 DocC JSON。

2026-12-20 核对时，DocC 数据的 legalNotices 标为 Copyright 2026 Apple Inc. All rights reserved，并指向 Apple 站点条款，登记名为 LicenseRef-Apple-Site-Terms。Content 节及产品资料使用条款限制复制、发布和修改，未发现本次页面的通用开放归档许可；原创卡仅引用 API 事实和定位。条款地址：https://www.apple.com/legal/internet-services/terms/site.html 。

除授权文章外，参考范围还包括 https://developer.apple.com/documentation/bundleresources/information-property-list/nscamerausagedescription 。不收 SDK 和应用二进制、其他 Apple 文档整站、设备访问、进程附加或证书校验绕过材料。原创示例面向 iOS 15+、Swift 5.5+、Xcode 13+；相机硬件行为仍需获真实授权后的独立实验，本批未执行。

既有核对记录显示，NSCameraUsageDescription 的 DocC 地址 https://developer.apple.com/tutorials/data/documentation/bundleresources/information-property-list/nscamerausagedescription.json 返回 200，含 legalNotices、iOS introducedAt 7.0 和用途字符串定义。授权文章的 DocC 地址 https://developer.apple.com/tutorials/data/documentation/avfoundation/requesting-authorization-to-capture-and-save-media.json 返回 200，含授权检查、notDetermined、requestAccess(for:completionHandler:) 及采集前请求权限的说明。旧 capture_setup/requesting_authorization_to_capture_and_save_media 路径会跳转到当前文章。

