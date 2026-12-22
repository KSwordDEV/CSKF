# GraphQL 权限与预算

本专题拆解 GraphQL 从 HTTP 请求到逐字段解析器调用的权限与成本边界：以 **GraphQL 规范草案**（`graphql/graphql-spec`）、**GraphQL over HTTP 草案与 RFC**（`graphql/graphql-over-http`）为语义基线，逐段对照参考实现 **`graphql/graphql-js` 17.1.0** 固定提交的源码，聚焦 HTTP 入口只做传输、校验阶段的内建限额及其缺口、别名与 fragment 如何放大执行、变量与参数的强制转换不等于授权、内省默认暴露的范围、订阅建立后权限撤销为何不会自动生效，并给出可落地的预算模型与检测映射。

## 阅读导航

| 文档 | 内容重点 |
| --- | --- |
| [机制与源码拆解](机制与源码拆解.md) | 单入口管线、HTTP 只规定传输不规定授权、校验的 100 错误 / 50,000 fragment 工作量 / 内省深度 3 层限额、字段按响应名与别名收集、串行与并行执行、参数与 `contextValue`、订阅权限撤销、内省暴露面、预算模型与持久化操作/批处理 |
| [拆解注释索引](拆解注释/README.md) | 四篇逐段中文源码与规范条款拆解入口 |
| [执行管线与字段收集：execute、Executor、collectFields 拆解](拆解注释/执行管线与字段收集-execute_Executor_collectFields拆解.md) | `graphql.ts`、`execute.ts`、`Executor.ts`、`collectFields.ts`；规范 §6 Field Collection 与串行/并行执行 |
| [校验限额与内省深度：validate、ValidationContext、MaxIntrospectionDepthRule 拆解](拆解注释/校验限额与内省深度-validate_ValidationContext_MaxIntrospectionDepthRule拆解.md) | `validate.ts`、`ValidationContext.ts`、`MaxIntrospectionDepthRule.ts`、`SingleFieldSubscriptionsRule.ts`、`specifiedRules.ts`；规范 §5 |
| [变量与参数强制转换：values 与 ExecutionArgs 拆解](拆解注释/变量与参数强制转换-values_ExecutionArgs拆解.md) | `values.ts`、`ExecutionArgs.ts`、`execute.ts` 的 `validateExecutionArgs`；变量错误上限 50、默认值与 `args` 只是类型转换结果 |
| [内省与订阅：introspection、getIntrospectionQuery、subscribe 拆解](拆解注释/内省与订阅-introspection_getIntrospectionQuery_subscribe拆解.md) | `introspection.ts`、`getIntrospectionQuery.ts`、`buildClientSchema.ts`、`getOperationAST.ts`、`separateOperations.ts`、`execute.ts` 订阅段、`AsyncWorkTracker.ts`、`cancellablePromise.ts`、`hooks.ts`；规范 §4、§6 与 WebSocket/SSE RFC |
| [检测映射](检测映射.md) | HTTP 入口状态码与媒体类型、文档与校验信号、执行与预算指标、内省判据、订阅与长连接关闭码、检测逻辑骨架与误报治理 |
| [上游原文清单](上游原文/README.md) | 38 个固定版本归档文件（`graphql-js` 23 个、`graphql-spec` 7 个、`graphql-over-http` 8 个）、许可依据与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt) |
| [来源说明](../../参考资料/来源说明/红队与对抗/GraphQL权限与预算.md) | 独立来源登记、固定提交、许可边界、未编译/未运行声明与已知缺口 |

## 关联库内目录

- [Web安全](../README.md)
- [GraphQL](../GraphQL/README.md)
- [WebSocket连接与消息](../WebSocket连接与消息/README.md)
- [检测响应](../../检测响应/README.md)
- [网络检测与协议日志](../../检测响应/检测工程与证据/网络检测与协议日志/README.md)
<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
