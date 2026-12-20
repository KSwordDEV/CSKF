# MongoDB：用固定投影限制公开列表的返回字段

示例使用 MongoDB 8.0 和支持 find(filter, {projection}) 的 Node.js 驱动。trustedTenantId 须已由服务端验证为非空租户字符串，items 是已初始化的业务 Collection；sku/status 是产品数据契约中允许公开的标量字段。

```javascript
async function listPublicItems(items, trustedTenantId) {
  // 查询字段固定；租户来自可信服务端，不采用请求传入的完整过滤器。
  const filter = {tenantId: {$eq: trustedTenantId}};
  // inclusion projection 只列允许返回的字段；_id 可单独设 0 排除。
  // 不与其他 exclusion 字段混用，也不接收 request.query.projection。
  const projection = {_id: 0, sku: 1, status: 1};
  // limit 限制条数，不限制单文档字节，也不建立稳定分页顺序。
  return items.find(filter, {projection}).limit(20).toArray();
}
```

字段内部的内容仍须按业务契约审查；投影不改变调用账号的数据库权限。新增公开字段时，应修改后端白名单并做响应回归。示例没有提供分页协议；实际调用会读取最多 20 个匹配文档的指定字段。

出处：[MongoDB Project Fields to Return from Query](https://www.mongodb.com/docs/manual/tutorial/project-fields-from-query-results/)，Return the Specified Fields、Suppress _id Field。本卡为本地编写，未执行数据库读取。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：返回数组最多 20 条，每条只含文档中已有的 sku/status，不带 _id 或其他顶层字段；字段缺失时不自动补值，返回顺序不保证。本次未调用函数，未实测。

## 本地参考原文

- MongoDB查询字段投影：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/MongoDB查询字段投影/原文.html`；许可未核实，未公开分发。
