# Entitlements、沙箱与签名

本专题回应 RED-HANDOFF 扩展研究方向中「macOS 攻击面」组的研究问题：entitlements、hardened runtime、notarization、Gatekeeper、quarantine、代码签名、Team ID、公证、沙箱容器、临时例外。

本页为项目补写的研究专题说明，证据状态为 **文档核对**。正文用于组织资料、核对机制与制定授权环境检查步骤；未归档上游原文，未在真实目标执行，也不把规划、来源报告或静态说明当作实测结论。

## 核心问题拆解

- entitlements、hardened runtime、notarization、Gatekeeper、quarantine、代码签名、Team ID、公证、沙箱容器、临时例外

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

- [上级分组](../README.md)
- 本专题属于 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 候选研究方向的交付入口。

## 来源与适用

本页为项目补写内容，采用 MIT 许可；编写日期 2026-12-24，作者 WangWei_CM。材料依据为 RED-HANDOFF 表格中的研究问题及上列公开标准/文档线索，未保存第三方原文；引用或再分发第三方资料时遵循其原许可。
