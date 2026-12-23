# Windows 冷门启动点核对（R-PERS-01）

服务：Windows 启动与登录扩展点 ｜ 端口：— ｜ 动作：检查 Print Monitor/Processor、IFEO 与 SilentProcessExit、Accessibility ATs、AppInit_DLLs/AppCertDLLs、PowerShell Profile、Time Providers 与 SSP/Auth Package ｜ 工具：`reg`、`powershell`、`Get-ItemProperty`、`Get-ChildItem`、`icacls` ｜ 适用系统与版本：Windows 10/11 x64；靶场实测 Windows 10 19045 ｜ 前提：只读枚举普通用户可执行；写入核对需管理员并仅在授权快照主机执行，结束后删除自建项 ｜ 占位符：`<REG_PATH>`、`<DLL_PATH>`、`<SCRIPT_PATH>` ｜ 证据状态：靶场实测

## 打印与执行链扩展点

`reg query "HKLM\SYSTEM\CurrentControlSet\Control\Print\Monitors" /s`
条件：核对打印监视器是否新增非默认驱动时使用。
作用：递归列出各 Monitor 子键及 Driver 值，默认含 Local Port、Standard TCP/IP Port、WSD Port 等。
`reg query "HKLM\SYSTEM\CurrentControlSet\Control\Print\Environments\Windows x64\Print Processors" /s`
条件：核对 x64 打印处理器驱动 DLL 时使用。
作用：递归列出 Print Processors 子键与 Driver 值，默认含 winprint。
`powershell -NoProfile -Command "Get-ChildItem 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options' | ForEach-Object { $p = Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue; if ($p.Debugger -or $p.GlobalFlag) { $_.PSChildName + ' Debugger=' + $p.Debugger + ' GlobalFlag=' + $p.GlobalFlag } }"`
条件：筛选 IFEO 中带 Debugger 或 GlobalFlag 的子键时使用。
作用：遍历全部 IFEO 子键，只输出非空载荷项；无输出表示未发现异常项。
`reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\SilentProcessExit" /s`
条件：检查进程退出监视键是否存在时使用。
作用：递归查询 SilentProcessExit 子键；键不存在时返回 rc=1。
`reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\AppCertDLLs" /s`
条件：检查进程创建期 AppCert DLL 注入项时使用。
作用：查询 AppCertDLLs 键及其值；键不存在时返回 rc=1。

## AppInit、辅助技术与认证包

`reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Windows" /v AppInit_DLLs`
条件：检查 64 位进程的 AppInit_DLLs 值时使用。
作用：输出 AppInit_DLLs 字符串值，默认空。
`reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Windows" /v LoadAppInit_DLLs`
条件：确认 AppInit_DLLs 是否启用时使用。
作用：输出 LoadAppInit_DLLs 的 DWORD 值，0 表示不加载。
`reg query "HKLM\SOFTWARE\WOW6432Node\Microsoft\Windows NT\CurrentVersion\Windows" /v AppInit_DLLs`
条件：检查 32 位进程对应的 WOW6432Node 值时使用。
作用：输出 32 位视图的 AppInit_DLLs 字符串。
`powershell -NoProfile -Command "Get-ChildItem 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Accessibility\ATs' | ForEach-Object { $p = Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue; if ($p.StartExe -match '\\\\|\\.exe$') { $_.PSChildName + ' StartExe=' + $p.StartExe } }"`
条件：筛出 Accessibility ATs 中指向可执行路径的 StartExe 时使用。
作用：只输出含路径分隔符或以 .exe 结尾的 StartExe，默认多为数字编号。
`reg query "HKLM\SYSTEM\CurrentControlSet\Services\W32Time\TimeProviders" /s`
条件：核对时间提供程序列表时使用。
作用：递归列出 NtpClient、NtpServer、VMICTimeProvider 等子键及 DLL 值。
`reg query "HKLM\SYSTEM\CurrentControlSet\Control\Lsa" /v "Security Packages"`
条件：检查 SSP 安全包列表时使用。
作用：输出 Security Packages 多字符串值，默认空。
`reg query "HKLM\SYSTEM\CurrentControlSet\Control\Lsa" /v "Authentication Packages"`
条件：检查认证包列表时使用。
作用：输出 Authentication Packages 多字符串值，默认含 msv1_0。
`reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon\Notify" /s`
条件：核对旧式 Winlogon 通知包键时使用。
作用：递归查询 Notify 子键；默认键不存在时返回 rc=1。

## PowerShell Profile 核对

`powershell -NoProfile -Command "$PROFILE.AllUsersAllHosts; $PROFILE.AllUsersCurrentHost; $PROFILE.CurrentUserAllHosts; $PROFILE.CurrentUserCurrentHost"`
条件：确认当前宿主会加载的 profile 路径时使用。
作用：按顺序输出四类 profile 的完整路径。
`powershell -NoProfile -Command "Test-Path $PROFILE.CurrentUserAllHosts; if (Test-Path $PROFILE.CurrentUserAllHosts) { Get-Content $PROFILE.CurrentUserAllHosts }"`
条件：检查当前用户 profile 是否存在并查看内容时使用。
作用：先输出布尔值，存在时再输出文件内容。
`powershell -NoProfile -Command "New-Item -ItemType Directory -Path (Split-Path $PROFILE.CurrentUserAllHosts) -Force | Out-Null; Set-Content -Path $PROFILE.CurrentUserAllHosts -Value 'Write-Output \"PROFILE-LOAD-OK\"' -Encoding UTF8; & $PROFILE.CurrentUserAllHosts"`
条件：在授权快照主机上验证当前用户 profile 被加载时使用。
作用：创建目录与 profile 文件并执行，输出标记文本。
`powershell -NoProfile -Command "Remove-Item $PROFILE.CurrentUserAllHosts -Force -ErrorAction SilentlyContinue; Remove-Item (Split-Path $PROFILE.CurrentUserAllHosts) -Force -ErrorAction SilentlyContinue; Test-Path $PROFILE.CurrentUserAllHosts"`
条件：profile 验证结束后回滚时使用。
作用：删除 profile 文件与空目录，最后输出 False 表示无残留。
`powershell -NoProfile -Command "Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon' -Name Shell, Userinit | Select-Object Shell, Userinit"`
条件：核对登录外壳与用户初始化进程时使用。
作用：输出 Winlogon 的 Shell 与 Userinit 值，默认分别为 explorer.exe 与 userinit.exe 路径。

## 预期输出与失败分支

- Print Monitors 正常返回 rc=0，列出 Local Port、Standard TCP/IP Port、WSD Port 等 8 项；Print Processors 返回 rc=0，输出 winprint 等。
- IFEO 遍历在默认主机无输出；如出现 `Debugger=` 或 `GlobalFlag=` 行即线索项。
- `SilentProcessExit`、`AppCertDLLs`、`Winlogon\Notify` 默认不存在，`reg query` 输出 `ERROR: The system was unable to find the specified registry key or value.`、`rc=1`。
- AppInit_DLLs 输出空字符串、LoadAppInit_DLLs 输出 `0x0`；ATs 的 StartExe 既有数字编号也有 `%SystemRoot%` 路径。
- 普通用户创建 PowerShell profile 目录/文件可成功并读回标记；非管理员写 HKLM 返回 `ERROR: Access is denied.`、`rc=1`。

## 判读要点

- Print Monitor/Processor 由 spoolsv 在启动时加载 Driver 指定的 DLL，非默认名称或指向可写目录的路径优先核对签名与创建时间。
- IFEO 只看 Debugger 与 GlobalFlag 非空项；Vista 之后 IFEO Debugger 对服务进程不再生效，需按进程名区分范围。
- AppInit_DLLs 仅在 LoadAppInit_DLLs 非 0 时加载；AppCertDLLs 在 Session Manager 下，对进程创建路径有影响。
- Accessibility ATs 的 StartExe 通常为数字编号，出现绝对路径或 `.exe` 时需与系统默认值比对。
- Time Providers 与 Lsa 的 Security/Authentication Packages 变更影响系统进程加载，需结合 System 与 Security 事件核对。

## 对应检测观测

- Windows 注册表与启动链观测点见 [Windows 启动链检测映射](../Windows启动链全景/检测映射.md) 与 [Windows 启动链机制与源码拆解](../Windows启动链全景/机制与源码拆解.md)。
- 注册表写入事件优先查 4657（需 SACL）与 Sysmon 12/13/14；服务加载查 System 7045 与进程创建 4688。

## 相关

- 上级索引：[命令卡 README](README.md)；同批：[Windows 服务组件](Windows服务组件.md)、[检测映射与回滚](检测映射与回滚.md)、[Windows 认证与扩展代码卡](../代码卡/Windows认证与扩展.md)。
- 已有命令卡：[Windows 权限维持](../../../身份权限/凭据获取与身份攻击/后渗透命令卡/Windows持久化.md)、[Windows 服务管理](../../../Windows/服务管理/README.md)。

## 来源与许可

库内出处：项目补写（MIT）；命令依据隔离靶场 Windows 10 只读枚举与 PowerShell Profile 写入/回滚验证及 `reg` 帮助文档整理。
