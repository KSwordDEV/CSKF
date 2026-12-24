# GraphQL 查询解析与执行边界

本专题以开源 JavaScript 参考实现 GraphQL.js 仓库（标签 `v17.1.0`，标签对象 `f5caf6659d6a0ef3f53f70742859721b76f4d782`，解引用提交 `a58e1fb9c38e3483ee7ac9380e11cd1715ebe5e6`，提交日期 2026-11-04）为样本，拆解一次 GraphQL 请求从文本到响应的完整机制链路：`Source` 与行列偏移、字符分类与 Token、块字符串去缩进、`Lexer` 的双向链表与资源计数、`ParseOptions` 与 `Parser` 文法分派、`AST`/`Printer`/`Visitor`、`validate` 的默认值与错误上限、`ValidationContext` 的片段工作预算、`specifiedRules` 与规则矩阵、`MaxIntrospectionDepthRule`/`NoSchemaIntrospectionCustomRule`、`execute` 的参数校验与默认 resolver、`Executor` 的字段串行/并行执行与完成值、`collectFields` 的 `@skip`/`@include`/`@defer`/`@stream` 处理、变量与输入强制、`GraphQLError` 序列化与错误传播、`GraphQLSchema`/指定指令/内省类型/内省查询与 Schema 构建工具，以及 trusted documents、复杂度控制、鉴权、缓存、N+1 与增量交付等生产边界。重点不在“如何启动一个 GraphQL 服务”，而在“不可信查询文本进入解析、验证、强制转换与执行各阶段时，哪些限制是库内建的、默认值是什么、失败路径在哪里、哪些边界仍由宿主应用负责”。

内容全部来自公开仓库固定提交的源码、网站文档、模块说明、测试与元数据的静态阅读和字节级文本分析。没有安装、编译、启动或执行 GraphQL.js、Node.js、npm、测试、查询、任何工具链或载荷，没有运行任何解析、验证、执行、内省、Schema 构建或隔离实验，也没有探测任何目标。核对的是上游文件字节与 SHA-256，不是运行结果；本专题全部机制结论静态推演，**未安装、未执行、未实测**，凡涉及运行态后果的说明均需读者在授权环境自行验证。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（16 章）：专题定位/固定版本/静态边界、归档范围/分组体量/总体架构、词法与 Token 边界、语法解析/AST/打印/遍历、验证管线与上下文预算、验证规则矩阵、内省深度与禁用规则、执行入口与参数校验、字段收集/指令/增量交付、变量强制与输入校验、完成值/错误传播/GraphQLError、Schema/指令/内省类型与工具链、生产边界、常见误解与失败路径、观测点与盲区、已知缺口与复验入口 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与源文件/行区间覆盖、与主文章节对应、使用说明、复验方法与 `SHA256SUMS.txt` 自身 SHA-256 |
| [拆解注释/01-词法解析与语法树注释.md](拆解注释/01-词法解析与语法树注释.md) | `Source`/位置、`TokenKind`、块字符串去缩进与打印、`Lexer` 构造/`lookahead`/`readNextToken`/注释与数字/字符串/块字符串/名称扫描、`ParseOptions`、`Parser` 构造与文档/操作/选择集/字段/片段/Token 计数、`Printer`、`visitInParallel`（28 处节选，覆盖 9 个文件） |
| [拆解注释/02-验证管线与规则注释.md](拆解注释/02-验证管线与规则注释.md) | `validate` 默认值与 `maxErrors`、`validateSDL`、`ValidationContext` 片段预算、`specifiedRules`、`MaxIntrospectionDepthRule`、`NoSchemaIntrospectionCustomRule`、字段/片段/变量/指令/重叠字段/必填参数/未用片段等规则（28 处节选，覆盖 19 个文件） |
| [拆解注释/03-执行流程与错误传播注释.md](拆解注释/03-执行流程与错误传播注释.md) | `GraphQLError` 构造与 `toJSON`、`locatedError`/`syntaxError`/`ensureGraphQLError`、`ExecutionArgs`、`execute` 对增量指令的拒绝与参数校验、默认 resolver、`Executor` 字段执行/错误处理/完成值/抽象类型、`collectFields`、`values`、`buildResolveInfo`、共享执行上下文（28 处节选，覆盖 12 个文件） |
| [拆解注释/04-输入强制与内省工具注释.md](拆解注释/04-输入强制与内省工具注释.md) | `coerceInputValue`/`coerceInputLiteral`/`coerceDefaultValue`、`validateInputValue`/`validateInputLiteral`、`getIntrospectionQuery`/`introspectionFromSchema`、`buildClientSchema`、`printSchema`、`astFromValue`、`getOperationAST`、`stripIgnoredCharacters`、`isInputType`/`GraphQLInputObjectType`/`GraphQLSchema` 构造、指令、内省类型、`GraphQLInt`、`validateSchema`（27 处节选，覆盖 15 个文件） |
| [拆解注释/05-文档测试与生产边界注释.md](拆解注释/05-文档测试与生产边界注释.md) | 生产指南、复杂度控制、N+1 与 DataLoader、缓存、错误、可空、鉴权、cursor 分页、`@defer`/`@stream` 文档，以及词法/解析/打印/验证/内省/非空/变量/列表/指令测试（28 处节选，覆盖 19 个文件） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/判据、日志/响应/异常/Schema 证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `v17.1.0`、提交与 MIT 许可、选取与排除、10 个分组体量、90 个归档文件完整清单（路径/字节/行数）、校验方法与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `graphql-js-v17.1.0/src/language/lexer.ts`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/GraphQL查询解析与执行边界.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

专题目录共 101 个文件：10 个自写 Markdown（本 README、主文、检测映射、拆解注释索引、5 篇注释、上游原文 README）、90 个归档文件与 `上游原文/SHA256SUMS.txt`；来源说明目录另写 1 篇 Markdown，合计 11 篇自写 Markdown。`上游原文/` 根目录只包含 `README.md`、`SHA256SUMS.txt` 与 `graphql-js-v17.1.0/`。

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～2 章，建立共同前提：上游固定为 `v17.1.0`（标签对象 `f5caf6659d6a0ef3f53f70742859721b76f4d782`，提交 `a58e1fb9c38e3483ee7ac9380e11cd1715ebe5e6`，提交日期 2026-11-04，取得日期 2026-12-22），根 `LICENSE` 为 MIT 许可（1,072 字节、21 行，`Copyright (c) GraphQL Contributors`），`package.json` 声明包名 `graphql`、版本 `17.1.0`、`private: true`、`type: module`、`engines.node` 为 `^22.0.0 || ^24.0.0 || >=26.0.0`；固定树 628 个路径中选取 90 个，共 1,162,739 字节、38,158 行，单文件最大 `src/type/definition.ts`（168,072 字节、5,407 行），逐文件哈希见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（90 行、10,731 字节，自身 SHA-256 为 `42adc44203105bbb38416023eed68e70cf4ace1187d443c97b4cec25088f5025`）。
2. 读第 3～4 章，对照 [01 注释](拆解注释/01-词法解析与语法树注释.md)：`Lexer` 忽略 BOM、tab、空格、逗号与换行，注释保留在双向 token 链表但被 `lookahead` 跳过；`maxComments`、`maxLexicalTokens`、`maxSourceLength` 默认都不限制，`maxTokens` 是弃用别名且优先级低于 `maxLexicalTokens`；数字禁止前导零，字符串对非法代理项报错，块字符串在词法阶段去公共缩进；Parser 对空选择集默认允许（`allowEmptySelectionSets: false` 才拒绝），fragment 参数的 spread 实参仅在 `experimentalFragmentArguments` 开启时解析；`expectToken`/`unexpected` 是主要语法错误出口。
3. 读第 5～7 章与 [02 注释](拆解注释/02-验证管线与规则注释.md)：`validate` 默认 `maxErrors: 100`、`hideSuggestions: false`、`allowEmptySelectionSets: true`，先 `assertValidSchema`（无效 schema 直接抛错），超限或片段预算 50,000 耗尽时把哨兵错误追加到列表；`specifiedRules` 仅内建 `MaxIntrospectionDepthRule`（三层 fields/interfaces/possibleTypes/inputFields 列表深度），`NoSchemaIntrospectionCustomRule` 必须显式追加；`OverlappingFieldsCanBeMergedRule` 有 500,000 复杂度预算与 1,000 字符冲突细节截断；`NoFragmentCyclesRule`、变量位置与 OneOf 约束均为静态检查。
4. 读第 8～11 章与 [03 注释](拆解注释/03-执行流程与错误传播注释.md)：`execute()` 会拒绝注册了 `@defer`/`@stream` 的 schema，必须改用 `experimentalExecuteIncrementally()`；操作选择失败（多操作无名称、无操作、未知操作名）与变量强制错误（默认 `maxCoercionErrors: 50`）在字段执行前返回；默认 `fieldResolver` 只读 `source[info.fieldName]` 并在属性为函数时调用，没有内建鉴权；NonNull 字段错误沿父级冒泡并记录 `path`，`CollectedErrors` 按祖先路径去重；`GraphQLError.toJSON()` 只输出 `message`、`locations`、`path`、`extensions`，默认消息与 stack 由宿主 `formatError` 控制。
5. 读第 10、12 章与 [04 注释](拆解注释/04-输入强制与内省工具注释.md)：`coerceInputValue` 首错即返回 `undefined`，`validateInputValue` 收集多错误与路径，OneOf 输入要求恰好一个非空字段；`getIntrospectionQuery` 默认 `typeDepth: 9`，超过 100 抛错；`introspectionFromSchema` 用同步 `executeSync` 且默认打开更多元数据；`buildClientSchema` 把结果交给 `GraphQLSchema` 并传 `assumeValid`；`GraphQLSchema` 的 `directives` 未传时使用 `specifiedDirectives`，一旦显式传数组则整体替换（新增 `@defer`/`@stream` 时要展开 `...specifiedDirectives`）；`GraphQLInt` 严格限制 32 位整数。
6. 读第 13～15 章与 [05 注释](拆解注释/05-文档测试与生产边界注释.md)：生产文档推荐 trusted documents（构建期 SHA-256，请求只发 `documentId`，未命中拒绝，不等同 APQ）；depth/cost 由外部工具（`graphql-depth-limit`、`graphql-query-complexity` 等）提供，依赖变量的成本应在验证后计算；每个请求新建 DataLoader 以避免跨用户缓存泄露；自定义指令默认只是注解，需 `getDirectiveValues` 或包装 resolver/schema transform 才能实施鉴权；`@defer`/`@stream` 受四条增量规则约束，传输分帧由宿主负责。
7. 读 [检测映射.md](检测映射.md)。先看“静态依据/未执行”标注，再用 C1～C9 行为链核对观测点覆盖；第 6 节只是查询与验证方向的文字草稿，不是可部署的 Sigma、YARA、Suricata 或 SIEM 规则；第 7 节隔离验证设计未执行。
8. 需要核对原文或追溯缺口时，从 [上游原文/README.md](上游原文/README.md) 进入，按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验；仅登记未复制的内容与已知缺口见[来源说明](../../../参考资料/来源说明/红队与对抗/GraphQL查询解析与执行边界.md)。[拆解注释/README.md](拆解注释/README.md) 提供五篇注释的覆盖行号对照与复验方法。

## 证据状态

- 静态来源：GitHub 仓库 `graphql/graphql-js` 标签 `v17.1.0`（annotated tag 对象 `f5caf6659d6a0ef3f53f70742859721b76f4d782`，解引用提交 `a58e1fb9c38e3483ee7ac9380e11cd1715ebe5e6`，提交日期 2026-11-04）的 90 个选定文件（根目录与元数据 4 个；模块 README 7 个；网站边界文档 9 个；错误处理源码 4 个；语言源码 14 个；类型源码 6 个；执行源码 8 个；工具源码 9 个；验证核心与规则 19 个；测试 10 个），共 1,162,739 字节、38,158 行，单文件最大 `src/type/definition.ts`（168,072 字节、5,407 行），逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。行号均相对 `上游原文/graphql-js-v17.1.0/` 中的固定提交文件。
- 源码分析：机制主文（16 个二级章节）、五篇逐段注释（共 139 处上游原文精确节选，覆盖 74 个文件，代码字符未改动）与检测映射中的调用链、默认值、分支、失败路径与安全边界均来自上述归档文件；所有词法、解析、验证、强制、执行、内省与工具语义属于静态推演，**未执行验证**。
- 本机实测：无。未安装或运行 GraphQL.js、Node.js、npm、任何依赖、测试套件、查询、Schema 构建或隔离实验，未启动服务或探测目标；仅从 GitHub 浅克隆固定标签并用 Git 对象库读取原始字节，归档与哈希、行数、编码、链接、注释逐行比对均在本地以只读/构建脚本静态完成。
- 已知缺口：未选的 538 个路径（`src/` 外 236 个与 `src/` 内 302 个，细分见[上游原文/README.md](上游原文/README.md)）与第三方工具、运行时、检测规则语言未归档或未逐文件核对；主文对 `src/graphql.ts`、`src/jsutils` 与 `src/language/ast.ts` 等未选文件的部分结论只依据静态接口与调用点，未逐行注释；五篇注释未覆盖的 16 个归档文件（根与元数据 4、模块 README 7、`src/language/` 5）仍归档但无逐段节选；`@defer`/`@stream` 属实验特性，增量规范仍处草案；所有运行态后果、性能与绕过效果均未实测。详见[机制与源码拆解.md](机制与源码拆解.md) 第 14～16 章、[检测映射.md](检测映射.md) 第 7 节与[来源说明](../../../参考资料/来源说明/红队与对抗/GraphQL查询解析与执行边界.md)。

## 来源与许可摘要

- 上游：<https://github.com/graphql/graphql-js>，标签 `v17.1.0`，标签对象 `f5caf6659d6a0ef3f53f70742859721b76f4d782`，提交 `a58e1fb9c38e3483ee7ac9380e11cd1715ebe5e6`，提交日期 2026-11-04，取得日期 2026-12-22。根目录 `LICENSE` 为 MIT License 许可正文（1,072 字节、21 行，含 `Copyright (c) GraphQL Contributors`）；`package.json` 声明 `"license": "MIT"`、`"name": "graphql"`、`"version": "17.1.0"`。所选文件保持原样，未改动任何字符。
- 归档：`上游原文/graphql-js-v17.1.0/` 共 90 个文件、1,162,739 字节、38,158 行，单文件最大 `src/type/definition.ts`（168,072 字节、5,407 行），全部小于 5 MB。全部通过 `git cat-file blob a58e1fb...:<路径>` 从固定提交对象库读取原始字节，未复制工作区副本，未检出 Git 历史；全部为 LF 换行、无 CR、以 LF 结尾，逐文件复算 90/90 一致。
- 仅登记未复制：未选的 538 个路径、构建/测试工具链（Node.js `^22.0.0 || ^24.0.0 || >=26.0.0`、npm、TypeScript、ESLint、Prettier、c8 等配置所涉工具）、第三方依赖（`graphql-depth-limit`、`graphql-query-complexity`、`graphql-cost-analysis`、`graphql-rate-limit`、`dataloader`、`graphql-relay-js` 等文档提及库）、检测规则/查询语言与运行时数据；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/GraphQL查询解析与执行边界.md)。
- 本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、上游原文 README、来源说明）按项目约定采用 MIT；上游原文保持原样，未改动，其 MIT 条款与自写文档许可分别适用。
- 更完整的发布者、选定/排除范围、校验记录与引用入口见[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与[来源说明](../../../参考资料/来源说明/红队与对抗/GraphQL查询解析与执行边界.md)。

## 相邻目录

- 上级导航：[GraphQL](../README.md)、[Web安全](../../README.md)
- 相邻专题：[OWASP 接口安全风险](../../REST接口/OWASP接口安全风险/README.md)（接口认证、授权、输入与速率限制，可与 GraphQL 生产边界对照）
- 相邻专题：[Jinja 模板渲染与沙箱边界](../../模板与反序列化/Jinja模板渲染与沙箱边界/README.md)（同为“解析—求值—边界”机制的专题样本，可与 GraphQL 的验证/执行分层对照）

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
