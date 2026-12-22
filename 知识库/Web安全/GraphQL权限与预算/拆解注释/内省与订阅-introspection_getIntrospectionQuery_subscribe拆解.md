# 内省与订阅：introspection、getIntrospectionQuery、subscribe 拆解

对应上游原文：`graphql-js/src/type/introspection.ts`、`src/utilities/getIntrospectionQuery.ts`、`src/utilities/buildClientSchema.ts`、`src/utilities/getOperationAST.ts`、`src/utilities/separateOperations.ts`、`src/execution/execute.ts`、`src/execution/AsyncWorkTracker.ts`、`src/execution/cancellablePromise.ts`、`src/execution/hooks.ts`（固定提交 `a2c082ffab2ac134125420850e8acbaf1c19f828`）；规范 `Section 4 -- Introspection.md`、`Section 5 -- Validation.md`、`Section 6 -- Execution.md`；RFC `GraphQLOverWebSocket.md`、`GraphQLOverSSE.md`。行号按归档文件静态核对，未编译或运行 `graphql-js`。总览见 [机制与源码拆解](../机制与源码拆解.md)。

本篇回答两个问题：**内省到底暴露什么、默认规则限制了什么？订阅在建立后为什么不会自动重新鉴权？**

## 1. 内省类型与元字段

### 1.1 `__Schema`（`introspection.ts:39-92`）

| 字段 | 行号 | 解析行为 | 安全含义 |
| --- | --- | --- | --- |
| `description` | `:45-48` | `schema.description` | 可能包含团队/环境/内部命名说明 |
| `types` | `:49-55` | `Object.values(schema.getTypeMap())`（`:53`） | **一次返回 schema 中所有命名类型**，包括内省类型自身；不是分页接口，无单次数量限制 |
| `queryType` / `mutationType` / `subscriptionType` | `:56-72` | 取对应根类型，缺失为 `null` | 直接暴露操作入口类型名 |
| `directives` | `:73-90` | `schema.getDirectives()`；`includeDeprecated: true` 才包含已弃用指令（`:84-89`） | 暴露指令名、参数、位置与弃用信息 |

### 1.2 `__Type`（`introspection.ts:240-372`）

| 字段 | 行号 | 行为与注意点 |
| --- | --- | --- |
| `kind` / `name` / `description` / `specifiedByURL` | `:246-291` | 标量、对象、接口、联合、枚举、输入对象、列表、非空（`:249-275`）；描述文本与标量 URL 会被输出 |
| `fields(includeDeprecated:)` | `:292-308` | 仅对象/接口；默认过滤 `deprecationReason != null` 的字段（`:303-305`），传 `includeDeprecated: true` 返回全部；内部 `Object.values(type.getFields())`（`:302`） |
| `interfaces` | `:309-316` | 对象/接口实现的接口列表 |
| `possibleTypes` | `:317-324` | 仅抽象类型；`schema.getPossibleTypes(type)`（`:321`），直接给出接口/联合的全部运行时对象类型 |
| `enumValues(includeDeprecated:)` | `:325-341` | 枚举值列表与弃用信息 |
| `inputFields(includeDeprecated:)` | `:342-358` | 输入对象字段（参数/输入类型），默认过滤已弃用 |
| `ofType` | `:359-362` | 拆解 LIST/NON_NULL 包装类型；也是查询生成器 `typeDepth` 递归展开的对象 |
| `isOneOf` | `:363-370` | 输入对象是否为 `@oneOf` |

`__Field`（`:375` 起）、`__InputValue`（`:421` 起）、`__EnumValue`（`:463` 起）、`__TypeKind`（`:511` 起）继续给出参数、默认值、弃用原因等细节。`__Directive`（`:95-144`）给出指令名、描述、`isRepeatable`、`locations` 与参数（`:101-143`）。这些信息对客户端工具是必要的，但合在一起就是**完整的 API 地图**：类型名、字段名、参数默认值、枚举值、弃用标记、描述文本，均属于攻击者侦察可直接利用的资产信息。

### 1.3 三个元字段（`introspection.ts:560-584`）

| 元字段 | 定义 | 行号 | 行为 |
| --- | --- | --- | --- |
| `__schema: __Schema!` | `SchemaMetaFieldDef` | `:560-565` | 解析器直接返回当前 `schema`（`:564`） |
| `__type(name: String!): __Type` | `TypeMetaFieldDef` | `:568-574` | `schema.getType(name)`（`:573`），可逐个按名取类型 |
| `__typename: String!` | `TypeNameMetaFieldDef` | `:577-582` | 返回 `parentType.name`（`:581`），即当前对象的运行时类型名 |

边界：

- 规范把 `__typename` 定义为任何 Object / Interface / Union 选择集中的隐式元字段，但**不能作为订阅的根字段**（`Section 4 -- Introspection.md:69-84`，特别 `:83-84`）。
- `__schema` / `__type` 只在查询操作的根类型上可访问（`Section 4 -- Introspection.md:86-98`），且是隐式元字段，不出现在 `__Type.fields` 列表中（`:80-81`）。
- `introspectionTypes`（`introspection.ts:585-595`）列出 8 个内省类型；`isIntrospectionType()`（`:609-611`）按名称比较，供框架/规则识别内省类型。
- `__typename` 也是默认抽象类型解析器的优先依据：`defaultTypeResolver` 先看 `value.__typename` 是否为字符串（`execute.ts:926-931`）。把业务对象内部 `__typename` 暴露给客户端是否安全，取决于该字符串是否泄露内部类名/服务名。

## 2. `getIntrospectionQuery()` 与 `buildClientSchema()`

### 2.1 生成器选项与 `typeDepth`

`getIntrospectionQuery(options)`（`getIntrospectionQuery.ts:104-226`）默认选项（`:105-115`）：

| 选项 | 默认 | 生成内容 | 行号 |
| --- | --- | --- | --- |
| `descriptions` | `true` | 输出 `description` | `:106,117` |
| `specifiedByUrl` | `false` | `specifiedByURL` | `:107,118-120` |
| `directiveIsRepeatable` | `false` | `isRepeatable` | `:108,121-123` |
| `schemaDescription` | `false` | schema 级 `description` | `:109,124-126` |
| `inputValueDeprecation` | `false` | 输入值 `includeDeprecated: true` 等 | `:110,128-130` |
| `experimentalDirectiveDeprecation` | `false` | 指令弃用字段 | `:111,131-133` |
| `oneOf` | `false` | `isOneOf` | `:112,134` |
| `typeDepth` | `9` | `ofType` 递归层数 | `:113` |

`ofType(level, indent)`（`:135-149`）：

- `level <= 0` 返回空串（`:136-138`），即不继续展开 `ofType`；
- `level > 100` 在**客户端生成阶段**直接抛 `Error('Please set typeDepth to a reasonable value between 0 and 100; the default is 9.')`（`:139-143`）；
- 每层递归 `ofType { name kind ...(level - 1) }`（`:144-148`）。

**这不是服务端限制**：服务端只看到最终字符串，手写任意深度的 `ofType` 链不会被这个生成器检查；`typeDepth` 只影响客户端工具生成多深的类型包装展开（适合处理服务端限制查询深度/复杂度时降低展开，注释 `:53-61`）。若服务端要限制内省，必须在服务端规则/解析层实现（见 [校验限额拆解](校验限额与内省深度-validate_ValidationContext_MaxIntrospectionDepthRule拆解.md)）。

### 2.2 生成的标准内省查询为何能通过默认规则

生成查询的整体结构（`:151-225`）：

- `query IntrospectionQuery { __schema { ... } }`（`:152-153`）；
- `__schema.types { ...FullType }`（`:158-160`）；
- `fragment FullType on __Type { kind name description fields(includeDeprecated: true) { ... } inputFields { ... } interfaces { ... } enumValues(includeDeprecated: true) { ... } possibleTypes { ... } }`（`:177-210`）；
- `fragment InputValue on __InputValue { ... }`（`:212-219`）；
- `fragment TypeRef on __Type { kind name ofType { ... } }`（`:221-224`）。

在 `MaxIntrospectionDepthRule` 的计数口径下（只对 `fields`/`interfaces`/`possibleTypes`/`inputFields` 计数）：`FullType` 中这四个字段各计 **depth 1**，其内部只展开 `TypeRef` 的 `ofType` 链，不再出现被计数列表。因此**默认推荐的内省查询在 `MAX_LISTS_DEPTH = 3` 下合法**；`typeDepth` 再大也不增加该规则的计数深度（规则不数 `ofType`），但会增加响应体积与嵌套解析负担。

### 2.3 `buildClientSchema()`：内省结果的客户端重建

`buildClientSchema(introspection, options)`（`buildClientSchema.ts:83-146`）：

- 源码注释明确：重建出的 `GraphQLSchema` 可用于 `graphql-js` 工具，但**不能用来执行查询**，因为内省不包含 `resolver`、`parse`、`serialize` 等服务端内部机制（`:53-63`）。
- `devAssert` 检查 `introspection.__schema` 是对象（`:87-94`）；缺失或不完整直接抛错，注释提醒调用方先检查响应中的 `errors`（`:62-63`）。
- 用 `schemaIntrospection.types.map(...)` 重建 `typeMap`（`:100-105`），并用内置标量/内省类型替换同名项（`:107-112`）；根类型来自 `queryType` / `mutationType` / `subscriptionType`（`:115-128`）。
- `assumeValid` 直接传给 `new GraphQLSchema`（`:145`）——跳过 schema 自检属于工具选项，不是服务端校验。
- `getType()`（`:150-167`）在遇到 LIST / NON_NULL 缺 `ofType` 时抛 `Decorated type deeper than introspection query.`（`:151-161`）；`getNamedType()`（`:169-183`）遇到未知类型名抛包含 `unknown type: ... Ensure that a full introspection query is used...` 的错误（`:175-180`）。

**审计结论**：拿到的内省结果是“schema 的结构副本”，攻击者可据此离线构造最深、最宽、参数最复杂的探测查询；它不能让攻击者直接“执行”schema（没有解析器业务逻辑）。是否开放内省、对谁开放、是否裁剪描述文本与弃用信息，是服务端策略而非 `buildClientSchema` 能控制的。

### 2.4 多操作选择辅助：`getOperationAST()` 与 `separateOperations()`

同一文档可以包含多个操作（`query A`、`query B`、`mutation C`），由请求里的 `operationName` 选择实际执行者。两个工具函数常被网关/审计代码用来做“只分析将要执行的那个操作”：

- `getOperationAST(documentAST, operationName)`（`getOperationAST.ts:27-48`）：未提供 `operationName` 时，只返回文档中唯一操作；遇到第二个操作立即返回 `null`（`:34-41`）。提供 `operationName` 时返回名字匹配的操作定义（`:42-44`）；找不到返回 `null`（`:24,47`）。**审计含义**：只按文本里第一个 `operationDefinition` 计算成本或做静态规则，会被 `operationName` 选中的另一个操作绕过；返回 `null` 也不区分“多操作未指定”与“名字不存在”，错误分类需要自行处理。
- `separateOperations(documentAST)`（`separateOperations.ts:48-97`）：先为每个 fragment 收集依赖（`:55-68`），再对每个操作取直接依赖并做传递闭包（`:73-78`），输出只含该操作及其可达 fragment、保持原始定义顺序的新文档（`:85-93`）。匿名操作的键是空字符串（`:80-81`）。**审计含义**：按操作拆开后再做深度/复杂度/规则检查，比在整份文档上做文本扫描更接近真实执行；注意 `separateOperations` 只做静态拆分，不选操作、不校验、不处理变量。

## 3. `subscribe()` 管线与 `SingleFieldSubscriptionsRule` 的衔接

### 3.1 校验规则不是 `subscribe()` 自动运行的

`SingleFieldSubscriptionsRule` 属于 `specifiedRules`（`specifiedRules.ts:103`），只在 `validate()` 被调用时运行；而 `subscribe()` 底层只调用 `validateSubscriptionArgs()` → `validateExecutionArgs()`（`execute.ts:895-904`），这条链**不执行文档校验规则**。直接使用 `subscribe()` 的宿主如果先前没有调用 `validate(schema, document)`，则：

- 订阅多根字段/根字段带 `@skip`/`@include`/根字段为内省字段，不会得到校验期的详细错误；
- 运行期 `executeSubscription()` 仍会检查 `collectFields` 后 `groupedFieldSet.size === 1`（`execute.ts:1081-1095`），但这发生在**按实际变量值收集字段之后**，且只保证“恰好一个”，不覆盖 `@skip`/`@include` 与内省根字段的全部静态规则。

校验期与运行期的字段收集差异也值得注意：`SingleFieldSubscriptionsRule` 用虚拟空变量值调用 `collectFields(..., forbidSkipAndInclude = true)`（`SingleFieldSubscriptionsRule.ts:111-133`），所以 `@skip`/`@include` 在静态检查中被直接禁止；运行期 `executeSubscription` 则使用真实 `variableValues`（`execute.ts:1081-1088`）。两层是互补关系，不能互相替代。

### 3.2 `validateSubscriptionArgs()` 与错误/异常边界

| 函数 | 行号 | 行为 |
| --- | --- | --- |
| `validateSubscriptionArgs(args)` | `execute.ts:895-904` | 先 `validateExecutionArgs(args)`；若返回错误数组则原样返回（`:899-901`）；否则断言操作是 subscription 并返回 |
| `assertSubscriptionExecutionArgs()` | `execute.ts:906-914` | 非 subscription 操作**抛** `Expected subscription operation.`（`:912`）——注意这是异常，不是请求错误数组 |

也就是说：变量错误、选不到操作属于 `{ errors }` 返回值；把 query/mutation 传给 `subscribe()` 属于调用方错误，直接抛异常。

### 3.3 `subscribe()` / `subscribeImpl()`

`subscribe()`（`execute.ts:527-538`）只是 tracing 包装，实际逻辑在 `subscribeImpl()`（`:540-570`）：

1. `validateSubscriptionArgs(args)`（`:547`）；
2. 参数校验失败（返回错误数组）直接返回 `{ errors }`，**不建立事件流**（`:550-552`）；
3. 调用 `createSourceEventStream(validatedExecutionArgs)` 建立源事件流（`:554`）；
4. 若结果是 Promise，等它 resolve 后若为 AsyncIterable 则 `mapSourceToResponseEvent`，否则原样返回（`:556-564`）；
5. 同步结果若为 AsyncIterable，同样映射为响应流，否则返回该结果（`:567-569`）。

`subscribe()` 的文档注释声明：**不支持增量投递（`@defer`/`@stream`）**，如果订阅里出现需要增量投递的字段，会在指令位置产生字段错误（`:430-433`）。需要增量执行时使用 `experimentalExecuteIncrementally`（`execute.ts:216-219`）等其他入口。

### 3.4 `createSourceEventStream()` 与 `executeSubscription()`

`createSourceEventStream()`（`execute.ts:636-657`）：

- 若传入对象没有 `operation`（即直接把旧式 `ExecutionArgs` 传进来），**抛** `Passing ExecutionArgs to createSourceEventStream() was removed in graphql-js@17.0.0; call validateSubscriptionArgs() first and pass the result instead, or use subscribe() for the full subscription pipeline.`（`:639-643`）；
- 调用 `executeSubscription(validatedExecutionArgs)`（`:646`）；
- 同步结果直接返回；返回 Promise 时把拒绝映射为 `{ errors: [ensureGraphQLError(error)] }`（`:647-651`），同步异常同样映射（`:654-656`）。

`executeSubscription()`（`execute.ts:1059-1167`）的详细步骤：

| 步骤 | 行号 | 说明 |
| --- | --- | --- |
| 解构执行参数（含 `contextValue`、`variableValues`、`hideSuggestions`、`externalAbortSignal`） | `:1062-1071` | `contextValue` 在此只取一次 |
| 取订阅根类型 | `:1073-1079` | 无订阅类型抛 `Schema is not configured to execute subscription operation.` |
| `collectFields()` 收集根字段 | `:1081-1088` | 只用一次根选择集 |
| 运行时单根字段兜底 | `:1090-1095` | 大小不为 1 抛 `Subscription must select exactly one top level field.` |
| 取唯一根字段、查找 `fieldDef` | `:1097-1113` | 字段未定义抛 `The subscription field "<name>" is not defined.` |
| 创建共享执行上下文、`info`、`path` | `:1115-1127` | 共享上下文里带 AbortController 与异步工作跟踪 |
| 检查外部取消 | `:1133` | `externalAbortSignal?.throwIfAborted()` |
| 强制转换根字段参数 | `:1137-1143` | `getArgumentValues(...)`，规则同普通字段（见 [变量与参数拆解](变量与参数强制转换-values_ExecutionArgs拆解.md)） |
| 选择订阅解析器 | `:1147-1148` | `fieldDef.subscribe ?? validatedExecutionArgs.subscribeFieldResolver` |
| 调用解析器 | `:1153` | `resolveFn(rootValue, args, contextValue, info)` |
| 处理 Promise / 同步结果 / 异常 | `:1155-1166` | 同步异常外包 `locatedError` 并带字段节点与路径 |

`resolvePromisedEventStream()`（`:1169-1183`）在 Promise 分支把外部 `abortSignal` 传给 `cancellablePromise`（`:1174-1176`）；若因中止而拒绝，则忽略地对原 Promise 挂上 `closeEventStream` 清理（`:1177-1181`）。`closeEventStream()`（`:1185-1189`）对 AsyncIterable 调 `returnIteratorCatchingErrors` 关闭迭代器。

`assertEventStream()`（`:1191-1205`）对非 AsyncIterable 返回抛 `Subscription field must return Async Iterable. Received: ${inspect(result)}.`——**错误文本内联了 `inspect(result)`**，若解析器误返回含内部字段的对象，错误消息可能泄露对象结构（最终是否输出取决于错误格式化与 `originalError` 处理）。

### 3.5 `mapSourceToResponseEvent()`：每个事件重新执行字段，但不重新认证

`mapSourceToResponseEvent()`（`execute.ts:1037-1056`）：

```ts
function mapFn(payload: unknown): PromiseOrValue<ExecutionResult> {
  const perEventExecutionArgs: ValidatedSubscriptionArgs = {
    ...validatedExecutionArgs,
    rootValue: payload,
  };
  return rootSelectionSetExecutor(perEventExecutionArgs);
}
return mapAsyncIterable(sourceEventStream, mapFn, validatedExecutionArgs.externalAbortSignal);
```

- `mapFn`（`:1044-1050`）对每个事件只做浅拷贝并把 `rootValue` 换成事件负载；**`contextValue`、`variableValues`、解析器、`schema` 都沿用建立订阅时的同一引用**；
- 默认 `rootSelectionSetExecutor` 是 `executeSubscriptionEvent`（`:1040`），后者执行 `new ExecutorThrowingOnIncremental(...).executeRootSelectionSet(false)`（`:402-408`）；
- `mapAsyncIterable` 传入 `externalAbortSignal` 以在取消时终止源流（`:1052-1056`）。

运行期字段级解析器会正常执行，但它拿到的 `args` 与 `contextValue` 都来自订阅建立时那次请求。

## 4. 取消、异步工作跟踪与权限撤销

### 4.1 `AsyncWorkTracker`（`AsyncWorkTracker.ts:15-140`）

| 方法 | 行号 | 行为 |
| --- | --- | --- |
| `add` / `addValues` | `:19-34` | 把 Promise 的可结算（settle）挂到 `release`，递增计数；`addValues` 忽略单值检查异常 |
| `run` / `retain` | `:37-50` | 暂增计数直到回调完成，防止清理期间提前判定空闲 |
| `wait` | `:52-59` | 无挂起异步工作时**同步返回** `undefined`；否则进入 `waitForPendingAsyncWork()` |
| `promiseAll` / `promiseAllTrackOnReject` | `:62-78` | 并行等待一组值；在 `Promise.all` 拒绝时把传入的 `trackOnReject` 继续注册进跟踪器，避免清理遗漏 |
| `collectListValue` / `collectIteratorPromises` / `closeIterator` | `:81-126` | 按声明列表类型遍历值或迭代器，把其中的 Promise 纳入跟踪并在异常时关闭迭代器 |
| `release` | `:128-133` | 计数归零时 resolve 空闲信号 |
| `waitForPendingAsyncWork` | `:135-140` | 循环等待 `idle` 直到计数归零 |

### 4.2 `cancellablePromise`（`cancellablePromise.ts:10-46`）

- `withCancellation()`（`:10-16`）创建可提前 resolve/reject 的包装 Promise，并暴露 `abort(reason)`；
- `cancellablePromise(promise, abortSignal)`（`:19-46`）：若信号已中止，立即以 `abortSignal.reason` 拒绝（`:25-28`）；否则注册 `abort` 监听，中止时移除监听并以同一原因拒绝（`:30-34`）；原 Promise 结算后无论成功失败都清理监听（`:36-43`）。

### 4.3 钩子与取消的实际边界

- `runAsyncWorkFinishedHook()`（`hooks.ts:23-38`）先 `sharedExecutionContext.asyncWorkTracker.wait()`；若可同步完成则直接调用钩子（`:29-32`），否则等 Promise 结算后调用（`:33-37`）。`runHookSafely()`（`:11-20`）吞掉钩子的同步异常并 `ignoreRejection` 其返回值——**钩子失败不影响执行结果**，也不能作为授权或阻断点。
- `AsyncWorkTracker` 只跟踪挂起工作，不是并发上限、超时器或成本计量器；`AbortSignal` 也只是信号，**不负责自动按时触发**（由宿主/网关定时器 `abort()`）。触发后是否真正关闭数据库查询/远端请求，取决于解析器是否监听 `info` 中提供的信号。

### 4.4 权限撤销为什么不会自动生效

| 场景 | `graphql-js` 实际行为 | 源码依据 | 需要补的控制 |
| --- | --- | --- | --- |
| 用户登出/会话吊销后，既有订阅继续推事件 | 每次事件复用同一 `contextValue` 引用，不会重新做连接期认证 | `execute.ts:1062-1071,1044-1049,1153` | 在 `mapSourceToResponseEvent` 外层包装或在事件分发前按当前会话重新解析主体；吊销时主动关闭连接/取消源流 |
| 角色/租户归属被降级或转移 | 根字段解析器收到的 `args` 是订阅建立时的变量值，不会再做归属校验 | `execute.ts:1137-1153` | 每个事件执行时重查对象归属（字段解析器或字段包装层），不要缓存“已验证对象” |
| 订阅建立后身份令牌过期 | `contextValue` 快照不变；`validateExecutionArgs` 不重新运行 | `execute.ts:527-570,895-904` | 在适配器层设最大连接寿命并重连重认证；事件级别按过期时间拒绝 |
| 客户端取消/断开 | 服务端处理 `Complete` 后停止推送新事件，双方忽略在途消息；服务端依赖 `mapAsyncIterable` 与 `return()` 清理 | `GraphQLOverWebSocket.md:156-164`；`execute.ts:1052-1056,1185-1189` | 确保 WebSocket/SSE 适配器在断开时触发取消并释放事件总线订阅 |
| 重复订阅 ID / 未认证执行 | 协议建议 `4403: Forbidden` 拒绝连接、`4401: Unauthorized` 未 ack 即执行、`4409` 重复活跃 ID | `GraphQLOverWebSocket.md:37,105,122` | 适配器实现连接状态机与每连接订阅数配额 |
| SSE 连接占满 | 浏览器对同域 SSE 连接数有限制（提到 6 连接），草案提出单连接模式与 `PUT` 预约 | `GraphQLOverSSE.md:56,60-85` | 把 SSE 连接数与每连接操作数计入配额；同一预约同时最多绑定一条 SSE 连接。后续操作和 `DELETE` 请求须复用该预约令牌（`:70-89`） |

## 5. 审计与检测摘要

完整字段映射见 [检测映射.md](../检测映射.md)。本节只列与本篇源码直接对应的观测点：

| 观测点 | 源码/规范依据 | 检测思路 |
| --- | --- | --- |
| 内省调用量与响应体量 | `introspection.ts:49-55,240-372` | 记录 `__schema` / `__type` 调用频次、响应类型数/字节数；非开发环境突增或来源非常规工具时告警 |
| 内省深链（三层以上被计数列表） | `MaxIntrospectionDepthRule.ts:11,105-118` | 默认校验会以 `Maximum introspection depth exceeded` 拒绝；监控该校验错误可发现刻意深链 |
| 内省是否实际关闭 | `validate.ts:141`（可替换规则）；`specifiedRules.ts:88-90,130` | 审计服务端实际传入的规则集，而非只确认依赖版本 |
| 订阅单根字段违规 | `SingleFieldSubscriptionsRule.ts:71-186`；`execute.ts:1090-1095` | 监控 `must select (only )?one top level field` 错误；若直接调用 `subscribe()` 未见校验错误要多加注意 |
| 订阅解析器返回非 AsyncIterable | `execute.ts:1191-1205` | 错误文本含 `Received:` 对象检查输出；结合错误响应日志审计信息泄露 |
| WebSocket/SSE 连接与订阅配额 | `GraphQLOverWebSocket.md:37,105,122`；`GraphQLOverSSE.md:56-85` | 采集连接数、每连接活跃订阅数、重复 ID 断开（4409）、未认证执行（4401）、拒绝连接（4403） |
| 权限撤销后仍活跃的订阅 | `execute.ts:1044-1049,1062-1071` | 把身份吊销/登出事件与订阅连接活跃时间、事件发送记录关联 |
| 增量指令（`@defer`/`@stream`） | `execute.ts:430-433,216-219` | `subscribe()` 路径出现增量指令会报字段错误；统计含增量指令的查询与分块长连接 |

## 6. 下一步阅读

- [机制与源码拆解](../机制与源码拆解.md)：内省限制、订阅权限撤销与预算模型全貌；
- [校验限额与内省深度拆解](校验限额与内省深度-validate_ValidationContext_MaxIntrospectionDepthRule拆解.md)：`MaxIntrospectionDepthRule` 与 `SingleFieldSubscriptionsRule` 逐行；
- [变量与参数强制转换拆解](变量与参数强制转换-values_ExecutionArgs拆解.md)：`validateExecutionArgs` 与参数取值；
- [检测映射.md](../检测映射.md)：内省、HTTP 入口与长连接的检测字段映射。
