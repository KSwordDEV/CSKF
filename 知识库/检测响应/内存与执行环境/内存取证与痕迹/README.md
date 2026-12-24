# 内存取证与执行痕迹

## 专题范围

本目录把“进程内存里留下了什么”拆成两层：一层是 Windows 对虚拟地址、页保护、驻留和共享的记账，另一层是 Volatility 3 如何把内核结构翻译成可见证据。讨论对象包括虚拟地址描述符（VAD）、页表项（PTE）、进程与句柄、字符串，以及围绕这些对象形成的候选发现逻辑。

重点是 [Windows Malfind 实现](上游原文/volatility3/volatility3/framework/plugins/windows/malware/malfind.py#L17)：它依赖 `_EPROCESS` 的 VAD 树、`PrivateMemory` 与 `Protection` 字段、PTE 的 dirty 位和首 64 字节启发式，因而适合用来解释“为什么一个私有内存区域会被列为可疑”，也暴露出静态取证依赖内核元数据的边界。这里的 `malfind` 是取证插件，不是一个主动扫描器，也不构成“内存中存在注入代码”的结论。

目录同时纳入 Linux 采集工具 AVML 的格式与采集限制，作为镜像输入侧的补充；它不替代 Windows 采集器，也没有与 Volatility 3 联调。检测部分把离线内存证据与在线观测点并列，但只写规则方向和验证设计，不把在线日志等同于内存镜像。

## 目录

| 路径 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 中文机制长文：页状态与保护、VAD 树、Malfind 调用链、隐藏内存、字符串与句柄、版本差异与盲区 |
| [拆解注释/01-malfind候选判定逐函数.md](拆解注释/01-malfind候选判定逐函数.md) | 按实际行号拆解 Malfind 的空区域过滤、候选条件、dirty 页检查、首 64 字节注释和 dump 分支 |
| [拆解注释/02-VAD树保护与脏页.md](拆解注释/02-VAD树保护与脏页.md) | `_MMVAD_SHORT` / `_MMVAD` 的 tag、树遍历、保护映射、VAD dump、intel layer 与 `is_dirty`、PSScan 补充 |
| [拆解注释/03-字符串与句柄痕迹.md](拆解注释/03-字符串与句柄痕迹.md) | `strings` 的偏移格式与反向映射、`handles` 的 Win7 前后对象头定位和类型名恢复 |
| [检测映射.md](检测映射.md) | Sysmon、Windows 审计、ETW、AMSI、auditd、eBPF、网络日志的覆盖、盲区和隔离验证设计 |
| [上游原文/README.md](上游原文/README.md) | 四个固定提交来源、许可、选取范围与校验方法 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 47 个上游文件的 SHA-256 清单 |

## 核心结论（静态阅读所得）

1. `MEM_RESERVE` 只预订虚拟地址空间，`MEM_COMMIT` 才形成可访问的页；提交不等于每页已有物理驻留，访问时才触发物理页分配。因此“镜像中读不到/全为零的已提交页”不能直接当作不存在过内容。
2. `PAGE_EXECUTE_READWRITE` 同时含 `WRITE` 与 `EXECUTE`，会绕过 Malfind 对只读可执行区域的 dirty 页检查；但 `PAGE_EXECUTE_WRITECOPY` 的字符串同样含 `WRITE`，所以仅用字符串包含关系判断“可写可执行”会把写时复制保护一起纳入 `write_exec`。
3. Malfind 的候选集合来自 VAD 树遍历。空的或不可读的 VAD（[vadinfo.py](上游原文/volatility3/volatility3/framework/plugins/windows/vadinfo.py#L115)）被跳过；不在树中的 VAD、无法翻译的页、被分页出去的页，以及退出后不留在 `pslist` 中的进程，都不保证出现在结果里。
4. 首 64 字节的 `MZ` / `55 8b` / `55 48` / `55 89` 只影响 `Notes` 列，不参与候选资格判定。`55 8b` 被上游标签为 `PE header`，静态上更像常见的 x86 函数序言；它只是展示用标签。
5. Malfind 的 `is_vad_empty` 以 4 KiB 页为粒度逐页读；非零即返回 `False`。它不区分合法 JIT / Unity / .NET 生成区，也不确认首地址处是否是可执行代码。RWX、私有且非零的区域本身只能是排队线索。
6. `handles` 先沿 `_HANDLE_TABLE` 的多级表恢复句柄值和对象头，再以 `_OBJECT_HEADER` 的类型索引、`ObTypeIndexTable` 和 Win10 的 cookie 恢复类型名。它证明对象曾被该进程引用，不证明引用仍指向有效内核对象内容。
7. `strings` 插件不扫描镜像；它解析外部 `strings` 的十进制偏移列表，把偏移映射回进程/kernel 归属。本提交的进程侧反向映射存在可疑的键选择与合并粒度：循环遍历映射范围却始终用 `mapped_offset >> 12` 取桶、写入的偏移也是映射段起始 `offset`。它适合作为线索，不能把输出当作逐页精确的进程归属。
8. AVML 是 Linux 用户态采集器，输出 LiME 或 Snappy 压缩的 AVML 块格式；内核 `kernel_lockdown` 开启时无法采集。镜像的完整性还受采集顺序、页重用、零页省略与缺页影响，需要与采集说明一起解释。

## 建议阅读顺序

1. 先读本页与 [机制与源码拆解.md](机制与源码拆解.md) 第 1–4 节，建立“页状态 → VAD → 进程地址层”的对象模型。
2. 沿 [拆解注释/01-malfind候选判定逐函数.md](拆解注释/01-malfind候选判定逐函数.md) 对照 Malfind 源码，再读 [02-VAD树保护与脏页.md](拆解注释/02-VAD树保护与脏页.md) 补齐 VAD 和 PTE 细节。
3. 用 [03-字符串与句柄痕迹.md](拆解注释/03-字符串与句柄痕迹.md) 比较“扫描地址空间得到的内容”与“解析内核记账得到的对象”。
4. 最后读 [检测映射.md](检测映射.md)，把离线候选和在线观测点分开设计验证，先写预期再跑对照。

## 证据状态

截至取得日期 2026-12-20，本目录完成的是**静态阅读与源码分析**。

- 已做：阅读固定提交的 Volatility 3 源码、微软 Win32 / SDK 文档和 AVML 源码；复制原始文件并生成 SHA-256 清单；用 `sha256sum -c` 校验。
- 未做：未安装或导入 Volatility 3，未编译任何上游项目，未执行上游脚本、插件或载荷，未生成或分析任何内存镜像，未运行 AVML 采集，未部署 Sigma / YARA / Suricata 规则，未进行本机动态检测。
- [检测映射.md](检测映射.md) 中“来源报告”指上游源码或文档明确写出的行为，“预期推理”指本目录据此提出的检测/验证设计；没有“本机实测”条目。
- 题目所说“隐藏内存”按取证可见性讨论：树外进程、被摘除节点、缺页/不可读页、未驻留的提交页和扫描粒度漏项，不包含任何规避操作步骤。

## 来源与许可摘要

| 来源目录 | 发布者 / 仓库 | 固定提交 | 许可依据 | 选取重点 |
| --- | --- | --- | --- | --- |
| [上游原文/volatility3/](上游原文/volatility3/) | Volatility Foundation，`VolatilityFoundation/volatility3` | `d65e75a24caed84751a27a2e18c6917b2ea7e09d` | Volatility Software License 1.0（随附 `LICENSE.txt`） | Malfind、VAD、strings、handles、PSScan、ldrmodules、hollowprocesses、相关 symbol/layer |
| [上游原文/microsoft-win32-memory/](上游原文/microsoft-win32-memory/) | Microsoft，`MicrosoftDocs/win32` | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | CC BY 4.0（随附 `LICENSE`） | `desktop-src/Memory` 的页状态、保护常量、DEP、分配与地址空间文档 |
| [上游原文/microsoft-sdk-api-memory/](上游原文/microsoft-sdk-api-memory/) | Microsoft，`MicrosoftDocs/sdk-api` | `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | 文档 CC BY 4.0；`LICENSE-CODE` 为 MIT | `VirtualAlloc`、`VirtualProtect`、`VirtualQuery`、`MapViewOfFile` 与 `MEMORY_BASIC_INFORMATION` |
| [上游原文/microsoft-avml/](上游原文/microsoft-avml/) | Microsoft，`microsoft/avml` | `58cf55cf33d3256a58858c156f0739ded6e8b797` | MIT（随附 `LICENSE`） | 采集说明、`image.rs` 块格式、`acquire.rs` 参数入口 |

Volatility 3 不是 MIT/BSD 许可；其文件受 VSL 1.0 约束，并保留各自文件头版权。VSL 对包含该软件部分的增补/内容有公开源码与许可随附要求。本目录只保存专题相关文件、保留许可原文并标注出处；仓库根目录的原创内容许可不覆盖这些上游文件。复用或再分发时需按各来源随附许可处理。

每个文件的哈希见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)；逐来源说明见 [来源说明：内存取证与痕迹](../../../参考资料/来源说明/红队与对抗/内存取证与痕迹.md)。

## 相邻目录

- 父目录：[内存与执行环境](../README.md)
- 同层：[托管代码执行](../托管代码执行/README.md)、[无文件执行与脚本引擎](../无文件执行与脚本引擎/README.md)、[进程注入家族](../进程注入家族/)、[PE 格式与加载器](../PE格式与加载器/README.md)
- 检测视角：[终端检测机制深挖](../../终端检测机制深挖/README.md)、[检测响应](../../../检测响应/)
- 来源说明：[红队与对抗来源目录](../../../参考资料/来源说明/红队与对抗/)

---

本文为中文补写，整理自本目录所列固定提交的 Volatility 3、Microsoft Win32 / SDK 文档及 AVML 源码；引用文件的版权与许可归各上游作者，详见 [上游原文/README.md](上游原文/README.md) 和 [来源说明](../../../参考资料/来源说明/红队与对抗/内存取证与痕迹.md)。正文许可与仓库原创内容一致；上游原文不作为本文改写。取得日期：2026-12-20。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
