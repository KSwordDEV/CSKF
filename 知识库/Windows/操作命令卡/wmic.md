# wmic 常用查询（R-WTOOL-07）

- 适用系统与版本：Windows 10（19045）；`wmic` 在较新系统上已弃用，可用 PowerShell CIM/WMI 替代（`Get-CimInstance`）。实测 Windows 10 专业工作站版 10.0.19045。
- 前提：普通用户可查大部分只读信息；部分类需要管理员。
- 占位符：`<OUT>`。
- 证据状态：靶场实测（宿主机 Windows 10 专业工作站版 19045；`work/redteam/lab-20261231/raw/run1b.txt` 等）。 `run2.txt:1-105`、`run3.txt:1-44`。

## 进程、服务与补丁

```powershell
wmic process get Name,ProcessId,CommandLine /format:csv | Out-File <OUT>\proc.csv
wmic service get Name,DisplayName,PathName,StartMode /format:csv | Out-File <OUT>\svc.csv
wmic qfe get HotFixID,InstalledOn,InstalledBy | Out-File <OUT>\qfe.txt
wmic product get Name,Version | Out-File <OUT>\installed.txt
```

实测（`run2.txt:1-23`、`run3.txt:1-21`）：`process` 676 行 CSV；`service` 323 行 CSV（列 `Node,DisplayName,Name,PathName,StartMode`）；`qfe` 20 行，含 `KB5137285`（12/11/2026）、`Security Update KB5143583`（12/11/2026）、`KB5066790`（6/10/2026）等；`product` 1661 行（Software 安装清单，`Python 3.12.13 Core Interpreter (64-bit)`、`REDlauncher 5.6.0.18` 等）。

## 用户、启动项与卷影副本

```powershell
wmic useraccount get Name,SID,Disabled
wmic startup get Caption,Command,Location,User
wmic shadowcopy get InstallDate,DeviceObject 2>&1 | Out-File <OUT>\shadow.txt
```

实测（`run2.txt:75-105`）：`useraccount` 6 个账户（`Administrator`/`CodexSandboxOffline`/`CodexSandboxOnline` 启用，`DefaultAccount`/`Guest`/`WDAGUtilityAccount` 停用，SID `S-1-5-21-...-500/1001/1002/503/501/504`）；`startup` 18 行，既有 `Startup` 文件夹快捷方式也有 `HKU\...\CurrentVersion\Run` 项（`Steam`、`Snow Shot`、`top.z-tools`、`OneDrive`、`WorkBuddy`、`Mathworks Service Host`、`MicrosoftEdgeAutoLaunch_...`、`SecurityHealth`、`Everything`、`PDF24`）。`wmic shadowcopy` 报 `ERROR: Description = Initialization failure`（`run3.txt:31-44`）。

## 失败输出与下一分支

- 管道 `| head` 在 `cmd` 里报 `'head' 不是内部或外部命令`（`run2.txt:24-28`）→ 用 `Select-Object -First` 或在 PowerShell 里跑。
- 输出列错位或含换行 → 用 `/format:csv` 再用 `Import-Csv -Header` 解析。
- `wmic` 在新系统上不可用或报错 → 换 `Get-CimInstance Win32_Process` 等（字段名不同，注意映射）。

## 对应检测观测

- `wmic process` 的 `CommandLine` 在 4688 进程审计（含命令行时）可对照；`qfe` 用来确认补丁状态，是应急响应里确认缺失补丁的基线。
- `startup` 与 Autoruns 对应，两处都出现且路径异常时要交叉确认。

## 来源与许可

- Microsoft wmic 文档（WMI 命令行）；本机实测 `run2.txt:1-105`、`run3.txt:1-44`。
- 项目自行补写，许可 MIT。
