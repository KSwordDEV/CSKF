# DOM 数据流与输出上下文：拆解注释索引

本目录按固定提交逐段拆解 [上游原文](../上游原文/README.md) 中的核心文件。所有 `file:line` 引用均对应归档字节；行号核对方法见 [机制与源码拆解](../机制与源码拆解.md)。

| 拆解 | 覆盖文件与行号 | 回答的问题 |
| --- | --- | --- |
| [解析与序列化边界-_initDocument_sanitize拆解.md](解析与序列化边界-_initDocument_sanitize拆解.md) | `DOMPurify/src/purify.ts`（`:1327-1395,2518-2570,2710-2919,2921`）、`src/in-place.ts`、`MDN/files/en-us/web/api/*`、`dom/dom.bs:4895-4930` | 输入字符串如何进入 DOM、三条输入分支与返回形态、`body.innerHTML` 序列化出口与二次解析风险 |
| [上下文转换与URI白名单-_isValidAttribute_regexp_url拆解.md](上下文转换与URI白名单-_isValidAttribute_regexp_url拆解.md) | `DOMPurify/src/purify.ts`（`:2110-2214,2257-2285,2332-2349,2363-2509`）、`src/regexp.ts`、`src/attrs.ts`、`src/config.ts`、`url/url.bs:2255-2292,3234-3248` | 属性值如何先压缩空白/控制字符再做协议白名单；`forceKeepAttr` 与 `CUSTOM_ELEMENT_HANDLING` 为何是信任边界 |
| [mXSS与DOMClobbering-_isUnsafeNode__isClobbered拆解.md](mXSS与DOMClobbering-_isUnsafeNode__isClobbered拆解.md) | `DOMPurify/src/purify.ts`（`:1121-1156,1406-1422,1685-1716,1813-1858,1897-1935,1999-2099,2332-2349,2538-2556,2570-2610`）、`src/regexp.ts:24-38`、`OWASP/cheatsheets/DOM_Clobbering_Prevention_Cheat_Sheet.md` | 为何 `textContent` 与 `innerHTML` 同时命中标记探针是 mXSS 信号；`<form>` 命名属性遮蔽与 `SANITIZE_NAMED_PROPS` 强隔离 |
| [框架默认与TrustedTypes-OWASP_CSP_trustedtypes拆解.md](框架默认与TrustedTypes-OWASP_CSP_trustedtypes拆解.md) | `OWASP/cheatsheets/DOM_based_XSS_Prevention_Cheat_Sheet.md`、`Content_Security_Policy_Cheat_Sheet.md`、`csp/index.bs`、`trusted-types/spec/index.bs`、`trusted-types/explainer.md` | 七条输出规则、十条指南与责任分层；Trusted Types 策略与 CSP 指令各自覆盖什么、不覆盖什么 |

阅读建议：先读「解析与序列化边界」建立管线直觉，再读「上下文转换与 URI 白名单」与「mXSS 与 DOM Clobbering」看两类结构性防护，最后读「框架默认与 Trusted Types」把责任分层收口。

<!-- kb-navigation:start -->

- [mXSS与DOMClobbering-_isUnsafeNode__isClobbered拆解.md](mXSS与DOMClobbering-_isUnsafeNode__isClobbered拆解.md)
- [上下文转换与URI白名单-_isValidAttribute_regexp_url拆解.md](上下文转换与URI白名单-_isValidAttribute_regexp_url拆解.md)
- [框架默认与TrustedTypes-OWASP_CSP_trustedtypes拆解.md](框架默认与TrustedTypes-OWASP_CSP_trustedtypes拆解.md)
- [解析与序列化边界-_initDocument_sanitize拆解.md](解析与序列化边界-_initDocument_sanitize拆解.md)

<!-- kb-navigation:end -->
