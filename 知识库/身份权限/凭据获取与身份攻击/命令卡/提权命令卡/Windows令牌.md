# Windows 令牌与特权（R-CRD-09）

- 适用系统与版本：Windows 10 Pro for Workstations 10.0.19045.7943；管理员高完整性会话与 `runas /trustlevel` 低特权令牌对比。
- 前提：本地已登录会话；查看令牌不改系统状态。
- 占位符：无。
- 证据状态：靶场实测（`work/redteam/lab-20261234/raw/run_w1.txt`、`run_w2.txt`、`run_w3.txt`）。

## 高完整性管理员令牌

```powershell
whoami /all
whoami /groups | Select-String -Pattern 'Administrators|Mandatory Level'
whoami /priv
```

实测（`run_w2.txt:2-63`）：当前用户 `wangweicm-works\administrator`，SID `S-1-5-21-355541836-4150401518-3068619116-500`；`BUILTIN\Administrators` 为 `Enabled group, Group owner`（第 21 行）；`Mandatory Label\High Mandatory Level S-1-16-12288`（第 31 行）。25 个特权中已启用 4 个：`SeDebugPrivilege`、`SeChangeNotifyPrivilege`、`SeImpersonatePrivilege`、`SeCreateGlobalPrivilege`（第 52、54、58、59 行），其余 `SeTakeOwnershipPrivilege`、`SeBackupPrivilege`、`SeRestorePrivilege`、`SeLoadDriverPrivilege`、`SeShutdownPrivilege` 等均为 `Disabled`。精简摘要见 `run_w1.txt:123-135`。

## 用 runas /trustlevel 做降权对比

```powershell
# runas 的 trustlevel 只支持受限令牌；0x20000 是受限级别
runas /trustlevel:0x20000 "cmd /c whoami /groups > C:\temp\trust_groups.txt 2>&1"
runas /trustlevel:0x20000 "cmd /c whoami /priv > C:\temp\trust_priv.txt 2>&1"
```

实测（`run_w2.txt:86-88`）：脚本里直接执行 `runas /trustlevel:0x20000 whoami` 没有输出到当前会话，改为输出文件后得到结果（`run_w1.txt:49-73`）：
- `BUILTIN\Administrators` 变为 `Group used for deny only`（`run_w1.txt:55`）；
- 令牌的 `Mandatory Label` 仍显示 `High Mandatory Level S-1-16-12288`（`run_w1.txt:65`、`run_w3.txt:44`）；
- 特权只剩 `SeChangeNotifyPrivilege Enabled`（`run_w1.txt:66-73`、`run_w3.txt:45-52`）。
- 另一个复测 `whoami_medium_test` 输出仍带 High 标签（`run_w3.txt:111-135`）。说明在该机上 `/trustlevel` 只剥离了特权与管理员组，并未把完整性标签降到 Medium；不要再拿它的标签当作 UAC 绕过的已验证路径。

## 进程令牌属主对比

```powershell
Get-CimInstance Win32_Process | Where-Object { $_.Name -in 'services.exe','lsass.exe','winlogon.exe','explorer.exe' } |
  ForEach-Object { $o = Invoke-CimMethod -InputObject $_ -MethodName GetOwner; "{0} pid={1} owner={2}\{3}" -f $_.Name,$_.ProcessId,$o.Domain,$o.User }
```

实测（`run_w1.txt:117-121`）：`services.exe` pid 1464、`lsass.exe` 1492、`winlogon.exe` 1836 属主 `NT AUTHORITY\SYSTEM`；`explorer.exe` 38704 属主 `WANGWEICM-WORKS\Administrator`。

## 失败输出与下一分支

- `runas` 重定向到当前控制台看不到输出：写到文件或用 `Start-Process -RedirectStandardOutput`（本批用文件）。
- `whoami` 在脚本里只输出用户名不输出组：确认调用的是 `whoami.exe /groups` 而不是 PowerShell 别名；`run_w1.txt:2-18` 的那几段就是空输出，不要引用。
- 高完整性令牌下 `whoami /priv` 本身看不出是否在猜提权；要结合 [服务与安装器.md](服务与安装器.md) 的可写权限检查。

## 对应检测观测

- 4672（分配新登录特权）对 `SeDebugPrivilege` 等敏感特权的记录；4688 创建 `runas.exe`/`whoami.exe`。
- 令牌完整性级别可用 Sysmon 进程事件或 ETW 观测；本机未开 Sysmon。

## 相关

- 机制正文：[令牌与权限模型](../../令牌与权限模型/README.md)、[LSASS内存转储-T1003.001.md](../../LSASS内存转储-T1003.001.md)
- 同一批次：[UAC绕过.md](UAC绕过.md)、[LSASS转储.md](../凭据命令卡/LSASS转储.md)
- 检测规则：[Windows审计证据](../../../../检测响应/Windows审计证据/README.md)

## 来源与许可

- Windows 自带 `whoami`、`runas`、PowerShell CIM；项目自行补写。
- 原始输出在 `work/redteam/lab-20261234/raw/run_w1.txt`、`run_w2.txt`、`run_w3.txt`（本地，被 `.gitignore` 忽略）。
