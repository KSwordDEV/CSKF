# schtasks 本地任务（R-WTOOL-10）

- 服务：Windows 任务计划程序（计划任务） ｜ 端口：— ｜ 动作：列出计划任务、导出单任务 XML 并判读主体、动作、触发器与安全描述符 ｜ 工具：`schtasks`、`Get-ScheduledTask`、`Export-ScheduledTask` ｜ 适用系统与版本：Windows 10/11 ｜ 前提：查询普通用户可看；创建/删除/运行任务需要管理员 ｜ 占位符：`<TASK>`、`<OUT>` ｜ 证据状态：靶场实测

## 列出任务与导出 XML

`schtasks /query /fo LIST | Out-File <OUT>\tasks.txt`
条件：需要全量列出本机计划任务并落盘时使用。
作用：`/query` 列出任务，`/fo LIST` 逐字段输出，`Out-File` 写入文件。
`schtasks /query /tn "<TASK>" /xml | Out-File <OUT>\task.xml -Encoding Unicode`
条件：需要导出单个任务的完整 XML（判读主体、动作、触发器、安全描述符）时使用。
作用：`/tn` 指定任务名（可用 `\` 开头的完整路径），`/xml` 输出 UTF-16 XML，`-Encoding Unicode` 让落盘编码与 XML 一致。
`schtasks /query /tn "<TASK>" /v /fo LIST`
条件：需要看任务上次运行结果与运行账户时使用。
作用：`/v` 详细输出，重点看 `Last Result`、`Last Run Time`、`Run As User`。
`Get-ScheduledTask -TaskName "<TASK>" | Export-ScheduledTask`
条件：任务名含中文或命令行匹配失败时，改用对象方式处理。
作用：`Get-ScheduledTask` 按对象取任务，`Export-ScheduledTask` 输出其 XML，避免命令行字符集问题。

## XML 里看什么

- `<RegistrationInfo>` → `Author`、`Description`、`URI`（任务在任务计划程序库中的路径）、`SecurityDescriptor`。
- `<Principals>` → 以哪个账户运行、是否以最高权限运行（`<RunLevel>HighestAvailable</RunLevel>`）。
- `<Actions>` → `Command` 与 `Arguments` 拼出真实可执行路径。
- `<Triggers>` → 什么时候触发（登录、启动、时间、事件）。
- `<SecurityDescriptor>` → 谁能改这个任务（例如 `BA`/`SY`/`AU` 的访问位）。

## 预期输出与失败分支

- `/query /fo LIST`：每个任务一个 `Folder:`、`HostName:`、`TaskName:`、`Next Run Time:`、`Status:` 块；第三方软件的更新器、驱动检查任务与系统任务混排，条目数随已装软件变化。
- `/query /tn "<TASK>" /xml`：输出 UTF-16LE XML，含 `RegistrationInfo`、`Principals`、`Triggers`、`Actions`、`Settings` 等节点。
- `/xml` 输出乱码 → 输出文件按 UTF-16 读取（`-Encoding Unicode`）。
- 中文任务名在命令行里匹配失败 → 用 `Get-ScheduledTask` + `Export-ScheduledTask` 按对象处理。
- 想看任务上次运行结果 → `schtasks /query /tn "<TASK>" /v /fo LIST`，重点看 `Last Result`、`Last Run Time`、`Run As User`。
- 任务命令落在 `AppData`、`Temp` 或使用 PowerShell/脚本解释器时值得复核。

## 对应检测观测

- 计划任务创建/修改对应 4698/4699/4700/4702；运行记录见 `Microsoft-Windows-TaskScheduler/Operational`。
- 任务命令落在用户目录或使用脚本解释器时值得复核；与 [Autoruns.md](Autoruns.md) 的 Scheduled Tasks 类别交叉确认。

## 来源与许可

- Microsoft `schtasks` 命令参考、`Get-ScheduledTask`/`Export-ScheduledTask` 帮助。
- 项目自行补写，许可 MIT。
