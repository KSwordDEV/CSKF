# 上游原文清单（NTP 与时间同步攻击面）

取得时间：2026-12-24。所有文件均为按固定提交或官方页面复制的原文，未改写、未部署示例密钥；校验值见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。

## chrony

- 来源 URL：https://github.com/mlichvar/chrony
- 固定提交：`484d5c507665f6f69fe7892431328c47bcc2315a`（`git clone --depth 1`）
- 许可：GNU General Public License v2（见 `chrony/COPYING`）；独立归档，不并入自写 MIT 内容
- 适用条件：仅静态摘录时间源、认证与访问控制机制；示例密钥文件仅作格式说明，禁止使用其中键值，不向外部时间服务发送探测或伪造报文

| 文件（相对本目录） | 用途 |
| --- | --- |
| `chrony/COPYING` | GNU GPL v2 许可全文 |
| `chrony/conf.c` | `server`/`pool`/`keyfile`/`allow`/`deny`/`makestep`/`authselectmode` 指令解析 |
| `chrony/ntp_auth.c` | `NAU_CheckRequestAuth()`、`NAU_CheckResponseAuth()`：对称密钥与 NTS 校验分支 |
| `chrony/ntp_core.c` | `parse_packet()`、`NCR_ProcessRxKnown()`：长度/版本/模式与认证模式判定 |
| `chrony/examples/chrony.conf.example3` | `driftfile`、`keyfile`、`ntsdumpdir` 与 NTS 配置说明 |
| `chrony/examples/chrony.keys.example` | 对称密钥文件格式与权限/随机生成要求（仅格式，不含可用密钥） |

## IETF RFC 官方 HTML 快照

于 2026-12-24 用 `Invoke-WebRequest` 抓取原始 HTML 保存，许可见 RFC 文档版权条款，独立归档，不并入自写 MIT 内容。

| 文件（相对本目录） | 原始 URL | 用途 |
| --- | --- | --- |
| `文档/RFC5905.html` | https://www.rfc-editor.org/rfc/rfc5905.html | NTPv4 报文头、扩展字段、MAC、Kiss-o'-Death 与认证状态 |
