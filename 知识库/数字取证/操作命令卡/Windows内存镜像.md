# Windows 内存镜像采集（R-DFIR-02）

- 服务：Windows 物理内存采集 ｜ 端口：— ｜ 动作：采集物理内存镜像并计算哈希，交付离线内存分析 ｜ 工具：`winpmem`（WinPmem）、`DumpIt.exe`、`Get-FileHash`、`Get-CimInstance` ｜ 适用系统与版本：Windows 10/11（x64）；WinPmem 2.x/3.x、DumpIt（Comae 分发版） ｜ 前提：管理员权限；目标机空闲内存小于输出盘剩余空间（至少预留物理内存大小 + 10%）；采集前确认系统不会休眠或崩溃 ｜ 占位符：`<OUT>`（输出镜像路径） ｜ 证据状态：文档核对

## 常见工具与完整命令

`winpmem_mini_x64.exe <OUT>.aff4`
条件：已取得 WinPmem 单文件工具并以管理员身份运行，先看工具帮助确认版本参数。
作用：无参数时按默认格式输出；`-o` 指定输出文件，`-d` 指定驱动名（随版本变化），输出 `.aff4` 可被 Volatility 3 读取。

`winpmem_mini_x64_rc2.exe <OUT>.raw`
条件：使用 WinPmem 2.x 命令行形态时执行。
作用：`-o` 指定输出文件（此处为原始 `.raw`），`-1` 为单文件模式，具体参数以本版本帮助为准。

`DumpIt.exe /OUTPUT <OUT>.dmp`
条件：使用支持 `/OUTPUT` 的 DumpIt 版本并希望指定输出路径时执行。
作用：无参数时默认输出到同目录 `.dmp`；`/OUTPUT` 指定输出文件。

`Get-FileHash <OUT>.dmp -Algorithm SHA256 | Format-List`
条件：镜像采集完成后立即执行，把镜像哈希写入证据清单。
作用：`-Algorithm SHA256` 指定算法，`Format-List` 完整显示哈希值与路径。

判读：内存镜像是整个物理内存的连续快照，文件大小约等于总内存（可能略大，取决于工具是否压缩或加头）。WinPmem 输出 `.aff4` 或 `.raw`，DumpIt 输出 `.dmp`；两者都能被 Volatility 3 的 Windows 插件读取，但需要匹配的符号表（见 [Volatility基础.md](Volatility基础.md)）。

## 采集前的检查

`(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB`
条件：采集前估算镜像大小、确认输出盘空间时执行。
作用：读取物理内存总量并换算为 GB，作为所需空间的基准。

`Get-PSDrive -PSProvider FileSystem | Select-Object Name,@{n='FreeGB';e={[math]::Round($_.Free/1GB,1)}}`
条件：确认各盘剩余空间是否足够时执行。
作用：列出文件系统盘的剩余容量（GB），`@{n=...;e=...}` 为计算列，`Round` 保留一位小数。

`Get-CimInstance Win32_PageFileUsage | Select-Object Name,AllocatedBaseSize`
条件：需要记录页面文件配置、判断哪些内存内容可被换出时执行。
作用：列出页面文件路径与已分配大小（MB），影响休眠与换页相关证据的可获取性。

判读：输出盘至少要留出与物理内存相当的空间并外加约 10% 余量；带桌面环境的机器物理内存通常在 16GB 以上。镜像不能写到源盘本身不存在的空间，需使用独立证据盘或网络存储。

## 预期输出与失败分支

- 工具未安装或命令不存在 → 在离线许可下先把工具放入证据 U 盘再运行；Windows 自带工具无法替代内存镜像，不能用 `tasklist` 冒充。
- 采集到一半系统卡死 → 优先保证系统不崩溃，改用体积更小的采集方式或分阶段采集；不要强行拔盘。
- 镜像文件大小远小于物理内存 → 采集中途中断，文件不可用于后续 `windows.pslist`；重采并记录中断时间。
- Volatility 3 加载报 `Unable to find a symbol table` → 是符号表缺失而不是镜像损坏，见 [Volatility基础.md](Volatility基础.md)。

## 对应检测观测

- 内存采集会让目标机磁盘 I/O 和 CPU 短时飙升，在活体主机上采集可能触发 EDR 的性能告警；采集前与用户确认。
- `winpmem`、`DumpIt` 的驱动加载行为本身与某些恶意驱动相似，事后审计时要结合时间线排除。

## 来源与许可

- 命令形态对照 WinPmem（Apache-2.0）、DumpIt（商用有免费版）官方文档与帮助信息；本页项目自行补写，许可 MIT。入选依据与版本说明见同目录 [README.md](README.md)。
