# Jinja 模板渲染与沙箱边界

本专题以开源 Python 模板引擎 Jinja 仓库（标签 `3.1.6`，标签对象 `2d4ce43010630478ee88b463f731389fa18953f4`，解引用提交 `15206881c006c79667fe5154fe80c01c65410679`，提交日期 2025-03-05）为样本，拆解模板从文本到输出的完整机制链路：默认分隔符与词法状态机、空白控制与括号平衡、Parser 语句分派与 AST 节点、`Environment` 配置与 overlay、解析/编译管线与模板缓存、文件加载器与模板名路径边界、代码生成（继承/包含/导入/输出/属性与调用）、运行时 `Context`/`Macro`/`Undefined`、自动转义与过滤器/测试体系、`SandboxedEnvironment`/`ImmutableSandboxedEnvironment` 的属性/调用/格式化/运算符拦截、扩展与 i18n、原生模板与异步、优化器/元信息/符号跟踪/调试，以及 `3.1.4`～`3.1.6` 的安全修复脉络。重点不在“如何安装或配置 Jinja 渲染某个页面”，而在“不可信模板与不可信变量从词法到输出的每一步，哪些地方做了限制、哪些边界仍由调用方负责”。

内容全部来自公开仓库固定提交的源码、文档、变更记录、示例与测试文本的静态阅读和文本分析。没有安装、编译、启动或执行 Jinja、Python、pytest、MarkupSafe、Babel、flit_core 等任何依赖、测试或命令；没有运行任何模板解析、编译、渲染、过滤器、扩展、缓存、调试或沙箱绕过测试；没有启动任何 Web 服务、脚本或隔离验证环境。核对的是上游文件字节与 SHA-256，不是运行结果；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（16 章）：专题定位/固定版本/静态边界、仓库取舍/归档分组/总体架构、词法与 Token 边界、语法解析与 AST、环境配置/默认值/overlay、解析编译管线/模板缓存/字节码缓存、加载器与模板名路径边界、代码生成（继承/包含/导入/输出/属性/调用）、运行时 Context/Macro/Undefined、自动转义/过滤器/测试体系、沙箱属性/调用/格式化拦截、沙箱边界与已知缺口、扩展/i18n/原生/异步、优化器/元信息/符号跟踪/调试、版本差异与安全修复脉络、观测点/失败路径/盲区 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、复验方法与 `SHA256SUMS.txt` 自身 SHA-256 |
| [拆解注释/01-模板词法与语法树注释.md](拆解注释/01-模板词法与语法树注释.md) | 起始分隔符规则、Lexer 初始化与状态规则表、`tokenize`/`wrap` 的 Token 归一化、`tokeniter` 主循环与 `OptionalLStrip`、括号平衡与状态切换、空匹配保护、`Parser` 语句分派/`subparse`/赋值目标与 `parse`、AST `Node` 基础方法、`Name`/`Const.from_untrusted`/`Filter`/`Test`/`MarkSafe` 节点（23 处节选） |
| [拆解注释/02-环境加载与代码生成注释.md](拆解注释/02-环境加载与代码生成注释.md) | `Environment` 构造参数与 overlay、`getitem`/`getattr` 回退、`parse`/`lex`/`preprocess`/`_tokenize`/`compile`、`handle_exception`/`join_path`/`_load_template`/`get_template`/`from_string`、`split_template_path`、`BaseLoader.load`、`FileSystemLoader.get_source`、`DictLoader`/`ChoiceLoader`/`ModuleLoader`、运算符拦截代码生成、`DependencyFinderVisitor`/`pull_dependencies`、赋值跟踪、`visit_Template`/`visit_Block`/`visit_Extends`/`visit_Include`/`_import_common`/`visit_Output`/`visit_Name`/`visit_Getattr`/`visit_Getitem`/`visit_Call`（28 处节选） |
| [拆解注释/03-沙箱运行时与对象访问注释.md](拆解注释/03-沙箱运行时与对象访问注释.md) | 沙箱常量与黑名单、`_mutable_spec`、`safe_range`/`unsafe`、`is_internal_attribute`、`modifies_known_mutable`、`SandboxedEnvironment` 属性与初始化、`is_safe_attribute`/`is_safe_callable`、`call_binop`/`call_unop`、沙箱 `getitem`/`getattr`/`unsafe_undefined`/`wrap_str_format`/`call`、`ImmutableSandboxedEnvironment`、`SandboxedFormatter`/`SandboxedEscapeFormatter`、编译器运算符与调用分派、`Context` 解析与 `call`/`derived`、`Macro.__call__`、`Undefined`/`ChainableUndefined`/`DebugUndefined`、安全回归测试（25 处节选） |
| [拆解注释/04-过滤器扩展缓存与观测注释.md](拆解注释/04-过滤器扩展缓存与观测注释.md) | `forceescape`/`urlencode`/`xmlattr`/`urlize`/`mark_safe`/`attr`/`tojson` 与 `FILTERS`、`test_defined` 与 `TESTS`、`pass_context` 等装饰器与 `internalcode`、`utils.urlize`/`select_autoescape`/`htmlsafe_json_dumps`、i18n 扩展与 `trans` 解析/`_make_node`、`ExprStmt`/`LoopControl`/`Debug` 扩展、字节码 `bc_magic`/`Bucket`/缓存键/文件缓存原子写入、优化器、`meta` 未声明变量、`Symbols` 跟踪、traceback 重写与 `get_template_locals`、`native_concat`、`async_variant`（28 处节选） |
| [拆解注释/05-文档测试与安全边界注释.md](拆解注释/05-文档测试与安全边界注释.md) | 沙箱文档与安全注意事项/运算符拦截、HTML 转义/Include/Import/Python Methods/autoescape 块、API 自动转义说明/策略/求值上下文、扩展文档、`CHANGES.rst` 3.1.4～3.1.6、`test_security`/`test_loader`/`test_lexnparse`/`test_inheritance`/`test_core_tags`/`test_imports`/`test_api`/`test_utils`/`test_filters`/`test_compile`/`test_ext`/`test_debug` 关键断言（28 处节选） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、异常/输出/生成源码/缓存/文件证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `3.1.6`、提交与 BSD-3-Clause 许可、选取与排除范围、6 个分组体量、90 个归档文件的完整清单（路径/字节/行数）、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `jinja-3.1.6/src/jinja2/lexer.py`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/Jinja模板渲染与沙箱边界.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～2 章，建立共同前提：上游固定为 `3.1.6`（`15206881c006c79667fe5154fe80c01c65410679`，标签对象 `2d4ce43010630478ee88b463f731389fa18953f4`，提交日期 2025-03-05），根目录 `LICENSE.txt` 为 BSD-3-Clause（1,475 字节、28 行）；`pyproject.toml` 声明项目名 `Jinja2`、`requires-python = ">=3.7"`、运行依赖 `MarkupSafe>=2.0`、可选 `i18n` 依赖 `Babel>=2.7`、构建后端 `flit_core<4`；归档 90 个文件共 953,337 字节、28,269 行，单文件最大 `src/jinja2/compiler.py`（74,131 字节、1,998 行）；默认 `autoescape=False`、`undefined=Undefined`、`optimized=True`、`cache_size=400`、`auto_reload=True`、`enable_async=False`，默认分隔符 `{%`/`%}`、`{{`/`}}`、`{#`/`#}`，`trim_blocks=False`、`lstrip_blocks=False`、`newline_sequence="\n"`、`keep_trailing_newline=False`；`DEFAULT_NAMESPACE` 提供 `range`/`dict`/`lipsum`/`cycler`/`joiner`/`namespace`，`DEFAULT_POLICIES` 含 `urlize.rel="noopener"`、`json.dumps_kwargs={"sort_keys": True}` 等。
2. 读第 3～4 章，对照 [01 注释](拆解注释/01-模板词法与语法树注释.md)：词法按起始分隔符长度降序匹配，状态包括根、注释、块、变量、raw、行语句与行注释；`OptionalLStrip` 处理 `-`/`+`、`lstrip_blocks` 与 `trim_blocks`；括号栈防止在未闭合表达式内提前结束标签；`wrap` 归一化数据换行、关键字、标识符、字符串反转义与数字字面量；Parser 按内建标签/`call`/`filter`/扩展表分派，`subparse` 维护结束标签栈并在文件末尾生成期望标签错误；AST `Node` 通过 `set_ctx`/`set_lineno`/`set_environment` 传播上下文，`Const.from_untrusted` 以 `has_safe_repr` 限制常量折叠。
3. 读第 5～8 章，对照 [02 注释](拆解注释/02-环境加载与代码生成注释.md)：`Environment` 浅拷贝过滤器/测试/全局对象与策略并按顺序加载扩展，`overlay` 用 `missing` 哨兵覆盖属性、复制缓存并重新绑定扩展；`_load_template` 以 `(weakref.ref(loader), name)` 为缓存键，`auto_reload` 与 `uptodate` 决定重载；`BaseLoader.load` 串联 `get_source`、字节码桶、`compile` 与 `Template.from_code`；`FileSystemLoader` 通过 `split_template_path` 拒绝 `..` 与本地分隔符，并用 `posixpath.join` 拼接搜索目录；`CodeGenerator` 为每个模板生成 `root` 与各 `block_<name>` 函数，通过 `context.blocks` 列表实现继承，通过 `make_module`/`_get_default_module` 处理导入，输出节点按同步/异步、缓冲/非缓冲与自动转义生成不同代码。
4. 读第 9～12 章与 [03 注释](拆解注释/03-沙箱运行时与对象访问注释.md)：`Context.resolve_or_missing` 先查 `vars` 再查 `parent`，缺失返回 `missing` 哨兵后由 `resolve` 转成 `Undefined`；`Context.call` 按 `_PassArg` 注入上下文/求值上下文/环境并处理 `StopIteration`；`Macro.__call__` 以调用时 `EvalContext.autoescape` 决定转义；`Undefined` 可打印/迭代/布尔但其他操作抛错，`StrictUndefined` 更严格，沙箱不安全属性使用带 `SecurityError` 的 `Undefined`；`SandboxedEnvironment` 通过 `is_safe_attribute`/`is_safe_callable`、`wrap_str_format`/`SandboxedFormatter`、`unsafe` 与 `ImmutableSandboxedEnvironment` 的 `modifies_known_mutable` 实现限制；`docs/sandbox.rst` 明确沙箱不是完整安全方案。
5. 读第 10、13～14 章与 [04 注释](拆解注释/04-过滤器扩展缓存与观测注释.md)：`FILTERS`/`TESTS` 注册表决定模板可用名字；`select_autoescape` 按大小写不敏感后缀选择自动转义，`htmlsafe_json_dumps` 转义 `<`、`>`、`&`、`'`，`xmlattr` 拒绝键含 `[\s/>=]`，`urlize` 校验 `extra_schemes` 并转义链接属性，`do_attr` 先 `getattr_static`/`hasattr` 再委托 `environment.getattr`；`InternationalizationExtension` 的旧式 `trans` 使用 `MarkSafeIfAutoescape` 与 `%` 字典替换；字节码缓存由 `bc_magic`、pickle 校验和 `marshal` 代码对象组成，文件缓存用临时文件加 `os.replace` 写入；优化器只折叠 `Expr`，`meta.find_undeclared_variables` 复用代码生成器，`debug.rewrite_traceback_stack` 按 `__jinja_template__` 映射源码行号并注入模板局部变量；`native_concat` 会尝试 `literal_eval`，`async_variant` 按环境 `is_async` 分派同步/异步实现。
6. 读第 15～16 章与 [05 注释](拆解注释/05-文档测试与安全边界注释.md)：3.1.4 修复 `xmlattr` 键校验（`h75v-3vvj-5mfj`），3.1.5 修复 `str.format` 间接调用（`q2x7-8rv6-6q7h`）、模板名错误消息转义（`gmj6-6f8f-6699`）与已知可变序列 `clear`/`pop`（issue 2032），3.1.6 修复 `|attr` 绕过环境属性查找（`cpwx-vrp4-4pq7`）；文档与测试文本同时给出沙箱适用范围、资源限制、下游语言与错误处理要求。
7. 读 [检测映射.md](检测映射.md)。先看“源码可见/静态依据/未执行”的标注，再用 C1～C9 行为链检查观测点覆盖；第 6 节只是查询与验证方向的文字草稿，不是可部署的 Sigma/YARA/Suricata 规则；第 7 节的隔离验证未执行。
8. 需要核对原文或追溯缺口时，从 [上游原文/README.md](上游原文/README.md) 进入，按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验；仅登记未复制的内容与已知缺口见[来源说明](../../../参考资料/来源说明/红队与对抗/Jinja模板渲染与沙箱边界.md)。[拆解注释/README.md](拆解注释/README.md) 提供五篇注释的覆盖行号对照与复验方法。

## 证据状态

- 静态来源：GitHub 仓库 `pallets/jinja` 标签 `3.1.6`（标签对象 `2d4ce43010630478ee88b463f731389fa18953f4`，提交 `15206881c006c79667fe5154fe80c01c65410679`，提交日期 2025-03-05）的 90 个选定文件（根目录 5 个；`src/jinja2/` 25 个；`docs/` 16 个；`examples/` 9 个；`tests/` 30 个；`requirements/` 5 个），共 953,337 字节、28,269 行，单文件最大 `src/jinja2/compiler.py`（74,131 字节、1,998 行），逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（清单自身 90 行、9,077 字节，SHA-256 为 `afb7cc20938a3c1f8f55e58060d91f54b68c5df5243b7391af978c386465cd05`）。行号均相对 `上游原文/jinja-3.1.6/` 中的固定提交文件。
- 源码分析：机制主文（16 个二级章节）、五篇逐段注释（共 132 处上游原文精确节选，覆盖 36 个文件，代码字符未改动）与检测映射中的调用链、字段、默认值、分支与差异均来自上述文件；所有词法、解析、编译、渲染、过滤器、扩展、缓存、沙箱与调试语义属于静态推演，**未执行验证**。
- 本机实测：无。未安装或运行 Jinja 及其依赖（Python 运行时、MarkupSafe、Babel、flit_core、pytest、tox 等），未执行任何模板解析、编译、渲染、过滤器、扩展、缓存、沙箱、调试或隔离命令，未访问任何外部服务（仅从 GitHub 浅克隆固定标签并读取 Git 对象）。
- 已知缺口：未选的 27 个路径（CI/开发容器/点文件/图片/文档构建文件/锁定依赖 `.txt`/`scripts/generate_identifier_pattern.py`/`src/jinja2/py.typed`/`tests/res/package.zip`）与第三方依赖源码未归档或未逐文件核对；`docs/sandbox.rst` 的 `super().call_binop(self, context, ...)` 示例多传 `self`（按原文保留）；`docs/api.rst` 提到未来可能默认开启自动转义而 `3.1.6` 默认仍为 `False`；沙箱 `getattr` 先读取属性再判定安全（property/描述符 getter 在判定前执行）、`SandboxedFormatter` 依赖 CPython 内部 `_string` 模块、`MAX_RANGE` 只限制 `range`、`is_safe_callable` 对未标注 `unsafe` 的可调用对象放行、`|safe`/`Markup` 不经清洗、`FileSystemBytecodeCache` 校验和只用于失效判断而非签名、`ModuleLoader` 通过导入执行预编译模块、`DebugExtension`/`DebugUndefined`/traceback 重写会把上下文变量带入错误输出；这些静态观察均未复现运行后果。详见[机制与源码拆解.md](机制与源码拆解.md) 第 12、15、16 章、[检测映射.md](检测映射.md) 第 7 节与[来源说明](../../../参考资料/来源说明/红队与对抗/Jinja模板渲染与沙箱边界.md)。

## 来源与许可摘要

- 上游：<https://github.com/pallets/jinja>，标签 `3.1.6`，标签对象 `2d4ce43010630478ee88b463f731389fa18953f4`，提交 `15206881c006c79667fe5154fe80c01c65410679`，提交日期 2025-03-05，取得日期 2026-12-22。根目录 `LICENSE.txt` 为 BSD-3-Clause 许可正文（1,475 字节，28 行，含 `Copyright 2007 Pallets` 与三条款）；`pyproject.toml` classifier 标注 `BSD License`；仓库另含 `README.md`、`CHANGES.rst`、`pyproject.toml`、`tox.ini`，均已归档保留。所选文件保持原样，未改动任何字符。
- 归档：`上游原文/jinja-3.1.6/` 共 90 个文件、953,337 字节、28,269 行，单文件最大 `src/jinja2/compiler.py`（74,131 字节、1,998 行），全部小于 5 MB。全部通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，未复制工作区副本，未检出 Git 历史；全部为 LF 换行、无 CR、以 LF 结尾。
- 仅登记未复制：27 个未选路径（`.devcontainer/`、`.github/` 7 个文件、4 个根点文件、`artwork/jinjalogo.svg`、`docs/Makefile`、`docs/make.bat`、2 张 `docs/_static/*.png`、6 个 `requirements/*.txt`、`scripts/generate_identifier_pattern.py`、`src/jinja2/py.typed`、`tests/res/package.zip`）、构建/测试工具链（`flit_core`、`Babel`、`pytest`、`tox`、`pre-commit` 等）、第三方运行依赖（`MarkupSafe>=2.0`、可选 `Babel>=2.7`）、检测规则/查询语言与 Python 运行时/真实模板数据；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/Jinja模板渲染与沙箱边界.md)。
- 本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、上游原文 README、来源说明）按项目约定采用 MIT；上游原文保持原样，未改动，其 BSD-3-Clause 条款与自写文档许可分别适用。
- 更完整的发布者、选定/排除范围、校验记录与引用入口见[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与[来源说明](../../../参考资料/来源说明/红队与对抗/Jinja模板渲染与沙箱边界.md)。

## 相邻目录

- 上级导航：[模板与反序列化](../README.md)、[Web安全](../../README.md)
- 相邻专题：[XSS输出编码速查](../../XSS与输出编码/XSS输出编码速查/README.md)（HTML 输出编码与自动转义边界，可与 `autoescape`/`|safe`/`|tojson` 对照）
- 相邻专题：[DOM型XSS防护速查](../../XSS与输出编码/DOM型XSS防护速查/README.md)（前端 DOM 渲染与安全输出，可与模板输出进入下游语言时的边界对照）

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
