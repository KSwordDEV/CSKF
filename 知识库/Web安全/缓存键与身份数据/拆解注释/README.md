# 缓存键与身份数据：拆解注释索引

四篇逐段中文拆解，覆盖 RFC 9111 / RFC 9110 正式文本、Varnish 缓存实现、Cloudflare CDN 文档、nginx 路径归一化、OWASP 速查表与 MDN 缓存指南。所有行号均对应 [上游原文](../上游原文/README.md) 的固定提交文件。

| 拆解 | 覆盖文件与行号 | 核心问题 |
| --- | --- | --- |
| [RFC 9111 缓存键与 Vary 拆解](RFC9111缓存键与Vary-keys_vary_authenticated拆解.md) | `rfc9111.xml:251-330,472-487,493-560,563-631,760-801,1468-1495,1645-1688,1971-1985`；`rfc9110.xml:6093-6119,6878-6966,8387-8391` | 方法 + URI 最小键、存储/复用门槛、授权请求三指令、`Vary` 匹配与 `*`、Set-Cookie 不抑制缓存、启发式缓存状态码 |
| [Varnish 哈希与 Vary 实现拆解](Varnish哈希与Vary-hash_vary_fsm拆解.md) | `cache_req_fsm.c:1015-1034`；`cache_hash.c:215-226,386-398,427-580`；`cache_vary.c:30-57,80-175,194-220,290-371`；`cache_fetch.c:167-235,606-614,1207-1212` | VCL `vcl_hash` 摘要、`HSH_AddString`、`OA_VARY` 变体编码、仅裁首尾空格的匹配、畸形 Vary 退化为 pass |
| [Cloudflare 缓存键与策略拆解](Cloudflare缓存键与策略-cache_keys_vary_control拆解.md) | `cache-keys.mdx:19-29,47,59-67,75-95,99-168,184-188`；`vary.mdx:11-21,29-55,61-65,103-134,167-171`；`cache-control.mdx:16,99,131-159,176-185`；`default-cache-behavior.mdx:15-33,47-49`；`configure-cache-status-code.mdx:13-15,80-101`；`cache-responses.mdx:13-57`；`revalidation.mdx:22-30`；`avoid-web-poisoning.mdx:14-41`；`cache-deception-armor.mdx:13-29` | 默认缓存键组成、自定义模板、Vary 三动作、Origin Cache Control 开关与 `Authorization` 偏差、按状态码 TTL、投毒/欺骗防护 |
| [路径规范化与 OWASP 策略拆解](路径规范化与OWASP策略-nginx_parse_owasp_cache拆解.md) | `ngx_http_parse.c:1285-1615`；`ngx_http_core_module.c:269-274,3602,3648`；`rfc9110.xml:1134-1181`；`Web_Cache_Security_Cheat_Sheet.md:7-141`；`HTTP_Headers_Cheat_Sheet.md:78-89,159-168,395`；`Session_Management_Cheat_Sheet.md:73-75,101-107`；`MDN caching:18-32,42-93,153-182,312-374,482` | `.`/`..`/`%xx`/重复斜杠归约、URI 等价判定留白、OWASP 七类控制、MDN 对 `Vary: Cookie` 与 `no-store` 的说明 |

## 阅读建议

1. 先读 [RFC 9111 缓存键与 Vary](RFC9111缓存键与Vary-keys_vary_authenticated拆解.md)，把「存储门槛」与「复用门槛」分开，并确认 `Set-Cookie` 与 `Authorization` 的规则不对称。
2. 再读 [Varnish 哈希与 Vary](Varnish哈希与Vary-hash_vary_fsm拆解.md)，理解「基础键摘要 + 同键下 Vary 变体」的两级结构及实现归一化窄于规范的事实。
3. 接着读 [Cloudflare 缓存键与策略](Cloudflare缓存键与策略-cache_keys_vary_control拆解.md)，对照 CDN 默认键、开关与 RFC 的偏差。
4. 最后读 [路径规范化与 OWASP 策略](路径规范化与OWASP策略-nginx_parse_owasp_cache拆解.md)，把层间归一化、投毒/欺骗与工程检查收口。

---

出处与许可：本页为原创中文拆解（MIT，仓库根 `LICENSE`）；依据本专题 `上游原文/` 归档的固定版本：`httpwg/http-core` 提交 `bde37f634681bd5462568b73aa722af9c9a3ef5e`（IETF Trust 文档许可）、`varnishcache/varnish-cache` `0038dd19804fd92cd8bd4bfe92e5a515a57d5e8e` 与 `nginx/nginx` `2c612a9a887329d52f140ff912ddc13fdc4d06b4`（BSD-2-Clause）、`cloudflare/cloudflare-docs` `1a32f045780625361212566fe08c07ca1205bb79`（CC-BY-4.0）、`OWASP/CheatSheetSeries` `43afc3e61edbd454d7ac72597a95602bd13d16f0`（CC-BY-SA-4.0）、`mdn/content` `bf3ae29c839071db41d54ba917e01b5571a809fc`（CC-BY-SA-2.5 等）；取得时间：2026-12-24 UTC；适用条件：静态阅读与源码/规范行号核对，未安装或编译 Varnish/nginx、未配置 Cloudflare、未发送探测请求、未构造载荷或抓包，结论以固定提交为准。

<!-- kb-navigation:start -->

- [Cloudflare缓存键与策略-cache_keys_vary_control拆解.md](Cloudflare缓存键与策略-cache_keys_vary_control拆解.md)
- [RFC9111缓存键与Vary-keys_vary_authenticated拆解.md](RFC9111缓存键与Vary-keys_vary_authenticated拆解.md)
- [Varnish哈希与Vary-hash_vary_fsm拆解.md](Varnish哈希与Vary-hash_vary_fsm拆解.md)
- [路径规范化与OWASP策略-nginx_parse_owasp_cache拆解.md](路径规范化与OWASP策略-nginx_parse_owasp_cache拆解.md)

<!-- kb-navigation:end -->
