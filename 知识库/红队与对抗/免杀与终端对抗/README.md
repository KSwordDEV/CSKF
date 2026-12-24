# 免杀与终端对抗

本目录为 RED-HANDOFF 扩展研究方向「免杀与终端对抗深化」等专题的入口与分组索引。各专题说明用于整理机制、核对条件、观测字段与授权环境验证步骤；未归档上游原文的页面，证据状态为文档核对。

<!-- red-candidate-topics:start -->

## 扩展研究方向专题（2026-12-24）

以下专题来自 [RED-HANDOFF.md](../../../RED-HANDOFF.md) 的扩展研究候选方向，已交付为独立说明；证据状态为文档核对。

- [系统调用与钩子对抗](系统调用与钩子/README.md)：直接/间接 syscall、SysWhispers 变体、unhooking/remap、Halo's Gate/RecycledGate 与系统版本差异。
- [调用栈与线程上下文](调用栈与线程上下文/README.md)：stack spoofing、callstack/返回地址、Fiber/线程池、APC/early bird 与等待链的观测点。
- [AMSI、ETW 与脚本日志深化](AMSI_ETW深化/README.md)：AMSI provider/内存补丁、ETW provider/TI、PowerShell 脚本块日志/CLM、.NET 事件与遥测缺口。
- [高级进程注入](高级进程注入/README.md)：APC、线程池、回调、NtCreateThreadEx、进程/模块镂空、Process Ghosting/Herpaderping/Doppelganging。
- [BOF、反射加载与 .NET](BOF与托管代码/README.md)：CS BOF/COFF loader、反射 DLL/sRDI、Assembly.Load/CLR Profiling/AppDomain/JIT hook。
- [Shellcode 与语言加载器](Shellcode加载器/README.md)：Go/Rust/Nim/Zig/C++ loader、Donut/sRDI/PE→shellcode、分阶段加载、编码与体积特征。
- [PE、签名与信任](PE与签名信任/README.md)：加壳、导入表/资源/时间戳、合法签名滥用、自签/吊销、LOLBAS、DLL 侧加载与路径差异。
- [内存与睡眠混淆](内存与睡眠混淆/README.md)：加密休眠、SleepMask、堆/栈加密、内存隐藏与扫描观测点。
- [端点产品对抗](端点产品对抗/README.md)：Defender/ASR/云保护/提交频率、EDR 用户态/内核态 hook、驱动回调、BYOVD 与内核边界。
- [检测矩阵与评估](免杀评估矩阵/README.md)：引擎/系统/架构/版本矩阵、快照隔离、样本哈希、误报/漏报/云查杀延迟与规则映射。

<!-- red-candidate-topics:end -->
