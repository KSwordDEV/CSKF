# Envoy 请求边界与授权过滤（Envoy v1.40.2，固定提交归档）

本说明对应专题 [Envoy 请求边界与授权过滤](../../../Web安全/代理与请求解析/Envoy请求边界与授权过滤/README.md)，记录该专题归档的上游来源、许可依据、未复制全文的来源、取得与校验方式、未执行声明与已知缺口。取得日期为 2026-12-22。全部记录依据静态阅读与本地文件哈希校验，未安装、未编译、未执行、未实测 Envoy、Bazel、CMake、任何测试套件、外部授权服务、JWKS 端点、代理或本地服务；全部机制结论为静态阅读推演，未执行、未实测。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交/版本 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/envoyproxy/envoy>（标签 `v1.40.2`） | Envoy Project Authors 及贡献者 | 标签 `v1.40.2`（lightweight tag，`git cat-file -t v1.40.2` 返回 `commit`，没有独立标签对象），提交 `b2d89e0ae53916f28770771fbdd49c5c99c5c5a2`；提交作者日期 `2026-10-27T00:33:10Z`，提交者日期 `2026-10-26T21:13:28-04:00`，提交主题 `repo: Release v1.40.2`；`VERSION.txt` 内容 `1.40.2` | Apache License 2.0（SPDX：`Apache-2.0`）；根目录 `LICENSE`（Apache License 2.0 正文，11,358 字节、202 行，SHA-256 `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30`）与 `NOTICE`（102 字节、4 行）原文保留；所选源文件、proto 与文档未改动任何字符 | [上游原文 README](../../../Web安全/代理与请求解析/Envoy请求边界与授权过滤/上游原文/README.md)（文件位于专题 `上游原文/envoy-v1.40.2/`） | 共 90 个内容文件、1,687,334 字节、36,968 行：根目录、文档与变更日志 14 个；HCM 与 HTTP 25 个；ext_authz 12 个；JWT 19 个；RBAC 与 matcher 20 个。逐文件路径、字节、行数与 SHA-256 见 [上游原文 README](../../../Web安全/代理与请求解析/Envoy请求边界与授权过滤/上游原文/README.md) 与 [SHA256SUMS.txt](../../../Web安全/代理与请求解析/Envoy请求边界与授权过滤/上游原文/SHA256SUMS.txt) |

说明：

- 选取原则：只取与 HCM 请求入口与头/路径/Host 规范化、转发头与内部头信任边界、ext_authz 检查请求响应与失败策略、jwt_authn 令牌提取/验签/requirement 决策、RBAC 规则与 matcher 决策直接相关的源码、proto、官方配置/架构文档、许可与元数据。未复制整仓，未检出 Git 历史与其他分支，未归档测试、夹具、生成物、第三方依赖与未选目录。
- 原文按仓库相对路径原样存放于专题 `上游原文/envoy-v1.40.2/`，字节未做任何修改；所有文件通过固定提交的 `git cat-file blob HEAD:<路径>` 直接读取对象库写入，避免工作区换行转换；归档后逐文件哈希与源克隆对象库一致，全部 90 个文件为 LF、无 CRLF 且以 LF 结尾，全部小于 5 MB。本库补写的机制主文、五篇逐段注释、拆解注释索引、检测映射、上游原文 README 与本来源说明全部另页写在知识库专题目录与来源说明目录中，不改动上游文件。
- 版本选择理由：`v1.40.2` 是本次固定归档的发布标签，`VERSION.txt` 与提交主题均指向 1.40.2；该版本包含本专题所需的 HCM、HeaderMap、头校验器、路径工具、ext_authz、jwt_authn、RBAC、通用 matcher 实现以及对应的 proto 与官方配置/架构文档，并保留 `changelogs/1.40.0.yaml` 作为归档变更日志参考。固定该提交后，专题中所有行号与机制描述均以其为准。
- 许可注意：根目录 `LICENSE` 为 Apache License 2.0 正文，已随 90 文件归档；`NOTICE` 保留项目版权与许可指向说明；所选源文件头部保留各自 SPDX 标识，未做修改。本专题仅引用许可文本、`NOTICE`、源码头部声明与 changelog，未对许可文本作法律解释。本库自写 Markdown 按项目约定采用 MIT；归档文件、逐行节选与中文注释的再分发应自行核实 Apache-2.0 许可义务（保留许可与 NOTICE 等声明）。
- 引用入口：[专题 README](../../../Web安全/代理与请求解析/Envoy请求边界与授权过滤/README.md)、[机制与源码拆解](../../../Web安全/代理与请求解析/Envoy请求边界与授权过滤/机制与源码拆解.md)、[检测映射](../../../Web安全/代理与请求解析/Envoy请求边界与授权过滤/检测映射.md)、[拆解注释索引](../../../Web安全/代理与请求解析/Envoy请求边界与授权过滤/拆解注释/README.md)、[上游原文 README](../../../Web安全/代理与请求解析/Envoy请求边界与授权过滤/上游原文/README.md) 与 [SHA256SUMS.txt](../../../Web安全/代理与请求解析/Envoy请求边界与授权过滤/上游原文/SHA256SUMS.txt)。

## 二、仅登记来源、未复制全文的来源

| 上游/内容 | 固定版本 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| Envoy 仓库其余源码与文件：未选的 HCM/HTTP 实现、网络过滤器、上游集群与路由完整实现、其他头校验扩展、原始 IP 检测扩展具体实现、CEL 求值器、JWKS HTTP 抓取器完整实现、filter manager 之外的其他过滤器与扩展、测试文件与夹具、构建/打包/CI 配置、脚本与资源 | 标签 `v1.40.2` 中未选部分 | 本次为静态机制拆解，90 文件为归档上限；主线聚焦请求边界、转发头清洗、ext_authz、JWT 与 RBAC 的已归档调用点 | 主文与注释只在已归档调用点或仓库文档明确处描述静态可见行为；未归档模块的内部实现、行号与行为未核对 |
| 变更日志 `changelogs/1.40.1.yaml` 与 `changelogs/1.40.2.yaml` | 标签 `v1.40.2` 中未单独归档部分 | 归档上限 90 文件；本次只保留与机制基线相关的 `changelogs/1.40.0.yaml`（185,814 字节、2,829 行），未复制 1.40.1 与 1.40.2 的独立条目文件 | 版本差异说明仅依据归档的 `1.40.0.yaml`、固定提交源码内嵌 runtime 默认值与 proto 注释；1.40.1 与 1.40.2 的 changelog 未核对，不引用其内容 |
| 第三方依赖与工具链：BoringSSL/OpenSSL、Protobuf、gRPC、Abseil、Bazel、CMake 及 Envoy 构建所需的其他外部依赖（版本以仓库构建文件为准，未逐项枚举） | 未归档；未下载、未编译 | 属上游仓库外第三方项目或工具链，不在固定提交的对象树内；本专题不下载依赖、不编译 | 主文与注释只按调用点、参数与返回类型描述交互；底层密码库验签细节、Protobuf/gRPC 传输实现、Abseil 容器细节、构建参数与依赖许可文本均未逐行核对；未安装 Bazel/CMake |
| 真实外部服务：外部授权 gRPC/HTTP 服务、JWKS/令牌端点、上游 HTTP 服务、TLS 终止层、客户端与本地运行配置 | 未取得、未固定 | 不属于固定源码提交；本专题不发起网络请求、不连接任何服务、不启动代理、不运行浏览器 | 只在 CheckRequest 构造、ext_authz 客户端、JWT JWKS 拉取、上游转发与检测映射中描述调用边界；远端响应与运行态未核对 |
| 检测规则与平台查询语言（日志平台/SIEM/EDR 查询） | 无（未取得、未固定） | 检测规则不属于本专题固定归档的源码仓库；任务约束下只归档选定上游原文，不保存规则文件 | 仅在 [检测映射](../../../Web安全/代理与请求解析/Envoy请求边界与授权过滤/检测映射.md) 第 6 节列出文字化的查询与验证方向草稿，明确未执行、不是可部署规则 |

## 三、取得方式与校验

- 来源固定为 GitHub 仓库 `envoyproxy/envoy` 标签 `v1.40.2` 的提交 `b2d89e0ae53916f28770771fbdd49c5c99c5c5a2`。取得方式为从 GitHub 对标签 `v1.40.2` 做浅克隆（depth 1、无历史检出）并核对 `git rev-parse HEAD`、`git log -1` 与 `git cat-file -t v1.40.2`；结果确认标签为 lightweight tag（类型为 `commit`，无独立 tag object），`HEAD` 为上述提交，`VERSION.txt` 为 `1.40.2`。取得日期 2026-12-22。未使用标签压缩包归档，因为需要按路径精选 90 个文件并逐文件核对哈希；选定文件全部经 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，不经工作区换行转换。
- 归档目录 `上游原文/` 下的 `SHA256SUMS.txt` 列出 90 个内容文件的 SHA-256，路径相对 `上游原文/`（形如 `envoy-v1.40.2/LICENSE`），每行以两个空格分隔 hash 与路径、64 位小写十六进制、按路径字典序排序，UTF-8 无 BOM、LF 换行、末尾换行；不包含 `上游原文/README.md` 与校验文件自身。首行为 `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30  envoy-v1.40.2/LICENSE`；清单共 90 行、11,676 字节，其自身 SHA-256 为 `443de861ac55deacfb346b751c00ce462789a924ec932639fa0bf01d046fa410`。
- 生成后用 Python `hashlib.sha256` 重新计算并逐项比较，90 个文件全部一致，0 个不匹配；归档文件与源克隆固定提交对象逐字节一致；全部 90 个文件为 LF、无 CRLF 且以 LF 结尾。复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（按相对 `上游原文/` 解析路径），或使用 Python 读取 `SHA256SUMS.txt` 逐行计算比对；校验清单自身时单独计算 `SHA256SUMS.txt` 的 SHA-256 并对照上文数值。
- 体量：共 90 个内容文件、1,687,334 字节、36,968 行，全部来自固定提交对象库；单文件最大 `changelogs/1.40.0.yaml`（185,814 字节、2,829 行），全部小于 5 MB。分组为根目录、文档与变更日志 14 个 / 290,224 字节 / 4,875 行；HCM 与 HTTP 25 个 / 879,886 字节 / 19,522 行；ext_authz 12 个 / 219,650 字节 / 4,823 行；JWT 19 个 / 170,271 字节 / 4,639 行；RBAC 与 matcher 20 个 / 127,303 字节 / 3,109 行。逐文件明细见 [上游原文 README](../../../Web安全/代理与请求解析/Envoy请求边界与授权过滤/上游原文/README.md)。
- 本专题共有 11 个自写 Markdown 文件（专题 README、机制与源码拆解、五篇逐段注释、拆解注释索引、检测映射、上游原文 README、本来源说明），其中专题目录内 10 个、来源说明目录 1 个；另加归档 90 个文件与 `SHA256SUMS.txt`，专题目录共 101 个文件。发布前自检脚本检查了 UTF-8 无 BOM、LF、末尾换行、禁用标记为 0、代码围栏配对、机制主文汉字数与二级章节数、五篇注释节选数（各 28 处、合计 140 处，均在 15～28 处范围）、检测映射二级章节数（恰好 7）与 C1～C9 行为链、剥离代码块后的本地相对链接解析与存在性、以及 `SHA256SUMS.txt` 与归档文件集合逐项复算，结果全部通过。临时克隆、草稿与构建/自检脚本保存在仓库外的会话工作目录 `sub_envoy/` 及工作目录脚本中，不在知识库正文中建立链接。

## 四、未执行声明

- 未安装、未编译、未启动、未执行 Envoy、Bazel、CMake、编译器、任何测试套件、诊断脚本、检测查询、代理或本地 HTTP/TLS/授权/JWKS 服务；未下载或编译 BoringSSL/OpenSSL、Protobuf、gRPC、Abseil 等第三方依赖。
- 未实际构造或发送 HTTP/1、HTTP/2、gRPC 请求；未构造、签名或校验 JWT；未访问或启动外部授权 gRPC/HTTP 服务、JWKS 端点、上游服务或本地隔离环境。
- 未执行 [检测映射](../../../Web安全/代理与请求解析/Envoy请求边界与授权过滤/检测映射.md) 中的任何查询方向、隔离验证设计、差分测试或时间窗测试；这些内容仅为静态设计草稿，不是可部署规则。
- 所有“默认值”“校验顺序”“拒绝路径”“失败策略”“路由缓存风险”“绕过面”结论均来自固定提交源码、proto、官方 RST 文档与 `changelogs/1.40.0.yaml` 的静态阅读；运行时行为、依赖内部实现与部署环境影响未实测。

## 五、已知缺口

- **未归档代码造成的缺口**：Envoy 其余源码目录、未选的 HCM/HTTP 实现细节、网络过滤器、上游集群与路由完整实现、其他头校验扩展、原始 IP 检测扩展具体实现、CEL 求值器实现、JWKS HTTP 抓取器完整状态机、继续条件与重试实现、其他匹配器扩展、测试与夹具、构建/打包/CI 配置文件均未归档或未逐文件核对。主文与注释只在已归档调用点与文档明确处描述行为，不给出未归档文件的内部实现与行号；未归档扩展对头、路径、元数据或授权的具体处理均未核对。
- **依赖与工具链缺口**：未下载、未编译、未读取 BoringSSL/OpenSSL、Protobuf、gRPC、Abseil 等外部依赖源码；JWT 验签底层密码调用细节、Protobuf 字段默认值与序列化细节、gRPC 状态传播与重试、HTTP 客户端异步发送与超时底层实现等只能标注调用边界，不能作逐行断言；第三方依赖许可文本未复制；Bazel 构建参数与 UHV 编译产物未核对。
- **源码与文档的静态差异（专题保留差异并以源码为准）**：
  - `docs/root/configuration/http/http_conn_man/headers.rst` 示例 5/6（L402-428）称非内部请求时 `x-envoy-internal` 设为 `false`，但 `source/common/http/conn_manager_utility.cc` 在早期清洗中删除该头、非内部请求调用 `cleanInternalHeaders`、仅内部请求写入 `true`，不存在写入 `false` 的路径。
  - `docs/root/configuration/http/http_conn_man/headers.rst` L466-483 与部分 proto 注释仍以 RFC1918/RFC4193 叙述内部来源，但 `source/common/http/conn_manager_config.h` 的 `DefaultInternalAddressConfig::isInternalAddress` 恒返回 `false`，`http_connection_manager.proto` 的警告明确说明自 1.33.0 起没有默认可信内部 IP 段。
  - legacy 路径在 HCM 中默认 `normalize_path=false`、`merge_slashes=false`、转义斜杠动作默认 `KEEP_UNCHANGED`，而 `header_validator.proto` 中 UHV 配置字段默认不跳过路径规范化与合并斜杠；HCM 在 `ENVOY_ENABLE_UHV` 与 runtime `enable_universal_header_validator` 均开启且未显式配置 `typed_header_validation_config` 时，又会按 legacy 的关闭值设置 UHV skip 标志，故需区分编译开关、runtime 与显式 UHV 配置三条路径，不能仅凭 proto 默认值或 legacy 字段判断。
  - `source/extensions/filters/http/ext_authz/ext_authz.cc` 中 HTTP 授权服务默认允许头与 `ext_authz.proto` 的 `AuthorizationRequest` 列表在 Content-Length 表述上存在差异；`ext_authz_http_impl.cc` 在构造检查请求时按请求体长度设置 Content-Length，并在原始头迭代时跳过复制该头。
  - `docs/root/configuration/http/http_filters/rbac_filter.rst` 统计表列出 `logged`/`not_logged`，但 `source/extensions/filters/common/rbac/utility.h` 实际定义 allowed/denied/shadow_allowed/shadow_denied 四类计数，LOG 动作通过 `access_log_hint` 动态元数据体现。
  - gRPC ext_authz 返回非 OK 且没有 `error_response` 时，`ext_authz_grpc_impl.cc` 将其转为 Denied（默认 403），不进入 `failure_mode_allow` 的失败开放分支；只有 Error 结果受失败开放控制。HTTP 3xx/4xx 也归 Denied，HTTP 5xx 归 Error。
  - JWT `extract_only_without_validation` 从不执行验签且总是返回 OK，仅在特定失败时写验证状态头（默认 `x-jwt-signature-verified: false`，受 runtime 开关影响）；若没有下游 RBAC/ext_authz 检查，该机制等同放行。JWT 缓存命中后只调用 `verifyTimeConstraint` 并过滤 `JwtExpired`，不重新检查签名、audience 或 subject。
  - 上游源码含开发期标记行的节选均已按行拆分避开，未在中文注释中复述其内容；归档原文保留这些行以维持字节完整。
- **版本差异缺口**：未检出 `v1.40.2` 之前的 Git 历史，未下载旧标签源码、未做源码 diff；`changelogs/1.40.1.yaml` 与 `changelogs/1.40.2.yaml` 未单独归档或核对。主文第 13 章关于版本与默认值差异的说明仅依据固定提交源码内嵌说明、runtime 默认值、proto 注释与归档的 `changelogs/1.40.0.yaml`，不代表对旧版本实现的逐条比较结果。
- **运行态与检测缺口**：未安装或运行 Envoy、Bazel、CMake、任何测试套件、外部授权服务、JWKS 服务、上游服务或本地隔离环境；[检测映射](../../../Web安全/代理与请求解析/Envoy请求边界与授权过滤/检测映射.md) 的 C1～C9、查询方向与隔离验证设计均为未执行草稿，不能视为已验证的检测规则或复现结果；实际日志文本、统计增量、动态元数据可见性、失败开放与路由缓存交互、JWT/JWKS 并发与缓存、RBAC matcher 在真实配置组合下的表现均未实测。
- **许可与来源边界**：未复制第三方依赖的许可文本；Apache-2.0 许可正文、`NOTICE` 与源码头部 SPDX 声明仅按归档原文引用，未作法律解释。自写文档按项目约定采用 MIT，与上游 Apache-2.0 源码混排引用或再分发时的许可合规解释需以实际发布方式复核；未归档部分只登记来源与范围，未核对其内容与许可文件。
