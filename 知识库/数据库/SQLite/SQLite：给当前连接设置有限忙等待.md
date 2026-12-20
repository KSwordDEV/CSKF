# SQLite：给当前连接设置有限忙等待

```sql
-- 在连接初始化时配置，单位毫秒；1500 是示例延迟预算，需按请求 SLO 调整。
-- 同一连接只有一个 busy handler，会覆盖先前已安装的 busy handler。
PRAGMA busy_timeout = 1500;
-- 回读应为 1500，避免把驱动自己的 timeout 单位与此处毫秒混用。
PRAGMA busy_timeout;
```

适用于 SQLite 3，驱动须允许执行 PRAGMA busy_timeout。应按目标连接的延迟预算逐连接设置，示例为 1500 毫秒。设置会覆盖当前连接的 busy handler，可能增加锁冲突时的响应延迟；设为 0 则关闭忙等待。它不限制查询执行总时长，也不保证所有锁冲突都等待足额时间或成功。应用仍须保留错误处理、控制写事务持续时间，不能在未确认事务状态时重放整个写请求。

出处：[SQLite C Interface / sqlite3_busy_timeout](https://www.sqlite.org/c3ref/busy_timeout.html)；[PRAGMA busy_timeout](https://www.sqlite.org/pragma.html#pragma_busy_timeout)。本地编写配置片段，未制造锁竞争或连接数据库。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：回读 busy_timeout 为 1500；连接在适用的锁竞争中使用忙等待处理器，预算耗尽仍可能返回 SQLITE_BUSY。本次未连接数据库或制造锁竞争，未实测。

## 本地参考原文

- [SQLite忙等待超时接口：全文](../../参考资料/引用原文/SQLite忙等待超时接口/原文.html)
- [SQLite编译配置接口：全文](../../参考资料/引用原文/SQLite编译配置接口/原文正文.md)
