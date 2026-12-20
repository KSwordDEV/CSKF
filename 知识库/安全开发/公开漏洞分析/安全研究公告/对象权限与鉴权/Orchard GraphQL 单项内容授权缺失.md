# Orchard GraphQL 单项内容授权缺失

公告：GHSL-2026-073_Orchard_CMS；CVE-2026-140109。

ContentItem 单项 resolver 在 ExecuteGraphQL 权限通过后直接读取内容，没有走内容类型查询已有的权限过滤和对象授权。

## 版本与证据

- 受影响/测试版本：测试 2.2.1；完整影响范围未列明。
- 修复：3.0.0；release/2.2 分支修复但发行版号未明。
- 条件和缺口：需要 ExecuteGraphQL 权限且目标为已发布内容；公告并非声称所有匿名用户均能读取所有草稿。
- PoC 状态：复现步骤/请求。GHSL 的 Attack Scenario 包括角色配置、完整 GraphQL 查询和 REST Forbidden 对照。

正文中的请求、代码和观测来自上游报告。本库只做静态归档，没有启动目标、安装依赖或运行漏洞代码。

## 关联防护与回归资料

以下为机制层面的示例，不是本产品补丁。

- [对象归属查询示例](../../../../Web%E5%AE%89%E5%85%A8/%E5%AF%B9%E8%B1%A1%E6%9D%83%E9%99%90/IDOR%20%E4%BF%AE%E5%A4%8D%EF%BC%9A%E5%9C%A8%E5%AF%B9%E8%B1%A1%E6%9F%A5%E8%AF%A2%E4%B8%AD%E5%90%8C%E6%97%B6%E7%BA%A6%E6%9D%9F%E9%A1%B9%E7%9B%AE%20ID%20%E4%B8%8E%E5%BD%93%E5%89%8D%E6%89%80%E6%9C%89%E8%80%85.md)

## 出处与代码定位

- GitHub Security Lab：[完整公告](https://securitylab.github.com/advisories/GHSL-2026-073_Orchard_CMS/)；取得日期 2026-12-20；上游页面未提供统一修订号，以下 SHA-256 固定本次原 HTML。
- 原 HTML SHA-256：`4b2e38d8e7701068feb64cbaa0fab27154f155caee994532b607c5091df43c22`。
- <https://github.com/OrchardCMS/OrchardCore/releases/tag/v2.2.1>
- <https://github.com/OrchardCMS/OrchardCore/blob/7ee0f18879cda39269fa5945ec246f2f88848458/src/OrchardCore/OrchardCore.ContentManagement.GraphQL/Queries/ContentItemQuery.cs#L30-L43>
- <https://github.com/OrchardCMS/OrchardCore/blob/7ee0f18879cda39269fa5945ec246f2f88848458/src/OrchardCore/OrchardCore.ContentManagement.GraphQL/Queries/ContentItemQuery.cs#L55>
- <https://github.com/OrchardCMS/OrchardCore/blob/7ee0f18879cda39269fa5945ec246f2f88848458/src/OrchardCore.Modules/OrchardCore.Contents/Endpoints/Api/GetEndpoint.cs#L43>
- <https://github.com/OrchardCMS/OrchardCore/blob/7ee0f18879cda39269fa5945ec246f2f88848458/src/OrchardCore.Modules/OrchardCore.Contents/Security/ContentTypeAuthorizationHandler.cs#L42>
- <https://github.com/OrchardCMS/OrchardCore/blob/7ee0f18879cda39269fa5945ec246f2f88848458/src/OrchardCore/OrchardCore.ContentManagement.GraphQL/Queries/ContentTypeQuery.cs#L69-L70>
- <https://github.com/OrchardCMS/OrchardCore/blob/7ee0f18879cda39269fa5945ec246f2f88848458/src/OrchardCore.Modules/OrchardCore.Apis.GraphQL/ValidationRules/RequiresPermissionValidationRule.cs#L44-L57>
- <https://github.com/OrchardCMS/OrchardCore/blob/7ee0f18879cda39269fa5945ec246f2f88848458/src/OrchardCore/OrchardCore.ContentManagement.GraphQL/Queries/ContentItemFilters.cs#L30-L61>
- <https://github.com/OrchardCMS/OrchardCore/blob/7ee0f18879cda39269fa5945ec246f2f88848458/src/OrchardCore.Modules/OrchardCore.Apis.GraphQL/GraphQLMiddleware.cs#L63>

已取得的维护者公告、修复或发行页面（上游地址）：

- <https://github.com/OrchardCMS/OrchardCore/releases/tag/v3.0.0>

本说明由本库独立整理，采用 MIT；上游文章及维护者页面的再分发许可仍待核，不因项目代码许可而推定文章许可。
