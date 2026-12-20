# SQLite：每条新连接在事务开始前启用外键检查

适用于 SQLite 3.7.16+，构建时须保留外键和触发器支持，目标库须已有实际外键定义。以下语句在每条新连接初始化、尚无活动事务时执行。

```sql
-- 这是连接级设置；池中每条新连接都要初始化，不能只在建表时设置一次。
PRAGMA foreign_keys = ON;
-- 必须得到一行 1；无行结果可能表示构建不支持，不能当成已启用。
PRAGMA foreign_keys;
-- 另查历史数据：开启 enforcement 不会自动补修已有违规记录。
-- 结果每行标出一处外键问题；没有结果只表示这次检查未发现违规。
PRAGMA foreign_key_check;
```

在活动多语句事务中切换 foreign_keys 不会报错，但没有效果，因此必须放在 BEGIN 之前。生产连接初始化时，可检查查询结果是否为 1，否则拒绝提供服务。语句会切换当前连接的约束行为并读取检查结果，不修改业务行，也不修复旧数据；大库运行 foreign_key_check 时须安排检查窗口。

出处：[SQLite Foreign Key Support / Enabling Foreign Key Support](https://www.sqlite.org/foreignkeys.html#fk_enable)；[PRAGMA foreign_key_check](https://www.sqlite.org/pragma.html#pragma_foreign_key_check)。本地编写，未执行 SQLite 语句。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：foreign_keys 查询返回 1；foreign_key_check 返回违规明细或空结果。没有外键定义时得到空结果，不能说明所有业务约束都完整。本次未执行 SQLite 语句，未实测。

## 本地参考原文

- [SQLite编译配置接口：全文](../../参考资料/引用原文/SQLite编译配置接口/原文正文.md)
- [SQLite外键约束：全文](../../参考资料/引用原文/SQLite外键约束/原文正文.md)
