这段路由用于 Node.js 22+、Express 5。先安装登录认证、可信服务端会话、表单解析和令牌签发中间件，再注册路由；`profiles.rename` 由业务实现。请求携带 `displayName` 和 `csrfToken`，只有全部校验通过才修改当前测试用户的显示名。

```javascript
// Express 5；会话、URL 编码正文和服务端 CSRF 令牌签发中间件已先安装。
app.post('/profile/display-name', async (req, res) => {
  // 固定部署来源，不能从客户端 Host / 转发头临时拼出可信来源。
  if (req.get('Origin') !== 'http://127.0.0.1:8000') return res.sendStatus(403);
  // 令牌由成熟中间件创建并放入本会话；缺失或非字符串均拒绝。
  const supplied = req.body?.csrfToken;
  if (typeof req.session.csrfToken !== 'string' || !req.session.csrfToken) return res.sendStatus(403);
  if (typeof supplied !== 'string' || supplied !== req.session.csrfToken) return res.sendStatus(403);
  if (typeof req.body.displayName !== 'string' || req.body.displayName.length > 80) return res.sendStatus(400);
  // 用户身份只取自已认证会话，不使用正文中的 userId。
  await profiles.rename(req.session.userId, req.body.displayName);
  res.sendStatus(204);
});
```

来源固定为 `http://127.0.0.1:8000`，生产部署应替换为 HTTPS 正式来源。此策略也会拒绝没有 Origin 的客户端；非浏览器 API 需要单独确定认证与调用策略。

代码根据 Synchronizer Token Pattern 与来源校验另写：https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html#synchronizer-token-pattern 。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期来自 8001 或缺少令牌的请求返回 403，同源合法表单可返回 204。片段未执行。

相关阅读：

- [CSRF：用另一个本地端口提交 toy 状态修改表单](CSRF：用另一个本地端口提交%20toy%20状态修改表单.md)

## 本地参考原文

- [OWASP跨站请求伪造防护：全文](../../参考资料/引用原文/OWASP跨站请求伪造防护/原文正文.md)
