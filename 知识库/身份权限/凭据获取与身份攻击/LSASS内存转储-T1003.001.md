# LSASS 内存转储：T1003.001 片段注释

T1003.001（OS Credential Dumping: LSASS Memory）在 Atomic Red Team 中有 14 个原子，覆盖 ProcDump、`comsvcs.dll` 的 `MiniDump` 导出、直接系统调用与 API 脱钩工具、NanoDump、任务管理器手工转储、Mimikatz 离线解析、pypykatz、PowerShell `Out-Minidump`、`.NET` 的 `createdump.exe`、`rdrleakdiag.exe` 以及通过 Silent Process Exit 等路径。共同目标是取得 `lsass.exe` 进程内存中的明文口令、NTLM 哈希与 Kerberos 票据材料。

原文位置：[T1003.001.yaml](AtomicRedTeam/atomics/T1003.001/T1003.001.yaml)（433 行）、[T1003.001.md](AtomicRedTeam/atomics/T1003.001/T1003.001.md)。行号为固定提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6` 的 YAML 行号；代码块摘自上游 `command` 字段，属于测试定义，未在本机执行。上游把多数原子标为 `elevation_required: true`，并要求以管理员或具备 `SeDebugPrivilege` 的上下文运行。

## 原子 1：ProcDump 完整内存转储（第 4 行定义，第 38 行命令）

```bat
"#{procdump_exe}" -accepteula -ma lsass.exe #{output_file}
```

- 用途：用 Sysinternals ProcDump 对 `lsass.exe` 抓完整内存镜像，是 T1003.001 最常见的写法。
- 适用与前提：windows、command_prompt，`elevation_required` 为 true；YAML 的 dependency 检查 `#{procdump_exe}` 指向的 `procdump.exe` 是否存在，默认位置 `PathToAtomicsFolder\..\ExternalPayloads\procdump.exe`，该二进制未随本主题归档。`#{output_file}` 默认 `C:\Windows\Temp\lsass_dump.dmp`。现代 Windows 上对 LSASS 的句柄访问受 PPL（LSA 保护）限制，未启用 PPL 的机器才允许读取，具体补丁差异未核实。
- 参数：`-accepteula` 接受许可协议、非交互；`-ma` 写完整转储（含所有可读内存区域）；`lsass.exe` 是目标进程名；最后是输出文件路径。
- 预期观察：`C:\Windows\Temp\lsass_dump.dmp` 生成，大小通常数十 MB 以上；ProcDump 输出 `Dump 1 complete`。该文件含正在使用的凭据材料，属于敏感数据，不应复制进知识库或作为证据明文留存。
- 检测线索：Sysmon 事件 ID 10（ProcessAccess）中目标为 `lsass.exe`、`GrantedAccess` 含 `0x1010` 或 `0x1410` 等典型掩码；事件 ID 11（FileCreate）出现 `.dmp`；安全日志 4656/4663 对 `lsass.exe` 的对象访问（需开启对象访问审核）；ProcDump 自身的命令行与进程名可被 4688 记录。字段与规则前提见 [Sysmon 日志采集](../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)、[Windows 审计证据](../../检测响应/Windows审计证据/README.md)、[Sigma 规则目录](../../检测响应/Sigma规则/README.md)。
- 清理与回滚：第 41 行 `del "#{output_file}" >nul 2> nul`；转储文件删除后无注册表或系统状态需要恢复。

## 原子 2：comsvcs.dll MiniDump（第 44 行定义，第 53 行命令）

```powershell
C:\Windows\System32\rundll32.exe C:\windows\System32\comsvcs.dll, MiniDump (Get-Process lsass).id $env:TEMP\lsass-comsvcs.dmp full
```

- 用途：不依赖外部工具，用系统自带的 `comsvcs.dll` 导出 `MiniDump` 函数，由 `rundll32.exe` 调用；这是常被称作 LOLBin 的写法，文件落地在 `%TEMP%`。
- 适用与前提：windows、powershell，`elevation_required` 为 true（默认需管理员，若已获得 `SeDebugPrivilege` 也可）。`comsvcs.dll` 属于 Windows 组件服务，各版本路径相同；`MiniDump` 的调用约定随 `comsvcs.dll` 版本可能变化，上游未限定版本。该原子无 `input_arguments`，`$env:TEMP` 是当前管理员账户的临时目录。
- 参数：`rundll32.exe <dll>,<入口函数>` 调用导出函数；`(Get-Process lsass).id` 取得 LSASS 的 PID；第二个参数是输出路径；`full` 指定完整转储（`0` 也可表示 mini）。PID 与路径之间以空格分隔，路径含空格时需引号。
- 预期观察：`%TEMP%\lsass-comsvcs.dmp` 生成；`rundll32.exe` 进程在命令行里可见 `comsvcs.dll, MiniDump`。
- 检测线索：命令行含 `comsvcs` 与 `MiniDump` 的 `rundll32.exe`、`lsass.exe` 的 ProcessAccess、临时目录出现 `.dmp`；该写法在公开检测规则里覆盖较广，可对照 [Sigma 规则目录](../../检测响应/Sigma规则/README.md) 的命令行规则字段前提（[为 4688 PowerShell 筛选规则写清 Sigma 字段前提](../../检测响应/Sigma规则/为%204688%20PowerShell%20筛选规则写清%20Sigma%20字段前提.md)）；进程链与文件事件采集见 [Sysmon 日志采集](../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)。
- 清理与回滚：第 56 行 `Remove-Item $env:TEMP\lsass-comsvcs.dmp -ErrorAction Ignore`。

## 原子 6：Mimikatz 离线解析转储文件（第 141 行定义，第 177 行命令）

```bat
#{mimikatz_exe} "sekurlsa::minidump #{input_file}" "sekurlsa::logonpasswords full" exit
```

- 用途：对已经得到的 LSASS 转储文件做离线解析，读取登录会话中的口令、哈希与票据；不直接接触运行中的 LSASS，因此主机侧看不到对 `lsass.exe` 的访问，只在解析机上有进程与文件活动。
- 适用与前提：windows、command_prompt，`elevation_required` 为 true（Mimikatz 的 sekurlsa 模块通常要求管理员以加载驱动或读取内存）；dependency 要求 `#{mimikatz_exe}` 与 `#{input_file}` 存在，默认 `%tmp%\lsass.DMP` 与 `ExternalPayloads\x64\mimikatz.exe`，均未归档。`mimikatz` 常被终端防护直接拦截，未在本机测试。
- 参数：`sekurlsa::minidump <文件>` 把工作对象切换到转储文件；`sekurlsa::logonpasswords full` 枚举会话凭据，`full` 输出更完整字段；`exit` 立即退出。两条命令作为独立参数依次执行。
- 预期观察：控制台打印各登录会话的 `msv`、`wdigest`、`tspkg`、`kerberos` 等条目（取决于系统版本与补丁，明文口令字段在新系统常为空）；属于敏感输出，不应粘贴到工单或笔记。
- 检测线索：解析机侧看 `mimikatz.exe` 命令行与输出文件读取；原始转储的生成环节按原子 1、2 的线索查；内存镜像分析流程参见 [数字取证](../../数字取证/README.md) 及 [Windows 取证痕迹手册](../../数字取证/Windows痕迹/Windows取证痕迹手册-Psmths/README.md)。终端侧若出现对 `.dmp` 文件的异常读取，可作为二次线索。
- 清理与回滚：该原子没有 `cleanup_command`；清理由转储产生方删除 `.dmp`，解析机删除 `mimikatz.exe` 与可能输出的日志文件。

## 其余原子

| 序号 | 起始行 | 概要 |
| --- | --- | --- |
| 3 | 59 | Dumpert 直接系统调用与 API 脱钩转储，输出 `C:\windows\temp\dumpert.dmp` |
| 4 | 93 | NanoDump `-w` 写转储到 `%temp%\nanodump.dmp` |
| 5 | 121 | `manual` 执行器：任务管理器右键“创建转储文件”，无命令行 |
| 7 | 181 | pypykatz 对运行中 LSASS 做 `live lsa` 解析（`#{venv_path}`） |
| 8 | 228 | 下载并执行 `Out-Minidump.ps1`，`get-process lsass \| Out-Minidump` |
| 9 | 249 | ProcDump `-mm` 精简转储，与原子 1 同工具不同参数 |
| 10 | 288 | 下载并执行 Invoke-Mimikatz，调用 `Invoke-Mimikatz -DumpCreds` |
| 11 | 307 | 用 .NET 运行时自带的 `createdump.exe -u -f` 转储 |
| 12 | 332 | `#{xordump_exe} -out #{output_file} -x 0x41`，异或处理后写文件 |
| 13 | 366 | 使用系统 `rdrleakdiag.exe`，结果写到临时目录 |
| 14 | 394 | NanoDump `--silent-process-exit`，通过 Silent Process Exit 机制触发转储 |

## 关联检测与防御资料

- [Sysmon 日志采集](../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)：ProcessAccess（10）、FileCreate（11）、进程创建（1）的配置源。
- [Windows 审计证据](../../检测响应/Windows审计证据/README.md)：4688 与对象访问审核事件字段；[Windows 权限与审计基线](../../Windows/安全基线/Windows权限与审计基线/README.md)。
- [Sigma 规则目录](../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../检测响应/YARA文件规则/README.md)：命令行与转储文件特征。
- [数字取证/Windows 痕迹](../../数字取证/Windows痕迹/README.md)、[数字取证](../../数字取证/README.md)。
- 相邻主题：[SAM 与 LSA 机密](SAM与LSA机密-T1003.002-004.md)、[NTDS 目录数据库提取](NTDS目录数据库提取-T1003.003.md)。

## 来源与加工说明

- 上游：Atomic Red Team（Red Canary, Inc.），<https://github.com/redcanaryco/atomic-red-team>，提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`，取得日期 2026-12-20，MIT；[AtomicRedTeam/LICENSE.txt](AtomicRedTeam/LICENSE.txt)。
- 原文：[T1003.001.yaml](AtomicRedTeam/atomics/T1003.001/T1003.001.yaml)。本篇为补写注释，未执行测试；`procdump.exe`、`mimikatz.exe`、`Out-Minidump.ps1`、`nanodump`、`dumpert`、`xordump` 均未归档，PPL 与版本差异未在本机核实。
- 统一来源说明：[AtomicRedTeam-持久化与凭据.md](../../参考资料/来源说明/红队与对抗/AtomicRedTeam-持久化与凭据.md)。
