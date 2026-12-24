# 拆解注释：目录

本目录收录「调用栈欺骗」专题的逐段注释文档，每篇对应上游原文的一处源码，行号以归档副本为准。全部为静态阅读整理，未编译、未运行。

| 文档 | 原文件（相对 上游原文/） | 上游 commit | 覆盖行范围 | 说明 |
| --- | --- | --- | --- | --- |
| [SilentMoonwalk-DesyncSpoofer.asm注释.md](SilentMoonwalk-DesyncSpoofer.asm注释.md) | `SilentMoonwalk/SilentMoonwalk/include/asm/DesyncSpoofer.asm` | `c9ad49f9d0a0e84c6345a991b82e011b03f6f8a6` | 20–233 | `SPOOFER` 结构、`spoof_call`、`restore`、`parameter_handler` 与 8 个参数处理分支 |
| [SilentMoonwalk-SyntheticSpoofer.asm注释.md](SilentMoonwalk-SyntheticSpoofer.asm注释.md) | `SilentMoonwalk/SilentMoonwalk/include/asm/SyntheticSpoofer.asm` | `c9ad49f9d0a0e84c6345a991b82e011b03f6f8a6` | 63–294 | `spoof_call_synthetic`、`restore_synthetic`、`parameter_handler_synthetic` |
| [SilentMoonwalk-帧解析与路径选择注释.md](SilentMoonwalk-帧解析与路径选择注释.md) | `SilentMoonwalk/SilentMoonwalk/SilentMoonwalk.cpp` | `c9ad49f9d0a0e84c6345a991b82e011b03f6f8a6` | 11–207、211–348、359–585、587–786、788–983、1095–1124 | `main` 流程、`FindProlog`/`FindPushRbp`/`FindGadget`、三个 `GetStackFrameSize*` 解析器、运行时函数表查找 |
| [SilentMoonwalk-AddressHunter.h注释.md](SilentMoonwalk-AddressHunter.h注释.md) | `SilentMoonwalk/SilentMoonwalk/include/AddressHunter.h` | `c9ad49f9d0a0e84c6345a991b82e011b03f6f8a6` | 1–356 | PEB 遍历、模块哈希、导出表符号查找、`.pdata` 目录定位 |
| [VulcanRaven-合成调用栈注释.md](VulcanRaven-合成调用栈注释.md) | `CallStackSpoofer/VulcanRaven/VulcanRaven.cpp` | `8d8d9ab7501090c9aec6243610b09c88082d1889` | 16–17、69–101、95–205、211–278、286–427、434–590、684–749、751–898 | `StackFrame` 结构、三套模板栈、`UNWIND_INFO` 解析、`InitialiseFakeThreadState` 与线程上下文设置 |

相关：机制总述见 [../机制与源码拆解.md](../机制与源码拆解.md)，检测侧见 [../检测映射.md](../检测映射.md)，上游来源与许可见 [../上游原文/README.md](../上游原文/README.md)。行号均对应各自文档开头列出的 commit 与归档文件。

<!-- kb-navigation:start -->

- [SilentMoonwalk-AddressHunter.h注释.md](SilentMoonwalk-AddressHunter.h注释.md)
- [SilentMoonwalk-DesyncSpoofer.asm注释.md](SilentMoonwalk-DesyncSpoofer.asm注释.md)
- [SilentMoonwalk-SyntheticSpoofer.asm注释.md](SilentMoonwalk-SyntheticSpoofer.asm注释.md)
- [SilentMoonwalk-帧解析与路径选择注释.md](SilentMoonwalk-帧解析与路径选择注释.md)
- [VulcanRaven-合成调用栈注释.md](VulcanRaven-合成调用栈注释.md)

<!-- kb-navigation:end -->
