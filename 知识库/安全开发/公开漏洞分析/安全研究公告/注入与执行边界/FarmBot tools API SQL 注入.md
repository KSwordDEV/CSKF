# FarmBot tools API SQL 注入

公告：GHSL-2023-200_FarmBot_Web_App；CVE-2023-45674。

tools API 的 id 进入 join_tool_slot_and_find_by_id，再通过字符串格式化传给 find_by_sql。需已认证用户。

## 版本与证据

- 受影响/测试版本：GHSL 测试 15.8.3；GHSA 表格写 <15.8.3。
- 修复：15.8.4。
- 条件和缺口：GHSA 的受影响边界与测试版不同；保留差异。15.8.4 release 明确说明 SQL 注入修复。
- PoC 状态：复现步骤/请求。GHSL 有带认证占位符的 curl 请求和预期 SQL 注入影响。

正文中的请求、代码和观测来自上游报告。本库只做静态归档，没有启动目标、安装依赖或运行漏洞代码。

## 关联防护与回归资料

以下为机制层面的示例，不是本产品补丁。

- [参数化、防护与回归资料](../../../../Web%E5%AE%89%E5%85%A8/SQL%E6%B3%A8%E5%85%A5%E4%B8%8E%E5%8F%82%E6%95%B0%E7%BB%91%E5%AE%9A/README.md)

## 出处与代码定位

- GitHub Security Lab：[完整公告](https://securitylab.github.com/advisories/GHSL-2023-200_FarmBot_Web_App/)；取得日期 2026-12-20；上游页面未提供统一修订号，以下 SHA-256 固定本次原 HTML。
- 原 HTML SHA-256：`a6ebc07a4266c5d937ebcc2788cbbe983341d4d28c89b8a94d0488c930fcc694`。
- <https://github.com/FarmBot/Farmbot-Web-App/releases/tag/v15.8.4>
- <https://github.com/FarmBot/Farmbot-Web-App/security/advisories/GHSA-pgq5-ff74-g7xq>
- <https://github.com/FarmBot/Farmbot-Web-App/releases/tag/v15.8.3>
- <https://github.com/FarmBot/Farmbot-Web-App/blob/4550dd590c23c67c547f4157484a4a5cec063120/app/controllers/api/tools_controller.rb#L36C52-L36C58>
- <https://github.com/FarmBot/Farmbot-Web-App/blob/4550dd590c23c67c547f4157484a4a5cec063120/app/models/tool.rb#L32C22-L32C37>

已取得的维护者公告、修复或发行页面（上游地址）：


本说明由本库独立整理，采用 MIT；上游文章及维护者页面的再分发许可仍待核，不因项目代码许可而推定文章许可。
