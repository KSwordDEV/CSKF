# 03：Yamato Windows 日志扩容与 `auditpol` GUID 基线

- 对应上游：`../上游原文/EnableWindowsLogSettings/YamatoSecurityConfigureWinEventLogs.bat`（提交 `6d2c0a15351650309d9bb325d63c5ef051a2157d`，GPL-3.0）

## 1. 通道扩容：`YamatoSecurityConfigureWinEventLogs.bat:21`

- 第 21 行执行 `wevtutil sl Security /ms:1073741824`，将 `Security` 日志最大容量由默认 20 MB 提升至 **1 GB（1,073,741,824 字节）**，显著延长高频主机在未接 SIEM 或采集断流期间的本地留存窗口。

## 2. 按 GUID 启用高级审计子类别与 4688 命令行：`L68-L172`

- 第 88 行：`auditpol /set /subcategory:{0CCE922B-69AE-11D9-BED3-505054503030} /success:enable /failure:enable`（启用进程创建 `4688`）。
- 第 90 行：`reg add HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System\Audit /v ProcessCreationIncludeCmdLine_Enabled /f /t REG_DWORD /d 1`（开启 `4688` 命令行记录）。
- 其余行按 GUID 依次启用登录、账户管理、策略变更（`4719`）、对象访问与目录服务访问等子类别，并将部分高噪声项（如第 92 行进程终止 `4689`、第 96 行句柄操作）以 `::` 注释保留，方便按需启用。

### 工程注意与坑点
1. **32/64 位 PowerShell 策略键差异**：第 56–57 行脚本向 `HKLM\SOFTWARE\Wow6432Node\Policies\Microsoft\Windows\PowerShell\ModuleLogging` 写入配置。在 64 位 Windows 上，原生 64 位 PowerShell 读取的是 `HKLM\SOFTWARE\Policies\Microsoft\Windows\PowerShell\...`（不含 `Wow6432Node`），生产部署前必须核对 64 位键与 `ScriptBlockLogging` 均已正确写入。
2. **与 GPO 的覆盖关系**：在域环境中直接运行本机 `auditpol` 脚本，若域 GPO 未配置 `SCENoApplyLegacyAuditPolicy = 1` 或 GPO 策略与本机脚本不一致，下次组策略刷新会覆盖本机设置；域环境应将同等基线固化至 GPO。

## 来源与证据状态

- 来源：`Yamato-Security/EnableWindowsLogSettings` 提交 `6d2c0a15351650309d9bb325d63c5ef051a2157d`（GPL-3.0），取得日期 2026-12-21。
- 证据状态：静态脚本阅读，未在本机执行。
