# Windows 内存镜像采集（R-DFIR-02）

- 适用系统与版本：Windows 10/11（实测环境 Windows 10 Pro for Workstations 19045）。本机**未安装** DumpIt / WinPmem / Magnet RAM Capture，属于文档核对。
- 前提：管理员权限；目标机空闲内存小于镜像文件所在盘剩余空间；采集前确认系统不会在采集过程中休眠或崩溃。
- 占位符：`<OUT>`（输出镜像路径）、`<OUT.hiv>`（辅助文件）。
- 证据状态：文档核对（工具未在本机安装；对照工具官方文档与命令行写法，未执行）。

## 常见工具与完整命令

```powershell
# WinPmem（开源，推荐先看 help 确认版本参数；-o 输出文件，-d 驱动名按版本变化）
winpmem_mini_x64.exe <OUT>.aff4
# WinPmem 2.x 命令行：-o IS 输出，-1 单文件模式
winpmem_mini_x64_rc2.exe <OUT>.raw
```

```powershell
# DumpIt 命令行（Comae 版本支持 /OUTPUT 参数；无参数时默认输出到同目录 .dmp）
DumpIt.exe /OUTPUT <OUT>.dmp
# 采集完成后对镜像算哈希，写进证据清单
Get-FileHash <OUT>.dmp -Algorithm SHA256 | Format-List
```

判读：内存镜像是整个物理内存的连续快照，文件大小约等于总内存（Windows 10 可能略大，取决于工具是否压缩/加头）。`WinPmem` 输出 `.aff4`/`.raw`，`DumpIt` 输出 `.dmp`；两者都能被 Volatility 3 的 `windows` 插件读取，但需要匹配的符号表（见 [Volatility基础.md](Volatility基础.md)）。

## 采集前的检查

```powershell
# 确认空闲空间够：镜像大小 ≈ 物理内存总量
(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB
Get-PSDrive -PSProvider FileSystem | Select-Object Name,@{n='FreeGB';e={[math]::Round($_.Free/1GB,1)}}
# 确认页面文件/休眠文件配置（会影响能抓到什么）
Get-CimInstance Win32_PageFileUsage | Select-Object Name,AllocatedBaseSize
```

判读：镜像不能写到目标盘本身之外不存在的空间；本机实测 `(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory` 在带桌面环境的机器上通常 16GB 以上，输出盘至少留足内存大小 + 10%。

## 失败输出与下一分支

- 工具未安装 / 命令不存在 → 在离线许可下先把工具放进证据 U 盘再运行；Windows 自带无等价工具，不要用 `tasklist` 冒充内存镜像。
- 采集到一半系统卡死 → 优先保证系统不崩溃，改用体积更小的采集方式或分阶段；不要强行拔盘。
- 镜像文件大小远小于物理内存 → 采集中途中断，文件不可用于后续 `windows.pslist`；重采并记下中断时间。
- Volatility 3 加载报 `Unable to find a symbol table` → 是符号表缺失而不是镜像损坏，见 [Volatility基础.md](Volatility基础.md)。

## 对应检测观测

- 内存采集会让目标机磁盘 I/O 和 CPU 短时飙升，若在活体主机上采集，可能触发 EDR 的性能告警；采集前和用户确认这一点。
- `winpmem`/`DumpIt` 的驱动加载行为本身与某些恶意驱动相似，事后审计时要结合时间线排除。

## 来源与许可

- 命令形态对照 WinPmem（Apache-2.0）、DumpIt（商用有免费版）官方文档与帮助信息；本页项目自行补写，许可 MIT。入选依据与版本说明见同目录 [README.md](README.md)。
