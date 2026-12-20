# MongoDB：校验标量后由后端构造固定查询对象

示例按 MongoDB 8.0 查询语义编写，使用 Node.js 驱动的 Collection.findOne，由调用方初始化 Collection。产品模型中的 tenantId 与 sku 均须为 BSON 标量字符串；trustedTenantId 是服务端认证、授权后确定的非空租户字符串，sku 长度为 1–64。

```javascript
// items 是已初始化的 Collection；此函数不接受客户端指定字段名或操作符。
async function findItem(items, trustedTenantId, sku) {
  // 拒绝数组、对象和 RegExp；下面的长度范围是本业务输入契约。
  if (typeof trustedTenantId !== 'string' || !trustedTenantId ||
      typeof sku !== 'string' || sku.length < 1 || sku.length > 64) {
    throw new TypeError('invalid scalar input');
  }
  // 字段与操作符均由后端固定；不展开 request.body，也不把它作为 findOne 参数。
  const filter = {tenantId: {$eq: trustedTenantId}, sku: {$eq: sku}};
  return items.findOne(filter);
}
```

$eq 不能替代类型检查、租户授权和服务端数据模型校验。数组字段的匹配行为不同，因此示例要求数据库字段也为标量字符串。实际调用该函数会执行单次数据库读取。

出处：[MongoDB $eq query predicate](https://www.mongodb.com/docs/manual/reference/operator/query/eq/)，Syntax、String/Regular Expression Match Behavior。字段白名单、类型限制和业务函数由本项目编写。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：非法标量输入，包括对象型查询输入，会在访问数据库前使 async 函数返回以 TypeError 拒绝的 Promise，不调用 findOne。合法输入构成两个固定的相等条件，sku 只进入其中的 sku 条件；Promise 解析为匹配文档或 null。本次只保存示例文本，未调用函数，未实测。

## 本地参考原文

- MongoDB等值查询运算符：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/MongoDB等值查询运算符/原文.html`；许可未核实，未公开分发。
