# 上游原文清单：OpenSSL 3.5.0 CMS 验签

取得时间：2026-12-24。按固定 tag 浅克隆并稀疏检出后原样复制，未改写、未编译、未运行；逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## OpenSSL 3.5.0（CMS/ECDSA 验签语义）

- 来源 URL：<https://github.com/openssl/openssl>
- 固定 tag / 提交：`openssl-3.5.0` / `636dfadc70ce26f2473870570bfd9ec352806b1d`（`git clone --depth 1 --branch openssl-3.5.0 --filter=blob:none --sparse`）
- 许可：Apache License 2.0（`LICENSE.txt` 全文）。**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态阅读 `CMS_verify()` 签名者证书链校验、`CMS_NO_SIGNER_CERT_VERIFY` 与 `CMS_BINARY` 语义及命令行 `-verify` 参数；不编译 OpenSSL、不执行签名或验签

| 文件（相对本目录） | 用途 |
| --- | --- |
| `openssl-3.5.0/crypto/cms/cms_smime.c` | `CMS_verify()`（307–381 行）：无签名者报 `CMS_R_NO_SIGNERS`、签名者证书缺失报 `CMS_R_SIGNER_CERTIFICATE_NOT_FOUND`、未设置 `CMS_NO_SIGNER_CERT_VERIFY` 时校验证书链；`CMS_BINARY` 影响 `dcont` 的 ASCIICRLF 处理 |
| `openssl-3.5.0/apps/cms.c` | `openssl cms -verify` 命令行参数实现（`-CAfile`、`-certfile`、`-binary`、`-content`、`-nodetach`、`-out` 等，以本机 `--help` 为准） |
| `openssl-3.5.0/include/openssl/cms.h.in` | `CMS_verify` 与 `CMS_NO_SIGNER_CERT_VERIFY`、`CMS_BINARY` 等标志声明模板（构建时生成 `cms.h`） |
| `openssl-3.5.0/LICENSE.txt` | Apache License 2.0 许可全文 |

## 校验

在 `上游原文/` 目录内核对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致；`SHA256SUMS.txt` 自身未列入清单，本说明文件亦不计入上游原件。
