# 拆解注释索引

本目录收录四篇逐段中文源码拆解，均对应 [上游原文](../上游原文/README.md) 中的固定提交文件。代码保持原样，中文注释为本库补写；行号以归档文件为准。

| 拆解 | 原文件 | 行范围 | 内容 |
| --- | --- | --- | --- |
| [llhttp 头部冲突与定界](llhttp-头部冲突与定界-http_ts与http_c拆解.md) | `llhttp/src/llhttp/http.ts`、`llhttp/src/native/http.c` | `http.ts:596-630`、`710-770`、`783-799`；`http.c:37-113` | CL+TE 同现、重复 CL、TE 词法、headers complete 后的 body 分支 |
| [llhttp 执行与 EOF](llhttp-执行与EOF-api拆解.md) | `llhttp/src/native/api.c`、`llhttp/src/native/http.c` | `api.c:110-122`、`145-158`、`166-188`；`http.c:129-170` | `llhttp_execute`、`llhttp_finish`、EOF 状态、keep-alive 判定 |
| [h11 读取定界](h11-读取定界-_readers拆解.md) | `h11/h11/_readers.py` | `122-142`、`148-210`、`213-221`、`235-250` | `ContentLengthReader`、`ChunkedReader`、`Http10Reader`、`READERS` 分派 |
| [h11 帧选择与连接复用](h11-帧选择与连接复用-_connection与_headers拆解.md) | `h11/h11/_connection.py`、`h11/h11/_headers.py` | `_connection.py:84-90`、`93-141`、`235-253`、`299-308`、`364-430`；`_headers.py:152-206` | `_body_framing` 优先级、头部规范化、`start_next_cycle`、接收缓冲 |

## 固定提交

| 项目 | 提交 | 许可 |
| --- | --- | --- |
| llhttp | `485eb19ecd469c37e40e3d5ae444415c7c4b2eae` | MIT |
| h11 | `db194cfc436a6f803cc5f0640029f5453d025f0e` | MIT |

## 阅读顺序

1. 先读 [机制与源码拆解](../机制与源码拆解.md) 的 RFC 规则与差异矩阵。
2. 再按 LLhttp 两篇、h11 两篇的顺序看实现。
3. 最后读 [检测映射](../检测映射.md)，把源码分支对应到可观测字段。

返回 [专题首页](../README.md)。
<!-- kb-navigation:start -->

- [llhttp-头部冲突与定界-http_ts与http_c拆解.md](llhttp-头部冲突与定界-http_ts与http_c拆解.md)
- [llhttp-执行与EOF-api拆解.md](llhttp-执行与EOF-api拆解.md)
- [h11-读取定界-_readers拆解.md](h11-读取定界-_readers拆解.md)
- [h11-帧选择与连接复用-_connection与_headers拆解.md](h11-帧选择与连接复用-_connection与_headers拆解.md)

<!-- kb-navigation:end -->
