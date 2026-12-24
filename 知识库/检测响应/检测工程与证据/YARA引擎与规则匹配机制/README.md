# YARA 引擎与规则匹配机制：v4.6.0 的规则编译、原子提取、Aho-Corasick 扫描、条件虚拟机与模块体系

本专题以开源模式匹配引擎 YARA 的固定版本 **v4.6.0** 为样本，拆解一条规则从文本到命中的完整机制：编译器对象如何由哈希表、arena 与 Aho-Corasick 自动机构成，规则声明为什么分两阶段归约并写入 `OP_INIT_RULE`/`OP_MATCH_RULE`，字符串声明如何变成字面量或正则 AST、如何选四字节原子并叠加 `wide`/`nocase`/`xor`/`base64` 扩展，AC 自动机如何建 trie、挂匹配、建失败链并压缩为转移表，扫描循环如何逐字节推进、按 `backtrack` 调用验证、处理 `fullword` 与链式字符串间距窗口，规则产物（arena）的文件布局与加载校验能防什么、防不了什么，条件虚拟机如何执行字符串操作与模块函数，模块系统如何区分编译期声明与运行期导入，以及命令行、线程、超时、慢扫描告警和退出码如何决定一次扫描的结果。全部内容固定到 `VirusTotal/yara` 标签 `v4.6.0`（提交 `6d47342e825e59f5d8f20874d0778332bcec83a6`，许可 BSD-3-Clause，仓库根许可文件为 `COPYING`），代码、随仓库文档与许可文件均取自同一提交。所有行号均指上述固定提交的原文件；上游原文、中文逐段注释与本库补写正文分开保存。未安装、编译或运行 YARA、`yarac`、C 编译器或任何扫描器，未创建或编译规则，未对任何文件、内存或进程执行扫描，未运行任何检测规则或验证步骤。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（14 章）：研究对象与归档边界、架构与数据流、规则语法与编译前端、字符串修饰符与原子提取、AC 自动机与扫描循环、匹配验证/链式/条件操作码、规则 arena 与加载校验、模块系统与内置模块、PE/ELF/.NET/DEX/Mach-O/Magic 模块概览、CLI/线程/回调/退出码、性能与超时、错误码与失败模式、检测运营/误报/绕过、证据边界与归档缺口 |
| [拆解注释/README.md](拆解注释/README.md) | 五篇逐段中文注释的索引、原文件与覆盖行范围对照、与主文章节对应、复验方法 |
| [拆解注释/01-编译器与规则声明注释.md](拆解注释/01-编译器与规则声明注释.md) | `compiler.c`、`parser.c`：编译器组成、命名空间、收尾编译、`_yr_parser_write_string()`、修饰符校验、字符串声明、链式拆分、规则两阶段、`import` 与 `OP_IMPORT` |
| [拆解注释/02-字符串正则与原子提取注释.md](拆解注释/02-字符串正则与原子提取注释.md) | `atoms.c`、`ahocorasick.c`、`re.c`、`base64.c`：原子树选择、四字节窗口、`wide`/`nocase`/`xor` 扩展、trie 与匹配挂载、失败链、链式拆分、fiber 正则执行 |
| [拆解注释/03-扫描器与匹配验证注释.md](拆解注释/03-扫描器与匹配验证注释.md) | `scanner.c`、`scan.c`、`filemap.c`：块扫描循环、超时与慢匹配、`required_eval`、字面量/正则验证、`fullword`、链式确认、文件映射 |
| [拆解注释/04-条件虚拟机规则存储与模块注释.md](拆解注释/04-条件虚拟机规则存储与模块注释.md) | `exec.c`、`rules.c`、`arena.c`、`modules.c`、`hash.c`、`string.c`、`time.c`：VM 指令、规则加载校验、arena 文件布局、模块装载、内置模块 |
| [拆解注释/05-命令行PE模块与检测运营注释.md](拆解注释/05-命令行PE模块与检测运营注释.md) | `cli/yara.c`、`modules/pe/pe.c`、`docs/*`、`README.md`：CLI 回调、初始化、编译/加载分派、线程与退出码、PE 解析、`imphash`、检测运营衔接 |
| [检测映射.md](检测映射.md) | 观测层次与数据源、字段判据、9 条行为链 C1～C9、源码对照、查询方向与盲区（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本、许可、选取与排除范围、分组体量、85 个文件清单、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 85 个上游内容文件的 SHA-256 清单（路径相对 `上游原文/`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/YARA引擎与规则匹配机制.md) | 已归档来源与选取原则、仅登记未复制来源、取得方式与校验、未执行声明、已知缺口 |

## 阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1、2 章，确认固定版本、85 个文件的归档边界（`libyara` 核心与头文件、11 个模块、`cli`、`docs`、根许可/README/样例）与两条主线：编译期的 `YR_COMPILER → arena → YR_RULES`，运行期的 `YR_SCANNER → AC 扫描 → 验证/匹配记事本 → 条件 VM → 回调`。
2. 读第 3 章并对照 [拆解注释/01-编译器与规则声明注释.md](拆解注释/01-编译器与规则声明注释.md)，核对五张哈希表、命名空间默认值、`_yr_compiler_compile_rules()` 的哨兵与摘要、字符串默认标记（`ASCII`、`SINGLE_MATCH`、`FIXED_OFFSET`）、规则两阶段与 `OP_INIT_RULE` 跳转回填、`import` 的声明/发射分离。
3. 读第 4、5 章并对照 [拆解注释/02-字符串正则与原子提取注释.md](拆解注释/02-字符串正则与原子提取注释.md)，核对 `YR_MAX_ATOM_LENGTH=4` 与质量阈值 205、窗口滑动与 `backtrack`、OR 取最高质量分支/AND 拼接全部子节点、`wide`/`nocase`/`xor`/`base64` 的原子扩展与互斥组合、链式阈值 200、trie/匹配挂载/失败链合并、`yr_ac_compile()` 三步、fiber 正则执行的 4096/1024 限制。
4. 读第 6 章并对照 [拆解注释/03-扫描器与匹配验证注释.md](拆解注释/03-扫描器与匹配验证注释.md)，核对 `yr_scan_verify_match()` 的四道过滤、`FITS_IN_ATOM` 快速路径、字面量比较与 `fullword`、正则正向定位+反向扩展、链式未确认列表与间距窗口、`unconfirmed_matches` 淘汰与链尾确认、`OP_FOUND*`/`OP_COUNT`。
5. 读第 7、8 章并对照 [拆解注释/04-条件虚拟机规则存储与模块注释.md](拆解注释/04-条件虚拟机规则存储与模块注释.md)，核对 `YR_SUMMARY`、`yr_rules_from_arena()` 的逐表校验、arena 文件头/缓冲区表/重定位、`yr_rules_load_stream()`/`save_stream()`、`yr_modules_load()` 的声明/回调/`load`/`MODULE_IMPORTED` 顺序、`hash` 跨块哈希与未定义、`string`/`time`/`math` 的声明与加载。
6. 读第 9、10 章并对照 [拆解注释/05-命令行PE模块与检测运营注释.md](拆解注释/05-命令行PE模块与检测运营注释.md)，核对 CLI 回调消息、`-C` 与源码编译的分派、`--fail-on-warnings`/`--ignore-warnings`/`--fast-scan` 行为、线程上限 32、单文件后回退 PID、PE `module_load()` 的解析顺序与忽略 DLL、`imphash`/`is_dll()`/`is_32bit()`/`is_64bit()`/`rich_*` 的返回值边界、`docs/commandline.rst` 对 `-C` 的安全提示与 `README.md` 的维护模式声明。
7. 读第 11～14 章与 [检测映射.md](检测映射.md)，把阈值、超时、慢规则、错误码与“检测运营/误报/绕过面”对应起来；需要复核原文时查 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 证据状态

- **静态阅读与源码分析**：上游源码、随仓库文档与许可文件按固定版本取得并保留原始字节，85 个文件、1,970,274 字节、64,574 行，SHA-256 清单已逐项复算（85/85 一致）。所有对象、分支、默认值、阈值与行号描述来自静态阅读；五篇注释的代码块由构建脚本从归档原文按行抽取，未改动代码字符（仅去掉行尾回车符以保持 Markdown 为 LF）。
- **未执行**：未安装、编译或启动 YARA、`yarac`、C 编译器、OpenSSL/libmagic 或任何扫描器；未创建或编译任何规则；未对任何文件、目录、内存或进程执行扫描；未生成或加载 `.compiled` 规则文件；未运行 `--fail-on-warnings`、`--timeout`、`--fast-scan`、`--print-module-data` 等 CLI 选项；未构造畸形 PE 或损坏 arena 做模糊测试；未部署或执行检测映射中的任何 Sigma/YARA/Suricata 规则、查询或隔离验证步骤。
- **未实测**：超时粒度与滞后、慢扫描/匹配过多阈值的实际触发时机、内存占用与未确认匹配列表规模、多线程目录扫描的计数输出、PE 及 ELF/.NET/DEX/Mach-O/Magic 模块解析器面对畸形输入的健壮性、`yr_re_fast_exec()` 与 `yr_re_exec()` 的性能差异、`YR_PARANOID_EXEC` 下的检查覆盖范围（默认构建不启用）、编译规则文件的跨版本/跨架构兼容性均未在运行环境验证。文中标注“方向”“草稿”“示意”的查询与验证设计不是已发布规则或已验证结论。

## 来源与许可

| 来源 | 固定版本 | 许可 | 库内位置 |
| --- | --- | --- | --- |
| [VirusTotal/yara](https://github.com/VirusTotal/yara) | 标签 `v4.6.0`，提交 `6d47342e825e59f5d8f20874d0778332bcec83a6` | BSD-3-Clause（根目录 `COPYING` 随附） | [上游原文（85 个文件）](上游原文/YARA-v4.6.0/COPYING) |
| 本库补写的机制文、五篇注释、索引、检测映射与说明 | 本项目 | MIT | 本目录各 Markdown 文件 |

上游版权头与 `COPYING` 保留原样。取得日期为 2026-12-21。

## 相邻目录

- 上级：[检测响应](../../README.md)
- 同板块：[Sigma 与 YARA 规则拆解](../Sigma与YARA规则拆解/README.md)、[Windows 审计与 Sysmon](../Windows审计与Sysmon/README.md)、[网络检测与协议日志](../网络检测与协议日志/README.md)、[遥测覆盖与盲区](../遥测覆盖与盲区/README.md)、[隔离实验规范](../隔离实验规范/README.md)
- 相关专题：[YARA 文件规则](../../YARA文件规则/README.md)、[Sigma 规则](../../Sigma规则/README.md)、[威胁狩猎](../../威胁狩猎/README.md)
- 来源登记：[YARA 引擎与规则匹配机制](../../../参考资料/来源说明/红队与对抗/YARA引擎与规则匹配机制.md)

## 出处

- 上游仓库：<https://github.com/VirusTotal/yara>，标签 `v4.6.0`，提交 `6d47342e825e59f5d8f20874d0778332bcec83a6`，取得日期 2026-12-21，许可 BSD-3-Clause。
- 选取文件与原文对应：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 本页为项目自行补写，许可 MIT。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
