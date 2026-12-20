# act 制品服务器路径越界

公告：GHSL-2023-004_act；CVE-2023-22726。

制品上传的 itemPath 与下载的 path 进入文件系统操作前缺少目录约束。需要启用 --artifact-server-path，构建工作流可以触达该服务。

## 版本与证据

- 受影响/测试版本：测试 0.2.35；维护者列 <=0.2.39。
- 修复：0.2.40。
- 条件和缺口：修复版本取维护者 GHSA；曾补取的 0.2.36 release 不含本修复，不作为交付证据。
- PoC 状态：复现步骤/请求。GHSL 包含完整工作流 YAML，要求启用本机制品服务。

正文中的请求、代码和观测来自上游报告。本库只做静态归档，没有启动目标、安装依赖或运行漏洞代码。

## 关联防护与回归资料

以下为机制层面的示例，不是本产品补丁。

- [路径边界检查示例](../../../../Web%E5%AE%89%E5%85%A8/%E8%B7%AF%E5%BE%84%E4%B8%8E%E6%96%87%E4%BB%B6%E5%8C%85%E5%90%AB/%E8%B7%AF%E5%BE%84%E4%BF%AE%E5%A4%8D%EF%BC%9A%E7%94%A8%E7%9C%9F%E5%AE%9E%E8%B7%AF%E5%BE%84%E4%B8%8E%E7%9B%AE%E5%BD%95%E7%9B%B8%E5%AF%B9%E5%85%B3%E7%B3%BB%E6%A3%80%E6%9F%A5%E4%B8%8B%E8%BD%BD%E8%BE%B9%E7%95%8C.md)

## 出处与代码定位

- GitHub Security Lab：[完整公告](https://securitylab.github.com/advisories/GHSL-2023-004_act/)；取得日期 2026-12-20；上游页面未提供统一修订号，以下 SHA-256 固定本次原 HTML。
- 原 HTML SHA-256：`20931316f7804b3c2fd514ecb6b2e4fd432531bf34067acff64d9ad7547f5c66`。
- <https://github.com/nektos/act/releases/tag/v0.2.35>
- <https://github.com/nektos/act/blob/v0.2.35/pkg/artifacts/server.go#LL103C2-L103C2>
- <https://github.com/nektos/act/blob/v0.2.35/pkg/artifacts/server.go#L245>

已取得的维护者公告、修复或发行页面（上游地址）：

- <https://github.com/nektos/act/security/advisories/GHSA-pc99-qmg4-rcff>

本说明由本库独立整理，采用 MIT；上游文章及维护者页面的再分发许可仍待核，不因项目代码许可而推定文章许可。
