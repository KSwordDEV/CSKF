# 睡眠混淆与内存加密

本专题拆解 Windows 恶意代码在休眠期间隐藏内存载荷的机制：可等待定时器、计时器队列、线程池计时器、`NtDelayExecution` 与可警告等待（alertable wait）如何把回调变成 APC；Cronos、AceLdr、Ekko、Foliage、DeathSleep、DeepSleep、Gargoyle（Win32 与 x64）如何在同一线程或新线程上完成“改页权限 → 加密或清空内存 → 休眠 → 解密 / 恢复页权限 → 恢复上下文”，各自留下什么痕迹；以及扫描器在加密窗口内能看到什么、看不到什么。源码依据为 [上游原文/](上游原文/README.md) 中 AceLdr、Cronos、Gargoyle 三个公开仓库的固定提交与微软 sdk-api / win32 文档摘页，Ekko、DeathSleep、DeepSleep、FOLIAGE 因克隆处无许可文件仅登记来源、在正文中描述机制。全文以静态阅读和源码分析为主，未编译或运行任何睡眠混淆、内存加密或 APC 链代码。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：等待/APC/定时器机制（alertable wait、`CreateWaitableTimerW`/`SetWaitableTimer`、`CreateTimerQueueTimer`、`CreateThreadpoolTimer`/`SetThreadpoolTimer`、`NtDelayExecution`、`NtContinue`）；睡眠混淆通用状态机；Cronos（可等待定时器 + QuadSleep ROP + `SystemFunction032`）；AceLdr（十步 APC 链 + 堆加密 + CFG + 栈伪装）；Ekko、Foliage、DeathSleep、DeepSleep 机制对照与横比表；Gargoyle Win32 / x64；内存加密与扫描盲区（加密窗口、各实现留下的碎片、平台与版本差异）；失败条件与常见误解；检测视角（内存扫描、页属性、线程栈、对象与句柄、ETW-TI 与内核回调）；与相邻专题关系 |
| [拆解注释/Cronos-CronosSleep逐段注释.md](拆解注释/Cronos-CronosSleep逐段注释.md) | `src/Cronos.c`、`src/asm/rop.asm`、`src/Utils.c`、`Cronos.yara` 的逐段注释：五个命名可等待定时器、`NtContinue` 上下文改写、QuadSleep 的 ROP 压栈、`findGadget` 与规则条件 |
| [拆解注释/AceLdr-delay与Sleep链逐段注释.md](拆解注释/AceLdr-delay与Sleep链逐段注释.md) | `src/hooks/delay.c`、`heap.c`、`hooks.h`、`src/util.c`、`src/asm/misc.asm`、`src/asm/spoof.asm` 的逐段注释：CFG 判定与 `SetProcessValidCallTargets`、13 个 `CONTEXT`、`NtQueueApcThread` 十步执行顺序、等待线程与被休眠线程的上下文替换、`RtlWalkHeap` 堆加密、`Sleep_Hook` 的时长阈值与两次堆加密 |
| [拆解注释/Gargoyle-Win32定时器APC与栈切换逐段注释.md](拆解注释/Gargoyle-Win32定时器APC与栈切换逐段注释.md) | `main.cpp`、`setup.nasm`、`gadget.nasm` 的逐段注释：`SetupConfiguration`/`StackTrampoline` 布局、PIC 分配与系统 DLL 中的 gadget 搜索、`CreateWaitableTimerW`/`SetWaitableTimer` 完成例程、栈切到工作区、`SleepEx(INFINITE, TRUE)` 两层帧、`VirtualProtectEx` 设为 `PAGE_READONLY` 后等待 |
| [拆解注释/Gargoyle-x64重入PIC逐段注释.md](拆解注释/Gargoyle-x64重入PIC逐段注释.md) | `GargoyleX64/main_x64.cpp`、`setup_x64.nasm`、`reentry_x64.nasm` 的逐段注释：`X64Configuration` 偏移约束、两个 PIC 的加载、`SetWaitableTimer` 的相对到期时间、`reentry_wait` 改为 `PAGE_READONLY` → `SleepEx` → 恢复 `PAGE_EXECUTE_READ`、APC 回调中只恢复页权限 |
| [拆解注释/微软文档-定时器与APC语义摘注.md](拆解注释/微软文档-定时器与APC语义摘注.md) | 对 `MicrosoftDocs-win32/desktop-src/Sync/` 与 `MicrosoftDocs-sdk-api/sdk-api-src/content/` 相关页面的摘录与注：alertable 函数列表、线程不在 alertable 状态时 APC 不执行、完成例程序列化、计时器队列 `WT_EXECUTEINTIMERTHREAD`、线程池计时器、`SleepEx`/`WaitForSingleObjectEx` 返回值、`QueueUserAPC`、`VirtualProtect`、`RtlVirtualUnwind` |
| [检测映射.md](检测映射.md) | 观测层次（内存扫描、页属性遥测、线程/栈、对象与句柄、ETW-TI、内核回调、Sysmon、安全日志、调用栈遥测、网络等）、日志与工具字段、判据、Sigma/YARA/Suricata 方向、盲区与隔离验证步骤、与库内检测目录的关系 |
| [上游原文/README.md](上游原文/README.md) | 归档的三个代码仓库与两个微软文档仓库、固定提交、许可、选取与排除范围、仅登记的四个仓库、与拆解注释的对应表、校验说明 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 54 条 SHA-256：53 个上游/文档文件与 `上游原文/README.md`，在 `上游原文/` 内用 `sha256sum -c SHA256SUMS.txt` 或 Python hashlib 核对 |

## 阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 0～2 节，弄清 alertable wait、可等待定时器、计时器队列、线程池计时器的回调投递路径，`NtContinue` 如何用一份 `CONTEXT` 恢复执行，以及睡眠混淆“加密 → 休眠 → 解密”的通用状态机；
2. 读第 3 节与 [拆解注释/Cronos-CronosSleep逐段注释.md](拆解注释/Cronos-CronosSleep逐段注释.md)，看可等待定时器完成例程 + QuadSleep ROP + `SystemFunction032` 的最小实现；
3. 读第 4 节与 [拆解注释/AceLdr-delay与Sleep链逐段注释.md](拆解注释/AceLdr-delay与Sleep链逐段注释.md)，看 `NtQueueApcThread` 十步 APC 链、等待线程与被休眠线程的上下文替换、CFG 与堆加密；
4. 读第 5 节对照 Ekko、Foliage、DeathSleep、DeepSleep 的差异与横比表，第 6 节与两篇 Gargoyle 注释看定时器 APC 重入与定时器驱动的页权限切换；
5. 要核实等待/APC 语义时读 [拆解注释/微软文档-定时器与APC语义摘注.md](拆解注释/微软文档-定时器与APC语义摘注.md)，再按需查 `上游原文/MicrosoftDocs-*` 原页；
6. 读第 7～9 节了解加密窗口内的扫描结果、各实现留下的碎片、平台/版本差异、失败条件与常见误解、检测视角，再读 [检测映射.md](检测映射.md) 把机制落到可采集的观测点、规则方向与隔离验证步骤；
7. 需要复核原文时查 [上游原文/](上游原文/README.md) 各目录，核对许可、固定提交与未归档范围时查 [来源说明](../../../参考资料/来源说明/红队与对抗/睡眠混淆与内存加密.md)。

## 证据状态

- 全部内容为静态阅读、源码摘录、文档摘注与 SHA-256 校验；未编译 AceLdr、Cronos 或 Gargoyle，未加载任何 DLL/EXE，未运行任何睡眠混淆、内存加密、APC 链或 ROP 载荷。
- Ekko、DeathSleep、DeepSleep、FOLIAGE 的克隆在固定提交处无 `LICENSE` 文件，未复制其源码字节；机制描述据其公开源码与 README，细节以原仓库为准，许可待上游补充。
- 未开启 ETW-TI、未配置 Sysmon、未采集 EDR 告警；`检测映射.md` 中的事件 ID、字段和判据来自公开文档与源码推理，事件 ID 与字段随 Windows 版本变化，落地前需在目标版本核对。
- `CreateTimerQueueTimer`/`CreateThreadpoolTimer` 回调的 APC 投递时序、`RtlVirtualUnwind` 对伪造栈帧的结果、CFG 对 `NtContinue` 目标的约束、各 EDR 是否扫描 `PAGE_READONLY`/`PAGE_NOACCESS` 页均未实测；文中为“典型/常见”描述，不代表特定产品或版本。

## 来源与许可

| 来源 | 固定提交 | 许可 | 归档范围 |
| --- | --- | --- | --- |
| [kyleavery/AceLdr](https://github.com/kyleavery/AceLdr) | `6ab821a01a4da8bc03c041a6f1c4e2678758db13` | MIT（`LICENSE` 随附） | `README.md`、`src/hooks/delay.c`、`src/hooks/heap.c`、`src/hooks/hooks.h`、`src/util.c`、`src/util.h`、`src/asm/misc.asm`、`src/asm/spoof.asm`、`LICENSE`，共 9 个 |
| [Idov31/Cronos](https://github.com/Idov31/Cronos) | `474954c90afee6fe7da191fd9a5dc677ef46ccf0` | GPL-3.0（`LICENSE` 随附） | `README.md`、`Cronos.yara`、`makefile`、`headers/Cronos.h`、`headers/Utils.h`、`src/Cronos.c`、`src/Main.c`、`src/Utils.c`、`src/asm/rop.asm`、`LICENSE`，共 10 个 |
| [jlospinoso/gargoyle](https://github.com/jlospinoso/gargoyle) | `a773c2ff20758b7fa480a3708e154a3999c40e13` | AGPL-3.0（`LICENSE` 随附） | `README.md`、`main.cpp`、`setup.nasm`、`gadget.nasm`、`GargoyleX64/main_x64.cpp`、`GargoyleX64/README.md`、`GargoyleX64/setup_x64.nasm`、`GargoyleX64/reentry_x64.nasm`、`docs/concepts/rop-stack-pivoting-pic.md`、`docs/concepts/temporal-memory-state.md`、`docs/concepts/timer-apc-sleepex.md`、`docs/validation/limitations.md`、`LICENSE`，共 13 个 |
| [MicrosoftDocs/sdk-api](https://github.com/MicrosoftDocs/sdk-api) | `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | CC-BY-4.0（`LICENSE` 随附） | `sdk-api-src/content/` 下 13 篇 API 页，加 `LICENSE`，共 14 个 |
| [MicrosoftDocs/win32](https://github.com/MicrosoftDocs/win32) | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | CC-BY-4.0（`LICENSE` 随附） | `desktop-src/Sync/` 下 6 篇概念页，加 `LICENSE`，共 7 个 |
| [Cracked5pider/Ekko](https://github.com/Cracked5pider/Ekko) | `91c28afef00b9832cbcdddcee0298d32448a993a` | 未记录（仓库根无 `LICENSE` 文件） | 仅登记来源，未复制 |
| [janoglezcampos/DeathSleep](https://github.com/janoglezcampos/DeathSleep) | `d6a7ca67dc9eb8d4952d8996f4ad13ebd0a7d537` | 未记录（仓库根无 `LICENSE` 文件） | 仅登记来源，未复制 |
| [thefLink/DeepSleep](https://github.com/thefLink/DeepSleep) | `cab222111f4c093af9e4e6f15ec12f5a1b8baee3` | 未记录（仓库根无 `LICENSE` 文件） | 仅登记来源，未复制 |
| [y11en/FOLIAGE](https://github.com/y11en/FOLIAGE)（fork，原 SecIdiot/FOLIAGE） | `32a2da05282f38d8859b091312708ee9f2840297` | 未记录（仓库根无 `LICENSE` 文件，源码含 `Copyright (c) 2021 Austin Hudson / GuidePoint Security LLC` 声明） | 仅登记来源，未复制 |

- 五份许可原文均随文件保留，未翻译、未改写；GPL/AGPL 原文仅作库内静态阅读引用。选取与排除范围见 [上游原文/README.md](上游原文/README.md)。
- 取得日期均为 2026-12-21，取得方式为按固定提交 Git 克隆后复制选定文件；`上游原文/SHA256SUMS.txt` 54 项校验全部通过。
- 未复制任何预编译二进制、演示图片或构建工程；上游完整仓库与本文的取舍见 [来源说明](../../../参考资料/来源说明/红队与对抗/睡眠混淆与内存加密.md)。

## 相邻目录

- 上级：[终端检测机制深挖](../README.md)
- 官方机制文档：[终端检测机制官方文档](../../终端检测机制官方文档/README.md)
- 同批与相邻专题：[直接与间接系统调用](../直接与间接系统调用/README.md)、[用户态钩子与解除](../用户态钩子与解除/README.md)、[调用栈欺骗](../调用栈欺骗/)、[行为规避与环境指纹](../行为规避与环境指纹/README.md)、[内核回调与驱动检测](../内核回调与驱动检测/README.md)、[终端篡改与驱动滥用](../终端篡改与驱动滥用/README.md)、[ETW架构与绕过](../ETW架构与绕过/)、[免杀与终端规避](../../免杀与终端规避/README.md)、[EDR对抗与终端监控](../../EDR对抗与终端监控/README.md)
- 检测规则：[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../检测响应/Windows日志分析/README.md)、[Suricata 流量检测](../../../检测响应/Suricata流量检测/README.md)

## 出处

本页为库内自写，未复制外部文章正文。上游仓库地址、固定提交、许可与校验见 [上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与 [来源说明](../../../参考资料/来源说明/红队与对抗/睡眠混淆与内存加密.md)；上游未复制的四个仓库在 [机制与源码拆解.md](机制与源码拆解.md) 第 5 节按机制描述。取得日期 2026-12-21。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
