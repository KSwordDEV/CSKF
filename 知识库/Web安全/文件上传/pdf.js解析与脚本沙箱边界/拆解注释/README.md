# 拆解注释索引：PDF.js 解析与脚本沙箱边界

本目录收录五篇上游源码拆解注释，依据 pdf.js 固定标签 `v6.5.438`（提交 `0a4153349dc473ba950fc17941c5ca7eda43c1de`），共计 135 处节选，覆盖 54 个不同的归档文件。每篇的代码块均由脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符，行号与路径均对应该固定提交。全部内容为静态阅读，未安装、未编译、未启动或执行 pdf.js、Node.js、浏览器、测试或任何载荷，结论未执行、未实测。

## 篇目与对应上游

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围 |
| --- | ---: | ---: | --- |
| [01 文档结构、交叉引用与对象读取](01-文档结构与交叉引用解析注释.md) | 24 | 6 | `src/core/catalog.js` L1279-1295；`src/core/document.js` L958-1012、L1035-1065、L1106-1157、L1161-1193、L1730-1770、L1793-1836；`src/core/pdf_manager.js` L48-102、L124-148、L201-243；`src/core/primitives.js` L18-80、L297-347、L401-460；`src/core/worker.js` L106-142、L1052-1099；`src/core/xref.js` L113-185、L230-324、L347-430、L472-555、L653-733、L735-830、L858-907、L909-964、L966-1049 |
| [02 词法语法、流长度与过滤器边界](02-词法语法与流过滤器边界注释.md) | 28 | 15 | `src/core/ascii_85_stream.js` L19-93；`src/core/ascii_hex_stream.js` L18-77；`src/core/base_stream.js` L100-168；`src/core/ccitt_stream.js` L21-77；`src/core/decode_stream.js` L27-112、L198-253；`src/core/decrypt_stream.js` L18-53；`src/core/flate_stream.js` L124-168；`src/core/jbig2_stream.js` L26-104；`src/core/jpeg_stream.js` L132-185；`src/core/jpx_stream.js` L24-67；`src/core/lzw_stream.js` L19-110；`src/core/parser.js` L53-71、L73-120、L121-200、L616-691、L693-738、L747-790、L800-878、L949-1024、L1025-1128、L1129-1178、L1195-1234、L1236-1358、L1378-1448；`src/core/predictor_stream.js` L20-50；`src/core/run_length_stream.js` L18-57；`src/core/stream.js` L19-84 |
| [03 字体、图像解码与缓存资源边界](03-字体图像解码与缓存资源注释.md) | 27 | 9 | `src/core/cff_parser.js` L37-46、L591-611、L613-720；`src/core/cmap.js` L201-260、L508-560、L566-621、L645-694；`src/core/font_renderer.js` L163-244；`src/core/fonts.js` L76-124、L1058-1120、L1121-1220、L1249-1419、L1421-1507、L3576-3692、L3836-3854；`src/core/fonts_utils.js` L29-41、L220-260；`src/core/image.js` L142-250、L251-395、L776-900；`src/core/image_utils.js` L195-270、L271-375；`src/core/jpg.js` L858-888、L1384-1429；`src/core/type1_parser.js` L24-36、L107-180、L395-452 |
| [04 页面求值、显示 API 与消息/流边界](04-页面求值显示接口与工作者消息边界注释.md) | 28 | 9 | `src/core/annotation.js` L1263-1330；`src/core/default_appearance.js` L38-98；`src/core/evaluator.js` L95-111、L204-225、L5267-5394、L5411-5507；`src/display/api.js` L228-348、L504-623、L2088-2190、L2220-2304、L2550-2597、L3169-3202；`src/display/network.js` L39-100、L107-155、L202-242；`src/display/renderer_worker.js` L110-170、L172-210、L328-430、L431-541；`src/display/renderer_worker_proxy.js` L38-120、L427-506、L508-540；`src/display/transport_stream.js` L39-118、L120-200；`src/shared/message_handler.js` L25-72、L112-172、L245-310、L408-534 |
| [05 脚本沙箱、表单动作与测试证据](05-脚本沙箱表单动作与测试证据注释.md) | 28 | 15 | `src/pdf.sandbox.external.js` L20-76、L77-180；`src/pdf.sandbox.js` L18-151；`src/pdf.scripting.js` L1-20；`src/scripting_api/app.js` L29-90、L160-240、L440-470、L614-663；`src/scripting_api/app_utils.js` L16-90、L91-139；`src/scripting_api/doc.js` L24-32、L184-216、L218-284；`src/scripting_api/event.js` L74-150、L150-247、L294-364；`src/scripting_api/field.js` L783-855；`src/scripting_api/initialization.js` L45-130、L131-218；`test/unit/cff_parser_spec.js` L837-874；`test/unit/message_handler_spec.js` L29-83；`test/unit/metadata_spec.js` L179-249；`test/unit/scripting_spec.js` L79-148、L1925-2043；`web/generic_scripting.js` L18-69；`web/pdf_scripting_manager.js` L90-140、L328-431、L508-553 |
| 合计 | 135 | 54 | 五篇合计覆盖 54 个不同归档文件 |

## 与主文的对应关系

| 篇目 | 主文对应小节 | 覆盖主题 |
| --- | --- | --- |
| 01 | 第 3、4、5、9、10 节 | 文档头、startxref、XRef 表/流与恢复索引、基础原语、管理器与清理 |
| 02 | 第 5、6、7 节 | 词法与语法、流长度与内联图、基础流与各过滤器 |
| 03 | 第 7、8 节 | 字体与字形编译、CFF/Type1 限制、CMap、图像解码与图像缓存 |
| 04 | 第 10、11 节 | 页面求值、注释与默认外观、显示 API、渲染工作者与消息流 |
| 05 | 第 12、13、14 节 | 脚本沙箱、全局暴露与消息白名单、表单动作与测试证据 |

## 使用说明

1. 先读上游文件的一段源码，再对照本目录中同一路径与行号的注释理解设计意图；
2. 注释中的行号为 1-based 闭区间，与《上游原文/SHA256SUMS.txt》中的文件保持一致；
3. 本目录及全部注释仅供静态审阅，不提供可直接运行的规则或漏洞利用代码。

## 复验方法

使用与本专题配套的静态校验脚本重新计算每个节选区间的文本，与注释中代码块逐行比对，并核对每篇节选数与合计行。

<!-- kb-navigation:start -->

- [01-文档结构与交叉引用解析注释.md](01-文档结构与交叉引用解析注释.md)
- [02-词法语法与流过滤器边界注释.md](02-词法语法与流过滤器边界注释.md)
- [03-字体图像解码与缓存资源注释.md](03-字体图像解码与缓存资源注释.md)
- [04-页面求值显示接口与工作者消息边界注释.md](04-页面求值显示接口与工作者消息边界注释.md)
- [05-脚本沙箱表单动作与测试证据注释.md](05-脚本沙箱表单动作与测试证据注释.md)

<!-- kb-navigation:end -->
