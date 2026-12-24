# 直接与间接系统调用

本专题拆解 x64 Windows 上“不经过 ntdll 导出桩、或借 ntdll 的 `syscall` 指令执行”的系统调用方式：SSN 如何对应内核服务表、为何随 Windows 版本变化、SysWhispers2/3、FreshyCalls、Hell's Gate、Halo's Gate、Tartarus Gate、RecycledGate 各自怎样解析 SSN 与发起调用，以及它们的调用现场特征与检测映射。内容以静态阅读公开源码和文档为主，未在 Windows 上编译或运行任何桩与示例。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：x64 系统调用进入内核的路径与 SSDT/SSN 关系、ntdll 桩字节形态、版本漂移表、各解析算法拆解与失败场景、调用现场对照、参数校验与兼容行为、常见误解 |
| [拆解注释/SysWhispers2-SSN排序与WhisperMain注释.md](拆解注释/SysWhispers2-SSN排序与WhisperMain注释.md) | `base.c` 哈希、PEB 遍历、`Zw*` 收集排序、查号、随机 syscall 地址与 x64 std/rnd 桩的逐段注释 |
| [拆解注释/SysWhispers3-恢复方式与SC_Address注释.md](拆解注释/SysWhispers3-恢复方式与SC_Address注释.md) | 四种恢复方式、生成代码、`SC_Address` 邻居扫描、列表构建与 x86/WOW64 逻辑 |
| [拆解注释/FreshyCalls-桩与解析注释.md](拆解注释/FreshyCalls-桩与解析注释.md) | `manual`/`masked` 两个手写桩的逐字节注释、序号映射、`FindSyscallInstruction` 与回退逻辑 |
| [拆解注释/HellGate-Halo-Tartarus-RecycledGate算法对照.md](拆解注释/HellGate-Halo-Tartarus-RecycledGate算法对照.md) | 许可不明的四个实现的算法伪代码、行号对照与缺陷（不复制原文） |
| [检测映射.md](检测映射.md) | 观测层次、Sysmon/Windows 日志/ETW/AMSI 字段、调用栈判据、Sigma/YARA/Suricata 方向、盲区与隔离验证设计 |
| [上游原文/README.md](上游原文/README.md) | 归档来源、固定提交、许可、选取与排除范围、校验说明 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 23 个上游文件的 SHA-256，可用 `sha256sum -c` 核对 |

## 阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～3 节，建立 `syscall` 指令、`KiSystemCall64`、`KiServiceTable` 与 ntdll 桩的关系，以及 SSN 版本漂移的原因；
2. 读第 4 节与对应的 `拆解注释/`，按“静态版本表 → 地址排序 → 读桩 → 邻居推算 → 借用 ntdll `syscall` 指令”的顺序比较各实现的前提与失败条件；
3. 读第 5 节与 [检测映射.md](检测映射.md)，对照 RIP、`[rsp]`、调用点与 `eax` 四个量判断各类变体的可观测差异；
4. 需要复核源码时查 `上游原文/`，需要核对许可与未归档仓库时查 [来源说明](../../../参考资料/来源说明/红队与对抗/直接与间接系统调用.md)。

## 证据状态

- 全部内容为静态阅读、源码分析与 SHA-256 校验；未编译任一生成器、未加载或运行桩、shellcode、驱动或测试程序。
- 未开启 ETW-TI、未配置 Sysmon、未采集 InstrumentationCallback 或 EDR 告警；`检测映射.md` 中的事件 ID、字段和判据来自公开文档与源码推理，落地前需在目标 Windows 版本核对。
- 版本号示例取自 SysWhispers v1 的 `data/syscall_numbers.json`（覆盖到 Windows 10 21H1），不代表 Windows 11 的当前值。

## 来源与许可

- 归档并复制全文：SysWhispers（Apache-2.0）、SysWhispers2（Apache-2.0）、SysWhispers3（Apache-2.0）、FreshyCalls（MPL-2.0）。上游 `LICENSE`/`LICENSE.md` 均随文件保留。
- 仅登记来源、未复制：HellsGate、TartarusGate、RecycledGate、HookingNirvana（仓库无 `LICENSE`），j00ru/windows-syscalls（README 未声明许可）。
- 取得日期均为 2026-12-20，提交号见 [上游原文/README.md](上游原文/README.md) 与来源说明。

## 相邻目录

- 上级：[终端检测机制深挖](../README.md)
- 官方机制文档：[终端检测机制官方文档](../../终端检测机制官方文档/README.md)（AMSI 与 ETW）
- 同批与相邻专题：[免杀与终端规避](../../免杀与终端规避/README.md)、[EDR 对抗与终端监控](../../EDR对抗与终端监控/README.md)、[内存驻留与进程执行](../../内存驻留与进程执行/README.md)
- 检测规则：[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../检测响应/Windows日志分析/README.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
