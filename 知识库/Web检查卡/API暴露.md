# API 文档与接口暴露

适用系统与版本：REST/GraphQL/HTTP API、Spring Boot/Express/FastAPI/Django 等框架与网关；检查工具 `curl` 7.x–8.x、`bash` 4+、`python3` 3.8+ ｜ 权限与前提：对已授权目标执行低频率只读探测；可带测试账户对比匿名/已认证响应，不进行目录爆破与写操作 ｜ 完整命令：见「完整命令」 ｜ 预期输出或字段样例：见「预期输出或字段样例」 ｜ 失败或空结果判据：见「失败或空结果判据」 ｜ 对应事件与日志字段：Web/API 网关访问日志（`method`、`path`、`status`、`response_bytes`、`user_agent`、`client_ip`）、WAF 日志、应用错误与启动日志 ｜ 来源与许可：见「来源与许可」 ｜ 证据状态：文档核对

## 适用系统与版本

- 常见暴露面：Swagger UI/OpenAPI JSON（`/swagger-ui.html`、`/swagger-ui/index.html`、`/openapi.json`、`/swagger.json`、`/v2/api-docs`、`/v3/api-docs`）、GraphQL endpoint 与 introspection、Spring Boot Actuator（`/actuator`、`/actuator/env`、`/actuator/heapdump` 等）、调试/监控端点（`/debug`、`/metrics`、`/healthz`、`/server-status`、`/phpinfo.php`）、旧版本文档路径。
- 目标框架：Spring Boot（springfox/springdoc）、FastAPI/Flask + flasgger、Express swagger-ui-express、ASP.NET Core Swashbuckle、Django REST Framework schema、GraphQL 服务端。
- 工具：`curl` 7.x–8.x、`bash`、可选 `jq`；不需要专业漏洞扫描器即可完成基础暴露核对。

## 权限与前提

- 仅对授权资产探测；路径字典只列常见文档/诊断端点，不做大规模枚举，单目标请求间隔建议不低于 1 秒并记录速率。
- 探测只使用 GET/POST（GraphQL 查询为只读 `__typename`/`__schema` 元信息），不调用 `shutdown`、`restart`、`env` 修改、文件下载等有副作用的端点；发现敏感端点后停止继续调用并记录证据。
- 匿名与认证差异需要授权的测试账户；禁止使用生产管理员令牌。
- 若前置 CDN/WAF，记录响应状态与响应头，区分边缘拦截、应用返回与 SPA 回退的 200 HTML。

## 完整命令

### 1. 常见文档与诊断路径状态检查

```bash
# 仅授权目标，低频率 GET；-o /dev/null 只看状态码，--max-time 限时
# 路径按目标技术栈裁剪，避免无意义长列表
paths=(
  openapi.json swagger.json v2/api-docs v3/api-docs api-docs
  swagger-ui.html swagger-ui/index.html docs redoc
  graphql graphiql playground
  actuator actuator/health actuator/info actuator/env actuator/metrics actuator/mappings
  health healthz readyz metrics debug server-status server-info phpinfo.php
  .well-known/openapi.json .well-known/security.txt
)
for p in "${paths[@]}"; do
  code=$(curl -sS -o /dev/null --max-time 10 -w '%{http_code}' "https://<TARGET_HOST>/${p}")
  printf '%s\t%s\n' "$code" "/${p}"
  sleep 1
done
```

### 2. 对 2xx 响应确认内容类型、大小与是否需认证

```bash
# 取候选路径的响应头与小段正文，确认不是统一 200 的 SPA/错误页
curl -sS -D doc_headers.txt -o doc_body.txt --max-time 10 "https://<TARGET_HOST>/<DOC_PATH>"
head -n 1 doc_headers.txt
grep -iE '^(content-type|content-length|cache-control|x-powered-by)' doc_headers.txt
head -c 300 doc_body.txt; echo

# 匿名与测试认证对比：认证后返回不同内容说明端点受保护；两边都 200 则按暴露评估
curl -sS -o /dev/null -w 'anon=%{http_code} bytes=%{size_download}\n' "https://<TARGET_HOST>/<DOC_PATH>"
curl -sS -o /dev/null -w 'auth=%{http_code} bytes=%{size_download}\n' \
  -H "Authorization: Bearer <TOKEN>" "https://<TARGET_HOST>/<DOC_PATH>"
```

### 3. GraphQL 元查询暴露（只读）

```bash
# 第一步只问 Root 类型名，确认端点是否为 GraphQL
curl -sS -X POST "https://<TARGET_HOST>/graphql" \
  -H 'Content-Type: application/json' \
  --data '{"query":"{__typename}"}' -D gql_headers.txt -o gql_body.txt
head -n 1 gql_headers.txt; cat gql_body.txt; echo

# 第二步只探测 introspection 是否开启，不导出完整 schema 到工单
curl -sS -X POST "https://<TARGET_HOST>/graphql" \
  -H 'Content-Type: application/json' \
  --data '{"query":"query IntrospectionTypeQuery { __schema { queryType { name } } }"}' \
  -o gql_schema.txt
head -c 300 gql_schema.txt; echo
```

### 4. 版本与调试接口核对

```bash
# 仅探测无副作用端点；发现 actuator/env、heapdump、shutdown 等 200 后记录并停止
for p in actuator/env actuator/heapdump actuator/configprops actuator/beans; do
  code=$(curl -sS -o /dev/null --max-time 10 -w '%{http_code}' "https://<TARGET_HOST>/${p}")
  printf '%s\t/%s\n' "$code" "$p"
  sleep 1
done

# 错误页是否泄露框架/调试信息（只访问不存在的随机路径）
curl -sS -o notfound.txt -w 'status=%{http_code}\n' "https://<TARGET_HOST>/<RANDOM_NONEXISTENT_PATH>"
grep -inE 'whitelabel|traceback|stack|exception|spring|django|express|debug' notfound.txt || true
```

## 预期输出或字段样例

```text
200	/openapi.json      # 失败：匿名可读生产接口文档
401	/swagger-ui.html   # 受保护，后续用测试账户确认是否仅限内部角色
404	/actuator/env      # 未暴露或管理端口未对外
200	/healthz           # 仅返回 {"status":"ok"}，无依赖详情与版本
```

- 生产环境合理状态：文档与 schema 端点对匿名返回 `401/403/404`；GraphQL introspection 关闭时返回错误体如 `{"errors":[{"message":"GraphQL introspection is not allowed","extensions":{"code":"INTERNAL_SERVER_ERROR"}}]}`（具体文案随实现不同）。
- OpenAPI 暴露样例：`Content-Type: application/json`，正文含 `"openapi":"3.0.3"`、`"paths"`、内部主机名/服务名与示例凭据；出现内部路径、鉴权方案与服务器地址即按敏感暴露记录。
- 健康检查应只返回聚合状态，不含数据库连接串、版本号、构建信息与堆栈。

## 失败或空结果判据

- 所有候选路径 404：可能路径前缀不同（如 `/api/v1/swagger.json`）、网关隐藏或文档被移除；先从已授权前端 JS/公开 OpenAPI 入口发现真实前缀，再小范围复核，不扩大字典。
- 统一返回 200 HTML 且 `Content-Type: text/html`：常见为 SPA 回退路由；不能算文档暴露，应按正文内容与请求特征区分（要求 `application/json` 或 Swagger UI 特征）。
- 返回 403：可能被 WAF/网关按 UA、路径或地域拦截；记录为“被边缘阻断”，不能据此断言后端不存在，也不绕过拦截。
- 返回 401 但 `WWW-Authenticate` 暴露认证方案/域：属于轻微信息暴露，记录并核对是否必要。
- `/actuator/env`、`/actuator/heapdump`、`/actuator/shutdown` 等 200：高风险暴露；只在授权环境确认状态，不下载转储、不调用修改/关闭端点，立即记录并通知负责人。
- 文档端点暴露但仅含公开只读接口：按业务敏感度评估；若包含内部管理接口、未发布版本、示例密钥或内部地址，按缺陷记录。
- GraphQL 返回 `{"errors":[{"message":"..."}]}` 且状态 400/403 但 schema 名称已出现：确认是校验错误还是关闭 introspection；以是否返回 `__schema.types` 为准。
- 响应时间/状态受限速影响（429）：降低频率后复测，不以一次 429 判断端点不存在。

## 对应事件与日志字段

- Web/API 访问日志：`timestamp`、`client_ip`、`method`、`path`、`query_string`、`status`、`response_bytes`、`content_type`、`user_agent`、`referer`、`request_id`；重点检索对 `swagger`、`openapi`、`api-docs`、`actuator`、`graphql` 的访问与 200/401/403。
- 网关/应用日志：路由匹配、鉴权结果（`auth_result`、`subject`）、错误栈（仅内部日志）、Spring Boot 管理端点审计事件（若启用）。
- WAF 日志：`rule_id`、`action`、`request_uri`、`client_ip`；区分 WAF 拦截与后端 404。
- 审计告警建议：对生产 `/actuator/env`、`heapdump`、`shutdown`、`/graphql` introspection 的成功响应（200）与异常 UA 的高频探测建立告警。

## 来源与许可

- 来源：OWASP Web Security Testing Guide，WSTG-INFO-05「Review Webpage Content for Information Leakage」、WSTG-CONF-05「Enumerate Infrastructure and Application Admin Interfaces」、WSTG-API 系列，`https://owasp.org/www-project-web-security-testing-guide/`；版本：WSTG v4.2（以官网当前发布版为准），取得时间 2026-12-24；许可：CC BY-SA 4.0。
- 来源：OWASP API Security Top 10 2023，「API9:2023 Improper Inventory Management」，`https://owasp.org/API-Security/`；版本：2023 版，取得时间 2026-12-24；许可：CC BY-SA 4.0。
- 来源：Spring Boot 官方文档「Actuator Endpoints」「OpenAPI 3」「Exposing Endpoints」，`https://docs.spring.io/spring-boot/`；版本：Spring Boot 3.x 文档，取得时间 2026-12-24；许可：Apache-2.0（文档引用核对）。
- 来源：GraphQL 规范「Introspection」与 GraphQL 安全指南，`https://spec.graphql.org/`、`https://graphql.org/learn/security/`；版本：当前规范/文档，取得时间 2026-12-24；许可：GraphQL 规范与官网文档（引用核对）。
- 本卡命令与判据为项目补写，按 MIT 许可；仅用于授权资产暴露面核对。相关机制见库内 [REST 接口](../Web安全/REST接口/README.md) 与 [API 渗透测试清单](../Web安全/安全测试方法/README.md)。

证据状态：文档核对
