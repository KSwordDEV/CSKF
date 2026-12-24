# 调用栈欺骗

本专题静态研究「调用栈欺骗」（call stack spoofing）：Windows x64 上调用栈回溯依赖什么（PE `.pdata`、`UNWIND_INFO`、`RtlVirtualUnwind` / `RtlLookupFunctionEntry` / `StackWalk64`），伪造一帧栈的两条思路——在原线程栈上“脱同步”构造返回地址链（SilentMoonwalk 的 Desync），以及在新线程栈上预先合成一条完整的模板调用栈（VulcanRaven / CallStackSpoofer，SilentMoonwalk 的 Synthetic 也可归入在现有栈上伪造起始帧）——以及参数摆放、失败条件与检测观测点。材料全部来自公开许可的上游源码与微软文档（逐项登记在 [上游原文/README.md](上游原文/README.md) 与 [来源说明](../../../参考资料/来源说明/红队与对抗/调用栈欺骗.md)），本库为逐段注释与机制整理，**未编译、未运行任何代码或载荷，未在实机验证任何检测规则**。

## 目录表

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文档（约 6,200 汉字）：问题定义、x64 栈回溯原理（`.pdata`、`UNWIND_INFO`、`RtlVirtualUnwind`、`StackWalk64`）、Synthetic/Desync 两种思路、SilentMoonwalk 的 `DesyncSpoofer.asm` / `SyntheticSpoofer.asm` / `SilentMoonwalk.cpp` 帧解析器 / `AddressHunter.h` 逐段中文注释、VulcanRaven 实现要点、参数欺骗、与 direct syscall / 睡眠混淆 / ETW-TI 的关系、失败条件（CFG/CET/StackWalk 校验/线程栈大小）、常见误解、版本差异、检测视角 |
| [拆解注释/README.md](拆解注释/README.md) | 拆解注释目录与对应表（原文件、commit、行范围） |
| [拆解注释/SilentMoonwalk-DesyncSpoofer.asm注释.md](拆解注释/SilentMoonwalk-DesyncSpoofer.asm注释.md) | `DesyncSpoofer.asm:20-233`：`SPOOFER` 结构、`spoof_call`、`restore`、`parameter_handler` |
| [拆解注释/SilentMoonwalk-SyntheticSpoofer.asm注释.md](拆解注释/SilentMoonwalk-SyntheticSpoofer.asm注释.md) | `SyntheticSpoofer.asm:63-294`：`spoof_call_synthetic`、`restore_synthetic`、`parameter_handler_synthetic` |
| [拆解注释/SilentMoonwalk-帧解析与路径选择注释.md](拆解注释/SilentMoonwalk-帧解析与路径选择注释.md) | `SilentMoonwalk.cpp`：`main` 流程、`FindProlog`/`FindPushRbp`/`FindGadget`、三个 `GetStackFrameSize*` 解析器、运行时函数表查找 |
| [拆解注释/SilentMoonwalk-AddressHunter.h注释.md](拆解注释/SilentMoonwalk-AddressHunter.h注释.md) | `AddressHunter.h:1-356`：PEB 遍历、模块哈希、导出表符号查找、`.pdata` 目录定位 |
| [拆解注释/VulcanRaven-合成调用栈注释.md](拆解注释/VulcanRaven-合成调用栈注释.md) | `VulcanRaven.cpp`：`StackFrame`、三套模板栈、`UNWIND_INFO` 解析、`InitialiseFakeThreadState`、线程上下文与 VEH |
| [检测映射.md](检测映射.md) | 观测层次总表、关键观测点与判据（ETW-TI、Sysmon、内存扫描、线程栈页属性、`.pdata` 校验、StackWalk 异常）、YARA/Sigma/Suricata 方向、盲区、静态验证方法、库内关联目录 |
| [上游原文/README.md](上游原文/README.md) | 上游仓库 URL/commit/许可/取得日期/选取范围、未复制仓库说明、与注释的对应表 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 25 个上游归档文件的 SHA-256 清单（相对 `上游原文/` 的路径） |

## 阅读顺序

1. [机制与源码拆解.md](机制与源码拆解.md) 第 1–3 节：栈回溯原理与两种思路的区分。
2. 第 4–6 节配合 [拆解注释/SilentMoonwalk-DesyncSpoofer.asm注释.md](拆解注释/SilentMoonwalk-DesyncSpoofer.asm注释.md)、[拆解注释/SilentMoonwalk-帧解析与路径选择注释.md](拆解注释/SilentMoonwalk-帧解析与路径选择注释.md)：看 Desync 的汇编布局与帧/gadget 选择逻辑。
3. [拆解注释/SilentMoonwalk-SyntheticSpoofer.asm注释.md](拆解注释/SilentMoonwalk-SyntheticSpoofer.asm注释.md) 与 [拆解注释/VulcanRaven-合成调用栈注释.md](拆解注释/VulcanRaven-合成调用栈注释.md)：对比两种“合成栈”。
4. [拆解注释/SilentMoonwalk-AddressHunter.h注释.md](拆解注释/SilentMoonwalk-AddressHunter.h注释.md)：看在不依赖导入表的情况下如何定位模块与 `.pdata`。
5. [机制与源码拆解.md](机制与源码拆解.md) 第 8–13 节：参数欺骗、组合关系、失败条件、误解与检测视角。
6. [检测映射.md](检测映射.md)：观测点、规则方向、盲区与静态验证方法。
7. 需要核对原文时打开 [上游原文/README.md](上游原文/README.md)，或在 `上游原文/` 下按 `SHA256SUMS.txt` 用 Python `hashlib` 复验。

## 证据状态

- **未执行 / 静态阅读**：所有结论来自阅读归档源码、微软文档与上游 README 的静态分析；未编译 `SilentMoonwalk` 或 `VulcanRaven`，未运行任何载荷，未在实机或目标系统验证任何观测点、规则或失败条件。
- 涉及 Windows 版本差异处（如 `KernelBaseAddressEnd` 的硬编码值、`FindProlog` 的跳过计数、`UWOP_*` 覆盖范围）均以“上游 README 注明测试于 Windows 10.0.19044.1706（21H2）”为限，未在其他版本核验。
- 文中“能/不能绕过某检测”的表述为源码语义层面的推理，不代表在特定 EDR 产品上实测成立。

## 来源与许可

- 官方文档：本专题归档了 `MicrosoftDocs/sdk-api`（`dbghelp` 的 StackWalk64 页与 `winnt` 的 6 个 Rtl 函数页，文档 CC BY 4.0、代码 MIT）与 `MicrosoftDocs/win32`（`pe-format.md` 的 `.pdata` 段、`ETW/stackwalk.md`，CC BY 4.0）的选定页面本地副本，commit 分别为 `656e9656bfaef34dd29cd7ee9e1146aec17e924c` 与 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`。
- 本专题归档的上游代码（详见 [上游原文/README.md](上游原文/README.md)）：

| 上游 | commit | 许可 | 选取范围 |
| --- | --- | --- | --- |
| [klezvirus/SilentMoonwalk](https://github.com/klezvirus/SilentMoonwalk) | `c9ad49f9d0a0e84c6345a991b82e011b03f6f8a6` | BSD-3-Clause | `LICENSE`、`README.md`、`SilentMoonwalk.cpp`、`include/` 5 个头文件、`include/asm/` 2 个 `.asm` |
| [WithSecureLabs/CallStackSpoofer](https://github.com/WithSecureLabs/CallStackSpoofer)（VulcanRaven） | `8d8d9ab7501090c9aec6243610b09c88082d1889` | Apache-2.0 | `LICENSE`、`README.md`、`VulcanRaven/VulcanRaven.cpp` |
| [MicrosoftDocs/sdk-api](https://github.com/MicrosoftDocs/sdk-api) | `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | 文档 CC BY 4.0、代码 MIT | `LICENSE`、`LICENSE-CODE`、7 个函数页 |
| [MicrosoftDocs/win32](https://github.com/MicrosoftDocs/win32) | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | CC BY 4.0 | `LICENSE`、`desktop-src/Debug/pe-format.md`、`desktop-src/ETW/stackwalk.md` |

- 仅登记、未复制：`eversinc33/Banshee`（commit `76194631f42d3d82c80f8dc128c5e20a2bc50ebf`，缓存中无栈欺骗相关文件），见 [来源说明](../../../参考资料/来源说明/红队与对抗/调用栈欺骗.md)。

## 使用边界

- 仅用于防御性学习、检测工程与规则编写；不提供可直接运行的载荷、编译产物或完整攻击链。文中代码片段与字节序列用于解释机制与检测特征。
- 尊重上游许可：引用 `SilentMoonwalk` 时按 BSD-3-Clause 保留版权与许可声明，引用 `CallStackSpoofer` 时按 Apache-2.0 保留声明，引用微软文档时按 CC BY 4.0 署名。
- 未在本目录存放任何二进制、可执行文件或编译产物；未修改任何上游文件。

## 相邻目录

- 上级：[终端检测机制深挖](../README.md)
- 官方文档：[终端检测机制官方文档](../../终端检测机制官方文档/README.md)
- 同批深挖专题：[直接与间接系统调用](../直接与间接系统调用/README.md)、[睡眠混淆与内存加密](../睡眠混淆与内存加密/README.md)、[用户态钩子与解除](../用户态钩子与解除/README.md)、[ETW架构与绕过](../ETW架构与绕过/README.md)
- 相关红队专题：[免杀与终端规避](../../免杀与终端规避/README.md)、[EDR对抗与终端监控](../../EDR对抗与终端监控/README.md)、[内存驻留与进程执行](../../内存驻留与进程执行/README.md)
- 检测目录：[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../检测响应/Windows日志分析/README.md)、[主机观测](../../../检测响应/主机观测/README.md)
- 来源登记：[调用栈欺骗（来源说明）](../../../参考资料/来源说明/红队与对抗/调用栈欺骗.md)

## 出处

- 上游版本：klezvirus/SilentMoonwalk `c9ad49f9d0a0e84c6345a991b82e011b03f6f8a6`；WithSecureLabs/CallStackSpoofer `8d8d9ab7501090c9aec6243610b09c88082d1889`；MicrosoftDocs/sdk-api `656e9656bfaef34dd29cd7ee9e1146aec17e924c`；MicrosoftDocs/win32 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`。均无发布标签，以 commit 固定。
- 取得日期：上游归档 2026-12-20；专题整理与来源登记 2026-12-21。
- 许可：见上表与 [上游原文/README.md](上游原文/README.md)。
- 适用条件：x64 Windows；具体偏移与帧选择逻辑以上游 README 注明的 Windows 10.0.19044.1706（21H2）为准，其他版本未核验。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
