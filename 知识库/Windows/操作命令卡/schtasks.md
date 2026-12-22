# schtasks 本地任务（R-WTOOL-10）

- 适用系统与版本：Windows 10/11；实测 Windows 10 专业工作站版 10.0.19045。
- 前提：查询普通用户可看；创建/删除/运行需要管理员。
- 占位符：`<TASK>`、`<OUT>`。
- 证据状态：靶场实测（宿主机 Windows 10 专业工作站版 19045；`work/redteam/lab-20261231/raw/run1b.txt` 等）。 `run2.txt:265-310`。

## 列出任务与导出 XML

```powershell
schtasks /query /fo LIST | Out-File <OUT>\tasks.txt
schtasks /query /tn "<TASK>" /xml | Out-File <OUT>\task.xml -Encoding Unicode
```

实测（`run2.txt:265-287`）：`/query /fo LIST` 251 行，含 `\Clash Verge (Admin)`、`\Kaspersky_Upgrade_Launcher_...`、`\NvDriverUpdateCheckDaily_...`、`\OneDrive Per-Machine Standalone Update Task` 等。`/query /tn ... /xml`（`run2.txt:288-310`）输出 75 行 UTF-16 XML，`<RegistrationInfo>` 里有 `SecurityDescriptor`、`<Source>`、`<Author>`、`<Description>`、`<URI>\Microsoft\Windows\Defrag\ScheduledDefrag</URI>`。

## XML 里看什么

- `<Principals>` → 以哪个账户运行、是否以最高权限运行（`<RunLevel>HighestAvailable</RunLevel>`）。
- `<Actions>` → `Command` 与 `Arguments` 拼出真实可执行路径。
- `<Triggers>` → 什么时候触发（登录、启动、时间、事件）。
- `<SecurityDescriptor>` → 谁能改这个任务（例如 `BA`/`SY`/`AU` 的访问位）。

## 失败输出与下一分支

- `/xml` 输出乱码 → 输出文件按 UTF-16 读（`-Encoding Unicode`）。
- 中文任务名在命令行里匹配失败 → 用 `Get-ScheduledTask` + `Export-ScheduledTask` 按对象处理。
- 想看任务上次运行结果 → `schtasks /query /tn "<TASK>" /v /fo LIST`，重点看 `Last Result`、`Last Run Time`、`Run As User`。

## 对应检测观测

- 计划任务创建/修改对应 4698/4699/4700/4702；运行记录见 `Microsoft-Windows-TaskScheduler/Operational`。
- 任务命令落在 `AppData`、`Temp` 或 PowerShell 解释器上时值得复核。

## 来源与许可

- Microsoft schtasks 命令参考；本机实测 `run2.txt:265-310`。
- 项目自行补写，许可 MIT。
