# 上游原文说明：OpenSCAP 1.4.6

本目录是专题 [OpenSCAP 合规扫描与基准评估](../README.md) 的上游原文归档。内容为 GitHub 仓库 `OpenSCAP/openscap` 标签 `1.4.6`（提交 `af8cd99abf97f9f2c3b44378e144e88df634f56d`）的 90 个选定文件，按仓库相对路径原样保存在 `OpenSCAP-1.4.6/` 下，逐字节取自固定提交的 Git blob，未改动任何字符。取得日期 2026-12-21。

## 固定版本与许可

- 上游：<https://github.com/OpenSCAP/openscap>，标签 `1.4.6`，提交 `af8cd99abf97f9f2c3b44378e144e88df634f56d`。`git rev-parse HEAD` 与 `git describe --tags --exact-match HEAD` 均返回该标签与提交。
- 根目录许可：GNU Lesser General Public License Version 2.1。归档随附 `OpenSCAP-1.4.6/COPYING`（GNU Lesser General Public License, Version 2.1, February 1999，26,436 字节、504 行）；根目录另有 `lgpl-2.1.rtf`（49,793 字节）为同一许可的 RTF 副本，因 90 文件归档上限未复制，已在[来源说明](../../../../../参考资料/来源说明/红队与对抗/OpenSCAP合规扫描与基准评估.md)登记。
- 归档同时保留 `OpenSCAP-1.4.6/AUTHORS`（111 行，贡献者名单）、`NEWS`（1,300 行，含 `openscap-1.4.6` 发布条目）、`README.md`（80 行，项目定位与示例命令）与 `docs/manual/manual.adoc`（2,049 行，用户手册），用于核对项目定位、命令语义、校验与远程资源说明。
- 上游代码、脚本与文档保持原样；本专题补写的机制主文、五篇逐段注释、索引、检测映射、本 README 与来源说明另页保存，不改动上游文件。上游代码的 LGPL-2.1 条款与本库自写 Markdown 的 MIT 约定分别适用，详见[来源说明](../../../../../参考资料/来源说明/红队与对抗/OpenSCAP合规扫描与基准评估.md)。

## 选取与排除

- 选取原则：围绕“CLI 分发与退出码 → 文档载入/类型与版本识别/校验/签名 → XCCDF 模型、会话、策略与修复 → CPE 适用性 → OVAL 定义模型、结果比较与存在性语义 → 探针会话、SEAP 与典型探针 → SDS/SCE/报告与包装脚本”这条主线，选取直接参与这些机制的原始源码、脚本、手册与许可，共 90 个文件（专题归档规模上限），全部小于 5 MB。
- 已选并归档（90 个）：
  - 根目录、许可与手册（5 个）：`AUTHORS`、`COPYING`、`NEWS`、`README.md`、`docs/manual/manual.adoc`；
  - CLI 与 man 页（9 个）：`utils/oscap.c`、`oscap-tool.c`、`oscap-tool.h`、`oscap-xccdf.c`、`oscap-oval.c`、`oscap-ds.c`、`oscap-cpe.c`、`oscap-info.c`、`oscap.8`；
  - 文档抽象与校验（8 个）：`src/source/oscap_source.c`、`src/source/public/oscap_source.h`、`doc_type.c`、`validate.c`、`schematron.c`、`signature.c`、`xslt.c`、`bz2.c`；
  - XCCDF 模型与结果（10 个）：`src/XCCDF/` 下 `benchmark.c`、`elements.c`、`item.c`、`profile.c`、`resolve.c`、`result.c`、`result_scoring.c`、`rule.c`、`tailoring.c`、`value.c`；
  - XCCDF 会话、策略与修复（9 个）：`src/XCCDF/xccdf_session.c`、`src/XCCDF_POLICY/` 下 `xccdf_policy.c`、`xccdf_policy_engine.c`、`xccdf_policy_model.c`、`xccdf_policy_resolve.c`、`xccdf_policy_substitute.c`、`xccdf_policy_remediate.c`、`check_engine_plugin.c`、`reporter.c`；
  - CPE、数据流与 SCE（7 个）：`src/CPE/` 下 `cpedict.c`、`cpelang.c`、`cpe_session.c`、`cpename.c`；`src/DS/` 下 `sds.c`、`ds_sds_session.c`；`src/SCE/sce_engine.c`；
  - OVAL 模型、会话与探针会话（12 个）：`src/OVAL/` 顶层 `oval_defModel.c`、`oval_parser.c`、`oval_definition.c`、`oval_test.c`、`oval_object.c`、`oval_state.c`、`oval_criteriaNode.c`、`oval_variable.c`、`oval_session.c`、`oval_agent.c`、`oval_probe.c`、`oval_probe_session.c`；
  - SEAP 与探针公共框架（10 个）：`src/OVAL/probes/SEAP/` 下 `seap.c`、`seap-packet.c`、`seap-message.c`、`sexp-manip.c`、`sexp-output.c`；`src/OVAL/probes/probe/` 下 `probe_main.c`、`worker.c`、`entcmp.c`；`src/OVAL/probes/` 下 `probe-api.c`、`probe-table.c`；
  - OVAL 结果比较与求值（7 个）：`src/OVAL/results/` 下 `oval_resultTest.c`、`oval_resultDefinition.c`、`oval_resultCriteriaNode.c`、`oval_status_counter.c`、`oval_cmp.c`、`oval_cmp_basic.c`、`oval_cmp_evr_string.c`；
  - 典型探针（10 个）：`src/OVAL/probes/independent/` 下 `textfilecontent54_probe.c`、`xmlfilecontent_probe.c`；`src/OVAL/probes/unix/` 下 `file_probe.c`、`process58_probe.c`、`sysctl_probe.c`、`uname_probe.c`；`src/OVAL/probes/unix/linux/` 下 `rpminfo_probe.c`、`rpmverify_probe.c`、`rpmverifyfile_probe.c`、`dpkginfo_probe.c`；
  - 远程与容器包装、探针扩展（3 个）：`utils/oscap-ssh`、`utils/oscap-docker.in`、`src/OVAL/oval_probe_ext.c`。
- 未选、仅登记未复制（详见[来源说明](../../../../../参考资料/来源说明/红队与对抗/OpenSCAP合规扫描与基准评估.md)）：仓库其余目录与命令（`src/` 其余模块与全部探针、`utils/` 其余脚本如 `oscap-im`、`oscap-podman`、`oscap-vm`、`oscap-chroot`、`oscap-run-sce-script`、`src/DS/ds_rds_session.c` 等结果数据流实现、`src/CVE/`、`src/OCIL/`、`swig/`、`tests/`、`schemas/`、`xsl/`、`cpe/`、`docs/` 其余部分、`CMakeLists.txt` 与构建/打包/CI 配置、`lgpl-2.1.rtf`、打包与发布脚本等）；生成物与二进制文件；第三方依赖（libxml2、libxslt、xmlsec、OpenSSL、rpm、dpkg、pcre2、libcurl、pthread 等）；远端 SCAP 内容与数据流 URL。测试、夹具、生成物与超限文件均未复制。
- 特别说明：所有归档文件均通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库直接读取，而不是复制工作区文件，以避免宿主换行设置将 LF 转成 CRLF 造成字节差异；归档后逐文件计算 SHA-256 并与源克隆对象比对一致。

## 分组体量

共 11 个分组、90 个文件、1,892,165 字节、56,257 行；单文件最大为 `src/XCCDF_POLICY/xccdf_policy.c`（94,372 字节，2,421 行），全部文件均小于 5 MB。

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录、许可与手册 | 5 | 179,195 | 4,044 |
| CLI 与 man 页（utils/ 除包装脚本） | 9 | 203,725 | 5,654 |
| 文档抽象与校验（src/source/） | 8 | 94,825 | 2,554 |
| XCCDF 模型与结果（src/XCCDF/ 除 xccdf_session.c） | 10 | 293,018 | 8,111 |
| XCCDF 会话、策略与修复（xccdf_session.c、src/XCCDF_POLICY/） | 9 | 272,072 | 7,592 |
| CPE、数据流与 SCE（src/CPE、src/DS、src/SCE） | 7 | 113,954 | 3,763 |
| OVAL 模型、会话与探针会话（src/OVAL/ 顶层） | 12 | 200,904 | 6,264 |
| SEAP 与探针公共框架（src/OVAL/probes/ 公共层） | 10 | 230,047 | 8,537 |
| OVAL 结果比较与求值（src/OVAL/results/） | 7 | 123,668 | 3,521 |
| 典型探针（independent、unix、unix/linux） | 10 | 134,070 | 4,729 |
| 远程与容器包装、探针扩展 | 3 | 46,687 | 1,488 |
| 合计 | 90 | 1,892,165 | 56,257 |

## 校验文件说明

- 本目录的 `SHA256SUMS.txt` 共 90 行，每行格式为 `<64 位小写十六进制 hash><两个空格>OpenSCAP-1.4.6/<相对路径>`，按路径字典序排序；它列出 `OpenSCAP-1.4.6/` 下全部 90 个归档文件的 SHA-256，不包含本 README 与校验文件自身。
- `SHA256SUMS.txt` 自身为 UTF-8 无 BOM、LF 换行，其 SHA-256 为 `b09180edcefc0e30c907b35ca139d939ea754a50c2658e8d1474701325fe787d`（校验清单自身时请单独复算，不要把该值写入清单本身）。
- 复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（清单路径相对 `上游原文/` 解析），或用 Python 读取每一行并对其余列路径计算 `hashlib.sha256` 比对；应得到 90 个文件全部一致、无缺失与多余。本专题构建后已逐项复算，90 项全部一致（清单自身哈希另见上）。
- 本专题共有 11 个自写 Markdown 文件，另有该清单文件；构建与自检脚本位于仓库外工作目录，不在知识库正文中建立链接。

## 完整文件清单

以下按分组列出全部归档文件，路径相对 `上游原文/`（即 `OpenSCAP-1.4.6/<路径>`），字节与行数按归档文件实际内容统计（行数按 Python `splitlines()` 切分计数）：

### 根目录、许可与手册（5 个）

- `OpenSCAP-1.4.6/AUTHORS` — 4,183 字节 / 111 行
- `OpenSCAP-1.4.6/COPYING` — 26,436 字节 / 504 行
- `OpenSCAP-1.4.6/NEWS` — 57,498 字节 / 1,300 行
- `OpenSCAP-1.4.6/README.md` — 3,754 字节 / 80 行
- `OpenSCAP-1.4.6/docs/manual/manual.adoc` — 87,324 字节 / 2,049 行

### CLI 与 man 页（utils/ 除包装脚本）（9 个）

- `OpenSCAP-1.4.6/utils/oscap-cpe.c` — 7,007 字节 / 235 行
- `OpenSCAP-1.4.6/utils/oscap-ds.c` — 13,425 字节 / 460 行
- `OpenSCAP-1.4.6/utils/oscap-info.c` — 41,267 字节 / 1,143 行
- `OpenSCAP-1.4.6/utils/oscap-oval.c` — 29,837 字节 / 838 行
- `OpenSCAP-1.4.6/utils/oscap-tool.c` — 12,267 字节 / 430 行
- `OpenSCAP-1.4.6/utils/oscap-tool.h` — 6,240 字节 / 222 行
- `OpenSCAP-1.4.6/utils/oscap-xccdf.c` — 58,597 字节 / 1,503 行
- `OpenSCAP-1.4.6/utils/oscap.8` — 28,809 字节 / 623 行
- `OpenSCAP-1.4.6/utils/oscap.c` — 6,276 字节 / 200 行

### 文档抽象与校验（src/source/）（8 个）

- `OpenSCAP-1.4.6/src/source/bz2.c` — 5,769 字节 / 220 行
- `OpenSCAP-1.4.6/src/source/doc_type.c` — 3,268 字节 / 93 行
- `OpenSCAP-1.4.6/src/source/oscap_source.c` — 16,332 字节 / 485 行
- `OpenSCAP-1.4.6/src/source/public/oscap_source.h` — 7,197 字节 / 191 行
- `OpenSCAP-1.4.6/src/source/schematron.c` — 33,374 字节 / 740 行
- `OpenSCAP-1.4.6/src/source/signature.c` — 10,693 字节 / 342 行
- `OpenSCAP-1.4.6/src/source/validate.c` — 11,675 字节 / 260 行
- `OpenSCAP-1.4.6/src/source/xslt.c` — 6,517 字节 / 223 行

### XCCDF 模型与结果（src/XCCDF/ 除 xccdf_session.c）（10 个）

- `OpenSCAP-1.4.6/src/XCCDF/benchmark.c` — 32,961 字节 / 928 行
- `OpenSCAP-1.4.6/src/XCCDF/elements.c` — 16,653 字节 / 466 行
- `OpenSCAP-1.4.6/src/XCCDF/item.c` — 53,381 字节 / 1,374 行
- `OpenSCAP-1.4.6/src/XCCDF/profile.c` — 18,963 字节 / 522 行
- `OpenSCAP-1.4.6/src/XCCDF/resolve.c` — 19,979 字节 / 468 行
- `OpenSCAP-1.4.6/src/XCCDF/result.c` — 67,567 字节 / 1,899 行
- `OpenSCAP-1.4.6/src/XCCDF/result_scoring.c` — 9,817 字节 / 303 行
- `OpenSCAP-1.4.6/src/XCCDF/rule.c` — 40,447 字节 / 1,202 行
- `OpenSCAP-1.4.6/src/XCCDF/tailoring.c` — 15,416 字节 / 492 行
- `OpenSCAP-1.4.6/src/XCCDF/value.c` — 17,834 字节 / 457 行

### XCCDF 会话、策略与修复（xccdf_session.c、src/XCCDF_POLICY/）（9 个）

- `OpenSCAP-1.4.6/src/XCCDF/xccdf_session.c` — 73,180 字节 / 2,083 行
- `OpenSCAP-1.4.6/src/XCCDF_POLICY/check_engine_plugin.c` — 6,355 字节 / 215 行
- `OpenSCAP-1.4.6/src/XCCDF_POLICY/reporter.c` — 1,644 字节 / 51 行
- `OpenSCAP-1.4.6/src/XCCDF_POLICY/xccdf_policy.c` — 94,372 字节 / 2,421 行
- `OpenSCAP-1.4.6/src/XCCDF_POLICY/xccdf_policy_engine.c` — 2,977 字节 / 77 行
- `OpenSCAP-1.4.6/src/XCCDF_POLICY/xccdf_policy_model.c` — 6,009 字节 / 175 行
- `OpenSCAP-1.4.6/src/XCCDF_POLICY/xccdf_policy_remediate.c` — 72,530 字节 / 2,155 行
- `OpenSCAP-1.4.6/src/XCCDF_POLICY/xccdf_policy_resolve.c` — 6,479 字节 / 190 行
- `OpenSCAP-1.4.6/src/XCCDF_POLICY/xccdf_policy_substitute.c` — 8,526 字节 / 225 行

### CPE、数据流与 SCE（src/CPE、src/DS、src/SCE）（7 个）

- `OpenSCAP-1.4.6/src/CPE/cpe_session.c` — 6,442 字节 / 172 行
- `OpenSCAP-1.4.6/src/CPE/cpedict.c` — 6,307 字节 / 218 行
- `OpenSCAP-1.4.6/src/CPE/cpelang.c` — 3,684 字节 / 132 行
- `OpenSCAP-1.4.6/src/CPE/cpename.c` — 18,502 字节 / 747 行
- `OpenSCAP-1.4.6/src/DS/ds_sds_session.c` — 14,134 字节 / 385 行
- `OpenSCAP-1.4.6/src/DS/sds.c` — 43,659 字节 / 1,377 行
- `OpenSCAP-1.4.6/src/SCE/sce_engine.c` — 21,226 字节 / 732 行

### OVAL 模型、会话与探针会话（src/OVAL/ 顶层）（12 个）

- `OpenSCAP-1.4.6/src/OVAL/oval_agent.c` — 24,209 字节 / 686 行
- `OpenSCAP-1.4.6/src/OVAL/oval_criteriaNode.c` — 17,474 字节 / 514 行
- `OpenSCAP-1.4.6/src/OVAL/oval_defModel.c` — 21,685 字节 / 636 行
- `OpenSCAP-1.4.6/src/OVAL/oval_definition.c` — 18,902 字节 / 550 行
- `OpenSCAP-1.4.6/src/OVAL/oval_object.c` — 14,917 字节 / 477 行
- `OpenSCAP-1.4.6/src/OVAL/oval_parser.c` — 7,203 字节 / 238 行
- `OpenSCAP-1.4.6/src/OVAL/oval_probe.c` — 8,239 字节 / 274 行
- `OpenSCAP-1.4.6/src/OVAL/oval_probe_session.c` — 6,392 字节 / 225 行
- `OpenSCAP-1.4.6/src/OVAL/oval_session.c` — 14,090 字节 / 486 行
- `OpenSCAP-1.4.6/src/OVAL/oval_state.c` — 12,038 字节 / 390 行
- `OpenSCAP-1.4.6/src/OVAL/oval_test.c` — 15,166 字节 / 517 行
- `OpenSCAP-1.4.6/src/OVAL/oval_variable.c` — 40,589 字节 / 1,271 行

### SEAP 与探针公共框架（src/OVAL/probes/ 公共层）（10 个）

- `OpenSCAP-1.4.6/src/OVAL/probes/SEAP/seap-message.c` — 3,805 字节 / 149 行
- `OpenSCAP-1.4.6/src/OVAL/probes/SEAP/seap-packet.c` — 27,516 字节 / 902 行
- `OpenSCAP-1.4.6/src/OVAL/probes/SEAP/seap.c` — 16,000 字节 / 624 行
- `OpenSCAP-1.4.6/src/OVAL/probes/SEAP/sexp-manip.c` — 51,950 字节 / 2,049 行
- `OpenSCAP-1.4.6/src/OVAL/probes/SEAP/sexp-output.c` — 11,891 字节 / 301 行
- `OpenSCAP-1.4.6/src/OVAL/probes/probe-api.c` — 42,979 字节 / 1,844 行
- `OpenSCAP-1.4.6/src/OVAL/probes/probe-table.c` — 14,513 字节 / 445 行
- `OpenSCAP-1.4.6/src/OVAL/probes/probe/entcmp.c` — 18,757 字节 / 685 行
- `OpenSCAP-1.4.6/src/OVAL/probes/probe/probe_main.c` — 7,407 字节 / 273 行
- `OpenSCAP-1.4.6/src/OVAL/probes/probe/worker.c` — 35,229 字节 / 1,265 行

### OVAL 结果比较与求值（src/OVAL/results/）（7 个）

- `OpenSCAP-1.4.6/src/OVAL/results/oval_cmp.c` — 5,424 字节 / 163 行
- `OpenSCAP-1.4.6/src/OVAL/results/oval_cmp_basic.c` — 6,590 字节 / 186 行
- `OpenSCAP-1.4.6/src/OVAL/results/oval_cmp_evr_string.c` — 14,332 字节 / 532 行
- `OpenSCAP-1.4.6/src/OVAL/results/oval_resultCriteriaNode.c` — 25,575 字节 / 696 行
- `OpenSCAP-1.4.6/src/OVAL/results/oval_resultDefinition.c` — 14,430 字节 / 366 行
- `OpenSCAP-1.4.6/src/OVAL/results/oval_resultTest.c` — 51,331 字节 / 1,428 行
- `OpenSCAP-1.4.6/src/OVAL/results/oval_status_counter.c` — 5,986 字节 / 150 行

### 典型探针（independent、unix、unix/linux）（10 个）

- `OpenSCAP-1.4.6/src/OVAL/probes/independent/textfilecontent54_probe.c` — 12,314 字节 / 414 行
- `OpenSCAP-1.4.6/src/OVAL/probes/independent/xmlfilecontent_probe.c` — 11,270 字节 / 414 行
- `OpenSCAP-1.4.6/src/OVAL/probes/unix/file_probe.c` — 15,471 字节 / 547 行
- `OpenSCAP-1.4.6/src/OVAL/probes/unix/linux/dpkginfo_probe.c` — 4,826 字节 / 166 行
- `OpenSCAP-1.4.6/src/OVAL/probes/unix/linux/rpminfo_probe.c` — 16,054 字节 / 572 行
- `OpenSCAP-1.4.6/src/OVAL/probes/unix/linux/rpmverify_probe.c` — 13,512 字节 / 419 行
- `OpenSCAP-1.4.6/src/OVAL/probes/unix/linux/rpmverifyfile_probe.c` — 16,521 字节 / 577 行
- `OpenSCAP-1.4.6/src/OVAL/probes/unix/process58_probe.c` — 21,361 字节 / 863 行
- `OpenSCAP-1.4.6/src/OVAL/probes/unix/sysctl_probe.c` — 20,117 字节 / 665 行
- `OpenSCAP-1.4.6/src/OVAL/probes/unix/uname_probe.c` — 2,624 字节 / 92 行

### 远程与容器包装、探针扩展（3 个）

- `OpenSCAP-1.4.6/src/OVAL/oval_probe_ext.c` — 29,614 字节 / 1,048 行
- `OpenSCAP-1.4.6/utils/oscap-docker.in` — 3,730 字节 / 96 行
- `OpenSCAP-1.4.6/utils/oscap-ssh` — 13,343 字节 / 344 行

## 引用与未执行声明

- 需要按行号核对源码时，从 `OpenSCAP-1.4.6/<路径>` 打开对应归档文件；专题主文、五篇注释与检测映射中的行号均以本固定提交为准。归档只包含选定的 90 个文件，未归档模块内部实现与行号不在本专题结论范围内。
- 本目录仅做静态阅读、静态源码与文档归档，没有安装、编译、构建或运行 OpenSCAP、`oscap`、探针、SCE、XSLT、修复脚本、`oscap-ssh`、`oscap-docker` 或任何校验/测试/扫描命令，未执行、未实测任何 OpenSCAP 命令或依赖，也没有从上游内容 URL 下载任何远端资源。本 README 与 `SHA256SUMS.txt` 的核对仅为文件字节与 SHA-256 计算。

<!-- kb-navigation:start -->

- [OpenSCAP-1.4.6/](OpenSCAP-1.4.6/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
