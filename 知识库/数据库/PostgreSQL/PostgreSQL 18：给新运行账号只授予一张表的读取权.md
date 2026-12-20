# PostgreSQL 18：给新运行账号只授予一张表的读取权

示例适用于 PostgreSQL 18，由具有相应角色管理和对象授权权限的管理员在目标库执行。两个角色须尚不存在，app 模式与 app.inventory 表须已存在；应用身份认证由部署流程另行配置。

```sql
-- 权限组不登录；它只承接下方明确授予的对象权限。
CREATE ROLE inventory_reader NOLOGIN;
-- 新运行角色不担任对象所有者，不授予创建库/角色或绕过行策略的属性。
CREATE ROLE inventory_runtime LOGIN INHERIT
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
-- USAGE 允许解析模式内对象，SELECT 只授给指定表；不使用 ALL TABLES。
GRANT USAGE ON SCHEMA app TO inventory_reader;
GRANT SELECT ON TABLE app.inventory TO inventory_reader;
-- 登录账号通过组继承本卡权限；后续撤组可撤回这一条授权路径。
GRANT inventory_reader TO inventory_runtime;
```

执行会持久创建两个角色并修改权限。PUBLIC、其他组及后续授权仍须单独核对；撤销组成员关系不会消除其他授权路径。

出处：[PostgreSQL 18 CREATE ROLE](https://www.postgresql.org/docs/18/sql-createrole.html)，Parameters 与角色属性说明；[Schemas / Privileges](https://www.postgresql.org/docs/18/ddl-schemas.html#DDL-SCHEMAS-PRIV)。本卡为本地编写的组合示例，未执行。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：新角色仅从本示例取得指定表的 SELECT 和模式的 USAGE 权限，未获授写入权限。在既有数据库连接权限和认证允许时，新账号可以读取该表。本次未执行，也未连接数据库实测。

## 本地参考原文

- [PostgreSQL模式与搜索路径：全文](../../参考资料/引用原文/PostgreSQL模式与搜索路径/原文正文.md)
- [PostgreSQL创建角色：全文](../../参考资料/引用原文/PostgreSQL创建角色/原文正文.md)
