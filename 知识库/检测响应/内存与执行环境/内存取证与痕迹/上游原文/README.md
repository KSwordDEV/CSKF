# 上游原文归档说明

本目录保存“内存取证与痕迹”专题静态分析所依据的公开原文：4 个来源、47 个选定文件。取得日期统一为 **2026-12-20**。只做静态阅读与源码分析；未构建、未运行任何上游插件、采集器或测试样本。目录内不含 `.git`、二进制、符号包、测试镜像或构建产物，单个文件均小于 5 MB。

## 来源与固定提交

| 本地目录 | 发布者 / 仓库 | 固定提交 | 许可（随附文件） | 选定范围 | 排除范围 |
| --- | --- | --- | --- | --- | --- |
| `volatility3/` | Volatility Foundation，[VolatilityFoundation/volatility3](https://github.com/VolatilityFoundation/volatility3) | `d65e75a24caed84751a27a2e18c6917b2ea7e09d` | Volatility Software License (VSL) 1.0（`volatility3/LICENSE.txt`） | 内存取证主源：`malfind` 包装与 malware 实现、`vadinfo`/`vadwalk`、`vadyarascan`、`ldrmodules`、`hollowprocesses`、`psscan`、`strings`、`handles`、`layers/intel.py`、`layers/linear.py`、`symbols/windows/extensions/__init__.py` 与 `pool.py`、README、Windows 入门教程、许可证（18 个文件） | 仓库其他操作系统插件、其他 Windows 插件与测试、符号表/压缩包、测试镜像、二进制与构建产物、`.git` |
| `microsoft-win32-memory/` | Microsoft，[MicrosoftDocs/win32](https://github.com/MicrosoftDocs/win32) | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | CC BY 4.0（`microsoft-win32-memory/LICENSE`） | `desktop-src/Memory/` 下 13 篇内存管理文档（虚拟地址空间、保留/提交、分配比较、页状态、保护、保护常量、写时复制、DEP、保护页、枚举/结构等）及 LICENSE（14 个文件） | 其他 Windows 开发文档、图片/媒体资源、其他语言/分支、`.git` 与构建产物 |
| `microsoft-sdk-api-memory/` | Microsoft，[MicrosoftDocs/sdk-api](https://github.com/MicrosoftDocs/sdk-api) | `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | 文档 CC BY 4.0（`LICENSE`）；仓库代码 MIT（`LICENSE-CODE`，Copyright Microsoft） | `sdk-api-src/content/memoryapi/` 下 8 篇 API 参考（`VirtualAlloc`/`VirtualAllocEx`、`VirtualProtect`/`VirtualProtectEx`、`VirtualQuery`/`VirtualQueryEx`、`MapViewOfFile`/`UnmapViewOfFile`）与 `winnt/ns-winnt-memory_basic_information.md`；随附两个许可文件（11 个文件） | 其他 API 文档、其他 SDK 头文件/代码示例、媒体资源、工具生成内容、`.git` |
| `microsoft-avml/` | Microsoft，[microsoft/avml](https://github.com/microsoft/avml) | `58cf55cf33d3256a58858c156f0739ded6e8b797` | MIT（`microsoft-avml/LICENSE`，Copyright Microsoft Corporation） | Linux 易失内存采集器与 AVML/LiME 格式补充：`README.md`、`src/image.rs`、`src/bin/avml/acquire.rs`、`LICENSE`（4 个文件） | 其余 Rust 源码、依赖锁文件、CI、测试、二进制/发布包与 `.git` |

提交哈希为抓取时的浅克隆固定点；仓库链接指向对应提交的目录树。选定文件保留原相对路径与文件头（如有），中文补注放在 `知识库/检测响应/内存与执行环境/内存取证与痕迹/` 的其他页面，不写回上游原文。

## 取得方式与校验

- 取得方式：对上述公开 GitHub 仓库做 `git clone --depth 1`（或按固定提交取原始文件），核对 `git rev-parse HEAD` 后只复制本专题相关文件并随附 LICENSE；未保留 `.git`。
- `SHA256SUMS.txt` 对本目录内 47 个随附文件（不含该清单自身）记录 SHA-256，路径相对于本目录。清单由保存后的实际字节生成，不含未复制内容。
- 校验方式（在本目录执行）：

```bash
cd 知识库/检测响应/内存与执行环境/内存取证与痕迹/上游原文
sha256sum -c SHA256SUMS.txt
```

- 2026-12-21 在本目录实际执行上述命令，退出码 0，47 行均为 `OK`。取得日期仍按任务约定统一记为 2026-12-20，校验在归档收尾时执行。
- 校验只证明库内保存文件与清单一致，不代替对上游提交真实性的独立签名验证；需要更强来源保证时按仓库提交签名/发布记录另行核实。

## 许可与使用注意

1. **Volatility 3 — VSL 1.0**：不是 CC/MIT 类宽松许可。`LICENSE.txt` 首页写明允许免费使用、分享与构建，但含 **Copyleft** 条款：对外提供 Additions（包括对软件的修改/增补，以及包含软件任何部分的内容、材料、培训材料、翻译/移植，和某些执行软件并解析其结果的包装软件）时须公开相应源码/内容；贡献给基金会的软件按 BSD 2-Clause Plus Patent、内容按 CC0（除非标为 Not a Contribution）。因此本库仅按原文保留并配中文引用/说明，不把 Volatility 源码改称为 MIT；如要再分发整理者自己的封装或大段改写，须按 VSL 核对义务。许可全文见 [volatility3/LICENSE.txt](volatility3/LICENSE.txt)，官网链接见许可文本 `https://www.volatilityfoundation.org/license/vsl-v1.0`。
2. **Microsoft win32 / sdk-api — CC BY 4.0**：文档内容按 CC BY 4.0，需保留署名、许可链接并注明修改（本库未修改原文，中文注释属另行编写）。sdk-api 仓库同时提供 `LICENSE-CODE`（MIT）以覆盖代码示例；本批所选均为文档文件，两个许可文件一并随附以免遗漏。
3. **Microsoft AVML — MIT**：保留版权与许可声明；AVML README 说明其用于 Linux 易失内存采集、格式与限制，属于补充来源，不是 Windows Volatility 插件证据。

## 相关页面

- 专题入口：[../README.md](../README.md)
- 机制长文：[../机制与源码拆解.md](../机制与源码拆解.md)
- 文中引用的来源登记：[../../../参考资料/来源说明/红队与对抗/内存取证与痕迹.md](../../../../参考资料/来源说明/红队与对抗/内存取证与痕迹.md)
- 检测映射：[../检测映射.md](../检测映射.md)

<!-- kb-navigation:start -->

- [microsoft-avml/](microsoft-avml/README.md)
- [microsoft-sdk-api-memory/](microsoft-sdk-api-memory/)
- [microsoft-win32-memory/](microsoft-win32-memory/)
- [volatility3/](volatility3/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
