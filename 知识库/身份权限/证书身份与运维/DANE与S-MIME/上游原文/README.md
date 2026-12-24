# 上游原文说明：DANE、S/MIME 与时间戳（R-DEEP-123）

本目录保存 [命令卡/TLSA与邮件签名校验](../命令卡/TLSA与邮件签名校验.md) 引用的固定版本原文，仅做静态阅读与 SHA-256 完整性核对，未执行 DNS 查询、邮件签名或 TSA 命令。

## 固定版本、来源与许可

| 来源 | URL | 固定 commit/tag | 取得时间 | 许可 |
| --- | --- | --- | --- | --- |
| RFC 6698、8551、3161（IETF） | https://www.rfc-editor.org/rfc/rfc6698.txt 等 | 编号即版本 | 2026-12-24 | IETF Trust BCP 78 |
| openssl/openssl | https://github.com/openssl/openssl | 标签 `openssl-3.6.5`，提交 `c8bd5a57108599ac650bbae77fcabe3109dab2e8` | 2026-12-24 | Apache-2.0（`LICENSE.txt`） |

非 MIT 上游独立归档，不并入自写 MIT 内容；原文件版权头与许可文本保持原样。

## 文件说明

- `RFC6698/rfc6698.txt`：§2.1 TLSA RR 四元组与 Certificate Usage 0～3。
- `RFC8551/rfc8551.txt`：§3.1 MIME 规范化与传输编码、§3.2 `application/pkcs7-mime`、§4.2/4.3 签名生成与验证。
- `RFC3161/rfc3161.txt`：§2.1/2.2 TSA 要求与 `TimeStampReq`/`TimeStampResp` 事务及令牌校验义务。
- `openssl-3.6.5/LICENSE.txt` 与 `apps/{ts,smime,verify}.c`：`ts -query/-reply/-verify`、`smime -sign/-verify` 选项表与 `verify` 入口。

排除 vendor、二进制、测试夹具及大于 5 MB 的文件。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)，格式为 `<hash>  <相对本目录的路径>`。
