# Windows 日志导出（R-DFIR-08）

- 服务：Windows 事件日志（EVTX）通道 ｜ 端口：— ｜ 动作：导出事件日志通道、按条件读取并安排定时导出 ｜ 工具：`wevtutil`、`Get-WinEvent`、`Get-Date` ｜ 适用系统与版本：Windows 10/11（NT 10.0，x64） ｜ 前提：`Security` 等受保护通道需管理员会话；`Application`、`System`、`Windows PowerShell` 等普通用户可导出；`NTUSER.DAT` 被占用另计 ｜ 占位符：`<OUT>`（输出目录）、`<LOGNAME>`（日志通道名） ｜ 证据状态：靶场实测

## 导出命令

`wevtutil epl <LOGNAME> <OUT>\<LOGNAME>_export.evtx`
条件：需要导出单个通道到 evtx 文件，且当前会话拥有该通道读权限时执行。
作用：`epl` 把整个通道复制为 `.evtx` 文件，第一个参数是通道名，第二个是输出路径。

`wevtutil epl Security <OUT>\Security_export.evtx`
条件：已通过 UAC 或管理员会话提权，需要导出 `Security` 通道时执行。
作用：导出安全审计日志；非提权会话会报权限不足。

`wevtutil epl System <OUT>\System_export.evtx`
条件：导出 `System` 通道时执行，普通用户即可。
作用：生成系统日志 `.evtx` 文件。

`wevtutil gl Security`
条件：需要查看通道是否启用、日志文件路径与最大大小时执行。
作用：`gl` 输出通道配置，`maxSize` 可用于判断循环覆盖窗口。

## 过滤读取（不落盘）

`Get-WinEvent -LogName System -MaxEvents 5 | Select-Object Id,TimeCreated | Format-Table`
条件：普通用户读取非安全通道，快速预览时执行。
作用：`-LogName` 指定通道，`-MaxEvents` 限制条数避免刷屏，`Select-Object` 只取事件 ID 与时间。

`Get-WinEvent -FilterHashtable @{LogName='System'; Id=7045; StartTime=(Get-Date).AddDays(-2)}`
条件：按通道、事件 ID 与时间范围过滤，例如查找近两天服务安装事件时执行。
作用：`-FilterHashtable` 在服务端过滤，`Id=7045` 为服务安装事件，`StartTime` 限定时间窗。

`Get-WinEvent -LogName Security -MaxEvents 3`
条件：需要读取 `Security` 通道；必须在管理员 PowerShell 中执行。
作用：非提权会报 `To access the 'Security' log start PowerShell with elevated user rights.`。

## 一段时间内的自动导出

`$ts = Get-Date -Format 'yyyyMMddHHmmss'; wevtutil epl System "<OUT>\System_$ts.evtx"`
条件：需要定时把指定通道导出为带时间戳的 evtx、防止日志被覆盖时执行。
作用：先用 `Get-Date` 生成时间戳变量，再导出 `System` 通道到带时间戳的文件。

判读：`wevtutil epl` 是整通道复制，必须在日志被覆盖之前导出才完整；事件日志默认循环覆盖，覆盖上限由各通道的 `maxSize` 决定，可用 `wevtutil gl Security` 查看。导出后立刻计算哈希并记录，见 [证据哈希.md](证据哈希.md)。

## 预期输出与失败分支

- `To access the 'Security' log start PowerShell with elevated user rights.` → 改用管理员会话；自动化脚本里通过 `Start-Process -Verb RunAs` 启动提权脚本。
- `wevtutil` 报 `The system cannot find the file specified` → 通道名拼错或该通道未启用；用 `wevtutil el` 列出全部通道名。
- 导出文件大小为 0 → 通道为空或没有权限；用 `evtxinfo` 复核该文件是否包含记录。
- 导出后在 Linux 上解析失败 → 检查导出的是 `.evtx` 二进制而非文本（`-f xml` 是格式化输出，`-f text` 才是文本），见 [事件日志解析.md](事件日志解析.md)。

## 对应检测观测

- `wevtutil epl` 会在审计日志留下读取记录（Security 类日志尤其明显）；取证导出时间要能从时间线里与攻击区分。
- 攻击者也会用 `wevtutil cl` 清空日志（留下 1102 事件）；导出前先确认日志没有被清空。

## 来源与许可

- 命令来自 Windows 10/11 的 `wevtutil`、`Get-WinEvent` 实测与帮助；本页项目自行补写，许可 MIT。
