# Envoy 请求边界与授权过滤

本专题以 Envoy 开源仓库标签 `v1.40.2`（lightweight tag，提交 `b2d89e0ae53916f28770771fbdd49c5c99c5c5a2`，提交作者日期 `2026-10-27T00:33:10Z`，提交者日期 `2026-10-26T21:13:28-04:00`，提交主题 `repo: Release v1.40.2`，取得日期 2026-12-22）为固定样本，拆解 HTTP 请求进入 Envoy 之后的请求边界与授权过滤机制：HCM 入口配置与默认值、HeaderMap 结构与头校验、Host 与路径规范化（含 legacy 与通用头校验器 UHV 的差异）、`x-forwarded-*` 与 `x-envoy-*` 转发头/内部头信任边界、ext_authz 检查请求与失败策略、jwt_authn 令牌提取/验签/requirement 决策，以及 RBAC 规则与 matcher 引擎。重点不在“如何部署 Envoy 或配置某个具体代理”，而在“一次请求从进入监听器到被放行、改写或拒绝之间，经过哪些默认值、校验器、转发头清理、过滤器决策与失败分支，哪些输入由 Envoy 写入，哪些可能由客户端伪造”。

内容全部来自公开仓库固定提交的源码、proto、官方 RST 文档与变更日志的静态阅读和文本分析。没有安装、编译、启动或执行 Envoy、Bazel、CMake、任何测试套件或代理；没有构造或发送真实请求，没有连接任何外部授权服务、JWKS 端点或上游服务，也没有运行任何检测、查询或隔离验证。核对的是上游文件字节与 SHA-256，不是运行结果；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（15 章）：专题定位/固定版本/静态边界、归档范围与请求生命周期、HCM 配置默认值与校验顺序、HeaderMap 与头名称/取值边界、Host 与路径规范化、转发头链与内部头清洗、信任边界与路由缓存交叉风险、ext_authz 配置与 CheckRequest、ext_authz 结果与失败策略、JWT 提取/规则/requirement 决策、JWT 验签/缓存/extract-only、RBAC 规则与 matcher 引擎、RBAC 输入与版本差异、组合失败路径/常见误解/绕过面、观测点与静态缺口 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数（各 28 处，合计 140 处）与覆盖文件/行号范围、与主文章节对应、复验方法与 `SHA256SUMS.txt` 自身 SHA-256 |
| [拆解注释/01-请求进入HCM、HeaderMap与路径Host规范化注释.md](拆解注释/01-请求进入HCM、HeaderMap与路径Host规范化注释.md) | HCM 路径/校验配置构造与 UHV 桥接、`normalize_path`/`merge_slashes`/转义斜杠/`typed_header_validation_config`、UHV 下划线与转义斜杠/跳过规范化配置、入口 Host/路径/QUERY 检查、legacy `maybeNormalizePath`/`maybeNormalizeHost`、HeaderMap 内联与懒索引、`insertByKey` 重复头分隔符、头名/请求头集合/逐头校验、下划线头动作、HTTP/1 与 HTTP/2 请求头校验器、默认 UHV 头/Host/路径字符与 fragment 校验、`normalizePathUri`、`canonicalPath`（28 处节选） |
| [拆解注释/02-转发头trusted hops与内部头信任边界注释.md](拆解注释/02-转发头trusted%20hops与内部头信任边界注释.md) | 默认内部地址配置恒 false、`use_remote_address`/`xff_num_trusted_hops`、原始 IP 检测扩展互斥与配置、`internal_address_config` 警告、`skip_xff_append`、`appendXff` 与早期头清洗、`use_remote_address` 与透明模式转发头更新、scheme/内部请求/edge 判定、下游服务与请求 ID、`TE` 与 `Connection` 清洗、edge/中间跳内部头剥离、响应头变异、`Utility` 的 XFF 追加/authority 改写/XFF 解析、`headers.rst` 中 XFF、内部来源、端口/协议与 `x-envoy-internal` 示例差异（28 处节选） |
| [拆解注释/03-ext_authz检查请求响应与失败策略注释.md](拆解注释/03-ext_authz检查请求响应与失败策略注释.md) | ext_authz proto 核心配置、观测与影子/头限制、请求体缓冲、HTTP 响应允许头、外部授权 API 的 Denied/OK/CheckResponse、`shouldClearRouteCache`、`FilterConfig` 默认值、`initiateCall`、`decodeHeaders`/`decodeData`/`decodeTrailers` 缓冲、完成态与动态元数据、OK/Denied/Error 分支、响应头限制与无效变更、gRPC 响应映射与失败、HTTP 路径校验/检查请求发送/`toResponse`、CheckRequest 的 peer、HTTP 请求字段与整体装配（28 处节选） |
| [拆解注释/04-JWT提取验签与requirement决策注释.md](拆解注释/04-JWT提取验签与requirement决策注释.md) | JWT `decodeHeaders` 与 CORS 预检、`onComplete` 响应、`sanitizePayloadHeaders`/`findVerifier`、`FilterConfig` 构造、`addProvider`/`extract`、前缀与路径段 matcher、`Matcher::create`、Authenticator 的 verify/startVerify/subject/lifetime/JWKS 拉取、claim 转头、`handleGoodJwt`、`doneWithStatus`、Provider/AllowFailed/AllowMissing/Any/All/ExtractOnly 验证器、`innerCreate`、JWKS 数据与查找、JWT 缓存、算法集合、audience 规范化、底层验签（28 处节选） |
| [拆解注释/05-RBAC过滤器与matcher决策注释.md](拆解注释/05-RBAC过滤器与matcher决策注释.md) | RBAC HTTP 允许输入、配置构造、路由级覆盖、影子引擎、强制引擎与 403、`decodeHeaders`；规则引擎策略工厂/字典序/首个匹配、matcher 引擎构造与未匹配默认拒绝、动态元数据键；统计宏与引擎工厂、响应码细节；权限/主体 matcher、头匹配、IP/端口、认证、元数据/FilterState/Policy、SNI/路径参数；RBAC API、Action LOG 语义、HTTP 头匹配输入与列表匹配器（28 处节选） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、核心日志与结果/文件/网络证据、C1～C9 九条行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `v1.40.2`、提交与 Apache-2.0 许可、选取与排除范围、5 个分组体量、90 个归档文件的完整清单（路径/字节/行数）、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `envoy-v1.40.2/LICENSE`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/Envoy请求边界与授权过滤.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～2 章，建立共同前提：上游固定为 `v1.40.2`（lightweight tag，提交 `b2d89e0ae53916f28770771fbdd49c5c99c5c5a2`，提交作者日期 `2026-10-27T00:33:10Z`），根目录 `LICENSE` 为 Apache License 2.0（11,358 字节、202 行，SHA-256 `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30`），`NOTICE` 保留 Envoy 项目版权与许可指向；90 个归档文件共 1,687,334 字节、36,968 行，全部 LF、以 LF 结尾且小于 5 MB；`SHA256SUMS.txt` 90 行、11,676 字节，自身 SHA-256 为 `443de861ac55deacfb346b751c00ce462789a924ec932639fa0bf01d046fa410`。
2. 读第 3～5 章并对照 [01 注释](拆解注释/01-请求进入HCM、HeaderMap与路径Host规范化注释.md)：HCM 默认 `use_remote_address=false`、`xff_num_trusted_hops=0`、`normalize_path=false`、`merge_slashes=false`、下划线动作 `ALLOW`、最大请求头 60 KiB、头数量默认 100；UHV 需同时区分编译开关、runtime `enable_universal_header_validator`（默认 false）与 HCM `typed_header_validation_config`，未显式配置时 HCM 会把 legacy 的规范化开关映射为 UHV skip 标志；legacy 与 UHV 在 Host、fragment、转义斜杠和点段处理上路径不同。
3. 读第 6～7 章并对照 [02 注释](拆解注释/02-转发头trusted%20hops与内部头信任边界注释.md)：`DefaultInternalAddressConfig` 恒 false 且 1.33.0 起无默认可信私网段；`mutateRequestHeaders` 清理逐跳头与内部头并按 `use_remote_address`/trusted hops/原始 IP 检测扩展更新转发头；非 internal 请求删除而非写入 `x-envoy-internal: false`；XFF 最多解析 20 项，`Connection` 提名转发头或伪头会被拒绝；ext_authz 头/查询变更与 `clear_route_cache` 存在组合风险。
4. 读第 8～9 章并对照 [03 注释](拆解注释/03-ext_authz检查请求响应与失败策略注释.md)：`failure_mode_allow` 默认 false，gRPC 非 OK 且无 `error_response` 归 Denied 不触发放行，HTTP 3xx/4xx 归 Denied、5xx 归 Error；请求体超 `max_request_bytes` 且不允许部分消息返回 413 且优先于失败开放；`validate_mutations` 默认 false，开启后非法变更返回 500 `ext_authz_invalid`；影子模式只写 `<filterConfigName>.shadow` 与统计。
5. 读第 10～11 章并对照 [04 注释](拆解注释/04-JWT提取验签与requirement决策注释.md)：jwt_authn 默认从 `Authorization: Bearer ` 与 `access_token` 查询参数提取，规则首个匹配生效、未配置 requirement 类型可放行；多位置令牌都需验证，Authenticator 从尾部开始消费；`extract_only_without_validation` 不验签且总是返回 OK，只写验证状态头供下游检查；JWT 缓存命中只过滤 `JwtExpired`，`CheckAudience` 会去掉 `http(s)://` 与末尾斜杠。
6. 读第 12～13 章并对照 [05 注释](拆解注释/05-RBAC过滤器与matcher决策注释.md)：RBAC 规则引擎按策略名字典序取首个匹配，matcher 引擎未匹配默认拒绝；`LOG` 动作允许并写 `access_log_hint`；目的端口取本地地址端口，`remote_ip` 可能受 XFF 影响而 `direct_remote_ip` 是物理对端；路径参数剥离受 runtime `rbac_respect_ignore_path_parameters` 与路由配置共同控制；文档统计表与源码统计结构存在差异。
7. 读第 14～15 章与 [检测映射.md](检测映射.md)：第 14 章归纳常见误解与绕过面，第 15 章列出观测点与静态缺口；检测映射中的 C1～C9、第 6 节查询方向与第 7 节隔离验证设计全部为未执行草稿，不是可部署规则。需要核对原文或追溯缺口时，从 [上游原文/README.md](上游原文/README.md) 进入并按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验；仅登记未复制内容见[来源说明](../../../参考资料/来源说明/红队与对抗/Envoy请求边界与授权过滤.md)，逐篇覆盖行号见[拆解注释/README.md](拆解注释/README.md)。

## 证据状态

- 静态来源：GitHub 仓库 <https://github.com/envoyproxy/envoy> 标签 `v1.40.2`（lightweight tag，`git cat-file -t v1.40.2` 返回 `commit`），提交 `b2d89e0ae53916f28770771fbdd49c5c99c5c5a2`，提交作者日期 `2026-10-27T00:33:10Z`，提交者日期 `2026-10-26T21:13:28-04:00`，提交主题 `repo: Release v1.40.2`，`VERSION.txt` 内容 `1.40.2`。归档 90 个选定文件（根目录/文档/变更日志 14 个；HCM/HTTP 25 个；ext_authz 12 个；JWT 19 个；RBAC/matcher 20 个），共 1,687,334 字节、36,968 行；单文件最大 `changelogs/1.40.0.yaml`（185,814 字节、2,829 行）；`LICENSE` 为 Apache License 2.0 正文（11,358 字节、202 行，SHA-256 `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30`），`NOTICE` 102 字节、4 行。逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（90 行、11,676 字节，自身 SHA-256 `443de861ac55deacfb346b751c00ce462789a924ec932639fa0bf01d046fa410`）。行号均相对 `上游原文/envoy-v1.40.2/` 中的固定提交文件。
- 源码分析：机制主文（15 个二级章节）、五篇逐段注释（各 28 处，共 140 处上游原文精确节选，覆盖 44 个去重文件，代码字符未改动）、拆解注释索引与检测映射中的调用链、默认值、字段、分支与差异均来自上述文件；所有 HCM、头/路径校验、转发头清洗、ext_authz、JWT 与 RBAC 的运行态语义属于静态推演，**未执行验证**。
- 本机实测：无。未安装或运行 Envoy、Bazel、CMake、编译器、任何测试套件、gRPC/HTTP 授权服务、JWKS 服务、上游服务或本地代理；未构造或发送请求、未执行探测、查询或隔离验证，未访问任何外部授权服务、JWKS 端点或上游 URL（仅从 GitHub 浅克隆固定提交并读取 Git 对象）。
- 已知差异与缺口：固定版本文档与源码存在差异，本专题以源码为准并显式保留差异——`headers.rst` 示例称非 internal 时设 `x-envoy-internal: false`，而源码先清理该头且仅内部请求写 `true`；`headers.rst` 与部分 proto 注释仍以 RFC1918/RFC4193 叙述内部来源，而 `DefaultInternalAddressConfig` 恒 false 且 proto 警告自 1.33.0 起无默认内部地址；legacy 路径默认 `normalize_path`/`merge_slashes` 取消（false）、转义斜杠保留，而 UHV proto 默认不跳过，HCM 桥接时又按 legacy 字段设置 skip；ext_authz HTTP 默认允许头在 proto 与源码之间存在 Content-Length 表述差异；`rbac_filter.rst` 统计表列 `logged`/`not_logged` 与 `utility.h` 实际统计结构不符；gRPC 非 OK 无 `error_response` 归 Denied 而非 Error；`extract_only_without_validation` 永不验证且总是返回 OK。另因未检出旧标签历史，版本差异仅依据固定提交源码内注释、runtime 默认值与归档的 `changelogs/1.40.0.yaml`，未做旧版本源码 diff；未归档扩展、测试、构建配置、第三方依赖与真实服务，详见第 15 章、[拆解注释/README.md](拆解注释/README.md) 与[来源说明](../../../参考资料/来源说明/红队与对抗/Envoy请求边界与授权过滤.md)。

## 来源与许可摘要

| 对象 | 来源与固定点 | 许可 | 归档/引用说明 |
| --- | --- | --- | --- |
| 上游源码、proto、文档与变更日志 | GitHub 仓库 <https://github.com/envoyproxy/envoy>，标签 `v1.40.2`（lightweight tag），提交 `b2d89e0ae53916f28770771fbdd49c5c99c5c5a2`，提交作者日期 `2026-10-27T00:33:10Z`，取得日期 2026-12-22 | Apache License 2.0（SPDX：`Apache-2.0`）；根目录 `LICENSE`（11,358 字节、202 行，SHA-256 `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30`）与 `NOTICE`（102 字节、4 行）随归档保留 | 归档于 `上游原文/envoy-v1.40.2/`，共 90 个文件、1,687,334 字节、36,968 行，保持原样；逐文件哈希见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)，说明见 [上游原文/README.md](上游原文/README.md) |
| 本专题自写 Markdown | 本库补写：专题 README、机制与源码拆解、检测映射、拆解注释索引、五篇逐段注释、上游原文 README 与来源说明，共 11 个 Markdown 文件 | 按本库项目约定采用 MIT（与上游 Apache-2.0 分别适用；上游原文保持原样未改动） | 与上游原文分文件保存，不修改上游字节；发布与再分发时需分别核实 Apache-2.0 与 MIT 条款 |
| 仅登记未复制的来源 | Envoy 仓库其余源码/文档/测试/构建文件、`changelogs/1.40.1.yaml` 与 `changelogs/1.40.2.yaml`、第三方依赖、真实外部授权/JWKS/上游服务 | 各自以原项目许可为准，本专题未复制其全文 | 仅登记范围与原因，详见[来源说明](../../../参考资料/来源说明/红队与对抗/Envoy请求边界与授权过滤.md)；检测查询与隔离验证只有静态草稿，未执行 |

## 相邻目录

- 上级导航：[代理与请求解析](../README.md)、[Web安全](../../README.md)
- 同目录相邻文章：[ASP.NET Core 10：只为一层已知代理启用转发头](../ASP.NET%20Core%2010：只为一层已知代理启用转发头.md)（单层已知代理的转发头信任配置，可与 `use_remote_address`/trusted hops 对照）、[Express 5：按已知代理地址设置 trust proxy](../Express%205：按已知代理地址设置%20trust%20proxy.md)（按已知代理地址设置 `trust proxy`，可与 XFF 和可信跳数对照）
- 相邻专题：[OAuth与OIDC](../../OAuth与OIDC/README.md) 与 [OIDC代理登录与会话](../../OAuth与OIDC/OIDC代理登录与会话/README.md)（代理认证、会话与令牌校验，可与 ext_authz/JWT 过滤器对照）
- 相邻专题：[JWT安全集成](../../JWT安全集成/README.md)（JWT 验签与 claims 校验，可与 jwt_authn 对照）
- 相邻专题：[Host与重定向](../../Host与重定向/README.md)（Host 判定与重定向，可与 Host 校验和 307 路径重定向对照）
- 相邻专题：[Cookie与会话](../../Cookie与会话/README.md)（Cookie 属性与存储，可与请求头/Cookie 提取位置对照）
- 相邻专题：[SAML集成](../../SAML集成/README.md)（断言式 SSO 代理，可与代理侧授权过滤对照）

---

出处：<https://github.com/envoyproxy/envoy>，标签 `v1.40.2`，提交 `b2d89e0ae53916f28770771fbdd49c5c99c5c5a2`，提交作者日期 `2026-10-27T00:33:10Z`；上游归档按 Apache License 2.0，自写文档按本库 MIT 许可；取得日期：2026-12-22。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
