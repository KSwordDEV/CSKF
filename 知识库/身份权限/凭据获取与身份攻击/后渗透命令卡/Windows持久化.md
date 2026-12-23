# Windows 权限维持机制核对（R-POST-14）

服务：Windows 启动项、服务、计划任务与 WMI 订阅 ｜ 端口：— ｜ 动作：列出并试建注册表 Run 键、服务、计划任务与 WMI 订阅，随后回滚并验证 ｜ 工具：`reg`/`New-ItemProperty`、`sc`、`schtasks`、`Get-ScheduledTask`、`Get-CimInstance`、`Get-Service` ｜ 适用系统与版本：Windows 10/11；服务与系统级任务创建需管理员高完整性 ｜ 前提：授权主机与测试账号；仅在自有可回滚项上验证，测试后删除并核对无残留 ｜ 占位符：`<PAYLOAD>`、`<TASK_NAME>` ｜ 证据状态：靶场实测

## 注册表 Run 键

`Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" | Format-List`
条件：枚举当前用户开机启动项时使用。
作用：输出名称与命令行；还有 `RunOnce`、`HKLM\...\Run` 与 `WOW6432Node` 三处需分别查。
`New-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name rposttest -Value "<PAYLOAD>" -PropertyType String -Force`
条件：验证当前用户是否可写入启动项时使用（受控测试）。
作用：HKCU 普通用户可写，写入成功即返回属性值；测试后立即删除。
`Remove-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name rposttest`
条件：回滚测试启动项时使用。
作用：删除后该项从 Run 键消失；用 `Get-ItemProperty` 复核无残留。

## 服务与计划任务

`sc.exe create rposttest binPath= "<PAYLOAD>" start= demand`
条件：验证是否有权限创建系统服务时使用（cmd）。
作用：`binPath=` 后的空格是 sc 语法必需；非管理员返回 `[SC] OpenSCManager FAILED 5: Access is denied.`，`rc=5`。
`sc.exe delete rposttest`
条件：删除测试服务时使用。
作用：删除成功返回 `[SC] DeleteService SUCCESS`；服务不存在返回 1060。
`schtasks /create /tn rposttest /tr "<PAYLOAD>" /sc once /st 23:59 /f`
条件：验证能否创建计划任务时使用（cmd）。
作用：`/sc once` 单次触发、`/st` 指定时刻、`/f` 覆盖同名；非管理员返回 `ERROR: Access is denied.`。
`Get-ScheduledTask | Select-Object TaskPath,TaskName,State`
条件：清点已有计划任务、发现可疑持久化项时使用。
作用：输出任务路径、名称与状态；系统任务集中在 `\Microsoft\Windows\`，自定义任务多位于根路径。

## WMI 订阅与清理核对

`Get-CimInstance -Namespace root\subscription -ClassName __EventFilter | Select-Object Name,Query`
条件：检查是否存在 WMI 永久事件订阅（事件筛选器）时使用。
作用：输出过滤器名与 WQL 查询；默认工作站只有系统自带项（如 SCM Event Log Filter）。
`Get-CimInstance -Namespace root\subscription -ClassName CommandLineEventConsumer | Select-Object Name,CommandLineTemplate`
条件：检查 WMI 事件消费者及其命令行时使用。
作用：正常主机通常无此类对象；出现则需追查是什么写入的。

## 预期输出与失败分支

- HKCU Run 键普通用户可写，创建与删除均返回成功；删除后再读无该项。
- `sc create` 在非管理员返回 `Access is denied`（rc=5），`sc delete` 返回 1060；`schtasks /create` 非管理员返回 `ERROR: Access is denied.`。
- `Get-ScheduledTask` 需要管理员时某些任务字段不可见，但列表可读。
- WMI 订阅创建需管理员，普通权限 `Get-CimInstance` 可读；本批未创建订阅，只读核对。

## 判读要点

- 权限差异决定可用维持方式：低权用户只能 HKCU 与用户级任务，系统级服务与系统任务需高完整性。
- 每种机制都要有对应的检查与清理命令，并保留回滚验证输出。
- COM/DLL 劫持维持见 [COM与DLL劫持](COM与DLL劫持.md)；检测项见 [检测联动](检测联动.md)。

## 对应检测观测

- Run 键修改产生 4657（注册表值修改）；服务创建产生 7045、4688；计划任务创建产生 106（Task Scheduler）与 4688。
- 审计字段见 [Windows审计证据](../../../检测响应/Windows审计证据/README.md)；持久化检测面见 [持久化与启动链](../../../检测响应/持久化与启动链/README.md)。

## 相关

- 上级索引：[后渗透命令卡 README](README.md)；同批：[后门账户](后门账户.md)、[清理回滚](清理回滚.md)。
- 相关命令卡：[任务与COM](../命令卡/提权命令卡/任务与COM.md)、[服务与安装器](../命令卡/提权命令卡/服务与安装器.md)。

## 来源与许可

库内出处：项目补写（MIT）；命令依据隔离靶场中对应系统工具实测与官方文档核对整理。
