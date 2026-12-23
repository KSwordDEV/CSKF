# Windows 服务、路径、ACL 与 UAC（R-PE-03）

服务：Windows 服务配置、注册表 ACL、未加引号路径、安装器策略、UAC 与 COM 自动提升 ｜ 端口：—（本地注册表与服务控制管理器） ｜ 动作：只读核对服务路径/ACL、AlwaysInstallElevated、UAC 自动提升清单与 AppDomainManager 入口 | 工具：`sc`、`reg`、`icacls`、`Get-Acl`、`Get-Service`、`Get-ChildItem`、`Get-ItemProperty` ｜ 适用系统与版本：Windows 10/11、Server 2016–2022；靶场实测 Windows 10 Pro for Workstations 10.0.19045 ｜ 前提：授权隔离靶场；读服务配置、注册表 ACL 与计划任务对普通用户即可，修改需管理员；本卡只列只读核对命令 ｜ 占位符：`<SERVICE_NAME>`、`<SERVICE_EXE>`、`<REG_PATH>` ｜ 证据状态：靶场实测

## 未加引号服务路径与可写权限

`Get-CimInstance Win32_Service | Where-Object { $_.PathName -and $_.PathName -notmatch '^"' -and $_.PathName -match ' ' } | Select-Object Name,PathName,StartName,State`
条件：查找可执行路径含空格且未加双引号的服务、评估本地提权面时使用。
作用：`Win32_Service.PathName` 对应注册表 `ImagePath`；`-notmatch '^"'` 排除已加引号项，`-match ' '` 只保留含空格路径，随后还需确认空格前的目录（如 `C:\Program Files\` 或 `C:\Program.exe`）普通用户可写。
`Get-Acl -LiteralPath <SERVICE_EXE> | Format-List Owner,AccessToString`
条件：检查候选服务的可执行文件或所在目录是否允许 Users/Everyone 写入时使用。
作用：`Get-Acl` 输出属主与访问控制字符串；出现 `BUILTIN\Users Allow ...Write...` 或 `Everyone` 可写才是可利用点，只有 Administrators/SYSTEM/TrustedInstaller 完全控制属正常基线。

## 服务注册表 ACL 与安全描述符

`(Get-Acl 'HKLM:\SYSTEM\CurrentControlSet\Services\<SERVICE_NAME>').Access | Format-Table IdentityReference,RegistryRights,AccessControlType`
条件：核对单个服务注册表键是否被低权主体写入时使用。
作用：列出该键的 ACE；基线为 `NT AUTHORITY\SYSTEM` 与 `BUILTIN\Administrators` 完全控制，`BUILTIN\Users` 仅 `ReadKey`，`CREATOR OWNER` 为继承模板；若出现 `Users`/`Authenticated Users` 的 `SetValue` 或 `WriteKey` 即存在配置改写面。
`sc sdshow <SERVICE_NAME>`
条件：核对服务对象的安全描述符（Service DACL）是否允许普通用户修改服务配置时使用。
作用：输出 SDDL 字符串，如 Spooler 的 `D:(A;;CCLCSWLOCRRC;;;AU)(A;;CCDCLCSWRPWPDTLOCRSDRCWDWO;;;BA)(A;;CCLCSWRPWPDTLOCRRC;;;SY)`；`AU` 对应 Authenticated Users、`BA` 内置管理员、`SY` 本地系统，需逐段比对 `RPWP`/`DC` 等写权限位，而不是只看字符串长度。
`sc qc <SERVICE_NAME>`
条件：读取服务二进制路径、启动账户与启动类型时使用。
作用：输出 `BINARY_PATH_NAME`、`SERVICE_START_NAME`、`START_TYPE` 等字段；如靶场 Spooler 显示 `C:\WINDOWS\System32\spoolsv.exe`（无引号无空格）与 `LocalSystem`。

## 安装器策略与 UAC 自动提升

`Get-ItemProperty -Path 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\Installer' -Name AlwaysInstallElevated -ErrorAction SilentlyContinue`
条件：检查机器范围 AlwaysInstallElevated 策略、评估 MSI 以 SYSTEM 执行条件时使用。
作用：存在且值为 `1` 才启用；未配置时无输出（或 `-ErrorAction` 静默为空），靶场实测 HKLM 与 HKCU 该键均不存在，不能单独据 HKCU 判断。
`Get-ItemProperty -Path 'HKCU:\SOFTWARE\Policies\Microsoft\Windows\Installer' -Name AlwaysInstallElevated -ErrorAction SilentlyContinue`
条件：与上一条配套检查当前用户范围策略时使用。
作用：两处同时为 `1` 才成立；只有一处设置不构成提权条件，不能当作可利用漏洞。
`Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System' | Select-Object EnableLUA,ConsentPromptBehaviorAdmin,PromptOnSecureDesktop`
条件：核对 UAC 开关与管理员提示行为、判断自动提升条件时使用。
作用：`EnableLUA=1` 为默认开启，`ConsentPromptBehaviorAdmin=2` 表示已提升窗口自动确认（Windows 默认管理员批准模式），`PromptOnSecureDesktop=1` 控制安全桌面；靶场实测前两项分别为 `0x1` 与 `0x2`。
`Get-ChildItem 'HKLM:\SOFTWARE\Classes\CLSID' -Recurse -ErrorAction SilentlyContinue | ForEach-Object { Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue } | Where-Object { $_.PSObject.Properties['AppId'] -and $_.PSObject.Properties['LocalServer32'] } | Select-Object -First 5 PSChildName,PSPath`
条件：抽样检查 COM 自动提升项（UAC autoElevate 清单）的注册位置时使用；只做只读枚举，不修改。
作用：筛选同时有 `AppId` 与 `LocalServer32` 的 CLSID 项；是否自动提升还取决于 `AppInfo` 服务与二进制 manifest 的 `autoElevate` 字段，注册表抽样只给出候选，靶场实测过滤结果为空不代表系统没有 autoElevate 程序（如 `fodhelper.exe` 等常见项由二进制 manifest 声明）。

## 计划任务与 AppDomainManager 入口

`Get-ScheduledTask | Where-Object { $_.Principal.RunLevel -eq 'HighestAvailable' -or $_.Principal.LogonType -eq 'ServiceAccount' } | Select-Object TaskName,TaskPath,State`
条件：枚举以最高权限运行或服务账户执行、且任务文件/目录可能被低权用户写入的计划任务时使用。
作用：`Principal.RunLevel` 与 `LogonType` 筛选高权限任务；还需核对 `Get-Acl` 下任务 XML 文件或 `C:\Windows\System32\Tasks` 权限。靶场实测列出了 5 个高权限任务，均为厂商软件项，未发现可写任务文件。
`Get-ChildItem 'HKLM:\SOFTWARE\Microsoft\.NETFramework' -Recurse -ErrorAction SilentlyContinue | ForEach-Object { Get-ItemProperty $_.PSPath -Name APPDOMAINMANAGER_INITSTRING -ErrorAction SilentlyContinue } | Select-Object PSPath,APPDOMAINMANAGER_INITSTRING`
条件：核对 .NET 4.5.2+ AppDomainManager 注入配置是否被预置、评估 AppDomainManager 入口点时使用。
作用：`APPDOMAINMANAGER_INITSTRING` 出现在 `HKLM\SOFTWARE\Microsoft\.NETFramework` 或 `HKCU\Software\Microsoft\.NETFramework` 下；配置时任何以该 CLR 启动的 .NET 进程都会加载指定程序集，靶场默认搜索 `0 match(es) found`。

## 预期输出与失败分支

- 未加引号路径查询无命中（重启输出为空或仅显示已排除项）说明当前没有可写父目录的未引号路径；若筛选有命中但仍不可利用，多半是父目录仅管理员可写。
- `Get-Acl 'HKLM:\SYSTEM\CurrentControlSet\Services\<SERVICE_NAME>'` 报「无法找到路径」说明服务名错误或键不存在。
- `sc sdshow` 返回 `[SC] OpenService FAILED 5: Access is denied.` 说明当前用户无权限读该服务安全描述符，需提升或改只读普通服务。
- `Accesschk`/`sigcheck` 未安装时命令报「Could not find files」；`auditpol` 在中完整性会话报 `Error 0x00000522`（A required privilege is not held by the client），不代表策略未配置，需高完整性会话读取。
- AppDomainManager 搜索无结果返回 `End of search: 0 match(es) found.`，属正常基线。

## 判读要点

- 服务可写性要同时核对「服务对象 DACL（`sc sdshow`）」与「服务注册表键 ACL（`Get-Acl`）」，两者任一可被低权主体写入都构成配置改写面；只读权限 (`RP`) 不足以改写 `binPath`。
- AlwaysInstallElevated 必须 HKLM 与 HKCU 同时为 `1`；靶场实测两处均未设置，结论只能是当前环境无此条件，不能推广为 Windows 默认状态。
- Spooler 运行且为 LocalSystem 本身是 PrintSpoofer 类路径的前提，与 R-PE-01 交叉核对；服务运行状态需要用 `Get-Service`/`sc query` 单独确认。

## 对应检测观测

- Security 4697（系统服务已安装）与 System 7045（服务安装，含服务名与 ImagePath）、4624/4672 覆盖服务创建与特权登录；Sysmon 12/13 覆盖服务注册表键与 `PathName` 的修改尝试。
- 计划任务：Security 4698（任务创建）、4699（删除）、4702（更新），Microsoft-Windows-TaskScheduler 日志覆盖运行记录；Sysmon 1 覆盖任务动作执行的进程。
- UAC/COM 提权尝试：Sysmon 1 中 `fodhelper.exe`、`computerdefaults.exe` 等 autoElevate 进程被非界面交互启动，伴随 `sdclt`/`dllhost` 子进程；审计事件参考 [Windows 审计证据](../../../../检测响应/Windows审计证据/README.md)。
- 相关检测映射：[令牌与权限模型检测映射](../../令牌与权限模型/检测映射.md)、[Kerberos 攻击族检测映射](../../Kerberos攻击族/检测映射.md)（域内服务配置面）；未入库的 AppDomainManager 专项规则写卡时回填。

## 相关

- 既有命令卡：[服务与安装器.md](服务与安装器.md)、[Windows令牌.md](Windows令牌.md)、[UAC绕过.md](UAC绕过.md)、[任务与COM.md](任务与COM.md)
- 代码卡：[漏洞与中继提权.md](../../代码卡/漏洞与中继提权.md)、[Linux新链.md](../../代码卡/Linux新链.md)、[代码卡/README.md](../../代码卡/README.md)
- 机制正文：[令牌与权限模型](../../令牌与权限模型/README.md)、[凭据获取与身份攻击](../../README.md)
- 检测材料：[Windows 审计证据](../../../../检测响应/Windows审计证据/README.md)、[Sigma 规则](../../../../检测响应/Sigma规则/README.md)、[Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)
- 目录索引：[提权命令卡/README.md](README.md)、[命令卡/README.md](../README.md)

## 来源与许可

库内项目补写（MIT）；服务路径、注册表 ACL、AlwaysInstallElevated、UAC 键值与计划任务队列来自隔离靶场 Windows 10 只读实测；autoElevate 与 AppDomainManager 机制按 Microsoft 官方文档整理，未执行修改类验证。
