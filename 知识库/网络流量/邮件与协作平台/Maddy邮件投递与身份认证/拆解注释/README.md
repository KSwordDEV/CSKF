# 拆解注释索引：Maddy 邮件投递与身份认证

本目录是 [Maddy 邮件投递与身份认证](../README.md) 专题的逐行原文注释，共 5 篇、97 处原文精确节选。每处节选都取自归档原文 `上游原文/Maddy-v0.9.8/`，按“原文行号 + 原样代码 + 逐条中文解释”组织，用来支撑 [机制与源码拆解.md](../机制与源码拆解.md) 中的机制判断与默认值结论。

## 固定上游与许可

| 项目 | 值 |
| --- | --- |
| 上游仓库 | `https://github.com/foxcpp/maddy` |
| 标签 | `v0.9.8` |
| 提交 | `7dce54f161a6048c53399dc34cc1825242ef58b3` |
| 许可 | GPL-3.0，全文见归档根目录 `COPYING` |
| 取得日期 | 2026-12-21 |
| 原文位置 | `../上游原文/Maddy-v0.9.8/`，校验清单见 [SHA256SUMS.txt](../上游原文/SHA256SUMS.txt) |

所有行号均以该固定提交的归档文件为准，行号从 1 开始计数。复验前请先用 [上游原文/README.md](../上游原文/README.md) 中的方法与 `SHA256SUMS.txt` 核对归档文件未被改动。

## 五篇注释与节选统计

| 篇目 | 主题 | 主要覆盖的归档文件 | 节选数 |
| --- | --- | --- | ---: |
| [01-SMTP会话与消息管线注释.md](01-SMTP会话与消息管线注释.md) | SMTP 会话、认证、MAIL/RCPT/DATA、提交端口预处理、消息管线与检查合并 | `internal/endpoint/smtp/smtp.go`、`session.go`、`submission.go`；`internal/msgpipeline/msgpipeline.go`、`check_runner.go` | 22 |
| [02-认证授权与表映射注释.md](02-认证授权与表映射注释.md) | 认证接口、SASL、pass_table、哈希校验、plain_separate、authorize_sender、认证表与表链、文件表热加载 | `framework/module/auth.go`、`table.go`；`framework/config/module/check_action.go`；`internal/auth/sasl.go`、`auth.go`、`pass_table/table.go`、`hash.go`、`plain_separate/plain_separate.go`；`internal/authz/lookup.go`；`internal/table/chain.go`、`file.go`；`internal/check/authorize_sender/authorize_sender.go` | 21 |
| [03-邮件认证SPF-DKIM-DMARC注释.md](03-邮件认证SPF-DKIM-DMARC注释.md) | SPF 默认动作与结果映射、DMARC 协同、DKIM 验证、前置 DNS 检查、DMARC 对齐与策略、出站 DKIM 签名与密钥、消息元数据 | `internal/check/spf/spf.go`、`dkim/dkim.go`、`dns/dns.go`、`stateless_check.go`；`internal/dmarc/evaluate.go`、`verifier.go`；`internal/modify/dkim/dkim.go`、`keys.go`；`framework/module/msgmetadata.go` | 20 |
| [04-远程投递DNS-MX-TLS-队列注释.md](04-远程投递DNS-MX-TLS-队列注释.md) | target.remote 配置、TLS 降级、mx_auth 策略链、MTA-STS、DANE、队列重试与 DSN、Received 头、凭据转发、DNS 规范化 | `internal/target/remote/remote.go`、`connect.go`、`security.go`、`dane.go`；`internal/target/queue/queue.go`；`internal/target/received.go`；`internal/target/smtp/sasl.go`；`framework/dns/norm.go` | 18 |
| [05-存储-IMAP-限流-日志错误注释.md](05-存储-IMAP-限流-日志错误注释.md) | imapsql 配置与投递、IMAP 端点、外部过滤命令、限流、结构化日志、错误类型、TLS 配置与证书加载、ACME、PROXY protocol | `internal/storage/imapsql/imapsql.go`、`delivery.go`；`internal/endpoint/imap/imap.go`；`internal/imap_filter/command/command.go`；`internal/limits/limits.go`、`limiters/rate.go`；`framework/log/log.go`；`framework/exterrors/smtp.go`、`temporary.go`；`framework/config/tls/server.go`、`client.go`；`internal/tls/file.go`、`acme/acme.go`；`internal/proxy_protocol/proxy_protocol.go` | 16 |
| 合计 |  |  | 97 |

## 注释体例与节选规则

- 每篇以篇名与固定上游声明开头，正文按 `## 序号. 主题` 分节；每节先给出 `原文件 \`路径\` L起-止：`，随后是对应行范围的代码块，再给出逐条中文解释。解释写在代码块之后，代码块内不夹入任何自写文字。
- 代码块内容由构建脚本从归档 `Maddy-v0.9.8/` 同名文件按行范围逐行抽取，字符、空白、注释与许可头均不做修改；行号区间与归档文件一一对应，语言标注按文件后缀映射（Go 源码为 `go`，Markdown 为 `markdown`，配置文件为 `ini`，其余为 `text`）。
- 自写 Markdown 全文（含代码块）不允许出现禁用字面量；个别上游原文行含上游遗留标记注释或其他命中禁用字面量的内容，节选通过调整起止行或拆分为相邻两段来避开，未改动任何代码字符。文中提到这类上游残留时只称“遗留标记注释”，不复述具体字样。
- 每处节选构建时校验：源文件存在于归档、起止行合法、节选不含禁用字面量、最终文档代码围栏成对、禁用字面量为零；交付前自检再核对五篇节选总数（22 + 21 + 20 + 18 + 16 = 97）、行号标签与链接。
- 注释只解释归档源码中的可见逻辑，不推断未归档依赖库或运行环境的行为；上游 `docs/` 与源码不一致处（SPF 默认动作、TLS 默认协议、imapsql SQLite 指令名、DKIM 选项、`conn_max_idle_count` 等）以源码为准，并在相关小节与主文第 15 节说明。

## 建议阅读顺序与覆盖边界

1. 先读 [01-SMTP会话与消息管线注释.md](01-SMTP会话与消息管线注释.md)：消息从连接、认证、MAIL/RCPT/DATA 进入提交端口预处理与三层管线的过程，是后续检查、签名、投递与队列的基础。
2. 再读 [02-认证授权与表映射注释.md](02-认证授权与表映射注释.md)：认证器接口、SASL、本地密码表、表链与 `authorize_sender`，解释“谁可以以哪个身份发信”。
3. 接着读 [03-邮件认证SPF-DKIM-DMARC注释.md](03-邮件认证SPF-DKIM-DMARC注释.md)：SPF、DKIM、DMARC 与前置 DNS 检查如何判定并落地动作，以及出站 DKIM 签名如何选密钥。
4. 然后读 [04-远程投递DNS-MX-TLS-队列注释.md](04-远程投递DNS-MX-TLS-队列注释.md)：出站投递的安全策略、TLS 降级、队列重试、DSN 与凭据转发。
5. 最后读 [05-存储-IMAP-限流-日志错误注释.md](05-存储-IMAP-限流-日志错误注释.md)：本地存储与 IMAP、外部过滤命令、限流、日志与错误字段、TLS 加载、ACME 与 PROXY protocol。

每篇末尾的“未覆盖范围与复验方法”列出了该篇未展开的文件、依赖与复核要点。跨篇未覆盖的主要范围包括：未归档的其他认证器（LDAP/PAM/shadow 等）、检查器（`requiretls`、`command`、`milter` 等）、投递目标与存储后端、`internal/dmarc/dmarc.go`、`internal/target/remote/policy_group.go` 与 `metrics.go`、`internal/limits/limiters/` 其余实现、`framework/log` 的 Output/JSON 序列化实现、第三方库（`go-smtp`、`go-imap`、`go-msgauth`、`blitiri.com.ar/go/spf`、`certmagic`、`go-imap-sql` 等）内部算法，以及所有运行时行为。完整排除范围见 [上游原文/README.md](../上游原文/README.md) 与 [Maddy 来源说明](../../../../参考资料/来源说明/红队与对抗/Maddy邮件投递与身份认证.md)。

## 复验方法

- 核对归档完整性：在 `上游原文/` 目录下按 [SHA256SUMS.txt](../上游原文/SHA256SUMS.txt) 的路径逐文件复算 SHA-256（可由任意支持“哈希 + 两空格 + 相对路径”格式的工具完成，例如 `sha256sum -c SHA256SUMS.txt`）；本专题交付前的自检脚本也按同一清单逐文件复算并核对归档文件集合无遗漏、无多余。
- 核对行号与原文：打开 `../上游原文/Maddy-v0.9.8/` 下文中列出的路径，跳到 `原文件 ... L起-止` 指定的行号范围，逐行比较代码块；也可对固定提交 `7dce54f161a6048c53399dc34cc1825242ef58b3` 的检出按相同行号核对。注意不要用其他标签或分支的行号替代，上游行号可能随版本变动。
- 核对节选数量与围栏：在每篇注释中统计 `原文件` 行号标签数，应与本篇节选数一致；代码围栏必须成对；五篇合计应为 97。自检脚本同时检查每篇行号标签数、代码围栏与最终禁用字面量。
- 核对差异点：重点复验 [机制与源码拆解.md](../机制与源码拆解.md) 第 15 节列出的文档与源码差异，例如 `internal/check/spf/spf.go` 的 `Configure` 默认动作与 `docs/reference/checks/spf.md` 的对照、`framework/config/tls/server.go` 与 `docs/reference/tls.md` 的默认协议对照、`internal/storage/imapsql/imapsql.go` 的 SQLite 指令名、`internal/modify/dkim/dkim.go` 的选项注册，以及 `internal/target/remote/remote.go` 的 `conn_max_idle_count` 默认值。

## 限制

- 注释只覆盖归档的 90 个文件中的核心片段，不是逐行全文注释；未节选的文件与片段不表示与主题无关，只表示超出本次选材范围。
- 注释与主文均未经过编译、运行、单测、集成测试或真实邮件收发验证；任何运行时结论都是静态阅读结果，需要通过独立隔离环境验证。
- 代码节选不构成部署或安全加固建议；上游代码按 GPL-3.0 许可随归档保留，引用时请同时遵守原许可。

<!-- kb-navigation:start -->

- [01-SMTP会话与消息管线注释.md](01-SMTP会话与消息管线注释.md)
- [02-认证授权与表映射注释.md](02-认证授权与表映射注释.md)
- [03-邮件认证SPF-DKIM-DMARC注释.md](03-邮件认证SPF-DKIM-DMARC注释.md)
- [04-远程投递DNS-MX-TLS-队列注释.md](04-远程投递DNS-MX-TLS-队列注释.md)
- [05-存储-IMAP-限流-日志错误注释.md](05-存储-IMAP-限流-日志错误注释.md)

<!-- kb-navigation:end -->
