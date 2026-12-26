# 数字取证操作命令卡

按 R-DFIR-01 ~ R-DFIR-23 编排的取证与应急响应命令卡。实测环境：Kali GNU/Linux Rolling 2026.3（WSL2 内核 6.18.33.2-microsoft-standard-WSL2）+ 宿主机 Windows 10 Pro for Workstations（NT 10.0.19045）。全部样本在 `work/redteam/lab-20261228/` 生成或采集（本地，被 `.gitignore` 忽略），结论以该目录原始输出为准。

## 索引

| 命令卡 | 覆盖任务 | 要点 |
| --- | --- | --- |
| [采集原则.md](采集原则.md) | R-DFIR-01 | 易失性顺序、时间源、只读与哈希校验的取舍 |
| [Windows内存镜像.md](Windows内存镜像.md) | R-DFIR-02 | DumpIt/WinPmem/内存取证工具的命令形态与前置条件 |
| [Linux内存采集.md](Linux内存采集.md) | R-DFIR-03 | `/proc` 快照、LiME/AVML 采集形态与可用性判断 |
| [磁盘镜像.md](磁盘镜像.md) | R-DFIR-04 | `dd`、`dc3dd` 的块大小、哈希、日志选项与实测踩坑 |
| [镜像挂载.md](镜像挂载.md) | R-DFIR-05 | 只读挂载、loop 设备、分区偏移、`mmls`/`fls` 输出解读 |
| [Volatility基础.md](Volatility基础.md) | R-DFIR-06 | Volatility 3 的全局参数、插件目录与符号表现状 |
| [Volatility恶意线索.md](Volatility恶意线索.md) | R-DFIR-07 | `malfind`/`handles`/`cmdline` 等插件的用途与未实测边界 |
| [Windows日志导出.md](Windows日志导出.md) | R-DFIR-08 | `wevtutil epl`、提权导出、`Get-WinEvent` 过滤 |
| [事件日志解析.md](事件日志解析.md) | R-DFIR-09 | `evtxinfo`/`evtxexport`、事件 ID 统计、字段提取 |
| [执行痕迹.md](执行痕迹.md) | R-DFIR-10 | Prefetch、AmCache、UserAssist、RunMRU、RecentDocs 的位置与现状 |
| [文件系统时间线.md](文件系统时间线.md) | R-DFIR-11 | `fsstat`/`istat`、`fls -m` 生成 bodyfile、`mactime` 出时间线 |
| [注册表取证.md](注册表取证.md) | R-DFIR-12 | `reg save` 导出 hive、`hivexget`/`reglookup`/`regripper`/`pypykatz` |
| [浏览器痕迹.md](浏览器痕迹.md) | R-DFIR-13 | Chromium `History` 的表结构与 SQL 查询 |
| [文件恢复.md](文件恢复.md) | R-DFIR-14 | `icat` 恢复已删 inode、`foremost`/`scalpel` 未产出时的排查 |
| [文档检查.md](文档检查.md) | R-DFIR-15 | `exiftool`、`olevba`、`7z l`、`pdfinfo` 的元数据与宏检查 |
| [网络证据.md](网络证据.md) | R-DFIR-16 | `ss`/`/proc/net/tcp` 快照与流量日志的对应字段 |
| [Linux持久化排查.md](Linux持久化排查.md) | R-DFIR-17 | systemd、cron、`ld.so.preload`、模块、`~/.ssh` 检查 |
| [云日志调查.md](云日志调查.md) | R-DFIR-18 | CloudTrail/Activity/Audit Log 的查询条件与关键字段 |
| [时间线合并.md](时间线合并.md) | R-DFIR-19 | 多来源时间归一、时区与 `mactime`/SYSTEMTIME 格式差异 |
| [证据哈希.md](证据哈希.md) | R-DFIR-20 | `sha256sum`、`bulk_extractor`、镜像副本一致性校验 |
| [现场隔离.md](现场隔离.md) | R-DFIR-21 | 隔离顺序、账户禁用、内存优先采集的边界 |
| [应急排查清单.md](应急排查清单.md) | R-DFIR-22 | 进程/服务/连接/账户/计划任务/WebShell 逐项排查命令 |
| [报告模板.md](报告模板.md) | R-DFIR-23 | 结论—证据—可信度—未复现项的记录格式 |
| [隐写检测与提取.md](隐写检测与提取.md) | R-KALI-263 | `pngcheck`/`stegseek`/`outguess`/`zsteg`/`stegsnow` 隐写检测与载荷提取（文档核对） |

## 实测环境与证据

- 原始输出：`work/redteam/lab-20261228/raw/run1.txt`（308 行，镜像与时间线、事件日志、文档、持久化）、`raw/run2.txt`（116 行，dc3dd 重试、已删 inode、fsstat 尾、事件 ID 计数）、`raw/run3.txt`（118 行，hive 解析、samdump2、pypykatz）、`raw/run5.txt`（303 行，evtxexport 统计、HKCU、浏览器、Volatility、bulk_extractor、雕刻）、`raw/run6.txt`（25 行，dc3dd 正确用法与 `hof=` 行为）、`raw/run7.txt`（62 行，哈希清单/篡改、时区、aws CLI、现场快照）、`raw/run8.txt`（54 行，哈希篡改 rc、时区、aws/防火墙）、`raw/run9.txt`（146 行，aws 帮助、SUID/WebShell/cron 排查）、`raw/run10.txt`、`raw/run11.txt`（时区换算与定时器/日志）。
- Linux 样本：30 MB ext4 镜像 `/tmp/lab8/disk.img`（`dd if=/dev/urandom bs=1M count=32` + `mkfs.ext4` + `debugfs write` 注入 `/etc/secret.txt` 等 4 个文件，再 `debugfs rm` 删 1 个）。
- Windows 样本：经 UAC 提权会话导出 `Security_export.evtx`、`System_export.evtx`、`Application_export.evtx`、`SYSTEM.hiv`、`SOFTWARE.hiv`、`SAM.hiv`、`SECURITY.hiv`、`HKCU.hiv`、Prefetch 320 个 `.pf`、WebView `History` 库。

## 证据状态说明

- 标「靶场实测」的命令在本次实验里有真实输出（见对应 raw 文件行号）。
- 标「文档核对」的命令因本机缺工具、缺镜像或权限边界未能执行，只对照 `--help` 与官方文档写成；卡片里明确写出缺什么、为什么没跑。
- 涉及宿主机注册表与日志的命令，非提权会话会被拒；需要 UAC 提权会话才能导出 `SAM`/`SECURITY`/`Security.evtx`，`NTUSER.DAT` 即使提权也被占用（实测 `cp` 失败、0 字节），改用 `reg save HKCU` 代替。

## 相关机制原文

- 内存与 Volatility 3：[数字取证/文件与内存/Volatility3内存取证机制](../文件与内存/Volatility3内存取证机制/README.md)
- Windows 取证痕迹：[数字取证/Windows痕迹](../Windows痕迹/README.md)
- 现场调查与 Velociraptor：[数字取证/取证工程](../取证工程/README.md)
- 事件响应手册：[检测响应/事件响应](../../检测响应/事件响应/README.md)
- 流量取证：[网络流量/流量取证](../../网络流量/流量取证/README.md)

<!-- kb-navigation:start -->

- [Linux内存采集.md](Linux内存采集.md)
- [Linux持久化排查.md](Linux持久化排查.md)
- [Volatility基础.md](Volatility基础.md)
- [Volatility恶意线索.md](Volatility恶意线索.md)
- [Windows内存镜像.md](Windows内存镜像.md)
- [Windows日志导出.md](Windows日志导出.md)
- [事件日志解析.md](事件日志解析.md)
- [云日志调查.md](云日志调查.md)
- [应急排查清单.md](应急排查清单.md)
- [执行痕迹.md](执行痕迹.md)
- [报告模板.md](报告模板.md)
- [文件恢复.md](文件恢复.md)
- [文件系统时间线.md](文件系统时间线.md)
- [文档检查.md](文档检查.md)
- [时间线合并.md](时间线合并.md)
- [注册表取证.md](注册表取证.md)
- [浏览器痕迹.md](浏览器痕迹.md)
- [现场隔离.md](现场隔离.md)
- [磁盘镜像.md](磁盘镜像.md)
- [网络证据.md](网络证据.md)
- [证据哈希.md](证据哈希.md)
- [采集原则.md](采集原则.md)
- [隐写检测与提取.md](隐写检测与提取.md)
- [镜像挂载.md](镜像挂载.md)

<!-- kb-navigation:end -->
