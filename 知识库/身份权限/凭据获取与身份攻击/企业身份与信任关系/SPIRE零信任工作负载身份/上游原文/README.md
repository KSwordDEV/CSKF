# 上游原文：spiffe/spire v1.16.1（固定提交）

本目录保存专题 [SPIRE 零信任工作负载身份](../README.md) 所依据的上游原文节选。固定上游为 [spiffe/spire](https://github.com/spiffe/spire) 标签 `v1.16.1`（annotated tag 对象 `9f6b8f8e9b2e391c6c27d8b124edaa31d59fe750`），解引用提交 `c81100d0ea9d9975dfdc12a378cdc3ad25b41a5a`，提交日期 `2026-12-14T12:18:17-03:00`，提交主题 `Update CHANGELOG for 1.16.1 release (#7497)`，许可 Apache-2.0（根目录 `LICENSE` 原文随附，201 行）。取得日期 2026-12-21。全部内容为静态阅读所需文件，未安装、编译、启动或运行 SPIRE Server/Agent、插件、数据库、CLI、Go 工具链或任何脚本、测试、扫描器、检测规则；未执行任何证明、签发、轮换、联邦或检测操作。

## 目录与体量

- 内容文件：90 个；总字节：1,142,801 字节；总行数：31,180 行；单文件最大：`doc/spire_server.md`（106,982 字节，991 行）；全部文件小于 5 MB（最大 106,982 字节）。
- 校验清单：[SHA256SUMS.txt](SHA256SUMS.txt)（10,076 字节，90 行，SHA-256 `2aea292815348c39be557ce51e5ba46fe365367d0e8177dee9ea360477daf602`）。清单路径相对本目录（`上游原文/`），形如 `SPIRE-v1.16.1/pkg/server/ca/manager/manager.go`，两空格分隔、小写十六进制、UTF-8 无 BOM、LF、按路径排序；不含本 README 与清单自身，但包含上游自身的 `SPIRE-v1.16.1/README.md` 与 `SPIRE-v1.16.1/LICENSE`。
- 原文按仓库相对路径存放于 `SPIRE-v1.16.1/`；全部文件保留原始字节（LF 行尾、无 BOM、无行尾空白改写），未做任何修改。根目录文件 4 个：`LICENSE`、`README.md`、`go.mod`、`SECURITY.md`。

### 分组体量

| 分组 | 文件数 | 字节 | 行数 |
| --- | --- | --- | --- |
| `(根目录)` | 4 | 38,866 | 625 |
| `doc/` | 9 | 264,530 | 3,514 |
| `proto/` | 2 | 9,376 | 310 |
| `cmd/` | 6 | 127,623 | 3,570 |
| `pkg/common/` | 17 | 49,798 | 1,897 |
| `pkg/agent/` | 24 | 298,056 | 9,656 |
| `pkg/server/` | 28 | 354,552 | 11,608 |
| 合计 | 90 | 1,142,801 | 31,180 |

## 选取原则与排除范围

以 50～90 个核心文件为上限（目标 90），围绕“节点/工作负载证明 → 注册条目与选择器 → CA/密钥与 SVID 签发 → Bundle 与联邦 → Agent 数据面/Workload API/SDS → Server 控制面/授权/审计”的机制主线，选取根目录许可与说明文件、核心 Go 源文件、2 个 proto 定义及 9 篇关键文档：

- 根目录（4）：`LICENSE`（许可原文）、`README.md`（项目说明）、`go.mod`（模块与依赖版本）、`SECURITY.md`（安全披露）。
- 文档 `doc/`（9）：`SPIRE101.md`（端到端流程）、`authorization_policy_engine.md`（OPA 授权策略）、`logging.md`（审计与告警字段）、`spire_server.md`（Server 配置/CLI/联邦/CA 生命周期）、`spire_agent.md`（Agent 配置/委托身份/Broker/SDS）、`yaml_configuration.md`（实验性 YAML 配置）、`scaling_spire.md`（HA/嵌套/联邦拓扑与容量）、`plugin_server_datastore_sql.md`（SQL datastore 配置与只读连接）、`plugin_agent_workloadattestor_unix.md`（unix 工作负载证明选择器与安全注意事项）。
- 协议定义 `proto/`（2）：`proto/spire/common/common.proto`（RegistrationEntry、Bundle、AttestedNode、Selector 等核心消息）、`proto/private/server/journal/journal.proto`（CA journal 私有协议）。
- 命令行与装配 `cmd/`（6）：`spire-server/cli/run/run.go`、`spire-server/cli/entry/create.go`、`spire-server/cli/entry/update.go`、`spire-server/cli/token/generate.go`、`spire-agent/cli/run/run.go`、`spire-agent/cli/api/fetch_x509.go`。
- 公共库 `pkg/common/`（17）：选择器解析与集合（`selector/selector.go`、`selector/set.go`）、X.509 工具（`x509util/cert.go`、`x509util/dns.go`、`x509util/keyid.go`）、SVID CSR/上游 CA 辅助（`x509svid/csr.go`、`x509svid/upstreamca.go`）、JWT 校验与 OIDC 密钥集（`jwtsvid/validate.go`、`jwtutil/keyset.go`）、Bundle 转换/编解码/裁剪（`bundleutil/bundle.go`、`bundleutil/marshal.go`、`bundleutil/unmarshal.go`）、对端进程跟踪（`peertracker/peertracker.go`、`peertracker/listener.go`、`peertracker/tracker_linux.go`、`peertracker/uds.go`）、SPIFFE ID 保留路径（`idutil/spiffeid.go`）。
- Agent `pkg/agent/`（24）：主装配 `agent.go`；节点证明 `attestor/node/node.go`、工作负载证明 `attestor/workload/workload.go`；端点与 Workload/SDS 处理 `endpoints/endpoints.go`、`endpoints/workload/handler.go`、`endpoints/sdsv3/handler.go`、`endpoints/middleware.go`；同步与缓存 `manager/manager.go`、`manager/sync.go`、`manager/cache/{lru_cache,x509_lru_cache,jwt_cache,bundle_cache,wit_lru_cache}.go`；Server 客户端 `client/client.go`、`client/xds.go`；SVID 轮换与下发 `svid/rotator.go`、`svid/store/service.go`、`storage/storage.go`、`workloadkey/workloadkey.go`；委托身份与 Broker API `api/delegatedidentity/v1/service.go`、`broker/api/service.go`；插件门面 `plugin/workloadattestor/v1.go`、`plugin/workloadattestor/unix/unix_posix.go`。
- Server `pkg/server/`（28）：主装配 `server.go`；管理 API `api/entry/v1/service.go`、`api/agent/v1/service.go`、`api/svid/v1/service.go`、`api/bundle/v1/service.go`；中间件 `api/middleware/audit.go`、`api/middleware/authorization.go`；授权策略 `authpolicy/policy.go`；授权条目缓存 `authorizedentries/cache.go`；CA 与轮换 `ca/ca.go`、`ca/upstream_client.go`、`ca/validation.go`、`ca/manager/manager.go`、`ca/manager/slot.go`、`ca/manager/journal.go`、`ca/rotator/rotator.go`；凭据模板与校验 `credtemplate/builder.go`、`credvalidator/validator.go`；注册条目清理 `registration/manager.go`；Server SVID `svid/rotator.go`；端点与认证 `endpoints/endpoints.go`、`endpoints/auth.go`、`endpoints/authorized_entryfetcher.go`、`endpoints/bundle/server.go`；Bundle 联邦 `bundle/client/manager.go`、`bundle/client/client.go`、`bundle/pubmanager/pubmanager.go`；存储接口 `datastore/datastore.go`。

未复制整仓，仅做固定标签浅克隆与稀疏检出（`pkg`、`cmd`、`proto`、`doc`、`conf`），未检出 Git 历史。排除范围包括：`*_test.*`、`test/`、`tests/`、`testdata/`、测试夹具与快照；生成物与编译产物（`*.pb.go`、`go.sum`、`vendor/`、二进制、镜像、构建输出）；图片、视频等媒体（含 `doc/images/`）；大型 JSON/YAML 样例与 `conf/` 示例目录；`support/`、`examples/`、`ci/`、部署清单与打包脚本；`pkg/server/api/audit`、`pkg/server/api/rpccontext`、`pkg/server/catalog`、`pkg/server/cache/*`、`pkg/server/datastore/sqlstore*`、`pkg/server/plugin/*` 各插件实现与接口、`pkg/common/pluginconf`、`pkg/common/catalog`、`pkg/common/telemetry`、`pkg/agent/catalog`、`pkg/agent/manager/storecache`、`pkg/agent/client` 其余连接/xDS 文件、`pkg/agent/plugin/{keymanager,nodeattestor,svidstore}` 与其它平台工作负载证明插件、`cmd/` 其余子命令、其余 `doc/plugin_*` 文档、`proto` 的其余定义与生成代码。未归档但文中提及的外围模块在机制主文第 14 章与来源说明的“仅登记未复制来源”表中逐条登记。

## 校验文件说明

1. 清单 [SHA256SUMS.txt](SHA256SUMS.txt) 共 90 行，每行格式为 `<64 位小写 SHA-256><两个空格><标签目录>/<仓库相对路径>`；按路径字典序升序排列；UTF-8 无 BOM、LF；不包含本 README 与清单自身。本清单自身字节数 10,076，SHA-256 为 `2aea292815348c39be557ce51e5ba46fe365367d0e8177dee9ea360477daf602`。
2. 复验方法：在本目录执行 `sha256sum -c SHA256SUMS.txt`（Windows 可用 Git Bash 或带 `sha256sum` 的环境）；或在任意目录用 Python `hashlib.sha256` 逐行读取 `SPIRE-v1.16.1/<路径>` 计算比对。归档时已用 Python 逐项复算：90/90 一致，0 不匹配；文件保留原始字节。
3. 需要与上游核对时，使用固定提交 `c81100d0ea9d9975dfdc12a378cdc3ad25b41a5a`（标签 `v1.16.1`）核对 `spiffe/spire` 同路径文件。本目录不应被修改；专题修订应同步更新机制文、注释、检测映射与来源说明。

## 文件清单

下表列出 90 个内容文件的序号、相对路径（相对 `SPIRE-v1.16.1/`）、字节数、行数与 SHA-256 前 16 位；完整 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

| 序号 | 路径 | 字节 | 行数 | SHA-256（前 16 位） |
| --- | --- | --- | --- | --- |
| 1 | `LICENSE` | 11,358 | 201 | `39ce806fa2687a8d` |
| 2 | `README.md` | 9,182 | 72 | `7d9bcc916751a449` |
| 3 | `SECURITY.md` | 593 | 9 | `0903d327645ae443` |
| 4 | `cmd/spire-agent/cli/api/fetch_x509.go` | 8,029 | 285 | `19a49970677f7ac8` |
| 5 | `cmd/spire-agent/cli/run/run.go` | 48,697 | 1,242 | `7243622cbaad4c51` |
| 6 | `cmd/spire-server/cli/entry/create.go` | 9,165 | 296 | `4ca7a180b66eed18` |
| 7 | `cmd/spire-server/cli/entry/update.go` | 10,955 | 348 | `e8d0ed5c044536dd` |
| 8 | `cmd/spire-server/cli/run/run.go` | 48,252 | 1,297 | `83346288ccff5b4a` |
| 9 | `cmd/spire-server/cli/token/generate.go` | 2,525 | 102 | `b40d32e1f93dbb1a` |
| 10 | `doc/SPIRE101.md` | 6,401 | 189 | `2a79747824251338` |
| 11 | `doc/authorization_policy_engine.md` | 14,357 | 387 | `03300f6f2bf8f439` |
| 12 | `doc/logging.md` | 6,189 | 74 | `b86adccd09be89ea` |
| 13 | `doc/plugin_agent_workloadattestor_unix.md` | 4,335 | 60 | `3f7009617b47c901` |
| 14 | `doc/plugin_server_datastore_sql.md` | 31,867 | 486 | `8dd6b2c8af4ebe36` |
| 15 | `doc/scaling_spire.md` | 12,501 | 112 | `d0438660ec585346` |
| 16 | `doc/spire_agent.md` | 73,133 | 1,002 | `d69aec99e37becb5` |
| 17 | `doc/spire_server.md` | 106,982 | 991 | `bd43b4d127d91559` |
| 18 | `doc/yaml_configuration.md` | 8,765 | 213 | `ae5a89416429dfed` |
| 19 | `go.mod` | 17,733 | 343 | `dd7a5487a026ab75` |
| 20 | `pkg/agent/agent.go` | 23,232 | 711 | `03ffe42e29feab64` |
| 21 | `pkg/agent/api/delegatedidentity/v1/service.go` | 15,767 | 483 | `4cfaf6b6743051a2` |
| 22 | `pkg/agent/attestor/node/node.go` | 13,118 | 394 | `87c474c9dcc882d4` |
| 23 | `pkg/agent/attestor/workload/workload.go` | 5,665 | 178 | `8e070f096eea3806` |
| 24 | `pkg/agent/broker/api/service.go` | 19,540 | 570 | `18499e2ef66f4843` |
| 25 | `pkg/agent/client/client.go` | 27,308 | 942 | `b934e122eab5c3fc` |
| 26 | `pkg/agent/client/xds.go` | 3,628 | 135 | `9076c674f36694c9` |
| 27 | `pkg/agent/endpoints/endpoints.go` | 5,749 | 202 | `a509a1e686115a93` |
| 28 | `pkg/agent/endpoints/middleware.go` | 2,326 | 70 | `07714b13b131d302` |
| 29 | `pkg/agent/endpoints/sdsv3/handler.go` | 18,805 | 639 | `7b6e98a18d42a273` |
| 30 | `pkg/agent/endpoints/workload/handler.go` | 28,922 | 878 | `0eb016712e07ed6d` |
| 31 | `pkg/agent/manager/cache/bundle_cache.go` | 4,121 | 150 | `6d7c21f621a71598` |
| 32 | `pkg/agent/manager/cache/jwt_cache.go` | 5,008 | 188 | `9ffbb9ebad55a64d` |
| 33 | `pkg/agent/manager/cache/lru_cache.go` | 36,703 | 1,090 | `43ce8bf4d9e945c0` |
| 34 | `pkg/agent/manager/cache/wit_lru_cache.go` | 3,185 | 114 | `a7dd770f83d0879c` |
| 35 | `pkg/agent/manager/cache/x509_lru_cache.go` | 7,958 | 272 | `ddfe979f009813d9` |
| 36 | `pkg/agent/manager/manager.go` | 20,467 | 598 | `0ca0b2b12b8a1c11` |
| 37 | `pkg/agent/manager/sync.go` | 17,203 | 536 | `9dbc272662925ac5` |
| 38 | `pkg/agent/plugin/workloadattestor/unix/unix_posix.go` | 8,323 | 321 | `0a5a0b8d18d75a7e` |
| 39 | `pkg/agent/plugin/workloadattestor/v1.go` | 4,172 | 119 | `91ad31e1d6f8001c` |
| 40 | `pkg/agent/storage/storage.go` | 6,680 | 289 | `2e8071d20da435d0` |
| 41 | `pkg/agent/svid/rotator.go` | 10,256 | 393 | `88991fcfdc08c375` |
| 42 | `pkg/agent/svid/store/service.go` | 7,443 | 270 | `1f1b0a109ba0dbd7` |
| 43 | `pkg/agent/workloadkey/workloadkey.go` | 2,477 | 114 | `3afa71b4db74092c` |
| 44 | `pkg/common/bundleutil/bundle.go` | 9,972 | 342 | `8edc10162a2520ea` |
| 45 | `pkg/common/bundleutil/marshal.go` | 4,005 | 169 | `f7c2a751cf361238` |
| 46 | `pkg/common/bundleutil/unmarshal.go` | 1,943 | 65 | `bc65f3b1d48e1043` |
| 47 | `pkg/common/idutil/spiffeid.go` | 1,906 | 62 | `3eaa5002609b3043` |
| 48 | `pkg/common/jwtsvid/validate.go` | 3,202 | 103 | `8434c3bb8122f7ca` |
| 49 | `pkg/common/jwtutil/keyset.go` | 3,414 | 154 | `816c85e1ea1bb976` |
| 50 | `pkg/common/peertracker/listener.go` | 1,680 | 95 | `f4a0c2f3e3e62258` |
| 51 | `pkg/common/peertracker/peertracker.go` | 1,482 | 39 | `d325fb24cdc69c1a` |
| 52 | `pkg/common/peertracker/tracker_linux.go` | 6,194 | 208 | `40da4440a82ce49b` |
| 53 | `pkg/common/peertracker/uds.go` | 529 | 32 | `37e1f5eca34784ef` |
| 54 | `pkg/common/selector/selector.go` | 987 | 45 | `f1f8af35deae6017` |
| 55 | `pkg/common/selector/set.go` | 1,920 | 115 | `2534d01eb7cf7a5c` |
| 56 | `pkg/common/x509svid/csr.go` | 996 | 41 | `c25821b2ba4405e1` |
| 57 | `pkg/common/x509svid/upstreamca.go` | 2,245 | 103 | `d98abd7dd0718a66` |
| 58 | `pkg/common/x509util/cert.go` | 3,155 | 118 | `e7e0587b79d08b82` |
| 59 | `pkg/common/x509util/dns.go` | 2,880 | 113 | `3df291859d2d790e` |
| 60 | `pkg/common/x509util/keyid.go` | 3,288 | 93 | `d132fe4294a7a0a4` |
| 61 | `pkg/server/api/agent/v1/service.go` | 27,492 | 844 | `de83485b2da60af5` |
| 62 | `pkg/server/api/bundle/v1/service.go` | 20,550 | 608 | `53991ab52b6b7568` |
| 63 | `pkg/server/api/entry/v1/service.go` | 27,448 | 885 | `cb786ecd248d8a60` |
| 64 | `pkg/server/api/middleware/audit.go` | 2,798 | 111 | `cdb97c72890ab0d8` |
| 65 | `pkg/server/api/middleware/authorization.go` | 3,156 | 107 | `31930c575bdd8b8f` |
| 66 | `pkg/server/api/svid/v1/service.go` | 25,809 | 796 | `fe6e465270182be1` |
| 67 | `pkg/server/authorizedentries/cache.go` | 9,421 | 328 | `8c261939c0e64c66` |
| 68 | `pkg/server/authpolicy/policy.go` | 5,233 | 183 | `279b322aafacdcca` |
| 69 | `pkg/server/bundle/client/client.go` | 4,267 | 142 | `e0722faa8e29f1df` |
| 70 | `pkg/server/bundle/client/manager.go` | 10,804 | 363 | `e16b737423e8d911` |
| 71 | `pkg/server/bundle/pubmanager/pubmanager.go` | 5,182 | 190 | `78247cc3eac5fc00` |
| 72 | `pkg/server/ca/ca.go` | 13,955 | 518 | `c345687d65e5b4ef` |
| 73 | `pkg/server/ca/manager/journal.go` | 11,323 | 377 | `c6c5f7cc743ff04b` |
| 74 | `pkg/server/ca/manager/manager.go` | 41,576 | 1,404 | `86128f57d77c5146` |
| 75 | `pkg/server/ca/manager/slot.go` | 24,775 | 906 | `ee2457421f7d7e7a` |
| 76 | `pkg/server/ca/rotator/rotator.go` | 8,354 | 323 | `c5968724a7a07e23` |
| 77 | `pkg/server/ca/upstream_client.go` | 13,823 | 456 | `1ee84ca69901df18` |
| 78 | `pkg/server/ca/validation.go` | 2,981 | 93 | `d58e345d38839e36` |
| 79 | `pkg/server/credtemplate/builder.go` | 17,756 | 586 | `b839284ae5c5d428` |
| 80 | `pkg/server/credvalidator/validator.go` | 7,171 | 198 | `1b3e9b599396b016` |
| 81 | `pkg/server/datastore/datastore.go` | 9,950 | 297 | `68100c6d9cd95ddf` |
| 82 | `pkg/server/endpoints/auth.go` | 4,422 | 142 | `5df8e846354dafb1` |
| 83 | `pkg/server/endpoints/authorized_entryfetcher.go` | 6,293 | 199 | `1db2fa4bed50ce4b` |
| 84 | `pkg/server/endpoints/bundle/server.go` | 3,480 | 146 | `657d728922828299` |
| 85 | `pkg/server/endpoints/endpoints.go` | 18,496 | 526 | `4270caa072e73c9c` |
| 86 | `pkg/server/registration/manager.go` | 1,713 | 76 | `4fa70a26060c3b92` |
| 87 | `pkg/server/server.go` | 22,359 | 643 | `50a5b6d914b845ca` |
| 88 | `pkg/server/svid/rotator.go` | 3,965 | 161 | `8e1d8d675577c8dd` |
| 89 | `proto/private/server/journal/journal.proto` | 2,265 | 98 | `c762f51e6ded1be9` |
| 90 | `proto/spire/common/common.proto` | 7,111 | 212 | `79e65f724c04d3a3` |

## 限制与未执行声明

- 本目录只含选定文件，不能代表 SPIRE 全仓；未归档的插件实现、测试、生成代码、其余文档与部署资产不在其中。
- 仅静态阅读；未安装、编译、启动或执行 SPIRE Server/Agent、任何插件、CLI、数据库、脚本、测试、扫描器或检测规则；未实测任何证明、签发、轮换、联邦、审计或检测行为。
- 许可与版权头保持原样；本目录不包含本库补写的机制文、拆解注释、检测映射或来源说明，那些文件位于专题目录与参考资料目录。

<!-- kb-navigation:start -->

- [SPIRE-v1.16.1/](SPIRE-v1.16.1/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
