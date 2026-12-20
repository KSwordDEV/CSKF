# Meshery 排序字段 SQL 注入

公告：GHSL-2024-013_GHSL-2024-014_Meshery；CVE-2024-35181、CVE-2024-35182。

资源种类和事件接口把 order/sort 用于 SQL 排序构造。排序项属于标识符/语法位置，不能只依赖值参数化。

## 版本与证据

- 受影响/测试版本：测试 0.7.18；GHSA 列 <0.7.22。
- 修复：0.7.22。
- 条件和缺口：GHSL 概览写 up to v0.7.22，GHSA 写 0.7.22 已修；保留差异。PR 10280 合并提交 b55f6064d0c6a965aee38f30281f99da7dc4420c。
- PoC 状态：复现步骤/请求。GHSL 对两个问题分别给出请求序列，并标明认证 Cookie 条件。

正文中的请求、代码和观测来自上游报告。本库只做静态归档，没有启动目标、安装依赖或运行漏洞代码。

## 关联防护与回归资料

以下为机制层面的示例，不是本产品补丁。

- [参数化、防护与回归资料](../../../../Web%E5%AE%89%E5%85%A8/SQL%E6%B3%A8%E5%85%A5%E4%B8%8E%E5%8F%82%E6%95%B0%E7%BB%91%E5%AE%9A/README.md)

## 出处与代码定位

- GitHub Security Lab：[完整公告](https://securitylab.github.com/advisories/GHSL-2024-013_GHSL-2024-014_Meshery/)；取得日期 2026-12-20；上游页面未提供统一修订号，以下 SHA-256 固定本次原 HTML。
- 原 HTML SHA-256：`85f2168a5655f8406677e7c5480557e3599672a2a88da8c29663c516c0b2b4e6`。
- <https://github.com/meshery/meshery/pull/10280>
- <https://github.com/meshery/meshery/releases/tag/v0.7.18>
- <https://github.com/meshery/meshery/blob/b331f45c9083d7abf6b90105072b04cd22473de7/server/handlers/meshsync_handler.go#L187>
- <https://github.com/meshery/meshery/blob/b331f45c9083d7abf6b90105072b04cd22473de7/server/handlers/events_streamer.go#L52>
- <https://github.com/meshery/meshery/blob/b331f45c9083d7abf6b90105072b04cd22473de7/server/models/events_persister.go#L47>

已取得的维护者公告、修复或发行页面（上游地址）：

- <https://github.com/advisories/GHSA-9f24-jrv4-f8g5>
- <https://github.com/advisories/GHSA-h7cm-jvpp-69xf>

本说明由本库独立整理，采用 MIT；上游文章及维护者页面的再分发许可仍待核，不因项目代码许可而推定文章许可。
