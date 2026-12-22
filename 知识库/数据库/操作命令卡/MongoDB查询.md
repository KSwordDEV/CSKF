# MongoDB 查询、注入模式与权限边界（R-DB-13）

- 服务：MongoDB ｜ 端口：27017/tcp（自定义 `<PORT>`） ｜ 动作：查询与投影、操作符注入模式验证、认证前后权限边界核对 ｜ 工具：`mongo` / `mongosh` ｜ 适用系统与版本：MongoDB 7.0.x（`mongo`/`mongosh` shell；6.0+ 以 `mongosh` 为主） ｜ 前提：已有一个可认证账号（如对某库有 `readWrite`）；`$where`、`$regex` 等操作符只做只读验证 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<URI>`、`<URI_APP>`、`<USER>`、`<PASS>`、`<DB>`、`<AUTHDB>` ｜ 证据状态：靶场实测

## 基本查询与投影

`mongo "<URI>" --quiet --eval 'db.users.find({},{_id:0,name:1,role:1}).forEach(printjson)'`
条件：`<URI>` 为带认证的连接串（`mongodb://<USER>:<PASS>@<TARGET_IP>:<PORT>/<AUTHDB>?authSource=<AUTHDB>`），已认证且有集合读权限时使用。
作用：`find` 第一个参数是过滤条件、第二个是投影（`_id:0` 去掉 `_id`，只取 `name`/`role`），`forEach(printjson)` 逐条打印；`--quiet` 少打启动信息。
`mongo "<URI>" --quiet --eval 'db.users.countDocuments({})'`
条件：需要统计集合文档数量时使用。
作用：`countDocuments({})` 返回集合文档总数。
`mongo "<URI>" --quiet --eval 'db.users.find().sort({name:1}).limit(1).forEach(printjson)'`
条件：需要排序并限量取文档时使用。
作用：`sort({name:1})` 按 `name` 升序，`limit(1)` 只取一条。
`mongo "<URI>" --quiet --eval 'db.users.aggregate([{$group:{_id:"$role",n:{$sum:1}}}]).forEach(printjson)'`
条件：需要按字段分组统计时使用。
作用：`aggregate` 的 `$group` 按 `$role` 分组并用 `$sum:1` 计数，输出每个取值的文档数。

判读：正常返回文档数组，每行一个 JSON 文档；`passwd` 等字段常为 32 位十六进制 MD5 散列，可作为口令算法与弱口令判断线索。

## 查询操作符与注入模式（只读验证）

`mongo "<URI>" --quiet --eval 'db.users.find({name:{$ne:null}},{name:1,_id:0}).forEach(printjson)'`
条件：验证「参数被拼进查询条件」时操作符能否改变结果集。
作用：`$ne:null` 匹配存在且非空的字段，用于观察条件是否被放大为恒真。
`mongo "<URI>" --quiet --eval 'db.users.find({name:{$gt:""}},{name:1,_id:0}).forEach(printjson)'`
条件：同上，验证字符串类型比较操作符注入。
作用：`$gt:""` 匹配任意非空字符串，与 `$ne:null` 一样可让条件恒真、返回全部文档。
`mongo "<URI>" --quiet --eval 'db.users.find({name:{$regex:"^al"}},{name:1,_id:0}).forEach(printjson)'`
条件：需要按前缀模糊匹配枚举字段值时使用。
作用：`$regex` 做正则匹配，`^al` 只命中以 `al` 开头的文档。
`mongo "<URI>" --quiet --eval 'db.users.find({$where:"this.role==\"admin\""},{name:1,_id:0}).forEach(printjson)'`
条件：验证服务端是否允许 `$where` 执行 JavaScript 时使用。
作用：`$where` 在服务端运行 JS 表达式过滤文档，返回满足条件的文档。
`mongo "<URI>" --quiet --eval 'db.adminCommand({getParameter:1, enableScripting:1})'`
条件：想查询 `enableScripting` 参数是否可读时使用。
作用：`adminCommand` 调 `getParameter`；7.0 起该选项名返回 `ok: 0`、`errmsg: no option found to get`、`code: 72`、`codeName: InvalidOptions`，**不能据此判定脚本已禁用**。

判读：`$ne:null`、`$gt:""` 用在参数注入场景可让本应只返回一条的条件恒真、返回全部记录；`$where` 在 7.0 默认仍允许多数简单 JS（返回匹配文档），判断脚本开关要直接试 `$where` 或看 `security.javascriptEnabled`（`getCmdLineOpts` 的 parsed 字段或配置文件）。

`mongo "<URI>" --quiet --eval 'db.adminCommand({getCmdLineOpts:1})'`
条件：需要看服务端启动参数与 `security.javascriptEnabled` 等配置时使用。
作用：`getCmdLineOpts` 返回解析后的启动配置，用于确认脚本与安全相关开关。

## 认证前后与权限边界

`mongo --host <TARGET_IP> --port <PORT> --quiet --eval 'db.users.find({})'`
条件：未认证状态下验证是否被要求认证。
作用：不带凭据直接 `find`，实例开启 `--auth` 时返回 `Command find requires authentication`（code 13）。
`mongo "<URI_APP>" --quiet --eval 'db.getSiblingDB("other").x.find()'`
条件：`<URI_APP>` 为仅被授予某库 `readWrite` 的账号，验证跨库读边界。
作用：`getSiblingDB("other")` 切到其他库，无权限时返回 `not authorized on other`（code 13）。
`mongo "<URI_APP>" --quiet --eval 'db.getSiblingDB("other").x.insertOne({a:1})'`
条件：验证跨库写边界时使用；只写一条无意义文档。
作用：`insertOne` 在无权限库上被拒，返回 `not authorized on other to execute command { insert: "x", ... }`。
`mongo "<URI_APP>" --quiet --eval 'db.serverStatus()'`
条件：验证非特权用户能否读取实例状态时使用。
作用：`serverStatus` 对非特权用户多被拒或返回空。

判读：认证成功后 `$where` 与 `$regex` 是否可用取决于服务端 `security.javascriptEnabled`（7.0 默认 true，8.0 起有变化）；以上只是查询层面的注入面。

## 失败输出与下一分支

- `Command find requires authentication` → 需认证；走 [MongoDB连接.md](MongoDB连接.md)。
- `unauthorized` / `not authorized on <DB>` → 角色范围不够。
- `TypeError: ... is not a function` → shell 版本或语法不匹配（`mongo` shell 与 `mongosh` 有 API 差异）。
- `Location15959 the match filter must be an expression in an object` → 过滤条件写成了非对象（如 `undefined`）；传 `{}`。
- `no option found to get`（code 72）→ 该 `getParameter` 选项在当前版本不存在；换别的方法验证。

## 对应检测观测

- `$where` 和 `$regex` 查询在 `mongod` 慢日志（默认不开）与客户端日志里可被检索；服务端审计（企业版 `auditLog`）记录 CRUD 操作用户、库与集合。
- 大量 `listDatabases`、跨库 `find` 属于枚举；`runCommand({connectionStatus:1})` 可看当前认证角色。
- MongoDB 默认没有慢日志落盘；若开了 `--profile`，`system.profile` 集合里有命令级记录。

## 来源与许可

- 命令来自 MongoDB 7.0.x 实测与官方查询文档；MongoDB 为 SSPLv1（社区版）。
