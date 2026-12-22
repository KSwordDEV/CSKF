# Jinja 模板渲染与沙箱边界（Jinja 3.1.6，固定提交归档）

本说明对应专题 [Jinja 模板渲染与沙箱边界](../../../Web安全/模板与反序列化/Jinja模板渲染与沙箱边界/README.md)，记录该专题归档的上游来源、许可依据、未复制全文的来源、取得与校验方式、未执行声明与已知缺口。取得日期为 2026-12-22。全部记录依据静态阅读与本地文件哈希校验，未安装、未编译、未执行、未实测 Jinja、Python 测试套件、MarkupSafe、Babel、任何依赖库、模板渲染、检测查询或本地服务。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交/版本 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/pallets/jinja>（标签 `3.1.6`） | Pallets 项目及贡献者 | 标签 `3.1.6`（标签对象 `2d4ce43010630478ee88b463f731389fa18953f4`）解引用到提交 `15206881c006c79667fe5154fe80c01c65410679`，提交日期 2025-03-05，提交作者 David Lord，提交消息 `release version 3.1.6` | BSD-3-Clause；根目录 `LICENSE.txt`（1,475 字节、28 行，含 `Copyright 2007 Pallets` 与三条款正文）原文保留；`pyproject.toml` classifier 标注 `BSD License`；所选源文件、文档、示例、测试与元数据未改动任何字符 | [上游原文/jinja-3.1.6](../../../Web安全/模板与反序列化/Jinja模板渲染与沙箱边界/上游原文/README.md)（说明页；文件位于专题 `上游原文/jinja-3.1.6/`，说明见上游原文 README） | 共 90 个内容文件、953,337 字节、28,269 行：根目录 5 个（49,344 字节、1,307 行）；`src/jinja2/` 25 个（490,066 字节、14,425 行）；`docs/` 16 个（135,858 字节、4,230 行）；`examples/` 9 个（3,084 字节、131 行）；`tests/` 30 个（274,824 字节、8,162 行）；`requirements/` 5 个（161 字节、14 行）。逐文件路径、字节、行数与 SHA-256 见 [上游原文/README.md](../../../Web安全/模板与反序列化/Jinja模板渲染与沙箱边界/上游原文/README.md) 与 [SHA256SUMS.txt](../../../Web安全/模板与反序列化/Jinja模板渲染与沙箱边界/上游原文/SHA256SUMS.txt) |

说明：

- 选取原则：只取与词法与 Token、Parser 与 AST、`Environment` 配置/overlay、解析编译管线与模板/字节码缓存、加载器路径边界、代码生成（继承/包含/导入/输出/属性与调用）、运行时 `Context`/`Macro`/`Undefined`、自动转义/过滤器/测试、沙箱属性/调用/格式化/不可变环境、扩展/i18n/原生/异步、优化器/元信息/符号跟踪/调试、文档与回归测试直接相关的源文件、文档、示例、测试、依赖约束、许可与元数据。未复制整仓、未检出 Git 历史与其它分支、未归档二进制夹具与 CI 配置。
- 原文按仓库相对路径原样存放于专题 `上游原文/jinja-3.1.6/`，字节未做任何修改；所有文件通过固定提交的 `git cat-file blob HEAD:<路径>` 直接读取对象库写入，避免工作区换行转换；归档前后逐文件哈希与源克隆对象库一致，全部 90 个文件为 LF、无 CR 且以 LF 结尾，全部小于 5 MB。本库补写的机制主文、五篇逐段注释、拆解注释索引、检测映射、上游原文 README 与本来源说明全部另页写在知识库专题目录与来源说明目录中，不改动上游文件。
- 版本选择理由：`3.1.6` 是固定归档的发布标签，包含 3.1.4 的 `xmlattr` 键校验修复、3.1.5 的 `str.format` 间接调用/模板名错误消息转义/可变序列 `clear`、`pop` 修复以及 3.1.6 的 `|attr` 过滤器绕过环境属性查找修复；归档的 `CHANGES.rst` 同时保留了 3.1.4 与 3.1.5 的发布条目，便于静态说明版本脉络。取得克隆时 `git -C <克隆目录> rev-parse HEAD` 为 `15206881c006c79667fe5154fe80c01c65410679`，`git -C <克隆目录> rev-parse "3.1.6^{}"` 返回同一提交；固定该提交后，专题中所有行号与机制描述均以其为准。
- 许可注意：根目录 `LICENSE.txt` 为 BSD-3-Clause 许可正文，已随 90 文件归档；本专题仅引用许可文本、`pyproject.toml` classifier 与源码头部说明，未对许可文本作法律解释。本库自写 Markdown 按项目约定采用 MIT；归档文件、逐行节选与中文注释的再分发应自行核实 BSD-3-Clause 的版权与许可声明保留义务。
- 引用入口：[专题 README](../../../Web安全/模板与反序列化/Jinja模板渲染与沙箱边界/README.md)、[机制与源码拆解](../../../Web安全/模板与反序列化/Jinja模板渲染与沙箱边界/机制与源码拆解.md)、[检测映射](../../../Web安全/模板与反序列化/Jinja模板渲染与沙箱边界/检测映射.md)、[拆解注释索引](../../../Web安全/模板与反序列化/Jinja模板渲染与沙箱边界/拆解注释/README.md)、[上游原文 README](../../../Web安全/模板与反序列化/Jinja模板渲染与沙箱边界/上游原文/README.md) 与 [SHA256SUMS.txt](../../../Web安全/模板与反序列化/Jinja模板渲染与沙箱边界/上游原文/SHA256SUMS.txt)。

## 二、仅登记来源、未复制全文的来源

| 上游/内容 | 固定版本 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| 仓库中未选的 27 个路径：`.devcontainer/devcontainer.json`、`.devcontainer/on-create-command.sh`、`.editorconfig`、`.gitignore`、`.pre-commit-config.yaml`、`.readthedocs.yaml`、`.github/` 下 7 个模板与工作流文件、`artwork/jinjalogo.svg`、`docs/Makefile`、`docs/make.bat`、`docs/_static/jinja-logo-sidebar.png`、`docs/_static/jinja-logo.png`、`requirements/build.txt`、`requirements/dev.txt`、`requirements/docs.txt`、`requirements/tests.txt`、`requirements/tests37.txt`、`requirements/typing.txt`、`scripts/generate_identifier_pattern.py`、`src/jinja2/py.typed`、`tests/res/package.zip` | 标签 `3.1.6` 中未选部分 | 本次为静态机制拆解，90 文件为归档上限；主线聚焦库内机制、文档、测试与元数据；图片、二进制夹具、锁定依赖 `.txt` 与 CI/编辑器配置对词法到沙箱主链路非必需 | 主文与注释只在已归档调用点或仓库文档处描述静态可见行为；未归档脚本、二进制夹具与 CI 流程的内容与运行效果未核对 |
| 构建与开发工具链：`flit_core`、`pytest`、`tox`、`pre-commit` 等（`pyproject.toml` 与 `tox.ini` 声明） | 未归档、未安装 | 属于第三方工具与开发环境，不在固定提交的源码树内；本专题不安装不运行 | 只读取 `pyproject.toml` 与 `tox.ini` 的静态配置；未执行构建、测试或静态检查，工具版本、行为与许可文本未核对 |
| 第三方运行依赖：`MarkupSafe>=2.0`（`Markup`、`escape`、`EscapeFormatter`），可选 `i18n` 依赖 `Babel>=2.7`（`jinja2.ext:babel_extract[i18n]`） | 未归档；版本约束见归档的 `pyproject.toml` | 属第三方模块，不在上游仓库固定提交的对象树内；本专题不下载依赖、不编译 | 主文与注释只按调用点、参数与返回类型描述交互；`Markup` 转义实现、`EscapeFormatter` 细节、Babel 集成与版本差异未逐行核对；未取得模块许可文本 |
| Sigma/YARA/Suricata 检测规则与 SIEM 查询语言 | 无（未取得、未固定） | 检测规则不属于本专题固定归档的源码仓库；任务约束下只归档选定上游原文，不保存规则文件 | 仅在 [检测映射](../../../Web安全/模板与反序列化/Jinja模板渲染与沙箱边界/检测映射.md) 第 6 节以“查询与验证方向草稿”列出思路，明确不是可部署规则、未执行验证 |
| Python 运行时、pip 包源、真实模板与业务数据、宿主 Web 服务与浏览器 | 未取得、未固定 | 不属于固定源码提交；本专题不启动 Python 进程、不安装包、不访问网络、不接触真实模板与用户数据 | 只在解释器版本、异步生命周期、模板加载与输出上下文等调用点与检测映射中描述；运行态、平台差异与真实数据流未核对 |

## 三、取得方式与校验

- 来源固定为 GitHub 仓库 `pallets/jinja` 标签 `3.1.6` 的提交 `15206881c006c79667fe5154fe80c01c65410679`。取得方式为在仓库外工作目录执行 `git clone --branch 3.1.6 --depth 1` 浅克隆并核对标签对象与提交，仅取固定提交文件，未检出历史与其它分支；取得日期 2026-12-22。`git rev-parse HEAD` 与 `git rev-parse "3.1.6^{}"` 已核对为该提交，标签对象 `2d4ce43010630478ee88b463f731389fa18953f4` 解引用为同一提交。未使用标签压缩包归档，因为需要按路径精选 90 个文件并逐文件核对哈希；选定文件全部经 `git cat-file blob HEAD:<路径>` 从对象库读取原始字节，不经工作区换行转换。
- 归档目录 `上游原文/` 下的 `SHA256SUMS.txt` 列出 90 个内容文件的 SHA-256，路径相对 `上游原文/`（形如 `jinja-3.1.6/src/jinja2/lexer.py`），每行以两空格分隔 hash 与路径、64 位小写十六进制、按路径排序，UTF-8 无 BOM、LF 换行；不包含 `上游原文/README.md` 与校验文件自身。`SHA256SUMS.txt` 共 90 行（9,077 字节），其自身 SHA-256 为 `afb7cc20938a3c1f8f55e58060d91f54b68c5df5243b7391af978c386465cd05`，首行为 `5b862470e99aa64bddde35acc358dfc2d8d77a7b011d3767209fa4cf52508d90  jinja-3.1.6/CHANGES.rst`，末行为 `9d909e8587f7cd70ac03f87112fbd2e7cee7f0267f9622d9456b3d9d47c20f6c  jinja-3.1.6/tox.ini`。
- 生成后用 Python `hashlib.sha256` 重新计算并逐项比较，90 个文件全部一致，0 个不匹配；归档文件与源克隆固定提交对象逐字节一致；全部 90 个文件为 LF、无 CR 且以 LF 结尾。复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（按相对 `上游原文/` 解析路径），或使用 Python 读取 `SHA256SUMS.txt` 逐行计算比对；校验清单自身时单独计算 `SHA256SUMS.txt` 的 SHA-256 并对照上文数值。
- 体量：共 90 个内容文件、953,337 字节、28,269 行；单文件最大 `src/jinja2/compiler.py`（74,131 字节、1,998 行），全部小于 5 MB。分组为根目录 5 个 / 49,344 字节 / 1,307 行；`src/jinja2/` 25 个 / 490,066 字节 / 14,425 行；`docs/` 16 个 / 135,858 字节 / 4,230 行；`examples/` 9 个 / 3,084 字节 / 131 行；`tests/` 30 个 / 274,824 字节 / 8,162 行；`requirements/` 5 个 / 161 字节 / 14 行。逐文件明细见 [上游原文/README.md](../../../Web安全/模板与反序列化/Jinja模板渲染与沙箱边界/上游原文/README.md)。
- 本专题共有 11 个自写 Markdown 文件（专题 README、机制与源码拆解、五篇逐段注释、拆解注释索引、检测映射、上游原文 README、本来源说明）。发布前自检脚本检查了 UTF-8 无 BOM、LF、禁用标记为 0、代码围栏配对、机制主文汉字数与二级章节数、五篇注释节选数（各篇 15～28 处）、检测映射二级章节数（7）与 C1～C9 行为链、剥离代码块后的本地相对链接解析与存在性、以及 `SHA256SUMS.txt` 与归档文件集合逐项复算，结果全部通过。临时克隆、草稿与构建/自检脚本保存在仓库外的会话工作目录（`sub_jinja/` 与工作区临时脚本），不在知识库正文中建立链接。

## 四、未执行声明

- 未安装、未编译、未启动、未执行 Python、pip、Jinja、MarkupSafe、Babel、flit_core、pytest、tox 或任何依赖、测试套件、诊断脚本、检测查询与本地服务；未导入 jinja2 模块。
- 未实际解析、编译、渲染任何模板，未运行任何词法、Parser、AST、优化器、代码生成、加载器、缓存、扩展、i18n、原生模板、异步、调试或沙箱测试；未复现 `3.1.4`～`3.1.6` 的任何修复行为。
- 未执行 [检测映射](../../../Web安全/模板与反序列化/Jinja模板渲染与沙箱边界/检测映射.md) 中的任何查询方向、隔离验证设计或行为链观测；这些内容仅为静态设计草稿。
- 所有“默认值”“拒绝路径”“调用顺序”结论均来自固定提交源码文本、仓库文档与 `CHANGES.rst` 的静态阅读；运行时行为、依赖内部实现与部署环境影响未实测。

## 五、已知缺口

- **未归档文件造成的缺口**：未选的 27 个路径（`.devcontainer/`、`.github/`、根点文件、`artwork/`、`docs/Makefile`、`docs/make.bat`、`docs/_static/*.png`、6 个 `requirements/*.txt`、`scripts/generate_identifier_pattern.py`、`src/jinja2/py.typed`、`tests/res/package.zip`）未复制、未逐文件核对；`_identifier.py` 仅作为归档文件存在，其标识符正则生成脚本 `scripts/generate_identifier_pattern.py` 未归档；`docs/conf.py` 与文档示例未参与构建；`tests/` 中 30 个文件仅节选部分测试，其余测试用例、夹具与 `package.zip` 内容未核对；`CHANGES.rst` 中 3.1.4 之前的条目仅按需检索，未逐一梳理。
- **依赖源码缺口**：`MarkupSafe` 的 `Markup` 类、`escape` 与 `EscapeFormatter` 实现未下载、未读取源码（版本约束见 `pyproject.toml` 的 `MarkupSafe>=2.0`），因此 `Markup` 的转义字符集合、`__html__` 协议细节、`EscapeFormatter` 与 `SandboxedFormatter` 多继承时的具体格式行为、`urlize` 中 `Markup` 转义细节只能按调用点标注；`Babel>=2.7` 的 gettext 集成、`flit_core<4` 的构建行为未核对；第三方模块许可文本未复制。
- **源码层面的静态边界与差异（专题保留差异并以源码为准）**：
  - `SandboxedEnvironment.getattr`（`src/jinja2/sandbox.py:314-332`）先执行 `getattr(obj, attribute)`，随后才调用 `wrap_str_format` 与 `is_safe_attribute`；对用户自定义对象，property 或描述符 getter 会在安全判定前执行。`SandboxedEnvironment.getitem`（`sandbox.py:288-312`）在索引路径中捕获 `TypeError`/`LookupError` 但不捕获 `AttributeError`，随后才尝试字符串属性回退。`do_attr`（`src/jinja2/filters.py:1411-1433`）先 `getattr_static`，捕获 `AttributeError` 后调用 `hasattr` 再查动态属性，动态属性查找可能触发对象自定义 `__getattr__`。
  - `SandboxedFormatter.get_field`（`sandbox.py:417-432`）依赖 CPython 内部模块 `_string.formatter_field_name_split` 的导入（`sandbox.py:8`）；非 CPython 实现上的可用性未验证。`wrap_str_format`（`sandbox.py:344-386`）仅在属性访问阶段识别 `format`/`format_map` 绑定方法，静态阅读无法证明不存在其他间接取得或调用路径；3.1.5 修复了已知间接调用，3.1.6 修复了 `|attr` 问题。
  - `MAX_RANGE = 100000`（`sandbox.py:25`）只限制 `safe_range` 构造的 `range` 长度；不限制嵌套循环、输出放大、`**` 运算、其他可迭代对象或过滤器开销。`docs/sandbox.rst:27-52` 明确要求应用侧限制 CPU/内存、捕获编译/渲染错误、注意下游语言与传入对象副作用。
  - `is_safe_callable`（`sandbox.py:257-266`）只检查 `unsafe_callable` 与 `alters_data`，未标记的任意可调用对象都可通过；`is_safe_attribute`（`sandbox.py:248-255`）默认只按单下划线前缀与 `is_internal_attribute` 判定；宿主暴露的 `environment.globals`、`filters`、`tests` 与自定义 `is_safe_attribute` 策略直接决定实际攻击面。
  - `do_mark_safe`（`src/jinja2/filters.py:1373-1377`）直接返回 `Markup(value)` 不做清洗；`do_forceescape`（`filters.py:139-144`）对带 `__html__` 的值先取 HTML 再 `escape(str(...))`，可能双重转义；`do_xmlattr`（`filters.py:254-318`）仅以 `[\s/>=]` 拒绝键中的空白、`/`、`>`、`=`，文档仍要求键不得直接来自用户输入；`htmlsafe_json_dumps`（`src/jinja2/utils.py:637-674`）转义 `<`、`>`、`&`、`'`，文档说明在双引号 HTML 属性中应使用单引号或 `forceescape`；`do_urlize`（`filters.py:746-822`）校验 `extra_schemes` 的 `_uri_scheme_re`，`urlize` 只识别有限 URL/邮箱模式，不等同于完整的 HTML 清理器。
  - `FileSystemBytecodeCache`（`src/jinja2/bccache.py:188-315`）的缓存文件由 magic、pickle 校验和 `marshal` 代码对象组成，`get_source_checksum` 为 SHA-1 校验和，用于失效判断而不是签名；能写缓存目录的一方可以影响模板加载。`ModuleLoader`（`src/jinja2/loaders.py:620-666`）通过 Python 导入机制加载预编译模块，`has_source_access=False`；其 `sys.modules` 注册为弱引用代理。`FileSystemLoader.get_source`（`loaders.py:194-226`）使用 `posixpath.join` 与 `split_template_path` 限制路径片段，但不处理搜索目录外的符号链接或自定义 loader 语义。
  - `DebugExtension`（`src/jinja2/ext.py:615-652`）以 `pprint.pformat(..., depth=3)` 输出 `context.get_all()`、过滤器与测试名；`DebugUndefined`（`src/jinja2/runtime.py:1007-1036`）打印 `{{ 名称 }}`；`debug.rewrite_traceback_stack`（`src/jinja2/debug.py:14-73`）与 `get_template_locals`（`debug.py:150-191`）会把模板上下文变量注入伪 traceback 帧；在生产环境暴露这些信息属于部署风险。`debug.py:73` 返回的 traceback 已重新串接，但本专题未运行验证。
  - `optimizer.py:20-48` 只对 `nodes.Expr` 做常量折叠并以 `has_safe_repr` 限制；`meta.find_undeclared_variables`（`src/jinja2/meta.py:34-55`）复用代码生成器收集 `resolve` 名字，可能抛出编译期异常；`meta.find_referenced_templates` 对动态模板表达式返回 `None`（本专题未节选但进行了静态阅读）；`native_concat`（`src/jinja2/nativetypes.py:16-47`）会在 `literal_eval` 成功时把渲染字符串转成 Python 字面量。
  - 文档文本差异：`docs/sandbox.rst:98-111` 的示例在 `call_binop` 中写 `super().call_binop(self, context, operator, left, right)`，按源码方法签名看多传了 `self`，此处保留原文而不修正；`docs/api.rst:67-72` 与 `docs/api.rst:223-260` 说明未来可能默认开启自动转义，但固定版本 `Environment` 的 `autoescape` 默认值仍为 `False`；`docs/templates.rst` 中关于 2.9 之前需要扩展的说明属于历史信息。
- **版本差异缺口**：未检出 `3.1.6` 之前的 Git 历史，无法通过源码 diff 比较版本差异；主文第 15 章对 3.1.4～3.1.6 变化的说明仅依据归档的 `CHANGES.rst` 条目与当前版本源码注释，未比较旧版本实现，也未核对 3.1.6 之后是否已有新版本修复或新问题。
- **许可与来源边界**：未复制第三方模块 `MarkupSafe`、`Babel` 等的许可文本；BSD-3-Clause 许可正文与 `pyproject.toml` classifier 仅按归档原文引用，未作法律解释。自写文档按项目约定采用 MIT，与上游源码混排引用时的许可合规解释需以实际发布方式复核。
