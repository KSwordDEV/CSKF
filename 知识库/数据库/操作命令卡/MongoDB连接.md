# MongoDB 连接与枚举（R-DB-12）

- 服务：MongoDB ｜ 端口：27017/tcp（自定义 `<PORT>`） ｜ 动作：连接与认证、认证前后枚举、权限边界验证 ｜ 工具：`mongo` / `mongosh` ｜ 适用系统与版本：MongoDB 7.0.x（`mongo`/`mongosh` shell；6.0+ 以 `mongosh` 为主） ｜ 前提：端口可达；实例可能未开认证或已开 `--auth`，认证需知道用户所在库（`authSource`） ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<URI>`、`<URI_APP>`、`<USER>`、`<PASS>`、`<AUTHDB>` ｜ 证据状态：靶场实测

## 连接方式

`mongo --version`
条件：开始前确认本地客户端 shell 版本时使用。
作用：`--version` 打印 `mongo`/`mongosh` 版本，不同大版本 API 有差异。
`mongo --host <TARGET_IP> --port <PORT> --quiet --eval 'db.runCommand({ping:1})'`
条件：目标为无认证实例时使用，验证连通性。
作用：`--host`/`--port` 指定目标，`--eval` 执行 `ping` 命令，返回 `{ "ok" : 1 }` 即连通。
`mongo "mongodb://<USER>:<PASS>@<TARGET_IP>:<PORT>/<AUTHDB>?authSource=<AUTHDB>" --quiet --eval 'db.getName()'`
条件：实例已开认证且已知用户与认证库时使用。URI 结构为 `用户名:口令@主机:端口/默认库?authSource=认证库`。
作用：`authSource` 指定到哪个库认证；不带 `authSource` 时认证库默认是 URI 路径里的库，用户建在别的库时会认证失败。

判读：`authSource` 必须与用户建在的库一致；例如用户建在 `admin` 或业务库，就必须写对应的 `authSource`。认证开启后不带口令执行 `find` 返回 `"errmsg" : "Command find requires authentication"`、`"code" : 13`、`"codeName" : "Unauthorized"`，`rc=252`；`listDatabases` 同样返回 `Command listDatabases requires authentication`。错口令返回 `Error: Authentication failed.`、`exiting with code 1`，`rc=1`。

## 认证后枚举

`mongo "<URI>" --quiet --eval 'db.adminCommand({listDatabases:1}).databases.map(d=>d.name)'`
条件：`<URI>` 为已认证连接串；需要列出可见库名时使用。
作用：`listDatabases` 返回库列表，用 `map` 只取 `name` 字段。
`mongo "<URI>" --quiet --eval 'db.getCollectionNames()'`
条件：已切到目标库（URI 路径里的库），需要列出集合名时使用。
作用：`getCollectionNames()` 返回当前库集合名数组。
`mongo "<URI>" --quiet --eval 'db.users.find({},{name:1,role:1}).forEach(printjson)'`
条件：需要看集合文档关键字段时使用。
作用：投影只取 `name` 与 `role`，逐条打印。
`mongo "<URI>" --quiet --eval 'db.getCollection("users").getIndexes()'`
条件：需要确认集合索引（如只有默认 `_id_`）时使用。
作用：`getIndexes()` 返回索引定义数组。
`mongo "<URI>" --quiet --eval 'db.getUsers()'`
条件：需要 `userAdmin` 或 `root` 角色才能列出用户。
作用：`getUsers()` 返回当前库的用户与角色定义。

判读：`db.getCollectionNames()` 与 `listDatabases` 都需要库级读权限；例如只有某业务库 `readWrite` 的账号在别的库上 `insert` 会报 `not authorized on other`。文档结构通常形如 `{ "_id": ObjectId("..."), "name": "<用户名>", "passwd": "<32 位 MD5>", "role": "admin", "email": "..." }`，索引默认只有 `_id_`。

## 权限边界验证

`mongo "<URI_APP>" --quiet --eval 'db.getSiblingDB("other").x.insertOne({a:1})'`
条件：`<URI_APP>` 为仅对某库有 `readWrite` 的账号，验证写其他库被拒。
作用：`insertOne` 跨库写入返回 `not authorized on other to execute command { insert: "x", ... }`，code 13。
`mongo "<URI_APP>" --quiet --eval 'db.getSiblingDB("shop").createUser({user:"x",pwd:"x",roles:["readWrite"]})'`
条件：验证业务账号能否创建用户（应被拒）时使用。
作用：`createUser` 需要 `userAdmin` 类角色；`readWrite` 不含 `userAdmin`，返回 `not authorized on shop to execute command { createUser: "x", ... }`。

判读：MongoDB 的 `readWrite` 角色不含 `userAdmin`；只有 `root`/`userAdminAnyDatabase` 能建用户。

## 预期输出与失败分支

- `Command find requires authentication`（code 13）→ 实例开了 `--auth`；找凭据或在 `admin`/其它库试。
- `Error: Authentication failed.` → 口令错或 `authSource` 写错；确认用户所在库。
- `not authorized on <库名> to execute command` → 角色权限不够；看 `db.getRoles()` 或 `runCommand({connectionStatus:1})` 看当前用户。
- `MongoServerError: Authentication failed.`（`mongosh` 版）→ 同义；`mongosh` 使用 `mongodb://...` 语法。
- `connect ECONNREFUSED` → 端口未监听或 `bindIp` 不是该地址；查 `net.port`（`db.serverCmdLineOpts()`）。

## 对应检测观测

- `mongod` 日志为 JSON 行，认证失败记录 `"msg":"Failed to authenticate"`，成功认证记 `"msg":"Successfully authenticated"`，可用 `jq`/grep 检索。
- 未授权实例暴露全库数据；`net.bindIp` 与 `security.authorization` 是基线与检测重点。
- `listDatabases`、`getCollectionNames`、`getUsers` 等枚举命令在审计日志（`auditLog` 需企业版或外部代理）里可被识别。

## 来源与许可

- 命令来自 MongoDB 7.0.x 实测与 `mongo --help`、官方文档；MongoDB 为 SSPLv1（社区版），Kali 包名 `mongodb-server-core`。
- 机制原文见 [MongoDB/](../MongoDB/README.md)。
