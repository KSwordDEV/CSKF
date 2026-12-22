# Volatility 3 基础（R-DFIR-06）

- 适用系统与版本：Linux；实测 Volatility 3 Framework 2.28.2（`vol` 经 `pip --user` 安装到 `~/.local/bin/vol`，Kali GNU/Linux Rolling 2026.3，Python 3.14.8）。
- 前提：有一个内存镜像；有对应系统的符号表（ISF 或 `-s` 指定的符号目录）；插件可供加载。
- 证据状态：工具实测（`--help`、插件目录）；因本机未采到 Windows 内存镜像且 `windows` 插件目录不完整，`windows.*` 插件输出为文档核对，未执行。

## 命令形态

```bash
# 查看框架版本与全局选项
vol --help | head -20
# 查看单个插件的选项
vol windows.pslist --help | head -15
# 指定镜像跑插件（-q 关进度条，-o 输出目录）
vol -q -f <MEM> windows.pslist
# 指定符号目录或离线模式（不联网下符号）
vol -q -f <MEM> -s <SYMBOL_DIR> windows.pstree
```

实测（`run5.txt:204-236`）：`vol --help` 输出 `Volatility 3 Framework 2.28.2`，全局选项含 `-f FILE`、`-s SYMBOL_DIRS`、`-p PLUGIN_DIRS`、`-o OUTPUT_DIR`、`-r RENDERER`、`--filters`、`--hide-columns`、`--parallelism`、`--cache-path`、`--offline`。

## 插件与符号表现状（本机实测）

```bash
# 看装到了哪里、有哪些 windows 插件
ls ~/.local/lib/python3.14/site-packages/volatility3/plugins/windows
ls ~/.local/lib/python3.14/site-packages/volatility3/symbols
```

实测（`run5.txt:225-230`）：`plugins/windows` 下只有 `__init__.py`、`registry`、`statistics.py` 三项，`symbols` 下只有 `generic`。因此 `windows.pslist`/`pstree`/`netscan`/`cmdline` 这些标准插件在本机**并不存在**，`vol -q -f /dev/null windows.pslist` 也没有有效输出。要跑这些插件需要完整安装（含 `plugins/windows/*.py` 与 Windows 符号表）。

## 常用插件用途（文档核对）

```text
windows.pslist      按活跃进程链表列出进程（PID/PPID/名称/创建时间）
windows.pstree      进程树，看父子关系是否可疑（如 winword.exe 下挂 cmd.exe）
windows.netscan     扫描网络对象，列本地/远端地址与 PID
windows.cmdline     读 PEB 里的命令行
windows.hashdump    从内存 SAM 提取口令哈希（旧版插件名）
windows.registry.hivelist  列内存中的注册表 hive
```

判读：插件名在不同小版本有改名（例如 `hashdump` 迁到 `registry.hashdump`），以 `vol <plugin> --help` 和实际 `plugins/` 目录为准，不要照抄旧教程写死。

## 失败输出与下一分支

- `Unable to find a symbol table` / 自动下载失败 → 加 `--offline` 并手放符号表，或用 `-s` 指定目录；符号版本要和镜像内核版本匹配。
- `vol -q -f /dev/null windows.pslist` 无有效输出 → 没有真实镜像不可能解析；本机缺 Windows 插件，先补装。
- `SyntaxWarning`（来自依赖的 `smb`/`magic` 包）→ 不影响运行，但 `magic` 的 `TypeError: 'NoneType' object is not callable` 出现在析构阶段时直接忽略。
- 插件名报 `No such plugin` → 用 `vol --help` 看已装插件列表，或对照 `plugins/` 目录。

## 对应检测观测

- `vol` 运行时会读镜像、写缓存目录（`~/.cache/volatility3`）；在取证机上跑不是可疑行为，但在时间线里要和原始采集时间分开。
- 自动下载符号表（未加 `--offline`）会产生外网 HTTPS 连接，分析机连外网这件事本身要记录。

## 来源与许可

- 命令来自 Volatility 3 2.28.2 实测与 `--help`；插件用途对照官方文档。本页项目自行补写，许可 MIT。机制拆解见 [Volatility3内存取证机制](../文件与内存/Volatility3内存取证机制/README.md)。
