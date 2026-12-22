# MongoDB 查询、注入模式与权限边界（R-DB-13）

- 适用系统与版本：Linux；实测 MongoDB 7.0.14（Kali GNU/Linux Rolling 2026.3，WSL2）。
- 前提：靶场 `app` 用户（`readWrite@shop`）已认证；库 `shop`，集合 `users`（2 条文档）。
- 占位符：`<HOST>`、`<PORT>`、`<USER>`、`<PASSWORD>`、`<AUTHDB>`。
- 证据状态：靶场实测（`work/redteam/lab-20261227/raw/run5.txt` 第 54–132 行；`raw/run4.txt` 第 55–110 行）。

## 基本查询与投影

```bash
# find：过滤条件 + 投影（第二个参数只取字段）
mongo "<URI>" --quiet --eval 'db.users.find({},{_id:0,name:1,role:1}).forEach(printjson)'
# 计数、排序、限制
mongo "<URI>" --quiet --eval 'db.users.countDocuments({})'
mongo "<URI>" --quiet --eval 'db.users.find().sort({name:1}).limit(1).forEach(printjson)'
# 聚合
mongo "<URI>" --quiet --eval 'db.users.aggregate([{$group:{_id:"$role",n:{$sum:1}}}]).forEach(printjson)'
```

实测（`run4.txt:74-77`）：`alice`、`bob` 各一条；`aggregate` 按 `role` 分组输出 `admin:1, user:1`；索引 `_id_`。`run4.txt:55-73` 展示完整文档字段（`name`/`passwd`/`role`/`email`）；`passwd` 是 MD5 十六进制（`f91ad754...`）。

## 查询操作符与注入模式（只读验证）

```bash
# 操作符：$ne 匹配存在且非空的字段；$gt "" 匹配任意字符串
mongo "<URI>" --quiet --eval 'db.users.find({name:{$ne:null}},{name:1,_id:0}).forEach(printjson)'
mongo "<URI>" --quiet --eval 'db.users.find({name:{$gt:""}},{name:1,_id:0}).forEach(printjson)'
# 正则匹配
mongo "<URI>" --quiet --eval 'db.users.find({name:{$regex:"^al"}},{name:1,_id:0}).forEach(printjson)'
# $where 运行 JavaScript；看服务端是否允许脚本
mongo "<URI>" --quiet --eval 'db.users.find({$where:"this.role==\"admin\""},{name:1,_id:0}).forEach(printjson)'
mongo "<URI>" --quiet --eval 'db.adminCommand({getParameter:1, enableScripting:1})'
```

实测（`run5.txt:114-131`）：

```text
-- operator in query: find({name: {$ne: null}}) --
[ { "name" : "alice" }, { "name" : "bob" } ]
-- type confusion: find({name: {$gt: ""}}) --
[ { "name" : "alice" }, { "name" : "bob" } ]
-- $where disabled? server default --
{
	"ok" : 0,
	"errmsg" : "no option found to get",
	"code" : 72,
	"codeName" : "InvalidOptions"
}
```

判读：`$ne:null`、`$gt:""` 用于「参数注入」时可以让条件恒真（本来该只返回一条的记录全返回）；`$where` 在 7.0 默认仍允许多数简单 JS（`run5.txt:114-115` 显示 `db.users.find({$where:"this.role==\"admin\""})` 返回 1 条），但 `getParameter enableScripting` 这个 API 在 7.0 里不再提供（返回 `no option found to get`），**不能凭这一条判定脚本已禁用**——要直接试 `$where` 或看 `security.javascriptEnabled`（`db.adminCommand({getCmdLineOpts:1})` 的 parsed 字段或配置文件）。`$regex` 命中 `alice`（`run5.txt:116-117`）。

```bash
# 看服务端启动参数与 javascriptEnabled
mongo "<URI>" --quiet --eval 'db.adminCommand({getCmdLineOpts:1})'
```

## 认证前后与权限边界

```bash
# 未认证：find / listDatabases 均被拒（code 13 Every command requires auth）
mongo --host <HOST> --port <PORT> --quiet --eval 'db.users.find({})'
# app 只能读 shop；读/写 other 被拒
mongo "<URI-app>" --quiet --eval 'db.getSiblingDB("other").x.find()'
mongo "<URI-app>" --quiet --eval 'db.getSiblingDB("other").x.insertOne({a:1})'
# serverStatus 对非特权用户多半被拒或为空
mongo "<URI-app>" --quiet --eval 'db.serverStatus()'
```

实测（`run5.txt:88-119`）：跨库写入 `not authorized on other`（code 13）；`app.serverStatus()` 返回空（无输出）；`$where` 与 `$regex` 在 `app` 上可用（`$where` 返回 2）。判读：即使认证成功，可用的$where 程度取决于服务端 `security.javascriptEnabled` 设置（7.0 默认 true，8.0 起有变化）；文档里给出的只是「查询层面」的注入面。

## 失败输出与下一分支

- `Command find requires authentication` → 需认证；走 [MongoDB连接.md](MongoDB连接.md)。
- `unauthorized` / `not authorized on <db>` → 角色范围不够。
- `TypeError: ... is not a function` → shell 版本/语法不匹配（7.0 的 `mongo` shell 与 `mongosh` 有 API 差异）。
- `Location15959 the match filter must be an expression in an object` → 过滤条件写成了非对象（如 `undefined`）；传 `{}`。
- `no option found to get`（code 72）→ 该 `getParameter` 选项在当前版本不存在；换别的方法验证。

## 对应检测观测

- `$where` 和 `$regex` 查询在 `mongod` 慢日志（默认不开）与客户端日志里可被检索；服务端审计（企业版 `auditLog`）记录 CRUD 操作用户/库/集合。
- 大量 `listDatabases`、跨库 `find` 属于枚举，`runCommand({connectionStatus:1})` 可看当前认证角色。
- Mongo 默认没有慢日志落盘；若开了 `--profile`，`system.profile` 集合里有命令级记录。

## 来源与许可

- 命令来自 MongoDB 7.0.14 实测与官方查询文档；MongoDB 为 SSPLv1（社区版）。
- 原始输出在 `work/redteam/lab-20261227/raw/run4.txt`、`raw/run5.txt`（本地）。
