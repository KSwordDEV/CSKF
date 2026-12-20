# SQLi 回归：同时断言普通值、引号值和实验输入

用 Python 3.11+ 标准库建立内存表，分别查询普通书名、带单引号的书名和固定实验字符串。测试只创建内存数据，用来检查值绑定是否保留正常查询能力。

```python
import sqlite3
with sqlite3.connect(":memory:") as db:
    db.execute("CREATE TABLE books (id INTEGER PRIMARY KEY, title TEXT)")
    db.executemany("INSERT INTO books VALUES (?, ?)", [(1, "Alpha"), (2, "O'Reilly")])
    # 与服务端修复保持同一查询形状；所有输入只走值绑定。
    def lookup(title):
        return db.execute("SELECT id FROM books WHERE title = ?", (title,)).fetchall()
    assert lookup("Alpha") == [(1,)]  # 普通搜索仍可用。
    assert lookup("O'Reilly") == [(2,)]  # 合法单引号无需删除或手工加反斜杠。
    assert lookup("' OR 1=1 -- ") == []  # 实验输入无法扩大集合。
    print("3 checks passed")
```

预期三个断言通过并输出 `3 checks passed`：普通书名与合法引号书名都能找到，实验输入不能扩大结果集合。断言只覆盖当前查询形状；新增动态排序或过滤拼接点时要补相应测试。对应实现见[把书名作为绑定值传入](SQLi%20修复：把书名作为绑定值传入.md)。

机制来源：[Python sqlite3 参数绑定](https://docs.python.org/3.11/library/sqlite3.html#how-to-use-placeholders-to-bind-values-in-sql-queries)。库内原创示例 v1；示例未执行。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

## 本地参考原文

- [Python的SQLite接口：全文](../../参考资料/引用原文/Python的SQLite接口/原文正文.md)
