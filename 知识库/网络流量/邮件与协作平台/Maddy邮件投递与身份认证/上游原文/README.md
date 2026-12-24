# 上游原文归档说明：Maddy v0.9.8

本目录保存本次静态分析所依据的 Maddy 上游原文。全部文件从上游仓库固定提交逐字节复制，未做任何修改、裁剪或换行转换。

## 固定版本与许可

- 上游仓库：`https://github.com/foxcpp/maddy`
- 标签：`v0.9.8`（annotated tag）
- 提交：`7dce54f161a6048c53399dc34cc1825242ef58b3`
- 许可：GPL-3.0，全文见 `Maddy-v0.9.8/COPYING`
- 取得日期：2026-12-21
- 归档范围：`Maddy-v0.9.8/` 下全部文件；共 90 个文件，559897 字节，19103 行，最大单文件为 `COPYING`（35149 字节、674 行）。

## 选取与排除原则

选取用于支撑“邮件身份认证、投递判断、转发与审计”专题的核心可读文本文件，涵盖：根目录许可/说明/默认配置/版本与入口文件；`docs/reference/` 中与 SMTP 管线、认证、检查、修饰、投递目标、存储、TLS 相关的参考文档与安全等级、规范、升级说明；`framework/` 中模块接口、配置动作、TLS 配置、DNS、错误分类与日志抽象；`internal/` 中 SMTP/IMAP 端点、消息管线、SPF/DKIM/DMARC 检查与签名、远程投递安全策略、队列、认证与表映射、授权、TLS、限流、IMAP 存储与过滤器、PROXY protocol 等核心实现；以及 `dist/fail2ban/` 下的过滤与封禁配置。

未归档：各类测试文件（`*_test.go`、`tests/`）、构建脚本与打包元数据（`build.sh`、`Dockerfile`、`.golangci.yml`、`.mkdocs.yml`、Helm chart 等）、生成物/二进制/媒体资源、命令行与配置生成辅助代码（`internal/cli`、`cmd/`）、其余未在专题中直接讨论的模块实现（如 `auth.pam`/`auth.ldap`/`auth.dovecot_sasl`/`auth.netauth`/`auth.external`/`auth.shadow`、`check.command`/`check.milter`/`check.rspamd`、`target.smtp`/`target.lmtp`、`storage.blob.fs`/`storage.blob.s3`、`table.regexp`/`table.sql_query`、`blob`、`framework/unicode` 等），以及未选入的文档页、其余 fail2ban 之外的分发文件。排除仅依据静态范围控制，不表示被排除代码与主题无关。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| `(root)` | 7 | 71547 | 1816 |
| `dist/fail2ban` | 4 | 813 | 25 |
| `docs` | 8 | 48164 | 1641 |
| `docs/reference` | 12 | 46471 | 1820 |
| `framework/config` | 4 | 16517 | 532 |
| `framework/dns` | 3 | 18771 | 696 |
| `framework/exterrors` | 3 | 7449 | 242 |
| `framework/log` | 1 | 7991 | 294 |
| `framework/module` | 8 | 27915 | 776 |
| `internal/auth` | 5 | 22389 | 823 |
| `internal/authz` | 1 | 936 | 44 |
| `internal/check` | 5 | 40368 | 1379 |
| `internal/dmarc` | 2 | 13271 | 451 |
| `internal/endpoint` | 5 | 48293 | 1726 |
| `internal/imap_filter` | 1 | 5396 | 223 |
| `internal/limits` | 2 | 9473 | 384 |
| `internal/modify` | 3 | 20397 | 730 |
| `internal/msgpipeline` | 2 | 30232 | 1035 |
| `internal/proxy_protocol` | 1 | 2426 | 107 |
| `internal/storage` | 2 | 18293 | 622 |
| `internal/table` | 2 | 8857 | 399 |
| `internal/target` | 7 | 85628 | 3000 |
| `internal/tls` | 2 | 8300 | 338 |
| 合计 | 90 | 559897 | 19103 |

## 完整文件清单

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `Maddy-v0.9.8/.version` | 6 | 1 |
| `Maddy-v0.9.8/COPYING` | 35149 | 674 |
| `Maddy-v0.9.8/README.md` | 1300 | 25 |
| `Maddy-v0.9.8/config.go` | 3360 | 122 |
| `Maddy-v0.9.8/dist/fail2ban/filter.d/maddy-auth.conf` | 213 | 6 |
| `Maddy-v0.9.8/dist/fail2ban/filter.d/maddy-dictonary-attack.conf` | 367 | 7 |
| `Maddy-v0.9.8/dist/fail2ban/jail.d/maddy-auth.conf` | 91 | 5 |
| `Maddy-v0.9.8/dist/fail2ban/jail.d/maddy-dictonary-attack.conf` | 142 | 7 |
| `Maddy-v0.9.8/docs/internals/specifications.md` | 12719 | 291 |
| `Maddy-v0.9.8/docs/reference/auth/pass_table.md` | 1146 | 44 |
| `Maddy-v0.9.8/docs/reference/checks/actions.md` | 800 | 21 |
| `Maddy-v0.9.8/docs/reference/checks/authorize_sender.md` | 3471 | 132 |
| `Maddy-v0.9.8/docs/reference/checks/spf.md` | 2587 | 97 |
| `Maddy-v0.9.8/docs/reference/endpoints/imap.md` | 3701 | 164 |
| `Maddy-v0.9.8/docs/reference/endpoints/smtp.md` | 8313 | 340 |
| `Maddy-v0.9.8/docs/reference/global-config.md` | 4485 | 153 |
| `Maddy-v0.9.8/docs/reference/modifiers/dkim.md` | 5483 | 225 |
| `Maddy-v0.9.8/docs/reference/modifiers/envelope.md` | 2113 | 66 |
| `Maddy-v0.9.8/docs/reference/smtp-pipeline.md` | 11245 | 408 |
| `Maddy-v0.9.8/docs/reference/storage/imap-filters.md` | 3033 | 87 |
| `Maddy-v0.9.8/docs/reference/storage/imapsql.md` | 5013 | 208 |
| `Maddy-v0.9.8/docs/reference/targets/queue.md` | 3269 | 134 |
| `Maddy-v0.9.8/docs/reference/targets/remote.md` | 7542 | 302 |
| `Maddy-v0.9.8/docs/reference/tls-acme.md` | 4912 | 290 |
| `Maddy-v0.9.8/docs/reference/tls.md` | 4469 | 170 |
| `Maddy-v0.9.8/docs/seclevels.md` | 3818 | 89 |
| `Maddy-v0.9.8/docs/tutorials/alias-to-remote.md` | 4133 | 123 |
| `Maddy-v0.9.8/docs/upgrading.md` | 2383 | 117 |
| `Maddy-v0.9.8/framework/config/module/check_action.go` | 5149 | 184 |
| `Maddy-v0.9.8/framework/config/tls/client.go` | 2600 | 88 |
| `Maddy-v0.9.8/framework/config/tls/general.go` | 5332 | 136 |
| `Maddy-v0.9.8/framework/config/tls/server.go` | 3436 | 124 |
| `Maddy-v0.9.8/framework/dns/dnssec.go` | 13946 | 550 |
| `Maddy-v0.9.8/framework/dns/norm.go` | 2793 | 89 |
| `Maddy-v0.9.8/framework/dns/resolver.go` | 2032 | 57 |
| `Maddy-v0.9.8/framework/exterrors/exterrors.go` | 936 | 22 |
| `Maddy-v0.9.8/framework/exterrors/smtp.go` | 4487 | 146 |
| `Maddy-v0.9.8/framework/exterrors/temporary.go` | 2026 | 74 |
| `Maddy-v0.9.8/framework/log/log.go` | 7991 | 294 |
| `Maddy-v0.9.8/framework/module/auth.go` | 1600 | 44 |
| `Maddy-v0.9.8/framework/module/check.go` | 4202 | 113 |
| `Maddy-v0.9.8/framework/module/delivery_target.go` | 3784 | 93 |
| `Maddy-v0.9.8/framework/module/modifier.go` | 3414 | 83 |
| `Maddy-v0.9.8/framework/module/module.go` | 2363 | 69 |
| `Maddy-v0.9.8/framework/module/msgmetadata.go` | 6405 | 175 |
| `Maddy-v0.9.8/framework/module/mxauth.go` | 4716 | 156 |
| `Maddy-v0.9.8/framework/module/table.go` | 1431 | 43 |
| `Maddy-v0.9.8/go.mod` | 8265 | 174 |
| `Maddy-v0.9.8/internal/auth/auth.go` | 1488 | 53 |
| `Maddy-v0.9.8/internal/auth/pass_table/hash.go` | 5567 | 187 |
| `Maddy-v0.9.8/internal/auth/pass_table/table.go` | 5747 | 204 |
| `Maddy-v0.9.8/internal/auth/plain_separate/plain_separate.go` | 3852 | 161 |
| `Maddy-v0.9.8/internal/auth/sasl.go` | 5735 | 218 |
| `Maddy-v0.9.8/internal/authz/lookup.go` | 936 | 44 |
| `Maddy-v0.9.8/internal/check/authorize_sender/authorize_sender.go` | 9156 | 314 |
| `Maddy-v0.9.8/internal/check/dkim/dkim.go` | 7543 | 275 |
| `Maddy-v0.9.8/internal/check/dns/dns.go` | 4837 | 163 |
| `Maddy-v0.9.8/internal/check/spf/spf.go` | 12138 | 422 |
| `Maddy-v0.9.8/internal/check/stateless_check.go` | 6694 | 205 |
| `Maddy-v0.9.8/internal/dmarc/evaluate.go` | 7767 | 264 |
| `Maddy-v0.9.8/internal/dmarc/verifier.go` | 5504 | 187 |
| `Maddy-v0.9.8/internal/endpoint/imap/imap.go` | 9875 | 340 |
| `Maddy-v0.9.8/internal/endpoint/smtp/metrics.go` | 2635 | 88 |
| `Maddy-v0.9.8/internal/endpoint/smtp/session.go` | 18099 | 702 |
| `Maddy-v0.9.8/internal/endpoint/smtp/smtp.go` | 13598 | 451 |
| `Maddy-v0.9.8/internal/endpoint/smtp/submission.go` | 4086 | 145 |
| `Maddy-v0.9.8/internal/imap_filter/command/command.go` | 5396 | 223 |
| `Maddy-v0.9.8/internal/limits/limiters/rate.go` | 2493 | 117 |
| `Maddy-v0.9.8/internal/limits/limits.go` | 6980 | 267 |
| `Maddy-v0.9.8/internal/modify/dkim/dkim.go` | 10248 | 376 |
| `Maddy-v0.9.8/internal/modify/dkim/keys.go` | 4946 | 188 |
| `Maddy-v0.9.8/internal/modify/replace_addr.go` | 5203 | 166 |
| `Maddy-v0.9.8/internal/msgpipeline/check_runner.go` | 10128 | 355 |
| `Maddy-v0.9.8/internal/msgpipeline/msgpipeline.go` | 20104 | 680 |
| `Maddy-v0.9.8/internal/proxy_protocol/proxy_protocol.go` | 2426 | 107 |
| `Maddy-v0.9.8/internal/storage/imapsql/delivery.go` | 4482 | 157 |
| `Maddy-v0.9.8/internal/storage/imapsql/imapsql.go` | 13811 | 465 |
| `Maddy-v0.9.8/internal/table/chain.go` | 3363 | 135 |
| `Maddy-v0.9.8/internal/table/file.go` | 5494 | 264 |
| `Maddy-v0.9.8/internal/target/queue/queue.go` | 29402 | 1061 |
| `Maddy-v0.9.8/internal/target/received.go` | 3302 | 107 |
| `Maddy-v0.9.8/internal/target/remote/connect.go` | 13220 | 444 |
| `Maddy-v0.9.8/internal/target/remote/dane.go` | 4518 | 158 |
| `Maddy-v0.9.8/internal/target/remote/remote.go` | 14046 | 508 |
| `Maddy-v0.9.8/internal/target/remote/security.go` | 18027 | 639 |
| `Maddy-v0.9.8/internal/target/smtp/sasl.go` | 3113 | 83 |
| `Maddy-v0.9.8/internal/tls/acme/acme.go` | 4252 | 169 |
| `Maddy-v0.9.8/internal/tls/file.go` | 4048 | 169 |
| `Maddy-v0.9.8/maddy.conf` | 4888 | 184 |
| `Maddy-v0.9.8/maddy.go` | 18579 | 636 |

## 校验方式

校验清单见 [SHA256SUMS.txt](SHA256SUMS.txt)。每行格式为“64 位十六进制 SHA-256、两个空格、相对 `上游原文/` 的路径”，采用 UTF-8 无 BOM、LF 换行，不包含本说明文件与校验文件自身。可在 `上游原文/` 目录下用支持该格式的工具逐文件复算，例如 `sha256sum -c SHA256SUMS.txt`；静态自检脚本按同一清单逐文件复算并核对归档文件集合无遗漏、无多余。

## 限制

- 原文归档只反映 `v0.9.8` 标签对应提交的文本内容，不代表上游后续版本、分支或发行补丁的状态。
- 归档文件未包含测试、构建系统与第三方依赖源码，因此无法仅凭本目录复核上游测试行为或完整构建。
- `docs/` 等内容属于上游自述，可能与同版本源码存在差异；本专题的机制判断以归档源码为准，差异在 [机制与源码拆解.md](../机制与源码拆解.md) 中逐项标注。
- 本目录不构成部署建议；未编译、未运行、未执行任何上游代码或配置。

<!-- kb-navigation:start -->

- [Maddy-v0.9.8/](Maddy-v0.9.8/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
