# NoSQL 注入检测

适用系统与版本：MongoDB（4.4/5.0/6.0/7.0+ 及兼容文档数据库接口）与常见后端框架（Node.js Express + Mongoose/mongodb 驱动、Python Flask/Django/PyMongo、Java Spring Data MongoDB）产生的 Web 访问/请求体日志、应用错误日志、慢查询/`system.profile` 记录与 MongoDB 审计日志；离线 Python 3.10+、Sigma 规则 ｜ 权限与前提：只读访问 Web 应用日志与数据库慢查询/审计/性能诊断日志（读取 `system.profile` 需要相应 MongoDB 角色权限）；已知业务正常 API 参数 Schema（哪些参数应只允许字符串/数字、哪些管理后台接口允许传 `$in` 等过滤操作符）；不默认在生产库开启全量 profiler（会记录全库查询，影响性能并可能落盘敏感字段值）｜ 完整命令：见下文「完整命令」（Python 离线扫描 JSON 请求体与 query 键类型/操作符特征脚本、错误日志与慢查询检索命令、Sigma 规则与 MongoDB 侧只读核对）｜ 预期输出或字段样例：参数值出现 `{"$ne":null}`/`{"$gt":""}` 对象键、`query` 中 `username[$ne]=x` 方括号操作符、重复参数名形成数组、Mongo 错误子串（`unknown operator`、`Cast to ... failed`、`$where`）或 `COLLSCAN` 伴随 `docsExamined` 远超 `nreturned`（见下文合成样例）｜ 失败或空结果判据：访问日志默认不记请求体或只记 `Content-Length` 导致 JSON body 特征不可见；WAF 只看原始编码文本漏掉 URL 编码/双重编码的 `%24ne`（`$ne`）；数据库审计只看到应用服务账号，无法直接归因到终端用户（需按时间与 trace_id/请求形状关联）；业务本身合法使用过滤 DSL 造成大量 `$in` 误报 ｜ 对应事件与日志字段：`method`、`route`/`uri`、`query`（原始查询串）/`request.query.keys`、请求 JSON 键路径（`json_keys` 或解析后的键列表，脱敏参数值后仍保留键名与类型信息）、`content_type`、`status`（400/422/500）、`duration_ms`、`error_signature`/`error.message`（截断脱敏后的异常类名与操作符名）；MongoDB 侧 `ns`、`op`、`command`、`filter`、`keysExamined`、`docsExamined`、`nreturned`、`millis`、`planSummary`、`appName`、`client`；审计字段 `atype`、`param`、`result`；无固定 Windows `<EVENT_ID>`，日志路径 `<LOG_PATH>`、规则路径 `<RULE_PATH>` ｜ 来源与许可：OWASP WSTG（NoSQL Injection 测试章节 WSTG-INPV-005 思路）与 OWASP Cheat Sheets（Injection Prevention / Query Parameterization）、MongoDB 官方文档（Profiling、Audit Events、Query Operators），取得时间 2026-12-24；OWASP CC BY-SA 4.0，MongoDB 文档按 MongoDB 文档许可，项目补写 MIT ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-AUDIT-07`。NoSQL 查询与注入机制材料见 [../NoSQL查询/README.md](../NoSQL查询/README.md)，参数化与注入对照思路见 [../SQL注入与参数绑定/README.md](../SQL注入与参数绑定/README.md)，WAF 规则工程配合见 [ModSecurity与CRS.md](../../检测响应/检测工程与证据/规则工程/ModSecurity与CRS.md)。

## 适用系统与版本

- 适用后端直接接收 MongoDB 查询条件（`filter`/`find` 条件/聚合 `pipeline`）而未做严格类型与字段 Schema 校验的 Web/API 应用。NoSQL 注入与 SQL 注入的本质区别：**SQL 注入主要是字符串拼进查询语法改变 AST；NoSQL 注入主要是「类型混淆」——把原本应是字符串/标量的参数变成对象（内嵌操作符键 `$ne`/`$gt`）或数组，或把键名变成 `$where`/`$regex` 触发服务端执行表达式或全表扫描**。
- 主要入口形态（对应不同的日志可见字段）：
  1. **JSON 请求体操作符注入**：`Content-Type: application/json`，攻击者把 `{"username":"admin","password":"xxx"}` 改成 `{"username":"admin","password":{"$ne":null}}` 或 `{"$or":[{"username":"admin"},{"username":"root"}],"password":{"$gt":""}}`。若后端 `db.users.find_one(body)` 直接拿整个 JSON 对象当查询条件，危害最大；若后端写了 `find_one({"username": body["username"], "password": body["password"]})` 但不对值类型做 `isinstance(..., str)` 检查，`body["password"]` 仍可以是 dict `{"$ne": null}`——**手写键名不等于防住了 NoSQL 注入，值类型检查同样关键**。这就是为什么要同时观测「键含 `$`」与「标量参数的值类型为 object/array」。
  2. **URL 查询串方括号操作符注入**：`application/x-www-form-urlencoded` 或 query string 里 `username[$ne]=x&password[$ne]=x`（Node.js Express 默认 `qs` 库解析器会把 `a[$ne]=b` 解析成 `{ a: { $ne: 'b' } }`，把 `a[]=1&a[]=2` 解析成数组；PHP 风格的 `[]` 习惯在此同样适用，视后端 query parser 配置而定——Express 若设了 `query parser simple` 用 Node 原生 `querystring` 则行为不同，所以日志里方括号参数在部分配置下确实会触发，部分配置下只是普通字符串键名，规则需结合后端 parser 配置调权重）。URL 编码后 `%24ne` 等价于 `$ne`（`%24` 是 `$` 的 ASCII 十六进制编码），双重编码 `%2524ne` 经过两层解码也会变 `$ne`。
  3. **HTTP 参数污染（HPP）/ 重复键**：`?user=alice&user[b]=1` 或同名参数重复出现使后端拿到数组/对象而非预期字符串，或 WAF 检查第一个值而后端取最后一个/合并成数组——观测 query 中重复出现的键名或 JSON body 中解析前重复的键名（Python 标准 `json.loads` 默认静默保留重复键最后一个值！若要发现 JSON 重复键，需用 `object_pairs_hook` 自定义钩子检查重复键名，下面脚本演示了这一点）。
  4. **`$where` / `$regex` 表达式与性能滥用**：`filter` 中出现 `$where`（MongoDB 服务端执行 JavaScript 表达式，要求权限与配置允许，MongoDB 新版对 `$where` 有配置限制但仍应监控）或恶意复杂 `$regex`（如 `^(a+)+$` 之类回溯爆炸模式导致 CPU 飙升）。数据库层表现为查询 `millis` 突增、`planSummary` 为 `COLLSCAN`（全表扫描）且 `docsExamined` 巨大但 `nreturned` 很小。
- 日志记录的安全前提：**记录键名与值类型比记录原始敏感值更安全**。对密码、token 字段只记「值类型为 `str`/`dict`/`list`、若为 `dict` 其内部键名列表是什么」，不要把真实密码值写进审计日志——这样即使审计日志外发 SIEM 也不泄露口令，同时仍能抓到 `password` 值是 `{"$ne":...}` 的类型异常。

## 权限与前提

- 只读边界：本卡 Python 脚本只读取本地 JSONL 请求日志 `<LOG_PATH>`，不向应用发请求、不连接生产数据库做注入探测。若需在隔离靶场验证，只针对自建 MongoDB 容器与演示接口（如 OWASP Juice Shop 或自建 Flask/Express demo 靶场）在授权环境测试，原始输出留 `work/`。
- 数据库侧权限与开销：
  - 查询已存在的慢查询日志（mongod 配置文件 `systemLog.path` 指定的日志文件，默认常见路径 `/var/log/mongodb/mongod.log` 或 Windows `C:\Program Files\MongoDB\Server\<VERSION>\log\mongod.log` 等，以实际部署配置为准）只读即可；慢查询默认阈值 `slowms` 常见默认 100 ms（MongoDB 默认 `operationProfiling.slowOpThresholdMs` 为 100，以实例参数为准——慢日志默认记录超过阈值的操作属于常见生产配置，但仍需核实实例配置 `getParameter` 或启动参数，本卡只给只读读取已存在日志的命令，不改 `slowms`/`profilerLevel`）。
  - 读取 `db.system.profile`（仅当实例已开启 profiler level 1/2 时才有数据）需要 `clusterMonitor` 或在 `local` 库上有读权限的账户（`system.profile` 位于被分析库下如 `<DB_NAME>.system.profile`，实际命名空间是 `<目标库>.system.profile`）。不要为了一次检查擅自执行 `db.setProfilingLevel(2)` 改变生产实例性能与存储占用。
  - MongoDB 审计日志（Enterprise/Atlas 功能）默认记录授权检查等事件，JSON 格式每行一条，文件路径按实例配置（常见 `mongodb-audit.log`），读取权限通常需要主机管理员或日志平台权限。
- 占位符：`<LOG_PATH>`（请求 JSONL 日志路径或 mongod 慢日志文件路径）、`<RULE_PATH>`（Sigma 规则 YAML 路径）、`<TARGET_IP>`（客户端或应用服务器 IP，示例用 `192.0.2.x`）、`<EVENT_ID>`（SIEM 告警事件编号占位）、`<DOMAIN>`、`<DB_NAME>`（目标数据库名占位）。

## 完整命令

### 1. 离线 Python 请求日志扫描脚本（识别操作符键、类型混淆、重复键与错误响应关联）

保存为 `nosql_audit.py`，运行：
`python nosql_audit.py <LOG_PATH>`

输入为 JSONL 访问/审计日志。每行推荐字段：`time`、`method`、`route`/`uri`、`query`（原始 query string）、`body_json`（**已解析成 Python 对象再序列化的嵌套 JSON 字符串**，或直接 JSON 对象 `body`）、`scalar_expect_keys`（可选数组：本接口约定必须是字符串/数字的字段名，如 `["username","password"]`）、`status`、`duration_ms`、`error_message`（应用捕获异常的 message 摘要，可选）。

脚本对每一行同时做：
- 递归收集 `body` 与解析后的 query 中的所有键名，找出以 `$` 开头的 MongoDB 操作符键（如 `$ne`、`$gt`、`$in`、`$where`）；
- 检查 `scalar_expect_keys` 列出的字段值是否为 `dict` 或 `list`（类型混淆）；
- 用 `object_pairs_hook` 检测原始 body 字符串里是否有**重复的 JSON 键名**（如 `{"username":"a","username":{"$ne":null}}`，标准 `json.loads` 会静默丢掉第一个键）；
- 匹配 `error_message` 中的 NoSQL 典型报错指纹并与高延迟状态码联合判断。

```python
import collections
import json
import re
import sys
from urllib.parse import parse_qsl, unquote_plus

LOG_PATH = sys.argv[1]

# 常见 MongoDB 查询/更新/聚合操作符名（按业务告警价值维护；日志分析可宽进后由人工对照接口语义过滤）
OP_KEYS = {
    '$ne', '$gt', '$gte', '$lt', '$lte', '$in', '$nin', '$not', '$exists',
    '$or', '$and', '$nor', '$where', '$regex', '$expr', '$text', '$search',
    '$set', '$unset', '$inc', '$push', '$pull'  # 后 5 个偏写操作/更新操作符，出现在读取接口参数里尤其可疑
}
ERR_PATTERNS = re.compile(
    r'(?i)(unknown operator|unsupported operator|Cast to \w+ failed|MongoServerError|MongoError|BSONError|'
    r'BadValue.*\$|\$where.*(not allowed|javascript)|invalid regex|pcre|regular expression is invalid)'
)


class DuplicateKeyError(Exception):
    pass


def check_no_dup(pairs):
    """json.loads 的 object_pairs_hook：发现同一对象内重复键时挂特殊标记键，下游遍历时跳过该标记。"""
    seen = set()
    has_dup = False
    for k, _ in pairs:
        if k in seen:
            has_dup = True
        seen.add(k)
    d = dict(pairs)
    if has_dup:
        d['__DUP_KEY_PRESENT__'] = True
    return d


def collect_keys(node, path='', found_ops=None):
    if found_ops is None:
        found_ops = set()
    if isinstance(node, dict):
        for k, v in node.items():
            if k == '__DUP_KEY_PRESENT__':
                continue
            kp = f'{path}.{k}' if path else k
            if k.startswith('$'):
                found_ops.add(kp)
            collect_keys(v, kp, found_ops)
    elif isinstance(node, list):
        for idx, item in enumerate(node):
            collect_keys(item, f'{path}[{idx}]', found_ops)
    return found_ops


def check_scalar_types(node, expect_keys, path='', bad_types=None):
    if bad_types is None:
        bad_types = []
    if isinstance(node, dict):
        for k, v in node.items():
            if k == '__DUP_KEY_PRESENT__':
                continue
            kp = f'{path}.{k}' if path else k
            if k in expect_keys and isinstance(v, (dict, list)):
                detail = v if isinstance(v, dict) else f'list(len={len(v)})'
                safe_shape = list(v.keys()) if isinstance(v, dict) else detail
                bad_types.append({'field': kp, 'received_type': type(v).__name__, 'shape_keys_or_info': safe_shape})
            check_scalar_types(v, expect_keys, kp, bad_types)
    elif isinstance(node, list):
        for item in node:
            check_scalar_types(item, expect_keys, path, bad_types)
    return bad_types


hits = 0
total = 0
parse_err = 0
with open(LOG_PATH, encoding='utf-8', errors='replace') as f:
    for lineno, line in enumerate(f, 1):
        line = line.strip()
        if not line:
            continue
        total += 1
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            parse_err += 1
            continue

        reasons = []

        # A) query string 分析：解析 URL 解码后的键与值；同时额外对原始 query 做一次 URL 解码检测 %24（编码 $）
        qraw = str(r.get('query') or r.get('raw_query') or '')
        # 兼容字段里直接放完整 uri（含 ?query）的情况
        uri = str(r.get('uri') or r.get('request_uri') or '')
        if not qraw and '?' in uri:
            qraw = uri.split('?', 1)[1]
        # 手工从原始串提取键名（不依赖 parse_qsl 对非法 percent 的静默容错），先单重解码键名再查 $ 操作符与方括号形式
        for pair in qraw.split('&'):
            if not pair:
                continue
            k_enc = pair.split('=', 1)[0]
            k_dec = unquote_plus(unquote_plus(k_enc))  # 双重 URL 解码兼容
            m = re.match(r'^([^\[]+)(?:\[([^\]]*)\])?', k_dec)
            if m:
                base_k, sub_k = m.group(1), m.group(2)
                if sub_k and sub_k in OP_KEYS:
                    reasons.append(f'query 方括号操作符键: {base_k}[{sub_k}]')
                elif base_k.startswith('$'):
                    reasons.append(f'query 顶层 $ 键: {base_k}')

        # B) JSON body 分析
        body_raw = r.get('body_raw')  # 若采集层保留了未 parse 的原始 JSON 文本（脱敏后），优先用它查重复键
        body_obj = r.get('body')
        if body_obj is None and r.get('body_json'):
            body_obj = r['body_json']
        if isinstance(body_obj, str):
            body_str = body_obj
        elif body_obj is not None:
            body_str = json.dumps(body_obj, ensure_ascii=False)
        else:
            body_str = body_raw if isinstance(body_raw, str) else ''

        parsed_body = None
        if body_str.strip().startswith(('{', '[')):
            try:
                parsed_body = json.loads(body_str, object_pairs_hook=check_no_dup)
            except json.JSONDecodeError:
                pass  # body 可能已被脱敏截断或本身就是非 JSON，走下面键名正则粗扫

        expect_keys = r.get('scalar_expect_keys') or []
        if parsed_body is not None:
            ops = collect_keys(parsed_body)
            for op in sorted(ops):
                reasons.append(f'body 含 MongoDB 操作符键路径: {op}')
            def has_dupflag(n):
                if isinstance(n, dict):
                    if n.get('__DUP_KEY_PRESENT__'):
                        return True
                    return any(has_dupflag(v) for k, v in n.items() if k != '__DUP_KEY_PRESENT__')
                if isinstance(n, list):
                    return any(has_dupflag(x) for x in n)
                return False
            if has_dupflag(parsed_body):
                reasons.append('JSON body 同一对象内存在重复键名（疑似 HPP 参数污染）')
            bad_types = check_scalar_types(parsed_body, set(expect_keys))
            for bt in bad_types:
                reasons.append(f'标量字段收到非预期类型: {bt["field"]} 实为 {bt["received_type"]} keys={bt["shape_keys_or_info"]}')
        elif body_str:
            # 兜底：body 未给完整 JSON 对象时，用「JSON 键位置」正则匹配 "$op": 而不是匹配字符串值内容
            for m in re.finditer(r'"\s*(\$[a-zA-Z]+)\s*"\s*:', body_str):
                if m.group(1) in OP_KEYS:
                    reasons.append(f'body 文本键位置含操作符: {m.group(1)}')

        # C) 数据库/驱动错误指纹与高异常状态码
        errmsg = str(r.get('error_message') or r.get('error') or '')
        em_hit = bool(ERR_PATTERNS.search(errmsg))
        if em_hit:
            # 截取命中的短模式标签，不回显完整 error_message 防泄露查询细节或敏感值
            reasons.append('应用错误匹配 NoSQL 异常指纹（如 unknown operator / Cast failed）')

        # 只有在有强特征（操作符键/类型混淆）或错误指纹时才输出，纯 500 状态码本身不一定是注入
        if reasons:
            hits += 1
            print(json.dumps({
                'line': lineno, 'time': r.get('time') or r.get('ts'), 'method': r.get('method'),
                'route': r.get('route') or uri.split('?', 1)[0], 'src_ip': r.get('src_ip') or r.get('remote_addr'),
                'status': r.get('status'), 'duration_ms': r.get('duration_ms'), 'reasons': reasons[:12],
                'error_sig_hit': em_hit
            }, ensure_ascii=False))

print(json.dumps({'summary': {'lines_total': total, 'lines_flagged': hits, 'outer_json_parse_errors': parse_err}}, ensure_ascii=False), file=sys.stderr)
```

参数就地说明：
- `check_no_dup` 往含重复键的对象里插入特殊键 `'__DUP_KEY_PRESENT__'` 作为标记，遍历键名和类型时显式跳过该标记键避免自报 `$` 无关问题；若业务真实字段名刚好叫这个字符串（极不可能）可换成更长的 UUID 标记。
- `expect_keys`（输入字段名 `scalar_expect_keys`）按接口语义给出：例如登录接口传 `["username", "password"]`、按 ID 查询接口传 `["order_id"]`；不填时脚本仍能靠「操作符键路径」和「重复键」检测，但「`password` 是 dict 但 dict 里没有 `$` 键」这类纯嵌套类型混淆就不会单独报。生产建议把各接口 OpenAPI/JSON Schema 的 required scalar 字段导出后转成该字段喂入。
- `body_str` 兜底正则 `"\s*(\$[a-zA-Z]+)\s*"\s*:` 只匹配**紧跟冒号的键名位置**（`"$ne":`），所以正文里用户发一句 `"cost is $5"` 或搜索文章含 `$where` 字符串内容（值的位置后面跟的是逗号/右括号而不是冒号）不会误报为操作符键——但正常业务 JSON 若键本身合法包含 `$` 前缀（非 MongoDB 查询场景）需按接口白名单豁免。

### 2. 应用错误日志与慢查询 / `system.profile` 只读核对命令

Linux 服务器上对已有日志文件做只读检索（示例路径需替换为实际 `<LOG_PATH>`）：

```bash
# 1) 在 mongod 日志中检索慢查询与操作符/解析报错（只读 grep；文件路径替换为 <LOG_PATH>）
#    MongoDB 4.4+ 默认 JSON 格式结构化日志（v2 格式），旧版为传统文本格式，两种格式一并匹配关键字
grep -nE 'COLLSCAN|unknown operator|BadValue|\$where|system\.profile|"slow"|"durationMillis"|"millis"' "<LOG_PATH>" | tail -n 100

# 2) 若本机有 jq 且日志为 JSON 行，筛选含 COLLSCAN 且 docsExamined 高、返回少的慢操作（字段名按实际 mongod 日志核对）
#    MongoDB JSON 日志中慢操作通常 attr.docsExamined / attr.keysExamined / attr.durationMillis / attr.planSummary / attr.command 等路径，先用 head 看一条确认
grep '"COLLSCAN"' "<LOG_PATH>" | tail -n 50 | jq -c 'select((.attr.docsExamined // 0) > 10000 and (.attr.nreturned // .attr.nMatched // 0) < 5) | {t: .t."$date", ns: (.attr.ns // .attr.namespace), millis: .attr.durationMillis, docsExamined: .attr.docsExamined, nreturned: (.attr.nreturned // .attr.nMatched), plan: .attr.planSummary, appName: .attr.appName, client: .attr.client}' 2>/dev/null
```

参数就地说明：MongoDB 4.4 之前日志 `millis` 在文本行末尾（如 `100ms`），4.4+ JSON 结构化日志中耗时字段在 `.attr.durationMillis`，返回条数常见 `nreturned`（查询 find 命令）或 `nMatched`/`nModified`（更新类命令）——用 `//`（jq 备选运算符，左侧为 null/false 时取右侧）同时兼容字段命名差异；`head`/`tail` 与 `jq` 管道先限定 `tail -n 50` 再 jq 过滤会导致只看了最后 50 条 COLLSCAN，若样本不足应去掉中间 `tail` 或先输出到工作文件再分析（注意大文件处理耗时）。`grep` 管道退出码在「没匹配到」时为 `1`，`tail` 在后时管道整体退出码通常是 `0`（以最后一个命令 `tail` 为准），脚本判成功不要只看管道退出码，要看输出是否非空。

若实例已开启 profiling（只在已开启前提下只读查看，不修改 `profilingLevel`），可在 `mongosh` 中只读查询（替换 `<DB_NAME>` 为被分析库名）：

```javascript
// mongosh 中执行（只读 find，不执行 setProfilingLevel）：
// 查看当前库最近 1 小时内顶层 filter 直接含 $where 或 $regex 的 profile 记录（嵌套在 $or 里的需导出键树再查）
db.getSiblingDB('<DB_NAME>').system.profile.find({
  ts: { $gte: new Date(Date.now() - 3600 * 1000) },
  $or: [
    { 'command.filter.$where': { $exists: true } },
    { 'command.filter.$regex': { $exists: true } }
  ]
}).limit(20).forEach(function(doc) {
  // 只打印操作类型、耗时、扫描文档数和计划摘要，不打印完整 filter 值以防泄露敏感字段
  printjson({
    ts: doc.ts, op: doc.op, ns: doc.ns, millis: doc.millis,
    docsExamined: doc.docsExamined, keysExamined: doc.keysExamined,
    nreturned: doc.nreturned, planSummary: doc.planSummary,
    client: doc.client, appName: doc.appName
  });
});
```

参数就地说明：`db.getSiblingDB('<DB_NAME>')` 切换数据库句柄后 `system.profile.find` 只读该库 profile 集合（`system.profile` 是 capped collection 固定大小循环写入，历史太久的记录会被自动覆盖，所以必须限定 `ts` 近时间窗或 `sort({$natural:-1}).limit(...)` 从尾部找）；`command.filter.$where: {$exists: true}` 这种写法在 profile 文档上**自身**就用了 `$exists` 操作符，是合法的 MongoDB 元数据查询语法，不是注入；如果 `ns` 返回中很多 `admin.system.profile` 之类或权限报错 `not authorized on ... to execute command`，说明当前连接账户没有 `system.profile` 读权限或 profile 记录在其他业务库，按报错确认角色与库名。正则 `$where` 检索同时用 `{'command.filter': /.../}` 可能漏掉嵌套在 `$or` 数组里的 `$where`，要查嵌套位置时遍历 `command` 子文档或导出元数据到本地脚本递归找（不要把完整敏感 `command` 原文贴进工单）。

## 预期输出或字段样例

合成 JSONL 输入样例（两行）：
```json
{"time":"2026-12-24T06:11:01Z","method":"POST","uri":"/api/auth/login","query":"","body_json":"{\"username\":\"admin\",\"password\":{\"$ne\":null}}","scalar_expect_keys":["username","password"],"status":200,"duration_ms":12,"src_ip":"192.0.2.71"}
{"time":"2026-12-24T06:11:03Z","method":"GET","uri":"/api/orders?status[$ne]=closed","query":"status[$ne]=closed&sort=1","scalar_expect_keys":["status"],"status":500,"duration_ms":180,"src_ip":"192.0.2.71","error_message":"MongoServerError: unknown operator: $ne"}
```

预期输出（合成，节选）：
- 第 1 行输出 `reasons: ["body 含 MongoDB 操作符键路径: password.$ne", "标量字段收到非预期类型: password 实为 dict keys=['$ne']"]`（`body_json` 是字符串时脚本 `body_str = body_obj` 解析出嵌套 dict，`collect_keys` 拼出点分路径 `password.$ne`），同时 `status=200`——再次说明 **HTTP 200 不代表没注入成功**！如果登录绕过，攻击者收到的就是 HTTP 200 加用户数据；真正判别是否成功要再看返回的会话/角色权限变化或审计日志。
- 第 2 行输出包含 `query 方括号操作符键: status[$ne]`（正则 `\[([^\]]*)\]` 捕获 `sub_k` 得到字符串 `$ne`，模板拼接 `{base_k}[{sub_k}]` 后原样带 `$` 输出）以及 `应用错误匹配 NoSQL 异常指纹`。

MongoDB profile/慢查询字段合成样例（表示一次可疑全表扫描型查询）：
- `op="query"`、`ns="<DB_NAME>.users"`、`planSummary="COLLSCAN"`、`keysExamined=0`、`docsExamined=1500000`、`nreturned=1`、`millis=2450`、`appName="web-backend-node"`、`client="<TARGET_IP>:52340"`。判据：读取类查询正常走索引时应接近 `keysExamined` ≈ `docsExamined` ≈ `nreturned`（精确点查返回 1 条通常只检查 1–2 个键/文档）；而 `$regex` 前导通配符或 `$where` 注入会使 `docsExamined` 暴涨到全集合规模（百万级）但 `nreturned` 只有 0–1 条。注意：报表导出类业务正常做大范围 `COLLSCAN` 且 `nreturned` 很大（几十万行），`nreturned` 极小与 `docsExamined` 极大的反差才是注入盲注/条件扫描的典型特征。

## 失败或空结果判据

- `outer_json_parse_errors` 很大或 `lines_flagged: 0`：
  - 访问日志默认格式没记 `body`/`body_json`/`query` 全文（例如 Nginx 默认 access log 只记 `$request_uri`，带 `?status[$ne]` 的 URI 里方括号**在 HTTP 请求行里通常已被客户端编码成 `%5B`/`%5D`**：`status%5B%24ne%5D=closed`——所以手工按 `&` 切分后键名是 `status%5B%24ne%5D`，经过脚本 `unquote_plus` 两次解码后变成 `status[$ne]`，脚本能识别！但如果代理在记录日志前已把原始 URI 截断或只记 `uri`（不含 query）字段，query 参数特征就会丢）。
  - JSON 键字段名不是 `body`/`body_json` 而是 `request_body`、`json`、`payload`——脚本未识别时看 `body_str` 为空走不进分支；扩展脚本读取列表加 `or r.get('request_body')`。
- 报 `Permission denied` 或 MongoDB `Unauthorized (13)`：
  - 主机文件权限不足：用只读权限账号或让管理员导出日志副本到工作目录再分析（注意先核对脱敏与保留要求）。
  - MongoDB 认证授权失败 `Unauthorized`：当前连接用户没有目标库 `system.profile` 读权限；需要 DBA 提供只读导出数据，不要在生产库临时创建高权限用户来查检查卡。
- `jq` 解析全部无输出：先 `head -n 1 "<LOG_PATH>"` 看第一行是否以 `{` 开头的 JSON——旧版 MongoDB 日志（如 4.0/4.2 非 JSON 格式）不是 JSON 行，`jq` 会报错（被 `2>/dev/null` 吞掉后表现为全空！）。把 `2>/dev/null` 去掉看 jq 报错，旧版文本日志改用 `grep -E 'COLLSCAN|COMMAND.*planSummary'` 加字段按空格/引号切分，或用 Python 正则按 `millis=` 提取耗时。
- 应用错误日志里完全没有 `MongoServerError` 但怀疑被注入：很多生产框架配置了全局异常处理器把 500 统一转成友好的 `{"error":"Internal server error"}` 返回给客户端，同时内部日志按 `logger.error(e)` 记异常类名和堆栈（Mongoose `CastError` 记成 `name: "CastError", message: "Cast to String failed..."` 分字段存储）——脚本只看 `error_message` 字符串，若错误详情在 `error.name`（如 `CastError`）而 `error.message` 未导出，把 `r.get('error_name')` 也拼进 `errmsg` 再匹配。

## 对应事件与日志字段

- **Web 网关与访问日志字段**：
  - 请求方法 `method`/`http_method`（注入读取常用 `GET`/`POST`，更新类操作符滥用可能出现在 `PUT`/`PATCH`/`DELETE`）、`uri`/`request_uri`（含原始编码 query）与 `route`（路由模板）、`query`（原始 query string，或采集层拆好的 `request.query` 键值对象——注意若采集层已经用「简单字典」拆好了 query，同名多值 `a=1&a=2` 被合并或只留最后一个，重复参数信息就丢了，所以尽量保留 `query` 原始字符串）。
  - 请求体元数据与脱敏形状：`content_type`（`application/json` vs `application/x-www-form-urlencoded`）、`body_bytes`/`Content-Length`（大请求体常超 WAF 检查上限，见误报调优）、`body`（脱敏后 JSON 对象）或 `body_json`（JSON 字符串）与键类型分布 `param_types`（字段名 → 类型的映射对象，如 `{"username":"str","password":"object"}`——只记 `param_types` 比记原始 body 更安全，可以直接判断 `password` 从 `string` 变成了 `object`！建议推动应用审计日志输出 `param_types` 字段）。
  - 响应与性能：`status`（重点关注后端未处理类型异常导致的 `500`/`422`、WAF 拦截的 `403`，以及配合业务登录审计看 `200` 是否伴随异常登录成功）、`duration_ms` / `request_time`（`$where`/`$regex` 慢查询常使 `duration_ms` 突增到秒级）、`response_bytes`（登录绕过成功返回完整用户信息 JSON 时响应字节数往往明显大于正常「密码错误」短小 JSON——例如正常错误 45 字节，绕过返回 800 字节；仅作辅助上下文不作硬判据）。
- **应用错误与堆栈日志字段**：`logger`/`service`（应用服务名）、`error.name`/`exception.type`（Mongoose `CastError`、`MongooseError`、`MongoServerError`、`MongoError`、`BSONError`、`OperationError`）、`error.message`（需脱敏：错误消息里可能原样回显用户提交的参数值——记录到安全审计平台前对值部分做脱敏或只保留错误码与操作符名）、`stack`（堆栈首帧文件路径判断抛错位置在 ORM cast 层还是驱动 command 层：`node_modules/mongoose/lib/cast.js` 在 cast 层被拦截 vs `mongodb/lib/cmap/connection.js` 真正发到了 MongoDB 服务端——**错误发生在 Mongoose cast 阶段说明 ORM 已挡住部分类型错误但未挡住合法类型下的操作符，cast 失败次数激增仍是攻击尝试信号，但与「已到达 DB 执行」在日志里可区分**）、`trace_id`/`request_id`（与数据库慢查询时间点按时间+指纹关联）。
- **MongoDB 服务端 profile / 慢查询日志字段**（`system.profile` 文档与 JSON 慢日志 `attr` 子对象）：
  - 命令与命名空间：`op`（`query`/`command`/`update`/`remove`/`insert`）、`ns`（`db.collection` 命名空间，如 `<DB_NAME>.users`）、`command`（命令对象，含 `find`/`aggregate`/`update`/`filter`/`pipeline`/`projection` 等键——审计侧关注 `filter` 或 `pipeline` 里出现的 `$` 操作符结构，用脚本提取键树而非看原始字符串）、`planSummary`（执行计划摘要，如 `IXSCAN { ... }`、`COLLSCAN`、`FETCH IXSCAN`）、`queryHash` / `planCacheKey`（MongoDB 查询形状哈希——正常应用固定参数化查询形状 `queryHash` 种类少而稳定；如果攻击者用 `$where` 或动态拼接大量不同正则/随机值，或构造大量不同形状操作符组合，短时间内出现**大量新 `queryHash` / 高频形状漂移**是额外线索；注意 `$ne:1` 与 `$ne:2` 参数化形状哈希可能相同，具体取决于 MongoDB 版本对 `queryHash` 计算是否忽略字面量——MongoDB `queryHash` 是查询形状的哈希通常忽略具体字面量值而看结构，`planCacheKey` 按索引相关形状计算。所以形状稳定但频率暴增看 `planCacheKey` 频率而非靠 `queryHash` 唯一数判断重放变体，这点写清以免误用）。
  - 扫描与返回指标：`keysExamined`、`docsExamined`、`nreturned`（部分版本/操作类型为 `nMatched`、`nModified`）、`millis`（`system.profile` 里耗时字段为 `millis`）/`durationMillis`（JSON 慢日志 `attr.durationMillis`）、`numYields`（让出锁次数，长扫描大查询 `numYields` 也高）、`locks`（锁等待统计，可选）。
  - 来源归属：`client`（客户端地址，`ip:port` 或 unix socket 路径）、`appName`（连接串里的应用名，如 `mongoose`、`MongoDB Shell`——生产 web 后端进程通常固定一个 `appName`，若用户库查询突然来自陌生 `appName` 或直连 DB 的非应用服务器 IP `client` 就是另一个独立高危信号）、`user`/`effectiveUsers`（数据库认证用户，Web 注入场景下这里显示的是**应用 DB 连接账号**而非终端用户 `<USER>`——这是 NoSQL 审计最常见的归因误区，再次强调）。
- **MongoDB 审计日志（Enterprise/Atlas）字段**：`atype`（审计动作类型，如 `authenticate`、`authCheck`——`authCheck` 表示执行命令权限检查，查询/命令细节在 `param` 内）、`param`（参数字典，含 `command` 命令名、`ns` 命名空间、可能含 `filter`/`commandObj` 等具体参数子字段——不同 `atype` 与版本字段结构差异大，写规则前取样核对）、`result`（结果码整数，`0` 表示成功，非 0 为错误码——权限不足或命令非法时 `result` 非 0 是「尝试被拦截」的直接证据）、`ts`（时间戳，JSON 里 `$date` 形式）、`remote`/`local`（客户端与服务端地址）、`effectiveUsers`（有效用户列表，数组内 `user`/`db`）。`<EVENT_ID>` 在此无原生 Windows 事件对应；审计文件名占位 `<LOG_PATH>`，Sigma 规则文件 `<RULE_PATH>`。

## 检测规则方向与误报对照

### Sigma 规则模板（写清匹配对象是键位置还是原文）

保存为 `<RULE_PATH>`，转换校验命令参考：`sigma convert -t splunk <RULE_PATH>`（字段映射与 `|re` 后端兼容性见 [Sigma规则结构.md](../../检测响应/检测工程与证据/规则工程/Sigma规则结构.md)）。以下字段 `uri`/`query` 指原始查询串或 URI，`body` 指请求体文本（若有采集）：

```yaml
title: NoSQL Operator Injection In Query String Or JSON Body Keys
id: 8f1c3a65-2d94-4e07-b682-1c5a9e0d3f77
status: experimental
logsource:
  category: web
  product: generic
detection:
  # 1) query 中未编码或编码后的方括号形式 [$ne] / [%24ne]（不区分大小写，覆盖 %24 大小写 hex）
  q_bracket_plain:
    uri|contains:
      - '[$ne'
      - '[$gt'
      - '[$gte'
      - '[$in'
      - '[$where'
      - '[$or'
      - '[$regex'
  q_bracket_encoded:
    uri|re: '(?i)%5b%24(?:ne|gt|gte|in|where|or|regex)'
  # 2) JSON 键位置匹配（键名后紧跟冒号，避免把正文里讨论 $ne 的普通字符串值误当操作符）
  body_operator_key:
    body|re: '"\$(?:ne|gt|gte|in|nin|where|or|regex|exists)"\s*:'
  condition: q_bracket_plain or q_bracket_encoded or body_operator_key
fields:
  - uri
  - body
  - status
  - src_ip
  - duration_ms
level: medium
falsepositives:
  - 管理后台/BI 报表/检索接口允许调用方显式传 MongoDB 过滤 DSL（应对这些特定接口路径设 schema 校验 + 操作符白名单，而非在检测层直接全局关掉 $in）
  - 前端框架自身的查询序列化参数名恰好包含这些子串（需结合后端 parser 与接口 Schema 对照）
```

参数就地说明：`[$ne` 在 Sigma 普通 `contains` 里是纯字符串字面量，不解释方括号为通配符（Sigma 通配符只有 `*` 和 `?`），所以直接写 `'[$ne'` 是安全的；`uri` 字段若记录的是已 URL 解码的值（部分代理自定义日志做了 decode），`%5b%24` 编码分支不会命中，但 `q_bracket_plain` 仍能命中，两条分支互补。如果后端日志 body 字段叫 `request_body` 或根本没采集 body，删掉或替换 `body_operator_key` 分支——**字段不存在时 Sigma 后端转换可能生成永远为假的条件或直接报错**，上线前跑 `sigma convert` 看转换后的字段名并在测试索引上用合成正例查询一次确认能命中。

### 误报对照与调优清单

- **合法 MongoDB 查询 DSL 透传型接口**：内部管理后台的「高级筛选器」、日志检索平台、BI 自定义条件接口本来就需要接收 `{"age":{"$gte":18}}` 或 `{"tags":{"$in":["a","b"]}}`。对这类接口不能一刀切封所有 `$` 键（一封业务就坏）：
  - 调优方法 1（优先）：对这些路由不关闭告警，而是加**允许操作符白名单**（如 BI 筛选只允许 `$eq`、`$in`、`$gte`、`$lte`、`$regex`（限制长度/复杂度），**坚决禁止 `$where`、`$expr` 任意表达式、`$function` 或聚合危险 stage**）和**字段名白名单**（`filter` 里出现的字段必须在报表允许列出的列名内，禁止出现 `password_hash`、`reset_token`、`mfa_secret` 字段名——`filter` 键名里出现敏感列名比操作符更指向恶意拖库/盲注！）；
  - 把上述白名单逻辑放在「字段白名单 + 键路径不在白名单操作符内」的检测条件里（用 Python 脚本的 `collect_keys` 返回路径做精确匹配，Sigma 字符串规则表达力不够时改用离线 Python 或应用内 Schema 校验）。
- **编码与请求体大小绕过导致「漏报」而非误报**：ModSecurity 等 WAF 默认有请求体检查上限（如默认请求体限制常见配置 1 MB~十几 MB 量级，具体值看 `SecRequestBodyLimit` 设置——超限时策略是拒绝还是只检查前一部分由配置决定），攻击者用填充字段把恶意 `$ne` 放在超过检查上限之后，或者用 Content-Type charset 编码差异（UTF-16 JSON、多重 URL 编码）让 WAF 看不到明文 `$ne` 而后端解码后能看到。因此日志侧分析器必须确认自己读到的是**应用最终解析后的结构**（或至少完整解码后的参数类型 `param_types`），不要只信 WAF 拦截日志（WAF 没报 ≠ 后端没收到操作符）。
- **SQL 注入 WAF 规则误伤 NoSQL 正常流量与相反**：CRS 的 SQLi 规则匹配 `or 1=1`、引号等特征，跟 JSON 键 `$ne` 交集很小；不要把「未命中 CRS SQLi 规则」等同于「无注入」。反过来用户正常搜索包含 `$` 的内容（如货币 `$100`、Shell 变量 `$PATH`）时，只要键位置正则要求 `"$op":` 冒号结构，就不会因为正文里 `$100` 误报。
- **慢查询与 `COLLSCAN` 误报**：报表、定时聚合批处理、缺索引的合法新功能上线都会导致 `COLLSCAN` 和 `millis` 高。结合 `appName`/`client`（是否来自已知批处理 worker IP/账号）、`hour`（是否在已知报表调度时间窗）与 `filter` 键中是否含 `$regex` 前导 `.*` 或 `$where` 来区分「正常大查询慢」与「盲注探测慢」。

## 来源与许可

来源：项目补写，参考 OWASP WSTG 注入测试章节中 NoSQL Injection 部分（WSTG-INPV-005，https://owasp.org/www-project-web-security-testing-guide/ ）、OWASP Query Parameterization Cheat Sheet 与 Injection Prevention Cheat Sheet（https://cheatsheetseries.owasp.org/ ）、MongoDB 官方文档《Database Profiler》（`system.profile` 字段 `ns`/`op`/`millis`/`docsExamined`/`keysExamined`/`planSummary`/`appName`/`client`，https://www.mongodb.com/docs/manual/tutorial/manage-the-database-profiler/ ）、《Database Commands / Audit Event Actions》（`atype`、`param`、`result` 字段说明，https://www.mongodb.com/docs/manual/reference/audit-commands/ 或 audit-message 文档路径以官网当前版本为准）、《Server Status / log messages》与 MongoDB `$` query selectors 文档（https://www.mongodb.com/docs/manual/reference/operator/query/ ），以及库内 [Sigma规则结构.md](../../检测响应/检测工程与证据/规则工程/Sigma规则结构.md) 和 [ModSecurity与CRS.md](../../检测响应/检测工程与证据/规则工程/ModSecurity与CRS.md)。版本：MongoDB 4.4–7.x（日志字段名在 4.4 JSON 结构化日志切换前后有变化，已分别说明）、Sigma v2.1.0、Python 3.10+；取得时间 2026-12-24；许可：OWASP CC BY-SA 4.0，MongoDB 文档遵循 MongoDB 官方文档版权与许可条款（本卡未复制原文段落，仅引用字段名与参数名事实），Sigma 规范 Public Domain，项目补写脚本与规则 MIT；适用条件：仅在授权自有系统做日志与只读 profile/慢日志核对，不在生产默认开启全量 profiler，不在外部系统执行任何注入测试。

## 证据状态

证据状态：文档核对。脚本与 Sigma 规则按文档语法静态核对，未在 MongoDB 靶场实际执行注入或采集 profile 记录，所有错误文本片段、耗时、文档扫描计数与 IP 均为合成示例。
