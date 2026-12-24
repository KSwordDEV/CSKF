# 上游原文说明：Nginx 1.30.9

本目录是专题 [Nginx 请求解析与访问控制](../README.md) 的上游原文归档。内容为 GitHub 仓库 `nginx/nginx` 标签 `release-1.30.9`（标签对象 `2c6218d881659ebe84bcdcfe3cab197ae50a4381`，解引用提交 `21dca23bb2faa1addffc4ba9b8fa0ff0e41f0a25`，提交日期 2026-12-03）的 90 个选定文件，按仓库相对路径原样保存在 `nginx-1.30.9/` 下，逐字节取自固定提交的 Git blob，未改动任何字符。取得日期 2026-12-22。本目录与本说明仅用于静态阅读与哈希核对，未安装、未编译、未启动、未执行 Nginx，未运行任何测试或配置检查，未实测。

## 固定版本与许可

- 上游：<https://github.com/nginx/nginx>，发布者 Nginx 项目及贡献者，标签 `release-1.30.9`。附注标签对象为 `2c6218d881659ebe84bcdcfe3cab197ae50a4381`（类型 `tag`，标签者 Sergey Kandaurov，标签消息 `release-1.30.9 tag`），解引用得到提交 `21dca23bb2faa1addffc4ba9b8fa0ff0e41f0a25`。取得克隆的 `git rev-parse HEAD` 与 `git rev-parse "release-1.30.9^{}"` 均返回该提交。提交作者 Roman Arutyunyan（2026-12-02T22:13:18+04:00），提交者 Roman Arutyunyan（2026-12-03T19:17:00+04:00），提交主题 `nginx-1.30.9-RELEASE`，树对象 `196b98a102b6bca424c94e040e05b32c46eab7cb`。
- 根目录许可：2-clause BSD-like。归档随附 `nginx-1.30.9/LICENSE`（1,319 字节、24 行，包含 `Copyright (C) 2002-2021 Igor Sysoev`、`Copyright (C) 2011-2026 Nginx, Inc.`、两条款再分发条件与免责声明）；`README.md` 第 14 行将其称为 simplified 2-clause BSD-like license。所选源文件、配置、文档与变更记录未改动任何字符。
- 归档同时保留 `nginx-1.30.9/README.md`（项目定位、模块与运行说明）、`SECURITY.md`（漏洞报告、受信任配置、数据面/控制面、调试日志与 core 文件提示）、`docs/man/nginx.8`、默认错误页 `docs/html/50x.html` 与 `docs/html/index.html`，以及 `conf/nginx.conf`、`conf/fastcgi_params`、`conf/fastcgi.conf`、`conf/uwsgi_params`、`conf/scgi_params` 配置样例；`docs/xml/nginx/changes.xml` 含 1.30.9 及历史版本变更记录。
- 上游代码、配置、文档与变更记录保持原样；本专题补写的机制主文、五篇逐段注释、拆解注释索引、检测映射、本 README 与来源说明另页保存，不改动上游文件。上游 2-clause BSD-like 条款与本库自写 Markdown 的 MIT 约定分别适用，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/Nginx请求解析与访问控制.md)。

## 选取与排除

- 选取原则：围绕“HTTP 请求行/头/块体解析与缓冲上限 → URI 规范化与点段/百分号处理 → location 匹配、internal 与阶段链 → rewrite/return 与内部重定向 → allow/deny、auth_basic、auth_request 与 satisfy → 客户端身份、realip、X-Forwarded-For 与 PROXY protocol → proxy/upstream 转发与 X-Accel-Redirect → 错误页、header filter 与 server_tokens → 日志转义与字符串编码 → HTTP/2 与 HTTP/3 头部边界 → 1.30.x 变更与文档”这条主线，选取直接参与这些机制的 C 源文件、头文件、配置样例、文档与变更记录，共 90 个文件（固定提交 523 个路径中的 90 个），全部小于 5 MB。
- 已选并归档（90 个）：
  - 根文件与发布文档（7 个）：`LICENSE`、`README.md`、`SECURITY.md`、`docs/man/nginx.8`、`docs/html/50x.html`、`docs/html/index.html`、`docs/xml/nginx/changes.xml`；
  - 配置样例（5 个）：`conf/nginx.conf`、`conf/fastcgi_params`、`conf/fastcgi.conf`、`conf/uwsgi_params`、`conf/scgi_params`；
  - 核心基础（src/core）（18 个）：`src/core/nginx.h`、`src/core/ngx_config.h`、`src/core/ngx_string.c`、`src/core/ngx_string.h`、`src/core/ngx_log.c`、`src/core/ngx_log.h`、`src/core/ngx_buf.c`、`src/core/ngx_buf.h`、`src/core/ngx_parse.c`、`src/core/ngx_parse.h`、`src/core/ngx_inet.c`、`src/core/ngx_inet.h`、`src/core/ngx_connection.h`、`src/core/ngx_crypt.c`、`src/core/ngx_crypt.h`、`src/core/ngx_proxy_protocol.c`、`src/core/ngx_regex.c`、`src/core/ngx_regex.h`；
  - HTTP 核心（src/http）（23 个）：`src/http/ngx_http.c`、`src/http/ngx_http.h`、`src/http/ngx_http_config.h`、`src/http/ngx_http_core_module.c`、`src/http/ngx_http_core_module.h`、`src/http/ngx_http_parse.c`、`src/http/ngx_http_request.c`、`src/http/ngx_http_request.h`、`src/http/ngx_http_request_body.c`、`src/http/ngx_http_header_filter_module.c`、`src/http/ngx_http_special_response.c`、`src/http/ngx_http_upstream.c`、`src/http/ngx_http_upstream.h`、`src/http/ngx_http_upstream_round_robin.c`、`src/http/ngx_http_upstream_round_robin.h`、`src/http/ngx_http_variables.c`、`src/http/ngx_http_variables.h`、`src/http/ngx_http_script.c`、`src/http/ngx_http_script.h`、`src/http/ngx_http_write_filter_module.c`、`src/http/ngx_http_copy_filter_module.c`、`src/http/ngx_http_postpone_filter_module.c`、`src/http/ngx_http_huff_decode.c`；
  - HTTP 模块（src/http/modules）（25 个）：`src/http/modules/ngx_http_access_module.c`、`src/http/modules/ngx_http_auth_basic_module.c`、`src/http/modules/ngx_http_auth_request_module.c`、`src/http/modules/ngx_http_rewrite_module.c`、`src/http/modules/ngx_http_proxy_module.c`、`src/http/modules/ngx_http_proxy_module.h`、`src/http/modules/ngx_http_fastcgi_module.c`、`src/http/modules/ngx_http_uwsgi_module.c`、`src/http/modules/ngx_http_scgi_module.c`、`src/http/modules/ngx_http_grpc_module.c`、`src/http/modules/ngx_http_realip_module.c`、`src/http/modules/ngx_http_log_module.c`、`src/http/modules/ngx_http_static_module.c`、`src/http/modules/ngx_http_index_module.c`、`src/http/modules/ngx_http_try_files_module.c`、`src/http/modules/ngx_http_autoindex_module.c`、`src/http/modules/ngx_http_headers_filter_module.c`、`src/http/modules/ngx_http_chunked_filter_module.c`、`src/http/modules/ngx_http_referer_module.c`、`src/http/modules/ngx_http_secure_link_module.c`、`src/http/modules/ngx_http_map_module.c`、`src/http/modules/ngx_http_mirror_module.c`、`src/http/modules/ngx_http_geo_module.c`、`src/http/modules/ngx_http_limit_req_module.c`、`src/http/modules/ngx_http_upstream_keepalive_module.c`；
  - HTTP/2 与 HTTP/3（src/http/v2、v3）（12 个）：`src/http/v2/ngx_http_v2.c`、`src/http/v2/ngx_http_v2.h`、`src/http/v2/ngx_http_v2_module.c`、`src/http/v2/ngx_http_v2_table.c`、`src/http/v2/ngx_http_v2_filter_module.c`、`src/http/v3/ngx_http_v3.c`、`src/http/v3/ngx_http_v3.h`、`src/http/v3/ngx_http_v3_parse.h`、`src/http/v3/ngx_http_v3_parse.c`、`src/http/v3/ngx_http_v3_request.c`、`src/http/v3/ngx_http_v3_module.c`、`src/http/v3/ngx_http_v3_table.c`；
- 未选、仅登记未复制（共 433 个路径，按类别登记，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/Nginx请求解析与访问控制.md)）：
  - CI 工作流与模板（11 个）：`.github/` 下的工作流与 issue/PR 模板。
  - 根目录点文件与社区文档（4 个）：仓库根目录的 `.gitignore`、`CODE_OF_CONDUCT.md`、`CONTRIBUTING.md`、`SUPPORT.md`。
  - 构建脚本（65 个）：`auto/` 下的 configure、模块与平台检测脚本。
  - 未选配置与编码表（4 个）：`conf/` 下未选入的文件：`conf/koi-utf`、`conf/koi-win`、`conf/mime.types`、`conf/win-utf`。
  - 贡献与杂项文件（11 个）：`contrib/`、`misc/` 下的辅助脚本、图标与杂项。
  - 未选 docs 文件（6 个）：`docs/` 下未选入的 DTD、XSLT、旧变更记录与 html 资源。
  - 未选 core 文件（58 个）：`src/core/` 下未选入的配置解析、文件、时间、共享内存等文件。
  - 事件与 I/O 模块（62 个）：`src/event/` 下的连接、事件、定时器与 I/O 实现。
  - 未选 HTTP 模块（41 个）：`src/http/modules/` 下未选入的缓存、压缩、SSI、DAV、mp4 等模块。
  - 未选 HTTP 核心文件（3 个）：`src/http/` 下未选入的其他核心/协议文件。
  - 未选 HTTP/2 或 HTTP/3 文件（8 个）：`src/http/v2/`、`src/http/v3/` 下未选入的辅助文件。
  - 邮件代理（19 个）：`src/mail/` 下的邮件代理模块。
  - 源码树杂项（src/misc）（2 个）：`src/misc/` 下的 C++ 测试模块与 Google perftools 模块。
  - 平台适配（107 个）：`src/os/` 下 Unix 与 Win32 平台适配代码。
  - 四层代理（32 个）：`src/stream/` 下的 TCP/UDP 四层代理模块。
- 未选文件不复制、不下载、不执行；未归档模块的内部细节、平台代码、构建脚本、外围模块与 CI 流程未核对。
- 特别说明：所有归档文件均通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库直接读取，而不是复制工作区文件，以避免宿主换行设置将 LF 转成 CRLF 造成字节差异；归档后逐文件计算 SHA-256 并与源克隆对象比对一致；90 个文件全部为 LF 换行、无 CR，全部以 LF 结尾。

## 分组体量

共 6 个分组、90 个文件、3,462,072 字节、125,333 行；单文件最大为 `docs/xml/nginx/changes.xml`（905,685 字节，32,360 行），全部文件均小于 5 MB。

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根文件与发布文档 | 7 | 933,355 | 32,980 |
| 配置样例 | 5 | 6,014 | 200 |
| 核心基础（src/core） | 18 | 184,813 | 8,004 |
| HTTP 核心（src/http） | 23 | 1,035,325 | 37,181 |
| HTTP 模块（src/http/modules） | 25 | 938,486 | 33,663 |
| HTTP/2 与 HTTP/3（src/http/v2、v3） | 12 | 364,079 | 13,305 |
| 合计 | 90 | 3,462,072 | 125,333 |

## 校验文件说明

- 本目录的 `SHA256SUMS.txt` 共 90 行，每行格式为 `<64 位小写十六进制 hash><两个空格>nginx-1.30.9/<相对路径>`，按路径字典序排序；它列出 `nginx-1.30.9/` 下全部 90 个归档文件的 SHA-256，不包含本 README 与校验文件自身。
- `SHA256SUMS.txt` 自身为 UTF-8 无 BOM、LF 换行，共 9,886 字节，其 SHA-256 为 `6f2e4b80fe82fb7abdbb5b940d2ae34122ff6d430b545a40e5b6c5f692fc0670`（校验清单自身时请单独复算，不要把该值写入清单本身）。首行为 `08845fe39e06b51dad7685c28140ab49577a86e947523e16b536a46caf89ad5c  nginx-1.30.9/LICENSE`，末行为 `81c395ccdd2f236a4744d7de6569fff2fd2892c31853324a94d4f034df4c57c8  nginx-1.30.9/src/http/v3/ngx_http_v3_table.c`。
- 复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（清单路径相对 `上游原文/` 解析），或用 Python 读取每一行并对其余列路径计算 `hashlib.sha256` 比对；应得到 90 个文件全部一致、无缺失与多余。本专题构建后已逐项复算，90 项全部一致（清单自身哈希另见上）。本复验只涉及文本比对与哈希计算，不需要也不应安装或运行 Nginx。
- 本专题共有 11 个自写 Markdown 文件，另有该清单文件；构建与自检脚本位于仓库外工作目录（`sub_nginx/` 与工作区 `nginx_` 前缀临时脚本），不在知识库正文中建立链接。

## 完整文件清单

以下按分组列出全部归档文件，路径相对 `上游原文/`（即 `nginx-1.30.9/<路径>`），字节与行数按归档文件实际内容统计（行数按 Python `splitlines()` 切分计数）：

### 根文件与发布文档（7 个）

- `nginx-1.30.9/LICENSE` — 1,319 字节 / 24 行
- `nginx-1.30.9/README.md` — 14,571 字节 / 232 行
- `nginx-1.30.9/SECURITY.md` — 4,857 字节 / 103 行
- `nginx-1.30.9/docs/man/nginx.8` — 5,530 字节 / 215 行
- `nginx-1.30.9/docs/html/50x.html` — 497 字节 / 19 行
- `nginx-1.30.9/docs/html/index.html` — 896 字节 / 27 行
- `nginx-1.30.9/docs/xml/nginx/changes.xml` — 905,685 字节 / 32,360 行

### 配置样例（5 个）

- `nginx-1.30.9/conf/nginx.conf` — 2,630 字节 / 115 行
- `nginx-1.30.9/conf/fastcgi_params` — 1,007 字节 / 25 行
- `nginx-1.30.9/conf/fastcgi.conf` — 1,077 字节 / 26 行
- `nginx-1.30.9/conf/uwsgi_params` — 664 字节 / 17 行
- `nginx-1.30.9/conf/scgi_params` — 636 字节 / 17 行

### 核心基础（src/core）（18 个）

- `nginx-1.30.9/src/core/nginx.h` — 476 字节 / 26 行
- `nginx-1.30.9/src/core/ngx_config.h` — 2,773 字节 / 145 行
- `nginx-1.30.9/src/core/ngx_string.c` — 47,557 字节 / 2,130 行
- `nginx-1.30.9/src/core/ngx_string.h` — 6,648 字节 / 239 行
- `nginx-1.30.9/src/core/ngx_log.c` — 16,637 字节 / 752 行
- `nginx-1.30.9/src/core/ngx_log.h` — 9,760 字节 / 271 行
- `nginx-1.30.9/src/core/ngx_buf.c` — 5,490 字节 / 314 行
- `nginx-1.30.9/src/core/ngx_buf.h` — 4,880 字节 / 167 行
- `nginx-1.30.9/src/core/ngx_parse.c` — 5,578 字节 / 283 行
- `nginx-1.30.9/src/core/ngx_parse.h` — 362 字节 / 21 行
- `nginx-1.30.9/src/core/ngx_inet.c` — 30,899 字节 / 1,499 行
- `nginx-1.30.9/src/core/ngx_inet.h` — 3,703 字节 / 132 行
- `nginx-1.30.9/src/core/ngx_connection.h` — 6,504 字节 / 239 行
- `nginx-1.30.9/src/core/ngx_crypt.c` — 6,777 字节 / 270 行
- `nginx-1.30.9/src/core/ngx_crypt.h` — 308 字节 / 20 行
- `nginx-1.30.9/src/core/ngx_proxy_protocol.c` — 16,130 字节 / 614 行
- `nginx-1.30.9/src/core/ngx_regex.c` — 18,934 字节 / 804 行
- `nginx-1.30.9/src/core/ngx_regex.h` — 1,397 字节 / 78 行

### HTTP 核心（src/http）（23 个）

- `nginx-1.30.9/src/http/ngx_http.c` — 55,979 字节 / 2,200 行
- `nginx-1.30.9/src/http/ngx_http.h` — 6,923 字节 / 201 行
- `nginx-1.30.9/src/http/ngx_http_config.h` — 2,565 字节 / 75 行
- `nginx-1.30.9/src/http/ngx_http_core_module.c` — 149,668 字节 / 5,445 行
- `nginx-1.30.9/src/http/ngx_http_core_module.h` — 19,755 字节 / 599 行
- `nginx-1.30.9/src/http/ngx_http_parse.c` — 61,745 字节 / 2,469 行
- `nginx-1.30.9/src/http/ngx_http_request.c` — 104,486 字节 / 4,148 行
- `nginx-1.30.9/src/http/ngx_http_request.h` — 21,799 字节 / 633 行
- `nginx-1.30.9/src/http/ngx_http_request_body.c` — 35,437 字节 / 1,386 行
- `nginx-1.30.9/src/http/ngx_http_header_filter_module.c` — 22,062 字节 / 741 行
- `nginx-1.30.9/src/http/ngx_http_special_response.c` — 22,383 字节 / 865 行
- `nginx-1.30.9/src/http/ngx_http_upstream.c` — 187,839 字节 / 7,319 行
- `nginx-1.30.9/src/http/ngx_http_upstream.h` — 16,611 字节 / 464 行
- `nginx-1.30.9/src/http/ngx_http_upstream_round_robin.c` — 32,474 字节 / 1,267 行
- `nginx-1.30.9/src/http/ngx_http_upstream_round_robin.h` — 8,269 字节 / 275 行
- `nginx-1.30.9/src/http/ngx_http_variables.c` — 70,661 字节 / 2,918 行
- `nginx-1.30.9/src/http/ngx_http_variables.h` — 3,215 字节 / 117 行
- `nginx-1.30.9/src/http/ngx_http_script.c` — 48,029 字节 / 2,002 行
- `nginx-1.30.9/src/http/ngx_http_script.h` — 8,508 字节 / 279 行
- `nginx-1.30.9/src/http/ngx_http_write_filter_module.c` — 10,704 字节 / 372 行
- `nginx-1.30.9/src/http/ngx_http_copy_filter_module.c` — 10,781 字节 / 433 行
- `nginx-1.30.9/src/http/ngx_http_postpone_filter_module.c` — 6,662 字节 / 259 行
- `nginx-1.30.9/src/http/ngx_http_huff_decode.c` — 128,770 字节 / 2,714 行

### HTTP 模块（src/http/modules）（25 个）

- `nginx-1.30.9/src/http/modules/ngx_http_access_module.c` — 11,878 字节 / 463 行
- `nginx-1.30.9/src/http/modules/ngx_http_auth_basic_module.c` — 11,816 字节 / 433 行
- `nginx-1.30.9/src/http/modules/ngx_http_auth_request_module.c` — 11,653 字节 / 450 行
- `nginx-1.30.9/src/http/modules/ngx_http_rewrite_module.c` — 28,803 字节 / 1,030 行
- `nginx-1.30.9/src/http/modules/ngx_http_proxy_module.c` — 151,788 字节 / 5,414 行
- `nginx-1.30.9/src/http/modules/ngx_http_proxy_module.h` — 3,596 字节 / 127 行
- `nginx-1.30.9/src/http/modules/ngx_http_fastcgi_module.c` — 115,811 字节 / 3,969 行
- `nginx-1.30.9/src/http/modules/ngx_http_uwsgi_module.c` — 83,391 字节 / 2,785 行
- `nginx-1.30.9/src/http/modules/ngx_http_scgi_module.c` — 64,409 字节 / 2,161 行
- `nginx-1.30.9/src/http/modules/ngx_http_grpc_module.c` — 150,565 字节 / 5,256 行
- `nginx-1.30.9/src/http/modules/ngx_http_realip_module.c` — 15,289 字节 / 621 行
- `nginx-1.30.9/src/http/modules/ngx_http_log_module.c` — 52,943 字节 / 2,024 行
- `nginx-1.30.9/src/http/modules/ngx_http_static_module.c` — 8,084 字节 / 297 行
- `nginx-1.30.9/src/http/modules/ngx_http_index_module.c` — 15,345 字节 / 551 行
- `nginx-1.30.9/src/http/modules/ngx_http_try_files_module.c` — 11,249 字节 / 420 行
- `nginx-1.30.9/src/http/modules/ngx_http_autoindex_module.c` — 31,112 字节 / 1,072 行
- `nginx-1.30.9/src/http/modules/ngx_http_headers_filter_module.c` — 23,816 字节 / 918 行
- `nginx-1.30.9/src/http/modules/ngx_http_chunked_filter_module.c` — 8,845 字节 / 343 行
- `nginx-1.30.9/src/http/modules/ngx_http_referer_module.c` — 17,374 字节 / 682 行
- `nginx-1.30.9/src/http/modules/ngx_http_secure_link_module.c` — 9,205 字节 / 366 行
- `nginx-1.30.9/src/http/modules/ngx_http_map_module.c` — 15,012 字节 / 589 行
- `nginx-1.30.9/src/http/modules/ngx_http_mirror_module.c` — 6,794 字节 / 264 行
- `nginx-1.30.9/src/http/modules/ngx_http_geo_module.c` — 44,746 字节 / 1,705 行
- `nginx-1.30.9/src/http/modules/ngx_http_limit_req_module.c` — 28,816 字节 / 1,102 行
- `nginx-1.30.9/src/http/modules/ngx_http_upstream_keepalive_module.c` — 16,146 字节 / 621 行

### HTTP/2 与 HTTP/3（src/http/v2、v3）（12 个）

- `nginx-1.30.9/src/http/v2/ngx_http_v2.c` — 139,524 字节 / 5,035 行
- `nginx-1.30.9/src/http/v2/ngx_http_v2.h` — 13,706 字节 / 425 行
- `nginx-1.30.9/src/http/v2/ngx_http_v2_module.c` — 13,173 字节 / 498 行
- `nginx-1.30.9/src/http/v2/ngx_http_v2_table.c` — 11,697 字节 / 363 行
- `nginx-1.30.9/src/http/v2/ngx_http_v2_filter_module.c` — 47,346 字节 / 1,772 行
- `nginx-1.30.9/src/http/v3/ngx_http_v3.c` — 2,406 字节 / 111 行
- `nginx-1.30.9/src/http/v3/ngx_http_v3.h` — 5,904 字节 / 160 行
- `nginx-1.30.9/src/http/v3/ngx_http_v3_parse.h` — 3,976 字节 / 147 行
- `nginx-1.30.9/src/http/v3/ngx_http_v3_parse.c` — 44,991 字节 / 1,944 行
- `nginx-1.30.9/src/http/v3/ngx_http_v3_request.c` — 47,298 字节 / 1,742 行
- `nginx-1.30.9/src/http/v3/ngx_http_v3_module.c` — 11,390 字节 / 393 行
- `nginx-1.30.9/src/http/v3/ngx_http_v3_table.c` — 22,668 字节 / 715 行

<!-- kb-navigation:start -->

- [nginx-1.30.9/](nginx-1.30.9/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
