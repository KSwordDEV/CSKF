# Redisson 服务端响应对象反序列化

公告：GHSL-2023-053_Redisson；CVE-2023-42809。

客户端从 Redis 服务端响应中还原对象；恶意服务端与可用对象类共同决定影响。SerializationCodec 的使用路径是关键前提。

## 版本与证据

- 受影响/测试版本：<3.22.0；测试 3.20.0。
- 修复：3.22.0 提供限制能力，仍须按配置检查。
- 条件和缺口：修复提交 fe6a2571801656ff1599ef87bdee20f519a5d1fe 增加可选 allowedClasses；公告明确保留 Kryo5Codec 等修后风险，不把升级等同于默认安全。
- PoC 状态：部分示例。GHSL 有客户端、截取的 Netty handler 和载荷生成命令；省略服务端支架，不是可直接编译的完整工程。

正文中的请求、代码和观测来自上游报告。本库只做静态归档，没有启动目标、安装依赖或运行漏洞代码。

## 出处与代码定位

- GitHub Security Lab：[完整公告](https://securitylab.github.com/advisories/GHSL-2023-053_Redisson/)；取得日期 2026-12-20；上游页面未提供统一修订号，以下 SHA-256 固定本次原 HTML。
- 原 HTML SHA-256：`a0d1f70fa6c4df50c1d92d3bc5020c512815cbb03f93e9e03628088f92a82f0c`。
- <https://github.com/redisson/redisson/commit/fe6a2571801656ff1599ef87bdee20f519a5d1fe>
- <https://github.com/redisson/redisson/releases/tag/redisson-3.20.0>
- <https://github.com/redisson/redisson/blob/ccfa6c21d022943180bb6c676082cc1d56472fbb/redisson/src/main/java/org/redisson/client/handler/RedisChannelInitializer.java#L99>
- <https://github.com/redisson/redisson/blob/ccfa6c21d022943180bb6c676082cc1d56472fbb/redisson/src/main/java/org/redisson/client/handler/CommandDecoder.java#L78>
- <https://github.com/redisson/redisson/blob/ccfa6c21d022943180bb6c676082cc1d56472fbb/redisson/src/main/java/org/redisson/client/handler/CommandDecoder.java#L493>
- <https://github.com/redisson/redisson/blob/ccfa6c21d022943180bb6c676082cc1d56472fbb/redisson/src/main/java/org/redisson/client/handler/CommandDecoder.java#L389>
- <https://github.com/redisson/redisson/blob/ccfa6c21d022943180bb6c676082cc1d56472fbb/redisson/src/main/java/org/redisson/codec/SerializationCodec.java#L40>
- <https://github.com/redisson/redisson/blob/ccfa6c21d022943180bb6c676082cc1d56472fbb/redisson/src/main/java/org/redisson/codec/CustomObjectInputStream.java#L41>

已取得的维护者公告、修复或发行页面（上游地址）：

- <https://github.com/advisories/GHSA-4hvc-qwr2-f8rv>
- <https://github.com/redisson/redisson/releases/tag/redisson-3.22.0>

本说明由本库独立整理，采用 MIT；上游文章及维护者页面的再分发许可仍待核，不因项目代码许可而推定文章许可。
