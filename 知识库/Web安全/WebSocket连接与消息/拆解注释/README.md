# WebSocket 连接与消息：拆解注释索引

本目录对归档在 [上游原文](../上游原文/README.md) 中的 `coder/websocket` 源码与 RFC 6455/8441/7692 条款做逐段中文拆解。所有行号按固定提交 `a3ffca62f6219180c2a75ec8dd1dd2b051df3d05` 的归档文件静态核对，未编译或运行源码。

| 拆解文档 | 对应上游原文 | 拆解重点 |
| --- | --- | --- |
| [握手与 Origin 校验：accept 与 dial 拆解](握手与Origin校验-accept与dial拆解.md) | `coder-websocket/accept.go`、`dial.go`、`hijack.go`；RFC 6455 §4、§10.2、§10.5 | `AcceptOptions` 默认值、请求/响应头校验、Origin 匹配与默认放行条件、子协议选择、Accept 派生、客户端响应校验 |
| [帧收发与掩码：frame、read、write、mask 拆解](帧收发与掩码-frame_read_write_mask拆解.md) | `coder-websocket/frame.go`、`read.go`、`write.go`、`mask.go`、`conn.go`；RFC 6455 §5、§10.3、§10.4 | 帧头 7/16/64 位长度、RSV 与 opcode 检查、掩码方向与随机 key、分片重组、控制帧 125 字节约束、读限额、掩码 XOR 展开 |
| [关闭与压缩：close 与 compress 拆解](关闭与压缩-close与compress拆解.md) | `coder-websocket/close.go`、`compress.go`、`accept.go`、`dial.go`；RFC 6455 §5.5.1、§7；RFC 7692 §5–§8 | 关闭状态码与保留区间、5 秒关闭握手、原因截断与 UTF-8 替换、压缩三档模式、`00 00 ff ff` 尾部裁剪、滑动窗口字典、协商参数与 CRIME 类风险 |
<!-- kb-navigation:start -->

- [关闭与压缩-close与compress拆解.md](关闭与压缩-close与compress拆解.md)
- [帧收发与掩码-frame_read_write_mask拆解.md](帧收发与掩码-frame_read_write_mask拆解.md)
- [握手与Origin校验-accept与dial拆解.md](握手与Origin校验-accept与dial拆解.md)

<!-- kb-navigation:end -->
