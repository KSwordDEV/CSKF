# 上游原文说明：quic-go v0.67.0

本目录是专题 [QUIC 传输与流控边界](../README.md) 的上游原文归档。内容为 GitHub 仓库 `quic-go/quic-go` 标签 `v0.67.0`（附注标签对象 `794f56871ddafdb39fe394bd228d70469d51f991`，指向提交 `a5535ff8c5dc8ebbd030f62134720f7cbab85353`）的 90 个选定文件，按仓库相对路径原样保存在 `quic-go-v0.67.0/` 下，逐字节取自固定提交的 Git blob，未改动任何字符。取得日期为 2026-12-22。本目录与本说明仅用于静态阅读与哈希核对，未安装、未编译、未运行 Go 工具链或 quic-go，未执行任何测试，未实测。

## 固定版本与许可

- 上游：<https://github.com/quic-go/quic-go>，标签 `v0.67.0`，该标签为附注标签：`git -C <克隆目录> cat-file -t v0.67.0` 返回 `tag`，标签对象 `git -C <克隆目录> rev-parse v0.67.0` 为 `794f56871ddafdb39fe394bd228d70469d51f991`；标签对象指向提交 `a5535ff8c5dc8ebbd030f62134720f7cbab85353`，`git rev-parse HEAD` 与 `git rev-parse "v0.67.0^{}"` 均返回该提交。提交作者 Marten Seemann，提交日期 `2026-12-20T11:05:50+08:00`，提交消息 `http3: close with H3_SETTINGS_ERROR on an invalid SETTINGS payload (#6530)`。标签对象包含 `object`、`type commit`、`tag v0.67.0`、`tagger Marten Seemann <martenseemann@gmail.com> 1797736344 +0800`，没有额外标签消息行。
- 根目录许可：MIT。归档随附 `quic-go-v0.67.0/LICENSE`（1,091 字节、21 行，包含 `Copyright (c) 2016 the quic-go authors & Google, Inc.` 与 MIT 许可正文）。`go.mod` 声明模块 `github.com/quic-go/quic-go`、`go 1.26.0`，并列出 `github.com/quic-go/qpack v0.6.0`、`github.com/stretchr/testify`、`go.uber.org/mock`、`golang.org/x/crypto`、`golang.org/x/net`、`golang.org/x/sync`、`golang.org/x/sys` 等依赖。所选源文件、文档、构建元数据与测试未改动任何字符。
- 归档同时保留 `quic-go-v0.67.0/README.md`（11,847 字节、100 行）、`go.mod`、`go.sum`、`LICENSE`，用于核对项目定位、版本、依赖与许可；其余文档与测试片段按核心传输链路选取。
- 上游代码、文档与元数据保持原样；本专题补写的机制主文、五篇逐段注释、拆解注释索引、检测映射、本 README 与来源说明另页保存，不改动上游文件。上游 MIT 条款与本库自写 Markdown 的 MIT 约定分别适用，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/QUIC传输与流控边界.md)。

## 选取与排除

- 选取原则：围绕“可变长整数与协议常量 → 长/短报文头、版本协商与传输参数 → 帧解析与编码 → 连接 ID、路径迁移与传输入口 → 连接与流两级流控、流映射、发送流与接收流、流帧重组 → 握手密钥安装、Initial/1-RTT AEAD、头保护、Retry 与 Token → ACK、丢包检测、PTO、Reno 拥塞控制、Pacer、RTT → 错误码、配置入口与 HTTP/3 衔接”这条主线，选取直接参与这些机制的原始源码、测试文本、文档、构建元数据与许可，共 90 个文件（专题归档规模上限），全部小于 5 MB。
- 已选并归档（90 个）：
  - 根目录与构建元数据（7 个）：`LICENSE`、`README.md`、`go.mod`、`go.sum`、`config.go`、`errors.go`、`interface.go`；
  - 可变长整数与协议常量（9 个）：`quicvarint/varint.go`、`quicvarint/io.go`、`quicvarint/varint_test.go`、`internal/protocol/params.go`、`internal/protocol/version.go`、`internal/protocol/encryption_level.go`、`internal/protocol/connection_id.go`、`internal/protocol/packet_number.go`、`internal/protocol/stream.go`；
  - 报文头、版本协商与传输参数（8 个）：`internal/wire/header.go`、`internal/wire/short_header.go`、`internal/wire/extended_header.go`、`internal/wire/header_test.go`、`internal/wire/version_negotiation.go`、`internal/wire/version_negotiation_test.go`、`internal/wire/transport_parameters.go`、`internal/wire/transport_parameter_test.go`；
  - 帧解析与编码（19 个）：`internal/wire/frame.go`、`internal/wire/frame_type.go`、`internal/wire/frame_parser.go`、`internal/wire/frame_parser_test.go`、`internal/wire/ack_frame.go`、`internal/wire/crypto_frame.go`、`internal/wire/stream_frame.go`、`internal/wire/connection_close_frame.go`、`internal/wire/max_data_frame.go`、`internal/wire/max_stream_data_frame.go`、`internal/wire/max_streams_frame.go`、`internal/wire/stream_data_blocked_frame.go`、`internal/wire/reset_stream_frame.go`、`internal/wire/stop_sending_frame.go`、`internal/wire/new_connection_id_frame.go`、`internal/wire/retire_connection_id_frame.go`、`internal/wire/path_challenge_frame.go`、`internal/wire/path_response_frame.go`、`internal/wire/datagram_frame.go`；
  - 连接 ID、路径迁移与传输入口（8 个）：`conn_id_manager.go`、`conn_id_manager_test.go`、`conn_id_generator.go`、`path_manager.go`、`path_manager_test.go`、`path_manager_outgoing.go`、`connection.go`、`transport.go`；
  - 流、流控与重组（12 个）：`flow_controller_base.go`、`flow_controller_connection.go`、`flow_controller_stream.go`、`flow_controller_connection_test.go`、`flow_controller_stream_test.go`、`streams_map.go`、`streams_map_incoming.go`、`streams_map_outgoing.go`、`streams_map_test.go`、`send_stream.go`、`receive_stream.go`、`frame_sorter.go`；
  - 加密级别与握手（10 个）：`internal/handshake/crypto_setup.go`、`internal/handshake/updatable_aead.go`、`internal/handshake/initial_aead.go`、`internal/handshake/aead.go`、`internal/handshake/header_protector.go`、`internal/handshake/cipher_suite.go`、`internal/handshake/interface.go`、`internal/handshake/retry.go`、`internal/handshake/token_generator.go`、`crypto_stream.go`；
  - 丢包恢复、拥塞控制与错误码（9 个）：`internal/ackhandler/sent_packet_handler.go`、`internal/ackhandler/sent_packet_history.go`、`internal/ackhandler/received_packet_handler.go`、`internal/ackhandler/received_packet_tracker.go`、`internal/ackhandler/packet_number_generator.go`、`internal/congestion/reno_sender.go`、`internal/congestion/pacer.go`、`internal/utils/rtt_stats.go`、`internal/qerr/error_codes.go`；
  - QUIC 到 HTTP/3 衔接（8 个）：`http3/README.md`、`http3/error_codes.go`、`http3/frames.go`、`http3/headers.go`、`http3/conn.go`、`http3/stream.go`、`http3/transport.go`、`http3/settings_0rtt.go`；
- 未选、仅登记未复制（419 个）：固定提交下仓库共 509 个文件，除上述 90 个之外均未复制，包含 `integrationtests/`、`interop/`、`example/`、`assets/`、`.github/`、`internal/mocks/`、`qlog/` 与 `qlogwriter/`、MTU 发现与 packet packer/unpacker、服务端与客户端外围实现、其余测试与夹具等；未逐文件核对其内容，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/QUIC传输与流控边界.md)。
- 未选文件不复制、不下载、不执行；未归档模块的内部细节、其他测试夹具与 CI 流程未核对。
- 特别说明：所有归档文件均通过 `git -C <克隆目录> cat-file blob HEAD:<路径>` 从固定提交对象库直接读取，而不是复制工作区文件，以避免宿主换行设置将 LF 转成 CRLF 造成字节差异；归档后逐文件计算 SHA-256 并与源克隆对象比对一致；90 个文件全部为 LF 换行、无 CR，且全部以 LF 结尾，均为非空文件。

## 分组体量

共 9 个分组、90 个文件、893,884 字节、26,721 行；单文件最大为 `connection.go`（119,131 字节，3,378 行），全部文件均小于 5 MB。

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录与构建元数据 | 7 | 42,579 | 715 |
| 可变长整数与协议常量 | 9 | 36,610 | 1,276 |
| 报文头、版本协商与传输参数 | 8 | 125,275 | 3,334 |
| 帧解析与编码 | 19 | 78,779 | 2,629 |
| 连接 ID、路径迁移与传输入口 | 8 | 227,253 | 6,541 |
| 流、流控与重组 | 12 | 141,843 | 4,472 |
| 加密级别与握手 | 10 | 68,298 | 2,238 |
| 丢包恢复、拥塞控制与错误码 | 9 | 86,096 | 2,721 |
| QUIC 到 HTTP/3 衔接 | 8 | 87,151 | 2,795 |
| 合计 | 90 | 893,884 | 26,721 |

## 校验文件说明

- 本目录的 `SHA256SUMS.txt` 共 90 行，每行格式为 `<64 位小写十六进制 hash><两个空格>quic-go-v0.67.0/<相对路径>`，按路径码点排序；它列出 `quic-go-v0.67.0/` 下全部 90 个归档文件的 SHA-256，不包含本 README 与校验文件自身。
- `SHA256SUMS.txt` 自身为 UTF-8 无 BOM、LF 换行、末尾换行，共 9,877 字节，其 SHA-256 为 `2477208befcf8c86544711d3db9f8cc0959037558ca688fe9acddf58948cb68e`（校验清单自身时请单独复算，不要把该值写入清单本身）；首行为 `quic-go-v0.67.0/LICENSE`，末行为 `quic-go-v0.67.0/transport.go`。
- 复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（清单路径相对 `上游原文/` 解析），或用 Python 读取每一行并对其余列路径计算 `hashlib.sha256` 比对；应得到 90 个文件全部一致、无缺失与多余。本专题构建后已逐项复算，90 项全部一致（清单自身哈希另见上）。本复验只涉及文本比对与哈希计算，不需要也不应安装或运行 quic-go。
- 本专题共有 11 个自写 Markdown 文件，另有该清单文件；构建与自检脚本位于仓库外工作目录（`sub_quicgo/` 与工作区 `qgo_` 前缀临时脚本），不在知识库正文中建立链接。

## 完整文件清单

以下按分组列出全部归档文件，路径相对 `上游原文/` 的 `quic-go-v0.67.0/` 前缀已写出，字节与行数按归档文件实际内容统计（行数按 Python `splitlines()` 切分计数）：

### 根目录与构建元数据（7 个）

- `quic-go-v0.67.0/LICENSE` — 1,091 字节 / 21 行
- `quic-go-v0.67.0/README.md` — 11,847 字节 / 100 行
- `quic-go-v0.67.0/go.mod` — 636 字节 / 27 行
- `quic-go-v0.67.0/go.sum` — 7,430 字节 / 84 行
- `quic-go-v0.67.0/config.go` — 4,506 字节 / 125 行
- `quic-go-v0.67.0/errors.go` — 4,640 字节 / 108 行
- `quic-go-v0.67.0/interface.go` — 12,429 字节 / 250 行

### 可变长整数与协议常量（9 个）

- `quic-go-v0.67.0/quicvarint/varint.go` — 4,243 字节 / 181 行
- `quic-go-v0.67.0/quicvarint/io.go` — 2,169 字节 / 102 行
- `quic-go-v0.67.0/quicvarint/varint_test.go` — 11,023 字节 / 384 行
- `quic-go-v0.67.0/internal/protocol/params.go` — 5,524 字节 / 115 行
- `quic-go-v0.67.0/internal/protocol/version.go` — 3,203 字节 / 115 行
- `quic-go-v0.67.0/internal/protocol/encryption_level.go` — 2,082 字节 / 87 行
- `quic-go-v0.67.0/internal/protocol/connection_id.go` — 3,366 字节 / 133 行
- `quic-go-v0.67.0/internal/protocol/packet_number.go` — 1,884 字节 / 57 行
- `quic-go-v0.67.0/internal/protocol/stream.go` — 3,116 字节 / 102 行

### 报文头、版本协商与传输参数（8 个）

- `quic-go-v0.67.0/internal/wire/header.go` — 8,995 字节 / 302 行
- `quic-go-v0.67.0/internal/wire/short_header.go` — 1,996 字节 / 62 行
- `quic-go-v0.67.0/internal/wire/extended_header.go` — 5,362 字节 / 164 行
- `quic-go-v0.67.0/internal/wire/header_test.go` — 29,179 字节 / 790 行
- `quic-go-v0.67.0/internal/wire/version_negotiation.go` — 2,173 字节 / 52 行
- `quic-go-v0.67.0/internal/wire/version_negotiation_test.go` — 3,146 字节 / 86 行
- `quic-go-v0.67.0/internal/wire/transport_parameters.go` — 26,738 字节 / 653 行
- `quic-go-v0.67.0/internal/wire/transport_parameter_test.go` — 47,686 字节 / 1,225 行

### 帧解析与编码（19 个）

- `quic-go-v0.67.0/internal/wire/frame.go` — 874 字节 / 33 行
- `quic-go-v0.67.0/internal/wire/frame_type.go` — 2,668 字节 / 82 行
- `quic-go-v0.67.0/internal/wire/frame_parser.go` — 6,565 字节 / 203 行
- `quic-go-v0.67.0/internal/wire/frame_parser_test.go` — 35,178 字节 / 1,105 行
- `quic-go-v0.67.0/internal/wire/ack_frame.go` — 8,425 字节 / 298 行
- `quic-go-v0.67.0/internal/wire/crypto_frame.go` — 2,611 字节 / 89 行
- `quic-go-v0.67.0/internal/wire/stream_frame.go` — 5,042 字节 / 196 行
- `quic-go-v0.67.0/internal/wire/connection_close_frame.go` — 2,043 字节 / 72 行
- `quic-go-v0.67.0/internal/wire/max_data_frame.go` — 940 字节 / 33 行
- `quic-go-v0.67.0/internal/wire/max_stream_data_frame.go` — 1,234 字节 / 43 行
- `quic-go-v0.67.0/internal/wire/max_streams_frame.go` — 1,453 字节 / 50 行
- `quic-go-v0.67.0/internal/wire/stream_data_blocked_frame.go` — 1,235 字节 / 42 行
- `quic-go-v0.67.0/internal/wire/reset_stream_frame.go` — 2,363 字节 / 79 行
- `quic-go-v0.67.0/internal/wire/stop_sending_frame.go` — 1,286 字节 / 45 行
- `quic-go-v0.67.0/internal/wire/new_connection_id_frame.go` — 2,347 字节 / 80 行
- `quic-go-v0.67.0/internal/wire/retire_connection_id_frame.go` — 886 字节 / 30 行
- `quic-go-v0.67.0/internal/wire/path_challenge_frame.go` — 687 字节 / 32 行
- `quic-go-v0.67.0/internal/wire/path_response_frame.go` — 678 字节 / 32 行
- `quic-go-v0.67.0/internal/wire/datagram_frame.go` — 2,264 字节 / 85 行

### 连接 ID、路径迁移与传输入口（8 个）

- `quic-go-v0.67.0/conn_id_manager.go` — 13,272 字节 / 392 行
- `quic-go-v0.67.0/conn_id_manager_test.go` — 26,042 字节 / 603 行
- `quic-go-v0.67.0/conn_id_generator.go` — 9,102 字节 / 266 行
- `quic-go-v0.67.0/path_manager.go` — 6,158 字节 / 207 行
- `quic-go-v0.67.0/path_manager_test.go` — 16,980 字节 / 470 行
- `quic-go-v0.67.0/path_manager_outgoing.go` — 8,413 字节 / 315 行
- `quic-go-v0.67.0/connection.go` — 119,131 字节 / 3,378 行
- `quic-go-v0.67.0/transport.go` — 28,155 字节 / 910 行

### 流、流控与重组（12 个）

- `quic-go-v0.67.0/flow_controller_base.go` — 2,969 字节 / 92 行
- `quic-go-v0.67.0/flow_controller_connection.go` — 5,911 字节 / 195 行
- `quic-go-v0.67.0/flow_controller_stream.go` — 6,441 字节 / 209 行
- `quic-go-v0.67.0/flow_controller_connection_test.go` — 2,391 字节 / 74 行
- `quic-go-v0.67.0/flow_controller_stream_test.go` — 10,193 字节 / 318 行
- `quic-go-v0.67.0/streams_map.go` — 10,955 字节 / 370 行
- `quic-go-v0.67.0/streams_map_incoming.go` — 7,486 字节 / 240 行
- `quic-go-v0.67.0/streams_map_outgoing.go` — 6,610 字节 / 242 行
- `quic-go-v0.67.0/streams_map_test.go` — 24,110 字节 / 661 行
- `quic-go-v0.67.0/send_stream.go` — 33,968 字节 / 1,072 行
- `quic-go-v0.67.0/receive_stream.go` — 19,205 字节 / 630 行
- `quic-go-v0.67.0/frame_sorter.go` — 11,604 字节 / 369 行

### 加密级别与握手（10 个）

- `quic-go-v0.67.0/internal/handshake/crypto_setup.go` — 21,972 字节 / 744 行
- `quic-go-v0.67.0/internal/handshake/updatable_aead.go` — 12,938 字节 / 371 行
- `quic-go-v0.67.0/internal/handshake/initial_aead.go` — 3,063 字节 / 81 行
- `quic-go-v0.67.0/internal/handshake/aead.go` — 2,804 字节 / 94 行
- `quic-go-v0.67.0/internal/handshake/header_protector.go` — 3,638 字节 / 134 行
- `quic-go-v0.67.0/internal/handshake/cipher_suite.go` — 3,574 字节 / 129 行
- `quic-go-v0.67.0/internal/handshake/interface.go` — 4,867 字节 / 145 行
- `quic-go-v0.67.0/internal/handshake/retry.go` — 2,067 字节 / 68 行
- `quic-go-v0.67.0/internal/handshake/token_generator.go` — 5,272 字节 / 177 行
- `quic-go-v0.67.0/crypto_stream.go` — 8,103 字节 / 295 行

### 丢包恢复、拥塞控制与错误码（9 个）

- `quic-go-v0.67.0/internal/ackhandler/sent_packet_handler.go` — 44,063 字节 / 1,326 行
- `quic-go-v0.67.0/internal/ackhandler/sent_packet_history.go` — 6,989 字节 / 256 行
- `quic-go-v0.67.0/internal/ackhandler/received_packet_handler.go` — 3,920 字节 / 119 行
- `quic-go-v0.67.0/internal/ackhandler/received_packet_tracker.go` — 6,903 字节 / 229 行
- `quic-go-v0.67.0/internal/ackhandler/packet_number_generator.go` — 1,963 字节 / 68 行
- `quic-go-v0.67.0/internal/congestion/reno_sender.go` — 11,569 字节 / 369 行
- `quic-go-v0.67.0/internal/congestion/pacer.go` — 3,095 字节 / 104 行
- `quic-go-v0.67.0/internal/utils/rtt_stats.go` — 4,933 字节 / 159 行
- `quic-go-v0.67.0/internal/qerr/error_codes.go` — 2,661 字节 / 91 行

### QUIC 到 HTTP/3 衔接（8 个）

- `quic-go-v0.67.0/http3/README.md` — 674 字节 / 9 行
- `quic-go-v0.67.0/http3/error_codes.go` — 2,402 字节 / 84 行
- `quic-go-v0.67.0/http3/frames.go` — 12,523 字节 / 420 行
- `quic-go-v0.67.0/http3/headers.go` — 17,177 字节 / 512 行
- `quic-go-v0.67.0/http3/conn.go` — 13,549 字节 / 446 行
- `quic-go-v0.67.0/http3/stream.go` — 23,281 字节 / 707 行
- `quic-go-v0.67.0/http3/transport.go` — 16,178 字节 / 561 行
- `quic-go-v0.67.0/http3/settings_0rtt.go` — 1,367 字节 / 56 行

<!-- kb-navigation:start -->

- [quic-go-v0.67.0/](quic-go-v0.67.0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
