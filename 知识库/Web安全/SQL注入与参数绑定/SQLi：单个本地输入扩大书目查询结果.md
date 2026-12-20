# SQLi：单个本地输入扩大书目查询结果

这个 Python 3.11+ 脚本自带建表步骤，只在进程内建立两条合成书目，没有外部连接。与[普通值的拼接查询基线](SQLi：在内存%20SQLite%20中观察拼接查询.md)对照时，只需看输入如何改变 SQL 的条件边界。

```python
import sqlite3
with sqlite3.connect(":memory:") as db:
    db.execute("CREATE TABLE books (id INTEGER PRIMARY KEY, title TEXT)")
    db.executemany("INSERT INTO books VALUES (?, ?)", [(1, "Alpha"), (2, "Beta")])
    # 开头单引号结束字符串，OR 1=1 使条件恒真；-- 后的空格便于识别注释起点。
    # 仅把此固定值送给本卡创建的进程内数据库。
    user_title = "' OR 1=1 -- "
    sql = "SELECT id, title FROM books WHERE title = '" + user_title + "'"
    rows = db.execute(sql).fetchall()
    print(sql)  # 尾部由应用补上的单引号已落入 SQLite 行注释。
    print(sorted(rows))  # 显式排序，避免把未声明 ORDER BY 的顺序当作保证。
```

预期查询返回两条合成书目。判断依据是结果集合扩大；SQL 语法报错只能说明输入进入了某个错误分支。修复见[书名值绑定](SQLi%20修复：把书名作为绑定值传入.md)，测试见[参数绑定回归](SQLi%20回归：同时断言普通值、引号值和实验输入.md)。

机制来源：[SQLite 行注释语法](https://www.sqlite.org/lang_comment.html)、[Python sqlite3 参数绑定](https://docs.python.org/3.11/library/sqlite3.html#how-to-use-placeholders-to-bind-values-in-sql-queries)。库内原创示例 v1；示例未执行。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

查询只读取脚本建立的合成书目。

## 本地参考原文

- [SQLite注释语法：全文](../../参考资料/引用原文/SQLite注释语法/原文.html)
- [Python的SQLite接口：全文](../../参考资料/引用原文/Python的SQLite接口/原文正文.md)
