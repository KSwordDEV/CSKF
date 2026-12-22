# Windows 主机基础信息查询（R-REC-10）

- 适用系统与版本：Windows 10 专业工作站版 10.0.19045（管理员会话，PowerShell 5.1.19041.7940、cmd）。
- 前提：目标主机的本机访问权限（本卡为管理员会话）；查询命令本身只读，不修改配置。
- 占位符：无（本机执行）；远程时把命令换到目标上执行。
- 证据状态：靶场实测（`work/redteam/lab-20261232/raw/run_w1.txt` 全 3949 行、`raw/run_w2.txt` 全 171 行、`raw/run_w3.txt` 全 167 行、`raw/run_w4.txt` 全 71 行）。

靶场：宿主 Windows 10 专业工作站版（`WANGWEICM-WORKS`），管理员会话，主机名 `WangWeiCM-Workspace`、`COMPUTERNAME=WANGWEICM-WORKS`。

## 系统版本与补丁

```cmd
ver
wmic os get Caption,Version,BuildNumber,OSArchitecture,InstallDate,LastBootUpTime /format:list
```
```powershell
Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,BuildNumber,OSArchitecture
Get-HotFix | Sort-Object InstalledOn | Select-Object HotFixID,Description,InstalledOn | Format-Table -AutoSize
```

实测（`run_w1.txt` 第 1–14 行、第 81–105 行）：

- `Microsoft Windows [Version 10.0.19045.7943]`。
- `Caption=Microsoft Windows 10 专业工作站版`、`BuildNumber=19045`、`OSArchitecture=64-bit`、`InstallDate=20260609112338.000000-240`、`LastBootUpTime=20261221001625.500000-240`。
- `Get-HotFix` 共 19 条，最近几条：`KB5126256`（2026/9/16）、`KB5127308`（2026/10/13）、`KB5134641`（2026/12/10）、`KB5137285`（2026/12/11）、`KB5143583`（2026/12/11）。

## 账户、组与权限

```cmd
whoami /all
net user
net localgroup administrators
```
```powershell
Get-Service WinRM,TermService,SessionEnv,RpcSs,lmhosts | Select-Object Name,Status,StartType
```

实测（`run_w1.txt` 第 20–124 行，`run_w3.txt` 第 1–19 行）：

- `whoami /all`：`wangweicm-works\administrator S-1-5-21-355541836-4150401518-3068619116-500`；组里 `BUILTIN\Administrators` 已启用，`Mandatory Label\High Mandatory Level S-1-16-12288`（第 27、47 行）。
- 特权（第 50–79 行）里 `SeDebugPrivilege`、`SeImpersonatePrivilege`、`SeChangeNotifyPrivilege` 等为 Enabled，其余（如 `SeSecurityPrivilege`、`SeTakeOwnershipPrivilege`）Disabled。
- `net user`：`Administrator`、`CodexSandboxOffline`、`CodexSandboxOnline`、`DefaultAccount`、`Guest`、`WDAGUtilityAccount`（第 111–112 行）。
- `net localgroup administrators` 只有 `Administrator`（第 116–124 行）；查询用 `Get-LocalGroupMember administrators` 也可。
- 服务（`run_w3.txt` 第 3–9 行）：`TermService Running Automatic`、`WinRM Running Automatic`、`SessionEnv Running Manual`、`RpcSs Running Automatic`、`lmhosts Running Manual`。

## 服务、共享、会话

```cmd
sc query state= all
net share
net session
quser
qwinsta
```

实测（`run_w1.txt` 第 125–3161 行、第 3162–3181 行，`run_w4.txt` 第 33–50 行）：

- `sc query state= all` 输出 3000 余行（每条服务 7 行 `SERVICE_NAME/DISPLAY_NAME/TYPE/STATE/...`），其中包含 `STOPPED` 与 `RUNNING`；见 `SERVICE_NAME: AdobeARMservice`、`STATE : 1 STOPPED`、`WIN32_EXIT_CODE : 1077`（第 127–131 行）。
- `net share`：`C$`、`D$`、`E$`、`F$`、`IPC$`、`ADMIN$`（指向 `C:\WINDOWS`）与自定义共享 `speed` → `D:\temp`（第 3167–3173 行）。
- `net session`：`There are no entries in the list.`（第 3177 行）。
- `quser`：`>administrator console 1 Active 登录时间 2026/12/21 0:18`（第 3181 行）；`qwinsta` 另显示 `console` Active、`rdp-tcp` Listen（`run_w4.txt` 第 35–39 行）。

## 网络与监听端口

```cmd
ipconfig /all
netstat -ano -p tcp | findstr LISTENING
netsh advfirewall show allprofiles state
```
```powershell
Get-NetTCPConnection -State Listen | Where-Object LocalPort -in 135,139,445,3389,5985,5986
```

实测（`run_w1.txt` 第 3877–3944 行，`run_w4.txt` 第 14–31 行）：

- `netstat -ano -p tcp | findstr LISTENING` 共 50 余行；`0.0.0.0` 上的监听有 `22,135,445,902,912,1026,2179,3389,5040,5985,7680,8000,13688,31100,31104,31105,47001,49664–49670,50052,50071`，以及 `127.0.0.1` 上的 `5432`（PostgreSQL）、`55432`、`50051` 等。
- `netsh advfirewall show allprofiles state`：Domain/Private/Public 三个 Profile 均为 `State ON`（第 3930–3943 行）。
- `Get-NetTCPConnection` 给出 PID 归属：`135` → `svchost` pid 1704，`3389` → `svchost` pid 1068，`445`/`5985` → `System` pid 4（`run_w4.txt` 第 15–31 行）。

## 失败输出与下一分支

- `whoami /priv` 只有少量特权且标 `Disabled`：当前是普通（中完整性）令牌，许多提权/SCM 操作会 `拒绝访问`——需提权会话复核。
- `net session` 返回 `System error 5 Access is denied`：会话查询需要管理员（本卡在管理员下为空列表）。
- `wmic ... | findstr` 在 cmd 里不要用 `| head`（`'head' is not recognized`）。
- `gwmi`/`Get-CimInstance` 报访问拒绝：检查 WMI 服务与 DCOM 权限；局部失败不影响其他段结果。

## 对应检测观测

- `whoami /all`、`net user`、`net share`、`sc query`、`quser`、`netstat`、`systeminfo` 的连续调用是典型主机侦察序列，EDR 可关注同一进程短时内多次枚举。
- 进程创建（4688/Sysmon 1）会记录 `cmd.exe`、`powershell.exe` 及这些子命令的命令行。
- 监听端口和 `netstat` 输出可与防火墙日志、Sysmon Event 3 的网络连接记录交叉核对。

## 来源与许可

- Windows 内置命令在宿主 Windows 10 10.0.19045 管理员会话实测；原始输出在 `work/redteam/lab-20261232/raw/run_w1.txt` 等（本地，被 `.gitignore` 忽略）。
- 项目自行补写，许可 MIT。
