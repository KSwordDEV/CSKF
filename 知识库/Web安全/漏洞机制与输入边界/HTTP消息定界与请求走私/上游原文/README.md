# HTTP 消息定界与请求走私：上游原文清单

本目录归档专题所依赖的 1 份 IETF RFC 与两个固定提交的 HTTP/1.1 解析器源码，共 23 个文件、339,466 字节，全部原样保存、未改写。校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)，来源与未执行声明见 [来源说明](../../../../参考资料/来源说明/红队与对抗/HTTP消息定界与请求走私.md)。

| 来源 | 版本 / 固定提交 | 许可 | 归档路径 | 文件数 | 字节 |
| --- | --- | --- | --- | ---: | ---: |
| IETF / RFC Editor | RFC 9112（2022-06） | IETF Trust 文档条款（RFC 内版权声明） | `RFC/rfc9112.txt` | 1 | 109,913 |
| Node.js llhttp | `485eb19ecd469c37e40e3d5ae444415c7c4b2eae`（2026-12-21T09:03:27Z） | MIT（`LICENSE`） | `llhttp/` 下 8 个文件 | 8 | 124,073 |
| python-hyper/h11 | `db194cfc436a6f803cc5f0640029f5453d025f0e`（2026-12-16T07:38:18Z） | MIT（`LICENSE.txt`） | `h11/` 下 14 个文件 | 14 | 105,480 |
| 合计 | — | — | — | 23 | 339,466 |

## RFC 9112

`RFC/rfc9112.txt` 为 RFC Editor 发布的正式文本，包含 HTTP/1.1 的消息格式、`Transfer-Encoding`、`Content-Length`、消息体长度、chunked 编码、连接管理、请求走私安全考虑等章节。正文引用的小节编号以该文本为准。

## llhttp 归档文件

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE` | 1,091 | MIT 许可原文 |
| `README.md` | 21,767 | 项目说明、构建与 API 概览 |
| `package.json` | 1,868 | 包版本、脚本与依赖 |
| `src/llhttp/http.ts` | 49,348 | HTTP 状态机 DSL：头部、CL/TE、chunk、错误分支 |
| `src/llhttp/constants.ts` | 14,904 | 头部名称、字符表、错误码、特殊头枚举 |
| `src/native/api.c` | 15,733 | `llhttp_execute`、`llhttp_finish`、暂停/恢复、lenient 开关 |
| `src/native/api.h` | 13,983 | 公开结构体、回调、错误码与 API 声明 |
| `src/native/http.c` | 5,379 | headers complete 后的 body 定界、EOF 与 keep-alive 判定 |

未收生成后的 `llhttp.c`、测试、基准、示例、构建脚本与 TypeScript 类型声明；生成文件体积大且与 `http.ts` 重复，阅读状态机以 `http.ts` 为准。`llhttp/README.md` 为上游原文，其中的相对链接（例如 `CMakeLists.txt`）指向未归档文件，阅读时以上游仓库该提交为准。

## h11 归档文件

| 文件 | 字节 | 角色 |
| --- | ---: | --- |
| `LICENSE.txt` | 1,146 | MIT 许可原文 |
| `README.rst` | 7,333 | 项目说明与 API 概览 |
| `setup.py` | 1,312 | 包元数据与版本 |
| `h11/__init__.py` | 1,569 | 包导出（`Connection`、`SERVER`、`NEED_DATA` 等） |
| `h11/_abnf.py` | 4,947 | 请求行/状态行/头部/chunk 的 ABNF 正则 |
| `h11/_connection.py` | 27,522 | `Connection`、`_body_framing`、接收/发送状态、`start_next_cycle` |
| `h11/_events.py` | 12,161 | Request/Response/Data/EndOfMessage 等事件定义 |
| `h11/_headers.py` | 10,694 | 头部名称/值校验、重复 CL 合并、TE 限制 |
| `h11/_readers.py` | 8,840 | 请求/状态行读取、CL/chunked/HTTP1.0 读取器 |
| `h11/_receivebuffer.py` | 5,405 | 接收缓冲、按行/按字节提取 |
| `h11/_state.py` | 13,596 | 客户端/服务端状态机与 keep-alive |
| `h11/_util.py` | 5,023 | 校验、错误类型与哨兵值 |
| `h11/_version.py` | 706 | 版本字符串 |
| `h11/_writers.py` | 5,226 | 请求/响应写出、CL/chunked 写入器 |

未收测试、示例、文档源文件、fuzz 语料与新闻片段；为让 `实验/` 能直接从归档源码导入完整包，上述 `h11/` 下的运行模块全部保留，未做裁剪。

## 取得方式与校验

- RFC 9112 从 `https://www.rfc-editor.org/rfc/rfc9112.txt` 直接下载，未改写、未转换行尾；RFC 编号与发布日期固定，不存在 Git 提交。
- llhttp 与 h11 用 `git fetch --depth 1 origin <固定提交>` 取得对应提交，再复制选定文件；每个文件的 `git hash-object` 与 `git rev-parse <提交>:<路径>` 逐一比对，23 个文件全部一致。
- SHA-256 在复制后重新计算，写入 [SHA256SUMS.txt](SHA256SUMS.txt)；校验命令见文件所在目录的说明。
- 归档日期：2026-12-22。上游后续提交不自动纳入；需要更新时按新提交重新登记并重算校验值。
<!-- kb-navigation:start -->

- [RFC/](RFC/)
- [llhttp/](llhttp/README.md)
- [h11/](h11/README.rst)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
