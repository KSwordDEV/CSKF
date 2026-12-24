# 上游原文说明：吊销与透明度（R-DEEP-120）

本目录保存 [机制与源码拆解](../机制与源码拆解.md) 与 [代码卡/OCSP与CRL校验](../代码卡/OCSP与CRL校验.md) 引用的固定版本原文，仅做静态阅读与 SHA-256 完整性核对，未运行 OpenSSL 子命令、OCSP 响应器或 CRL 服务。

## 固定版本、来源与许可

| 来源 | URL | 固定 commit/tag | 取得时间 | 许可 |
| --- | --- | --- | --- | --- |
| RFC 5280、6960、6066、6962、9162（IETF） | https://www.rfc-editor.org/rfc/rfc5280.txt 等 | 编号即版本 | 2026-12-24 | IETF Trust BCP 78；RFC 6960/6066/6962 代码组件 Simplified BSD，RFC 9162 代码组件 Revised BSD，RFC 5280 为 2008 年版权声明 |
| openssl/openssl | https://github.com/openssl/openssl | 标签 `openssl-3.6.5`，提交 `c8bd5a57108599ac650bbae77fcabe3109dab2e8` | 2026-12-24 | Apache-2.0（`LICENSE.txt`） |

非 MIT 上游独立归档，不并入自写 MIT 内容；原文件版权头与许可文本保持原样。

## 文件说明

- `RFC5280/rfc5280.txt`：§5.1/5.2 CRL 字段与扩展、§6.1.3(a)(3) 吊销检查输入。
- `RFC6960/rfc6960.txt`：OCSP 请求/响应、响应者证书要求与时间字段。
- `RFC6066/rfc6066.txt`：§8 `status_request` 扩展与 `CertificateStatus` 消息。
- `RFC6962/rfc6962.txt`、`RFC9162/rfc9162.txt`：Merkle 树、SCT 与日志接受准则。
- `openssl-3.6.5/LICENSE.txt`、`apps/{crl,ocsp,verify}.c`、`apps/include/opt.h`、`apps/lib/opt.c`：`crl_check`/`crl_check_all` 标志映射与命令行入口。

排除 vendor、二进制、测试夹具及大于 5 MB 文件。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)，格式为 `<hash>  <相对本目录的路径>`。
