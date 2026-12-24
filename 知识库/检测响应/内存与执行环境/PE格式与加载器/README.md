# PE 格式与载荷加载器

本专题拆解 Windows Portable Executable（PE/COFF）映像从磁盘文件到可执行内存映像的结构与加载链：DOS/COFF/可选头、节表、导出与导入、延迟导入、基址重定位、TLS 回调、入口点调用，以及 Donut 生成器与内存加载器、pe_to_shellcode 头部重定向和 PE 解析库 pefile 的源码实现。目标是把“PE 格式字段—加载器动作—可观测副作用”对应起来，服务于内存执行分析与终端检测设计。

## 目录

| 路径 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 长篇机制说明：文件与内存布局差异、头与节区、RVA 映射、导出/导入/延迟导入/重定位/TLS 的查找与写入流程、Donut 生成器与两类内存加载器的调用链、版本差异、前提条件与静态失败点。 |
| [拆解注释/01-官方PE规范与pefile解析对照.md](拆解注释/01-官方PE规范与pefile解析对照.md) | 按 “规范章节—函数—源码行号” 对照微软 PE 规范与 pefile 的头、节、目录、导出/导入/重定位/TLS 解析与告警。 |
| [拆解注释/02-Donut-RunPE加载链逐段注释.md](拆解注释/02-Donut-RunPE加载链逐段注释.md) | 逐函数注释 Donut 的 inmem_pe.c：section 内存映射、重定位、导入/延迟导入、TLS、入口与导出函数调用，以及 decoy/headers 分支。 |
| [拆解注释/03-pe_to_shellcode头部重定向与peloader逐函数注释.md](拆解注释/03-pe_to_shellcode头部重定向与peloader逐函数注释.md) | 注释 pe2shc 的 overwrite_hdr/shellcodify 与 peloader 的 init_iat/relocate/load_imports/run_tls_callbacks/main 状态机，标注重定位与导入遍历边界。 |
| [拆解注释/04-API解析与哈希定位对照.md](拆解注释/04-API解析与哈希定位对照.md) | 对照 Donut peb.c、pe_to_shellcode peb_lookup.h 与 pefile 的导出目录解析：名称、序号、转发器、校验和与哈希计算的差异。 |
| [检测映射.md](检测映射.md) | 按线程、进程、内存、映像与文件观测点列出日志字段、判据、Sigma/YARA/Suricata 方向、覆盖条件、盲区与隔离验证设计。 |
| [上游原文/README.md](上游原文/README.md) | 4 个上游仓库的固定提交、许可、选取范围与排除项，以及校验方式。 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 18 个上游文件的 SHA-256 清单，可用 `sha256sum -c` 核验。 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md)，建立“PE 文件布局 → 内存映像 → 加载器修正”的主线，并留意其中标注的来源报告、预期推理与本机证据状态。
2. 再读 [拆解注释/01-官方PE规范与pefile解析对照.md](拆解注释/01-官方PE规范与pefile解析对照.md)，用微软规范和 pefile 交叉核对字段、RVA 到文件偏移、目录解析边界。
3. 然后按兴趣读 [拆解注释/02-Donut-RunPE加载链逐段注释.md](拆解注释/02-Donut-RunPE加载链逐段注释.md) 与 [拆解注释/03-pe_to_shellcode头部重定向与peloader逐函数注释.md](拆解注释/03-pe_to_shellcode头部重定向与peloader逐函数注释.md)，对照两种不同加载范式。
4. 最后读 [拆解注释/04-API解析与哈希定位对照.md](拆解注释/04-API解析与哈希定位对照.md) 与 [检测映射.md](检测映射.md)，把静态行为转成可观测点和隔离验证方案。

## 证据状态

- 本专题内容来自对上游公开源码、规范文档的静态阅读、源码对照与行号标注；取得日期为 2026-12-20。
- 未编译或运行 Donut、pe_to_shellcode、pefile 的解析脚本、STUB32/STUB64 资源或任何载荷；未在 Windows 或隔离环境中加载 PE；本机无实测日志、无内存抓取、无规则命中结果。
- 文中的“来源报告”指上游 README、规范文档或源码注释明确写出的能力与限制；“预期推理”指由代码路径和格式定义推导的行为、失败方式与检测假设；“本机实测”仅在明确列出的校验命令（SHA-256、文件存在性与链接检查）范围内成立，不包含执行行为。
- 未保留上游 `.git`；提交号来自取得时记录的仓库 HEAD，未能在库内用 git 对象再次核对。生成头文件 STUB32/STUB64、loader_exe_x86/x64 字节数组未随文本源码提供，涉及这些二进制的内部细节在文中留作缺口。

## 来源与许可摘要

| 来源 | 固定提交 | 许可 | 本专题用途 |
| --- | --- | --- | --- |
| TheWover/donut | 47758d787209dd1744f58c140102ac91b649df16 | BSD 3-Clause | 生成器、PE 头定义、RunPE 加载器、PEB/导出解析与 API 哈希。 |
| hasherezade/pe_to_shellcode | 49ba145dac7761c63563617db8d54cde39e4149d | BSD 2-Clause | 头部重定向、追加 loader、重定位/导入/TLS 调用、PEB 校验和定位。 |
| erocarrera/pefile | a69af8e7e7474232b70416909fd6bc6a40207df7 | MIT | 独立 PE 解析/修改基线、目录解析、告警与 RVA 映射。 |
| MicrosoftDocs/win32 | bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583 | CC BY 4.0 | PE/COFF 官方结构规范（`pe-format.md`）。 |

完整出处、选定与排除范围见 [来源说明](../../../参考资料/来源说明/红队与对抗/PE格式与加载器.md) 与 [上游原文说明](上游原文/README.md)。少数上游仓库根目录的 LICENSE 原件随文件保存；上游原文只做原样归档，中文拆解与注释为独立文件，未修改上游代码。已存在的旧条目 [Microsoft PE COFF 格式：DOS 头、PE 标记和 COFF 字段](../../../参考资料/来源说明/Microsoft%20PE%20COFF%20格式：DOS%20头、PE%20标记和%20COFF%20字段.md) 保持原样，本次金额外记录 microsoft-win32 仓库根 LICENSE 的 CC BY 4.0 依据。

## 相邻与可复用目录

- [内存与执行环境](../README.md)
- [进程注入家族](../进程注入家族/README.md)：相邻专题导读（R-AUDIT-64 更正：原说明误写“README 尚未生成”，该 README 已生成）；Donut 上游归档说明见 [上游原文/README.md](../进程注入家族/上游原文/README.md)，其 [donut 目录](../进程注入家族/上游原文/donut/) 已包含 Donut 的 loader 主壳、CLR 与外部 DONUT 接口文件。
- [托管代码执行](../托管代码执行/README.md)
- [无文件执行与脚本引擎](../无文件执行与脚本引擎/README.md)
- [内存取证与痕迹](../内存取证与痕迹/README.md)
- [开源红队工具手册 / donut](../../../参考资料/引用原文/开源红队工具手册/donut/README.md)
- [公开文章与工具选编 / Microsoft-Win32-API与启动项文档](../../../参考资料/引用原文/公开文章与工具选编/Microsoft-Win32-API与启动项文档/)
- [终端检测机制深挖 / 直接与间接系统调用](../../终端检测机制深挖/直接与间接系统调用/README.md)：本库同批专题的写作与证据标注样例。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
