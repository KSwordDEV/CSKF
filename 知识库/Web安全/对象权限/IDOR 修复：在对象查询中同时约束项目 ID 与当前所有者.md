在 Node.js 22+、Express 5、node-postgres 8 的项目读取接口中，把对象 ID 与当前用户一起放入查询条件。先配置认证中间件、`req.user`、连接池和 `projects` 表；`projects.id` 为 int，`owner_id` 为用户标识。

```javascript
// Express 5；认证中间件先设置 req.user.id，pool 为 PostgreSQL 连接池。
app.get('/projects/:id', async (req, res) => {
  // 只接受最多 9 位正十进制 ID，避免数组、符号和超大数进入业务。
  if (!/^[1-9][0-9]{0,8}$/.test(req.params.id)) return res.sendStatus(400);
  // owner_id 来自可信身份；查询条件同时限制对象和访问者。
  const result = await pool.query(
    'SELECT id, title FROM projects WHERE id = $1 AND owner_id = $2',
    [req.params.id, req.user.id]
  );
  // 不存在和不归当前用户都返回 404，且不提前输出对象内容。
  if (result.rows.length === 0) return res.sendStatus(404);
  res.json(result.rows[0]);
});
```

该规则只实现“单一所有者可读”；共享项目、租户管理员等需要单独的权限谓词。参考 Verifying access controls 与 Mitigation 的按用户作用域查询例子，代码另写：https://cheatsheetseries.owasp.org/cheatsheets/Insecure_Direct_Object_Reference_Prevention_Cheat_Sheet.html#mitigation 。

对应的库内材料见[对象权限防护原文](对象权限防护速查/原文.md)，固定快照的版本与许可保留在文末。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

查询只读数据库，只返回 `id` 和 `title`。预期 A 请求 B 的项目时查不到结果并返回 404；客户端修改 `owner_id` 不参与权限判断。代码未执行。

相关阅读：

- [IDOR：在测试会话 A 中请求 A、B 两个固定对象](IDOR：在测试会话%20A%20中请求%20A、B%20两个固定对象.md)

## 本地参考原文

- [OWASP对象直接引用防护：全文](../../参考资料/引用原文/OWASP对象直接引用防护/原文正文.md)
