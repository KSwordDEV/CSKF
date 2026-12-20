# Sentry 跨组织事件 IDOR

公告：GHSL-2025-130_Sentry；CVE-2026-26004。

GroupEventJsonView 只拿活动组织建立访问上下文，查 group_id 时却未传 organization，导致对象所属组织未约束。

## 版本与证据

- 受影响/测试版本：测试 25.12.0；修复版本号未由本地 GHSL/PR 明示。
- 修复：2026-01-02 PR 105601 合并；首个发行版待核。
- 条件和缺口：修复合并提交 45bc78fd57514a04eb62e73dd1eeb3ca2d723997 已归档；26.1.0 release 作为版本上下文，不能仅据标签断言该项进入版本。
- PoC 状态：复现步骤/请求。GHSL 有两个组织的测试步骤、curl 请求与返回事件现象。

正文中的请求、代码和观测来自上游报告。本库只做静态归档，没有启动目标、安装依赖或运行漏洞代码。

## 关联防护与回归资料

以下为机制层面的示例，不是本产品补丁。

- [对象归属查询示例](../../../../Web%E5%AE%89%E5%85%A8/%E5%AF%B9%E8%B1%A1%E6%9D%83%E9%99%90/IDOR%20%E4%BF%AE%E5%A4%8D%EF%BC%9A%E5%9C%A8%E5%AF%B9%E8%B1%A1%E6%9F%A5%E8%AF%A2%E4%B8%AD%E5%90%8C%E6%97%B6%E7%BA%A6%E6%9D%9F%E9%A1%B9%E7%9B%AE%20ID%20%E4%B8%8E%E5%BD%93%E5%89%8D%E6%89%80%E6%9C%89%E8%80%85.md)

## 出处与代码定位

- GitHub Security Lab：[完整公告](https://securitylab.github.com/advisories/GHSL-2025-130_Sentry/)；取得日期 2026-12-20；上游页面未提供统一修订号，以下 SHA-256 固定本次原 HTML。
- 原 HTML SHA-256：`d10f630ccf35ccbdb8f73a577b187bd83f80c345ca243bc2a175bc506e7a25a3`。
- <https://github.com/getsentry/sentry/pull/105601>
- <https://github.com/getsentry/sentry/releases/tag/25.12.0>
- <https://github.com/getsentry/sentry/blob/6acda13d85b4d3bc383a99968d6d9ca4607ea2ca/src/sentry/web/frontend/group_event_json.py#L14>
- <https://github.com/getsentry/sentry/blob/6acda13d85b4d3bc383a99968d6d9ca4607ea2ca/src/sentry/web/frontend/group_event_json.py#L18>
- <https://github.com/getsentry/sentry/blob/f59e4d6e9e65a27766f5a571be243a8e28a8f21c/src/sentry/web/frontend/base.py#L549>
- <https://github.com/getsentry/sentry/blob/f59e4d6e9e65a27766f5a571be243a8e28a8f21c/src/sentry/web/frontend/base.py#L561>
- <https://github.com/getsentry/sentry/blob/f59e4d6e9e65a27766f5a571be243a8e28a8f21c/src/sentry/web/frontend/base.py#L575>
- <https://github.com/getsentry/sentry/blob/f59e4d6e9e65a27766f5a571be243a8e28a8f21c/src/sentry/web/frontend/base.py#L683>

已取得的维护者公告、修复或发行页面（上游地址）：

- <https://github.com/getsentry/sentry/releases/tag/26.1.0>

本说明由本库独立整理，采用 MIT；上游文章及维护者页面的再分发许可仍待核，不因项目代码许可而推定文章许可。
