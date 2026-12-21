# 上游原文

本目录保存与“睡眠混淆与内存加密”直接相关的公开仓库选定文件与微软官方文档摘页，按固定提交原样复制，未改动字节。中文拆解见 [../拆解注释/](../拆解注释/)，机制说明见 [../机制与源码拆解.md](../机制与源码拆解.md)，检测关联见 [../检测映射.md](../检测映射.md)。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

| 目录 | 上游 | 固定提交 | 提交日期 | 许可 | 选定内容 |
| --- | --- | --- | --- | --- | --- |
| [AceLdr/](AceLdr/README.md) | kyleavery/AceLdr，<https://github.com/kyleavery/AceLdr> | `6ab821a01a4da8bc03c041a6f1c4e2678758db13`（提交说明 “bug fixes”） | 2023-09-28 | MIT（[LICENSE](AceLdr/LICENSE)） | `README.md`、`src/hooks/delay.c`、`src/hooks/heap.c`、`src/hooks/hooks.h`、`src/util.c`、`src/util.h`、`src/asm/misc.asm`、`src/asm/spoof.asm` |
| [Cronos/](Cronos/README.md) | Idov31/Cronos，<https://github.com/Idov31/Cronos> | `474954c90afee6fe7da191fd9a5dc677ef46ccf0`（提交说明 “Update LICENSE”） | 2023-09-26 | GPL-3.0（[LICENSE](Cronos/LICENSE)） | `README.md`、`Cronos.yara`、`makefile`、`headers/Cronos.h`、`headers/Utils.h`、`src/Cronos.c`、`src/Main.c`、`src/Utils.c`、`src/asm/rop.asm` |
| [Gargoyle/](Gargoyle/README.md) | jlospinoso/gargoyle，<https://github.com/jlospinoso/gargoyle> | `a773c2ff20758b7fa480a3708e154a39f9c40e13`（提交说明 “docs: build layered Gargoyle documentation reference”） | 2026-05-14 | AGPL-3.0（[LICENSE](Gargoyle/LICENSE)） | `README.md`、`main.cpp`、`setup.nasm`、`gadget.nasm`、`GargoyleX64/main_x64.cpp`、`GargoyleX64/README.md`、`GargoyleX64/setup_x64.nasm`、`GargoyleX64/reentry_x64.nasm`、`docs/concepts/rop-stack-pivoting-pic.md`、`docs/concepts/temporal-memory-state.md`、`docs/concepts/timer-apc-sleepex.md`、`docs/validation/limitations.md` |
| [MicrosoftDocs-sdk-api/](MicrosoftDocs-sdk-api/) | MicrosoftDocs/sdk-api，<https://github.com/MicrosoftDocs/sdk-api> | `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | 2026-10-09（克隆游标记录，未经 GitHub 页面二次核对） | CC-BY-4.0（[LICENSE](MicrosoftDocs-sdk-api/LICENSE)） | `sdk-api-src/content/` 下 13 篇：`memoryapi/nf-memoryapi-virtualprotect.md`、`processthreadsapi/nf-processthreadsapi-{getthreadcontext,queueuserapc,setthreadcontext}.md`、`synchapi/nf-synchapi-{createwaitabletimerw,setwaitabletimer,sleepex,waitforsingleobjectex}.md`、`threadpoolapiset/nf-threadpoolapiset-{createthreadpooltimer,setthreadpooltimer}.md`、`threadpoollegacyapiset/nf-threadpoollegacyapiset-createtimerqueuetimer.md`、`winnt/nf-winnt-{rtladdfunctiontable,rtlvirtualunwind}.md` |
| [MicrosoftDocs-win32/](MicrosoftDocs-win32/) | MicrosoftDocs/win32，<https://github.com/MicrosoftDocs/win32> | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | 2026-11-11（克隆游标记录，未经 GitHub 页面二次核对） | CC-BY-4.0（[LICENSE](MicrosoftDocs-win32/LICENSE)） | `desktop-src/Sync/` 下 6 篇：`asynchronous-procedure-calls.md`、`timer-queues.md`、`waitable-timer-objects.md`、`using-waitable-timer-objects.md`、`using-a-waitable-timer-with-an-asynchronous-procedure-call.md`、`using-timer-queues.md` |

## 选取范围与省略

- **AceLdr**：只选睡眠链核心 `src/hooks/delay.c` 及其直接依赖 `src/hooks/heap.c`、`src/hooks/hooks.h`、`src/util.c/.h`、`src/asm/misc.asm`、`src/asm/spoof.asm` 与 `README.md`。`src/ace.c`、`src/include.h`、`src/native.h`、`src/hooks/spoof.c`、`src/retaddr.c/.h`、`src/asm/start.asm` 等加载器代码，CNA 脚本、工程文件与 `demo.gif` 未保存。`delay.c` 内 `D_API`、`SECTION(D)`、`SPOOF`、`OFFSET`、`FindModule`/`FindFunction`、`FindGadget`、`PSTUB` 等宏和类型定义位于未归档的 `src/include.h`、`src/util.c`，阅读时按调用关系理解。
- **Cronos**：全部源码文件（`src/`、`headers/`、`src/asm/`、`makefile`、`Cronos.yara`、`README.md`、`LICENSE`）均已保存；`img/poc.png`、VS 工程与构建产物未保存。
- **Gargoyle**：选 Win32 与 x64 两条主路径的 C++ 入口、汇编、三篇概念文档与一篇验证限制文档。`docs/` 下其余章节（`architectures/`、`research/`、`validation/overview.md`、`responsible-use.md` 等）、`infographic.png`、`Gargoyle.sln`/`vcxproj`、ARM64/ARM64EC 汇编与测试脚本未保存；`docs/concepts/` 中引用的 `windows-primitives.md` 也未随附。
- **MicrosoftDocs-sdk-api / MicrosoftDocs-win32**：只选与可等待定时器、计时器队列、线程池计时器、APC、`SleepEx`、`WaitForSingleObjectEx`、`Get/SetThreadContext`、`QueueUserAPC`、`VirtualProtect`、`RtlAddFunctionTable`、`RtlVirtualUnwind` 直接相关的 API 页与概念页；仓库内其余数千篇文档未保存。文档正文中的 `ms.date` 为微软页面自身日期（多为 2018-05-31），与克隆游标日期不同。

## 上游之外的相关实现（未复制全文）

以下仓库仅登记来源，未复制文件（克隆时未检出 `LICENSE` 文件，许可未明确，按 BRIEF-第二批 的规则只在正文与 [../机制与源码拆解.md](../机制与源码拆解.md) 中引用其机制）：

| 上游 | 固定提交 | 提交日期 | 许可 | 说明 |
| --- | --- | --- | --- | --- |
| <https://github.com/Cracked5pider/Ekko> | `91c28afef00b9832cbcdddcee0298d32448a993a` | 2022-08-24 | 未记录（仓库根无 LICENSE 文件） | `Src/Ekko.c`（112 行）演示 `CreateTimerQueueTimer` + `NtContinue` + `SystemFunction032` 的六步睡眠链 |
| <https://github.com/janoglezcampos/DeathSleep> | `d6a7ca67dc9eb8d4952d8996f4ad13ebd0a7d537` | 2022-08-01 | 未记录（仓库根无 LICENSE 文件） | `src/DeathSleep.c`（237 行）演示终止当前线程、备份/恢复栈、线程池计时器与 `NtContinue` 权限切换 |
| <https://github.com/thefLink/DeepSleep> | `cab222111f4c093af9e4e6f15ec12f5a1b8baee3` | 2022-05-25 | 未记录（仓库根无 LICENSE 文件） | Gargoyle 的 x64 纯 ROP 变种，把页标为 `PAGE_NOACCESS` 后 `Sleep` |
| <https://github.com/y11en/FOLIAGE>（fork；原 SecIdiot/FOLIAGE） | `32a2da05282f38d8859b091312708ee9f2840297` | 2021-03-14 | 未记录（仓库根无 LICENSE 文件，源码含 `Copyright (c) 2021 Austin Hudson / GuidePoint Security LLC` 声明） | `source/sleep.c`（586 行）用 `NtDelayExecution` 与 KSECDD `IOCTL_KSEC_ENCRYPT_MEMORY` 做睡眠混淆，AceLdr 的 `delay.c` 改编自此 |

以上四个仓库的克隆只在任务临时目录用于核对，未进入库内，任务结束后已删除；本目录仅登记来源与机制，未保存其代码字节。

## 许可与署名

- AceLdr：MIT，版权行 `Copyright (c) 2022 Kyle Avery`；许可原文在 `AceLdr/LICENSE`。
- Cronos：GNU GPL v3.0；许可原文在 `Cronos/LICENSE`。
- Gargoyle：GNU AGPL v3.0；许可原文在 `Gargoyle/LICENSE`。
- MicrosoftDocs-sdk-api、MicrosoftDocs-win32：Creative Commons Attribution 4.0 International（CC-BY-4.0）；许可原文在两目录各自的 `LICENSE` 文件（两份内容相同）。

上述文件均按原字节保存，未翻译、未改写；中文说明与注释另存，不覆盖原文。GPL/AGPL 原文仅作库内静态阅读引用。

## 与拆解注释的对应

| 上游目录 | archive 内文件 | 对应库内注释 |
| --- | --- | --- |
| `Cronos/` | `src/Cronos.c`、`src/asm/rop.asm`、`src/Utils.c`、`Cronos.yara` | [拆解注释/Cronos-CronosSleep逐段注释.md](../拆解注释/Cronos-CronosSleep逐段注释.md) |
| `AceLdr/` | `src/hooks/delay.c`、`src/hooks/heap.c`、`src/hooks/hooks.h`、`src/util.c`、`src/asm/misc.asm`、`src/asm/spoof.asm` | [拆解注释/AceLdr-delay与Sleep链逐段注释.md](../拆解注释/AceLdr-delay与Sleep链逐段注释.md) |
| `Gargoyle/` | `main.cpp`、`setup.nasm`、`gadget.nasm` | [拆解注释/Gargoyle-Win32定时器APC与栈切换逐段注释.md](../拆解注释/Gargoyle-Win32定时器APC与栈切换逐段注释.md) |
| `Gargoyle/GargoyleX64/` | `main_x64.cpp`、`setup_x64.nasm`、`reentry_x64.nasm` | [拆解注释/Gargoyle-x64重入PIC逐段注释.md](../拆解注释/Gargoyle-x64重入PIC逐段注释.md) |
| `MicrosoftDocs-win32/`、`MicrosoftDocs-sdk-api/` | `desktop-src/Sync/*.md`、`synchapi/*.md`、`threadpoolapiset/*.md` | [拆解注释/微软文档-定时器与APC语义摘注.md](../拆解注释/微软文档-定时器与APC语义摘注.md) |

## 取得与校验

- 取得日期：2026-12-21。取得方式：按固定提交 Git 克隆后复制选定文件，未保存下载包与 Git 历史。
- 校验：`SHA256SUMS.txt` 共 54 行，覆盖上述 5 个目录的 53 个上游/文档文件（302,972 字节：AceLdr 9、Cronos 10、Gargoyle 13、MicrosoftDocs-sdk-api 14、MicrosoftDocs-win32 7，各目录含 LICENSE）与本目录自写的 `README.md`；在本目录运行 `sha256sum -c SHA256SUMS.txt`（或库内用 Python hashlib 复验），全部为 `OK`。
- 注：`README.md` 为库内自写说明，不是上游文件；它也在校验清单中，修改本文件后须同步更新 `SHA256SUMS.txt` 对应行。
- 状态：仅静态阅读与哈希校验，未编译、未加载、未运行任何源码或二进制。
