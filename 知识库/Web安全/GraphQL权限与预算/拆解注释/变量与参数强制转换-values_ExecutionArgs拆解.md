# 变量与参数强制转换：values 与 ExecutionArgs 拆解

对应上游原文：`graphql-js/src/execution/values.ts`（`:155-257,414-556`）、`src/execution/ExecutionArgs.ts`（全文）、`src/execution/execute.ts`（`:716-859,895-914`）（固定提交 `a2c082ffab2ac134125420850e8acbaf1c19f828`）。行号均按归档文件静态核对，未编译或运行 `graphql-js`。总览见 [机制与源码拆解](../机制与源码拆解.md)，执行器调用链见 [执行管线与字段收集拆解](执行管线与字段收集-execute_Executor_collectFields拆解.md)。

本篇回答一个具体问题：**一个 GraphQL 请求里的 `variables` 和字段参数，在进入解析器之前到底被谁检查、检查成什么样、哪些检查根本不在这里做？**

## 1. `ExecutionArgs`：调用方交给执行器的输入

`ExecutionArgs`（`ExecutionArgs.ts:23-67`）是 `execute` / `executeSync` / `subscribe` 共用的参数对象。它只是 TypeScript 接口，**没有运行期字段校验**；调用方多传、少传或传错类型，取决于执行器内部各自取值时的行为。

| 字段 | 行号 | 含义与安全影响 |
| --- | --- | --- |
| `schema` | `:25` | 执行所用 schema；`assertValidSchema` 在执行参数校验开头调用（`execute.ts:737`），schema 无效会直接抛错而不是返回错误数组 |
| `document` | `:27` | 已解析的文档 AST；本函数不做语法解析 |
| `rootValue` | `:29` | 传给根选择集解析器的 `source` |
| `contextValue` | `:31` | 注释原文是“Application context value passed to every resolver”，通常承载已认证主体；`graphql-js` 只透传，不检查、不刷新 |
| `variableValues` | `:33` | 原始变量对象（未强制转换）；后续由 `getVariableValues` 转换 |
| `operationName` | `:35` | 多操作文档中选中哪个操作；为空且文档有多个操作会在 `execute.ts:749-753` 返回请求错误 |
| `fieldResolver` | `:37` | 字段未定义自己的 `resolve` 时的默认解析器；默认 `defaultFieldResolver`（`execute.ts:981-991`） |
| `typeResolver` | `:39` | 抽象类型未定义 `resolveType` 时的默认类型解析器；默认实现会先读 `value.__typename`（`execute.ts:926-931`） |
| `subscribeFieldResolver` | `:41` | 订阅根字段未定义 `subscribe` 时的默认订阅解析器；默认仍是 `defaultFieldResolver`（`execute.ts:850`） |
| `hideSuggestions` | `:43` | 是否从错误文本中去掉 “Did you mean” 建议；默认 `false`（`execute.ts:796`） |
| `abortSignal` | `:45` | 外部取消信号；执行器只响应已中止状态并注册监听，不会自动按耗时触发 |
| `enableEarlyExecution` | `:47` | 增量执行是否允许提前启动可提前完成的字段（`enableEarlyExecution === true` 才开启，`execute.ts:855`） |
| `hooks` | `:49` | 执行钩子，目前接口只有 `asyncWorkFinished`（`ExecutionArgs.ts:129-133`） |
| `createResultMap` | `:57` | 每次执行收集字段集时创建结果映射的工厂；注释要求返回**空、可变、建议 null 原型**的对象，以支持 `__proto__` 等任意响应名而不触发继承 setter（`:50-57`）。默认值为 `Object.create(null)`；自定义工厂若返回 `{}`，别名写成 `__proto__` 时就值得单独审计 |
| `options.maxCoercionErrors` | `:59-66` | 变量强制转换错误上限（默认 50，`execute.ts:800`）；标注 `@internal` |

**要点**：`contextValue` 的“已认证用户”语义完全来自调用约定；`createResultMap` 与 `maxCoercionErrors` 是调用方可改的行为选项，审计时要看真实调用处传了什么，而不是只看接口注释。

## 2. `ValidatedExecutionArgs`：执行期内部合同

`validateExecutionArgs()` 通过后返回 `ValidatedExecutionArgs`（`ExecutionArgs.ts:75-115`）。与输入相比，它把缺省值落成确定值、把解析器选成确定函数，并把 `contextValue`、原始变量、fragment 表一起带进执行期。

| 字段 | 行号 | 说明 |
| --- | --- | --- |
| `fragmentDefinitions` / `fragments` | `:84` / `:86` | `fragments` 额外携带 fragment 级变量签名，供实验性 fragment 变量使用（`execute.ts:760-778`） |
| `rootValue` / `contextValue` | `:88` / `:90` | 原样带入；`contextValue` 不复制、不重新认证 |
| `operation` | `:92` | 选中的操作定义 |
| `variableValues` | `:94` | `VariableValues` 结构（`values.ts` 中的 `sources` 与 `coerced`） |
| `rawVariableValues` | `:96` | 原始变量对象（`rawVariableValues ?? {}`，`execute.ts:798`）；用于诊断/钩子，不参与强制转换 |
| `fieldResolver` / `typeResolver` / `subscribeFieldResolver` | `:98` / `:100` / `:102` | 已用 `?? default...` 填成非空函数（`execute.ts:848-850`） |
| `hideSuggestions` | `:104` | 布尔化后的值 |
| `errorPropagation` | `:106` | 默认 `true`；文档中出现 `@disableErrorPropagation` 时为 `false`（`execute.ts:834-837`） |
| `externalAbortSignal` | `:108` | `undefined` 或外部 `AbortSignal` |
| `enableEarlyExecution` | `:110` | 严格布尔 |
| `createResultMap` | `:112` | 透传 |
| `hooks` | `:114` | 透传 |

`ValidatedSubscriptionArgs`（`:118-121`）只是在类型上把 `operation` 收窄为 `SubscriptionOperationDefinitionNode`；运行期由 `assertSubscriptionExecutionArgs` 检查并抛 `Expected subscription operation.`（`execute.ts:906-914`）。

## 3. `validateExecutionArgs()`：进入执行器前的最后检查

`validateExecutionArgs(args)`（`execute.ts:716-859`）按固定顺序做四类事，**其中没有文档规则校验**：

| 顺序 | 动作 | 行号 | 失败形态 |
| --- | --- | --- | --- |
| 1 | `assertValidSchema(schema)` | `:737` | 直接抛错（schema 配置错误属于服务端错误） |
| 2 | 遍历 `document.definitions`，按 `operationName` 选操作、同时收集 fragment 与 fragment 变量签名 | `:739-782` | — |
| 3 | 多操作但未给 `operationName` → `Must provide operation name if query contains multiple operations.` | `:747-753` | 返回 `GraphQLError[]` |
| 4 | `operationName` 找不到 → `Unknown operation named "<name>".`；完全没有操作 → `Must provide an operation.` | `:784-788` | 返回 `GraphQLError[]` |
| 5 | fragment 变量签名错误直接返回 | `:791-793` | 返回 `GraphQLError[]` |
| 6 | 组装 `coercionOptions = { maxErrors: options?.maxCoercionErrors ?? 50, hideSuggestions }` 并调用变量强制转换 | `:795-832` | 转换错误返回 `GraphQLError[]`（`:830-832`） |
| 7 | 计算 `errorPropagation`，组装 `ValidatedExecutionArgs` | `:834-858` | — |

几个容易误读的点：

- **`maxCoercionErrors` 默认 50，只统计变量强制转换错误**；文档规则校验的 `maxErrors` 默认 100 属于 `validate()`（见 [校验限额拆解](校验限额与内省深度-validate_ValidationContext_MaxIntrospectionDepthRule拆解.md)），两者不是同一个计数器。
- **`validateExecutionArgs()` 不调用 `validate()`**。直接调用 `execute()` 或 `subscribe()` 的宿主必须自己先做文档校验，否则 `SingleFieldSubscriptionsRule`、`OverlappingFieldsCanBeMergedRule`、自定义深度/复杂度规则都不会执行。`graphql()` 会自动先校验（`graphql.ts:181-187`），低层入口不会。
- `hideSuggestions` 只影响错误里的字段/参数建议文本（`:796` 传给变量转换与后续 `ValidatedExecutionArgs`），不隐藏字段名、类型名、参数名本身。
- `validateSubscriptionArgs()`（`execute.ts:895-904`）先调用 `validateExecutionArgs(args)`，若返回错误数组就原样返回（`:899-901`）；成功后**断言操作类型是 subscription，不是则抛 `Expected subscription operation.`**（`:902,906-914`）——这是抛异常而非错误数组，与请求级错误不同。

## 4. `getVariableValues()`：变量错误上限与“N+1”条错误

`getVariableValues()`（`values.ts:155-187`）接收变量定义节点、原始 `inputs` 和 `{ maxErrors, hideSuggestions }`：

- `maxErrors` 只有在非 `null` 时才生效（`:162,169` 的 `maxErrors != null` 判断）。**独立调用 `getVariableValues` 而不传 `maxErrors` 时，错误数量无上限**；`validateExecutionArgs` 总会传 50（`execute.ts:799-802`）。
- 错误回调（`:168-176`）在**压入新错误之前**检查 `errors.length >= maxErrors`，一旦触顶就抛 `GraphQLError('Too many errors processing variables, error limit reached. Execution aborted.')`（`:170-172`）。
- 这个哨兵错误被外层 `try/catch` 捕获后再 `errors.push(ensureGraphQLError(error))`（`:182-184`）。因此**实际返回的错误数可以达到 `maxErrors + 1`**：前面的业务错误加上这条中止哨兵。源码文档示例（`:140-152`）在 `maxErrors: 1` 时注释也写 `result.errors.length; // => 2`。
- 没有错误时返回 `{ variableValues }`（`:179-181`）；有错误时返回 `{ errors }`，**不返回已成功转换的部分变量**。调用方拿不到部分结果，只能修复变量后重试。

## 5. `coerceVariableValues()`：取值、默认值与错误包装

`coerceVariableValues()`（`values.ts:189-257`）只在**变量定义列表**上迭代（`:198`），不会遍历 `inputs` 里多余的键：

| 步骤 | 行号 | 行为 |
| --- | --- | --- |
| 初始化 | `:196-197` | `sources`、`coerced` 都用 `Object.create(null)`，避免 `__proto__`、`constructor` 等键与原型链冲突 |
| 变量签名 | `:199-204` | `getVariableSignature(schema, varDefNode)` 失败（如类型不存在/非输入类型）时 `onError` 后跳过该变量 |
| 读原始值 | `:207` | `Object.hasOwn(inputs, varName) ? inputs[varName] : undefined`，显式规避原型链上的同名属性 |
| 缺省：有默认值 | `:208-225` | 记录 `sources[varName] = { signature }`，调用 `maybeUseDefaultValue`；默认值自身非法时报 `Variable "$x" has invalid default value...`（`:216-224`） |
| 缺省：可空且无默认 | `:226-228` | 省略该变量（`coerced` 中不存在该键） |
| 缺省：非空且无默认 | 落入 `:234-253` | `coerceInputValue(undefined, varType)` 返回 `undefined` 后走 `validateInputValue` 报错（如 `Variable "$x" of required type "T!" was not provided.`） |
| 提供值 | `:231-237` | `sources[varName] = { signature, value }`；`coerceInputValue(value, varType)` 成功则写入 `coerced[varName]` |
| 提供值但非法 | `:238-253` | 用 `validateInputValue` 收集路径与原因，包装为 `Variable "$x" has invalid value...` |

**`sources` 与 `coerced` 的分工**：`sources` 保留原始值、签名，供实验性 fragment 变量按作用域查找（`coerceArgument` 在 `values.ts:502-510` 判断 `fragmentVariableValues?.sources[variableName]`）；`coerced` 是解析器实际看到的值。`maybeUseDefaultValue()`（`:259-...`）的注释明确说明：校验应当已经拒绝非法默认值；如果校验被跳过，这里可能抛错并被转换成校验风格错误（`:266-270`）。

**审计含义**：

- 未在操作中声明的变量会被本函数静默忽略；如果网关/审计规则只看 `variables` 键名判断“用户是否传了 `role`”，而 schema 并未声明该变量，则服务端根本不会使用它。
- 操作变量默认值来自 `operation.variableDefinitions`（`execute.ts:795`）。允许客户端提交操作文档时，即使 `variables` 为空，客户端仍能通过变量定义指定默认值（`values.ts:208-225`）。字段参数默认值由服务端 schema 定义，在参数缺省或引用的变量没有提供值且无变量默认值时才可能生效。审计应记录取值来源，按最终实参检查权限和预算。
- `Object.hasOwn` 防的是原型链取值，不等于对输入对象做深拷贝或冻结；恶意 `__proto__` 文本是否被解析成自有属性取决于 JSON 解析器，不在本文件范围内。

## 6. `getArgumentValues()` 与 `coerceArgument()`：字段参数取值

执行器在调用解析器前调用 `getArgumentValues`（调用点 `Executor.ts:679-685`）。实现（`values.ts:414-442`）：

- `if (def.args.length === 0) return coercedValues;`（`:422-424`）——字段/指令没有声明参数时直接返回空对象，**不会读取节点上的任何参数**。
- `getArgumentNodeMap(node.arguments ?? [])`（`:426,444-452`）把 AST 参数节点建成 `Map`，重名时后者覆盖前者；重名参数本应由 `UniqueArgumentNamesRule` 在校验期拒绝，若校验被跳过则静默取最后一个。
- 遍历的是 **schema 定义的 `def.args`**（`:428-440`），不是查询里的实参列表；查询里多写的未声明参数在 `getArgumentValues` 层被忽略（校验期的 `KnownArgumentNamesRule` 才会拒绝）。

`coerceArgument()`（`:456-556`）对每个已声明参数：

| 情况 | 行号 | 行为 | 审计含义 |
| --- | --- | --- | --- |
| AST 中未提供该参数且参数必填 | `:477-487` | 抛 `Argument "x" of required type "T!" was not provided.` | 校验被跳过时成为运行期兜底；抛错会被执行器按字段错误处理 |
| 未提供且参数可选 | `:488-494` | `maybeUseDefaultValue` 填默认值 | schema 默认值决定最终权限范围 |
| 参数是变量且变量未出现在 `coerced` 中 | `:502-510` | 参数非必填时按“未提供”走默认值（`:511-519`）；必填则继续走字面量转换并报非法/缺失 | 变量定义默认值在 `coerceVariableValues` 阶段已处理；这里处理的是“整个变量未传”且参数有自己默认值的情况 |
| 字面量或变量取值 | `:522-527` | `coerceInputLiteral(...)` 递归转换 | 输入对象/列表的深度与元素数量上限不在此文件；本专题未归档 `coerceInputValue.ts`，不对其复杂度下结论 |
| 转换返回 `undefined` | `:528-554` | `validateInputLiteral` 抛 `Argument "x" of type "T" has invalid value...` | 解析器不会被调用，错误进入该字段的错误通道 |
| 成功 | `:555` | `coercedValues[argName] = coercedValue` | 解析器拿到的 `args` 就是类型转换结果 |

## 7. 强制转换 ≠ 授权：`args` 进入解析器之后

`Executor.executeField()`（`Executor.ts:632-725`）在 `try` 块里先取参数（`:679-685`）、构造 `info`（`:664-672`），再调用 `resolveFn(source, args, contextValue, info)`（`:690`），异常统一交给 `handleFieldError`（`:721-724`）。也就是说：

| 解析器收到的实参 | 来源 | 是否经过权限判断 |
| --- | --- | --- |
| `source` | 父字段解析结果或 `rootValue` | 否；由父解析器决定暴露哪些字段/对象 |
| `args` | `getArgumentValues` 对 schema 声明参数的类型转换结果 | **否**；只保证类型合法（且校验器已运行的话还保证必填/取值合法） |
| `contextValue` | 请求建立时传入并由 `validateExecutionArgs` 原样透传 | 否；`graphql-js` 不认识其中任何字段 |
| `info` | 字段名、路径、父类型、返回类型、schema、变量值等 | 否；只是元数据 |

结论与审计动作：

1. **`ID` 类型不等于归属校验**。`user(id: "42")` 里的 `"42"` 只是一个通过类型转换的字符串；对象级授权（IDOR/BOLA）必须在解析器里用 `contextValue` 的主体查归属，或由统一的字段包装层处理。
2. **参数默认值就是权限边界的一部分**。`coerceArgument` 在缺省时会稳定地填充 schema 默认值（`:488-494`）；默认值过宽时，“不传参数”反而得到更大范围，应与显式传参一起审计。
3. **校验被跳过时，错误行为会改变**：多余参数被忽略、重名参数取最后一个、缺必填参数变为解析器调用时的字段级错误（可导致部分数据返回）。这些都是“只在 `validate()` 运行”的约束在执行期的兜底差异。
4. **变量错误上限可被调用方调高或取消**：`options.maxCoercionErrors` 由宿主传入（`execute.ts:800`），独立调用 `getVariableValues` 可不设上限；审计时核对真实配置与调用点。
5. **自定义 `createResultMap` 需要原型安全**：字段别名可以取 `__proto__` 之类响应名，默认 null 原型工厂（`ExecutionArgs.ts:50-57`）避免了继承 setter；替换实现时建议保留 `Object.create(null)`。
6. **`info` 不是策略对象**：它提供 `fieldName`、`path`、`schema`、`variableValues` 等，可用于日志与策略判断，但没有任何内置强制点。

## 8. 审计清单

| 检查项 | 源码依据 | 建议 |
| --- | --- | --- |
| 是否在直接调用 `execute`/`subscribe` 前运行了 `validate` | `execute.ts:716-859` 不做文档规则校验 | 低层入口封装层强制先校验，或只使用已封装的统一入口 |
| `maxCoercionErrors` 实际值 | `execute.ts:799-802`；`values.ts:169-172` | 明确记录默认 50 是否被覆盖；监控变量错误风暴（上限 + 1 条哨兵错误） |
| 变量默认值与参数默认值 | `values.ts:208-229,488-494` | 分别审计操作文档中的变量默认值与 schema 参数默认值，检查最终实参是否扩大访问范围 |
| 超长列表/超大输入对象 | `values.ts:414-556` 只做类型转换；递归实现在未归档的 `coerceInputValue.ts` | 在 schema/参数校验或解析器层限制 `first`/`limit`/列表长度/输入字段数 |
| 解析器是否用 `contextValue` 对 `args` 做归属校验 | `Executor.ts:679-690` | 统一字段包装或逐解析器检查，特别关注按 ID 取单对象的字段 |
| 自定义 `createResultMap` | `ExecutionArgs.ts:50-57,112` | 保持 null 原型，避免响应名 `__proto__` 写入原型 |
| `abortSignal` 是否真的传到下游 | `ExecutionArgs.ts:45,108` | 在解析器/客户端层监听取消，配合服务端超时，而非只依赖 `graphql-js` |
| `errorPropagation` 与错误展示 | `execute.ts:834-837`；`Executor.ts:721-724,755-784` | 统一错误格式化与日志脱敏；不要把 `hideSuggestions` 当作脱敏 |

下一步阅读：[内省与订阅拆解](内省与订阅-introspection_getIntrospectionQuery_subscribe拆解.md)、[执行管线与字段收集拆解](执行管线与字段收集-execute_Executor_collectFields拆解.md)。
