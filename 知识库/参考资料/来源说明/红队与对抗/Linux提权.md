# Linux 提权：来源说明

本说明对应专题 [Linux 提权](../../../红队与对抗/Linux与内核攻防/Linux提权/README.md)。归档取得日期统一记为 2026-12-20，本说明整理日期 2026-12-21。所有上游原文以固定提交克隆后按选定范围复制到专题的 `上游原文/` 目录，未改动文件内容；本专题的补写文字另存为独立 Markdown 文件。

## 1. 已归档并复制全文来源

| 上游 | 发布者 | 固定提交 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| GTFOBins/GTFOBins.github.io | GTFOBins 维护者（<https://github.com/GTFOBins/GTFOBins.github.io>） | `acd524623f9c406acedd2754ebd9c2431f3675ad` | GPL-3.0（`上游原文/gtfobins/LICENSE`） | [gtfobins](../../../../知识库/红队与对抗/Linux与内核攻防/Linux提权/上游原文/gtfobins/) | `_gtfobins/` 全部 478 个条目文件、`README.md`、`scope.md`、`api.json`、`mitre.json`、`LICENSE` |
| mzet-/linux-exploit-suggester | mzet-（<https://github.com/mzet-/linux-exploit-suggester>） | `ac83741d8fd315ad5b3aae0cb3c32a715edee76a` | GPL-3.0（`上游原文/les/LICENSE`） | [les](../../../../知识库/红队与对抗/Linux与内核攻防/Linux提权/上游原文/les/) | `linux-exploit-suggester.sh`（`VERSION=v1.2`）、`README.md`、`CHANGELOG`、`LICENSE` |
| peass-ng/PEASS-ng | PEASS-ng 维护者（<https://github.com/peass-ng/PEASS-ng>） | `4de11b0bfd5fb1d58834172aa95afd2843d3b286` | GPL-3.0（`上游原文/peass/LICENSE`） | [peass](../../../../知识库/红队与对抗/Linux与内核攻防/Linux提权/上游原文/peass/) | `linPEAS/README.md`、`linPEAS/builder/linpeas_parts/` 下 34 个文件（清单见 [上游原文/README.md](../../../../知识库/红队与对抗/Linux与内核攻防/Linux提权/上游原文/README.md)）、`LICENSE` |

说明：

- 三个仓库都在克隆后以 `git rev-parse HEAD` 记录固定提交；克隆使用 `git clone --depth 1 --filter=blob:none --sparse`（或等效的浅克隆），再从工作树中按上述范围复制文件。归档文件的路径保持上游相对路径（如 `gtfobins/_gtfobins/sudo`、`peass/linPEAS/builder/linpeas_parts/8_interesting_perms_files/1_SUID.sh`）。
- 三个仓库的 LICENSE 原文均保留在各自目录下。GTFOBins、linux-exploit-suggester、PEASS-ng 均为 GPL-3.0，本库对上游原文未作改动，引用时保持许可与出处。
- PEASS-ng 只选取与本专题机制相关的 linPEAS builder 片段（SUID/SGID/能力位、sudo、cron、systemd、ld.so、PATH、容器、内核 CVE 注册表与变量），未复制整个仓库（`linPEAS/linpeas.sh` 的生成产物、测试、图片、Windows 部分均未取）。
- 归档后如需复核提交，可对上游仓库执行 `git ls-remote <url> HEAD` 并核对上述哈希是否仍指向同一提交。

## 2. 仅登记、未复制的来源

| 上游 | 固定提交/版本 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| exploitdb（Exploit-DB）具体 PoC 代码 | 未固定 | 版权与体积；本专题只做机制说明，不复制利用代码 | 机制文中以 CVE 编号与公开分析文章引用 |
| Qualys 的 Baron Samedit 分析文章、PwnKit 分析文章 | 未固定（URL 引用） | 第三方文章版权，未取得复制许可 | 仅链接引用（见机制文 §4.3、§4.4） |
| PEASS-ng 其余文件（其他 linPEAS 脚本、tests、图片、winPEAS 等） | 同 PEASS-ng 提交 | 与本专题机制无关；控制总量 | 不复制，[上游原文/README.md](../../../../知识库/红队与对抗/Linux与内核攻防/Linux提权/上游原文/README.md) 的排除范围中列明 |
| GTFOBins 站点构建脚本与网站页面（Jekyll 模板、`_layouts` 等） | 同 GTFOBins 提交 | 站点生成物，非条目数据 | 不复制 |

本专题未复制任何漏洞利用代码、未下载任何二进制载荷。

## 3. 取得方式与选定范围

- 取得方式：在 `work/redteam/g1-linux-privesc/tmp/` 下对三个仓库各做一次浅克隆，记录 `git rev-parse HEAD` 与提交日期，然后按第 1 节的范围复制到 `知识库/红队与对抗/Linux与内核攻防/Linux提权/上游原文/`，保留各仓库 `LICENSE`。
- 复制后计算 `SHA256SUMS.txt`（相对 `上游原文/` 目录，格式 `hash  ./相对路径`），逐条复验；复验结果见第 4 节。
- 读取方式：只对复制后的文件做静态阅读（读脚本文本、YAML 条目），未执行任何上游脚本。
- 临时克隆目录：`work/redteam/g1-linux-privesc/tmp/` 已在归档与校验完成后清理；清理记录见工作包 handoff（`work/redteam/g1-linux-privesc/handoff.md`，不属知识库正文）。

## 4. 校验清单

- 上游原文文件数：523（不含 `上游原文/README.md` 与 `上游原文/SHA256SUMS.txt`），总 982,921 字节；其中 GTFOBins 483 个、linux-exploit-suggester 4 个、PEASS-ng 36 个。
- `SHA256SUMS.txt` 共 523 条，每条一行，路径相对 `上游原文/`；在 `上游原文/` 目录下用 `sha256sum -c SHA256SUMS.txt` 复验（Windows 环境以 PowerShell 等效逐文件计算 `Get-FileHash -Algorithm SHA256` 复验：523 条全部 OK，0 条不匹配）。
- 校验范围**不包含**本专题的派生文档（`README.md`、`机制与源码拆解.md`、`检测映射.md`、`拆解注释/*.md`）以及 `上游原文/README.md`、`上游原文/SHA256SUMS.txt` 自身。
- 最大单文件：`peass/linPEAS/builder/linpeas_parts/6_users_information/7_Sudo_l.sh`，169,993 字节，低于单文件 5 MB 上限；上游原文合计不足 1 MB，专题总量未超 30 MB。

## 5. 许可与分发边界

- GTFOBins、linux-exploit-suggester、PEASS-ng 均为 GPL-3.0；上游原文原样保留，包含各自的 `LICENSE`。分发与再利用须遵守 GPL-3.0（保留版权声明与许可文本，修改需标注）。
- 本专题补写的 Markdown（机制文、拆解注释、检测映射、README）按项目约定采用 MIT，与上游原文的许可分开声明。
- 未复制任何利用代码或二进制载荷；机制文中出现的命令片段来自上游原文的引用或公开分析文章，只作说明用途，未在目标系统上执行。

## 6. 未执行声明

归档、校验与全部文档写作均为静态操作：未运行 GTFOBins 条目中的命令，未运行 linPEAS/les 的任何选项，未在 Linux 主机或容器中验证任何检测规则或提权路径，未编译或运行任何漏洞利用代码。检测映射中的 auditd/Sigma/YARA 方向未经测试环境验证。

## 7. 已知缺口

- 未取得或在库内保留 exploitdb 的 PoC 源码；如需对照，应另行取得并遵守其许可。
- CVE-2021-3156、CVE-2021-4034 的机理描述来自公开分析文章，本专题没有独立复核其技术细节。
- PEASS-ng 只选取了 linPEAS builder 的部分脚本；`linpeas_parts` 中另一些 parts（如 `2_container` 的其余脚本、`3_system_information`、`9_interesting_files` 等）未纳入，机制文对它们的引用以 linPEAS 公开仓库为准。
- 上游提交日期较新（PEASS-ng 2026-12-16），之后若有更新未纳入本专题。
- `上游原文/SHA256SUMS.txt` 的正式复验命令 `sha256sum -c` 需在含 GNU coreutils 的环境执行；本次在 Windows 上用 PowerShell 等效计算完成，未在本机跑 `sha256sum`。
