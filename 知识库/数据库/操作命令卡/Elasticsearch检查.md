# Elasticsearch / OpenSearch 检查（R-DB-20）

- 适用系统与版本：本文标签为「文档核对」。本机 Kali WSL 没有 Elasticsearch/OpenSearch 实例（`raw/run3.txt:243` 测 `_cat/indices` 不可达，`es_probe_code=000`）；命令按 Elasticsearch 8.x 与 OpenSearch 2.x 官方 REST API 写成，未经服务端实测。
- 前提：可达的 HTTP(S) 端口（默认 9200；传输层 9300 不暴露为 HTTP）。
- 占位符：`<ES_HOST>`、`<ES_PORT>`、`<USER>`、`<PASSWORD>`。
- 证据状态：文档核对。

## 基本信息与未授权判断

```bash
# 不带任何认证：能返回 JSON 通常说明未启用安全（ES 8 默认启用，7 及更早默认关闭）
curl -sS -m 5 'http://<ES_HOST>:<ES_PORT>/'
# 集群健康、节点、版本
curl -sS 'http://<ES_HOST>:<ES_PORT>/_cluster/health?pretty'
curl -sS 'http://<ES_HOST>:<ES_PORT>/_nodes?pretty'
curl -sS 'http://<ES_HOST>:<ES_PORT>/_cat/nodes?v'
# 全部索引 + 文档数 / 大小
curl -sS 'http://<ES_HOST>:<ES_PORT>/_cat/indices?v'
curl -sS 'http://<ES_HOST>:<ES_PORT>/_cat/indices?v&h=index,health,docs.count,store.size'
# 索引映射与设置（看字段类型和 analyzer）
curl -sS 'http://<ES_HOST>:<ES_PORT>/<INDEX>/_mapping?pretty'
```

判读：`GET /` 返回 `version.number`、`cluster_name`、`tagline`；`_cat/indices` 列索引名与文档数——是数据暴露的第一层。认证状态看响应：未启用时 200 返回 JSON，启用后返回 401：

```text
{"error":{"root_cause":[{"type":"security_exception","reason":"missing authentication credentials for REST request [/]"}],"type":"security_exception","reason":"missing authentication credentials for REST request [/]"},"status":401}
```

## 带认证访问

```bash
# Basic 认证（ES 用户或 OpenSearch 内置用户 admin:admin）
curl -sS -u '<USER>:<PASSWORD>' 'http://<ES_HOST>:<ES_PORT>/_cat/indices?v'
# CSV / JSON 输出格式
curl -sS -u '<USER>:<PASSWORD>' 'http://<ES_HOST>:<ES_PORT>/_cat/indices?format=json&v'
# 看当前用户与角色
curl -sS -u '<USER>:<PASSWORD>' 'http://<ES_HOST>:<ES_PORT>/_security/_authenticate?pretty'
# 读一条文档（了解数据内容）
curl -sS -u '<USER>:<PASSWORD>' 'http://<ES_HOST>:<ES_PORT>/<INDEX>/_search?size=1&pretty'
```

## 常见错误与分支（文档核对）

- HTTP 401 `security_exception: missing authentication credentials` → 安全已启用；找凭据（默认 `elastic` 口令或从配置/环境变量里找）。
- HTTP 403 `action_request_validation_exception` / `security_exception: Action [indices:data/read/search] is unauthorized` → 认证到了但角色无权；试 `_cat/indices` 是否需要 `monitor` 等特权。
- HTTP 404 `index_not_found_exception` → 索引名不对；先 `_cat/indices`。
- `curl: (7) Failed to connect` → 端口不可达；试 9300 是否在（传输层）并确认绑定的 `network.host`。
- `Received plaintext http traffic on an https channel`（ES 8 默认 TLS 开启）→ 改用 `https://` 并 `-k` 或 `--cacert`.
- `X-Pack Security` 未开（ES 7 及以前默认）→ 任何请求可读可写；写接口 `PUT /<index>/_doc/<id>` 可直接投毒，需授权环境才能做。

## 检测要点（可执行观测）

```bash
# 从响应头/错误信息识别产品与版本（避免只靠端口）
curl -sSI 'http://<ES_HOST>:<ES_PORT>/' | grep -iE 'x-elastic-product|www-authenticate|location'
# OpenSearch 返回 x-opensearch-product（新版本）；老版本无该头
```

- ES 审计日志（`auditd`/`audit.log`，需 `xpack.security.audit.enabled=true`）记录 `authentication_failed`、`access_denied` 与查询主体；默认不开启的集群没有任何审计记录可查。
- `_cat/indices`、`_nodes`、`_cluster/health` 高频调用在 ES 请求审计里体现为对应 `event.action`；WAF/代理访问日志也可看到 `/_cat/`、`/_search` 路径。
- 未授权实例是数据泄露高危项：检查 `xpack.security.enabled`（ES 8 默认 true）、`network.host` 是否 `0.0.0.0`、端口是否暴露到外网。
- OpenSearch 默认账号 `admin` 口令由 `OPENSEARCH_INITIAL_ADMIN_PASSWORD` 决定；日志里出现类似认证失败即属于暴露被试探。

## 来源与许可

- REST API 路径来自 Elasticsearch 8.x 与 OpenSearch 2.x 官方 API 文档；Elasticsearch 源码许可为 AGPLv3/SSPLv1/Elastic License 三选一（8 起为 AGPLv3），OpenSearch 为 Apache-2.0。
- 本卡无本机服务端实测，**标「文档核对」**。
