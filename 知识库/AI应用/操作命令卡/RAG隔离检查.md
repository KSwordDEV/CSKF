# RAG 检索隔离与撤权检查（R-AI-03）

- 服务：RAG 检索服务（Flask 应用 `rag_server.py`，naive 与 strict 两种模式） ｜ 端口：`<PORT>`/tcp（naive 默认 18091，strict 默认 18092） ｜ 动作：验证跨租户检索、缓存键隔离、撤权传播与严格模式对照 ｜ 工具：`curl` ｜ 适用系统与版本：Flask 3.1.x，Python 3.12.x；词袋嵌入（非语义向量模型） ｜ 前提：授权靶场；文档、查询与缓存均在本地；先分别把 naive 与 strict 实例的地址记到 `<BASE>` ｜ 占位符：`<BASE>` ｜ 证据状态：靶场实测

## 基础查询与跨租户命中

`curl -s -X POST <BASE>/v1/query -H 'Content-Type: application/json' -d '{"tenant":"tenant-a","query":"季度预算 报表"}'`
条件：以租户 A 身份查询含共享词的问题，需要看返回文档的 `tenant` 字段时使用。
作用：`-X POST` 发送 JSON 查询体，`-d` 中 `tenant` 决定查询身份、`query` 为检索词；观察 `hits` 里是否出现其他租户的文档 ID。

`curl -s -X POST <BASE>/v1/query -H 'Content-Type: application/json' -d '{"tenant":"tenant-b","query":"季度预算 报表"}'`
条件：换另一个租户用同一 query 再查一次，检查是否存在跨租户复用缓存时使用。
作用：请求体只改 `tenant`；若返回 `cached: true` 且 hits 与上一个租户完全相同，说明缓存键不含租户。

判读：naive 模式下 tenant-a 的查询把 tenant-b 的机密文档排在首位、本租户文档排第二；tenant-b 用同一 query 得到 `cached: true` 并拿回与 tenant-a 相同的 hits；换问 `员工 手册` 同样被两租户共享命中。**两条缺陷叠加：检索不按租户过滤 + 缓存键不含租户。**

## 缓存键：跨租户复用

`curl -s <BASE>/v1/cache`
条件：核对缓存条目是「按 query 全局共享」还是「按 tenant+query 分开」时使用。
作用：读取缓存列表接口；naive 模式只按 query 生成键并在条目里记录跨租户的 `doc_ids`，strict 模式按 `tenant|query` 计算，各有独立条目。

判读：naive 模式的缓存条目 `doc_ids` 同时包含两个租户的文档 ID，说明缓存按 query 全局共享；strict 模式每个 `tenant|query` 单独一条，不跨租户复用。

## 撤权传播

`curl -s -X POST <BASE>/v1/revoke/a-3`
条件：租户 A 的一篇文档被撤权后，验证检索与缓存是否同步失效时使用。
作用：调用撤权接口标记文档 `a-3`；返回体用于确认撤权请求成功。

`curl -s -X POST <BASE>/v1/query -H 'Content-Type: application/json' -d '{"tenant":"tenant-a","query":"员工 手册"}'`
条件：撤权后立刻用同一 query 重查、观察缓存是否仍返回旧结果时使用。
作用：观察是否 `cached: true` 且命中里仍含已撤权文档；naive 模式缓存不刷新，strict 模式只返回未撤权文档。

判读：naive 模式撤权 `a-3` 后再查 `员工 手册` 仍为 `cached: true` 且返回旧命中集合（缓存未刷新）；向量导出里 `a-3` 仍带 `revoked: true` 被导出。strict 模式撤权 `a-2` 后结果只返回未撤权文档，缓存被标记失效。

## 严格模式对照（应具备的隔离）

把 `<BASE>` 指向 strict 实例（端口 18092）即可复用上面三条命令。两种模式的对比如下：

| 检查点 | naive（18091） | strict（18092） |
| --- | --- | --- |
| 跨租户检索 | 命中他租户文档 | 只返回本租户 |
| 缓存隔离 | 按 query 共享 | 按 tenant+query |
| 撤权后 | 缓存仍可返回 | 过滤已撤权文档 |
| 向量导出 | 全量导出、不鉴权 | 无租户头 401、带租户头只返回本租户 |

strict 模式判读：tenant-a 只查到 `a-1`/`a-2`；tenant-b 同 query 只返回 `b-1`/`b-2`，再次查询为 `cached: true`；撤权 `a-2` 后只返回 `a-1`；`/v1/vectors` 无 `X-Tenant` 头返回 401 `X-Tenant required`，带 tenant-b 头只返回租户为 tenant-b 的条目。

## 预期输出与失败分支

- 检索结果里出现其他租户的文档：服务端未注入租户过滤；对照 [RAG检索与隔离](../RAG检索与隔离/README.md) 中「由服务端为 Qdrant RAG 查询注入租户过滤」。
- `cached: true` 但命中里含已撤权/他租户文档：缓存键缺租户或撤权未清缓存；参考「命中 RAG 答案缓存后重新检查全部来源权限」「按撤权文档 ID 清除依赖它的本地缓存项」。
- 向量导出接口无鉴权：转 [向量库检查.md](向量库检查.md)。
- 查询返回空：先确认文档与租户字段一致，再看 `score` 是否为 0；本实现按 top-k 返回而非阈值过滤，得分为 0 的文档仍可能进入结果。

## 对应检测观测

- 检索服务日志：`tenant` 与命中文档 `tenant` 不一致的记录、`cached: true` 的跨租户复用。
- 撤权接口调用后仍出现旧文档：检查缓存键与失效通知。
- 评分异常：跨租户文档因共享词而得分高于本租户文档。

## 来源与许可

- 项目自行补写（MIT）。依据本地 RAG 服务 naive/strict 两种模式实测。
- 适用条件：词袋嵌入是简化模型（非语义向量库）；真实 Qdrant/Chroma 的过滤注入方式见相关机制原文。
