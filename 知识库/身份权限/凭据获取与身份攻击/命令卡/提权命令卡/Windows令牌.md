# Windows 令牌与特权（R-CRD-09）

- 服务：Windows 访问令牌、组与完整性级别、特权 ｜ 端口：— ｜ 动作：查看当前令牌的组/完整性/特权，用 `runas /trustlevel` 做降权对照，并对比进程令牌属主 ｜ 工具：`whoami`、`runas`、PowerShell CIM ｜ 适用系统与版本：Windows 10/11；Windows PowerShell 5.1 与 PowerShell 7 ｜ 前提：本地已登录会话；只读查看，不改系统状态 ｜ 占位符：— ｜ 证据状态：靶场实测

## 高完整性管理员令牌

`whoami /all`
条件：需要一次看全当前令牌的用户、SID、组、特权与完整性级别时使用。
作用：输出 `USER`/`GROUP`/`PRIVILEGES` 三段；高完整性管理员会话下可见 `BUILTIN\Administrators` 为 `Enabled group, Group owner`，以及 `Mandatory Label\High Mandatory Level S-1-16-12288`。
`whoami /groups | Select-String -Pattern 'Administrators|Mandatory Level'`
条件：只关心当前是否处于 Administrators 组生效状态以及完整性标签时使用。
作用：`/groups` 列出组与标签，`Select-String` 过滤两行；`Enabled group` 表示组已启用，`Group used for deny only` 表示仅用于拒绝（常见于 UAC 拆分的中完整性与会话）。
`whoami /priv`
条件：查看当前令牌里哪些特权已启用、哪些被禁用时使用。
作用：高完整性管理员会话通常只有少数特权为 `Enabled`（如 `SeDebugPrivilege`、`SeChangeNotifyPrivilege`、`SeImpersonatePrivilege`、`SeCreateGlobalPrivilege`），`SeTakeOwnershipPrivilege`、`SeBackupPrivilege`、`SeRestorePrivilege`、`SeLoadDriverPrivilege`、`SeShutdownPrivilege` 等为 `Disabled`。`whoami /priv` 本身不能判断是否在猜提权或已发生转储。

## 用 runas /trustlevel 做降权对比

`runas /trustlevel:0x20000 "cmd /c whoami /groups > C:\temp\trust_groups.txt 2>&1"`
条件：以受限令牌（`0x20000`）启动子进程、对比降权后的组时使用；输出重定向到文件再读。
作用：`/trustlevel` 只支持受限级别（`0x20000`）。对照结果通常为：`BUILTIN\Administrators` 变为 `Group used for deny only`，特权仅剩 `SeChangeNotifyPrivilege Enabled`，但 `Mandatory Label` 可能仍显示 `High Mandatory Level S-1-16-12288`——说明该参数只剥离组与特权、不保证降到中完整性，不能当作 UAC 绕过的验证路径。
`runas /trustlevel:0x20000 "cmd /c whoami /priv > C:\temp\trust_priv.txt 2>&1"`
条件：单独收集受限令牌下的特权列表时使用。
作用：输出重定向到 `C:\temp\trust_priv.txt`；子命令用 `cmd /c` 调 `whoami.exe`，避免 PowerShell 别名只输出用户名或空结果。

## 进程令牌属主对比

`Get-CimInstance Win32_Process | Where-Object { $_.Name -in 'services.exe','lsass.exe','winlogon.exe','explorer.exe' } | ForEach-Object { $o = Invoke-CimMethod -InputObject $_ -MethodName GetOwner; "{0} pid={1} owner={2}\{3}" -f $_.Name,$_.ProcessId,$o.Domain,$o.User }`
条件：对比关键系统进程与当前桌面进程的令牌属主时使用。
作用：`Where-Object` 选出四个进程，`Invoke-CimMethod ... GetOwner` 取属主，`-f` 格式化输出进程名、PID 与 `域\用户`。通常 `services.exe`、`lsass.exe`、`winlogon.exe` 属主为 `NT AUTHORITY\SYSTEM`，`explorer.exe` 为当前交互登录用户。

## 预期输出与失败分支

- `runas /trustlevel` 子进程输出不出现在当前控制台：子进程在独立桌面/窗口，改为重定向到文件，或用 `Start-Process -RedirectStandardOutput` 收集。
- 脚本内 `whoami` 只有用户名或输出为空：确认调用的是 `whoami.exe`（如 `cmd /c whoami.exe`）而不是 PowerShell 别名，不要把空输出当作结论。
- `whoami /priv` 中 `SeDebugPrivilege Enabled` 只是管理员高完整性令牌的常态，不能单凭它判断已提权或发生转储；应与 4688/4672 等事件关联。
- `/trustlevel` 下完整性标签仍为 High 时，不要据此宣称已获中完整性令牌；如需观测完整性变化，用 Sysmon 进程事件或 ETW。
- `whoami /groups` 显示 Administrators 为 `Group used for deny only` 说明当前是过滤后的中完整性令牌（UAC 拆分），进程确以高完整性运行应以 `S-1-16-12288` 为准。
- 高完整性令牌下 `whoami /priv` 本身看不出是否在尝试提权；要结合 [服务与安装器.md](服务与安装器.md) 的可写权限检查与进程/服务事件。

## 对应检测观测

- 4672（分配新登录特权）记录 `SeDebugPrivilege` 等敏感特权的分配；4688 创建 `runas.exe`/`whoami.exe`。
- 令牌完整性级别可用 Sysmon 进程事件或 ETW 观测；未部署相应日志时不产生。
- 安全日志中的 4672 在管理员登录时即出现，单看它不能证明提权，需结合进程链与后续动作。

## 相关

- 机制正文：[令牌与权限模型](../../令牌与权限模型/README.md)、[LSASS内存转储-T1003.001.md](../../LSASS内存转储-T1003.001.md)
- 同一批次：[UAC绕过.md](UAC绕过.md)、[LSASS转储.md](../凭据命令卡/LSASS转储.md)
- 检测规则：[Windows审计证据](../../../../检测响应/Windows审计证据/README.md)

## 来源与许可

- Windows 自带 `whoami`、`runas`，以及 PowerShell CIM cmdlet；项目自行补写，MIT 许可。
- 卡片只保留命令与判读，不含单机用户名、SID 与输出记录。
