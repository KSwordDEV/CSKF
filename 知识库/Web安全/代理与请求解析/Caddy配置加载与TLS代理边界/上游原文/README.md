# 上游原文说明：Caddy 2.11.9

本目录保存从 `caddyserver/caddy` 固定版本选取的 90 个上游文件，供 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [拆解注释](../拆解注释/README.md) 做行号核对。所有内容为静态阅读与本地文件哈希校验，未安装、未编译、未启动或执行 Caddy、Go 工具链、测试、脚本或任何依赖，未运行任何配置加载、服务启动、TLS 握手、反向代理、ACME 签发、构建或测试，未探测任何真实目标，结论未执行、未实测。

## 固定版本与许可

- 上游仓库：<https://github.com/caddyserver/caddy>
- 标签：`v2.11.9`（annotated tag，`git cat-file -t refs/tags/v2.11.9` 返回 `tag`）
- 标签对象：`a356e5048bf0059a7b7bdc10f7823d410bd8d86b`
- 标签者：`Francis Lavoie <lavofr@gmail.com>`
- 标签时间：时间戳 `1793840468 -0500`（`2026-11-05T06:01:08+00:00`）
- 标签消息：首行 `Release v2.11.9`，随后为空行与以 `-----BEGIN SSH SIGNATURE-----` 开头的 SSH 签名块（签名未验证）
- 解引用提交：`0d98caea58f794f88e709b1bef2880996a471bca`
- 提交树：`5af0329527ad6aadebc48e02953d8385fa428b78`；父提交：`2971095ca933c37c4f1d7f397184b0dd7e6899fd`
- 提交作者：`Kévin Dunglas <kevin@dunglas.fr>`，作者时间 `1793833362 +0100`（`2026-11-04T22:02:42+00:00`）；提交者：`Francis Lavoie <lavofr@gmail.com>`，提交时间 `1793833511 -0500`（`2026-11-05T04:05:11+00:00`）
- 提交主题：`fastcgi: reject paths whose escaped form selects another script (#8357)`；正文：`(cherry picked from commit 3d005442e4ee1b1fd8c129ff47c74ae636438fdf)`；提交对象带 SSH `gpgsig` 签名（签名未验证）
- 取得与归档日期：2026-12-23
- 版本声明：`go.mod` L1 为 `module github.com/caddyserver/caddy/v2`，L3 为 `go 1.26.0`；`README.md` L108 为 `- [Go 1.26.0 or newer](https://golang.org/dl/)`；归档文件中没有写死 `2.11.9` 的版本常量，`caddy.go` L953 定义 `var CustomVersion string`、L1001 定义 `func Version() (simple, full string)`（从构建信息读取版本信息），`cmd/commands.go` L212 注册 `Name: "version"` 子命令；上游发布版本以后者为标签与提交元数据为准。
- 许可：`LICENSE`（202 行、11,358 字节）为 Apache License 2.0 文本，L1 为空行、L2 为 `Apache License`、L3 为 `Version 2.0, January 2004`；`AUTHORS`（10 行、399 字节）在 L8-10 列出 `Matthew Holt <Matthew.Holt@gmail.com>`、`Light Code Labs <sales@lightcodelabs.com>`、`Ardan Labs <info@ardanlabs.com>`；归档保留原字节，未改动任何字符。

固定提交下仓库对象树共 740 个树条目，全部为 blob 文件、0 个 gitlink（`100644` 736 个、`100755` 4 个）。740 个文件中 0 个含 CR、3 个空文件、0 个非 UTF-8、159 个原始字节没有末尾换行、0 个不小于 5 MB、0 个带 UTF-8 BOM，按“无 CR、非空、小于 5 MB 且为合法 UTF-8”筛选后的合规候选为 737 个。对象树没有符号链接与 gitlink；3 个空文件为 `caddyconfig/caddyfile/testdata/empty.txt`、`caddytest/integration/testdata/index.localhost.html` 与 `modules/caddyhttp/fileserver/testdata/modtime.txt`。本目录归档其中 90 个文件，共 1,571,545 字节、48,208 行；其余 650 个路径仅登记未复制（其中 647 个为合规候选，3 个为空文件）。单文件最大为 `modules/caddyhttp/reverseproxy/reverseproxy.go`（82,613 字节、2,205 行）。全树 740 个文件中共有 52 个文件 113 行含上游自带的禁用标记词或注释起始符（其中 HTML 注释起始符 28 行、标记词 84 行、另一标记词 1 行），归档的 90 个文件中有 28 个文件 59 行。

## 选取与排除

选取原则是保留“许可与项目元数据 → 核心生命周期、配置加载与 CLI → Admin API、监听边界与使用计数 → Caddyfile 词法解析与 HTTP 适配 → HTTP 服务器、路由、匹配器与自动 HTTPS → 文件服务、改写、请求体、编码与头部 → 反向代理、上游选择与 FastCGI → TLS 连接策略、SNI/ALPN、ACME 与自动化 → PKI、内置 ACME 服务与证书生命周期 → 日志、指标、文件存储与测试夹具”链条上可直接引用的文件。归档覆盖配置加载入口与回滚、模块注册、Admin API 鉴权/Host/Origin/配置读写、Caddyfile 适配器、HTTP 服务器与路由/匹配、文件服务与改写、反向代理/FastCGI/可信代理、TLS 连接策略/客户端认证/会话票据、ACME 签发/按需许可/证书存储、PKI 与内置 ACME 服务、日志过滤与文件存储，以及许可、Go 版本与代表性测试夹具。
90 个归档文件按 10 个分组组织：A 许可、元数据与项目说明 6 个；B 核心生命周期、配置加载与 CLI 13 个；C Admin API、监听边界与使用计数 6 个；D Caddyfile 词法解析与 HTTP 适配 11 个；E HTTP 服务器、路由、匹配器与错误处理 12 个；F 文件服务、改写、请求体、编码与头部 8 个；G 反向代理、上游选择与 FastCGI 9 个；H TLS 连接策略、SNI/ALPN、ACME 与自动化 9 个；I PKI、内置 ACME 服务与证书生命周期 7 个；J 日志、指标、文件存储与测试夹具 9 个。各分组体量见下一节。
未归档的 650 个路径按顶层目录分布为：`caddytest/` 309 个（其中 `caddytest/integration/caddyfile_adapt/` 的适配夹具 268 个、`caddytest/integration/testdata/` 8 个、其他集成测试与固定证书 33 个）；`modules/` 215 个（其中 `modules/caddyhttp/` 161 个、`modules/caddytls/` 28 个、`modules/caddypki/` 8 个、`modules/logging/` 9 个、其他模块 9 个）；`caddyconfig/` 40 个（其中 `caddyconfig/caddyfile/testdata/` 15 个、`caddyconfig/httpcaddyfile/testdata/` 3 个、其他适配器与测试 22 个）；仓库根目录 35 个；`.github/` 18 个；`internal/` 15 个；`cmd/` 14 个；`notify/` 4 个。未选原因包括：大量 `_test.go` 测试文件与 `caddytest/` 适配夹具属于可重复的测试语料；未选模块（如 `modules/caddyauth/`、`modules/caddyhttp/templates/`、`modules/caddyhttp/push/`、`modules/caddyhttp/tracing/`、`modules/caddytls/` 的其余加载器与 ECH 相关文件等）不在本专题的核心机制链路上；`caddyconfig/` 的其余适配器辅助与测试数据体量较大；根目录与 `.github/` 的发布、构建、CI、代码风格与社区模板文件不直接参与运行机制；`internal/`、`cmd/`、`notify/` 的其余文件属于平台通知与命令实现细节。3 个空文件不满足“非空”候选条件，159 个无末尾换行文件也没有选入；全树没有 CR 文件、没有非 UTF-8 文件、没有不小于 5 MB 的文件。固定提交的 740 个路径中没有任何路径含禁用字面量，因此不存在需要以描述替代字面量的路径；所选 90 个路径中也没有此类路径。
本目录 90 个归档文件全部由 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，而不是复制工作区文件，并逐文件用 `sha1("blob " + 长度 + "\0" + 原始字节)` 与对象树 blob SHA-1 复核，90 个文件全部一致。90 个文件全部为 LF 换行、无 CR、无空文件、全部小于 5 MB、全部为合法 UTF-8、全部有末尾换行；归档中没有无末尾换行文件（0 个），未补换行、未转码、未改任何字符。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| A 许可、元数据与项目说明 | 6 | 47021 | 915 |
| B 核心生命周期、配置加载与 CLI | 13 | 189442 | 5871 |
| C Admin API、监听边界与使用计数 | 6 | 68140 | 2137 |
| D Caddyfile 词法解析与 HTTP 适配 | 11 | 251781 | 7762 |
| E HTTP 服务器、路由、匹配器与错误处理 | 12 | 292485 | 8493 |
| F 文件服务、改写、请求体、编码与头部 | 8 | 142330 | 4398 |
| G 反向代理、上游选择与 FastCGI | 9 | 276769 | 8598 |
| H TLS 连接策略、SNI/ALPN、ACME 与自动化 | 9 | 181774 | 5558 |
| I PKI、内置 ACME 服务与证书生命周期 | 7 | 48150 | 1593 |
| J 日志、指标、文件存储与测试夹具 | 9 | 73653 | 2883 |
| 合计 | 90 | 1571545 | 48208 |

十个分组合计 90 个文件、1,571,545 字节、48,208 行；单文件最大 `modules/caddyhttp/reverseproxy/reverseproxy.go`（82,613 字节、2,205 行）。行数按 Python `splitlines()` 口径统计，归档文件本身未做任何字符改动。按目录归并：`仓库根目录` 17 个、`.github/` 1 个、`cmd/` 2 个、`caddyconfig/` 14 个、`caddytest/` 3 个、`modules/caddyhttp/` 30 个、`modules/caddypki/` 7 个、`modules/caddytls/` 9 个、`modules/filestorage/` 1 个、`modules/logging/` 4 个、`modules/metrics/` 1 个、`modules/standard/` 1 个。
归档的 90 个文件均为合法 UTF-8，五篇注释从中节选了 35 个文件；其余 55 个归档文件只在主文、检测映射或本说明中按路径、行号引用，未被节选。归档包含 `LICENSE`、`AUTHORS`、`README.md`、`go.mod`、`.github/SECURITY.md`、`AGENTS.md` 等许可、元数据与项目说明文件，也包含 Caddyfile 适配与测试夹具；所有测试与夹具文件仅作为文本阅读，未编译、未运行。

## 校验文件说明

`SHA256SUMS.txt` 位于本目录，共 90 行、9,980 字节，自身 SHA-256 为 `d0bd67645e8d9af248abe30895f7d31c07d66cad259e1bfb016e90bd9834796a`。清单每行格式为“64 位小写十六进制 SHA-256 + 两个空格 + 相对 `上游原文/` 的路径”，路径形如 `caddy-v2.11.9/AUTHORS`；首行为 `bb5144a732340d81c214d6dc985790c155e584141b61a337fac1e5dc47d429a5  caddy-v2.11.9/.github/SECURITY.md`，末行为 `e2b23fa85b79a51bfe95733ac3a2491442185c6fe46cc3570dd52d003c360491  caddy-v2.11.9/usagepool.go`，按路径码点排序。清单不包含本说明文件与自身。校验时在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt` 或等价工具，应全部通过；若手动核对，可对任一文件计算 SHA-256 后与清单对应行比较。清单只证明字节完整性，不证明上游语义或运行结果；本专题未编译或执行任何归档文件。

## 标记词与禁用语汇说明

归档的 90 个文件中有 28 个文件、共 59 行含上游自带的禁用标记词或注释起始符，这些词属于本专题自写文档的禁用语汇；逐文件逐行登记如下（其中 `README.md` 第 47 行为 HTML 注释起始符，其余为标记词）：

- `README.md`：第 47 行（HTML 注释起始符）
- `admin.go`：第 423 行（标记词）
- `caddy.go`：第 470、727 行（标记词）
- `caddyconfig/caddyfile/adapter.go`：第 68 行（标记词）
- `caddyconfig/httpcaddyfile/directives.go`：第 56、75 行（标记词）
- `caddyconfig/httpcaddyfile/httptype.go`：第 689、1105 行（标记词）
- `caddyconfig/httpcaddyfile/serveroptions.go`：第 66、473 行（标记词）
- `listeners.go`：第 475、496 行（标记词）
- `modules/caddyhttp/app.go`：第 532 行（标记词）
- `modules/caddyhttp/autohttps.go`：第 394 行（标记词）
- `modules/caddyhttp/encode/encode.go`：第 62 行（标记词）
- `modules/caddyhttp/fileserver/browse.go`：第 125 行（标记词）
- `modules/caddyhttp/matchers.go`：第 468 行（标记词）
- `modules/caddyhttp/responsewriter.go`：第 250 行（标记词）
- `modules/caddyhttp/reverseproxy/fastcgi/client.go`：第 151、334 行（标记词）
- `modules/caddyhttp/reverseproxy/fastcgi/fastcgi.go`：第 157、499 行（标记词）
- `modules/caddyhttp/reverseproxy/hosts.go`：第 55 行（标记词）
- `modules/caddyhttp/reverseproxy/httptransport.go`：第 57、165、536、557、578、648、721、816 行（标记词）
- `modules/caddyhttp/reverseproxy/reverseproxy.go`：第 523 行（标记词）
- `modules/caddyhttp/reverseproxy/streaming.go`：第 108、388、558 行（标记词）
- `modules/caddyhttp/routes.go`：第 259、463 行（标记词）
- `modules/caddyhttp/server.go`：第 163、192、222、408、971 行（标记词）
- `modules/caddypki/acmeserver/acmeserver.go`：第 66、74 行（标记词）
- `modules/caddypki/adminapi.go`：第 51 行（标记词）
- `modules/caddypki/ca.go`：第 291、353、462 行（标记词）
- `modules/caddytls/automation.go`：第 114 行（标记词）
- `modules/caddytls/connpolicy.go`：第 102、293、317、348、417、849、894 行（标记词）
- `modules/caddytls/tls.go`：第 664、993 行（标记词）

五篇注释的节选区间均已避开这些行，行内讲解也未引用原词；归档原文本身保持原样，未改动任何字符。若后续手工继续摘录这些文件，需要继续避开相应行。归档中没有无末尾换行文件（0 个），因此无需登记无末尾换行路径。

## 取得方式与静态边界

取得方式为对 `https://github.com/caddyserver/caddy` 做浅克隆并检出标签 `v2.11.9` 对应的提交，再用只读 Git 对象命令列出对象树、读取标签与提交元数据，并把选定路径的 blob 原始字节写入本目录。本专题没有安装任何依赖、没有调用 Go 工具链、没有编译或运行 Caddy、没有运行任何测试、脚本或检测程序、没有启动任何服务、没有执行任何 TLS 握手、反向代理、FastCGI、ACME 或 PKI 操作，也没有访问 GitHub 页面、CVE 页面或任何外部链接，未验证标签或提交的 SSH 签名。所有结论来自固定提交的静态文本与逐文件哈希，未执行、未实测，也未与更早或更晚的标签做 diff。

## 完整文件清单

下面按十个分组列出全部 90 个归档文件的相对路径（相对 `caddy-v2.11.9/`）、字节数与行数；行数按 `splitlines()` 口径统计。90 个文件全部为合法 UTF-8、LF 换行、有末尾换行，无 CR、无空文件、无无末尾换行文件。

### A 许可、元数据与项目说明（6 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `LICENSE` | 11358 | 202 |
| `AUTHORS` | 399 | 10 |
| `README.md` | 12661 | 225 |
| `go.mod` | 8451 | 179 |
| `.github/SECURITY.md` | 5648 | 64 |
| `AGENTS.md` | 8504 | 235 |

分组小计：6 个文件、47,021 字节、915 行。

### B 核心生命周期、配置加载与 CLI（13 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `caddy.go` | 41344 | 1327 |
| `modules.go` | 12405 | 382 |
| `context.go` | 24732 | 691 |
| `replacer.go` | 14742 | 535 |
| `storage.go` | 5107 | 160 |
| `listeners.go` | 25125 | 747 |
| `listen.go` | 9635 | 314 |
| `cmd/main.go` | 15836 | 516 |
| `cmd/commands.go` | 22735 | 603 |
| `caddyconfig/load.go` | 6318 | 230 |
| `caddyconfig/configadapters.go` | 4207 | 130 |
| `caddyconfig/httploader.go` | 6424 | 218 |
| `modules/standard/imports.go` | 832 | 18 |

分组小计：13 个文件、189,442 字节、5,871 行。

### C Admin API、监听边界与使用计数（6 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `admin.go` | 50439 | 1529 |
| `admin_origin_case_test.go` | 1756 | 59 |
| `admin_checkhost_case_test.go` | 2551 | 83 |
| `caddy_test.go` | 2198 | 93 |
| `usagepool.go` | 6576 | 229 |
| `modules/caddyhttp/proxyprotocol/listenerwrapper.go` | 4620 | 144 |

分组小计：6 个文件、68,140 字节、2,137 行。

### D Caddyfile 词法解析与 HTTP 适配（11 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `caddyconfig/caddyfile/lexer.go` | 12665 | 449 |
| `caddyconfig/caddyfile/parse.go` | 26411 | 873 |
| `caddyconfig/caddyfile/dispenser.go` | 15957 | 538 |
| `caddyconfig/caddyfile/importgraph.go` | 2758 | 133 |
| `caddyconfig/caddyfile/adapter.go` | 4853 | 145 |
| `caddyconfig/httpcaddyfile/addresses.go` | 17240 | 501 |
| `caddyconfig/httpcaddyfile/directives.go` | 22228 | 686 |
| `caddyconfig/httpcaddyfile/httptype.go` | 67555 | 1944 |
| `caddyconfig/httpcaddyfile/serveroptions.go` | 14757 | 492 |
| `caddyconfig/httpcaddyfile/options.go` | 18266 | 679 |
| `caddyconfig/httpcaddyfile/tlsapp.go` | 49091 | 1322 |

分组小计：11 个文件、251,781 字节、7,762 行。

### E HTTP 服务器、路由、匹配器与错误处理（12 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `modules/caddyhttp/app.go` | 36805 | 953 |
| `modules/caddyhttp/autohttps.go` | 33951 | 911 |
| `modules/caddyhttp/caddyhttp.go` | 11168 | 342 |
| `modules/caddyhttp/server.go` | 60169 | 1671 |
| `modules/caddyhttp/routes.go` | 16072 | 476 |
| `modules/caddyhttp/matchers.go` | 64180 | 1938 |
| `modules/caddyhttp/celmatcher.go` | 29928 | 874 |
| `modules/caddyhttp/ip_matchers.go` | 10852 | 365 |
| `modules/caddyhttp/ip_range.go` | 4436 | 137 |
| `modules/caddyhttp/responsewriter.go` | 10591 | 344 |
| `modules/caddyhttp/logging.go` | 11039 | 364 |
| `modules/caddyhttp/errors.go` | 3294 | 118 |

分组小计：12 个文件、292,485 字节、8,493 行。

### F 文件服务、改写、请求体、编码与头部（8 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `modules/caddyhttp/fileserver/staticfiles.go` | 31413 | 857 |
| `modules/caddyhttp/fileserver/matcher.go` | 24064 | 776 |
| `modules/caddyhttp/fileserver/browse.go` | 12230 | 369 |
| `modules/caddyhttp/fileserver/caddyfile.go` | 10825 | 356 |
| `modules/caddyhttp/rewrite/rewrite.go` | 25546 | 801 |
| `modules/caddyhttp/headers/headers.go` | 12793 | 436 |
| `modules/caddyhttp/requestbody/requestbody.go` | 3107 | 96 |
| `modules/caddyhttp/encode/encode.go` | 22352 | 707 |

分组小计：8 个文件、142,330 字节、4,398 行。

### G 反向代理、上游选择与 FastCGI（9 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `modules/caddyhttp/reverseproxy/reverseproxy.go` | 82613 | 2205 |
| `modules/caddyhttp/reverseproxy/httptransport.go` | 35255 | 990 |
| `modules/caddyhttp/reverseproxy/selectionpolicies.go` | 27001 | 928 |
| `modules/caddyhttp/reverseproxy/upstreams.go` | 17293 | 577 |
| `modules/caddyhttp/reverseproxy/streaming.go` | 23475 | 756 |
| `modules/caddyhttp/reverseproxy/hosts.go` | 11837 | 359 |
| `modules/caddyhttp/reverseproxy/caddyfile.go` | 46353 | 1713 |
| `modules/caddyhttp/reverseproxy/fastcgi/fastcgi.go` | 19114 | 593 |
| `modules/caddyhttp/reverseproxy/fastcgi/client.go` | 13828 | 477 |

分组小计：9 个文件、276,769 字节、8,598 行。

### H TLS 连接策略、SNI/ALPN、ACME 与自动化（9 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `modules/caddytls/tls.go` | 39057 | 1147 |
| `modules/caddytls/connpolicy.go` | 40792 | 1169 |
| `modules/caddytls/automation.go` | 23569 | 617 |
| `modules/caddytls/acmeissuer.go` | 25013 | 779 |
| `modules/caddytls/internalissuer.go` | 5577 | 207 |
| `modules/caddytls/certselection.go` | 6277 | 213 |
| `modules/caddytls/capools.go` | 27843 | 991 |
| `modules/caddytls/ondemand.go` | 6238 | 190 |
| `modules/caddytls/sessiontickets.go` | 7408 | 245 |

分组小计：9 个文件、181,774 字节、5,558 行。

### I PKI、内置 ACME 服务与证书生命周期（7 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `modules/caddypki/pki.go` | 4259 | 151 |
| `modules/caddypki/ca.go` | 15487 | 479 |
| `modules/caddypki/crypto.go` | 4810 | 158 |
| `modules/caddypki/adminapi.go` | 7418 | 254 |
| `modules/caddypki/acmeserver/acmeserver.go` | 11405 | 391 |
| `modules/caddypki/acmeserver/policy.go` | 2903 | 83 |
| `modules/caddypki/acmeserver/challenges.go` | 1868 | 77 |

分组小计：7 个文件、48,150 字节、1,593 行。

### J 日志、指标、文件存储与测试夹具（9 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `modules/logging/filewriter.go` | 15539 | 571 |
| `modules/logging/encoders.go` | 8500 | 309 |
| `modules/logging/filters.go` | 29747 | 1093 |
| `modules/logging/netwriter.go` | 6068 | 226 |
| `modules/filestorage/filestorage.go` | 2264 | 85 |
| `modules/metrics/metrics.go` | 3677 | 126 |
| `caddytest/integration/caddyfile_adapt/reverse_proxy_trusted_proxies.caddyfiletest` | 883 | 56 |
| `caddytest/integration/caddyfile_adapt/global_options_admin.caddyfiletest` | 1117 | 80 |
| `caddytest/integration/sni_test.go` | 5858 | 337 |

分组小计：9 个文件、73,653 字节、2,883 行。

总计：90 个文件、1,571,545 字节、48,208 行；单文件最大 `modules/caddyhttp/reverseproxy/reverseproxy.go`（82,613 字节、2,205 行）。

<!-- kb-navigation:start -->

- [caddy-v2.11.9/](caddy-v2.11.9/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
