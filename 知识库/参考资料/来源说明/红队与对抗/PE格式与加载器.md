# 来源说明：PE 格式与加载器

对应专题：[PE 格式与加载器](../../../../知识库/红队与对抗/内存与执行环境/PE格式与加载器/README.md)。取得日期统一为 2026-12-20；本说明记录已归档来源、仅登记来源、固定提交、许可依据、选取/排除范围与核验方式。本批只做静态归档、源码/规范阅读与文件校验，未运行上游脚本、加载器、解析程序或任何测试样本，本机无行为实测。

## 一、已归档来源

| 上游/发布者 | 仓库 URL | 固定提交 | 许可依据 | 归档目录 | 选定与排除范围 |
| --- | --- | --- | --- | --- | --- |
| TheWover/donut（TheWover、Odzhan） | <https://github.com/TheWover/donut> | `47758d787209dd1744f58c140102ac91b649df16` | BSD 3-Clause；仓库根 `LICENSE`（Copyright (c) 2019, TheWover, Odzhan）随目录保存 | [上游原文/donut/](../../../../知识库/红队与对抗/内存与执行环境/PE格式与加载器/上游原文/donut/) | 选取 `donut.c`、`include/pe.h`、`loader/inmem_pe.c`、`loader/peb.c`、`loader/peb.h`、`loader/encode/decode.h`、`LICENSE`。排除仅与其它专题重复的 loader.c/loader.h/include/donut.h 等（已在相邻专题保存）、工程文件、测试、生成头文件与 `.git`。 |
| hasherezade/pe_to_shellcode（hasherezade） | <https://github.com/hasherezade/pe_to_shellcode> | `49ba145dac7761c63563617db8d54cde39e4149d` | BSD 2-Clause；仓库根 `LICENSE`（Copyright (c) 2018-2020, hasherezade）随目录保存 | [上游原文/pe_to_shellcode/](../../../../知识库/红队与对抗/内存与执行环境/PE格式与加载器/上游原文/pe_to_shellcode/) | 选取 `README.md`、`pe2shc/main.cpp`、`loader_v2/peloader.h`、`loader_v2/peloader.cpp`、`loader_v2/peb_lookup.h`、`LICENSE`。排除 runshc 工程、Visual Studio 工程、二进制 STUB32/STUB64 资源、peconv 子模块内容与 `.git`。 |
| erocarrera/pefile（Ero Carrera） | <https://github.com/erocarrera/pefile> | `a69af8e7e7474232b70416909fd6bc6a40207df7` | MIT；仓库根 `LICENSE`（Copyright (c) 2004-2024 Ero Carrera）随目录保存 | [上游原文/pefile/](../../../../知识库/红队与对抗/内存与执行环境/PE格式与加载器/上游原文/pefile/) | 选取 `README.md`、`pefile.py`、`LICENSE`。排除测试语料（位于独立 pefile-tests 仓库）、示例、打包文件与 `.git`。 |
| MicrosoftDocs/win32（Microsoft） | <https://github.com/MicrosoftDocs/win32> | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | CC BY 4.0；仓库根 `LICENSE` 为 Attribution 4.0 International 全文，随目录保存 | [上游原文/microsoft-win32/](../../../../知识库/红队与对抗/内存与执行环境/PE格式与加载器/上游原文/microsoft-win32/) | 选取 `desktop-src/Debug/pe-format.md`（335,441 字节；frontmatter 的 `ms.date` 为 07/14/2025）与 `LICENSE`。排除其余 win32 文档、图片、脚本与 `.git`。 |

各来源的原始文件说明、逐来源用途与排除项另见 [上游原文/README.md](../../../../知识库/红队与对抗/内存与执行环境/PE格式与加载器/上游原文/README.md)。未保存任何真实凭据、个人数据或二进制构建产物。

## 二、仅登记来源与旧条目说明

| 名称/条目 | URL 或位置 | 处理方式 | 原因与边界 |
| --- | --- | --- | --- |
| hasherezade/peconv | <https://github.com/hasherezade/peconv>（由 pe_to_shellcode 的 HEAD 引用） | 仅登记，不复制源码/正文 | pe_to_shellcode 的 pe2shc 引用 peconv 头文件与函数；本次没有取得其独立 LICENSE 与固定提交，未核实许可前只作链接登记，不把其代码纳入归档。 |
| Donut 仓库 README、生成头文件与构建脚本 | <https://github.com/TheWover/donut>，固定提交同上 | 仅登记/说明缺口 | 本次未从 Donut 仓库复制 README 与构建脚本；`loader_exe_x86.h`、`loader_exe_x64.h` 在源码树中不存在，为构建期生成物，未归档；因此正文只记录相关字段与生成方式，不虚构字节内容。 |
| pe_to_shellcode 的 STUB32/STUB64 资源与运行验证工具 | 同 pe_to_shellcode 仓库 | 仅登记/说明缺口 | 资源是二进制构建材料，归档规则排除二进制与构建产物；runshc 用于验证但未复制。正文只按文本源码与上游 README 陈述能力，不检查资源字节。 |
| Microsoft PE COFF 格式：DOS 头、PE 标记和 COFF 字段 | [既有来源说明](<../Microsoft%20PE%20COFF%20格式：DOS%20头、PE%20标记和%20COFF%20字段.md>) | 旧条目保持原样；本次新增微软库归档依据 | 旧条目只按 Microsoft Learn 页面视角登记 URL 并称许可未确认，本次不复改旧文件；新归档使用 MicrosoftDocs/win32 仓库根 `LICENSE` 的 CC BY 4.0，对应文件 `desktop-src/Debug/pe-format.md`，提交与范围见上表。两处内容主题重叠，旧条目继续保留其查询入口角色。 |

## 三、取得方式、固定提交与校验

- 取得方式：按上游仓库 HEAD 克隆限深工作副本后读取指定文本文件，记录 HEAD 提交号并复制到专题 `上游原文/` 下；上游 `.git` 未保留。由于工作副本不是库内 git 仓库，提交号以取得时记录的上游 HEAD 为准，库内未用 git 对象重新验证提交元数据；文件内容以 SHA-256 固定。
- 验证清单：[SHA256SUMS.txt](../../../../知识库/红队与对抗/内存与执行环境/PE格式与加载器/上游原文/SHA256SUMS.txt) 对 18 个归档文件（Donut 7 个、pe_to_shellcode 6 个、pefile 3 个、microsoft-win32 2 个；含 4 个 LICENSE）生成 SHA-256。校验方式为进入 `上游原文/` 执行 `sha256sum -c SHA256SUMS.txt`；实际执行输出 18 行 `OK`，无失败行。
- 规模核对：18 个文件合计 860,814 字节；最大单文件 `microsoft-win32/desktop-src/Debug/pe-format.md` 335,441 字节，其次 `pefile/pefile.py` 等均小于 5 MB。上游原文目录另含本文生成说明用的 `上游原文/README.md`，它不属于上游文件，故未列入 `SHA256SUMS.txt`。
- 路径清单：`donut/{LICENSE,donut.c,include/pe.h,loader/inmem_pe.c,loader/peb.c,loader/peb.h,loader/encode/decode.h}`；`pe_to_shellcode/{LICENSE,README.md,pe2shc/main.cpp,loader_v2/peloader.h,loader_v2/peloader.cpp,loader_v2/peb_lookup.h}`；`pefile/{LICENSE,README.md,pefile.py}`；`microsoft-win32/{LICENSE,desktop-src/Debug/pe-format.md}`。

## 四、未执行声明与证据分层

- 本批未编译 Donut、pe_to_shellcode、pefile；未运行 `pe2shc`、`runshc`、Donut 生成器或加载器；未加载 PE、未执行 shellcode、未使用 peconv 或 STUB 资源；未启动 Windows 样本或网络探测；未调用 pefile 解析任何真实样本。
- 本机实际执行过的验证仅是文件读写、Markdown 链接/相对路径核对、禁用表述扫描、`sha256sum -c` 等静态检查。专题内所有“来源报告”来自规范/上游 README/源码；“预期推理”是静态推导；“本机实测”处均明确无运行时行为。
- 取得的文本无真实凭据或个人数据；不包含二进制、构建产物、`.git` 或超过 5 MB 的文件。

## 五、已知缺口与后续

- Donut `loader_exe_x86.h`/`loader_exe_x64.h`/生成的 LOADER_EXE 数组、STUB32/STUB64 资源与 `peconv` 内容未归档，追加段实际字节、重定向后进入的精确加载器镜像仅凭当前归档不足以逐字节确认；需要上游构建产物及其独立许可/固定提交。
- 未保留上游 `.git`，固定提交为取得时记录值；后续若需严格追溯，应重新从上游核对相同提交并比对 SHA-256，或在维护库中保留提交元数据。
- 本批未做 Windows 隔离环境验证，检测映射中的 Sigma/YARA/Suricata 方向均为设计草案；Sysmon Event ID、ETW provider 可见性、AMSI 与内存鼠标本在不同 Windows build/EDR 配置下可能不同。后续需在隔离快照中按专题 [检测映射.md](../../../../知识库/红队与对抗/内存与执行环境/PE格式与加载器/检测映射.md) 第 5.2 节的设计验证。
- `decode.h` 的带注释字节序列在归档源码内未见引用，含义以指令注释和静态拆分为主，未在运行环境验证其调用入口；已列为注释和缺口，不把它当作已证实执行组件。
- 旧 Microsoft PE 来源说明仍保留原样，后续由维护者决定是否合并到新来源说明；本任务未修改旧条目。
