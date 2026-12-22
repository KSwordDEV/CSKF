# wmic 常用查询（R-WTOOL-07）

- 服务：WMI/CIM 本机信息查询（进程、服务、补丁、已装软件、用户、启动项、卷影副本） ｜ 端口：— ｜ 动作：查询进程/服务/补丁/软件/用户/启动项/卷影副本信息并落盘 ｜ 工具：`wmic`（`Get-CimInstance` 替代） ｜ 适用系统与版本：Windows 10（19045 核对）；`wmic` 在较新系统已弃用，可用 PowerShell `Get-CimInstance` 替代 ｜ 前提：普通用户可查大部分只读类；部分类需要管理员 ｜ 占位符：`<OUT>` ｜ 证据状态：靶场实测

## 进程、服务与补丁

`wmic process get Name,ProcessId,CommandLine /format:csv | Out-File <OUT>\proc.csv`
条件：需要导出进程命令行与 PID 供离线比对时使用。
作用：`get` 指定属性列，`/format:csv` 输出 CSV（首列为 `Node`），`Out-File` 落盘。
`wmic service get Name,DisplayName,PathName,StartMode /format:csv | Out-File <OUT>\svc.csv`
条件：枚举服务名称、显示名、可执行路径与启动方式时使用。
作用：输出列 `Node,DisplayName,Name,PathName,StartMode`；`PathName` 含空格且未加引号的可执行路径值得复核。
`wmic qfe get HotFixID,InstalledOn,InstalledBy | Out-File <OUT>\qfe.txt`
条件：确认补丁基线、排查缺失补丁时使用。
作用：`qfe` 查询已安装的快速修复工程（补丁），输出 `HotFixID`、`InstalledOn`、`InstalledBy`。
`wmic product get Name,Version | Out-File <OUT>\installed.txt`
条件：需要已安装软件清单（通过 Windows Installer 注册的产品）时使用；该查询较慢，耗时随软件数量增长。
作用：列出已安装产品名与版本；只覆盖 MSI 注册的程序，绿色软件可能看不到。

## 用户、启动项与卷影副本

`wmic useraccount get Name,SID,Disabled`
条件：枚举本地账户、SID 与是否停用时使用。
作用：`Disabled` 为 `TRUE`/`FALSE`；内置的 `DefaultAccount`、`Guest`、`WDAGUtilityAccount` 通常停用，`Administrator` 是否启用依系统而定。
`wmic startup get Caption,Command,Location,User`
条件：查看启动文件夹与注册表 Run 项中的自启动项时使用。
作用：输出启动项名称、命令行、位置（`Startup` 文件夹或 `HKU\...\CurrentVersion\Run`）与所属用户。
`wmic shadowcopy get InstallDate,DeviceObject 2>&1 | Out-File <OUT>\shadow.txt`
条件：需要查看卷影副本列表时使用；需要相应权限，WMI 卷影副本提供程序异常时会报错。
作用：`2>&1` 把错误合并进输出；无权限或提供程序未就绪时报 `ERROR: Description = Initialization failure`，不代表一定没有卷影副本。

## 预期输出与失败分支

- `process`/`service` 输出为 CSV，首列 `Node`（主机名），其后为所请求的属性；行数随系统正在运行的进程与服务数量变化。
- `qfe` 每行一个 `KB` 编号与安装日期；`product` 只列 MSI 注册产品，行数随已装软件变化，绿色软件不出现。
- `useraccount`：`SID` 形如 `S-1-5-21-...-500`（`-500` 为内置 Administrator）；`startup` 同时出现启动文件夹快捷方式与注册表 Run 项。
- `wmic shadowcopy` 常见报错 `ERROR: Description = Initialization failure`，需检查 VSS 服务状态与权限（见 [备份与快照.md](备份与快照.md)）。
- 管道 `| head` 在 `cmd` 里报 `'head' 不是内部或外部命令` → 用 `Select-Object -First` 或在 PowerShell 里运行。
- 输出列错位或含换行 → 用 `/format:csv` 再用 `Import-Csv -Header` 解析。
- `wmic` 在新系统上不可用或报错 → 换 `Get-CimInstance Win32_Process` 等（字段名不同，注意映射）。

## 对应检测观测

- `wmic process` 的 `CommandLine` 在 4688 进程审计（含命令行时）可对照；`qfe` 用来确认补丁状态，是应急响应里确认缺失补丁的基线。
- `startup` 与 Autoruns 对应（见 [Autoruns.md](Autoruns.md)），两处都出现且路径异常时要交叉确认。

## 来源与许可

- Microsoft `wmic` 文档（WMI 命令行）与 Windows 帮助。
- 项目自行补写，许可 MIT。
