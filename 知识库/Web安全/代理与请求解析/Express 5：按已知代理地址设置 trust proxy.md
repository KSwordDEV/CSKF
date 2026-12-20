# Express 5：按已知代理地址设置 trust proxy

先确认代理出口 IP、转发头覆盖策略和实际网络路径，再为 Express 5 应用设置可信代理地址。此配置会影响 `req.ip`、`req.ips`、`req.hostname`、`req.protocol`，以及依赖它们的中间件。

```javascript
// app 为已有 Express 应用；默认 trust proxy=false，使用套接字对端地址。
// 192.0.2.10 是占位 IP；替换为应用实际直连且受控的代理地址。
app.set('trust proxy', ['192.0.2.10']);
// 之后路由和中间件才能读取符合该信任链配置的 req.ip / req.protocol。
// IP 白名单覆盖哪些网段应随部署维护，勿直接扩大为全部私网。
```

Express 按信任链从应用直连端向外检查地址。`trust proxy=true` 会让最左侧 X-Forwarded-For 成为客户端地址，前提是最后一个可信代理移除或覆盖客户端提供的 X-Forwarded-For、X-Forwarded-Host、X-Forwarded-Proto。按固定跳数配置还要确认所有路径长度一致。

出处：[Express / Express behind proxies](https://expressjs.com/en/guide/behind-proxies.html)，2026-12-20 读取，适用 Express 5 指南。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期应用按指定代理地址解释转发链，替代默认的直连解释。未发起网络请求。

## 本地参考原文

- Express反向代理设置：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Express反向代理设置/原文.html`；许可未核实，未公开分发。
