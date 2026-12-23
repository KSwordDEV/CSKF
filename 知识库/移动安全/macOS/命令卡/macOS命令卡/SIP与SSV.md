# macOS SIP 与签名系统卷（SSV）（R-MAC-06）

- 服务：macOS 系统完整性保护与签名系统卷 ｜ 端口：本地系统配置查询，无网络端口 ｜ 动作：查看 SIP 与 Authenticated Root 状态、确认密封挂载、检查受保护路径标志、查看启动安全与 Gatekeeper 状态 ｜ 工具：csrutil、mount、ls、bputil、spctl ｜ 适用系统与版本：macOS 12–15；`csrutil authenticated-root` 需 macOS 11+；`bputil` 仅 Apple Silicon ｜ 前提：授权 macOS 主机会话；部分命令需要管理员权限；只做只读检查，不指导在生产设备关闭 SIP 或修改系统卷 ｜ 占位符：无 ｜ 证据状态：文档核对

## SIP 与签名系统卷状态

`csrutil status`
条件：macOS 正常启动或恢复模式会话；只读状态检查。
作用：确认系统完整性保护是否启用，以及是否处于调试或其他非常规配置。

`csrutil authenticated-root status`
条件：macOS 11 及以上；只读查看 Authenticated Root 状态。
作用：确认系统卷是否以签名、密封的形式挂载，辅助判断 SSV 是否启用。

`mount | grep sealed`
条件：macOS 终端；只读过滤当前挂载信息。
作用：查找带 `sealed` 标记的系统卷挂载项；没有匹配时可能是系统版本或挂载显示差异，应结合上一条命令判断。

`ls -lO /System/Library /usr/bin /bin /sbin /private/etc/hosts`
条件：只读查看受保护目录与文件的标志；`-O` 显示 BSD 文件标志。
作用：确认系统关键路径存在及是否显示受限标志，作为只读基线记录，不修改权限或标志。

## 启动安全与 Gatekeeper 基线

`bputil -d`
条件：Apple Silicon 主机；可能需要管理员权限；只读显示启动策略。
作用：查看安全启动策略、允许的启动介质和本地策略状态；不在生产设备上执行更改策略的参数。

`spctl --status`
条件：macOS 终端；只读查看 Gatekeeper 评估状态。
作用：确认 Gatekeeper 是否启用，以及应用来源评估是否被关闭或覆盖。

## 预期输出与失败分支

正常输出：`csrutil status` 显示 `System Integrity Protection status: enabled.` 或在关闭时显示 `disabled`；`csrutil authenticated-root status` 显示签名系统卷启用或关闭；`mount | grep sealed` 输出带 `sealed` 的根卷挂载行；`ls -lO` 列出目录和文件权限、所有者及标志；`bputil -d` 输出启动策略；`spctl --status` 显示 `assessments enabled` 或 `assessments disabled`。

失败分支：在 Linux/WSL 或非 macOS 环境执行会报命令不存在；`bputil` 在 Intel Mac 上不可用，在无管理员权限时可能报权限错误；`csrutil authenticated-root` 在较旧 macOS 上可能不支持；`spctl --status` 在受限环境或权限不足时返回错误；`mount | grep sealed` 为空并不必然表示 SIP 关闭，应结合 `csrutil` 输出判断。发现 SIP、SSV 或 Gatekeeper 关闭时应记录风险并按变更流程处理，不在授权范围外尝试重新启用或绕过保护。

## 对应检测观测

主机可观测到 `csrutil`、`bputil`、`spctl`、`mount` 等系统查询命令执行；安全配置变化通常通过 MDM 基线、配置漂移告警、系统恢复或启动策略变更记录发现。macOS 统一日志可关注 `amfi`、`syspolicyd`、`launchd` 与安全启动相关记录；SIP/SSV 本身位于系统保护层，其关闭通常需要恢复模式或管理员操作，属于高影响配置事件。盘点结果应脱敏，不包含用户文件内容或真实设备序列号。

## 来源与许可

Apple 官方 `csrutil(8)`、`bputil(8)`、`spctl(8)`、`mount(8)` 帮助与 Platform Security 文档；SIP、SSV 与系统卷密封说明依据 Apple 公开资料核对。本机未运行 macOS，证据状态为文档核对；Apple、macOS、Apple Silicon 为 Apple Inc. 的商标。仅用于自有或书面授权设备的安全基线核验。

相关入口：[macOS 命令卡](./README.md)、[macOS 目录说明](../../README.md)、[系统与安全基线](./系统信息.md)、[XPC 与 launchd](./XPC.md)、[RED-HANDOFF](../../../../../RED-HANDOFF.md)、[数据契约](../../../../../项目文档/数据契约.md)。
