# OpenSCAP 合规扫描与基准评估

本专题以 OpenSCAP 开源仓库（标签 `1.4.6`，提交 `af8cd99abf97f9f2c3b44378e144e88df634f56d`）为样本，拆解 SCAP 合规扫描与基准评估机制：`oscap` 命令行分发与退出码、文档抽象与类型/版本识别、XSD/Schematron/XML 签名校验、XCCDF 载入与 profile/tailoring 选择、CPE 平台适用性、XCCDF 策略引擎与检查评估、OVAL 定义模型与结果比较（存在性、状态、条件树与多值变量）、探针会话与 SEAP 协议、代表性 Linux/independent 探针与离线扫描、评分模型与报告导出、修复候选筛选与修复脚本生成、源数据流组件展开与导出、SCE 检查引擎以及 `oscap-ssh`/`oscap-docker` 包装脚本。重点不在“如何使用 `oscap` 或编写合规基线”，而在“一份基准文档从进入 `oscap` 到产出规则结果、OVAL 结果与退出码之间，经过哪些数据结构、比较语义与外部进程，哪些分支存在观测面、能力边界和静态可见差异”。

内容全部来自公开仓库固定提交的源码、脚本、手册与元数据的静态阅读和文本分析。没有安装、编译、启动或执行 OpenSCAP、`oscap`、`libopenscap`、探针、SCE 脚本、XSLT 转换、`oscap-ssh`、`oscap-docker`、修复脚本、任何扫描/评估/校验命令或测试；没有运行任何系统状态收集、容器或远程命令；没有执行任何探测或查询。核对的是上游文件字节与 SHA-256，不是运行结果；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（15 章）：定位与固定版本、仓库结构与模块分工、CLI 与退出码、文档载入/校验/签名、XCCDF 模型与会话、profile/tailoring 与 CPE 适用性、策略引擎与结果汇总、OVAL 定义模型与评估入口、OVAL 结果比较与存在性语义、探针会话/SEAP/worker、关键探针与离线模式、评分与报告/ARF 导出、修复与修复脚本生成、SDS/SCE/包装脚本与检测观测面、静态观察差异与未执行声明 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、复验方法与 `SHA256SUMS.txt` 自身 SHA-256 |
| [拆解注释/01-CLI入口与文档载入校验注释.md](拆解注释/01-CLI入口与文档载入校验注释.md) | 根模块与退出码、环境变量注入的 OVAL 选项、模块分发、XCCDF/OVAL/SDS 入口、`oscap_source` 来源模型与 shebang 识别、类型与版本识别、XSD/Schematron/签名校验、XCCDF 会话载入/评估判定/离线修复拦截（28 处节选） |
| [拆解注释/02-XCCDF策略评估与CPE适用性注释.md](拆解注释/02-XCCDF策略评估与CPE适用性注释.md) | 策略引擎与模型、profile/tailoring 策略创建、refine 覆盖、`xccdf:sub` 替换、CPE 字典与语言模型平台判定、规则与 multi-check 评估、策略评估收尾、检查引擎插件、CPE 会话与评分接入（28 处节选） |
| [拆解注释/03-OVAL定义模型与结果比较注释.md](拆解注释/03-OVAL定义模型与结果比较注释.md) | 定义模型导入与哈希查询、变量绑定与 filter 传播、OVAL 解析器与各类对象默认值、变量计算与外部变量校验、会话与代理、探针对象查询、`check_existence` 真值表、测试与定义求值、条件树与类型化比较（28 处节选） |
| [拆解注释/04-探针会话协议与典型探针注释.md](拆解注释/04-探针会话协议与典型探针注释.md) | 探针会话处理器表、`probe_main` 公共主循环、`worker` 离线模式与收集回调、SEAP 上下文/消息/数据包、S 表达式序列化、probe-api 与 entcmp、探针表、`rpminfo`/`rpmverifyfile`/`dpkginfo`/`textfilecontent54`/`file` 探针（28 处节选） |
| [拆解注释/05-SDS修复与报告包装脚本注释.md](拆解注释/05-SDS修复与报告包装脚本注释.md) | SDS 会话与清单选择、依赖导出与路径校验、远端资源与 `--local-files`、SDS 合成与版本检测、修复候选筛选与执行/复检、修复脚本头部与生成入口、SCE 结果码偏移与输出回收、XSLT 命名空间兼容、`oscap-ssh` 与 `oscap-docker` 脚本（27 处节选） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、核心与 CLI 日志/结果/文件/网络证据、C1～C9 行为链、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `1.4.6`、提交与许可、选取与排除范围、11 个分组体量、90 个归档文件的完整清单（路径/字节/行数）、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `OpenSCAP-1.4.6/src/XCCDF_POLICY/xccdf_policy.c`） |
| [来源说明](../../../../参考资料/来源说明/红队与对抗/OpenSCAP合规扫描与基准评估.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～3 章，建立共同前提：上游固定为 `1.4.6`（`af8cd99abf97f9f2c3b44378e144e88df634f56d`），根目录 `COPYING` 为 GNU LGPL v2.1；`oscap` 以根模块下的 `ds`/`oval`/`xccdf`/`cpe`/`info` 子模块组织，退出码区分 `OSCAP_OK=0`、`OSCAP_ERROR=1`、`OSCAP_FAIL=2` 与 100/101/110/111 的参数或未实现类错误；合并或覆盖参数（`OSCAP_OVAL_COMMAND_OPTIONS`、`OSCAP_FULL_VALIDATION`、`OSCAP_PREFERRED_ENGINE`、`OSCAP_PROBE_ROOT` 等）会改变扫描行为。
2. 读第 4～5 章，对照 [01 注释](拆解注释/01-CLI入口与文档载入校验注释.md)：`oscap_source` 把文件、内存与数据流内嵌 DOM 统一抽象；文档类型由根元素本地名判定，版本按类型分派（SDS 取 `schematron-version`）；XSD 校验、Schematron 校验与仅面向 SDS 的 XML 签名验证形成三道校验，其中 `validate.c` 的 OVAL 变量 5.11 表项、`schematron.c` 非 XCCDF/非 SDS 分支与签名入口类型限制是静态可见差异。
3. 读第 6～7 章与 [02 注释](拆解注释/02-XCCDF策略评估与CPE适用性注释.md)：XCCDF 载入按 XCCDF、CPE、OVAL、检查引擎插件、tailoring 顺序推进；策略按 profile 与 tailoring 创建并在 refine 覆盖后求值；规则评估依次处理跳过、用户指定规则、选中/冲突/requires、CPE 平台适用性、check 候选与 multi-check；`FAIL`/`UNKNOWN`/`ERROR` 任一存在使 `oscap xccdf eval` 返回 2。
4. 读第 8～11 章与 [03 注释](拆解注释/03-OVAL定义模型与结果比较注释.md)、[04 注释](拆解注释/04-探针会话协议与典型探针注释.md)：OVAL 定义模型按 id 哈希管理定义/测试/对象/状态/变量，代理在变量冲突时重置会话并区分多实例；测试结果由对象收集状态经 `check_existence`、`check`、状态操作符与条件树组合得出；探针以 `probe_main`/`worker` 经 SEAP 与 S-表达式交换对象与收集结果，`OSCAP_PROBE_ROOT` 触发离线模式或提示不支持，典型探针分别处理 RPM/DEB 数据库、文件内容、文件属性等。
5. 读第 12～14 章与 [05 注释](拆解注释/05-SDS修复与报告包装脚本注释.md)：评分模型覆盖 default/flat/flat-unweighted/absolute；SDS 导出按组件引用解析、catalog 依赖落盘并设深度与路径校验；修复“不重启优先于低破坏性”，执行退出码不决定 `FIXED`，而由重新检查决定；SCE 以退出码加 100 区分脚本错误；`oscap-ssh`/`oscap-docker` 把本地路径重写为远端固定名或容器扫描目标。
6. 读 [检测映射.md](检测映射.md)。先看“源码可见/静态推理/未执行”的标注，再用 C1～C9 行为链检查观测点覆盖；第 6 节只是查询与验证方向的文字草稿，不是可部署的 Sigma/YARA/Suricata 规则；第 7 节的隔离验证未执行。
7. 需要核对原文或追溯缺口时，从 [上游原文/README.md](上游原文/README.md) 进入，按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验；仅登记未复制的内容与已知缺口见[来源说明](../../../../参考资料/来源说明/红队与对抗/OpenSCAP合规扫描与基准评估.md)。[拆解注释/README.md](拆解注释/README.md) 提供五篇注释的覆盖行号对照与复验方法。

## 证据状态

- 静态来源：GitHub 仓库 `OpenSCAP/openscap` 标签 `1.4.6`（提交 `af8cd99abf97f9f2c3b44378e144e88df634f56d`）的 90 个选定文件（根目录、许可与手册 5 个；CLI 与 man 页 9 个；文档抽象与校验 8 个；XCCDF 模型与结果 10 个；XCCDF 会话、策略与修复 9 个；CPE、数据流与 SCE 7 个；OVAL 模型、会话与探针会话 12 个；SEAP 与探针公共框架 10 个；OVAL 结果比较与求值 7 个；典型探针 10 个；远程与容器包装、探针扩展 3 个），共 1,892,165 字节、56,257 行，单文件最大 `src/XCCDF_POLICY/xccdf_policy.c`（94,372 字节），逐文件 SHA-256 见 `上游原文/SHA256SUMS.txt`（清单自身 SHA-256 为 `b09180edcefc0e30c907b35ca139d939ea754a50c2658e8d1474701325fe787d`）。行号均相对 `上游原文/OpenSCAP-1.4.6/` 中的固定提交文件。
- 源码分析：机制主文（15 个二级章节）、五篇逐段注释（共 139 处上游原文精确节选，代码字符未改动）与检测映射中的调用链、字段、默认值、分支与差异均来自上述文件；所有评估语义、比较与存在性分支、修复与 SCE 结果判定、检测观测点与隔离验证步骤属于静态推演，**未执行验证**。
- 本机实测：无。未安装或运行 OpenSCAP 及其依赖（libxml2、libxslt、xmlsec、rpm、dpkg、pcre2、libcurl 等），未执行 `oscap` 任何子命令、探针、SCE 脚本、XSLT 转换、修复脚本、远程或容器扫描，未运行任何校验、评估、测试或隔离验证，未访问远端资源 URL 或发出任何下载请求。
- 已知缺口：仓库其余模块（如 `oscap-im`、`oscap-podman`、`oscap-vm`、`oscap-chroot`、`oscap-run-sce-script`、完整探针集合、`ds_rds_*` 结果数据流实现、XSLT 样式表与 Schema/Schematron 资产、构建与测试配置）、测试/夹具/基准、生成物与二进制未归档或未逐文件核对；静态边界包括 OVAL 变量 5.11 schema 路径、Schematron 非 XCCDF/SDS 分支以输出非空判失败、签名验证只支持 SDS 且不使用外部公钥上下文、策略评估中多个静态可见异常分支、`--local-files` 非 1.3 数据流只告警未清空字段、SDS 远端未下载返回 -2 按成功继续、修复不重启优先与重新检查决定 `FIXED`/`ERROR`、SCE 结果码偏移及 `oscap-docker` 异常处理引用未定义变量等；均未复现运行后果。详见[机制与源码拆解.md](机制与源码拆解.md) 第 15 章、[拆解注释/05-SDS修复与报告包装脚本注释.md](拆解注释/05-SDS修复与报告包装脚本注释.md) 与[来源说明](../../../../参考资料/来源说明/红队与对抗/OpenSCAP合规扫描与基准评估.md)。

## 来源与许可摘要

- 上游：<https://github.com/OpenSCAP/openscap>，标签 `1.4.6`，提交 `af8cd99abf97f9f2c3b44378e144e88df634f56d`，取得日期 2026-12-21。根目录 `COPYING` 为 GNU Lesser General Public License Version 2.1（26,436 字节，504 行）；仓库另有 `lgpl-2.1.rtf` 许可副本与 `AUTHORS`、`NEWS`、`README.md`，其中 `lgpl-2.1.rtf` 因归档文件数上限未复制，差异已在来源说明登记。所选文件保持原样，未改动任何字符。
- 归档：`上游原文/OpenSCAP-1.4.6/` 共 90 个文件、1,892,165 字节、56,257 行，单文件最大 `src/XCCDF_POLICY/xccdf_policy.c`（94,372 字节），全部小于 5 MB。全部通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，未复制工作区副本，未检出 Git 历史。
- 仅登记未复制：仓库其余源码与子命令（`oscap-im`、`oscap-podman`、`oscap-vm`、`oscap-chroot`、`oscap-run-sce-script` 等）、其余探针、Schema/Schematron/XSLT 资产、`lgpl-2.1.rtf`、`docs/` 其余文档、测试与夹具、生成物与二进制、第三方依赖与远端 SCAP 内容；理由与替代说明见[来源说明](../../../../参考资料/来源说明/红队与对抗/OpenSCAP合规扫描与基准评估.md)。
- 本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、上游原文 README、来源说明）按项目约定采用 MIT；上游原文保持原样，未改动，其 LGPL-2.1 条款与自写文档许可分别适用。
- 更完整的发布者、选定/排除范围、校验记录与引用入口见[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与[来源说明](../../../../参考资料/来源说明/红队与对抗/OpenSCAP合规扫描与基准评估.md)。

## 相邻目录

- 上级导航：[应用安全工程](../../README.md)
- 相邻专题：[Semgrep规则匹配与污点分析](../../Semgrep规则匹配与污点分析/README.md)（规则/配置驱动的检测语义，可与本专题的策略与结果判定对照）
- 相邻专题：[OWASP安全速查手册](../../OWASP安全速查手册/README.md)（应用安全基线与控制项，可与合规基准的检查项建模对照）
- 相邻专题：[Presidio敏感信息识别与匿名化](../../数据安全与隐私/Presidio敏感信息识别与匿名化/README.md)（检测/识别流水线与结果观测面，可与扫描评估链路对照）

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
