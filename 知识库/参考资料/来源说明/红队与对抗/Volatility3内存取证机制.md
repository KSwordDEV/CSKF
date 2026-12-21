# Volatility3 内存取证机制：来源说明

本说明登记“Volatility3 内存取证机制”专题（库内位置：[数字取证/文件与内存/Volatility3内存取证机制](../../../数字取证/文件与内存/Volatility3内存取证机制/README.md)）的来源、取得方式、校验结果、未执行声明与已知缺口。专题全部内容为静态阅读、源码文本分析与 SHA-256 校验；未安装、导入或运行 Volatility3、任何插件、自动魔法、层、符号表下载、内存镜像或检测步骤，未运行任何 CLI 或隔离验证。

## 一、已归档来源与选取原则

| 来源 | 固定版本 | 许可 | 库内位置 | 选取范围与原则 |
| --- | --- | --- | --- | --- |
| [volatilityfoundation/volatility3](https://github.com/volatilityfoundation/volatility3) | 标签 `v2.28.2`，提交 `881e970121c16f0932fb9d16fbd5fb258cbcbf75`，取得日期 2026-12-21 | Volatility Software License 1.0（根目录许可文件名为 `LICENSE.txt`，已归档；源码头部版权声明保留原样；该许可含分发、修改与衍生作品条款，具 copyleft 性质，再分发前需阅读全文） | [上游原文](../../../数字取证/文件与内存/Volatility3内存取证机制/上游原文/README.md) | 围绕“镜像 → 层栈/地址空间 → 符号表/ISF → 对象 → 插件 → 渲染”主线选取 90 个文件：根目录 6 个（`LICENSE.txt`、`README.md`、`pyproject.toml`、`vol.py`、`volshell.py`、`API_CHANGES.md`）；`doc/source/` 基础文档 8 篇（`index.rst`、`basics.rst`、`simple-plugin.rst`、`complex-plugin.rst`、`using-as-a-library.rst`、`symbol-tables.rst`、`vol-cli.rst`、`volshell.rst`）；`volatility3/framework/` 顶层 4 个（`__init__.py`、`exceptions.py`、`deprecation.py`、`versionutils.py`）；`automagic/` 8 个；`configuration/` 2 个；`contexts/__init__.py`；`interfaces/` 9 个；`layers/` 顶层 13 个与 `layers/scanners/__init__.py`；`objects/` 3 个；`plugins/` 顶层 9 个（含 `__init__.py`、`banners.py`、`timeliner.py`、`yarascan.py`、`vmscan.py`、`isfinfo.py`、`layerwriter.py`、`regexscan.py`、`configwriter.py`）；`renderers/` 3 个；`symbols/` 5 个；`volatility3/cli/` 6 个（含 `volshell/__init__.py`、`volshell/generic.py`）；`volatility3/schemas/__init__.py` 与 `schema-6.3.0.json`；插件样本 10 个（`plugins/windows/pslist.py`、`psscan.py`、`poolscanner.py`、`cmdline.py`、`netscan.py`、`netstat.py`、`malware/malfind.py`、`registry/hivelist.py`，`plugins/linux/pslist.py`，`plugins/mac/pslist.py`）。 |
| 本库补写的机制文、五篇逐段注释、注释索引、检测映射、上游原文说明与来源说明 | 本项目 | MIT | 专题目录各 Markdown 与本文件 | 共 11 个 Markdown：专题 `README.md`、`机制与源码拆解.md`（14 章）、`检测映射.md`（7 节、9 条行为链 C1～C9）、`拆解注释/README.md`、`拆解注释/01`～`05` 五篇注释（共 121 处原文节选）、`上游原文/README.md`、本来源说明。代码块为上游原文逐行节选（构建脚本从归档文件按行抽取并断言范围与禁用标记；仅去掉行尾回车符以保持 Markdown 为 LF，代码字符未改动）；正文中的行号与行为描述均来自固定提交原文件。 |

选取原则：

- 版本固定到标签 `v2.28.2` 的提交 `881e970121c16f0932fb9d16fbd5fb258cbcbf75`，不引用其它分支、预发布或未合并提交；`API_CHANGES.md` 与 `doc/source/` 仅作为接口/文档参照归档。
- 只保留用于机制说明与行号核对的源码/文档/许可；不保存内存镜像、符号包、ELF/PE 样本、缓存数据库、测试数据或任何检测规则。
- 单文件均小于 5 MB；最大文件 `Volatility3-v2.28.2/volatility3/framework/objects/__init__.py`（40,023 字节）；归档共 90 个文件、1,087,098 字节、26,660 行（按 LF 分行统计）。
- 归档中用 `volatility3/framework/plugins/windows/poolscanner.py` 替换早期候选的 `doc/source/vol2to3.rst`，以保持 90 个文件并覆盖池扫描机制。
- 每个上游文件原始字节不改（复制自固定提交工作树，未编辑）；`SHA256SUMS.txt` 按归档原始字节逐项生成并复算。归档文件实际为 CRLF 行尾（Git 检出环境所致），字节哈希与计数均以 CRLF 原始字节为准。

## 二、仅登记未复制来源

| 来源/材料 | 固定版本/位置 | 未归档原因 | 影响范围 |
| --- | --- | --- | --- |
| `volatility3/symbols/` 符号包与 PDB/ISF 符号文件（Windows/Linux/macOS 各版本） | 标签 `v2.28.2` 仓库中部分存在/由远程服务或 dwarf2json/pdbconv 工具生成，未归档 | 符号包体积大且版本随系统变化；本专题只分析符号加载、校验、缓存与解析机制，不复制符号数据 | 不核对任何具体 Windows/Linux/macOS 版本的符号偏移与类型字段；不描述符号生成工具的完整算法（仅按 `schemas/__init__.py` 对 `dwarf2json` 版本告警说明行为） |
| 其余 `framework/layers/` 实现（`elf.py`、`crash.py`、`vmware.py`、`qemu.py`、`avml.py`、`lime.py` 已归档但未逐行注释；其它未列出的层文件未归档） | 标签 `v2.28.2` 中存在，部分未归档 | 非本次地址空间主线；已归档的转储格式层只列清单/概览，未逐段阅读 | 不描述各转储格式/容器层的魔数、头解析、页映射与错误处理细节；VMware/QEMU/AVML/LIME 等镜像的层选择行为只按 `automagic` 栈器与层接口概括 |
| 其余插件（`windows/registry` 其它插件、`windows/handles`、`windows/info`、`windows/filescan`、`windows/pstree`、`linux`/`mac` 的其余插件、`generic` 插件等） | 标签 `v2.28.2` 中存在，未归档或未逐行核对 | 本专题逐段注释只覆盖 8 个 Windows 插件样本与 Linux/macOS `pslist`；顶层通用插件 9 个中只注释 `plugins/__init__.py` | 不描述未归档插件的参数、列与边界；`pstree`/`vadinfo`/`vadwalk`/`hivescan`/`printkey`/`userassist`/`elfs`/`netstat` 等只在主文或检测映射中按文件名与调用关系提及 |
| 其它官方文档、其它 schema 版本（仅归档 `schema-6.3.0.json`）、构建/打包配置（`pyproject.toml` 已归档但未逐行核对）、依赖与第三方子模块 | 标签 `v2.28.2` 中存在/外部依赖，未归档或未逐行核对 | 非机制主线；Schema 只按 `schemas/__init__.py` 与 `schema-6.3.0.json` 说明格式校验入口 | 不逐条解释 schema 字段约束与全部 ISF 格式版本差异；不核对依赖版本、构建选项与发行包内容 |
| 测试、fuzz、`.github/`、`development/`、`volatility3/cli/volshell/` 之外的工具脚本、二进制/缓存文件、任何内存镜像 | 标签 `v2.28.2` 中存在或需另行取得，未归档 | 测试与镜像不属于源码机制说明核心；镜像涉及敏感数据与体积限制 | 未验证任何测试用例、扫描性能与真实镜像解析结果；`volshell` 只在主文按命令行入口提及（两文件已归档未逐段注释） |
| Sigma/YARA/Suricata 检测规则、检测查询、隔离验证脚本与样本 | 无（未取得、未固定） | 检测规则与样本不属于本专题固定归档的源码仓库；任务约束下不部署、不执行 | 仅在 [检测映射](../../../数字取证/文件与内存/Volatility3内存取证机制/检测映射.md) 第 5 节以“方向草稿”列出查询方向与验证原则，未写成可部署规则，未执行 |

## 三、取得方式与校验

- 来源固定为 GitHub 仓库 `volatilityfoundation/volatility3` 标签 `v2.28.2` 的提交 `881e970121c16f0932fb9d16fbd5fb258cbcbf75`。取得方式为经本地代理浅克隆（`git clone --depth 1 --branch v2.28.2`），仅取固定提交工作树，未检出历史与其它分支；取得日期 2026-12-21。未使用标签压缩包归档，因为需要按路径选取子集并逐文件校验；逐文件从固定提交工作树复制到 `上游原文/Volatility3-v2.28.2/`。
- 归档目录 `上游原文/` 下的 `SHA256SUMS.txt` 列出 90 个内容文件的 SHA-256，路径相对 `上游原文/`（形如 `Volatility3-v2.28.2/volatility3/framework/contexts/__init__.py`），两空格分隔、UTF-8 无 BOM、LF 换行，不含 `上游原文/README.md` 与校验文件自身。`SHA256SUMS.txt` 本身 11,261 字节、90 行，SHA-256 为 `466c700923e48d6f9598229f9c2cc0e9ff168288a7d1d5b8ab1025ac21665851`。
- 生成后用 Python `hashlib.sha256` 重新计算并逐项比较，90 个文件全部一致，0 个不匹配；复制前后逐字节比对一致。复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（按相对 `上游原文/` 解析路径），或使用 Python 读取 `SHA256SUMS.txt` 逐行计算比对。
- 体量：共 90 个内容文件、26,660 行、1,087,098 字节；分组为根目录 6 个/16,904 字节、`doc/source/` 8 个/93,147 字节、`volatility3/framework/` 顶层 4 个/22,093 字节、`automagic/` 8 个/119,999 字节、`configuration/` 2 个/29,574 字节、`contexts/` 1 个/19,007 字节、`interfaces/` 9 个/132,143 字节、`layers/` 14 个/143,116 字节、`objects/` 3 个/57,432 字节、`plugins/` 顶层 9 个/57,335 字节、`renderers/` 3 个/28,501 字节、`symbols/` 5 个/60,751 字节、`cli/` 6 个/128,263 字节、`schemas/` 2 个/16,953 字节、`plugins/windows/` 8 个/136,974 字节、`plugins/linux/` 1 个/12,250 字节、`plugins/mac/` 1 个/12,656 字节。逐文件明细见 [上游原文/README.md](../../../数字取证/文件与内存/Volatility3内存取证机制/上游原文/README.md)。
- 归档说明：复制文件保留 Git 工作树原始字节；本机检出环境使文本文件行尾为 CRLF，`SHA256SUMS.txt` 按归档原始字节计算；专题 Markdown 中的代码块由构建脚本按行抽取时去掉行尾回车符以保持 LF，代码字符未改动。
- 本专题共有 11 个自写 Markdown 文件（专题 README、机制主文、五篇逐段注释、注释索引、检测映射、上游原文 README、本来源说明）；发布前自检脚本检查了 UTF-8 无 BOM、LF、禁用标记、机制主文汉字数与章节数、本地相对链接（含空格路径 URL 解码与真实存在性）、SHA-256 逐项复算，结果记录在提交说明与 `work/` 下的 handoff（该路径被版本库忽略，不在知识库正文中建立链接）。
- 许可提示：`LICENSE.txt`（Volatility Software License 1.0）含分发、修改、衍生作品与再许可相关条款（含 copyleft 性质要求），与本专题自写 Markdown 的 MIT 许可不同。引用/再分发上游原文或基于其的派生内容（包括注释中展示的代码节选）前，应阅读 `LICENSE.txt` 全文并评估合规义务；本专题不构成法律意见。

## 四、未执行声明

本专题全部内容为静态阅读、源码文本分析、随仓库文档核对与 SHA-256 校验。没有安装、导入或启动 Volatility3、任何插件、自动魔法、层、符号表、缓存管理器或渲染器；没有运行 `vol.py`、`volshell.py` 或任何 CLI 选项；没有下载 PDB、ISF 或符号包，没有建立任何网络连接、TLS 握手或写入缓存；没有解析任何真实或合成内存镜像；没有执行对象读写、页表遍历、池扫描、进程/命令行/网络/注入/注册表插件；没有运行 Schema 校验、JSON 渲染或检测查询；没有部署 Sigma/YARA/Suricata 规则或执行 [检测映射](../../../数字取证/文件与内存/Volatility3内存取证机制/检测映射.md) 第 5 节的查询方向与验证步骤。检测映射中的观测点、字段判据、C1～C9 行为链、查询方向与隔离验证步骤是依据固定源码推理的设计，不是实测结果。

## 五、已知缺口

- **未归档/未逐行核对代码造成的缺口**：`volatility3/symbols/` 符号包、其它平台/格式层、其余插件、其余文档、其余 schema 版本、构建/依赖/测试/fuzz 文件未归档或未逐行核对；已归档但未逐段注释的 `doc/source/` 8 篇、`layers/elf.py`/`crash.py`/`vmware.py`/`qemu.py`/`avml.py`/`lime.py`、`automagic/construct_layers.py` 的完整递归细节、`automagic/windows.py` 的 `Intel32LayerCheck`/`WindowsIntelStacker` 完整分支、`automagic/linux.py` 的 VMCOREINFO 栈与 `LinuxSymbolFinder`、`automagic/pdbscan.py` 的完整扫描流程、`automagic/symbol_cache.py` 的 `SqliteCache`/`HttpCache` 完整实现、`symbols/native.py`/`metadata.py`/`wrappers.py`、`objects/templates.py`/`utility.py`、`interfaces/renderers.py`、`renderers/conversion.py`/`format_hints.py`、`cli/text_renderer.py` 的其它渲染器与 `cli/text_filter.py` 细节、`cli/volshell/*`、`cli/__init__.py` 的 `populate_config`/`populate_requirements_argparse`/`file_handler_class_factory` 完整实现、`schemas/schema-6.3.0.json`、`plugins/windows/netstat.py` 与顶层通用插件完整实现均未逐行阅读或未逐段节选；正文只按已节选调用点、文件结构与文档明确处描述，不推断其内部行号与边界。
- **源码观察与差异（专题保留差异并以源码为准）**：
  - `schemas/__init__.py` L78-120 的 `valid` 只捕获 `jsonschema.exceptions.SchemaError`，未捕获实例校验常见的 `ValidationError`；且缺少 `jsonschema` 依赖时直接返回 `True`（所有校验放行）。`create_json_hash` 用 SHA-1 仅作校验缓存键，不是安全摘要。
  - `symbols/__init__.py` 的 `SymbolSpace.remove`（L121-125）清空 `_resolved` 但未清空 `_resolved_symbols`；`append` 遇同名表先 `remove` 再插入到 `OrderedDict` 末尾。
  - `symbols/intermed.py` 的 `IntermediateSymbolTable.__init__` 对 `metadata.format` 版本比较的是所选委托类的类版本（`_delegate.version`）；`_closest_version` 要求主版本相同且实现 minor ≥ 文件 minor。`file_symbol_url` 对相对路径的 `os.path.abspath(os.path.join(__file__, path))` 写法与常规目录拼接不同，实际解析取决于 `symbols.__path__` 取值。
  - `automagic/construct_layers.py` 的 `ConstructionMagic` 递归构造时不向子调用传递 `progress_callback`；`automagic/pdbscan.py` 在候选搜索中“找到后只 break 内层循环”的控制流可能使后续候选覆盖先前结果（均见注释 02 的静态观察，未运行验证）。
  - `layers/resources.py` 的 `ResourceAccessor.open` 在 `SSLCertVerificationError` 后改用 `CERT_NONE` 重试下载；代理认证等 `ValueError` 会把全局 `constants.OFFLINE` 置真并抛 `OfflineException`；缓存文件按 `sha512(url)` 命名，`Content-Length` 不足时删除缓存并报错。
  - `objects/__init__.py` 的 `AggregateType.VolTemplateProxy.replace_child` 遍历 `template.vol.members.get("members", {})` 而非直接遍历成员映射；若模板无名为 `members` 的成员，该循环不执行（见注释 04）。
  - `cli/text_renderer.py` 的 `JsonRenderer.render` 在过滤节点时，若父节点未进入 `acc_map`，子节点会进入 `final_tree` 顶层，过滤与树结构存在交互；`pslist._generator` 的 `cmdline` 输出行使用 `proc.UniqueProcessId` 而非局部 `proc_id`；`PsScan._generator` 只捕获 `PagedInvalidAddressException`；`mac pslist` 的 PID 过滤函数因 L93 遗留标记注释在注释中分为两段节选。
  - `plugins/windows/pslist.py` L134-154 的 `create_pid_filter` 与 L181-212 的 `create_name_filter` 中，`pid_list`/`name_list` 为空时返回恒 False 过滤函数；注释 05 节选避开 L140/L198 的遗留标记行。`plugins/windows/netscan.py` 的监听分支 `_TCP_LISTENER` 位于 L458 起，未包含在节选范围内。
  - `layers/intel.py` L576 的 `_physical_mask`、L312 的返回、L556 的 `WindowsIntel32e._maxphyaddr` 邻近行，`layers/registry.py` L58，`layers/resources.py` L40/L171，`symbols/intermed.py` L31/L342/L354/L361/L399/L432/L607/L702，`automagic/linux.py` L34，`automagic/pdbscan.py` 多处，`cli/text_renderer.py` L419/L420 等含遗留标记注释的行均未被节选或仅以文字提及，代码字符未改动。
- **运行时行为全部未实测**：Windows/Linux/macOS 自动魔法层栈选择与成功率、DTB 自引用、KUSER_SHARED_DATA 检查、交换层、banner/PDB/VMCOREINFO 符号定位、远程 ISF/http(s)/jar 资源访问与缓存写入、TLS 降级重试、离线切换、Schema 校验（含 jsonschema 缺失/异常类型）、对象读写与异常类型、`TreeGrid` 填充与过滤语义、JSON/CSV/Mermaid/文本渲染、`pslist`/`psscan`/`cmdline`/`netscan`/`malfind`/`hivelist`/Linux/macOS `pslist` 在真实镜像上的输出与误报/漏报、`--parallelism` 行为、`FileHandler` 输出覆盖/压缩、`--save-config` 清理效果、`volshell` 与自定义插件行为均未在运行环境验证。
- **检测映射未验证**：观测层次、字段判据、C1～C9 行为链、查询方向与隔离验证步骤均未执行；未部署任何 Sigma/YARA/Suricata 规则；镜像/符号访问日志、EDR 遥测、代理/DNS 日志、文件审计与 CI 日志的可用性取决于部署环境，本专题不作断言。误报/覆盖范围需在目标环境用合法测试镜像与测试数据评估。
- **元数据与构建细节**：`constants` 中的缓存路径、版本号、并行模式默认值、`CACHE_PATH`/符号路径等可被命令行选项（`--cache-path`、`-s`、`-p`、`--offline`、`--remote-isf-url`）或库调用改变；实际发行构建启用的转储格式层/解析依赖、Python/jsonschema 版本、操作系统平台与文件系统行尾处理均未核对。引用具体阈值（如 `ScannerInterface.chunk_size=0x1000000`、`overlap=0x1000`、`_translate_entry`/`_get_valid_table` 的 1024/1025 lru_cache）、异常行为与解析结果时，以实际部署版本/环境为准。
