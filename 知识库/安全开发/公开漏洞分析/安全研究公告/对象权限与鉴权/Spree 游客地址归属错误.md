# Spree 游客地址归属错误

公告：GHSL-2026-027_Spree；CVE-2026-25758。

嵌套地址属性有归属校验，直接 bill_address_id / ship_address_id 却绕过；游客订单与地址的 user_id 都为空时，相等检查没有表达所有权。

## 版本与证据

- 受影响/测试版本：测试 5.2.6；各维护分支修复前版本，详见 GHSA。
- 修复：4.10.3 / 5.0.8 / 5.1.10 / 5.2.7 / 5.3.2。
- 条件和缺口：修复版本与完整 PoC 取 GHSA-87fh-rc96-6fr6。原 GHSL 页面未附独立 PoC；维护者页面补全游客订单条件、curl 脚本和预期现象。5.2.7 release 正文提到另外两份 GHSA，未用其作为本篇修复证据。
- PoC 状态：复现步骤/请求。维护者 GHSA-87fh-rc96-6fr6 补有完整 curl 脚本，GHSL 只含根因与源码定位。

正文中的请求、代码和观测来自上游报告。本库只做静态归档，没有启动目标、安装依赖或运行漏洞代码。

## 关联防护与回归资料

以下为机制层面的示例，不是本产品补丁。

- [对象归属查询示例](../../../../Web%E5%AE%89%E5%85%A8/%E5%AF%B9%E8%B1%A1%E6%9D%83%E9%99%90/IDOR%20%E4%BF%AE%E5%A4%8D%EF%BC%9A%E5%9C%A8%E5%AF%B9%E8%B1%A1%E6%9F%A5%E8%AF%A2%E4%B8%AD%E5%90%8C%E6%97%B6%E7%BA%A6%E6%9D%9F%E9%A1%B9%E7%9B%AE%20ID%20%E4%B8%8E%E5%BD%93%E5%89%8D%E6%89%80%E6%9C%89%E8%80%85.md)

## 出处与代码定位

- GitHub Security Lab：[完整公告](https://securitylab.github.com/advisories/GHSL-2026-027_Spree/)；取得日期 2026-12-20；上游页面未提供统一修订号，以下 SHA-256 固定本次原 HTML。
- 原 HTML SHA-256：`95cfc7970c33211a6d3921e5b4335890dbd3b9d15273735312f58ab2a5fbfb9a`。
- <https://github.com/spree/spree/security/advisories/GHSA-87fh-rc96-6fr6>
- <https://github.com/spree/spree/releases/tag/v5.2.6>
- <https://github.com/spree/spree/blob/1341623f2ae92685cdbe232885bf5808fc8f9ca8/core/lib/spree/permitted_attributes.rb#L92-L96>
- <https://github.com/spree/spree/blob/1341623f2ae92685cdbe232885bf5808fc8f9ca8/core/app/models/spree/order/checkout.rb#L241-L254>
- <https://github.com/spree/spree/blob/1341623f2ae92685cdbe232885bf5808fc8f9ca8/core/app/services/spree/checkout/update.rb#L33-L48>
- <https://github.com/spree/spree/blob/1341623f2ae92685cdbe232885bf5808fc8f9ca8/core/app/models/spree/order/address_book.rb#L16-L38>
- <https://github.com/spree/spree/blob/1341623f2ae92685cdbe232885bf5808fc8f9ca8/core/app/models/spree/order/address_book.rb#L16-L24>
- <https://github.com/spree/spree/blob/1341623f2ae92685cdbe232885bf5808fc8f9ca8/core/app/models/spree/order/address_book.rb#L31-L39>

已取得的维护者公告、修复或发行页面（上游地址）：


本说明由本库独立整理，采用 MIT；上游文章及维护者页面的再分发许可仍待核，不因项目代码许可而推定文章许可。
