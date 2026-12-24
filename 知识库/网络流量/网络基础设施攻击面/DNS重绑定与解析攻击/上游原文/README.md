# 上游原文清单（DNS rebinding 与解析层攻击）

取得时间：2026-12-24。所有文件均为按固定提交或官方页面复制的原文，未改写；未复制 `html/payloads/` 利用载荷，未运行 DNS/HTTP 服务；校验值见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。

## Singularity of Origin

- 来源 URL：https://github.com/nccgroup/singularity
- 固定提交：`00a04fbaf541d96755662ccfed70a19b7ae782a9`（`git clone --depth 1`）
- 许可：MIT License（见 `singularity/LICENSE`，Copyright (c) 2018 NCC Group Plc）
- 适用条件：仅静态摘录 DNS 重绑定策略、同源请求与浏览器 LNA/DoH 说明，用于检测与出口校验设计；不在非授权网络解析或请求，不复制上游示例域名用于真实请求

| 文件（相对本目录） | 用途 |
| --- | --- |
| `singularity/LICENSE` | MIT 许可全文 |
| `singularity/Readme.md` | 功能范围、LNA/弹出窗口/DoH/WebRTC/DNS Bit 0x20 的背景说明 |
| `singularity/singularity.go` | `DNSRebindingStrategy`、`DNSRebindFromQueryFirstThenSecond()`、`DNSRebindFromQueryMultiA()`、`MakeRebindDNSHandler()`：TTL 0、多 A 与 QNAME 最小化处理 |
| `singularity/commandcontrol.go` | Hook and Control 代理中的 `same-origin`、`no-cache`、`Credentials: include` 与会话 cookie |
| `singularity/firewall.go` | `IPTablesRule.makeAndRunRule()`：以 `tcp-reset` 拒绝触发浏览器地址切换 |

## IETF RFC 官方 HTML 快照

于 2026-12-24 用 `Invoke-WebRequest` 抓取原始 HTML 保存，许可见 RFC 文档版权条款，独立归档，不并入自写 MIT 内容。

| 文件（相对本目录） | 原始 URL | 用途 |
| --- | --- | --- |
| `文档/RFC5452.html` | https://www.rfc-editor.org/rfc/rfc5452.html | DNS 抗伪造应答：源端口随机化、仅接受域内记录与生日攻击前提 |
