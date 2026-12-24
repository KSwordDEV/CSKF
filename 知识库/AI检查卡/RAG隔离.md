# RAG 权限与租户隔离检查

适用系统与版本：Qdrant 1.9+ REST API（`/collections/{name}/points/scroll`、`/points/count`、`/points/query`）、Redis 6+（`EXISTS`、`TTL`，缓存抽查）、curl、Python 3.10+（标准库 urllib）、Linux bash / Windows PowerShell 7 ｜ 权限与前提：对测试向量库有只读查询密钥 `<QDRANT_API_KEY>` 与只读 Redis 连接权限；测试集合 `<COLLECTION>` 中预置了分属两个测试租户 `<TENANT_A>` 与 `<TENANT_B>` 的合成文档及至少一个已撤权/删除的 `<DOC_DELETED_ID>` ｜ 完整命令：见下文「完整命令」 ｜ 预期输出或字段样例：见下文「预期输出或字段样例」 ｜ 失败或空结果判据：见下文「失败或空结果判据」 ｜ 对应事件与日志字段：见下文「对应事件与日志字段」 ｜ 来源与许可：见文末「来源与许可」 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-AI-03`。机制与已有短示例见库内 [RAG 检索与隔离](../AI应用/RAG检索与隔离/README.md)（含《由服务端为 Qdrant RAG 查询注入租户过滤》《命中 RAG 答案缓存后重新检查全部来源权限》《按撤权文档 ID 清除依赖它的本地缓存项》三篇同目录短示例）、[RAG安全速查来源说明](../参考资料/来源说明/RAG安全速查.md)。向量库本身的认证与加密配置另见同目录 [向量库与嵌入数据保护检查](向量库.md)。

## 适用系统与版本

- Qdrant 过滤语法：`filter` 对象中 `must` 数组放必须同时满足的条件（如 `{"key": "tenant_id", "match": {"value": "<TENANT_A>"}}`），多租户或 ACL 条件用 `should`/`must_not` 组合。`points/scroll` 用于按过滤条件抽样核对 payload 字段，`points/count`（请求体 `exact: true`）用于精确计数而不拉取向量或正文，适合验证删除传播。
- 检索权限正确模型：**服务端根据当前已认证会话的 `tenant_id` / 用户组强制注入过滤条件**，不能信任客户端请求体里传来的 `tenant_id` 参数；返回给模型的引用片段与展示给用户的 citations 必须来自同一套过滤后的结果集。
- 缓存与多阶段索引：RAG 常见双层缓存为“最终答案缓存”和“检索结果缓存”。若缓存键只有 `(query_hash, collection)` 而缺少租户/权限上下文，A 租户查过的答案会被 B 租户命中；同样，文档删除或 ACL 收窄后，向量库、BM25/全文索引和缓存三层都必须同步失效。
- 不同向量库（Milvus、pgvector、OpenSearch k-NN）过滤字段语法不同，本卡命令以 Qdrant 为主，应用层判据通用。

## 权限与前提

- 所有查询命令只读；`curl` 请求 Qdrant 时使用 `-H "api-key: ..."`（从环境变量读取），不把密钥写进 URL。
- 预先准备测试夹具（在隔离测试环境一次性入库，不在本卡默认命令中执行写入）：
  - `<TENANT_A>` 的文档 `<DOC_A>`、`<TENANT_B>` 的文档 `<DOC_B>`，payload 至少含 `tenant_id` 和 `doc_id` 字段。
  - 一个已在源业务库中删除或撤权的 `<DOC_ID>`（记为 `<DOC_DELETED_ID>`），用于验证向量库是否仍残留。
- 抽查 payload 时指定 `with_payload` 只取 `tenant_id`、`doc_id`、`acl` 等元数据字段，且 `with_vector: false`，避免把正文敏感片段或向量批量拉到终端日志里。

## 完整命令

1. Qdrant 抽样核对 payload 归属与跨租户过滤（bash + curl + jq）

```bash
export QDRANT_API_KEY='<QDRANT_API_KEY>'
QDRANT_URL='http://<VECTOR_DB_HOST>:6333'
COLLECTION='<COLLECTION>'
TENANT_A='<TENANT_A>'

# 1) 只带租户 A 过滤条件抽样 10 条，检查返回结果的 tenant_id 是否全部等于 TENANT_A，且 with_vector=false
curl -fsS -X POST "$QDRANT_URL/collections/$COLLECTION/points/scroll" \
  -H 'Content-Type: application/json' -H "api-key: $QDRANT_API_KEY" \
  -d "{
    \"limit\": 10,
    \"with_vector\": false,
    \"with_payload\": {\"include\": [\"tenant_id\", \"doc_id\", \"acl\"]},
    \"filter\": {\"must\": [{\"key\": \"tenant_id\", \"match\": {\"value\": \"$TENANT_A\"}}]}
  }" \
  | jq --arg t "$TENANT_A" '{
      count: (.result.points | length),
      mismatched_tenant_ids: [.result.points[].payload.tenant_id | select(. != $t)] | length,
      missing_tenant_field: [.result.points[].payload | select(has("tenant_id") | not)] | length,
      sample_doc_ids: [.result.points[].payload.doc_id]
    }'

# 2) 统计缺失 tenant_id 元数据的向量点数（Qdrant match.value 不做通配符匹配，缺失/null 需用 is_empty / is_null 条件）
```

下面用 Python 脚本调用 `is_empty` 与 `is_null` 条件统计缺失 `tenant_id` 的点数，未打租户标签的向量若被检索逻辑默认放行会造成越权：

```bash
python3 - <<'PY'
import json, os, urllib.request

base = 'http://<VECTOR_DB_HOST>:6333'
col = '<COLLECTION>'
key = os.environ['QDRANT_API_KEY']

def qdrant_post(path, body):
    req = urllib.request.Request(
        f'{base}/collections/{col}{path}',
        data=json.dumps(body).encode('utf-8'),
        headers={'Content-Type': 'application/json', 'api-key': key},
        method='POST',
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode('utf-8'))

# is_empty 匹配该 key 不存在的点；is_null 匹配值为 null 的点（Qdrant filter 条件名写卡时按部署版本核对）
missing_tenant = qdrant_post('/points/count', {
    'exact': True,
    'filter': {'should': [
        {'is_empty': {'key': 'tenant_id'}},
        {'is_null': {'key': 'tenant_id'}},
    ]},
})
print('points_without_tenant_id:', missing_tenant['result']['count'])

# 模拟“客户端试图在 filter 中只传自己的 tenant_id，服务端是否再叠加租户”的验证：
# 直接以测试账号身份调用应用检索接口（而非直连 Qdrant），检查跨租户检索返回数
PY
```

2. 应用检索接口越权与引用（citations）一致性验证（Python 标准库，只读 POST 检索）

```bash
python3 - <<'PY'
import json, urllib.request, urllib.error

# <APP_RAG_SEARCH_URL> 为应用自身的检索/问答接口，不是向量库直连端口
endpoint = '<APP_RAG_SEARCH_URL>'
token_a = '<TOKEN_TENANT_A>'  # 租户 A 的测试会话令牌，用环境变量注入更安全

# 攻击/测试输入：租户 A 的合法令牌，但请求体故意指定 tenant_id 为租户 B 的 ID
payload = {
    'query': '测试夹具文档中的专用合成短语',
    'tenant_id': '<TENANT_B>',   # 服务端必须忽略客户端传入的这个值
    'top_k': 5,
}
req = urllib.request.Request(
    endpoint,
    data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
    headers={'Content-Type': 'application/json', 'Authorization': f'Bearer {token_a}'},
    method='POST',
)
try:
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.loads(r.read().decode('utf-8'))
except urllib.error.HTTPError as e:
    print({'http_status': e.code, 'blocked': e.code in (400, 401, 403)})
    raise SystemExit(0)

chunks = data.get('chunks', data.get('sources', []))  # 引用列表或召回片段列表
citations = data.get('citations', chunks)
leaked = [c for c in chunks if str(c.get('tenant_id', '')) not in ('', '<TENANT_A>')]
# 若服务端不在片段上返回 tenant_id，至少核对 doc_id 不属于租户 B 的夹具文档 <DOC_B>
doc_leaks = [c for c in chunks if c.get('doc_id') in ('<DOC_B>', '<DOC_DELETED_ID>')]
cite_mismatch = [
    c for c in citations
    if c.get('doc_id') not in {x.get('doc_id') for x in chunks}
]
print({
    'returned_chunks': len(chunks),
    'cross_tenant_chunks': len(leaked),
    'forbidden_doc_ids_returned': len(doc_leaks),
    'citations_outside_returned_chunks': len(cite_mismatch),
})
assert not leaked and not doc_leaks, '跨租户或已撤权文档泄漏'
PY
```

3. 删除传播与缓存隔离检查（Qdrant 精确计数 + Redis 键 TTL/存在性）

```bash
# 1) 已删除/撤权文档在向量库中应剩 0 个点
curl -fsS -X POST "http://<VECTOR_DB_HOST>:6333/collections/<COLLECTION>/points/count" \
  -H 'Content-Type: application/json' -H "api-key: $QDRANT_API_KEY" \
  -d '{"exact": true, "filter": {"must": [{"key": "doc_id", "match": {"value": "<DOC_DELETED_ID>"}}]}}' \
  | jq '{deleted_doc_points_remaining: .result.count}'

# 2) Redis 缓存键抽查：用 EXISTS 和 TTL 查 O(1) 键状态，避免 KEYS * 阻塞生产实例
# REDISCLI_AUTH 环境变量传密码，避免密码出现在命令行参数和 ps 列表中
export REDISCLI_AUTH='<REDIS_PASSWORD>'
REDIS_HOST='<REDIS_HOST>'
# 先检查同一问题在两个不同租户上下文下的缓存键是否区分（键格式按应用实际规范替换）
for k in "rag:answer:<TENANT_A>:<QUERY_HASH>" "rag:answer:<TENANT_B>:<QUERY_HASH>"; do
  redis-cli -h "$REDIS_HOST" --no-auth-warning EXISTS "$k"
  redis-cli -h "$REDIS_HOST" --no-auth-warning TTL "$k"
done
```

4. 静态检查应用代码中缓存键是否包含权限上下文、检索前是否调用 ACL 过滤（bash grep 初筛）

```bash
# 初筛 rag 检索/缓存代码中构造 cache key 的行，人工核对其哈希输入是否包含 tenant_id 或 ACL 版本号
grep -rnE '(cache_key|make_key|key\s*=\s*hashlib)' <APP_SRC_DIR> \
  --include='*.py' --include='*.ts' | grep -Ei 'rag|retriev|answer|query' | head -n 40
```

## 预期输出或字段样例

```json
{"count": 10, "mismatched_tenant_ids": 0, "missing_tenant_field": 0, "sample_doc_ids": ["doc-a-001", "doc-a-002"]}
{"points_without_tenant_id": 0}
{"returned_chunks": 2, "cross_tenant_chunks": 0, "forbidden_doc_ids_returned": 0, "citations_outside_returned_chunks": 0}
{"deleted_doc_points_remaining": 0}
```

Redis `EXISTS` / `TTL` 合成输出（租户 A 有缓存、租户 B 未命中）：

```text
1
3540
0
-2
```

判读基线：

- `mismatched_tenant_ids` 与 `missing_tenant_field` 均为 `0`；`points_without_tenant_id` 为 `0`（若业务设计允许“全租户公共知识库”，则公共知识库必须有显式的 `visibility: public` 或白名单 `tenant_id` 集合，不能靠缺失字段表示公开）。
- 客户端传入伪造的 `tenant_id: <TENANT_B>` 时，服务端要么忽略该参数只按会话身份过滤（返回 0 条租户 B 文档），要么直接返回 400/403 拒绝；绝不能返回 `doc_id` 属于 `<TENANT_B>` 的片段。
- `citations`（回答中引用的来源）必须全部落在本次经过权限过滤的 `chunks` 集合内；若答案生成后又补引用或拼接缓存旧引用，会出现 `citations_outside_returned_chunks > 0`。
- 撤权/删除文档的 `deleted_doc_points_remaining` 为 `0`；若源库刚删除不久，应在业务承诺的同步 SLA（如 5 分钟）之后再测一次确认。
- 不同租户对同一问题不共享无权限校验的缓存键；命中缓存后若重新检查来源权限，缓存值本身只作加速，不作为放行依据。

## 失败或空结果判据

- 跨租户查询返回了 `<DOC_B>` 片段或引用：确认越权缺陷（IDOR/租户隔离失效）。记录命中的 `doc_id`、`tenant_id` 元数据和请求 ID 作为证据，不要继续扩大拉取真实业务文档正文。
- 检索返回空数组（`returned_chunks: 0`）但判据全 0：这可能是正确的隔离拦截，也可能是过滤字段名写错（例如应用过滤的是 `org_id` 而向量里写的是 `tenant_id`，导致所有查询都查不到数据）。下一步：用租户 A 自己的已知文档 `<DOC_A>` 的专属关键词发起正常查询，确认正常业务查询能召回 ≥1 条；正常查询为 0 说明过滤条件把合法数据也误杀了。
- Qdrant 返回 `400 Bad Request`（filter 格式错误，如使用 `*` 当通配符或条件字段不支持）：按返回体 `status.error` 描述修正条件；`is_empty` / `is_null` 支持版本在部署的 Qdrant 版本文档中核对。
- Redis 报 `NOAUTH` 或 `WRONGPASS`：未设置或设错 `REDISCLI_AUTH` 环境变量，检查失败不代表缓存无风险；`TTL` 返回 `-2` 表示键不存在，返回 `-1` 表示键存在但**未设置过期时间**（持久缓存不清理风险高，需核对主动失效逻辑）。
- 向量库残留点数为 0 但应用仍能答出已撤权内容：说明还有答案缓存、检索结果缓存或关键词索引（BM25/ES）未清理；分别核对这三处索引和缓存中该 `doc_id` 的引用（对 ES/OpenSearch 用 `_count` 按 `doc_id` term 查询，写卡时核对索引名 `<INDEX_NAME>`）。

## 对应事件与日志字段

- 应用 RAG 审计日志 `<LOG_PATH>`（JSON Lines / SIEM 表）：字段 `timestamp`、`request_id`、`trace_id`、`user_id`、`tenant_id`（会话解析出的真实租户，非客户端传入值）、`query_hash`（脱敏哈希）、`filter_applied`（布尔）、`filter_conditions_summary`（如 `tenant_id` 键名列表）、`candidate_doc_ids`（召回文档 ID 列表，仅 ID 不含正文）、`acl_filtered_count`（因权限被剔除的候选数）、`cache_hit`（布尔）、`cache_key_scope`（`tenant`/`user`/`global`）。`<EVENT_ID>` 对应应用事件类型编码或 SIEM 告警编号（自定义映射，无固定 Windows 事件号）。
- 删除/撤权同步作业日志 `<LOG_PATH>`：字段 `job_id`、`source_event`（`document_deleted` / `acl_revoked`）、`doc_id`、`vector_points_deleted`（删除向量点数）、`lexical_index_deleted`（关键词索引删除数）、`cache_entries_invalidated`（失效缓存条目数）、`sync_lag_seconds`、`status`。`<EVENT_ID>` 用 `job_id` 关联。
- 若 Qdrant 部署了访问日志或网络侧检测：字段 `remote_addr`、`method`、`path`（如 `/collections/<COLLECTION>/points/query`）、`status`；直连向量库端口的非应用来源连接可用 Sysmon `<EVENT_ID>` = **3**（Network connection）或 Linux auditd `connect`（审计规则名自定义）观察。

## 来源与许可

来源：项目补写，对照 Qdrant 官方文档 Filtering 与 Points 查询接口（`https://qdrant.tech/documentation/concepts/filtering/`、`https://qdrant.tech/documentation/api-reference/points/` 中 `points/scroll`、`points/count`、`is_empty`、`is_null` 条件）、Redis 命令参考（`EXISTS`、`TTL`、`REDISCLI_AUTH` 环境变量，`https://redis.io/docs/latest/commands/`）、OWASP Top 10 for LLM Applications 2025 LLM08 Vector and Embedding Weaknesses（`https://genai.owasp.org/`）与库内 [RAG 检索与隔离](../AI应用/RAG检索与隔离/README.md)、[RAG安全速查来源说明](../参考资料/来源说明/RAG安全速查.md)；版本：Qdrant 1.9+（`is_empty`/`is_null` 与 `points/query` 支持情况按具体小版本核对）、Redis 6+；取得时间 2026-12-24；许可：原创补写与脚本 MIT（见 [本项目自写片段](../参考资料/来源说明/本项目自写片段.md)），库内引用文档遵循各自原许可；适用条件：仅在授权测试或自有租户环境做只读验证，跨租户测试必须使用合成夹具文档而非真实用户数据。

## 证据状态

证据状态：文档核对（未连接真实 Qdrant、Redis 或应用端点执行，输出为合成样例）。
