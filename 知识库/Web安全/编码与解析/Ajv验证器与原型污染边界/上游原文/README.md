# 上游原文说明：Ajv 8.19.0

本目录是专题 [Ajv 验证器与原型污染边界](../README.md) 的上游原文归档。内容为 GitHub 仓库 `ajv-validator/ajv` 标签 `v8.19.0`（轻量标签直接指向提交 `154b58d690c6596e09ca676e12720ab8234ee3d2`）的 90 个选定文件，按仓库相对路径原样保存在 `ajv-v8.19.0/` 下，逐字节取自固定提交的 Git blob，未改动任何字符。取得日期 2026-12-22。本目录与本说明仅用于静态阅读与哈希核对，未安装、未编译、未启动或执行 Ajv、Node.js、TypeScript、测试套件或任何依赖，未执行任何校验、编译、代码生成或载荷实验，未实测。

## 固定版本与许可

- 上游：<https://github.com/ajv-validator/ajv>，标签 `v8.19.0`。该标签为轻量标签（`git cat-file -t v8.19.0` 返回 `commit`），直接指向提交 `154b58d690c6596e09ca676e12720ab8234ee3d2`。提交作者与提交者均为 `Evgeny Poberezkin <evgeny@poberezkin.com>`，作者日期与提交日期均为 `2026-04-24T08:12:39+01:00`，提交消息为 `8.19.0`，消息正文为空。取得克隆的 `git rev-parse HEAD` 与 `git rev-parse "v8.19.0^{}"` 均返回该提交。

- 根目录许可：MIT。归档随附 `ajv-v8.19.0/LICENSE`（1,090 字节、22 行，包含 `Copyright (c) 2015-2021 Evgeny Poberezkin` 与 MIT 许可正文）；`ajv-v8.19.0/package.json` 声明版本 `8.19.0`、许可 `MIT`，运行依赖为 `fast-deep-equal ^3.1.3`、`fast-uri ^3.0.1`、`json-schema-traverse ^1.0.0`、`require-from-string ^2.0.2`。所选源码、文档、测试与元数据未改动任何字符。

- 归档同时保留 `README.md`（项目说明与用法）、`package.json`（版本、脚本、运行与开发依赖）、`tsconfig.json`、`.gitignore` 与 `.gitmodules`（列出两个未初始化的 submodule：`spec/JSON-Schema-Test-Suite` 与 `spec/json-typedef-spec`）。上游代码、文档与元数据保持原样；本专题补写的机制主文、五篇逐段注释、拆解注释索引、检测映射、本 README 与来源说明另页保存，不改动上游文件。上游 MIT 条款与本库自写 Markdown 的 MIT 约定分别适用，详见[来源说明](../../../../参考资料/来源说明/红队与对抗/Ajv验证器与原型污染边界.md)。

## 选取与排除

- 选取原则：围绕“Ajv 实例初始化与选项默认值 → 严格模式与元 schema 编译 → schema 登记、引用收集与编译 → CodeGen 代码生成与 `new Function` 构造 → 词表与关键字规则表 → `$ref`、动态引用与 JSON Pointer 解析 → `$data` 数据路径 → 属性遍历、属性存在性与数据改写原型链边界 → `unevaluatedProperties` 与 evaluated 元数据 → 格式、正则、RE2 与 ReDoS → 错误对象、数据路径与 verbose/allErrors → standalone 与 CSP → 文档、类型与测试证据”这条主线，选取直接参与这些机制的原始源码、文档、测试与夹具、许可和元数据，共 90 个文件（专题归档规模上限），全部小于 5 MB。

- 已选并归档（90 个）：

  - 根目录与元数据（6 个）：`.gitignore`、`.gitmodules`、`LICENSE`、`README.md`、`package.json`、`tsconfig.json`；

  - 文档（12 个）：`docs/security.md`、`docs/options.md`、`docs/strict-mode.md`、`docs/coercion.md`、`docs/codegen.md`、`docs/standalone.md`、`docs/api.md`、`docs/guide/modifying-data.md`、`docs/guide/combining-schemas.md`、`docs/guide/user-keywords.md`、`docs/guide/formats.md`、`docs/guide/managing-schemas.md`；

  - 核心源码（48 个）：覆盖四个入口（`lib/core.ts`、`lib/ajv.ts`、`lib/2019.ts`、`lib/2020.ts`）、编译与引用解析（`lib/compile/index.ts`、`resolve.ts`、`rules.ts`、`errors.ts`、`util.ts`、`ref_error.ts`）、校验上下文与子 schema 生成（`lib/compile/validate/` 下 6 个文件）、CodeGen 与作用域（`lib/compile/codegen/` 下 3 个文件）、类型声明与 standalone（`lib/types/index.ts`、`lib/standalone/` 下 2 个文件）、词表与关键字实现（`lib/vocabularies/` 下 core、ref、id、applicator、unevaluated、validation、format、dynamic、discriminator、draft2020 共 24 个文件）、运行时辅助与 refs 元 schema（`lib/runtime/` 下 3 个文件、`lib/refs/data.json`、`lib/refs/json-schema-secure.json`），完整路径见下文清单；

  - 测试与夹具（24 个）：`spec/ajv.spec.ts`、`spec/resolve.spec.ts`、`spec/errors.spec.ts`、`spec/coercion.spec.ts`、`spec/codegen.spec.ts`、`spec/options/` 下 12 个选项与严格模式测试、`spec/issues/` 下 5 个边界测试（`743`、`format_prototype_pollution`、`cve_2025_69873_redos_attack`、`1515`、`1625`）、`spec/security.spec.ts` 与 `spec/security/object.json`。

- 未选、仅登记未复制：固定提交对象树共 488 项，其中 486 个 blob、2 个 submodule 链接（`spec/JSON-Schema-Test-Suite` 与 `spec/json-typedef-spec`，不指向本仓库 blob）。本专题归档 90 个 blob，其余 396 个 blob 共 2,890,048 字节未复制，另有 2 个 submodule 未初始化、未复制。

  - 按顶层目录统计未选 blob：根目录点文件与配置文件 9 个 / 17,838 字节；`.github/` 15 个 / 16,677 字节；`benchmark/` 2 个 / 2,979 字节；`docs/` 129 个 / 1,731,090 字节；`lib/` 77 个 / 133,158 字节；`scripts/` 9 个 / 7,336 字节；`spec/` 155 个 / 980,970 字节。

  - 未选文件中体积较大者包括 `spec/json_parse_tests.json`（491,092 字节）、`docs/.vuepress/public/fonts/IstokWeb-Regular.ttf`（312,120 字节）、`docs/.vuepress/public/fonts/Raleway-VariableFont_wght.ttf`（309,720 字节）、`docs/projects/fastify.png`（184,350 字节）等；VuePress 主题、字体、项目图片、JTD 专属实现、其余 refs meta 与词表、其余测试夹具均未复制。

- 特别说明：所有归档文件均通过 `git -C <克隆目录> cat-file blob HEAD:<路径>` 从固定提交对象库直接读取，而不是复制工作区文件，以避免宿主换行设置将 LF 转成 CRLF 造成字节差异；归档后逐文件计算 SHA-256 并与源克隆对象比对一致；90 个文件全部为 LF 换行、无 CR、均以换行结尾。未选文件不复制、不下载、不执行；未归档模块的内部细节与其他夹具内容未核对。

## 分组体量

共 4 个分组、90 个文件、491,473 字节、14,834 行；单文件字节最大为 `ajv-v8.19.0/lib/core.ts`（30,790 字节，892 行），行数最多为 `ajv-v8.19.0/spec/errors.spec.ts`（29,587 字节，1046 行），全部文件均小于 5 MB。

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录与元数据 | 6 | 20,712 | 426 |
| 文档 | 12 | 114,707 | 2,691 |
| 核心源码 | 48 | 202,752 | 6,405 |
| 测试与夹具 | 24 | 153,302 | 5,312 |
| 合计 | 90 | 491,473 | 14,834 |

## 校验文件说明

- 本目录的 `SHA256SUMS.txt` 共 90 行，每行格式为 `<64 位小写十六进制 hash><两个空格>ajv-v8.19.0/<相对路径>`，按路径码点排序；它列出 `ajv-v8.19.0/` 下全部 90 个归档文件的 SHA-256，不包含本 README 与校验文件自身。

- `SHA256SUMS.txt` 自身为 UTF-8 无 BOM、LF 换行，共 9,678 字节，其 SHA-256 为 `b29fe8ba96e033a473a8a4ba1e14e26dceac74dc3c864957d306879095dbfe23`（校验清单自身时请单独复算，不要把该值写入清单本身）；首行为 `ajv-v8.19.0/.gitignore`，末行为 `ajv-v8.19.0/tsconfig.json`。

- 复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（清单路径相对 `上游原文/` 解析），或用 Python 读取每一行并对其余列路径计算 `hashlib.sha256` 比对；应得到 90 个文件全部一致、无缺失与多余。本专题生成后已逐项复算，90 项全部一致（清单自身哈希另见上）。本复验只涉及文本比对与哈希计算，不需要也不应安装或运行 Ajv、Node.js 或任何依赖。

- 本专题共有 11 个自写 Markdown 文件，另有该清单文件；构建与自检脚本位于仓库外工作目录（`sub_ajv/` 与工作区 `ajv_` 前缀临时脚本），不在知识库正文中建立链接。

## 完整文件清单

以下按分组列出全部归档文件，路径相对 `上游原文/`（即 `ajv-v8.19.0/<路径>`），字节与行数按归档文件实际内容统计（行数按 Python `splitlines()` 切分计数）：

### 根目录与元数据（6 个）

- `ajv-v8.19.0/.gitignore` — 822 字节 / 51 行
- `ajv-v8.19.0/.gitmodules` — 271 字节 / 6 行
- `ajv-v8.19.0/LICENSE` — 1,090 字节 / 22 行
- `ajv-v8.19.0/README.md` — 13,781 字节 / 207 行
- `ajv-v8.19.0/package.json` — 4,481 字节 / 127 行
- `ajv-v8.19.0/tsconfig.json` — 267 字节 / 13 行

### 文档（12 个）

- `ajv-v8.19.0/docs/security.md` — 7,089 字节 / 109 行
- `ajv-v8.19.0/docs/options.md` — 18,236 字节 / 399 行
- `ajv-v8.19.0/docs/strict-mode.md` — 11,516 字节 / 310 行
- `ajv-v8.19.0/docs/coercion.md` — 5,529 字节 / 106 行
- `ajv-v8.19.0/docs/codegen.md` — 5,355 字节 / 92 行
- `ajv-v8.19.0/docs/standalone.md` — 9,738 字节 / 255 行
- `ajv-v8.19.0/docs/api.md` — 22,328 字节 / 493 行
- `ajv-v8.19.0/docs/guide/modifying-data.md` — 9,695 字节 / 271 行
- `ajv-v8.19.0/docs/guide/combining-schemas.md` — 8,859 字节 / 234 行
- `ajv-v8.19.0/docs/guide/user-keywords.md` — 2,797 字节 / 59 行
- `ajv-v8.19.0/docs/guide/formats.md` — 4,447 字节 / 105 行
- `ajv-v8.19.0/docs/guide/managing-schemas.md` — 9,118 字节 / 258 行

### 核心源码（48 个）

- `ajv-v8.19.0/lib/core.ts` — 30,790 字节 / 892 行
- `ajv-v8.19.0/lib/ajv.ts` — 2,229 字节 / 70 行
- `ajv-v8.19.0/lib/2019.ts` — 2,502 字节 / 81 行
- `ajv-v8.19.0/lib/2020.ts` — 2,217 字节 / 75 行
- `ajv-v8.19.0/lib/compile/index.ts` — 12,299 字节 / 324 行
- `ajv-v8.19.0/lib/compile/resolve.ts` — 4,674 字节 / 149 行
- `ajv-v8.19.0/lib/compile/rules.ts` — 1,456 字节 / 50 行
- `ajv-v8.19.0/lib/compile/errors.ts` — 5,269 字节 / 184 行
- `ajv-v8.19.0/lib/compile/util.ts` — 6,639 字节 / 213 行
- `ajv-v8.19.0/lib/compile/ref_error.ts` — 513 字节 / 13 行
- `ajv-v8.19.0/lib/compile/validate/index.ts` — 19,445 字节 / 582 行
- `ajv-v8.19.0/lib/compile/validate/dataType.ts` — 7,094 字节 / 230 行
- `ajv-v8.19.0/lib/compile/validate/defaults.ts` — 1,215 字节 / 32 行
- `ajv-v8.19.0/lib/compile/validate/subschema.ts` — 4,366 字节 / 135 行
- `ajv-v8.19.0/lib/compile/validate/keyword.ts` — 5,337 字节 / 171 行
- `ajv-v8.19.0/lib/compile/validate/applicability.ts` — 739 字节 / 22 行
- `ajv-v8.19.0/lib/compile/codegen/code.ts` — 4,474 字节 / 169 行
- `ajv-v8.19.0/lib/compile/codegen/index.ts` — 23,051 字节 / 852 行
- `ajv-v8.19.0/lib/compile/codegen/scope.ts` — 5,981 字节 / 215 行
- `ajv-v8.19.0/lib/types/index.ts` — 7,289 字节 / 244 行
- `ajv-v8.19.0/lib/standalone/index.ts` — 4,151 字节 / 100 行
- `ajv-v8.19.0/lib/standalone/instance.ts` — 1,272 字节 / 36 行
- `ajv-v8.19.0/lib/vocabularies/code.ts` — 5,247 字节 / 168 行
- `ajv-v8.19.0/lib/vocabularies/core/index.ts` — 274 字节 / 16 行
- `ajv-v8.19.0/lib/vocabularies/core/ref.ts` — 4,384 字节 / 129 行
- `ajv-v8.19.0/lib/vocabularies/core/id.ts` — 224 字节 / 10 行
- `ajv-v8.19.0/lib/vocabularies/applicator/properties.ts` — 1,845 字节 / 57 行
- `ajv-v8.19.0/lib/vocabularies/applicator/patternProperties.ts` — 2,870 字节 / 91 行
- `ajv-v8.19.0/lib/vocabularies/applicator/additionalProperties.ts` — 3,782 字节 / 118 行
- `ajv-v8.19.0/lib/vocabularies/applicator/dependencies.ts` — 3,391 字节 / 112 行
- `ajv-v8.19.0/lib/vocabularies/unevaluated/unevaluatedProperties.ts` — 2,440 字节 / 85 行
- `ajv-v8.19.0/lib/vocabularies/validation/index.ts` — 1,271 字节 / 49 行
- `ajv-v8.19.0/lib/vocabularies/validation/required.ts` — 2,961 字节 / 98 行
- `ajv-v8.19.0/lib/vocabularies/validation/pattern.ts` — 1,299 字节 / 39 行
- `ajv-v8.19.0/lib/vocabularies/validation/uniqueItems.ts` — 2,690 字节 / 79 行
- `ajv-v8.19.0/lib/vocabularies/validation/limitProperties.ts` — 851 字节 / 26 行
- `ajv-v8.19.0/lib/vocabularies/format/format.ts` — 3,987 字节 / 120 行
- `ajv-v8.19.0/lib/vocabularies/dynamic/dynamicRef.ts` — 1,797 字节 / 51 行
- `ajv-v8.19.0/lib/vocabularies/dynamic/dynamicAnchor.ts` — 1,122 字节 / 31 行
- `ajv-v8.19.0/lib/vocabularies/dynamic/recursiveRef.ts` — 253 字节 / 10 行
- `ajv-v8.19.0/lib/vocabularies/dynamic/recursiveAnchor.ts` — 401 字节 / 14 行
- `ajv-v8.19.0/lib/vocabularies/discriminator/index.ts` — 4,304 字节 / 113 行
- `ajv-v8.19.0/lib/vocabularies/draft2020.ts` — 698 字节 / 23 行
- `ajv-v8.19.0/lib/runtime/equal.ts` — 236 字节 / 7 行
- `ajv-v8.19.0/lib/runtime/re2.ts` — 157 字节 / 6 行
- `ajv-v8.19.0/lib/runtime/validation_error.ts` — 336 字节 / 13 行
- `ajv-v8.19.0/lib/refs/data.json` — 409 字节 / 13 行
- `ajv-v8.19.0/lib/refs/json-schema-secure.json` — 2,521 字节 / 88 行

### 测试与夹具（24 个）

- `ajv-v8.19.0/spec/ajv.spec.ts` — 18,892 字节 / 595 行
- `ajv-v8.19.0/spec/resolve.spec.ts` — 15,006 字节 / 458 行
- `ajv-v8.19.0/spec/errors.spec.ts` — 29,587 字节 / 1,046 行
- `ajv-v8.19.0/spec/coercion.spec.ts` — 13,678 字节 / 487 行
- `ajv-v8.19.0/spec/codegen.spec.ts` — 15,507 字节 / 503 行
- `ajv-v8.19.0/spec/options/strict.spec.ts` — 11,610 字节 / 440 行
- `ajv-v8.19.0/spec/options/strictDefaults.spec.ts` — 5,157 字节 / 191 行
- `ajv-v8.19.0/spec/options/strictKeywords.spec.ts` — 2,184 字节 / 83 行
- `ajv-v8.19.0/spec/options/strictNumbers.spec.ts` — 1,817 字节 / 52 行
- `ajv-v8.19.0/spec/options/removeAdditional.spec.ts` — 3,516 字节 / 134 行
- `ajv-v8.19.0/spec/options/useDefaults.spec.ts` — 5,429 字节 / 226 行
- `ajv-v8.19.0/spec/options/ownProperties.spec.ts` — 4,690 字节 / 186 行
- `ajv-v8.19.0/spec/options/options_reporting.spec.ts` — 3,823 字节 / 155 行
- `ajv-v8.19.0/spec/options/options_code.spec.ts` — 3,714 字节 / 123 行
- `ajv-v8.19.0/spec/options/unknownFormats.spec.ts` — 3,720 字节 / 111 行
- `ajv-v8.19.0/spec/options/schemaId.spec.ts` — 1,227 字节 / 41 行
- `ajv-v8.19.0/spec/options/options_add_schemas.spec.ts` — 3,786 字节 / 120 行
- `ajv-v8.19.0/spec/issues/743_removeAdditional_to_remove_proto.spec.ts` — 1,072 字节 / 41 行
- `ajv-v8.19.0/spec/issues/format_prototype_pollution.spec.ts` — 1,121 字节 / 40 行
- `ajv-v8.19.0/spec/issues/cve_2025_69873_redos_attack.spec.ts` — 5,084 字节 / 176 行
- `ajv-v8.19.0/spec/issues/1515_evaluated_properties_nested_anyof.spec.ts` — 589 字节 / 28 行
- `ajv-v8.19.0/spec/issues/1625_evaluated_truthy_pattern_properties.spec.ts` — 537 字节 / 20 行
- `ajv-v8.19.0/spec/security.spec.ts` — 784 字节 / 25 行
- `ajv-v8.19.0/spec/security/object.json` — 772 字节 / 31 行

<!-- kb-navigation:start -->

- [ajv-v8.19.0/](ajv-v8.19.0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
