# Volatility 2 与 3（R-TRAP-12）

- 服务：内存取证（Volatility 3） ｜ 端口：— ｜ 动作：识别入口与插件全名、核对 v2→v3 差异与符号表依赖 ｜ 工具：`vol`（volatility3）、`python3`、`pip` ｜ 适用系统与版本：volatility3 2.28.x（pip 安装，入口 `vol`）；不涉及 Volatility 2（`vol.py` 不存在） ｜ 前提：内存镜像样本；Volatility 3 用符号表（ISF）而非 profile ｜ 占位符：`<MEMORY_DUMP>`、`<PLUGIN>`、`<PROFILE>`、`<SYMBOLS_DIR>` ｜ 证据状态：靶场实测

## 版本与入口名

`vol -h`
条件：确认本机 `vol` 入口可用及版本时使用。
作用：首行显示 `Volatility 3 Framework <版本>`；`vol` 由 pip 安装的 volatility3 提供，位于 `~/.local/bin/vol`（不在默认 PATH 时用绝对路径）。
`~/.local/bin/vol --help`
条件：`vol` 不在 PATH 时用绝对路径确认入口。
作用：输出帮助与全局参数。
`python3 -m volatility3 --help`
条件：验证能否以模块方式运行（常见误区）时使用。
作用：报 `'volatility3' is a package and cannot be directly executed`（`No module named volatility3.__main__`）。
`command -v vol.py`
条件：确认是否存在 Volatility 2 的旧入口时使用。
作用：无输出（没有 v2 的 `vol.py`），返回非零。

## v3 插件全名与简写

`vol <PLUGIN> --help`
条件：需要查看某个插件的参数（如 `vol windows.info.Info --help`）时使用。
作用：v3 插件名是 `命名空间.模块.类` 形式，`--help` 显示该插件说明与参数。
`vol -f <MEMORY_DUMP> windows.info.Info`
条件：拿到内存镜像后先用 Info 插件确认内核与系统版本时使用。
作用：`-f` 指定镜像文件，`Info` 输出 OS 与内核 banner。
`vol windows --help`
条件：需要查看 `windows` 命名空间下的完整插件名时使用。
作用：报 `plugin windows matches multiple plugins` 并列出所有匹配插件。

判读：`vol windows --help` 列出的完整插件名包括 `windows.amcache.Amcache`、`windows.cmdline.CmdLine`、`windows.cmdscan.CmdScan`、`windows.dlllist.DllList`、`windows.filescan.FileScan`、`windows.handles.Handles`、`windows.hashdump.Hashdump`、`windows.info.Info`、`windows.lsadump.Lsadump`、`windows.malfind.Malfind`、`windows.netscan.NetScan`、`windows.pslist.PsList`、`windows.psscan.PSScan`、`windows.pstree.PsTree`、`windows.registry.hivelist.HiveList` 以及 `windows.malware.*` 系列（如 `DirectSystemCalls`、`HollowProcesses`、`LdrModules`、`Malfind`、`ProcessGhosting`、`PsXView`、`Skeleton_Key_Check`、`SuspiciousThreads`、`SvcDiff`、`UnhookedSystemCalls`）等。`vol windows.info.Info --help` 的说明为 `Show OS & kernel details of the memory sample being analyzed.`。全局参数：`-f FILE`、`-o OUTPUT_DIR`、`-r RENDERER`（json/jsonl/pretty）、`-s SYMBOL_DIRS`、`-p PLUGIN_DIRS`、`--offline`/`-u URL`（符号表下载）、`--filters`、`--parallelism`。

## v2 → v3 对照

- v2：`vol.py -f <MEMORY_DUMP> --profile=<PROFILE> pslist`，插件是短名 `pslist`、`netscan`、`malfind`。
- v3：无 `--profile`，自动用 ISF 识别内核；插件写作全名 `windows.pslist.PsList`、`windows.netscan.NetScan`、`windows.malfind.Malfind`；短名在 v3 多数情况下也可以按后缀解析（未逐一验证），但 `windows` 前缀会匹配多个插件。
- v3 需要符号表：离线时需预置 Banners/ISF zip 到 `-s <SYMBOLS_DIR>` 目录或让它 `-u` 在线下载。

## 预期输出与失败分支

- `vol: error: argument PLUGIN: plugin windows matches multiple plugins`：给完整插件名 `windows.<module>.<Class>`。
- `vol.py: command not found`：只有 v3，入口是 `vol`；v2 脚本与 v3 不兼容。
- 识别不到内核：`-f` 后加 `windows.info.Info` 看 banner，符号表缺失时加 `-s <SYMBOLS_DIR>` 或允许联网下载。
- import 阶段 `SyntaxWarning: "\/" is an invalid escape sequence`（来自内部的 smb 模块）：非致命，启动时附带打印。

## 对应检测观测

- 内存取证是离线证据分析，不直接触发目标检测；镜像采集阶段（`winpmem`、`dd`、`DumpIt`、`procdump`）才是可观测动作。
- 结合内存插件输出对照：`malfind` 可执行页、`ldrmodules` 未链接 DLL、`psxview` 隐藏进程——与 Sysmon 1/10 交叉验证。

## 来源与许可

- 项目自行补写（MIT）。依据 volatility3 2.28.x 帮助与插件枚举；工具许可按上游（Volatility 3 为 VSL，Volatility 2 为 GPLv2，以仓库为准）。
