# DOMPurify 清洗与命名空间边界（DOMPurify 3.5.2，固定提交归档）

本专题以 cure53/DOMPurify 标签 `3.5.2` 为固定版本，围绕入口工厂与配置合并、HTML/SVG/MathML 命名空间与集成点、单调解析与 mXSS 边界、属性与 URI 协议校验、DOM clobbering、钩子与 allowlist 隔离、`IN_PLACE` 失败关闭、Trusted Types、返回模式、测试回归、模糊测试与构建发布元数据做静态源码拆解。专题归档上游固定提交的 90 个文件并保留原始字节与 SHA-256 清单，另写机制主文、检测映射、五篇逐段拆解注释、索引与上下游说明。

全部工作仅限静态阅读、源码文本分析、原样字节归档、本地哈希与纯文本校验；未安装、未编译、未启动或执行 DOMPurify、Node.js、浏览器、测试、模糊测试器、构建工具或任何依赖，未运行任何清洗、构建、测试、探测或检测查询，所有结论未执行、未实测。

## 固定上游与许可

- 上游仓库：`https://github.com/cure53/DOMPurify.git`（浅克隆保留在工作区 `sub_dompurify/`，不纳入知识库正文链接）。
- 标签与提交：annotated tag `3.5.2`，标签对象 `e7a434eaebefd300c64be69f4634684cd5f385aa`；tagger `Mario Heiderich <mario@cure53.de>`，时间戳 `1797767111 +0100`（`2026-12-20T12:45:11+01:00`），标签消息 `DOMPurify 3.5.2` 并带 PGP 签名。解引用提交 `cca1200842c1ceaa4c427ae82a7059f558c60213`（即浅克隆 `HEAD`），作者 `Cure53 <mario@cure53.de>`，提交者 `GitHub <noreply@github.com>`，作者时间与提交时间均为 `2026-12-20T12:44:35+01:00`，提交主题 `release: 3.5.2 (#1793)`。
- 版本与许可：`package.json` 版本 `3.5.2`，`license` 字段 `(MPL-2.0 OR Apache-2.0)`；根目录 `LICENSE` 为 Apache License 2.0 全文（11,358 字节、202 行），`LICENSE-MPL` 为 Mozilla Public License 2.0 全文（16,726 字节、373 行），`src/license_header` 与 README 徽章同称双许可。本专题只归档与核对许可文本，不作法律解释。
- 取得日期：2026-12-22。归档文件与清单的取得、校验与未选范围见 [来源说明](../../../参考资料/来源说明/红队与对抗/DOMPurify清洗与命名空间边界.md)。

## 文档导航

| 文档 | 定位 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 16 章主文，按入口/配置/命名空间/mXSS/属性/URI/遍历/钩子/IN_PLACE/Trusted Types/返回/测试/构建/检测衔接拆解固定提交源码 |
| [检测映射.md](检测映射.md) | 7 章检测观测方向与 C1～C9 九条行为链，明确未执行、未实测，不构成可部署的 Sigma、YARA、Suricata 或 SIEM 规则 |
| [拆解注释/README.md](拆解注释/README.md) | 五篇逐段注释的篇目索引、节选统计、覆盖文件与行号范围、与主文章节对应关系及复验方法 |
| [拆解注释/01-入口工厂与配置合并注释.md](拆解注释/01-入口工厂与配置合并注释.md) | 入口常量、Trusted Types 内部策略工厂、窗口能力检查、原型 getter 缓存、默认表、配置合并、`USE_PROFILES`、`utils`/`regexp`/`config`/`tags` 节选与讲解 |
| [拆解注释/02-命名空间与mXSS边界注释.md](拆解注释/02-命名空间与mXSS边界注释.md) | 命名空间常量与集成点、SVG/MathML/HTML 切换函数、`_initDocument`、表格重排、畸形元素与危险节点判定、mXSS 与集成点回归测试 |
| [拆解注释/03-属性协议与DOM混淆防线注释.md](拆解注释/03-属性协议与DOM混淆防线注释.md) | 属性白名单与 URI 解析、精确 Attr 移除、补丁联动、表单 clobbering、Trusted Types 属性包装、写后检查、URI/混淆回归测试 |
| [拆解注释/04-钩子TrustedTypes与返回模式注释.md](拆解注释/04-钩子TrustedTypes与返回模式注释.md) | 九类钩子与 allowlist 隔离、嵌套 `sanitize()` 状态恢复、`IN_PLACE` 准入/追踪/失败关闭、Shadow Root/template/`selectedcontent` 遍历、返回模式与 Trusted Types |
| [拆解注释/05-测试回归构建与文档元数据注释.md](拆解注释/05-测试回归构建与文档元数据注释.md) | npm 脚本、Node 环境与依赖、README/SECURITY 声明、双许可文本、Rolldown/TypeScript/fix-types、CI 工作流、fast-check 五属性与负对照、回归测试与测试入口 |
| [上游原文/README.md](上游原文/README.md) | 固定标签元数据、许可、选取原则、90 文件分组统计与逐文件字节/行数/SHA-256、未选 31 文件说明、无末尾换行清单与禁用词位置 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 行 SHA-256 清单，路径前缀 `dompurify-3.5.2/`，按路径码点排序，每行两个空格分隔，UTF-8 无 BOM、LF 换行、末尾有换行 |
| 来源说明（专题外） | [DOMPurify清洗与命名空间边界.md](../../../参考资料/来源说明/红队与对抗/DOMPurify清洗与命名空间边界.md)：已归档来源、仅登记未复制来源、取得方式与校验、未执行声明、已知缺口 |

## 归档范围与体量

固定提交对象树经纯 Python 读取 `git ls-tree` 与 `git cat-file blob` 统计为 121 个文件、2,248,853 字节、按 `splitlines()` 口径 52,501 行；全树 0 个 CR 文件、0 个 UTF-8 BOM 文件、0 个空文件、0 个不小于 5 MB 文件。专题按“保留源码、核心测试、类型兼容验证、工作流与许可元数据，排除生成分发物与演示辅助物”的原则归档 90 个文件，共 1,225,151 字节、33,049 行；未选 31 个文件只登记不复制。

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录元数据与许可 | 13 | 485,921 | 12,330 |
| `.github` | 12 | 29,429 | 818 |
| `config` | 4 | 6,304 | 198 |
| `scripts` | 3 | 12,032 | 365 |
| `src` | 9 | 154,143 | 5,286 |
| `test` | 20 | 504,736 | 12,906 |
| `typescript` | 28 | 9,281 | 368 |
| `website` | 1 | 23,305 | 778 |
| 合计 | 90 | 1,225,151 | 33,049 |

未选 31 个文件包括 `dist/` 生成分发物 10 个（CJS、ESM、UMD 未压缩与压缩包、source map 及两份声明副本），`demos/` 演示文件 17 个（说明页、15 个演示 HTML 页面与第三方 `lib/Mental.js`），以及 `.editorconfig`、`.gitattributes`、`.prettierrc`、`.husky/pre-commit` 四个编辑器与提交钩子辅助文件；逐项原因与路径见 [上游原文/README.md](上游原文/README.md) 与来源说明。

归档 90 个文件全部通过 `git cat-file blob HEAD:<路径>` 从对象库读取原始字节写入 `上游原文/dompurify-3.5.2/<仓库相对路径>`，均为 LF 换行、无 CR、无 BOM、非空、小于 5 MB；单文件最大为 `package-lock.json`（390,372 字节、10,653 行）。其中 88 个文件末尾以 LF 结束，另有 2 个文件原始字节没有末尾换行：`test/browser/server.js`（3,225 字节、93 行）与 `test/fuzz/sanitize.fast-check.js`（13,313 字节、378 行）。这 2 个文件按原始字节保留、未补换行，核对时应以上述逐文件字节为准，不以统一末尾换行断言覆盖例外。`SHA256SUMS.txt` 共 90 行、9,881 字节，自身 SHA-256 为 `34b576f9b8e585b1ca09d40a92905b8387b605a6a7243847ef98b4d6a630b356`。

归档中 11 个上游文件共 65 行含有本专题自写文档的禁用标记或占位词（全树为 29 个文件 137 行），来自上游自带注释、HTML 模板、测试夹具、基准脚本或锁文件。归档原文保持原样；五篇注释的 127 处节选均避开这些行，全部自写 Markdown 均未写出禁用词字面量，位置清单见 [上游原文/README.md](上游原文/README.md) 与来源说明。

## 核心机制速览

- **入口与配置**：`createDOMPurify` 对缺失或不完整 `window` 返回 `isSupported = false` 的降级实例；进入受支持分支后缓存原型 getter、缓存 `ownerDocument`/`namespaceURI`/`attributes` 等读取、校验 `currentScript` 为真实 `script`、借 `template.content.ownerDocument` 隔离自定义元素注册表。`_parseConfig` 克隆配置为无原型副本，解析 HTML/XHTML 大小写变换、默认白名单与禁表、`USE_PROFILES` 覆盖、`ADD_TAGS`/`ADD_ATTR` 数组或谓词、`FORBID_TAGS`/`FORBID_ATTR` 优先于放行、`SAFE_FOR_TEMPLATES` 关闭 `ALLOW_DATA_ATTR`、`WHOLE_DOCUMENT` 与 `table`/`tbody` 衍生规则，并在末尾校验 `TRUSTED_TYPES_POLICY` 后冻结 `CONFIG`。
- **命名空间与 mXSS**：默认只允许 HTML、SVG、MathML 三个命名空间；`_checkSvgNamespace`、`_checkMathMlNamespace`、`_checkHtmlNamespace` 分别约束进入与退出路径，`_checkValidNamespace` 通过缓存 getter 读取真实命名空间与父节点，缺失或非元素父节点模拟为 `template`，自定义命名空间仅 XHTML 解析模式允许。`_initDocument` 处理 `FORCE_BODY`、前导空白、XHTML 根包装、Trusted Types 输入包装、`DOMParser` 与 `implementation.createDocument` 回退；`_isMalformedElement` 识别空元素子节点、文本元素子节点与字面文本元素中的标记文本；`_isUnsafeNode` 依次判断命名空间混淆探针、畸形元素、处理指令与危险注释；`noscript`/`noembed`/`noframes` 的 `FALLBACK_TAG_CLOSE`、表格 foster parenting 重排与 `_fosterTableContent` 进一步处理解析差分。
- **属性与 URI**：`_sanitizeAttributes` 逆序遍历属性，先执行 `before` 钩子并检查节点是否被分离，再处理钩子事件、`SANITIZE_NAMED_PROPS` 前缀、`_isUnsafeAttributeValue`（`ATTR_VALUE_BREAKOUT` 与 `attributename` 值含 `href`）、`forceKeepAttr`、`keepAttr`、`ALLOW_SELF_CLOSE_IN_ATTR`、`SAFE_FOR_TEMPLATES`、`_isValidAttribute`、Trusted Types 属性包装与写后 clobbering 复查。`_isValidAttribute` 先看 `FORBID_ATTR`、补丁联动、`SANITIZE_DOM` 的 `id`/`name`、`data-*`/`aria-*`、白名单与自定义元素例外，再经 `URI_SAFE_ATTRIBUTES`、`ATTR_WHITESPACE` 压缩后的 `IS_ALLOWED_URI`、非 `script` 标签且属于 `DATA_URI_TAGS` 的 `data:` 例外、`ALLOW_UNKNOWN_PROTOCOLS`（仍受 `IS_SCRIPT_OR_DATA` 限制）与空值规则；属性删除优先 `removeAttributeNode` 以保留大小写精确性，`regExpTest` 在每次判定前重置 `lastIndex`。
- **DOM clobbering 与补丁联动**：`_isClobbered` 针对 `form` 元素核对直接读取与缓存 getter 的 `attributes`、`childNodes`、`nodeType`、`removeChild`、方法类型与 `namespaceURI` 等；`SANITIZE_NAMED_PROPS` 给 `id`/`name` 加 `user-content-` 前缀且保持幂等；`_isPatchLinkageAttribute` 在 `SAFE_FOR_XML` 下把 `patchsrc` 永远判联动、把非 `label`/`output` 的 `for` 判联动，`IN_PLACE` 预处理还提前移除范围标记与联动属性。
- **钩子与嵌套调用**：九个钩子入口在 `_executeHooks` 中以 `DOMPurify` 为 `this` 传入节点、事件对象与配置；`addHook` 用自有属性检查拒绝未知入口；`_forkSharedAllowlist` 按需克隆共享默认或 `setConfig` 捕获集合，使 `allowedTags`/`allowedAttributes` 放宽只影响本次调用；`sanitize()` 保存并恢复外层配置、白名单、`removed` 与 Shadow Root 去重集合，支持钩子或配置回调内嵌套调用；`afterSanitize*` 之后的写入不再校验。
- **IN_PLACE 与失败关闭**：仅节点输入时进入原地分支，根必须允许且不混淆，否则抽干并抛出 `TypeError`；补丁联动预处理后收集存活节点，经显式栈遍历附加 Shadow Root 与模板内容、去重嵌套 Shadow Root、补洗漏访节点（上限 8 轮）；钩子分离节点立即中和，`neutralizeDiscarded` 与 `neutralizeEscapedElements` 中和离开树的元素，异常或无法返回根时 `failClosed` 清空根与移出子树，`MutationObserver` 处理 `selectedcontent` 镜像增删。
- **Trusted Types 与返回**：默认内部策略名 `dompurify`（可加宿主脚本 `data-tt-policy-suffix`），默认策略只解析一次，策略回调重入 `sanitize()` 触发 `TypeError`；`TRUSTED_TYPES_POLICY` 需提供 `createHTML` 与 `createScriptURL`，传入 `null` 显式停用，未传时保留已有策略；`_signOutput` 仅在策略存在且 `RETURN_TRUSTED_TYPE` 为真时签名。`RETURN_DOM_FRAGMENT` 置位 `RETURN_DOM`，`WHOLE_DOCUMENT` 序列化 `outerHTML` 且仅在允许 `!doctype` 且名称为 `html` 时补 doctype，返回 DOM 时仅在允许 `shadowroot`/`shadowrootmode` 属性时通过缓存的 `originalDocument.importNode` 回到调用方文档。
- **测试与构建**：`test/test-suite.js` 覆盖配置、XSS 夹具、API、钩子、mXSS、Shadow Root、DOM clobbering 与对抗性回归；`test/fuzz/sanitize.fast-check.js` 包含五个 fast-check 属性与一个负对照（默认 300 次，种子与生成器覆盖多种配置与脏输入）；构建链为 `tsc` 声明输出、`rolldown` 四格式打包与声明生成、`scripts/fix-types.js` 类型导出拆分、`dist` 清理，CI 在 Node 20/22/24/26 核对 `dist/` 同步并运行 jsdom、lint、TypeScript 验证与短模糊测试，工作流固定 Action 提交 SHA、使用 `harden-runner`、`npm ci --ignore-scripts` 与默认只读权限。

## 阅读顺序

1. 先读本页确认固定版本、归档范围与静态边界，再按兴趣进入 [机制与源码拆解.md](机制与源码拆解.md) 对应章节。
2. 需要逐行核对源码时，打开 [拆解注释/README.md](拆解注释/README.md) 查看五篇覆盖文件与行号范围，再按“原文件 `路径` L起-止：”标记逐处阅读节选与中文讲解。
3. 做日志、审计或后续隔离验证设计时，读 [检测映射.md](检测映射.md) 的观测层次、核心证据、C1～C9 行为链与盲区；所有内容均不是可部署规则，未执行、未实测。
4. 核对原文与许可时，按 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 阅读分组统计、无末尾换行清单和逐文件哈希；归档来源与缺口见 [来源说明](../../../参考资料/来源说明/红队与对抗/DOMPurify清洗与命名空间边界.md)。

## 自检与复验摘要

发布前本地静态自检覆盖：专题目录恰好 101 个文件（90 个归档文件 + `上游原文/SHA256SUMS.txt` + 10 篇专题自写 Markdown）加专题外第 11 篇来源说明；归档文件与原对象库 blob 逐字节比对且无 CR/空文件/≥5 MB 文件；`SHA256SUMS.txt` 90 行、路径排序、两个空格分隔、UTF-8 无 BOM、LF 与逐文件哈希一致；11 篇自写 Markdown 均为 UTF-8 无 BOM、LF、末尾有换行，含“静态阅读”“未安装”“未执行”“未实测”四个关键词，不含零宽字符与禁用字面量；机制主文去掉代码块后汉字数与二级标题数达标；检测映射含规定原句、恰好 7 个二级标题与 C1～C9 九个三级检测小节且不含被禁字段字面量；五篇注释每篇节选数在 15～28 处之间、每篇导语“节选 N 处”与标记行数量一致、每处标记行后紧接代码围栏且围栏内逐行与归档 1-based 闭区间完全一致、索引合计行与逐篇一致；所有本地相对链接均指向仓库内真实存在且未被忽略的文件；来源说明恰好 5 个指定二级标题。自检仅验证本地文本与哈希，不代表运行了任何上游代码或测试，所有行为结论未执行、未实测。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
