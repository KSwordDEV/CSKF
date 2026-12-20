# SQLi：在内存 SQLite 中观察拼接查询

用 Python 3.11+ 标准库运行的独立示例，只创建进程内 SQLite 数据库和两条合成书目。先用普通输入 `Alpha` 同时观察查询文本与结果，建立后续对照的基线；连接关闭后内存数据库释放。

```python
import sqlite3
# :memory: 随连接关闭而释放，避免向用户已有数据库插入测试数据。
with sqlite3.connect(":memory:") as db:
    db.execute("CREATE TABLE books (id INTEGER PRIMARY KEY, title TEXT)")
    db.executemany("INSERT INTO books VALUES (?, ?)", [(1, "Alpha"), (2, "Beta")])
    # 这里模拟搜索框输入；当前普通值用于建立返回一行的基线。
    user_title = "Alpha"
    # 实验缺陷位于字符串拼接：输入进入 SQL 文本，后续会被 SQL 解析器解释。
    sql = "SELECT id, title FROM books WHERE title = '" + user_title + "'"
    print(sql)  # 同时观察生成语句，便于对照谓词边界。
    print(db.execute(sql).fetchall())
```

预期打印含 `title = 'Alpha'` 的查询及 `[(1, 'Alpha')]`。对照示例[单个本地输入扩大书目查询结果](SQLi：单个本地输入扩大书目查询结果.md)保留同一结构，只替换输入；修复见[把书名作为绑定值传入](SQLi%20修复：把书名作为绑定值传入.md)。

机制来源：[Python sqlite3：参数占位符与字符串操作风险](https://docs.python.org/3.11/library/sqlite3.html#how-to-use-placeholders-to-bind-values-in-sql-queries)。库内原创示例 v1；示例未执行。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

## 本地参考原文

- [Python的SQLite接口：全文](../../参考资料/引用原文/Python的SQLite接口/原文正文.md)
