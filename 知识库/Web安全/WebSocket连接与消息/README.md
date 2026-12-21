# WebSocket 连接与消息

本专题拆解 WebSocket 从 HTTP 升级握手到双向消息收发的协议机制与实现细节：以 **RFC 6455** 为规范基线，结合 **RFC 8441**（HTTP/2 扩展 CONNECT 引导）与 **RFC 7692**（`permessage-deflate` 压缩扩展），逐段对照开源 Go 实现 **`coder/websocket`** 固定提交的源码，聚焦握手校验、Origin 信任、掩码与分片、控制帧约束、关闭握手、压缩上下文与权限撤销后的消息边界，并给出检测与审计映射。

## 阅读导航

| 文档 | 内容重点 |
| --- | --- |
| [机制与源码拆解](机制与源码拆解.md) | 握手派生与 `Sec-WebSocket-Accept`、Origin 与跨站劫持面、帧格式与掩码方向、分片与消息大小、控制帧约束、关闭码、压缩协商与 CRIME 类风险、逐消息授权与权限撤销 |
| [拆解注释索引](拆解注释/README.md) | 三篇逐段中文源码与 RFC 条款拆解入口 |
| [握手与 Origin 校验：accept 与 dial 拆解](拆解注释/握手与Origin校验-accept与dial拆解.md) | `accept.go`、`dial.go`、`hijack.go`；RFC 6455 §4、§10.2、§10.5 |
| [帧收发与掩码：frame、read、write、mask 拆解](拆解注释/帧收发与掩码-frame_read_write_mask拆解.md) | `frame.go`、`read.go`、`write.go`、`mask.go`、`conn.go`；RFC 6455 §5、§10.3、§10.4 |
| [关闭与压缩：close 与 compress 拆解](拆解注释/关闭与压缩-close与compress拆解.md) | `close.go`、`compress.go`；RFC 6455 §5.5.1、§7；RFC 7692 §5–§8 |
| [检测映射](检测映射.md) | 握手异常、跨站连接、掩码违规、分片与控制帧滥用、压缩异常、关闭码与日志字段的检测映射 |
| [上游原文清单](上游原文/README.md) | 19 个固定版本归档文件（3 份 RFC + 16 个 `coder/websocket` 文件）、许可依据与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt) |
| [来源说明](../../参考资料/来源说明/红队与对抗/WebSocket连接与消息.md) | 独立来源登记、许可边界、未执行声明与已知缺口 |

## 关联库内目录

- [Web安全](../README.md)
- [WebSocket](../WebSocket/README.md)
- [检测工程与证据](../../检测响应/检测工程与证据/README.md)
- [网络检测与协议日志](../../检测响应/检测工程与证据/网络检测与协议日志/README.md)
<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
