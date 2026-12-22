# Process Explorer 与 Process Monitor（R-WTOOL-03）

- 服务：Windows 主机进程、文件、注册表与网络行为观测（Process Monitor / Process Explorer） ｜ 端口：—（观测对象包含 TCP/UDP 事件） ｜ 动作：用控制台版 Procmon 录制、查询、聚合与导出事件；用命令行工具查看进程树、句柄与 DLL ｜ 工具：`procmonc64.exe`、`procexp64.exe`、`pslist64`、`handle64`、`listdlls64`、`sigcheck64` ｜ 适用系统与版本：Windows 10/11；Process Monitor 4.x（核对 4.21，含控制台版 `procmonc64.exe`）、Process Explorer 17.x（核对 17.22） ｜ 前提：管理员会话；PML 录制会持续占用磁盘，需预留空间并用 `--ring-mb` 限制环形缓冲 ｜ 占位符：`<TOOL>`、`<OUT>`、`<PID>` ｜ 证据状态：靶场实测

## Procmon 控制台版

`& <TOOL>\procmonc64.exe capture run --output <OUT>\cap1.pml --duration 3 --accept-eula --categories process,file-system,registry,network --ring-mb 100`
条件：需要短时录制进程、文件系统、注册表与网络事件，且接受 EULA 时使用；示例录制 3 秒、环形缓冲 100 MB，可按需调整。
作用：`capture run` 启动采集，`--output` 指定 PML，`--duration` 录制时长（秒），`--categories` 限定事件类别，`--ring-mb` 为环形缓冲上限。
`& <TOOL>\procmonc64.exe log info --input <OUT>\cap1.pml`
条件：已有 PML 时查看录制概况，确认事件是否录到。
作用：`log info` 输出事件数、文件大小与系统构建等字段。
`& <TOOL>\procmonc64.exe log export --input <OUT>\cap1.pml --output <OUT>\cap1.csv --format csv --yes`
条件：需要把 PML 导出为 CSV 供表格或脚本处理时使用；确认目标文件未被占用。
作用：`log export` 导出日志，`--format csv` 指定 CSV 格式，`--yes` 跳过覆盖确认。

## 查询与过滤

`& <TOOL>\procmonc64.exe events query --input <OUT>\cap1.pml --limit 5`
条件：预览 PML 的前几条事件、确认字段与录制内容。
作用：`events query` 读取事件，`--limit` 限制返回条数（此处 5 条）。
`& <TOOL>\procmonc64.exe events query --input <OUT>\cap1.pml --limit 20 --include "operation is RegSetValue"`
条件：只关注注册表写值操作时使用。
作用：`--include` 按表达式过滤（此处 `operation` 为 `RegSetValue`），`--limit` 限制返回条数。
`& <TOOL>\procmonc64.exe summary process --input <OUT>\cap1.pml`
条件：需要按进程聚合事件计数时使用。
作用：`summary process` 输出各进程的事件计数（含 `file_events` 等字段），用于定位活动最多的进程。
`& <TOOL>\procmonc64.exe summary network --input <OUT>\cap1.pml`
条件：需要网络事件概要时使用。
作用：`summary network` 汇总网络事件端点与计数；本机环回端点也会出现，要与外部地址区分。
`& <TOOL>\procmonc64.exe process tree --input <OUT>\cap1.pml`
条件：需要还原事件中进程的父子关系时使用。
作用：`process tree` 以 JSON 行输出进程树（进程名、PID、父 PID 等）。

## 句柄与 DLL（Process Explorer 对应面）

`& <TOOL>\handle64.exe -accepteula -nobanner -a -p <PID> | Out-File <OUT>\handles.txt`
条件：已知 PID、需要看该进程持有的句柄或对应 DLL 时使用；限定 PID 可避免全系统扫描超时。
作用：`-a` 显示全部对象类型，`-p` 限定进程，`-accepteula`/`-nobanner` 接受协议并去横幅，`Out-File` 落盘。

- Process Explorer 是 GUI，命令行替代用品是 `pslist64 -t`（进程树与进程列表）、`handle64`（见 [handle与accesschk.md](handle与accesschk.md)）、`listdlls64` 与 `sigcheck64`；进程列表与命令行也可用 [进程与系统信息.md](进程与系统信息.md) 中的 `tasklist`、`wmic process`。

## GUI 版 Procmon 的注意点

- `Procmon64.exe /Quiet /BackingFile` 会拉起多个 `Procmon64` 进程，PML 体积持续快速增长，`/Terminate` 不可靠。
- 终止时用 `Stop-Process -Name Procmon64 -Force`，并清理残留的 `*.pml`；CSV 转换失败时优先换控制台版 `procmonc64`。
- 不要在长时间采样的主机上让 PML 无限增长，`--ring-mb` 是环形缓冲上限，到顶后旧事件被覆盖。

## 预期输出与失败分支

- `log info` 输出含 `displayed_events`、PML 大小与 OS 构建等字段；事件数随录制时长与系统活动量变化。
- `log export --format csv` 成功时 rc=0，CSV 表头为 `"Time of Day","Process Name","PID","Operation","Path","Result","Detail"`；导出行数略多于 PML 事件数属事件分段的正常差异。
- `events query --include "operation is RegSetValue"` 的结果只含 `RegSetValue` 操作及被写入的注册表路径（常见系统自动维护项，是否可疑看进程与数据）；`summary process` 含 `file_events` 等计数字段；`process tree` 返回 JSON 行。
- `handle64 -a -p <PID>` 对系统进程（如 PID 4）会大量输出 `<Error Opening Process>`，属权限与内核对象限制，不是工具故障。
- `procmonc64` 报未知参数 → 先看 `procmonc64 capture run --help`；不同版本参数名有差异（核对版本 4.21）。
- `log export` 报文件被占用 → 先停止录制或换输出文件名。
- `events query` 返回空 → 确认输入是 `.pml` 而不是 `.csv`，并放宽 `--limit`。
- 只想看网络连接 → 用 `tcpvcon64`（见 [TCPView.md](TCPView.md)），比 Procmon 轻。

## 对应检测观测

- Procmon 抓的是本机读写与网络行为，远多于日志侧；筛出 `Process Create`、`TCP Connect`、`RegSetValue` 之后再对照 4688/Sysmon 验证。
- 攻击者侧使用 Procmon 时，常可在进程创建事件中看到大量进程创建与 `procmon*.exe` 命令行（含 `--ring-mb`、`/BackingFile` 等特征）。

## 来源与许可

- Process Monitor 官方文档（`procmonc64` 命令行）、Process Explorer 与 Handle 官方文档。
- 项目自行补写，许可 MIT。
