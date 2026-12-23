# DOM 数据流与输出上下文

本专题拆解同一份数据在 HTML、URL、脚本、CSS 与后续 DOM 改写之间如何改变语法含义，以及框架默认处理究竟覆盖到哪里。以 **WHATWG DOM / URL Living Standard**、**W3C CSP Level 3 与 Trusted Types** 为规范基线，逐段对照 **DOMPurify 3.5.2**（`cure53/DOMPurify` 固定提交）的实现，辅以 **OWASP DOM XSS / DOM Clobbering / CSP 速查表**与 **MDN** 五个 DOM sink 页面，聚焦解析与序列化边界、上下文分派、URI 规范化白名单、mXSS 与 DOM Clobbering 结构性防护、sanitizer 配置面，以及 Trusted Types / CSP 的执行层兜底。

## 阅读导航

| 文档 | 内容重点 |
| --- | --- |
| [机制与源码拆解](机制与源码拆解.md) | 五类输出上下文与 DOM sink、字符串 → DOM → 序列化 → 再解析管线、DOMPurify `_initDocument`/`sanitize`/`_sanitizeElements`/`_isValidAttribute`/`_sanitizeAttributes`、配置风险开关、分层责任模型与审计落点 |
| [拆解注释索引](拆解注释/README.md) | 四篇逐段中文源码与规范条款拆解入口 |
| [解析与序列化边界：_initDocument、sanitize 拆解](拆解注释/解析与序列化边界-_initDocument_sanitize拆解.md) | `purify.ts`、`in-place.ts`；MDN 五个 sink 页面与 `dom/dom.bs` 的 `textContent` 语义 |
| [上下文转换与 URI 白名单：_isValidAttribute、regexp、url 拆解](拆解注释/上下文转换与URI白名单-_isValidAttribute_regexp_url拆解.md) | `purify.ts`、`regexp.ts`、`attrs.ts`、`config.ts`、`url/url.bs`；空白压缩 + `IS_ALLOWED_URI` 与 `forceKeepAttr` 信任边界 |
| [mXSS 与 DOM Clobbering：_isUnsafeNode、_isClobbered 拆解](拆解注释/mXSS与DOMClobbering-_isUnsafeNode__isClobbered拆解.md) | `purify.ts` 的结构性探针、命名空间检查、`_isClobbered`、`SANITIZE_NAMED_PROPS`、shadow DOM 与 mirror copies；OWASP DOM Clobbering 速查 |
| [框架默认与 Trusted Types：OWASP、CSP、trusted-types 拆解](拆解注释/框架默认与TrustedTypes-OWASP_CSP_trustedtypes拆解.md) | OWASP 七条规则与十条指南、CSP 严格策略、`require-trusted-types-for`、`trusted-types` 与 script gadgets |
| [检测映射](检测映射.md) | 静态源码 D-01～D-10 判据、运行时策略判据、概念级逻辑骨架与误报治理（审计建议，非规范条款） |
| [上游原文清单](上游原文/README.md) | 39 个固定版本归档文件（DOMPurify 15、WHATWG DOM 3、WHATWG URL 3、CSP 3、Trusted Types 4、OWASP 5、MDN 6）、许可依据与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt) |
| [来源说明](../../参考资料/来源说明/红队与对抗/DOM数据流与输出上下文.md) | 独立来源登记、固定提交、许可边界、WHATWG HTML 8.18 MB 超限未归档说明、未编译/未运行声明与已知缺口 |

## 关联库内目录

- [Web安全](../README.md)
- [XSS与输出编码](../XSS与输出编码/README.md)
- [浏览器边界](../浏览器边界/README.md)
- [WebSocket连接与消息](../WebSocket连接与消息/README.md)
- [GraphQL权限与预算](../GraphQL权限与预算/README.md)
- [gRPC与网关边界](../gRPC与网关边界/README.md)
- [检测响应](../../检测响应/README.md)
- [网络检测与协议日志](../../检测响应/检测工程与证据/网络检测与协议日志/README.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
