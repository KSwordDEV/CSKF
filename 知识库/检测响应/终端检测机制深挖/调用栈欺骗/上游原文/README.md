# 上游原文说明

本目录保存「调用栈欺骗」专题引用的上游仓库原文副本，供核对与静态阅读。所有文件保持上游原样，未做修改。校验清单见 [SHA256SUMS.txt](SHA256SUMS.txt)。

本专题为静态阅读与文本整理，未编译、未运行任何上游代码或载荷。

## 来源表

| 上游 | URL | 固定 commit | 版本 | 许可（SPDX） | 取得日期 | 选取范围 |
| --- | --- | --- | --- | --- | --- | --- |
| WithSecureLabs/CallStackSpoofer（VulcanRaven） | https://github.com/WithSecureLabs/CallStackSpoofer | `8d8d9ab7501090c9aec6243610b09c88082d1889` | 仓库无发布标签，以 commit 固定 | Apache-2.0（`CallStackSpoofer/LICENSE`，11357 字节） | 2026-12-20 | 许可、上游 README、`VulcanRaven/VulcanRaven.cpp` 全文 |
| klezvirus/SilentMoonwalk | https://github.com/klezvirus/SilentMoonwalk | `c9ad49f9d0a0e84c6345a991b82e011b03f6f8a6` | 仓库无发布标签，以 commit 固定 | BSD-3-Clause（`SilentMoonwalk/LICENSE`，1539 字节，Copyright (c) 2022, Alessandro Magnosi, Arash Parsa, Athanasios Tserpelis） | 2026-12-20 | 许可、上游 README、`SilentMoonwalk.cpp`、`include/` 头文件与 `include/asm/` 汇编 |
| MicrosoftDocs/sdk-api | https://github.com/MicrosoftDocs/sdk-api | `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | 仓库无发布标签，以 commit 固定 | 文档 CC BY 4.0（`sdkapi/LICENSE`），代码示例 MIT（`sdkapi/LICENSE-CODE`） | 2026-12-20 | `dbghelp` 的 StackWalk64 页，`winnt` 的 RtlVirtualUnwind、RtlUnwind、RtlLookupFunctionEntry、RtlCaptureStackBackTrace、RtlInstallFunctionTableCallback、RtlAddFunctionTable 六页 |
| MicrosoftDocs/win32 | https://github.com/MicrosoftDocs/win32 | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | 仓库无发布标签，以 commit 固定 | CC BY 4.0（`win32/LICENSE`） | 2026-12-20 | `desktop-src/Debug/pe-format.md`（.pdata、UNWIND_INFO 相关段）、`desktop-src/ETW/stackwalk.md` |

说明：

- CallStackSpoofer 仓库仅含 `VulcanRaven/VulcanRaven.cpp`、`README.md`、`LICENSE`、`.gitignore` 与解决方案文件，已归档全部有内容的文件。
- SilentMoonwalk 仓库仅含 `SilentMoonwalk/SilentMoonwalk.cpp`、`include/` 下 5 个头文件与 `include/asm/` 下 2 个 `.asm`，已归档全部有内容的文件；仓库中不含 README 提到的 UnwindInspector 工具源码。
- sdk-api 与 win32 为文档仓库，只归档与本专题机制相关的少量页面，不是整库复制。
- win32 的 `pe-format.md` 与 `stackwalk.md` 在库内其他专题没有本地副本，本专题保留本地副本以便引用 .pdata 与 ETW StackWalk 的定义；其 `LICENSE` 随附于 `win32/LICENSE`。

## 许可说明

- `CallStackSpoofer/LICENSE` 为 Apache License 2.0 全文，复制 `VulcanRaven.cpp` 与 `README.md` 时保留该许可文件。
- `SilentMoonwalk/LICENSE` 为 BSD 3-Clause 全文，复制 `SilentMoonwalk.cpp`、头文件与汇编时保留该许可文件。
- `sdkapi/LICENSE` 为 CC BY 4.0，`sdkapi/LICENSE-CODE` 为 MIT；所归档页面为文档正文，保留两份许可文件。
- `win32/LICENSE` 为 CC BY 4.0，随附归档。
- 本目录只做归档，未在上游文件内添加任何改动；本专题的注释与拆解写在 `拆解注释/` 与 `机制与源码拆解.md` 中。

## 未复制的相关仓库

- `eversinc33/Banshee`（commit `76194631f42d3d82c80f8dc128c5e20a2bc50ebf`，取得日期 2026-12-20）：克隆缓存中未发现栈欺骗（spoof / callstack）相关文件，未归档。

## 排除范围

- 未归档各仓库的 `.gitignore`、解决方案文件（`.sln`）等不参与阅读的工程文件。
- `SilentMoonwalk/SilentMoonwalk/include/Test.h` 为测试辅助头文件，体积很小，随 `include/` 一并归档，未单独注释。
- 未复制评论、Issue、博客正文；博客仅作为来源链接记录。

## 取得与校验

- 取得日期：2026-12-20；来源为各仓库的本地克隆缓存（`work/redteam/a5-callstack/tmp`）并按 `git log -1` 核对 commit，缓存已按流程删除。
- 校验清单 `SHA256SUMS.txt`：相对本目录的路径 + 两空格 + sha256，共 25 条；用 Python `hashlib` 生成并复验，全部一致。

## 与注释的对应

| 上游文件 | 库内注释 |
| --- | --- |
| `SilentMoonwalk/SilentMoonwalk/include/asm/DesyncSpoofer.asm` | [拆解注释/SilentMoonwalk-DesyncSpoofer.asm注释.md](../拆解注释/SilentMoonwalk-DesyncSpoofer.asm注释.md) |
| `SilentMoonwalk/SilentMoonwalk/include/asm/SyntheticSpoofer.asm` | [拆解注释/SilentMoonwalk-SyntheticSpoofer.asm注释.md](../拆解注释/SilentMoonwalk-SyntheticSpoofer.asm注释.md) |
| `SilentMoonwalk/SilentMoonwalk/SilentMoonwalk.cpp`、`include/Common.h`、`include/Spoof.h`、`include/Functions.h` | [拆解注释/SilentMoonwalk-帧解析与路径选择注释.md](../拆解注释/SilentMoonwalk-帧解析与路径选择注释.md) |
| `SilentMoonwalk/SilentMoonwalk/include/AddressHunter.h` | [拆解注释/SilentMoonwalk-AddressHunter.h注释.md](../拆解注释/SilentMoonwalk-AddressHunter.h注释.md) |
| `CallStackSpoofer/VulcanRaven/VulcanRaven.cpp` | [拆解注释/VulcanRaven-合成调用栈注释.md](../拆解注释/VulcanRaven-合成调用栈注释.md) |

<!-- kb-navigation:start -->

- [CallStackSpoofer/](CallStackSpoofer/README.md)
- [SilentMoonwalk/](SilentMoonwalk/README.md)
- [sdkapi/](sdkapi/)
- [win32/](win32/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
