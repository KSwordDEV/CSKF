# Volatility 3 基础（R-DFIR-06，含 R-KALI-273 补写）

- 服务：内存镜像分析框架（Volatility 3） ｜ 端口：— ｜ 动作：核对版本与插件选项、确认插件与符号目录，并运行 Windows 内存插件 ｜ 工具：`vol`（Volatility 3） ｜ 适用系统与版本：Volatility 3 Framework 2.28.x（Python 3.12–3.14，Linux 分析机；全局参数按 2.28.2 官方手册与源码核对） ｜ 前提：有内存镜像与匹配的符号表（ISF 或 `-s` 指定目录）；`plugins/windows` 插件齐全；`-o` 目录需预先存在且可写 ｜ 占位符：`<MEM>`、`<SYMBOL_DIR>`、`<OUTDIR>`、`<CACHE>` ｜ 证据状态：文档核对

## 命令形态

`vol --help | head -20`
条件：首次使用或排查选项差异时执行，确认框架版本与全局选项。
作用：输出用法与全局选项，含 `-f FILE`、`-s SYMBOL_DIRS`、`-p PLUGIN_DIRS`、`-o OUTPUT_DIR`、`-r RENDERER`、`--filters`、`--hide-columns`、`--parallelism`、`--cache-path`、`--offline` 等。

`vol windows.pslist --help | head -15`
条件：运行某个插件前查看其参数时执行。
作用：只打印该插件的选项与说明，不解析镜像。

`vol -q -f <MEM> windows.pslist`
条件：已有可用镜像、完整 Windows 插件与匹配符号表时执行。
作用：`-q` 关闭进度条，`-f` 指定镜像，`windows.pslist` 按活跃进程链表列出进程。

`vol -q -f <MEM> -s <SYMBOL_DIR> windows.pstree`
条件：离线环境未下载符号表，或需手动指定符号目录时执行。
作用：`-s` 指定本地符号目录，`windows.pstree` 以进程树形式输出父子关系；断网时配合 `--offline`。

## 补写：全局输出、离线与并行参数（R-KALI-273）

以下命令按 Volatility 3 2.28.2 官方 `volatility` 手册与 `volatility3/cli/__init__.py` 源码核对，未在本机重新执行（文档核对）；全局参数须写在插件名之前，插件自身选项写在插件名之后。

`vol -f <MEM> -o <OUTDIR> -r pretty windows.pslist`
条件：需要把插件生成的转储文件放到指定目录并用对齐表格查看结果时执行；`<OUTDIR>` 必须已存在且可写，不存在时 `vol` 在解析阶段报错退出。
作用：`-o/--output-dir` 只决定插件生成文件（如 dump 类插件的输出文件）写到哪里，普通表格仍打印到终端；未指定时默认当前工作目录。`-r/--renderer` 选择渲染器，`pretty` 在结束时按列宽对齐输出；可选 `quick`（默认、逐行输出）、`csv`、`json`、`jsonl` 等，以 `vol --help` 当前渲染器列表为准。`json`/`jsonl` 等结构化输出的版本横幅改写到 stderr，可与 `-q` 配合。

`vol -f <MEM> --offline -s <SYMBOL_DIR> windows.info.Info`
条件：分析机断网或要求禁止自动联网下载符号表时执行；`<SYMBOL_DIR>` 放有与镜像内核匹配的符号表（ISF/符号包）。
作用：`--offline` 禁止联网查找 JSON 文件、Windows 符号表与 Linux/macOS banner；`--offline` 与 `-u/--remote-isf-url` 互斥，不能同时指定。`-s/--symbol-dirs` 接受分号分隔的多个符号路径，追加到内置符号搜索路径之前；`windows.info.Info` 输出操作系统版本、内核基址与符号信息，适合先确认镜像与符号是否匹配。

`vol --parallelism processes -f <MEM> windows.pslist`
条件：镜像较大、需要启用框架并行加速时执行；并行目前仍属实验性功能，结果与内存占用需按主机资源评估，排查异常时改回 `off` 或省略该参数。
作用：`--parallelism` 的可选值只有 `processes`（多进程，可吃多核）、`threads`（多线程，受 GIL 限制基本只用单核）、`off`（关闭）；不写值而只写 `--parallelism` 时默认 `processes`。候选行里的 `--parallelism 4` 不成立：该选项不接受数字，传 `4` 会被 argparse 判为非法选择并退出。

`vol -f <MEM> --cache-path <CACHE> windows.pstree`
条件：默认缓存目录（Linux 为 `~/.cache/volatility3`）不可写、需要把缓存放到独立分析目录或隔离盘时执行；`<CACHE>` 指向专用目录，不要指向证据镜像或原始证据目录。
作用：`--cache-path` 修改本次运行的缓存根路径（替换默认 `constants.CACHE_PATH`），解析过程中的短期缓存与符号缓存写入该目录；配合 `--clear-cache` 可清空短期缓存项，缓存目录需可写且空间充足。注意缓存可能包含来自镜像的符号或数据，按证据敏感度管理并纳入清理/归档范围。

## 插件与符号表核对

安装完整的 Volatility 3 时，`plugins/windows` 目录应包含 `pslist.py`、`pstree.py`、`netscan.py`、`cmdline.py`、`malfind.py` 等标准插件，`symbols` 目录下应有 `windows` 符号包。若 `plugins/windows` 下只有 `registry` 与 `statistics.py`，说明安装不完整，标准 Windows 插件不可用，需要重新完整安装（含 `plugins/windows/*.py` 与 Windows 符号表）。

- `windows.pslist`：按活跃进程链表列出进程（PID/PPID/名称/创建时间）。
- `windows.pstree`：进程树，看父子关系是否可疑（如 `winword.exe` 下挂 `cmd.exe`）。
- `windows.netscan`：扫描网络对象，列本地/远端地址与 PID。
- `windows.cmdline`：读取 PEB 中的命令行。
- `windows.registry.hashdump`：从内存 SAM 提取口令哈希（旧版插件名为 `windows.hashdump`）。
- `windows.registry.hivelist`：列内存中的注册表 hive。

判读：插件名在不同小版本间有改名（例如 `hashdump` 迁到 `registry.hashdump`），以 `vol <plugin> --help` 和实际 `plugins/` 目录为准，不要照抄旧教程写死。

## 预期输出与失败分支

- `Unable to find a symbol table` 或自动下载失败 → 加 `--offline` 并手工放置符号表，或用 `-s` 指定目录；符号版本要与镜像内核版本匹配。
- 镜像无效时运行 `windows.pslist` 无有效输出 → 没有真实镜像无法解析；先补装缺失的 Windows 插件。
- `SyntaxWarning`（来自依赖的 `smb`/`magic` 包）→ 不影响运行；`TypeError: 'NoneType' object is not callable` 出现在析构阶段时可直接忽略。
- 插件名报 `No such plugin` → 用 `vol --help` 看已装插件列表，或对照 `plugins/` 目录。
- `The output directory specified does not exist: <OUTDIR>` → `-o` 指向的目录必须先创建（`mkdir -p <OUTDIR>`），且当前用户可写；`-o` 不会改变普通表格输出位置，只影响插件生成的转储文件。
- `invalid choice: 4 (choose from 'processes', 'threads', 'off')` 或 `--parallelism` 报错 → `--parallelism` 不是数值参数，只能写 `processes`/`threads`/`off` 或省略值（默认 `processes`）；写 `--parallelism 4` 会直接退出。
- `argument --remote-isf-url: not allowed with argument --offline` → `--offline` 与 `-u/--remote-isf-url` 互斥，二选一；离线时用 `-s` 提供本地符号目录。`-r` 传未知渲染器名会列出当前可用渲染器并退出；`-s` 多个目录用分号分隔，不是冒号。
- `--cache-path <CACHE>` 目录不可写或磁盘满 → 缓存写入失败或解析中断；换可写目录或清理缓存。排查结束后注意缓存可能含镜像解析数据，不要与证据原件混放。
- 全局参数写在插件名之后无效或报错 → `-o`、`-r`、`--parallelism`、`--offline`、`-c`、`--cache-path` 等必须放在插件名之前；插件自己的 `--dump` 等选项才放在插件名之后。

## 对应检测观测

- `vol` 运行时会读镜像、写缓存目录（`~/.cache/volatility3`，可用 `--cache-path` 改到隔离目录）；在取证机上运行不属于可疑行为，但在时间线里要与原始采集时间分开。`-o <OUTDIR>` 会写入插件生成文件，产出目录应独立于证据镜像。
- 未加 `--offline` 时自动下载符号表会产生外网 HTTPS 连接，分析机连外网这件事本身要记录；加 `--offline` 后不再发起符号下载连接，需提前用 `-s` 提供本地符号。`--parallelism processes` 会派生多个工作进程，主机监控上会出现多个 Python 子进程。

## 来源与许可

- 命令来自 Volatility 3 2.28.x 的 `--help` 与插件目录核对；插件用途对照官方文档。本页项目自行补写，许可 MIT。机制拆解见 [Volatility3内存取证机制](../文件与内存/Volatility3内存取证机制/README.md)。
- 来源：Volatility 3 2.28.2 官方文档 `volatility` manual page，<https://volatility3.readthedocs.io/en/stable/vol-cli.html>；`volatility3/cli/__init__.py` 源码（develop 分支，核对参数定义与约束），<https://raw.githubusercontent.com/volatilityfoundation/volatility3/develop/volatility3/cli/__init__.py>；取得 2026-12-27；R-KALI-273 补写命令为文档核对，仅核对参数与行为，未复制源码；Volatility 3 软件许可见上游 Volatility Software License 1.0，本教程文字为 MIT。
