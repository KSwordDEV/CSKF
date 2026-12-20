# TaxonWorks 自动补全 SQL 注入

公告：GHSL-2023-140_TaxonWorks；CVE-2023-43640。

Topic 自动补全将 term 插入 WHERE 字符串，再传给 ORM 查询。已有项目范围过滤并不能抵消表达式结构被改变。

## 版本与证据

- 受影响/测试版本：GHSL 测试 0.33.1；GHSA 表格写 <0.33.1。
- 修复：0.34.0。
- 条件和缺口：受影响边界存在上游差异，保留测试版 0.33.1 与 GHSA 的严格小于写法，不擅自统一；版本标签提交不是专用修复提交。
- PoC 状态：复现步骤/请求。GHSL 有 curl 请求、认证条件和数据库查询现象；会话占位符需替换。

正文中的请求、代码和观测来自上游报告。本库只做静态归档，没有启动目标、安装依赖或运行漏洞代码。

## 关联防护与回归资料

以下为机制层面的示例，不是本产品补丁。

- [参数化、防护与回归资料](../../../../Web%E5%AE%89%E5%85%A8/SQL%E6%B3%A8%E5%85%A5%E4%B8%8E%E5%8F%82%E6%95%B0%E7%BB%91%E5%AE%9A/README.md)

## 出处与代码定位

- GitHub Security Lab：[完整公告](https://securitylab.github.com/advisories/GHSL-2023-140_TaxonWorks/)；取得日期 2026-12-20；上游页面未提供统一修订号，以下 SHA-256 固定本次原 HTML。
- 原 HTML SHA-256：`66ceeb225534832817d702d2364112fc71830852897eab37116ab885cdde6c3e`。
- <https://github.com/SpeciesFileGroup/taxonworks/releases/tag/v0.34.0>
- <https://github.com/SpeciesFileGroup/taxonworks/security/advisories/GHSA-m9p2-jxr6-4p6c>
- <https://github.com/SpeciesFileGroup/taxonworks/releases/tag/v0.33.1>
- <https://github.com/SpeciesFileGroup/taxonworks/blob/9dc7824898f869ac939b67955c1daed332dbd8a2/app/models/topic.rb#L26>
- <https://github.com/SpeciesFileGroup/taxonworks/blob/9dc7824898f869ac939b67955c1daed332dbd8a2/app/models/topic.rb#L29>
- <https://github.com/SpeciesFileGroup/taxonworks/blob/9dc7824898f869ac939b67955c1daed332dbd8a2/app/controllers/topics_controller.rb#L66>

已取得的维护者公告、修复或发行页面（上游地址）：


本说明由本库独立整理，采用 MIT；上游文章及维护者页面的再分发许可仍待核，不因项目代码许可而推定文章许可。
