# Submarine YAML 实体反序列化

公告：GHSL-2023-015_Submarine；CVE-2023-46302。

JAX-RS 的 YamlEntityProvider 用 SnakeYaml 默认构造器处理 YAML 请求。顶层 loadAs 类型约束没有约束嵌套对象的构造行为。

## 版本与证据

- 受影响/测试版本：>=0.7.0,<0.8.0；测试 0.7.0。
- 修复：0.8.0。
- 条件和缺口：修复提交 1845140883b4bd3228385a556982cbadc19595b6；改用 Jackson YAML。公告含请求及外部 jar 依赖说明，未取得该 jar。
- PoC 状态：复现步骤/请求。GHSL 有请求和 YAML 示例；外部 jar 未下载，依赖与服务环境未离线配齐。

正文中的请求、代码和观测来自上游报告。本库只做静态归档，没有启动目标、安装依赖或运行漏洞代码。

## 出处与代码定位

- GitHub Security Lab：[完整公告](https://securitylab.github.com/advisories/GHSL-2023-015_Submarine/)；取得日期 2026-12-20；上游页面未提供统一修订号，以下 SHA-256 固定本次原 HTML。
- 原 HTML SHA-256：`aaaf318595449042d4e57decada3a44a45e7211479ba395bf90cc5a158fc8eff`。
- <https://github.com/apache/submarine/commit/1845140883b4bd3228385a556982cbadc19595b6>
- <https://github.com/apache/submarine/releases/tag/rel%2Frelease-0.7.0>
- <https://github.com/AdoptOpenJDK/openjdk-jdk9u/blob/bdce31f03903a276abac0efd5fe4bfac4a0b1090/jdk/src/java.scripting/share/classes/javax/script/ScriptEngineManager.java#L74>

已取得的维护者公告、修复或发行页面（上游地址）：

- <https://github.com/advisories/GHSA-8hcr-5x2g-9f7j>
- <https://github.com/apache/submarine/releases/tag/rel%2Frelease-0.8.0>

本说明由本库独立整理，采用 MIT；上游文章及维护者页面的再分发许可仍待核，不因项目代码许可而推定文章许可。
