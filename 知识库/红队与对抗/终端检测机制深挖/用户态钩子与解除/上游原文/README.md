# 上游原文

本目录保存与“用户态钩子与解除”直接相关的四个公开仓库的选定文件，按固定提交原样复制，未改动字节。中文拆解见 [../拆解注释/](../拆解注释/)，机制说明见 [../机制与源码拆解.md](../机制与源码拆解.md)。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

| 目录 | 上游 | 固定提交 | 日期 | 许可 | 选定内容 |
| --- | --- | --- | --- | --- | --- |
| [MinHook/](MinHook/README.md) | TsudaKageyu/minhook，<https://github.com/TsudaKageyu/minhook> | `6c159f4e551edaff1bc00b4dd267fa53bfabca74` | 2026-12-10 | BSD-2-Clause（[LICENSE.txt](MinHook/LICENSE.txt)） | `README.md`、`AUTHORS.txt`、`include/MinHook.h`、`src/hook.c`、`src/trampoline.c`、`src/trampoline.h`、`src/buffer.c`、`src/buffer.h`、`src/hde/` 全部 7 个文件 |
| [Detours/](Detours/README.md) | microsoft/Detours，<https://github.com/microsoft/Detours> | `8ec477064c39a260fb6d9916c3e602168e63c0a4` | 2026-12-08 | MIT（[LICENSE.md](Detours/LICENSE.md)） | `README.md`、`src/detours.cpp`、`src/detours.h`、`src/disasm.cpp` |
| [UnhookMe/](UnhookMe/README.md) | mgeeky/UnhookMe，<https://github.com/mgeeky/UnhookMe> | `ff8dc75967381e6bdfb6820cca564ee5250cce58` | 2022-07-03 | MIT（[LICENSE.txt](UnhookMe/LICENSE.txt)） | `README.md`、`UnhookMe/UnhookMe.cpp`、`UnhookMe/resolver.h`、`UnhookMe/resolver.cpp`、`UnhookMe/PE.h` |
| [pe-sieve/](pe-sieve/README.md) | hasherezade/pe-sieve，<https://github.com/hasherezade/pe-sieve>（`hasherezade/hook_finder` 在该提交重定向到同一仓库） | `7517ed395b2cc26cff8069f2b819417aaf8d5d11` | 2026-11-08 | BSD-2-Clause（[LICENSE](pe-sieve/LICENSE)） | `README.md`、`scanners/code_scanner.cpp`、`scanners/code_scanner.h`、`scanners/patch_analyzer.cpp`、`scanners/patch_analyzer.h`、`scanners/iat_scanner.cpp`、`scanners/iat_scanner.h`、`scanners/hook_targets_resolver.cpp`、`scanners/hook_targets_resolver.h`、`scanners/patch_list.h` |

## 选取范围与省略

- **MinHook**：只选源码核心与长度反汇编器；`build/` 下 VC9–VC18 工程、`dll_resources/`、`cmake/`、`CMakeLists.txt` 和 CI 配置未保存。`src/hde/` 同时保存 32 位与 64 位两份实现。
- **Detours**：只选 x86/x64 共同使用的 `detours.cpp`、`detours.h` 与指令复制/重定位所在的 `disasm.cpp`；`samples/`、`tests/`、`vc/` 和构建脚本未保存。`detours.cpp` 内同时含有 IA64、ARM、ARM64、ARM64EC 的条件编译分支，本专题只读 x86/x64 部分。仓库的架构说明位于 GitHub Wiki，不在仓库树内，未复制。
- **UnhookMe**：只选解析器示例与核心头文件。上游说明列出的五个必需文件中，`usings.h`（函数指针类型别名表）与 `PE.cpp`（自制 PE 解析器实现，109,055 字节）未保存；`x64/Release/UnhookMe.exe`（179,200 字节预编译二进制）与 `apimonitor.gif`（4,108,245 字节演示动画）属于二进制与媒体文件，也未保存。
- **pe-sieve**：只选代码扫描、补丁类型识别、IAT 扫描与钩子目标解析相关的 `scanners/` 文件。其余扫描器、`libpeconv`/`paramkit` 子模块、`bindings/`、构建脚本与图标未保存；`hook_targets_resolver.cpp` 引用的 `scan_report.h`、`scanned_modules.h` 等未随附，阅读时按调用关系理解即可。

## 许可与署名

- MinHook：BSD 2-Clause，版权行 `Copyright (C) 2009-2017 Tsuda Kageyu.`；保留版权声明、条件列表与免责声明，许可原文在 `MinHook/LICENSE.txt`。
- Detours：MIT，版权行 `Copyright (c) Microsoft Corporation`；许可原文在 `Detours/LICENSE.md`。
- UnhookMe：MIT，版权行 `Copyright (c) 2021 Mariusz Banach (mgeeky, <mb [at] binary-offensive.com>)`；许可原文在 `UnhookMe/LICENSE.txt`。
- pe-sieve：BSD 2-Clause，版权行 `Copyright (c) 2017-2026, @hasherezade`；许可原文在 `pe-sieve/LICENSE`。

上述文件均按原字节保存，未翻译、未改写；中文说明与注释另存，不覆盖原文。

## 与拆解注释的对应

| 上游目录 | archive 内文件 | 对应库内注释 |
| --- | --- | --- |
| `MinHook/` | `src/hook.c`、`src/trampoline.c`、`src/trampoline.h`、`src/buffer.c`、`src/buffer.h`、`include/MinHook.h`、`src/hde/` | [拆解注释/MinHook-内联钩子与跳板.md](../拆解注释/MinHook-内联钩子与跳板.md) |
| `Detours/` | `src/detours.cpp`、`src/detours.h`、`src/disasm.cpp` | [拆解注释/Detours-事务式内联钩子.md](../拆解注释/Detours-事务式内联钩子.md) |
| `UnhookMe/` | `README.md`、`UnhookMe/UnhookMe.cpp`、`UnhookMe/resolver.h`、`UnhookMe/resolver.cpp`、`UnhookMe/PE.h` | [拆解注释/UnhookMe-动态解析与按文件去钩.md](../拆解注释/UnhookMe-动态解析与按文件去钩.md) |
| `pe-sieve/` | `scanners/code_scanner.cpp`、`scanners/code_scanner.h`、`scanners/patch_analyzer.cpp`、`scanners/patch_analyzer.h`、`scanners/iat_scanner.cpp`、`scanners/iat_scanner.h`、`scanners/hook_targets_resolver.cpp`、`scanners/hook_targets_resolver.h`、`scanners/patch_list.h` | [拆解注释/pe-sieve-内存代码比对与钩子识别.md](../拆解注释/pe-sieve-内存代码比对与钩子识别.md) |

四个仓库的总述在 [../机制与源码拆解.md](../机制与源码拆解.md)。

## 取得与校验

- 取得日期：2026-12-20。取得方式：Git 克隆固定提交（Detours 使用 `--depth 1 --filter=blob:none --sparse`，其余为浅克隆），未保存下载包与 Git 历史。
- 校验：`SHA256SUMS.txt` 共 39 行，覆盖四个仓库的 38 个上游文件（564,636 字节）与本目录的 `README.md`；在本目录运行 `sha256sum -c SHA256SUMS.txt`，39 项全部为 `OK`。按仓库分：MinHook 16 个（119,027 字节）、Detours 5 个（317,358 字节）、UnhookMe 6 个（75,065 字节）、pe-sieve 11 个（53,186 字节）。单文件最大 168,955 字节（`Detours/src/disasm.cpp`）。本目录另含 `README.md` 与 `SHA256SUMS.txt` 两个库内文件，不计入上述 38 个上游文件。
- 注：`README.md` 为库内自写说明，不是上游文件；它也在校验清单中，修改本文件后须同步更新 `SHA256SUMS.txt` 对应行。
- 状态：仅静态阅读与哈希校验，未编译、未加载、未运行任何源码或二进制。
