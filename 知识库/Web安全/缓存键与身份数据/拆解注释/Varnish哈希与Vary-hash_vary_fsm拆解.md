# 逐段拆解：Varnish 缓存键摘要与 Vary 变体匹配

本文逐段拆解 [上游原文](../上游原文/README.md) 中 `varnishcache/varnish-cache@0038dd19` 的 5 个文件：`cache_req_fsm.c`、`cache_hash.c`、`cache_vary.c`、`cache_fetch.c`、`include/tbl/http_headers.h`。行号对应固定提交原文。本文是静态源码阅读，未编译或运行 Varnish。

## 1. 请求状态机：先清洗头，再算键摘要

`varnish/bin/varnishd/cache/cache_req_fsm.c:1015-1034`：

- `:1015` 取 `recv_handling = wrk->vpi->handling`（`vcl_recv` 的返回动作）。
- `:1017-1026` 在哈希之前清洗 `Accept-Encoding`：当 `cache_param->http_gzip_support` 为真且动作既非 `PIPE` 也非 `PASS` 时，`RFC2616_Req_Gzip(req->http)` 为真则强制 `Accept-Encoding: gzip`，否则直接删除该头。注释写明「We wash the A-E header here for the sake of VRY」。
- `:1028-1034` 计算摘要：`VSHA256_Init(&sha256ctx)` → `VCL_hash_method(req->vcl, wrk, req, NULL, &sha256ctx)` → 若为 `VCL_RET_FAIL` 则改 `recv_handling`，否则断言为 `VCL_RET_LOOKUP` → `VSHA256_Final(req->digest, &sha256ctx)`。

**要点**：Varnish 的缓存键摘要不是内置固定表达式，而是 VCL `vcl_hash` 逐项喂入的字节流；同时 Accept-Encoding 在进入 Vary 之前就被改写，因此 Varnish 对压缩协商的变体判定不等于「原始请求头」。

## 2. 键摘要累加：`HSH_AddString`

`varnish/bin/varnishd/cache/cache_hash.c:215-226`：

```c
void
HSH_AddString(struct req *req, void *ctx, const char *str)
{
	CHECK_OBJ_NOTNULL(req, REQ_MAGIC);
	AN(ctx);
	if (str != NULL) {
		VSHA256_Update(ctx, str, strlen(str));
		VSLbs(req->vsl, SLT_Hash, TOSTRAND(str));
	} else
		VSHA256_Update(ctx, &str, 1);
}
```

- 每个非 NULL 字符串以 `strlen` 长度喂入 SHA-256，并写 `SLT_Hash` 日志（可被 `varnishlog` 用于审计实际入键成分）。
- NULL 指针写入 1 字节（指针本身字节），用于区分「未提供」与空字符串。
- 文件头注释 `:31-46` 说明这是中心哈希表代码，`objhead` 可代表同一键下的多个 Vary 变体。

**审计含义**：要确认 Varnish 的缓存键是否包含身份，必须审计激活的 VCL `vcl_hash` 调用了哪些 `hash_data()`；`SLT_Hash` 日志是核对实际入键成分的证据来源。

## 3. 变体编码格式与 `VRY_Create`

`varnish/bin/varnishd/cache/cache_vary.c:30-57` 描述 Vary 匹配串格式：由若干条目组成，每条目为「2 字节长度（头值长度）+ `<length of header + 1>` + 头名 + `:` + `\0` + 头值（仅当长度非 `0xffff`）」，以 `0xff 0xff \0` 结束；头缺失用长度 `0xffff` 编码。注释 `:39-41` 是关键边界声明：

> The only kind of header-munging we do is leading & trailing space removal. All the potential "q=foo" gymnastics is not worth the effort.

`VRY_Create`（`:79-175`）逐段实现：

- `:94-96`：`beresp` 无 `Vary` 头则返回 0（无变体）。
- `:106-119`：按空格与逗号切分头名，头名长度超过 `INT8_MAX`（127）记录 `Vary header name length exceeded` 并置 `error = 1`。
- `:121-127`：用 `VSB_printf(sbh, "%c%.*s:%c", (char)(1 + (q - p)), (int)(q - p), p, 0)` 按响应 `Vary` 中的字段名**动态构造**头名匹配片段（首字节 `头名长度 + 1`，随后是原文头名与 `:`），再 `CAST_HDR(hdr, VSB_data(sbh))` 把该字节串视作 `hdr_t` 交给 `http_GetHdr` 做前缀匹配；这不是把字段名转换成 Varnish 头字典里的枚举 ID。
- `:128-150`：用 `http_GetHdr(bo->bereq, hdr, &h)` 从**原始后端请求**取该头值，仅裁尾空格（`:130-133`）；长度超过 `0xffff - 1` 报错；头缺失时置 `l = 0xffff`（`:142-145`）；随后写入长度与值。
- `:152-162`：跳过空格、期望逗号，否则记录 `Malformed Vary header` 并置错。
- `:164-175`：有错销毁 buffer 返回 -1；无错追加 `0xff 0xff \0` 结束符并返回长度。

`varnish/include/tbl/http_headers.h` 只是内置请求头的静态定义表（`H_Vary`、`H_Cookie`、`H_Authorization` 等），供其他内部代码复用；`VRY_Create` 的变体匹配并不依赖该表，也不要求头名出现在其中。`hdr` 是按响应 `Vary` 字段名现场生成的「长度前缀 + 头名 + `:`」匹配串（见 `:30-57` 的格式注释与 `:121-127` 的构造），所以 `Vary: X-Tenant-ID` 这类自定义头同样会参与变体匹配；`VRY_Match` 侧用 `vry_cmp`（`:194-220`、`:308-351`）按同一串格式与请求头逐个比对。

## 4. 后端响应取回：`vbf_beresp2obj`

`varnish/bin/varnishd/cache/cache_fetch.c:167-235`：

- `:182-202`：仅当 `!(oc->flags & OC_F_PRIVATE)` 时调用 `VRY_Create(bo, &vary)`；`varyl > 0` 累加对象分配长度；`varyl < 0` 写 `Illegal 'Vary' header from backend, making this a pass.` 并置 `bo->uncacheable = 1`（`:189-198`）——**畸形 Vary 会让对象退化为 pass，而不是安全降级为不分化**。
- `:204-205`：`http_EstimateWS(bo->beresp, bo->uncacheable ? HTTPH_A_PASS : HTTPH_A_INS)` 估算响应头存储；`:208-209` 不可缓存时置 `OC_F_HFM`。
- `:218-221`：`vary != NULL` 时通过 `ObjSetAttr(..., OA_VARY, varyl, VSB_data(vary))` 把匹配串挂到对象上。
- `:228-232`：`HTTP_Encode` 按 `HTTPH_A_PASS` 或 `HTTPH_A_INS` 过滤并编码响应头进对象。

`cache_fetch.c:606-614` 与 `:1207-1212` 还显示：`VCL_RET_PASS` 或 `VBF_PASS` 会置 `bo->uncacheable = 1`（并分别置 `OC_F_HFP` / `OC_F_HFM`）。

## 5. 查找：`HSH_Lookup` 两级匹配

`varnish/bin/varnishd/cache/cache_hash.c:386-398` 定义 `hsh_vry_match`：若 `req->hash_ignore_vary` 为真直接返回 1；否则从对象取 `OA_VARY`（没有该属性则视为匹配），调用 `VRY_Match(req, vary)`。

`HSH_Lookup`（`:427-590`）流程：

1. `:456-458` 预分配并可选触发哈希边界调试。
2. `:466-481` 若请求来自等待列表且 `hsh_rush_match` 成立，直接命中并计 `oc->hits++`。
3. `:483-490` 用 `req->digest` 做 `hash->lookup(wrk, req->digest, ...)` 定位 `objhead` 并加锁。
4. `:495-502` 若 `req->hash_always_miss`，跳过 Vary 预测直接插入 busyobj 并返回 `HSH_MISS`。
5. `:510-545` 遍历 `oh->objcs` 变体链表，跳过 `OC_F_DYING`/`OC_F_FAILED`，对 busy 对象（`:523-535`）先以 `oc->boc->vary` 做 `hsh_vry_match`（不匹配则 `strangelove++` 并继续），并做 ban 检查（`:540-545`）。
6. `:547-550` 对已完成对象调用 `hsh_vry_match(req, oc, NULL)`，不匹配则 `strangelove++` 并继续。
7. `:559-576` 交由 `req->vcf` 决定 `CONTINUE`/`MISS`/`HIT`/`DEFAULT`，再按 `EXP_Ttl(req, oc) > req->t_req` 判定新鲜命中。

**结构结论**：`digest` 先收敛到基础键 `objhead`，`OA_VARY` 再在同一 `objhead` 下区分变体。Vary 不是摘要输入，但同样决定「能否命中」。

## 6. 变体匹配：`VRY_Match` 逐行判读

`varnish/bin/varnishd/cache/cache_vary.c:290-371`：

- `:292-299` 从 `req->vary_b`（当前请求构造区）与 `vary`（对象匹配串）开始逐条比较。
- `:300-307` 只要 `vary[2]` 非 0 就继续；若当前请求工作区不足则置 `oflo = 1` 退出。
- `:308` 调 `vry_cmp(vary, vsp)`（定义于 `:194-220`）：返回 0 表示同名同值、1 表示不同头名、2 表示同名不同值。
- `:309-351` 当 `i == 1`（不同头名）时，从 `vary + 2` 解出头名字段，用 `http_GetHdr(req->http, hdr, &h)` 取当前请求头值、仅裁尾空格（`:317-323`），缺失则 `lh = 0xffff`，在工作区现造一个匹配条目（`:340-347`）再重比。
- `:352-359`：`i == 0` 双指针前进；`i == 2` 直接返回 0（不匹配）。
- `:361-371`：若工作区溢出，把当前请求 `vsp` 写成终止符并返回 0；否则返回 1（匹配）。

**与 RFC 9111 的对照**：`rfc9111.xml:574-593` 允许空白增删、多行合并与语义等价归一化；Varnish 只做首尾空格裁剪。因此语义等价但字节不同的头（如 `Accept-Language: en;q=0.9,fr;q=0.8` 与 `Accept-Language: fr;q=0.8,en;q=0.9`——仅重排条目、语言与 q 值的对应关系不变，或大小写不同的不敏感值）在 Varnish 中会分裂为不同变体，降低命中率；反过来，Varnish 也不会把语义不同的头误合并。这与 Cloudflare 的 `normalize` 动作形成直接对照。

## 7. 规范与实现对照表

| 维度 | RFC 9111 / 9110 | Varnish 固定提交实现 | 落点 |
| --- | --- | --- | --- |
| 键摘要 | 方法 + URI + Vary 扩展 + 可选材料 | VCL `vcl_hash` 决定 `HSH_AddString` 输入 | `rfc9111.xml:253-271`；`cache_req_fsm.c:1028-1034`；`cache_hash.c:216-226` |
| 头预处理 | 无统一要求 | `Accept-Encoding` 在哈希前按 gzip 能力清洗 | `cache_req_fsm.c:1017-1026` |
| Vary 存储 | 由响应 Vary 头声明 | 编码为 `OA_VARY` 匹配串；解析失败置 `uncacheable` | `cache_vary.c:30-57,80-175`；`cache_fetch.c:182-221` |
| Vary 匹配 | 空白/合并/语义归一化 | 仅裁首尾空格，不做 `q=foo` 归一化 | `rfc9111.xml:574-593`；`cache_vary.c:39-41,290-371` |
| 身份隔离 | 授权请求共享缓存默认禁存 | 需 VCL 与响应策略配合，源码本身不强制 | `rfc9111.xml:472-487`；`cache_fetch.c:606-614,1207-1212` |

---

出处与许可：本页为原创中文拆解（MIT，仓库根 `LICENSE`）；依据本专题 `上游原文/` 归档的固定版本：`httpwg/http-core` 提交 `bde37f634681bd5462568b73aa722af9c9a3ef5e`（IETF Trust 文档许可）、`varnishcache/varnish-cache` `0038dd19804fd92cd8bd4bfe92e5a515a57d5e8e` 与 `nginx/nginx` `2c612a9a887329d52f140ff912ddc13fdc4d06b4`（BSD-2-Clause）、`cloudflare/cloudflare-docs` `1a32f045780625361212566fe08c07ca1205bb79`（CC-BY-4.0）、`OWASP/CheatSheetSeries` `43afc3e61edbd454d7ac72597a95602bd13d16f0`（CC-BY-SA-4.0）、`mdn/content` `bf3ae29c839071db41d54ba917e01b5571a809fc`（CC-BY-SA-2.5 等）；取得时间：2026-12-24 UTC；适用条件：静态阅读与源码/规范行号核对，未安装或编译 Varnish/nginx、未配置 Cloudflare、未发送探测请求、未构造载荷或抓包，结论以固定提交为准。
