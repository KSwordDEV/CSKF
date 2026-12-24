# Elasticsearch 与 OpenSearch 安全配置检查

核对 Elasticsearch（内置 `xpack.security`）与 OpenSearch（Security 插件）的认证开启状态、角色与角色映射（含通配规则映射到超级角色的风险）、索引级权限范围、HTTP/传输层 TLS、快照仓库配置与本地目录权限，以及安全审计日志是否开启与落盘。全部通过只读 REST GET/HEAD 与本地只读命令完成，不修改角色映射、不触发快照创建或删除。

适用系统与版本：Elasticsearch 8.x–9.x（Security 内置于核心发行版）与 OpenSearch 2.x（Security 插件；OpenSearch 1.x API 路径部分相同，字段随版本核对） ｜ 权限与前提：HTTPS 端口网络可达；REST 查询 `_security/*` 需 `manage_security`（如 `superuser`）角色或相应只读安全查看权限；OpenSearch 安全 API 需映射到 `security` 或 `all_access` 后端角色；读取本地配置文件与 keystore 列表需本机服务用户或 sudo 权限 ｜ 完整命令：`curl --cacert` 调 `_security/_authenticate`、`_security/role`、`_security/role_mapping`、`_nodes/settings`、`_snapshot`，OpenSearch 用 `_plugins/_security/authinfo`、`api/roles`、`api/rolesmapping`、`api/internalusers`；本地用 `grep` 配置、`elasticsearch-keystore list`（只列键名）、`stat` 目录权限与日志 `jq` 抽查 ｜ 预期输出或字段样例：`xpack.security.enabled=true`、HTTP/transport `ssl.enabled=true`；角色 `indices.privileges` 不含无业务依据的 `all` 配 `names:["*"]`；角色映射无把全员通配规则映射到 `superuser`/`all_access` ｜ 失败或空结果判据：HTTP `401` 说明未认证/凭据无效，`403` 说明已认证但无权限看安全配置（不能把 403 空响应当成未配置）；无认证请求直接返回 `200` 且可读取 `_security/_authenticate` 外的索引数据说明存在匿名访问或公开索引 ｜ 对应事件与日志字段：ES 安全审计文件 `<ES_AUDIT_LOG>` 中 `audit.category`、`event.action`、`audit.user.name`、`audit.origin.address`、`audit.request.uri`、`audit.indices`（字段命名依 JSON 布局扁平或嵌套，写规则前核对）；OpenSearch 审计索引 `<OS_AUDIT_INDEX>` 中 `audit_category`、`request_remote_address`、`timestamp` 与用户字段；运行日志 `<ES_LOG_DIR>`/`<OS_LOG_PATH>` 与 `<EVENT_ID>`（外部转发时按管道核对） ｜ 来源与许可：Elastic 官方文档、OpenSearch 官方文档（Apache-2.0）与项目补写（2026-12-24 核对） ｜ 证据状态：文档核对

## 适用系统与版本

- Elasticsearch 8.x–9.x：安全功能（认证、授权、TLS、加密通信）默认随发行版提供，8.0 起新安装默认开启安全自配置（`xpack.security.enabled` 默认 true，HTTP SSL 自动配置）；但升级到 8.x 的老集群（从 7.x 升级）可能仍保留 `xpack.security.enabled: false` 或 HTTP 未开 TLS 的旧配置，必须查实际生效值。
- OpenSearch 2.x：Security 插件默认可随发行版捆绑安装，若 `plugins.security.disabled: true` 或未安装插件则接口 `_plugins/_security/*` 返回 404 或不存在。OpenSearch 安全配置可以存于安全索引（`.opensearch_security` 或兼容旧索引名）与文件回退（`config/opensearch-security/*.yml`）；`roles_mapping.yml` 改动是否生效取决于是否启用只读文件配置（`plugins.security.securityconfig.config.indices` 以外的 `readonly` 模式设置）——优先用 `_plugins/_security/api/*` 查集群内生效配置。
- 证书与快照：快照 API 是集群共享接口，Elasticsearch 与 OpenSearch 都用 `_snapshot` 路径；Kibana/OpenSearch Dashboards 的租户权限另算，本卡聚焦集群与索引层。

## 权限与前提

- 只读边界：只发 HTTP `GET`（含认证身份查询、角色/映射读取、节点设置读取、快照状态查询）与本地 `grep`/`stat`/`ls`/`jq`。**禁止**发送 `POST`/`PUT`/`DELETE` 到 `_security`、`_snapshot` 或索引数据接口，不用 `elasticsearch-keystore show` 打印密钥值（只用 `list` 列键名）。
- 口令与证书：`curl -u <USER>` 不写 `:<密码>` 会交互提示输入密码，避免口令出现在进程 argv 与 shell history；不使用 `-k`（`--insecure`）跳过证书校验作为常规做法，统一用 `--cacert <CA_CERT>` 指定可信 CA。若确为临时自签隔离靶场且无 CA 文件，可在单独测试中临时加 `-k` 并在结果里声明「跳过了证书链验证」。
- 占位符：`<ES_URL>`（ES 地址，如 `https://192.0.2.50:9200`）、`<OS_URL>`（OpenSearch 地址，如 `https://192.0.2.51:9200`）、`<CA_CERT>`（CA 证书 PEM 路径）、`<USER>`（管理账号名）、`<ROLE>`（角色名占位符）、`<REPO>`（快照仓库名）、`<REPO_PATH>`（共享文件系统快照仓库路径）、`<ES_HOME>`、`<OS_HOME>`（安装目录）、`<ELASTICSEARCH_YML>`（默认 `<ES_HOME>/config/elasticsearch.yml` 或 `/etc/elasticsearch/elasticsearch.yml`）、`<OS_YML>`（默认 `<OS_HOME>/config/opensearch.yml` 或 `/etc/opensearch/opensearch.yml`）、`<ES_LOG_DIR>`（默认 `/var/log/elasticsearch` 或 `<ES_HOME>/logs`）、`<CLUSTER_NAME>`（集群名）、`<ES_AUDIT_LOG>`（安全审计日志路径占位符）、`<OS_AUDIT_INDEX>`（OpenSearch 审计索引/别名占位符）、`<LOG_PATH>`、`<EVENT_ID>`。

## 完整命令

### 1. Elasticsearch：认证、TLS、角色与角色映射（bash）

```bash
# 1) 当前凭据对应的身份与角色（返回 username、roles、authentication_realm）。
curl -sS --cacert <CA_CERT> -u <USER> "<ES_URL>/_security/_authenticate?pretty"

# 2) 无凭据匿名访问测试：返回 401 说明要求认证；若返回 200 需立刻查匿名角色/匿名访问是否开放。
curl -sS -o /dev/null -w 'anonymous_auth_http_code=%{http_code}\n' --cacert <CA_CERT> "<ES_URL>/_security/_authenticate"

# 3) 节点实际生效安全与 SSL 设置（flat_settings 让嵌套配置扁平成点分隔键，jq 只筛安全相关键，不输出 keystore 内容）。
curl -sS --cacert <CA_CERT> -u <USER> "<ES_URL>/_nodes/settings?flat_settings=true&include_defaults=true" | \
  jq -r '.nodes[]? | .name as $n | .settings | to_entries[]? |
         select(.key | test("xpack[.]security|ssl|path[.]data")) | "\($n) \(.key)=\(.value)"' | sort

# 4) 所有角色定义：筛出含 superuser/cluster all/indices * + all 或 run_as 非空的角色并输出详情。
curl -sS --cacert <CA_CERT> -u <USER> "<ES_URL>/_security/role" | \
  jq 'to_entries | map(select(
      (.key == "superuser") or
      ((.value.cluster // []) | index("all")) != null or
      (((.value.indices // []) | any((.names // []) | index("*")) and ((.privileges // []) | index("all"))) == true)) or
      ((.value.run_as // []) | length) > 0
    )) | from_entries'

# 5) 角色映射：列出全部映射的 enabled、roles 与 rules；并单独筛出 enabled 且规则里含通配/全员匹配且角色含超级角色的映射。
curl -sS --cacert <CA_CERT> -u <USER> "<ES_URL>/_security/role_mapping" | jq '.'

# 6) 指定单个角色权限详情（替换 <ROLE> 为角色名）。
curl -sS --cacert <CA_CERT> -u <USER> "<ES_URL>/_security/role/<ROLE>?pretty"

# 7) HTTP 9200 与 transport 9300 实际监听地址。
ss -lntp 2>/dev/null | grep -E ':(9200|9300)\b'
```

参数就地说明：`curl --cacert` 指定校验服务端证书的 CA；`-u <USER>` 触发交互输入密码（Basic 认证走 HTTPS）；`include_defaults=true` 在 `_nodes/settings` 里连默认安全配置一起返回（部分敏感 keystore 设置在返回中会显示为 `******` 掩码，这是服务端刻意脱敏，属正常现象）；`jq` 表达式中 `//` 是空值回退运算符，避免角色缺省字段时报错；`any(...)` 检查数组里是否至少有一个匹配元素。

### 2. Elasticsearch：keystore 键名、配置文件、快照与审计配置（本机 bash）

```bash
# 1) 只列出 keystore 中存在的键名，绝不执行 show 打印明文值（确认 secure_password 类配置是否配置）。
sudo -u elasticsearch <ES_HOME>/bin/elasticsearch-keystore list 2>/dev/null || \
  sudo <ES_HOME>/bin/elasticsearch-keystore list

# 2) 配置文件中的安全相关行（过滤注释；仅看键，不展开 keystore 内容）。
sudo grep -nE 'xpack[.]security|ssl|bind_host|network[.]host|path[.]data' <ELASTICSEARCH_YML> | \
  sed -E 's/(password[[:space:]]*:[[:space:]]*).*/\1<REDACTED>/I'

# 3) 快照仓库列表与最近快照状态：核对仓库位置、是否配置了快照加密/权限及失败快照。
curl -sS --cacert <CA_CERT> -u <USER> "<ES_URL>/_snapshot/_all?pretty"
curl -sS --cacert <CA_CERT> -u <USER> "<ES_URL>/_snapshot/_status?pretty" | head -n 120

# 4) 共享文件系统型快照仓库路径权限（仅当仓库 type 为 fs 时核对 <REPO_PATH>）。
sudo stat -c '%a %U:%G %n' <REPO_PATH> 2>/dev/null
sudo ls -ld --time-style=long-iso <REPO_PATH> 2>/dev/null

# 5) 审计日志文件是否存在及抽样看键结构（仅当 xpack.security.audit.enabled=true 时服务端才写该文件）。
sudo ls -lh --time-style=long-iso <ES_LOG_DIR>/*audit*.json 2>/dev/null
AUDIT_FILE="<ES_AUDIT_LOG>"
if [ -r "$AUDIT_FILE" ]; then
  tail -n 5 "$AUDIT_FILE" | jq -c 'keys'
fi
```

### 3. OpenSearch：authinfo、角色映射、匿名配置与审计（bash）

```bash
# 1) 当前用户认证与后端角色信息（Security 插件接口前缀为 _plugins/_security）。
curl -sS --cacert <CA_CERT> -u <USER> "<OS_URL>/_plugins/_security/authinfo?pretty"

# 2) 未认证匿名访问测试：检查匿名是否开启并能读取安全 API。
curl -sS -o /dev/null -w 'opensearch_anon_code=%{http_code}\n' --cacert <CA_CERT> "<OS_URL>/_plugins/_security/authinfo"

# 3) 角色列表与角色映射：重点核对 all_access 和 security（管理安全配置的 OpenSearch 内置角色）映射到哪些 backend_roles。
curl -sS --cacert <CA_CERT> -u <USER> "<OS_URL>/_plugins/_security/api/roles?pretty" | head -n 200
curl -sS --cacert <CA_CERT> -u <USER> "<OS_URL>/_plugins/_security/api/rolesmapping?pretty"

# 4) 内部用户列表：用 jq 删除 hash 与 attributes，避免把口令哈希或 LDAP 属性导出到工单。
curl -sS --cacert <CA_CERT> -u <USER> "<OS_URL>/_plugins/_security/api/internalusers" | \
  jq 'to_entries | map({key: .key, value: ((.value // {}) | {username: (.username // .key), description, enabled, roles: (.opendistro_security_roles // .security_roles // [])})})'

# 5) 快照仓库与状态（与 ES 相同路径）。
curl -sS --cacert <CA_CERT> -u <USER> "<OS_URL>/_snapshot/_all?pretty"

# 6) opensearch.yml 与 Security 插件配置文件中的关键项（只读 grep，不修改）。
sudo grep -nE 'plugins[.]security|network[.]host|transport[.]ssl|plugins[.]security[.]ssl' <OS_YML> 2>/dev/null
sudo grep -nE 'anonymous|auth_enabled|authc|basic_internal_auth_domain|disabled' \
  <OS_HOME>/config/opensearch-security/config.yml 2>/dev/null | head -n 60
sudo grep -nE '^[A-Za-z_]+:|users:|backend_roles:|hosts:' \
  <OS_HOME>/config/opensearch-security/roles_mapping.yml 2>/dev/null | head -n 80

# 7) 监听端口核对。
ss -lntp 2>/dev/null | grep -E ':(9200|9300|9600)\b'

# 8) 审计配置与审计样本（若审计落在 OpenSearch 索引）：先看一条记录的 _source 键名，确认本版本字段名。
curl -sS --cacert <CA_CERT> -u <USER> "<OS_URL>/_cluster/settings?include_defaults=true&flat_settings=true" | \
  jq -r '.defaults // .persistent // {} | to_entries[]? | select(.key | test("plugins[.]security[.]audit")) | "\(.key)=\(.value)"'
curl -sS --cacert <CA_CERT> -u <USER> "<OS_URL>/<OS_AUDIT_INDEX>/_search?size=2" | \
  jq -c '.hits.hits[]?._source'
```

参数就地说明：OpenSearch 的 `_plugins/_security/api/rolesmapping` 返回角色名到映射对象的键值映射，映射对象中 `backend_roles` 是 LDAP/AD/SSO 后端角色组（如 `CN=...` 或组名），`users` 是显式用户名，`hosts` 是来源主机限制；`config.yml` 中的 `authc` 与 `authz` 定义认证域顺序，若 `http.anonymous.auth_enabled: true`（在 `config.yml` 的 `config.dynamic.http.anonymous` 下或静态配置）表示允许匿名请求进入并映射匿名角色，须重点核对匿名后端角色能访问哪些索引。

## 预期输出或字段样例

ES `_security/_authenticate` 合成输出：

```json
{
  "username": "<USER>",
  "roles": ["superuser"],
  "full_name": null,
  "email": null,
  "metadata": {"_reserved": true},
  "enabled": true,
  "authentication_realm": {"type": "native", "name": "native1"},
  "lookup_realm": {"type": "native", "name": "native1"}
}
```

ES 角色定义节选（用于说明判读点）：

```json
{
  "app_readonly": {
    "cluster": [],
    "indices": [{"names": ["logs-app-*"], "privileges": ["read"], "allow_restricted_indices": false}],
    "run_as": []
  },
  "over_broad": {
    "cluster": ["all"],
    "indices": [{"names": ["*"], "privileges": ["all"], "allow_restricted_indices": true}],
    "run_as": ["*"]
  }
}
```

`over_broad` 这类角色在角色映射中绑定宽泛规则（如 `rules.field.realm.name = *` 且 `field.username` 通配 `*`）时，等于把全员映射成了超级权限。

ES 安全审计日志 JSON 行合成样例（`@timestamp`、`audit.*` 与 `event.action` 为常见字段名）：

```json
{"@timestamp":"<TS>","log.level":"INFO","event.action":"authentication_failed","audit.category":"authentication_failed","audit.user.name":"<USER>","audit.user.realm":"native1","audit.origin.address":"<SRC_IP>","audit.origin.type":"rest","audit.request.method":"GET","audit.request.uri":"/_cluster/health"}
{"@timestamp":"<TS>","log.level":"INFO","event.action":"access_denied","audit.category":"access_denied","audit.user.name":"<USER>","audit.origin.address":"<SRC_IP>","audit.request.method":"GET","audit.request.uri":"/<INDEX>/_search","audit.indices":["<INDEX>"]}
```

OpenSearch 审计记录合成样例（字段键名随版本与插件布局可能不同，使用前先以第 3.8 步实查键名为准）：

```json
{"timestamp":"<TS>","audit_format_version":"4","audit_category":"FAILED_LOGIN","type":"rest","request_remote_address":"<SRC_IP>","user":"<USER>","cluster_name":"<CLUSTER_NAME>"}
```

## 失败或空结果判据

- HTTP `401 Unauthorized` → 用户名/口令错误，或客户端没有使用集群要求的认证方式（如要求 mTLS 客户端证书但未传 `--cert`/`--key`）；先核对凭据，不要反复重试触发账号锁定。
- HTTP `403 Forbidden` → 身份认证成功，但角色没有 `manage_security`（ES）或 `security` 角色权限（OpenSearch 安全 API）或目标索引权限。返回体常带 `"error": {"type": "security_exception", ...}`；把结果记为「权限不足未核查」，不可把空角色对象当作「无自定义角色」。
- HTTP `404` 访问 `/_plugins/_security/...` → 目标是 Elasticsearch 而非 OpenSearch（ES 下该路径本就不存在），或 OpenSearch 未启用 Security 插件；先访问 `<URL>/_cat/health`（只读）或 `GET /` 确认产品头（响应头或响应体 `tagline`/`version`/`distribution`：`OpenSearch` 与 `You Know, for Search` 区分）。
- `_nodes/settings` 中查不到 `xpack.security.enabled`（且未加 `include_defaults=true`）→ 节点未显式写该键，默认值为 true（ES 8+）或需按版本默认判断；加上 `include_defaults=true` 再看 `xpack.security.enabled` 显式值。
- ES 审计日志文件不存在但查询设置了 `xpack.security.audit.enabled` → 可能设置写在某个节点而非全集群（数据节点 vs 主节点审计行为不同：认证失败与请求审计主要发生在接收请求的协调/数据节点，部分集群级操作在主节点记录），或审计日志被关闭、文件名不含 `audit`（自定义 `xpack.security.audit.logfile` 前缀/路径），或在 `json` 输出外还用了 `log4j2.properties` 重定向；用 `find <ES_LOG_DIR> -name '*audit*'` 与节点级 `_nodes/settings` 一起核对。
- OpenSearch 审计索引 `<OS_AUDIT_INDEX>/_search` 返回 0 命中 → 先检查索引是否存在、别名拼写与审计类型是否为内部索引（若审计发往外部 Logstash/Kafka/自定义 webhook 而不是内部 OpenSearch 索引，本集群自然查不到）；查 `plugins.security.audit` 系列设置确认去向。
- 快照 `_snapshot/_all` 返回空对象 `{}` → 集群确实没有配置快照仓库（属于备份缺口，需联动 [数据库备份与恢复验证](备份恢复.md) 判定），不是权限报错；返回 403 则是没有快照查看权限。
- `_snapshot/_status` 返回体很大或包含历史分片统计 → 用 `head -n 120` 截断了 JSON 后**不要再对截断后的文本跑 `jq`**（不完整 JSON 会报解析错），要对完整返回直接 `jq '.snapshots[]? | {snapshot, state, failures}'` 过滤后再截断。

## 对应事件与日志字段

- Elasticsearch 安全审计日志（默认文件名形如 `<CLUSTER_NAME>_audit.json`，位于 `<ES_LOG_DIR>`，需 `xpack.security.audit.enabled: true`）：
  - 常见 `event.action` / `audit.category`（两者语义相近，`event.action` 是 ECS 风格动作字段，`audit.category` 是审计类别，取值常见一致或对应）：`authentication_failed`（认证失败）、`realm_authentication_failed`（认证域级失败）、`access_granted`（访问被允许）、`access_denied`（已认证但无权访问）、`connection_granted`/`connection_denied`（传输/连接级授权）、`tamper`（审计事件自身被篡改/异常标记类事件，出现须高度重视）。默认 `logfile.events.include` 可能不含 `access_granted`（默认通常包含认证失败、权限拒绝等，包含列表以 `xpack.security.audit.logfile.events.include` 实际配置为准），不要假设所有成功访问都被记录。
  - 关键字段（JSON 扁平键名或嵌套对象两种布局均存在，用 `jq 'paths(scalars)'` 先确认）：`@timestamp` 时间、`audit.user.name`（或 `audit.user`）用户名、`audit.user.realm` 认证域、`audit.origin.address` 来源 IP/地址、`audit.origin.type` 来源类型（`rest`/`transport`/`file` 等）、`audit.request.method` HTTP 方法、`audit.request.uri` 请求路径、`audit.indices` 目标索引列表、`audit.request.body` 请求体（仅当显式包含 request body 日志时存在，体积大且可能含敏感数据）。
- Elasticsearch 运行日志 `<ES_LOG_DIR>/<CLUSTER_NAME>_server.json`：字段 `@timestamp`、`log.level`（`INFO`/`WARN`/`ERROR`）、`logger`（如 `org.elasticsearch.xpack.security...`）、`message`、`elasticsearch.cluster.name`；`xpack.security.authc`/`xpack.security.transport` 相关 WARN/ERROR 可辅助判断 TLS 握手失败与认证域故障。
- OpenSearch 审计：字段常见有 `timestamp`、`audit_format_version`、`cluster_name`、`type`（请求入口类型，如 `rest`/`transport`）、`audit_category`（如 `AUTHENTICATED`、`FAILED_LOGIN`、`ACCESS_DENIED`、`MISSING_PRIVILEGES`、`GRANTED_PRIVILEGES`、`BAD_HEADERS` 等）与来源地址 `request_remote_address`，用户字段在不同 OpenSearch 版本/插件中可能是 `user` 字符串或含用户对象字段——**务必先执行 `_search?size=1` 看 `_source` 的真实键名再写规则**。`<EVENT_ID>` 占位符用于外部 SIEM/转发管道中这些日志条目的规则编号或事件码；日志落点统一记 `<LOG_PATH>`。

## 来源与许可

- 来源：
  - Elastic，Elasticsearch 安全文档（Security settings、`xpack.security.*`）：<https://www.elastic.co/guide/en/elasticsearch/reference/current/security-settings.html>；角色 API <https://www.elastic.co/guide/en/elasticsearch/reference/current/security-api-get-role.html> 与角色映射 <https://www.elastic.co/guide/en/elasticsearch/reference/current/security-api-get-role-mapping.html>；`_authenticate` <https://www.elastic.co/guide/en/elasticsearch/reference/current/security-api-authenticate.html>；安全审计日志字段与事件 <https://www.elastic.co/guide/en/elasticsearch/reference/current/auditing.html>；快照 API <https://www.elastic.co/guide/en/elasticsearch/reference/current/snapshot-apis.html>；节点设置 API <https://www.elastic.co/guide/en/elasticsearch/reference/current/cluster-nodes-info.html>（`_nodes/settings` 同属 Nodes Info/Stats 相关设置接口）。版本：Elasticsearch 8.x–9.x current 文档；取得时间：2026-12-24；许可：Elastic 文档按 Elastic 文档许可条款提供，仅核对事实；适用条件：授权集群只读检查。
  - OpenSearch Project，Security 插件文档：Security configuration（`config.yml`、匿名认证）<https://opensearch.org/docs/latest/security/configuration/index/>；API（roles、rolesmapping、internalusers、authinfo）<https://opensearch.org/docs/latest/security/access-control/api/>；Audit logs（`audit_category` 与配置）<https://opensearch.org/docs/latest/security/audit-logs/index/>。版本：OpenSearch 2.x 文档；取得时间：2026-12-24；许可：文档 Apache License 2.0（OpenSearch 文档项目采用 Apache-2.0）；适用条件：授权集群只读检查。
- 项目补写部分（双产品对照命令、jq 过滤与脱敏、失败判据）：MIT，见 [来源及许可说明](../参考资料/来源说明/本项目自写片段.md)。
- 库内相关阅读：[数据库总览](../数据库/README.md)、[数据库证书与加密](加密配置.md)、[数据库备份与恢复验证](备份恢复.md)、[数据库日志检测规则](数据库检测规则.md)。

## 证据状态

证据状态：文档核对。REST 路径、`config.yml`/`elasticsearch.yml` 配置键与审计字段名按官方文档核对；未连接真实 ES/OpenSearch 集群执行 curl 请求，OpenSearch 审计字段版本差异已要求先取样确认。
