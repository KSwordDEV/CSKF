# PyYAML 解析与标签构造边界

本专题以开源 Python YAML 解析与导出库 PyYAML 仓库（标签 `6.0.5`，轻量标签直接指向提交 `49e3d3a50246d84656b8670c10a5256119be9de8`，提交日期 2026-12-14）为样本，拆解从字节流输入到 Python 对象构造、再到事件与文本导出的完整机制链路：Reader 编码判定、可打印字符检查与行号位置、Scanner 简单键机制与缩进栈、流/块标量与标签扫描、Parser 事件状态机与指令处理、Composer 节点树与锚点/别名组合、Resolver 隐式解析与路径解析规则、BaseConstructor 缓存与递归检测、SafeConstructor 标准类型与 6.0.5 重写的合并键扁平化、FullConstructor 的 Python 类型与 `python/name:` 限制、UnsafeConstructor 的模块与对象重建、状态键黑名单、Loader 多重继承组合与顶层 API、YAMLObject 注册、Representer/Serializer/Emitter 导出链路、错误位置模型、LibYAML/Cython 扩展与递归控制、构建元数据与 `5.3.1`～`6.0.5` 的安全修复脉络。重点不在“如何安装或调用 PyYAML 读写某个配置文件”，而在“不可信 YAML 流进入 Reader、Scanner、Parser、Composer、Resolver、Constructor 的每一步，哪些边界由词法规则、隐式标签规则、构造器注册表、状态键黑名单或递归控制提供，哪些风险仍由调用方选择 Loader、限制输入规模和隔离进程负责”。

内容全部来自公开仓库固定提交的源码、文档、变更记录、示例与测试文本的静态阅读和文本分析。没有安装、编译、启动或执行 PyYAML、LibYAML、Cython、Python 测试套件、setuptools、pytest、tox 等任何依赖、测试或命令；没有运行任何 YAML 解码、扫描、解析、组合、构造、导出、C 扩展或递归控制测试；没有启动任何服务、脚本或隔离验证环境。核对的是上游文件字节与 SHA-256，不是运行结果；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（16 章）：专题定位/固定版本/静态边界、仓库取舍/归档分组/总体架构、输入解码与可打印字符边界、扫描器与词法边界、解析器与事件边界、组合器/解析规则/节点树、构造器基类与安全构造器、完整构造器与非安全标签、Loader 组合/顶层 API/YAMLObject 注册、导出链路、C 扩展与构建边界、错误模型与位置证据、版本脉络与安全修复、文档与测试文本证据、观测点与检测映射衔接、已知缺口与静态边界 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、复验方法与 `SHA256SUMS.txt` 自身 SHA-256 |
| [拆解注释/01-输入解码与扫描器词法注释.md](拆解注释/01-输入解码与扫描器词法注释.md) | Reader 构造分派、`determine_encoding`、`update`/`update_raw` 增量解码、`check_printable`、`forward`/`get_mark`；Scanner 初始化、`check_token`/`peek_token`/`get_token`、`need_more_tokens`、`fetch_more_tokens`、简单键保存/过期、缩进栈与 `unwind_indent`、冒号定界、锚点/标签、块标量、流标量与块映射键扫描（20 处节选） |
| [拆解注释/02-解析器组合器与解析规则注释.md](拆解注释/02-解析器组合器与解析规则注释.md) | Parser 状态栈、`check_event`/`peek_event`/`get_event`/`dispose`、文档起止与隐式文档、节点与块/流内容状态、`process_directives`、标签句柄、Composer 单文档/文档组合/锚点与别名/节点分派、Resolver 默认规则与 `resolve`/`descend_resolver`、节点模型（22 处节选） |
| [拆解注释/03-安全构造器与标签解析注释.md](拆解注释/03-安全构造器与标签解析注释.md) | `BaseConstructor` 构造缓存与递归检测、`construct_document` 生成器分轮、`construct_object` 标签分派、`flatten_mapping` 合并键扁平化、`construct_scalar` 值与合并键处理、`SafeConstructor` 的 null/bool/int/float/binary/timestamp/omap/pairs/set/str/seq/map、安全注册表与合并键回归测试（23 处节选） |
| [拆解注释/04-完整构造器与非安全标签注释.md](拆解注释/04-完整构造器与非安全标签注释.md) | 状态键黑名单默认模式、`check_state_key` 与 `construct_python_object_apply` 的状态设置、`FullConstructor` 的 `python/name:` 多构造器与模块/对象查找、`UnsafeConstructor` 的 `python/module:`、`python/object:`、`python/object/new:`、`python/object/apply:`、Loader 多重继承组合、顶层 `load`/`load_all`/`full_load`/`safe_load`/`unsafe_load` 与 `YAMLObject`、LibYAML 递归控制接口及测试夹具（22 处节选） |
| [拆解注释/05-输出链路与版本脉络注释.md](拆解注释/05-输出链路与版本脉络注释.md) | Representer 别名与类型表示、`represent_scalar`/`represent_sequence`/`represent_mapping`/`represent_object`、Serializer 锚点预扫描与节点序列化、Emitter 状态机与标量样式分析、`Mark`/`MarkedYAMLError`、`cyaml.py` C 加载器/导出器组合、`lib/_yaml` 兼容桩、`_yaml.pyx` 中 CParser/CEmitter 入口、`setup.py` 构建与 Cython 条件、顶层导出 API、`README.md` 用法与安全建议、`CHANGES` 6.0～6.0.5 与 5.3.1/5.4 记录（26 处节选） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、核心日志/结果/文件/网络证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `6.0.5`、提交与 MIT 许可、选取与排除范围、5 个分组体量、90 个归档文件的完整清单（路径/字节/行数）、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `pyyaml-6.0.5/lib/yaml/reader.py`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/PyYAML解析与标签构造边界.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～2 章，建立共同前提：上游固定为 `6.0.5`（轻量标签 `git cat-file -t 6.0.5` 返回 `commit`，直接指向提交 `49e3d3a50246d84656b8670c10a5256119be9de8`，提交作者 Matt Davis，提交日期 2026-12-14，提交消息 `Release 6.0.5 (#1048)`，取得日期 2026-12-22）；根目录 `LICENSE` 为 MIT（1,101 字节、20 行）；`setup.py` 声明 `VERSION = '6.0.5'`、`LICENSE = "MIT"`；固定提交下仓库共 644 个文件，专题归档 90 个、仅登记未复制 554 个；归档 90 个文件共 506,718 字节、13,807 行，单文件最大 `yaml/_yaml.pyx`（59,591 字节、1,403 行）；纯 Python 解析链路由 Reader → Scanner → Parser → Composer/Resolver → Constructor 五段串联，导出侧为 Representer → Serializer → Emitter；`loader.py` 用多重继承组合 `BaseLoader`、`FullLoader`、`SafeLoader`、`Loader`、`UnsafeLoader`。
2. 读第 3～4 章，对照 [01 注释](拆解注释/01-输入解码与扫描器词法注释.md)：Reader 按 `str`/`bytes`/流对象分派，只识别 UTF-16 LE/BE BOM 与默认 UTF-8 三类，UTF-8 BOM 留给 Scanner 在 `index == 0` 时跳过一个 `\uFEFF`，`check_printable` 按 YAML 1.1 字符范围拒绝不可打印字符，`get_mark` 对文件流路径省略缓冲片段；Scanner 以 `indent`/`indents` 管理块缩进，以 `possible_simple_keys` 与 1024 字符窗口维护简单键候选，必需候选失效抛出 `could not find expected ':'`，`fetch_value` 在冒号处按 `token_number - tokens_taken` 回填 `KeyToken`，流层级决定 `flow_level` 与 `[`/`{`/`]`/`}` 处理，块标量按缩进与折叠/字面样式扫描。
3. 读第 5～6 章，对照 [02 注释](拆解注释/02-解析器组合器与解析规则注释.md)：Parser 由状态函数与 `states` 栈驱动，`DEFAULT_TAGS` 定义 `!` 与 `!!` 句柄，`parse_document_start` 强制要求 `DocumentStartToken`，`process_directives` 处理 `%YAML` 版本与 `%TAG` 句柄；Composer 在每个文档结束时清空 `anchors`，未定义别名报 `found undefined alias`，重复锚点报 `found duplicate anchor`，非别名节点在子节点递归前登记锚点从而支持自引用结构，重复映射键检查代码被注释掉而保留在节点列表；Resolver 在标量为隐式标签时按首字符与正则推断 `tag:yaml.org,2002:*`，`descend_resolver` 支持调用方注册的路径解析规则。
4. 读第 7 章与 [03 注释](拆解注释/03-安全构造器与标签解析注释.md)：`BaseConstructor.construct_object` 先查缓存再检查 `recursive_objects`，按精确构造器 → 前缀多构造器 → `None` 多构造器 → `None` 精确构造器 → 按节点类型默认构造分派，`construct_document` 多轮耗尽 `state_generators`；`SafeConstructor` 只注册 YAML 标准标签；6.0.5 的 `flatten_mapping` 以 `_flattened` 短路、以 `merge_nodes` 收集合并键（重复合并键取最后一个）、先删除全部合并键条目，再按 `seen_keys` 与序列逆序遍历展开，最后把合并条目拼在本地键之前；`_max_base60_places = 1000` 仅限制整数构造的 Base60 位数，YAML 11 schema 夹具覆盖布尔与时间等隐含类型，合并键回归测试夹具覆盖多重复合键与覆盖顺序。
5. 读第 8～9 章与 [04 注释](拆解注释/04-完整构造器与非安全标签注释.md)：`FullConstructor` 只注册 `python/name:` 多构造器与 `python/str`、`python/bytes`、`python/long`、`python/complex`、`python/tuple` 等精确标签；`python/module:`、`python/object:`、`python/object/new:`、`python/object/apply:` 只在 `UnsafeConstructor` 注册，模块与对象查找以 `unsafe` 参数控制是否允许导入；状态键黑名单默认 `['^extend$', '^__.*__$']` 并缓存在实例属性，`check_state_key` 与状态设置路径只覆盖 `__dict__` 更新与 `setattr` 的显式过滤，源码注释与测试夹具同时展示 `__setstate__` 路径不受同一过滤约束；`Loader` 与 `UnsafeLoader` 基类列表一致；顶层 `load(stream, Loader)` 必填 Loader，`safe_load`/`full_load`/`unsafe_load` 固定对应 Loader；`YAMLObject.yaml_loader = [Loader, FullLoader, UnsafeLoader]`，全局注册辅助函数在 `Loader=None` 时只作用于这三个 Loader 而不含 `SafeLoader`；LibYAML 递归控制接口在底层库版本低于 0.2.6 时为空操作。
6. 读第 10～12 章与 [05 注释](拆解注释/05-输出链路与版本脉络注释.md)：`BaseRepresenter.represent_data` 按 `ignore_aliases` 决定别名键并沿 `type(data).__mro__` 查表示器，`SafeRepresenter` 处理 null/bool/int/float/binary/timestamp/yaml_object 及 `RepresenterError`；Serializer 预扫描节点锚点并输出事件；Emitter 以状态栈驱动标量分析、缩进与风格选择；`Mark` 与 `MarkedYAMLError` 统一错误文本与片段定位；C 扩展通过 Cython 暴露 `CParser`/`CEmitter` 与模块级递归控制函数，`lib/_yaml/__init__.py` 为旧模块名兼容桩；`setup.py` 根据可选 Cython 与扩展构建生成 `yaml._yaml`。
7. 读第 13～16 章与 [05 注释](拆解注释/05-输出链路与版本脉络注释.md) 后半：[CHANGES](上游原文/pyyaml-6.0.5/CHANGES) 记录 5.3.1 的 `python/object/new` 任意代码执行修复、5.4 的 CVE-2020-14343 任意 Python 标签迁移至 UnsafeLoader、6.0 的强制 Loader 参数与浮点/Enum 修正、6.0.4 的合并键性能与 LibYAML 递归控制 API、6.0.5 的合并键回归修复与 Base60 位数限制；`README.md` 建议对不可信输入使用 `yaml.safe_load(stream)` 并说明 LibYAML 绑定用法；测试文本覆盖 Reader、Scanner、Parser、构造器、合并键、类型怪癖与 LibYAML 递归控制；第 15 章把异常文本、标签分派与构造行为链衔接到检测映射；第 16 章列出未归档 554 文件、第三方 LibYAML/Cython/构建工具链与静态边界缺口。
8. 读 [检测映射.md](检测映射.md)。先看“源码可见/静态依据/未执行”的标注，再用 C1～C9 行为链检查观测点覆盖；第 6 节只是查询与验证方向的文字草稿，不是可部署的 Sigma/YARA/Suricata 规则；第 7 节的隔离验证未执行。需要核对原文或追溯缺口时，从 [上游原文/README.md](上游原文/README.md) 进入，按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验；仅登记未复制的内容与已知缺口见[来源说明](../../../参考资料/来源说明/红队与对抗/PyYAML解析与标签构造边界.md)。[拆解注释/README.md](拆解注释/README.md) 提供五篇注释的覆盖行号对照与复验方法。

## 证据状态

- 静态来源：GitHub 仓库 `yaml/pyyaml` 标签 `6.0.5`（轻量标签直接指向提交 `49e3d3a50246d84656b8670c10a5256119be9de8`，提交日期 2026-12-14）的 90 个选定文件（根目录与元数据 9 个；构建与 CI 7 个；示例 4 个；核心库源码 21 个；测试 49 个），共 506,718 字节、13,807 行，单文件最大 `yaml/_yaml.pyx`（59,591 字节、1,403 行），逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（清单自身 90 行、9,997 字节，SHA-256 为 `07371c5f98d38c3297eca492f1efff037e347cb46514adc55249cc8e6fbcc816`）。行号均相对 `上游原文/pyyaml-6.0.5/` 中的固定提交文件。
- 源码分析：机制主文（16 个二级章节，约 10,888 汉字不含代码块）、五篇逐段注释（共 113 处上游原文精确节选，覆盖 22 个文件，代码字符未改动）与检测映射中的调用链、字段、默认值、分支与差异均来自上述文件；所有解码、扫描、解析、组合、构造、导出、C 扩展与递归控制语义属于静态推演，**未执行验证**。
- 本机实测：无。未安装或运行 PyYAML 及其依赖（Python 运行时、LibYAML、Cython、setuptools、wheel、pytest、tox 等），未执行任何 YAML 解析、构造、导出、构建、测试或隔离命令，未访问任何外部服务（仅从 GitHub 浅克隆固定标签并读取 Git 对象）。
- 已知缺口：未选的 554 个路径（`.gitignore` 1 个、0 字节的 `yaml/__init__.pxd` 1 个、`tests/legacy_tests/data/` 下其余 552 个夹具）与第三方依赖源码（LibYAML C 实现、setuptools、Cython、pytest、tox）未归档或未逐文件核对；`tests/legacy_tests/data/` 仅选取 22 个代表性夹具，依赖未归档夹具的用例只能确认测试代码与部分期望文本；`pyproject.toml` L3 与 `setup.py` L211 含上游自带注释词，未入选节选；`scanner.py` 与测试夹具中如有其他注释词也避开节选；6.0.5 之前的历史实现未通过 diff 核对，版本脉络仅依据归档的 `CHANGES`；`flatten_mapping` 的合并顺序、`FullConstructor` 与 `UnsafeConstructor` 的注册差异、状态键黑名单对 `__setstate__` 路径的覆盖缺口、`_max_base60_places` 仅限整数、全局注册辅助函数不含 `SafeLoader`、C 扩展递归控制依赖 LibYAML 版本等结论均为源码静态观察，未复现运行后果。详见[机制与源码拆解.md](机制与源码拆解.md) 第 8、13、16 章、[检测映射.md](检测映射.md) 第 7 节与[来源说明](../../../参考资料/来源说明/红队与对抗/PyYAML解析与标签构造边界.md)。

## 来源与许可摘要

- 上游：<https://github.com/yaml/pyyaml>，标签 `6.0.5`，轻量标签直接指向提交 `49e3d3a50246d84656b8670c10a5256119be9de8`，提交日期 2026-12-14，取得日期 2026-12-22。根目录 `LICENSE` 为 MIT 许可正文（1,101 字节，20 行，含 `Copyright (c) 2017-2021 Ingy döt Net`、`Copyright (c) 2006-2016 Kirill Simonov` 与 MIT 条款）；`setup.py` 的 `LICENSE` 字段声明 `MIT`，classifier 含 `License :: OSI Approved :: MIT License`；`README.md` 写明 “PyYAML is released under the MIT license.”。归档同时保留 `README.md`、`CHANGES`、`setup.py`、`pyproject.toml`、`MANIFEST.in`、`Makefile`、`tox.ini`、`announcement.msg` 等元数据。所选文件保持原样，未改动任何字符。
- 归档：`上游原文/pyyaml-6.0.5/` 共 90 个文件、506,718 字节、13,807 行，单文件最大 `yaml/_yaml.pyx`（59,591 字节、1,403 行），全部小于 5 MB。全部通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，未复制工作区副本，未检出 Git 历史；全部为 LF 换行、无 CR，其中 `MANIFEST.in` 与 `packaging/build/smoketest.py` 两个上游原文件本身不以换行结尾，其余 88 个文件以 LF 结尾。
- 仅登记未复制：554 个未选路径（`.gitignore`、`yaml/__init__.pxd`、`tests/legacy_tests/data/` 下其余 552 个夹具）、构建与测试工具链（setuptools、Cython、wheel、pytest、tox 等）、第三方运行/编译依赖（LibYAML C 库）、检测规则/查询语言与 Python 运行时/真实 YAML 数据；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/PyYAML解析与标签构造边界.md)。
- 本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、上游原文 README、来源说明）按项目约定采用 MIT；上游原文保持原样，未改动，其 MIT 条款与自写文档许可分别适用。
- 更完整的发布者、选定/排除范围、校验记录与引用入口见[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与[来源说明](../../../参考资料/来源说明/红队与对抗/PyYAML解析与标签构造边界.md)。

## 相邻目录

- 上级导航：[编码与解析](../README.md)、[Web安全](../../README.md)
- 相邻专题：[Jinja 模板渲染与沙箱边界](../../模板与反序列化/Jinja模板渲染与沙箱边界/README.md)（Python 侧模板渲染与沙箱边界，可与 YAML 反序列化构造边界对照）
- 相邻专题：[XSS 输出编码速查](../../XSS与输出编码/XSS输出编码速查/README.md)（输出编码边界，可与 YAML 错误文本与导出内容的输出上下文对照）
- 相邻专题：[DOM 型 XSS 防护速查](../../XSS与输出编码/DOM型XSS防护速查/README.md)（前端输出与解析边界，可与本专题“数据进入解释器”的边界视角对照）

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
