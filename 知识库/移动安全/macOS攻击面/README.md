# macOS 攻击面

本专题回应 RED-HANDOFF 扩展研究方向中「特定环境与新兴攻击面」组的研究问题：TCC、SIP/SSV、Keychain、XPC/Mach、launchd、Endpoint Security、Apple Silicon、MDM 与配置描述文件。

本页为项目补写的研究专题说明，证据状态为 **文档核对**。正文用于组织资料、核对机制与制定授权环境检查步骤；未归档上游原文，未在真实目标执行，也不把规划、来源报告或静态说明当作实测结论。

## 核心问题拆解

- TCC、SIP/SSV、Keychain、XPC/Mach、launchd、Endpoint Security、Apple Silicon、MDM 与配置描述文件

- 记录条件：组件或系统版本、主体与权限、配置来源、触发输入、失败结果和恢复方式。
- 核对面：正常路径、边界输入、拒绝路径、部分成功/超时以及策略或配置变更后的行为。

## 机制与参与方

macOS 攻击面由 TCC 隐私权限、SIP/SSV、代码签名与沙箱、XPC/Mach、launchd、Endpoint Security 和 MDM 配置共同决定。核对时记录系统版本、Apple Silicon 架构、签名与描述文件状态，区分用户同意、系统策略和服务端授权。

| 参与方或组件 | 主要作用 | 核对问题 |
| --- | --- | --- |
| TCC 与隐私权限 | 控制屏幕录制、辅助功能、完全磁盘访问等 | 数据库保护、用户同意、重置与服务归属 |
| SIP/SSV 与启动链 | 保护系统卷、快照与启动策略 | 受保护路径、恢复模式和配置变更条件 |
| 签名与沙箱 | entitlements、hardened runtime、公证与沙箱 | Team ID、例外 entitlement 和插件加载 |
| XPC/launchd | 进程间通信、服务注册和自动启动 | audit token、代码签名校验与 Mach 服务权限 |
| Endpoint Security/MDM | 端点监控、系统扩展和配置描述文件 | 授权、客户端状态、PPPC 与设备管理范围 |

## 常见失效与判断误区

- 把 TCC 用户授权当作服务端权限，忽略应用沙箱与系统策略的叠加。
- 只查看进程路径，不核对代码签名、Team ID 和 entitlements。
- 忽略系统扩展、Endpoint Security 客户端或 MDM 描述文件带来的权限变化。
- 在 Intel 与 Apple Silicon、不同 macOS 版本间直接复用行为结论。

## 观测与取证字段

- TCC 授权记录、系统日志、统一日志（Unified Log）与隐私拒绝事件。
- 代码签名、entitlements、notarization、Gatekeeper 与 quarantine 状态。
- XPC 连接、launchd 服务、系统扩展和 Endpoint Security 客户端状态。
- MDM 注册、配置描述文件、PPPC 和软件更新记录。

记录时同时保存时间来源、主体标识、对象标识、策略/版本、请求或会话标识和结果；跨主机或跨云调查先校验时钟与时区。日志缺失时先检查采集配置、过滤规则和版本，再判断为未发生。

## 授权环境验证步骤

1. 在隔离测试 Mac 或虚拟机记录 macOS 版本、架构、SIP 和签名基线。
2. 用自建签名测试应用核对 TCC、沙箱、entitlements 与 XPC 校验。
3. 检查 MDM 描述文件和系统扩展配置对应用权限的实际影响。
4. 记录恢复：卸载测试应用、删除描述文件、重置测试授权并核对日志。

验证前确认书面授权、隔离环境和快照；只生成合成身份与测试数据。每一步记录前置条件、实际观察、失败分支和恢复结果。

## 资料线索

以下为公开文档、标准或工具的检索线索，正式引用前核对版本、条款与许可：

- Apple Platform Security、macOS 安全与隐私控制官方文档
- Apple Developer 代码签名、entitlements、notarization 与 Endpoint Security 文档
- Objective-See 等公开 macOS 安全研究（按许可核对）
- MITRE ATT&CK macOS 技术与 NIST macOS 安全配置资料

## 目录关系

- [上级方向](../README.md)
- 本专题属于 [RED-HANDOFF.md](../../../RED-HANDOFF.md) 候选研究方向的交付入口。

## 来源与适用

本页为项目补写内容，采用 MIT 许可；编写日期 2026-12-24，作者 WangWei_CM。材料依据为 RED-HANDOFF 表格中的研究问题及上列公开标准/文档线索，未保存第三方原文；引用或再分发第三方资料时遵循其原许可。

## 既有材料

- [dylib注入与加载链](dylib注入与加载链/README.md)：既有专题，整理 dyld 环境变量、搜索路径、签名与 hardened runtime 影响。

<!-- red-candidate-topics:start -->

## 扩展研究方向专题（2026-12-24）

以下专题来自 [RED-HANDOFF.md](../../../RED-HANDOFF.md) 的扩展研究候选方向，已交付为独立说明；证据状态为文档核对。

- [macOS应用权限与管理](macOS应用权限与管理/README.md)：TCC、entitlement、沙箱、系统扩展和MDM配置怎样共同决定应用能力；升级及配置变更如何审计？
- [主机更新与恢复状态](主机更新与恢复状态/README.md)：补丁、重启、休眠、快照回滚和策略同步怎样影响防护与日志；如何区分版本差异和环境异常？
- [TCC 与隐私权限](TCC与隐私权限/README.md)：TCC 数据库、服务、应用授权、用户同意、Full Disk Access、屏幕录制、辅助功能、TCC.db 保护、TCC 绕过与版本差异。
- [Entitlements、沙箱与签名](Entitlements与沙箱/README.md)：entitlements、hardened runtime、notarization、Gatekeeper、quarantine、代码签名、Team ID、公证、沙箱容器、临时例外。
- [SIP、SSV 与系统卷](SIP与系统卷/README.md)：SIP、Signed System Volume、受保护路径、快照、恢复模式、配置变更与失败条件。
- [XPC、Mach 端口与进程间通信](XPC与Mach端口/README.md)：XPC 服务、Mach 端口、audit token、代码签名校验、进程权限、launchd 服务、授权。
- [Keychain 与本地凭据](Keychain与本地凭据/README.md)：Keychain、iCloud Keychain、访问控制、ACL、钥匙串项、应用沙箱、导出、密码与令牌存储。
- [Endpoint Security 与系统扩展](EndpointSecurity与扩展/README.md)：ES framework、endpoint security 客户端、系统扩展、kext、DriverKit、授权、防护与日志。
- [Apple Silicon 与 Rosetta](AppleSilicon与启动链/README.md)：ARM64e、PAC、指针认证、Rosetta 2、通用二进制、安全启动、Local Policy、恢复模式、启动链。
- [MDM、配置描述文件与设备管理](MDM与设备管理/README.md)：MDM 注册、配置描述文件、PPPC、隐私偏好、软件更新、远程锁定、丢失模式、企业应用与证书。

<!-- red-candidate-topics:end -->

<!-- kb-navigation:start -->

- [dylib注入与加载链/](dylib注入与加载链/README.md)

<!-- kb-navigation:end -->
