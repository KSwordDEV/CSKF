# Linux与内核攻防

本目录汇总 Linux 主机侧「权限提升—进程内存执行—内核观测与对抗—内核模块 rootkit」四条相互衔接的攻击与检测专题。材料以固定提交的上游源码、手册页和脚本原文归档为底座，配套机制拆解、逐段注释和检测映射；读者既可按子方向深入单一机制，也可从文末相邻 Linux 攻击面入口横向查阅主机枚举、具体 CVE 补丁条件、权限边界与日志审计。

- 本页核对日期与证据状态：**2026-12-24，`文档核对`**。目录结构、子文档存在性、行数、链接目标、固定提交、许可与缺口说明均已对照当前磁盘文件与各专题 `上游原文/README.md` 核对；本页未重新编译或运行任何提权脚本、BPF 程序或内核模块。
- 子专题整体证据状态：四个子专题的正文与检测映射均以**静态阅读/源码静态推演**为主，没有在本机或靶机加载 rootkit、注入进程、挂载 eBPF 钩子或验证 Sigma/YARA/Suricata 规则的命中率与误报率。各篇中的「本机实测」栏均明确标为「无」，使用时应把规则方向当作待隔离验证的设计输入。
- 上游许可边界：各子专题 `上游原文/` 内含 GPL-2.0、GPL-3.0、LGPL-2.1、BSD、MIT、Apache-2.0 等多种许可证材料，**上游原文均独立归档，不并入自写 MIT 内容**；各专题目录下的补写正文与注释按本库 MIT 发布，具体许可以各文件头和来源说明为准。

## 目录说明

| 子方向 | 核心问题 | 入口 | 规模与上游原文 |
| --- | --- | --- | --- |
| Linux 提权 | SUID/SGID、文件能力位、sudo 漏洞与配置、cron/systemd、PATH 与 `ld.so` 预加载、可写文件与服务、内核漏洞版本建议器、容器内提权线索 | [Linux提权/README.md](Linux提权/README.md) | 主文 473 行、检测映射 190 行；GTFOBins、linux-exploit-suggester（`VERSION=v1.2`）、PEASS-ng/linPEAS 三部分上游归档 |
| Linux 进程注入与内存执行 | `ptrace` 附加与内存写入权限、`/proc/<pid>/mem` `FOLL_FORCE`、`memfd_create`+`fexecve` 无路径 ELF、`LD_PRELOAD` 符号替换、ulexecve 用户态手工装载 ELF（不经 `execve`） | [Linux进程注入与内存执行/README.md](Linux进程注入与内存执行/README.md) | 主文 275 行、检测映射 209 行；man-pages、Linux v6.12、ulexecve、ptrace-inject、xTap 上游归档 |
| eBPF 监控与内核可见性 | `bpf()` 命令与验证器权限（`CAP_BPF`/`CAP_PERFMON`/`CAP_SYS_ADMIN`、BPF token）、map/ring buffer、BTF/CO-RE；防守侧 kprobe/LSM/tracepoint 观测与攻击侧进程/对象隐藏、`audit` 日志清除、`getdents64` 目录项改写、XDP 触发器 | [eBPF监控与内核可见性/README.md](eBPF监控与内核可见性/README.md) | 主文 437 行、检测映射 194 行；Linux v6.12、libbpf、bcc、cilium/ebpf、Tetragon、falco-rules、bad-bpf、nysm、TripleCross 共 9 个来源归档 |
| 内核模块与 rootkit 分析 | LKM 加载与签名/taint、`/proc/modules` 与 `/sys/module` 读取面、系统调用表/`x64_sys_call` 改写与 CR0.WP、ftrace-hook 防递归挂钩、LKM 隐藏进程/文件/端口与检测盲区；LiME 内存取证与 kmod 用户态路径 | [内核模块与rootkit分析/README.md](内核模块与rootkit分析/README.md) | 主文 487 行、检测映射 137 行；Linux v6.12、Diamorphine、ftrace-hook、LiME、kmod 五个来源归档（`lkmpg` 仅登记未归档） |

## 已有文章与配套材料导航

四个子专题均按「主文拆解 + 检测映射 + 逐段拆解注释 + 上游原文与校验清单 + 参考资料来源说明」组织，直接链接如下：

### 1. Linux 提权

- 导读与范围：[Linux提权/README.md](Linux提权/README.md)
- 机制与源码拆解主文：[机制与源码拆解.md](Linux提权/机制与源码拆解.md)
- 检测映射与规则方向：[检测映射.md](Linux提权/检测映射.md)
- 逐段拆解注释（5 篇）：[拆解注释/README.md](Linux提权/拆解注释/README.md)，覆盖 GTFOBins 条目结构、linPEAS SUID/能力位、sudo 配置与版本检查、cron/systemd/ld.so、漏洞建议器匹配逻辑
- 上游原件与校验：[上游原文/README.md](Linux提权/上游原文/README.md)、[SHA256SUMS.txt](Linux提权/上游原文/SHA256SUMS.txt)（523 个上游文件）
- 库内来源说明：[参考资料/来源说明/红队与对抗/Linux提权.md](../../参考资料/来源说明/红队与对抗/Linux提权.md)

### 2. Linux 进程注入与内存执行

- 导读与范围：[Linux进程注入与内存执行/README.md](Linux进程注入与内存执行/README.md)
- 机制与源码拆解主文：[机制与源码拆解.md](Linux进程注入与内存执行/机制与源码拆解.md)
- 检测映射与规则方向：[检测映射.md](Linux进程注入与内存执行/检测映射.md)
- 逐段拆解注释（3 篇专题注释）：[ptrace-inject 调用与恢复](Linux进程注入与内存执行/拆解注释/ptrace-inject-shellcode调用与恢复.md)、[ulexecve ELF 映射与跳转](Linux进程注入与内存执行/拆解注释/ulexecve-ELF映射与跳转代码.md)、[xTap 符号钩子与重入守护](Linux进程注入与内存执行/拆解注释/xtap-符号钩子与重入守护.md)（目录导航见 [拆解注释/README.md](Linux进程注入与内存执行/拆解注释/README.md)）
- 上游原件与校验：[上游原文/README.md](Linux进程注入与内存执行/上游原文/README.md)、[SHA256SUMS.txt](Linux进程注入与内存执行/上游原文/SHA256SUMS.txt)（41 个归档文件）
- 库内来源说明：[参考资料/来源说明/红队与对抗/Linux进程注入与内存执行.md](../../参考资料/来源说明/红队与对抗/Linux进程注入与内存执行.md)

### 3. eBPF 监控与内核可见性

- 导读与范围：[eBPF监控与内核可见性/README.md](eBPF监控与内核可见性/README.md)
- 机制与源码拆解主文：[机制与源码拆解.md](eBPF监控与内核可见性/机制与源码拆解.md)
- 检测映射与规则方向：[检测映射.md](eBPF监控与内核可见性/检测映射.md)
- 逐段拆解注释（5 篇）：[拆解注释/README.md](eBPF监控与内核可见性/拆解注释/README.md)，覆盖 `bpf()` 系统调用与 ring buffer/bpf_probe_write_user、bad-bpf `pidhide`、nysm 隐藏 BPF 对象与清审计、Tetragon kprobe/LSM 流水线、TripleCross XDP/execve 劫持
- 上游原件与校验：[上游原文/README.md](eBPF监控与内核可见性/上游原文/README.md)、[SHA256SUMS.txt](eBPF监控与内核可见性/上游原文/SHA256SUMS.txt)（82 个归档文件）
- 库内来源说明：[参考资料/来源说明/红队与对抗/eBPF监控与内核可见性.md](../../参考资料/来源说明/红队与对抗/eBPF监控与内核可见性.md)

### 4. 内核模块与 rootkit 分析

- 导读与范围：[内核模块与rootkit分析/README.md](内核模块与rootkit分析/README.md)
- 机制与源码拆解主文：[机制与源码拆解.md](内核模块与rootkit分析/机制与源码拆解.md)
- 检测映射与规则方向：[检测映射.md](内核模块与rootkit分析/检测映射.md)
- 逐段拆解注释（4 篇）：[拆解注释/README.md](内核模块与rootkit分析/拆解注释/README.md)，覆盖 Diamorphine、ftrace-hook、LiME 内存导出、kmod `insmod`/`lsmod` 路径
- 上游原件与校验：[上游原文/README.md](内核模块与rootkit分析/上游原文/README.md)、[SHA256SUMS.txt](内核模块与rootkit分析/上游原文/SHA256SUMS.txt)
- 库内来源说明：[参考资料/来源说明/红队与对抗/内核模块与rootkit分析.md](../../参考资料/来源说明/红队与对抗/内核模块与rootkit分析.md)

## Linux 攻击面与相邻方向链接

以下相对链接目标在 2026-12-24 均已核实存在，按阅读任务分流：

- 上游归属与同级 Linux 入口：本目录位于 [Linux 总目录](../README.md) 下；跨方向的进攻方法与基础设施专题见 [红队与对抗](../../红队与对抗/README.md)（注意：本目录不在 `知识库/红队与对抗/` 物理路径下，子页「相邻目录」中的旧标签错位已在 R-AUDIT-64 更正并登记）。
- 主机枚举与公开漏洞版本条件（与本目录提权篇部分上游重叠，见「缺口与待合并项」）：
  - [Linux攻击面/README.md](../Linux攻击面/README.md)
  - [Linux 内核与本地提权公开漏洞专题](../Linux攻击面/内核漏洞专题/README.md)（Dirty Pipe、PwnKit、overlayfs、io_uring、nftables 版本与补丁条件，R-AUDIT-32）
  - [Linux 主机枚举与发现机制](../Linux攻击面/主机枚举/README.md)（用户/能力位/sudo/服务/定时任务枚举来源与权限要求，R-AUDIT-33）
  - [Linux攻击面/命令卡/](../Linux攻击面/命令卡/README.md)
- 权限边界与加固对照：
  - [Linux权限边界](../权限边界/README.md)（公开导读页；其下详细阅读稿位于 Git 忽略的 `本地阅读/` 目录，按导航生成规则未进入 `Linux/README.md` 公开机器块，边界登记见 [项目文档/目录设计.md 导航同步登记](../../../项目文档/目录设计.md#导航同步与过期说明登记r-audit-64)）
  - [文件权限](../文件权限/README.md)、[进程能力](../进程能力/README.md)、[命名空间](../命名空间/README.md)
  - [主机加固](../主机加固/README.md)、[安全基线](../安全基线/README.md)
- 日志、追踪与服务持久化对照：
  - [审计日志](../审计日志/README.md)、[bpftrace观测](../bpftrace观测/README.md)、[systemd服务](../systemd服务/README.md)
  - [Linux 持久化全景](../../检测响应/持久化与启动链/Linux持久化全景/README.md)（含 kmod man 原文的另一处归档与 systemd/cron/PAM/SSH 启动项）
  - [终端检测机制深挖](../../检测响应/终端检测机制深挖/README.md)、[检测响应总目录](../../检测响应/README.md)

## 缺口与待合并项

1. **现代内核利用缓解与利用原语专章缺失**：现有四篇聚焦配置/权限误用提权面、`ptrace`/memfd/ELF 执行机制、eBPF 与 LKM 挂钩隐藏，未设专章拆解堆喷射/交叉缓存攻击（cross-cache）、slab 隔离与堆保护缓解、KASLR 信息泄漏面、内核 CFI/KCFI、SMEP/SMAP、PTI 与 IBT/影子栈在 Linux 下的攻防边界。库内虽有 `Linux攻击面/内核漏洞专题` 按 CVE 给版本与补丁条件，但通用缓解机制原理与版本演化仍需独立补充。
2. **无靶场实测与误报率数据**：四个专题的 `检测映射.md` 全部来自源码静态推演与公开规则文本，未在指定内核版本（尤其非 6.12 的长期支持发行版内核）验证 `auditd` 字段、tracepoint 可用性、`CONFIG_BPF_LSM`/`CONFIG_BPF_KPROBE_OVERRIDE`/`vm.memfd_noexec` 开关差异以及规则触发率。
3. **rootkit 加载与内核符号/结构差异核对未做**：Diamorphine、ftrace-hook、TripleCross 等样例强依赖内核版本符号、`kallsyms` 可见性与结构偏移；现代发行版 `kptr_restrict`、`dmesg_restrict`、模块签名强制（lockdown）与 Secure Boot 环境下样例能否加载未实测。
4. **eBPF 反隐藏的未核实命名**：任务书提及的「nohide」在公开 eBPF 项目中未找到同名仓库，`eBPF监控与内核可见性/README.md` 已按「不隐藏名单/反隐藏」概念说明并标注待核实，后续若确认具体项目名需补固定提交来源。
5. **只登记未归档的许可边界项**：`sysprog21/lkmpg`（commit `5854698bc4535357d9c40d4eefa5241ef3bd814e`，OSL-3.0）因来源说明认定的非 GPL 兼容与使用场景问题只在来源说明登记、未复制原文；维护者确认许可方案前不应按「漏归档」自动补齐（登记于 R-AUDIT-64）。
6. **上游归档重复与跨目录重叠待维护者去重**：linux-exploit-suggester 与 PEASS-ng/linPEAS 在 `Linux提权` 和 `Linux攻击面/内核漏洞专题`、`Linux攻击面/主机枚举` 中分别归档；Linux v6.12 内核源码片段在三个内核相关子专题各自按需归档。此外 `Linux权限边界/` 下的详细参考页存放在 Git 忽略的 `本地阅读/` 中，按 `generate_navigation` 的公开材料口径不会进入父目录机器导航块，这是公开材料与本地材料隔离的设计结果而非简单漏刷新（登记见 R-AUDIT-64）。

## 来源与许可

- 本 README 为目录导读与索引补写，按本库 **MIT** 许可发布；证据状态 `文档核对`（核对日期 2026-12-24）。子专题上游原文的取得日期均为 **2026-12-20**（各来源说明补充日期以子页文末为准），全部上游原件**独立归档，不并入自写 MIT 内容**，并随附对应 `LICENSE`/`COPYING` 与 `SHA256SUMS.txt`。
- 适用条件：源码行号、默认行为与脚本匹配规则仅对应下表固定提交与 Linux v6.12 内核基线；不同 Linux 发行版内核补丁、LSM 配置（SELinux/AppArmor/Yama）、`sysctl` 开关与能力位配置会改变实际行为，不能把静态描述直接当成目标主机的可利用性或检测生效结论。

| 子专题 | 上游项目与地址 | 固定版本 / commit | 许可（详见各子目录 LICENSE 与来源说明） |
| --- | --- | --- | --- |
| Linux 提权 | GTFOBins（<https://github.com/GTFOBins/GTFOBins.github.io>） | `acd524623f9c406acedd2754ebd9c2431f3675ad` | GPL-3.0（独立归档） |
| Linux 提权 | linux-exploit-suggester（<https://github.com/mzet-/linux-exploit-suggester>） | `ac83741d8fd315ad5b3aae0cb3c32a715edee76a`（`VERSION=v1.2`） | GPL-3.0（独立归档） |
| Linux 提权 | PEASS-ng / linPEAS（<https://github.com/peass-ng/PEASS-ng>） | `4de11b0bfd5fb1d58834172aa95afd2843d3b286` | 子页 README 标 GPL-3.0（上游原文 README 记作 GPL 并附 GPLv3 全文，独立归档） |
| 进程注入 / eBPF / 内核模块 | Linux 内核（<https://github.com/torvalds/linux>） | tag `v6.12`，commit `adc218676eef25575469234709c2d87185ca223a` | GPL-2.0（`.c` 为 GPL-2.0-only/GPL-2.0），UAPI 头为 GPL-2.0 WITH Linux-syscall-note（独立归档） |
| 进程注入 | GNU/Linux man-pages | `dafe817dae080f1b69f427ede6f396190a365fcf` | 按页多许可：GPL-2.0-or-later、GPL-3.0-or-later、Linux-man-pages-copyleft、PUBLIC_DOMAIN（独立归档） |
| 进程注入 | ulexecve（<https://github.com/anvilsecure/ulexecve>） | tag `v1.5`，commit `495f825426478b93ddb337ac0c2ae45de23e1f20` | BSD-3-Clause（独立归档） |
| 进程注入 | ptrace-inject（<https://github.com/Artemis21/ptrace-inject>） | `e11f1bfd2e6114cb71ecd8fcbde2be2f10212f85` | MIT（独立归档） |
| 进程注入 | xTap（<https://github.com/czee/xtap>） | `028f636b9a46ecdd47d3fa32501ea3f82cacf3de` | `MIT OR Apache-2.0 OR Apache-2.0 WITH LLVM-exception`，本次按 MIT 选项保留 `LICENSE-MIT`（独立归档） |
| eBPF 监控 | libbpf（<https://github.com/libbpf/libbpf>） | `cd87fc1534600d92aaaad4b8bc086d0b3b2da4f5` | `LGPL-2.1-only OR BSD-2-Clause`（独立归档） |
| eBPF 监控 | bcc（<https://github.com/iovisor/bcc>） | `f6b1a9e30d72aa0d7d799e21cf897f0dda095fc6` | Apache-2.0（独立归档） |
| eBPF 监控 | cilium/ebpf（<https://github.com/cilium/ebpf>） | `6f2b5e5684f9880e126794b93a59eb275e1d77c0` | MIT（独立归档） |
| eBPF 监控 | Tetragon（<https://github.com/cilium/tetragon>） | `844c66e5e097a2b1410d0a9cf0ff138e3deeb06f` | 仓库 Apache-2.0，所存 BPF 源文件 `GPL-2.0-only OR BSD-2-Clause`（独立归档） |
| eBPF 监控 | falco-rules（<https://github.com/falcosecurity/rules>） | `e7b066bfbc8d81226ca5fa3e95ffd4dee38a2428` | Apache-2.0（独立归档） |
| eBPF 监控 | bad-bpf（<https://github.com/pathtofile/bad-bpf>） | `0fd3cd0bd4f3c1e6488a63d1e273bb7c36fa58d7` | `LICENSE` BSD-3-Clause，BPF 源文件头 `GPL-2.0 OR BSD-3-Clause`（独立归档） |
| eBPF 监控 | nysm（<https://github.com/eeriedusk/nysm>） | `be3971ba1d32e2110af95d47286cdc016c27fe64` | Apache-2.0（独立归档） |
| eBPF 监控 | TripleCross（<https://github.com/h3xduck/TripleCross>） | `d825d4c8c0575ad1cc9e23beab8b2e466a385fab` | GPL-3.0（独立归档） |
| 内核模块 | Diamorphine（<https://github.com/m0nad/Diamorphine>） | `7f0aaf1a60797558330b2a30f45017a255da38ef` | BSD-3-Clause（`LICENSE.txt`）；源码 `MODULE_LICENSE("Dual BSD/GPL")`（独立归档） |
| 内核模块 | LiME（<https://github.com/504ensicsLabs/LiME>） | `7511bffe797df9d87ae4db853ef123745cc5bc2c` | GPL-2.0-only（独立归档） |
| 内核模块 | ftrace-hook（<https://github.com/ilammy/ftrace-hook>） | `ff7bad4cd3de3d5ed8fe2baf8a1676d1cec7b5d8` | GPL-2.0（独立归档） |
| 内核模块 | kmod（<https://github.com/kmod-project/kmod>） | `dfdaf669bf2c432527911341db17dac68c9c2dca` | `COPYING` LGPL-2.1；`tools/*.c` 为 GPL-2.0-or-later（独立归档） |
| 内核模块（仅登记未归档） | lkmpg（<https://github.com/sysprog21/lkmpg>） | `5854698bc4535357d9c40d4eefa5241ef3bd814e` | OSL-3.0，未复制原文（见 [来源说明](../../参考资料/来源说明/红队与对抗/内核模块与rootkit分析.md)） |

<!-- kb-navigation:start -->

- [Linux提权/](Linux提权/README.md)
- [Linux进程注入与内存执行/](Linux进程注入与内存执行/README.md)
- [eBPF监控与内核可见性/](eBPF监控与内核可见性/README.md)
- [内核模块与rootkit分析/](内核模块与rootkit分析/README.md)

<!-- kb-navigation:end -->
