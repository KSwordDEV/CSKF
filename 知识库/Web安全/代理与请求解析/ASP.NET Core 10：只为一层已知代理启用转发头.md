# ASP.NET Core 10：只为一层已知代理启用转发头

把以下配置嵌入 ASP.NET Core 10 的 `Program.cs`，适用拓扑只有一层已知代理，且代理会覆盖客户端同名转发头。先确认代理 IP，再替换占位地址；多层代理不能直接照抄此限制。

```csharp
using System.Net;
using Microsoft.AspNetCore.HttpOverrides;
// 嵌入 Program.cs，builder 是已有 WebApplicationBuilder。
builder.Services.Configure<ForwardedHeadersOptions>(o => {
    // 默认 ForwardedHeaders.None；这里仅处理地址和协议，不采纳转发 Host。
    o.ForwardedHeaders = ForwardedHeaders.XForwardedFor | ForwardedHeaders.XForwardedProto;
    // 192.0.2.10 是文档占位地址，必须换成应用实际直连代理的出口 IP。
    o.KnownProxies.Add(IPAddress.Parse("192.0.2.10"));
    o.ForwardLimit = 1; // 仅消费一层；部署确有一层代理时才使用此值。
});
var app = builder.Build();
// 放在依赖 Scheme/IP 的 HTTPS 跳转、认证等中间件之前。
app.UseForwardedHeaders();
```

这是 `Program.cs` 的局部配置，后续继续接现有管线。保留框架已有的回环信任项，清空已知代理列表会改变信任边界。IIS 集成可能自动启用受限代理处理，先核对托管方式，避免重复消费同一个头。

出处：[ASP.NET Core 10 / Configure ASP.NET Core to work with proxy servers and load balancers / Forwarded Headers Middleware options](https://learn.microsoft.com/en-us/aspnet/core/host-and-deploy/proxy-load-balancer?view=aspnetcore-10.0)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期已知代理提供的转发地址和协议供后续管线使用。框架默认不消费转发头，IIS 集成除外；未运行部署测试。

## 本地参考原文

- [ASP.NET代理与负载均衡配置：全文](../../参考资料/引用原文/ASP.NET代理与负载均衡配置/原文正文.md)
