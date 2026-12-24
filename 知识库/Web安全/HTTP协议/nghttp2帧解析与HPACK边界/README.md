# nghttp2 帧解析与 HPACK 边界

本专题以开源 C 语言 HTTP/2 库 nghttp2 仓库（标签 `v1.72.0`，annotated tag 对象 `bac4e8cc826f50572c0df6009fac37beb5ed732f`，解引用提交 `f3ba7e87e1c7fa901030199c88bb519ce8f56151`，提交日期 2026-12-21，取得日期 2026-12-22）为样本，拆解从 TCP 字节流进入 HTTP/2 帧解析器、经 HPACK 压缩层还原为头字段、再进入流状态机、流控会话状态机并最终经回调交给上层应用的完整机制链路：9 字节帧头解包与帧类型分派、各帧载荷序列化与填充重排、`nghttp2_iv_check` 的 SETTINGS 取值校验、HPACK 静态表与 128 桶哈希映射、排序环形缓冲动态表、前缀整数编码与三类溢出、字符串与 Huffman 半字节状态机及节点 256 失败态、动态表尺寸更新的块首约束、流六个内部状态与关闭标志归并、`WINDOW_UPDATE` 与自动窗口更新阈值、会话 19 个入站状态与错误码映射、泛洪计数与 glitch/流重置令牌桶限速、选项位与回调契约、HTTP 头字段字符校验与伪头/普通头不对称策略、`deflatehd`/`inflatehd`/`h2load`/示例服务端边界、帧与 HPACK 与会话测试文本证据、文档与规范对照以及检测观测点衔接。重点不在“如何安装或调用 nghttp2 发起 HTTP/2 请求”，而在“不可信网络字节流进入帧层、HPACK 层、流层与会话层时，哪些长度字段、类型标志、状态转移、表尺寸规则、前缀整数与 Huffman 边界、窗口阈值与限速常量约束了处理路径，哪些边界可由调用方通过选项与 SETTINGS 调整，以及这些约束在源码、测试与文档文本中留下哪些可静态定位的证据”。

内容全部来自公开仓库固定提交的源码、文档、示例、测试与生成脚本文本的静态阅读、逐行比对与 SHA-256 计算。没有安装、编译、启动或执行 nghttp2、CMake、autotools、编译器、链接器、munit 测试框架、Python 生成脚本 `mkhufftbl.py` 与 `mkstatichdtbl.py`、`nghttp`/`nghttpd`/`deflatehd`/`inflatehd`/`h2load`/`nghttpx` 等任何工具、依赖、测试或服务；没有运行任何帧编解码、HPACK 编解码、动态表、Huffman、流控、状态机、模糊测试或隔离验证。核对的是上游文件字节与 SHA-256，不是运行结果；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（15 章）：专题定位/固定版本/静态边界、仓库取舍/归档分组/整体架构、帧头解析与帧类型分派、帧载荷序列化与填充边界、HPACK 编码/动态表/差分压缩、HPACK 解码/前缀整数/Huffman 状态机、流状态/窗口调整/流控、会话入站状态机/帧校验/错误映射、库入口/选项位/回调契约、HTTP 语义与头字段校验边界、CLI 工具/h2load/服务端边界、测试与模糊测试文本证据、文档与规范对照/版本脉络、观测点与检测映射衔接、已知缺口与静态边界 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、复验方法与 `SHA256SUMS.txt` 自身 SHA-256 |
| [拆解注释/01-帧头帧类型与帧序列化注释.md](拆解注释/01-帧头帧类型与帧序列化注释.md) | 帧头常量、帧类型/标志/SETTINGS ID 枚举与 `nghttp2_frame_hd`、`nghttp2_frame_pack_*`/`unpack_*` 各帧载荷往返、PRIORITY 规格、HEADERS/PUSH_PROMISE 组帧、`trail_padlen`、nv 数组复制与 `nghttp2_iv_check`（21 处节选） |
| [拆解注释/02-HPACK编码与动态表注释.md](拆解注释/02-HPACK编码与动态表注释.md) | HPACK 常量与名称值标志、`nghttp2_hd_nv` 与动态表项、编解码器状态与 `bad` 粘滞、名称哈希与 128 桶映射、环形缓冲、初始化、表项空间、前缀整数编码、表尺寸更新与索引/字面量发射、表查找、插入淘汰、缩减与编码器表尺寸变更、索引策略、`deflate_nv` 与 `deflate_bound`（20 处节选） |
| [拆解注释/03-HPACK解码整数与Huffman注释.md](拆解注释/03-HPACK解码整数与Huffman注释.md) | 解码器结构与 `decode_length` 三类溢出、表尺寸更新接收与块首期待、操作码分派、索引与名称查找、字段名/值解码提交、`huff_decode_table` 与 257 项符号表、`huff_decode` 失败态与半字节两步查表、`mkhufftbl.py`/`mkstatichdtbl.py` 生成逻辑、`examples/deflate.c` 的 HPACK 示例循环、`inflate_hd_nv` 与 `end_headers`（21 处节选） |
| [拆解注释/04-会话状态机流控与错误处理注释.md](拆解注释/04-会话状态机流控与错误处理注释.md) | 会话常量与入站状态、流状态/关闭标志/流标志、窗口调整辅助、出站 DATA/HEADERS 流控上限、错误码映射与 glitch 限速、报头块解压与最大报头列表、请求/响应头接收、HEADERS/RST_STREAM/SETTINGS/WINDOW_UPDATE 处理、接收窗口自动更新、数据快速失败、填充计算、`session_mem_recv` 帧头与报头块分派及 SETTINGS/CONTINUATION/DATA 子状态（28 处节选） |
| [拆解注释/05-库入口测试与CLI边界注释.md](拆解注释/05-库入口测试与CLI边界注释.md) | 公共默认值与错误码、`mem_recv2` 契约、HPACK 输出标志与流状态枚举、提交接口与窗口更新提交、选项位与设置函数、头字段名/值/RFC 9113 校验、`http_on_header` 策略、帧/HPACK/会话测试文本、`inflatehd`/`deflatehd` JSON 边界、h2load 与示例服务端 SETTINGS 配置、HPACK 教程（27 处节选） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、核心日志/结果/文件/网络证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行，不是可部署规则） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `v1.72.0`、标签对象与提交、许可说明（根目录无 `LICENSE`，许可文件为 `COPYING`，MIT）、选取与排除范围、7 个分组体量、90 个归档文件的完整清单（路径/字节/行数）、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `nghttp2-v1.72.0/lib/nghttp2_frame.c`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/nghttp2帧解析与HPACK边界.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～2 章，建立共同前提：上游为 `https://github.com/nghttp2/nghttp2` 标签 `v1.72.0`，`git cat-file -t v1.72.0` 返回 `tag`，标签对象 `bac4e8cc826f50572c0df6009fac37beb5ed732f`，tagger `Tatsuhiro Tsujikawa <tatsuhiro.t@gmail.com>`，tagger 时间 2026-12-21 21:13:40 +09:00，标签消息 `nghttp2 v1.72.0` 并附 PGP 签名；解引用提交 `f3ba7e87e1c7fa901030199c88bb519ce8f56151`，提交树 `e5d565c28b13ef41f009004a04a5697f5bebe9b1`，父提交 `d7333a7bbd87121d2dffe1c7e3b38c07489af96c`，提交作者与提交者均为 Tatsuhiro Tsujikawa，提交时间 2026-12-21 21:09:05 +09:00，提交消息 `Update manual pages`，取得日期 2026-12-22；`configure.ac` L28 为 `AC_INIT([nghttp2], [1.72.0], [t-tujikawa@users.sourceforge.net])`；根目录没有名为 `LICENSE` 的文件，根许可文件为 `COPYING`（1,156 字节、23 行，MIT 许可正文）；固定提交递归树共 628 个路径，其中 624 个 blob（603 个普通文件与 21 个可执行脚本）加 4 个 gitlink（`tests/munit`、`third-party/mruby`、`third-party/neverbleed`、`third-party/urlparse`），归档 90 个文件、未选 538 个路径；归档 90 个文件共 2,342,551 字节、73,955 行，单文件最大 `tests/nghttp2_session_test.c`（500,584 字节、14,924 行），全部小于 5 MB、无 CR 且以 LF 结尾；库从内向外分为基础数据结构、帧层、HPACK 层、会话与流层、公共头与 CLI/测试/文档五层。
2. 读第 3～4 章，对照 [01 注释](拆解注释/01-帧头帧类型与帧序列化注释.md)：帧头固定 9 字节，长度字段 24 位、上限 16,777,215，`NGHTTP2_MAX_PAYLOADLEN` 为 16,384，`NGHTTP2_MAX_HEADERSLEN` 为 65,536，`NGHTTP2_MAX_PADLEN` 为 256；帧类型编号 DATA 0、HEADERS 0x01、PRIORITY 0x02、RST_STREAM 0x03、SETTINGS 0x04、PUSH_PROMISE 0x05、PING 0x06、GOAWAY 0x07、WINDOW_UPDATE 0x08、CONTINUATION 0x09、ALTSVC 0x0A、ORIGIN 0x0C、PRIORITY_UPDATE 0x10；`session_mem_recv` 的 `READ_HEAD` 分支先按本地 `max_frame_size` 截断超长帧并以 `too large frame size` 终止，再按类型处理通用标志位并转入 `READ_NBYTE`/`READ_HEADER_BLOCK` 等子状态；`nghttp2_frame_pack_*` 按帧类型打包载荷，`nghttp2_frame_add_pad`/`frame_set_pad` 通过左移 9 字节帧头置入填充并把长度增加 `padlen`，`nghttp2_nv_array_copy` 深拷贝名称/值，`nghttp2_iv_check` 校验 SETTINGS 取值并放行未知 SETTINGS ID。
3. 读第 5～6 章，对照 [02 注释](拆解注释/02-HPACK编码与动态表注释.md) 与 [03 注释](拆解注释/03-HPACK解码整数与Huffman注释.md)：默认动态表 4,096 字节、表项按名称长度加值长度加 32 计费、编码器状态含 128 桶哈希映射与环形缓冲，表尺寸更新取对端声明与本地编码上限的较小值；`deflate_nv` 对 `Authorization`、值长度小于 20 的 `Cookie` 与显式 `NO_INDEX` 字段采用绝不索引，对 `:path`、`age`、`content-length`、`etag`、`if-modified-since`、`if-none-match`、`location`、`set-cookie` 及超过动态表上限四分之三的大表项采用不索引；`decode_length` 对 `shift >= 32`、`UINT32_MAX >> shift < add` 与累加溢出三类情形返回 -1，`hd_inflate_read_len` 将其映射为 `NGHTTP2_ERR_HEADER_COMP`；块首操作码 `0x20` 仅在 `EXPECT_TABLE_SIZE`/`INFLATE_START` 允许，`READ_TABLE_SIZE` 上限取 `min(min_hd_table_bufsize_max, settings_hd_table_bufsize_max)`；Huffman 解码半字节两步查表，节点 256 为失败吸收态，`final` 非零且缺 `ACCEPTED` 即压缩错误，`ctx.bad` 置位后后续调用直接失败；`mkhufftbl.py` 与 `mkstatichdtbl.py` 只读不执行。
4. 读第 7～8 章，对照 [04 注释](拆解注释/04-会话状态机流控与错误处理注释.md)：内部流状态有 INITIAL/OPENING/OPENED/CLOSING/RESERVED/IDLE 六个，关闭标志 `SHUT_RD` 0x01 与 `SHUT_WR` 0x02，`nghttp2_stream_get_state` 将内部状态与关闭标志归并为对外协议状态；接收窗口在 `recv_window_size >= local_window_size / 2` 且两者为正时触发自动 `WINDOW_UPDATE` 并清零已接收计数，`NO_AUTO_WINDOW_UPDATE` 可关闭；`WINDOW_UPDATE` 增量为 0 报 `PROTOCOL_ERROR`、溢出报 `FLOW_CONTROL_ERROR`，流级更新拒绝 idle 与保留远端流；入站状态机 19 个状态从 `READ_CLIENT_MAGIC` 到 `IGN_ALL`，首个帧必须为非 ACK SETTINGS，CONTINUATION 必须同流且累计数不超过 `max_continuations` 默认 8，SETTINGS 条目数超过 `max_settings` 默认 32 以 `ENHANCE_YOUR_CALM` 终止，自动 ACK 积压达到 `max_outbound_ack` 默认 1,000 时非 ACK SETTINGS 与自动 ACK 返回 `NGHTTP2_ERR_FLOODED`，glitch 与流重置限速分别默认 burst 10,000/rate 330 与 burst 1,000/rate 33。
5. 读第 9～10 章，对照 [05 注释](拆解注释/05-库入口测试与CLI边界注释.md)：`nghttp2_option` 19 个选项位覆盖 `NO_AUTO_WINDOW_UPDATE`、`NO_RECV_CLIENT_MAGIC`、`NO_HTTP_MESSAGING`、`MAX_SETTINGS`、`MAX_CONTINUATIONS`、`MAX_OUTBOUND_ACK`、`MAX_OUTBOUND_QUEUE_SIZE`、`STREAM_RESET_RATE_LIMIT` 等阈值与开关；`nghttp2_session_mem_recv2` 在 `PAUSE` 时返回消耗字节数，负返回码 `NGHTTP2_ERR_NOMEM`、`NGHTTP2_ERR_CALLBACK_FAILURE`、`NGHTTP2_ERR_BAD_CLIENT_MAGIC`、`NGHTTP2_ERR_FLOODED` 由调用方处理；`nghttp2_submit_settings` 忽略调用方 flags 并固定以 `NGHTTP2_FLAG_NONE` 入队；HTTP 校验对伪头严格、对普通头宽容，`nghttp2_check_nonempty_header_name` 返回 0/1/2 区分非法字符、合法与含大写，含大写或伪头顺序错误返回 `NGHTTP2_ERR_HTTP_HEADER` 最终映射为 `PROTOCOL_ERROR`，普通头非法名 0 只在字段级忽略。
6. 读第 11～13 章，继续对照 [05 注释](拆解注释/05-库入口测试与CLI边界注释.md)：`deflatehd` 用固定 64 KiB 栈缓冲调用 `nghttp2_hd_deflate_hd2` 且未调用 `nghttp2_hd_deflate_bound`，写入失败直接打印错误并 `exit(EXIT_FAILURE)`，`inflatehd` 对 `wire` 与 `header_table_size` 校验返回 -1 而奇数长度十六进制与解码错误直接退出；`h2load` 与示例 `HttpServer.cc` 的初始 SETTINGS 与选项组合可按源码核对；测试文本统计为 `nghttp2_frame_test.c` 818 行/14 个测试函数、`nghttp2_hd_test.c` 1,706 行/22 个、`nghttp2_session_test.c` 14,924 行/140 个、`nghttp2_buf_test.c` 362 行/9 个、`nghttp2_helper_test.c` 257 行/6 个、`nghttp2_http_test.c` 147 行/1 个、`nghttp2_stream_test.c` 29 行/0 个；`huff_decode` 第三组调用在固定提交中写作 `e, 2, 6`，本专题照录原文与断言而不推断上游意图；`doc/sources/tutorial-hpack.rst`、`README.rst`、`SECURITY.md` 与各手册源提供规范与用法互证。
7. 读第 14～15 章：第 14 章把 API 返回码、线上 GOAWAY/RST_STREAM 错误帧与原因文本、回调调用顺序、CLI 进程边界四类可观测面映射到检测映射的 C1～C9；第 15 章列出未归档 538 路径、工具链与第三方依赖、15 行含大写四字母待办标记词的源码行（未进入任何节选）、`huff_decode` 参数差异、`nghttp2_stream_test.c` 无测试函数以及 CLI 错误路径不一致等静态缺口。
8. 读 [检测映射.md](检测映射.md)。先看“源码可见/静态依据/未执行”的标注，再用 C1～C9 行为链核对观测点覆盖；第 6 节的查询与验证方向、第 7 节的隔离验证设计均明确“未执行，不是可部署规则”，不是可部署的 Sigma/YARA/Suricata 规则。需要核对原文或追溯缺口时，从 [上游原文/README.md](上游原文/README.md) 进入，按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验；仅登记未复制的内容与已知缺口见[来源说明](../../../参考资料/来源说明/红队与对抗/nghttp2帧解析与HPACK边界.md)。[拆解注释/README.md](拆解注释/README.md) 提供五篇注释的覆盖行号对照与复验方法。

## 证据状态

- 静态来源：GitHub 仓库 `nghttp2/nghttp2` 标签 `v1.72.0`（annotated tag，标签对象 `bac4e8cc826f50572c0df6009fac37beb5ed732f`，解引用提交 `f3ba7e87e1c7fa901030199c88bb519ce8f56151`，提交日期 2026-12-21）的 90 个选定文件（根目录与许可 6 个；公共头文件与构建元数据 8 个；核心库源码 38 个；测试与模糊测试 12 个；命令行与服务端边界 12 个；文档 9 个；示例与生成脚本 5 个），共 2,342,551 字节、73,955 行，单文件最大 `tests/nghttp2_session_test.c`（500,584 字节、14,924 行），全部小于 5 MB、无 CR 且以 LF 结尾；逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（清单自身 90 行、9,235 字节，SHA-256 为 `c86b28eb59e9b571a36b49bcab0b68c8fd0cd3c54ae2866ec3bb023350f0ae17`，逐项复算 90 项一致）。行号均相对 `上游原文/nghttp2-v1.72.0/` 中的固定提交文件。
- 源码分析：机制主文（15 个二级章节，13,904 个汉字，不含代码块）、五篇逐段注释（共 117 处上游原文精确节选，去重覆盖 28 个文件，代码字符未改动）与检测映射中的调用链、字段、默认值、分支与差异均来自上述文件；所有帧解析、HPACK 编解码、动态表、Huffman 状态机、流控、会话状态机、HTTP 语义与 CLI 行为属于静态推演，**未执行验证**。
- 本机实测：无。未安装或运行 nghttp2 及其依赖（CMake、autotools、编译器、munit、Python 生成脚本、TLS 库等），未执行任何帧编码解码、HPACK 编解码、流控、状态机、测试、命令行工具、服务端、模糊测试或隔离命令，未访问任何外部服务（仅从 GitHub 浅克隆固定标签并读取 Git 对象）。
- 已知缺口：未选的 538 个路径（534 个 blob 加 4 个 gitlink，含 `fuzz/corpus/` 下 136 个因含 CR 或不以换行结尾未归档的语料、`lib/Makefile.msvc` 与 `lib/version.rc.in` 两个含 CR 文件、3 个 0 字节 blob、`src/` 下 194 个未选文件等）与第三方依赖/子模块源码（`tests/munit`、`third-party/mruby`、`third-party/neverbleed`、`third-party/urlparse`）未归档或未逐文件核对；`third-party/llhttp/LICENSE` 与 `doc/_exts/rubydomain/LICENSE.rubydomain` 未归档；归档中 15 行含大写四字母待办标记词的源码行未进入任何节选；`tests/nghttp2_hd_test.c` 的 `huff_decode` 第三组调用写作 `e, 2, 6`，`tests/nghttp2_stream_test.c` 仅 29 行且没有测试函数，`inflatehd`/`deflatehd` 错误路径存在返回 -1 与立即退出两条不一致分支；上述结论均为源码静态观察，未复现运行后果。详见[机制与源码拆解.md](机制与源码拆解.md) 第 15 章、[检测映射.md](检测映射.md) 第 7 节与[来源说明](../../../参考资料/来源说明/红队与对抗/nghttp2帧解析与HPACK边界.md)。

## 来源与许可摘要

- 上游：<https://github.com/nghttp2/nghttp2>，标签 `v1.72.0` 为 annotated tag（`git cat-file -t v1.72.0` 返回 `tag`），标签对象 `bac4e8cc826f50572c0df6009fac37beb5ed732f`，tagger `Tatsuhiro Tsujikawa <tatsuhiro.t@gmail.com>`，tagger 时间 2026-12-21 21:13:40 +09:00，标签消息 `nghttp2 v1.72.0` 并附 PGP 签名；解引用提交 `f3ba7e87e1c7fa901030199c88bb519ce8f56151`，提交树 `e5d565c28b13ef41f009004a04a5697f5bebe9b1`，父提交 `d7333a7bbd87121d2dffe1c7e3b38c07489af96c`，提交作者与提交者均为 `Tatsuhiro Tsujikawa <tatsuhiro.t@gmail.com>`，提交时间 2026-12-21 21:09:05 +09:00，提交消息 `Update manual pages`，取得日期 2026-12-22。**该固定提交的根目录没有名为 `LICENSE` 的文件**，根许可文件为 `COPYING`（1,156 字节、23 行，MIT 许可正文），已随 90 文件归档保留；`README.rst`、`SECURITY.md`、`AUTHORS`、`CMakeLists.txt` 与 `configure.ac`（L28 版本 1.72.0）一并归档。上游树中另有 `third-party/llhttp/LICENSE` 与 `doc/_exts/rubydomain/LICENSE.rubydomain`，本专题未归档。所选文件保持原样，未改动任何字符。
- 归档：`上游原文/nghttp2-v1.72.0/` 共 90 个文件、2,342,551 字节、73,955 行，单文件最大 `tests/nghttp2_session_test.c`（500,584 字节、14,924 行），全部小于 5 MB。全部通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，未复制工作区副本，未检出 Git 历史；全部为 LF 换行、无 CR 且以 LF 结尾。
- 仅登记未复制：538 个未选路径（534 个 blob 加 4 个 gitlink）、构建与测试工具链（CMake、autotools、编译器、munit、Python 解释器等）、第三方依赖与子模块（`third-party/llhttp`、`third-party/mruby`、`third-party/neverbleed`、`third-party/urlparse`、TLS 库等）、检测规则/查询语言与真实 HTTP/2 流量；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/nghttp2帧解析与HPACK边界.md)。
- 本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、上游原文 README、来源说明）按项目约定采用 MIT；上游原文保持原样，未改动，其 MIT 条款与自写文档许可分别适用。
- 更完整的选定/排除范围、校验记录与引用入口见[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与[来源说明](../../../参考资料/来源说明/红队与对抗/nghttp2帧解析与HPACK边界.md)。

## 相邻目录

- 上级导航：[HTTP协议](../README.md)、[Web安全](../../README.md)
- 相邻专题：[PyYAML 解析与标签构造边界](../../编码与解析/PyYAML解析与标签构造边界/README.md)（语言解析库边界的对照，可与本专题帧与 HPACK 解析边界并读）
- 相邻专题：[Nginx 请求解析与访问控制](../../代理与请求解析/Nginx请求解析与访问控制/README.md)（HTTP 请求解析与访问控制边界，可与本专题 HTTP 头字段校验与 CLI 边界对照）

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
