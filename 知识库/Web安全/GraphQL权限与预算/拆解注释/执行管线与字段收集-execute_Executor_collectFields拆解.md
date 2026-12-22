# 执行管线与字段收集：execute、Executor、collectFields 拆解

对应上游原文：`graphql-js/src/graphql.ts`、`src/execution/execute.ts`、`src/execution/Executor.ts`、`src/execution/collectFields.ts`（固定提交 `a2c082ffab2ac134125420850e8acbaf1c19f828`）；规范 `graphql-spec/spec/Section 6 -- Execution.md`。行号均按归档文件静态核对。总览与安全结论见 [机制与源码拆解](../机制与源码拆解.md)。

## 1. 入口：`graphql()` 的固定三段式

`graphql-js/src/graphql.ts:166-189` 的 `graphql(args)`：

```ts
const harness = args.harness ?? defaultHarness;
const { schema } = args;
let document = parseRequest(args, harness);
if (isPromiseLike(document)) { ... }
if (!('kind' in document)) return document;      // parseRequest 的错误对象
let errors = harness.validate(schema, document, args.rules, args);
if (isPromiseLike(errors)) errors = await errors;
if (errors.length > 0) return { errors };
return harness.execute({ ...args, document });
```

要点：

- `parseRequest()`（`graphql.ts:270-283`）先 `validateSchema(args.schema)`，再 `harness.parse`；解析失败转成 `{ errors }` 而不是抛到调用方。`args.rules` 可整体替换校验规则（见 `validate.ts:138-143`），这意味着**服务端可以关闭全部默认校验规则**，安全评估要确认实际传入的规则集。
- `graphqlSync()`（`graphql.ts:243-260`）在解析器返回 Promise 时抛 `SYNC_EXECUTION_ERROR`（由 `requireSynchronous` 实现，`:262-268`），不静默降级。
- 文件头注释明确 `graphql`/`graphqlSync` 不支持增量投递，需要 `@defer`/`@stream` 时要改用 `experimentalExecuteIncrementally`（`graphql.ts:34-36`；入口在 `execute.ts:216-...`）。

**审计含义**：无论客户端发什么，服务端都会先解析整份文档再校验，然后才执行。任何“只执行某个操作”的优化都不应跳过对整份文档的校验，否则同一文档中未被选中的操作可能绕过规则检查（本专题未归档增量实现，不对多操作增量路径下结论）。

## 2. `validateExecutionArgs`：进入执行器前的最后检查

`execute.ts:716-...` 的 `validateExecutionArgs(args)`：

- `assertValidSchema(schema)`（`:737`）：schema 自身无效直接抛错，不返回普通错误结果。
- 遍历 `document.definitions`，按调用方 `operationName` 选操作（`:745-780`）：
  - 未给 `operationName` 且遇到第二个操作 → `Must provide operation name if query contains multiple operations.`（`:751`）；
  - `operationName` 不匹配任何操作 → `Unknown operation named "<name>".`（`:786`）；
  - 没有任何操作定义 → `Must provide an operation.`（`:788`）。
- 同时收集 `fragmentDefinitions` 与 fragment 变量签名；规范要求 fragment 名唯一由校验阶段负责（`UniqueFragmentNamesRule`）。
- 变量强制转换调用 `getVariableValues`，`coercionOptions` 在 `:799-802`：`maxErrors: options?.maxCoercionErrors ?? 50`、`hideSuggestions` 默认 `false`（`:796`）。
- `errorPropagation` 由文档指令 `@disableErrorPropagation` 决定，默认启用（`:834-837`）。
- 返回 `ValidatedExecutionArgs`（`:853-880` 左右）：`fieldResolver` 默认 `defaultFieldResolver`、`typeResolver` 默认 `defaultTypeResolver`、`subscribeFieldResolver` 默认 `defaultFieldResolver`。

**源码观察**：`operationName` 仅决定执行哪个操作，但 `getVariableValues` 之前会遍历整份文档的 `OPERATION_DEFINITION` 与 `FRAGMENT_DEFINITION`；校验阶段更会遍历整份文档。多操作文档的“未选中操作”仍会消耗解析/校验预算，且可能触发校验错误导致整个请求被拒。

## 3. 字段收集：响应名决定“执行几次”

### 3.1 `collectFields` 的输入与输出

`collectFields.ts:92-128`：

```ts
const groupedFieldSet = new AccumulatorMap<string, FieldDetails>();
visit(context, selectionSet, groupedFieldSet, newDeferUsages);
return { groupedFieldSet, newDeferUsages, forbiddenDirectiveInstances };
```

`GroupedFieldSet = ReadonlyMap<string, FieldDetailsList>`（`:58`），键为**响应名**。`getFieldEntryKey()`（`:467-469`）返回 `node.alias ? node.alias.value : node.name.value`。

- 同一响应名下的多个字段节点被放入同一 `FieldDetailsList`；执行时 `executeCollectedRootFields`/`executeField` 只按该响应名执行一次字段解析，选择集的并集由 `collectSubfields` 收集（`collectFields.ts:138-181`）。
- 不同别名得到不同响应名 → 分别执行。例如 `a: user(id: 1) { name } b: user(id: 2) { name }` 中 `user` 解析器被调用两次；若两个别名参数相同，仍然各调一次（规范允许多次相同字段的不同别名）。

### 3.2 `@skip` / `@include`：变量决定运行时可见性

`shouldIncludeNode()`（`collectFields.ts:385-436`）：

1. 找到 `@skip` 指令；若其 `if === true` 返回 `false`（`:412-414`）；
2. 再找 `@include` 指令；若其 `if === false` 返回 `false`（`:432-434`）；
3. 否则返回 `true`。

注释强调 `@skip` 优先于 `@include`（`:384-388`）。指令参数通过 `getArgumentValues(GraphQLSkipDirective, ...)` 取值（`:398-410`），即支持变量。对验证规则 `SingleFieldSubscriptionsRule`，collectFields 接收 `forbidSkipAndInclude = true`，顶层遇到 `@skip`/`@include` 会记录进 `forbiddenDirectiveInstances` 并返回 false（`:401-405,421-425`），由规则报错。

**静态检测的坑**：请求文本里“出现 `password`”不代表执行；“没出现 `admin`”不代表不执行（fragment 展开或变量）。文本 WAF 只能做粗筛，精确判定要在解析后的 AST / 执行钩子上做。

### 3.3 fragment：类型条件、去重与 `@defer`

- 内联 fragment（`Kind.INLINE_FRAGMENT`，`collectFields.ts:225-268`）先过 `shouldIncludeNode`，再过 `doesFragmentConditionMatch`；满足则递归其 selection set；带 `@defer` 时还会创建新的 `deferUsage`。
- 命名 fragment spread（`:270-335`）：先 `shouldIncludeNode`；找不到 fragment 或类型条件不匹配则跳过（`:282-292`）；用 `visitedFragmentNames`（Map<fragmentName, Set<DirectiveNode | null>>）避免重复展开（`:296-315`）。无 `@defer` 时记录 `null` 作为已访问标记，后续同一 fragment 不再展开；带 `@defer` 时允许同一 fragment 在不同 defer 指令节点下多次展开，因为可能产生不同的增量分片（`:305-315`）。
- `doesFragmentConditionMatch`（`:443-464`）：无类型条件返回 `true`（内联 fragment 可省略）；否则从 `schema` 用 `typeFromAST` 取条件类型，直接相等返回 true，抽象类型用 `schema.isSubType(conditionalType, type)` 判断运行时对象是否可能属于该抽象类型。

**成本含义**：同一 fragment 在**一次字段收集**中去重，但一个 fragment 被不同父字段引用时，`collectSubfields` 会在每个父字段下重新建立上下文（`:138-181`），因此“开始节点少、展开后子树多”的文档可显著放大实际执行量。

## 4. 执行顺序：mutation 顶层串行，其余可并行

### 4.1 根执行与 abort 接入

`Executor.ts:287-375` 的 `executeRootSelectionSetImpl(serially?)`：

- 若传入 `externalAbortSignal`，先 `throwIfAborted()`，再注册 `abort` 监听调用 `this.abort(externalAbortSignal.reason)`（`:290-300`）；
- 取根操作类型 `schema.getRootType(operationType)`，缺根类型抛错（`:319-325`）；
- `collectFields(schema, fragments, variableValues, rootType, selectionSet, hideSuggestions)`（`:327-334`）；
- `executeCollectedRootFields(rootType, rootValue, groupedFieldSet, serially ?? operationType === OperationTypeNode.MUTATION, newDeferUsages)`（`:336-342`）。也就是 **mutation 根选择集默认串行**，query/subscription 默认并行；调用方可用 `serially` 参数强制；
- 若返回 Promise，注册 `asyncWorkTracker.add(promise)`，并用 `withCancellation` 包装 `finish`；abort 时 `abortResultPromise` 拒绝结果（`:344-367`）。同步异常被 `catch` 转成 `addError` + `buildResponse(null)`（`:369-373`）。

### 4.2 并行执行 `executeFields`

`Executor.ts:538-605`：

```ts
export function executeFields(...) {
  for (const [responseName, fieldDetailsList] of groupedFieldSet) {
    const fieldPath = addPath(path, responseName, parentType.name);
    if (this.aborted) { this.skipField(...); continue; }
    const result = this.executeField(...);
    if (result !== undefined) {
      results[responseName] = result;
      if (isPromiseLike(result)) { ... promiseKeys.push(responseName); promises.push(result); }
    }
  }
  return this.promiseAll(promises).then((resolvedValues) => { ... });
}
```

- 同一层的字段解析器**依次被调用**（同步启动），异步部分由 `this.promiseAll` 并发等待（`:599-604`）。
- `promiseAll` 来自 `SharedExecutionContext`；`AsyncWorkTracker.promiseAll` 在数组拒绝时登记待清理项（`AsyncWorkTracker.ts:55-78`），避免某些 promise 拒绝后其余结果无人跟踪。

### 4.3 串行执行 `executeFieldsSerially`

`Executor.ts:485-530` 使用 `promiseReduce`，每项 `executeField` 返回 Promise 时 `then` 后写入 `results[responseName]` 再进入下一项（`:497-527`）。`this.aborted` 时 `skipField` 并返回（`:501-503`）。这保证 mutation 顶层字段按文本顺序依次完成。

### 4.4 `executeField`：参数、解析器与结果完成

`Executor.ts:632-725`：

1. 取 `fieldDef = schema.getField(parentType, fieldName)`（`:646-649`）；未定义的字段静默跳过（校验阶段 `FieldsOnCorrectTypeRule` 应已拦截）。
2. `resolveFn = fieldDef.resolve ?? validatedExecutionArgs.fieldResolver`（`:652`）。
3. 构造 `info`，包含 `fieldName`、`path`、`schema`、`fragments`、`rootValue`、`operation`、`variableValues`、`abortSignal` 等（`buildResolveInfo`，在 `:664-672`）。
4. 调用 `getArgumentValues(fieldDef, firstNode, variableValues, firstFieldDetails.fragmentVariableValues, hideSuggestions)`（`:674-685`，调用行 `:679`），然后 `resolveFn(source, args, contextValue, info)`（`:690`）。
5. 若结果为 Promise，走 `completePromisedValue`（`:692-701`）；否则走 `completeValue`（`:703-720`）；异常被 `catch` 交给 `handleFieldError` 并返回 `null`（`:721-724`）。

**权限提示**：`firstNode` 取 `fieldDetailsList[0]` 的节点，而同一响应名下可能合并了多个字段节点（但校验要求名字与参数一致）。`buildResolveInfo` 会提供 `fieldNodes` 列表；权限包装层若只检查 `info.fieldName` 而忽略 `args` 与 `fieldNodes`，可能对合并选择集或不同别名处理不一致。

## 5. 错误传播、非空与默认解析器

### 5.1 `handleFieldError`

`Executor.ts:755-784`：

```ts
const error = locatedError(rawError, toNodes(fieldDetailsList), pathToArray(path));
if (this.validatedExecutionArgs.errorPropagation && isNonNullType(returnType)) {
  throw error;
}
this.addError(error, path, returnType);
```

- 非空字段的错误在 `errorPropagation` 开启时向外抛，可能把父级置 `null` 并触发后续同级取消（规范 `Section 6 -- Execution.md:589-633`）；
- 普通字段错误记录到 `CollectedErrors`（按位置聚合），最终 `buildResponse(data)` 返回 `{ errors, data }`（`Executor.ts:431-437`）。

### 5.2 默认解析器的数据通道

`execute.ts:981-992`：

```ts
export const defaultFieldResolver = function (source, args, contextValue, info) {
  if (isObjectLike(source) || typeof source === 'function') {
    const property = source[info.fieldName];
    if (typeof property === 'function') {
      return source[info.fieldName](args, contextValue, info);
    }
    return property;
  }
};
```

这意味着如果某字段没有自定义 `resolve`，而返回对象上恰好存在与 schema 字段同名的属性，该属性会被直接返回；若该属性是函数，则被当作 resolver 以 `(args, contextValue, info)` 调用。**schema 字段与内部对象属性同名可能意外暴露敏感字段**；对敏感字段应显式定义 `resolve` 或使用白名单 DTO 映射。

## 6. 与规范的对照与审计要点

| 规范条款（`Section 6 -- Execution.md`） | 实现位置 | 审计要点 |
| --- | --- | --- |
| Field Collection（`:417-436`）：同响应名合并、响应名=别名或字段名 | `collectFields.ts:92-128,467-469` | 统计别名数；确认复杂度按别名计数；检查 fragment 合并后的实际字段集 |
| Executing Collected Fields（`:589-633`） | `Executor.ts:439-476,538-605` | 非空错误传播是否被应用自定义错误处理破坏；`addError` 是否泄露内部信息 |
| Normal and Serial Execution（`:635-700`）：mutation 顶层串行，其余可并行 | `Executor.ts:485-530,340` | 并行解析器是否有下游并发上限；mutation 是否被包装层强制串行/拆分 |
| Field Collection 中 `@skip`/`@include`（`:436-...` 算法） | `collectFields.ts:385-436` | 文本检测会被变量与 fragment 绕过；应使用 AST/执行观测 |
| 字段参数与错误（`:754-...`, `Section 7 -- Response.md:146-186`） | `Executor.ts:679-690,755-784` | `errors` 的 `message`/`extensions` 是否含堆栈、SQL、内部主机名；部分数据与状态码是否符合 over-http 规范 |

下一步阅读：[校验限额与内省深度拆解](校验限额与内省深度-validate_ValidationContext_MaxIntrospectionDepthRule拆解.md)、[变量与参数强制转换拆解](变量与参数强制转换-values_ExecutionArgs拆解.md)。
