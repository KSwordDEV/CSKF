# 上游原文说明：miekg/dns v1.1.74

本目录是专题 [DNS 报文解析与 DNSSEC 校验边界](../README.md) 的上游原文归档。内容为 GitHub 仓库 `miekg/dns` 标签 `v1.1.74`（轻量标签，无单独标签对象，`git cat-file -t v1.1.74` 返回 `commit`；提交 `5cb3c6e994c2375034f25fc4f21fa88b2c047587`）的 90 个选定文件，按仓库相对路径原样保存在 `miekg-dns-v1.1.74/` 下，逐字节取自固定提交的 Git blob，未改动任何字符。取得日期 2026-12-22。本目录与本说明仅用于静态阅读与哈希核对，未安装、未编译、未运行 miekg/dns、Go 工具链或任何测试，未执行 DNS 查询，未实测。

## 固定版本与许可

- 上游：<https://github.com/miekg/dns>，标签 `v1.1.74`（轻量标签，无单独标签对象，`git cat-file -t v1.1.74` 返回 `commit`），解引用提交 `5cb3c6e994c2375034f25fc4f21fa88b2c047587`，提交日期 2026-12-02T13:04:19+01:00，提交作者与提交者均为 Miek Gieben <miek@miek.nl>，提交消息 `Release 1.1.74`（提交正文为空）。取得克隆的 `git rev-parse HEAD` 与 `git rev-parse "v1.1.74^{}"` 均返回该提交。
- 根目录许可：BSD 3-Clause。归档随附 `miekg-dns-v1.1.74/LICENSE`（1,568 字节、29 行，包含 `Copyright (c) 2009, The Go Authors. Extensions copyright (c) 2011, Miek Gieben.` 与三条款正文）；`COPYRIGHT`（512 字节、9 行）列出 Go Authors、Miek Gieben 与 CloudFlare；`AUTHORS`（27 字节、1 行）为 `Miek Gieben <miek@miek.nl>`；`CONTRIBUTORS` 为 150 字节、10 行。所选源文件、测试与元数据未改动任何字符。
- 归档同时保留 `miekg-dns-v1.1.74/README.md`（项目定位、支持 RFC、v2 迁移到 codeberg.org/miekg/dns 与本仓库维护策略说明）、`go.mod`（模块 `github.com/miekg/dns`、`go 1.26.0`、依赖 `golang.org/x/net v0.63.0`、`golang.org/x/sync v0.23.0`、`golang.org/x/sys v0.50.0`，`tool` 指令引用 `golang.org/x/tools/go/packages`，间接依赖 `golang.org/x/mod v0.38.0`、`golang.org/x/tools v0.48.0`）、`go.sum` 与 `version.go`（`var Version = v{1, 1, 74}`），用于核对项目定位、默认依赖与版本号。
- 上游代码、文档与元数据保持原样；本专题补写的机制主文、五篇逐段注释、拆解注释索引、检测映射、本 README 与来源说明另页保存，不改动上游文件。上游 BSD 3-Clause 条款与本库自写 Markdown 的 MIT 约定分别适用，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/DNS报文解析与DNSSEC校验边界.md)。

## 选取与排除

- 选取原则：围绕“报文头与编解码入口 → 名称压缩与标签边界 → 资源记录分派、RDATA 与 EDNS0 选项 → 消息校验、长度估算与截断 → 区域文件解析、扫描器与 `$INCLUDE` → DNSKEY/DS/RRSIG 与 NSEC3 → TSIG 与 SIG(0) → AXFR/IXFR 区传送 → 服务端接受策略、分派与传输循环 → 客户端、配置解析与错误 ID → 测试证据与生成器”这条主线，选取直接参与这些机制的原始源码、测试、生成器、许可与项目元数据，共 90 个文件（专题归档规模上限），全部小于 5 MB。
- 已选并归档（90 个）：
  - 许可与项目元数据（7 个）：`AUTHORS`、`CONTRIBUTORS`、`COPYRIGHT`、`LICENSE`、`README.md`、`go.mod`、`go.sum`；
  - 报文解析与编解码源码（22 个）：`acceptfunc.go`、`dane.go`、`defaults.go`、`dns.go`、`duplicate.go`、`edns.go`、`format.go`、`labels.go`、`msg.go`、`msg_helpers.go`、`msg_truncate.go`、`privaterr.go`、`reverse.go`、`sanitize.go`、`scan.go`、`scan_rr.go`、`smimea.go`、`svcb.go`、`tlsa.go`、`types.go`、`update.go`、`version.go`；
  - DNSSEC与事务认证源码（9 个）：`dnssec.go`、`dnssec_keygen.go`、`dnssec_keyscan.go`、`dnssec_privkey.go`、`hash.go`、`nsecx.go`、`sig0.go`、`tsig.go`、`xfr.go`；
  - 传输服务与客户端源码（8 个）：`client.go`、`clientconfig.go`、`listen_no_socket_options.go`、`listen_socket_options.go`、`serve_mux.go`、`server.go`、`udp.go`、`udp_no_control.go`；
  - 生成器与生成源码（9 个）：`doc.go`、`duplicate_generate.go`、`fuzz.go`、`generate.go`、`msg_generate.go`、`types_generate.go`、`zduplicate.go`、`zmsg.go`、`ztypes.go`；
  - 工具包源码（1 个）：`dnsutil/util.go`；
  - 测试源码（34 个）：`acceptfunc_test.go`、`client_test.go`、`clientconfig_test.go`、`dns_bench_test.go`、`dns_test.go`、`dnssec_test.go`、`dnsutil/util_test.go`、`duplicate_test.go`、`edns_test.go`、`example_test.go`、`format_test.go`、`fuzz_test.go`、`generate_test.go`、`issue_test.go`、`labels_test.go`、`length_test.go`、`msg_helpers_test.go`、`msg_test.go`、`msg_truncate_test.go`、`nsecx_test.go`、`parse_test.go`、`privaterr_test.go`、`sanitize_test.go`、`scan_test.go`、`serve_mux_test.go`、`server_test.go`、`sig0_test.go`、`svcb_test.go`、`tsig_test.go`、`types_test.go`、`udp_test.go`、`update_test.go`、`version_test.go`、`xfr_test.go`；
- 未选、仅登记未复制（共 14 个路径，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/DNS报文解析与DNSSEC校验边界.md)）：
  - CI 与点文件（6 个）：`.codecov.yml`、`.github/dependabot.yml`、`.github/pull_request_template.md`、`.github/workflows/codeql-analysis.yml`、`.github/workflows/go.yml`、`.gitignore`；
  - 构建与归属元数据（3 个）：`CODEOWNERS`、`Makefile.fuzz`、`Makefile.release`；
  - 辅助与边缘测试（5 个）：`dyn_test.go`、`leak_test.go`、`rr_test.go`、`tmpdir_darwin_test.go`、`tmpdir_test.go`。
- 未选文件不复制、不下载、不执行；未归档文件、边缘测试与 CI 流程的内部细节未核对。
- 特别说明：所有归档文件均通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库直接读取，而不是复制工作区文件，以避免宿主换行设置将 LF 转成 CRLF 造成字节差异；归档后逐文件计算 SHA-256 并与源克隆固定提交对象比对一致；90 个文件全部为 LF 换行、无 CR，全部以 LF 结尾。

## 分组体量

共 7 个分组、90 个文件、927,858 字节、34,587 行；单文件最大为 `miekg-dns-v1.1.74/parse_test.go`（82,451 字节，2,078 行），全部文件均小于 5 MB。

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 许可与项目元数据 | 7 | 11,136 | 296 |
| 报文解析与编解码源码 | 22 | 276,763 | 10,686 |
| DNSSEC与事务认证源码 | 9 | 58,236 | 2,340 |
| 传输服务与客户端源码 | 8 | 52,211 | 1,863 |
| 生成器与生成源码 | 9 | 168,616 | 7,331 |
| 工具包源码 | 1 | 2,515 | 83 |
| 测试源码 | 34 | 358,381 | 11,988 |
| 合计 | 90 | 927,858 | 34,587 |

## 校验文件说明

- 本目录的 `SHA256SUMS.txt` 共 90 行，每行格式为 `<64 位小写十六进制 hash><两个空格>miekg-dns-v1.1.74/<相对路径>`，按路径字典序排序；它列出 `miekg-dns-v1.1.74/` 下全部 90 个归档文件的 SHA-256，不包含本 README 与校验文件自身。
- `SHA256SUMS.txt` 自身为 UTF-8 无 BOM、LF 换行，共 8,742 字节，其 SHA-256 为 `cfba33aecf66658e3540a395afc864b2dd16f48e56d54e39f91f359bad7efefd`（校验清单自身时请单独复算，不要把该值写入清单本身）。首行为 `74a7b790488334d8a15bb0349ef1ceed3d4bb107f1c175460d5049217f0b5b89  miekg-dns-v1.1.74/AUTHORS`，末行为 `f0cf39e6b1c0cb13c749e50b5d4ea51b488185038da98e3845dd4681ebc271d6  miekg-dns-v1.1.74/ztypes.go`。
- 复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（清单路径相对 `上游原文/` 解析），或用 Python 读取每一行并对其余列路径计算 `hashlib.sha256` 比对；应得到 90 个文件全部一致、无缺失与多余。本专题构建后已逐项复算，90 项全部一致（清单自身哈希另见上）。本复验只涉及文本比对与哈希计算，不需要也不应安装或运行 Go 工具链或 miekg/dns。
- 本专题共有 11 个自写 Markdown 文件，另有该清单文件；构建与自检脚本位于仓库外工作目录（`sub_dns/` 与工作区 `mdns_*` 临时脚本），不在知识库正文中建立链接。

## 完整文件清单

以下按分组列出全部归档文件，路径相对 `上游原文/`（即 `miekg-dns-v1.1.74/<路径>`），字节与行数按归档文件实际内容统计（行数按 Python `splitlines()` 切分计数）：

### 许可与项目元数据（7 个）

- `miekg-dns-v1.1.74/AUTHORS` — 27 字节 / 1 行
- `miekg-dns-v1.1.74/CONTRIBUTORS` — 150 字节 / 10 行
- `miekg-dns-v1.1.74/COPYRIGHT` — 512 字节 / 9 行
- `miekg-dns-v1.1.74/LICENSE` — 1,568 字节 / 29 行
- `miekg-dns-v1.1.74/README.md` — 7,352 字节 / 214 行
- `miekg-dns-v1.1.74/go.mod` — 283 字节 / 17 行
- `miekg-dns-v1.1.74/go.sum` — 1,244 字节 / 16 行

### 报文解析与编解码源码（22 个）

- `miekg-dns-v1.1.74/acceptfunc.go` — 1,904 字节 / 59 行
- `miekg-dns-v1.1.74/dane.go` — 997 字节 / 43 行
- `miekg-dns-v1.1.74/defaults.go` — 10,928 字节 / 396 行
- `miekg-dns-v1.1.74/dns.go` — 4,449 字节 / 158 行
- `miekg-dns-v1.1.74/duplicate.go` — 953 字节 / 37 行
- `miekg-dns-v1.1.74/edns.go` — 29,676 字节 / 970 行
- `miekg-dns-v1.1.74/format.go` — 2,454 字节 / 93 行
- `miekg-dns-v1.1.74/labels.go` — 4,246 字节 / 212 行
- `miekg-dns-v1.1.74/msg.go` — 33,768 字节 / 1,225 行
- `miekg-dns-v1.1.74/msg_helpers.go` — 22,419 字节 / 834 行
- `miekg-dns-v1.1.74/msg_truncate.go` — 3,478 字节 / 117 行
- `miekg-dns-v1.1.74/privaterr.go` — 3,307 字节 / 113 行
- `miekg-dns-v1.1.74/reverse.go` — 1,479 字节 / 55 行
- `miekg-dns-v1.1.74/sanitize.go` — 2,028 字节 / 86 行
- `miekg-dns-v1.1.74/scan.go` — 32,261 字节 / 1,418 行
- `miekg-dns-v1.1.74/scan_rr.go` — 47,396 字节 / 1,967 行
- `miekg-dns-v1.1.74/smimea.go` — 1,361 字节 / 44 行
- `miekg-dns-v1.1.74/svcb.go` — 27,678 字节 / 969 行
- `miekg-dns-v1.1.74/tlsa.go` — 1,131 字节 / 44 行
- `miekg-dns-v1.1.74/types.go` — 41,065 字节 / 1,712 行
- `miekg-dns-v1.1.74/update.go` — 3,510 字节 / 119 行
- `miekg-dns-v1.1.74/version.go` — 275 字节 / 15 行

### DNSSEC与事务认证源码（9 个）

- `miekg-dns-v1.1.74/dnssec.go` — 18,867 字节 / 749 行
- `miekg-dns-v1.1.74/dnssec_keygen.go` — 3,176 字节 / 139 行
- `miekg-dns-v1.1.74/dnssec_keyscan.go` — 6,345 字节 / 310 行
- `miekg-dns-v1.1.74/dnssec_privkey.go` — 2,325 字节 / 77 行
- `miekg-dns-v1.1.74/hash.go` — 875 字节 / 31 行
- `miekg-dns-v1.1.74/nsecx.go` — 2,442 字节 / 95 行
- `miekg-dns-v1.1.74/sig0.go` — 4,606 字节 / 193 行
- `miekg-dns-v1.1.74/tsig.go` — 12,028 字节 / 456 行
- `miekg-dns-v1.1.74/xfr.go` — 7,572 字节 / 290 行

### 传输服务与客户端源码（8 个）

- `miekg-dns-v1.1.74/client.go` — 14,643 字节 / 469 行
- `miekg-dns-v1.1.74/clientconfig.go` — 3,365 字节 / 135 行
- `miekg-dns-v1.1.74/listen_no_socket_options.go` — 921 字节 / 40 行
- `miekg-dns-v1.1.74/listen_socket_options.go` — 2,177 字节 / 97 行
- `miekg-dns-v1.1.74/serve_mux.go` — 3,449 字节 / 122 行
- `miekg-dns-v1.1.74/server.go` — 23,445 字节 / 860 行
- `miekg-dns-v1.1.74/udp.go` — 3,004 字节 / 103 行
- `miekg-dns-v1.1.74/udp_no_control.go` — 1,207 字节 / 37 行

### 生成器与生成源码（9 个）

- `miekg-dns-v1.1.74/doc.go` — 10,725 字节 / 292 行
- `miekg-dns-v1.1.74/duplicate_generate.go` — 4,369 字节 / 186 行
- `miekg-dns-v1.1.74/fuzz.go` — 552 字节 / 33 行
- `miekg-dns-v1.1.74/generate.go` — 5,014 字节 / 248 行
- `miekg-dns-v1.1.74/msg_generate.go` — 10,835 字节 / 351 行
- `miekg-dns-v1.1.74/types_generate.go` — 9,035 字节 / 332 行
- `miekg-dns-v1.1.74/zduplicate.go` — 22,737 字节 / 1,459 行
- `miekg-dns-v1.1.74/zmsg.go` — 72,472 字节 / 3,077 行
- `miekg-dns-v1.1.74/ztypes.go` — 32,877 字节 / 1,353 行

### 工具包源码（1 个）

- `miekg-dns-v1.1.74/dnsutil/util.go` — 2,515 字节 / 83 行

### 测试源码（34 个）

- `miekg-dns-v1.1.74/acceptfunc_test.go` — 2,900 字节 / 120 行
- `miekg-dns-v1.1.74/client_test.go` — 18,114 字节 / 718 行
- `miekg-dns-v1.1.74/clientconfig_test.go` — 4,631 字节 / 177 行
- `miekg-dns-v1.1.74/dns_bench_test.go` — 9,647 字节 / 370 行
- `miekg-dns-v1.1.74/dns_test.go` — 11,006 字节 / 362 行
- `miekg-dns-v1.1.74/dnssec_test.go` — 33,953 字节 / 980 行
- `miekg-dns-v1.1.74/dnsutil/util_test.go` — 3,987 字节 / 130 行
- `miekg-dns-v1.1.74/duplicate_test.go` — 3,862 字节 / 117 行
- `miekg-dns-v1.1.74/edns_test.go` — 7,134 字节 / 313 行
- `miekg-dns-v1.1.74/example_test.go` — 3,335 字节 / 149 行
- `miekg-dns-v1.1.74/format_test.go` — 279 字节 / 16 行
- `miekg-dns-v1.1.74/fuzz_test.go` — 7,723 字节 / 269 行
- `miekg-dns-v1.1.74/generate_test.go` — 6,952 字节 / 230 行
- `miekg-dns-v1.1.74/issue_test.go` — 1,216 字节 / 44 行
- `miekg-dns-v1.1.74/labels_test.go` — 8,261 字节 / 341 行
- `miekg-dns-v1.1.74/length_test.go` — 20,979 字节 / 517 行
- `miekg-dns-v1.1.74/msg_helpers_test.go` — 14,280 字节 / 593 行
- `miekg-dns-v1.1.74/msg_test.go` — 9,338 字节 / 326 行
- `miekg-dns-v1.1.74/msg_truncate_test.go` — 5,115 字节 / 187 行
- `miekg-dns-v1.1.74/nsecx_test.go` — 4,886 字节 / 170 行
- `miekg-dns-v1.1.74/parse_test.go` — 82,451 字节 / 2,078 行
- `miekg-dns-v1.1.74/privaterr_test.go` — 3,598 字节 / 168 行
- `miekg-dns-v1.1.74/sanitize_test.go` — 2,051 字节 / 75 行
- `miekg-dns-v1.1.74/scan_test.go` — 13,100 字节 / 485 行
- `miekg-dns-v1.1.74/serve_mux_test.go` — 1,667 字节 / 72 行
- `miekg-dns-v1.1.74/server_test.go` — 39,587 字节 / 1,538 行
- `miekg-dns-v1.1.74/sig0_test.go` — 2,276 字节 / 91 行
- `miekg-dns-v1.1.74/svcb_test.go` — 4,016 字节 / 168 行
- `miekg-dns-v1.1.74/tsig_test.go` — 12,308 字节 / 409 行
- `miekg-dns-v1.1.74/types_test.go` — 4,470 字节 / 193 行
- `miekg-dns-v1.1.74/udp_test.go` — 4,543 字节 / 146 行
- `miekg-dns-v1.1.74/update_test.go` — 4,477 字节 / 152 行
- `miekg-dns-v1.1.74/version_test.go` — 180 字节 / 10 行
- `miekg-dns-v1.1.74/xfr_test.go` — 6,059 字节 / 274 行

<!-- kb-navigation:start -->

- [miekg-dns-v1.1.74/](miekg-dns-v1.1.74/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
