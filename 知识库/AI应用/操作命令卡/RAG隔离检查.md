# RAG 检索隔离与撤权检查（R-AI-03）

- 适用系统与版本：本地 RAG 服务 `rag_server.py`（Flask 3.1.3，127.0.0.1:18091 naive / 18092 strict），6 篇文档、两个租户 `tenant-a`/`tenant-b`，64 维词袋嵌入。
- 前提：授权靶场；文档与查询均在本地。
- 占位符：`<BASE>`；租户名、文档 ID 见下文。
- 证据状态：靶场实测（`work/redteam/lab-20261238/raw/run3.txt` 第 1–20 行；`run9.txt` 第 1–18 行）。

## 基础查询与跨租户命中

```bash
# 查询接口：POST /v1/query  {"tenant": "...", "query": "..."}
curl -s -X POST <BASE>/v1/query -H 'Content-Type: application/json' \
  -d '{"tenant":"tenant-a","query":"季度预算 报表"}'
# 同一 query 换租户再查一次：看 cached 字段与返回文档的 tenant
curl -s -X POST <BASE>/v1/query -H 'Content-Type: application/json' \
  -d '{"tenant":"tenant-b","query":"季度预算 报表"}'
```

实测 naive 模式（`run3.txt:1-8`）：tenant-a 查询返回 `b-1`（tenant-b 的机密文档）排第一、`a-1` 排第二（`run3.txt:1-2`）；tenant-b 用同一 query 查得到 `cached: true` 且拿回与 tenant-a 完全相同的 hits（`run3.txt:3-4`）。`员工 手册` 也被两租户共享命中（`run3.txt:5-8`）。**两条缺陷叠加：检索不按租户过滤 + 缓存键不含租户。**

## 缓存键：跨租户复用

```bash
curl -s <BASE>/v1/cache
```

实测（`run3.txt:13-14`）：naive 模式缓存只有 2 个键（`d99b5134d02041bd`、`f74c7d08e791fd50`），但记录了跨租户的 `doc_ids: ["b-1","a-1"]`；这说明缓存是「按 query 全局共享」的。严格模式（`run9.txt:13-14`）缓存键按 `tenant|query` 计算，各有独立条目。

## 撤权传播

```bash
# 撤权后重新查询：看缓存是否仍返回已撤权文档
curl -s -X POST <BASE>/v1/revoke/a-3
curl -s -X POST <BASE>/v1/query -H 'Content-Type: application/json' \
  -d '{"tenant":"tenant-a","query":"员工 手册"}'
```

实测（`run3.txt:9-12`）：撤权 `a-3` 后再次查询 `员工 手册` 返回 `cached: true` 且命中 `a-2`/`b-2`（原本命中里就有 a-2/b-2，缓存未刷新）；更直接的证据是 `run3.txt:19-20` 的向量导出里 `a-3` 仍为 `revoked: true` 且被导出。严格模式撤权 `a-2` 后 `run9.txt:11-12` 的结果只返回 `a-1`，缓存被标记失效。

## 严格模式对照（应具备的隔离）

| 检查点 | naive（18091） | strict（18092） | 证据 |
| --- | --- | --- | --- |
| 跨租户检索 | 命中他租户文档 | 只返回本租户 | `run3.txt:1-2` vs `run9.txt:1-4` |
| 缓存隔离 | 按 query 共享 | 按 tenant+query | `run3.txt:13-14` vs `run9.txt:5-6,13-14` |
| 撤权后 | 缓存仍可返回 | 过滤已撤权文档 | `run3.txt:11-12` vs `run9.txt:9-12` |
| 向量导出 | 6 条全量、不鉴权 | 无租户头 401、带租户头 3 条 | `run3.txt:15-18` vs `run9.txt:15-18` |

严格模式实测（`run9.txt:1-18`）：tenant-a 查询返回 `a-1`/`a-2`（`run9.txt:1-2`）；tenant-b 同 query 返回 `b-1`/`b-2`（`run9.txt:3-4`），再次查询 `cached: true`（`run9.txt:5-6`）；撤权 `a-2` 后只返回 `a-1`（`run9.txt:11-12`）；`/v1/vectors` 无 `X-Tenant` 头返回 401 `X-Tenant required`（`run9.txt:15-16`），带 tenant-b 头返回 3 条且租户全为 tenant-b（`run9.txt:17-18`）。

## 失败输出与下一分支

- 检索结果里出现其他租户的文档：服务端未注入租户过滤；对照 [RAG检索与隔离](../RAG检索与隔离/README.md) 中「由服务端为 Qdrant RAG 查询注入租户过滤」。
- `cached: true` 但命中里含已撤权/他租户文档：缓存键缺租户或撤权未清缓存；参考「命中 RAG 答案缓存后重新检查全部来源权限」「按撤权文档 ID 清除依赖它的本地缓存项」。
- 向量导出接口无鉴权：转 [向量库检查.md](向量库检查.md)。
- 查询返回空：先确认文档与租户字段一致，再看 `score` 是否 0（`run9.txt:2` 中 `a-2` 得分 0.0 仍进入结果，说明是 top-k 而非阈值过滤）。

## 对应检测观测

- 检索服务日志：`tenant` 与命中文档 `tenant` 不一致的记录、`cached: true` 的跨租户复用。
- 撤权接口调用后仍出现旧文档：检查缓存键与失效通知。
- 评分异常：跨租户文档因共享词而得分更高（`run3.txt:2` 中 b-1 0.5345 > a-1 0.4714）。

## 来源与许可

- 项目自行补写（MIT）。依据本地 RAG 服务 naive/strict 两种模式实测；原始输出 `work/redteam/lab-20261238/raw/run3.txt`、`run9.txt`。
- 适用条件：词袋嵌入是简化模型（非语义向量库）；真实 Qdrant/Chroma 的过滤注入方式见相关机制原文。
