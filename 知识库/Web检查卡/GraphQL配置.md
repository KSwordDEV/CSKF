# GraphQL 安全配置

适用系统与版本：GraphQL 服务端（Apollo Server、graphql-java/Spring GraphQL、Strawberry/Ariadne、Hasura 等）与前置网关；检查工具 `curl` 7.x–8.x、`python3` 3.8+ ｜ 权限与前提：仅对已授权 GraphQL endpoint 与测试账户执行只读查询，低频发送；不进行批量写入、订阅或资源耗尽型压测 ｜ 完整命令：见「完整命令」 ｜ 预期输出或字段样例：见「预期输出或字段样例」 ｜ 失败或空结果判据：见「失败或空结果判据」 ｜ 对应事件与日志字段：GraphQL/网关访问日志（`operation_name`、`query_depth`、`complexity`、`status`、`user_id`、`client_ip`）、应用错误日志、APM 追踪、WAF 日志 ｜ 来源与许可：见「来源与许可」 ｜ 证据状态：文档核对

## 适用系统与版本

- 服务端：GraphQL over HTTP（`POST` JSON `{"query": "...", "variables": {...}, "operationName": "..."}`）；支持 introspection、深度/复杂度限制、别名限制、批量请求开关与字段级授权的实现。
- 常见配置项：Apollo Server v4/v5（`introspection`、`validationRules`、`persistedQueries`、`allowBatching` 需插件/网关）、graphql-java（`MaxQueryDepthInstrumentation`、`MaxQueryComplexityInstrumentation`、`introspection`）、Strawberry（`Extensions`）、Ariadne（`ValidationRule`）、Hasura（`HASURA_GRAPHQL_ENABLE_INTROSPECTION`、`HASURA_GRAPHQL_DEPTH_LIMIT`、`HASURA_GRAPHQL_ENABLE_ALLOWLIST`）。
- 工具：`curl` 7.x–8.x、`python3` 3.8+；完整 schema 导出仅用于授权审计，不在工单/仓库粘贴敏感 schema。

## 权限与前提

- 仅检查已授权 endpoint；查询使用真实 schema 的少量非敏感字段，不调用变更（mutation）、不构造深度极大的查询。
- 深度、别名、批量测试为低强度探测：单次请求、固定小数量（如深度 ≤ 10、别名 ≤ 20），验证是否被限制；不要在共享环境做资源耗尽验证。
- 授权覆盖验证需要至少两个不同角色/租户的测试账户，仅读取自有测试对象。
- 若前置网关/WAF，区分网关拦截（403/429）与应用返回的 GraphQL `errors`（HTTP 200 常带 `errors` 数组）。

## 完整命令

### 1. 确认 endpoint 与 introspection 状态

```bash
# 只读元查询：__typename 确认 GraphQL 端点
curl -sS -X POST "https://<TARGET_HOST>/graphql" \
  -H 'Content-Type: application/json' \
  --data '{"query":"{__typename}"}' -D gql_headers.txt -o gql_body.txt
head -n 1 gql_headers.txt; cat gql_body.txt; echo

# introspection 是否开启：请求 Root 类型名即可判断，不导出完整 schema
curl -sS -X POST "https://<TARGET_HOST>/graphql" \
  -H 'Content-Type: application/json' \
  --data '{"query":"query IntrospectionTypeQuery { __schema { queryType { name } } }"}' \
  -o gql_schema.txt
head -c 400 gql_schema.txt; echo
```

### 2. 深度限制探测（替换为实际存在的嵌套字段）

```bash
# 用脚本生成嵌套查询并按实际 schema 字段名替换 <FIELD_L1>..<FIELD_LN>
python3 - <<'PY' | curl -sS -X POST "https://<TARGET_HOST>/graphql" \
  -H 'Content-Type: application/json' --data-binary @- -D depth_headers.txt -o depth_body.txt
import json
fields = ["<FIELD_L1>", "<FIELD_L2>", "<FIELD_L3>", "<FIELD_L4>", "<FIELD_L5>", "<FIELD_L6>", "<FIELD_L7>", "<FIELD_L8>"]
# 简单递归字段：每层使用同一字段名时改成字段实际名称
q = "query { " + " ".join(f"{f} {{" for f in fields) + " __typename " + "}" * len(fields) + " }"
print(json.dumps({"query": q}))
PY
head -n 1 depth_headers.txt; head -c 400 depth_body.txt; echo
```

### 3. 别名与批量限制探测

```bash
# 20 个别名指向同一只读字段；预期被别名限制/复杂度限制拒绝或计入限速
python3 - <<'PY' | curl -sS -X POST "https://<TARGET_HOST>/graphql" \
  -H 'Content-Type: application/json' --data-binary @- -D alias_headers.txt -o alias_body.txt
import json
q = "query { " + " ".join(f"a{i}: __typename" for i in range(1, 21)) + " }"
print(json.dumps({"query": q, "operationName": "AliasProbe"}))
PY
head -n 1 alias_headers.txt; head -c 300 alias_body.txt; echo

# 批量数组请求（JSON batch）：禁用时预期 400/415，而不是数组内每个都执行
curl -sS -X POST "https://<TARGET_HOST>/graphql" \
  -H 'Content-Type: application/json' \
  --data '[{"query":"{__typename}"},{"query":"{__typename}"}]' \
  -w '\nstatus=%{http_code}\n'
```

### 4. 字段授权与错误信息

```bash
# 使用两个不同角色的测试令牌访问同一非敏感字段/管理字段，比较结果
for tok in "<TOKEN_ROLE_A>" "<TOKEN_ROLE_B>"; do
  curl -sS -X POST "https://<TARGET_HOST>/graphql" \
    -H 'Content-Type: application/json' \
    -H "Authorization: Bearer ${tok}" \
    --data '{"query":"query AuthProbe { __typename }"}' \
    -w '\nstatus=%{http_code}\n'
done
# 检查错误体是否泄露堆栈、SQL、内部路径或完整 schema 提示
grep -inE 'stacktrace|trace|sql|exception|/app/|node_modules|internal' gql_body.txt alias_body.txt depth_body.txt || true
```

### 5. 服务端配置核对（只读）

```bash
# Apollo Server 代码/配置中显式关闭生产 introspection 与限制校验
grep -rnE --include='*.js' --include='*.ts' --include='*.mjs' \
  'introspection|depthLimit|complexity|allowBatching|validationRules|persistedQueries' "<SOURCE_DIR>" | head -n 40

# graphql-java/Spring GraphQL 配置
grep -rnE --include='*.java' --include='*.kt' --include='*.yml' --include='*.yaml' --include='*.properties' \
  'MaxQueryDepth|MaxQueryComplexity|maxDepth|maxComplexity|introspection|graphql' "<CONFIG_DIR>" | head -n 40

# Hasura 环境变量（只读查询配置，不输出密钥）
grep -nE 'HASURA_GRAPHQL_(ENABLE_INTROSPECTION|DEPTH_LIMIT|ENABLE_ALLOWLIST|ENABLE_APOLLO|MAX_' \
  "<CONFIG_DIR>"/<ENV_FILE> 2>/dev/null || true
```

## 预期输出或字段样例

- 正常响应：`{"data":{"__typename":"Query"}}`；introspection 关闭时常见 `{"errors":[{"message":"GraphQL introspection is not allowed","extensions":{"code":"..."}}]}` 或 HTTP 400/403。
- 深度限制命中：HTTP 200 且 `errors` 含 `max depth`/`query depth` 文案（如 `"Query depth 12 exceeds max depth 8"`），或 HTTP 400；graphql-java 常见 `extensions.classification=ExecutionAborted`。
- 复杂度/别名限制命中：`errors` 含 `complexity`/`cost`/`too many aliases`，或 HTTP 429（限速）；若 20 个别名全部返回且无耗时告警，记为限制缺失。
- 批量禁用：HTTP 400/415/422，正文提示 batching disabled；若返回 200 JSON 数组，需确认网关是否限速与授权。
- 理想错误体：只含通用 `message`、`extensions.code` 与 `path`，不含内部堆栈、数据库错误、文件路径。

## 失败或空结果判据

- 所有请求返回 404/405 且不是 GraphQL 错误结构：端点路径或方法不同（可能是 `/api/graphql`、`/v1/graphql`、GET persisted query），先从授权前端/配置确认真实 endpoint。
- 返回 403/429 HTML：更可能是 WAF/网关拦截或限速，记录边缘策略；不要绕过或持续加压。
- introspection 返回 `{"data":{"__schema":...}}`：生产环境开启 introspection，按暴露程度记录；若业务确需，需评估是否仅对内部或需认证开放。
- 深度/别名探测全部 200 且没有复杂度/耗时增长证据：不能仅凭返回成功断言无限制；结合服务端配置、日志中 depth/complexity 字段与不造成压力的单次观察判断，必要时在隔离靶场验证。
- 两个角色返回完全相同且包含敏感对象字段：字段级/对象级授权缺失；确认令牌确实属于不同角色且请求未走缓存。
- 日志中没有 `operationName`、`query depth`、`complexity` 或 `subject`：检测与容量分析缺口；建议在网关/服务端记录受控元数据（不记录敏感变量全量）。
- 单次查询因缓存返回旧结果：先禁用缓存或换测试对象再判断授权问题。
- 解析器错误 500 且返回堆栈/内部路径：信息泄露，按错误处理配置另行整改。

## 对应事件与日志字段

- GraphQL 服务端/网关访问日志：`timestamp`、`client_ip`、`method`、`path`、`status`、`operation_name`、`query_depth`、`query_complexity`、`user_id`/`subject`、`tenant_id`、`response_bytes`、`latency_ms`、`errors_count`。
- 应用日志：`extensions.code`（如 `GRAPHQL_VALIDATION_FAILED`、`BAD_USER_INPUT`、`INTERNAL_SERVER_ERROR`）、解析器异常、限流命中。
- APM/追踪：denormalized 字段记录 operationName 与耗时；避免把变量中的令牌/个人信息写入 span。
- WAF 日志：`rule_id`、`action`、`request_uri`；对 introspection 或高复杂度查询的拦截记录。
- 告警建议：生产出现 introspection 成功、单请求深度/复杂度超阈值、批量数组请求或单主体高频别名查询。

## 来源与许可

- 来源：GraphQL 规范与官方文档，「Introspection」「Security」「Validation」「Persisted Queries」，`https://spec.graphql.org/`、`https://graphql.org/learn/security/`、`https://www.apollographql.com/docs/apollo-server/security/`；版本：当前规范与官方文档，取得时间 2026-12-24；许可：GraphQL 规范/官网及 Apollo 文档（引用核对）。
- 来源：OWASP Cheat Sheet Series，「GraphQL Cheat Sheet」，`https://cheatsheetseries.owasp.org/cheatsheets/GraphQL_Cheat_Sheet.html`；版本：在线文档，取得时间 2026-12-24；许可：CC BY-SA 4.0。
- 来源：OWASP API Security Top 10 2023，「API4:2023 Unrestricted Resource Consumption」，`https://owasp.org/API-Security/`；版本：2023 版，取得时间 2026-12-24；许可：CC BY-SA 4.0。
- 来源：graphql-java 文档「Instrumentation」「MaxQueryDepthInstrumentation」「MaxQueryComplexityInstrumentation」，`https://www.graphql-java.com/documentation/`；版本：graphql-java 21–24 文档，取得时间 2026-12-24；许可：MIT（文档引用核对）。
- 来源：Hasura 文档「Server config reference」，`https://hasura.io/docs/latest/deployment/graphql-engine-flags/reference/`；版本：Hasura v2/v3 文档，取得时间 2026-12-24；许可：Apache-2.0（文档引用核对）。
- 本卡命令与判据为项目补写，按 MIT 许可；仅用于授权 API 检查与隔离靶场。相关机制见库内 [GraphQL](../Web安全/GraphQL/README.md) 与 [GraphQL 权限与预算](../Web安全/GraphQL权限与预算/README.md)。

证据状态：文档核对
