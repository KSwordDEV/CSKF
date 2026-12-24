# macOS 命令卡

本目录收录 macOS 系统基线、TCC 隐私授权、Keychain、launchd/XPC 与 SIP/SSV 的只读排查命令卡，供授权设备盘点、测试与防御性核验使用。当前 5 张卡的证据状态均为 `文档核对`：命令参数基于 Apple 官方 man page 与公开文档，本机为 Windows/WSL 环境，未在真实 macOS 主机执行；涉及修改授权或系统状态的命令只在独立授权测试设备上使用，并保留回滚记录。

| 编号 | 命令卡 | 主题 |
| --- | --- | --- |
| R-MAC-01 | [系统与安全基线信息](./系统信息.md) | 系统版本、架构、SIP、FileVault、Rosetta、安全启动与本地管理员组 |
| R-MAC-02 | [TCC 隐私授权数据库](./TCC.md) | TCC.db 定位、schema 查看、按应用查询授权与测试应用授权重置 |
| R-MAC-03 | [Keychain 与凭据条目检查](./Keychain.md) | 钥匙串列表、默认钥匙串、通用/互联网密码条目属性、证书与策略 |
| R-MAC-05 | [XPC 与 launchd 服务枚举](./XPC.md) | launchctl 任务枚举、plist 查看、XPC helper 进程与代码签名核验 |
| R-MAC-06 | [SIP 与签名系统卷（SSV）](./SIP与SSV.md) | SIP、Authenticated Root、密封挂载、受保护路径与 Gatekeeper 状态 |

判读要点：

- 证据状态以每张卡头为准：命令帮助和官方文档核对不能等同于真实 macOS 主机验证；没有执行记录的分支应按计划验证步骤处理。
- TCC.db 与受保护路径访问失败通常来自完全磁盘访问权限、SIP 或 TCC 自身限制；不要把权限错误直接判定为数据库不存在或系统被篡改。
- Keychain 检索默认只查看属性，避免使用会输出明文密码的选项；iCloud 钥匙串与 Secure Enclave 保护的条目不在本地命令行可直接读取的范围。
- XPC 服务名常出现在 plist 的 `MachServices` 或应用包内的 XPC 服务目录；应结合 launchd 实际加载状态、进程与代码签名判断。
- SIP、SSV 与安全启动关闭属于高影响配置事件，排查时只记录状态并通过变更流程处置，不生产环境关闭保护。
- 所有查询结果可能包含用户名、bundle identifier、服务名、路径与设备信息，交付前按授权范围脱敏；脚本和临时输出不要写入仓库。

相关入口：[macOS 目录说明](../../README.md)、[移动安全](../../../README.md)、[移动端命令卡](../../../操作命令卡/移动命令卡/README.md)、[macOS 持久化](../../../../检测响应/持久化与启动链/macOS持久化/README.md)、[Sigma 规则](../../../../检测响应/Sigma规则/README.md)、[Suricata 流量检测](../../../../检测响应/Suricata流量检测/README.md)、[RED-HANDOFF](../../../../../RED-HANDOFF.md)、[数据契约](../../../../../项目文档/数据契约.md)。

<!-- kb-navigation:start -->

- [Keychain.md](Keychain.md)
- [SIP与SSV.md](SIP与SSV.md)
- [TCC.md](TCC.md)
- [XPC.md](XPC.md)
- [系统信息.md](系统信息.md)

<!-- kb-navigation:end -->
