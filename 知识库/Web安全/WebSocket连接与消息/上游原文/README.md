# WebSocket 连接与消息：上游原文清单

本目录归档专题所依赖的 3 份 IETF RFC 文本与 `coder/websocket` 固定提交的 16 个文件（含许可证、README、go.mod 与 13 个核心 Go 源文件），全部原样保存、未改写。校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)，来源与未执行声明见 [来源说明](../../../参考资料/来源说明/红队与对抗/WebSocket连接与消息.md)。

| 来源 | 版本 / 固定提交 | 许可 | 归档路径 | 文件数 | 字节 |
| --- | --- | --- | --- | ---: | ---: |
| RFC Editor（IETF） | RFC 6455（2011-12）、RFC 8441（2018-09）、RFC 7692（2015-12） | IETF Trust 文档条款（各 RFC 版权声明，BCP 78） | `RFC/rfc6455.txt`、`RFC/rfc8441.txt`、`RFC/rfc7692.txt` | 3 | 241,117 |
| `coder/websocket` | `a3ffca62f6219180c2a75ec8dd1dd2b051df3d05`（2026-12-18T09:53:35Z） | ISC（`LICENSE.txt`） | `coder-websocket/` 下 16 个文件 | 16 | 84,461 |
| 合计 | — | — | — | 19 | 325,578 |

## `coder/websocket` 归档文件

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE.txt` | 720 | ISC 许可原文 |
| `README.md` | 6,657 | 项目说明与特性声明 |
| `go.mod` | 43 | 模块路径与 Go 版本（`go 1.26`） |
| `accept.go` | 12,335 | 服务端握手、Origin 校验、子协议与压缩协商 |
| `dial.go` | 11,178 | 客户端握手、随机 key 生成、响应校验 |
| `read.go` | 13,073 | 读循环、控制帧、消息重组、读限额、解压接入 |
| `write.go` | 8,935 | 写路径、压缩帧、帧头与掩码发送 |
| `frame.go` | 3,129 | 帧头编解码与 opcode 常量 |
| `mask.go` | 4,321 | 掩码异或的纯 Go 实现 |
| `mask_asm.go` | 873 | 掩码汇编实现声明与分发 |
| `mask_go.go` | 121 | 无汇编构建时的回退入口 |
| `conn.go` | 6,726 | 连接状态、互斥、Ping/Pong 与压缩阈值 |
| `close.go` | 8,978 | 关闭握手、状态码校验、原因规范化 |
| `compress.go` | 5,837 | 压缩模式、尾部 4 字节裁剪、压缩池与滑动窗口 |
| `errors.go` | 687 | 导出错误值 |
| `hijack.go` | 848 | 从 `ResponseWriter` 链查找 `http.Hijacker` |

## 取得方式

- RFC 文本取自 `https://www.rfc-editor.org/rfc/rfc6455.txt`、`rfc8441.txt`、`rfc7692.txt`，为 RFC Editor 发布的不可变正式文本；保存时未改字节，行尾保持 LF。
- `coder/websocket` 文件用 GitHub REST contents API 按 `ref=a3ffca62f6219180c2a75ec8dd1dd2b051df3d05` 逐文件取得，解码后核对返回的 git blob SHA-1 与本地计算一致，再计算 SHA-256 写入 `SHA256SUMS.txt`。
- 未收 `coder/websocket` 的测试文件、`internal/`、`wsjson/`、`ws_js.go` 等 js/wasm 构建文件与示例。
<!-- kb-navigation:start -->

- [RFC/](RFC/)
- [coder-websocket/](coder-websocket/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
