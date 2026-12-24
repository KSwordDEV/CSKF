# 上游原文归档说明（Redis / MongoDB / Elasticsearch 未授权访问面）

本目录保存本专题静态核对所引用的三份公开上游真实文件副本，仅用于离线核对与引用。原件版权与许可归各上游；所有文件保持上游字节原样，未改写源码、配置或文档。取得日期统一为 **2026-12-24**，均为固定标签浅克隆后按路径复制，排除 vendor、二进制与大于 5 MB 的文件。

| 目录 | 来源 URL / 仓库 | 固定 tag 与提交 | 许可 | 选取范围与排除 |
| --- | --- | --- | --- | --- |
| `redis-7.2.9/` | https://github.com/redis/redis | tag `7.2.9` → `080b99d9827eac9e8a6639922d64b8a8cc5c930c` | BSD-3-Clause（[COPYING](redis-7.2.9/COPYING)） | 4 个源文件 + `COPYING`：`redis.conf`、`src/networking.c`、`src/acl.c`、`src/config.c`。排除 `deps/`、测试、二进制与其余源码。 |
| `mongodb-r7.0.19/` | https://github.com/mongodb/mongo | tag `r7.0.19` → `6cf88233f0c649695862b1b5be20c04b87f7e8f1` | SSPL-1.0（[LICENSE-Community.txt](mongodb-r7.0.19/LICENSE-Community.txt)） | 4 个源文件 + `LICENSE-Community.txt`：`src/mongo/transport/asio/asio_transport_layer.cpp`、`src/mongo/db/auth/authorization_session_impl.cpp`、`src/mongo/db/auth/authorization_manager_impl.cpp`、`src/mongo/db/auth/authorization_checks.cpp`。排除 `src/third_party/`、构建产物、测试与其余源码。 |
| `elasticsearch-v8.15.5/` | https://github.com/elastic/elasticsearch | tag `v8.15.5` → `b10896bcfe167cce44a84ba2771d101fb596d40d` | Elastic License 2.0 / SSPL-1.0 / AGPLv3 三许可（[LICENSE.txt](elasticsearch-v8.15.5/LICENSE.txt)） | 4 个源文件/文档 + `LICENSE.txt`：`x-pack/plugin/core/src/main/java/org/elasticsearch/xpack/core/XPackSettings.java`、`x-pack/plugin/security/src/main/java/org/elasticsearch/xpack/security/Security.java`、`docs/reference/settings/security-settings.asciidoc`、`docs/reference/security/configuring-stack-security.asciidoc`。排除 `libs/`、`modules/`、测试、构建脚本与其余源码。 |

固定提交由 `git rev-parse HEAD` 在 `work/20261223-orchestrator/tmp/b05/` 临时浅克隆中核验；临时克隆不入库。仓库 URL 仅作出处记录，离线核对时不重新联网。

## 许可边界

三份上游均**非 MIT 许可**：Redis 为 BSD-3-Clause，MongoDB 为 SSPL-1.0，Elasticsearch 为 Elastic License 2.0 / SSPL-1.0 / AGPLv3 三许可。**独立归档，不并入自写 MIT 内容**；再分发须同时保留各目录许可文件及文件头声明，本库不对其许可作法律解释。

## 文件说明与校验

- 共 15 个归档文件，逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)，路径相对本目录（形如 `redis-7.2.9/redis.conf`）。
- 所有行号均相对上述固定提交下的原始文件；正文摘录不改动原始字符。
- 校验方式：在本目录执行 `Get-FileHash -Algorithm SHA256 <相对路径>` 与清单逐行比对，或 `sha256sum -c SHA256SUMS.txt`。
- 归档为静态资料：未编译、未启动任何数据库服务、未执行任何命令或网络探测。

<!-- kb-navigation:start -->

- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
