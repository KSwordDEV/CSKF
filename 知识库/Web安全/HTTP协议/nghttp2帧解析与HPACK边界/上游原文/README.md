# 上游原文说明：nghttp2 1.72.0

本目录是专题 [nghttp2 帧解析与 HPACK 边界](../README.md) 的上游原文归档。内容为 GitHub 仓库 `nghttp2/nghttp2` 标签 `v1.72.0`（annotated tag 对象 `bac4e8cc826f50572c0df6009fac37beb5ed732f`，解引用提交 `f3ba7e87e1c7fa901030199c88bb519ce8f56151`）的 90 个选定文件，按仓库相对路径原样保存在 `nghttp2-v1.72.0/` 下，逐字节取自固定提交的 Git blob，未改动任何字符。取得日期 2026-12-22。本目录与本说明仅用于静态阅读与哈希核对，未安装、未编译、未运行 nghttp2、其依赖或工具链，未执行任何测试、命令行工具或服务端，未实测。

## 固定版本与许可

- 上游：<https://github.com/nghttp2/nghttp2>，标签 `v1.72.0`，类型为 annotated tag（`git cat-file -t v1.72.0` 返回 `tag`），标签对象 `bac4e8cc826f50572c0df6009fac37beb5ed732f`，tagger `Tatsuhiro Tsujikawa <tatsuhiro.t@gmail.com>`，tagger 时间 `1797855220 +0900`（2026-12-21 21:13:40 +09:00），标签消息为 `nghttp2 v1.72.0` 并附 PGP 签名；解引用提交 `f3ba7e87e1c7fa901030199c88bb519ce8f56151`（`git rev-parse "v1.72.0^{}"` 与取得克隆的 `HEAD` 均为该提交），提交树 `e5d565c28b13ef41f009004a04a5697f5bebe9b1`，父提交 `d7333a7bbd87121d2dffe1c7e3b38c07489af96c`，作者与提交者均为 `Tatsuhiro Tsujikawa <tatsuhiro.t@gmail.com>`，时间 2026-12-21 21:09:05 +09:00，提交消息 `Update manual pages`。
- 版本号：`configure.ac` L28 为 `AC_INIT([nghttp2], [1.72.0], [t-tujikawa@users.sourceforge.net])`；`lib/includes/nghttp2/nghttp2ver.h.in` 提供编译期版本宏模板。
- 根目录许可：**上游该提交根目录没有名为 `LICENSE` 的文件**；根许可文件为 `COPYING`（1,156 字节、23 行，MIT 许可），已随归档保留。归档同时保留 `AUTHORS`、`README.rst`、`SECURITY.md`、`CMakeLists.txt`、`configure.ac`，用于核对项目定位、安全报告流程、构建依赖与版本约束。上游树中另有 `third-party/llhttp/LICENSE` 与 `doc/_exts/rubydomain/LICENSE.rubydomain`，本次未归档。
- 上游代码、文档、示例、测试与元数据保持原样；本专题补写的机制主文、五篇逐段注释、拆解注释索引、检测映射、本 README 与来源说明另页保存，不改动上游文件。上游 MIT 条款与本库自写 Markdown 的约定分别适用，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/nghttp2帧解析与HPACK边界.md)。

## 选取与排除

- 选取原则：围绕“帧头与帧类型解析 → 帧载荷序列化与填充 → HPACK 编码、动态表与前缀整数 → HPACK 解码与 Huffman 状态机 → 流状态、窗口调整与流控 → 会话入站状态机与错误映射 → 公共 API、选项与提交接口 → HTTP 语义与头字段校验 → CLI/h2load/示例服务端配置 → 帧/HPACK/会话测试与模糊测试文本 → 文档与构建元数据”这条主线，选取直接参与这些机制的原始源码、测试、示例、文档与许可，共 90 个文件（专题归档规模上限），全部小于 5 MB、无 CR 字节且以 LF 结尾。
- 已选并归档（90 个）：
  - 根目录与许可（6 个，许可、作者、项目说明、安全策略与构建入口）：`AUTHORS`、`CMakeLists.txt`、`COPYING`、`README.rst`、`SECURITY.md`、`configure.ac`；
  - 公共头文件与构建元数据（8 个，公共 API 头文件、版本模板与 lib/tests 构建描述）：`lib/CMakeLists.txt`、`lib/Makefile.am`、`lib/config.cmake.in`、`lib/includes/nghttp2/nghttp2.h`、`lib/includes/nghttp2/nghttp2ver.h.in`、`lib/libnghttp2.pc.in`、`tests/CMakeLists.txt`、`tests/Makefile.am`；
  - 核心库源码（38 个，帧、HPACK、Huffman、会话、流、缓冲、映射、提交、选项与 HTTP 校验）：`lib/nghttp2_buf.c`、`lib/nghttp2_buf.h`、`lib/nghttp2_callbacks.c`、`lib/nghttp2_callbacks.h`、`lib/nghttp2_frame.c`、`lib/nghttp2_frame.h`、`lib/nghttp2_hd.c`、`lib/nghttp2_hd.h`、`lib/nghttp2_hd_huffman.c`、`lib/nghttp2_hd_huffman.h`、`lib/nghttp2_hd_huffman_data.c`、`lib/nghttp2_helper.c`、`lib/nghttp2_helper.h`、`lib/nghttp2_http.c`、`lib/nghttp2_http.h`、`lib/nghttp2_map.c`、`lib/nghttp2_map.h`、`lib/nghttp2_mem.c`、`lib/nghttp2_mem.h`、`lib/nghttp2_net.h`、`lib/nghttp2_option.c`、`lib/nghttp2_option.h`、`lib/nghttp2_outbound_item.c`、`lib/nghttp2_outbound_item.h`、`lib/nghttp2_pq.c`、`lib/nghttp2_pq.h`、`lib/nghttp2_priority_spec.c`、`lib/nghttp2_priority_spec.h`、`lib/nghttp2_queue.c`、`lib/nghttp2_queue.h`、`lib/nghttp2_rcbuf.c`、`lib/nghttp2_rcbuf.h`、`lib/nghttp2_session.c`、`lib/nghttp2_session.h`、`lib/nghttp2_stream.c`、`lib/nghttp2_stream.h`、`lib/nghttp2_submit.c`、`lib/nghttp2_submit.h`；
  - 测试与模糊测试（12 个，帧/HPACK/会话/流/缓冲/辅助/HTTP 测试与 fuzz 入口）：`fuzz/fuzz_frames.cc`、`fuzz/fuzz_target.cc`、`tests/main.c`、`tests/nghttp2_buf_test.c`、`tests/nghttp2_frame_test.c`、`tests/nghttp2_hd_test.c`、`tests/nghttp2_helper_test.c`、`tests/nghttp2_http_test.c`、`tests/nghttp2_session_test.c`、`tests/nghttp2_stream_test.c`、`tests/nghttp2_test_helper.c`、`tests/nghttp2_test_helper.h`；
  - 命令行与服务端边界（12 个，nghttp/nghttpd 工具、压缩调试工具、h2load、nghttpx 会话与示例 HttpServer）：`src/HttpServer.cc`、`src/comp_helper.c`、`src/comp_helper.h`、`src/deflatehd.cc`、`src/h2load_http2_session.cc`、`src/http2.cc`、`src/http2.h`、`src/inflatehd.cc`、`src/nghttp.cc`、`src/nghttp.h`、`src/nghttpd.cc`、`src/shrpx_http2_session.cc`；
  - 文档（9 个，程序员指南、HPACK/客户端/服务端教程与手册源）：`doc/h2load.1.rst`、`doc/nghttp.1.rst`、`doc/nghttp2.h.rst.in`、`doc/nghttpd.1.rst`、`doc/nghttpx.1.rst`、`doc/programmers-guide.rst`、`doc/sources/tutorial-client.rst`、`doc/sources/tutorial-hpack.rst`、`doc/sources/tutorial-server.rst`；
  - 示例与生成脚本（5 个，examples 示例、fuzz 说明、Huffman 表与静态表生成脚本）：`examples/client.c`、`examples/deflate.c`、`fuzz/README.rst`、`mkhufftbl.py`、`mkstatichdtbl.py`；
- 未选、仅登记未复制（共 538 个树路径，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/nghttp2帧解析与HPACK边界.md)）：固定提交的递归树共 628 个路径，其中 624 个为带内容的 blob、4 个为 gitlink（`tests/munit`、`third-party/mruby`、`third-party/neverbleed`、`third-party/urlparse`）。归档 90 个 blob 后，未选为 534 个 blob 加 4 个 gitlink，合计 538 个路径；按顶层分布，`src` 206 选 12、`tests` 42 选 12、`doc` 48 选 9、`fuzz` 140 选 3、`lib` 63 选 44、根目录 40 选 8、`examples` 7 选 2、`third-party` 13 选 0，其余顶层目录（`.github` 7、`.oss-scanner` 2、`bpf` 3、`cmake` 20、`contrib` 9、`docker` 2、`fedora` 1、`integration-tests` 18、`m4` 3）均未选。
- 未选范围中特别包括：`fuzz/corpus/` 下全部 136 个模糊测试语料（均为二进制或短输入，含 CR 字节或不以换行结尾，不满足归档文本约束）；`lib/Makefile.msvc`（254 个 CR 字节）与 `lib/version.rc.in`（1,123 字节、40 个 CR 字节），二者因含 CR 未归档，原计划的版本资源模板位置改选 `lib/libnghttp2.pc.in`（1,378 字节、33 行）；3 个 0 字节 blob（`ChangeLog`、`NEWS`、`doc/_exts/rubydomain/__init__.py`）；`third-party/` 下 13 个 blob 与 3 个 gitlink；`.github` 工作流、`docker`、`integration-tests`、`cmake` 与 `m4` 构建辅助脚本、`contrib` 与 `bpf` 附属材料未复制、未下载、未执行，其内部细节未核对。
- 特别说明：所有归档文件均通过 `git -C <克隆目录> cat-file blob HEAD:<路径>` 从固定提交对象库直接读取，而不是复制工作区文件，以避免宿主换行设置将 LF 转成 CRLF 造成字节差异；归档后逐文件计算 SHA-256 并复算核对一致；90 个文件全部为 LF 换行、无 CR 且以 LF 结尾。

## 分组体量

共 7 个分组、90 个文件、2,342,551 字节、73,955 行；单文件最大为 `tests/nghttp2_session_test.c`（500,584 字节，14,924 行），全部文件均小于 5 MB。

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录与许可 | 6 | 119,346 | 3,581 |
| 公共头文件与构建元数据 | 8 | 259,444 | 7,381 |
| 核心库源码 | 38 | 763,465 | 25,848 |
| 测试与模糊测试 | 12 | 629,772 | 18,994 |
| 命令行与服务端边界 | 12 | 339,352 | 11,733 |
| 文档 | 9 | 181,052 | 4,977 |
| 示例与生成脚本 | 5 | 50,120 | 1,441 |
| 合计 | 90 | 2,342,551 | 73,955 |

## 校验文件说明

- 本目录的 `SHA256SUMS.txt` 共 90 行，每行格式为 `<64 位小写十六进制 hash><两个空格>nghttp2-v1.72.0/<相对路径>`，按路径码点排序；它列出 `nghttp2-v1.72.0/` 下全部 90 个归档文件的 SHA-256，不包含本 README 与校验文件自身。
- `SHA256SUMS.txt` 自身为 UTF-8 无 BOM、LF 换行，共 9,235 字节，其 SHA-256 为 `c86b28eb59e9b571a36b49bcab0b68c8fd0cd3c54ae2866ec3bb023350f0ae17`（校验清单自身时请单独复算，不要把该值写入清单本身）；首行为 `nghttp2-v1.72.0/AUTHORS`，末行为 `nghttp2-v1.72.0/tests/nghttp2_test_helper.h`。
- 复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（清单路径相对 `上游原文/` 解析），或用 Python 读取每一行并对其余列路径计算 `hashlib.sha256` 比对；应得到 90 个文件全部一致、无缺失与多余。本专题构建后已逐项复算，90 项全部一致（清单自身哈希另见上）。本复验只涉及文本比对与哈希计算，不需要也不应安装或运行 nghttp2。
- 本专题共有 11 个自写 Markdown 文件，另有该清单文件；构建与自检脚本位于仓库外工作目录（`sub_nghttp2/` 与工作区临时脚本），不在知识库正文中建立链接。

## 完整文件清单

以下按分组列出全部归档文件，路径相对 `上游原文/`（即 `nghttp2-v1.72.0/<路径>`），字节与行数按归档文件实际内容统计（行数按 Python `splitlines()` 切分计数）：

### 根目录与许可（6 个）

- `nghttp2-v1.72.0/AUTHORS` — 2,891 字节 / 182 行
- `nghttp2-v1.72.0/CMakeLists.txt` — 19,979 字节 / 560 行
- `nghttp2-v1.72.0/COPYING` — 1,156 字节 / 23 行
- `nghttp2-v1.72.0/README.rst` — 49,400 字节 / 1,453 行
- `nghttp2-v1.72.0/SECURITY.md` — 1,452 字节 / 31 行
- `nghttp2-v1.72.0/configure.ac` — 44,468 字节 / 1,332 行

### 公共头文件与构建元数据（8 个）

- `nghttp2-v1.72.0/lib/CMakeLists.txt` — 3,921 字节 / 131 行
- `nghttp2-v1.72.0/lib/Makefile.am` — 2,685 字节 / 81 行
- `nghttp2-v1.72.0/lib/config.cmake.in` — 108 字节 / 3 行
- `nghttp2-v1.72.0/lib/includes/nghttp2/nghttp2.h` — 245,585 字节 / 6,945 行
- `nghttp2-v1.72.0/lib/includes/nghttp2/nghttp2ver.h.in` — 1,629 字节 / 42 行
- `nghttp2-v1.72.0/lib/libnghttp2.pc.in` — 1,378 字节 / 33 行
- `nghttp2-v1.72.0/tests/CMakeLists.txt` — 1,182 字节 / 52 行
- `nghttp2-v1.72.0/tests/Makefile.am` — 2,956 字节 / 94 行

### 核心库源码（38 个）

- `nghttp2-v1.72.0/lib/nghttp2_buf.c` — 11,612 字节 / 535 行
- `nghttp2-v1.72.0/lib/nghttp2_buf.h` — 13,929 字节 / 412 行
- `nghttp2-v1.72.0/lib/nghttp2_callbacks.c` — 7,642 字节 / 208 行
- `nghttp2-v1.72.0/lib/nghttp2_callbacks.h` — 5,959 字节 / 157 行
- `nghttp2-v1.72.0/lib/nghttp2_frame.c` — 34,697 字节 / 1,241 行
- `nghttp2-v1.72.0/lib/nghttp2_frame.h` — 23,926 字节 / 636 行
- `nghttp2-v1.72.0/lib/nghttp2_hd.c` — 67,033 字节 / 2,438 行
- `nghttp2-v1.72.0/lib/nghttp2_hd.h` — 16,180 字节 / 472 行
- `nghttp2-v1.72.0/lib/nghttp2_hd_huffman.c` — 4,089 字节 / 147 行
- `nghttp2-v1.72.0/lib/nghttp2_hd_huffman.h` — 2,807 字节 / 80 行
- `nghttp2-v1.72.0/lib/nghttp2_hd_huffman_data.c` — 110,331 字节 / 4,980 行
- `nghttp2-v1.72.0/lib/nghttp2_helper.c` — 26,053 字节 / 616 行
- `nghttp2-v1.72.0/lib/nghttp2_helper.h` — 6,082 字节 / 171 行
- `nghttp2-v1.72.0/lib/nghttp2_http.c` — 22,797 字节 / 696 行
- `nghttp2-v1.72.0/lib/nghttp2_http.h` — 3,778 字节 / 100 行
- `nghttp2-v1.72.0/lib/nghttp2_map.c` — 8,644 字节 / 338 行
- `nghttp2-v1.72.0/lib/nghttp2_map.h` — 4,236 字节 / 128 行
- `nghttp2-v1.72.0/lib/nghttp2_mem.c` — 2,456 字节 / 78 行
- `nghttp2-v1.72.0/lib/nghttp2_mem.h` — 1,850 字节 / 45 行
- `nghttp2-v1.72.0/lib/nghttp2_net.h` — 1,944 字节 / 53 行
- `nghttp2-v1.72.0/lib/nghttp2_option.c` — 6,314 字节 / 170 行
- `nghttp2-v1.72.0/lib/nghttp2_option.h` — 5,300 字节 / 167 行
- `nghttp2-v1.72.0/lib/nghttp2_outbound_item.c` — 4,934 字节 / 186 行
- `nghttp2-v1.72.0/lib/nghttp2_outbound_item.h` — 7,015 字节 / 204 行
- `nghttp2-v1.72.0/lib/nghttp2_pq.c` — 3,895 字节 / 167 行
- `nghttp2-v1.72.0/lib/nghttp2_pq.h` — 4,232 字节 / 135 行
- `nghttp2-v1.72.0/lib/nghttp2_priority_spec.c` — 2,141 字节 / 54 行
- `nghttp2-v1.72.0/lib/nghttp2_priority_spec.h` — 1,720 字节 / 42 行
- `nghttp2-v1.72.0/lib/nghttp2_queue.c` — 2,465 字节 / 84 行
- `nghttp2-v1.72.0/lib/nghttp2_queue.h` — 1,880 字节 / 51 行
- `nghttp2-v1.72.0/lib/nghttp2_rcbuf.c` — 2,768 字节 / 104 行
- `nghttp2-v1.72.0/lib/nghttp2_rcbuf.h` — 2,770 字节 / 82 行
- `nghttp2-v1.72.0/lib/nghttp2_session.c` — 262,216 字节 / 8,518 行
- `nghttp2-v1.72.0/lib/nghttp2_session.h` — 33,649 字节 / 905 行
- `nghttp2-v1.72.0/lib/nghttp2_stream.c` — 6,733 字节 / 212 行
- `nghttp2-v1.72.0/lib/nghttp2_stream.h` — 11,663 字节 / 293 行
- `nghttp2-v1.72.0/lib/nghttp2_submit.c` — 26,134 字节 / 903 行
- `nghttp2-v1.72.0/lib/nghttp2_submit.h` — 1,591 字节 / 40 行

### 测试与模糊测试（12 个）

- `nghttp2-v1.72.0/fuzz/fuzz_frames.cc` — 4,335 字节 / 160 行
- `nghttp2-v1.72.0/fuzz/fuzz_target.cc` — 2,392 字节 / 79 行
- `nghttp2-v1.72.0/tests/main.c` — 2,197 字节 / 63 行
- `nghttp2-v1.72.0/tests/nghttp2_buf_test.c` — 9,470 字节 / 362 行
- `nghttp2-v1.72.0/tests/nghttp2_frame_test.c` — 25,589 字节 / 818 行
- `nghttp2-v1.72.0/tests/nghttp2_hd_test.c` — 53,650 字节 / 1,706 行
- `nghttp2-v1.72.0/tests/nghttp2_helper_test.c` — 9,602 字节 / 257 行
- `nghttp2-v1.72.0/tests/nghttp2_http_test.c` — 5,199 字节 / 147 行
- `nghttp2-v1.72.0/tests/nghttp2_session_test.c` — 500,584 字节 / 14,924 行
- `nghttp2-v1.72.0/tests/nghttp2_stream_test.c` — 1,242 字节 / 29 行
- `nghttp2-v1.72.0/tests/nghttp2_test_helper.c` — 10,406 字节 / 331 行
- `nghttp2-v1.72.0/tests/nghttp2_test_helper.h` — 5,106 字节 / 118 行

### 命令行与服务端边界（12 个）

- `nghttp2-v1.72.0/src/HttpServer.cc` — 64,733 字节 / 2,278 行
- `nghttp2-v1.72.0/src/comp_helper.c` — 4,632 字节 / 133 行
- `nghttp2-v1.72.0/src/comp_helper.h` — 1,897 字节 / 57 行
- `nghttp2-v1.72.0/src/deflatehd.cc` — 12,707 字节 / 459 行
- `nghttp2-v1.72.0/src/h2load_http2_session.cc` — 9,478 字节 / 318 行
- `nghttp2-v1.72.0/src/http2.cc` — 39,251 字节 / 1,645 行
- `nghttp2-v1.72.0/src/http2.h` — 17,557 字节 / 464 行
- `nghttp2-v1.72.0/src/inflatehd.cc` — 8,216 字节 / 302 行
- `nghttp2-v1.72.0/src/nghttp.cc` — 89,904 字节 / 3,024 行
- `nghttp2-v1.72.0/src/nghttp.h` — 10,103 字节 / 321 行
- `nghttp2-v1.72.0/src/nghttpd.cc` — 16,072 字节 / 508 行
- `nghttp2-v1.72.0/src/shrpx_http2_session.cc` — 64,802 字节 / 2,224 行

### 文档（9 个）

- `nghttp2-v1.72.0/doc/h2load.1.rst` — 14,555 字节 / 451 行
- `nghttp2-v1.72.0/doc/nghttp.1.rst` — 5,778 字节 / 216 行
- `nghttp2-v1.72.0/doc/nghttp2.h.rst.in` — 85 字节 / 4 行
- `nghttp2-v1.72.0/doc/nghttpd.1.rst` — 4,485 字节 / 188 行
- `nghttp2-v1.72.0/doc/nghttpx.1.rst` — 88,485 字节 / 2,442 行
- `nghttp2-v1.72.0/doc/programmers-guide.rst` — 20,358 字节 / 507 行
- `nghttp2-v1.72.0/doc/sources/tutorial-client.rst` — 19,034 字节 / 465 行
- `nghttp2-v1.72.0/doc/sources/tutorial-hpack.rst` — 5,688 字节 / 126 行
- `nghttp2-v1.72.0/doc/sources/tutorial-server.rst` — 22,584 字节 / 578 行

### 示例与生成脚本（5 个）

- `nghttp2-v1.72.0/examples/client.c` — 20,121 字节 / 709 行
- `nghttp2-v1.72.0/examples/deflate.c` — 6,058 字节 / 208 行
- `nghttp2-v1.72.0/fuzz/README.rst` — 1,136 字节 / 33 行
- `nghttp2-v1.72.0/mkhufftbl.py` — 21,896 字节 / 455 行
- `nghttp2-v1.72.0/mkstatichdtbl.py` — 909 字节 / 36 行

<!-- kb-navigation:start -->

- [nghttp2-v1.72.0/](nghttp2-v1.72.0/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
