# handle 与 accesschk（R-WTOOL-05）

- 适用系统与版本：Windows 10/11；实测 Windows 10 专业工作站版 10.0.19045，handle 5.0、accesschk 6.15。
- 前提：查系统进程句柄需要管理员；`-accepteula` 首次接受协议。
- 占位符：`<TOOL>`、`<OUT>`、`<PID>`。
- 证据状态：靶场实测（宿主机 Windows 10 专业工作站版 19045；`work/redteam/lab-20261231/raw/run1b.txt` 等）。 `run1b.txt:31-110`、`run4.txt:123-147`。

## 文件占用查询

```powershell
# 按文件名找谁打开了它（-accepteula 接受协议，-nobanner 去横幅）
& <TOOL>\handle64.exe -accepteula -nobanner -a -p <PID> | Out-File <OUT>\handles.txt
# 按文件关键字全局搜索
& <TOOL>\handle64.exe -accepteula -nobanner -a -s
```

实测（`run1b.txt:31-41`）：`handle64 -a -p 4` 输出 9645 行；PID 4 里大量 `<Error Opening Process>`（权限/内核对象）。`run1b.txt:54-57`：按文件搜索无命中时输出 `No matching handles found.`。`run1b.txt:42-53`：直接按名字查 `explorer.exe` 会超时（341 行后被终止）→ 改用 PID 或限定 `-a -p`。

## 句柄工具用法要点

```powershell
& <TOOL>\handle64.exe /?
```

实测用法（`run4.txt:123-147`）：常用 `-a` 全部对象、`-l` 显示长度、`-c <name>` 按名称过滤、`-g <search>`、`-y` 自动接受协议、`-s` 名称搜索、`-u` 仅用户句柄、`-v` 详细、`-p <pid>` 限定进程。

## 权限检查（accesschk）

```powershell
# 单个文件：看每个主体的访问位（R/RW 及具体权限）
& <TOOL>\accesschk64.exe -accepteula -nobanner -q C:\Windows\System32\cmd.exe
# 服务对象写权限：-uwc 只显示对服务有写权限的主体
& <TOOL>\accesschk64.exe -accepteula -nobanner -q -uwc *
# 共享权限
& <TOOL>\accesschk64.exe -accepteula -nobanner -q -h *
```

实测（`run1b.txt:58-88`）：`cmd.exe` 对 `TrustedInstaller` 是 `RW`，`Administrators`/`SYSTEM`/`Users` 是 `R`；`-uwc *` 输出 950 行（服务对象上 SYSTEM 与 Administrators 的 RW）。共享（`run1b.txt:89-110`）：`ADMIN$`、`C$`~`G$`、`IPC$` 对 `Administrators/Backup Operators/SYSTEM` 等为 RW；另有自定义共享 `speed`（`R Everyone`、`RW Administrators`）。

## 失败输出与下一分支

- 句柄查询超时或空 → 缩小范围到单 PID（`-p`），不要对整个系统扫。
- `accesschk` 对服务只显示一行 → 加 `-v` 看具体访问位（`SERVICE_CHANGE_CONFIG` 等）。
- 想看服务二进制路径的 ACL → 先 `sc qc <svc>` 拿 `BINARY_PATH_NAME`，再对文件跑 `accesschk`。

## 对应检测观测

- 服务对象可被普通用户改写（`SERVICE_CHANGE_CONFIG`）是经典提权面；对应检测可关注服务配置变更与 7045/4698 事件。
- 句柄查询本身会打开大量进程句柄，EDR 可能记录 `handle64` 的进程访问行为，不是恶意信号。

## 来源与许可

- handle/accesschk 官方文档；本机实测 `run1b.txt:31-110`、`run4.txt:123-147`。
- 项目自行补写，许可 MIT。
