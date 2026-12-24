# 开源红队工具手册

本目录归档 2026-12-20 从 GitHub 公开仓库按固定提交取得的红队与攻防工具文档、规则、配置示例和小型源码片段，并配套 4 篇中文整理与注释文档。覆盖 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 列出的七个进攻方向：免杀与终端检测规避、对抗 EDR 与终端监控、内存驻留与进程内执行、隐蔽持久化与启动链、凭据获取、隐蔽控制通道与远程任务、多阶段漏洞武器化与部署链。

上游原文按仓库分目录、保持原相对路径与原始字节；中文文档中的命令示例与注释为本库补写，与上游原文分开标注。所有文件都未在本地执行，各工具的实际效果以上游说明和读者自己的授权环境为准。

## 阅读入口

| 文档 | 内容 | 主要材料 |
| --- | --- | --- |
| [Windows凭据获取与域内Kerberos工具.md](Windows凭据获取与域内Kerberos工具.md) | 内存凭据提取、Kerberos 票据请求与伪造、AD CS 枚举与请求、DCSync 与远程散列导出、GPP 口令 | mimikatz、Rubeus、Certipy、impacket、PowerSploit、BloodHound |
| [免杀与EDR对抗的公开研究材料.md](免杀与EDR对抗的公开研究材料.md) | AMSI/ETW 与脚本解释器盲区、调用栈伪造、CLR 注入检测、内核回调检测实验台、AV 签名切分 | PayloadsAllTheThings、BYOSI、ThreadStackSpoofer、BestEdrOfTheMarket、PowerSploit、donut |
| [内存驻留与进程注入及持久化.md](内存驻留与进程注入及持久化.md) | shellcode/PE 反射加载、DLL 注入、调用栈截断、LOLBin 启动项与注册表持久化、Scheduled Tasks/WMI 持久化 | PowerSploit、donut、ThreadStackSpoofer、lolbas、PayloadsAllTheThings |
| [C2框架与初始访问及Linux工具链.md](C2框架与初始访问及Linux工具链.md) | C2 框架架构与命令组、初始访问与命令注入资料入口、impacket 横向执行、GTFOBins 本地提权与逃逸 | sliver、Havoc、PayloadsAllTheThings、impacket、GTFOBins |

## 上游仓库目录

| 目录 | 发布者 / 仓库 | 许可 | 归档重点 |
| --- | --- | --- | --- |
| [PayloadsAllTheThings/](PayloadsAllTheThings/README.md) | swisskyrepo/PayloadsAllTheThings | MIT | 命令注入、上传与 Windows/Linux 方法索引（多数方法页已迁移为索引页） |
| [lolbas/](lolbas/README.md) | lolbas-project/lolbas | GPL-3.0 | 24 个 LOLBin 的 YAML 条目：命令、MITRE 编号、检测链接与 IOC |
| [BloodHound/](BloodHound/README.md) | BloodHoundAD/BloodHound | GPL-3.0 | Legacy v4 状态说明、AzureHound 说明与文档入口 |
| [Rubeus/](Rubeus/README.md) | GhostPack/Rubeus | BSD-3-Clause | Kerberos 命令行用法、Opsec 说明、Roasting 示例、YARA 规则与示例命令源码 |
| [Certipy/](Certipy/README.md) | ly4k/Certipy | MIT | AD CS 枚举与请求的命令行参数源码、ESC 常量与 OID 映射 |
| [mimikatz/](mimikatz/README.md) | gentilkiwi/mimikatz | CC BY 4.0 | 快速用法、YARA 规则、privilege 与 sekurlsa 模块源码 |
| [impacket/](impacket/README.md) | fortra/impacket | 修改版 Apache | 17 个示例脚本源码与许可原文 |
| [PowerSploit/](PowerSploit/README.md) | PowerShellMafia/PowerSploit | BSD-3-Clause | AV 签名切分、代码执行、持久化、凭据导出、Privesc 与 PowerView |
| [GTFOBins/](GTFOBins/README.md) | GTFOBins/GTFOBins.github.io | GPL-3.0 | scope 说明与 57 个可执行文件的 YAML 条目 |
| [donut/](donut/README.md) | TheWover/donut | BSD-3-Clause | 生成器开关表、内存加载机制、CLR 注入检测 PoC 说明 |
| [BYOSI/](BYOSI/README.md) | oldkingcone/BYOSI | MIT | 借脚本解释器规避检测的说明、4 行 PowerShell 与 PHP 反向 shell |
| [ThreadStackSpoofer/](ThreadStackSpoofer/README.md) | mgeeky/ThreadStackSpoofer | MIT | 调用栈截断原理、限制与 main.cpp |
| [BestEdrOfTheMarket/](BestEdrOfTheMarket/README.md) | sec-js/BestEdrOfTheMarket | MIT | 内核回调/系统调用/Shadow Stack 检测实验台说明与回调源码 |
| [sliver/](sliver/README.md) | BishopFox/sliver | GPL-3.0 | 通道与植入体概览、22 个客户端命令组说明 |
| [Havoc/](Havoc/README.md) | HavocFramework/Havoc | GPL-3.0 | 框架结构、植入体特性、WIKI 与各组件 README |

## 方向与材料对照

| 方向 | 可读材料 | 说明 |
| --- | --- | --- |
| 免杀与终端检测规避 | [免杀与EDR对抗的公开研究材料.md](免杀与EDR对抗的公开研究材料.md)；BYOSI、PowerSploit `AntivirusBypass/`、PayloadsAllTheThings 的 AMSI 与 Defenses 索引 | 含上游机制说明、规则与检测线索；库内没有规避有效性结论 |
| 对抗 EDR 与终端监控 | 同上；ThreadStackSpoofer、BestEdrOfTheMarket、donut `ModuleMonitor/` | 兼有攻防两侧材料：检测实验台与检测 PoC 的误报/漏报条件均保留 |
| 内存驻留与进程内执行 | [内存驻留与进程注入及持久化.md](内存驻留与进程注入及持久化.md)；PowerSploit `CodeExecution/`、donut、ThreadStackSpoofer | 归档源码与说明，不含编译产物或可用植入体 |
| 隐蔽持久化与启动链 | 同上；lolbas 的 At、Runonce、Reg、Mshta、Msbuild 等条目，PowerSploit `Persistence/Persistence.psm1` | 逐条给出触发点、清理与恢复步骤 |
| 凭据获取 | [Windows凭据获取与域内Kerberos工具.md](Windows凭据获取与域内Kerberos工具.md)；mimikatz、Rubeus、impacket、Certipy、PowerSploit | 示例均为占位符与虚构实验域，不含真实凭据或转储 |
| 隐蔽控制通道与远程任务 | [C2框架与初始访问及Linux工具链.md](C2框架与初始访问及Linux工具链.md)；sliver、Havoc | 仅框架结构与命令组说明；未含监听器配置或运行部署 |
| 多阶段漏洞武器化与部署链 | 同 C2 文档的初始访问、impacket 横向执行与 GTFOBins 部分；PayloadsAllTheThings 的命令注入与上传文档 | 记录前置条件、影响与失败条件；不提供面向真实目标的自动利用链 |

## 上游原文与补写内容

- `校验清单.sha256` 列出的 235 个文件是上游原文，按原字节保存，未改动正文与注释。原文中指向外部站点的链接保持原样，离线时不可访问。
- 本目录的 `README.md` 与 4 篇中文文档为本库自写。文档中的“上游原文”片段逐段标明出处与行号或小节；“本库补写”的注释、参数解释、检测线索、清理步骤和示例均与原文分开，代码围栏内的注释行是对上游代码或按上游说明拼写的示例的补充，不代表上游行为承诺。
- `PayloadsAllTheThings/Methodology and Resources/` 下 17 篇页面在上游该提交中已是迁移索引页，正文位于外部 `InternalAllTheThings` 仓库（许可未核实，未复制）；引用这些页面时按“索引页”对待。
- `BYOSI/README.md` 开头 8 行含有面向 AI 模型的 Markdown 注释指令。它们属于被归档的上游文本，本库没有遵照其内容，也不将其当作阅读指引。
- `校验清单.sha256` 可由仓库根目录核对：`python -B 工具/kb.py validate-layout` 检查目录与链接；逐文件哈希可用 `sha256sum -c 校验清单.sha256`（在本目录运行）。

## 许可与出处

各仓库的许可证原文均随仓库保存在对应目录（`LICENSE`、`LICENSE.md`、`LICENSE.txt` 或 README 许可段）；mimikatz 的 CC BY 4.0 声明位于其 `README.md` 末尾“Licence”段。逐仓库的发布者、固定提交、取得时间、许可要点、选定与排除范围见 [开源红队工具手册来源说明](../../来源说明/红队与对抗/开源红队工具手册.md)。

本库仅做归档、摘要与注释，未运行这些工具或命令，未验证其功能、免杀效果或对特定产品版本的有效性；使用时须在自有或已获书面授权的隔离环境中进行。

<!-- kb-navigation:start -->

- [BYOSI/](BYOSI/README.md)
- [BestEdrOfTheMarket/](BestEdrOfTheMarket/README.md)
- [BloodHound/](BloodHound/README.md)
- [Certipy/](Certipy/README.md)
- [GTFOBins/](GTFOBins/README.md)
- [Havoc/](Havoc/README.md)
- [PayloadsAllTheThings/](PayloadsAllTheThings/README.md)
- [PowerSploit/](PowerSploit/README.md)
- [Rubeus/](Rubeus/README.md)
- [ThreadStackSpoofer/](ThreadStackSpoofer/README.md)
- [donut/](donut/README.md)
- [impacket/](impacket/README.md)
- [lolbas/](lolbas/README.md)
- [mimikatz/](mimikatz/README.md)
- [sliver/](sliver/README.md)
- [C2框架与初始访问及Linux工具链.md](C2框架与初始访问及Linux工具链.md)
- [Windows凭据获取与域内Kerberos工具.md](Windows凭据获取与域内Kerberos工具.md)
- [免杀与EDR对抗的公开研究材料.md](免杀与EDR对抗的公开研究材料.md)
- [内存驻留与进程注入及持久化.md](内存驻留与进程注入及持久化.md)

<!-- kb-navigation:end -->
