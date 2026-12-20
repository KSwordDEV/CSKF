# express-session：替换默认 MemoryStore 并明确会话 Cookie 条件

在 Express 应用中先导入 `session`，初始化会话存储，并检查 `SESSION_SECRET` 非空。下面的配置适用于 express-session 1.x；存储必须支持 `touch`，多进程部署要共享同一存储。

```javascript
// session 是 express-session；store 是已初始化的兼容生产存储。
// store 必须实现 touch 才能按此例选 resave=false；共享部署也要共享存储。
app.use(session({
  store,
  secret: process.env.SESSION_SECRET, // 部署时注入随机秘密；缺失应阻止启动。
  resave: false, // 配合 store.touch 保活，减少并发请求重复覆盖会话。
  saveUninitialized: false, // 未写入会话内容时不保存新会话和发出 Cookie。
  cookie: {httpOnly: true, secure: true, sameSite: 'lax', maxAge: 1800000}
  // 30 分钟为本例业务选择；不是框架默认会话时长。
}));
```

默认服务端存储 MemoryStore 仅供开发，不能跨进程扩展；默认 cookie 为 path='/'、httpOnly=true、secure=false、maxAge=null。secure=true 需要 HTTPS，代理终止 TLS 时先正确设置 trust proxy，否则可能不设置 Cookie。sameSite='lax' 会影响跨站交互，应按登录流程验证。

出处：[Express 官方 express-session 页面 / Warning、cookie、resave、saveUninitialized](https://expressjs.com/en/resources/middleware/session.html)。2026-12-20 读取；同期 session 仓库 package.json 为 1.19.0，未锁定网页提交。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

会话会读写所配置的存储；新会话只有写入内容后才按策略保存，并发送带 HttpOnly、Secure、SameSite=Lax 的 Cookie。

示例未连接会话存储，也未运行服务；以上为预期行为。

## 本地参考原文

- [Express会话中间件：全文](../../参考资料/引用原文/Express会话中间件/原文.html)
