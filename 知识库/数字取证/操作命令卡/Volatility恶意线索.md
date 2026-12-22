# Volatility 恶意线索插件（R-DFIR-07）

- 适用系统与版本：Linux；Volatility 3 2.28.2（Kali GNU/Linux Rolling 2026.3）。本机缺 `plugins/windows` 下的标准插件与 Windows 符号表，且无内存镜像，本页**全部为文档核对**。
- 前提：可用的 Windows 内存镜像 + 完整 Volatility 3 安装 + 匹配符号表；见 [Volatility基础.md](Volatility基础.md)。
- 证据状态：文档核对（未执行；本机 `ls ~/.local/lib/python3.14/site-packages/volatility3/plugins/windows` 只有 `registry` 与 `statistics.py`，见 `work/redteam/lab-20261228/raw/run5.txt` 第 225–230 行）。

## 可疑进程线索

```bash
# 进程列表：看异常名称、异常父进程、缺命令行
vol -q -f <MEM> windows.pslist
# 进程树：找 winword.exe→cmd.exe、w3wp.exe→powershell.exe 这类父子链
vol -q -f <MEM> windows.pstree
# 命令行：看完整参数，注意编码/下载语句
vol -q -f <MEM> windows.cmdline
# 命令行里藏 base64 的调用
vol -q -f <MEM> windows.cmdline | grep -iE 'encodedcommand|frombase64|downloadstring'
```

判读：`pslist` 按 `PsActiveProcessHead` 链表枚举活跃进程，被 rootkit 隐藏的进程可能不在链表里；`psscan` 走池扫描能补上隐藏进程。两条结果做差集就是线索。

## 注入与隐藏

```bash
# 注入候选：列私有/非写拷贝且含可执行头的内存页
vol -q -f <MEM> windows.malfind
# 隐藏进程（池扫描）
vol -q -f <MEM> windows.psscan
# 句柄：看哪些进程打开了可疑文件/注册表键/互斥体
vol -q -f <MEM> windows.handles --pid <PID>
# 网络：连接与 PID 对应（区分可信服务与恶意回连）
vol -q -f <MEM> windows.netscan
# 驱动/模块：异常内核模块
vol -q -f <MEM> windows.modules
```

判读：`malfind` 的判据是 VAD 区域含 `PAGE_EXECUTE_READWRITE`/私有+非写拷贝且页开头像 PE 头；误报率高，必须结合 `pslist`/`netscan` 与磁盘文件哈希才能定性。`handles` 在 2.x 里将是昂贵插件，镜像大时先 `--filters` 缩小范围。

## 注册表与哈希

```bash
# 内存中的注册表 hive 列表
vol -q -f <MEM> windows.registry.hivelist
# 从内存 SAM 提哈希（需 SYSTEM 权限的注册表对象）
vol -q -f <MEM> windows.registry.hashdump
# 打印某 hive 下的键（插件参数随版本变化，先看 --help）
vol -q -f <MEM> windows.registry.printkey --key 'Software\Microsoft\Windows\CurrentVersion\Run'
```

判读：`hashdump` 在 2.x 已迁到 `registry.` 命名空间，旧教程里的 `windows.hashdump` 直接报 `No such plugin`；以 `vol <plugin> --help` 为准。

## 失败输出与下一分支

- `No such plugin` → 检查 `vol --help` 列出的插件名；2.x 插件名与 2.6 教科书不同。
- `Unable to find a symbol table` → 补符号表或 `-s` 指定，不是镜像坏了。
- `malfind` 输出成百上千条 → 大镜像常见误报；用 `--filters` 或先按 PID 过滤，再用 `handles`/`netscan` 交叉验证。
- 本机插件目录只有 `registry`/`statistics.py` → 需要完整 `pip install volatility3`（非仅 `--user` 精简包）并装上 `plugins/windows` 全量。

## 对应检测观测

- 离线内存分析不产生目标机日志；所有结论在报告里必须标明「来自内存镜像的离线分析」，并附插件名与版本。
- 内存镜像只能反映采集那一刻的状态：进程已退出、连接已关闭就抓不到，需与日志时间线互相印证。

## 来源与许可

- 插件名与参数形态对照 Volatility 3 2.28.2 官方插件文档；未在本机执行。本页项目自行补写，许可 MIT。机制拆解见 [Volatility3内存取证机制](../文件与内存/Volatility3内存取证机制/README.md)。
