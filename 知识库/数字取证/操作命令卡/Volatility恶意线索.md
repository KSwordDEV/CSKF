# Volatility 恶意线索插件（R-DFIR-07）

- 服务：内存镜像恶意线索分析（Volatility 3 Windows 插件） ｜ 端口：— ｜ 动作：枚举进程、命令行、注入、句柄、网络、内核模块与注册表线索 ｜ 工具：`vol`（Volatility 3）、`grep` ｜ 适用系统与版本：Volatility 3 2.x（分析 Windows 10/11 内存镜像；Linux 分析机） ｜ 前提：可用的 Windows 内存镜像、完整 Volatility 3 安装与匹配符号表，见 [Volatility基础.md](Volatility基础.md) ｜ 占位符：`<MEM>`、`<PID>` ｜ 证据状态：文档核对

## 可疑进程线索

`vol -q -f <MEM> windows.pslist`
条件：已有 Windows 镜像、完整插件与匹配符号表时执行。
作用：`-q` 关进度条，`-f` 指定镜像，`windows.pslist` 按 `PsActiveProcessHead` 链表列出活跃进程，用于看异常名称、异常父进程或缺失命令行的进程。

`vol -q -f <MEM> windows.pstree`
条件：需要检查进程父子关系时执行。
作用：输出进程树，便于发现 `winword.exe`→`cmd.exe`、`w3wp.exe`→`powershell.exe` 这类可疑父子链。

`vol -q -f <MEM> windows.cmdline`
条件：需要查看每个进程完整启动参数时执行。
作用：读取 PEB 中的命令行，注意编码或下载语句。

`vol -q -f <MEM> windows.cmdline | grep -iE 'encodedcommand|frombase64|downloadstring'`
条件：在命令行输出中快速筛编码或下载类关键词时执行。
作用：`grep -iE` 忽略大小写匹配多个关键字，命中行需回到完整命令行核对上下文。

## 注入与隐藏

`vol -q -f <MEM> windows.malfind`
条件：怀疑进程注入或内存马时执行；大镜像误报较多。
作用：列出私有、非写拷贝且含可执行头（PE 头）的内存页，作为注入候选。

`vol -q -f <MEM> windows.psscan`
条件：怀疑进程被 rootkit 从活跃链表隐藏时执行。
作用：走池扫描枚举进程，与 `pslist` 结果做差集可发现隐藏进程。

`vol -q -f <MEM> windows.handles --pid <PID>`
条件：已锁定可疑 PID，需要查看其打开的文件、注册表键或互斥体时执行。
作用：`--pid` 限定进程；该插件在 2.x 中开销较大，镜像大时先用 `--filters` 缩小范围。

`vol -q -f <MEM> windows.netscan`
条件：需要把网络连接与进程对应起来时执行。
作用：扫描网络对象，列出本地/远端地址、端口、状态与 PID，用于区分可信服务与恶意回连。

`vol -q -f <MEM> windows.modules`
条件：怀疑存在异常内核驱动或模块时执行。
作用：列出内存中的内核模块，异常名称、路径或加载顺序是线索。

判读：`malfind` 的判据是 VAD 区域含 `PAGE_EXECUTE_READWRITE`／私有且非写拷贝且页开头像 PE 头，误报率高，必须结合 `pslist`、`netscan` 与磁盘文件哈希才能定性。`pslist` 走活跃进程链表，被 rootkit 隐藏的进程可能不在链表中，`psscan` 走池扫描可补上，两者做差集就是线索。

## 注册表与哈希

`vol -q -f <MEM> windows.registry.hivelist`
条件：需要查看内存中加载的注册表 hive 时执行。
作用：列出 hive 名称与物理地址，用于判断是否存在异常离线 hive。

`vol -q -f <MEM> windows.registry.hashdump`
条件：需要从内存 SAM 提取口令哈希时执行；需存在 SYSTEM 权限的注册表对象。
作用：输出账号名与 NTLM 哈希，旧教程中的 `windows.hashdump` 在 2.x 已迁到 `registry` 命名空间。

`vol -q -f <MEM> windows.registry.printkey --key 'Software\Microsoft\Windows\CurrentVersion\Run'`
条件：需要查看某个自启动键的值时执行；插件参数随版本变化，先看 `--help`。
作用：`--key` 指定键路径，打印该键下的值，用于核对持久化项。

判读：`hashdump` 在 2.x 已迁到 `registry.` 命名空间，旧写法直接报 `No such plugin`；以 `vol <plugin> --help` 为准。

## 预期输出与失败分支

- `No such plugin` → 检查 `vol --help` 列出的插件名；2.x 插件名与旧教程不同。
- `Unable to find a symbol table` → 补符号表或用 `-s` 指定，不是镜像损坏。
- `malfind` 输出成百上千条 → 大镜像常见误报；用 `--filters` 或先按 PID 过滤，再用 `handles`/`netscan` 交叉验证。
- 插件目录不完整（只有 `registry` 与 `statistics.py`）→ 需要完整安装 volatility3 并装上 `plugins/windows` 全量插件。

## 对应检测观测

- 离线内存分析不产生目标机日志；报告里必须标明结论来自内存镜像的离线分析，并附插件名与版本。
- 内存镜像只反映采集那一刻的状态：进程已退出、连接已关闭就抓不到，需与日志时间线互相印证。

## 来源与许可

- 插件名与参数形态对照 Volatility 3 2.x 官方插件文档，未执行。本页项目自行补写，许可 MIT。机制拆解见 [Volatility3内存取证机制](../文件与内存/Volatility3内存取证机制/README.md)。
