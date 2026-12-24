# 上游原文归档说明：XP/2003/7 版本差异与观测缺口（Microsoft Docs / MS-GPSB / ReactOS）

本目录保存 [XP_2003_7版本差异与观测缺口.md](../XP_2003_7版本差异与观测缺口.md) 引用与核对的 Microsoft 官方文档 HTML 页面与 ReactOS 参考实现源码，按原字节复制，未做翻译、注释或改写。取得时间统一为 **2026-12-24**，仅作静态阅读与离线核对。

- 版权与分发边界：ReactOS 为 GNU General Public License Version 2（`reactos/COPYING`，源文件头标注 `LICENSE: GPL - See COPYING`）；15 个 HTML 页面版权及内容归 Microsoft（Microsoft Learn / Microsoft Support / Open Specifications）。非 MIT 上游与官方文档页面**独立归档，不并入自写 MIT 内容**，保留 `COPYING` 与原始页面版权信息。
- 证据状态：`文档核对`（未启动 Windows XP/Server 2003/Windows 7/Windows 8.1 虚拟机实测注册表、SCM DACL、WDigest 缓存或 Sysmon 事件）。注意 ReactOS 是独立开源实现，用于佐证 API/权限/搜索路径结构，不等价于 Microsoft Windows XP/2003 原版二进制逐字节实现。

## ReactOS 来源与许可

| 项目 | 上游 URL | 固定分支与 commit | 许可与许可文件 | 源文件数 |
| --- | --- | --- | --- | --- |
| ReactOS | <https://github.com/reactos/reactos> | 分支 `master`，commit `7ccaa2cc2febd95e0cde16cdc965bcaa7912c374` | GPL-2.0（`reactos/COPYING`） | 3 |

| 归档相对路径 | 原仓库路径 | 选取内容与关键位置 |
| --- | --- | --- |
| `reactos/base/system/services/security.c` | `base/system/services/security.c` | SCM 默认 ACL 构造函数 `ScmCreateAcls`（L125–165）：LocalSystem 获 `READ_CONTROL` 及查询/启停等权限（L143–148）、Administrators 组获 `SERVICE_ALL_ACCESS`（L150–153）、Authenticated Users 获 `READ_CONTROL`/`SERVICE_QUERY_CONFIG`/`SERVICE_ENUMERATE_DEPENDENTS` 等只读类权限而不含 `SERVICE_CHANGE_CONFIG`（L155–159） |
| `reactos/base/applications/cmdutils/at/at.c` | `base/applications/cmdutils/at/at.c` | `at` 工具调用 `NetScheduleJobGetInfo`（L449）、`NetScheduleJobEnum`（L565）、构造 `AT_INFO` 并调用 `NetScheduleJobAdd`（L682–694，`InfoBuffer.JobTime` 按毫秒计算）、删除作业 `NetScheduleJobDel`（L725） |
| `reactos/dll/win32/kernel32/client/path.c` | `dll/win32/kernel32/client/path.c` | `BaseComputeProcessDllPath`（L478 起）：`BaseDllDirectory`（`SetDllDirectory` 效果）存在时不含当前目录（L495–507）；否则读取 `Session Manager` 下 `SafeDllSearchMode`（L482–535），值缺失或越界时回退 `BaseCurrentDirPlacementSafe`（L543、L561–563） |

## Microsoft 官方 HTML 页面清单（原始 URL 与抓取日期均为 2026-12-24）

| 归档文件 | 原始 URL | 核对主题 |
| --- | --- | --- |
| `microsoft_dynamic_link_library_search_order.html` | <https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-search-order> | `SafeDllSearchMode` 默认启用、注册表路径与值 `0` 关闭；`SetDllDirectory` 影响；未打包应用启用/禁用安全搜索时各步骤顺序（含启用态当前文件夹位置、禁用时前移位置） |
| `microsoft_dynamic_link_library_security.html` | <https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-security> | 明确「Safe DLL search mode is enabled by default starting with Windows XP with Service Pack 2 (SP2)」及 `SafeDllSearchMode` 注册表值路径；`SetDllDirectory("")` 等缓解建议与局限 |
| `microsoft_uac_settings_and_configuration.html` | <https://learn.microsoft.com/en-us/windows/security/application-security/application-control/user-account-control/settings-and-configuration> | UAC 组策略与 `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System` 注册表键名及取值：`FilterAdministratorToken`（0 默认）、`ConsentPromptBehaviorAdmin`（0–5，5 默认）、`ConsentPromptBehaviorUser`（0/1/3，3 默认）、`EnableLUA`（0 禁用 Admin Approval Mode，1 默认）、`PromptOnSecureDesktop`（0/1，1 默认）、`EnableVirtualization` 等 |
| `microsoft_uac_how_it_works.html` | <https://learn.microsoft.com/en-us/windows/security/application-security/application-control/user-account-control/how-it-works> | UAC 完整性级别、登录时标准令牌/管理员令牌拆分、同意提示与凭据提示、提示颜色分级（Windows 管理应用/已验证发布者等）与安全桌面机制。当前页面「Applies to」标注为 Win10/11 与 Server 2016+，用于机制框架对照，Win7 特有默认细节另行注明 |
| `microsoft_ms_gpsb_consentpromptbehavioradmin.html` | <https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-gpsb/341747f5-6b5d-4d30-85fc-fa1cc04038d4> | [MS-GPSB] 2.2.11.2 `ConsentPromptBehaviorAdmin`：键 `SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System`，`REG_DWORD`，`0x0`–`0x5` 各值语义及 `0x5` 默认 |
| `microsoft_ms_gpsb_promptonsecuredesktop.html` | <https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-gpsb/9ad50fd3-4d8d-4870-9f5b-978ce292b9d8> | [MS-GPSB] 2.2.11.7 `PromptOnSecureDesktop`：`0x0` 提示出现在交互用户桌面，`0x1` 强制安全桌面 |
| `microsoft_service_security_and_access_rights.html` | <https://learn.microsoft.com/en-us/windows/win32/services/service-security-and-access-rights> | SCM 与服务对象访问权限常量（`SC_MANAGER_ALL_ACCESS 0xF003F`、`SERVICE_CHANGE_CONFIG 0x0002` 等）；版本差异说明：「Windows Server 2003 and Windows XP: Unlike most other securable objects, the security descriptor for the SCM cannot be modified. This behavior has changed as of Windows Server 2003 with Service Pack 1 (SP1).」；XP/2003 远程已认证用户 `SC_MANAGER_CONNECT` 权限及 SP1 收紧说明；默认服务对象 DACL 表（XP/2003 远程认证用户与本地区别） |
| `microsoft_kb2871997_wdigest_update.html` | <https://support.microsoft.com/en-us/security/microsoft-security-advisory-update-to-improve-credentials-protection-and-management-may-13-2014> | KB2871997 及后续凭据保护更新汇总页：`HKLM\System\CurrentControlSet\Control\SecurityProviders\WDigest` 下 `UseLogonCredential`（0 不存储、1 存储）；Windows 8.1 / Server 2012 R2 默认不缓存（注册表项不存在时 `UseLogonCredential` 默认为 0）；Windows 7 / Server 2008 R2 / Windows 8 / Server 2012 更新包条件（含 2984981/2592687/2830477 依赖说明）；`TokenLeakDetectDelaySecs` 建议值 30 秒说明与 CredSSP Restricted Admin 更新说明 |
| `microsoft_at_command.html` | <https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/at> | `at` 命令语法（`[\computername] [[id] [/delete] | /delete [/yes]]` 等）、需 Schedule 服务运行且调用者为本地 Administrators 组成员；`at.exe` 自 Windows 8 / Server 2012 弃用（页面注明 Insider Preview Build 29671 移除，写 Win8/2012 时区分「弃用」与「移除」）；不自动加载 `cmd.exe`（非 `.exe` 须 `cmd /c`）；后台运行不显示输出 |
| `microsoft_use_at_command_to_schedule_tasks.html` | <https://learn.microsoft.com/en-us/troubleshoot/windows-client/system-management-components/use-at-command-to-schedule-tasks> | KB 313565（Applies to Windows 2000）：`net start` 检查并启动 Task Scheduler、`at \\<computer> <time> ...` 远程/本地用法；明确「the scheduled task is run by using the credentials of the system account」；提供 UNC 路径参数示例（本文不引用真实主机名，改用文档网段/占位符） |
| `microsoft_nf-lmat-netschedulejobadd.html` | <https://learn.microsoft.com/en-us/windows/win32/api/lmat/nf-lmat-netschedulejobadd> | `NetScheduleJobAdd` 函数签名（`lmat.h`）、需 Schedule 服务启动；顶部声明「`NetScheduleJobAdd` is no longer available for use as of Windows 8. Instead, use the Task Scheduler 2.0 Interfaces」；权限要求（通常本地 Administrators，`HKLM\System\CurrentControlSet\Control\Lsa\SubmitControl` 最低位为 1 时 Server Operators 亦可）；单次/多次/周期作业的 `AT_INFO` 字段设置规则（执行一次后删除与 `JOB_RUN_PERIODICALLY`） |
| `microsoft_ns-lmat-at_info.html` | <https://learn.microsoft.com/en-us/windows/win32/api/lmat/ns-lmat-at_info> | `AT_INFO` 结构字段（`JobTime`、`DaysOfMonth`、`DaysOfWeek`、`Flags`、`Command`）与各标志位（`JOB_RUN_PERIODICALLY`、`JOB_ADD_CURRENT_DATE`、`JOB_NONINTERACTIVE`）；最低支持客户端 Windows 2000 Professional、最低服务器 Windows 2000 Server |
| `microsoft_schedule-functions.html` | <https://learn.microsoft.com/en-us/windows/win32/netmgmt/schedule-functions> | Schedule 函数族（`NetScheduleJobAdd/Del/Enum/GetInfo`、`GetNetScheduleAccountInformation`/`SetNetScheduleAccountInformation`「AT Service account」），管理员权限要求 |
| `microsoft_sysinternals_sysmon.html` | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | Sysmon v15.31 页面：「Event ID 22: DNSEvent (DNS query)」——进程执行 DNS 查询时生成（无论成功/失败、缓存与否），「The telemetry for this event was added for Windows 8.1 so it is not available on Windows 7 and earlier」；事件表与过滤配置说明 |
| `microsoft_sysmon_events.html` | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | Sysmon 事件概览页：「DNS Query (Event ID 22)」「Records DNS queries issued by a process, regardless of whether the query succeeds」及用途（外部基础设施、信标行为等），与文件创建/时间篡改事件说明并列 |

## 已知缺口与排除范围

- 本批归档的 Microsoft Learn UAC 页面为当前版本页面（「Applies to」为 Windows 10/11、Server 2016+），未单独找到逐字列出 Windows 7 滑块「Never notify」写入哪几个注册表键组合的静态 Microsoft 页面；主文档将「滑块位置 → 注册表精确写入映射」与 Win8+ 滑块/包应用差异标为「写卡时核对（现场以注册表导出核对）」，已核实的 `ConsentPromptBehaviorAdmin`、`PromptOnSecureDesktop`、`EnableLUA`、`FilterAdministratorToken` 键值含义按 MS-GPSB 与 UAC settings 表给出。
- `NetScheduleJobAdd` 页面未逐字给出 `%SystemRoot%\Tasks\*.job` 目录字符串；主文档对 `.job` 磁盘路径给出核对命令并标注「路径按 Task Scheduler 1.0 惯例列出、现场只读核对（写卡时核对精确文件名与持久化位置）」，不伪造 MS 页面原文引文。
- 未复制 `reactos` 其余源码与构建文件；`at.c` 调用的 `NetScheduleJob*` 在 ReactOS 客户端库中经 RPC 到 schedsvc，主文档同时引用 MS `NetScheduleJobAdd` 官方文档交叉核对。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件（含本 `README.md`）的 SHA-256，每行 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
