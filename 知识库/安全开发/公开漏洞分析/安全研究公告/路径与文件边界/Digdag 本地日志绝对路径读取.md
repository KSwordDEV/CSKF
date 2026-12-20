# Digdag 本地日志绝对路径读取

公告：GHSL-2023-221_digdag；CVE-2024-25125。

日志下载接口在检查工作流访问后，把 fileName 交给本地日志存储实现；文件系统路径仍需独立校验。

## 版本与证据

- 受影响/测试版本：<=0.10.5；测试 0.10.5。
- 修复：0.10.5.1。
- 条件和缺口：仅适用于本地任务日志存储配置；工作流授权通过不代表任意文件路径合法。
- PoC 状态：部分示例。GHSL 给出接口、示例文件路径编码与本地日志配置条件，没有完整请求和实测输出。

正文中的请求、代码和观测来自上游报告。本库只做静态归档，没有启动目标、安装依赖或运行漏洞代码。

## 关联防护与回归资料

以下为机制层面的示例，不是本产品补丁。

- [路径边界检查示例](../../../../Web%E5%AE%89%E5%85%A8/%E8%B7%AF%E5%BE%84%E4%B8%8E%E6%96%87%E4%BB%B6%E5%8C%85%E5%90%AB/%E8%B7%AF%E5%BE%84%E4%BF%AE%E5%A4%8D%EF%BC%9A%E7%94%A8%E7%9C%9F%E5%AE%9E%E8%B7%AF%E5%BE%84%E4%B8%8E%E7%9B%AE%E5%BD%95%E7%9B%B8%E5%AF%B9%E5%85%B3%E7%B3%BB%E6%A3%80%E6%9F%A5%E4%B8%8B%E8%BD%BD%E8%BE%B9%E7%95%8C.md)

## 出处与代码定位

- GitHub Security Lab：[完整公告](https://securitylab.github.com/advisories/GHSL-2023-221_digdag/)；取得日期 2026-12-20；上游页面未提供统一修订号，以下 SHA-256 固定本次原 HTML。
- 原 HTML SHA-256：`0f0e057fd7c2e67531e33567134a1bd626f451fc5e456e27da2c7c6f0d3986f1`。
- <https://github.com/treasure-data/digdag/releases/tag/v0.10.5.1>
- <https://github.com/treasure-data/digdag/security/advisories/GHSA-5mp4-32rr-v3x5>
- <https://github.com/treasure-data/digdag/releases/tag/v0.10.5>
- <https://github.com/treasure-data/digdag/blob/a535f90347cc817b6554df851ddfafd07cf0b93d/digdag-server/src/main/java/io/digdag/server/rs/LogResource.java#L100-L101>
- <https://github.com/treasure-data/digdag/blob/a535f90347cc817b6554df851ddfafd07cf0b93d/digdag-server/src/main/java/io/digdag/server/rs/LogResource.java#L108>
- <https://github.com/treasure-data/digdag/blob/a535f90347cc817b6554df851ddfafd07cf0b93d/digdag-core/src/main/java/io/digdag/core/log/LocalFileLogServerFactory.java#L122-L123>

已取得的维护者公告、修复或发行页面（上游地址）：


本说明由本库独立整理，采用 MIT；上游文章及维护者页面的再分发许可仍待核，不因项目代码许可而推定文章许可。
