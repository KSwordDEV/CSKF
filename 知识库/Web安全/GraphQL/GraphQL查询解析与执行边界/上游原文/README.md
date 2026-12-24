# 上游原文说明：GraphQL.js 17.1.0

本目录保存专题 [GraphQL 查询解析与执行边界](../README.md) 所选定的 90 个 GraphQL.js 上游文件，逐文件字节与源仓库固定提交对象一致。全部记录来自固定提交的静态阅读与本地文件哈希、行数、换行检查；未安装、未执行、未实测 GraphQL.js、Node.js、npm、测试或任何查询工具，也未启动服务或探测目标。

## 固定版本与许可

| 项目 | 值 |
| --- | --- |
| 上游仓库 | <https://github.com/graphql/graphql-js> |
| 发布标签 | `v17.1.0`（annotated tag 对象 `f5caf6659d6a0ef3f53f70742859721b76f4d782`） |
| 解引用提交 | `a58e1fb9c38e3483ee7ac9380e11cd1715ebe5e6`（提交对象类型 `commit`） |
| 提交者与作者 | Yaacov Rydzinski `<yaacovCR@gmail.com>` |
| 作者日期 | 2026-11-04T20:50:00+02:00 |
| 提交日期 | 2026-11-04T22:12:18+02:00 |
| 提交消息 | `chore(release): v17.1.0` |
| 取得日期 | 2026-12-22 |
| 许可 | MIT License；根目录 `LICENSE` 共 1,072 字节、21 行，正文含 `Copyright (c) GraphQL Contributors` |
| 包元数据 | `package.json` 声明 `name` 为 `graphql`、`version` 为 `17.1.0`、`license` 为 `MIT`、`private` 为 `true`、`type` 为 `module`；`engines.node` 为 `^22.0.0 \|\| ^24.0.0 \|\| >=26.0.0` |

说明：`v17.1.0` 是 annotated tag，`git ls-remote` 同时返回标签对象 `f5caf6659d6a0ef3f53f70742859721b76f4d782` 与解引用提交 `a58e1fb9c38e3483ee7ac9380e11cd1715ebe5e6`；克隆后 `git rev-parse HEAD` 与 `git rev-parse "v17.1.0^{}"` 均指向后者，`git cat-file -t v17.1.0` 为 `tag`。归档文件按仓库相对路径原样保存在 `graphql-js-v17.1.0/` 下，未改动任何字符；逐文件哈希与清单见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 选取与排除

- 选取原则：围绕“查询文本 → 词法与语法树 → 验证规则 → 变量与输入强制 → 执行与错误传播 → 内省与 Schema 工具 → 生产边界文档与回归测试”的主链路，选取实现该链路所必需的源码、模块说明、生产文档、测试、许可与包元数据。测试只取与词法、解析、打印、验证错误上限、内省限制、非空传播、变量强制、列表与指令直接相关的 10 个文件。
- 完整树上限：固定提交的树共有 628 个路径（`git ls-tree -r --name-only a58e1fb...`），本目录选取 90 个，未选 538 个。归档文件全部小于 5 MB，共 1,162,739 字节、38,158 行；单文件最大为 `src/type/definition.ts`（168,072 字节、5,407 行），其后为 `src/language/parser.ts`（57,370 字节、2,080 行）、`src/execution/__tests__/variables-test.ts`（57,024 字节、1,969 行）、`src/validation/rules/OverlappingFieldsCanBeMergedRule.ts`（49,743 字节、1,567 行）与 `src/language/ast.ts`（47,958 字节、1,219 行）。
- 未选的 538 个路径按顶层与目录分布如下：
  - `src/` 之外共 236 个：`.github/` 10 个、`.husky/` 1 个、根目录点文件/配置/锁文件 9 个（`.gitignore`、`.lintstagedrc.json`、`.node-version`、`.npmrc`、`.prettierignore`、`.prettierrc`、`cspell.yml`、`eslint.config.mjs`、`package-lock.json`）、`benchmark/` 23 个、`integrationTests/` 89 个、`resources/` 37 个、`website/` 未选 67 个。
  - `src/` 之内共 302 个：`src/` 根未选 6 个（`devMode.ts`、`diagnostics.ts`、`graphql.ts`、`harness.ts`、`index.ts`、`version.ts`）、`src/__tests__/` 9 个、`src/__testUtils__/` 31 个、`src/error/` 4 个、`src/execution/` 53 个（4 个执行测试选入后）、`src/jsutils/` 51 个、`src/language/` 20 个、`src/type/` 12 个、`src/utilities/` 45 个、`src/validation/` 71 个。
- 排除理由：CI/编辑器/锁文件/基准/集成测试/资源夹具与网站其余页面不属于本专题机制主线；`src/jsutils` 与 `graphql.ts` 顶层入口等未选源码仅在主文按需要引用其行为边界时以静态结论描述，未纳入逐行注释或本清单。仅登记未复制全文的第三方工具、检测规则语言与运行时见[来源说明](../../../../参考资料/来源说明/红队与对抗/GraphQL查询解析与执行边界.md)。

## 分组体量

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录与元数据 | 4 | 13,906 | 344 |
| 模块 README | 7 | 2,276 | 75 |
| 网站边界文档 | 9 | 74,626 | 2,273 |
| 错误处理源码 | 4 | 15,778 | 463 |
| 语言源码 | 14 | 190,355 | 6,303 |
| 类型源码 | 6 | 285,185 | 9,128 |
| 执行源码 | 8 | 126,050 | 4,049 |
| 工具源码 | 9 | 90,849 | 2,916 |
| 验证核心与规则 | 19 | 146,752 | 4,629 |
| 测试 | 10 | 216,962 | 7,978 |
| **合计** | **90** | **1,162,739** | **38,158** |

说明：上表行数为按 LF 统计的 1-based 逻辑行数；归档文件全部为 LF 换行、无 CR、以 LF 结尾。分组统计由自检脚本对 90 个文件逐一复算。

## 校验文件说明

- [SHA256SUMS.txt](SHA256SUMS.txt) 列出 90 个归档文件的 SHA-256，路径相对 `上游原文/`（形如 `graphql-js-v17.1.0/LICENSE`）；每行为 64 位小写十六进制哈希、两个空格、相对路径，按路径字典序排序；UTF-8 无 BOM、LF 换行、末尾有换行；不包含本 README 与校验文件自身。
- `SHA256SUMS.txt` 共 90 行、10,731 字节，其自身 SHA-256 为 `42adc44203105bbb38416023eed68e70cf4ace1187d443c97b4cec25088f5025`；首行为 `35a11da7e877009ddc57405844209908cfc567adda0ec1daf410368c9f5b0d01  graphql-js-v17.1.0/LICENSE`，末行为 `3afcd926ee51e01a2a73aa56c37af281983871360be4fc0a98756b858a0072e6  graphql-js-v17.1.0/website/pages/docs/operation-complexity-controls.mdx`。
- 生成方式：在仓库外会话工作目录的 `sub_graphql/` 浅克隆中，对 90 个路径逐一执行 `git -C sub_graphql cat-file blob a58e1fb9c38e3483ee7ac9380e11cd1715ebe5e6:<路径>`，以二进制读取 stdout 并写出原始字节，不经工作区副本或文本转码；随后用 .NET SHA-256 对写出的文件重新计算，并与源对象库哈希逐一比对。该项验证在仓库外以 PowerShell 完成，未执行 Node.js、npm 或任何 GraphQL.js 测试。
- 复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（按当前目录解析相对路径），或在 PowerShell 中读取每行前 64 位哈希并调用 `Get-FileHash -Algorithm SHA256` 对比；也可运行专题归档时使用的仓库外临时自检脚本重新复算。当前记录的 90 项复算结果全部一致，0 个不匹配；90 个文件均无 CR、均以 LF 结尾、均小于 5 MB。
- 引用入口：[专题 README](../README.md)、[机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md)、[拆解注释索引](../拆解注释/README.md) 与[来源说明](../../../../参考资料/来源说明/红队与对抗/GraphQL查询解析与执行边界.md)。

## 完整文件清单

以下每行给出相对 `上游原文/` 的路径（省略 `graphql-js-v17.1.0/` 前缀）、归档字节数与按 LF 统计的行数。完整 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

### 根目录与元数据（4 个）

| 文件 | 字节 | 行数 |
| --- | ---: | ---: |
| `LICENSE` | 1,072 | 21 |
| `package.json` | 3,676 | 79 |
| `README.md` | 7,638 | 197 |
| `tsconfig.json` | 1,520 | 47 |

### 模块 README（7 个）

| 文件 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/error/README.md` | 217 | 9 |
| `src/execution/README.md` | 253 | 9 |
| `src/language/README.md` | 238 | 9 |
| `src/README.md` | 843 | 22 |
| `src/type/README.md` | 213 | 8 |
| `src/utilities/README.md` | 264 | 9 |
| `src/validation/README.md` | 248 | 9 |

### 网站边界文档（9 个）

| 文件 | 字节 | 行数 |
| --- | ---: | ---: |
| `website/pages/docs/authorization-strategies.mdx` | 6,172 | 187 |
| `website/pages/docs/caching-strategies.mdx` | 10,119 | 299 |
| `website/pages/docs/cursor-based-pagination.mdx` | 9,878 | 326 |
| `website/pages/docs/defer-stream.mdx` | 5,713 | 208 |
| `website/pages/docs/going-to-production.mdx` | 14,865 | 396 |
| `website/pages/docs/graphql-errors.mdx` | 6,987 | 206 |
| `website/pages/docs/n1-dataloader.mdx` | 5,103 | 151 |
| `website/pages/docs/nullability.mdx` | 7,282 | 231 |
| `website/pages/docs/operation-complexity-controls.mdx` | 8,507 | 269 |

### 错误处理源码（4 个）

| 文件 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/error/ensureGraphQLError.ts` | 445 | 17 |
| `src/error/GraphQLError.ts` | 12,215 | 354 |
| `src/error/locatedError.ts` | 2,027 | 58 |
| `src/error/syntaxError.ts` | 1,091 | 34 |

### 语言源码（14 个）

| 文件 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/language/ast.ts` | 47,958 | 1,219 |
| `src/language/blockString.ts` | 4,549 | 167 |
| `src/language/characterClasses.ts` | 1,249 | 64 |
| `src/language/kinds.ts` | 316 | 10 |
| `src/language/lexer.ts` | 26,698 | 976 |
| `src/language/location.ts` | 2,536 | 82 |
| `src/language/parser.ts` | 57,370 | 2,080 |
| `src/language/predicates.ts` | 10,064 | 340 |
| `src/language/printer.ts` | 14,774 | 568 |
| `src/language/printLocation.ts` | 3,722 | 111 |
| `src/language/printString.ts` | 2,310 | 41 |
| `src/language/source.ts` | 2,602 | 89 |
| `src/language/tokenKind.ts` | 963 | 38 |
| `src/language/visitor.ts` | 15,244 | 518 |

### 类型源码（6 个）

| 文件 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/type/definition.ts` | 168,072 | 5,407 |
| `src/type/directives.ts` | 17,053 | 522 |
| `src/type/introspection.ts` | 20,979 | 611 |
| `src/type/scalars.ts` | 14,864 | 476 |
| `src/type/schema.ts` | 29,416 | 977 |
| `src/type/validate.ts` | 34,801 | 1,135 |

### 执行源码（8 个）

| 文件 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/execution/buildResolveInfo.ts` | 1,587 | 58 |
| `src/execution/collectFields.ts` | 12,554 | 469 |
| `src/execution/createSharedExecutionContext.ts` | 1,125 | 38 |
| `src/execution/execute.ts` | 39,717 | 1,195 |
| `src/execution/ExecutionArgs.ts` | 5,063 | 123 |
| `src/execution/Executor.ts` | 43,172 | 1,473 |
| `src/execution/getVariableSignature.ts` | 1,599 | 54 |
| `src/execution/values.ts` | 21,233 | 639 |

### 工具源码（9 个）

| 文件 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/utilities/astFromValue.ts` | 6,116 | 194 |
| `src/utilities/buildClientSchema.ts` | 14,451 | 433 |
| `src/utilities/coerceInputValue.ts` | 14,193 | 449 |
| `src/utilities/getIntrospectionQuery.ts` | 17,016 | 490 |
| `src/utilities/getOperationAST.ts` | 1,602 | 48 |
| `src/utilities/introspectionFromSchema.ts` | 3,265 | 105 |
| `src/utilities/printSchema.ts` | 11,459 | 417 |
| `src/utilities/stripIgnoredCharacters.ts` | 3,219 | 109 |
| `src/utilities/validateInputValue.ts` | 19,528 | 671 |

### 验证核心与规则（19 个）

| 文件 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/validation/rules/custom/NoSchemaIntrospectionCustomRule.ts` | 2,098 | 68 |
| `src/validation/rules/FieldsOnCorrectTypeRule.ts` | 5,386 | 182 |
| `src/validation/rules/KnownDirectivesRule.ts` | 5,978 | 180 |
| `src/validation/rules/KnownFragmentNamesRule.ts` | 1,663 | 58 |
| `src/validation/rules/MaxIntrospectionDepthRule.ts` | 4,739 | 149 |
| `src/validation/rules/NoFragmentCyclesRule.ts` | 3,625 | 117 |
| `src/validation/rules/NoUndefinedVariablesRule.ts` | 2,199 | 72 |
| `src/validation/rules/NoUnusedFragmentsRule.ts` | 2,388 | 83 |
| `src/validation/rules/NoUnusedVariablesRule.ts` | 2,988 | 91 |
| `src/validation/rules/OverlappingFieldsCanBeMergedRule.ts` | 49,743 | 1,567 |
| `src/validation/rules/ProvidedRequiredArgumentsRule.ts` | 6,349 | 201 |
| `src/validation/rules/ScalarLeafsRule.ts` | 2,727 | 87 |
| `src/validation/rules/UniqueDirectivesPerLocationRule.ts` | 4,347 | 136 |
| `src/validation/rules/ValuesOfCorrectTypeRule.ts` | 3,157 | 102 |
| `src/validation/rules/VariablesAreInputTypesRule.ts` | 2,156 | 76 |
| `src/validation/rules/VariablesInAllowedPositionRule.ts` | 5,232 | 162 |
| `src/validation/specifiedRules.ts` | 7,141 | 151 |
| `src/validation/validate.ts` | 7,672 | 239 |
| `src/validation/ValidationContext.ts` | 27,164 | 908 |

### 测试（10 个）

| 文件 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/execution/__tests__/directives-test.ts` | 6,546 | 312 |
| `src/execution/__tests__/lists-test.ts` | 21,339 | 735 |
| `src/execution/__tests__/nonnull-test.ts` | 24,266 | 900 |
| `src/execution/__tests__/variables-test.ts` | 57,024 | 1,969 |
| `src/language/__tests__/lexer-test.ts` | 32,358 | 1,208 |
| `src/language/__tests__/parser-test.ts` | 40,316 | 1,399 |
| `src/language/__tests__/printer-test.ts` | 12,055 | 408 |
| `src/validation/__tests__/MaxIntrospectionDepthRule-test.ts` | 15,395 | 738 |
| `src/validation/__tests__/NoSchemaIntrospectionCustomRule-test.ts` | 3,379 | 140 |
| `src/validation/__tests__/validation-test.ts` | 4,284 | 169 |

<!-- kb-navigation:start -->

- [graphql-js-v17.1.0/](graphql-js-v17.1.0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
