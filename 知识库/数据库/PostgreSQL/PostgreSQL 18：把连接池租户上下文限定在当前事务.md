# PostgreSQL 18：把连接池租户上下文限定在当前事务

示例适用于 PostgreSQL 18，客户端驱动须支持参数绑定和显式事务。可信后端从认证、授权结果确定 tenantId；它须是合法 UUID 字符串，不能采用客户端声称的租户。app.invoice 须已配置相应的租户 RLS 策略，整个事务使用同一数据库连接。

```sql
BEGIN;
-- $1 是驱动绑定参数，值来自服务端授权结果；不能用字符串拼接。
-- true 表示仅当前事务有效，不能改成 false 的会话级设置。
SELECT set_config('app.tenant_id', $1, true);
-- 租户设置与业务读取必须在上方 BEGIN 和下方 COMMIT 之间。
SELECT invoice_id, tenant_id FROM app.invoice;
COMMIT;
```

这段 SQL 展示驱动的调用顺序，会在事务内设置配置并读取数据；不能把未绑定的 $1 直接粘贴到普通 SQL 控制台。局部设置不会清除历史会话级值，应用须保证池内连接无预置租户。错误分支须先 ROLLBACK 再归还连接，不能依赖归还连接自动清理。使用事务池时，也须保证事务内连接到同一后端；不能把 set_config 放在自动提交的独立语句里。

出处：[PostgreSQL 18 set_config / current_setting](https://www.postgresql.org/docs/18/functions-admin.html#FUNCTIONS-ADMIN-SET)。本地编写调用配方，未连接驱动或数据库。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：set_config 的租户值只在当前事务覆盖会话值；事务结束后，局部设置撤销并恢复先前值。本次未连接驱动或数据库，未实测。

## 本地参考原文

- [PostgreSQL18管理函数：全文](../../参考资料/引用原文/PostgreSQL18管理函数/原文.html)
