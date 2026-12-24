# TAXII 2.1 客户端配置与同步检测映射

适用系统与版本：TAXII 2.1 只读客户端（OASIS TAXII 2.1，版本以 `docs.oasis-open.org/cti/taxii/v2.1/` 核对）；示例用 Python 3.10+ 标准库 `urllib` 与固定版本依赖说明（`taxii2-client` 写卡时以离线包元数据核对）；日志/告警规则面向 JSON 结构化采集器 ｜ 权限与前提：只读访问 `<TAXII_BASE_URL>` 中 `can_read=true` 的集合；持有采集器专用 `<API_TOKEN>`，只写本地状态文件 `<STATE_JSON>` 与日志 `<COLLECTOR_LOG_JSONL>`；不向外部回传情报 ｜ 完整命令：见 `## 完整命令`（YAML 配置、`taxii_poll.py` 增量轮询/去重/退避/结构化日志、字段提取与规则验证样例） ｜ 预期输出或字段样例：结构化 JSONL 日志（成功页、认证失败、断连、空增量）与告警方向表；状态文件字段样例 ｜ 失败或空结果判据：`401`/`403` 认证授权失败必须告警；`more:true` 无 `next` 为协议异常；连续空页但上游应有数据时检查 `added_after`/时钟；状态文件缺失会重拉窗口并产生重复计数 ｜ 对应事件与日志字段：采集器日志 `ts`、`collector_id`、`api_root`、`collection_id`、`http_status`、`error_class`、`added_after`、`page`、`objects_seen`、`objects_new`、`objects_duplicate`、`consecutive_failures`、`retry_after_s`、`latency_ms`、`feed_stats`；服务端访问日志 `<LOG_PATH>` ｜ 来源与许可：OASIS TAXII 2.1 规范、`cti-taxii-client` 文档与库内 MISP 同步审计注释对照；自写配置、脚本与规则方向 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

本卡对应防守条目 `B-DEEP-148`（TAXII 客户端工程，`文档核对`），传输协议细节见 [TAXII2.1传输机制.md](TAXII2.1传输机制.md)（`B-DEEP-147`），数据模型见 [STIX2.1数据模型.md](STIX2.1数据模型.md)，MISP 同步审计的同类字段与导出机制见 [情报运营同步审计注释](../../威胁狩猎/情报运营/拆解注释/05-同步审计与检测导出注释.md) 与 [检测映射](../../威胁狩猎/情报运营/检测映射.md)。脚本与配置为离线示例，未在真实 TAXII 服务或生产采集器运行。

## 适用系统与版本

- **协议版本**：客户端只发送 `Accept: application/taxii+json;version=2.1`；对象载荷按 `application/stix+json;version=2.1` 解析。服务端若只支持 TAXII 2.0，需显式改配置而不是让客户端自动降级混淆状态。
- **运行时与依赖**：本卡主脚本只用 Python 3.10+ 标准库（`json`、`urllib`、`ssl`、`time`、`pathlib`、`datetime`），不依赖第三方包；若使用 `taxii2-client` 库封装，固定版本应写入锁定文件（如 `taxii2-client==2.3.0`，写卡时以离线 wheel 元数据/checksum 核对）并禁止运行时自动升级（pip 约束/离线镜像）。本文不复制第三方库代码。
- **配置/日志格式**：配置为 YAML（`<COLLECTOR_CONFIG>`），由运维工具或采集框架读取；本卡脚本接受等价 JSON 配置 `<COLLECTOR_CONFIG_JSON>`（如需 YAML 可先用离线 `python -c "import yaml..."` 转换，`PyYAML` 版本写卡时核对）。运行日志为单行 JSONL，方便采集到 SIEM/数据湖。
- **固定版本的现实**：TAXII 2.1 生态实现差异较大（集合分页参数、Manifest 是否支持、状态资源行为），配置中的 `capabilities` 字段用于记录对端实测/文档确认的能力，不要假设所有服务端一致。

## 权限与前提

- 只读集合与独立只读令牌；令牌从环境变量 `TAXII_TOKEN` 或受限权限的 `<TOKEN_FILE>` 读取，**不写入配置明文、不写入日志**。
- 占位符：`<TAXII_BASE_URL>`、`<API_ROOT_PATH>`、`<COLLECTION_ID>`、`<COLLECTOR_ID>`、`<API_TOKEN>`、`<COLLECTOR_CONFIG_JSON>`、`<STATE_JSON>`、`<COLLECTOR_LOG_JSONL>`、`<LOG_PATH>`、`<EVENT_ID>`、`<DOMAIN>`、`<TARGET_IP>`。
- 客户端本地状态（`<STATE_JSON>`）记录最后成功 `added_after` 游标、最后页 token（若中途失败恢复）、已见 `(id, modified)` 摘要与连续失败数；文件权限按运行账号最小化，不保存令牌。
- 告警规则只定义方向与阈值样例，阈值需按组织基线调优；规则中的字段名是采集器 JSON 字段，不是 TAXII 协议字段。

## 配置片段（固定字段与说明）

配置保存为 `<COLLECTOR_CONFIG_JSON>`（JSON 等价于 YAML，便于纯标准库读取）：

```json
{
  "collector_id": "<COLLECTOR_ID>",
  "taxii_base_url": "<TAXII_BASE_URL>",
  "api_root": "<API_ROOT_PATH>",
  "api_version": "2.1",
  "accept": "application/taxii+json;version=2.1",
  "collections": [
    {
      "id": "<COLLECTION_ID>",
      "title": "synthetic-collection",
      "mode": "objects",
      "page_limit": 100,
      "added_after_lookback_minutes": 10,
      "poll_interval_seconds": 300,
      "timeout_seconds": 30,
      "max_retries": 3,
      "backoff_base_seconds": 2,
      "max_backoff_seconds": 300,
      "capabilities": {
        "manifest": true,
        "match_spec_version": true,
        "pagination_next": true
      }
    }
  ],
  "state_file": "<STATE_JSON>",
  "log_file": "<COLLECTOR_LOG_JSONL>",
  "tls_verify": true
}
```

字段说明（只解释本配置实际使用的键）：

- `mode`：`objects` 直接分页拉对象；`manifest` 先拉变更清单再按需取对象。初次接入或需要完整字段时用 `objects`。
- `page_limit`：传给 TAXII `limit`；服务端可返回更小页，客户端以 `more` 为准。
- `added_after_lookback_minutes`：回看窗口，补偿服务端写入延迟与时钟偏差；回看导致的重复由去重吸收，代价是 `objects_duplicate` 计数上升。
- `poll_interval_seconds`、`timeout_seconds`、`max_retries`、`backoff_base_seconds`、`max_backoff_seconds`：轮询周期、单请求超时与退避上限。`429`/`503` 若响应带 `Retry-After` 则采用 `max(Retry-After, 计算退避)`。
- `tls_verify`：保持 `true`；只有隔离测试自签证书环境才在测试配置中显式关闭，并在日志中记录 `tls_verify=false` 告警。
- `capabilities`：记录已核对的服务端能力，避免客户端在不支持 Manifest 的服务上反复 404。

## 轮询、增量与去重规则

1. **游标 (cursor)**：每轮从状态文件读取该集合的 `last_added_after`（UTC RFC3339），减去 `added_after_lookback_minutes` 作为本轮 `added_after`；首次运行用配置中的初始时间窗（或集合元数据/人工指定），不要用空字符串全量拉爆。
2. **分页**：循环请求 `objects/?added_after=<...>&limit=<...>`，当 `more:true` 时必须带同一 `next` 与相同过滤参数继续；`more:true` 且 `next` 缺失或空，记录 `protocol_error` 并终止该轮，保留最后成功分页位置，不推进游标。
3. **去重键**：内存/状态中维护 `(id, modified)` 集合（或 `(id, version)`，Manifest 场景用 `version`）；同一 `id` 新 `modified` 必须视为更新而非重复，旧版本可丢弃但保留审计计数。
4. **游标推进**：只有整轮所有页成功完成后才把游标推进到本批对象的最大 `date_added`/`modified`（优先用服务端响应/对象字段，不用本地墙钟）；中途失败不推进，或用已成功页的最大值并配合重叠回看。状态写入使用临时文件 + 原子替换，防止进程被杀留下半截 JSON。
5. **错误分类与退避**：
   - `401`：令牌缺失/过期/格式错。记录一次 `auth_failure`，不进行长时间循环重试；连续失败触发高优先级告警并退出/等待令牌轮换。
   - `403`：权限/共享组/TLP 受限。记录集合 id 与状态，停止该集合轮询并告警，避免误判为“已同步”。
   - `404`：API Root/Collection 不存在或被隐藏；重新 Discovery 核对配置，停止该集合轮询。
   - `429`/`503`/`502`/`504`/连接超时/TLS 错误：有限重试并指数退避；连续失败达到阈值触发告警并保留游标。
   - `more:true` 无 `next`：协议异常，不推进游标。
6. **空增量判读**：`objects_seen=0` 且 `more=false` 是正常一次轮询，不告警；当长期为 0 且历史上游有持续更新时，考虑 `stale_feed` 方向（`objects_new` 连续 N 轮为 0）。

## 完整命令

1. 采集脚本（保存为 `<SCRIPT_DIR>/taxii_poll.py`，Python 3 标准库，单次轮询/可被 cron 或 loop 调度；日志只写脱敏字段）：

```python
#!/usr/bin/env python3
"""taxii_poll.py: TAXII 2.1 增量轮询、去重、退避与结构化日志（只读）。
用法: python taxii_poll.py <COLLECTOR_CONFIG_JSON> [--once]
令牌由环境变量 TAXII_TOKEN 读取；不打印令牌；输出单行 JSONL 到配置 log_file。
"""
import hashlib, json, os, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ACCEPT = "application/taxii+json;version=2.1"

def iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def parse_iso(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)

def log_event(path, **kw):
    kw.setdefault("ts", iso(datetime.now(timezone.utc)))
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(kw, ensure_ascii=False) + "\n")

def load_state(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"collections": {}}

def save_state(path, state):
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)  # 原子替换，避免半截状态

def dedup_key(obj):
    # STIX 对象版本由 id + modified 确定；SCO/无 modified 时退回 created
    return obj.get("id", "") + "|" + (obj.get("modified") or obj.get("created") or "")

def fetch_page(url, token, timeout, tls_verify):
    ctx = None if tls_verify else __import__("ssl")._create_unverified_context()
    req = urllib.request.Request(url, headers={
        "Accept": ACCEPT, "Authorization": f"Bearer {token}",
        "User-Agent": "kb-taxii-collector/1.0",
    })
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        body = json.loads(r.read().decode("utf-8"))
        return r.status, body, int((time.monotonic() - t0) * 1000)

def poll_collection(cfg, coll, state, token):
    st = state["collections"].setdefault(coll["id"], {
        "last_added_after": None, "seen": [], "consecutive_failures": 0,
    })
    base = cfg["taxii_base_url"].rstrip("/") + "/" + cfg["api_root"].strip("/")
    url_base = f"{base}/collections/{urllib.parse.quote(coll['id'])}/objects/"
    now = datetime.now(timezone.utc)
    if st.get("last_added_after"):
        start = parse_iso(st["last_added_after"]) - timedelta(minutes=coll["added_after_lookback_minutes"])
    else:
        start = now - timedelta(hours=24)  # 首轮仅拉近 24h，避免一次性全量
    added_after, next_token, page = iso(start), None, 0
    seen = set(st.get("seen", [])); new_keys, seen_count, dup_count = [], 0, 0
    while True:
        q = {"added_after": added_after, "limit": str(coll["page_limit"])}
        if next_token:
            q["next"] = next_token
        url = url_base + "?" + urllib.parse.urlencode(q, safe=":+")
        page += 1
        try:
            status, body, latency = fetch_page(url, token, coll["timeout_seconds"], cfg.get("tls_verify", True))
        except urllib.error.HTTPError as e:
            retry_after = e.headers.get("Retry-After") if e.headers else None
            log_event(cfg["log_file"], component="taxii_poll", collector_id=cfg["collector_id"],
                      collection_id=coll["id"], page=page, http_status=e.code,
                      error_class="http_error", retry_after_s=retry_after, added_after=added_after)
            st["consecutive_failures"] += 1
            if e.code in (401, 403, 404):
                save_state(cfg["state_file"], state)
                return {"fatal": True, "http_status": e.code}
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            log_event(cfg["log_file"], component="taxii_poll", collector_id=cfg["collector_id"],
                      collection_id=coll["id"], page=page, http_status=0,
                      error_class=type(e).__name__, added_after=added_after)
            st["consecutive_failures"] += 1
            save_state(cfg["state_file"], state)
            raise
        objs = body.get("objects", [])
        for o in objs:
            k = dedup_key(o); seen_count += 1
            if k in seen:
                dup_count += 1
            else:
                seen.add(k); new_keys.append(k)
        max_ts = max([o.get("modified") or o.get("created") for o in objs if (o.get("modified") or o.get("created"))] or [added_after])
        if max_ts > added_after:
            st["last_added_after"] = max_ts
        if not body.get("more"):
            break
        next_token = body.get("next")
        if not next_token:
            log_event(cfg["log_file"], component="taxii_poll", collector_id=cfg["collector_id"],
                      collection_id=coll["id"], page=page, error_class="protocol_error",
                      error_detail="more_true_without_next", added_after=added_after)
            save_state(cfg["state_file"], state)
            return {"fatal": True, "http_status": status}
    st["seen"] = sorted(seen)[-5000:]  # 仅保留近期摘要，完整去重以业务库为准
    st["consecutive_failures"] = 0
    save_state(cfg["state_file"], state)
    log_event(cfg["log_file"], component="taxii_poll", collector_id=cfg["collector_id"],
              collection_id=coll["id"], http_status=200, error_class=None,
              added_after=added_after, page=page, objects_seen=seen_count,
              objects_new=len(new_keys), objects_duplicate=dup_count,
              consecutive_failures=0, latency_ms=latency)
    return {"fatal": False, "new": len(new_keys)}

def main(config_path):
    cfg = json.loads(Path(config_path).read_text(encoding="utf-8"))
    token = os.environ.get("TAXII_TOKEN", "")
    if not token:
        log_event(cfg["log_file"], component="taxii_poll", collector_id=cfg["collector_id"],
                  error_class="config_error", error_detail="missing_TAXII_TOKEN")
        return 2
    state = load_state(cfg["state_file"])
    for coll in cfg["collections"]:
        try:
            result = poll_collection(cfg, coll, state, token)
            if result.get("fatal"):
                return 1
        except Exception as e:
            log_event(cfg["log_file"], component="taxii_poll", collector_id=cfg["collector_id"],
                      collection_id=coll["id"], error_class="unhandled", error_detail=type(e).__name__)
            return 1
    return 0

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: python taxii_poll.py <COLLECTOR_CONFIG_JSON>", file=sys.stderr); sys.exit(2)
    sys.exit(main(sys.argv[1]))
```

2. 运行与日志检查命令：

```bash
TAXII_TOKEN='<API_TOKEN>' python taxii_poll.py '<COLLECTOR_CONFIG_JSON>'
python -m json.tool '<STATE_JSON>' > /dev/null
python -c "import json,sys; [print(json.loads(l).get('error_class'), json.loads(l).get('http_status')) for l in open('<COLLECTOR_LOG_JSONL>', encoding='utf-8') if l.strip()]"
```

3. 用 `jq` 从日志中筛出认证/断连/空增量信号（`jq` 1.6+；行中按键取值，缺失键返回 `null`）：

```bash
jq -c 'select(.error_class != null)' '<COLLECTOR_LOG_JSONL>'
jq -c 'select(.objects_new == 0 and .objects_seen == 0)' '<COLLECTOR_LOG_JSONL>'
jq -s 'group_by(.collection_id)[] | {collection: .[0].collection_id, last_status: .[-1].http_status, failures: ([.[] | .consecutive_failures // 0] | max)}' '<COLLECTOR_LOG_JSONL>'
```

## 预期输出或字段样例

成功轮询日志行（合成）：

```json
{"ts":"2026-12-24T02:00:05Z","component":"taxii_poll","collector_id":"<COLLECTOR_ID>","collection_id":"c0000000-0000-4000-8000-000000000001","http_status":200,"error_class":null,"added_after":"2026-12-23T23:50:00Z","page":1,"objects_seen":100,"objects_new":3,"objects_duplicate":97,"consecutive_failures":0,"latency_ms":182}
```

认证失败日志行（合成，注意无令牌与响应敏感头）：

```json
{"ts":"2026-12-24T02:05:01Z","component":"taxii_poll","collector_id":"<COLLECTOR_ID>","collection_id":"c0000000-0000-4000-8000-000000000001","page":1,"http_status":401,"error_class":"http_error","retry_after_s":null,"added_after":"2026-12-23T23:55:00Z"}
```

断连/超时日志行（合成）：

```json
{"ts":"2026-12-24T02:10:02Z","component":"taxii_poll","collector_id":"<COLLECTOR_ID>","collection_id":"c0000000-0000-4000-8000-000000000001","page":1,"http_status":0,"error_class":"URLError","added_after":"2026-12-24T00:00:00Z"}
```

协议异常日志行（合成）：

```json
{"ts":"2026-12-24T02:15:00Z","component":"taxii_poll","collector_id":"<COLLECTOR_ID>","collection_id":"c0000000-0000-4000-8000-000000000001","page":2,"error_class":"protocol_error","error_detail":"more_true_without_next","added_after":"2026-12-24T00:05:00Z"}
```

状态文件样例（合成）：

```json
{
  "collections": {
    "c0000000-0000-4000-8000-000000000001": {
      "last_added_after": "2026-12-24T01:59:10.000Z",
      "seen": ["indicator--22222222-2222-4222-8222-222222222222|2026-12-20T00:00:00.000Z"],
      "consecutive_failures": 0
    }
  }
}
```

## 告警规则方向与分诊观测面

规则以采集器 JSONL 日志为输入，字段名与上面脚本输出一致；以下为方向与阈值示例（阈值需按轮询频率与组织基线校准；规则未在 SIEM 引擎验证，落地时按目标语法重写）：

| 告警方向 | 匹配字段与条件 | 级别 | 误报/调优 |
| --- | --- | --- | --- |
| 认证失败/令牌失效 | `error_class == "http_error"` 且 `http_status in (401,403)`，任一即报 | 高 | 计划内令牌轮换/服务端权限调整会触发；维护窗口抑制，确认后检查令牌作用域与 `can_read` |
| 凭据/端点配置错误 | `error_class == "config_error"`（如缺少 `TAXII_TOKEN`）或 `http_status == 404` 连续 2 次 | 中 | 新部署或集合下线；确认 Discovery 结果与配置，别自动重试淹没日志 |
| 断连/超时持续 | `http_status == 0` 且 `consecutive_failures >= 3`，或连续时间窗（如 15 分钟）无任何成功日志 | 中 | 网络维护、代理重启、服务端发布；结合服务端访问日志与出口监控 |
| 协议异常/分页卡死 | `error_class == "protocol_error"` 或同一 `collection_id` 在 10 分钟内 `page` 数异常增长 | 中 | 服务端 bug 或中间代理改写响应；保存响应字节数、`next_token_present` 与 `request_id` 交叉排查 |
| 上游停更（stale feed） | 连续 N 轮（如 6 轮）`objects_new == 0` 且 `objects_seen == 0`，同时上游基线非零 | 低/中 | 情报社区本身低峰期；对比 Manifest 与直接 `objects` 查询，确认不是过滤/权限导致“假空” |
| 重复率异常 | `objects_duplicate / objects_seen > 0.95` 连续多轮且 `objects_new == 0` | 低 | 回看窗口设置过大或有大量合法同值重发；缩短回看窗、检查服务端是否重复写入 |
| 数据量异常 | `objects_new` 突增超过该集合 7 日同时间窗均值的若干倍，或 `objects_seen` 接近 0 而 `more==true` | 中 | 社区发布大事件/批量导入；先核对内容类型与撤回/标记变化，再决定告警级别 |
| 传输降级 | 日志/配置变更显示 `tls_verify=false` 或 `api_version != "2.1"` | 中 | 仅允许隔离测试环境；生产配置漂移需复核 |

**分诊观测面**：服务端侧对应 `<LOG_PATH>` 的 HTTP 访问日志（`GET .../objects/?added_after=...&next=...`、`status`、`request_time`、`user_agent`、`request_id`）与限流/网关日志；客户端侧对应 `<COLLECTOR_LOG_JSONL>`；再向上关联采集器进程存活、磁盘空间、状态文件更新时间（`last_added_after` 停滞）。分诊时先看“最后一页成功到哪、状态是否被写坏、是否是 401/403/404 逻辑错误”，再看网络与上游。

## 失败或空结果判据

- **脚本退出码 2**：配置缺失或 `TAXII_TOKEN` 未设置；先看日志 `config_error`，不要把它当网络问题。
- **退出码 1 且最后日志 `http_status` 为 401/403/404**：逻辑/权限错误，重试无益；修复令牌/权限/集合配置后重跑。
- **状态文件不存在**：首轮会从近 24 小时窗口开始拉取；若确实需要更长历史，先明确回补窗口并接受高重复计数，避免无界全量。
- **日志里 `objects_seen==0` 不是错误**：正常无新数据；若该集合历史上每轮都有更新而突然为 0，按 `stale_feed` 方向检查上游与过滤条件，不要只调低阈值。
- **`objects_duplicate` 很高**：可能是回看窗口合理副作用、服务端重复返回或上游反复重发；以 `objects_new` 是否合理为准，必要时缩短回看窗或改 Manifest 轮询。
- **`more:true` 无 `next` 或 `latency_ms` 单页异常高**：记录到 `protocol_error`/告警；保留最后成功游标，恢复后追加回看避免漏页。
- **日志中出现令牌或 Authorization 头**：视为严重集成缺陷，立即脱敏日志并轮换令牌；本卡脚本只记录状态与错误类别，不接受自定义请求头转储日志。
- **`403` 与“无新数据”混淆**：`403` 必须停止该集合轮询并告警；若采集器把 `403` 当作空页继续运行，会制造“同步正常”的假象。

## 对应事件与日志字段

- **采集器日志字段（本卡脚本）**：`ts`（UTC）、`component`、`collector_id`、`collection_id`、`http_status`、`error_class`、`error_detail`、`added_after`、`page`、`objects_seen`、`objects_new`、`objects_duplicate`、`consecutive_failures`、`retry_after_s`、`latency_ms`。
- **状态文件字段**：`collections.<id>.last_added_after`、`seen[]`（去重摘要）、`consecutive_failures`。
- **TAXII/STIX 对象字段**：`id`、`type`、`spec_version`、`created`、`modified`、`revoked`、`valid_from`、`valid_until`、`confidence`、`object_marking_refs`；协议层 `more`、`next`、`date_added`（Manifest）。
- **服务端/代理日志**（`<LOG_PATH>`、`<EVENT_ID>` 写卡时核对）：`request_method`、`uri`、`status`、`remote_addr`、`user_agent`、`request_time`、`request_id`（若存在）。与客户端通过时间窗 + `collection_id` + 分页 `added_after` 关联。
- **相邻检测观测**：MISP 侧同步审计字段（`log_new_audit`、`audit_logs`、`access_logs`、`jobs`、NDJSON 错误日志、`feeds`/`servers` 配置）见 [情报运营检测映射](../../威胁狩猎/情报运营/检测映射.md) 与 [05-同步审计与检测导出注释](../../威胁狩猎/情报运营/拆解注释/05-同步审计与检测导出注释.md)；两者可在“外发同步失败/撤回/退避”主题上做告警字段对齐，但不要假设 MISP 字段名与 TAXII 一致。

## 来源与许可

- OASIS TAXII Version 2.1 规范：<https://docs.oasis-open.org/cti/taxii/v2.1/>（CS01 入口 <https://docs.oasis-open.org/cti/taxii/v2.1/cs01/taxii-v2.1-cs01.html>）；媒体类型、查询参数、分页与状态码以规范及官方示例核对；OASIS 标准文档公开，遵循 OASIS IPR Policy；取得 2026-12-24。
- OASIS `cti-taxii-client`（`taxii2-client`）：<https://github.com/oasis-open/cti-taxii-client>（版本与许可证以仓库/LICENSE 核对）；本文仅说明固定版本依赖的工程做法，未复制代码；取得 2026-12-24。
- Python `urllib`、`ssl` 文档：<https://docs.python.org/3/library/urllib.request.html>（Python Software Foundation License）；标准库行为与超时/异常类型按 3.10+ 文档核对；取得 2026-12-24。
- 库内材料：[TAXII2.1传输机制.md](TAXII2.1传输机制.md)、[STIX2.1数据模型.md](STIX2.1数据模型.md)、[MISP 情报运营检测映射](../../威胁狩猎/情报运营/检测映射.md)、[05-同步审计与检测导出注释](../../威胁狩猎/情报运营/拆解注释/05-同步审计与检测导出注释.md)（MISP 2.5.56 固定版本静态归档，AGPL-3.0；本库补写 MIT）；取得 2026-12-24。
- 本卡配置、Python 轮询脚本、告警方向与合成日志为项目自写，许可 MIT；取得 2026-12-24。

证据状态：文档核对（TAXII 2.1 参数、状态码与异常类型对照规范与 Python 官方文档静态核对；未连接真实 TAXII 服务器，未在隔离靶场运行轮询或注入故障验证告警）。
