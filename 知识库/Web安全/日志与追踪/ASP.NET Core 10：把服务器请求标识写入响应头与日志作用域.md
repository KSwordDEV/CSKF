# ASP.NET Core 10：把服务器请求标识写入响应头与日志作用域

将以下中间件放进 ASP.NET Core 10 Minimal hosting 应用的 `Program.cs`，位于业务端点之前。需启用默认隐式 using，或补齐 Tasks、Collections.Generic 和 Logging；日志提供程序也要支持并启用作用域。

```csharp
// 嵌入 Program.cs；app 是已构建的 WebApplication，放在业务端点前。
app.Use(async (context, next) => {
    // 框架的请求标识可读写；此处沿用服务器值，不直接信任客户端同名头。
    var requestId = context.TraceIdentifier;
    context.Response.OnStarting(() => {
        // 自定义头名供客服/排障关联；回调在响应头提交前执行。
        context.Response.Headers["X-Request-ID"] = requestId;
        return Task.CompletedTask;
    });
    // 日志提供程序需启用 scope，才能把该字段带入实际日志输出。
    using (app.Logger.BeginScope(new Dictionary<string, object> { ["RequestId"] = requestId }))
        await next(context);
});
```

TraceIdentifier 表示本请求的日志标识；它不证明身份，也不等同分布式追踪的 Activity.TraceId。跨源前端要读取自定义响应头时，还需在既有 CORS 策略中明确公开该头。

出处：[HttpContext.TraceIdentifier API（10.0 视图）](https://learn.microsoft.com/en-us/dotnet/api/microsoft.aspnetcore.http.httpcontext.traceidentifier?view=aspnetcore-10.0)，定义为用于 trace logs 的请求唯一标识。响应头和作用域的组合由本项目编写。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

中间件增加 `X-Request-ID` 响应头和日志作用域字段，预期同一请求在两处使用相同的 RequestId。未运行服务，也未验证日志提供程序。

## 本地参考原文

- [ASP.NET请求跟踪标识：全文](../../参考资料/引用原文/ASP.NET请求跟踪标识/原文正文.md)
