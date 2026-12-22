# Process Explorer 与 Process Monitor（R-WTOOL-03）

- 适用系统与版本：Windows 10/11；实测 Windows 10 专业工作站版 10.0.19045，Procexp 17.22、Procmon 4.21（含控制台版 `procmonc64.exe`）。
- 前提：管理员会话；Procmon 运行会持续写 PML，实验目录留足空间。
- 占位符：`<TOOL>`、`<OUT>`。
- 证据状态：靶场实测（宿主机 Windows 10 专业工作站版 19045；`work/redteam/lab-20261231/raw/run1b.txt` 等）。 `run6.txt:1-42`、`run3.txt:184-196`、`run4.txt:193-201`、`run5.txt`。

## Procmon 控制台版（推荐）

```powershell
# 录 3 秒，事件类别限定 process/file-system/registry/network
& <TOOL>\procmonc64.exe capture run --output <OUT>\cap1.pml --duration 3 --accept-eula --categories process,file-system,registry,network --ring-mb 100
# 看日志概况（事件数、大小、OS 构建）
& <TOOL>\procmonc64.exe log info --input <OUT>\cap1.pml
# 导出 CSV
& <TOOL>\procmonc64.exe log export --input <OUT>\cap1.pml --output <OUT>\cap1.csv --format csv --yes
```

实测（`run6.txt:1-14`）：`log info` 显示 `displayed_events 167354`；PML 102,004,410 B；CSV 32,237,619 B / 167,639 行，表头 `"Time of Day","Process Name","PID","Operation","Path","Result","Detail"`。

## 查询与过滤

```powershell
# 取前 5 条事件
& <TOOL>\procmonc64.exe events query --input <OUT>\cap1.pml --limit 5
# 只看注册表写值操作
& <TOOL>\procmonc64.exe events query --input <OUT>\cap1.pml --limit 20 --include "operation is RegSetValue"
# 进程维度的聚合与网络概要
& <TOOL>\procmonc64.exe summary process --input <OUT>\cap1.pml
& <TOOL>\procmonc64.exe summary network --input <OUT>\cap1.pml
# 进程树 / 进程列表
& <TOOL>\procmonc64.exe process tree --input <OUT>\cap1.pml
```

实测（`run6.txt:15-38`）：`RegSetValue` 命中 `DeliveryOptimization` 相关项；`summary process` 含 `file_events` 等计数字段；`summary network` 出现 `127.0.0.1:50052` 等环回端点；`process tree` 返回 JSON 行，含 `OpenCode.exe`、`procmonc64.exe`、`svchost.exe`。

## 进程树与句柄（Process Explorer 对应面）

- Process Explorer 是 GUI，命令行替代用品是 `pslist64 -t`（见 [进程与系统信息.md](进程与系统信息.md)）、`handle64`（见 [handle与accesschk.md](handle与accesschk.md)）、`listdlls64`（见同卡）和 `sigcheck64`。
- 要看实时句柄与 DLL：`handle64 -accepteula -nobanner -a -p <PID>`；限制 PID 避免全系统扫描超时。

## GUI 版 Procmon 的坑（实测）

- `Procmon64.exe /Quiet /BackingFile` 会拉起 3–4 个 `Procmon64` 进程，PML 约 2 秒增长 128 MB（实测见到 671 MB → 1 GB），`/Terminate` 不可靠（`run4.txt:193-201`、`run5.txt:1-7`）。
- 终止必须 `Stop-Process -Name Procmon64 -Force` 并删除 `*.pml`；CSV 转换失败时优先换控制台版。
- 不要在长时间采样的主机上让 PML 无限增长，`--ring-mb 100` 是环形缓冲上限。

## 失败输出与下一分支

- `procmonc64` 报未知参数 → 先看 `procmonc64 capture run --help`；不同版本参数名有差异（本机 4.21）。
- `log export` 报文件被占用 → 先停止录制或换输出文件名。
- `events query` 返回空 → 确认输入是 `.pml` 而不是 `.csv`，并放宽带宽 `--limit`。
- 只想看网络连接 → 用 `tcpvcon64`（见 [TCPView.md](TCPView.md)），比 Procmon 快。

## 对应检测观测

- Procmon 抓的是本机的读写与网络行为，远多于日志侧；筛选出 `Process Create`、`TCP Connect`、`RegSetValue` 之后，再对照 4688/Sysmon 验证。
- 在红线侧，攻击者的 Procmon 用法常被检测为：大量进程创建事件、`procmon*.exe` 命令行与 `--ring-mb`/`/BackingFile` 特征。

## 来源与许可

- Process Monitor 官方文档（`procmonc64` CLI）；本机实测 `run6.txt`、`run3.txt:184-196`、`run4.txt:193-201`。
- 项目自行补写，许可 MIT。
