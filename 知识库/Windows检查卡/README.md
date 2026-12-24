# Windows 运维工具与隧道对照检查卡

本目录收录 [BLUE-HANDOFF.md](../../BLUE-HANDOFF.md)「二十六、隧道、代理与 Windows 运维工具检测（对照 R-TOOL、R-WTOOL）」下的 `Windows检查卡/` 检查卡（本批交付 `B-WTOOL-04`～`B-WTOOL-08`）。

每张卡给出适用系统与版本、权限与前提、完整可复制命令、预期输出或字段样例、失败或空结果判据、对应事件与日志字段、来源与许可、证据状态。所有命令默认只读；涉及改所有者、删卷影、改服务等破坏性命令仅作为检测关键字说明，不在检查中执行。证据状态均为 `文档核对`（未在本机靶场实际采集输出），占位符统一用尖括号。

基础主机与 AD 检查卡见 [../Windows/防守检查命令卡/README.md](../Windows/防守检查命令卡/README.md)，单工具命令说明见 [../Windows/操作命令卡/README.md](../Windows/操作命令卡/README.md)。

## 卡片列表

| 编号 | 检查卡 | 一句话用途 |
| --- | --- | --- |
| B-WTOOL-04 | [服务与任务.md](服务与任务.md) | 用 `sc query`/`sc qc`、`schtasks /query` 与 CIM 核查服务二进制路径、启动账户、任务动作与可疑配置模式 |
| B-WTOOL-05 | [日志查询.md](日志查询.md) | 用 `wevtutil`（通道配置、XPath 过滤、`epl` 导出）与 `Get-WinEvent` 查询、导出并计算哈希留档 |
| B-WTOOL-06 | [文件权限.md](文件权限.md) | 用 `icacls`、`Get-Acl` 核查所有者、继承与宽松写权限偏差，说明 `takeown` 写操作影响与 4670/4663 审计 |
| B-WTOOL-07 | [远程管理审计.md](远程管理审计.md) | 核对 WinRM 监听、`wsmprovhost.exe` 与 4624（LogonType 3）/5140（SMB）/4104 脚本块与 RDP 会话事件 |
| B-WTOOL-08 | [备份与卷影.md](备份与卷影.md) | 用 `vssadmin`、`wbadmin` 与 `Win32_ShadowCopy` 查卷影与备份状态，识别卷影删除命令行与内进程删除痕迹 |
| B-WTOOL-01 | [工具基线与留痕.md](工具基线与留痕.md) | 核对 Sysinternals 工具来源/签名/哈希清单与进程、服务、EULA 留痕 |
| B-WTOOL-02 | [启动项检查.md](启动项检查.md) | 用 Autoruns 导出与原生注册表/任务/服务/WMI 查询核对自启动项与基线差异 |
| B-WTOOL-03 | [进程网络核查.md](进程网络核查.md) | 核对进程签名、句柄、监听/外联与异常父子链判据 |
