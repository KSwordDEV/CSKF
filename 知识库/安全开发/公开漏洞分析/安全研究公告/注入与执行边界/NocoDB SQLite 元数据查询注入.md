# NocoDB SQLite 元数据查询注入

公告：GHSL-2023-141_nocodb_nocodb；CVE-2023-43794。

具备 creator 权限的用户控制建表入口中的 table_name，值进入 SqliteClient.triggerList 的 SQL 构造。

## 版本与证据

- 受影响/测试版本：GHSA 列 0.109.2；GHSL 同版测试。
- 修复：0.111.0。
- 条件和缺口：公告给出代理捕获请求、替换字段与观察延迟的三步 PoC。约 30 秒是上游报告的现象，依赖硬件；没有独立脚本，也没有本机执行。
- PoC 状态：复现步骤/请求。GHSL 有三步代理复现、table_name 实验输入及延迟现象；无独立脚本。

正文中的请求、代码和观测来自上游报告。本库只做静态归档，没有启动目标、安装依赖或运行漏洞代码。

## 关联防护与回归资料

以下为机制层面的示例，不是本产品补丁。

- [参数化、防护与回归资料](../../../../Web%E5%AE%89%E5%85%A8/SQL%E6%B3%A8%E5%85%A5%E4%B8%8E%E5%8F%82%E6%95%B0%E7%BB%91%E5%AE%9A/README.md)

## 出处与代码定位

- GitHub Security Lab：[完整公告](https://securitylab.github.com/advisories/GHSL-2023-141_nocodb_nocodb/)；取得日期 2026-12-20；上游页面未提供统一修订号，以下 SHA-256 固定本次原 HTML。
- 原 HTML SHA-256：`cce1a2a21e01eebae0bc3743b5bbac2d035876b66ba060b0c13487062c91513d`。
- <https://github.com/nocodb/nocodb/security/advisories/GHSA-3m5q-q39v-xf8f>
- <https://github.com/nocodb/nocodb/releases/tag/0.109.2>
- <https://github.com/nocodb/nocodb/blob/3ec82824eeb2295f6b67fd67e7d6049784b41221/packages/nocodb/src/db/sql-client/lib/sqlite/SqliteClient.ts#L628-L654>
- <https://github.com/nocodb/nocodb/blob/3ec82824eeb2295f6b67fd67e7d6049784b41221/packages/nocodb/src/db/sql-client/lib/sqlite/SqliteClient.ts#L637>
- <https://github.com/nocodb/nocodb/blob/3ec82824eeb2295f6b67fd67e7d6049784b41221/packages/nocodb/src/controllers/tables.controller.ts#L63>

已取得的维护者公告、修复或发行页面（上游地址）：

- <https://github.com/nocodb/nocodb/releases/tag/0.111.0>

本说明由本库独立整理，采用 MIT；上游文章及维护者页面的再分发许可仍待核，不因项目代码许可而推定文章许可。
