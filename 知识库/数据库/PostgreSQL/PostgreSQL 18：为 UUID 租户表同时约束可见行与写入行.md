# PostgreSQL 18：为 UUID 租户表同时约束可见行与写入行

示例适用于 PostgreSQL 18。app.invoice 须已有 tenant_id uuid NOT NULL 列，由表所有者运行以下 DDL。app_runtime 须是受控应用角色，既非表所有者，也非超级用户，且没有 BYPASSRLS。表中不能有其他会放宽条件的 permissive 策略；表级 SELECT/INSERT/UPDATE 权限按需另授。

```sql
ALTER TABLE app.invoice ENABLE ROW LEVEL SECURITY;
-- 普通表所有者默认绕过 RLS；此设置也要求普通所有者服从策略。
-- 超级用户和 BYPASSRLS 角色仍不受此设置限制。
ALTER TABLE app.invoice FORCE ROW LEVEL SECURITY;
CREATE POLICY invoice_tenant ON app.invoice TO app_runtime
  -- true 允许缺失 setting 返回 NULL；空字符串同样变 NULL。
  -- 无上下文时等式不是 true，行不可见；格式错误的 UUID 会报错。
  USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
  -- 新插入/修改后的行也必须属于当前可信租户，防止只限制读取。
  WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
```

这些持久 DDL 会改变表的访问行为：启用 RLS，并强制普通表所有者也遵守策略。多个 permissive 策略可按 OR 合并，因此新增策略时须复查。具有 SQL 执行能力的同角色会话可以改写应用自定义 setting；本方案依赖可信服务端选定租户，且不向租户开放任意 SQL。setting 不能当作身份凭据。事务内的设置方法见[把连接池租户上下文限定在当前事务](PostgreSQL%2018：把连接池租户上下文限定在当前事务.md)。

出处：[PostgreSQL 18 Row Security Policies](https://www.postgresql.org/docs/18/ddl-rowsecurity.html)；[Configuration Settings Functions](https://www.postgresql.org/docs/18/functions-admin.html#FUNCTIONS-ADMIN-SET)。本地编写，未执行。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：受限角色只能读取、写入策略允许的行；可见行与插入或修改后的行都须满足同一租户 UUID 条件。缺失或空 setting 不匹配行，非法 UUID 报错。超级用户和 BYPASSRLS 角色不受此限制。本次未执行，未实测。

## 本地参考原文

- [PostgreSQL18管理函数：全文](../../参考资料/引用原文/PostgreSQL18管理函数/原文.html)
- [PostgreSQL行级安全：全文](../../参考资料/引用原文/PostgreSQL行级安全/原文正文.md)
