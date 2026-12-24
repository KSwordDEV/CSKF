# 上游原文说明：投递设施预热与投递节奏

本目录为 [投递设施.md](../投递设施.md) 的上游原文归档，取得日期 2026-12-24。归档只含纯文本源码、许可与 RFC 原文，逐字节未改动；校验见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)（10 个文件，按 `<sha256>  <相对路径>` 两空格分隔）。

## 固定版本与许可

- 代码上游：<https://github.com/gophish/gophish>，提交 `95618469799295e2c0fec980805a2dfbb818816b`（`git clone --depth 1` 默认分支 HEAD，日期 2024-09-22）。许可：MIT，原文随附 `Gophish/LICENSE`（1,115 字节，`Copyright (c) 2013-2020 Jordan Wright`）。
- 官方标准文档：IETF RFC Editor，取得时间 2026-12-24：
  - <https://www.rfc-editor.org/rfc/rfc7208.txt>（RFC 7208，SPF）
  - <https://www.rfc-editor.org/rfc/rfc6376.txt>（RFC 6376，DKIM）
  - <https://www.rfc-editor.org/rfc/rfc7489.txt>（RFC 7489，DMARC）
  - 许可按 RFC Editor 的 IETF Trust 文档许可执行，原文随附，不并入自写 MIT 内容。

## 文件说明

| 相对路径 | 用途 |
| --- | --- |
| `Gophish/LICENSE` | MIT 许可原文。 |
| `Gophish/models/campaign.go` | `Campaign` 结构、`generateSendDate` 均匀发送窗口、`getCampaignStats`、`AddEvent`、`ErrInvalidSendByDate` 与 `CompleteCampaign`/`DeleteCampaign` 收尾。 |
| `Gophish/models/maillog.go` | `MailLog`、`MaxSendAttempts=8`、`Backoff` 指数退避、`Error`/`Success`/`Lock`/`Unlock` 与 `GetQueuedMailLogs`。 |
| `Gophish/models/smtp.go` | `SMTP` 发送配置字段与校验，用于发送身份与 SMTP 认证面核对。 |
| `Gophish/models/imap.go` | `IMAP` 报告邮箱监控配置、`DefaultIMAPFolder`、`DefaultIMAPFreq=60`、`RestrictDomain` 与 `DeleteReportedCampaignEmail`。 |
| `Gophish/models/result.go` | `Result` 事件状态机：`EventSent`、`EventSendingError`、`StatusRetry`、`EventOpened`、`EventClicked`、`EventDataSubmit`、`EventReported`。 |
| `Gophish/worker/worker.go` | `DefaultWorker.processCampaigns`、`Start`（1 分钟轮询）、`LaunchCampaign` 按 `SendDate` 分批发信与 SMTP 连接复用。 |
| `文档/rfc7208.txt` | SPF 语法、检查与 `include`/`all` 处理原文。 |
| `文档/rfc6376.txt` | DKIM 签名与选择器、公钥发布原文。 |
| `文档/rfc7489.txt` | DMARC 与 SPF/DKIM 对齐、策略与报告原文。 |

## 校验与限制

- 复验：在本目录执行 `sha256sum -c SHA256SUMS.txt`；克隆目录 `git -C <克隆目录> rev-parse HEAD` 应为上述提交号。
- 未安装、启动 Gophish 或连接任何 SMTP/IMAP/公网域名，未发送测试邮件；正文只做静态摘录与流程补写，不得把上游字段写成靶场实测。
