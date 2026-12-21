# WebSocket 连接与消息：来源说明

本说明对应专题 [WebSocket 连接与消息](../../../Web安全/WebSocket连接与消息/README.md)，归档与整理日期为 **2026-12-21**。本专题只保存公开的 IETF RFC 文本与开源 Go 库 `coder/websocket` 的固定提交文件，以及本库补写的中文拆解、检测映射与导读；未保存任何真实流量、Cookie、令牌或站点配置。

## 1. 已归档来源清单

| 发布者 | 仓库 / URL | 固定版本 | 许可依据 | 归档文件数 |
| --- | --- | --- | --- | ---: |
| IETF / RFC Editor | `https://www.rfc-editor.org/rfc/rfc6455.txt` | RFC 6455（2011-12） | IETF Trust 文档条款（RFC 内版权声明，BCP 78） | 1 |
| IETF / RFC Editor | `https://www.rfc-editor.org/rfc/rfc8441.txt` | RFC 8441（2018-09） | IETF Trust 文档条款（RFC 内版权声明，BCP 78） | 1 |
| IETF / RFC Editor | `https://www.rfc-editor.org/rfc/rfc7692.txt` | RFC 7692（2015-12） | IETF Trust 文档条款（RFC 内版权声明，BCP 78） | 1 |
| Coder | <https://github.com/coder/websocket> | `a3ffca62f6219180c2a75ec8dd1dd2b051df3d05`（2026-12-18T09:53:35Z） | ISC（随附 `LICENSE.txt`） | 16 |

合计 19 个文件、325,578 字节；逐文件 SHA-256 见 [SHA256SUMS.txt](../../../Web安全/WebSocket连接与消息/上游原文/SHA256SUMS.txt)，逐文件字节与角色见 [上游原文清单](../../../Web安全/WebSocket连接与消息/上游原文/README.md)。许可原文随上游一并保存：RFC 文本内保留 IETF Trust 版权声明段；`coder/websocket` 保留 `LICENSE.txt`（Copyright (c) 2025 Coder，ISC 条款）。

## 2. 取得方式与校验

- RFC 6455、RFC 8441、RFC 7692 从 `rfc-editor.org` 对应 `.txt` 路径直接下载，未改写、未转换行尾；每个 RFC 的版本由 RFC 编号与发布日期固定，不存在 Git 提交。
- `coder/websocket` 的 16 个文件按固定提交经 GitHub REST contents API 取得，逐个核对返回的 git blob SHA-1 与本地计算一致，再写入 SHA-256 清单。
- 归档范围为 `coder/websocket` 仓库根目录下的许可、说明、`go.mod` 与 13 个非测试 Go 源文件；未收测试、`internal/`、`wsjson/`、js/wasm 构建文件与示例，也未收其他 WebSocket 实现。

## 3. 加工说明与证据状态

- **原文**：原样保存，不改写、不重排、不加注释；`RFC/*.txt` 为 RFC Editor 正式文本，`coder-websocket/*` 为上游原始字节。
- **自写内容**：专题 `README.md`、`机制与源码拆解.md`、`检测映射.md`、`拆解注释/` 下索引与 3 篇拆解（握手与 Origin、帧收发与掩码、关闭与压缩）。文中代码引用与行号均对应归档文件，未修改上游代码。
- **证据状态**：仅**静态阅读与源码核验**。未安装 Go 工具链，未编译或运行 `coder/websocket`，未启动任何 WebSocket 服务端/客户端/代理，未发起 `ws://`/`wss://` 握手，未抓包或回放流量，未运行任何检测规则；不含“来源报告”或“本机实测”层。

## 4. 已知缺口与未覆盖范围

- 未归档 WHATWG/HTML 的浏览器 `WebSocket` API 规范与浏览器实现源码，浏览器侧 SOP/CSP 行为只在导读中做协议层说明。
- RFC 7692 之外的其他 WebSocket 扩展（如旧式 `x-webkit-deflate-frame`、各厂商扩展）未归档；`coder/websocket` 明确不支持前者（`accept.go:294-295`）。
- RFC 8441（HTTP/2 引导）只做了规范条款的静态说明；未核查 `coder/websocket` 在 HTTP/2 扩展 CONNECT 上的支持差异，也未归档 HTTP/2 服务器或代理实现。
- 未归档 `coder/websocket` 的测试与模糊测试语料，未研究其 js/wasm 实现；未纳入 RFC 6455 的 ABNF 校验工具或 Autobahn 测试套件。
- 文中关于代理、CDN 与网关的字段属于检测建议，不构成对特定产品行为的实测结论。
