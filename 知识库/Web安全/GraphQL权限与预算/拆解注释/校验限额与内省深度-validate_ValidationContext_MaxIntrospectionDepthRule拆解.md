# 校验限额与内省深度：validate、ValidationContext、MaxIntrospectionDepthRule 拆解

对应上游原文：`graphql-js/src/validation/validate.ts`、`src/validation/ValidationContext.ts`、`src/validation/rules/MaxIntrospectionDepthRule.ts`、`src/validation/rules/SingleFieldSubscriptionsRule.ts`、`src/validation/specifiedRules.ts`（固定提交 `a2c082ffab2ac134125420850e8acbaf1c19f828`）；规范 `graphql-spec/spec/Section 5 -- Validation.md`、`Section 4 -- Introspection.md`。行号均按归档文件静态核对。总览见 [机制与源码拆解](../机制与源码拆解.md)。

## 1. `validate()` 入口与错误上限 100

`graphql-js/src/validation/validate.ts:138-150`：

```ts
export function validate(schema, documentAST, rules = specifiedRules, options) {
  return shouldTrace(validateChannel)
    ? validateChannel.traceSync(() => validateImpl(schema, documentAST, rules, options), ...)
    : validateImpl(schema, documentAST, rules, options);
}
```

默认 `rules = specifiedRules`（`:141`）。`validateImpl`（`:152-199`）：

- `maxErrors = options?.maxErrors ?? 100`（`:158`）；
- `hideSuggestions = options?.hideSuggestions ?? false`（`:159`）；
- `assertValidSchema(schema)`（`:163`）；
- 构造 `ValidationContext`，其 `onError` 回调在 `errors.length >= maxErrors` 时抛 `tooManyValidationErrorsError`（`:171-176`）；
- 用 `visitInParallel(rules.map((rule) => rule(context)))` 同时运行所有规则（`:182`），再以 `visitWithTypeInfo` 遍历文档（`:185-190`）；
- `catch` 中只把 `tooManyValidationErrorsError` 或 `validationAbortedError` 追加到错误列表（`:191-196`），其它异常继续抛出。

**边界**：`maxErrors` 限制的是“报告的错误条数”，不是规则执行的 CPU 时间。`visitInParallel` 会运行每个规则，即使错误达到 100 也是在 `onError` 时中止；某些高成本规则在单个错误上报前仍可能做大量工作，这正是下一节 50,000 工作量限额的动机之一。

## 2. `ValidationContext` 的 fragment 工作量预算

### 2.1 50,000 的固定上限

`ValidationContext.ts:57`：

```ts
private _remainingFragmentWork = 50_000;
```

`ASTValidationContext` 的子类 `ValidationContext` 继承它。`spendFragmentWork()`（`:163-168`）：

```ts
spendFragmentWork(cost: number): void {
  this._remainingFragmentWork -= cost;
  if (this._remainingFragmentWork < 0) {
    throw validationAbortedError;
  }
}
```

扣减点：

- `getRecursivelyReferencedFragmentsForOperations()`：按当前操作直接引用的 fragment 名数量扣一次（`:144`），每遍历一个 fragment 的 spread 数量扣一次（`:151`）；
- `getRecursiveVariableUsages()`（或变量使用聚合路径）：按 fragment 数、局部 usages 数、fragment usages 数扣减（`:515,518,523`）。

注意 `spendFragmentWork` 是 `@internal` 方法，但它是 `ValidationContext` 类的一部分；自定义规则也调用它（`SingleFieldSubscriptionsRule` 在遍历 selection set 前对选择数、指令数、`@defer` 参数数扣费，见 `SingleFieldSubscriptionsRule.ts:76-103`，扣费在 `:83,87,91`）。

### 2.2 为什么需要它

`getRecursivelyReferencedFragments()`（`ValidationContext.ts:127-131`）返回一个操作可达的全部 fragment。实现使用 `SetMap` 记忆化 + 逐个 `spread` 扩展（`:133-160`，扣费在 `:144,151`）；如果文档构造大量 fragment 节点、或在多个操作间重复引用，单次校验的遍历成本会随 fragment 数与引用数相乘增长。规范层只禁止“循环”（`Section 5 -- Validation.md:1172-1210`，`NoFragmentCyclesRule` 在 `specifiedRules.ts:113`），并不限制无环 fragment DAG 的大小；`graphql-js` 用固定 50,000 工作量上限兜底。

**绕过与差异**：若服务使用自己的校验器、只调用部分规则，或把 `rules` 替换为空数组（`validate.ts:141` 允许任意规则数组），50,000 限额不会生效；若校验被移到构建期而运行时直接 `execute`，运行时只做 `validateExecutionArgs` 中的轻量检查（见 [变量与参数强制转换拆解](变量与参数强制转换-values_ExecutionArgs拆解.md)），也不会重跑 fragment 工作量检查。

## 3. `MaxIntrospectionDepthRule`：内省列表深度上限 3

### 3.1 规则本体

`MaxIntrospectionDepthRule.ts:11`：

```ts
const MAX_LISTS_DEPTH = 3;
```

`MaxIntrospectionDepthRule()`（`:45-149`）内部的 `checkDepth(node, visitedFragments, depth = 0)`（`:65-130`）：

- 遇到 `FRAGMENT_SPREAD`：
  - 若该 fragment 此前在“更浅或相等入口深度”已判定超限，直接返回 true（`:74-79`）；
  - `visitedEntryDepth >= depth` 或 `checkedEntryDepth >= depth` 时返回 false，用于打破循环/复用已完成的成功检查（`:80-89`）；
  - 取 fragment 定义；不存在时返回 false，留给 `KnownFragmentNamesRule` 报错（`:90-94`）；
  - 记录 `visitedFragments[fragmentName] = depth`，递归；成功检查记入 `checkedFragments`，超限记入 `exceededFragments`（`:96-102`）。
- 遇到字段且名字属于 `fields`、`interfaces`、`possibleTypes`、`inputFields` 时 `depth++`（`:105-118`，`depth++` 在 `:114`）；`depth >= MAX_LISTS_DEPTH` 即返回 true（`:115-117`）。
- 对带 `selectionSet` 的节点（字段、内联 fragment）递归子选择（`:120-127`）。

规则访问器只对 `node.name.value === '__schema'` 或 `'__type'` 的字段启动 `checkDepth`（`:133-147`，判断在 `:134`）；超限时报 `Maximum introspection depth exceeded`（`:139-143`）。

### 3.2 它挡什么、不挡什么

**挡**：

- 连续三层通过 `fields`/`interfaces`/`possibleTypes`/`inputFields` 嵌套的内省查询，例如规则注释里的 `{ __schema { types { fields { type { fields { type { fields { name } } } } } } } }`（`MAX_LISTS_DEPTH = 3`，第三个被计数的字段使 `depth` 变为 3 时触发）；两层嵌套（如 `{ __schema { types { fields { type { fields { name } } } } } }`，只计到 2）**不会**触发；
- 通过 fragment 隐藏深层内省的写法（规则对 fragment 展开递归检查，并做了记忆化避免自身被 fragment 放大）。

**不挡**：

- `{ __schema { types { name fields { name } } } }`：只有 `types`（不在计数名单）→ `fields` 计数 1 → 后续仅取 `name`，深度 1，合法。仍可一次拉取完整 schema 类型/字段清单（`__Schema.types` 返回全部类型见 `introspection.ts:51-54`）；
- `__type(name: "...") { fields { name } interfaces { name } }`：只到 1 层；
- 普通业务查询的任何嵌套深度（与内省无关，规则不检查）；
- 宽查询：同层大量字段、别名、fragment spreads（只要不反复嵌套内省列表）。

社区常把“introspection 限制”理解为禁止内省；在 `graphql-js` 17.1.0 中实际默认生效的是这个**仅深度 3 的 recommended 规则**。是否真正关闭内省，取决于应用是否向 `validate` 传入自定义规则（例如拒绝 `__schema`/`__type` 的访问）。本专题未归档任何自定义规则实现，不列举具体库名。

## 4. 默认规则集 `specifiedRules`

`specifiedRules.ts:88-90`：

```ts
export const recommendedRules: ReadonlyArray<ValidationRule> = Object.freeze([
  MaxIntrospectionDepthRule,
]);
```

`specifiedRules`（`:98-131`）包含规范定义的全部执行文档规则，并在末尾展开 `...recommendedRules`（`:130`）。与权限/成本直接相关的项：

- `SingleFieldSubscriptionsRule`（`:103`）：见下节；
- `NoFragmentCyclesRule`（`:113`）：拒绝 fragment 循环；
- `OverlappingFieldsCanBeMergedRule`（`:128`）：要求同一响应名的字段可合并且在字段名、参数、返回形状上可达一致；它让 `a: user(id: 1)` 与 `x: user(id: 2)` 各自合法，但会拒绝 `user(id: 1)` 与 `user(id: 2)` 同时出现在同一响应名 `user` 下（规范 `Section 5 -- Validation.md:551-610` 的 FieldsInSetCanMerge）；
- `...recommendedRules`（`:130`）：当前只有 `MaxIntrospectionDepthRule`。

另外两个与成本相关但不在本专题主表的规则（本次未归档对应实现文件，仅列名称供核对）：`DeferStreamDirectiveOnRootFieldRule`、`DeferStreamDirectiveOnValidOperationsRule`、`StreamDirectiveOnListFieldRule` 等属于增量指令的结构约束。

## 5. `SingleFieldSubscriptionsRule` 细节

`SingleFieldSubscriptionsRule.ts:71-186`（函数体与返回的 visitor）：

- 仅对 `OperationDefinition` 且 `operation === 'subscription'` 的节点生效（`:105-109`，判断在 `:106`）；
- 用虚拟的空 `VariableValues`（`{ sources: {}, coerced: {} }`，`:111-114`）调用 `collectFields(..., forbidSkipAndInclude = true, visitSelectionSets)`（`:123-133`，`true` 在 `:131`），即校验期只按静态结构收集字段，不依赖变量值；
- `visitSelectionSets` 包装器（`:76-103`）先对本次选择集的选择数、每条 selection 的指令数、`@defer` 参数数调用 `context.spendFragmentWork`（`:83,87,91`），防止海量 selection/指令绕过工作量预算；
- 若检测到顶层 `@skip`/`@include`，报错 `Subscription "<name>" must not use @skip or @include directives in the top level selection.`（`:134-144`，错误文本在 `:137-141`）；
- `groupedFieldSet.size === 0` → `must select one top level field.`（`:145-153`）；`> 1` → `must select only one top level field.`（`:154-168`）；
- 任一字段名以 `__` 开头 → `must not select an introspection top level field.`（`:169-181`）。

规范依据：

- `Section 5 -- Validation.md:321-331`：订阅顶层 collected fields map 必须恰好一个条目，且不得是内省字段；
- `Section 4 -- Introspection.md:83`：`__typename` 不得作为订阅根字段；
- `Section 6 -- Execution.md:194-378`：运行时 `createSourceEventStream` / `MapSourceToResponseEvent` 的语义。

**审计注意**：该规则只检查顶层根字段；订阅的子选择（例如通过返回对象继续展开 `adminOnlyField`）完全依赖执行期权限检查。订阅的“单字段”约束并不限制事件负载大小或每秒事件数。

## 6. 校验阶段能发现与不能发现的问题

| 能发现（默认规则） | 不能发现（必须其他控制） |
| --- | --- |
| 未知字段/类型、字段名拼写错误、缺必填参数、变量位置不合法、fragment 循环/未使用、同一响应名冲突、订阅多根字段、内省列表嵌套过深（≥3）、校验错误超过 100 | 字段级越权（对象归属校验在解析器）、查询业务成本（深度/复杂度/别名数/分页大小）、内省是否应关闭、请求速率与并发、超时、错误文本脱敏 |
| fragment 工作量超过 50,000（校验中止） | 通过持久化操作绕过任意文档校验、通过批处理/多操作叠加成本 |

**落地建议**：

1. 明确记录服务端 `validate()` 传入的 `rules`、`maxErrors`、`hideSuggestions` 值与来源（默认 vs 自定义）；
2. 给 `validate()` 设 `maxErrors` 低于 100 或配合日志告警，避免错误风暴消耗；
3. 不要把 `MaxIntrospectionDepthRule` 误当作“已关闭内省”；
4. 自定义复杂度/深度规则应在校验阶段执行，避免进入解析器后才拒绝；同时给 `execute` 配 `abortSignal` 与超时。

下一步阅读：[执行管线与字段收集拆解](执行管线与字段收集-execute_Executor_collectFields拆解.md)、[内省与订阅拆解](内省与订阅-introspection_getIntrospectionQuery_subscribe拆解.md)。
