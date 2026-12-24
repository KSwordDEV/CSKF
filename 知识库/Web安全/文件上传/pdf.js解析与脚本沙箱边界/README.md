# PDF.js 解析与脚本沙箱边界

本专题以 Mozilla pdf.js 仓库（标签 `v6.5.438`，轻量标签直接指向提交 `0a4153349dc473ba950fc17941c5ca7eda43c1de`，提交时间 2026-10-31）为样本，拆解从 PDF 字节进入 `getDocument` 到页面求值、渲染传输与表单脚本执行的机制链路：文档头与 `startxref`/线性化、`XRef` 表与交叉引用流、对象流与全文恢复索引、`Lexer`/`Parser` 词法与语法、流长度扫描与内联图、Flate/LZW/ASCII85/ASCIIHex/RunLength/Predictor/Crypt/CCITT/JPX/JBIG2/JPEG 等过滤器、`Font`/CFF/Type1/CMap 与 `PDFImage`/`JpegImage`/`GlobalImageCache`、内容流操作符表与 `TimeSlotManager`、`getDocument`/`PDFWorker`/`WorkerTransport`/`RendererWorker` 与 `MessageHandler` 的消息流边界、`Sandbox` 与 `scripting_api` 的全局暴露/方法白名单/参数封送/异常回传/userActivation/定时器与重入限制、`pdf_scripting_manager.js` 的宿主白名单，以及测试文本中的静态边界证据。重点不在于“如何显示一份 PDF”，而在于“不可信 PDF 与嵌入脚本进入这条链路时，哪些边界由解析器、过滤器、字体与图像解码器、资源缓存、消息协议、沙箱桥接与宿主白名单分别承担，哪些只能落到外部观测与隔离策略上”。

内容全部来自公开仓库固定提交的源码、文档、测试与元数据文本的静态阅读和本地哈希校验。未安装、未编译、未启动或执行 pdf.js、Node.js、npm、gulp、浏览器、QuickJS、WASM 字节码、测试套件或任何载荷；未运行任何 PDF 解析、渲染、worker 通信或脚本沙箱流程。核对的是上游文件字节与 SHA-256，不是运行结果；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（16 章）：专题定位/固定版本/静态边界、仓库取舍/归档分组/总体架构、文档头与 `startxref`/线性化、XRef 表/流/对象流与增量更新恢复、词法与语法解析器、流长度与过滤器链、字体/CFF/Type1/CMap、图像解码与 JPEG/位图、对象缓存与资源释放、页面求值与内容流操作符、显示 API/渲染工作者/消息流、脚本沙箱与全局暴露、参数封送/异常回传/超时/重入、表单/事件/动作与 userActivation、测试文本证据、检测衔接与已知缺口 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、每篇节选数与覆盖文件/行号范围、与主文章节对应、使用说明与复验方法 |
| [拆解注释/01-文档结构与交叉引用解析注释.md](拆解注释/01-文档结构与交叉引用解析注释.md) | 文档头签名、空流拒绝、`startXRef` 线性化捷径、页面缓存与首末页校验、`XRef` 表/流/恢复索引/引用获取、基础原语、`BasePdfManager`/`NetworkPdfManager`、Worker 终止与 `Catalog.cleanup`（24 处节选） |
| [拆解注释/02-词法语法与流过滤器边界注释.md](拆解注释/02-词法语法与流过滤器边界注释.md) | `Parser` 状态、对象语法与流长度扫描、`makeStream`/`makeFilter`、`Lexer` 数值/字符串/名称/十六进制/对象与线性化校验、`Stream`/`BaseStream`/`DecodeStream`、Flate/LZW/ASCII85/ASCIIHex/RunLength/Predictor/Crypt/CCITT/JPX/JBIG2/JPEG 过滤器（28 处节选） |
| [拆解注释/03-字体图像解码与缓存资源注释.md](拆解注释/03-字体图像解码与缓存资源注释.md) | 字体标志与 Type3 编译上限、`Font` 构造/系统字体回退/表修复/`_charToGlyph`、`compileGlyf`、CFF/Type1 解释器限制与解密、CMap 映射预算、`PDFImage`/`createImageData`/`JpegImage`/`GlobalImageCache`（27 处节选） |
| [拆解注释/04-页面求值显示接口与工作者消息边界注释.md](拆解注释/04-页面求值显示接口与工作者消息边界注释.md) | 求值默认选项、`TimeSlotManager`、操作符表与 `read` 参数上限、注释与默认外观求值、`getDocument` 参数归一化、加载任务与 `PDFWorker` 生命周期、`WorkerTransport` 销毁、渲染工作者与代理、网络范围请求、`MessageHandler` 流协议（28 处节选） |
| [拆解注释/05-脚本沙箱表单动作与测试证据注释.md](拆解注释/05-脚本沙箱表单动作与测试证据注释.md) | `Sandbox` 创建与桥接、外部函数表、`initSandbox` 全局暴露、公开 API 伪装、`App` 激活与定时器、事件分派与计算链、`Doc` 生命周期动作、`Field` 动作与异常、宿主命令白名单、`GenericScripting` 及五组测试文本（28 处节选） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、核心日志/结果/文件/网络证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `v6.5.438`（轻量标签）与提交 `0a415334…`、Apache-2.0 许可、选取与排除范围、7 个分组体量、90 个归档文件的完整清单（路径/字节/行数）、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `pdfjs-v6.5.438/src/core/document.js`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/pdf.js解析与脚本沙箱边界.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～2 章，建立共同前提：上游为 `mozilla/pdf.js` 标签 `v6.5.438`（轻量标签，`git cat-file -t v6.5.438` 返回 `commit`，解引用提交 `0a4153349dc473ba950fc17941c5ca7eda43c1de`，提交作者 Jonas Jenwald `<jonas.jenwald@gmail.com>`，提交者 GitHub `<noreply@github.com>`，作者与提交时间 `2026-10-31T22:49:42+01:00`，提交消息 `Merge pull request #22371 from andrewfader/stream-reader-cancel-errored`，取得日期 2026-12-22）；`package.json` 没有 `version` 字段，版本线索来自 `pdfjs.config` 的 `versionPrefix: "6.5."`、`stableVersion: "6.4.299"` 与 `baseVersion: "289cb1db0aee12247b79493094675c647bd44798"`；根目录 [LICENSE](上游原文/pdfjs-v6.5.438/LICENSE) 为 Apache License 2.0 全文（10,174 字节、177 行）；固定提交下仓库共 2,713 个 blob、0 个非 blob、189,058,060 字节、2,710,318 行，合规候选 1,471 个，专题归档 90 个文件、1,878,976 字节、62,550 行，未归档 2,623 个 blob 仅登记；90 个文件分组为根目录、许可、文档与入口元数据 7 个 / 34,205 字节 / 870 行，文档结构、交叉引用与解析器 12 个 / 305,726 字节 / 10,613 行，过滤器与流解码边界 12 个 / 56,017 字节 / 1,850 行，字体与图像解码边界 14 个 / 437,139 字节 / 13,735 行，页面求值、渲染/显示 API 与 worker 消息边界 14 个 / 612,986 字节 / 20,294 行，脚本 API 沙箱、表单与动作 20 个 / 159,905 字节 / 6,731 行，测试文本 11 个 / 272,998 字节 / 8,457 行；单文件最大 `src/core/annotation.js`（179,282 字节、5,991 行）；整体链路为“Display `getDocument` 与 `PDFDocumentLoadingTask` → `PDFWorker`/`MessageHandler` → 工作者 `createDocumentHandler` 与 `PdfManager.initDocument` → `PDFDocument`/`XRef`/`Parser`/`Lexer` → 流与过滤器 → 字体/图像/内容流求值 → 渲染工作者执行 → 脚本沙箱与表单动作”。
2. 读第 3～5 章，对照 [01 注释](拆解注释/01-文档结构与交叉引用解析注释.md)：`PDF_HEADER_SIGNATURE` 与 `find` 的双向 1024 字节窗口、`PDFDocument` 对空流的 `InvalidPDFException`、`startXRef` getter 的线性化捷径与尾部 `startxref` 回退、`checkHeader` 的 7 字节容忍与 `checkFirstPage`/`checkLastPage` 回退；`XRef.parse` 在恢复模式输出 “Indexing all PDF objects” 并调用 `indexObjects`，`readXRefTable` 用 `#entries[first + i] ??= entry` 保留先读条目，`readXRefStream` 支持 type 0/1/2 并以非位运算处理大于 2^31 的偏移，`readXRef` 用 `startXRefParsedCache` 防止循环并把 `/XRefStm`、`/Prev` 入队，`fetch` 用 `#pendingRefs` 返回 `CIRCULAR_REF`，`fetchUncompressed`/`fetchCompressed` 分别处理代次回退与 `/ObjStm` 偏移校验；`BasePdfManager.initDocument` 顺序为 `checkHeader`、`parseStartXRef`、`parse(recoveryMode)`、`checkFirstPage`、`checkLastPage`，`worker.js` 的 `Cleanup`/`CleanupPage`/`Terminate` 与 `Catalog.cleanup` 清理字体、CMap、标准字体、系统字体与全局图像缓存。
3. 读第 5～6 章，对照 [02 注释](拆解注释/02-词法语法与流过滤器边界注释.md)：`Parser` 的 `buf1`/`buf2` 前瞻与 `tryShift` 对 `MissingDataException` 的重抛，`#findStreamLength` 的 2048 字节扫描块与 `endstream` 变体容错，`makeStream` 的整数 `/Length` 与 `Missing endstream command.`，`makeFilter` 的空流告警 `Empty "name" stream.`、支持编码清单与 `Invalid stream` 回退 `NullStream`；`Lexer` 的数值、字符串、名称 `#` 转义与大于 127 告警、十六进制奇数位补零、注释跳过、128 字节命令上限与 `BI` 的 `beginInlineImagePos`；`DecodeStream` 的 `minBufferLength = 512` 与倍增缓冲、`StreamsSequenceStream` 的 `0x0a` 分隔，以及 `FlateStream` 的 1024/16384 阈值与 zlib 头检查、`LZWStream` 的 4096 字典上限、`PredictorStream` 只接受 2 与 10～15、`DecryptStream` 的 512 字节分块和各图像过滤器的分派。
4. 读第 7～8 章，对照 [03 注释](拆解注释/03-字体图像解码与缓存资源注释.md)：`fonts_utils.js` 的 `SEAC_ANALYSIS_ENABLED`、`FontFlags` 与 `MAX_SIZE_TO_COMPILE = 1000`，`fonts.js` 的 `PDF_GLYPH_SPACE_UNITS = 1000`、`#charsCache`/`#glyphCache`、空字体回退 `fallbackToSystemFont`、`checkAndRepair` 的 `VALID_TABLES` 与 `head` 校验和清零、`_charToGlyph` 的 `cMap`/`seac`/私有区处理与 `ErrorFont`；`compileGlyf` 的 `visitedGlyphs` 防递归，`cff_parser.js` 的嵌套 10/token 64M/栈 48/FDArray 256 与 “Charstring exceeds the execution limits.”，`type1_parser.js` 的嵌套 16/长度 65535 与 eexec/字符解密密钥，`cmap.js` 的 `MAX_MAP_RANGE = 2 ** 24 - 1` 与预算报错；`PDFImage` 的宽高/位深校验、`SMask`/`Mask` 递归、`createImageData` 的直通与缩放分支，`JpegImage` 的分量上限、`canUseImageDecoder` 的 SOF/EXIF/分量规则，以及 `GlobalImageCache` 的 2 页阈值、10 张与 5000 万字节上限。
5. 读第 9～10 章，对照 [04 注释](拆解注释/04-页面求值显示接口与工作者消息边界注释.md)：`DefaultPartialEvaluatorOptions` 冻结默认值、`TimeSlotManager` 的 20 毫秒/100 次检查、`EvaluatorPreprocessor.opMap` 的参数规格与保留前缀、`read` 的 `MAX_INVALID_PATH_OPS = 10` 与 33 参数上限及 `FormatError("Too many arguments")`、`Annotation.getOperatorList` 的无外观回退与 `OPS.beginAnnotation`/`OPS.endAnnotation`、`DefaultAppearanceEvaluator.parse` 的 “parseDefaultAppearance - ignoring errors”；显示层 `getDocument` 的 `rangeChunkSize` 65536 与 `isOffscreenCanvasSupported`/`disableFontFace`/`enableXfa` 等默认值、`PDFDocumentLoadingTask.destroy` 的销毁顺序、`PDFWorker` 的端口独占与 `LoopbackPort` 回退、`WorkerTransport.destroy` 与 `startCleanup`、`RendererWorker` 的 `PARTIAL_FRAME_TIME = 500` 与帧转移、`RendererWorkerProxy` 的 5000 毫秒端口超时、`Network` 的 200/206 与 `Content-Range` 校验、`MessageHandler` 的 `wrapReason`/`sendWithStream`/八类流消息。
6. 读第 12～14 章，对照 [05 注释](拆解注释/05-脚本沙箱表单动作与测试证据注释.md)：`Sandbox.create` 的 `initSandbox` 最后一行与 `ccall("init", …)`/`cwrap("commFun", …)`、失败 `nukeSandbox` 与 “Cannot start sandbox”；`createSandboxExternals` 的 null 原型表、`callbackId === 0` 的 userActivation 定时器替换、12 字段 `parseURL` 与 `CustomEvent("updatefromsandbox")`；`initSandbox` 对 `pdfjsScripting`/`callExternalFunction` 的删除、`globalEval` 捕获、字段装配与 `app`/`color`/`console`/`util`/`GlobalConstants`/`Doc` 属性镜像、`useNativeToStringForPublicFunctions` 的公开函数伪装；`App` 对 `Map`/`WeakMap`/`FinalizationRegistry` 方法的预捕获、`setTimeOut`/`setInterval` 的弱映射与终结器清理、`alert`/`execMenuItem` 消耗 userActivation；`EventDispatcher` 的 `Open`、`Keystroke`/`Blur`/`Focus`/`Validate`/`Action` 分派与 `calculateNow` 的 `#isCalculating` 重入保护；`Doc` 的 `InfoProxyHandler` 只读 `info`、`#initActions` 的 `dontRun` 集合与 `disableSaving`、`#dispatchDocEvent` 的 `WillPrintFinished`/`WillSaveFinished`；`Field.#runActions` 的异常前缀、`pdf_scripting_manager.js` 的无 id 命令白名单与 `data-element-id` 分派、`#destroyScripting` 的 1000 毫秒竞速与 “Scripting destroyed.”；`GenericScripting` 的 `setTimeout(..., 0)` 派发与 `nukeSandbox`。
7. 读 [检测映射.md](检测映射.md)。先看开头的“未执行、未实测，不构成可部署的 Sigma、YARA、Suricata 或 SIEM 规则”声明，再按第 1～3 节核对观测层次、配置字段与输出判据，按第 4 节 C1～C9 行为链检查每类的静态依据、观测方向与盲区，按第 5 节整理审计字段与指标。第 6 节仅是查询与验证方向的文字草稿，不是可部署规则；第 7 节的隔离验证设计未执行。
8. 需要核对原文或追溯缺口时，从 [上游原文/README.md](上游原文/README.md) 进入，按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验 90 个文件；未归档的 2,623 个 blob（`test/pdfs/` 样本、`external/quickjs/` 等外部依赖、`src/` 未选模块、Viewer 其余资源与测试）及已知缺口见[来源说明](../../../参考资料/来源说明/红队与对抗/pdf.js解析与脚本沙箱边界.md)。[拆解注释/README.md](拆解注释/README.md) 提供五篇注释的覆盖行号对照与复验方法。

## 证据状态

- 静态来源：GitHub 仓库 `mozilla/pdf.js` 标签 `v6.5.438`（轻量标签，直接指向提交 `0a4153349dc473ba950fc17941c5ca7eda43c1de`，提交时间 2026-10-31）的 90 个选定文件（根目录、许可、文档与入口元数据 7 个；文档结构、交叉引用与解析器 12 个；过滤器与流解码边界 12 个；字体与图像解码边界 14 个；页面求值、渲染/显示 API 与 worker 消息边界 14 个；脚本 API 沙箱、表单与动作 20 个；测试文本 11 个），共 1,878,976 字节、62,550 行，单文件最大 `src/core/annotation.js`（179,282 字节、5,991 行），逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（清单自身 90 行、9,546 字节，SHA-256 为 `440b3330af73e2490c8b94102a20fdc082bc7b83cc871837bb1f106403ce4c9c`，首行为 `47edbf155bf742e059dfb3ea25051864ad87aa02e1ba5a36e07c6d341fbf9eec  pdfjs-v6.5.438/.github/SECURITY.md`，末行为 `77a99dc5ce8737ec9e5fceedea9e09440d394a755c87901c9cc09c0985b3c4a3  pdfjs-v6.5.438/web/pdf_scripting_manager.js`）。行号均相对 `上游原文/pdfjs-v6.5.438/` 中的固定提交文件。
- 源码分析：机制主文（16 个二级章节，9,129 汉字不含代码块）、五篇逐段注释（共 135 处上游原文精确节选，覆盖 54 个归档文件，代码字符未改动）与检测映射中的调用链、字段、默认值、分支、消息与差异均来自上述归档文件；所有解析、恢复索引、过滤器解码、字体/图像解码、内容流求值、worker 消息、沙箱桥接与表单动作语义属于静态推演，**未执行验证**。
- 本机实测：无。未安装或运行 pdf.js、Node.js、npm、gulp、浏览器、QuickJS、WASM 字节码、测试套件或任何 PDF 样本/载荷，未执行任何解析、渲染、worker 通信、沙箱或测试命令，未访问任何外部服务（仅从 GitHub 浅克隆固定标签并读取 Git 对象，以及本地文件哈希与 Markdown 自检）。
- 已知缺口：未选的 2,623 个 blob（`test/pdfs/` 1,545 个样本与其余 70 个单元测试、`test/benchmarks/` 27 个、`test/integration/` 28 个、`test/font/` 10 个、`external/` 304 个含 `external/quickjs/` 5 个仅登记文件、`src/` 151 个未选模块、`web/images/` 83 个与 Viewer 其余 JS/CSS/HTML、`l10n/` 114 个、`examples/` 45 个、`extensions/` 16 个、`.github/` 未归档 36 个、`docs/` 未归档 11 个、根目录未归档 23 个）未归档或未逐文件核对；QuickJS/WASM 产物与 `web/wasm/quickjs-eval.js` 不在归档内；浏览器 `ImageDecoder`、`OffscreenCanvas`、WebGPU、Worker 时序、`FinalizationRegistry` 回收与 userActivation 到期行为未实测；未做上游历史版本 diff，版本判断仅限当前 `v6.5.438` 快照。详见[机制与源码拆解.md](机制与源码拆解.md) 第 16 章、[检测映射.md](检测映射.md) 第 7 节与[来源说明](../../../参考资料/来源说明/红队与对抗/pdf.js解析与脚本沙箱边界.md)。

## 来源与许可摘要

- 上游：<https://github.com/mozilla/pdf.js>，标签 `v6.5.438`（轻量标签，`git cat-file -t v6.5.438` 返回 `commit`，解引用提交 `0a4153349dc473ba950fc17941c5ca7eda43c1de`，提交作者 Jonas Jenwald `<jonas.jenwald@gmail.com>`，提交者 GitHub `<noreply@github.com>`，作者与提交时间 `2026-10-31T22:49:42+01:00`，提交消息 `Merge pull request #22371 from andrewfader/stream-reader-cancel-errored`），取得日期 2026-12-22。根目录 [LICENSE](上游原文/pdfjs-v6.5.438/LICENSE) 为 Apache License 2.0 全文（10,174 字节、177 行）；`package.json` 声明 `"license": "Apache-2.0"` 且无 `version` 字段；`pdfjs.config` 给出 `versionPrefix: "6.5."`、`stableVersion: "6.4.299"` 与 `baseVersion: "289cb1db0aee12247b79493094675c647bd44798"`。`README.md`、`.github/SECURITY.md`、`docs/contents/getting_started/index.md`、源码与测试文本等保留上游原文，未改动任何字符。
- 归档：`上游原文/pdfjs-v6.5.438/` 共 90 个文件、1,878,976 字节、62,550 行，单文件最大 `src/core/annotation.js`（179,282 字节、5,991 行），全部小于 5 MiB。全部通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，未复制工作区副本，未检出 Git 历史；90 个文件全部为 LF 换行、无 CR、以 LF 结尾，均为 UTF-8 文本、不含 NUL，无末尾换行的文件数为 0。
- 仅登记未复制：2,623 个未选 blob（`test/pdfs/` 测试样本、其余单元测试、第三方 CMap/标准字体/QuickJS 等 `external/` 内容、未选 `src/` 模块、Viewer 资源、多语言文本、示例、扩展、CI 与构建配置等）以及构建/运行时工具链（Node.js、npm、gulp、浏览器、QuickJS/WASM 产物等）；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/pdf.js解析与脚本沙箱边界.md)。
- 本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、上游原文 README、来源说明）按项目约定采用 MIT；上游原文保持原样，未改动，其 Apache-2.0 条款与自写文档许可分别适用。
- 更完整的发布者、选定/排除范围、校验记录与引用入口见[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与[来源说明](../../../参考资料/来源说明/红队与对抗/pdf.js解析与脚本沙箱边界.md)。

## 相邻目录

- 上级导航：[文件上传](../README.md)、[Web安全](../../README.md)
- 相邻专题：[Pillow 图像解码与资源边界](../Pillow图像解码与资源边界/README.md)（同为不可信文件解析与资源上限问题，可与图像解码、缓存阈值和测试文本边界对照）
- 相邻专题：[libarchive 归档解析与提取边界](../libarchive归档解析与提取边界/README.md)（同为容器/文档解析与恢复容错问题，可与 XRef 恢复索引、流长度和资源释放对照）
- 相邻专题：[Jinja 模板渲染与沙箱边界](../../模板与反序列化/Jinja模板渲染与沙箱边界/README.md)（同为表达式求值与沙箱边界，可与 `scripting_api` 全局暴露、方法白名单和 userActivation 对照）
- 相邻专题：[RE2 正则引擎与线性时间匹配边界](../../编码与解析/RE2正则引擎与线性时间匹配边界/README.md)（同为解析器输入边界与错误文本可观测性主题，可与词法/语法解析和参数上限对照）
- 相邻专题：[PyYAML 解析与标签构造边界](../../编码与解析/PyYAML解析与标签构造边界/README.md)（同为不可信文本解析与构造面边界，可与对象语法和恢复扫描对照）

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
