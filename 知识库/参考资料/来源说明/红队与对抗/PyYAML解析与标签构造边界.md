# PyYAML 解析与标签构造边界（PyYAML 6.0.5，固定提交归档）

本说明对应专题 [PyYAML 解析与标签构造边界](../../../Web安全/编码与解析/PyYAML解析与标签构造边界/README.md)，记录该专题归档的上游来源、许可依据、未复制全文的来源、取得与校验方式、未执行声明与已知缺口。取得日期为 2026-12-22。全部记录依据静态阅读与本地文件哈希校验，未安装、未编译、未执行、未实测 PyYAML、LibYAML、Cython、Python 测试套件、任何依赖库、YAML 解析构造、检测查询或本地服务。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交/版本 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/yaml/pyyaml>（标签 `6.0.5`） | YAML 项目及贡献者 | 轻量标签 `6.0.5`（`git cat-file -t 6.0.5` 返回 `commit`）直接指向提交 `49e3d3a50246d84656b8670c10a5256119be9de8`，提交日期 2026-12-14 15:39:20 -0800，提交作者 Matt Davis，提交消息 `Release 6.0.5 (#1048)` | MIT；根目录 `LICENSE`（1,101 字节、20 行，含 `Copyright (c) 2017-2021 Ingy döt Net`、`Copyright (c) 2006-2016 Kirill Simonov` 与 MIT 许可正文）原文保留；`setup.py` 声明 `LICENSE = "MIT"` 且 classifier 含 `License :: OSI Approved :: MIT License`；`README.md` 写明 “PyYAML is released under the MIT license.”；所选源文件、文档、示例、测试与元数据未改动任何字符 | [上游原文/pyyaml-6.0.5](../../../Web安全/编码与解析/PyYAML解析与标签构造边界/上游原文/README.md)（说明页；文件位于专题 `上游原文/pyyaml-6.0.5/`，说明见上游原文 README） | 共 90 个内容文件、506,718 字节、13,807 行：根目录与元数据 9 个（32,340 字节、893 行）；构建与 CI 7 个（32,131 字节、921 行）；示例 4 个（29,587 字节、962 行）；核心库源码 21 个（290,000 字节、7,632 行）；测试 49 个（122,660 字节、3,399 行）。逐文件路径、字节、行数与 SHA-256 见 [上游原文/README.md](../../../Web安全/编码与解析/PyYAML解析与标签构造边界/上游原文/README.md) 与 [SHA256SUMS.txt](../../../Web安全/编码与解析/PyYAML解析与标签构造边界/上游原文/SHA256SUMS.txt) |

说明：

- 选取原则：只取与 Reader 输入解码与可打印检查、Scanner 简单键与词法、Parser 事件状态机与指令、Composer 节点树与锚点、Resolver 隐式与路径规则、BaseConstructor 与 SafeConstructor 类型转换、合并键扁平化、FullConstructor/UnsafeConstructor 的 Python 标签与状态键黑名单、Loader 组合与顶层 API、YAMLObject 注册、Representer/Serializer/Emitter 导出链路、错误位置模型、LibYAML/Cython 扩展与兼容桩、构建元数据、变更记录与回归测试直接相关的源文件、示例、测试、许可与元数据。未复制整仓、未检出 Git 历史与其它分支、未归档其他测试夹具与 CI 之外的开发文件。
- 原文按仓库相对路径原样存放于专题 `上游原文/pyyaml-6.0.5/`，字节未做任何修改；所有文件通过固定提交的 `git cat-file blob HEAD:<路径>` 直接读取对象库写入，避免工作区换行转换；归档前后逐文件哈希与源克隆对象库一致，全部 90 个文件为 LF、无 CR（其中 `MANIFEST.in` 与 `packaging/build/smoketest.py` 两个上游原文件本身不以换行结尾，其余 88 个文件以 LF 结尾），全部小于 5 MB。本库补写的机制主文、五篇逐段注释、拆解注释索引、检测映射、上游原文 README 与本来源说明全部另页写在知识库专题目录与来源说明目录中，不改动上游文件。
- 版本选择理由：`6.0.5` 是固定归档的发布标签，位于 6.0.4 之后，包含 6.0.4 的合并键性能与 LibYAML 递归控制 API 条目，以及 6.0.5 的合并键回归修复与 Base60 整数字数限制条目；归档的 `CHANGES` 同时保留 5.3.1、5.4、6.0～6.0.5 的发布记录，便于静态说明版本与安全修复脉络。取得克隆时 `git -C <克隆目录> rev-parse HEAD` 为 `49e3d3a50246d84656b8670c10a5256119be9de8`，`git -C <克隆目录> rev-parse "6.0.5^{}"` 返回同一提交；固定该提交后，专题中所有行号与机制描述均以其为准。
- 仓库规模说明：固定提交下仓库共 644 个文件，其中传统测试夹具目录 `tests/legacy_tests/data/` 574 个（552 个数据与事件文本夹具、22 个其他文件），`tests/legacy_tests/` 下 Python 测试文件 24 个；本专题归档 90 个文件，其余 554 个仅登记未复制。
- 许可注意：根目录 `LICENSE` 为 MIT 许可正文，已随 90 文件归档；本专题仅引用许可文本、`setup.py` 元数据与 `README.md` 说明，未对许可文本作法律解释。本库自写 Markdown 按项目约定采用 MIT；归档文件、逐行节选与中文注释的再分发应自行核实 MIT 许可的版权与许可声明保留义务。
- 引用入口：[专题 README](../../../Web安全/编码与解析/PyYAML解析与标签构造边界/README.md)、[机制与源码拆解](../../../Web安全/编码与解析/PyYAML解析与标签构造边界/机制与源码拆解.md)、[检测映射](../../../Web安全/编码与解析/PyYAML解析与标签构造边界/检测映射.md)、[拆解注释索引](../../../Web安全/编码与解析/PyYAML解析与标签构造边界/拆解注释/README.md)、[上游原文 README](../../../Web安全/编码与解析/PyYAML解析与标签构造边界/上游原文/README.md) 与 [SHA256SUMS.txt](../../../Web安全/编码与解析/PyYAML解析与标签构造边界/上游原文/SHA256SUMS.txt)。

## 二、仅登记来源、未复制全文的来源

| 上游/内容 | 固定版本 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| 仓库中未选的 554 个路径：根目录 `.gitignore` 1 个、兼容层空标记文件 `yaml/__init__.pxd` 1 个（0 字节）、`tests/legacy_tests/data/` 下其余 552 个文本与事件夹具（该目录共 574 个文件，本次选取 22 个） | 标签 `6.0.5` 中未选部分 | 本次为静态机制拆解，90 文件为归档上限；主线聚焦核心库源码、顶层 API、构建元数据、示例与代表性回归测试；`.gitignore` 属于开发忽略配置，0 字节 `.pxd` 无内容，其余 552 个夹具对主链路源码阅读非必需 | 主文与注释只在已归档调用点或测试代码处描述静态可见行为；未归档夹具的具体 YAML 文本、非法字符字节与 canonical 事件未逐文件核对，依赖未归档夹具的 legacy 用例未确认输入内容 |
| 构建与开发工具链：`setuptools`、`Cython`、`wheel`、`pytest`、`tox`、`pre-commit` 等（`pyproject.toml`、`setup.py` 与 `tox.ini` 声明或引用） | 未归档、未安装 | 属于第三方工具与开发环境，不在固定提交的源码树内；本专题不安装不运行 | 只读取 `pyproject.toml`、`setup.py`、`tox.ini` 与 `packaging/` 构建脚本的静态配置；未执行构建、测试或静态检查，工具版本、行为与许可文本未核对 |
| 第三方运行/编译依赖：`LibYAML` C 库（`yaml/_yaml.pyx` 通过 Cython 封装调用 `yaml.h` 接口，`setup.py` 在 `--with-libyaml` 时编译扩展） | 未归档；底层版本约束与递归控制 API 说明见 `CHANGES` 与测试文本 | 属第三方 C 库，不在上游仓库固定提交的对象树内；本专题不下载依赖、不编译 | 主文与注释只按调用点、参数与返回类型描述交互；`yaml_parser_initialize`、`yaml_parser_set_input_string`、`yaml_get_max_nest_level` 等底层默认值、缓冲与错误行为未逐行核对；未取得 LibYAML 许可文本 |
| Sigma/YARA/Suricata 检测规则与 SIEM 查询语言 | 无（未取得、未固定） | 检测规则不属于本专题固定归档的源码仓库；任务约束下只归档选定上游原文，不保存规则文件 | 仅在 [检测映射](../../../Web安全/编码与解析/PyYAML解析与标签构造边界/检测映射.md) 第 6 节以“查询与验证方向草稿”列出思路，明确不是可部署规则、未执行验证 |
| Python 运行时、pip 包源、真实 YAML 配置与业务数据、宿主应用服务 | 未取得、未固定 | 不属于固定源码提交；本专题不启动 Python 进程、不安装包、不访问网络、不接触真实 YAML 输入与用户数据 | 只在解释器版本、C 扩展加载、构造器与 Loader 选择等调用点与检测映射中描述；运行态、平台差异与真实数据流未核对 |

## 三、取得方式与校验

- 来源固定为 GitHub 仓库 `yaml/pyyaml` 标签 `6.0.5` 的提交 `49e3d3a50246d84656b8670c10a5256119be9de8`。取得方式为在仓库外工作目录执行 `git clone --branch 6.0.5 --depth 1` 浅克隆并核对标签类型与提交，仅取固定提交文件，未检出历史与其它分支；取得日期 2026-12-22。`git rev-parse HEAD` 与 `git rev-parse "6.0.5^{}"` 已核对为该提交，`git cat-file -t 6.0.5` 返回 `commit`，说明该标签为轻量标签而非带独立对象的消息标签。未使用标签压缩包归档，因为需要按路径精选 90 个文件并逐文件核对哈希；选定文件全部经 `git cat-file blob HEAD:<路径>` 从对象库读取原始字节，不经工作区换行转换。
- 归档目录 `上游原文/` 下的 `SHA256SUMS.txt` 列出 90 个内容文件的 SHA-256，路径相对 `上游原文/`（形如 `pyyaml-6.0.5/lib/yaml/reader.py`），每行以两空格分隔 hash 与路径、64 位小写十六进制、按路径排序，UTF-8 无 BOM、LF 换行；不包含 `上游原文/README.md` 与校验文件自身。`SHA256SUMS.txt` 共 90 行（9,997 字节），其自身 SHA-256 为 `07371c5f98d38c3297eca492f1efff037e347cb46514adc55249cc8e6fbcc816`，首行为 `fc8477feb8728d8fbf72d4a32c1a2feb51234c754d1076e5b26adaa7ce150689  pyyaml-6.0.5/.github/SECURITY.md`，末行为 `pyyaml-6.0.5/yaml/_yaml.pyx` 一行。
- 生成后用 Python `hashlib.sha256` 重新计算并逐项比较，90 个文件全部一致，0 个不匹配；归档文件与源克隆固定提交对象逐字节一致；全部 90 个文件为 LF、无 CR（其中 `MANIFEST.in` 与 `packaging/build/smoketest.py` 两个上游原文件本身不以换行结尾，其余 88 个文件以 LF 结尾）。复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（按相对 `上游原文/` 解析路径），或使用 Python 读取 `SHA256SUMS.txt` 逐行计算比对；校验清单自身时单独计算 `SHA256SUMS.txt` 的 SHA-256 并对照上文数值。
- 体量：共 90 个内容文件、506,718 字节、13,807 行；单文件最大 `yaml/_yaml.pyx`（59,591 字节，1,403 行），全部小于 5 MB。分组为根目录与元数据 9 个 / 32,340 字节 / 893 行；构建与 CI 7 个 / 32,131 字节 / 921 行；示例 4 个 / 29,587 字节 / 962 行；核心库源码 21 个 / 290,000 字节 / 7,632 行；测试 49 个 / 122,660 字节 / 3,399 行。逐文件明细见 [上游原文/README.md](../../../Web安全/编码与解析/PyYAML解析与标签构造边界/上游原文/README.md)。
- 本专题共有 11 个自写 Markdown 文件（专题 README、机制与源码拆解、五篇逐段注释、拆解注释索引、检测映射、上游原文 README、本来源说明）。发布前自检脚本检查了 UTF-8 无 BOM、LF、禁用标记为 0、代码围栏配对、机制主文汉字数（不含代码块约 10,888 汉字）与二级章节数（16），五篇注释节选数（20、22、23、22、26，各篇在 15～28 处范围内，合计 113 处、覆盖 22 个文件），检测映射二级章节数（7）与 C1～C9 行为链、剥离代码块后的本地相对链接解析与存在性、以及 `SHA256SUMS.txt` 与归档文件集合逐项复算，结果全部通过。临时克隆、草稿与构建/自检脚本保存在仓库外的会话工作目录（`sub_pyyaml/` 与工作区临时脚本），不在知识库正文中建立链接。

## 四、未执行声明

- 未安装、未编译、未启动、未执行 Python、pip、PyYAML、LibYAML、Cython、setuptools、wheel、pytest、tox 或任何依赖、测试套件、诊断脚本、检测查询与本地服务；未导入 yaml 模块。
- 未实际解码、扫描、解析、组合、构造或导出任何 YAML 文档，未运行任何 Reader、Scanner、Parser、Composer、Resolver、Constructor、Representer、Serializer、Emitter、C 扩展、递归控制、合并键、Base60 或 YAMLObject 测试；未复现 `5.3.1`～`6.0.5` 的任何修复或回归行为。
- 未执行 [检测映射](../../../Web安全/编码与解析/PyYAML解析与标签构造边界/检测映射.md) 中的任何查询方向、隔离验证设计或行为链观测；这些内容仅为静态设计草稿。
- 所有“默认值”“拒绝路径”“调用顺序”“合并优先级”“注册表差异”结论均来自固定提交源码文本、仓库文档、`CHANGES` 与测试文本的静态阅读；运行时行为、依赖内部实现与部署环境影响未实测。

## 五、已知缺口

- **未归档文件造成的缺口**：未选的 554 个路径（`.gitignore`、0 字节的 `yaml/__init__.pxd`、`tests/legacy_tests/data/` 下其余 552 个文本与事件夹具）未复制、未逐文件核对；`tests/legacy_tests/data/` 共 574 个文件，本次仅归档 22 个代表性夹具（`yaml11.schema`、非法字符、事件序列、标记、对象构造、二进制、合并、时间戳、重复键、锚点错误等），其余夹具内容未知，依赖未归档夹具的 legacy 用例无法确认完整输入与期望输出；`tests/legacy_tests/` 中 24 个 Python 测试文件虽全部归档，但主文与注释只节选部分测试；`CHANGES` 中 6.0 之前的早期条目仅按需检索，未逐一梳理；`examples/` 仅 4 个文件，未核对其他示例。
- **依赖源码缺口**：LibYAML 的 C 实现（`yaml_parser_initialize`、`yaml_parser_set_input_string`、`yaml_parser_set_input`、`yaml_get_max_nest_level` 等）、`setuptools` 构建钩子、Cython 编译实现、`wheel` 打包行为与 `pytest`/`tox` 测试框架均未下载、未读取源码；`CHANGES` 中“LibYAML 版本低于 0.2.6 时递归控制 API 为空操作”的说明未在底层源码核对；Cython 生成的 C 文件布局与 `yaml/_yaml.pxd`/`yaml/_yaml.h` 与底层库头文件的兼容细节只能按接口声明描述；第三方工具与库的许可文本未复制。
- **源码层面的静态边界与差异（专题保留差异并以源码为准）**：
  - `lib/yaml/constructor.py` 6.0.5 的 `flatten_mapping` 以 `_flattened` 标记短路、以 `merge_nodes` 字典收集合并键（重复合并键保留最后一个）、以 `seen_keys` 按节点身份去重、先删除全部合并键条目再对映射递归、对序列按逆序遍历展开，最后把合并条目拼在本地键之前；该流程为静态阅读结论，未运行验证合并顺序在复杂嵌套、扇出别名或重复键混合场景下的实际结果。
  - `FullConstructor` 只注册 `python/name:` 多构造器与 `python/str`、`python/unicode`、`python/bytes`、`python/long`、`python/complex`、`python/tuple` 等精确标签；`python/module:`、`python/object:`、`python/object/new:`、`python/object/apply:` 只在 `UnsafeConstructor` 上注册；`find_python_module` 与 `find_python_name` 在 `unsafe` 为假时仅允许已导入模块/对象，避免触发新的导入，但已导入模块与对象的属性链解析仍可能被 `python/name:` 引用；静态阅读未证明不存在其他绕过路径。
  - 状态键黑名单默认模式为 `['^extend$', '^__.*__$']`，`check_state_key` 与 `construct_python_object_apply` 的过滤只覆盖 `__dict__` 更新与 `setattr` 路径；源码中另有 `__setstate__` 调用路径不在同一黑名单检查之内，测试夹具 `test_constructor.py` 的 `__setstate__`/`__getstate__` 示例同时存在；具体可达性与利用条件未实测。
  - `_max_base60_places = 1000` 仅限制整数构造（`construct_yaml_int`）的 Base60 位数，不限制浮点、时间戳、二进制、递归深度、文档大小或别名展开；`construct_yaml_binary` 依赖 `base64.decodebytes`，非 Base64 输入的错误路径只按异常分支描述；`construct_yaml_timestamp` 的时区与分数秒处理、`construct_yaml_float` 对 `.inf`/`.nan`/下划线与前导零的接受范围均未运行核对。
  - 递归深度与锚点：纯 Python 路径的 `recursive_objects` 只检测构造阶段的循环引用并抛出 `found unconstructable recursive node`，但 `Composer` 允许自引用锚点并共享节点实例；深嵌套文档对 Python 调用栈的影响、别名放大（billion laughs 类结构）的规模后果与递归上限未实测；LibYAML 路径的 `_set_max_nest_level`/`_get_max_nest_level` 依赖底层库版本，默认值与超限错误文本仅按 `_yaml.pyx` 与测试文本描述。
  - `lib/_yaml/__init__.py` 兼容桩在 `yaml.__with_libyaml__` 为假时按 Python 版本抛 `ModuleNotFoundError` 或 `ImportError`，为真时发 `DeprecationWarning` 并重新导出 `yaml._yaml` 符号；`lib/yaml/cyaml.py` 的 `CBaseDumper.__init__` 调用 `Representer.__init__` 这一细节仅为源码文本观察，未验证运行后果；`cyaml` 类的 C 扩展与纯 Python 行为一致性未实测。
  - `add_path_resolver` 为实验性 API，`descend_resolver`/`ascend_resolver` 在 Composer 中按路径与索引调用，但路径解析的覆盖顺序、父节点缺失与多文档重置行为只按源码文本描述；`Resolver` 的隐式标签正则（bool/int/float/timestamp/value/merge/yaml/null）与 YAML 1.1 的细微差异只通过归档的 `yaml11.schema` 与测试文本核对，未逐条列出全部边界。
  - `lib/yaml/scanner.py` 中简单键候选的 1024 字符窗口（`index - key.index > 1024`）与必需候选失效逻辑、`flow_level` 下的缩进与 `]`/`}` 处理、块标量缩进检测与 `chomping`/`indentation` 解析，以及 Emitter 的标量分析与行折叠规则均为静态阅读，未手工构造输入逐项验证；`pyproject.toml` 第 3 行与 `setup.py` 第 211 行含上游自带的注释标记词，本专题自写文档未引用，节选区间均避开。
  - 导出侧 `BaseRepresenter.represent_data` 沿 `type(data).__mro__` 查表示器、`object_keeper` 阻止 id 回收、`ignore_aliases` 对不可变标量返回真；`Representer.represent_object` 与 `__reduce_ex__` 的归约表示、`RepresenterError` 的触发条件只按源码文本描述，未运行任何导出或反序列化验证；Emitter 的 `allow_unicode`、行宽与样式回退仅按源码文本记录。
- **版本差异缺口**：未检出 `6.0.5` 之前的 Git 历史，无法通过源码 diff 比较版本差异；主文第 13 章对 5.3.1～6.0.5 变化的说明仅依据归档的 `CHANGES` 条目与当前版本源码注释，未比较旧版本实现，也未核对 6.0.5 之后是否已有新版本修复或新问题。
- **许可与来源边界**：未复制 LibYAML、setuptools、Cython 等第三方许可文本；MIT 许可正文与 `setup.py` 元数据仅按归档原文引用，未作法律解释。自写文档按项目约定采用 MIT，与上游源码混排引用时的许可合规解释需以实际发布方式复核。
