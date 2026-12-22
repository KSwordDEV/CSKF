# 计划任务与 COM 提权线索（R-CRD-12）

- 服务：Windows 计划任务（Task Scheduler）与 COM 对象注册 ｜ 端口：— ｜ 动作：枚举计划任务概览与单个任务 XML、检查任务文件 ACL、抽样 COM `LocalServer32` 指向 ｜ 工具：`schtasks`、AccessChk、PowerShell `Get-ChildItem`/`Get-ItemProperty` ｜ 适用系统与版本：Windows 10/11（管理员高完整性会话）；Sysinternals AccessChk 6.1x ｜ 前提：管理员可读 `C:\Windows\System32\Tasks` 与 `HKLM\SOFTWARE` 注册表；只读检查，不创建或修改任务、不劫持 COM ｜ 占位符：`<TASK_NAME>` ｜ 证据状态：靶场实测

## 计划任务清单与动作

`schtasks /query /fo csv /nh > C:\temp\tasks.csv`
条件：先导出全部任务概览供筛选时使用；任务多、CSV 行较长，重定向到文件再读。
作用：`/query` 查询任务、`/fo csv` CSV 格式、`/nh` 去掉表头。每行含任务名、下次运行时间、状态等；随后可按运行账户（SYSTEM/Administrator）或路径筛出以高权限运行的任务。
`schtasks /query /tn "<TASK_NAME>" /xml`
条件：查看单个任务的完整定义（动作、触发条件、运行账户、RunLevel）时使用；`<TASK_NAME>` 写任务的相对路径。
作用：`/tn` 指定任务名，`/xml` 输出任务 XML；关注 `<Command>`、`<Arguments>`、`<UserId>` 与 `<RunLevel>`。以 SYSTEM 或 `HighestAvailable` 运行、且命令行指向可写目录的任务是本地提权面。任务名带反斜杠开头为根下任务，子目录任务要写完整相对路径。

## 任务文件 ACL：看普通用户能否改写

`accesschk64.exe -accepteula -nobanner "C:\Windows\System32\Tasks"`
条件：批量查看计划任务定义文件的 ACL，找非管理员可写的任务时使用。
作用：`-accepteula` 接受 EULA、`-nobanner` 去横幅；输出每个文件的允许访问主体与权限。多数任务文件为 `RW NT AUTHORITY\SYSTEM` + `RW BUILTIN\Administrators`；出现 `RW NT AUTHORITY\Authenticated Users`、`RW BUILTIN\Users`、`RW Everyone` 等即表示相应低权主体可改写任务定义（可换 `Command` 为可控程序，构成提权面）；只有 `R Everyone`、`R BUILTIN\Users` 的只读条目不构成。
`accesschk64.exe -accepteula -nobanner "C:\Windows\System32\Tasks\<TASK_NAME>"`
条件：针对可疑任务文件单独确认 ACL 时使用；`<TASK_NAME>` 为任务相对路径。
作用：只查该文件，重点看是否有非管理员主体的 `W`/`RW`，与整目录输出可互相印证。

## COM 对象 LocalServer32 抽样

`Get-ChildItem 'HKLM:\SOFTWARE\Classes\CLSID' | Select-Object -First 5 | ForEach-Object { $v = (Get-ItemProperty ($_.PSPath + '\LocalServer32') -ErrorAction SilentlyContinue).'(default)'; if ($v) { "$($_.PSChildName) -> $v" } }`
条件：抽样确认 CLSID 的 `LocalServer32` 指向哪个可执行文件时使用；只取前 5 项，足以验证读法，不足以判定有无劫持。
作用：枚举 HKLM `CLSID` 子键、拼出 `LocalServer32` 读取默认值，输出 `CLSID -> 命令行`。常见结果为已安装程序的合法 COM 服务器（如 Office 组件，带 `/automation` 参数）。完整检查应遍历全部 CLSID，并对照 HKCU 下同名键与可写 `LocalServer32`，本卡未覆盖。

## 预期输出与失败分支

- `schtasks /query /tn` 报 `ERROR: The system cannot find the file specified.`：任务名要写相对路径（根下任务以 `\` 开头），带文件夹前缀的写完整；任务多时先按 CSV 清单精确取 `<TASK_NAME>`。
- 读取隐藏任务或 SYSTEM 任务 XML 失败：确认以管理员/SYSTEM 权限读取，部分任务定义在 `C:\Windows\System32\Tasks` 下需管理员才能列出。
- COM 抽样只有少量 CLSID，不能据此说「没有 COM 劫持」；出现指向用户可写目录、临时目录或非系统盘的 `LocalServer32` 时才值得深入核查。
- 任务 ACL 只有 `BUILTIN\Users`/`Everyone` 的 `R`（读）不构成可写提权面；只有 `W`/`RW`/`F` 才需列为可利用线索。
- 同属本地提权面：服务可写见 [服务与安装器.md](服务与安装器.md)，自动提升清单见 [UAC绕过.md](UAC绕过.md)。

## 对应检测观测

- 任务创建/修改/删除：安全日志 4698（创建）、4699（删除）、4700/4701（启用/禁用）、4702（更新）；`Microsoft-Windows-TaskScheduler/Operational` 的 106（已注册）、200（动作已启动）、201（动作已完成）。
- 任务目录或任务文件 ACL 变更会降低门槛；`Authenticated Users`/`Users` 可写的任务文件建议列入基线清单重点比对。
- COM 注册表写入可见于 4657（需开启对象审核）或 Sysmon 12/13 事件；本卡未执行利用，不产生此类事件。

## 相关

- 同一批次：[服务与安装器.md](服务与安装器.md)、[Windows令牌.md](Windows令牌.md)
- 检测规则：[持久化与启动链](../../../../检测响应/持久化与启动链/README.md)

## 来源与许可

- `schtasks`、`reg`（Windows 自带）；AccessChk 6.1x（Sysinternals，Microsoft 许可）；项目自行补写，MIT 许可。
- 卡片只保留命令与判读，不含单机任务清单、软件名与输出记录。
