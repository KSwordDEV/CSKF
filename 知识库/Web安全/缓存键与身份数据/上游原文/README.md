# 缓存键与身份数据：上游原文清单

本目录归档专题所依赖的 6 个固定版本上游仓库文件，共 **41 个文件 / 1,522,262 字节**，全部原样保存、未改写、未转换行尾。校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)，来源、许可与未运行声明见 [来源说明](../../../参考资料/来源说明/红队与对抗/缓存键与身份数据.md)。

| 来源 | 固定版本 | 许可 | 归档路径 | 文件数 | 字节 |
| --- | --- | --- | --- | ---: | ---: |
| `httpwg/http-core` | `bde37f634681bd5462568b73aa722af9c9a3ef5e`（分支 `main`，committer 2025-11-14T08:08:17Z） | IETF Trust 文档许可（RFC XML，`README.md` 与 `CONTRIBUTING.md` 说明） | `httpcore/` | 4 | 809,770 |
| `varnishcache/varnish-cache` | `0038dd19804fd92cd8bd4bfe92e5a515a57d5e8e`（分支 `main`，committer 2026-02-16T01:29:49Z） | BSD-2-Clause（`LICENSE`） | `varnish/` | 6 | 116,214 |
| `cloudflare/cloudflare-docs` | `1a32f045780625361212566fe08c07ca1205bb79`（分支 `main`，committer 2026-12-23T22:56:19Z） | CC-BY-4.0（`LICENSE`） | `cloudflare/` | 12 | 128,848 |
| `nginx/nginx` | `2c612a9a887329d52f140ff912ddc13fdc4d06b4`（分支 `master`，committer 2026-12-23T18:53:32Z） | BSD-2-Clause（`LICENSE`） | `nginx/` | 3 | 215,260 |
| `OWASP/CheatSheetSeries` | `43afc3e61edbd454d7ac72597a95602bd13d16f0`（分支 `main`，committer 2026-12-23T06:12:29Z） | CC-BY-SA-4.0（`LICENSE.md`） | `OWASP/` | 4 | 112,993 |
| `mdn/content` | `bf3ae29c839071db41d54ba917e01b5571a809fc`（分支 `main`，committer 2026-12-22T11:09:00Z） | CC-BY-SA-2.5 等（`LICENSE.md`） | `MDN/` | 12 | 139,177 |
| 合计 | — | — | — | **41** | **1,522,262** |

## 归档文件与角色

### `httpcore/`（4 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `README.md` | 804 | IETF http-core 仓库说明（RFC 9110/9111/9112 XML 与 HTML 源） |
| `rfc9111.xml` | 103,119 | RFC 9111 HTTP Caching 正式文本：缓存键、可存储性、Vary 键计算、授权请求、Set-Cookie、启发式新鲜度 |
| `rfc9110.xml` | 601,561 | RFC 9110 HTTP Semantics 正式文本：http(s) URI 归一化与比较、Vary 字段、Authorization、可启发式缓存状态码 |
| `draft-ietf-httpbis-cache-latest.xml` | 104,286 | HTTP Caching 最新草案 XML（与 RFC 9111 对照的版本边界） |

### `varnish/`（6 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE` | 1,457 | Varnish 许可（BSD-2-Clause） |
| `bin/varnishd/cache/cache_hash.c` | 34,516 | Varnish 缓存键摘要累加（HSH_AddString）与 HSH_Lookup 中 Vary 变体匹配 |
| `bin/varnishd/cache/cache_vary.c` | 9,009 | Varnish Vary 编码（VRY_Create）与匹配（VRY_Match）：仅裁剪首尾空格 |
| `bin/varnishd/cache/cache_req_fsm.c` | 32,477 | Varnish 请求状态机：VCL_hash_method 生成 SHA-256 摘要与 Accept-Encoding 清洗 |
| `bin/varnishd/cache/cache_fetch.c` | 33,484 | Varnish 后端响应取回：VRY_Create 调用、Vary 解析失败置 uncacheable、pass 分支 |
| `include/tbl/http_headers.h` | 5,271 | Varnish 头名字典表（H_Vary、H_Cookie、H_Authorization 等） |

### `cloudflare/`（12 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE` | 18,656 | Cloudflare 文档许可（CC-BY-4.0，Attribution 4.0 International） |
| `src/content/docs/cache/index.mdx` | 4,145 | Cloudflare Cache 文档入口 |
| `src/content/docs/cache/concepts/cache-control.mdx` | 21,416 | Origin Cache Control 指令表、Authorization 条件行为与 stale-if-error 状态范围 |
| `src/content/docs/cache/concepts/vary.mdx` | 13,002 | Vary 与缓存键：normalize / passthrough / bypass 三种动作与 Vary: * |
| `src/content/docs/cache/concepts/default-cache-behavior.mdx` | 7,215 | 默认可缓存扩展名、Set-Cookie 与 Cache-Control 的默认处理 |
| `src/content/docs/cache/concepts/cache-responses.mdx` | 9,762 | 缓存响应与响应来源相关说明 |
| `src/content/docs/cache/concepts/revalidation.mdx` | 7,358 | 重新验证与陈旧响应行为说明 |
| `src/content/docs/cache/how-to/cache-keys.mdx` | 10,590 | 默认缓存键组成、自定义缓存键模板、Query String/Headers/Host/Cookie/User 与 URL 归一化建议 |
| `src/content/docs/cache/how-to/cache-rules/settings.mdx` | 25,985 | Cache Rules 设置项（含 Edge TTL、缓存资格、Cache Deception Armor 等） |
| `src/content/docs/cache/how-to/configure-cache-status-code.mdx` | 4,914 | 按源站 HTTP 状态码设置缓存 TTL、304/200 处理与 cacheTtlByStatus |
| `src/content/docs/cache/cache-security/avoid-web-poisoning.mdx` | 2,788 | Web 缓存投毒成因与「仅缓存真正静态文件」「未入键请求头不得影响响应」规则 |
| `src/content/docs/cache/cache-security/cache-deception-armor.mdx` | 3,017 | Web 缓存欺骗与扩展名/Content-Type 一致性防护 |

### `nginx/`（3 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE` | 1,319 | nginx 许可（BSD-2-Clause） |
| `src/http/ngx_http_parse.c` | 61,720 | ngx_http_parse_complex_uri：百分号解码、点段/双点段归约、merge_slashes 路径规范化 |
| `src/http/ngx_http_core_module.c` | 152,221 | merge_slashes 指令定义与默认值 1 |

### `OWASP/`（4 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE.md` | 18,637 | CC-BY-SA-4.0 许可全文 |
| `cheatsheets/Web_Cache_Security_Cheat_Sheet.md` | 11,501 | Web Cache Security 速查表：响应分类、完整缓存键、投毒/欺骗、层间策略协同、应用级缓存与完整路径测试 |
| `cheatsheets/HTTP_Headers_Cheat_Sheet.md` | 24,135 | HTTP 头速查表（缓存与安全响应头背景） |
| `cheatsheets/Session_Management_Cheat_Sheet.md` | 58,720 | 会话管理速查表（会话标识与缓存暴露背景） |

### `MDN/`（12 文件）

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE.md` | 23,775 | MDN 内容许可（正文 CC-BY-SA-2.5 等） |
| `files/en-us/web/http/guides/caching/index.md` | 36,359 | MDN HTTP 缓存指南：私有/共享缓存、启发式缓存、Vary、no-store/private 与请求合并 |
| `files/en-us/web/http/guides/conditional_requests/index.md` | 15,592 | MDN 条件请求：ETag / If-None-Match 重新验证流程 |
| `files/en-us/web/http/reference/headers/cache-control/index.md` | 25,891 | Cache-Control 指令参考 |
| `files/en-us/web/http/reference/headers/vary/index.md` | 1,744 | Vary 响应头参考 |
| `files/en-us/web/http/reference/headers/authorization/index.md` | 6,723 | Authorization 请求头参考与缓存提示 |
| `files/en-us/web/http/reference/headers/etag/index.md` | 4,363 | ETag 响应头参考与强/弱校验 |
| `files/en-us/web/http/reference/headers/if-none-match/index.md` | 3,701 | If-None-Match 请求头参考 |
| `files/en-us/web/http/reference/headers/age/index.md` | 1,103 | Age 响应头参考 |
| `files/en-us/web/http/reference/headers/expires/index.md` | 1,917 | Expires 响应头参考 |
| `files/en-us/web/http/reference/headers/pragma/index.md` | 1,741 | Pragma 请求头参考 |
| `files/en-us/web/http/reference/headers/set-cookie/index.md` | 16,268 | Set-Cookie 响应头参考与属性 |

## 取得方式与校验

- 六个仓库均通过 GitHub REST API 读取分支 HEAD 确定固定提交 SHA，再用 `git/trees` 逐级解析路径到 blob SHA，最后以 `git/blobs/<sha>` + `Accept: application/vnd.github.raw` 逐文件下载原始字节。未克隆完整仓库。
- 每个文件解码后本地计算 `git blob SHA-1`（`sha1("blob " + 字节数 + "\0" + bytes)`），与 tree 返回的 blob SHA-1 和字节数一致才写入归档；再对全部归档文件计算 SHA-256 写入 `SHA256SUMS.txt`。
- 41 个文件全部按固定提交逐文件下载并校验；`sha256sum -c SHA256SUMS.txt` 在本目录实测 41/41 OK。
- 版本边界：`httpcore/rfc9111.xml`、`httpcore/rfc9110.xml` 为已发布的 RFC 正式 XML 文本；`httpcore/draft-ietf-httpbis-cache-latest.xml` 为 Rolling Internet-Draft 的固定提交源文；Varnish、nginx、Cloudflare 文档与 OWASP/MDN 为对应提交日期的正文。

<!-- kb-navigation:start -->

- [MDN/](MDN/)
- [OWASP/](OWASP/)
- [cloudflare/](cloudflare/)
- [httpcore/](httpcore/README.md)
- [nginx/](nginx/)
- [varnish/](varnish/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
