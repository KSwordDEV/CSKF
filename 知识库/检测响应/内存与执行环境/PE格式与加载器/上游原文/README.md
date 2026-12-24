# 上游原文说明：PE 格式与加载器

本目录归档专题 [PE 格式与加载器](../README.md) 所选的公开源码与规范文本。取得日期统一为 2026-12-20；仓库使用限深工作副本取得，提交号由上游 HEAD 记录，交付前未保留上游 .git。所有文件原样保存，中文拆解与注释写在 `../机制与源码拆解.md` 与 `../拆解注释/`，上游原文未改。

## 来源、固定提交与许可

| 上游仓库 | 固定提交 | 许可与依据 | 本地目录 | 选定范围 |
| --- | --- | --- | --- | --- |
| <https://github.com/TheWover/donut> | 47758d787209dd1744f58c140102ac91b649df16 | BSD 3-Clause；根 LICENSE（Copyright (c) 2019, TheWover, Odzhan） | donut/ | donut.c、include/pe.h、loader/inmem_pe.c、loader/peb.c、loader/peb.h、loader/encode/decode.h、LICENSE |
| <https://github.com/hasherezade/pe_to_shellcode> | 49ba145dac7761c63563617db8d54cde39e4149d | BSD 2-Clause；根 LICENSE（Copyright (c) 2018-2020, hasherezade） | pe_to_shellcode/ | README.md、pe2shc/main.cpp、loader_v2/peloader.h、loader_v2/peloader.cpp、loader_v2/peb_lookup.h、LICENSE |
| <https://github.com/erocarrera/pefile> | a69af8e7e7474232b70416909fd6bc6a40207df7 | MIT；根 LICENSE（Copyright (c) 2004-2024 Ero Carrera） | pefile/ | README.md、pefile.py、LICENSE |
| <https://github.com/MicrosoftDocs/win32> | bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583 | CC BY 4.0；根 LICENSE 为 Attribution 4.0 International 全文 | microsoft-win32/ | desktop-src/Debug/pe-format.md、LICENSE |

## 各来源选取与排除

### Donut

- 选取生成器主体 donut.c 与自带 PE 结构定义 include/pe.h：用于拆解输入模块封装、DONUT_MODULE 与 DONUT_INSTANCE 构建、压缩分支、API 哈希、实例加密边界和 loader 壳拼接。
- 选取 loader/inmem_pe.c、loader/peb.c、loader/peb.h：用于拆解 RunPE 的 section 内存映射、基址重定位、导入与延迟导入解析、TLS 回调、入口调用，以及经 PEB 导出表和哈希定位 API。
- 选取 loader/encode/decode.h：保存一段带逐指令注释的 x64 字节序列；在当前源码树内只有定义，未见其他文件引用，详见拆解注释。
- loader/loader.c、include/donut.h、loader/clr.h 等已由相邻专题 [进程注入家族](../../进程注入家族/上游原文/donut/) 归档，本目录只补复制上述直接相关文件；两处 commit 相同。未保存工程文件、测试、生成的头文件和 `.git`。
- 构建阶段生成、源码树未见的 `loader_exe_x86.h`、`loader_exe_x64.h` 是 build_loader 依赖的 LOADER_EXE 字节数组来源，本目录未含其生成内容；loader 真实字节形态需要构建后另行核对。

### pe_to_shellcode

- 选取 README.md、pe2shc/main.cpp、loader_v2/peloader.h、peloader.cpp、peb_lookup.h：覆盖“PE 改装为可注入缓冲区”的头部重定向、追加 loader、PE_DUMP_REALIGN 输出以及装入后的重定位/导入/TLS/入口状态机。
- 未保存 runshc 工程、资源文件、Visual Studio 工程、二进制 STUB32/STUB64 资源、子模块 peconv 的内容与 `.git`。main.cpp 依赖 peconv 的函数和资源 STUB32/STUB64，因此仅凭本目录的文本源码不足以独立复原可执行产物。
- 上游 README 明确说明支持重定位、导入与只执行一次的 TLS 回调，并列出 exceptions、Delay Load Imports、MUI 未支持；此声明属于上游来源报告，拆解正文单独标注。

### pefile

- 选取 README.md、pefile.py 与 LICENSE：它是纯 Python 的静态 PE 解析与修改库，用作独立解析基线，拆解头、目录、节表、导出/导入/重定位/TLS 解析、warning 条件与 RVA 映射。
- pefile.py 单文件包含全部解析器，本文只参考相关函数并保留全文以便核对原始行号。未保存测试语料、示例、打包文件与 `.git`；上游测试样例位于单独仓库。

### microsoft-win32

- 选取 desktop-src/Debug/pe-format.md（335,441 字节）与仓库根 LICENSE：作为 Microsoft PE/COFF 格式规范基线，核对 DOS/COFF 头、可选头、数据目录、节表、导出、导入、延迟导入、基址重定位和 TLS 字段与查找算法。
- 文档 frontmatter 标注 title “PE Format”、ms.date 07/14/2025；第 14–16 行提示文档用于辅助工具开发，未声称覆盖全部细节且 Microsoft 可更新。该文件另有独立库内来源说明 [Microsoft PE COFF 格式：DOS 头、PE 标记和 COFF 字段](../../../../参考资料/来源说明/Microsoft%20PE%20COFF%20格式：DOS%20头、PE%20标记和%20COFF%20字段.md)，它此前按 Learn 使用条款只做登记；本次按 MicrosoftDocs/win32 仓库根 LICENSE 的 CC BY 4.0 核实该文档文件并归档。
- 未保存仓库其它 Windows API 文档、脚本、图片或 `.git`。

## 校验

- `SHA256SUMS.txt` 列出本目录 18 个上游文件的 SHA-256，路径相对本目录，包含 4 个 LICENSE 和 pe_to_shellcode、pefile 的 README。
- 校验方式：在本目录执行 `sha256sum -c SHA256SUMS.txt`，18 行均返回 `OK`（2026-12-20 生成清单后实际执行）。
- 18 个文件合计 860,814 字节，单文件最大为 `microsoft-win32/desktop-src/Debug/pe-format.md`（335,441 字节），均小于 5 MB；无二进制、构建产物、个人数据或凭据。

<!-- kb-navigation:start -->

- [donut/](donut/)
- [microsoft-win32/](microsoft-win32/)
- [pe_to_shellcode/](pe_to_shellcode/README.md)
- [pefile/](pefile/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
