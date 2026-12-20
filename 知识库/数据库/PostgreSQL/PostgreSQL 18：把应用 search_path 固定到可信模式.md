# PostgreSQL 18：把应用 search_path 固定到可信模式

示例适用于 PostgreSQL 18。appdb、app 模式与 app_runtime 须已存在；管理员须有权修改角色默认值及模式权限，并已连接 appdb，以下语句均在该数据库中执行。app 的所有者必须可信，运行角色不能拥有该模式。

```sql
-- 禁止 PUBLIC 与运行角色直接在 app 创建同名对象。
-- 如运行角色从其他组继承 CREATE，必须另撤该授权；此句不会消除继承路径。
REVOKE CREATE ON SCHEMA app FROM PUBLIC, app_runtime;
-- pg_catalog 明确在前；pg_temp 放末尾，避免临时关系/类型优先于 app。
-- 这是该角色在该库后续会话的默认值，不改写连接池已经建立的会话。
-- IN DATABASE appdb 只指定默认值的适用数据库，不切换当前连接。
ALTER ROLE app_runtime IN DATABASE appdb
  SET search_path = pg_catalog, app, pg_temp;
```

执行会撤销对 app 的直接 CREATE 授权，并改变后续会话的默认 search_path。业务 SQL 仍应优先写 app.table_name；当前角色可自行调整会话设置，因此 search_path 不能充当授权边界。PostgreSQL 15 起，新建数据库的 public 默认权限有变化；对升级库、自定义模板，以及 15 及以前版本的历史配置，须核对实际权限，不能假定已收紧。执行后，应在新会话核对 SHOW search_path，并审查继承组、模式所有者和 CREATE 权限。

出处：[PostgreSQL 18 Schemas / The Schema Search Path、Usage Patterns](https://www.postgresql.org/docs/18/ddl-schemas.html#DDL-SCHEMAS-PATH)。本卡为本地编写，未执行。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：后续适用的新会话默认路径为 pg_catalog, app, pg_temp，不搜索 public。现有连接、继承授权和运行角色自行 SET 不受此默认值强制限制。本次未执行，未实测。

## 本地参考原文

- [PostgreSQL模式与搜索路径：全文](../../参考资料/引用原文/PostgreSQL模式与搜索路径/原文正文.md)
