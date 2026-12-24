# 进程注入家族（A6 专题：源码拆解）

进程注入是“把代码放进另一个进程（或在本进程内装入一个完整映像）执行”的一整族技术：从最朴素的 `CreateRemoteThread`、APC、线程劫持，到反射加载、sRDI、手动映射、Process Hollowing、Process Doppelgänging / Transacted Hollowing、Process Ghosting、Herpaderping，再到 CLR 注入与 BOF（COFFLoader）。本专题不做动手复现，只做**静态源码学习归档**：把 8 个上游仓库的原文按固定提交复制进 [上游原文/](上游原文/README.md)，再以中文机制拆解、逐段注释的代码阅读和检测映射形成一篇可查、可核对的资料。

本专题只用于防御研究与检测规则设计；不提供可直接运行的注入工具、不包含任何执行步骤。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：全家族调用链、关键 API、内存布局、权限前提、平台/版本差异、失败条件与常见误解，附 8 个上游仓库的关键实现对照与真实行号引用 |
| [检测映射.md](检测映射.md) | 观测点（线程创建/APC/跨进程内存/线程上下文/模块加载）、ETW-TI、Sysmon、Windows 日志、Sigma/YARA/Suricata 方向、盲区与验证方法 |
| [拆解注释/](拆解注释/) | 6 篇逐段注释：sRDI、ReflectiveDLLInjection、donut、COFFLoader、ProcessInjection、幽灵化 hollowing 家族 |
| [上游原文/README.md](上游原文/README.md) | 8 个上游仓库的 URL、固定提交、许可、归档范围与文件数 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 上游原文全部文件的 SHA-256 清单（含 上游原文/README.md） |

## 阅读顺序

1. [机制与源码拆解.md](机制与源码拆解.md) 第 1 节“总览地图”，先建立家族命名与彼此关系的整体印象。
2. [机制与源码拆解.md](机制与源码拆解.md) 第 2–3 节：用户态线程/内存操作类（CreateRemoteThread、DLL 注入、APC、Early Bird、线程劫持、PPID 伪造）与映像替换类（Hollowing、Doppelgänging、Transacted Hollowing、Ghosting、Herpaderping）。
3. [机制与源码拆解.md](机制与源码拆解.md) 第 4–5 节：反射加载、sRDI、donut/CLR、COFFLoader/BOF。
4. 对照 [拆解注释/](拆解注释/) 中对应篇目读关键代码（每篇标注了上游文件相对路径与行号）。
5. 读 [检测映射.md](检测映射.md)，再跳到库内检测目录找规则本体。
6. 需要核对原文时看 [上游原文/README.md](上游原文/README.md)，并用 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验。

## 证据状态

- **原文**：8 个上游仓库按固定提交复制，保留各自 LICENSE；所有文件经 SHA-256 清单覆盖并复验通过（清单见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)，生成方式见 [上游原文/README.md](上游原文/README.md)）。取得日期 2026-12-21。
- **拆解**：所有 API 名、结构体字段、分支逻辑与行号都来自上述原文的静态阅读；行号以本库 `上游原文/` 内的文件为准（上游提交固定后行号可复现）。
- **未验证项**：未编译、未运行任何上游代码，未在真实或虚拟环境执行注入；检测映射中的事件/字段名来自公开文档与常见遥测语义，未做实验验证（验证方法见 [检测映射.md](检测映射.md) 第 6 节）。
- **缺口**：donut 的 `inmem_pe.c`、`inmem_script.c`、`bypass.c`、`http_client.c`、`peb.c`、`getpc.c` 等 loader 实现未归档（`donut/loader/loader.c:381-389` 会 `#include` 它们），因此 donut 的 RunPE/脚本/绕过内部细节只按调用点描述；详见 [来源说明](../../../参考资料/来源说明/红队与对抗/进程注入家族.md) 第五节。

## 上游原文表

| 上游 | 固定提交 | 许可 | 归档范围 |
| --- | --- | --- | --- |
| [trustedsec/COFFLoader](https://github.com/trustedsec/COFFLoader) | `main` @ `edfa7639a137bee639e535732a1aa67cc2b33549` | BSD 风格（`LICENSE.txt`，TrustedSec 2020） | `COFFLoader/`：`COFFLoader.c/.h`、`beacon.h`、`beacon_compatibility.c/.h`、`beacon_generate.py`、`Makefile`、`README.md`、`test.c` 等 10 文件 |
| [TheWover/donut](https://github.com/TheWover/donut) | `master` @ `47758d787209dd1744f58c140102ac91b649df16` | BSD-3-Clause（`LICENSE`，2019 TheWover、Odzhan） | `donut/`：`include/donut.h`、`loader/clr.h`、`loader/inmem_dotnet.c`、`loader/loader.c`、`loader/loader.h`、`LICENSE` 等 6 文件 |
| [hasherezade/herpaderping](https://github.com/hasherezade/herpaderping) | `main` @ `3d4c5ffc6b8cf9977705d2d81bd1f4cf6e493709` | MIT（`LICENSE`，Johnny Shaw 2020） | `herpaderping/`：`source/ProcessHerpaderping/{herpaderp.cpp/.hpp, main.cpp, utils.cpp/.hpp, pch.hpp}`、`README.md`、`res/DivingDeeper.md` 等 9 文件 |
| [3xpl01tc0d3r/ProcessInjection](https://github.com/3xpl01tc0d3r/ProcessInjection) | `master` @ `2fec1c56b0a956b17c81f9b5f2fb12664ea6bf9d` | GPL-3.0（`LICENSE`） | `ProcessInjection/`：`ProcessInjection/Native/*.cs`、`PInvoke/Win32API.cs`、`PInvoke/Injection/{APCQueue,CreateRemoteThread,DLLInjection,KernelCallBackTable,PPIDSpoofing,ProcessHollowing}.cs`、`README.md` 等 12 文件 |
| [hasherezade/process_ghosting](https://github.com/hasherezade/process_ghosting) | `master` @ `1b2c607902d0c98380469741f9d34b9001e7bea1` | MIT（`LICENSE`，hasherezade 2021-2022） | `process_ghosting/`：`main.cpp`、`process_env.cpp/.h`、`pe_hdrs_helper.cpp/.h`、`ntdll_undoc.cpp/.h`、`util.cpp/.h`、`CMakeLists.txt`、`README.md` 等 14 文件 |
| [stephenfewer/ReflectiveDLLInjection](https://github.com/stephenfewer/ReflectiveDLLInjection) | `master` @ `178ba2a6a9feee0a9d9757dcaa65168ced588c12` | BSD 风格（`LICENSE.txt`，2011 Stephen Fewer / Harmony Security） | `ReflectiveDLLInjection/`：`dll/src/{ReflectiveLoader.c/.h, ReflectiveDll.c, ReflectiveDLLInjection.h}`、`inject/src/{Inject.c, LoadLibraryR.c/.h, GetProcAddressR.c/.h, ...}`、`Readme.md` 等 12 文件 |
| [monoxgas/sRDI](https://github.com/monoxgas/sRDI) | `master` @ `9fdd5c44383039519accd1e6bac4acd5a046a92c` | 组合许可（`LICENSE`，含 PIC_BindShell / Matthew Graeber 声明等） | `sRDI/`：`ShellcodeRDI/ShellcodeRDI.c`、`ShellcodeRDI/GetProcAddressWithHash.h`、`ShellcodeRDI/function_link_order.txt`、`Python/ShellcodeRDI.py`、`Python/ConvertToShellcode.py`、`README.md`、`LICENSE` 等 7 文件 |
| [hasherezade/transacted_hollowing](https://github.com/hasherezade/transacted_hollowing) | `main` @ `d180e247c9870787979ea7104beb97cfd568e051` | MIT（`LICENSE`，hasherezade 2021） | `transacted_hollowing/`：`main.cpp`、`hollowing_parts.cpp/.h`、`transacted_file.cpp/.h`、`delete_pending_file.cpp/.h`、`pe_hdrs_helper.cpp/.h`、`util.cpp/.h`、`CMakeLists.txt`、`README.md` 等 16 文件 |

## 相邻目录

- 上级：[内存与执行环境](../README.md)
- 同批/相邻专题：[内存取证与痕迹](../内存取证与痕迹/README.md)、[托管代码执行](../托管代码执行/README.md)、[无文件执行与脚本引擎](../无文件执行与脚本引擎/README.md)、[PE格式与加载器](../PE格式与加载器/README.md)
- 终端侧：[终端检测机制深挖](../../终端检测机制深挖/README.md)（[用户态钩子与解除](../../终端检测机制深挖/用户态钩子与解除/README.md)、[直接与间接系统调用](../../终端检测机制深挖/直接与间接系统调用/README.md)）
- 检测规则：[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../检测响应/Windows日志分析/README.md)、[Suricata 流量检测](../../../检测响应/Suricata流量检测/README.md)

## 来源与许可

- 8 个上游仓库的 URL、固定提交、许可与归档范围见上表与 [上游原文/README.md](上游原文/README.md)；每个仓库的原始 LICENSE 文件保留在各自目录下。
- 许可提示：`3xpl01tc0d3r/ProcessInjection` 为 **GPL-3.0**，与其它仓库的 BSD/MIT 不同；`sRDI` 为组合许可（多段声明合并在一个 `LICENSE` 中）。再分发或复用代码前请核对各目录 LICENSE 原文。本库仅做静态学习归档。
- 来源登记、取得方式、SHA-256 校验与缺口见 [知识库/参考资料/来源说明/红队与对抗/进程注入家族.md](../../../参考资料/来源说明/红队与对抗/进程注入家族.md)。
- 取得日期：2026-12-21。

## 使用边界

- 本专题内容仅用于**防御性安全研究、检测规则设计与教学**；不构成对任何系统的攻击指引。
- 未编译、未运行上游代码；未在任何环境执行注入或载荷。文中“失败条件/易错点”来自源码静态阅读，不代表已在实机验证。
- 请勿在未授权的系统上使用上游原文中的任何工具；`上游原文/` 中的代码是历史公开研究仓库的原文副本，按其各自许可使用。
- 检测映射中的规则方向为思路，不保证覆盖全部变种或在你的环境中无误报；部署前需按 [检测映射.md](检测映射.md) 第 6 节做受控验证。

## 出处

- 上游仓库与固定提交（全部 8 个）：见上表与 [上游原文/README.md](上游原文/README.md)，取得日期 2026-12-21；版本以固定提交 SHA 为准，许可以上游 LICENSE 原文为准。
- 本专题中文文字（机制拆解、逐段注释、检测映射）为本库原创整理，引用上游代码处均标注了上游文件相对路径与行号。
- 来源说明文件：[知识库/参考资料/来源说明/红队与对抗/进程注入家族.md](../../../参考资料/来源说明/红队与对抗/进程注入家族.md)。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
