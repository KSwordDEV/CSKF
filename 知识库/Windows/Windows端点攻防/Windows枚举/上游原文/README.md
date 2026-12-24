# 上游原文归档说明（Windows 枚举）

本目录保存 Windows 枚举与发现机制专题引用的 Seatbelt 源码与微软 Win32 文档副本，仅用于离线核对与引用。取得日期 **2026-12-24**；未改写上游内容；文件均小于 5 MB。

## 来源与固定提交

| 目录 | 发布者 / 仓库 | 固定提交 | 许可 | 选取范围 |
| --- | --- | --- | --- | --- |
| `Seatbelt/` | GhostPack/Seatbelt；https://github.com/GhostPack/Seatbelt | `392171df84472591d4eae7ebd5b1cdc96ba91377`（2025-01-10） | BSD-3-Clause（[LICENSE](Seatbelt/LICENSE)） | `README.md`、`Seatbelt/Commands/Windows/{LocalUserCommand,LocalGroupMembershipCommand,ServicesCommand,ProcessesCommand,HotfixesCommand,AuditPoliciesCommand}.cs`、`LICENSE` |
| `microsoft-win32-docs/` | MicrosoftDocs/win32；https://github.com/MicrosoftDocs/win32 | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`（2026-11-11） | 文档 CC BY 4.0（[LICENSE](microsoft-win32-docs/LICENSE)）；代码示例 MIT（[LICENSE-CODE](microsoft-win32-docs/LICENSE-CODE)） | `desktop-src/CIMWin32Prov/win32-share.md`、`win32-logonsession.md`、`desktop-src/AD/enumerating-users.md`、`enumerating-local-groups.md`、`LICENSE`、`LICENSE-CODE` |

Seatbelt 为 BSD-3-Clause、微软文档为 CC BY 4.0，均为非 MIT 上游，**独立归档，不并入自写 MIT 内容**；保留原始署名与许可。微软文档文件内的跨页链接指向未归档页面，离线时仅作线索。

## 内容说明

- `Seatbelt/README.md`：命令列表与远程支持标记（如 `+ LocalUsers`、`+ LocalGroups`、`+ Hotfixes`、`+ LogonSessions`、`+ NetworkShares`）。
- `LocalUserCommand.cs`、`LocalGroupMembershipCommand.cs`：调用 `Netapi32` 的本地用户/本地组枚举，输出启用状态、RID、口令年龄、最近登录、组成员。
- `ServicesCommand.cs`：WMI `Win32_Service` 查询，补充 `ImagePath`/`ServiceDll`、二进制版本公司名、文件与服务 SDDL；记录部分注册表读取在普通权限下可能被拒绝。
- `ProcessesCommand.cs`：WMI `Win32_Process` 与 `Process.GetProcesses()` 合并且读取父 PID、路径、命令行、模块与保护级别（需要高完整性权限）。
- `HotfixesCommand.cs`：WMI `Win32_QuickFixEngineering` 查询；注释明确指出只覆盖 CBS 更新，不含 MSI 或其他 Microsoft 产品（对应 `MicrosoftUpdates` 命令）。
- `AuditPoliciesCommand.cs`：从 `%SystemRoot%\System32\GroupPolicy\DataStore\0\sysvol\` 读取 `GptTmpl.inf`（经典策略）与 `audit.csv`（高级策略）并解析子类别与审计类型。
- 微软文档：`enumerating-users.md` / `enumerating-local-groups.md` 说明 ADSI `WinNT:` 与 `IDirectorySearch` 枚举本地/域对象的两条路径；`win32-share.md` 给出 `Win32_Share` 属性与 `GetAccessMask` 说明；`win32-logonsession.md` 给出 `Win32_LogonSession` 的 `LogonId`、`LogonType`、`AuthenticationPackage`、`StartTime` 字段。

## 校验

在 `上游原文` 目录执行 `sha256sum -c SHA256SUMS.txt`，预期每行 `OK`；清单共 14 个文件。

## 引用与边界

- 仅做源码与文档静态阅读；未编译或运行 Seatbelt，未在主机上执行枚举，未采集事件日志或 Sysmon。
- 上游代码中的命令行样例、默认路径与用户名均为上游原文；本库正文示例使用 `<TARGET_HOST>`、`<TARGET_USER>`、`<TARGET_PID>` 等占位符。
- 枚举类命令在授权评估与自备实验环境中使用；远程枚举依赖对应 RPC/WMI 可达性与账户权限，正文在每类来源旁写明权限与日志前提。
