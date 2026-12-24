# macOS 安全

本目录用于整理 macOS 主机安全、隐私授权、钥匙串、launchd/XPC 与系统完整性保护的排查和测试材料。当前提供命令卡与代码卡入口，后续机制说明按实际验证范围逐步补充。

## 命令卡

- [macOS 命令卡](./命令卡/macOS命令卡/README.md)：R-MAC-01/02/03/05/06，覆盖系统基线、TCC、Keychain、launchd/XPC 与 SIP/SSV，当前证据状态为 `文档核对`。

## 代码卡

- [macOS 代码卡](./代码卡/README.md)：R-MAC-04/07/08，覆盖 launchd 配置与 BTM 盘点、统一日志端点安全核对、MDM 配置描述文件解析，当前证据状态为 `文档核对`（本机用合成样本验证解析与自检，未在 macOS 主机运行）。

## 范围与边界

- 仅对自有设备或取得书面授权的 macOS 主机执行查询与测试；TCC 授权重置、钥匙串访问和配置变更需限定在隔离测试设备并记录回滚。
- SIP、签名系统卷（SSV）、FileVault 与安全启动属于系统保护配置，发现异常时记录状态并交由变更流程处理。
- 查询结果可能包含账户名、bundle identifier、服务名、路径和证书信息，报告与共享材料应脱敏，不保存真实凭据或设备唯一标识。

相关入口：[移动安全](../README.md)、[macOS 持久化](../../检测响应/持久化与启动链/macOS持久化/README.md)、[RED-HANDOFF](../../../RED-HANDOFF.md)、[数据契约](../../../项目文档/数据契约.md)。

<!-- kb-navigation:start -->

- [代码卡/](代码卡/README.md)
- [命令卡/](命令卡/README.md)

<!-- kb-navigation:end -->
