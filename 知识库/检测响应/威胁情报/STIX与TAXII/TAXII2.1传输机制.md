# TAXII 2.1 传输机制：Discovery、Collection、Objects/Manifest 与分页

适用系统与版本：OASIS TAXII Version 2.1（CS01 与后续 OASIS Standard，版本以 `docs.oasis-open.org/cti/taxii/v2.1/` 核对）；客户端示例用 `curl`（7.x/8.x）与 Python 3 标准库；服务端为任何声称 TAXII 2.1 的 HTTPS API Root ｜ 权限与前提：只读访问 `<TAXII_BASE_URL>` 的 Discovery/Collection/Objects/Manifest 端点；写对象需 `can_write` 与对应账号权限；命令中的 `<API_TOKEN>` 为占位凭据，不在命令行历史与日志中留明文 ｜ 完整命令：见 `## 完整命令`（`curl` 发现、集合信息、新增对象、Manifest、分页遍历与 Python 标准库分页/去重片段） ｜ 预期输出或字段样例：Discovery、Collection、Objects、Manifest、错误响应的合成 JSON 与 HTTP 状态码 ｜ 失败或空结果判据：`401`/`403` 认证授权失败、`404` API Root 或集合不存在、`406` Accept 版本不匹配、`413` 超过 `max_content_length`、`more:true` 但无 `next` 视为服务端异常；空 `objects` 不等于“无情报” ｜ 对应事件与日志字段：TAXII 响应字段 `api_roots`、`default`、`collections`、`can_read`、`can_write`、`media_types`、`more`、`next`、`objects[].id`、`date_added`、`version`；HTTP 侧 `<LOG_PATH>` 与访问日志字段（`request_method`、`path`、`status`、`user_agent`、`request_id`） ｜ 来源与许可：OASIS TAXII 2.1 规范（公开标准）、OASIS `cti-taxii-client` 与 OpenCTI/MISP TAXII 实现文档对照；本文自写概述与合成示例 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

本卡对应防守条目 `B-DEEP-147`（TAXII 2.1 传输机制，`文档核对`），与 [STIX2.1数据模型.md](STIX2.1数据模型.md)（`B-DEEP-145`）配套；客户端配置与运维检测见 [TAXII客户端配置与检测映射.md](TAXII客户端配置与检测映射.md)（`B-DEEP-148`）；MISP 侧非 TAXII 的同步机制对照见 [MISP 情报运营检测映射](../../威胁狩猎/情报运营/检测映射.md)。本卡未复制 OASIS 规范全文，路径、参数名与状态码以官方规范与服务器 `OPTIONS`/响应为准。

## 适用系统与版本

- **TAXII 2.1 与 STIX 2.1 的分工**：TAXII 负责“如何通过 HTTPS 发现集合、查询/提交/分页 STIX 对象”，STIX 负责“对象 JSON 的数据模型与校验”。TAXII 响应载荷本身不是 STIX 对象，而是 TAXII 定义的 envelope（例如 `{"more": false, "objects": [ ... ]}`），其中 `objects` 才是 STIX 2.1 对象。
- **媒体类型与版本协商**：TAXII 2.1 使用 `application/taxii+json;version=2.1`，STIX 对象载荷使用 `application/stix+json;version=2.1`；客户端应在请求头显式发送 `Accept: application/taxii+json;version=2.1`，POST 时发送匹配的 `Content-Type`。Accept 不匹配或版本不支持时服务端返回 `406 Not Acceptable`。
- **与 TAXII 1.x 的差异（易混点）**：TAXII 1.x 有 Channel/Subscription/Feed 的推送概念；**TAXII 2.x 以 API Root → Collection 为核心组织，不定义协议级的 Channel/Subscription 推送**。2.1 的“订阅”由消费方客户端轮询 `objects/` 或 `manifest/` 并用 `added_after` 做增量实现；订阅状态、推送调度、去重属于客户端/平台层（如 OpenCTI connector、MISP feed 逻辑），不是 TAXII 2.1 的服务器义务。
- **服务端实现差异**：部分服务器只实现只读集合（`can_read: true, can_write: false`），或额外支持 TAXII 2.0 与 2.1 的 API Root 版本；同一域名下不同 API Root 可能对应不同版本或不同数据域（如共享社区/内部域）。写卡与接入时以 Discovery 返回的 `api_roots` 和集合详情为准。

## 权限与前提

- 只读接入：向 `<TAXII_BASE_URL>` 发 `GET`，携带 `Accept: application/taxii+json;version=2.1` 与认证头 `Authorization: Bearer <API_TOKEN>`（也可由服务端使用 Basic/自定义头，按服务方文档核对）。
- `POST` 写对象需要目标 Collection 的 `can_write: true`，并遵守服务端 `max_content_length`（从 API Root 信息获取）；本卡只演示离线/隔离测试，不向真实第三方情报社区提交数据。
- 占位符：`<TAXII_BASE_URL>`、`<API_ROOT_PATH>`、`<COLLECTION_ID>`、`<OBJECT_ID>`、`<API_TOKEN>`、`<STIX_BUNDLE_JSON>`、`<STATE_JSON>`、`<LOG_PATH>`、`<EVENT_ID>`、`<DOMAIN>`、`<TARGET_IP>`。示例域名与地址只用 `<DOMAIN>` 与文档网段 `192.0.2.0/24`、`203.0.113.0/24`。
- 安全边界：不要把令牌写进 URL 查询串或提交到仓库；示例日志中只记录认证“方式”和结果，不记录令牌。

## 资源模型与端点

### 1. Discovery（发现 API Root）

- 请求：`GET <TAXII_BASE_URL>/`（或服务方公布的发现路径），`Accept: application/taxii+json;version=2.1`。
- 响应字段：`title`、`description`、`default`（默认 API Root URL，字符串）、`api_roots`（API Root URL 数组）。`default` 应出现在 `api_roots` 中（按规范核对）。
- 用途：客户端启动或配置变更时先拉 Discovery，确认默认根与可用根，避免硬编码错误路径。

### 2. API Root 信息

- 请求：`GET <API_ROOT_URL>/`。
- 响应字段：`title`、`description`、`versions`（支持的媒体类型/版本字符串数组，如 `"application/taxii+json;version=2.1"`）、`max_content_length`（单次 POST 允许的最大字节数）。
- 用途：核对版本支持与写入上限；`max_content_length=0` 或未提供时的行为按服务方文档核对。

### 3. Collections（集合列表与详情）

- 列表：`GET <API_ROOT_URL>/collections/`，响应 `{"collections": [ ... ]}`；每项包含 `id`、`title`、`description`、`can_read`、`can_write`、`media_types`（该集合允许的 STIX 媒体类型）。
- 详情：`GET <API_ROOT_URL>/collections/<COLLECTION_ID>/`，响应单对象同结构。
- 语义：Collection 是一个可查询/可提交的数据集合；`can_read=false` 的集合不应出现在可读列表中，若显式访问返回 `403`（实现差异以服务端为准）。`media_types` 决定提交对象时应使用的 `Content-Type`（通常为 `application/stix+json;version=2.1`）。

### 4. Objects（对象与版本查询）

- 列表：`GET <API_ROOT_URL>/collections/<COLLECTION_ID>/objects/`，返回 `{"more": bool, "next": "<opaque-token>", "objects": [STIX ...]}`；有下一页时 `more: true` 且 `next` 为不透明字符串。
- 单对象：`GET .../objects/<OBJECT_ID>/`，返回该 STIX 对象最新版本；可通过 `match[version]` 获取首版/末版/全部版本。
- 常用查询参数（2.1）：
  - `added_after=<RFC3339 UTC>`：只返回在该时间之后加入集合的对象，增量轮询的关键；缺省为不限制。
  - `limit=<n>`：每页最多返回对象数；服务端可返回小于 limit 的页，客户端不能把“页小”当结束。
  - `next=<token>`：分页游标，必须与首次请求的其他过滤参数**原样一起**重发，不要自行构造或修改。
  - `match[id]=<STIX_ID>`、`match[type]=<STIX_TYPE>`、`match[version]=first|last|all|<时间>`、`match[spec_version]=<2.1>`、`match[alias]=<alias>`（别名参数在 2.1 引入，具体行为按规范/服务端核对）。多个 `match[version]` 可重复传递（按规范核对）。
- 版本语义：同一 STIX `id` 可以有多个版本（通过 `modified` 区分）；`match[version]=last` 取末版，`first` 取首版，`all` 或指定时间取对应版本；默认通常返回最新版本（以服务端文档核对）。去重应以 `(id, version/modified)` 为键，而不是只按 `id`。

### 5. Manifest（变更清单）

- 请求：`GET <API_ROOT_URL>/collections/<COLLECTION_ID>/manifest/`，查询参数与 `objects/` 共用 `added_after`、`limit`、`next`、`match[...]` 等。
- 响应：`{"more": bool, "next": "...", "objects": [{"id": "...", "date_added": "...", "version": "...", "media_type": "..."}]}`；条目是元数据而非完整 STIX 对象。
- 用途：轻量轮询，仅发现新增/更新的对象 id 与 version，再按需用 `objects/<id>/` 或 `match[id]` 拉取完整对象；比每轮全量拉 objects 节省带宽。

### 6. 写入、状态与 HTTP 状态

- 添加对象：`POST <API_ROOT_URL>/collections/<COLLECTION_ID>/objects/`，`Content-Type: application/stix+json;version=2.1`，请求体为 STIX bundle 或对象列表（按规范核对允许的 envelope）；需要 `can_write` 和适当认证。响应按规范为 `202 Accepted`（异步处理时带状态资源）或 `200`/`201`（具体以实现与规范条款核对）；状态资源路径与字段（如 `id`、`status`、`total_count`、`success_count`、`failures`）以 2.1 规范/实际服务端为准。
- 常见 HTTP 状态：

| 状态 | 含义 | 客户端处理方向 |
| --- | --- | --- |
| `200 OK` | 查询成功 | 解析 envelope，检查 `more`/`next` |
| `202 Accepted` | 提交已受理、异步处理 | 读取状态资源/回执，不视为全部对象已入库 |
| `400 Bad Request` | 查询参数非法（如时间格式、limit 越界） | 修正参数，记录响应体错误信息 |
| `401 Unauthorized` | 未认证或令牌失效 | 触发凭据刷新/告警，不盲目重试 |
| `403 Forbidden` | 已认证但无权限（集合不可读/不可写/标记限制） | 检查 `can_read`/`can_write` 与账号权限，停止重试 |
| `404 Not Found` | API Root、Collection 或 Object 不存在/隐藏 | 重新 Discovery 校正配置，避免反复重试 |
| `406 Not Acceptable` | `Accept` 媒体类型/版本不支持 | 改为 `application/taxii+json;version=2.1` |
| `413 Payload Too Large` | POST 体超过 `max_content_length` | 拆分 bundle 分批提交 |
| `415 Unsupported Media Type` | `Content-Type` 不被支持 | 对齐集合 `media_types` |
| `429 Too Many Requests` / `503` | 限流或服务暂不可用 | 读取 `Retry-After`（若存在）并指数退避 |

## 完整命令

以下命令均为只读查询或隔离环境示例，先设置占位变量（不要把真实令牌写入仓库或 shell 历史）：

```bash
TAXII_BASE='<TAXII_BASE_URL>'
API_ROOT='<API_ROOT_PATH>'
COLLECTION='<COLLECTION_ID>'
TOKEN='<API_TOKEN>'
ACCEPT='application/taxii+json;version=2.1'
```

1. Discovery 与 API Root 信息：

```bash
curl -sS -H "Accept: $ACCEPT" -H "Authorization: Bearer $TOKEN" "$TAXII_BASE/" | python -m json.tool
curl -sS -H "Accept: $ACCEPT" -H "Authorization: Bearer $TOKEN" "$TAXII_BASE/$API_ROOT/" | python -m json.tool
```

2. 集合列表与单个集合详情（`jq` 过滤仅列可读集合）：

```bash
curl -sS -H "Accept: $ACCEPT" -H "Authorization: Bearer $TOKEN" "$TAXII_BASE/$API_ROOT/collections/" \
  | python -m json.tool
curl -sS -H "Accept: $ACCEPT" -H "Authorization: Bearer $TOKEN" \
  "$TAXII_BASE/$API_ROOT/collections/$COLLECTION/" | python -m json.tool
```

3. 增量查询 Manifest 与 Objects（先看清单再拉对象）：

```bash
curl -sS -H "Accept: $ACCEPT" -H "Authorization: Bearer $TOKEN" \
  "$TAXII_BASE/$API_ROOT/collections/$COLLECTION/manifest/?added_after=2026-12-23T00:00:00Z&limit=50" \
  | python -m json.tool
curl -sS -H "Accept: $ACCEPT" -H "Authorization: Bearer $TOKEN" \
  "$TAXII_BASE/$API_ROOT/collections/$COLLECTION/objects/?added_after=2026-12-23T00:00:00Z&limit=50" \
  | python -m json.tool
```

4. 分页遍历并去重（Python 3 标准库，保存为 `<SCRIPT_DIR>/taxii_walk.py`；只读；`more`/`next` 原样回传，按 `(id, modified)` 去重）：

```python
#!/usr/bin/env python3
"""taxii_walk.py: 只读遍历 TAXII 2.1 Collection 的 Objects 分页并去重。
用法: python taxii_walk.py <API_ROOT_URL> <COLLECTION_ID> <ADDED_AFTER> <OUT_JSON>
环境变量 TAXII_TOKEN 提供 Bearer 令牌；不打印令牌。仅分页/去重示例，不含生产重试。
"""
import json, os, sys, urllib.parse, urllib.request

def get_json(url, token):
    req = urllib.request.Request(url, headers={
        "Accept": "application/taxii+json;version=2.1",
        "Authorization": f"Bearer {token}",
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))

def main(api_root, collection, added_after, out_path):
    token = os.environ.get("TAXII_TOKEN", "")
    if not token:
        print("missing TAXII_TOKEN", file=sys.stderr); return 2
    base = f"{api_root.rstrip('/')}/collections/{urllib.parse.quote(collection)}/objects/"
    params = {"added_after": added_after, "limit": "100"}
    seen, objects, pages = set(), [], 0
    next_token = None
    while True:
        q = dict(params)
        if next_token:
            q["next"] = next_token  # 不透明游标：与过滤参数一起原样回传
        url = base + "?" + urllib.parse.urlencode(q, safe=":+")
        data = get_json(url, token)
        pages += 1
        for obj in data.get("objects", []):
            # 同一 STIX id 可能有多个 modified 版本，按 (id, modified) 去重
            key = (obj.get("id"), obj.get("modified") or obj.get("created"))
            if key not in seen:
                seen.add(key); objects.append(obj)
        if not data.get("more"):
            break
        next_token = data.get("next")
        if not next_token:
            print("protocol_error: more=true without next", file=sys.stderr); return 3
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"pages": pages, "count": len(objects), "objects": objects}, f, ensure_ascii=False, indent=2)
    print(json.dumps({"pages": pages, "count": len(objects)}, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    if len(sys.argv) != 5:
        print("usage: taxii_walk.py <API_ROOT_URL> <COLLECTION_ID> <ADDED_AFTER> <OUT_JSON>", file=sys.stderr); sys.exit(2)
    sys.exit(main(*sys.argv[1:]))
```

运行示例：

```bash
TAXII_TOKEN='<API_TOKEN>' python taxii_walk.py "$TAXII_BASE/$API_ROOT" "$COLLECTION" "2026-12-23T00:00:00Z" '<OUT_STIX_JSON>'
```

5. 隔离环境写入示例（仅对自有测试 TAXII 服务器、`can_write=true` 的集合；`<STIX_BUNDLE_JSON>` 为合成 bundle）：

```bash
curl -sS -i -X POST \
  -H "Accept: $ACCEPT" \
  -H "Content-Type: application/stix+json;version=2.1" \
  -H "Authorization: Bearer $TOKEN" \
  --data-binary @"<STIX_BUNDLE_JSON>" \
  "$TAXII_BASE/$API_ROOT/collections/$COLLECTION/objects/"
```

## 预期输出或字段样例

Discovery 响应（合成）：

```json
{
  "title": "TAXII 2.1 Server",
  "description": "隔离测试用 TAXII 服务",
  "default": "https://<DOMAIN>/<API_ROOT_PATH>/",
  "api_roots": ["https://<DOMAIN>/<API_ROOT_PATH>/"]
}
```

Collection 详情（合成）：

```json
{
  "id": "c0000000-0000-4000-8000-000000000001",
  "title": "Synthetic Community Collection",
  "description": "仅含合成指标的集合",
  "can_read": true,
  "can_write": false,
  "media_types": ["application/stix+json;version=2.1"]
}
```

Objects 分页第一页（合成 envelope，`objects` 内为 STIX 2.1 对象）：

```json
{
  "more": true,
  "next": "opaque-token-page-2",
  "objects": [
    {
      "type": "indicator",
      "spec_version": "2.1",
      "id": "indicator--22222222-2222-4222-8222-222222222222",
      "created": "2026-12-20T00:00:00.000Z",
      "modified": "2026-12-20T00:00:00.000Z",
      "pattern": "[domain-name:value = '<DOMAIN>']",
      "pattern_type": "stix",
      "indicator_types": ["malicious-activity"],
      "valid_from": "2026-12-20T00:00:00.000Z"
    }
  ]
}
```

Manifest 响应（合成）：

```json
{
  "more": false,
  "next": "opaque-token-end",
  "objects": [
    {
      "id": "indicator--22222222-2222-4222-8222-222222222222",
      "date_added": "2026-12-23T08:15:00.000Z",
      "version": "2026-12-20T00:00:00.000Z",
      "media_type": "application/stix+json;version=2.1"
    }
  ]
}
```

脚本标准输出样例：`{"pages": 2, "count": 3}`，退出码 0。错误响应体（合成）通常包含 `title`/`description` 或实现自定义字段，如 `{"title":"Unauthorized","description":"Invalid token"}`，但字段并非所有实现统一，排障时保留原始响应正文与状态码。

## 失败或空结果判据

- **`401` 与 `403` 要分开看**：`401` 表示令牌缺失/过期/格式错误（检查认证头、时钟、令牌权限）；`403` 表示身份有效但无权访问该 API Root/Collection（检查 `can_read`/`can_write`、组织/共享组或 TLP 限制）。两者都不应作为普通网络抖动无限重试。
- **`404` 并不总代表“无数据”**：API Root 或 Collection 被改名、删除，或服务端对无权访问的集合返回 `404`（隐藏存在性）；应重新 Discovery 或核对配置，而不是当成空集合。
- **`406`**：检查是否漏了 `version=2.1` 或用了 2.0 媒体类型；部分服务端要求 `Accept` 精确匹配。
- **`more:true` 但 `next` 为空/缺失**：协议/实现异常。客户端应报错并保存最后成功游标，避免死循环重复拉取同一页。
- **`objects` 为空但 `more:false`**：表示在本次 `added_after`/`match[...]` 条件下没有对象，不等于上游无情报；核对 `added_after` 是否被误设为未来时间、时钟是否同步（UTC）、过滤条件是否过窄、账号是否被共享限制过滤。首次接入或长期为空时用不带 `added_after` 的最小查询交叉验证权限。
- **增量轮询漏数据**：常见原因包括客户端用本地时间而非 UTC、状态文件写入了“请求开始时间”而非响应中的 `date_added` 最大值、把 `limit` 截断当成结束、分页时丢弃 `next` 或改动过滤参数、把同 `id` 的新版本当重复直接丢弃。用 Manifest 与 Objects 双查或小时间窗回看（lookback）可发现。
- **写入未见对象**：`can_write=false` 的集合可能返回 `403`/`405`；`413` 需拆 bundle；异步 `202` 需要查状态资源，不能因为立即查 Objects 看不到就重复提交（重复提交依赖对象 `id` 幂等，但不同对象 `id` 会重复入库）。
- **JSON 解析失败**：响应可能是 HTML 错误页（代理/WAF/登录页）而非 TAXII JSON；先看 `curl -i` 状态码与 `Content-Type`，不要在解析失败时静默当作空结果。

## 对应事件与日志字段

- **TAXII 协议字段（可检索）**：Discovery `default`、`api_roots[]`；API Root `versions[]`、`max_content_length`；Collection `id`、`title`、`can_read`、`can_write`、`media_types[]`；Objects/Manifest `more`、`next`、`objects[]`；Manifest 条目 `id`、`date_added`、`version`、`media_type`；STIX 对象 `id`、`type`、`spec_version`、`created`、`modified`、`revoked`、`object_marking_refs`。
- **HTTP 访问/代理日志**（`<LOG_PATH>`、`<EVENT_ID>` 写卡时核对）：`timestamp`、`remote_addr`、`request_method`（`GET`/`POST`）、`uri`（包含 `collections/<COLLECTION_ID>/objects/`、`manifest/`、`added_after`、`next` 等查询参数）、`status`、`response_bytes`、`request_time`、`user_agent`、`request_id`（若服务端/代理生成）。注意 URL 查询串与日志中不得出现明文 Bearer 令牌，也不要把完整拦截体写进共享日志。
- **客户端/Connector 日志**：`ts`、`collector_id`、`api_root`、`collection_id`、`http_status`、`added_after`、`page`、`objects_seen`、`objects_new`、`objects_duplicate`、`next_token_present`、`error_class`、`retry_after_s`；具体字段与告警方向见 [TAXII客户端配置与检测映射.md](TAXII客户端配置与检测映射.md)。
- **可观测异常方向**：同一令牌在短时间内从异常地理位置/ASN 调大量 Objects 并翻页（批量爬取）；对集合的 `403`/`404` 高频探测；`POST` 写入激增或提交后被撤回（`revoked`）；同一 `id` 的版本频繁变更（对象被反复覆盖）；轮询间隔内请求数异常高（分页死循环/重复拉取）。

## 误报与调优

- **轮询间隔与时间窗**：对小集合可每 5–15 分钟增量拉取；对高流量社区用 Manifest 轮询 + 按需 Objects 拉取。`added_after` 使用上次成功响应的最大 `date_added` 减一个安全回看窗（如 5–15 分钟），避免服务器写入延迟与时钟偏差漏数据；去重吸收回看带来的重复。
- **分页大小**：`limit` 过小增加请求数，过大增加单页延迟与内存；从 50–500 起调，以服务端实际最大值为准。收到较少页但 `more:true` 属正常，继续用 `next`。
- **版本与撤回**：不要只保留最新版本而忽略 `revoked:true` 的撤回对象；消费端应显式处理撤回、`valid_until` 过期与 `object_marking_refs` 变更，否则旧指标长期留在检测规则里。
- **认证与最小权限**：为每个采集器使用独立只读令牌；限制来源 IP/出口代理；令牌轮换、失败计数与脱敏告警纳入监控，不把令牌打进命令回显或日志。
- **与 MISP 同步的边界**：MISP 的 Feed/Server 同步是产品自定义协议与过滤逻辑（见 [MISP 检测映射](../../威胁狩猎/情报运营/检测映射.md)），与 TAXII 2.1 的 API Root/Collection 模型不是同一套接口；同一组织可能同时使用两者，接入时应分别建模状态与告警，不要假设 MISP 的 `authkey` 或字段语义可直接套到 TAXII。

## 来源与许可

- OASIS TAXII Version 2.1 规范（OASIS CTI Technical Committee）：<https://docs.oasis-open.org/cti/taxii/v2.1/>，CS01 文档入口 <https://docs.oasis-open.org/cti/taxii/v2.1/cs01/taxii-v2.1-cs01.html>（OS 版与勘误以该目录核对）；Discovery、API Root、Collections、Objects、Manifest、状态码与分页参数以规范与官方示例核对；OASIS 标准文档公开，遵循 OASIS IPR Policy；本文仅作中文自写概述与合成示例；取得 2026-12-24。
- OASIS `cti-taxii-client`（Python `taxii2-client` 项目）：<https://github.com/oasis-open/cti-taxii-client>（许可证按仓库 LICENSE 核对，BSD-3-Clause 常见），本文未复制其代码；取得 2026-12-24。
- 服务端实现对照（仅链接参考，未在本文运行）：OpenCTI TAXII connector 文档 <https://docs.opencti.io/>、MISP TAXII 相关实现文档 <https://www.misp-project.org/>；具体支持范围以各版本文档核对。
- 库内材料：[STIX2.1数据模型.md](STIX2.1数据模型.md)、[TAXII客户端配置与检测映射.md](TAXII客户端配置与检测映射.md)、[MISP 情报运营检测映射](../../威胁狩猎/情报运营/检测映射.md)（项目自写 MIT；MISP 2.5.56 静态归档 AGPL-3.0）；取得 2026-12-24。
- 本卡中文正文、Python 分页脚本与合成响应为项目自写，许可 MIT；取得 2026-12-24。

证据状态：文档核对（端点、字段、状态码与分页语义对照 OASIS TAXII 2.1 规范与实现文档静态核对；未连接真实 TAXII 服务器，未在隔离靶场运行采集或写入）。
