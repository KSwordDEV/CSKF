# Volatility 2 与 3（R-TRAP-12）

- 适用系统与版本：Kali Rolling 2026.3 WSL2；volatility3 2.28.2（pip 包，入口 `~/.local/bin/vol`），无 Volatility 2。
- 前提：内存镜像样本；Volatility 3 用符号表（ISF）而非 profile。
- 占位符：`<MEMORY_DUMP>`、`<PLUGIN>`。
- 证据状态：靶场实测（`work/redteam/lab-20261236/raw/run3.txt` 第 126–154 行；`run4.txt` 第 98–144 行；`run5.txt` 第 81–120 行）。

## 版本与入口名

```bash
vol -h                                   # Volatility 3 Framework 2.28.2
~/.local/bin/vol --help
python3 -m volatility3 --help            # 报错：'volatility3' is a package and cannot be directly executed
command -v vol.py                        # MISSING（没有 v2 的 vol.py）
```

实测（`run3.txt:126-148`，`run4.txt:98-128`）：

- `vol` 是 pip 安装的 volatility3 提供，位于 `~/.local/bin/vol`（不在默认 PATH 时用绝对路径）；`pip list` 有 `volatility3 2.28.2`。
- `python3 -m volatility3` 不可用（`No module named volatility3.__main__`，`run4.txt:128`）。
- `vol.py`（v2）在本机不存在（`run3.txt:127-128`）。

## v3 插件全名与简写

```bash
# v3 插件名是 命名空间.模块.类，例如 windows.info.Info
vol <PLUGIN> --help                     # 例：vol windows.info.Info --help
vol -f <MEMORY_DUMP> windows.info.Info
```

实测（`run4.txt:129-144`，`run5.txt:81-120`）：

- `vol windows --help` 报 `plugin windows matches multiple plugins`，随后列出完整 v3 插件名：`windows.amcache.Amcache`、`windows.cmdline.CmdLine`、`windows.cmdscan.CmdScan`、`windows.dlllist.DllList`、`windows.filescan.FileScan`、`windows.handles.Handles`、`windows.hashdump.Hashdump`、`windows.info.Info`、`windows.lsadump.Lsadump`、`windows.malfind.Malfind`、`windows.netscan.NetScan`、`windows.pslist.PsList`、`windows.psscan.PSScan`、`windows.pstree.PsTree`、`windows.registry.hivelist.HiveList`、`windows.malware.*` 系列（`DirectSystemCalls`、`HollowProcesses`、`LdrModules`、`Malfind`、`ProcessGhosting`、`PsXView`、`Skeleton_Key_Check`、`SuspiciousThreads`、`SvcDiff`、`UnhookedSystemCalls`）等。
- `vol windows.info.Info --help` → `Show OS & kernel details of the memory sample being analyzed.`（`run5.txt:99-104`）。
- 全局参数：`-f FILE`、`-o OUTPUT_DIR`、`-r RENDERER`（json/jsonl/pretty）、`-s SYMBOL_DIRS`、`-p PLUGIN_DIRS`、`--offline`/`-u URL`（符号表下载）、`--filters`、`--parallelism`（`run4.txt:103-118`）。

## v2 → v3 对照

- v2：`vol.py -f dump.raw --profile=Win10x64_19041 pslist`，插件是短名 `pslist`、`netscan`、`malfind`。
- v3：无 `--profile`，自动用 ISF 识别内核；插件写作全名 `windows.pslist.PsList`、`windows.netscan.NetScan`、`windows.malfind.Malfind`；短名 `pslist` 在 v3 多数情况下也可以按后缀解析（本批未逐一验证），但 `windows` 前缀会匹配多个插件（见上）。
- v3 需要符号表：离线时需预置 Banners/ISF zip 到 `-s` 目录或让它 `-u` 在线下载。

## 失败输出与下一分支

- `vol: error: argument PLUGIN: plugin windows matches multiple plugins`：给完整插件名 `windows.<module>.<Class>`（`run4.txt:143`）。
- `vol.py: command not found`：本机只有 v3，入口是 `vol`；v2 脚本与 v3 不兼容。
- 识别不到内核：`-f` 后加 `windows.info.Info` 看 banner，符号表缺失时加 `-s <symbols_dir>` 或允许联网下载。
- import 阶段 `SyntaxWarning: "\/" is an invalid escape sequence`（来自 `smb/SMBConnection.py`、`smb/base.py`）：非致命，v3 启动时附带打印（`run4.txt:99-102`）。

## 对应检测观测

- 内存取证是离线证据分析，不直接触发目标检测；镜像采集阶段（`winpmem`、`dd`、`DumpIt`、`procdump`）才是可观测动作。
- 结合内存插件输出对照：`malfind` 可执行页、`ldrmodules` 未链接 DLL、`psxview` 隐藏进程——与 Sysmon 1/10 交叉验证。

## 来源与许可

- 项目自行补写（MIT）。依据本机 volatility3 2.28.2 帮助与插件枚举；原始输出 `work/redteam/lab-20261236/raw/run3.txt`、`run4.txt`、`run5.txt`。
