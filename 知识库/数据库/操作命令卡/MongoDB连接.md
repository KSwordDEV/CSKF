# MongoDB 连接与枚举（R-DB-12）

- 适用系统与版本：Linux；实测 MongoDB 7.0.14（`mongod`/`mongo` shell v7.0.14，Kali GNU/Linux Rolling 2026.3，WSL2 内核 6.18.33.2-microsoft-standard-WSL2）。MongoDB 6.0+ 用 `mongosh` 代替老 `mongo` shell；本机是 `mongo` 7.0.14 shell。
- 前提：可达的 MongoDB 端口（本靶场 `127.0.0.1:27017`）；先无认证启动并种数据，再 `--auth` 重启做认证对比。
- 占位符：`<HOST>`、`<PORT>`、`<USER>`、`<PASSWORD>`、`<AUTHDB>`。
- 证据状态：靶场实测（`work/redteam/lab-20261227/raw/run4.txt` 第 2–226 行；`raw/run5.txt` 第 2–120 行）。

## 连接方式

```bash
# 版本
mongo --version
# 直连（无认证实例）
mongo --host <HOST> --port <PORT> --quiet --eval 'db.runCommand({ping:1})'
# 带认证的 URI：用户名:口令@主机:端口/默认库?authSource=认证库
mongo "mongodb://<USER>:<PASSWORD>@<HOST>:<PORT>/<AUTHDB>?authSource=<AUTHDB>" --quiet --eval 'db.getName()'
# 不带 authSource 时认证库默认是 URI 里的库路径；用户建在别的库时必然认证失败
```

实测（`run4.txt:2-15`）：`mongo v7.0.14`，无认证启动 `db.runCommand({ping:1})` 返回 `{ "ok" : 1 }`。认证开启后不带口令执行 `find` 返回（`run5.txt:55-69`）：

```text
"errmsg" : "Command find requires authentication",
"code" : 13, "codeName" : "Unauthorized"
rc=252
```

`listDatabases` 同样 `Command listDatabases requires authentication`（`run5.txt:70-76`）。错口令（`run5.txt:81-87`）：

```text
Error: Authentication failed. :
connect@src/mongo/shell/mongo.js:380:17
exiting with code 1
rc=1
```

判读：`authSource` 必须与用户建在的库一致——本靶场 `admin` 建在 `admin`，`app` 用 `readWrite@shop` 建在 `shop`；URI 里写 `appdb?authSource=shop` 才能用 `app` 登录。`run4.txt:165-170` 曾因把 `app` 的认证库写错而 `Authentication failed`。

## 认证后枚举

```bash
# 库、集合、索引、用户
mongo "<URI>" --quiet --eval 'db.adminCommand({listDatabases:1}).databases.map(d=>d.name)'
mongo "<URI>" --quiet --eval 'db.getCollectionNames()'
mongo "<URI>" --quiet --eval 'db.users.find({},{name:1,role:1}).forEach(printjson)'
mongo "<URI>" --quiet --eval 'db.getCollection("users").getIndexes()'
# 角色/用户（需要 userAdmin 或 root）
mongo "<URI>" --quiet --eval 'db.getUsers()'
```

实测（`run5.txt:77-80`、`run4.txt:59-77`）：`app` 经 URI 登录返回 `[ { "name" : "alice", "role" : "admin" } ]`；`admin` 登录 `listDatabases` 返回 `[ "admin", "config", "local", "shop" ]`。无认证时 `show dbs` 有 `admin,config,local,shop`（`run5.txt:31-42`）；集合 `orders`、`users`；文档结构：

```js
{ "_id": ObjectId("..."), "name": "alice", "passwd": "5f4dcc3b5aa765d61d8327deb882cf99", "role": "admin", "email": "..." }
```

索引只有 `_id_`（`run4.txt:77`）。判读：`db.getCollectionNames()` 与 `listDatabases` 都需要有库级读权限；`app` 只有 `shop` 的 `readWrite`，所以在别的库上 `insert` 报 `not authorized on other`（`run5.txt:88-107`）。

## 权限边界验证

```bash
# app 只有 shop 的 readWrite：确认写别的库被拒、创建用户被拒
mongo "<URI-app>" --quiet --eval 'db.getSiblingDB("other").x.insertOne({a:1})'
mongo "<URI-app>" --quiet --eval 'db.getSiblingDB("shop").createUser({user:"x",pwd:"x",roles:["readWrite"]})'
```

实测（`run5.txt:88-113`）：INSERT 报 `not authorized on other to execute command { insert: "x", ... }`，code 13；`createUser` 报 `not authorized on shop to execute command { createUser: "x", ... }`。判读：Mongo 的 `readWrite` 角色不含 `userAdmin`；只有 `root`/`userAdminAnyDatabase` 能建用户。

## 失败输出与下一分支

- `Command find requires authentication`（code 13）→ 实例开了 `--auth`；找凭据或在 `admin`/其它库试。
- `Error: Authentication failed.` → 口令错或 `authSource` 写错；确认用户所在库。
- `not authorized on <db> to execute command` → 角色权限不够；看 `db.getRoles()` 或试 `runCommand({connectionStatus:1})` 看当前用户。
- `MongoServerError: Authentication failed.` 出现在 `mongosh` 版 → 同义；`mongosh` 用 `mongodb://...` 语法。
- `connect ECONNREFUSED` → 端口未监听或 `bindIp` 不是该地址；查 `net.port`（`db.serverCmdLineOpts()`）。

## 对应检测观测

- `mongod` 日志（靶场 `/tmp/lab7/log/mongo.log`）在认证失败时记录 `"msg":"Failed to authenticate"`（`run4.txt:201-205`）；成功认证记 `"msg":"Successfully authenticated"`（`run5.txt:135`）。字段是 JSON 行，可用 `jq`/grep 检索。
- 未授权实例暴露的是全库数据；`net.bindIp`/`security.authorization` 是基线与检测重点。
- `listDatabases`、`getCollectionNames`、`getUsers` 等枚举命令在审计日志（`auditLog` 需企业版或外部代理）里可被识别。

## 来源与许可

- 命令来自 MongoDB 7.0.14 实测与 `mongo --help`、官方文档；MongoDB 为 SSPLv1（社区版）。Kali 包名 `mongodb-server-core`（1:7.0.14-0kali3）。
- 原始输出在 `work/redteam/lab-20261227/raw/run4.txt`、`raw/run5.txt`（本地）。机制原文见 [MongoDB/](../MongoDB/README.md)。
