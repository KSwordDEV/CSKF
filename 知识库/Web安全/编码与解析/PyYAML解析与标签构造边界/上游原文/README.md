# 上游原文说明：PyYAML 6.0.5

本目录是专题 [PyYAML 解析与标签构造边界](../README.md) 的上游原文归档。内容为 GitHub 仓库 `yaml/pyyaml` 标签 `6.0.5`（轻量标签直接指向提交 `49e3d3a50246d84656b8670c10a5256119be9de8`）的 90 个选定文件，按仓库相对路径原样保存在 `pyyaml-6.0.5/` 下，逐字节取自固定提交的 Git blob，未改动任何字符。取得日期 2026-12-22。本目录与本说明仅用于静态阅读与哈希核对，未安装、未编译、未运行 PyYAML、LibYAML 或 Cython，未执行任何测试，未实测。

## 固定版本与许可

- 上游：<https://github.com/yaml/pyyaml>，标签 `6.0.5`，该标签为轻量标签（`git cat-file -t 6.0.5` 返回 `commit`），直接指向提交 `49e3d3a50246d84656b8670c10a5256119be9de8`，提交日期 2026-12-14，提交作者 Matt Davis，提交消息 `Release 6.0.5 (#1048)`。取得克隆的 `git rev-parse HEAD` 与 `git rev-parse "6.0.5^{}"` 均返回该提交。
- 根目录许可：MIT。归档随附 `pyyaml-6.0.5/LICENSE`（1,101 字节、20 行，包含 `Copyright (c) 2017-2021 Ingy döt Net`、`Copyright (c) 2006-2016 Kirill Simonov` 与 MIT 许可正文）；`setup.py` 的 `LICENSE` 字段声明 `MIT`，classifier 含 `License :: OSI Approved :: MIT License`；`README.md` 写明 “PyYAML is released under the MIT license.”。所选源文件、文档、示例与测试未改动任何字符。
- 归档同时保留 `pyyaml-6.0.5/CHANGES`（含 5.3.1、5.4 与 6.0～6.0.5 变更记录）、`README.md`（安装、LibYAML 绑定、测试与安全建议）、`setup.py`（项目元数据、Cython 构建条件与测试命令）、`pyproject.toml`（构建系统与后端 `_pyyaml_pep517`）、`MANIFEST.in`、`Makefile`、`tox.ini` 与 `announcement.msg`，用于核对项目定位、版本差异、依赖与构建约束。
- 上游代码、文档与元数据保持原样；本专题补写的机制主文、五篇逐段注释、拆解注释索引、检测映射、本 README 与来源说明另页保存，不改动上游文件。上游 MIT 条款与本库自写 Markdown 的 MIT 约定分别适用，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/PyYAML解析与标签构造边界.md)。

## 选取与排除

- 选取原则：围绕“Reader 输入解码与可打印检查 → Scanner 简单键/缩进/锚点/标签/标量词法 → Parser 事件状态机与指令 → Composer 节点树与锚点 → Resolver 隐式与路径规则 → BaseConstructor 与 SafeConstructor 的类型转换、合并键与位数限制 → FullConstructor/UnsafeConstructor 的 Python 标签与状态键黑名单 → Loader 组合与顶层 API → Representer/Serializer/Emitter 导出链路 → 错误位置模型 → LibYAML/Cython 扩展与兼容桩 → 变更记录与回归测试”这条主线，选取直接参与这些机制的原始源码、示例、测试、构建元数据与许可，共 90 个文件（专题归档规模上限），全部小于 5 MB。
- 已选并归档（90 个）：
  - 根目录（9 个）：`CHANGES`、`LICENSE`、`README.md`、`setup.py`、`pyproject.toml`、`MANIFEST.in`、`Makefile`、`tox.ini`、`announcement.msg`；
  - 构建与 CI（7 个）：`.github/SECURITY.md`、`.github/workflows/ci.yaml`、`.github/actions/dynamatrix/action.yml`、`.github/actions/dynamatrix/matrix_yaml_to_json.py`、`packaging/_pyyaml_pep517.py`、`packaging/build/libyaml.sh`、`packaging/build/smoketest.py`；
  - 示例（4 个）：`examples/yaml-highlight/yaml_hl.py`、`examples/yaml-highlight/yaml_hl.cfg`、`examples/pygments-lexer/example.yaml`、`examples/pygments-lexer/yaml.py`；
  - 核心库源码（21 个）：`lib/_yaml/__init__.py`、`lib/yaml/__init__.py`、`lib/yaml/composer.py`、`lib/yaml/constructor.py`、`lib/yaml/cyaml.py`、`lib/yaml/dumper.py`、`lib/yaml/emitter.py`、`lib/yaml/error.py`、`lib/yaml/events.py`、`lib/yaml/loader.py`、`lib/yaml/nodes.py`、`lib/yaml/parser.py`、`lib/yaml/reader.py`、`lib/yaml/representer.py`、`lib/yaml/resolver.py`、`lib/yaml/scanner.py`、`lib/yaml/serializer.py`、`lib/yaml/tokens.py`、`yaml/_yaml.h`、`yaml/_yaml.pxd`、`yaml/_yaml.pyx`；
  - 测试（49 个）：`tests/legacy_tests/` 下 24 个 Python 源文件（`canonical.py`、`conftest.py`、`test_all.py`、`test_appliance.py`、`test_build.py`、`test_build_ext.py`、`test_canonical.py`、`test_constructor.py`、`test_dump_load.py`、`test_emitter.py`、`test_errors.py`、`test_input_output.py`、`test_mark.py`、`test_multi_constructor.py`、`test_reader.py`、`test_recursive.py`、`test_representer.py`、`test_resolver.py`、`test_schema.py`、`test_sort_keys.py`、`test_structure.py`、`test_tokens.py`、`test_yaml.py`、`test_yaml_ext.py`）、顶层 3 个测试文件（`tests/test_libyaml_recursion_control.py`、`tests/test_merge.py`、`tests/test_type_quirks.py`）与 `tests/legacy_tests/data/` 下 22 个文本夹具（`yaml11.schema`、`invalid-character.loader-error`、`invalid-character.stream-error`、`spec-10-08.data`、`unclosed-bracket.loader-error`、`aliases.events`、`documents.events`、`tags.events`、`test_mark.marks`、`construct-python-object.code`、`construct-python-object.data`、`construct-binary-py3.code`、`construct-binary-py3.data`、`construct-merge.code`、`construct-merge.data`、`construct-timestamp.code`、`construct-timestamp.data`、`duplicate-mapping-key.former-loader-error.code`、`duplicate-mapping-key.former-loader-error.data`、`duplicate-anchor-1.loader-error`、`undefined-anchor.loader-error`、`spec-10-10.data`）。
- 未选、仅登记未复制（共 554 个文件，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/PyYAML解析与标签构造边界.md)）：
  - 根目录点文件：`.gitignore`（1 个）；
  - 兼容层空标记文件：`yaml/__init__.pxd`（0 字节，1 个）；
  - 测试夹具：`tests/legacy_tests/data/` 下其余 552 个文本与事件夹具（该目录共 574 个文件，本次按代表性与行文需要选取 22 个，未逐个复制）。
- 未选文件不复制、不下载、不执行；未归档模块的内部细节、其他夹具内容与 CI 流程未核对。
- 特别说明：所有归档文件均通过 `git -C <克隆目录> cat-file blob HEAD:<路径>` 从固定提交对象库直接读取，而不是复制工作区文件，以避免宿主换行设置将 LF 转成 CRLF 造成字节差异；归档后逐文件计算 SHA-256 并与源克隆对象比对一致；90 个文件全部为 LF 换行、无 CR 且非空（`yaml/__init__.pxd` 因 0 字节未选）；其中 `MANIFEST.in` 与 `packaging/build/smoketest.py` 两个上游原文件本身不以换行结尾，其余 88 个文件以 LF 结尾。

## 分组体量

共 5 个分组、90 个文件、506,718 字节、13,807 行；单文件最大为 `yaml/_yaml.pyx`（59,591 字节，1,403 行），全部文件均小于 5 MB。

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录与元数据 | 9 | 32,340 | 893 |
| 构建与 CI | 7 | 32,131 | 921 |
| 示例 | 4 | 29,587 | 962 |
| 核心库源码 | 21 | 290,000 | 7,632 |
| 测试 | 49 | 122,660 | 3,399 |
| 合计 | 90 | 506,718 | 13,807 |

## 校验文件说明

- 本目录的 `SHA256SUMS.txt` 共 90 行，每行格式为 `<64 位小写十六进制 hash><两个空格>pyyaml-6.0.5/<相对路径>`，按路径字典序排序；它列出 `pyyaml-6.0.5/` 下全部 90 个归档文件的 SHA-256，不包含本 README 与校验文件自身。
- `SHA256SUMS.txt` 自身为 UTF-8 无 BOM、LF 换行，共 9,997 字节，其 SHA-256 为 `07371c5f98d38c3297eca492f1efff037e347cb46514adc55249cc8e6fbcc816`（校验清单自身时请单独复算，不要把该值写入清单本身）；首行为 `pyyaml-6.0.5/.github/SECURITY.md`，末行为 `pyyaml-6.0.5/yaml/_yaml.pyx`。
- 复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（清单路径相对 `上游原文/` 解析），或用 Python 读取每一行并对其余列路径计算 `hashlib.sha256` 比对；应得到 90 个文件全部一致、无缺失与多余。本专题构建后已逐项复算，90 项全部一致（清单自身哈希另见上）。本复验只涉及文本比对与哈希计算，不需要也不应安装或运行 PyYAML。
- 本专题共有 11 个自写 Markdown 文件，另有该清单文件；构建与自检脚本位于仓库外工作目录（`sub_pyyaml/` 与工作区临时脚本），不在知识库正文中建立链接。

## 完整文件清单

以下按分组列出全部归档文件，路径相对 `上游原文/`（即 `pyyaml-6.0.5/<路径>`），字节与行数按归档文件实际内容统计（行数按 Python `splitlines()` 切分计数）：

### 根目录与元数据（9 个）

- `pyyaml-6.0.5/CHANGES` — 12,808 字节 / 288 行
- `pyyaml-6.0.5/LICENSE` — 1,101 字节 / 20 行
- `pyyaml-6.0.5/README.md` — 1,572 字节 / 53 行
- `pyyaml-6.0.5/setup.py` — 12,321 字节 / 358 行
- `pyyaml-6.0.5/pyproject.toml` — 240 字节 / 8 行
- `pyyaml-6.0.5/MANIFEST.in` — 315 字节 / 8 行
- `pyyaml-6.0.5/Makefile` — 989 字节 / 51 行
- `pyyaml-6.0.5/tox.ini` — 147 字节 / 9 行
- `pyyaml-6.0.5/announcement.msg` — 2,847 字节 / 98 行

### 构建与 CI（7 个）

- `pyyaml-6.0.5/.github/SECURITY.md` — 476 字节 / 10 行
- `pyyaml-6.0.5/.github/workflows/ci.yaml` — 25,515 字节 / 697 行
- `pyyaml-6.0.5/.github/actions/dynamatrix/action.yml` — 621 字节 / 22 行
- `pyyaml-6.0.5/.github/actions/dynamatrix/matrix_yaml_to_json.py` — 2,332 字节 / 71 行
- `pyyaml-6.0.5/packaging/_pyyaml_pep517.py` — 1,149 字节 / 51 行
- `pyyaml-6.0.5/packaging/build/libyaml.sh` — 1,294 字节 / 48 行
- `pyyaml-6.0.5/packaging/build/smoketest.py` — 744 字节 / 22 行

### 示例（4 个）

- `pyyaml-6.0.5/examples/yaml-highlight/yaml_hl.py` — 4,434 字节 / 114 行
- `pyyaml-6.0.5/examples/yaml-highlight/yaml_hl.cfg` — 4,485 字节 / 115 行
- `pyyaml-6.0.5/examples/pygments-lexer/example.yaml` — 5,052 字节 / 302 行
- `pyyaml-6.0.5/examples/pygments-lexer/yaml.py` — 15,616 字节 / 431 行

### 核心库源码（21 个）

- `pyyaml-6.0.5/lib/_yaml/__init__.py` — 1,402 字节 / 33 行
- `pyyaml-6.0.5/lib/yaml/__init__.py` — 12,311 字节 / 390 行
- `pyyaml-6.0.5/lib/yaml/composer.py` — 4,883 字节 / 139 行
- `pyyaml-6.0.5/lib/yaml/constructor.py` — 29,939 字节 / 771 行
- `pyyaml-6.0.5/lib/yaml/cyaml.py` — 3,851 字节 / 101 行
- `pyyaml-6.0.5/lib/yaml/dumper.py` — 2,837 字节 / 62 行
- `pyyaml-6.0.5/lib/yaml/emitter.py` — 43,006 字节 / 1,137 行
- `pyyaml-6.0.5/lib/yaml/error.py` — 2,533 字节 / 75 行
- `pyyaml-6.0.5/lib/yaml/events.py` — 2,445 字节 / 86 行
- `pyyaml-6.0.5/lib/yaml/loader.py` — 2,061 字节 / 63 行
- `pyyaml-6.0.5/lib/yaml/nodes.py` — 1,541 字节 / 51 行
- `pyyaml-6.0.5/lib/yaml/parser.py` — 25,495 字节 / 589 行
- `pyyaml-6.0.5/lib/yaml/reader.py` — 6,794 字节 / 185 行
- `pyyaml-6.0.5/lib/yaml/representer.py` — 14,190 字节 / 389 行
- `pyyaml-6.0.5/lib/yaml/resolver.py` — 9,004 字节 / 227 行
- `pyyaml-6.0.5/lib/yaml/scanner.py` — 51,279 字节 / 1,435 行
- `pyyaml-6.0.5/lib/yaml/serializer.py` — 4,165 字节 / 111 行
- `pyyaml-6.0.5/lib/yaml/tokens.py` — 2,573 字节 / 104 行
- `pyyaml-6.0.5/yaml/_yaml.h` — 311 字节 / 13 行
- `pyyaml-6.0.5/yaml/_yaml.pxd` — 9,789 字节 / 268 行
- `pyyaml-6.0.5/yaml/_yaml.pyx` — 59,591 字节 / 1,403 行

### 测试（49 个）

- `pyyaml-6.0.5/tests/legacy_tests/canonical.py` — 12,371 字节 / 361 行
- `pyyaml-6.0.5/tests/legacy_tests/conftest.py` — 4,710 字节 / 132 行
- `pyyaml-6.0.5/tests/legacy_tests/test_all.py` — 322 字节 / 15 行
- `pyyaml-6.0.5/tests/legacy_tests/test_appliance.py` — 5,291 字节 / 148 行
- `pyyaml-6.0.5/tests/legacy_tests/test_build.py` — 350 字节 / 10 行
- `pyyaml-6.0.5/tests/legacy_tests/test_build_ext.py` — 359 字节 / 11 行
- `pyyaml-6.0.5/tests/legacy_tests/test_canonical.py` — 1,221 字节 / 43 行
- `pyyaml-6.0.5/tests/legacy_tests/test_constructor.py` — 10,202 字节 / 304 行
- `pyyaml-6.0.5/tests/legacy_tests/test_dump_load.py` — 607 字节 / 23 行
- `pyyaml-6.0.5/tests/legacy_tests/test_emitter.py` — 4,417 字节 / 104 行
- `pyyaml-6.0.5/tests/legacy_tests/test_errors.py` — 2,182 字节 / 71 行
- `pyyaml-6.0.5/tests/legacy_tests/test_input_output.py` — 5,572 字节 / 141 行
- `pyyaml-6.0.5/tests/legacy_tests/test_mark.py` — 998 字节 / 33 行
- `pyyaml-6.0.5/tests/legacy_tests/test_multi_constructor.py` — 1,573 字节 / 65 行
- `pyyaml-6.0.5/tests/legacy_tests/test_reader.py` — 1,073 字节 / 38 行
- `pyyaml-6.0.5/tests/legacy_tests/test_recursive.py` — 1,349 字节 / 52 行
- `pyyaml-6.0.5/tests/legacy_tests/test_representer.py` — 1,605 字节 / 44 行
- `pyyaml-6.0.5/tests/legacy_tests/test_resolver.py` — 3,492 字节 / 98 行
- `pyyaml-6.0.5/tests/legacy_tests/test_schema.py` — 3,960 字节 / 152 行
- `pyyaml-6.0.5/tests/legacy_tests/test_sort_keys.py` — 990 字节 / 31 行
- `pyyaml-6.0.5/tests/legacy_tests/test_structure.py` — 7,169 字节 / 199 行
- `pyyaml-6.0.5/tests/legacy_tests/test_tokens.py` — 2,362 字节 / 80 行
- `pyyaml-6.0.5/tests/legacy_tests/test_yaml.py` — 550 字节 / 23 行
- `pyyaml-6.0.5/tests/legacy_tests/test_yaml_ext.py` — 11,534 字节 / 294 行
- `pyyaml-6.0.5/tests/test_libyaml_recursion_control.py` — 1,966 字节 / 52 行
- `pyyaml-6.0.5/tests/test_merge.py` — 10,002 字节 / 283 行
- `pyyaml-6.0.5/tests/test_type_quirks.py` — 528 字节 / 14 行
- `pyyaml-6.0.5/tests/legacy_tests/data/yaml11.schema` — 10,033 字节 / 264 行
- `pyyaml-6.0.5/tests/legacy_tests/data/invalid-character.loader-error` — 2,209 字节 / 18 行
- `pyyaml-6.0.5/tests/legacy_tests/data/invalid-character.stream-error` — 4,193 字节 / 66 行
- `pyyaml-6.0.5/tests/legacy_tests/data/spec-10-08.data` — 2,118 字节 / 5 行
- `pyyaml-6.0.5/tests/legacy_tests/data/unclosed-bracket.loader-error` — 215 字节 / 6 行
- `pyyaml-6.0.5/tests/legacy_tests/data/aliases.events` — 187 字节 / 8 行
- `pyyaml-6.0.5/tests/legacy_tests/data/documents.events` — 365 字节 / 11 行
- `pyyaml-6.0.5/tests/legacy_tests/data/tags.events` — 382 字节 / 12 行
- `pyyaml-6.0.5/tests/legacy_tests/data/test_mark.marks` — 542 字节 / 38 行
- `pyyaml-6.0.5/tests/legacy_tests/data/construct-python-object.code` — 444 字节 / 25 行
- `pyyaml-6.0.5/tests/legacy_tests/data/construct-python-object.data` — 1,305 字节 / 23 行
- `pyyaml-6.0.5/tests/legacy_tests/data/construct-binary-py3.code` — 1,319 字节 / 7 行
- `pyyaml-6.0.5/tests/legacy_tests/data/construct-binary-py3.data` — 636 字节 / 12 行
- `pyyaml-6.0.5/tests/legacy_tests/data/construct-merge.code` — 421 字节 / 12 行
- `pyyaml-6.0.5/tests/legacy_tests/data/construct-merge.data` — 567 字节 / 38 行
- `pyyaml-6.0.5/tests/legacy_tests/data/construct-timestamp.code` — 350 字节 / 7 行
- `pyyaml-6.0.5/tests/legacy_tests/data/construct-timestamp.data` — 201 字节 / 5 行
- `pyyaml-6.0.5/tests/legacy_tests/data/duplicate-mapping-key.former-loader-error.code` — 52 字节 / 1 行
- `pyyaml-6.0.5/tests/legacy_tests/data/duplicate-mapping-key.former-loader-error.data` — 97 字节 / 6 行
- `pyyaml-6.0.5/tests/legacy_tests/data/duplicate-anchor-1.loader-error` — 33 字节 / 3 行
- `pyyaml-6.0.5/tests/legacy_tests/data/undefined-anchor.loader-error` — 24 字节 / 3 行
- `pyyaml-6.0.5/tests/legacy_tests/data/spec-10-10.data` — 212 字节 / 8 行

<!-- kb-navigation:start -->

- [pyyaml-6.0.5/](pyyaml-6.0.5/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
