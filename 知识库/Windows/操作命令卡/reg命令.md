# reg 命令（R-WTOOL-11）

- 服务：Windows 注册表（查询、导出 `.reg` 与 hive 保存） ｜ 端口：— ｜ 动作：查询启动项等注册表值、按字符串搜索、导出为 `.reg`、保存 hive 供离线分析 ｜ 工具：`reg` ｜ 适用系统与版本：Windows 10/11 ｜ 前提：`reg query`/`reg export` 普通用户可读 HKCU 与多数 HKLM 键；`reg save` 需管理员或 `SeBackupPrivilege` ｜ 占位符：`<KEY>`、`<STRING>`、`<OUT>` ｜ 证据状态：靶场实测

## 查询与导出

`reg query HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Run`
条件：查看机器级开机自启动项时使用；普通用户可读。
作用：输出 `Run` 键下的值名、类型（`REG_SZ`/`REG_EXPAND_SZ`）与命令行；`SecurityHealth` 等指向系统目录的合法项与路径异常的值要区分对待。
`reg query HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Run /f <STRING>`
条件：在指定键下按键名、值名或数据匹配字符串时使用。
作用：`/f` 指定匹配串；命中时显示键路径、值名、类型与数据。
`reg query <KEY> /s /f <STRING>`
条件：需要递归搜索整个子键树时使用。
作用：`/s` 递归所有子键，`/f` 指定搜索串，命中以 `HKEY_...` 路径加 `REG_*` 数据行给出。
`reg export HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Run <OUT>\run.reg /y`
条件：需要把某个键导出为 `.reg` 备份或离线比对时使用。
作用：`/y` 覆盖同名输出文件；导出的 `REG_EXPAND_SZ`/`REG_BINARY` 会写成 `hex(2):`、`hex(7):` 等十六进制形式，属正常表示。

## 保存 hive（提权后）

`reg save HKCU\Environment <OUT>\hkcu_env.hiv /y`
条件：需要把当前用户的某个键保存为 hive 文件做离线分析时使用。
作用：`reg save` 把键及子键保存为二进制 hive 文件，`/y` 覆盖同名文件。
`reg save HKLM\SYSTEM <OUT>\sys.hiv /y`
条件：管理员会话或已启用 `SeBackupPrivilege` 时保存系统 hive（离线取证、解析 SAM/SYSTEM 的常见入口）。
作用：把 `HKLM\SYSTEM` 导出为 hive 文件；非提权报 `ERROR: A required privilege is not held by the client.`。

## 预期输出与失败分支

- `reg query` 成功 rc=0，逐值输出 `值名    REG_TYPE    数据`；键或值不存在时报 `ERROR: The system was unable to find the specified registry key or value.`。
- `reg export` 输出文件以 `Windows Registry Editor Version 5.00` 开头；`REG_EXPAND_SZ` 变为 `hex(2):...`、`REG_BINARY` 为 `hex:`，属正常编码，要看可读形式用 `reg query` 或导入后查看。
- `reg save` 成功输出 `The operation completed successfully.`，文件大小随 hive 实际内容变化；非管理员报 `ERROR: A required privilege is not held by the client.`。
- `reg save` 权限错误 → 管理员会话或启用 `SeBackupPrivilege`；这也是离线 hive 取证的标准入口。
- 想找某个字符串出现在哪个值 → `reg query <KEY> /s /f <STRING>`。

## 对应检测观测

- Run/Winlogon/Services 等键的写操作常见于 Registry 审计与 Sysmon Event 13（RegistryValueSet）。
- hive 导出/保存（`reg save`、离线解析）在取证中是常态，攻击者侧也会用它导出 SAM/SYSTEM 做凭据获取（与 R-CRY 批次对应）。

## 来源与许可

- Microsoft `reg` 命令官方参考与 `reg /?` 输出。
- 项目自行补写，许可 MIT。
