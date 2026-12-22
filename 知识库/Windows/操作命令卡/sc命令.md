# sc 与服务管理（R-WTOOL-09）

- 服务：Windows 服务控制管理器（服务状态与配置） ｜ 端口：— ｜ 动作：枚举服务、查看单个服务的配置与运行状态（含 PID），识别未加引号路径与运行账户 ｜ 工具：`sc`、`reg` ｜ 适用系统与版本：Windows 10/11 ｜ 前提：`sc query`/`qc`/`queryex` 普通用户可用；创建/配置/删除服务需要管理员 ｜ 占位符：`<SVC>`、`<OUT>` ｜ 证据状态：靶场实测

## 查询服务状态与配置

`sc query | Out-File <OUT>\services.txt`
条件：需要全量枚举服务及其运行状态并落盘时使用。
作用：逐服务输出 `SERVICE_NAME`、`DISPLAY_NAME`、`STATE`（`RUNNING`/`STOPPED` 等）与退出码字段；行数随系统已装服务数量变化。
`sc qc <SVC>`
条件：查看单个服务的类型、启动方式、二进制路径与运行账户时使用。
作用：输出 `TYPE`（如 `10 WIN32_OWN_PROCESS`）、`START_TYPE`（`2 AUTO_START`、`3 DEMAND_START`、`4 DISABLED`）、`ERROR_CONTROL`、`BINARY_PATH_NAME`、`LOAD_ORDER_GROUP`、`SERVICE_START_NAME`、`TAG` 等。
`sc queryex <SVC>`
条件：需要服务的 PID 与附加状态信息（判断服务宿主进程）时使用。
作用：`queryex` 比 `query` 多出 `PID` 与 `FLAGS` 字段；部分受保护服务（如 `WinDefend`）在普通权限下可能只输出 `SERVICE_NAME` 一行，属权限限制。
`reg query HKLM\SYSTEM\CurrentControlSet\Services\<SVC> /s`
条件：变更服务配置前导出原始配置，或核对 `ImagePath`/`Start`/`ObjectName` 时使用。
作用：`/s` 递归子键，输出服务的 `ImagePath`、`Start`、`ObjectName`、`DependOnService` 等值，便于回滚与比对。

## 权限与变更（提权后）

- 创建/删除服务在非管理员下失败；需要管理员会话（或已启用 Administrators 的提权令牌）。
- 变更前先导出配置：`sc qc <SVC>` 加 `reg query HKLM\SYSTEM\CurrentControlSet\Services\<SVC>`，便于回滚。

## 预期输出与失败分支

- `sc qc <SVC>`：字段名与值成对出现，如 `START_TYPE : 2 AUTO_START`、`BINARY_PATH_NAME : C:\WINDOWS\System32\spoolsv.exe`、`SERVICE_START_NAME : LocalSystem`。
- `sc qc` 报 `The specified service does not exist`（或 `OpenService FAILED 1060`）→ 核对服务名，用 `sc query` 里的 `SERVICE_NAME`；中文显示名不要直接当服务名。
- `Access is denied` / `[SC] OpenSCManager FAILED 5` → 需要管理员会话。
- 判读：`BINARY_PATH_NAME` 含空格且未加引号是经典「未加引号路径」提权面；`SERVICE_START_NAME` 显示运行账户；`BINARY_PATH_NAME` 位于用户可写目录或服务以非 SYSTEM 账户运行时值得复核。
- 想快速看服务对应的可执行文件权限 → 用 `sc qc` 取路径后再跑 `accesschk`（见 [handle与accesschk.md](handle与accesschk.md)）。

## 对应检测观测

- 服务安装/配置变更对应 7045、7040、4697（安全日志）以及 System 日志里的服务控制管理器事件。
- 关注 `BINARY_PATH_NAME` 在用户可写目录、服务账户为非 SYSTEM 的情况。

## 来源与许可

- Microsoft `sc` 命令参考与 `sc` 帮助输出。
- 项目自行补写，许可 MIT。
