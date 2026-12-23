# GraphQL 探测与查询边界（R-WEB-46）

- 服务：GraphQL HTTP 端点 ｜ 端口：HTTP/HTTPS 目标端口 ｜ 动作：发送内省查询、读取 Query/Mutation 与类型字段、执行只读查询、测试别名批量查询和非法字段错误，并准备工具化探测分支 ｜ 工具：curl、jq、python3；graphql-cop、Clairvoyance（文档核对） ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2），curl 8.x、jq、Python 3.14；目标 GraphQL over HTTP ｜ 前提：已获授权的测试端点或本地隔离 GraphQL 服务；只做只读查询/探测，不对生产数据执行批量写入或高开销查询 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<GRAPHQL_PATH>`、`<QUERY_JSON>` ｜ 证据状态：靶场实测

## 内省与类型枚举

`curl -sS -X POST "http://<TARGET_IP>:<PORT><GRAPHQL_PATH>" -H 'Content-Type: application/json' --data '{"query":"{__schema{queryType{name} mutationType{name} types{name fields{name}}}}"}' | jq -c '.data.__schema | {queryType, mutationType, types: [.types[] | select(.name=="Query" or .name=="User" or .name=="Mutation") | {name, fields: [.fields[].name]}]}'`
条件：需要确认 GraphQL 端点是否允许内省，并快速查看 Query、Mutation 和相关对象字段时使用；目标使用 `/graphql` 时把 `<GRAPHQL_PATH>` 替换为 `/graphql`。
作用：本地靶场返回 `{"queryType":{"name":"Query"},"mutationType":{"name":"Mutation"},"types":[{"name":"Query","fields":["user","search"]},{"name":"User","fields":["id","name","email","role"]},{"name":"Mutation","fields":["updateRole"]}]}`；若返回禁用内省错误或 403，转入字段猜测与工具化分支，不能仅凭无返回判断端点不存在。
## 只读查询与别名探测

`curl -sS -X POST "http://<TARGET_IP>:<PORT><GRAPHQL_PATH>" -H 'Content-Type: application/json' --data '{"query":"{ user { id name email role } }"}' | jq -c '.data.user'`
条件：在已确认字段名且获得授权的情况下，读取测试用户的公开/当前账号字段时使用；本地靶场使用模拟用户，不连接真实数据库。
作用：本地返回包含 `id`、`name`、`email`、`role` 的对象；真实目标应只查询授权账号，并检查是否返回了超出当前身份权限的字段（如角色、邮箱或内部 ID）。
`curl -sS -X POST "http://<TARGET_IP>:<PORT><GRAPHQL_PATH>" -H 'Content-Type: application/json' --data '{"query":"{ a: user { id name } b: user { id email } }"}' | jq -c '.data'`
条件：需要测试 GraphQL 别名（alias）是否允许同一字段多次请求、以及批量查询是否被限制时使用；只发送少量只读别名。
作用：本地返回 `{"a":{...},"b":{...}}`；别名可在一个请求里组合多个查询，若服务没有查询深度/复杂度限制，应记录可批量读取的风险，但实际影响需结合授权与数据范围验证。
`curl -sS -X POST "http://<TARGET_IP>:<PORT><GRAPHQL_PATH>" -H 'Content-Type: application/json' --data '{"query":"{ bogusField }"}' | jq -c '{errors: [.errors[].message], code: .errors[0].extensions.code}'`
条件：需要确认非法字段错误格式、验证错误是否泄露类型/字段信息，以及服务是否统一返回错误结构时使用。
作用：本地返回 `Cannot query field 'bogusField' on type 'Query'.` 与 `GRAPHQL_VALIDATION_FAILED`；错误信息可作为类型枚举辅助，但不应把普通验证错误当作漏洞。

## 工具化探测（文档核对）

`python3 graphql-cop.py -t "http://<TARGET_IP>:<PORT><GRAPHQL_PATH>" -o json`
条件：本地未安装 graphql-cop，以下命令按工具 README 与参数文档核对，未执行；仅在授权测试环境且确认脚本来源后使用。
作用：用于检查内省、字段建议、别名/批量等常见 GraphQL 配置项，并输出 JSON；实际选项以目标版本 `--help` 为准，结果需回到原始请求复核。
`clairvoyance "http://<TARGET_IP>:<PORT><GRAPHQL_PATH>" -o schema.json`
条件：本地未安装 Clairvoyance，按项目文档核对，未执行；适用于内省被禁用时通过错误提示推断 schema 的授权测试场景。
作用：尝试从端点错误响应推断 schema 并写入 `schema.json`；没有错误差异或端点被 WAF 拦截时可能无法恢复，输出文件应在确认安全后查看。
`curl -sS -X POST "http://<TARGET_IP>:<PORT><GRAPHQL_PATH>" -H 'Content-Type: application/json' --data @query.json`
条件：请求体较大或需要保存原始查询以便复核时使用；本地未单独验证从文件读取请求体，本条为使用方式分支。
作用：把 JSON 查询从 `query.json` 发送到端点，便于保留测试请求和响应；文件中的查询必须只包含授权范围内的只读内容。

## 预期输出与失败分支

- 本地靶场已验证内省返回 Query/Mutation/User 类型及字段、单用户查询返回 id/name/email/role、别名查询返回 `a`/`b` 两个结果、非法字段返回验证错误和错误码；工具化命令与 `@query.json` 分支未在本地执行，按文档核对。
- 常见失败包括路径错误返回 404/405、缺少 `Content-Type: application/json`、JSON 引号转义错误、内省被禁用返回错误、GET 请求被拒绝、别名或查询复杂度被限制以及 WAF 返回 HTML 错误页；应保存响应状态、响应头和原始响应体。
- 内省禁用时，可用错误信息、字段建议、常见字段名和授权接口文档逐步确认 schema；不要对生产系统进行高并发批量查询、深层嵌套或未授权 mutation。
- 本卡不执行 `updateRole` 等变更操作；如测试变更类接口，必须在隔离账号和明确授权范围内进行，并记录操作前后的状态回滚方案。

## 对应检测观测

- Web 访问日志中出现 `POST` 到 GraphQL 路径、`Content-Type: application/json`、包含 `__schema`、`__typename`、多别名查询或明显非法字段的请求体，可作为探测观测点。
- 应用日志中的 GraphQL 解析错误、验证失败、字段不存在错误、复杂度/深度拒绝、批量查询限制和认证拒绝，应关联请求来源、账号、查询名称与耗时。
- 网关/WAF 对异常请求体、过大查询、短时间高频 GraphQL 请求和跨源请求的拦截记录；若端点返回用户数据，应用审计应记录访问对象 ID 与授权上下文。

## 来源与许可

- 项目自行补写，MIT 许可；在 Kali GNU/Linux Rolling（WSL2）本地隔离 Flask GraphQL 模拟服务上用 curl 与 jq 实测内省、只读查询、别名查询和非法字段错误。
- GraphQL 查询语法参考 GraphQL 规范；graphql-cop 与 Clairvoyance 的命令行参数按各自项目文档核对，工具未在本地安装，许可按上游仓库执行。卡片不包含真实数据、令牌或生产端点。
