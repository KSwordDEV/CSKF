# 上游原文说明：ACME 与 CAA（R-DEEP-121）

本目录保存 [代码卡/ACME订单与CAA核查](../代码卡/ACME订单与CAA核查.md) 引用的固定版本原文，仅做静态阅读与 SHA-256 完整性核对，未部署 Kubernetes、未安装 cert-manager、未访问 ACME 服务器或 DNS 解析器。

## 固定版本、来源与许可

| 来源 | URL | 固定 commit/tag | 取得时间 | 许可 |
| --- | --- | --- | --- | --- |
| RFC 8555、8659、8737、8738、9773（IETF） | https://www.rfc-editor.org/rfc/rfc8555.txt 等 | 编号即版本 | 2026-12-24（从库内既有归档复制） | IETF Trust BCP 78；8555/8659/8737/8738 代码组件 Simplified BSD，9773 代码组件 Revised BSD |
| cert-manager/cert-manager | https://github.com/cert-manager/cert-manager | 标签 `v1.22.0`，提交 `33474b711d73750e9b912e0a4f5daf22cb9aff4d` | 2026-12-24（从库内既有归档复制） | Apache-2.0（`LICENSE`） |

非 MIT 上游独立归档，不并入自写 MIT 内容；原文件版权头与许可文本保持原样。

## 文件说明

- `RFC8555/rfc8555.txt`：ACME 目录 `caaIdentities`、订单与挑战流程。
- `RFC8659/rfc8659.txt`：§3 Relevant RRset 与 CAA 检查、§4.2/4.3 `issue`/`issuewild`。
- `RFC8737/rfc8737.txt`：TLS-ALPN-01 验证扩展；`RFC8738/rfc8738.txt`：IP 标识符验证约束（§3 禁止 `dns-01`）。
- `RFC9773/rfc9773.txt`：§3/§4.1 ARI Directory 字段与 `renewalInfo` 路径构造。
- `cert-manager-v1.22.0/LICENSE` 与 `pkg/apis/acme/v1/{types_order,types_challenge}.go`、`pkg/controller/acmeorders/sync.go`、`pkg/controller/acmechallenges/sync.go`、`pkg/acme/util.go`：订单、挑战状态机与 ARI 开关源码。

排除 vendor、二进制及大于 5 MB 的文件。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)，格式为 `<hash>  <相对本目录的路径>`。
