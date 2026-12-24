# 上游原文清单（CDN 识别、缓存与 HTTP/2/HTTP/3）

取得时间：2026-12-24。所有文件均为原文复制或官方页面原始 HTML 保存，未改写；校验值见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 1. projectdiscovery/cdncheck（开源代码）

- 来源 URL：https://github.com/projectdiscovery/cdncheck
- 固定提交：`1aba5d73910d359497ce870c8da182435aa40867`（`git clone --depth 1`）
- 许可：MIT License（见 `projectdiscovery-cdncheck/LICENSE.md`）
- 适用条件：仅静态摘录 IP/CIDR 匹配与 DNS/HTTP 指纹识别逻辑；本库未编译、未运行，不把其 CDN/WAF/云段列表当作源站清单或扫描目标生成依据

| 文件 | 用途 |
| --- | --- |
| `projectdiscovery-cdncheck/LICENSE.md` | MIT 许可全文 |
| `projectdiscovery-cdncheck/cdncheck.go` | `Client`、`NewWithOpts` 等入口与解析依赖 |
| `projectdiscovery-cdncheck/types.go` | `InputCompiled`、`providerScraper`、`Match` 前缀匹配与重叠段消歧 |
| `projectdiscovery-cdncheck/other.go` | 后缀/指纹辅助识别逻辑 |
| `projectdiscovery-cdncheck/cmd/cdncheck/main.go` | 命令行输入、过滤与输出参数 |

## 2. 官方公开文档（HTML 原始页面）

按 `Invoke-WebRequest` 原样保存 HTML，保留原始 URL 与抓取日期 2026-12-24；未做转写，正文引用以段落和条款号定位。

| 文件 | 原始 URL | 许可 / 适用条件 |
| --- | --- | --- |
| `文档/rfc9113.html` | https://www.rfc-editor.org/rfc/rfc9113.html | IETF Trust 文档许可；HTTP/2 伪头与连接语义依据，§8.3.1 等 |
| `文档/rfc9114.html` | https://www.rfc-editor.org/rfc/rfc9114.html | IETF Trust 文档许可；HTTP/3/QUIC 与 Alt-Svc、QPACK 依据，§3.1.1、§4.2.1、§4.3.1 等 |
| `文档/cloudflare-cache-rules.html` | https://developers.cloudflare.com/cache/how-to/cache-rules/ | Cloudflare Developer Docs 原许可；缓存规则配置项与适用计划以抓取时页面为准 |
| `文档/cloudflare-cache-control.html` | https://developers.cloudflare.com/cache/concepts/cache-control/ | 同上；Origin Cache Control、Cache-Control 指令语义 |
| `文档/cloudflare-network.html` | https://developers.cloudflare.com/network/ | 同上；边缘 IP 段与网络端口说明，回源白名单核对依据 |
| `文档/cloudflare-http-headers.html` | https://developers.cloudflare.com/fundamentals/reference/http-headers/ | 同上；`CF-Connecting-IP`、`True-Client-IP` 等边缘头定义 |

> 说明：Cloudflare 页面内容随产品版本变化；本库仅保存 2026-12-24 的静态快照用于条款核对，现场部署须以当前官方文档和自有配置为准。第三方内容与自写 MIT 正文分开，独立归档，不并入自写 MIT 内容。
