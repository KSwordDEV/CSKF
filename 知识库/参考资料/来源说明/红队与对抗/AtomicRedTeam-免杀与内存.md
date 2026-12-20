# Atomic Red Team：免杀、EDR 对抗与内存执行测试来源说明

本说明对应本库 [红队与对抗](../../../红队与对抗/README.md) 下的三个主题：免杀与终端规避、EDR 对抗与终端监控、内存驻留与进程执行。归档只保存公开测试定义、说明与文本源码，未执行其中的命令、脚本、编译产物或载荷。

## 来源与固定版本

| 项目 | 内容 |
| --- | --- |
| 发布者 | Red Canary, Inc. |
| 仓库 | <https://github.com/redcanaryco/atomic-red-team> |
| 固定提交 | `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`（上游 `master` 与 `HEAD` 在取得时均指向该提交） |
| 提交信息 | `Generated docs from job=generate-docs branch=master [ci skip]`，提交时间 2026-11-06T23:36:18Z |
| 取得日期 | 2026-12-20 |
| 取得方式 | `git fetch --depth 1 --filter=blob:none` 获取固定提交，再按技术目录 `sparse-checkout`；只复制 `*.md`、`*.yaml`、仓库根 `LICENSE.txt`/`README.md` 与选定 `src/` 文本文件。未保存下载包、压缩包或 Git 历史 |
| 上游文档 | 仓库根 `README.md` 说明项目定位为映射 MITRE ATT&CK 的测试库；`LICENSE.txt` 为许可全文 |

上游仓库在取得时的树中包含 354 个 `atomics/Txxxx*` 目录。本次按三个主题选取 51 个目录中的测试定义与文本源码，未选取其余目录。

## 许可

- 上游仓库根目录 `LICENSE.txt` 为 MIT 许可，原文保留在各主题的 `AtomicRedTeam/LICENSE.txt`。许可全文要点：
  - 标题与版权行：`The MIT License`、`Copyright (c) 2018 Red Canary, Inc.`。
  - 授权：允许无偿使用、复制、修改、合并、发布、分发、再许可和/或出售软件副本（`Permission is hereby granted, free of charge, ...`）。
  - 条件：上述版权声明和许可声明须包含在软件的所有副本或实质性部分中（`The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.`）。
  - 免责：软件按“原样”提供，不附带任何明示或默示担保（`THE SOFTWARE IS PROVIDED "AS IS" ...`）。
- 上游单个文件自带的署名与许可注释原样保留，不因仓库整体 MIT 而改写：
  - `免杀与终端规避/AtomicRedTeam/atomics/T1218.010/src/AllTheThings.cs` 文件头标注 `Author: Casey Smith`、`License: BSD 3-Clause`。
  - `EDR对抗与终端监控/AtomicRedTeam/atomics/T1014/src/Linux/T1014.c` 含 `MODULE_LICENSE("GPL")`，源自 Linux Kernel Module Programming Guide 示例（文件头注释指向 `linux.die.net/lkmpg/x121.html`）。
  - 其余 `src/` 文件保留作者注释、参考链接；未发现单独许可声明时按上游仓库 MIT 处理。
- 上游 T1218.008 `src/odbcconf net.*/packages/` 下第三方 NuGet 包与随附 DLL 未复制，本项目不分发该第三方包。

## 选定与排除范围

| 主题 | 选定技术目录（`AtomicRedTeam/atomics/` 下） | 文件数 | 字节数 | 测试数 |
| --- | --- | --- | --- | --- |
| 免杀与终端规避 | T1027、T1027.001、T1027.002、T1027.004、T1027.006、T1027.007、T1027.009、T1027.013、T1027.017、T1027.018、T1140、T1218、T1218.001、T1218.002、T1218.003、T1218.004、T1218.005、T1218.007、T1218.008、T1218.009、T1218.010、T1218.011、T1218.013、T1497.001、T1497.003、T1622 | 103 | 562,680 | 165 |
| EDR 对抗与终端监控 | T1014、T1070、T1070.003、T1070.004、T1070.005、T1070.006、T1070.008、T1112、T1564、T1564.001、T1564.002、T1564.003、T1564.004、T1564.012 | 34 | 360,672 | 171 |
| 内存驻留与进程执行 | T1055、T1055.001、T1055.002、T1055.003、T1055.004、T1055.009、T1055.011、T1055.012、T1055.015、T1106、T1620 | 81 | 789,366 | 40 |

- 合计 51 个技术目录、218 个文件、1,712,718 字节；单文件最大 110,651 字节（`T1055.011/src/ntlib/ntddk.h`），均小于 5 MB。
- 保留的扩展名与文件：每个技术目录内的 `.yaml`、`.md`；`src/` 下的 `.c`、`.cc`、`.cpp`、`.h`、`.hpp`、`.cs`、`.go`、`.ps1`、`.psm1`、`.bat`、`.cmd`、`.sh`、`.py`、`.rb`、`.pl`、`.vbs`、`.js`、`.txt`、`.inf`、`.sct`、`.hta`、`.html`、`.xml`、`.xoml`、`.rsp`、`.csproj`、`.sln`、`.config`、`.targets`、`.hhp` 与 `Makefile`；另含仓库根 `LICENSE.txt`、`README.md`（每个主题各一份）。
- 排除的二进制与大型文件：`bin/` 及 `src/` 下的 `.exe`、`.dll`、`.msi`、`.cab`、`.zip`、`.nupkg`、`.lib`、`.pdb`、`.chm`、`.cpl`、`.xlsm`、`.docx`、`.raw`、`.ddnsi`、`.bin`、`.gitkeep` 等；`src/` 中名为 `packages`、`bin`、`obj`、`coreclr` 的目录整体跳过；`T1218.008/src/odbcconf net.*/packages/` 第三方包未保存。YAML 中仍保留这些文件在 `PathToAtomicsFolder` 或远程 URL 的引用，因此依赖二进制的测试在本归档内不能直接运行。
- 未选取的技术：`T1562`（Impair Defenses）与 `T1211`（Exploitation for Defense Evasion）在该提交的 `atomics/` 中不存在目录；`T1564.006`（Run Virtual Instance，依赖约 78 MB 的 VirtualBox MSI 与 cab）与 `T1564.008`（Email Hiding Rules，邮件系统场景）未纳入。缺失情况已在 [EDR 对抗与终端监控 README](../../../红队与对抗/EDR对抗与终端监控/README.md) 记录。

## 校验值

逐文件 SHA-256 以 `sha256sum` 格式保存在各主题根目录，路径相对该主题目录：

- [免杀与终端规避/校验清单.sha256](../../../红队与对抗/免杀与终端规避/校验清单.sha256)
- [EDR 对抗与终端监控/校验清单.sha256](../../../红队与对抗/EDR对抗与终端监控/校验清单.sha256)
- [内存驻留与进程执行/校验清单.sha256](../../../红队与对抗/内存驻留与进程执行/校验清单.sha256)

校验清单只覆盖上游原文与许可文件，不包含本库补写的 README 与中文注释。

## 未执行声明与内容检查

- 本次工作只做获取、复制、哈希计算、YAML 语法解析和静态文字整理；未运行 Atomic Red Team 的 YAML、PowerShell、bash、cmd、C/C#/Go 源码或任何二进制，也未编译注入器或访问测试中的远程下载地址。
- 用 `工具/kb_repo_check.py` 的凭据形态规则（GitHub/OpenAI/AWS 令牌与私钥头）扫描全部 218 个文件，命中 0。文件中未发现可用令牌、私钥或个人数据。
- 上游测试 YAML 为隔离演练预置了临时账号口令字面值，按原文保留并在主题注释中说明，不是真实环境凭据：
  - `T1070.003.yaml` 的 `testuser1` 口令 `pwd101!`，用于本机 `sshd` 回环登录测试，清理命令删除该账号。
  - `T1564.002.yaml` 的 `AtomicOperator` 口令 `At0micRedTeam!`，清理命令删除该账号。
  - `T1027.013.yaml` 的口令压缩包参数默认 `infected`；同文件 Base64/加密串解码后为公开的 EICAR 反病毒测试字符串。
- 上游 `T1218.004/src/InstallUtilTestHarness.ps1`、`T1055.012/src/Start-Hollow.ps1` 等脚本会调用 `Add-Type` 现场编译并执行代码；这些文件仅作为原文保存。

## 验证结果

| 检查 | 方法 | 结果 |
| --- | --- | --- |
| YAML 可解析 | 系统 Python 3.12 的 PyYAML 6.0.3 `safe_load` 读取 51 个 `*.yaml`，断言顶层含 `attack_technique` 与 `atomic_tests` 列表 | 51/51 通过，共解析出 376 个测试条目 |
| 文本编码 | 逐文件按 UTF-8（含 BOM）解码 | 218/218 通过，无非 UTF-8 原文 |
| 文件大小 | 统计各主题归档文件字节数 | 最大 110,651 字节，全部低于 5 MB |
| 哈希一致性 | `sha256sum -c 校验清单.sha256` 在各主题目录执行 | 全部 OK（详见 `work/redteam/atomic-evasion/handoff.md`） |
| 凭据形态 | `kb_repo_check.has_credentials` 扫描归档正文 | 0 命中 |
| 中文文档链接 | Python 逐个解析本库补写 Markdown 的相对链接并检查目标存在 | 见交接报告 |

## 主题入口

- [免杀与终端规避 README](../../../红队与对抗/免杀与终端规避/README.md)
- [EDR 对抗与终端监控 README](../../../红队与对抗/EDR对抗与终端监控/README.md)
- [内存驻留与进程执行 README](../../../红队与对抗/内存驻留与进程执行/README.md)
- [红队与对抗总览](../../../红队与对抗/README.md)

本说明、主题 README 与中文注释由本库补写；上游原文按 `AtomicRedTeam/` 相对路径原样保存，未做改写。
