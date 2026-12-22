# GraphQL 权限与预算：来源说明

本说明对应专题 [GraphQL 权限与预算](../../../Web安全/GraphQL权限与预算/README.md)，归档与整理日期为 **2026-12-22**。本专题只保存公开的 GraphQL 规范、GraphQL over HTTP 规范与 `graphql-js` 固定提交源码，以及本库补写的中文机制拆解、源码注释、检测映射与导读；未保存任何真实请求日志、令牌、Cookie、Schema 私有定义或生产环境配置。

## 1. 已归档来源清单

| 发布者 | 仓库 / URL | 固定版本 | 许可依据 | 归档文件数 |
| --- | --- | --- | --- | ---: |
| GraphQL Foundation（graphql-js） | <https://github.com/graphql/graphql-js> | `a2c082ffab2ac134125420850e8acbaf1c19f828`（分支 `17.x.x`，2026-12-14T02:16:35Z，`package.json` 版本 `17.1.0`） | MIT（随附 `LICENSE`） | 23 |
| GraphQL Specification Project（Joint Development Foundation） | <https://github.com/graphql/graphql-spec> | `bfcc722b32f4a03fc1f418b23df4408cee97922f`（分支 `main`，2026-11-13T15:30:44Z） | 规范文本：Open Web Foundation Agreement 1.0；源码：MIT（`LICENSE.md` 的 Deliverables 许可表） | 7 |
| GraphQL over HTTP Working Group | <https://github.com/graphql/graphql-over-http> | `c64a8063c9e33219c94b99893d98270e677d63b3`（分支 `main`，2026-12-03T12:12:26Z；正文自称 Current Working Draft） | MIT（随附 `LICENSE`，Copyright (c) GraphQL Contributors） | 8 |

合计 **38 个文件、519,967 字节**；逐文件 SHA-256 见 [SHA256SUMS.txt](../../../Web安全/GraphQL权限与预算/上游原文/SHA256SUMS.txt)，逐文件字节与角色见 [上游原文清单](../../../Web安全/GraphQL权限与预算/上游原文/README.md)。许可原文随上游一并保存：`graphql-js/LICENSE` 与 `graphql-over-http/LICENSE` 为 MIT 全文，`graphql-spec/LICENSE.md` 保留版权声明与 Deliverables 许可表（规范文本 OWFa 1.0、源码 MIT）。

## 2. 取得方式与校验

- 先用 GitHub REST API 读取三个仓库分支 HEAD，固定 commit SHA；再按该 SHA 的递归文件树挑选文件，经 contents API（`?ref=<sha>`）逐文件下载。
- 每个文件解码后本地计算 git blob SHA-1（`sha1("blob " + 字节数 + "\0" + bytes)`），与文件树返回的 blob SHA-1 和字节数核对一致才写入归档；随后对全部归档文件计算 SHA-256 写入 `SHA256SUMS.txt`。
- 归档范围：`graphql-js` 取运行入口、执行/校验核心、内省、操作选择及 `specifiedRules.ts`；`graphql-spec` 取许可证、README、第 4–7 章与 `spec/metadata.json`；`graphql-over-http` 取许可证、主规范、5 份相关 RFC 与 `spec/metadata.json`。未取测试、历史 changelog、发布 HTML、`package-lock.json`、`yarn.lock` 及无关源码。

## 3. 加工说明与证据状态

- **原文**：原样保存，不改写、不重排、不加注释；所有文件保持上游字节与行尾。源码行号引用均对应归档的固定提交文件。
- **自写内容**：专题 `README.md`、`机制与源码拆解.md`、`检测映射.md`、`拆解注释/` 下索引与 4 篇逐段拆解（执行管线与字段收集、校验限额与内省深度、变量与参数强制转换、内省与订阅）。文中“预算建议”“检测映射”均标注为审计建议，不冒充规范条款。
- **证据状态**：仅为**静态阅读与源码/规范条款核对**。未安装 Node.js/npm，未安装或运行 `graphql-js`，未构造 Schema、解析或执行任何 GraphQL 文档，未启动 HTTP/WebSocket/SSE 服务，未抓包或回放请求，未运行任何检测规则；不含“本机实测”或“来源报告”层。

## 4. 已知缺口与未覆盖范围

- 未归档 `graphql-js` 的 `src/type/definition.ts`、`src/utilities/coerceInputValue.ts`、`src/error/GraphQLError.ts`、`src/language/parser.ts`、`src/execution/incremental/*` 等文件：输入值递归强制转换、错误 `originalError`/`extensions` 序列化、解析器深度消耗与 `@defer`/`@stream` 增量执行器的内部实现未逐行核对，文中不作细节结论。
- 未归档 GraphQL over HTTP 工作组提及但本提交树中不存在的 `spec/Appendix A -- Persisted Documents.md`；`PersistedOperations.md` 只是历史 RFC，持久化文档的正式规范细节以工作后续版本为准。
- 未包含具体服务端框架（Apollo Server、graphql-yoga、graphql-java、Hot Chocolate 等）的中间件、限流、复杂度分析插件或 WAF 规则实现；文中所述中间件/网关位置属设计建议。
- 未实测 `MaxIntrospectionDepthRule` 对真实大型 Schema 的误报/漏报，也未实测校验片段工作量上限在恶意文档上的触发边界。
- `graphql-spec` 的 `spec/*.md` 为 `main` 分支文本（带 `changelogs/` 记录的持续修订状态），本专题引用其中 Execution / Validation / Introspection / Response 四章；未同步核对已发布 HTML 版本之间的差异。
- 未研究 GraphQL 与 HTTP 的缓存键、`Vary`、CDN 行为的具体实现差异；RFC 文本中的 294 状态码等仍属草案约定，生产网关支持度因厂商而异。
