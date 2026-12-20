# Sylius LiveArg 地址 IDOR

公告：GHSL-2026-055_Sylius；CVE-2026-31820。

LiveArg 的 addressId 由客户端提交，组件用通用 find 查实体后放进表单值，没有检查当前客户是否拥有地址。

## 版本与证据

- 受影响/测试版本：2.0.0–2.0.15 / 2.1.0–2.1.11 / 2.2.0–2.2.2；GHSL 测试 2.2.3-dev。
- 修复：2.0.16 / 2.1.12 / 2.2.3。
- 条件和缺口：这是对象授权缺失，不是破解 LiveComponent 的属性校验机制；维护者 GHSA 扩展到多个购物车与结账组件。
- PoC 状态：复现步骤/请求。GHSL 有两用户浏览器操作、请求编辑步骤和预期地址信息返回。

正文中的请求、代码和观测来自上游报告。本库只做静态归档，没有启动目标、安装依赖或运行漏洞代码。

## 关联防护与回归资料

以下为机制层面的示例，不是本产品补丁。

- [对象归属查询示例](../../../../Web%E5%AE%89%E5%85%A8/%E5%AF%B9%E8%B1%A1%E6%9D%83%E9%99%90/IDOR%20%E4%BF%AE%E5%A4%8D%EF%BC%9A%E5%9C%A8%E5%AF%B9%E8%B1%A1%E6%9F%A5%E8%AF%A2%E4%B8%AD%E5%90%8C%E6%97%B6%E7%BA%A6%E6%9D%9F%E9%A1%B9%E7%9B%AE%20ID%20%E4%B8%8E%E5%BD%93%E5%89%8D%E6%89%80%E6%9C%89%E8%80%85.md)

## 出处与代码定位

- GitHub Security Lab：[完整公告](https://securitylab.github.com/advisories/GHSL-2026-055_Sylius/)；取得日期 2026-12-20；上游页面未提供统一修订号，以下 SHA-256 固定本次原 HTML。
- 原 HTML SHA-256：`a57ae52af370c081b884b1fccac1745614f0e2e55cd37ae58a45ae83ded1fc0c`。
- <https://github.com/Sylius/Sylius/security/advisories/GHSA-2xc6-348p-c2x6>
- <https://github.com/Sylius/Sylius/blob/623f56d3bc47cd84fdac12096e37e8a929743129/src/Sylius/Bundle/ShopBundle/Twig/Component/Checkout/Address/FormComponent.php#L82>
- <https://github.com/Sylius/Sylius/blob/623f56d3bc47cd84fdac12096e37e8a929743129/src/Sylius/Bundle/ShopBundle/Twig/Component/Checkout/Address/FormComponent.php#L84>

已取得的维护者公告、修复或发行页面（上游地址）：

- <https://github.com/Sylius/Sylius/releases/tag/v2.2.3>

本说明由本库独立整理，采用 MIT；上游文章及维护者页面的再分发许可仍待核，不因项目代码许可而推定文章许可。
