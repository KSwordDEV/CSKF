# Express 5：集中处理 async 路由拒绝并隐藏堆栈

在已有 Express 5 应用中先注册异步路由，再注册四参数错误处理器。`readStatus` 由业务提供；预期业务错误要先分类，下面只将到达末尾的非预期错误统一映射为 500。

```javascript
// app 是已有 Express 5 应用，readStatus 是业务提供的异步函数。
app.get('/status', async (req, res) => {
  // Express 5 自动把本 async handler 的抛错/拒绝交给错误处理中间件。
  res.json(await readStatus());
});
// 必须在路由之后注册；四参数签名用于识别错误处理中间件。
app.use((err, req, res, next) => {
  // 流式响应已开始后不能再改写 JSON；交给后续/默认错误处理器结束连接。
  if (res.headersSent) return next(err);
  // 本卡只演示非预期服务错误；业务 4xx 请在此处理器前分类。
  res.status(500).json({error: 'internal_error'});
});
```

Express 4 的 async 路由不具备同样的自动 Promise 传递保证。脱离返回 Promise 的回调、定时器仍需显式传递错误。默认错误处理器在非 production 环境可返回 err.stack；生产进程另设 NODE_ENV=production。上面的自定义处理器不回传 err.message 或 err.stack。

出处：[Express / Error handling / Catching Errors、The default error handler、Writing error handlers](https://expressjs.com/en/guide/error-handling.html)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期可被 Express 捕获的异步路由错误进入通用 500 处理，已发出响应头的请求则委托后续处理。未运行 Node.js。

## 本地参考原文

- [Express错误处理：全文](../../参考资料/引用原文/Express错误处理/原文正文.md)
