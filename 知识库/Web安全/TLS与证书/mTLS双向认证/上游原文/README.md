# 上游原文说明：mTLS 双向认证（R-DEEP-122）

本目录保存 [机制与源码拆解](../机制与源码拆解.md) 与 [代码卡/mTLS网关配置](../代码卡/mTLS网关配置.md) 引用的固定版本原文，仅做静态阅读与 SHA-256 完整性核对，未编译或启动任何上游实现，未建立 TLS 握手。

## 固定版本、来源与许可

| 来源 | URL | 固定 commit/tag | 取得时间 | 许可 |
| --- | --- | --- | --- | --- |
| RFC 8446（IETF） | https://www.rfc-editor.org/rfc/rfc8446.txt | 编号即版本（2018-08） | 2026-12-24 | IETF Trust BCP 78 |
| rustls/rustls | https://github.com/rustls/rustls | 标签 `v/0.23.49`，提交 `b2228364e2f5165f81be82d9d1e8f871a22cf190` | 2026-12-24 | Apache-2.0 OR ISC OR MIT（`LICENSE`） |
| nginx/nginx | https://github.com/nginx/nginx | 标签 `release-1.27.5`，提交 `6ac8b69f06bc10d5503f636da888fa70095b151c` | 2026-12-24 | BSD-2-Clause（`LICENSE`） |
| envoyproxy/envoy | https://github.com/envoyproxy/envoy | 标签 `v1.34.0`，提交 `d7809ba2b07fd869d49bfb122b27f6a7977b4d94` | 2026-12-24 | Apache-2.0（`LICENSE`） |

非 MIT 上游独立归档，不并入自写 MIT 内容；原文件版权头与许可文本保持原样。

## 文件说明

- `RFC8446/rfc8446.txt`：§4.3.2 Certificate Request、§4.4.2 Certificate、§4.4.3 Certificate Verify、§4.4.4 Finished。
- `rustls-0.23.49/LICENSE` 与 `rustls/src/webpki/{client_verifier,server_verifier,verify,anchors}.rs`：客户端证书校验器、匿名策略、吊销默认值与主机名校验入口。
- `nginx-1.27.5/LICENSE` 与 `src/http/modules/ngx_http_ssl_module.c`：`ssl_verify_client` 枚举、CA 文件必填约束与 `ssl_ocsp` 互斥条件。
- `envoy-1.34.0/LICENSE` 与 `source/common/tls/{server_context_config_impl,server_context_impl,connection_info_impl_base}.cc`：`require_client_certificate` 开关与对端证书 SAN 匹配入口。

排除 vendor、二进制、测试夹具及大于 5 MB 的文件。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)，格式为 `<hash>  <相对本目录的路径>`。
