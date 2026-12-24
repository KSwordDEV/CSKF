# 上游原文说明：oauth2-proxy v7.15.6

本目录是专题 [OIDC 代理登录与会话](../README.md) 的上游原文归档。内容为 GitHub 仓库 `oauth2-proxy/oauth2-proxy` 标签 `v7.15.6`（标签对象 `18bba0ae72d6efa626c4a96f123a32dd752605a3`，解引用提交 `ea755ac07aa200acc22e02f95d25b91de6c9fe20`）的 90 个选定文件，按仓库相对路径原样保存在 `oauth2-proxy-v7.15.6/` 下，逐字节取自固定提交的 Git blob，未改动任何字符。取得日期 2026-12-22。本目录与本说明仅用于静态阅读与哈希核对，未安装、未编译、未运行 oauth2-proxy，未执行任何测试，未实测。

## 固定版本与许可

- 上游：<https://github.com/oauth2-proxy/oauth2-proxy>，标签 `v7.15.6`，标签对象 `18bba0ae72d6efa626c4a96f123a32dd752605a3`，解引用提交 `ea755ac07aa200acc22e02f95d25b91de6c9fe20`，提交日期 2026-11-05。取得克隆的 `git rev-parse HEAD` 与 `git rev-parse "v7.15.6^{}"` 均返回该提交。
- 根目录许可：MIT。归档随附 `oauth2-proxy-v7.15.6/LICENSE`（MIT 许可正文，1,023 字节、17 行，文件以 “Permission is hereby granted...” 开头，未含独立版权行）；仓库根 `README.md` 的许可徽章标注 MIT。所选源文件、文档与元数据未改动任何字符。
- 归档同时保留 `oauth2-proxy-v7.15.6/README.md`（105 行，项目定位、发布与架构简介）、`SECURITY.md`（45 行，漏洞报告与披露流程）、`CHANGELOG.md`（1,819 行，含 7.15.5/7.15.6 条目）、`go.mod`（82 行，模块 `github.com/oauth2-proxy/oauth2-proxy/v7`，`go 1.26.0`，声明 `github.com/coreos/go-oidc/v3`、`github.com/go-jose/go-jose/v4`、`golang.org/x/oauth2`、`github.com/redis/go-redis/v9`、`github.com/pierrec/lz4/v4`、`github.com/gorilla/mux`、`github.com/justinas/alice`、`github.com/golang-jwt/jwt/v5` 等依赖）与 `docs/docs/` 下的行为说明、配置总览、alpha 配置、会话配置、OIDC 与 Keycloak OIDC 提供方配置、端点说明，用于核对项目定位、默认值、配置语义与端点行为。
- 上游代码、文档与元数据保持原样；本专题补写的机制主文、五篇逐段注释、拆解注释索引、检测映射、本 README 与来源说明另页保存，不改动上游文件。上游 MIT 条款与本库自写 Markdown 的 MIT 约定分别适用，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/OIDC代理登录与会话.md)。

## 选取与排除

- 选取原则：围绕“配置加载/默认值/启动校验 → 运行时装配与中间件链 → OIDC 发现、`ProviderVerifier` 与令牌校验 → Provider 分派与 OIDC 差异 → 登录起点与回调 → 会话模型/加密/Cookie/Redis/ticket → 会话加载、刷新与授权 → 请求头注入与上游转发”这条主线，选取直接参与这些机制的原始源码、配置选项、配置校验、文档与许可，共 90 个文件（专题归档规模上限），全部小于 5 MB。
- 已选并归档（90 个）：
  - 根目录与文档（12 个）：`CHANGELOG.md`、`LICENSE`、`README.md`、`SECURITY.md`、`go.mod`，以及 `docs/docs/` 下的 `behaviour.md`、`configuration/overview.md`、`configuration/alpha_config.md`、`configuration/sessions.md`、`configuration/providers/openid_connect.md`、`configuration/providers/keycloak_oidc.md`、`features/endpoints.md`；
  - 入口与校验（3 个）：`main.go`（启动入口与早期参数）、`oauthproxy.go`（代理主结构、路由、登录/回调/授权/头注入/转发）、`validator.go`（邮箱与白名单校验器）；
  - providers（9 个）：`providers/providers.go`、`provider_data.go`、`provider_default.go`、`oidc.go`、`keycloak_oidc.go`、`util.go`、`internal_util.go`、`github.go`、`keycloak.go`；
  - pkg/providers（4 个）：`pkg/providers/oidc/provider.go`、`pkg/providers/oidc/provider_verifier.go`、`pkg/providers/oidc/verifier.go` 与 `pkg/providers/util/claim_extractor.go`；
  - 配置与选项（12 个）：`pkg/apis/options/` 下 `options.go`、`legacy_options.go`、`providers.go`、`alpha_options.go`、`load.go`、`cookie.go`、`header.go`、`sessions.go`、`upstreams.go`、`server.go`、`secret_source.go`、`login_url_parameters.go`；
  - 会话接口与加密基础（12 个）：`pkg/apis/sessions/` 下 `session_state.go`、`interfaces.go`、`lock.go`；`pkg/apis/middleware/` 下 `session.go`、`scope.go`；`pkg/cookies/` 下 `cookies.go`、`csrf.go`；`pkg/encryption/` 下 `cipher.go`、`nonce.go`、`utils.go`；`pkg/header/injector.go`；`pkg/util/util.go`；
  - 会话存储（8 个）：`pkg/sessions/session_store.go`、`pkg/sessions/cookie/session_store.go`、`pkg/sessions/persistence/` 下 `interfaces.go`、`manager.go`、`ticket.go`，以及 `pkg/sessions/redis/` 下 `redis_store.go`、`client.go`、`lock.go`；
  - 会话加载中间件（7 个）：`pkg/middleware/` 下 `stored_session.go`、`jwt_session.go`、`basic_session.go`、`headers.go`、`scope.go`、`metrics.go`、`session_utils.go`；
  - 配置校验（9 个）：`pkg/validation/` 下 `options.go`、`allowlist.go`、`common.go`、`cookie.go`、`header.go`、`logging.go`、`providers.go`、`sessions.go`、`upstreams.go`；
  - 上游转发与辅助组件（14 个）：`pkg/upstream/` 下 `proxy.go`、`http.go`、`rewrite.go`；`pkg/requests/` 下 `builder.go`、`http.go`、`result.go`、`util/util.go`；`pkg/app/redirect/` 下 `validator.go`、`director.go`、`getters.go`；`pkg/app/pagewriter/sign_in_page.go`；`pkg/ip/` 下 `net_set.go`、`parse_ip_net.go`、`realclientip.go`。
- 未选、仅登记未复制（详见[来源说明](../../../../参考资料/来源说明/红队与对抗/OIDC代理登录与会话.md)）：`providers/` 下上述 9 个文件之外的其余 IdP 专属实现文件、`pkg/` 其余包与文件（`pkg/apis/`、`pkg/sessions/`、`pkg/middleware/`、`pkg/validation/`、`pkg/upstream/`、`pkg/requests/`、`pkg/ip/`、`pkg/app/`、`pkg/cookies/`、`pkg/encryption/`、`pkg/header/`、`pkg/util/` 中未选文件）、`docs/docs/` 其余文档与 `docs/` 其它资源、`contrib/` 等部署示例（均未逐文件枚举）、测试文件与夹具、构建/打包/CI 配置（未逐文件枚举）；第三方 Go 模块依赖（`go.mod` 声明的 `coreos/go-oidc`、`go-jose`、`golang.org/x/oauth2`、`go-redis`、`lz4`、`gorilla/mux`、`alice`、`golang-jwt` 等，未下载、未编译）；真实 IdP、Redis、上游服务与外部网络端点。测试、夹具、生成物与超限文件均未复制。
- 特别说明：所有归档文件均通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库直接读取，而不是复制工作区文件，以避免宿主换行设置将 LF 转成 CRLF 造成字节差异；归档后逐文件计算 SHA-256 并与源克隆对象比对一致；90 个文件全部为 LF 换行、无 CRLF，且均以 LF 结尾。

## 分组体量

共 10 个分组、90 个文件、713,346 字节、16,700 行；单文件最大为 `CHANGELOG.md`（129,160 字节，1,819 行），全部文件均小于 5 MB。

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录与文档 | 12 | 288,278 | 3,788 |
| 入口与校验 | 3 | 56,803 | 1,738 |
| providers | 9 | 59,508 | 2,031 |
| pkg/providers | 4 | 21,247 | 655 |
| 配置与选项 | 12 | 102,146 | 2,344 |
| 会话接口与加密基础 | 12 | 46,204 | 1,678 |
| 会话存储 | 8 | 32,227 | 1,107 |
| 会话加载中间件 | 7 | 29,807 | 876 |
| 配置校验 | 9 | 28,841 | 913 |
| 上游转发与辅助组件 | 14 | 48,285 | 1,570 |
| 合计 | 90 | 713,346 | 16,700 |

## 校验文件说明

- 本目录的 `SHA256SUMS.txt` 共 90 行，每行格式为 `<64 位小写十六进制 hash><两个空格>oauth2-proxy-v7.15.6/<相对路径>`，按路径字典序排序；它列出 `oauth2-proxy-v7.15.6/` 下全部 90 个归档文件的 SHA-256，不包含本 README 与校验文件自身。
- `SHA256SUMS.txt` 自身为 UTF-8 无 BOM、LF 换行，共 10,268 字节，其 SHA-256 为 `b8a9ff112187cfdfb3780ab2db941f4d8e60ea5668669bd351e50e6d28ceb908`（校验清单自身时请单独复算，不要把该值写入清单本身）。
- 复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（清单路径相对 `上游原文/` 解析），或用 Python 读取每一行并对其余列路径计算 `hashlib.sha256` 比对；应得到 90 个文件全部一致、无缺失与多余。本专题构建后已逐项复算，90 项全部一致（清单自身哈希另见上）。本复验只涉及文本比对与哈希计算，不需要也不应安装或运行 oauth2-proxy。
- 本专题共有 11 个自写 Markdown 文件，另有该清单文件；构建与自检脚本位于仓库外工作目录（`sub_oidc/`），不在知识库正文中建立链接。

## 完整文件清单

以下按分组列出全部归档文件，路径相对 `上游原文/`（即 `oauth2-proxy-v7.15.6/<路径>`），字节与行数按归档文件实际内容统计（行数按 Python `splitlines()` 切分计数）：

### 根目录与文档（12 个）

- `oauth2-proxy-v7.15.6/CHANGELOG.md` — 129,160 字节 / 1,819 行
- `oauth2-proxy-v7.15.6/LICENSE` — 1,023 字节 / 17 行
- `oauth2-proxy-v7.15.6/README.md` — 7,617 字节 / 105 行
- `oauth2-proxy-v7.15.6/SECURITY.md` — 2,014 字节 / 45 行
- `oauth2-proxy-v7.15.6/docs/docs/behaviour.md` — 1,926 字节 / 27 行
- `oauth2-proxy-v7.15.6/docs/docs/configuration/alpha_config.md` — 36,965 字节 / 714 行
- `oauth2-proxy-v7.15.6/docs/docs/configuration/overview.md` — 81,784 字节 / 510 行
- `oauth2-proxy-v7.15.6/docs/docs/configuration/providers/keycloak_oidc.md` — 8,747 字节 / 151 行
- `oauth2-proxy-v7.15.6/docs/docs/configuration/providers/openid_connect.md` — 5,885 字节 / 146 行
- `oauth2-proxy-v7.15.6/docs/docs/configuration/sessions.md` — 5,309 字节 / 99 行
- `oauth2-proxy-v7.15.6/docs/docs/features/endpoints.md` — 4,454 字节 / 73 行
- `oauth2-proxy-v7.15.6/go.mod` — 3,394 字节 / 82 行

### 入口与校验（3 个）

- `oauth2-proxy-v7.15.6/main.go` — 6,243 字节 / 184 行
- `oauth2-proxy-v7.15.6/oauthproxy.go` — 46,904 字节 / 1,421 行
- `oauth2-proxy-v7.15.6/validator.go` — 3,656 字节 / 133 行

### providers（9 个）

- `oauth2-proxy-v7.15.6/providers/github.go` — 14,062 字节 / 568 行
- `oauth2-proxy-v7.15.6/providers/internal_util.go` — 2,517 字节 / 91 行
- `oauth2-proxy-v7.15.6/providers/keycloak.go` — 3,120 字节 / 121 行
- `oauth2-proxy-v7.15.6/providers/keycloak_oidc.go` — 4,660 字节 / 171 行
- `oauth2-proxy-v7.15.6/providers/oidc.go` — 7,610 字节 / 270 行
- `oauth2-proxy-v7.15.6/providers/provider_data.go` — 11,829 字节 / 365 行
- `oauth2-proxy-v7.15.6/providers/provider_default.go` — 5,479 字节 / 167 行
- `oauth2-proxy-v7.15.6/providers/providers.go` — 8,405 字节 / 202 行
- `oauth2-proxy-v7.15.6/providers/util.go` — 1,826 字节 / 76 行

### pkg/providers（4 个）

- `oauth2-proxy-v7.15.6/pkg/providers/oidc/provider.go` — 3,700 字节 / 107 行
- `oauth2-proxy-v7.15.6/pkg/providers/oidc/provider_verifier.go` — 8,553 字节 / 270 行
- `oauth2-proxy-v7.15.6/pkg/providers/oidc/verifier.go` — 3,785 字节 / 114 行
- `oauth2-proxy-v7.15.6/pkg/providers/util/claim_extractor.go` — 5,209 字节 / 164 行

### 配置与选项（12 个）

- `oauth2-proxy-v7.15.6/pkg/apis/options/alpha_options.go` — 3,428 字节 / 77 行
- `oauth2-proxy-v7.15.6/pkg/apis/options/cookie.go` — 4,536 字节 / 83 行
- `oauth2-proxy-v7.15.6/pkg/apis/options/header.go` — 3,517 字节 / 89 行
- `oauth2-proxy-v7.15.6/pkg/apis/options/legacy_options.go` — 35,876 字节 / 837 行
- `oauth2-proxy-v7.15.6/pkg/apis/options/load.go` — 7,732 字节 / 233 行
- `oauth2-proxy-v7.15.6/pkg/apis/options/login_url_parameters.go` — 3,466 字节 / 102 行
- `oauth2-proxy-v7.15.6/pkg/apis/options/options.go` — 12,755 字节 / 192 行
- `oauth2-proxy-v7.15.6/pkg/apis/options/providers.go` — 18,648 字节 / 436 行
- `oauth2-proxy-v7.15.6/pkg/apis/options/secret_source.go` — 617 字节 / 19 行
- `oauth2-proxy-v7.15.6/pkg/apis/options/server.go` — 2,101 字节 / 49 行
- `oauth2-proxy-v7.15.6/pkg/apis/options/sessions.go` — 2,182 字节 / 46 行
- `oauth2-proxy-v7.15.6/pkg/apis/options/upstreams.go` — 7,288 字节 / 181 行

### 会话接口与加密基础（12 个）

- `oauth2-proxy-v7.15.6/pkg/apis/middleware/scope.go` — 2,849 字节 / 107 行
- `oauth2-proxy-v7.15.6/pkg/apis/middleware/session.go` — 3,684 字节 / 114 行
- `oauth2-proxy-v7.15.6/pkg/apis/sessions/interfaces.go` — 1,222 字节 / 37 行
- `oauth2-proxy-v7.15.6/pkg/apis/sessions/lock.go` — 393 字节 / 24 行
- `oauth2-proxy-v7.15.6/pkg/apis/sessions/session_state.go` — 7,033 字节 / 275 行
- `oauth2-proxy-v7.15.6/pkg/cookies/cookies.go` — 2,989 字节 / 109 行
- `oauth2-proxy-v7.15.6/pkg/cookies/csrf.go` — 9,359 字节 / 329 行
- `oauth2-proxy-v7.15.6/pkg/encryption/cipher.go` — 3,698 字节 / 135 行
- `oauth2-proxy-v7.15.6/pkg/encryption/nonce.go` — 710 字节 / 36 行
- `oauth2-proxy-v7.15.6/pkg/encryption/utils.go` — 4,133 字节 / 137 行
- `oauth2-proxy-v7.15.6/pkg/header/injector.go` — 3,490 字节 / 118 行
- `oauth2-proxy-v7.15.6/pkg/util/util.go` — 6,644 字节 / 257 行

### 会话存储（8 个）

- `oauth2-proxy-v7.15.6/pkg/sessions/cookie/session_store.go` — 8,229 字节 / 282 行
- `oauth2-proxy-v7.15.6/pkg/sessions/persistence/interfaces.go` — 543 字节 / 19 行
- `oauth2-proxy-v7.15.6/pkg/sessions/persistence/manager.go` — 2,769 字节 / 98 行
- `oauth2-proxy-v7.15.6/pkg/sessions/persistence/ticket.go` — 8,838 字节 / 272 行
- `oauth2-proxy-v7.15.6/pkg/sessions/redis/client.go` — 1,995 字节 / 82 行
- `oauth2-proxy-v7.15.6/pkg/sessions/redis/lock.go` — 1,944 字节 / 84 行
- `oauth2-proxy-v7.15.6/pkg/sessions/redis/redis_store.go` — 7,148 字节 / 248 行
- `oauth2-proxy-v7.15.6/pkg/sessions/session_store.go` — 761 字节 / 22 行

### 会话加载中间件（7 个）

- `oauth2-proxy-v7.15.6/pkg/middleware/basic_session.go` — 3,802 字节 / 105 行
- `oauth2-proxy-v7.15.6/pkg/middleware/headers.go` — 4,602 字节 / 150 行
- `oauth2-proxy-v7.15.6/pkg/middleware/jwt_session.go` — 4,298 字节 / 133 行
- `oauth2-proxy-v7.15.6/pkg/middleware/metrics.go` — 4,283 字节 / 122 行
- `oauth2-proxy-v7.15.6/pkg/middleware/scope.go` — 1,054 字节 / 35 行
- `oauth2-proxy-v7.15.6/pkg/middleware/session_utils.go` — 863 字节 / 33 行
- `oauth2-proxy-v7.15.6/pkg/middleware/stored_session.go` — 10,905 字节 / 298 行

### 配置校验（9 个）

- `oauth2-proxy-v7.15.6/pkg/validation/allowlist.go` — 2,702 字节 / 93 行
- `oauth2-proxy-v7.15.6/pkg/validation/common.go` — 1,085 字节 / 37 行
- `oauth2-proxy-v7.15.6/pkg/validation/cookie.go` — 2,466 字节 / 88 行
- `oauth2-proxy-v7.15.6/pkg/validation/header.go` — 1,750 字节 / 64 行
- `oauth2-proxy-v7.15.6/pkg/validation/logging.go` — 1,791 字节 / 62 行
- `oauth2-proxy-v7.15.6/pkg/validation/options.go` — 6,851 字节 / 191 行
- `oauth2-proxy-v7.15.6/pkg/validation/providers.go` — 5,254 字节 / 176 行
- `oauth2-proxy-v7.15.6/pkg/validation/sessions.go` — 2,703 字节 / 88 行
- `oauth2-proxy-v7.15.6/pkg/validation/upstreams.go` — 4,239 字节 / 114 行

### 上游转发与辅助组件（14 个）

- `oauth2-proxy-v7.15.6/pkg/app/pagewriter/sign_in_page.go` — 4,406 字节 / 136 行
- `oauth2-proxy-v7.15.6/pkg/app/redirect/director.go` — 2,859 字节 / 96 行
- `oauth2-proxy-v7.15.6/pkg/app/redirect/getters.go` — 2,121 字节 / 73 行
- `oauth2-proxy-v7.15.6/pkg/app/redirect/validator.go` — 1,991 字节 / 66 行
- `oauth2-proxy-v7.15.6/pkg/ip/net_set.go` — 2,903 字节 / 112 行
- `oauth2-proxy-v7.15.6/pkg/ip/parse_ip_net.go` — 847 字节 / 55 行
- `oauth2-proxy-v7.15.6/pkg/ip/realclientip.go` — 5,173 字节 / 156 行
- `oauth2-proxy-v7.15.6/pkg/requests/builder.go` — 2,883 字节 / 117 行
- `oauth2-proxy-v7.15.6/pkg/requests/http.go` — 736 字节 / 31 行
- `oauth2-proxy-v7.15.6/pkg/requests/result.go` — 2,290 字节 / 98 行
- `oauth2-proxy-v7.15.6/pkg/requests/util/util.go` — 2,909 字节 / 94 行
- `oauth2-proxy-v7.15.6/pkg/upstream/http.go` — 8,874 字节 / 267 行
- `oauth2-proxy-v7.15.6/pkg/upstream/proxy.go` — 7,517 字节 / 188 行
- `oauth2-proxy-v7.15.6/pkg/upstream/rewrite.go` — 2,776 字节 / 81 行

<!-- kb-navigation:start -->

- [oauth2-proxy-v7.15.6/](oauth2-proxy-v7.15.6/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
