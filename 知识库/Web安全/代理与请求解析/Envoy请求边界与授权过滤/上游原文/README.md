# 上游原文说明：envoy v1.40.2

本目录是专题 [Envoy 请求边界与授权过滤](../README.md) 的上游原文归档。内容为 GitHub 仓库 `envoyproxy/envoy` 标签 `v1.40.2`（lightweight tag，`git cat-file -t v1.40.2` 返回 `commit`，解引用提交 `b2d89e0ae53916f28770771fbdd49c5c99c5c5a2`）的 90 个选定文件，按仓库相对路径原样保存在 `envoy-v1.40.2/` 下，逐字节取自固定提交的 Git blob，未改动任何字符。取得日期为 2026-12-22。本目录与本说明仅用于静态阅读与哈希核对，未安装、未编译、未运行 Envoy、Bazel、CMake 或任何测试，未执行任何请求、探测或查询，未实测。

## 固定版本与许可

- 上游：<https://github.com/envoyproxy/envoy>，标签 `v1.40.2`，提交 `b2d89e0ae53916f28770771fbdd49c5c99c5c5a2`，提交作者日期 `2026-10-27T00:33:10Z`，提交者日期 `2026-10-26T21:13:28-04:00`，提交主题 `repo: Release v1.40.2`。tag 为 lightweight tag，没有独立 tag 对象；取得克隆的 `git rev-parse HEAD` 返回该提交。
- 根目录许可：Apache License 2.0（SPDX：`Apache-2.0`）。归档随附 `envoy-v1.40.2/LICENSE`（Apache License 2.0 正文，11,358 字节、202 行，SHA-256 `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30`）与 `envoy-v1.40.2/NOTICE`（102 字节、4 行，保留 `Envoy / Copyright The Envoy Project Authors / Licensed under Apache License 2.0. See LICENSE for terms.`）。所选源文件头部另有 SPDX 标识，未改动任何字符。
- 归档同时保留 `envoy-v1.40.2/VERSION.txt`（内容 `1.40.2`，7 字节、1 行）与 `envoy-v1.40.2/changelogs/1.40.0.yaml`（185,814 字节、2,829 行，为归档中最大文件）；1.40.1 与 1.40.2 的独立变更条目未单独归档，仅在[来源说明](../../../../参考资料/来源说明/红队与对抗/Envoy请求边界与授权过滤.md)登记。
- 上游代码、文档、proto 与元数据保持原样；本专题补写的机制主文、五篇逐段注释、拆解注释索引、检测映射、本 README 与来源说明另页保存，不改动上游文件。上游 Apache-2.0 条款与本库自写 Markdown 的项目约定分别适用，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/Envoy请求边界与授权过滤.md)。

## 选取与排除

- 选取原则：围绕“HCM 请求入口与头/路径/Host 规范化 → 转发头与内部头信任边界 → ext_authz 检查请求与失败策略 → JWT 提取、验签与 requirement 决策 → RBAC 规则与 matcher 决策”这条主线，选取直接参与这些机制的源码、proto、官方配置/架构文档、许可与元数据，共 90 个文件，全部小于 5 MB。
- 已选并归档（90 个）：
  - 根目录、文档与变更日志（14 个）：`LICENSE`、`NOTICE`、`VERSION.txt`、`changelogs/1.40.0.yaml`、`docs/root/configuration/http/http_conn_man/headers.rst`、`docs/root/configuration/http/http_conn_man/header_sanitizing.rst`、`docs/root/configuration/http/http_conn_man/header_casing.rst`、`docs/root/configuration/http/http_conn_man/route_matching.rst`、`docs/root/configuration/http/http_filters/ext_authz_filter.rst`、`docs/root/configuration/http/http_filters/jwt_authn_filter.rst`、`docs/root/configuration/http/http_filters/rbac_filter.rst`、`docs/root/intro/arch_overview/security/ext_authz_filter.rst`、`docs/root/intro/arch_overview/security/rbac_filter.rst`、`docs/root/configuration/http/http_filters/_include/jwt-authn-extract-only-rbac.yaml`；
  - HCM 与 HTTP 请求边界（25 个）：`source/extensions/filters/network/http_connection_manager/config.cc`、`source/common/runtime/runtime_features.cc`、`source/common/http/conn_manager_config.h`、`source/common/http/conn_manager_impl.cc`、`source/common/http/conn_manager_utility.h`、`source/common/http/conn_manager_utility.cc`、`source/common/http/header_map_impl.h`、`source/common/http/header_map_impl.cc`、`source/common/http/header_utility.h`、`source/common/http/header_utility.cc`、`source/common/http/utility.cc`、`source/common/http/path_utility.h`、`source/common/http/path_utility.cc`、`source/common/http/filter_manager.cc`、`source/common/http/http1/codec_impl.cc`、`source/extensions/http/header_validators/envoy_default/header_validator.h`、`source/extensions/http/header_validators/envoy_default/header_validator.cc`、`source/extensions/http/header_validators/envoy_default/http1_header_validator.cc`、`source/extensions/http/header_validators/envoy_default/http2_header_validator.cc`、`source/extensions/http/header_validators/envoy_default/path_normalizer.cc`、`source/common/http/matching/inputs.h`、`source/common/http/matching/inputs.cc`、`api/envoy/extensions/filters/network/http_connection_manager/v3/http_connection_manager.proto`、`api/envoy/config/core/v3/protocol.proto`、`api/envoy/extensions/http/header_validators/envoy_default/v3/header_validator.proto`；
  - ext_authz 外部授权（12 个）：`source/extensions/filters/http/ext_authz/ext_authz.h`、`source/extensions/filters/http/ext_authz/ext_authz.cc`、`source/extensions/filters/common/ext_authz/ext_authz.h`、`source/extensions/filters/common/ext_authz/check_request_utils.h`、`source/extensions/filters/common/ext_authz/check_request_utils.cc`、`source/extensions/filters/common/ext_authz/ext_authz_grpc_impl.h`、`source/extensions/filters/common/ext_authz/ext_authz_grpc_impl.cc`、`source/extensions/filters/common/ext_authz/ext_authz_http_impl.h`、`source/extensions/filters/common/ext_authz/ext_authz_http_impl.cc`、`api/envoy/extensions/filters/http/ext_authz/v3/ext_authz.proto`、`api/envoy/service/auth/v3/external_auth.proto`、`api/envoy/service/auth/v3/attribute_context.proto`；
  - JWT 认证过滤器（19 个）：`source/extensions/filters/http/jwt_authn/filter.cc`、`source/extensions/filters/http/jwt_authn/filter_config.h`、`source/extensions/filters/http/jwt_authn/filter_config.cc`、`source/extensions/filters/http/jwt_authn/extractor.cc`、`source/extensions/filters/http/jwt_authn/authenticator.h`、`source/extensions/filters/http/jwt_authn/authenticator.cc`、`source/extensions/filters/http/jwt_authn/verifier.h`、`source/extensions/filters/http/jwt_authn/verifier.cc`、`source/extensions/filters/http/jwt_authn/jwks_cache.h`、`source/extensions/filters/http/jwt_authn/jwks_cache.cc`、`source/extensions/filters/http/jwt_authn/jwt_cache.h`、`source/extensions/filters/http/jwt_authn/jwt_cache.cc`、`source/extensions/filters/http/jwt_authn/matcher.cc`、`source/common/jwt/jwt.h`、`source/common/jwt/jwt.cc`、`source/common/jwt/verify.cc`、`source/common/jwt/check_audience.cc`、`source/common/jwt/struct_utils.cc`、`api/envoy/extensions/filters/http/jwt_authn/v3/config.proto`；
  - RBAC 与 matcher（20 个）：`source/extensions/filters/http/rbac/rbac_filter.h`、`source/extensions/filters/http/rbac/rbac_filter.cc`、`source/extensions/filters/common/rbac/engine_impl.h`、`source/extensions/filters/common/rbac/engine_impl.cc`、`source/extensions/filters/common/rbac/matcher_interface.h`、`source/extensions/filters/common/rbac/matchers.h`、`source/extensions/filters/common/rbac/matchers.cc`、`source/extensions/filters/common/rbac/utility.h`、`source/extensions/filters/common/rbac/utility.cc`、`source/common/matcher/matcher.h`、`source/common/matcher/matcher.cc`、`source/common/matcher/value_input_matcher.h`、`source/common/matcher/field_matcher.h`、`source/common/matcher/list_matcher.h`、`source/common/matcher/exact_map_matcher.h`、`source/common/matcher/prefix_map_matcher.h`、`api/envoy/config/rbac/v3/rbac.proto`、`api/envoy/extensions/filters/http/rbac/v3/rbac.proto`、`api/envoy/type/matcher/v3/string.proto`、`api/envoy/type/matcher/v3/path.proto`；
- 未选、仅登记未复制（详见[来源说明](../../../../参考资料/来源说明/红队与对抗/Envoy请求边界与授权过滤.md)）：Envoy 仓库其余源码目录（包括未选的 HCM/HTTP 实现、网络过滤器、上游集群与路由完整实现、其他头校验扩展、原始 IP 检测扩展实现、CEL 求值器、JWKS HTTP 抓取器完整实现、测试与夹具、构建/打包/CI 配置等）；`changelogs/1.40.1.yaml` 与 `changelogs/1.40.2.yaml` 未单独复制；第三方依赖（BoringSSL/OpenSSL、Protobuf、gRPC、Abseil 等）未下载或编译；真实外部授权服务、JWKS 端点、上游服务与本地运行配置均未取得或运行。测试、夹具、生成物与超限文件均未复制。
- 特别说明：所有归档文件均通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库直接读取，而不是复制工作区文件，以避免宿主换行设置将 LF 转成 CRLF 造成字节差异；归档后逐文件计算 SHA-256 并与源克隆对象比对一致；90 个文件全部为 LF 换行、无 CRLF，且均以 LF 结尾。

## 分组体量

共 5 个分组、90 个文件、1,687,334 字节、36,968 行；单文件最大为 `changelogs/1.40.0.yaml`（185,814 字节，2,829 行），全部文件均小于 5 MB。

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录、文档与变更日志 | 14 | 290,224 | 4,875 |
| HCM 与 HTTP 请求边界 | 25 | 879,886 | 19,522 |
| ext_authz 外部授权 | 12 | 219,650 | 4,823 |
| JWT 认证过滤器 | 19 | 170,271 | 4,639 |
| RBAC 与 matcher | 20 | 127,303 | 3,109 |
| 合计 | 90 | 1,687,334 | 36,968 |

## 校验文件说明

- 本目录的 `SHA256SUMS.txt` 共 90 行，每行格式为 `<64 位小写十六进制 hash><两个空格>envoy-v1.40.2/<相对路径>`，按路径字典序排序；它列出 `envoy-v1.40.2/` 下全部 90 个归档文件的 SHA-256，不包含本 README 与校验文件自身。首行为 `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30  envoy-v1.40.2/LICENSE`。
- `SHA256SUMS.txt` 自身为 UTF-8 无 BOM、LF 换行、末尾换行，共 11,676 字节，其 SHA-256 为 `443de861ac55deacfb346b751c00ce462789a924ec932639fa0bf01d046fa410`（校验清单自身时请单独复算，不要把该值写入清单本身）。
- 复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（清单路径相对 `上游原文/` 解析），或用 Python 读取每一行并对其余列路径计算 `hashlib.sha256` 比对；应得到 90 个文件全部一致、无缺失与多余。本专题构建后已逐项复算，90 项全部一致。本复验只涉及文本比对与哈希计算，不需要也不应安装或运行 Envoy。
- 本专题共有 11 个自写 Markdown 文件，另有该清单文件；构建与自检脚本位于仓库外会话工作目录，不在知识库正文中建立链接。

## 完整文件清单

以下按分组列出全部归档文件，路径相对 `上游原文/`（即 `envoy-v1.40.2/<路径>`），字节与行数按归档文件实际内容统计（行数按 `\n` 字节数计数，与文件末尾换行一致）：

### 根目录、文档与变更日志（14 个）

- `envoy-v1.40.2/LICENSE` — 11,358 字节 / 202 行
- `envoy-v1.40.2/NOTICE` — 102 字节 / 4 行
- `envoy-v1.40.2/VERSION.txt` — 7 字节 / 1 行
- `envoy-v1.40.2/changelogs/1.40.0.yaml` — 185,814 字节 / 2,829 行
- `envoy-v1.40.2/docs/root/configuration/http/http_conn_man/headers.rst` — 44,950 字节 / 866 行
- `envoy-v1.40.2/docs/root/configuration/http/http_conn_man/header_sanitizing.rst` — 2,888 字节 / 44 行
- `envoy-v1.40.2/docs/root/configuration/http/http_conn_man/header_casing.rst` — 2,616 字节 / 51 行
- `envoy-v1.40.2/docs/root/configuration/http/http_conn_man/route_matching.rst` — 984 字节 / 20 行
- `envoy-v1.40.2/docs/root/configuration/http/http_filters/ext_authz_filter.rst` — 11,879 字节 / 243 行
- `envoy-v1.40.2/docs/root/configuration/http/http_filters/jwt_authn_filter.rst` — 15,311 字节 / 323 行
- `envoy-v1.40.2/docs/root/configuration/http/http_filters/rbac_filter.rst` — 4,721 字节 / 78 行
- `envoy-v1.40.2/docs/root/intro/arch_overview/security/ext_authz_filter.rst` — 1,978 字节 / 41 行
- `envoy-v1.40.2/docs/root/intro/arch_overview/security/rbac_filter.rst` — 3,756 字节 / 82 行
- `envoy-v1.40.2/docs/root/configuration/http/http_filters/_include/jwt-authn-extract-only-rbac.yaml` — 3,860 字节 / 91 行

### HCM 与 HTTP 请求边界（25 个）

- `envoy-v1.40.2/source/extensions/filters/network/http_connection_manager/config.cc` — 50,622 字节 / 1,014 行
- `envoy-v1.40.2/source/common/runtime/runtime_features.cc` — 28,658 字节 / 465 行
- `envoy-v1.40.2/source/common/http/conn_manager_config.h` — 26,486 字节 / 608 行
- `envoy-v1.40.2/source/common/http/conn_manager_impl.cc` — 133,284 字节 / 2,907 行
- `envoy-v1.40.2/source/common/http/conn_manager_utility.h` — 7,775 字节 / 154 行
- `envoy-v1.40.2/source/common/http/conn_manager_utility.cc` — 38,141 字节 / 853 行
- `envoy-v1.40.2/source/common/http/header_map_impl.h` — 31,586 字节 / 702 行
- `envoy-v1.40.2/source/common/http/header_map_impl.cc` — 19,007 字节 / 543 行
- `envoy-v1.40.2/source/common/http/header_utility.h` — 25,312 字节 / 604 行
- `envoy-v1.40.2/source/common/http/header_utility.cc` — 30,730 字节 / 697 行
- `envoy-v1.40.2/source/common/http/utility.cc` — 65,389 字节 / 1,688 行
- `envoy-v1.40.2/source/common/http/path_utility.h` — 2,038 字节 / 52 行
- `envoy-v1.40.2/source/common/http/path_utility.cc` — 6,609 字节 / 177 行
- `envoy-v1.40.2/source/common/http/filter_manager.cc` — 95,960 字节 / 2,166 行
- `envoy-v1.40.2/source/common/http/http1/codec_impl.cc` — 70,210 字节 / 1,680 行
- `envoy-v1.40.2/source/extensions/http/header_validators/envoy_default/header_validator.h` — 8,942 字节 / 221 行
- `envoy-v1.40.2/source/extensions/http/header_validators/envoy_default/header_validator.cc` — 27,763 字节 / 724 行
- `envoy-v1.40.2/source/extensions/http/header_validators/envoy_default/http1_header_validator.cc` — 20,296 字节 / 451 行
- `envoy-v1.40.2/source/extensions/http/header_validators/envoy_default/http2_header_validator.cc` — 26,712 字节 / 566 行
- `envoy-v1.40.2/source/extensions/http/header_validators/envoy_default/path_normalizer.cc` — 16,590 字节 / 440 行
- `envoy-v1.40.2/source/common/http/matching/inputs.h` — 7,136 字节 / 201 行
- `envoy-v1.40.2/source/common/http/matching/inputs.cc` — 729 字节 / 17 行
- `envoy-v1.40.2/api/envoy/extensions/filters/network/http_connection_manager/v3/http_connection_manager.proto` — 76,809 字节 / 1,460 行
- `envoy-v1.40.2/api/envoy/config/core/v3/protocol.proto` — 51,174 字节 / 904 行
- `envoy-v1.40.2/api/envoy/extensions/http/header_validators/envoy_default/v3/header_validator.proto` — 11,928 字节 / 228 行

### ext_authz 外部授权（12 个）

- `envoy-v1.40.2/source/extensions/filters/http/ext_authz/ext_authz.h` — 28,034 字节 / 619 行
- `envoy-v1.40.2/source/extensions/filters/http/ext_authz/ext_authz.cc` — 65,919 字节 / 1,454 行
- `envoy-v1.40.2/source/extensions/filters/common/ext_authz/ext_authz.h` — 7,500 字节 / 201 行
- `envoy-v1.40.2/source/extensions/filters/common/ext_authz/check_request_utils.h` — 7,576 字节 / 159 行
- `envoy-v1.40.2/source/extensions/filters/common/ext_authz/check_request_utils.cc` — 14,640 字节 / 339 行
- `envoy-v1.40.2/source/extensions/filters/common/ext_authz/ext_authz_grpc_impl.h` — 3,141 字节 / 81 行
- `envoy-v1.40.2/source/extensions/filters/common/ext_authz/ext_authz_grpc_impl.cc` — 8,068 字节 / 186 行
- `envoy-v1.40.2/source/extensions/filters/common/ext_authz/ext_authz_http_impl.h` — 7,225 字节 / 187 行
- `envoy-v1.40.2/source/extensions/filters/common/ext_authz/ext_authz_http_impl.cc` — 23,510 字节 / 508 行
- `envoy-v1.40.2/api/envoy/extensions/filters/http/ext_authz/v3/ext_authz.proto` — 35,907 字节 / 704 行
- `envoy-v1.40.2/api/envoy/service/auth/v3/external_auth.proto` — 8,444 字节 / 163 行
- `envoy-v1.40.2/api/envoy/service/auth/v3/attribute_context.proto` — 9,686 字节 / 222 行

### JWT 认证过滤器（19 个）

- `envoy-v1.40.2/source/extensions/filters/http/jwt_authn/filter.cc` — 7,124 字节 / 181 行
- `envoy-v1.40.2/source/extensions/filters/http/jwt_authn/filter_config.h` — 7,044 字节 / 178 行
- `envoy-v1.40.2/source/extensions/filters/http/jwt_authn/filter_config.cc` — 6,793 字节 / 145 行
- `envoy-v1.40.2/source/extensions/filters/http/jwt_authn/extractor.cc` — 13,384 字节 / 370 行
- `envoy-v1.40.2/source/extensions/filters/http/jwt_authn/authenticator.h` — 2,468 字节 / 68 行
- `envoy-v1.40.2/source/extensions/filters/http/jwt_authn/authenticator.cc` — 19,819 字节 / 532 行
- `envoy-v1.40.2/source/extensions/filters/http/jwt_authn/verifier.h` — 2,923 字节 / 104 行
- `envoy-v1.40.2/source/extensions/filters/http/jwt_authn/verifier.cc` — 20,768 字节 / 520 行
- `envoy-v1.40.2/source/extensions/filters/http/jwt_authn/jwks_cache.h` — 4,247 字节 / 120 行
- `envoy-v1.40.2/source/extensions/filters/http/jwt_authn/jwks_cache.cc` — 13,461 字节 / 334 行
- `envoy-v1.40.2/source/extensions/filters/http/jwt_authn/jwt_cache.h` — 1,259 字节 / 44 行
- `envoy-v1.40.2/source/extensions/filters/http/jwt_authn/jwt_cache.cc` — 2,673 字节 / 84 行
- `envoy-v1.40.2/source/extensions/filters/http/jwt_authn/matcher.cc` — 9,746 字节 / 261 行
- `envoy-v1.40.2/source/common/jwt/jwt.h` — 2,170 字节 / 98 行
- `envoy-v1.40.2/source/common/jwt/jwt.cc` — 4,592 字节 / 148 行
- `envoy-v1.40.2/source/common/jwt/verify.cc` — 10,279 字节 / 304 行
- `envoy-v1.40.2/source/common/jwt/check_audience.cc` — 1,721 字节 / 68 行
- `envoy-v1.40.2/source/common/jwt/struct_utils.cc` — 3,550 字节 / 118 行
- `envoy-v1.40.2/api/envoy/extensions/filters/http/jwt_authn/v3/config.proto` — 36,250 字节 / 962 行

### RBAC 与 matcher（20 个）

- `envoy-v1.40.2/source/extensions/filters/http/rbac/rbac_filter.h` — 5,694 字节 / 143 行
- `envoy-v1.40.2/source/extensions/filters/http/rbac/rbac_filter.cc` — 14,462 字节 / 297 行
- `envoy-v1.40.2/source/extensions/filters/common/rbac/engine_impl.h` — 4,900 字节 / 125 行
- `envoy-v1.40.2/source/extensions/filters/common/rbac/engine_impl.cc` — 7,148 字节 / 177 行
- `envoy-v1.40.2/source/extensions/filters/common/rbac/matcher_interface.h` — 1,900 字节 / 56 行
- `envoy-v1.40.2/source/extensions/filters/common/rbac/matchers.h` — 11,968 字节 / 310 行
- `envoy-v1.40.2/source/extensions/filters/common/rbac/matchers.cc` — 19,496 字节 / 432 行
- `envoy-v1.40.2/source/extensions/filters/common/rbac/utility.h` — 4,354 字节 / 115 行
- `envoy-v1.40.2/source/extensions/filters/common/rbac/utility.cc` — 1,819 字节 / 44 行
- `envoy-v1.40.2/source/common/matcher/matcher.h` — 15,603 字节 / 365 行
- `envoy-v1.40.2/source/common/matcher/matcher.cc` — 147 字节 / 6 行
- `envoy-v1.40.2/source/common/matcher/value_input_matcher.h` — 856 字节 / 31 行
- `envoy-v1.40.2/source/common/matcher/field_matcher.h` — 5,398 字节 / 165 行
- `envoy-v1.40.2/source/common/matcher/list_matcher.h` — 1,948 字节 / 55 行
- `envoy-v1.40.2/source/common/matcher/exact_map_matcher.h` — 1,876 字节 / 52 行
- `envoy-v1.40.2/source/common/matcher/prefix_map_matcher.h` — 2,127 字节 / 55 行
- `envoy-v1.40.2/api/envoy/config/rbac/v3/rbac.proto` — 20,257 字节 / 470 行
- `envoy-v1.40.2/api/envoy/extensions/filters/http/rbac/v3/rbac.proto` — 3,324 字节 / 86 行
- `envoy-v1.40.2/api/envoy/type/matcher/v3/string.proto` — 2,896 字节 / 94 行
- `envoy-v1.40.2/api/envoy/type/matcher/v3/path.proto` — 1,130 字节 / 31 行

<!-- kb-navigation:start -->

- [envoy-v1.40.2/](envoy-v1.40.2/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
