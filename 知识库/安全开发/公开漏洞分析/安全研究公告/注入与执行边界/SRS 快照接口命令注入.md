# SRS 快照接口命令注入

公告：GHSL-2023-025_SRS；CVE-2023-34105。

api-server 接收快照 POST 数据后，将流名等输入带入外部命令构造。公告追踪 JSON 解析、任务创建和命令调用之间的数据流。

## 版本与证据

- 受影响/测试版本：测试 v4.0-r4；完整受影响范围未列明。
- 修复：5.0.157 / 6.0.48。
- 条件和缺口：两个维护分支的修复提交均已保存在补充证据 HTML；需要区分 api-server 与主服务部署。
- PoC 状态：无独立 PoC。GHSL 有完整数据流和三个根因代码块，没有独立触发请求。

正文中的请求、代码和观测来自上游报告。本库只做静态归档，没有启动目标、安装依赖或运行漏洞代码。

## 出处与代码定位

- GitHub Security Lab：[完整公告](https://securitylab.github.com/advisories/GHSL-2023-025_SRS/)；取得日期 2026-12-20；上游页面未提供统一修订号，以下 SHA-256 固定本次原 HTML。
- 原 HTML SHA-256：`9b567c7c5aa52e4a32cbff946c5eaa1cc98c2ab90a00665b706bf35b3a2e901a`。
- <https://github.com/ossrs/srs/commit/1e43bb6b9fe7d6e0d5ffda6410d1206e8e7c1fb1>
- <https://github.com/ossrs/srs/commit/1d878c2daaf913ad01c6d0bc2f247116c8050338>
- <https://github.com/ossrs/srs/releases/tag/v4.0-r4>
- <https://github.com/ossrs/srs/blob/1d11d02e4b82fc3f37e4b048cff483b1581482c1/trunk/research/api-server/server.go#L761>

已取得的维护者公告、修复或发行页面（上游地址）：


本说明由本库独立整理，采用 MIT；上游文章及维护者页面的再分发许可仍待核，不因项目代码许可而推定文章许可。
