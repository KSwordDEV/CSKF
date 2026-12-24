# 上游原文说明：Jinja 3.1.6

本目录是专题 [Jinja 模板渲染与沙箱边界](../README.md) 的上游原文归档。内容为 GitHub 仓库 `pallets/jinja` 标签 `3.1.6`（标签对象 `2d4ce43010630478ee88b463f731389fa18953f4`，解引用提交 `15206881c006c79667fe5154fe80c01c65410679`）的 90 个选定文件，按仓库相对路径原样保存在 `jinja-3.1.6/` 下，逐字节取自固定提交的 Git blob，未改动任何字符。取得日期 2026-12-22。本目录与本说明仅用于静态阅读与哈希核对，未安装、未编译、未运行 Jinja，未执行任何测试，未实测。

## 固定版本与许可

- 上游：<https://github.com/pallets/jinja>，标签 `3.1.6`，标签对象 `2d4ce43010630478ee88b463f731389fa18953f4`，解引用提交 `15206881c006c79667fe5154fe80c01c65410679`，提交日期 2025-03-05，提交作者 David Lord，提交消息 `release version 3.1.6`。取得克隆的 `git rev-parse HEAD` 与 `git rev-parse "3.1.6^{}"` 均返回该提交。
- 根目录许可：BSD-3-Clause。归档随附 `jinja-3.1.6/LICENSE.txt`（1,475 字节、28 行，包含 `Copyright 2007 Pallets` 与 BSD 三条款正文）；`pyproject.toml` 的 classifier 声明 `BSD License`。所选源文件、文档、示例与测试未改动任何字符。
- 归档同时保留 `jinja-3.1.6/README.md`（项目定位与链接）、`CHANGES.rst`（含 3.1.4/3.1.5/3.1.6 变更记录）、`pyproject.toml`（项目名 `Jinja2`、`requires-python = ">=3.7"`、依赖 `MarkupSafe>=2.0`、可选 `i18n` 依赖 `Babel>=2.7`、构建后端 `flit_core<4`、pytest 配置 `testpaths = ["tests"]` 与 `filterwarnings = ["error"]`）与 `tox.ini`，用于核对项目定位、版本差异、默认依赖与测试配置。
- 上游代码、文档与元数据保持原样；本专题补写的机制主文、五篇逐段注释、拆解注释索引、检测映射、本 README 与来源说明另页保存，不改动上游文件。上游 BSD-3-Clause 条款与本库自写 Markdown 的 MIT 约定分别适用，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/Jinja模板渲染与沙箱边界.md)。

## 选取与排除

- 选取原则：围绕“词法与 Token → Parser 与 AST → Environment 配置/overlay → 编译、模板缓存与字节码缓存 → 加载器路径边界 → 代码生成（继承/包含/导入/输出/属性与调用） → 运行时 Context/Macro/Undefined → 自动转义/过滤器/测试 → 沙箱属性/调用/格式化/不可变环境 → 扩展/i18n/原生/异步 → 优化器/元信息/符号跟踪/调试 → 文档、变更记录与回归测试”这条主线，选取直接参与这些机制的原始源码、文档、示例、测试、依赖约束与许可，共 90 个文件（专题归档规模上限），全部小于 5 MB。
- 已选并归档（90 个）：
  - 根目录（5 个）：`CHANGES.rst`、`LICENSE.txt`、`README.md`、`pyproject.toml`、`tox.ini`；
  - `src/jinja2/`（25 个）：`__init__.py`、`_identifier.py`、`async_utils.py`、`bccache.py`、`compiler.py`、`constants.py`、`debug.py`、`defaults.py`、`environment.py`、`exceptions.py`、`ext.py`、`filters.py`、`idtracking.py`、`lexer.py`、`loaders.py`、`nativetypes.py`、`nodes.py`、`optimizer.py`、`parser.py`、`runtime.py`、`sandbox.py`、`tests.py`、`utils.py`、`visitor.py`、`meta.py`；
  - `docs/`（16 个）：`docs/api.rst`、`docs/changes.rst`、`docs/conf.py`、`docs/examples/cache_extension.py`、`docs/examples/inline_gettext_extension.py`、`docs/extensions.rst`、`docs/faq.rst`、`docs/index.rst`、`docs/integration.rst`、`docs/intro.rst`、`docs/license.rst`、`docs/nativetypes.rst`、`docs/sandbox.rst`、`docs/switching.rst`、`docs/templates.rst`、`docs/tricks.rst`；
  - `examples/`（9 个）：`examples/basic/cycle.py`、`examples/basic/debugger.py`、`examples/basic/inheritance.py`、`examples/basic/templates/broken.html`、`examples/basic/templates/subbroken.html`、`examples/basic/test.py`、`examples/basic/test_filter_and_linestatements.py`、`examples/basic/test_loop_filter.py`、`examples/basic/translate.py`；
  - `tests/`（30 个）：`tests/conftest.py`、`tests/res/__init__.py`、`tests/res/templates/broken.html`、`tests/res/templates/foo/test.html`、`tests/res/templates/mojibake.txt`、`tests/res/templates/syntaxerror.html`、`tests/res/templates/test.html`、`tests/res/templates2/foo`、`tests/test_api.py`、`tests/test_async.py`、`tests/test_async_filters.py`、`tests/test_bytecode_cache.py`、`tests/test_compile.py`、`tests/test_core_tags.py`、`tests/test_debug.py`、`tests/test_ext.py`、`tests/test_filters.py`、`tests/test_idtracking.py`、`tests/test_imports.py`、`tests/test_inheritance.py`、`tests/test_lexnparse.py`、`tests/test_loader.py`、`tests/test_nativetypes.py`、`tests/test_nodes.py`、`tests/test_pickle.py`、`tests/test_regression.py`、`tests/test_runtime.py`、`tests/test_security.py`、`tests/test_tests.py`、`tests/test_utils.py`；
  - `requirements/`（5 个）：`requirements/build.in`、`requirements/dev.in`、`requirements/docs.in`、`requirements/tests.in`、`requirements/typing.in`。
- 未选、仅登记未复制（共 27 个路径，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/Jinja模板渲染与沙箱边界.md)）：
  - 构建与 CI 配置：`.devcontainer/devcontainer.json`、`.devcontainer/on-create-command.sh`、`.editorconfig`、`.github/ISSUE_TEMPLATE/bug-report.md`、`.github/ISSUE_TEMPLATE/config.yml`、`.github/ISSUE_TEMPLATE/feature-request.md`、`.github/pull_request_template.md`、`.github/workflows/lock.yaml`、`.github/workflows/publish.yaml`、`.github/workflows/tests.yaml`、`.gitignore`、`.pre-commit-config.yaml`、`.readthedocs.yaml`、`docs/Makefile`、`docs/make.bat`；
  - 资源、脚本与类型标记：`artwork/jinjalogo.svg`、`docs/_static/jinja-logo-sidebar.png`、`docs/_static/jinja-logo.png`、`scripts/generate_identifier_pattern.py`、`src/jinja2/py.typed`；
  - 锁定依赖文件：`requirements/build.txt`、`requirements/dev.txt`、`requirements/docs.txt`、`requirements/tests.txt`、`requirements/tests37.txt`、`requirements/typing.txt`；
  - 二进制测试夹具：`tests/res/package.zip`。
- 未选文件不复制、不下载、不执行；未归档模块的内部细节、二进制内容与 CI 流程未核对。
- 特别说明：所有归档文件均通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库直接读取，而不是复制工作区文件，以避免宿主换行设置将 LF 转成 CRLF 造成字节差异；归档后逐文件计算 SHA-256 并与源克隆对象比对一致；90 个文件全部为 LF 换行、无 CR，全部以 LF 结尾。

## 分组体量

共 6 个分组、90 个文件、953,337 字节、28,269 行；单文件最大为 `src/jinja2/compiler.py`（74,131 字节，1,998 行），全部文件均小于 5 MB。

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录与元数据 | 5 | 49,344 | 1,307 |
| 核心库源码 | 25 | 490,066 | 14,425 |
| 文档 | 16 | 135,858 | 4,230 |
| 示例 | 9 | 3,084 | 131 |
| 测试 | 30 | 274,824 | 8,162 |
| 依赖约束 | 5 | 161 | 14 |
| 合计 | 90 | 953,337 | 28,269 |

## 校验文件说明

- 本目录的 `SHA256SUMS.txt` 共 90 行，每行格式为 `<64 位小写十六进制 hash><两个空格>jinja-3.1.6/<相对路径>`，按路径字典序排序；它列出 `jinja-3.1.6/` 下全部 90 个归档文件的 SHA-256，不包含本 README 与校验文件自身。
- `SHA256SUMS.txt` 自身为 UTF-8 无 BOM、LF 换行，共 9,077 字节，其 SHA-256 为 `afb7cc20938a3c1f8f55e58060d91f54b68c5df5243b7391af978c386465cd05`（校验清单自身时请单独复算，不要把该值写入清单本身）。
- 复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（清单路径相对 `上游原文/` 解析），或用 Python 读取每一行并对其余列路径计算 `hashlib.sha256` 比对；应得到 90 个文件全部一致、无缺失与多余。本专题构建后已逐项复算，90 项全部一致（清单自身哈希另见上）。本复验只涉及文本比对与哈希计算，不需要也不应安装或运行 Jinja。
- 本专题共有 11 个自写 Markdown 文件，另有该清单文件；构建与自检脚本位于仓库外工作目录（`sub_jinja/` 与工作区临时脚本），不在知识库正文中建立链接。

## 完整文件清单

以下按分组列出全部归档文件，路径相对 `上游原文/`（即 `jinja-3.1.6/<路径>`），字节与行数按归档文件实际内容统计（行数按 Python `splitlines()` 切分计数）：

### 根目录与元数据（5 个）

- `jinja-3.1.6/CHANGES.rst` — 42,510 字节 / 1,057 行
- `jinja-3.1.6/LICENSE.txt` — 1,475 字节 / 28 行
- `jinja-3.1.6/README.md` — 1,812 字节 / 57 行
- `jinja-3.1.6/pyproject.toml` — 2,170 字节 / 102 行
- `jinja-3.1.6/tox.ini` — 1,377 字节 / 63 行

### 核心库源码（25 个）

- `jinja-3.1.6/src/jinja2/__init__.py` — 1,928 字节 / 38 行
- `jinja-3.1.6/src/jinja2/_identifier.py` — 1,958 字节 / 6 行
- `jinja-3.1.6/src/jinja2/async_utils.py` — 2,834 字节 / 99 行
- `jinja-3.1.6/src/jinja2/bccache.py` — 14,061 字节 / 408 行
- `jinja-3.1.6/src/jinja2/compiler.py` — 74,131 字节 / 1,998 行
- `jinja-3.1.6/src/jinja2/constants.py` — 1,433 字节 / 20 行
- `jinja-3.1.6/src/jinja2/debug.py` — 6,297 字节 / 191 行
- `jinja-3.1.6/src/jinja2/defaults.py` — 1,267 字节 / 48 行
- `jinja-3.1.6/src/jinja2/environment.py` — 61,513 字节 / 1,672 行
- `jinja-3.1.6/src/jinja2/exceptions.py` — 5,071 字节 / 166 行
- `jinja-3.1.6/src/jinja2/ext.py` — 31,875 字节 / 870 行
- `jinja-3.1.6/src/jinja2/filters.py` — 55,212 字节 / 1,873 行
- `jinja-3.1.6/src/jinja2/idtracking.py` — 10,555 字节 / 318 行
- `jinja-3.1.6/src/jinja2/lexer.py` — 29,786 字节 / 868 行
- `jinja-3.1.6/src/jinja2/loaders.py` — 24,055 字节 / 693 行
- `jinja-3.1.6/src/jinja2/meta.py` — 4,397 字节 / 112 行
- `jinja-3.1.6/src/jinja2/nativetypes.py` — 4,210 字节 / 130 行
- `jinja-3.1.6/src/jinja2/nodes.py` — 34,579 字节 / 1,206 行
- `jinja-3.1.6/src/jinja2/optimizer.py` — 1,651 字节 / 48 行
- `jinja-3.1.6/src/jinja2/parser.py` — 40,383 字节 / 1,049 行
- `jinja-3.1.6/src/jinja2/runtime.py` — 34,249 字节 / 1,062 行
- `jinja-3.1.6/src/jinja2/sandbox.py` — 15,009 字节 / 436 行
- `jinja-3.1.6/src/jinja2/tests.py` — 5,926 字节 / 256 行
- `jinja-3.1.6/src/jinja2/utils.py` — 24,129 字节 / 766 行
- `jinja-3.1.6/src/jinja2/visitor.py` — 3,557 字节 / 92 行

### 文档（16 个）

- `jinja-3.1.6/docs/api.rst` — 30,790 字节 / 919 行
- `jinja-3.1.6/docs/changes.rst` — 45 字节 / 4 行
- `jinja-3.1.6/docs/conf.py` — 1,973 字节 / 55 行
- `jinja-3.1.6/docs/examples/cache_extension.py` — 2,053 字节 / 54 行
- `jinja-3.1.6/docs/examples/inline_gettext_extension.py` — 2,397 字节 / 71 行
- `jinja-3.1.6/docs/extensions.rst` — 13,070 字节 / 427 行
- `jinja-3.1.6/docs/faq.rst` — 3,376 字节 / 77 行
- `jinja-3.1.6/docs/index.rst` — 553 字节 / 29 行
- `jinja-3.1.6/docs/integration.rst` — 2,754 字节 / 94 行
- `jinja-3.1.6/docs/intro.rst` — 1,976 字节 / 63 行
- `jinja-3.1.6/docs/license.rst` — 98 字节 / 5 行
- `jinja-3.1.6/docs/nativetypes.rst` — 1,843 字节 / 75 行
- `jinja-3.1.6/docs/sandbox.rst` — 4,184 字节 / 111 行
- `jinja-3.1.6/docs/switching.rst` — 4,413 字节 / 181 行
- `jinja-3.1.6/docs/templates.rst` — 63,165 字节 / 1,965 行
- `jinja-3.1.6/docs/tricks.rst` — 3,168 字节 / 100 行

### 示例（9 个）

- `jinja-3.1.6/examples/basic/cycle.py` — 301 字节 / 16 行
- `jinja-3.1.6/examples/basic/debugger.py` — 223 字节 / 6 行
- `jinja-3.1.6/examples/basic/inheritance.py` — 392 字节 / 13 行
- `jinja-3.1.6/examples/basic/templates/broken.html` — 124 字节 / 6 行
- `jinja-3.1.6/examples/basic/templates/subbroken.html` — 64 字节 / 3 行
- `jinja-3.1.6/examples/basic/test.py` — 679 字节 / 29 行
- `jinja-3.1.6/examples/basic/test_filter_and_linestatements.py` — 456 字节 / 27 行
- `jinja-3.1.6/examples/basic/test_loop_filter.py` — 301 字节 / 13 行
- `jinja-3.1.6/examples/basic/translate.py` — 544 字节 / 18 行

### 测试（30 个）

- `jinja-3.1.6/tests/conftest.py` — 1,184 字节 / 49 行
- `jinja-3.1.6/tests/res/__init__.py` — 0 字节 / 0 行
- `jinja-3.1.6/tests/res/templates/broken.html` — 26 字节 / 3 行
- `jinja-3.1.6/tests/res/templates/foo/test.html` — 4 字节 / 1 行
- `jinja-3.1.6/tests/res/templates/mojibake.txt` — 13 字节 / 1 行
- `jinja-3.1.6/tests/res/templates/syntaxerror.html` — 47 字节 / 4 行
- `jinja-3.1.6/tests/res/templates/test.html` — 4 字节 / 1 行
- `jinja-3.1.6/tests/res/templates2/foo` — 99 字节 / 2 行
- `jinja-3.1.6/tests/test_api.py` — 16,861 字节 / 435 行
- `jinja-3.1.6/tests/test_async.py` — 24,054 字节 / 734 行
- `jinja-3.1.6/tests/test_async_filters.py` — 9,362 字节 / 321 行
- `jinja-3.1.6/tests/test_bytecode_cache.py` — 1,984 字节 / 77 行
- `jinja-3.1.6/tests/test_compile.py` — 3,889 字节 / 108 行
- `jinja-3.1.6/tests/test_core_tags.py` — 20,597 字节 / 603 行
- `jinja-3.1.6/tests/test_debug.py` — 3,704 字节 / 117 行
- `jinja-3.1.6/tests/test_ext.py` — 26,315 字节 / 739 行
- `jinja-3.1.6/tests/test_filters.py` — 32,744 字节 / 883 行
- `jinja-3.1.6/tests/test_idtracking.py` — 8,653 字节 / 290 行
- `jinja-3.1.6/tests/test_imports.py` — 7,571 字节 / 205 行
- `jinja-3.1.6/tests/test_inheritance.py` — 13,504 字节 / 410 行
- `jinja-3.1.6/tests/test_lexnparse.py` — 35,473 字节 / 1,030 行
- `jinja-3.1.6/tests/test_loader.py` — 15,606 字节 / 436 行
- `jinja-3.1.6/tests/test_nativetypes.py` — 4,526 字节 / 172 行
- `jinja-3.1.6/tests/test_nodes.py` — 86 字节 / 3 行
- `jinja-3.1.6/tests/test_pickle.py` — 148 字节 / 6 行
- `jinja-3.1.6/tests/test_regression.py` — 22,902 字节 / 767 行
- `jinja-3.1.6/tests/test_runtime.py` — 4,172 字节 / 125 行
- `jinja-3.1.6/tests/test_security.py` — 7,078 字节 / 202 行
- `jinja-3.1.6/tests/test_tests.py` — 7,851 字节 / 233 行
- `jinja-3.1.6/tests/test_utils.py` — 6,367 字节 / 205 行

### 依赖约束（5 个）

- `jinja-3.1.6/requirements/build.in` — 6 字节 / 1 行
- `jinja-3.1.6/requirements/dev.in` — 69 字节 / 6 行
- `jinja-3.1.6/requirements/docs.in` — 69 字节 / 4 行
- `jinja-3.1.6/requirements/tests.in` — 12 字节 / 2 行
- `jinja-3.1.6/requirements/typing.in` — 5 字节 / 1 行

<!-- kb-navigation:start -->

- [jinja-3.1.6/](jinja-3.1.6/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
