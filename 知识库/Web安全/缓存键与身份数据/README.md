# 缓存键与身份数据

共享缓存把「一个请求的结果」变成「多个请求共享的结果」，因此缓存键与身份数据的边界本质上是一条**授权边界**。本专题围绕缺口清单中的研究问题——「缓存键、Vary、Cookie、认证头、路径规范化和错误响应如何影响共享；CDN 与应用策略是否一致？」——逐层对照 **RFC 9111 / RFC 9110 正式文本**、**Varnish 缓存实现**、**Cloudflare CDN 文档**、**nginx 路径归一化实现**、**OWASP Web Cache Security 速查表**与 **MDN HTTP 缓存指南**的固定提交原文，区分「规范怎么规定」「实现怎么做」「CDN 怎么配置」与「应用怎么想」。

## 阅读导航

| 文档 | 内容重点 |
| --- | --- |
| [机制与源码拆解](机制与源码拆解.md) | 五层正交模型、RFC 9111 缓存键与可存储性、Vary 键计算、Authorization/Set-Cookie 身份边界、URI 与路径规范化、错误响应与启发式缓存、CDN 与应用策略一致性矩阵与审计落点 |
| [拆解注释索引](拆解注释/README.md) | 四篇逐段中文规范与源码拆解入口 |
| [RFC 9111 缓存键与 Vary 拆解](拆解注释/RFC9111缓存键与Vary-keys_vary_authenticated拆解.md) | `rfc9111.xml` 的缓存键定义、可存储性、授权请求、`Vary` 匹配与 `Set-Cookie` |
| [Varnish 哈希与 Vary 实现拆解](拆解注释/Varnish哈希与Vary-hash_vary_fsm拆解.md) | `cache_hash.c`、`cache_vary.c`、`cache_req_fsm.c`、`cache_fetch.c` 的键摘要、变体编码与匹配裁剪 |
| [Cloudflare 缓存键与策略拆解](拆解注释/Cloudflare缓存键与策略-cache_keys_vary_control拆解.md) | 默认缓存键、自定义模板、Vary 三动作、Origin Cache Control 开关差异、按状态码 TTL 与投毒/欺骗防护 |
| [路径规范化与 OWASP 策略拆解](拆解注释/路径规范化与OWASP策略-nginx_parse_owasp_cache拆解.md) | `ngx_http_parse.c` 的 `.`/`..`/`%xx`/重复斜杠归约、`merge_slashes`、OWASP 七类控制与 MDN 对照 |
| [检测映射](检测映射.md) | 静态源码 D-01～D-15 判据、运行时策略建议、概念级逻辑骨架与误报治理（审计建议，非规范条款） |
| [上游原文清单](上游原文/README.md) | 41 个固定版本归档文件（RFC/XML 4、Varnish 6、Cloudflare 12、nginx 3、OWASP 4、MDN 12）、许可依据与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt) |
| [来源说明](../../参考资料/来源说明/红队与对抗/缓存键与身份数据.md) | 独立来源登记、固定提交、许可边界、未运行声明与已知缺口 |

## 关联库内目录

- [Web安全](../README.md)
- [HTTP协议](../HTTP协议/README.md)
- [缓存与CDN](../缓存与CDN/README.md)
- [代理与请求解析](../代理与请求解析/README.md)
- [Cookie与会话](../Cookie与会话/README.md)
- [对象权限](../对象权限/README.md)
- [路径与文件包含](../路径与文件包含/README.md)
- [CSRF防护](../CSRF防护/README.md)
- [检测响应](../../检测响应/README.md)
- [网络检测与协议日志](../../检测响应/检测工程与证据/网络检测与协议日志/README.md)

---

出处与许可：本页为原创中文拆解（MIT，仓库根 `LICENSE`）；依据本专题 `上游原文/` 归档的固定版本：`httpwg/http-core` 提交 `bde37f634681bd5462568b73aa722af9c9a3ef5e`（IETF Trust 文档许可）、`varnishcache/varnish-cache` `0038dd19804fd92cd8bd4bfe92e5a515a57d5e8e` 与 `nginx/nginx` `2c612a9a887329d52f140ff912ddc13fdc4d06b4`（BSD-2-Clause）、`cloudflare/cloudflare-docs` `1a32f045780625361212566fe08c07ca1205bb79`（CC-BY-4.0）、`OWASP/CheatSheetSeries` `43afc3e61edbd454d7ac72597a95602bd13d16f0`（CC-BY-SA-4.0）、`mdn/content` `bf3ae29c839071db41d54ba917e01b5571a809fc`（CC-BY-SA-2.5 等）；取得时间：2026-12-24 UTC；适用条件：静态阅读与源码/规范行号核对，未安装或编译 Varnish/nginx、未配置 Cloudflare、未发送探测请求、未构造载荷或抓包，结论以固定提交为准。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
