在浏览器中用本地 8001 页面向 8000 的实验服务提交表单。目标须已建立测试会话、接受 URL 编码表单，且尚未启用有效 CSRF 校验；这里只提交测试用户的 `displayName`。

```html
<!-- 从 http://127.0.0.1:8001 提供本页，目标 toy 服务位于 8000。 -->
<!-- 先在 8000 建立虚构测试会话；两个端口跨源但同站，SameSite 未必阻断 Cookie。 -->
<form action="http://127.0.0.1:8000/profile/display-name" method="post">
  <!-- 只改测试用户的显示名；不涉及密码、邮箱或真实账户。 -->
  <input type="hidden" name="displayName" value="csrf-marker-731">
  <button type="submit">提交本地实验标记</button>
</form>
```

点击后同时查看请求 Cookie 和测试账户的最终显示名，单看状态码无法确认修改。无防护的接口可能接受这份跨源表单；修复后应拒绝，显示名保持不变。实验后将显示名改回。

页面根据 How does CSRF work? 的表单机制另写：https://portswigger.net/web-security/csrf#how-does-csrf-work 。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

本批未点击表单或执行实验，以上为预期现象。

相关阅读：

- [CSRF 修复：状态修改路由先校验来源与会话令牌](CSRF%20修复：状态修改路由先校验来源与会话令牌.md)

## 本地参考原文

- PortSwigger跨站请求伪造：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/PortSwigger跨站请求伪造/原文.html`；许可未核实，未公开分发。
