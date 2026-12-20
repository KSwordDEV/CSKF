在 Node.js 22+、Express 5、node-postgres 8 中，将分类作为绑定值传给查询。先初始化 `app`、`pool` 和 `catalog` 表，并由统一错误处理器处理异常。示例请求为 `GET /catalog?category=books`，路由只读数据库。

```javascript
// Express 5 路由片段；pool 是已配置的 node-postgres 连接池。
app.get('/catalog', async (req, res) => {
  // 查询串可能是数组或对象；只接收单个、有长度上限的字符串。
  const category = req.query.category;
  if (typeof category !== 'string' || category.length > 80) return res.sendStatus(400);
  // $1 对应 values[0]；published 条件固定在程序里，不受输入控制。
  const sql = 'SELECT id, title FROM catalog WHERE published = true AND category = $1';
  const result = await pool.query(sql, [category]);
  res.json(result.rows);
});
```

列名、表名和排序方向不能靠值占位符替代；本例没有开放这些输入。参考 OWASP Parameterized Queries，另写为 JavaScript 片段：https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html#parameterized-queries 。

库内保留的[SQL 注入防护原文](SQL注入防护速查/原文.md)可离线阅读；固定快照的版本与许可见其文末。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期 `category` 中的单引号或 OR 只改变绑定值，`published` 条件保持原样。代码未执行。

相关阅读：

- [SQLi：在本地目录查询中对比普通值与恒真输入](SQLi：在本地目录查询中对比普通值与恒真输入.md)

## 本地参考原文

- [OWASP参数化SQL防注入：全文](../../参考资料/引用原文/OWASP参数化SQL防注入/原文.html)
