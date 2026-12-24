# Elasticsearch / OpenSearch 检查（R-DB-20）

- 服务：Elasticsearch / OpenSearch ｜ 端口：9200/tcp（HTTP，自定义 `<PORT>`；9300/tcp 为传输层，不提供 HTTP） ｜ 动作：未授权访问判断、集群与索引查看、带认证查询 ｜ 工具：`curl` ｜ 适用系统与版本：Elasticsearch 8.x、OpenSearch 2.x（REST API） ｜ 前提：目标 HTTP(S) 端口可达；未启用安全或已有账号口令 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<INDEX>`、`<DOC_ID>`、`<USER>`、`<PASS>` ｜ 证据状态：文档核对

## 基本信息与未授权判断

`curl -sS -m 5 'http://<TARGET_IP>:<PORT>/'`
条件：不带任何认证先探测；能返回 JSON 通常说明未启用安全（ES 8 默认启用，7 及更早默认关闭）。
作用：`-sS` 静默但保留错误信息，`-m 5` 设 5 秒超时，根路径 `/` 返回 `version.number`、`cluster_name` 与 `tagline`。
`curl -sS 'http://<TARGET_IP>:<PORT>/_cluster/health?pretty'`
条件：确认 HTTP 端口可达后查看集群健康状态。
作用：`?pretty` 让 JSON 缩进输出，返回 `status`（green/yellow/red）、节点数与分片统计。
`curl -sS 'http://<TARGET_IP>:<PORT>/_nodes?pretty'`
条件：需要节点名、角色、版本与地址等集群拓扑信息时使用。
作用：列出各节点信息，`nodes.*.version` 给出各节点版本，可用于版本侧写。
`curl -sS 'http://<TARGET_IP>:<PORT>/_cat/nodes?v'`
条件：想用表格形式快速看节点时使用。
作用：`_cat/nodes` 列出节点，`v` 输出列名表头。
`curl -sS 'http://<TARGET_IP>:<PORT>/_cat/indices?v'`
条件：确认未授权或已带凭据后，枚举数据暴露面。
作用：`_cat/indices` 列出索引名、健康、状态与文档数，是数据暴露的第一层线索。
`curl -sS 'http://<TARGET_IP>:<PORT>/_cat/indices?v&h=index,health,docs.count,store.size'`
条件：只关心索引名、文档数与占用空间时使用。
作用：`h=` 指定返回列，减少无关输出。
`curl -sS 'http://<TARGET_IP>:<PORT>/<INDEX>/_mapping?pretty'`
条件：已知索引名，需看字段类型与 analyzer 时使用。
作用：返回索引映射（mapping），可判断是否存在敏感字段。

判读：认证状态看响应码——未启用安全时 200 返回 JSON，启用后返回 401，响应体含 `security_exception` 与 `missing authentication credentials for REST request [/]`。

## 带认证访问

`curl -sS -u '<USER>:<PASS>' 'http://<TARGET_IP>:<PORT>/_cat/indices?v'`
条件：已拿到 Basic 认证凭据（ES 内置用户或 OpenSearch 内置用户，如默认 `admin`）时使用。
作用：`-u` 以 `用户:口令` 做 Basic 认证，其余参数同上。
`curl -sS -u '<USER>:<PASS>' 'http://<TARGET_IP>:<PORT>/_cat/indices?format=json&v'`
条件：需要程序化处理索引列表时使用。
作用：`format=json` 把 `_cat` 的表格输出改为 JSON。
`curl -sS -u '<USER>:<PASS>' 'http://<TARGET_IP>:<PORT>/_security/_authenticate?pretty'`
条件：认证成功后确认当前用户与角色时使用。
作用：`_security/_authenticate` 返回当前用户、角色和后端认证信息。
`curl -sS -u '<USER>:<PASS>' 'http://<TARGET_IP>:<PORT>/<INDEX>/_search?size=1&pretty'`
条件：已确认索引存在，抽样查看文档内容时使用。
作用：`_search` 查询，`size=1` 只取一条文档以了解数据结构。

## 预期输出与失败分支（文档核对）

- HTTP 401 `security_exception: missing authentication credentials for REST request [/]` → 安全已启用；找凭据（默认 `elastic` 口令或从配置/环境变量里找）。
- HTTP 403 `action_request_validation_exception` 或 `security_exception: Action [indices:data/read/search] is unauthorized` → 认证通过但角色无权；`_cat/indices` 等需要 `monitor` 等特权。
- HTTP 404 `index_not_found_exception` → 索引名不对；先查 `_cat/indices`。
- `curl: (7) Failed to connect` → 端口不可达；确认 9300 是否在（传输层）并核对绑定的 `network.host`。
- `Received plaintext http traffic on an https channel`（ES 8 默认开启 TLS）→ 改用 `https://` 并加 `-k` 或 `--cacert`。
- X-Pack Security 未开（ES 7 及以前默认）→ 任何请求可读可写；写接口 `PUT /<INDEX>/_doc/<DOC_ID>` 可直接投毒，需在授权环境才能做。

## 对应检测观测（可执行观测）

`curl -sSI 'http://<TARGET_IP>:<PORT>/' | grep -iE 'x-elastic-product|www-authenticate|location'`
条件：需要从响应头识别产品与版本、避免只靠端口判断时使用。
作用：`-I` 只取响应头，`grep -iE` 匹配产品头与认证头；OpenSearch 新版本返回 `x-opensearch-product`，老版本无该头。

- ES 审计日志（`auditd`/`audit.log`，需 `xpack.security.audit.enabled=true`）记录 `authentication_failed`、`access_denied` 与查询主体；默认未开启的集群没有任何审计记录可查。
- `_cat/indices`、`_nodes`、`_cluster/health` 高频调用在 ES 请求审计里体现为对应 `event.action`；WAF/代理访问日志也能看到 `/_cat/`、`/_search` 路径。
- 未授权实例是数据泄露高危项：检查 `xpack.security.enabled`（ES 8 默认 true）、`network.host` 是否 `0.0.0.0`、端口是否暴露到外网。
- OpenSearch 默认账号 `admin` 口令由 `OPENSEARCH_INITIAL_ADMIN_PASSWORD` 决定；日志里出现类似认证失败即属于暴露被试探。

## 来源与许可

- REST API 路径来自 Elasticsearch 8.x 与 OpenSearch 2.x 官方 API 文档；Elasticsearch 源码许可为 AGPLv3/SSPLv1/Elastic License 三选一（8 起为 AGPLv3），OpenSearch 为 Apache-2.0。
- 本卡未做服务端实测，证据状态为文档核对。
