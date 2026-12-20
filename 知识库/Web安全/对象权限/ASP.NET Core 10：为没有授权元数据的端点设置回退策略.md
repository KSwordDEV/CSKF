# ASP.NET Core 10：为没有授权元数据的端点设置回退策略

在已配置认证方案的 ASP.NET Core 10 最小托管应用中，为没有授权策略元数据的端点设置登录要求。服务注册放在构建前，认证与授权中间件放在构建后。

```csharp
using Microsoft.AspNetCore.Authorization;
// 嵌入已有 builder；FallbackPolicy 默认 null，没有全局登录要求。
builder.Services.AddAuthorization(options => {
    options.FallbackPolicy = new AuthorizationPolicyBuilder()
        .RequireAuthenticatedUser().Build();
});
// 在现有 app 中保留认证先于授权的顺序；认证方案需已另行配置。
app.UseAuthentication();
app.UseAuthorization();
// 只有明确需要公开的端点才允许匿名。
app.MapGet("/health", () => Results.Ok()).AllowAnonymous();
```

这是注册阶段和管线阶段的两个局部片段，`builder.Build` 位于二者之间。带 `[Authorize]` 的端点使用默认或命名策略，`AllowAnonymous` 跳过授权。前面的中间件若已完成响应（例如提前返回静态文件），回退策略不会再保护该响应；业务仍需资源级授权。

出处：[FallbackPolicy API / Remarks](https://learn.microsoft.com/en-us/dotnet/api/microsoft.aspnetcore.authorization.authorizationoptions.fallbackpolicy?view=aspnetcore-10.0)、[Secure user data / Require authenticated users](https://learn.microsoft.com/en-us/aspnet/core/security/authorization/secure-data?view=aspnetcore-10.0)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期进入授权中间件且缺少授权策略元数据的请求必须已认证，挑战响应由认证方案决定。未运行服务。

## 本地参考原文

- [ASPNetCore10安全数据授权：全文](../../参考资料/引用原文/ASPNetCore10安全数据授权/原文.html)
- [ASPNetCore10默认授权策略接口：全文](../../参考资料/引用原文/ASPNetCore10默认授权策略接口/原文.html)
