# Nginx 请求解析与访问控制

本专题以 NGINX 官方开源仓库（标签 `release-1.30.9`，标签对象 `2c6218d881659ebe84bcdcfe3cab197ae50a4381`，解引用提交 `21dca23bb2faa1addffc4ba9b8fa0ff0e41f0a25`，提交日期 2026-12-03）为样本，拆解 HTTP 请求从字节流到访问决定与响应输出的完整静态机制链：请求行/请求头状态机与缓冲上限、URI 规范化与点段/百分号处理、location 匹配优先级与 `internal` 拦截、rewrite/return 与内部重定向循环保护、allow/deny 与 auth_basic/auth_request/satisfy 组合、realip 与 X-Forwarded-For/PROXY protocol 信任边界、请求体与 chunked 大小限制、proxy/upstream 转发头与 `X-Accel-Redirect`、错误页/header filter/`server_tokens`、日志转义与字符串编码、HTTP/2/3 头部边界，以及 `1.30.x` 版本安全修复脉络。重点不在“如何安装或搭建 Nginx 站点”，而在“不可信客户端请求每经过一层解析与配置匹配时，哪里有限制、哪里靠配置信任、失败时如何表现”。

内容全部来自公开仓库固定提交的源码、配置样例、文档与变更记录的静态阅读和文本分析。没有安装、编译、启动或执行 Nginx、任何工具链、测试、配置检查、抓包或探测命令；没有运行任何请求解析、URI 规范化、location 匹配、访问控制、重写、代理、HTTP/2 或 HTTP/3 测试；没有启动任何 Web 服务或隔离验证环境。核对的是上游文件字节与 SHA-256，不是运行结果；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（16 章）：专题定位/固定版本/静态边界、仓库取舍/归档分组/总体架构、请求行与请求头解析/缓冲上限、URI 规范化与 unsafe URI、location 匹配/internal/阶段链、rewrite/return/脚本与循环保护、allow/deny/auth_basic/auth_request/satisfy、realip/XFF/PROXY protocol 与 proxy 转发、请求体/chunked/大小限制、upstream/响应重定向类头/`X-Accel-Redirect`、错误页/header filter/server_tokens、日志转义/变量/输出编码、HTTP/2 与 HTTP/3 头部边界、配置/静态文件/限速与辅助模块、1.30.x 安全修复脉络、观测点/失败路径/常见误解/盲区 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、复验方法与 `SHA256SUMS.txt` 自身 SHA-256 |
| [拆解注释/01-请求行头体解析与缓冲上限注释.md](拆解注释/01-请求行头体解析与缓冲上限注释.md) | 请求行方法/URI/版本状态机、请求头名称与值解析、等待请求缓冲与 PROXY/HTTP/2 前言检测、处理请求行与 414/494、头数量与 invalid header、大头部缓冲分配与复制、CL/TE 校验、请求体入口、chunked 与 Content-Length 过滤器、chunked 解析溢出保护 |
| [拆解注释/02-URI规范化location匹配与rewrite注释.md](拆解注释/02-URI规范化location匹配与rewrite注释.md) | 复杂 URI 状态机、合并斜杠、点段折叠与越界、百分号解码、查询串截断、`unsafe_uri` 校验、find config 与 internal、自动 301 重定向、post rewrite 循环保护、location 静态树与正则顺序、内部重定向、命名 location、rewrite 参数与脚本代码、return 指令 |
| [拆解注释/03-访问控制与客户端身份注释.md](拆解注释/03-访问控制与客户端身份注释.md) | allow/deny 分派与顺序匹配、403 日志与 satisfy 关系、access_phase 对 satisfy all/any 的合并、Basic 头解析、auth_basic 文件读取/校验/realm、auth_request 子请求与状态映射、`$http_*` 多值合并、`$content_length`/`$host` 取值、secure_link 签名校验 |
| [拆解注释/04-upstream与转发头信任注释.md](拆解注释/04-upstream与转发头信任注释.md) | proxy 默认头与隐藏头、请求方法与 URI 拼接、头脚本空值跳过与客户端头透传、`$proxy_add_x_forwarded_for`、proxy_set_header 合并与 Host 标记、upstream 初始化/重试次数/轮询选择、`X-Accel-Redirect` 处理、响应头过滤与状态赋值、转发地址解析与 realip 改写、PROXY protocol 读取、FastCGI 参数样例 |
| [拆解注释/05-错误页日志转义与协议边界注释.md](拆解注释/05-错误页日志转义与协议边界注释.md) | special_response 的 keepalive/linger 与 error_page、状态映射与 49x 显示、error_page 外部跳转、内置错误页页尾与 msie_padding、msie_refresh 转义、header filter 状态行与 server_tokens、日志转义表/JSON 转义/escape=none、URI/HTML/JSON 字符串转义、autoindex 双重编码、HTTP/2 字段长度/头总量/头名校验、HTTP/3 字段长度/头校验/伪头/authority 一致性、1.30.9 变更条目节选 |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、异常/日志/响应/文件/网络证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `release-1.30.9`、标签对象与提交、BSD 2-clause 许可、选取与排除范围、6 个分组体量、90 个归档文件的完整清单与校验方式 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `nginx-1.30.9/src/http/ngx_http_parse.c`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/Nginx请求解析与访问控制.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～2 章，建立共同前提：上游固定为 `release-1.30.9`，标签对象 `2c6218d881659ebe84bcdcfe3cab197ae50a4381`（附注标签），解引用提交 `21dca23bb2faa1addffc4ba9b8fa0ff0e41f0a25`，提交日期 2026-12-03；`src/core/nginx.h` 定义 `nginx_version 1030009` 与 `NGINX_VERSION "1.30.9"`；根目录 `LICENSE` 为 2-clause BSD-like（1,319 字节、24 行，含 Igor Sysoev 与 Nginx, Inc. 版权声明）；固定提交共 523 个路径，归档 90 个文件、3,462,072 字节、125,333 行，单文件最大 `docs/xml/nginx/changes.xml`（905,685 字节、32,360 行）；默认 `client_header_buffer_size 1024`、`large_client_header_buffers 4 8192`、`max_headers 1000`、`ignore_invalid_headers on`、`merge_slashes on`、`underscores_in_headers off`、`client_max_body_size 1m`、`client_body_buffer_size 2 × pagesize`、`satisfy all`、`auth_delay 0`、`internal off`、`server_tokens on`、`msie_padding on`、`msie_refresh off`、`recursive_error_pages off`、`absolute_redirect on`。
2. 读第 3 章，对照 [01 注释](拆解注释/01-请求行头体解析与缓冲上限注释.md)：请求行状态机拒绝非法方法首字符、控制字符、主版本不是 1 的版本（返回 505）与非 GET 的 HTTP/0.9；HTTP/1.1 缺 Host 返回 400；头部解析通过 `lowcase[]` 接受字母、数字、`-`，下划线只在 `underscores_in_headers` 开启时正常处理，否则标记 `invalid_header` 并由 `ignore_invalid_headers` 决定跳过或 400；大头部缓冲按单行长度、总容量、缓冲数量和 `max_headers` 分别约束，超限分别落入 414、494（显示为 400）或 400；读取请求体前先检查 `Expect`，无 CL 且非 chunked 直接回调，chunked 每个块累计校验 `client_max_body_size`。
3. 读第 4～6 章，对照 [02 注释](拆解注释/02-URI规范化location匹配与rewrite注释.md)：复杂 URI 状态机处理 `merge_slashes`、点段折叠、百分号解码与越界拒绝，`unparsed_uri` 保留原始字节；`internal` 在 find config 阶段对外部请求直接 404，内部跳转由 `uri_changes` 计数防止循环；location 静态树选择最长前缀，`=` 立即命中，正则按配置顺序首个匹配，`^~` 抑制同层正则，命名 location 仅用于内部目标；`rewrite` 的 `?` 结尾清空参数、`http(s)://`/`$scheme` 自动 302、`last`/`break`/`redirect`/`permanent` 参数在配置期确定，运行时根据 URI/capture/参数分别处理，改写结果为空 URI 返回 500。
4. 读第 7～9 章，对照 [03 注释](拆解注释/03-访问控制与客户端身份注释.md)：allow/deny 规则按顺序第一条命中生效；`satisfy all` 默认要求全部通过，`satisfy any` 在任一通过时清除此前 401 并跳过后续访问节点，403/401 仅作为候选；auth_basic 解析 Base64 的 `user:pass`，文件不存在返回 403、其他打开错误返回 500，用户不存在或密码不匹配返回 401 与 `WWW-Authenticate`；auth_request 将 2xx 视为通过，401 复制 `WWW-Authenticate`，403 透传，其他状态返回 500；realip 只有在真正命中 `from` 信任范围时改写连接地址并可在请求池清理时恢复，`$proxy_add_x_forwarded_for` 只追加不清洗客户端 XFF。
5. 读第 10 章与 [04 注释](拆解注释/04-upstream与转发头信任注释.md)：`proxy_create_request` 决定转发方法、URI 拼接与请求体长度/分块状态；`proxy_set_header` 与默认头按名称合并，空值头被跳过，`Host` 是否显式设置由 `host_set` 记录；`pass_request_headers` 打开时未覆盖的客户端头原样透传；upstream 先处理 `X-Accel-Redirect`（`@` 命名 location 或通过 `unsafe_uri` 校验后强制 GET 内部重定向），再应用隐藏头、专用头处理器和状态/长度赋值；`next_upstream` 错误表决定重试状态码，`next_upstream_tries` 限制总尝试次数。
6. 读第 11～13 章，对照 [05 注释](拆解注释/05-错误页日志转义与协议边界注释.md)：错误响应按状态关闭 keepalive/linger，`error_page` 支持内部 URI、命名 location 与外部 Location（非重定向码强制 302），`send_refresh` 用 `NGX_ESCAPE_REFRESH` 转义目标，49x 页面显示状态可映射为 400；header filter 固定输出 `HTTP/1.1` 状态行并按 `server_tokens` 输出 `Server`；日志默认用 `\xHH` 转义控制字符、高字节和引号反斜杠，`escape=json` 使用 JSON 转义，`escape=none` 原样输出；`ngx_escape_html` 只转义 `< > & "` 不转义单引号；HTTP/2 与 HTTP/3 复用 `large_client_header_buffers` 大小与 `max_headers`，并分别校验字段长度、伪头顺序、重复登记与 `:authority`/Host 一致性。
7. 读第 14～16 章与变更记录：默认配置、FastCGI 参数、静态文件路径映射、autoindex 双重编码、limit_req 队列与延迟、secure_link 校验；1.30.9 安全条目（CVE-2026-137663、CVE-2026-141132、CVE-2026-141133、CVE-2026-141135、CVE-2026-141138、CVE-2026-141128）与源码防线对应；最后用观测点、常见误解与缺口约束结论边界。
8. 读 [检测映射.md](检测映射.md)。先看“静态依据/未执行”标注，再用 C1～C9 行为链核对观测点覆盖；其中查询与验证方向只是文字草稿，不是可部署的 Sigma、YARA、Suricata 或 SIEM 规则；隔离验证设计未执行。
9. 需要核对原文或追溯缺口时，从 [上游原文/README.md](上游原文/README.md) 进入，按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验；仅登记未复制的内容与已知缺口见[来源说明](../../../参考资料/来源说明/红队与对抗/Nginx请求解析与访问控制.md)。[拆解注释/README.md](拆解注释/README.md) 提供五篇注释的覆盖行号对照与复验方法。

## 证据状态

- 静态来源：GitHub 仓库 `nginx/nginx` 标签 `release-1.30.9`（标签对象 `2c6218d881659ebe84bcdcfe3cab197ae50a4381`，解引用提交 `21dca23bb2faa1addffc4ba9b8fa0ff0e41f0a25`，提交日期 2026-12-03）的 90 个选定文件（根文件与发布文档 7 个、配置样例 5 个、`src/core/` 18 个、`src/http/` 23 个、`src/http/modules/` 25 个、`src/http/v2/` 与 `src/http/v3/` 12 个），共 3,462,072 字节、125,333 行，单文件最大 `docs/xml/nginx/changes.xml`（905,685 字节、32,360 行）；逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（清单自身 90 行、9,886 字节，SHA-256 为 `6f2e4b80fe82fb7abdbb5b940d2ae34122ff6d430b545a40e5b6c5f692fc0670`）。行号均相对 `上游原文/nginx-1.30.9/` 中的固定提交文件。
- 源码分析：机制主文（16 个二级章节）、五篇逐段注释（共 105 处上游原文精确节选，覆盖 26 个文件，代码字符未改动）与检测映射中的调用链、字段、默认值、分支与差异均来自上述文件；所有解析、匹配、访问控制、重写、代理、缓冲区与协议语义属于静态推演，**未执行验证**。
- 本机实测：无。未安装或运行 Nginx 及其构建依赖（PCRE、zlib、OpenSSL、libxml2、libxslt 等）、未执行 `configure`/`make`/`nginx -t`/任何命令行或测试、未执行任何请求解析、URI 规范化、location 匹配、访问控制、重写、代理、日志、HTTP/2 或 HTTP/3 实验，未访问任何外部服务（仅从 GitHub 浅克隆固定标签并读取 Git 对象）。
- 已知缺口：固定提交对象树 523 个路径中未归档的 433 个路径（`src/os/` 107 个、`auto/` 65 个、`src/event/` 62 个、未选 `src/core/` 58 个、未选 HTTP 模块 41 个、`src/stream/` 32 个、`src/mail/` 19 个、未选 HTTP/2/3 文件 8 个、未选 HTTP 核心 3 个、其余 `src/` 入口 2 个、`.github/` 11 个、贡献与杂项 11 个、未选 `docs/` 6 个、未选配置与编码表 4 个、根目录点文件与社区文档 4 个）未复制或未逐文件核对；未归档的平台适配、事件循环、四层/邮件代理、缓存/gzip/SSI/DAV/mp4 等模块、第三方依赖源码与构建配置未读取；未运行配置检查与运行时验证，操作系统差异、编译开关、模块启用状态和第三方依赖行为未核对；变更记录仅重点阅读 1.30.9 与部分 1.30.x 条目，未做历史版本源码 diff；`src/http/modules/ngx_http_auth_basic_module.c` 的动态 realm 直接拼入响应头、`X-Forwarded-For` 原样透传、`escape=none` 日志原样输出等静态观察均未复现运行后果。详见[机制与源码拆解.md](机制与源码拆解.md) 第 16 章、[检测映射.md](检测映射.md) 第 7 节与[来源说明](../../../参考资料/来源说明/红队与对抗/Nginx请求解析与访问控制.md)。

## 来源与许可摘要

- 上游：<https://github.com/nginx/nginx>，标签 `release-1.30.9`，标签对象 `2c6218d881659ebe84bcdcfe3cab197ae50a4381`，解引用提交 `21dca23bb2faa1addffc4ba9b8fa0ff0e41f0a25`，提交日期 2026-12-03，取得日期 2026-12-22。根目录 `LICENSE` 为 2-clause BSD-like 许可正文（1,319 字节，24 行，含 `Copyright (C) 2002-2021 Igor Sysoev`、`Copyright (C) 2011-2026 Nginx, Inc.` 与两条款、免责声明）；仓库另含 `README.md`、`SECURITY.md`、`docs/man/nginx.8`、`docs/html/50x.html`、`docs/html/index.html`、`docs/xml/nginx/changes.xml`，均已归档保留。所选文件保持原样，未改动任何字符。
- 归档：`上游原文/nginx-1.30.9/` 共 90 个文件、3,462,072 字节、125,333 行，单文件最大 `docs/xml/nginx/changes.xml`（905,685 字节、32,360 行），全部小于 5 MB。全部通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，未复制工作区副本，未检出 Git 历史；全部为 LF 换行、无 CR、以 LF 结尾。
- 仅登记未复制：433 个未选路径（`src/os/`、`auto/`、`src/event/`、`src/stream/`、`src/mail/`、未选 `src/core/` 与 HTTP 模块、未选 HTTP/2/3 辅助文件、`.github/`、贡献与杂项、未选 `docs/`、编码表与根目录点文件等）、构建/运行依赖（PCRE、zlib、OpenSSL、libxml2/libxslt 等）、检测规则/查询语言、真实流量与操作系统环境；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/Nginx请求解析与访问控制.md)。
- 本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、上游原文 README、来源说明）按项目约定采用 MIT；上游原文保持原样，未改动，其 2-clause BSD-like 条款与自写文档许可分别适用。
- 更完整的发布者、选定/排除范围、校验记录与引用入口见[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与[来源说明](../../../参考资料/来源说明/红队与对抗/Nginx请求解析与访问控制.md)。

## 相邻目录

- 上级导航：[代理与请求解析](../README.md)、[Web安全](../../README.md)
- 相邻专题：[Envoy 请求边界与授权过滤](../Envoy请求边界与授权过滤/README.md)（代理头信任与授权过滤，可与 Nginx realip/access/auth_request 对照）

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
