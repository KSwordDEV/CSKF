# 上游原文说明：pgx v5.13.0

本目录保存从 `jackc/pgx` 固定版本选取的 90 个上游文件，供 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [拆解注释](../拆解注释/README.md) 做行号核对。所有内容为静态阅读、未安装、未执行、未实测，未安装或运行 Go 工具链、PostgreSQL、测试、任何依赖或服务，结论均为静态阅读所得。

## 固定版本与许可

- 上游仓库：<https://github.com/jackc/pgx>
- 标签：`v5.13.0`（轻量标签，无独立 tag 对象；`git cat-file -t v5.13.0` 返回 `commit`，`v5.13.0`、`v5.13.0^{}` 与 `HEAD` 均指向同一提交）
- 固定提交：`1e38d71d74e94fd3b35cbe5b3415109a870d5b91`
- 提交作者与提交者：`Jack Christensen <jack@jackchristensen.com>`
- 作者与提交时间：`2026-11-11T12:26:18-06:00`
- 提交消息：`Update changelog for v5.13.0`
- 取得与归档日期：2026-12-22
- 许可：根目录 `LICENSE` 为 MIT License（22 行、1,078 字节，`Copyright (c) 2013-2021 Jack Christensen`）；`README.md`、`CHANGELOG.md`、`CONTRIBUTING.md` 保留上游原文，未改动任何字符。模块声明见 `go.mod`：`module github.com/jackc/pgx/v5`、`go 1.25.0`，并列出 PostgreSQL/TLS/测试所需依赖；`go.sum` 39 行、3,437 字节。

固定提交下仓库共 408 个跟踪文件、2,850,824 字节、95,216 行。本目录归档其中 90 个文件，共 1,105,909 字节、34,910 行；其余 318 个路径仅登记未复制，范围见下一节。

## 选取与排除

选取原则是保留“模块文档与许可 → `pgconn` 连接/认证/TLS/取消/错误 → `pgproto3` 线协议消息/读写器/追踪/测试 → `pgx` 高层查询/参数编码/SQL 清洗/语句缓存/批处理/COPY/结果集/连接池 → `pgtype` 编解码/二进制读取/恶意输入测试”链条上可直接引用的源码、测试与元数据；其余未选路径不复制，仅登记类别与数量。

未归档的 318 个路径按顶层目录统计为：`pgtype/` 119 个（含 `pgtype/zeronull/` 17 个、`pgtype/testdata/` 2 个）；`pgproto3/` 50 个（含 `testdata/` 4 个、`example/` 3 个）；根目录 35 个（含 `tx.go`、`tracer.go`、`large_objects.go`、`derived_types.go`、`test.sh`、大量 `*_test.go` 与构建/开发配置）；`pgconn/` 18 个（含 `krb5.go`、`defaults_windows.go`、`saslprep_unassigned.go`、`ctxwatch/context_watcher_test.go`、`internal/bgreader/bgreader_test.go`、`testdata/` 等）；`testsetup/` 17 个；`internal/` 15 个（含 `internal/pgio/` 5 个、`internal/iobufpool/` 3 个等）；`pgxpool/` 14 个（含 `conn.go`、`rows.go`、`batch_results.go`、`stat.go`、`tracer.go`、`tx.go` 及其测试）；`scripts/` 14 个；`examples/` 9 个；`stdlib/` 8 个；`.devcontainer/` 6 个；`.github/` 5 个；`ci/` 2 个；`multitracer/` 2 个；`tracelog/` 2 个；`log/` 1 个；`pgxtest/` 1 个。

需要特别记录的缺口：`tx.go`、`tracer.go` 与 `pgxpool/conn.go`、`pgxpool/tx.go`、`pgxpool/rows.go`、`pgxpool/stat.go` 等未归档，因此高层事务与追踪器、连接池的 Conn/Stat 包装及部分池行为只能按已归档的 `pgxpool/pool.go` 与接口调用点描述；`pgtype/zeronull/` 与多数扩展类型未归档，`pgtype` 专题只覆盖已选基础类型、numeric、array、range、uuid、bytea、convert、pgio 与相关测试文本；`pgproto3/testdata/`、`pgconn/testdata/`、`pgtype/testdata/` 与 `testsetup/certs/`、`testsetup/oauth_validator_module/` 未复制，模糊测试与证书/PG 测试夹具细节未逐项核对。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录与模块文档 | 7 | 87749 | 1578 |
| pgconn 连接、认证、TLS、取消与错误 | 21 | 493007 | 15171 |
| pgproto3 线协议消息、读写器、追踪与测试 | 34 | 128365 | 4755 |
| pgx 高层查询、参数绑定、SQL 清洗、批处理、复制与连接池 | 14 | 230231 | 7955 |
| pgtype 编解码、二进制读取与恶意输入测试 | 14 | 166557 | 5451 |
| 合计 | 90 | 1105909 | 34910 |

五个分组合计 90 个文件、1,105,909 字节、34,910 行；单文件最大 `pgconn/pgconn_test.go`（179,960 字节、6,012 行），全部小于 5 MB。归档文件全部由 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，而不是复制工作区文件；全部为 LF 换行、无 CR，全部 90 个文件均以 LF 结尾（`no_trailing_lf` 为空），归档文件本身未做任何字符改动。

## 校验文件说明

`SHA256SUMS.txt` 位于本目录，共 90 行、9,093 字节，自身 SHA-256 为 `3175df1794adf80308640de51ca604f9ea1d5585cc806d49d8a7875c10da54c4`。清单每行格式为“64 位小写十六进制 SHA-256 + 两个空格 + 相对 `上游原文/` 的路径”，路径形如 `pgx-v5.13.0/CHANGELOG.md`；首行为 `ad2e971c82a6d7c5044bd03f3d3a7fbee38085a590ffbeb9dc817bdd5e63f418  pgx-v5.13.0/CHANGELOG.md`，末行为 `e12c2fa37a1a3db84d7038cf5002e433b192624ec5a839e1cae8f15efc0aca31  pgx-v5.13.0/values.go`，按路径码点排序，UTF-8 无 BOM、LF 换行。清单不包含本说明文件与自身。校验时在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt` 或等价工具，应全部通过；若手动核对，可对任一文件计算 SHA-256 后与清单对应行比较。清单只证明字节完整性，不证明上游语义或运行结果；本专题未安装 Go 或 PostgreSQL，未编译或执行任何归档代码。

## 完整文件清单

下面按分组列出全部 90 个归档文件的相对路径（相对 `pgx-v5.13.0/`）、字节数与行数；行数按 `splitlines()` 口径统计（全部文件均以 LF 结尾，末尾换行不额外计行）。

### 根目录与模块文档（7 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `CHANGELOG.md` | 58750 | 933 |
| `CONTRIBUTING.md` | 3974 | 92 |
| `LICENSE` | 1078 | 22 |
| `README.md` | 10340 | 233 |
| `doc.go` | 9632 | 239 |
| `go.mod` | 538 | 20 |
| `go.sum` | 3437 | 39 |

### pgconn 连接、认证、TLS、取消与错误（21 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `pgconn/README.md` | 985 | 29 |
| `pgconn/auth_oauth.go` | 2111 | 70 |
| `pgconn/auth_policy_test.go` | 13290 | 371 |
| `pgconn/auth_scram.go` | 14269 | 426 |
| `pgconn/auth_scram_test.go` | 12398 | 462 |
| `pgconn/config.go` | 51834 | 1372 |
| `pgconn/config_allowedkeys_test.go` | 2077 | 82 |
| `pgconn/config_security_home_dir_test.go` | 10201 | 233 |
| `pgconn/ctxwatch/context_watcher.go` | 1942 | 72 |
| `pgconn/defaults.go` | 4117 | 106 |
| `pgconn/doc.go` | 4479 | 76 |
| `pgconn/errors.go` | 13733 | 451 |
| `pgconn/errors_test.go` | 3858 | 93 |
| `pgconn/internal/bgreader/bgreader.go` | 3552 | 154 |
| `pgconn/parse_url.go` | 13236 | 397 |
| `pgconn/parse_url_test.go` | 28865 | 839 |
| `pgconn/pgconn.go` | 107454 | 3233 |
| `pgconn/pgconn_test.go` | 179960 | 6012 |
| `pgconn/require_auth.go` | 4088 | 146 |
| `pgconn/require_auth_test.go` | 3383 | 74 |
| `pgconn/sslcertmode_test.go` | 17175 | 473 |

### pgproto3 线协议消息、读写器、追踪与测试（34 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `pgproto3/authentication_cleartext_password.go` | 1552 | 50 |
| `pgproto3/authentication_md5_password.go` | 1984 | 76 |
| `pgproto3/authentication_ok.go` | 1398 | 50 |
| `pgproto3/authentication_sasl.go` | 2060 | 73 |
| `pgproto3/authentication_sasl_continue.go` | 1959 | 75 |
| `pgproto3/authentication_sasl_final.go` | 1947 | 75 |
| `pgproto3/backend.go` | 7547 | 299 |
| `pgproto3/big_endian.go` | 663 | 37 |
| `pgproto3/bind.go` | 5898 | 223 |
| `pgproto3/cancel_request.go` | 1979 | 85 |
| `pgproto3/chunkreader.go` | 2674 | 90 |
| `pgproto3/command_complete.go` | 1715 | 66 |
| `pgproto3/data_row.go` | 3246 | 140 |
| `pgproto3/describe.go` | 1917 | 80 |
| `pgproto3/error_response.go` | 7804 | 326 |
| `pgproto3/execute.go` | 1369 | 58 |
| `pgproto3/frontend.go` | 12852 | 475 |
| `pgproto3/frontend_test.go` | 3071 | 135 |
| `pgproto3/fuzz_test.go` | 7950 | 301 |
| `pgproto3/json_test.go` | 19501 | 666 |
| `pgproto3/notice_response.go` | 722 | 19 |
| `pgproto3/parameter_status.go` | 1345 | 58 |
| `pgproto3/parse.go` | 2083 | 89 |
| `pgproto3/password_message.go` | 1253 | 49 |
| `pgproto3/pgproto3.go` | 3478 | 120 |
| `pgproto3/query.go` | 1153 | 49 |
| `pgproto3/ready_for_query.go` | 1537 | 61 |
| `pgproto3/row_description.go` | 4422 | 165 |
| `pgproto3/sasl_initial_response.go` | 2207 | 93 |
| `pgproto3/sasl_response.go` | 1342 | 56 |
| `pgproto3/ssl_request.go` | 1040 | 48 |
| `pgproto3/startup_message.go` | 3574 | 118 |
| `pgproto3/sync.go` | 889 | 34 |
| `pgproto3/trace.go` | 14234 | 416 |

### pgx 高层查询、参数绑定、SQL 清洗、批处理、复制与连接池（14 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `batch.go` | 18598 | 646 |
| `conn.go` | 49000 | 1496 |
| `copy_from.go` | 7287 | 276 |
| `extended_query_builder.go` | 3895 | 146 |
| `internal/sanitize/sanitize.go` | 12242 | 544 |
| `internal/sanitize/sanitize_fuzz_test.go` | 4502 | 166 |
| `internal/sanitize/sanitize_test.go` | 11691 | 369 |
| `internal/stmtcache/lru_cache.go` | 4376 | 187 |
| `internal/stmtcache/stmtcache.go` | 1600 | 45 |
| `named_args.go` | 12097 | 483 |
| `pgxpool/pool.go` | 30491 | 901 |
| `pgxpool/pool_test.go` | 45504 | 1711 |
| `rows.go` | 27229 | 911 |
| `values.go` | 1719 | 74 |

### pgtype 编解码、二进制读取与恶意输入测试（14 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `internal/pgio/read.go` | 6759 | 250 |
| `pgtype/array_codec.go` | 11616 | 436 |
| `pgtype/array_malformed_test.go` | 699 | 23 |
| `pgtype/bytea.go` | 5653 | 254 |
| `pgtype/convert.go` | 3254 | 108 |
| `pgtype/doc.go` | 9727 | 196 |
| `pgtype/fuzz_scan_test.go` | 3410 | 95 |
| `pgtype/numeric.go` | 21417 | 916 |
| `pgtype/numeric_malformed_test.go` | 2030 | 58 |
| `pgtype/pgtype.go` | 64655 | 2108 |
| `pgtype/pgtype_default.go` | 18644 | 253 |
| `pgtype/range_codec.go` | 10698 | 401 |
| `pgtype/raw_binary_read_test.go` | 2061 | 62 |
| `pgtype/uuid.go` | 5934 | 291 |

<!-- kb-navigation:start -->

- [pgx-v5.13.0/](pgx-v5.13.0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
