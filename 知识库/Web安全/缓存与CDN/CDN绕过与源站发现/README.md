# CDN 绕过、源站发现与 HTTP/2/HTTP/3 边缘差异（R-AUDIT-16）

## 1. 标题与范围

本文补 RED-HANDOFF 的 R-AUDIT-16 行：源站 DNS / 证书 / 历史记录发现、CDN 回源与缓存规则差异、HTTP/2 与 HTTP/3 在边缘的解析差异。证据状态为 `静态摘录`：结论取自 [上游原文](上游原文/README.md) 中固定提交 `1aba5d73910d359497ce870c8da182435aa40867` 的 `projectdiscovery/cdncheck` 源码与 2026-12-24 抓取的 RFC 9113、RFC 9114、Cloudflare 官方文档 HTML 快照；未编译运行 `cdncheck`，未对任何第三方域名发起主动探测、未抓取真实证书或历史记录，也未验证具体缓存命中率。校验值见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

适用范围：自有或已获书面授权的资产核对与防御配置审查。示例地址只用回环、私网与文档网段（`127.0.0.1`、`10.0.0.0/8`、`192.0.2.10`），占位符 `<DOMAIN>`、`<ORIGIN_HOST>`、`<EDGE_HOST>`、`<ORIGIN_IP>`、`<URI>`、`<CACHE_KEY>`；不提供针对真实第三方部署的绕过步骤，不写真实凭据或回源密钥。

## 2. 机制与材料拆解

### 2.1 CDN 归属判定：IP 段、CNAME 后缀与重叠消歧

上游 [cdncheck.go](上游原文/projectdiscovery-cdncheck/cdncheck.go) 定义 `Client` 含 `cdn`、`waf`、`cloud` 三个 `providerScraper` 与 `retriabledns` 客户端；`NewWithOpts` 在解析参数为空时使用内置 `DefaultResolvers`。`Check(ip net.IP)` 按 `cdn → waf → cloud` 顺序调用 `Match`，命中即返回 `itemType`；`CheckDomainWithFallback(domain)` 先 `Resolve` 再交给 `CheckDomainWithDNSData`，后者注释写明"Since input is domain, as a fallback it queries CNAME records and checks if domain is WAF"：先 `CheckDNSResponse(dnsData)`，未命中再 `retriabledns.CNAME(domain)` 重试。`CheckDNSResponse` 的遍历顺序是 `AAAA → A → CNAME`，其中 CNAME 走 `CheckSuffix`。

上游 [types.go](上游原文/projectdiscovery-cdncheck/types.go) 的 `InputCompiled` 把 `CDN`/`WAF`/`Cloud` 存为 `map[string][]string` 的 CIDR 列表，`Common` 存公共后缀；`providerScraper` 用 `bart.Table[netip.Prefix]` 索引。`Match` 的注释直接指出重叠段问题：

> "Several providers can claim the same address (the generated data contains overlapping ranges ...). Pick the most specific prefix instead and break ties by provider name so the result is stable."

上游 [other.go](上游原文/projectdiscovery-cdncheck/other.go) 的 `suffixToSource` 用 `sync.OnceValue` 把 CNAME 后缀映射到固定 provider，并对 source 排序以避免"a suffix can be listed under several providers"时的不确定性；`cdnWappalyzerTechnologies` 列出 `cloudflare`、`cloudfront`、`akamai`、`fastly` 等技术名到 provider 的映射。

**机制要点**：源站判定的第一步不是"猜 IP"，而是把解析结果与 CNAME 后缀同已知边缘段做集合比对，**未被 CDN 段覆盖的 A/AAAA 才进入候选源站集合**。上游 `Match` 的最长前缀消歧说明重叠段会随运行顺序产生误判，防御侧做资产台账时同样必须固定数据源与匹配规则。

### 2.2 源站 DNS / 证书 / 历史记录的核对维度

- DNS：`CheckDomainWithDNSData` 展示的核查顺序（A/AAAA → CNAME）对应源站发现中的基础记录核对；`CNAME` 暴露的宿主名常显示边缘供应商，而 `MX`、`TXT`、`NS` 与历史 A 记录需从自有 DNS 管理平台或授权被动 DNS 记录中核对，不从本库发起外部查询。
- 证书：自有证书透明日志与资产台账核对 `subject`/`SAN` 中曾出现的 `<ORIGIN_HOST>`、证书签发者变更时间；边缘证书与源站证书不同是常见形态，不能仅凭 SAN 判定源站可达。
- 历史记录：自有 DNS 变更单、CDN 接入工单与旧配置备份给出 `<ORIGIN_IP>` 的迁移时间线；把它与当前边缘 IP 段、回源白名单变更对齐，才能判断"历史解析是否仍指向源站"。

### 2.3 CDN 回源与缓存规则差异

上游 [Cloudflare Cache Rules](上游原文/文档/cloudflare-cache-rules.html) 与 [Cache-Control](上游原文/文档/cloudflare-cache-control.html) 页面给出边缘缓存决策的配置面，其中 Cache-Control 页面写明：

> "Cache-Control directives in the HTTP response from your origin server provide specific caching instructions to intermediary services like Cloudflare." 并要求核对 "Origin Cache Control" 是否开启。

上游 [Cloudflare HTTP headers](上游原文/文档/cloudflare-http-headers.html) 定义 `CF-Connecting-IP`、`True-Client-IP` 等边缘头；上游 [Cloudflare Network](上游原文/文档/cloudflare-network.html) 提供边缘 IP 段与网络端口说明，用于核对回源白名单。

**回源与缓存差异的核对点**：

1. 缓存键（`<CACHE_KEY>`）由 Host、路径、查询串、Cookie 与自定义头共同决定；同一 `<URI>` 在边缘命中时返回缓存副本，未命中或 `Cache-Control: no-store`/`private` 时回源，因此响应头、Age/Cache-Status、Set-Cookie 与 `Vary` 的差异常用于区分边缘与源站行为。
2. 回源 Host / SNI 与边缘 Host 可能不一致；源站若按 `Host` 路由或校验回源头，必须同时核对边缘配置与源站 VirtualHost，而非只看 DNS 解析。
3. 回源白名单：只允许已公布的边缘 IP 段（按 [Cloudflare Network](上游原文/文档/cloudflare-network.html) 快照与当前官方列表核对）访问源站端口；源站不得对公网直接开放 `<ORIGIN_IP>` 的 HTTP 管理端口。
4. 差异只用于**自有资产一致性核验**：比较边缘响应与源站直连响应在状态码、缓存头、压缩与协议版本上的偏差，不构造针对第三方站点的绕过请求。

### 2.4 HTTP/2 与 HTTP/3 的边缘解析差异

上游 [RFC 9113](上游原文/文档/rfc9113.html) §8.3.1 "Request Pseudo-Header Fields" 列出 `:method`、`:scheme`、`:authority`、`:path` 等伪头，并规定 CONNECT 请求"`:scheme` and `:path` pseudo-header fields MUST be omitted"、`:authority` 含目标主机与端口。HTTP/2 在 TCP+TLS 上以 ALPN `h2` 协商，头部经 HPACK 压缩，同一 TCP 连接多路复用。

上游 [RFC 9114](上游原文/文档/rfc9114.html) §3.1.1 "HTTP Alternative Services" 写明：

> "An HTTP origin can advertise the availability of an equivalent HTTP/3 endpoint via the `Alt-Svc` HTTP response header field or the HTTP/2 `ALTSVC` frame ... using the `h3` ALPN token." 示例 `Alt-Svc: h3=":50781"`，"a client MAY attempt to establish a QUIC connection to the indicated host and port"。

同文件 §4.2.1 "Field Compression" 指出 `QPACK uses separate unidirectional streams to modify and track field table state`，§4.3.1 定义 HTTP/3 请求伪头。HTTP/3 在 UDP/443 的 QUIC 上传输，握手与加密合并、连接迁移改变四元组，ALT-SVC 可把客户端从 h2 切到 h3。

**边缘观测差异**：

| 维度 | HTTP/2（TCP + TLS） | HTTP/3（QUIC / UDP） |
| --- | --- | --- |
| 协商 | TLS ALPN `h2` | TLS ALPN `h3`，或 `Alt-Svc`/`ALTSVC` 通告 |
| 头部压缩 | HPACK（连接级状态） | QPACK（独立单向流维护表状态） |
| 连接标识 | 四元组 + TLS 会话 | QUIC Connection ID，支持连接迁移 |
| 中间设备可见性 | 代理可终止 TLS 后记录 `:path`/`:authority` | UDP 加密载荷，传统 TCP 代理看不到请求头；需边缘侧日志 |

边缘层可能终止 h2/h3 后以 HTTP/1.1 回源，也可能保持 h2 回源；因此客户端侧协议与源站侧日志协议不一致属于正常形态，核对时需把"边缘访问日志"与"源站访问日志"按时间窗与 `<CACHE_KEY>` 对齐，而不假设二者逐请求一一对应。

## 3. 检测观测与核对清单

| 观测面 | 信号与字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| DNS 解析日志 | `query`、`qtype_name`（A/AAAA/CNAME）、`answers`、`TTLs`、`rcode_name`；CNAME 后缀命中边缘供应商 | 多租户 CDN 共享 CNAME，不能证明源站 IP；公共 DNS 缓存导致 TTL 与实时值不同 | 写卡时核对 |
| 证书与资产台账 | `subject`、`issuer`、`SAN`、签发/到期时间、证书透明日志变更记录 | 边缘证书与源站证书分离；SAN 含历史域名不等于当前解析 | 写卡时核对 |
| 边缘/源站访问日志 | `host`、`uri`、`status`、`request_time`、`body_bytes_sent`、缓存状态头、`Vary`、`CF-Connecting-IP`（仅自有资产） | 缓存命中/未命中差异、压缩与协商差异均属正常；`CF-Connecting-IP` 在多层代理下可被伪造，须只信任直连边缘的记录 | 写卡时核对 |
| 协议遥测（Zeek/Suricata） | `ssl.log` 的 `server_name`/ALPN、`conn.log` 的 `proto`/`id.resp_p`/`duration`；QUIC Initial 的 SNI/ALPN（依版本） | UDP/443 长流与视频/语音/VPN 重叠；HTTP/2/3 解析支持随传感器版本变化，先核对本地关键字 | 写卡时核对 |
| 源站防火墙日志 | 源地址是否属于公布的边缘 IP 段、目标端口、连接频率 | 云厂商共享 IP 段与合法监控探针；须与回源白名单基线比对 | 写卡时核对 |

核对清单（逐项确认后再写检测规则或代码卡）：

1. [ ] 从自有 DNS 与资产台账导出 `<DOMAIN>` 的 A/AAAA/CNAME 与历史变更记录，确认 `<ORIGIN_HOST>`、`<ORIGIN_IP>` 归属。
2. [ ] 用固定版本的 CIDR / CNAME 后缀数据源核对边缘归属；记录重叠前缀消歧方式，避免不同运行顺序给出不同结论。
3. [ ] 核对源站防火墙仅允许当前官方边缘 IP 段回源，且 `<ORIGIN_IP>` 管理端口不对公网开放。
4. [ ] 核对边缘缓存规则、`Origin Cache Control`、缓存键组成与回源 Host/SNI 设置；记录边缘与源站响应头差异。
5. [ ] 核对 ALPN（`h2`/`h3`）、`Alt-Svc` 通告与传感器对 HTTP/2/3 的解析能力；未确认版本支持时不写死字段假设。
6. [ ] 所有主动探测须另获授权并限定自有资产；ATT&CK ID 未核对前写「写卡时核对」。

## 4. 来源与许可

- 来源 1：projectdiscovery/cdncheck，[cdncheck.go](上游原文/projectdiscovery-cdncheck/cdncheck.go)、[types.go](上游原文/projectdiscovery-cdncheck/types.go)、[other.go](上游原文/projectdiscovery-cdncheck/other.go)、[cmd/cdncheck/main.go](上游原文/projectdiscovery-cdncheck/cmd/cdncheck/main.go)；原始地址 https://github.com/projectdiscovery/cdncheck；固定提交 `1aba5d73910d359497ce870c8da182435aa40867`；取得时间 2026-12-24；许可 MIT License（[LICENSE.md](上游原文/projectdiscovery-cdncheck/LICENSE.md)）。
- 来源 2：IETF RFC 9113（HTTP/2）、RFC 9114（HTTP/3），官方 HTML 快照 [rfc9113.html](上游原文/文档/rfc9113.html)、[rfc9114.html](上游原文/文档/rfc9114.html)，原始地址 https://www.rfc-editor.org/rfc/rfc9113.html 与 https://www.rfc-editor.org/rfc/rfc9114.html；取得时间 2026-12-24；按 IETF Trust 文档许可使用。
- 来源 3：Cloudflare Developer Docs 官方 HTML 快照：[Cache Rules](上游原文/文档/cloudflare-cache-rules.html)、[Cache-Control](上游原文/文档/cloudflare-cache-control.html)、[Network](上游原文/文档/cloudflare-network.html)、[HTTP headers](上游原文/文档/cloudflare-http-headers.html)；原始 URL 与抓取日期见 [上游原文/README.md](上游原文/README.md)；取得时间 2026-12-24；遵守原发布方许可，独立归档，不并入自写 MIT 内容。
- 证据状态：`静态摘录`。未编译或运行 `cdncheck`，未解析真实域名、未抓取证书或历史记录、未重放 HTTP/2/3 流量，未统计缓存命中率与误报率。
- 适用条件：仅用于自有或授权资产的边缘/源站一致性核对与防御配置审查；上游 IP 段与技术名映射随供应商更新，现场须以当前官方列表为准。本文为项目原创补写，采用 MIT 许可（[本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)）；第三方原文遵守各自许可与署名要求。
