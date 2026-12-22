# GraphQL 权限与预算：拆解注释索引

本目录对归档在 [上游原文](../上游原文/README.md) 的 `graphql-js` 17.1.0 固定提交源码与 GraphQL 规范条款做逐段中文拆解。所有行号按固定提交 `a2c082ffab2ac134125420850e8acbaf1c19f828`（`graphql/graphql-js`）的归档文件静态核对，未安装 Node.js、未编译或运行代码。引用中的文件名均相对于 `上游原文/`。

| 拆解文档 | 对应上游原文 | 拆解重点 |
| --- | --- | --- |
| [执行管线与字段收集：execute、Executor、collectFields 拆解](执行管线与字段收集-execute_Executor_collectFields拆解.md) | `graphql-js/src/graphql.ts`（`:166-189,243-260,270-283`）、`src/execution/execute.ts`（`:716-895,981-992`）、`src/execution/Executor.ts`（`:287-397,439-784`）、`src/execution/collectFields.ts`（`:92-128,181-337,385-469`）；规范 §6 Field Collection / Normal and Serial Execution | 请求入口流水线、`validateExecutionArgs`、字段按响应名合并、别名独立成键、`@skip`/`@include` 优先级、fragment 去重与类型条件、串行/并行执行、错误传播与 `defaultFieldResolver` |
| [校验限额与内省深度：validate、ValidationContext、MaxIntrospectionDepthRule 拆解](校验限额与内省深度-validate_ValidationContext_MaxIntrospectionDepthRule拆解.md) | `graphql-js/src/validation/validate.ts`（`:138-199`）、`src/validation/ValidationContext.ts`（`:57,127-169,507-525`）、`src/validation/rules/MaxIntrospectionDepthRule.ts`（全文 `:1-149`）、`src/validation/rules/SingleFieldSubscriptionsRule.ts`（`:71-186`）、`src/validation/specifiedRules.ts`（`:88-131`） | `maxErrors = 100`、fragment 工作量 50,000、`visitedFragments`/`checkedFragments` 记忆化、内省列表深度 3 层为何只管内省、订阅单根字段校验、默认规则集与可替换入口 |
| [变量与参数强制转换：values 与 ExecutionArgs 拆解](变量与参数强制转换-values_ExecutionArgs拆解.md) | `graphql-js/src/execution/values.ts`（`:155-257,414-556`）、`src/execution/ExecutionArgs.ts`（`:23-133`）、`src/execution/execute.ts`（`:716-859,895-914`） | 变量错误上限 50、`Object.hasOwn` 取值、默认值与必填参数运行期兜底、`getArgumentValues` 逐参数匹配、`args` 只是类型转换结果而非授权判断、`abortSignal`/`createResultMap` 等执行选项 |
| [内省与订阅：introspection、getIntrospectionQuery、subscribe 拆解](内省与订阅-introspection_getIntrospectionQuery_subscribe拆解.md) | `graphql-js/src/type/introspection.ts`（`:39-92,95-144,240-372,560-611`）、`src/utilities/getIntrospectionQuery.ts`（`:104-226`）、`src/utilities/buildClientSchema.ts`（`:83-183`）、`src/utilities/getOperationAST.ts`（`:27-48`）、`src/utilities/separateOperations.ts`（`:48-97`）、`src/execution/execute.ts`（`:402-408,527-570,636-657,895-914,1037-1056,1059-1205`）、`src/execution/AsyncWorkTracker.ts`（`:15-140`）、`src/execution/cancellablePromise.ts`（`:10-46`）、`src/execution/hooks.ts`（`:11-38`） | `__Schema.types` 返回全量类型、`__type`/`__typename` 元字段、`typeDepth` 默认 9 上限 100、按 `operationName` 选择操作与按操作拆分文档、订阅单根字段的校验期与运行期双重检查、`contextValue` 只捕获一次与权限撤销、异步工作跟踪和取消 |

<!-- kb-navigation:start -->

- [内省与订阅-introspection_getIntrospectionQuery_subscribe拆解.md](内省与订阅-introspection_getIntrospectionQuery_subscribe拆解.md)
- [变量与参数强制转换-values_ExecutionArgs拆解.md](变量与参数强制转换-values_ExecutionArgs拆解.md)
- [执行管线与字段收集-execute_Executor_collectFields拆解.md](执行管线与字段收集-execute_Executor_collectFields拆解.md)
- [校验限额与内省深度-validate_ValidationContext_MaxIntrospectionDepthRule拆解.md](校验限额与内省深度-validate_ValidationContext_MaxIntrospectionDepthRule拆解.md)

<!-- kb-navigation:end -->
