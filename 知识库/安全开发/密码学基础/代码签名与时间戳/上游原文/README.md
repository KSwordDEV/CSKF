# 代码签名与时间戳：上游原文归档说明

取得日期：2026-12-24。本目录保存「代码签名与时间戳」专题选定的 `cosign` 源码、许可证与 RFC 3161 全文，供离线核对。所有文件按上游相对路径原样保存，未改写；单文件均小于 5 MB。校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源总表

| 归档目录 | 上游与固定版本 | 许可依据 | 数量 |
| --- | --- | --- | --- |
| `cosign/` | [sigstore/cosign](https://github.com/sigstore/cosign)，标签 `v3.1.7`，提交 `b885999ed48e497e2d8992e9bb89a3b69eedf687` | Apache-2.0（`cosign/LICENSE`） | 6（1 许可 + 5 源码） |
| `RFC3161/` | [RFC 3161](https://www.rfc-editor.org/rfc/rfc3161.txt)，2001-08，Standards Track，Internet X.509 PKI Time-Stamp Protocol (TSP) | IETF Trust 文档条款（BCP 78）；2001 年版权声明 | 1 |

上表数量不计本说明与 `SHA256SUMS.txt`。独立归档，不并入自写 MIT 内容。

## 文件说明

```text
cosign/LICENSE
cosign/pkg/cosign/tsa.go
cosign/pkg/cosign/bundle/tsa.go
cosign/pkg/cosign/bundle/sign.go
cosign/pkg/cosign/verify.go
cosign/cmd/cosign/cli/sign/sign_blob.go
RFC3161/rfc3161.txt
```

- `tsa.go`：从 TUF 目标或本地 PEM 文件装载 TSA 证书链，按 CA 自签与否拆分为 leaf/intermediate/root，并要求恰有一个叶证书与至少一个根证书。
- `bundle/tsa.go`：RFC 3161 时间戳元数据结构 `RFC3161Timestamp`（保存 DER 编码的 `TimeStampResponse`）及转换函数。
- `bundle/sign.go`：签名包构造时按 `TimestampAuthorityURLs()` 选择 TSA 服务、设置 30 秒超时与 1 次重试，Rekor v2 下要求提供 TSA。
- `verify.go`：`CheckOpts` 中的 `TSACertificate`、`TSARootCertificates`、`TSAIntermediateCertificates`、`UseSignedTimestamps`、`TimestampThreshold` 及 RFC 3161 时间戳验证调用链。
- `sign_blob.go`：对载荷做哈希、构造签名包、生成可选 TSA 客户端传输、输出签名/证书/时间戳文件。
- `rfc3161.txt`：`TimeStampReq`、`TimeStampResp`、`TSTInfo`、TSA 证书要求与验证步骤的协议原文。

## 排除范围与许可差异

- 未复制 cosign 其余 CLI、签名后端、测试、镜像与站点文件；未复制 Windows Authenticode、Apple codesign/notary 的官方文档正文，专题正文仅按公开文档 URL 与名称作「文档核对」说明。
- `cosign` 为 Apache-2.0；归档保留 `LICENSE` 原文，不合并改写。RFC 3161 为 IETF 文档条款，保留 RFC Editor 纯文本与版权声明。
- 校验方式：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`，逐行比对 7 个文件。
