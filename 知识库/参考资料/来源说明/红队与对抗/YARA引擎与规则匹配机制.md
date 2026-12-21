# YARA 引擎与规则匹配机制：来源说明

本说明登记“YARA 引擎与规则匹配机制”专题（库内位置：[检测响应/检测工程与证据/YARA引擎与规则匹配机制](../../../检测响应/检测工程与证据/YARA引擎与规则匹配机制/README.md)）的来源、取得方式、校验结果、未执行声明与已知缺口。专题全部内容为静态阅读、源码文本分析与 SHA-256 校验；未安装、编译或运行 YARA、`yarac`、C 编译器或任何扫描器，未创建或编译规则，未对任何文件、目录、内存或进程执行扫描，未运行任何检测规则或验证步骤。

## 一、已归档来源与选取原则

| 来源 | 固定版本 | 许可 | 库内位置 | 选取范围与原则 |
| --- | --- | --- | --- | --- |
| [VirusTotal/yara](https://github.com/VirusTotal/yara) | 标签 `v4.6.0`，提交 `6d47342e825e59f5d8f20874d0778332bcec83a6`，取得日期 2026-12-21 | BSD-3-Clause（根目录许可文件名为 `COPYING`，已归档；源码头部版权声明保留原样） | [上游原文](../../../检测响应/检测工程与证据/YARA引擎与规则匹配机制/上游原文/README.md) | 围绕“规则编译 → 字符串/原子 → Aho-Corasick 扫描 → 匹配验证/链式 → 条件 VM → 规则 arena 与模块”主线选取 85 个文件：根目录 7 个（`COPYING`、`README.md`、`AUTHORS`、`CONTRIBUTORS`、`SECURITY.md`、`sample.rules`、`sample.file`）；`libyara/` 顶层核心 35 个 `.c`（含上游跟踪的生成文件 `grammar.c`、`lexer.c`、`re_grammar.c`、`re_lexer.c`、`hex_grammar.c`、`hex_lexer.c`）；`libyara/include/yara/` 全部 24 个头文件；`libyara/modules/` 11 个模块源码（`hash`、`string`、`time`、`math`、`pe`、`pe_utils`、`elf`、`dotnet`、`macho`、`dex`、`magic`）；`cli/` 4 个文件（`yara.c`、`args.c`、`common.c`、`threading.c`）；`docs/` 4 个文档（`writingrules.rst`、`commandline.rst`、`modules.rst`、`capi.rst`）。 |
| 本库补写的机制文、五篇逐段注释、注释索引、检测映射、上游原文说明与来源说明 | 本项目 | MIT | 专题目录各 Markdown 与本文件 | 共 11 个 Markdown：专题 `README.md`、`机制与源码拆解.md`（14 章）、`检测映射.md`（7 节、9 条行为链 C1～C9）、`拆解注释/README.md`、`拆解注释/01`～`05` 五篇注释、`上游原文/README.md`、本来源说明。代码块为上游原文逐行节选（构建脚本从归档文件按行抽取并断言范围与禁用标记；仅去掉行尾回车符以保持 Markdown 为 LF，代码字符未改动）；正文中的行号与行为描述均来自固定提交原文件。 |

选取原则：

- 版本固定到标签 `v4.6.0` 的提交 `6d47342e825e59f5d8f20874d0778332bcec83a6`，不引用其它分支、未合并提交或 YARA-X；`README.md` L5-7 声明项目处于维护模式并指向 YARA-X，本专题不覆盖 YARA-X。
- 只保留用于机制说明与行号核对的源码/文档/许可；不保存构建产物、对象文件、可执行文件、扫描样本或任何规则集；根目录 `sample.file`（7 字节）与 `sample.rules`（9 行）为上游样例，仅作语法示例随原文归档，未执行。
- 单文件均小于 5 MB；最大文件 `YARA-v4.6.0/libyara/grammar.c`（198,205 字节）；归档共 85 个文件、1,970,274 字节、64,574 行（按 LF 分行统计）。
- 每个上游文件原始字节不改（复制自固定提交工作树，未编辑）；`SHA256SUMS.txt` 按归档原始字节逐项生成并复算。

## 二、仅登记未复制来源

| 来源/材料 | 固定版本/位置 | 未归档原因 | 影响范围 |
| --- | --- | --- | --- |
| YARA 语法/词法模板 `libyara/grammar.y`、`lexer.l`、`re_grammar.y`、`re_lexer.l`、`hex_grammar.y`、`hex_lexer.l` | 标签 `v4.6.0` 中存在，未归档 | 本专题归档了上游同样跟踪、实际参与编译的生成文件 `grammar.c`、`lexer.c`、`re_grammar.c`、`re_lexer.c`、`hex_grammar.c`、`hex_lexer.c`；模板文件仅用于重新生成 `.c`，机制分析按 `.c` 调用的 `yr_parser_reduce_*` 函数展开 | 注释 01/02 不逐行核对词法/语法规则定义；`parser.c`、`compiler.c` 的归约函数与常量说明不受影响 |
| `tools/`、`yarac/` 目录 | 标签 `v4.6.0` 中存在，未归档 | `yarac` 为独立预编译入口，`docs/commandline.rst` 只说明其用于预编译规则；本专题聚焦 libyara 与 `cli/yara.c`，未读取 `yarac` 源码 | 不描述 `yarac` 的命令行选项与实现；`.compiled` 产物格式按 `arena.c`/`rules.c` 的保存/加载逻辑说明 |
| 构建系统与工程文件（`configure.ac`、`Makefile.am`、`CMakeLists.txt`、`vstudio/`、`m4/`、`.github/`、`appveyor.yml` 等） | 标签 `v4.6.0` 中存在，未归档 | 非机制主线，构建选项（如加密库/`magic` 是否启用）只按源码 `#if defined(HAVE_*)` 分支说明 | 未核对默认发行构建启用了哪些可选依赖；`imphash`/证书解析/magic 的可用性以实际构建为准 |
| 测试、fuzz、基准与示例数据目录；`libyara/proc/` 平台实现子目录（`proc.c` 已归档但未节选）；`libyara/` 清单外文件；第三方依赖与子模块 | 标签 `v4.6.0` 中存在，未归档或未逐行核对 | 测试/数据不属于机制说明核心；进程内存迭代器各平台实现、状态码细节未纳入本次 85 个文件 | 进程扫描块大小/不可读页处理、`yr_scanner_scan_proc()` 的平台行为、测试覆盖与模糊测试结论不在本专题范围 |
| 非 PE 模块完整实现（`elf.c`、`dotnet.c`、`macho.c`、`dex.c`、`magic.c` 已归档） | 标签 `v4.6.0` 中已归档 | 本专题只核对声明入口与 `module_load()` 行号，未逐行阅读解析与哈希算法 | 主文第 9 章对这些模块只给入口行号与声明面，不给出字段/哈希算法细节 |
| `libyara/re.c` 的 `yr_re_fast_exec()`、`libyara/atoms.c` 的 `yr_atoms_extract_from_re()` 内部、`libyara/pe_utils.c` 的 PE 辅助解析等 | 标签 `v4.6.0` 中已归档 | 未逐段节选/逐行核对 | 相关行为只按调用关系与常量说明；具体性能、健壮性与边界列为缺口 |
| YARA 规则集、Sigma/YARA/Suricata 检测规则、样本文件、检测查询 | 无（未取得、未固定） | 检测规则与样本不属于本专题固定归档的源码仓库；任务约束下只归档选定上游原文，不保存规则或样本 | 仅在 [检测映射](../../../检测响应/检测工程与证据/YARA引擎与规则匹配机制/检测映射.md) 第 5 节以“方向草稿”列出查询方向与验证思路，未写成可部署规则，未执行 |
| YARA-X、libyara 的 Python 绑定（`yara-python`）、第三方使用文档 | 未取得、未固定 | `README.md` 与 `docs/capi.rst` 提到相关项目，但不在本次固定提交与归档范围 | 不描述 YARA-X 与 Python 绑定实现；只按 `README.md` 维护模式声明提示迁移需另行评估 |

## 三、取得方式与校验

- 来源固定为 GitHub 仓库 `VirusTotal/yara` 标签 `v4.6.0` 的提交 `6d47342e825e59f5d8f20874d0778332bcec83a6`。取得方式为浅稀疏克隆（`git clone --depth 1 --branch v4.6.0 --filter=blob:none --sparse`，稀疏检出 `libyara`、`cli`、`yarac`、`docs`、`tools`），仅取固定提交文件，未检出历史与其它分支；取得日期 2026-12-21。未使用标签压缩包归档，因为需要按路径选取子集并逐文件校验；逐文件从固定提交工作树复制到 `上游原文/YARA-v4.6.0/`。
- 归档目录 `上游原文/` 下的 `SHA256SUMS.txt` 列出 85 个内容文件的 SHA-256，路径相对 `上游原文/`（形如 `YARA-v4.6.0/libyara/parser.c`），两空格分隔、UTF-8 无 BOM、LF 换行，不含 `上游原文/README.md` 与校验文件自身。`SHA256SUMS.txt` 本身 8,475 字节，SHA-256 为 `c45e53df147ded74d5d64149e9ad88c1f6988d2f782697cc3505cdb3f58e929a`。
- 生成后用 Python `hashlib.sha256` 重新计算并逐项比较，85 个文件全部一致，0 个不匹配；复制前后逐字节比对一致。复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（按相对 `上游原文/` 解析路径），或使用 Python 读取 `SHA256SUMS.txt` 逐行计算比对。
- 体量：共 85 个内容文件、64,574 行、1,970,274 字节；分组为根目录 7 个/11,666 字节、`libyara/` 顶层 35 个/1,129,697 字节、`libyara/include/yara/` 24 个/153,741 字节、`libyara/modules/` 11 个/504,690 字节、`cli/` 4 个/64,212 字节、`docs/` 4 个/106,268 字节。逐文件明细见 [上游原文/README.md](../../../检测响应/检测工程与证据/YARA引擎与规则匹配机制/上游原文/README.md)。
- 归档说明：复制文件保留 Git 工作树原始字节；若检出环境启用 `core.autocrlf`，文本文件行尾为 CRLF，`SHA256SUMS.txt` 按归档原始字节计算；专题 Markdown 中的代码块去掉行尾回车符以保持 LF，代码字符未改动。
- 本专题共有 11 个自写 Markdown 文件（专题 README、机制主文、五篇逐段注释、注释索引、检测映射、上游原文 README、本来源说明）；发布前自检脚本检查了 UTF-8 无 BOM、LF、禁用标记、机制主文汉字数与章节数、本地相对链接（解析与存在性）、SHA-256 逐项复算，结果记录在提交说明与 `handoff.md`。临时文件与交付清单位于 `work/` 下被版本库忽略的路径，交付前仅保留 `handoff.md`；该路径不在知识库正文中建立链接。

## 四、未执行声明

本专题全部内容为静态阅读、源码文本分析、随仓库文档核对与 SHA-256 校验。没有安装、编译或启动 YARA、`yarac`、C 编译器、OpenSSL/libmagic 或任何扫描器；没有创建、编译、保存或加载任何规则或 `.compiled` 规则文件；没有对任何文件、目录、内存或进程执行扫描；没有运行 `yara`/`yarac` CLI 或调用 libyara 的编译、扫描、模块函数；没有构造畸形 PE、损坏 arena 或高命中规则做模糊测试/性能测试；没有运行 Sigma/YARA/Suricata 规则、审计查询或 [检测映射](../../../检测响应/检测工程与证据/YARA引擎与规则匹配机制/检测映射.md) 第 5 节的查询方向与验证步骤。检测映射中的观测点、字段判据、行为链、查询方向与隔离验证步骤是依据固定源码推理的设计，不是实测结果。

## 五、已知缺口

- **未归档/未逐行核对代码造成的缺口**：语法/词法模板 `grammar.y`/`lexer.l` 等、`tools/`、`yarac/`、构建系统、测试/fuzz 目录、`libyara/proc/` 平台实现子目录（`proc.c` 已归档未节选）、`libyara/` 清单外文件未归档或未阅读；`grammar.c`、`lexer.c`、`re_grammar.c`、`re_lexer.c`、`hex_grammar.c`、`hex_lexer.c` 已归档但未逐行核对；`yr_re_fast_exec()`、`yr_atoms_extract_from_re()`、`_yr_atoms_trim()`、`yr_atoms_heuristic_quality()`、`_yr_atoms_expand_wildcards()`、`_yr_ac_optimize_failure_links()`、`_yr_ac_build_transition_table()`、`yr_re_ast_emit_code()`、`yr_re_parse()`/`yr_re_parse_hex()` 内部、`_yr_scan_compare*`/`_yr_scan_xor_*`、`_yr_scan_add_match_to_list()`/`_yr_scan_update_match_chain_length()`、`rules.c` L435-535 的后续加载校验、`yr_modules_initialize()`/`yr_modules_unload_all()`、`hash` 模块 `add_to_cache`/`get_from_cache`、`math` 统计函数、`pe.c` 的 `pe_parse_*`/`pe_utils.c`、`elf.c`/`dotnet.c`/`macho.c`/`dex.c`/`magic.c` 完整实现、`cli/yara.c` 的 `handle_message()`/`scan_dir()`/`scanning_thread()` 等未逐段节选或未逐行核对。主文与注释只在已节选调用点与文档明确处描述其行为，不给出内部实现与行号；因此模块解析健壮性、性能特征、多线程输出汇总、进程扫描块语义均未逐项核对。
- **源码与注释/文档差异（专题保留差异并以源码为准）**：
  - `parser.c` L1106-1114 注释写“原子数大于最大字符串数的 20 倍时告警”，代码实际比较固定宏 `YR_ATOMS_PER_RULE_WARNING_THRESHOLD`（12000，`limits.h` L88-90），不是运行时 `max_strings_per_rule * 20`。
  - `parser.c` L1133-1139 注释写“未引用字符串清除 `FIXED_OFFSET`”，但前面 L1125-1131 已对多数未引用字符串返回 `ERROR_UNREFERENCED_STRING`，实际能走到该分支的是 `_` 开头或匿名/链式边界。
  - `pe.c` L3466-3481 的 `rich_toolid_version(toolid, version)` 调用 `_rich_version(module, version, toolid)` 时传参顺序为 `integer_argument(2), integer_argument(1)`，与函数名的参数顺序相反。
  - `pe.c` 的 `imphash()` 在空导入表时对空串求 MD5 并返回 `d41d8cd98f00b204e9800998ecf8427e`，而非 `YR_UNDEFINED`；`is_dll()` 返回 `characteristics & IMAGE_FILE_DLL` 的位值而非 1。
  - `modules.c` L146-149 在运行期把模块对象登记到 `context->objects_table` 时命名空间参数为 `NULL`，与编译期按命名空间分别声明不同；多命名空间导入同一模块时运行期共享对象。
  - `README.md` L5-7 声明项目处于维护模式并指向 YARA-X；本专题固定于 YARA v4.6.0。
  - `pe.c` 的 `module_load()` 对 `SCAN_FLAGS_PROCESS_MEMORY` 扫描忽略 DLL，且只解析第一个有效 PE；`pe_get_header()`/`pe_parse_*` 的具体健壮性未核对。
- **运行时行为全部未实测**：编译器/规则编译产物的实际二进制布局与跨版本/跨架构兼容、`YR_ARENA_FILE_VERSION` 拒绝行为、损坏/伪造 arena 的加载结果、AC 状态数与 `--show-stats` 输出、质量阈值 205 与原子上限 12000 的告警触发、`nocase`/`wide`/`xor`/`base64`/`fullword` 的实际命中/漏报、链式未确认列表内存与跨块确认、`--fast-scan` 对 `#a`/`@a` 的影响、`--timeout` 粒度与滞后、600000/1000000 匹配阈值、`TOO_SLOW_SCANNING`/`TOO_MANY_MATCHES` 回调与 `--fail-on-warnings`/`--ignore-warnings` 的交互、多线程目录扫描输出与计数、单文件后回退 PID 的实际行为、PE 模块字段/`imphash`/`is_dll`/`rich_*` 返回值、`hash` 跨块未定义、`string`/`time`/`math` 函数边界、非 PE 模块解析均未在运行环境验证。
- **检测映射未验证**：[检测映射](../../../检测响应/检测工程与证据/YARA引擎与规则匹配机制/检测映射.md) 中的观测层次、字段判据、C1～C9 行为链、查询片段与隔离验证步骤均未执行；未部署任何 Sigma/YARA/Suricata 规则；日志采集范围（EDR 进程内存访问遥测、文件审计、CI 日志、扫描器 stdout/stderr 是否落盘）取决于部署环境，本专题不作断言。误报/覆盖范围需在目标环境测试后才能评估。
- **元数据与构建细节**：`YR_CONFIG_STACK_SIZE=16384`、`YR_CONFIG_MAX_STRINGS_PER_RULE=10000`、`YR_CONFIG_MAX_MATCH_DATA=512`、`YR_CONFIG_MAX_PROCESS_MEMORY_CHUNK=1073741824`（`libyara.h` L81-84）与 `limits.h` 的编译期宏（`YR_MAX_ATOM_LENGTH=4`、`YR_MAX_THREADS=32`、`YR_MAX_ARENA_BUFFERS=16`、`YR_STRING_CHAINING_THRESHOLD=200`、`YR_RE_SCAN_LIMIT=4096`、`RE_MAX_FIBERS=1024` 等）均可被重编译或库配置改变；实际发行构建启用的加密库（OpenSSL/BoringSSL/CNG/CommonCrypto）与 libmagic 支持、目标平台架构、字节序与对齐均未核对。引用具体阈值、模块可用性与解析结果时以实际部署版本/构建配置为准。
