在 Node.js 22+、Express 5 的实验导入接口中，让客户端选择业务键，由服务器映射完整地址。示例输入为 `GET /import?source=marker`，不再使用旧 `url` 参数。9001 必须是实验者控制的标记服务，无动态跳转，响应固定且很小。

```javascript
// Node.js 22+、Express 5；示例只允许访问专用的 loopback 标记服务。
const destinations = new Map([['marker', 'http://127.0.0.1:9001/marker']]);
app.get('/import', async (req, res) => {
  // 完整地址在服务器配置中；客户端只能选择一个已知业务键。
  const target = destinations.get(req.query.source);
  if (!target) return res.sendStatus(400);
  // redirect:error 拒绝 3xx，防止固定入口再跳往另一个地址；1 秒限制等待。
  const upstream = await fetch(target, { redirect: 'error', signal: AbortSignal.timeout(1000) });
  if (!upstream.ok) return res.sendStatus(502);
  // 标记服务由实验者控制且响应固定为短文本；本例不作任意大小的文件导入。
  res.type('text/plain').send(await upstream.text());
});
```

错误和超时由统一错误处理器映射为 502。此处只覆盖固定 IP、固定小响应的实验业务；生产目标使用域名时，还需在连接时落实 DNS/IP 与出口限制。

代码根据 Case 1 与禁用自动重定向的建议另写：https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html#case-1-application-can-send-request-only-to-identified-and-trusted-applications 。

可离线查阅库内的[SSRF 防护原文](SSRF防护速查/原文.md)，版本和许可见其文末。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

每次调用最多请求一个固定上游，不做持久化导入。预期未知业务键返回 400，任意 URL 输入不能改变目标，3xx 不会被跟随。代码未执行。

相关阅读：

- [SSRF：让本地导入接口访问专用标记服务](SSRF：让本地导入接口访问专用标记服务.md)

## 本地参考原文

- [OWASP服务端请求伪造防护：全文](../../参考资料/引用原文/OWASP服务端请求伪造防护/原文正文.md)
