# 浏览器策略、隔离和迁移条件

[返回浏览器边界](../README.md) · [常规 Web 漏洞与变体](../../常见漏洞与变体/README.md)

本专题新增五篇 MDN 机制文档和两张上游 PNG，补充权限委派、混合内容、CSP 文档沙箱及分区 Cookie。原始 HTML、静态阅读稿、逐篇来源和图片清单位于本主题的 `本地阅读/站点文章/`，本机从 `本地阅读/README.md` 打开全文；公开仓库不包含这些载荷。

已有 CORS、Set-Cookie、CSP 通用说明和点击劫持材料继续复用，不重复计数。下文为本库补写的阅读指引，未运行网页示例或做浏览器行为实测。

## iframe 的功能权限与用户授权

阅读 **Permissions Policy** 的 `Relationship with the Permissions API`、`Default allowlists` 和 `Inheritance of policies for embedded content`。

排查相机、定位等功能被拒绝时，分别检查祖先文档策略、响应头允许列表、iframe 的 `allow`、功能默认允许列表以及用户授权。子框架不能重新开启祖先禁用的功能，用户同意也不能替代策略委派。`allow="geolocation"` 默认按 `'src'` 处理，不能把它理解为允许 iframe 导航到任意来源后仍使用定位。

归档页标注 Limited availability 和 experimental。完整逐浏览器兼容表未包含在响应 HTML 内，文中的机制说明不能当作所有浏览器统一执行的保证。

## 混合内容、自动升级与 HTTPS 迁移

先读 **Mixed content** 的 `Upgradable content`、`Blockable content`、`Mixed downloads` 和 `Developer console`，再读 **upgrade-insecure-requests**。

排查时记录资源类型、引用方式、URL 主机形式和浏览器版本。图片、音视频、`srcset`/`picture`、IP 地址主机以及下载可能进入不同处理分支；旧的 active/passive 分类不足以代替这些条件。

本地原文有一处分类矛盾：可升级内容一节列出 CSS 图片，阻断内容一节又列出包括 `background-image` 的 CSS `url()`。归档保留两处说明，本库未据此给 CSS 背景图写统一行为断言。两张图是上游历史控制台截图，分别展示升级告警和仍显示不安全图片的旧版告警，不代表本机或当前全部浏览器 UI。

`upgrade-insecure-requests` 涉及资源请求发出前的 HTTP→HTTPS 重写；HTTPS 资源不存在时失败，不回退 HTTP。第三方顶层导航和从外站进入本站的导航另有范围条件。它与 HSTS 的生效范围不同，部署时不能把二者互换。归档中的 header、meta 和报告策略示例仅供阅读，未部署。

## CSP sandbox 限制的是文档能力

阅读 **CSP sandbox** 的 `Syntax` 与各 token。空值启用全部沙箱限制，token 用来解除对应限制。分别审查脚本、表单、弹窗、同源权限和顶层导航，不要将“允许脚本”推导成“恢复原站点权限”。没有 `allow-same-origin` 时文档按 opaque origin 处理。

该指令不支持通过 meta 或 `Content-Security-Policy-Report-Only` 交付。顶层导航 token 对嵌入文档有意义，独立顶层文档不能套用相同判断。CSP 文档沙箱与限制哪些站点可以嵌入页面的 `frame-ancestors` 解决不同问题，点击劫持防护需另读已有材料。

## CHIPS 与第三方 Cookie 分区

阅读 **Cookies Having Independent Partitioned State (CHIPS)** 的 `How does CHIPS work?` 与 `CHIPS and subdomains`。

同一个第三方组件嵌入不同顶层站点时，不能预期共享同一份分区 Cookie。分区条件包含顶层站点的 scheme；同站子域之间则可能仍共享该第三方的分区 Cookie。`Partitioned` 要求 `Secure`。是否用 `__Host-` 进一步限制 Cookie 的主机作用域，要结合是否需要跨子域共享的业务要求决定。

上游开头用 origin 简写双键，后文明确分区键基于包含 scheme 的 site；聊天组件示例还用带 `/chat` 路径的字符串表示 host key。本库保留原文，不把这些示意写法当作浏览器内部键结构或“按路径分区”的依据。页面 Baseline 标注 2025 年 12 月，不能替代本批缺失的逐版本兼容表。

## 与常规漏洞材料衔接

- [已有 MDN CORS 全文](../../../网络流量/HTTP协议/MDN网络与HTTP教程/23-跨源资源共享.md)：来源、预检、凭据和响应读取。
- [已有 MDN Set-Cookie 全文](../../../网络流量/HTTP协议/MDN网络与HTTP教程/31-Set-Cookie标头.md)：Cookie 属性与前缀，配合 CHIPS 阅读。
- [WSTG 内容安全策略](../../安全测试方法/WSTG选读/14-内容安全策略.md)：策略审查方法。
- [点击劫持防护速查](../../HTTP协议/点击劫持防护速查/原文.md)：嵌入限制、SameSite 与多窗口条件。

## 核验范围与缺口

主会话从五份原始整页 HTML 重新选择唯一 `main#content.layout__content` 中的标题、Baseline 和明确正文 section，按原顺序核对 49 个标题、131 个段落、26 个 pre 代码或输出块、6 张表，未发现上述块缺失或顺序变化。10 项原文／阅读稿摘要和 2 项图片摘要一致；两张 PNG 重新完整解码通过，尺寸为 749×423、707×353。25 个归档文件均实际被 Git 忽略，跟踪载荷为 0。

五页完整动态兼容表均未取得，阅读稿逐页保留占位和缺失说明。静态正文及字节一致不等于完整兼容性数据、当前浏览器实测结果或图件公开转载许可已经核实。

## 出处、版本与许可

发布者：MDN Web Docs contributors。取得日期：2026-12-20 UTC。以下提交取自已保存 HTML 披露的最近内容提交，不等于整个 MDN 站点构建版本；逐页修改时间、取得时间、实际 URL 与 SHA-256 保存在本地来源说明中。

| 文章与官方地址 | 页面披露内容提交 |
| --- | --- |
| [Permissions Policy](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Permissions_Policy) | `87e588faeb456dec535666429793188b2883637d` |
| [Mixed content](https://developer.mozilla.org/en-US/docs/Web/Security/Defenses/Mixed_content) | `972c6cc542e271e4c00def9465d7a0cc81011378` |
| [CSP upgrade-insecure-requests](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/upgrade-insecure-requests) | `ca26363fcc6fc861103d40ac0205e5c5b79eb2fa` |
| [CSP sandbox](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/sandbox) | `85628e2c72ae955d7f2d4f42b5fce8534da77d5a` |
| [CHIPS](https://developer.mozilla.org/en-US/docs/Web/Privacy/Guides/Third-party_cookies/Partitioned_cookies) | `5ef5a171a41dbcb48c953cc3c98c1237566796e9` |

文字一般许可依据[库内既存 MDN 声明](../../../网络流量/HTTP协议/MDN网络与HTTP教程/LICENSE.md)为 CC BY-SA 2.5；示例代码按加入年代区分 CC0／MIT。本批未逐项核对代码年代、页面壳、品牌和图件条件，全文及图片仍仅本地保存。本文为本库原创导读，采用 MIT，不改变第三方材料许可。
