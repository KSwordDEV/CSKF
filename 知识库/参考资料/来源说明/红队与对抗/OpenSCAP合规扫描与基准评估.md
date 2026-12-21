# OpenSCAP 1.4.6（固定提交归档）

本说明对应专题 [OpenSCAP 合规扫描与基准评估](../../../安全开发/应用安全工程/安全治理与合规/OpenSCAP合规扫描与基准评估/README.md)，记录该专题归档的上游来源、许可依据、未复制全文的来源、校验结果、未执行声明与已知缺口。取得日期为 2026-12-21。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交/版本 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/OpenSCAP/openscap>（标签 `1.4.6`） | OpenSCAP 项目及贡献者（根目录 `AUTHORS` 随附，111 行） | 标签 `1.4.6`，提交 `af8cd99abf97f9f2c3b44378e144e88df634f56d` | GNU LGPL v2.1；根目录 `COPYING`（GNU Lesser General Public License Version 2.1, February 1999，26,436 字节、513 行）与 `AUTHORS` 原文保留；根目录另有同许可的 `lgpl-2.1.rtf`（49,793 字节），因 90 文件上限未复制，已在第五节登记；所选源文件、脚本与手册未改动任何字符 | [上游原文/OpenSCAP-1.4.6](../../../安全开发/应用安全工程/安全治理与合规/OpenSCAP合规扫描与基准评估/上游原文/README.md)（文件位于专题 `上游原文/OpenSCAP-1.4.6/`，说明见上游原文 README） | 共 90 个内容文件、1,892,165 字节、56,266 行：根目录、许可与手册 5 个；CLI 与 man 页 9 个；文档抽象与校验（`src/source/`）8 个；XCCDF 模型与结果（`src/XCCDF/`）10 个；XCCDF 会话、策略与修复（`src/XCCDF/xccdf_session.c`、`src/XCCDF_POLICY/`）9 个；CPE、数据流与 SCE（`src/CPE/`、`src/DS/`、`src/SCE/`）7 个；OVAL 模型、会话与探针会话（`src/OVAL/` 顶层）12 个；SEAP 与探针公共框架（`src/OVAL/probes/SEAP/`、`src/OVAL/probes/probe/`、`probe-api.c`、`probe-table.c`）10 个；OVAL 结果比较与求值（`src/OVAL/results/`）7 个；典型探针（`independent/`、`unix/`、`unix/linux/`）10 个；远程与容器包装、探针扩展（`utils/oscap-ssh`、`utils/oscap-docker.in`、`src/OVAL/oval_probe_ext.c`）3 个。逐文件路径、字节、行数与 SHA-256 见 [上游原文/README.md](../../../安全开发/应用安全工程/安全治理与合规/OpenSCAP合规扫描与基准评估/上游原文/README.md) 与 [SHA256SUMS.txt](../../../安全开发/应用安全工程/安全治理与合规/OpenSCAP合规扫描与基准评估/上游原文/SHA256SUMS.txt) |

说明：

- 选取原则：只取与命令行分发、文档抽象与校验/签名、XCCDF 策略评估与修复、CPE 平台适用性、OVAL 定义模型/结果语义/探针会话与结果比较、SDS 组件导出、SCE 引擎、评分、报告/XSLT 与 `oscap-ssh`/`oscap-docker` 包装脚本直接相关的源文件、脚本、手册、根目录许可与文档。未复制整仓，未检出 Git 历史，未归档测试、夹具、基准、生成物与未选目录。
- 原文按仓库相对路径原样存放于专题 `上游原文/OpenSCAP-1.4.6/`，字节未做任何修改；所有文件通过固定提交的 `git cat-file blob HEAD:<路径>` 直接读取对象库写入，避免工作区换行转换；归档前后逐文件哈希与源克隆对象库一致。本库补写的机制主文、五篇逐段注释、拆解注释索引、检测映射、上游原文 README 与本来源说明全部另页写在知识库专题目录与来源说明目录中，不改动上游文件。
- 版本选择理由：`1.4.6` 是固定归档的发布标签；取得克隆时 `git -C <克隆目录> rev-parse HEAD` 为 `af8cd99abf97f9f2c3b44378e144e88df634f56d`，`git describe --tags --exact-match HEAD` 返回 `1.4.6`。该版本包含 `utils/` 的 `oscap` 子命令与 `oscap-ssh`/`oscap-docker.in` 包装脚本、`src/source/` 校验链路、`src/XCCDF*` 策略与修复实现、`src/OVAL` 定义/结果/探针框架、`src/DS`、`src/SCE` 与 `docs/manual/manual.adoc`。固定该提交后，专题中所有行号与机制描述均以其为准。
- 许可注意：根目录 `COPYING` 为 GNU LGPL v2.1，`lgpl-2.1.rtf` 是同许可的 RTF 副本，因归档规模固定为 90 文件而未复制；本专题仅引用 `COPYING`、源码头部许可声明与 `AUTHORS`，未对许可文本作法律解释。归档的 `README.md`、`NEWS`、`docs/manual/manual.adoc`、`utils/oscap.8`、`utils/oscap-ssh`、`utils/oscap-docker.in` 与源码文件均保留原样。`utils/oscap-docker.in` 首行为构建期占位 shebang `#!@OSCAP_DOCKER_PYTHON@`，按上游原文保留。
- 引用入口：[专题 README](../../../安全开发/应用安全工程/安全治理与合规/OpenSCAP合规扫描与基准评估/README.md)、[机制与源码拆解](../../../安全开发/应用安全工程/安全治理与合规/OpenSCAP合规扫描与基准评估/机制与源码拆解.md)、[检测映射](../../../安全开发/应用安全工程/安全治理与合规/OpenSCAP合规扫描与基准评估/检测映射.md)、[拆解注释索引](../../../安全开发/应用安全工程/安全治理与合规/OpenSCAP合规扫描与基准评估/拆解注释/README.md)、[上游原文 README](../../../安全开发/应用安全工程/安全治理与合规/OpenSCAP合规扫描与基准评估/上游原文/README.md) 与 [SHA256SUMS.txt](../../../安全开发/应用安全工程/安全治理与合规/OpenSCAP合规扫描与基准评估/上游原文/SHA256SUMS.txt)。

## 二、仅登记来源、未复制全文的来源

| 上游/内容 | 固定版本 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| 仓库其余源码与命令：`utils/` 下 `oscap-im`、`oscap-podman`、`oscap-vm`、`oscap-chroot`、`oscap-run-sce-script`、`oscap-remediate` 等脚本与其余辅助文件；`src/` 其余模块（`src/CVE/`、`src/OCIL/`、`src/DS/ds_rds_session.c` 及其他 `ds_rds_*`、`src/OVAL/probes/` 其余探针、`src/XCCDF/` 与 `src/XCCDF_POLICY/` 其余文件、`src/source/` 其余文件、`src/common/`、`src/CPE/` 其余文件等）；`swig/`、`compat/`、`build/`、`cmake/`、`release_tools/`、`packit.fmf`、`openscap.spec`、`CMakeLists.txt` | 标签 `1.4.6` 中未选部分 | 本次为静态机制拆解，90 文件为归档上限；主线聚焦 `oscap` 主命令、XCCDF/OVAL/CPE/SDS/SCE 与核心探针的静态机制 | 主文与注释只在已归档调用点或手册处描述静态可见行为；未归档模块的内部实现、行号与行为未核对。`ds_rds_*` 结果数据流、`oscap-im`/`oscap-podman` 等的细节仅以手册与归档调用方为限 |
| 测试、夹具与基准目录：`tests/`（未逐一统计文件数与字节） | 标签 `1.4.6` 中未选目录 | 本次为静态阅读，不执行测试/基准；按归档约定排除测试与夹具，且这些目录体量超出 90 文件上限 | 机制文与注释中的语义判断均直接来自归档源码；测试期望值、夹具与基准数据未引用、未核对 |
| 构建与校验资产：`schemas/`（XSD 与 Schematron XSLT）、`xsl/`、`cpe/`、`yaml-filter/`、`config.h.in`、`libopenscap.pc.in`、`Dockerfiles/`、`.github/` 等 CI 配置、`dist/` 打包脚本 | 标签 `1.4.6` 中未选部分 | 归档聚焦 C 源码、脚本与手册；Schema/XSLT/CPE 资产体量与文件数超出上限，且本次不运行校验与转换 | 只按 `validate.c`、`schematron.c`、`xslt.c` 中的映射表与路径拼接代码描述引用；实际 Schema/XSLT 内容与规则未逐文件核对 |
| 生成物、二进制与文档其余部分：`docs/` 其余文档（developer/contribute/windows 等）、`NEWS` 之外的发布物、编译产物与库文件、`lgpl-2.1.rtf`（49,793 字节） | 标签 `1.4.6` 中未选部分 | 生成物与二进制不属于源码机制主线；`docs/manual/manual.adoc`、许可与根目录 README 优先占位；`lgpl-2.1.rtf` 与 `COPYING` 为同许可不同格式 | 只阅读归档源码中对文档与许可的引用；未归档文档与二进制行为未核对；`lgpl-2.1.rtf` 仅在第一节与本节登记 |
| 第三方依赖：libxml2、libxslt、xmlsec、OpenSSL、rpm、dpkg、pcre2、libcurl、pthread 等 | 未归档；版本约束见构建配置（未归档） | 属运行环境与第三方项目，非本仓库选定文件；本专题不安装依赖 | 主文与注释只按调用点、参数与错误码描述交互；依赖内部实现、版本差异与真实运行行为未验证 |
| 远端 SCAP 内容与数据流 URL：SCAP Security Guide 数据流、远程 OVAL 引用、`--fetch-remote-resources` 目标 URL、容器镜像与远端主机 | 未取得、未固定 | 远端内容与容器/主机状态不属于固定源码提交；本专题不发起网络请求、不下载内容、不执行远程或容器扫描 | 只在 `sds.c`、`ds_sds_session.c`、手册第 1651-1709 行与检测映射中描述 URL 构造、本地替代与下载开关；远端内容与响应未核对 |
| Sigma/YARA/Suricata 检测规则与查询语言（日志平台/EDR/SIEM 查询） | 无（未取得、未固定） | 检测规则不属于本专题固定归档的源码仓库；任务约束下只归档选定上游原文，不保存规则文件 | 仅在 [检测映射](../../../安全开发/应用安全工程/安全治理与合规/OpenSCAP合规扫描与基准评估/检测映射.md) 第 6 节以“查询与验证方向草稿”列出思路，明确不是可部署规则、未执行验证 |

## 三、取得方式与校验

- 来源固定为 GitHub 仓库 `OpenSCAP/openscap` 标签 `1.4.6` 的提交 `af8cd99abf97f9f2c3b44378e144e88df634f56d`。取得方式为稀疏浅克隆并检出所需源码、工具与手册目录，仅取固定提交文件，未检出历史与其它分支；取得日期 2026-12-21。`git rev-parse HEAD` 已核对为该提交，`git describe --tags --exact-match HEAD` 已核对为 `1.4.6`。未使用标签压缩包归档，因为需要按路径精选 90 个文件并逐文件核对哈希；选定文件全部经 `git cat-file blob HEAD:<路径>` 从对象库读取原始字节，不经工作区换行转换。
- 归档目录 `上游原文/` 下的 `SHA256SUMS.txt` 列出 90 个内容文件的 SHA-256，路径相对 `上游原文/`（形如 `OpenSCAP-1.4.6/src/XCCDF_POLICY/xccdf_policy.c`），每行以两空格分隔 hash 与路径、64 位小写十六进制、按路径排序，UTF-8 无 BOM、LF 换行；不包含 `上游原文/README.md` 与校验文件自身。`SHA256SUMS.txt` 共 90 行（9,722 字节），其自身 SHA-256 为 `b09180edcefc0e30c907b35ca139d939ea754a50c2658e8d1474701325fe787d`。
- 生成后用 Python `hashlib.sha256` 重新计算并逐项比较，90 个文件全部一致，0 个不匹配；归档文件与源克隆固定提交对象逐字节一致（工作区可能因换行配置呈 CRLF，不作为比对基准）。复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（按相对 `上游原文/` 解析路径），或使用 Python 读取 `SHA256SUMS.txt` 逐行计算比对；校验清单自身时单独计算 `SHA256SUMS.txt` 的 SHA-256 并对照上文数值。
- 体量：共 90 个内容文件、1,892,165 字节、56,266 行；单文件最大 `src/XCCDF_POLICY/xccdf_policy.c`（94,372 字节），全部小于 5 MB。分组为根目录、许可与手册 5 个 / 179,195 字节 / 4,053 行；CLI 与 man 页 9 个 / 203,725 字节 / 5,654 行；文档抽象与校验 8 个 / 94,825 字节 / 2,554 行；XCCDF 模型与结果 10 个 / 293,018 字节 / 8,111 行；XCCDF 会话、策略与修复 9 个 / 272,072 字节 / 7,592 行；CPE、数据流与 SCE 7 个 / 113,954 字节 / 3,763 行；OVAL 模型、会话与探针会话 12 个 / 200,904 字节 / 6,264 行；SEAP 与探针公共框架 10 个 / 230,047 字节 / 8,537 行；OVAL 结果比较与求值 7 个 / 123,668 字节 / 3,521 行；典型探针 10 个 / 134,070 字节 / 4,729 行；远程与容器包装、探针扩展 3 个 / 46,687 字节 / 1,488 行。逐文件明细见 [上游原文/README.md](../../../安全开发/应用安全工程/安全治理与合规/OpenSCAP合规扫描与基准评估/上游原文/README.md)。
- 本专题共有 11 个自写 Markdown 文件（专题 README、机制与源码拆解、五篇逐段注释、拆解注释索引、检测映射、上游原文 README、本来源说明）。发布前自检脚本检查了 UTF-8 无 BOM、LF、禁用标记为 0、代码围栏配对、机制主文汉字数与二级章节数、五篇注释节选数（各篇 15～28 处）、检测映射二级章节数（7）与 C1～C9 行为链、剥离代码块后的本地相对链接解析与存在性、以及 `SHA256SUMS.txt` 与归档文件集合逐项复算，结果全部通过。临时克隆、草稿与构建/自检脚本保存在仓库外的会话工作目录 `sub_openscap/`，不在知识库正文中建立链接。

## 四、未执行声明

本专题全部内容为静态阅读、源码文本分析、上游手册对照与 SHA-256 校验。没有安装、编译、构建或启动 OpenSCAP、`oscap`、libopenscap、探针、SCE 脚本、XSLT 转换、修复脚本、`oscap-ssh`、`oscap-docker`、任何第三方依赖（libxml2、libxslt、xmlsec、OpenSSL、rpm、dpkg、pcre2、libcurl 等）或测试/基准脚本；没有执行任何 `oscap` 子命令、系统状态收集、校验、评估、修复、生成、远程或容器扫描以及隔离验证；没有访问 `--fetch-remote-resources` 目标、SCAP 内容 URL、容器镜像仓库或任何其他网络服务（仅从 GitHub 克隆固定标签并读取 Git 对象）。检测映射中的观测点、字段、判据、查询与验证方向、隔离验证设计，以及各篇注释中的误判、绕过、退出码、修复与脚本异常等判断，均是根据固定提交源码推理的草稿或静态观察，不是实测结果；未执行、未实测。

## 五、已知缺口

- **未归档代码造成的缺口**：`tests/`、编译产物、全部未选模块（包括 `oscap-im`、`oscap-podman`、`oscap-vm`、`oscap-chroot`、`oscap-run-sce-script` 等包装脚本、`ds_rds_*` 结果数据流实现、其余 OVAL 探针、`src/CVE/` 与 `src/OCIL/`、`swig/` 绑定、报告模板与 Schema/Schematron/XSLT 资产）均未归档或未逐文件核对。主文与注释只在已归档调用点与手册明确处描述行为，不给出未归档文件的内部实现与行号；因此未归档探针的收集语义、结果数据流合成、远端下载具体实现、Docker/Podman/VM 包装细节与真实运行时结果均未核对。
- **许可与来源边界**：根目录 `COPYING` 为 LGPL-2.1，`lgpl-2.1.rtf` 为同许可 RTF 副本但未随 90 文件归档；上游 SCAP 内容（SCAP Security Guide 等）、第三方依赖与容器镜像各自许可未取得。本专题自写文本按项目约定采用 MIT，但与上游源码混排引用时的许可证合规解释需以实际发布方式复核。
- **源码与手册/描述的静态差异（专题保留差异并以源码为准）**：
  - `utils/oscap-ds.c:52-54,97-101` 声明 `DS_SUBMODULES_NUM 8`，同文件也声明并定义了 `app_ds_sds_split`、`app_ds_sds_compose`、`app_ds_sds_add`、`app_ds_rds_split`、`app_ds_rds_create` 等函数，但 `DS_SUBMODULES` 静态数组初始可见项只有 `sds-validate` 与 `rds-validate` 两个模块加 `NULL`；更完整的子命令表可能由生成脚本或构建期补充，本专题未核对构建过程。
  - `src/source/validate.c:223` 把 `OSCAP_DOCUMENT_OVAL_VARIABLES` 的版本 `5.11` 指向 `oval/5.10.1/oval-variables-schema.xsd`，而同表 `5.11.1` 起指向 `5.11.x`；`schematron.c` 的同版本表则指向 `oval/5.11/oval-variables-schematron.xsl`，两边路径选择不一致。
  - `src/source/schematron.c:730-738` 对既非 SDS 也非 XCCDF 的类型直接对 XSLT 输出判空，只要 `xslt_output != NULL` 即返回 `ret=1` 并打印输出；是否导致所有此类文档恒定失败取决于样式表实际输出，未运行验证。
  - `src/source/signature.c:158-322` 的验证函数接收 `ctx` 但函数体未使用 `ctx->pubkey_pem`/`pubkey_cert_pem`，仅使用文档 `KeyInfo` 中的密钥数据；`signature.c:324-342` 仅对 SDS 执行签名验证，其他类型（XCCDF/OVAL/Tailoring 等）报“Unsupported document type”并返回 -1；无 `Signature` 节点且未启用强制签名时返回 0 接受。手册 `manual.adoc:1021-1041` 也说明 OpenSCAP 不解决 `KeyInfo` 中证书或公钥的可信性。
  - `src/XCCDF/xccdf_session.c:1917-1941` 在 `OSCAP_PROBE_ROOT` 存在时直接返回 1 并报离线修复未实现；离线扫描可用但离线修复被拦截。
  - `src/DS/ds_sds_session.c:340-364` 对非 `"1.3"` 数据流使用 `--local-files` 时只发出“No local files will be used”警告并跳出循环，未清空 `session->local_files`；后续是否仍尝试本地文件需结合未归档/已归档调用链判断，本专题未运行验证。
  - `src/DS/sds.c:492-536` 在组件导出返回 -2（远端未允许下载）时返回 0 按继续处理，并设置 `DS_SDS_MAX_COMPONENT_REF_DEPTH 30` 递归上限；`sds.c:1353-1377` 的版本检测直接返回根元素 `schematron-version` 字符串，不做白名单校验。
  - `src/XCCDF_POLICY/xccdf_policy_remediate.c:312-345` 先按“存在不重启候选即剔除需要重启的 fix”，再按 medium/low 做破坏性筛选；多个 medium/low 候选中后遍历值覆盖先前值。`xccdf_policy_remediate.c:587-619` 修复后重新检查：检查通过置 `FIXED`，检查未通过或 `check==NULL` 置 `ERROR`，不是按修复脚本退出码判定；`xccdf_policy_remediate.c:450-520` 的执行函数子进程 `execve` 失败以 42 退出，父进程无论退出码都返回 0。
  - `src/SCE/sce_engine.c:368-426` 以退出码加 100 偏移区分脚本错误与 `PASS`，`sce_engine.c:655-726` 对 `raw_result <= 0 || raw_result > XCCDF_RESULT_FIXED` 强制 `ERROR`；`probe/worker.c:1030,1096` 等位置保留有上游自述式注释，本专题引用节选未包含这些行。
  - `utils/oscap-docker.in:84-94` 中 `ValueError`/`RuntimeError` 分支 `raise e` 后的 `sys.exit(255)` 不可达；`FileNotFoundError` 分支在格式化消息时引用未定义的 `target` 变量；仅静态可见，未运行脚本验证实际异常类型与输出。
- **源码层面的其他静态观察/边界（仅据源码推断，未复现运行后果）**：
  - `utils/oscap-tool.c:283-329` 的 `getopt_parse_env` 在父模块名为 `oval` 时读取 `OSCAP_OVAL_COMMAND_OPTIONS`，按逗号切分后插入到 `oval` 子命令与原始参数之间；`utils/oscap-tool.c:407-420` 的 `check_verbose_options` 校验失败时返回 `false`，分发层沿用先前 `ret`（通常为 `OSCAP_OK`），因此该错误提示不一定对应非零退出码。
  - `utils/oscap-xccdf.c:694-843` 返回 `xccdf_session_contains_fail_result(session) ? OSCAP_FAIL : OSCAP_OK`；含 `FAIL`、`UNKNOWN`、`ERROR` 任一 rule-result 均返回 2，`NOTAPPLICABLE`/`NOTCHECKED`/`NOTSELECTED`/`INFORMATIONAL`/`PASS`/`FIXED` 不触发 2。`src/XCCDF/xccdf_session.c:1895-1910` 的判定范围是源码依据。
  - `utils/oscap-xccdf.c:1441-1459` 把 XCCDF 文件后的第二个及后续位置参数收集为自定义 OVAL 文件；`utils/oscap-xccdf.c:1443-1446` 处保留有上游占位注释，本专题未引用该注释文本。
  - `src/XCCDF_POLICY/xccdf_policy.c:953-996` 的平台适用性检查对嵌入 CPE2 语言模型、外部 CPE2 语言模型、嵌入 CPE 字典、外部 CPE 字典四处取“或”；源码注释明确 CPE2 优先于 CPE1 是实现选择而非规范要求；无平台条目的条目总为适用（`xccdf_policy.c:955-958`）。父条目不适用时子条目直接不适用（`xccdf_policy.c:998-1013`）。
  - `src/XCCDF_POLICY/xccdf_policy.c:1090-1148` 规则评估顺序：`--skip-rule` → 用户指定规则模式 → 选中/父选中/冲突/requires → 引用过滤 → `role=UNCHECKED` 记 `notchecked` → 平台不适用记 `notapplicable` → 无适用 check 记 `notchecked`；`xccdf_policy.c:1204-1253` 在 multi-check 与外层收尾处 `_resolve_negate` 仅取反一次。
  - `src/OVAL/results/oval_resultTest.c:795-856` 与 `oval_status_counter.c:38-150` 的 `check_existence` 真值表基于 `exists/does_not_exist/error/not_collected` 计数分支；`oval_resultTest.c:721-793` 对 `SYSCHAR_STATUS_ERROR`/`NOT_COLLECTED` 直接给 `OVAL_RESULT_ERROR`，对 `DOES_NOT_EXIST` 直接给 `OVAL_RESULT_FALSE`。不同分支覆盖顺序可能让同时存在多计数状态时落在先匹配分支。
  - `src/OVAL/oval_agent.c` 在变量绑定产生多值冲突时重置代理会话并新建变量模型，再以 `multi-check` 的 AND 真值表组合单定义评估结果；具体实现见第 03 篇注释。
  - `src/source/oscap_source.c:263-336` 在 XML 解析失败时按前两字节 `#!` 识别可执行脚本并跳过解析错误；`doc_type.c:34-93` 仅按根元素本地名（不含命名空间）判定文档类型，未知类型返回 -1，命名空间与结构仍需 XSD 校验把关。
  - `src/DS/sds.c:1239-1326` 合成 1.2 数据流时删除空容器、设置 `schematron-version="1.2"` 并生成含文件路径的 ID；`ds_sds_session.c:196-236` 中基准 ID 仅在与数据流/组件 ID 未同时提供时用于反查，否则警告忽略基准 ID。
  - `utils/oscap-ssh:214-344` 将本地选项重写为远端临时目录固定文件名、复制输入与辅助文件、在远端受控目录执行 `oscap`、回传结果并清理临时目录与 SSH 控制套接字，最终以远端 `oscap` 退出码退出；`--sudo` 路径通过 `sh -c` 包装并 `chown` 临时目录。以上均未运行验证。
