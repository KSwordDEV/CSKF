# TUF 元数据验证与更新边界

本专题以开源 Python 参考实现 python-tuf 的固定标签 `v7.0.1` 为样本，拆解 TUF 客户端“从预先交付的受信任根出发，逐步验证并固化根、时间戳、快照、目标与委托目标元数据”的完整边界：元数据字段与规范版本约束、角色密钥与阈值验签、根轮换的旧根/新根双阈值与逐版本要求、委托路径与哈希分桶匹配、可信元数据集合的加载顺序与中间元数据规则、时间戳/快照/目标三层回滚防护、`Updater` 的缓存读写与先验签后写盘、委托图先序深度优先遍历与上限、下载器异常映射与长度上限、仓库维护抽象的快照/时间戳更新判据、`verify_release` 发布产物校验，以及示例、测试模拟器、元数据样本、异常日志线索、版本演进与安全评估。固定版本为 GitHub 仓库 `theupdateframework/python-tuf` 的 annotated 标签 `v7.0.1`（标签对象 `c162c6113b90e26f6bffc81c59310384d68dcdd2`，解引用提交 `49eb1da48c58cf0cbb0f2e490f7ad39fbd8c1f15`），归档 90 个上游文件共 654,036 字节、16,710 行，许可为 `MIT OR Apache-2.0` 双许可。全部内容来自静态阅读与文本分析，未安装、未编译、未启动或执行 python-tuf、securesystemslib、urllib3、requests、任何依赖、示例、测试、发布脚本、服务或网络请求；所有机制结论与运行时推演均未执行、未实测。文中源码行号均相对 `上游原文/python-tuf-v7.0.1/` 下固定提交文件。

## 目录

| 文件 | 内容 |
| --- | --- |
| [README.md](README.md) | 本页：专题定位、固定版本元数据、核心机制摘要、目录文件表、建议阅读顺序、证据状态、来源与许可摘要、相邻目录与出处 |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（16 章）：固定版本与静态边界、归档取舍与总体架构、元数据模型与序列化、阈值验签/根轮换/委托路径、长度哈希校验、可信元数据集合与中间元数据、逐角色回滚防护、Updater 工作流与缓存、下载器与代理、Repository 与快照/时间戳维护、verify_release、示例与模拟器、测试与样本、异常日志/版本演进、安全评估/设计文档/静态差异、检测衔接/已知缺口/边界/复验 |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、核心日志/结果/文件/网络证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [拆解注释/README.md](拆解注释/README.md) | 五篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、使用说明与复验方法；合计 130 处节选、覆盖 53 个不同归档文件 |
| [拆解注释/01-元数据模型签名阈值与路径委托注释.md](拆解注释/01-元数据模型签名阈值与路径委托注释.md) | 28 处节选，覆盖 `tuf/api/_payload.py`、`tuf/api/metadata.py`、`tuf/api/serialization/json.py`：`Signed`/`Metadata` 公共字段、`Root` 角色阈值、`TargetFile`/`MetaFile`、`DelegatedRole` 路径与哈希前缀、`SuccinctRoles`、规范 JSON 序列化 |
| [拆解注释/02-可信元数据更新回滚防护与更新器工作流注释.md](拆解注释/02-可信元数据更新回滚防护与更新器工作流注释.md) | 24 处节选，覆盖 `trusted_metadata_set.py`、`config.py`、`updater.py`：可信集合加载顺序与关系对、时间戳/快照/目标回滚防护、配置默认值、`Updater` 初始化与刷新、缓存与原子写入、根轮换上限、委托图遍历 |
| [拆解注释/03-下载器仓库发布与校验脚本注释.md](拆解注释/03-下载器仓库发布与校验脚本注释.md) | 24 处节选，覆盖 `tuf/__init__.py`、`tuf/ngclient/README.md`、`fetcher.py`、`urllib3_fetcher.py`、`requests_fetcher.py`、`tuf/repository/_repository.py`、`verify_release` 与包入口文件：下载抽象与异常映射、仓库快照/时间戳维护、发布校验脚本深比较 |
| [拆解注释/04-示例测试模拟器与元数据样本注释.md](拆解注释/04-示例测试模拟器与元数据样本注释.md) | 26 处节选，覆盖客户端/仓库/上传器/手工仓库示例、`RepositorySimulator`、仓库样本 `targets.json`、可信集合与顶层更新测试、密钥轮换、共享委托图、目标缓存、API 与序列化测试 |
| [拆解注释/05-许可依赖发布文档与安全评估注释.md](拆解注释/05-许可依赖发布文档与安全评估注释.md) | 28 处节选，覆盖 README、`LICENSE`、`LICENSE-MIT`、`pyproject.toml`、requirements、`docs/CHANGELOG.md`、`SECURITY.md`、`RELEASE.md`、`INSTALLATION.rst`、API 文档、ADR 0006/0008/0010、仓库设计、2022 安全评估与设计/签名 API 博文 |
| [上游原文/README.md](上游原文/README.md) | 固定版本与标签元数据、双许可、选取与排除范围、90 个文件完整清单、分组体量、8 个无末尾换行文件、8 处遗留标记词行号、SHA-256 校验方式与边界 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256 清单（路径前缀 `python-tuf-v7.0.1/`），共 90 行、10,264 字节，自身 SHA-256 为 `6c98fc8c47c2e99ddffc7de9d2aeaa7da17e9e56f47e2b47a7bf1bf5412dd96c` |
| [来源说明](../../../参考资料/来源说明/红队与对抗/TUF元数据验证与更新边界.md) | 已归档并复制选定文件的来源、仅登记未复制全文的来源、取得方式与校验、未执行声明、已知缺口 |

## 核心机制摘要

固定版本与归档边界：`v7.0.1` 是带独立对象的 annotated tag，标签消息为 `v7.0.1` 并附 PGP 签名（未验证），解引用提交为 `49eb1da48c58cf0cbb0f2e490f7ad39fbd8c1f15`；版本在 `tuf/__init__.py` 第 7 行（`__version__ = "7.0.1"`）、`pyproject.toml` 动态版本和 `docs/CHANGELOG.md` 首条 `v7.0.1` 三处一致；取得与归档日期为 2026-12-23。固定提交对象树共 171 个 blob，专题归档 90 个文件、654,036 字节、16,710 行，未选 81 个路径（含 `.github/` 14 个、根目录 4 个、`docs/` 28 个、`tests/` 34 个与空文件 `tuf/py.typed`）；90 个归档文件全部为 LF 换行、无 CR、非空、小于 5 MB、合法 UTF-8，其中 8 个文件原始字节无末尾换行按原样保留；6 个归档文件共 8 处含上游自带遗留标记词（行号见主文第 2、16 章、[上游原文/README.md](上游原文/README.md) 与[来源说明](../../../参考资料/来源说明/红队与对抗/TUF元数据验证与更新边界.md)），五篇注释的节选区间与自写文档均避开、不复现原字面量。固定提交已无 legacy `tuf/client`（1.0.0 起移除），`tuf/ngclient/README.md` 第 11-12 行“Requests 默认”与第 20-22 行“legacy 未来弃用”属于过时文档，实际默认 `Urllib3Fetcher`。

元数据模型与验签：`SPECIFICATION_VERSION = ["1", "0", "31"]`，`spec_version` 主版本必须为 1；`version > 0`；`expires` 去微秒并只接受 UTC 或 naive→UTC，解析格式固定为 `%Y-%m-%dT%H:%M:%SZ`，过期判据为参考时间大于等于过期时间。`Role` 要求 keyid 不重复、阈值至少 1；`Root.roles` 必须恰好包含四个顶层角色；`DelegatedRole` 的 `paths` 与 `path_hash_prefixes` 恰有一个非空，路径按 `/` 分段后逐段 `fnmatchcase`，哈希前缀按目标路径 SHA-256 十六进制前缀匹配；`SuccinctRoles` 的 `bit_length` 为 1～32；`Delegations` 拒绝普通与 succinct 同时配置、拒绝顶层角色名和重复委托名。阈值验证只统计角色 `keyids` 中“有公钥且有签名且验签成功”的不同 keyid；缺公钥被跳过且不进入 `unsigned`。根更新要求版本恰为旧版本加一、旧根阈值通过加载路径委托验证、新根自验阈值通过；初始根自验；过期中间根放行，直到加载时间戳时作为最终根拒绝。

可信集合与回滚防护：`TrustedMetadataSet` 强制 root → timestamp → snapshot → targets → 委托 targets 的加载顺序，过期或版本错配的元数据可在抛错前加入集合作为中间态，但只能用于加载同一角色的更新版本，并阻断后续步骤；`_trusted_delegations` 以 `(委托者, 角色)` 关系对记录验证结果，使共享角色在不同父委托下分别验签。时间戳已有版本时，新版本下降抛 `BadVersionNumberError`、相等抛 `EqualVersionNumberError`（`Updater` 视为正常且不持久化）、新时间戳声明的快照版本下降抛 `BadVersionNumberError`；快照非可信数据须通过时间戳 `MetaFile` 的长度哈希，已有快照时不得删除旧 `meta` 条目或降低条目版本，最终快照版本必须等于时间戳声明版本且未过期；目标与委托目标元数据必须有快照条目、通过长度哈希与委托者阈值验签、版本等于快照声明值且未过期，全部通过才加入集合。

更新器与下载边界：`Updater` 的 `bootstrap` 为仅限关键字必填参数（传 `None` 才使用缓存根），默认 `Urllib3Fetcher`，根轮换最多 256 次、委托最多 32 个，根/时间戳/快照/目标默认长度上限为 512000/16384/2000000/5000000 字节；`_persist_file()` 用临时文件加 `os.replace` 原子写入；根历史存于 `root_history/<v>.root.json`，`root.json` 默认符号链接，Windows 权限错误 1314 回退硬链接；根加载逐版本先本地后远程，403/404 停止，根是否过期延后到时间戳更新检查；时间戳先本地后远程，远程同版本不写盘；快照本地以 `trusted=True` 加载（跳过长度哈希但仍验签、验版本与回滚），否则按一致快照版本与长度上限下载；委托目标按关系对去重并在本地失败后按快照条目下载；`download_target()` 在一致快照下取第一个哈希值拼 URL，先以目标长度作为下载上限并在临时文件上完成长度/哈希校验，通过后才复制到目标路径；`FetcherInterface.download_file()` 流式累计超过 `max_length` 抛 `DownloadLengthMismatchError`，`fetch()` 只暴露 `DownloadError`；urllib3 将超时映射为 `SlowRetrievalError`、HTTP≥400 映射为带状态的 `DownloadHTTPError`，requests 路径已弃用并把流中连接错误/超时映射为 `SlowRetrievalError`；`_preorder_depth_first_walk()` 以栈实现先序深度优先，按 `max_delegations` 限制不同角色访问数，跳过已访问角色防环，遇到 `terminating` 清栈停止回溯。

仓库维护与发布校验：`Repository` 非稳定 API，`edit()` 遇到 `AbortEdit` 不调用 `close()`；`do_snapshot()` 与 `do_timestamp()` 先验证现有签名，验签失败强制升版，拒绝目标/快照版本回滚，无变化通过 `AbortEdit` 取消保存。`verify_release` 在临时干净 `git clone` 中以 `PIP_CONSTRAINT=requirements/build.txt` 执行 `python3 -m build`，检查 `git describe` 版本前缀，警告 GitHub/PyPI 最新版本不一致，下载 GitHub release 与 PyPI 的 tar.gz/wheel 并用 `filecmp.cmp(shallow=False)` 深比较，全部匹配返回 0 否则 1；`--sign` 仅在匹配成功时用 `gpg --detach-sign --armor` 生成 `.asc`。

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1、2 章，确认固定标签 `v7.0.1` 的标签对象与提交、取得日期、双许可、90 个归档文件与 81 个未选路径的边界、四组体量与总体四层架构（元数据层、客户端层、仓库维护层、发布与示例层）。
2. 读主文第 3～5 章并对照 [拆解注释/01-元数据模型签名阈值与路径委托注释.md](拆解注释/01-元数据模型签名阈值与路径委托注释.md)，核对 `Signed`/`Metadata` 公共字段、`Root` 顶层角色与密钥表、`Role`/`DelegatedRole`/`SuccinctRoles` 校验、`MetaFile` 可选长度哈希与 `TargetFile` 必填长度哈希、OLPC Canonical JSON 签名载荷与 DSSE 简单信封。
3. 读主文第 6～8 章并对照 [拆解注释/02-可信元数据更新回滚防护与更新器工作流注释.md](拆解注释/02-可信元数据更新回滚防护与更新器工作流注释.md)，核对 `TrustedMetadataSet` 加载顺序与中间元数据、关系对 `contains()`、根双阈值轮换、时间戳/快照/目标逐角色回滚防护、`UpdaterConfig` 默认值、缓存文件命名、原子写入、Windows 硬链接回退、委托图先序深度优先遍历与上限。
4. 读主文第 9～11 章并对照 [拆解注释/03-下载器仓库发布与校验脚本注释.md](拆解注释/03-下载器仓库发布与校验脚本注释.md)，核对 `FetcherInterface` 临时文件与长度上限、urllib3 与 requests 的异常映射差异、`ProxyEnvironment` 代理选择、`Repository.edit()`/`do_snapshot()`/`do_timestamp()` 判据，以及 `verify_release` 的克隆构建、GitHub/PyPI 下载、深比较、退出码与 gpg 签名条件。
5. 读主文第 12、13 章并对照 [拆解注释/04-示例测试模拟器与元数据样本注释.md](拆解注释/04-示例测试模拟器与元数据样本注释.md)，核对客户端 TOFU 示例、内存仓库与上传器示例、手工仓库阈值与根轮换示例、`RepositorySimulator`、6 个仓库样本及可信集合/顶层更新/密钥轮换/共享委托图/目标缓存/API/序列化测试的静态覆盖。
6. 读主文第 14、15 章并对照 [拆解注释/05-许可依赖发布文档与安全评估注释.md](拆解注释/05-许可依赖发布文档与安全评估注释.md)，核对异常层次、3 条 info 与全部 debug 日志线索、v7.0.1 五项修复与历史版本、2022 年 X41 一中危三低危评估、1.0.0 公告及历史博文与当前源码的差异。
7. 读主文第 16 章与 [检测映射.md](检测映射.md)，把机制对应到 C1～C9 行为链与观测层次，留意第 6、7 节的未执行声明与盲区；需要对照原文时从 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 进入，逐行复验方法见 [拆解注释/README.md](拆解注释/README.md)，来源登记与缺口见[来源说明](../../../参考资料/来源说明/红队与对抗/TUF元数据验证与更新边界.md)。

## 证据状态

- **静态阅读**：上游源码、文档、示例、测试、构建与许可文本均来自固定提交 `49eb1da48c58cf0cbb0f2e490f7ad39fbd8c1f15`（标签 `v7.0.1`，标签对象 `c162c6113b90e26f6bffc81c59310384d68dcdd2`）的只读浅克隆 `sub_tuf`，归档 90 个文件共 654,036 字节、16,710 行，全部经 `git -C sub_tuf cat-file blob HEAD:<路径>` 读取对象库原始字节；`上游原文/SHA256SUMS.txt` 90 行、10,264 字节，自身 SHA-256 为 `6c98fc8c47c2e99ddffc7de9d2aeaa7da17e9e56f47e2b47a7bf1bf5412dd96c`，90 个归档文件逐项复算一致；8 个无末尾换行文件、6 个文件 8 处遗留标记词、5 张含 CR 非 UTF-8 的未归档图片均在 [上游原文/README.md](上游原文/README.md) 与来源说明中登记。主文为 16 个二级章节、不含代码块 19,201 个汉字；检测映射为 7 个指定二级章节与 C1～C9；五篇注释共 130 处节选、覆盖 53 个不同归档文件；11 个自写 Markdown 文件均为 UTF-8 无 BOM、LF 换行、末尾有换行、无零宽字符、无禁用语汇。
- **未安装**：未安装 python-tuf、`securesystemslib`、`urllib3`、`requests`、`hatchling`、`build`、`tox`、`coverage`、`freezegun`、`cryptography`、`cffi`、`pycparser` 或任何依赖、构建工具、测试运行器、示例脚本、发布脚本与本地服务。
- **未执行**：未编译、未启动、未执行 python-tuf、任何依赖、示例、测试、`verify_release`、`Updater`/`TrustedMetadataSet`/`Metadata`/`Repository` 流程、任何更新、签名、验签、下载、复制、构建或网络请求；[检测映射.md](检测映射.md) 中的行为链、指标、查询草稿与隔离验证设计全部未执行，不构成可部署的 Sigma、YARA、Suricata 或 SIEM 规则。
- **未实测**：运行时异常抛出时机、文件与网络 I/O、临时文件与原子替换效果、Windows 符号链接回退硬链接、Windows 委托路径匹配、代理环境变量优先级、TLS 证书库来源、urllib3 与 requests 异常映射、`verify_release` 构建可复现性与深比较结果、长度/轮换/委托上限压力、真实仓库与密钥行为均未在任何环境实测；所有结论以固定提交源码与文档文本为准。

## 来源与许可摘要

| 来源 | 固定版本 | 许可 | 库内位置 |
| --- | --- | --- | --- |
| [theupdateframework/python-tuf](https://github.com/theupdateframework/python-tuf) | 标签 `v7.0.1`（annotated 标签对象 `c162c6113b90e26f6bffc81c59310384d68dcdd2`，解引用提交 `49eb1da48c58cf0cbb0f2e490f7ad39fbd8c1f15`，取得与归档日期 2026-12-23） | `MIT OR Apache-2.0` 双许可：`LICENSE` 为 Apache License 2.0（174 行、9,694 字节），`LICENSE-MIT` 为 MIT（21 行、1,086 字节）；`pyproject.toml` 声明 `license = "Apache-2.0 OR MIT"` 与 `license-files = ["LICENSE", "LICENSE-MIT"]`；源码 SPDX 为 `MIT OR Apache-2.0` | [上游原文/README.md](上游原文/README.md) 与 `上游原文/python-tuf-v7.0.1/` 下 90 个原始文件（许可文本、源码、文档、示例、测试与构建声明均保留原样；8 个文件原始字节无末尾换行，不补换行） |
| 本专题补写的 README、主文、五篇注释、索引、检测映射与说明 | 本项目 | MIT | 本目录各 Markdown 文件与[来源说明](../../../参考资料/来源说明/红队与对抗/TUF元数据验证与更新边界.md) |

上游版权头、`LICENSE`、`LICENSE-MIT` 与许可声明保留原样；本专题只引用许可文本与发布声明，不做法律解释。引用或再分发归档原文、逐行节选与中文注释前，请自行核实双许可的选择与保留义务。

## 相邻目录

- 上级：[供应链](../../README.md)、[构建与发布信任链](../README.md)
- 同板块：[仓库事件与工作流身份](../仓库事件与工作流身份/README.md)、[Cosign 制品签名与验证](../Cosign制品签名与验证/README.md)
- 来源登记：[TUF 元数据验证与更新边界 来源说明](../../../参考资料/来源说明/红队与对抗/TUF元数据验证与更新边界.md)

## 出处

- 上游仓库：<https://github.com/theupdateframework/python-tuf>，标签 `v7.0.1`（annotated 标签对象 `c162c6113b90e26f6bffc81c59310384d68dcdd2`），解引用提交 `49eb1da48c58cf0cbb0f2e490f7ad39fbd8c1f15`，取得与归档日期 2026-12-23，许可 `MIT OR Apache-2.0`。
- 选取文件与原文对应：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)、[来源说明](../../../参考资料/来源说明/红队与对抗/TUF元数据验证与更新边界.md)。
- 本页为项目自行补写，许可 MIT；内容为静态阅读与文本分析，未安装、未执行、未实测。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
