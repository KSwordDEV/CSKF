# 上游原文：SysWhispers 系列与 FreshyCalls

本目录保存与“直接与间接系统调用”直接相关的四个公开仓库的选定文件，未改写、未翻译，保留上游 `LICENSE`。取得日期 2026-12-20。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源

| 子目录 | 上游 | 固定提交 | 许可 | 选取文件 |
| --- | --- | --- | --- | --- |
| `SysWhispers/` | <https://github.com/jthuraisamy/SysWhispers> | `3960669f184388ea3cbd33ee5c9e345f2f702f08` | Apache-2.0 | `LICENSE`、`README.md`、`syswhispers.py`（生成器，含版本分支生成逻辑）、`data/syscall_numbers.json`（函数→版本→SSN 表，覆盖 XP～Win10 21H1） |
| `SysWhispers2/` | <https://github.com/jthuraisamy/SysWhispers2> | `05ad0d9ec769fac2776c992d2cb55b09bd604f9a` | Apache-2.0 | `LICENSE`、`README.md`、`syswhispers.py`（x64/x86 std 与 rnd 桩模板、哈希生成）、`data/base.c`（`Zw*` 排序解析 SSN、随机 syscall 地址）、`data/base.h`（结构体与宏） |
| `SysWhispers3/` | <https://github.com/klezvirus/SysWhispers3> | `31cfc93c9466b52ae79d60925b0b5e0a1f653b88` | Apache-2.0（README “Licence” 声明沿用原项目） | `LICENSE`、`README.md`、`syswhispers.py`（embedded/egg_hunter/jumper/jumper_randomized 生成）、`data/base.c`（`SC_Address` 与列表构建）、`data/base.h`、`example-output/Syscalls-asm.x64.asm`（默认 embedded 的生成结果示例） |
| `FreshyCalls/` | <https://github.com/crummie5/FreshyCalls> | `112bdf0db63a5f7104ba5243af6a672bc098a1ad` | MPL-2.0（`LICENSE.md`；源码头部声明 Copyright (c) 2020 ElephantSe4l） | `LICENSE.md`、`README.md`、`syscall.cpp`、`syscall.hpp`、`native.hpp`、`utils.cpp`、`utils.hpp`、`function_result.hpp`（仓库全部源码与文档，共 8 个文件） |

## 未复制的相关仓库（许可不明）

| 仓库 | 固定提交 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| <https://github.com/am0nsec/HellsGate> | `1d860c0734c0e35a2f026d9a04856ded19dfdf31` | 仓库无 `LICENSE` 文件 | 仅在来源说明登记，算法以伪代码与行号描述（`拆解注释/HellGate-Halo-Tartarus-RecycledGate算法对照.md`） |
| <https://github.com/trickster0/TartarusGate> | `ebe05eafd5ed466a6bb944b88ab422725a61d4f5` | 仓库无 `LICENSE` 文件 | 同上 |
| <https://github.com/thefLink/RecycledGate> | `66a180460c8edf64d83626f6214530a2a3c51949` | 仓库无 `LICENSE` 文件 | 同上 |
| <https://github.com/j00ru/windows-syscalls> | `8a6806ac9148633e8afbbdb42e6002930b002741` | README 未声明许可 | 仅来源说明登记；版本表通过 SysWhispers v1 的 `data/syscall_numbers.json` 间接引用 |
| <https://github.com/ionescu007/HookingNirvana> | `9e4e8e326b9dfd10a7410986486e567e5980f913` | 仓库无 `LICENSE` 文件，且含 3.4 MB PDF | 仅来源说明登记（InstrumentationCallback 检测参考） |

## 排除范围

- SysWhispers2 的 `data/prototypes.json`、`data/typedefs.json` 与 `example-output/`（十余个 40～200 KB 的生成文件）未保存：它们是原型与生成结果的数据表，机制相关的模板已在 `syswhispers.py` 中。
- SysWhispers3 的 `data/prototypes.json`、`data/typedefs.json` 未保存；`example-output/` 只取一个默认 embedded 的 x64 汇编示例。
- SysWhispers v1 的 `data/prototypes.json`、`data/typedefs.json`、`example-output/syscalls.asm`（约 2 MB）未保存；保留 `data/syscall_numbers.json` 用于核对版本差异。
- 所有仓库的 `.git`、构建工程文件（`.sln`、`.vcxproj`）、测试用 shellcode 二进制与 PDF 均未保存。

## 取得与校验

- 取得方式：`git clone --depth 1 https://github.com/<org>/<repo>` 后按上表复制文件，提交号由 `git rev-parse HEAD` 得到；未携带 Git 历史。
- 校验：`sha256sum -c SHA256SUMS.txt` 在本目录下执行，23 个文件全部 `OK`（路径相对本目录）。
- 体量：23 个文件，578,253 字节（约 565 KB），单文件最大 337,383 字节（`SysWhispers/data/syscall_numbers.json`）。
- 状态：仅静态保存与阅读，未编译、未运行任何生成器输出或桩代码。

## 与注释的对应

| 上游文件 | 库内注释 |
| --- | --- |
| `SysWhispers2/data/base.c`、`data/base.h`、`syswhispers.py` | [拆解注释/SysWhispers2-SSN排序与WhisperMain注释.md](../拆解注释/SysWhispers2-SSN排序与WhisperMain注释.md) |
| `SysWhispers3/data/base.c`、`data/base.h`、`syswhispers.py`、`example-output/Syscalls-asm.x64.asm` | [拆解注释/SysWhispers3-恢复方式与SC_Address注释.md](../拆解注释/SysWhispers3-恢复方式与SC_Address注释.md) |
| `FreshyCalls/syscall.cpp`、`syscall.hpp`、`native.hpp` | [拆解注释/FreshyCalls-桩与解析注释.md](../拆解注释/FreshyCalls-桩与解析注释.md) |
