# handle 与 accesschk（R-WTOOL-05）

- 服务：Windows 进程句柄/内核对象与文件、服务、共享的访问权限（ACL） ｜ 端口：— ｜ 动作：按 PID 或名称片段查询句柄占用，检查文件、服务对象与共享的访问权限 ｜ 工具：`handle64.exe`、`accesschk64.exe` ｜ 适用系统与版本：Windows 10/11；Sysinternals Handle 5.x（核对 5.0）、AccessChk 6.x（核对 6.15） ｜ 前提：查看系统进程句柄与受保护对象需要管理员；首次运行加 `-accepteula`；按 PID 限定范围避免全系统扫描超时 ｜ 占位符：`<TOOL>`、`<OUT>`、`<PID>`、`<SEARCH>`、`<PATH>`、`<SVC>` ｜ 证据状态：靶场实测

## 文件占用查询

`& <TOOL>\handle64.exe -accepteula -nobanner -a -p <PID> | Out-File <OUT>\handles.txt`
条件：已知目标进程 PID，需要列出其全部句柄或定位文件占用时使用。
作用：`-a` 显示全部对象类型（文件、注册表键、端口、同步对象等），`-p` 限定进程，`-accepteula` 接受协议，`-nobanner` 去横幅；`Out-File` 保存输出。
`& <TOOL>\handle64.exe -accepteula -nobanner -a -u <SEARCH>`
条件：按对象名片段全局搜索谁打开了它时使用；`<SEARCH>` 为不区分大小写的名称片段（如文件名或目录名的一部分），不加 `-p` 会扫描全系统，耗时较长。
作用：位置参数 `<SEARCH>` 启用搜索模式（左侧进程名与 PID，右侧匹配对象名）；`-a` 覆盖文件以外的对象类型，`-u` 同时显示所属用户名；无命中时输出 `No matching handles found.`。

## 帮助与开关

`& <TOOL>\handle64.exe /?`
条件：查看当前版本 handle 的开关与用法时使用。
作用：打印 usage；不同版本开关集合有差异，以本机帮助为准。

- `handle64` 开关（v5.0）：`-a` 全部对象类型；`-l` 只显示 pagefile-backed section 句柄（与 `-a` 连用）；`-c <句柄>` 关闭指定句柄（十六进制，必须配合 `-p`，可能造成程序或系统不稳定）；`-g` 打印授予的访问权限；`-y` 关闭句柄时不提示确认；`-s` 输出每种句柄类型的数量；`-u` 搜索时显示所属用户名；`-v`/`-vt` 输出逗号/制表符分隔的 CSV；`-p <进程名>|<pid>` 限定进程（进程名按前缀匹配）。

## 权限检查（accesschk）

`& <TOOL>\accesschk64.exe -accepteula -nobanner <PATH>`
条件：检查单个文件或目录对每个主体的访问位时使用；`<PATH>` 用绝对路径或通配符。
作用：按安全描述符输出主体与 `R`/`W`/`RW` 访问位，加 `-v` 可展开具体权限名与完整性级别。
`& <TOOL>\accesschk64.exe -accepteula -nobanner -uwc *`
条件：检查本机所有服务对象上哪些主体拥有写权限（服务配置提权面排查）时使用。
作用：`-u` 抑制错误信息，`-w` 只显示有写权限的对象，`-c` 以服务为对象，`*` 表示全部服务。
`& <TOOL>\accesschk64.exe -accepteula -nobanner -h *`
条件：查看本机全部共享（含管理共享）对各账户的访问权限时使用。
作用：`-h` 以文件或打印机共享为对象，`*` 表示全部共享，输出各主体对每个共享的 `R`/`W`/`RW`。

## 预期输出与失败分支

- `handle64 -a -p <PID>`：每行一个句柄（句柄值、对象类型、对象名）；对系统进程（如 PID 4）会大量输出 `<Error Opening Process>`，属权限与内核对象限制，不是工具故障。
- 搜索模式：左侧进程名与 PID、右侧匹配对象名；无命中输出 `No matching handles found.`；直接用进程名（如 `explorer.exe`）查全部句柄可能输出很多并耗时，应改用 PID 或缩小 `<SEARCH>`。
- `accesschk` 单文件输出示例：系统文件 `cmd.exe` 对 `TrustedInstaller` 为 `RW`，对 `Administrators`/`SYSTEM`/`Users` 为 `R`（系统默认 ACL 的典型形态）。
- `-uwc *`：只列出服务对象上有写权限的主体；系统默认大量服务对 `SYSTEM`、`Administrators` 为 `RW`，自建或第三方服务对普通用户、`Everyone` 可写才值得复核。
- `-h *`：列出 `ADMIN$`、`C$`~`G$`、`IPC$` 等管理共享与自定义共享的主体权限；管理共享通常对 `Administrators`、`Backup Operators`、`SYSTEM` 等为 `RW`，自定义共享按其 ACL 显示。
- 句柄查询超时或结果为空 → 缩小范围到单 PID（`-p`），不要对整个系统扫描。
- `accesschk` 对服务只显示一行 → 加 `-v` 看具体访问位（如 `SERVICE_CHANGE_CONFIG`）。
- 想看服务二进制路径的 ACL → 先用 `sc qc <SVC>` 取 `BINARY_PATH_NAME`，再对文件跑 `accesschk`（见 [sc命令.md](sc命令.md)）。

## 对应检测观测

- 服务对象可被普通用户改写（`SERVICE_CHANGE_CONFIG`）是经典提权面；对应检测可关注服务配置变更与 7045/4698 事件。
- 句柄查询本身会打开大量进程句柄，EDR 可能记录 `handle64` 的进程访问行为，不是恶意信号。

## 来源与许可

- Handle、AccessChk 官方文档（`handle` v5.0、`accesschk` v6.15 用法与开关）。
- 项目自行补写，许可 MIT。
