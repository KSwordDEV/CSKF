# GraphQL 权限与预算：上游原文清单

本目录归档专题所依赖的 3 个固定版本上游仓库文件，共 **38 个文件 / 519,967 字节**，全部原样保存、未改写、未转换行尾。校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)，来源与未执行声明见 [来源说明](../../../参考资料/来源说明/红队与对抗/GraphQL权限与预算.md)。

| 来源 | 固定版本 | 许可 | 归档路径 | 文件数 | 字节 |
| --- | --- | --- | --- | ---: | ---: |
| `graphql/graphql-js` | `a2c082ffab2ac134125420850e8acbaf1c19f828`（committer 2026-12-14T02:16:35Z，分支 `17.x.x`，`package.json` 版本 `17.1.0`） | MIT（`LICENSE`） | `graphql-js/` | 23 | 294,212 |
| `graphql/graphql-spec` | `bfcc722b32f4a03fc1f418b23df4408cee97922f`（2026-11-13T15:30:44Z，分支 `main`） | 规范：Open Web Foundation Agreement 1.0；源码：MIT（`LICENSE.md` 的许可表） | `graphql-spec/` | 7 | 162,050 |
| `graphql/graphql-over-http` | `c64a8063c9e33219c94b99893d98270e677d63b3`（2026-12-03T12:12:26Z，分支 `main`；正文自称 _Current Working Draft_） | MIT（`LICENSE`） | `graphql-over-http/` | 8 | 63,705 |
| 合计 | — | — | — | **38** | **519,967** |

## 归档文件与角色

### `graphql-js/`（23 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE` | 1,072 | MIT 许可原文 |
| `README.md` | 7,640 | 项目说明与基本用法 |
| `package.json` | 3,676 | 版本 `17.1.0`、`engines`（Node `^22/^24/>=26`）与脚本 |
| `src/graphql.ts` | 8,827 | `graphql()` / `graphqlSync()` 的 parse→validate→execute 请求管线 |
| `src/execution/execute.ts` | 39,759 | `execute`、`executeSync`、`subscribe`、`createSourceEventStream`、参数校验、`defaultFieldResolver` / `defaultTypeResolver` |
| `src/execution/Executor.ts` | 45,131 | 字段执行、串行/并行、错误传播、完成值与 abort 处理 |
| `src/execution/collectFields.ts` | 12,554 | 字段收集、fragment 去重、`@skip` / `@include`、`@defer` 分组 |
| `src/execution/values.ts` | 21,595 | 变量强制转换与字段/指令参数取值 |
| `src/execution/ExecutionArgs.ts` | 5,547 | 执行参数（`contextValue`、`abortSignal`、`maxCoercionErrors` 等） |
| `src/execution/AsyncWorkTracker.ts` | 4,855 | 异步工作跟踪与取消清理 |
| `src/execution/cancellablePromise.ts` | 1,124 | 与 `AbortSignal` 联动的可取消承诺 |
| `src/execution/hooks.ts` | 1,035 | 执行钩子类型定义 |
| `src/validation/validate.ts` | 8,127 | 文档校验入口与默认 `maxErrors = 100` |
| `src/validation/ValidationContext.ts` | 27,555 | 校验上下文、递归 fragment 遍历与 50,000 片段工作量限额 |
| `src/validation/rules/MaxIntrospectionDepthRule.ts` | 4,739 | 内省列表嵌套深度上限（3 层）校验规则 |
| `src/validation/rules/SingleFieldSubscriptionsRule.ts` | 6,543 | 订阅顶层单字段、禁 `@skip`/`@include`、禁内省根字段 |
| `src/validation/specifiedRules.ts` | 7,141 | 规范规则清单与 `recommendedRules` 合并 |
| `src/type/introspection.ts` | 20,979 | `__Schema` / `__Type` 等内省类型与 `__schema` / `__type` / `__typename` 元字段 |
| `src/type/schema.ts` | 29,416 | `GraphQLSchema` 类型表、根操作类型与类型查找 |
| `src/utilities/getIntrospectionQuery.ts` | 17,016 | 生成内省查询；`typeDepth` 默认 9、上限 100 |
| `src/utilities/buildClientSchema.ts` | 14,451 | 由内省结果构建客户端 schema（不可执行） |
| `src/utilities/getOperationAST.ts` | 1,602 | 按 `operationName` 选择单个操作 |
| `src/utilities/separateOperations.ts` | 3,828 | 将多操作文档拆分为各操作及其依赖 fragment |

### `graphql-spec/`（7 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE.md` | 2,391 | 规范 OWFa 1.0、源码 MIT 的许可说明与版权声明 |
| `README.md` | 29,093 | 规范概述与示例（含 introspection 示例） |
| `spec/Section 4 -- Introspection.md` | 16,292 | 内省：`__typename`、`__schema`、`__type` 与内省类型定义 |
| `spec/Section 5 -- Validation.md` | 56,604 | 校验：订阅单根字段、字段合并、片段循环等规则 |
| `spec/Section 6 -- Execution.md` | 41,538 | 执行：请求、操作、字段收集、串行/并行、参数与错误传播 |
| `spec/Section 7 -- Response.md` | 15,614 | 响应格式、请求错误与执行错误、序列化 |
| `spec/metadata.json` | 518 | 规范元数据（biblio 映射） |

### `graphql-over-http/`（8 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE` | 1,072 | MIT 许可原文 |
| `spec/GraphQLOverHTTP.md` | 34,443 | HTTP 上的 GraphQL 请求/响应、GET/POST、媒体类型、状态码、安全声明 |
| `rfcs/Batching.md` | 1,441 | 批处理（JSON 数组）RFC |
| `rfcs/PersistedOperations.md` | 2,902 | 持久化操作/文档 ID RFC（历史文档） |
| `rfcs/GraphQLOverWebSocket.md` | 11,884 | WebSocket 传输 RFC（连接初始化、订阅、完成、错误码） |
| `rfcs/GraphQLOverSSE.md` | 7,973 | Server-Sent Events 传输 RFC（连接数与单连接模式） |
| `rfcs/IncrementalDelivery.md` | 3,443 | `@defer` / `@stream` 的 HTTP 增量投递 RFC |
| `spec/metadata.json` | 547 | 规范元数据（biblio 映射） |

## 取得方式与校验

- 三个仓库均先通过 GitHub REST API 读取分支 HEAD，确定固定提交 SHA；再按该 SHA 的递归文件树挑选文件，使用 contents API（`?ref=<sha>`）逐文件下载。
- 38 个文件全部按固定提交经 contents API 逐文件下载；每个文件解码后本地计算 `git blob SHA-1`（`sha1("blob " + len + "\0" + bytes)`），与文件树中的 blob SHA-1 及字节数核对一致才写入归档。
- `SHA256SUMS.txt` 列出全部 38 个文件的 SHA-256 与相对 `上游原文/` 的路径，可直接 `sha256sum -c SHA256SUMS.txt` 复核。
- 未收测试目录、历史 `changelogs/`、`published/` 发布 HTML、`signed-agreements/`、`package-lock.json`、`yarn.lock` 及其他与本专题无关的源码与 RFC。

<!-- kb-navigation:start -->

- [graphql-js/](graphql-js/README.md)
- [graphql-over-http/](graphql-over-http/)
- [graphql-spec/](graphql-spec/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
