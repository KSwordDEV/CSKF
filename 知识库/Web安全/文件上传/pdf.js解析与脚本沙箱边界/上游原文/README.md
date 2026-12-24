# 上游原文说明：PDF.js 解析与脚本沙箱边界（v6.5.438）

本目录存放 pdf.js 固定标签 `v6.5.438`（提交 `0a4153349dc473ba950fc17941c5ca7eda43c1de`）中经选择的 90 个文本文件原文，供专题的机制拆解、注释与检测映射录引用。所有文件均按 `git cat-file blob HEAD:<path>` 逐字节复制，未修改任何字符；完整清单与哈希见同目录下的 `SHA256SUMS.txt`，分组与主题说明见 [../README.md](../README.md)。本说明与全部统计均来自静态阅读和本地文本校验：未安装、未编译、未启动或执行 pdf.js、Node.js、浏览器、测试或任何载荷，未运行任何解析、渲染或沙箱流程，结论未执行、未实测。

## 固定版本与许可

| 项目 | 值 |
| --- | --- |
| 上游仓库 | `https://github.com/mozilla/pdf.js` |
| 标签 | `v6.5.438`（轻量标签：`git cat-file -t v6.5.438` 返回 `commit`，无独立标签对象） |
| 固定提交 | `0a4153349dc473ba950fc17941c5ca7eda43c1de`（`v6.5.438^{}` 与 `HEAD` 均指向该提交） |
| 提交作者 | Jonas Jenwald `<jonas.jenwald@gmail.com>` |
| 提交者 | GitHub `<noreply@github.com>` |
| 作者/提交时间 | `2026-10-31T22:49:42+01:00` |
| 提交主题 | `Merge pull request #22371 from andrewfader/stream-reader-cancel-errored` |
| 取得日期 | 2026-12-22 |
| 许可 | Apache License 2.0（根 `LICENSE` 全文 10,174 字节、177 行，已归档；`package.json` 声明 `"license": "Apache-2.0"`） |

- 版本线索：`package.json` 没有 `version` 字段；`pdfjs.config` 给出 `versionPrefix: "6.5."`、`stableVersion: "6.4.299"` 与 `baseVersion: "289cb1db0aee12247b79493094675c647bd44798"`，固定标签 `v6.5.438` 与该前缀对应。
- 运行时声明：`package.json` 的 `engines` 要求 Node.js 为 `>=22.22.3 || >=24.15.0 || >=26.0`，本专题未安装或运行任何 Node.js 与构建工具。
- 安全报告：已归档的 `.github/SECURITY.md` 说明库与 Firefox PDF Viewer 漏洞通过 Bugzilla 私下报告，Chrome 扩展漏洞通过 GitHub Security Advisory 报告，不在公开 Issue 披露。
- 权威入口文档：已归档的 [README.md](pdfjs-v6.5.438/README.md) 与 [docs/contents/getting_started/index.md](pdfjs-v6.5.438/docs/contents/getting_started/index.md) 介绍 Core、Display、Viewer 三层 API 与构建、CDN、测试入口。

## 全树与归档统计

- 固定提交全树：2713 个 blob、0 个非 blob 对象，合计 189,058,060 字节、2,710,318 行。
- 全树异常项：含 CR 的文件 1013 个、空文件 0 个、大于等于 5 MiB 的文件 7 个、含 NUL 的文件 1099 个、非 UTF-8 文件 1216 个、无末尾换行的文件 405 个。
- 全树合规候选（无 CR、非空、小于 5 MiB、无 NUL、合法 UTF-8）共 1471 个；本次归档其中 90 个，未归档 2623 个。
- 归档文件：90 个，合计 1,878,976 字节、62,550 行；全部为合法 UTF-8、无 CR、无 NUL、非空、小于 5 MiB，无末尾换行的文件 0 个（全部以 LF 结尾）。
- 单文件体量最大者：`src/core/annotation.js`（179,282 字节、5,991 行）。

### 全树顶层分布与归档覆盖

| 顶层目录/根目录 | 全树文件数 | 已归档 | 未归档 |
| --- | ---: | ---: | ---: |
| `test` | 1728 | 11 | 1717 |
| `external` | 304 | 0 | 304 |
| `src` | 222 | 71 | 151 |
| `web` | 208 | 2 | 206 |
| `l10n` | 114 | 0 | 114 |
| `examples` | 45 | 0 | 45 |
| `.github` | 37 | 1 | 36 |
| `(根目录)` | 27 | 4 | 23 |
| `extensions` | 16 | 0 | 16 |
| `docs` | 12 | 1 | 11 |

未归档文件按扩展名排序前 20 项：`pdf` 1079、`link` 462、`js` 418、`bcmap` 168、`ftl` 113、`svg` 85、`mjs` 64、`css` 45、`(无扩展名)` 38、`html` 29、`yml` 27、`png` 24、`md` 22、`json` 11、`pfb` 10、`sh` 4、`ttf` 4、`txt` 4、`wasm` 4、`mts` 3。

## 选取与排除

选取原则如下：

1. 围绕“文档读取—词法/语法解析—过滤器与对象读取—字体/图像解码—页面求值与渲染—沙箱与表单动作”主链路选取源码，优先保留包含边界检查、计数器、限制常量、清理路径与消息协议的模块。
2. 保留根目录许可、入口说明、包元数据、安全报告指引与 Display 入口，用于固定身份、许可与公开面。
3. 选取与上述主链路直接相关的单元测试文本，作为静态语义与边界期望的文本证据，不代表曾经运行这些测试。
4. 对于巨大的 PDF 样本、图形资源、多语言文本、第三方 CMap/字体与构建产物，只保留不影响主线理解的统计与说明，不归档全文。

未归档的 2623 个文件分布如下：

- `test/pdfs/` 有 1545 个文件（未归档 1545 个），包含大量真实世界与回归样本 PDF，也包括全树中 5 个超过 5 MiB 的 PDF 样本，未逐个归档。
- `test/unit/` 共 81 个文件（未归档 70 个），其余单元测试文本未归档；`test/benchmarks/`、`test/integration/`、`test/font/` 均未归档。
- `external/` 共 304 个文件均未归档，包括 `external/bcmaps/` 170 个、`external/builder/` 68 个、`external/standard_fonts/` 17 个、`external/openjpeg/`、`external/jbig2/`、`external/qcms/` 各 6 个，以及 `external/quickjs/` 5 个文件（仅登记路径与数量，未归档、未展开分析）。
- `src/` 共 222 个文件，归档 71 个、未归档 151 个；其中 `src/core/` 归档 41 个、`src/display/` 归档 7 个、`src/shared/` 归档 4 个、`src/scripting_api/` 归档全部 15 个，另有入口 `src/pdf.js`、`src/pdf.sandbox.js`、`src/pdf.sandbox.external.js`、`src/pdf.scripting.js` 。未归档侧包含 XFA、编辑器、图像缩放、glyphlist、charsets、data_builder、brotli_stream 等模块。
- `web/` 归档 2 个脚本管理与通用桥接文件；`web/images/` 83 个图片、Viewer 其余 JS/CSS/HTML 均未归档。
- `l10n/` 114 个文件（README 与 113 种语言）、`examples/` 45 个、`extensions/` 16 个。
- `.github/` 共 37 个文件（归档安全指引 1 个、未归档 36 个），包含 21 个工作流、脚本与模板；根目录未归档包括 `package-lock.json`、`gulpfile.mjs`、`tsconfig.json`、`.gitignore`、`AGENTS.md` 等构建与仓库配置。
- 全树中大于等于 5 MiB 的 7 个文件为 `test/bidi/BidiCharacterTest.txt`、`test/bidi/BidiTest.txt` 与 5 个 `test/pdfs/` 样本（`22060_A1_01_Plans.pdf`、`issue12841_reduced.pdf`、`issue19517.pdf`、`issue3188.pdf`、`issue9262_reduced.pdf`），均未归档。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录、许可、文档与入口元数据 | 7 | 34,205 | 870 |
| 文档结构、交叉引用与解析器 | 12 | 305,726 | 10,613 |
| 过滤器与流解码边界 | 12 | 56,017 | 1,850 |
| 字体与图像解码边界 | 14 | 437,139 | 13,735 |
| 页面求值、渲染/显示 API 与 worker 消息边界 | 14 | 612,986 | 20,294 |
| 脚本 API 沙箱、表单与动作 | 20 | 159,905 | 6,731 |
| 测试文本 | 11 | 272,998 | 8,457 |
| 合计 | 90 | 1,878,976 | 62,550 |

## 校验文件说明

[SHA256SUMS.txt](SHA256SUMS.txt) 共 90 行、9,546 字节，文件自身的 SHA-256 为 `440b3330af73e2490c8b94102a20fdc082bc7b83cc871837bb1f106403ce4c9c`。

- 格式：每行 `<sha256>  <tagdir>/路径>`，哈希与路径之间为两个空格，路径相对 `上游原文/` 目录，前缀为 `pdfjs-v6.5.438/`。
- 排序：按路径字符串的 Unicode 码点升序排列，共 90 行。
- 编码：UTF-8 无 BOM、LF 换行、末尾有换行；不包含 `README.md` 与 `SHA256SUMS.txt` 自身。

首行：

```text
47edbf155bf742e059dfb3ea25051864ad87aa02e1ba5a36e07c6d341fbf9eec  pdfjs-v6.5.438/.github/SECURITY.md
```

末行：

```text
77a99dc5ce8737ec9e5fceedea9e09440d394a755c87901c9cc09c0985b3c4a3  pdfjs-v6.5.438/web/pdf_scripting_manager.js
```

静态校验时对 90 个文件重新计算 SHA-256 并逐行比对，同时确认每个文件为合法 UTF-8、无 CR、无 NUL、非空、小于 5 MiB、以 LF 结尾；该校验仅读取文本与字节，未执行任何上游代码。

## 完整文件清单

### 1. 根目录、许可、文档与入口元数据

| 路径（相对 tagdir） | 字节数 | 行数 |
| --- | ---: | ---: |
| `LICENSE` | 10,174 | 177 |
| `README.md` | 9,834 | 239 |
| `package.json` | 1,965 | 66 |
| `pdfjs.config` | 121 | 5 |
| `.github/SECURITY.md` | 1,200 | 26 |
| `docs/contents/getting_started/index.md` | 5,513 | 126 |
| `src/pdf.js` | 5,398 | 231 |

### 2. 文档结构、交叉引用与解析器

| 路径（相对 tagdir） | 字节数 | 行数 |
| --- | ---: | ---: |
| `src/core/pdf_manager.js` | 6,804 | 245 |
| `src/core/xref.js` | 33,185 | 1,072 |
| `src/core/document.js` | 69,211 | 2,415 |
| `src/core/parser.js` | 44,354 | 1,450 |
| `src/core/primitives.js` | 11,334 | 501 |
| `src/core/stream.js` | 2,212 | 97 |
| `src/core/base_stream.js` | 3,689 | 168 |
| `src/core/object_loader.js` | 4,776 | 153 |
| `src/core/chunked_stream.js` | 15,258 | 539 |
| `src/core/catalog.js` | 60,103 | 2,063 |
| `src/core/core_utils.js` | 21,029 | 780 |
| `src/core/worker.js` | 33,771 | 1,130 |

### 3. 过滤器与流解码边界

| 路径（相对 tagdir） | 字节数 | 行数 |
| --- | ---: | ---: |
| `src/core/flate_stream.js` | 16,870 | 488 |
| `src/core/lzw_stream.js` | 4,689 | 143 |
| `src/core/ascii_85_stream.js` | 2,364 | 95 |
| `src/core/ascii_hex_stream.js` | 2,280 | 79 |
| `src/core/run_length_stream.js` | 1,940 | 59 |
| `src/core/predictor_stream.js` | 6,675 | 234 |
| `src/core/decode_stream.js` | 6,856 | 254 |
| `src/core/decrypt_stream.js` | 1,515 | 55 |
| `src/core/ccitt_stream.js` | 2,187 | 79 |
| `src/core/jpx_stream.js` | 1,881 | 68 |
| `src/core/jbig2_stream.js` | 2,927 | 104 |
| `src/core/jpeg_stream.js` | 5,833 | 192 |

### 4. 字体与图像解码边界

| 路径（相对 tagdir） | 字节数 | 行数 |
| --- | ---: | ---: |
| `src/core/fonts.js` | 126,264 | 3,856 |
| `src/core/font_renderer.js` | 27,244 | 947 |
| `src/core/fonts_utils.js` | 14,204 | 406 |
| `src/core/cff_parser.js` | 69,456 | 2,185 |
| `src/core/cff_font.js` | 4,618 | 144 |
| `src/core/type1_parser.js` | 34,579 | 1,093 |
| `src/core/type1_font.js` | 13,819 | 458 |
| `src/core/cmap.js` | 16,665 | 696 |
| `src/core/encodings.js` | 18,279 | 301 |
| `src/core/to_unicode_map.js` | 2,309 | 103 |
| `src/core/image.js` | 44,079 | 1,452 |
| `src/core/jpg.js` | 44,288 | 1,432 |
| `src/core/image_utils.js` | 9,303 | 386 |
| `src/core/unicode.js` | 12,032 | 276 |

### 5. 页面求值、渲染/显示 API 与 worker 消息边界

| 路径（相对 tagdir） | 字节数 | 行数 |
| --- | ---: | ---: |
| `src/core/evaluator.js` | 178,015 | 5,546 |
| `src/core/annotation.js` | 179,282 | 5,991 |
| `src/core/default_appearance.js` | 15,007 | 495 |
| `src/display/api.js` | 115,625 | 3,630 |
| `src/display/worker_options.js` | 2,832 | 113 |
| `src/display/transport_stream.js` | 6,508 | 257 |
| `src/display/renderer_worker.js` | 19,106 | 601 |
| `src/display/renderer_worker_proxy.js` | 18,806 | 700 |
| `src/display/network.js` | 10,602 | 385 |
| `src/display/display_utils.js` | 10,637 | 409 |
| `src/shared/message_handler.js` | 15,989 | 557 |
| `src/shared/util.js` | 31,111 | 1,243 |
| `src/shared/scripting_utils.js` | 2,920 | 128 |
| `src/shared/base_pdf_stream.js` | 6,546 | 239 |

### 6. 脚本 API 沙箱、表单与动作

| 路径（相对 tagdir） | 字节数 | 行数 |
| --- | ---: | ---: |
| `src/pdf.sandbox.js` | 4,163 | 152 |
| `src/pdf.sandbox.external.js` | 5,015 | 181 |
| `src/pdf.scripting.js` | 848 | 20 |
| `src/scripting_api/aform.js` | 14,588 | 614 |
| `src/scripting_api/app.js` | 14,138 | 674 |
| `src/scripting_api/app_utils.js` | 4,233 | 139 |
| `src/scripting_api/color.js` | 2,696 | 112 |
| `src/scripting_api/common.js` | 1,281 | 47 |
| `src/scripting_api/console.js` | 1,105 | 47 |
| `src/scripting_api/constants.js` | 5,056 | 208 |
| `src/scripting_api/doc.js` | 27,104 | 1,415 |
| `src/scripting_api/event.js` | 10,380 | 367 |
| `src/scripting_api/field.js` | 21,988 | 857 |
| `src/scripting_api/fullscreen.js` | 2,668 | 149 |
| `src/scripting_api/initialization.js` | 5,890 | 221 |
| `src/scripting_api/print_params.js` | 3,385 | 179 |
| `src/scripting_api/thermometer.js` | 1,203 | 66 |
| `src/scripting_api/util.js` | 16,923 | 658 |
| `web/pdf_scripting_manager.js` | 15,172 | 556 |
| `web/generic_scripting.js` | 2,069 | 69 |

### 7. 测试文本

| 路径（相对 tagdir） | 字节数 | 行数 |
| --- | ---: | ---: |
| `test/unit/parser_spec.js` | 13,934 | 442 |
| `test/unit/primitives_spec.js` | 22,644 | 742 |
| `test/unit/stream_spec.js` | 9,259 | 244 |
| `test/unit/document_spec.js` | 27,817 | 795 |
| `test/unit/evaluator_spec.js` | 17,682 | 554 |
| `test/unit/scripting_spec.js` | 100,594 | 3,388 |
| `test/unit/scripting_utils_spec.js` | 2,207 | 70 |
| `test/unit/message_handler_spec.js` | 12,172 | 411 |
| `test/unit/cff_parser_spec.js` | 46,658 | 1,311 |
| `test/unit/jpeg_stream_spec.js` | 8,617 | 251 |
| `test/unit/metadata_spec.js` | 11,414 | 249 |

<!-- kb-navigation:start -->

- [pdfjs-v6.5.438/](pdfjs-v6.5.438/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
