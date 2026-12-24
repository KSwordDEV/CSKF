# 上游原文说明：grpc-go v1.86.0

本目录是专题 [gRPC 传输与拦截器边界](../README.md) 的上游原文归档。内容为 GitHub 仓库 `grpc/grpc-go` 标签 `v1.86.0`（轻量标签，直接指向提交 `a25e0fe9530f67e361a17bf95fcdbb62c5af1d9a`）的 90 个选定文件，按仓库相对路径原样保存在 `grpc-go-v1.86.0/` 下，逐字节取自固定提交的 Git blob，未改动任何字符。取得日期 2026-12-22。本目录与本说明仅用于静态阅读与哈希核对，未安装、未编译、未执行、未启动 grpc-go、Go 工具链、protoc、任何依赖或测试，未运行任何服务，未实测。

## 固定版本与许可

- 上游：<https://github.com/grpc/grpc-go>，标签 `v1.86.0`。该标签为轻量标签：`git cat-file -t v1.86.0` 返回 `commit`，`git rev-parse HEAD` 与 `git rev-parse "v1.86.0^{}"` 均返回 `a25e0fe9530f67e361a17bf95fcdbb62c5af1d9a`。提交元数据：作者 `Pranjali-2501 <87357388+Pranjali-2501@users.noreply.github.com>`，提交者 `GitHub <noreply@github.com>`，作者日期 `2026-12-11T01:00:37-08:00`，提交日期 `2026-12-11T14:30:37+05:30`，提交主题 `Change version to 1.86.0 (#9646)`。取得日期 2026-12-22。
- 根目录许可：Apache License 2.0。归档随附 `grpc-go-v1.86.0/LICENSE`（11,358 字节、202 行，Apache-2.0 正文）；仓库另保留 `NOTICE.txt`（554 字节、13 行）、`AUTHORS`（12 字节、1 行）、`README.md`（3,989 字节、108 行）。所选源文件、文档、测试与元数据未改动任何字符。
- 归档同时保留 `grpc-go-v1.86.0/go.mod`（1,803 字节、47 行），其中声明模块 `google.golang.org/grpc`、`go 1.26.0`，直接 require 包含 `golang.org/x/net v0.60.0`、`golang.org/x/oauth2 v0.37.0`、`google.golang.org/protobuf v1.36.12`、`github.com/cncf/xds/go`、`github.com/envoyproxy/go-control-plane`、`github.com/spiffe/go-spiffe/v2`、`go.opentelemetry.io/otel` 系列等，并含 `retract [v1.74.0, v1.74.1]`。第三方模块源码未归档、未下载、未核对。
- 上游代码、文档与元数据保持原样；本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、本 README 与来源说明）另页保存，不改动上游文件。上游 Apache-2.0 条款与本库自写 Markdown 的 MIT 约定分别适用，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/gRPC传输与拦截器边界.md)。

## 选取与排除

- 固定提交共 1,427 个路径，本专题归档 90 个、未选 1,337 个。选取围绕“传输层与拦截器边界”主线：HTTP/2 帧与头编解码、流控/写配额/控制缓冲节流、metadata 与超时编码、消息压缩与大小限制、状态错误映射、客户端与服务端拦截器、流式 RPC 与 cardinality、传输凭证与每 RPC 凭证、TLS 与 advancedtls/CRL、健康检查/反射/鉴权/xDS 服务端/二进制日志/HTTP 代理/标准库 HTTP 处理器/gzip，以及 9 个直接相关的测试文件；共 90 个文件（本专题归档规模上限），全部小于 5 MB。
- 已选并归档（90 个）：
  - 根目录与元数据（16 个）：`AUTHORS`、`LICENSE`、`NOTICE.txt`、`README.md`、`go.mod`、`version.go`、`interceptor.go`、`dialoptions.go`、`call.go`、`stream.go`、`stream_interfaces.go`、`rpc_util.go`、`server.go`、`clientconn.go`、`service_config.go`、`codec.go`。
  - 文档（Documentation）（7 个）：`Documentation/compression.md`、`Documentation/grpc-auth-support.md`、`Documentation/grpc-metadata.md`、`Documentation/keepalive.md`、`Documentation/proxy.md`、`Documentation/rpc-errors.md`、`Documentation/server-reflection-tutorial.md`。
  - 内部传输层（internal/transport）（13 个）：`internal/transport/bdp_estimator.go`、`internal/transport/client_stream.go`、`internal/transport/controlbuf.go`、`internal/transport/defaults.go`、`internal/transport/flowcontrol.go`、`internal/transport/handler_server.go`、`internal/transport/http2_client.go`、`internal/transport/http2_server.go`、`internal/transport/http_util.go`、`internal/transport/logging.go`、`internal/transport/proxy.go`、`internal/transport/server_stream.go`、`internal/transport/transport.go`。
  - 消息元数据、状态与工具（10 个）：`codes/codes.go`、`internal/grpcutil/compressor.go`、`internal/grpcutil/encode_duration.go`、`internal/grpcutil/grpcutil.go`、`internal/grpcutil/metadata.go`、`internal/grpcutil/method.go`、`internal/metadata/metadata.go`、`internal/status/status.go`、`metadata/metadata.go`、`status/status.go`。
  - 凭证与安全（credentials/security）（21 个）：`credentials/alts/alts.go`、`credentials/alts/internal/common.go`、`credentials/alts/internal/conn/record.go`、`credentials/alts/internal/handshaker/handshaker.go`、`credentials/credentials.go`、`credentials/google/gcp_service_account_identity_credentials.go`、`credentials/google/google.go`、`credentials/google/idtoken.go`、`credentials/insecure/insecure.go`、`credentials/jwt/file_reader.go`、`credentials/jwt/token_file_call_creds.go`、`credentials/local/local.go`、`credentials/oauth/oauth.go`、`credentials/sts/sts.go`、`credentials/tls.go`、`credentials/xds/xds.go`、`internal/credentials/credentials.go`、`internal/credentials/spiffe.go`、`internal/credentials/xds/handshake_info.go`、`security/advancedtls/advancedtls.go`、`security/advancedtls/crl.go`。
  - 健康检查、反射与可观测服务（14 个）：`authz/grpc_authz_server_interceptors.go`、`binarylog/sink.go`、`encoding/gzip/gzip.go`、`health/client.go`、`health/logging.go`、`health/producer.go`、`health/server.go`、`keepalive/keepalive.go`、`reflection/README.md`、`reflection/adapt.go`、`reflection/internal/internal.go`、`reflection/serverreflection.go`、`serviceconfig/serviceconfig.go`、`xds/server.go`。
  - 测试（选定）（9 个）：`credentials/credentials_test.go`、`internal/transport/http_util_test.go`、`internal/transport/transport_test.go`、`metadata/metadata_test.go`、`rpc_util_test.go`、`status/status_test.go`、`test/healthcheck_test.go`、`test/interceptor_test.go`、`test/metadata_test.go`。
- 未选、仅登记未复制（共 1,337 个路径，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/gRPC传输与拦截器边界.md)）：按顶层目录计数以 `internal/` 453、`examples/` 153、`testdata/` 97、`balancer/` 92、`test/` 82、`security/` 81、`credentials/` 52、`interop/` 47、根目录 36、`stats/` 31、`benchmark/` 22、`experimental/` 20、`xds/` 16、`.github/` 14、`reflection/` 14、`channelz/` 13、`orca/` 11、`profiling/` 10、`encoding/` 9、`gcp/` 9、`grpclog/` 9、`resolver/` 9、`authz/` 8、`cmd/` 7、`scripts/` 7、`Documentation/` 6、`mem/` 6、`health/` 5、`admin/` 4 等为主。根目录未选的 36 个路径包括 `CODE-OF-CONDUCT.md`、`CONTRIBUTING.md`、`GOVERNANCE.md`、`MAINTAINERS.md`、`Makefile`、`SECURITY.md`、`go.sum`、`backoff.go`、`balancer_wrapper.go`、`picker_wrapper.go`、`preloader.go`、`resolver_wrapper.go`、`doc.go`、`trace.go` 及多个 `*_test.go` 等；未选内容包括完整 xDS 客户端/HTTP filter 实现、resolver/balancer 家族、`internal/binarylog` 写入器、ALTS 协议完整依赖、examples/interop/benchmark/stats/channelz/profiling/admin 等。未选文件不复制、不下载、不执行，其内部细节未核对。
- 特别说明：所有归档文件均通过 `git cat-file blob a25e0fe9530f67e361a17bf95fcdbb62c5af1d9a:<路径>` 从固定提交对象库直接读取，而不是复制工作区文件，以避免宿主换行设置（例如 `core.autocrlf=true`）将 LF 转成 CRLF 造成字节差异；归档后逐文件计算 SHA-256 与源克隆对象比对一致；90 个文件全部为 LF 换行、无 CR，全部以 LF 结尾。

## 分组体量

共 7 个分组、90 个文件、1,192,033 字节、35,852 行；单文件最大为 `internal/transport/transport_test.go`（141,776 字节，4,584 行），全部文件均小于 5 MB。

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录与元数据 | 16 | 321,859 | 9,358 |
| 文档（Documentation） | 7 | 25,093 | 728 |
| 内部传输层（internal/transport） | 13 | 245,063 | 7,784 |
| 消息元数据、状态与工具 | 10 | 47,951 | 1,480 |
| 凭证与安全（credentials/security） | 21 | 201,817 | 5,529 |
| 健康检查、反射与可观测服务 | 14 | 66,259 | 1,900 |
| 测试（选定） | 9 | 283,991 | 9,073 |
| 合计 | 90 | 1,192,033 | 35,852 |

## 校验文件说明

- 本目录的 `SHA256SUMS.txt` 共 90 行，每行格式为 `<64 位小写十六进制 hash><两个空格>grpc-go-v1.86.0/<相对路径>`，按路径字典序排序；它列出 `grpc-go-v1.86.0/` 下全部 90 个归档文件的 SHA-256，不包含本 README 与校验文件自身。
- `SHA256SUMS.txt` 自身为 UTF-8 无 BOM、LF 换行、末尾换行，共 9,751 字节，其 SHA-256 为 `1dd8598734c4cbcf44ac1164fd0f9de11ee7d3bf866d1fb2e52b3a76296b1681`（校验清单自身时请单独复算，不要把该值写入清单本身）。首行为 `627c695f80fdac6412d66e6ad4160a4acb41923ca7ee3fd7e112e105f0ff46b9  grpc-go-v1.86.0/AUTHORS`，末行为 `ed40e3262be0d8a1bc1d5b0975e396aab98621e3585f3a91a9271037003ac1b8  grpc-go-v1.86.0/xds/server.go`。
- 复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（清单路径相对 `上游原文/` 解析），或用 Python 读取每一行并对其余列路径计算 `hashlib.sha256` 比对；应得到 90 个文件全部一致、无缺失与多余。本专题构建后已逐项复算，90 项全部一致（清单自身哈希另见上）。本复验只涉及文本比对与哈希计算，不需要也不应安装或运行 grpc-go、Go 工具链或 protoc。
- 本专题共有 10 个自写 Markdown 文件位于专题目录（专题 README、机制与源码拆解、检测映射、拆解注释索引、5 篇注释、本 README），另有 1 份来源说明位于仓库参考资料目录；构建与自检脚本、临时克隆位于仓库外工作目录（`sub_grpc/` 与工作区 `gg_` 临时脚本），不在知识库正文中建立链接。

## 完整文件清单

以下按分组列出全部归档文件，路径相对 `上游原文/`（即 `grpc-go-v1.86.0/<路径>`），字节与行数按归档文件实际内容统计（行数按 Python `splitlines()` 切分计数）：

### 根目录与元数据（16 个）

- `grpc-go-v1.86.0/AUTHORS` — 12 字节 / 1 行
- `grpc-go-v1.86.0/LICENSE` — 11,358 字节 / 202 行
- `grpc-go-v1.86.0/NOTICE.txt` — 554 字节 / 13 行
- `grpc-go-v1.86.0/README.md` — 3,989 字节 / 108 行
- `grpc-go-v1.86.0/go.mod` — 1,803 字节 / 47 行
- `grpc-go-v1.86.0/version.go` — 683 字节 / 22 行
- `grpc-go-v1.86.0/interceptor.go` — 5,493 字节 / 108 行
- `grpc-go-v1.86.0/dialoptions.go` — 29,560 字节 / 813 行
- `grpc-go-v1.86.0/call.go` — 2,463 字节 / 74 行
- `grpc-go-v1.86.0/stream.go` — 67,753 字节 / 2,056 行
- `grpc-go-v1.86.0/stream_interfaces.go` — 10,422 字节 / 238 行
- `grpc-go-v1.86.0/rpc_util.go` — 37,854 字节 / 1,205 行
- `grpc-go-v1.86.0/server.go` — 65,760 字节 / 2,000 行
- `grpc-go-v1.86.0/clientconn.go` — 69,912 字节 / 2,006 行
- `grpc-go-v1.86.0/service_config.go` — 11,089 字节 / 360 行
- `grpc-go-v1.86.0/codec.go` — 3,154 字节 / 105 行

### 文档（Documentation）（7 个）

- `grpc-go-v1.86.0/Documentation/compression.md` — 3,567 字节 / 80 行
- `grpc-go-v1.86.0/Documentation/grpc-auth-support.md` — 3,220 字节 / 83 行
- `grpc-go-v1.86.0/Documentation/grpc-metadata.md` — 7,808 字节 / 244 行
- `grpc-go-v1.86.0/Documentation/keepalive.md` — 2,312 字节 / 57 行
- `grpc-go-v1.86.0/Documentation/proxy.md` — 1,153 字节 / 25 行
- `grpc-go-v1.86.0/Documentation/rpc-errors.md` — 2,443 字节 / 68 行
- `grpc-go-v1.86.0/Documentation/server-reflection-tutorial.md` — 4,590 字节 / 171 行

### 内部传输层（internal/transport）（13 个）

- `grpc-go-v1.86.0/internal/transport/bdp_estimator.go` — 4,438 字节 / 142 行
- `grpc-go-v1.86.0/internal/transport/client_stream.go` — 6,441 字节 / 189 行
- `grpc-go-v1.86.0/internal/transport/controlbuf.go` — 35,502 字节 / 1,186 行
- `grpc-go-v1.86.0/internal/transport/defaults.go` — 2,076 字节 / 56 行
- `grpc-go-v1.86.0/internal/transport/flowcontrol.go` — 5,656 字节 / 207 行
- `grpc-go-v1.86.0/internal/transport/handler_server.go` — 19,979 字节 / 655 行
- `grpc-go-v1.86.0/internal/transport/http2_client.go` — 65,387 字节 / 1,945 行
- `grpc-go-v1.86.0/internal/transport/http2_server.go` — 48,998 字节 / 1,539 行
- `grpc-go-v1.86.0/internal/transport/http_util.go` — 16,727 字节 / 640 行
- `grpc-go-v1.86.0/internal/transport/logging.go` — 1,337 字节 / 40 行
- `grpc-go-v1.86.0/internal/transport/proxy.go` — 3,625 字节 / 116 行
- `grpc-go-v1.86.0/internal/transport/server_stream.go` — 5,786 字节 / 189 行
- `grpc-go-v1.86.0/internal/transport/transport.go` — 29,111 字节 / 880 行

### 消息元数据、状态与工具（10 个）

- `grpc-go-v1.86.0/codes/codes.go` — 9,418 字节 / 250 行
- `grpc-go-v1.86.0/internal/grpcutil/compressor.go` — 1,198 字节 / 42 行
- `grpc-go-v1.86.0/internal/grpcutil/encode_duration.go` — 1,776 字节 / 62 行
- `grpc-go-v1.86.0/internal/grpcutil/grpcutil.go` — 699 字节 / 20 行
- `grpc-go-v1.86.0/internal/grpcutil/metadata.go` — 1,237 字节 / 40 行
- `grpc-go-v1.86.0/internal/grpcutil/method.go` — 3,042 字节 / 88 行
- `grpc-go-v1.86.0/internal/metadata/metadata.go` — 3,740 字节 / 144 行
- `grpc-go-v1.86.0/internal/status/status.go` — 8,307 字节 / 246 行
- `grpc-go-v1.86.0/metadata/metadata.go` — 13,023 字节 / 426 行
- `grpc-go-v1.86.0/status/status.go` — 5,511 字节 / 162 行

### 凭证与安全（credentials/security）（21 个）

- `grpc-go-v1.86.0/credentials/alts/alts.go` — 11,049 字节 / 322 行
- `grpc-go-v1.86.0/credentials/alts/internal/common.go` — 2,263 字节 / 67 行
- `grpc-go-v1.86.0/credentials/alts/internal/conn/record.go` — 13,918 字节 / 380 行
- `grpc-go-v1.86.0/credentials/alts/internal/handshaker/handshaker.go` — 13,466 字节 / 381 行
- `grpc-go-v1.86.0/credentials/credentials.go` — 14,096 字节 / 337 行
- `grpc-go-v1.86.0/credentials/google/gcp_service_account_identity_credentials.go` — 9,094 字节 / 249 行
- `grpc-go-v1.86.0/credentials/google/google.go` — 6,043 字节 / 178 行
- `grpc-go-v1.86.0/credentials/google/idtoken.go` — 6,709 字节 / 178 行
- `grpc-go-v1.86.0/credentials/insecure/insecure.go` — 3,303 字节 / 104 行
- `grpc-go-v1.86.0/credentials/jwt/file_reader.go` — 3,335 字节 / 118 行
- `grpc-go-v1.86.0/credentials/jwt/token_file_call_creds.go` — 6,507 字节 / 180 行
- `grpc-go-v1.86.0/credentials/local/local.go` — 3,944 字节 / 121 行
- `grpc-go-v1.86.0/credentials/oauth/oauth.go` — 8,253 字节 / 244 行
- `grpc-go-v1.86.0/credentials/sts/sts.go` — 14,704 字节 / 407 行
- `grpc-go-v1.86.0/credentials/tls.go` — 11,436 字节 / 322 行
- `grpc-go-v1.86.0/credentials/xds/xds.go` — 8,782 字节 / 236 行
- `grpc-go-v1.86.0/internal/credentials/credentials.go` — 1,175 字节 / 35 行
- `grpc-go-v1.86.0/internal/credentials/spiffe.go` — 2,300 字节 / 75 行
- `grpc-go-v1.86.0/internal/credentials/xds/handshake_info.go` — 17,156 字节 / 469 行
- `grpc-go-v1.86.0/security/advancedtls/advancedtls.go` — 27,719 字节 / 690 行
- `grpc-go-v1.86.0/security/advancedtls/crl.go` — 16,565 字节 / 436 行

### 健康检查、反射与可观测服务（14 个）

- `grpc-go-v1.86.0/authz/grpc_authz_server_interceptors.go` — 7,607 字节 / 212 行
- `grpc-go-v1.86.0/binarylog/sink.go` — 2,181 字节 / 68 行
- `grpc-go-v1.86.0/encoding/gzip/gzip.go` — 2,975 字节 / 124 行
- `grpc-go-v1.86.0/health/client.go` — 3,548 字节 / 117 行
- `grpc-go-v1.86.0/health/logging.go` — 710 字节 / 23 行
- `grpc-go-v1.86.0/health/producer.go` — 3,119 字节 / 106 行
- `grpc-go-v1.86.0/health/server.go` — 6,361 字节 / 190 行
- `grpc-go-v1.86.0/keepalive/keepalive.go` — 4,497 字节 / 99 行
- `grpc-go-v1.86.0/reflection/README.md` — 448 字节 / 18 行
- `grpc-go-v1.86.0/reflection/adapt.go` — 2,044 字节 / 57 行
- `grpc-go-v1.86.0/reflection/internal/internal.go` — 17,001 字节 / 436 行
- `grpc-go-v1.86.0/reflection/serverreflection.go` — 5,813 字节 / 160 行
- `grpc-go-v1.86.0/serviceconfig/serviceconfig.go` — 1,259 字节 / 44 行
- `grpc-go-v1.86.0/xds/server.go` — 8,696 字节 / 246 行

### 测试（选定）（9 个）

- `grpc-go-v1.86.0/credentials/credentials_test.go` — 9,267 字节 / 322 行
- `grpc-go-v1.86.0/internal/transport/http_util_test.go` — 17,342 字节 / 615 行
- `grpc-go-v1.86.0/internal/transport/transport_test.go` — 141,776 字节 / 4,584 行
- `grpc-go-v1.86.0/metadata/metadata_test.go` — 19,297 字节 / 677 行
- `grpc-go-v1.86.0/rpc_util_test.go` — 20,104 字节 / 676 行
- `grpc-go-v1.86.0/status/status_test.go` — 13,723 字节 / 482 行
- `grpc-go-v1.86.0/test/healthcheck_test.go` — 44,067 字节 / 1,281 行
- `grpc-go-v1.86.0/test/interceptor_test.go` — 13,224 字节 / 281 行
- `grpc-go-v1.86.0/test/metadata_test.go` — 5,191 字节 / 155 行

<!-- kb-navigation:start -->

- [grpc-go-v1.86.0/](grpc-go-v1.86.0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
