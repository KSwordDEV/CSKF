# Windows 日志导出（R-DFIR-08）

- 适用系统与版本：Windows 10 Pro for Workstations（NT 10.0.19045）；导出后在 Kali 侧用 libevtx-utils 校验。
- 前提：`Security` 日志与部分通道需要管理员权限；`Application`/`System`/`Windows PowerShell` 等普通用户可导出。`NTUSER.DAT` 被占用另算。
- 占位符：`<OUT>`（输出 .evtx 路径）、`<LOGNAME>`（日志通道名）。
- 证据状态：靶场实测（`work/redteam/lab-20261228/raw/elevated_collect.log`、`elevated_collect2.log`；`raw/run1.txt` 第 303–308 行；`run5.txt` 第 3–50 行）。

## 导出命令

```powershell
# 导出单个通道到 evtx 文件（需要该通道的读权限）
wevtutil epl <LOGNAME> <OUT>.evtx
# 例：Security（需提权）、System、Application、Windows PowerShell
wevtutil epl Security <OUT>\Security_export.evtx
wevtutil epl System <OUT>\System_export.evtx
# 查通道信息（是否启用、日志文件路径、最大大小）
wevtutil gl Security
```

实测：非提权会话里 `wevtutil epl` 能导出 `Application`、`System`、`Windows PowerShell`、`Microsoft-Windows-PowerShell_Operational`，但 `Security` 报权限不足；通过 UAC 提权会话（`Start-Process ... -Verb RunAs` 跑脚本）后成功导出 `Security_export.evtx`（21,041,152 字节）、`System_export.evtx`（21,041,152 字节）、`Application_export.evtx`（21,041,152 字节）、`Windows_PowerShell.evtx`（15,798,272 字节）、`Microsoft-Windows-PowerShell_Operational.evtx`（15,798,272 字节），`Microsoft-Windows-TaskScheduler_Operational.evtx`（69,632 字节）。提权日志见 `raw/elevated_collect.log`，末尾 `done 2026-12-21T20:37:45...`。

## 过滤读取（不落盘）

```powershell
# 普通用户只能读非安全通道；-MaxEvents 限制条数避免刷屏
Get-WinEvent -LogName System -MaxEvents 5 | Select-Object Id,TimeCreated | Format-Table
# 按条件过滤：指定日志 + 事件 ID + 时间范围
Get-WinEvent -FilterHashtable @{LogName='System'; Id=7045; StartTime=(Get-Date).AddDays(-2)}
# 读 Security 需要管理员 PowerShell；非提权会报错
Get-WinEvent -LogName Security -MaxEvents 3
```

实测（非提权）：`Get-WinEvent -LogName Security -MaxEvents 3` 返回 `To access the 'Security' log start PowerShell with elevated user rights. Error: Attempted to perform an unauthorized operation.`；`Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4624}` 报 `参数错误`（同一权限问题）。

## 一段时间内的自动导出

```powershell
# 定时把指定通道导出成 evtx，防止日志被覆盖
$ts = Get-Date -Format 'yyyyMMddHHmmss'
wevtutil epl System "D:\evidence\System_$ts.evtx"
```

判读：`wevtutil epl` 是**整通道复制**，日志被覆盖之前导出才完整；事件日志默认循环覆盖（Security 常见的默认上限取决于系统配置，`wevtutil gl Security` 的 `maxSize` 能看）。导出后立刻 `Get-FileHash` 记录，见 [证据哈希.md](证据哈希.md)。

## 失败输出与下一分支

- `To access the 'Security' log start PowerShell with elevated user rights.` → 用管理员会话；在自动化脚本里用 `Start-Process -Verb RunAs`。
- `wevtutil` 报 `The system cannot find the file specified` → 通道名拼错或该通道未启用；`wevtutil el` 列全部通道名。
- 导出文件大小 0 → 通道为空（如 `TaskScheduler_Operational` 在本机 0 条）或没有权限；对照 `evtxinfo` 复核。
- 导出后在 Linux 上解析失败 → 检查是不是导成了 `.evtx` 二进制而不是文本（`-f xml` 是格式化输出，`-f text` 才是文本），见 [事件日志解析.md](事件日志解析.md)。

## 对应检测观测

- `wevtutil epl` 会在审计日志留下读取记录（Security 类日志尤其明显）；取证导出时间要能从时间线里与攻击区分。
- 攻击者也会用 `wevtutil cl` 清日志（留下 1102 事件）；导出前先确认日志没有被人清空。

## 来源与许可

- 命令来自 Windows 10 实测与 `wevtutil` 帮助；本页项目自行补写，许可 MIT。原始文件在 `work/redteam/lab-20261228/raw/`（本地）。
