# Volatility 3 基础（R-DFIR-06）

- 服务：内存镜像分析框架（Volatility 3） ｜ 端口：— ｜ 动作：核对版本与插件选项、确认插件与符号目录，并运行 Windows 内存插件 ｜ 工具：`vol`（Volatility 3） ｜ 适用系统与版本：Volatility 3 Framework 2.28.x（Python 3.12–3.14，Linux 分析机） ｜ 前提：有内存镜像与匹配的符号表（ISF 或 `-s` 指定目录）；`plugins/windows` 插件齐全 ｜ 占位符：`<MEM>`、`<SYMBOL_DIR>` ｜ 证据状态：文档核对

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

## 对应检测观测

- `vol` 运行时会读镜像、写缓存目录（`~/.cache/volatility3`）；在取证机上运行不属于可疑行为，但在时间线里要与原始采集时间分开。
- 未加 `--offline` 时自动下载符号表会产生外网 HTTPS 连接，分析机连外网这件事本身要记录。

## 来源与许可

- 命令来自 Volatility 3 2.28.x 的 `--help` 与插件目录核对；插件用途对照官方文档。本页项目自行补写，许可 MIT。机制拆解见 [Volatility3内存取证机制](../文件与内存/Volatility3内存取证机制/README.md)。
