# MongoDB 连接与枚举（R-DB-12，含 R-KALI-164 补写）

- 服务：MongoDB ｜ 端口：27017/tcp（自定义 `<PORT>`） ｜ 动作：连接与认证、认证前后枚举、权限边界验证 ｜ 工具：`mongo` / `mongosh`、`mongosh` 交互 shell ｜ 适用系统与版本：MongoDB 7.0.x（`mongo` 旧 shell；6.0+ 以 `mongosh` 2.x 为主） ｜ 前提：端口可达；实例可能未开认证或已开 `--auth`，认证需知道用户所在库（`authSource`）；交互 shell 与 `--eval` 的参数不同 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<URI>`、`<URI_APP>`、`<USER>`、`<PASS>`、`<AUTHDB>` ｜ 证据状态：靶场实测（既有卡）/文档核对（R-KALI-164 补写；原 R-DB-12 段落保留原靶场实测）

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

## mongosh 交互式 shell（R-KALI-164 补写）

`mongosh --host <TARGET_IP> --port <PORT> -u <USER> --authenticationDatabase <AUTHDB> -p`
条件：需要进入 mongosh 交互式 shell、且不想把口令写在命令行时使用。
作用：`--host`/`--port` 指定目标（默认 localhost:27017），`-u` 用户名，`--authenticationDatabase` 指定用户所在库；`-p` 放在最后且不带值时会提示输入口令，避免出现在进程列表。
`show dbs`
条件：已进入 mongosh、需要列出当前账号可见的数据库时使用。
作用：`show dbs` 是 `show databases` 的别名，输出库名与大小；需要 `listDatabases` 权限，权限不足会报 not authorized。
`show collections`
条件：已 `use` 到目标库、需要列出集合时使用。
作用：`show collections`（别名 `show tables`）列出当前库集合；与 `db.getCollectionNames()` 返回一致，后者适合脚本。
`db.stats()`
条件：需要当前库的统计信息（集合数、对象数、数据/索引大小）时使用。
作用：`db.stats()` 返回当前数据库状态文档；统计其他库要先 `use` 或 `db.getSiblingDB("库名").stats()`。
`mongosh "<URI>" --quiet --eval 'show collections'`
条件：需要非交互执行 shell 命令、把结果用于脚本时使用。
作用：`--eval` 执行表达式并打印结果，`--quiet` 减少启动噪声；可多次 `--eval`（只打印最后一次结果），`--json=relaxed` 可把结果转成 Extended JSON。

## 参数核对与勘误（R-KALI-164）

- mongosh 连接参数：`--host` 缺省 localhost（副本集可写 `replSet/host1:port,host2:port`）、`--port` 缺省 27017、`--username/-u`、`--password/-p`、`--authenticationDatabase` 指定库名；不写认证库时用连接串里的库。
- 口令提示：把 `-p`/`--password` 放在最后一个参数且不带值，mongosh 会提示输入；直接写 `-p 口令` 会进入进程列表和 shell 历史，卡内不采用。
- `--eval` 接受 JavaScript 表达式，可给多个，只有最后一个结果打印；`--file/-f` 执行脚本文件；`--nodb` 不连接任何实例；`--norc` 不加载 `~/.mongoshrc.js`；`--quiet` 与 `--no-quiet` 控制启动信息。
- `show` 子命令：源码 `shell-api.ts` 的补全列表含 `databases`、`dbs`、`collections`、`tables`、`profile`、`users`、`roles`、`log`、`startupWarnings` 等；`show dbs` 与 `show databases` 等价，`show collections` 与 `show tables` 等价。
- 旧卡主体用 `mongo --eval`：MongoDB 6.0+ 默认不再附带旧 `mongo` shell，交互命令应改用 `mongosh`；两者参数名与输出格式不同（如认证库选项、错误文本），不要混用。
- `db.stats()` 只统计当前库；跨库枚举用 `db.getSiblingDB("库名")`，需要相应读权限。

## 补写失败分支与检测观测（R-KALI-164）

- `-p` 放在中间且不带值：会把下一个参数当口令或直接报错；把 `-p` 放到命令末尾触发提示。
- `Authentication failed`：口令错或 `--authenticationDatabase` 不是用户所在库；先确认用户建在 admin 还是业务库。
- `show dbs` 报 `not authorized on admin to execute command { listDatabases: 1 }`：账号没有 listDatabases 权限；改用已知库名直接 `use`。
- `show collections` 为空：当前库没有集合或 `use` 未生效；先 `db.getName()` 确认当前库。
- `db.stats()` 数字异常小：统计的是当前库而不是目标库；切换库或用 `getSiblingDB`。
- `--eval` 多语句只看到最后一个结果：这是 mongosh 的设计（只打印最后一次），需要全部输出时用 `--file` 脚本或合并成一个表达式。
- 检测观测：mongod 日志记录认证成功/失败与 `listDatabases` 等命令；交互 shell 与 `--eval` 在服务端看起来都是普通客户端连接，区别在本机进程参数与历史文件；口令只应通过提示输入，避免落盘。

## 来源与许可

- 命令来自 MongoDB 7.0.x 实测与 `mongo --help`、官方文档；MongoDB 为 SSPLv1（社区版），Kali 包名 `mongodb-server-core`。
- 机制原文见 [MongoDB/](../MongoDB/README.md)。
- 补写来源（R-KALI-164）：MongoDB 官方 mongosh 文档《Options》（`--host`、`--port`、`--username/-u`、`--password/-p`、`--authenticationDatabase`、`--eval`、`--file`、`--nodb`、`--quiet` 等）与《Shell Methods》（`db.stats()`），<https://www.mongodb.com/docs/mongodb-shell/reference/options/>、<https://www.mongodb.com/docs/mongodb-shell/reference/methods/>；`show` 子命令列表按上游 `mongodb-js/mongosh` 的 `packages/shell-api/src/shell-api.ts` 核对；取得 2026-12-31 UTC；仅静态核对，未连接任何 MongoDB 实例；MongoDB/mongosh 许可按上游（SSPL/Apache-2.0 组件），项目补写部分采用 MIT。
