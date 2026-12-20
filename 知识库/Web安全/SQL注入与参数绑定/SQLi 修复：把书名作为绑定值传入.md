# SQLi 修复：把书名作为绑定值传入

这个 Python 3.11+ 标准库示例在内存中建立书目表，再将字符串书名作为绑定值传入。输入沿用本地实验字符串，SQL 文本不再跟着输入变化。

```python
import sqlite3
with sqlite3.connect(":memory:") as db:
    db.execute("CREATE TABLE books (id INTEGER PRIMARY KEY, title TEXT)")
    db.executemany("INSERT INTO books VALUES (?, ?)", [(1, "Alpha"), (2, "Beta")])
    user_title = "' OR 1=1 -- "
    # ? 只占据值的位置；SQL 文本在输入进入前已经固定。
    # 元组末尾的逗号使单个字符串成为一个绑定参数，避免逐字符解释参数序列。
    rows = db.execute("SELECT id, title FROM books WHERE title = ?", (user_title,)).fetchall()
    print(rows)
```

预期返回 `[]`，因为表内没有字面书名 `' OR 1=1 -- `。`?` 只对应数据值；表名、列名与排序关键字要由应用侧固定映射。检查正常查询能力的断言见[普通值、引号值和实验输入回归](SQLi%20回归：同时断言普通值、引号值和实验输入.md)。

机制来源：[Python sqlite3 占位符绑定值](https://docs.python.org/3.11/library/sqlite3.html#how-to-use-placeholders-to-bind-values-in-sql-queries)。库内原创示例 v1；示例未执行。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

此写法适用于同类 SQLite 数据值查询。

## 本地参考原文

- [Python的SQLite接口：全文](../../参考资料/引用原文/Python的SQLite接口/原文正文.md)
