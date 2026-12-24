# Ajv 验证器与原型污染边界

本专题以开源 JSON Schema 验证器 Ajv 仓库（标签 `v8.19.0`，轻量标签直接指向提交 `154b58d690c6596e09ca676e12720ab8234ee3d2`，提交日期 2026-04-24，提交作者与提交者 Evgeny Poberezkin，提交消息 `8.19.0`）为样本，拆解从实例初始化、选项与严格模式、schema 登记与引用解析、CodeGen 生成 JavaScript 函数、`new Function` 构造、运行期逐关键字校验、数据改写与错误对象输出，到 standalone 生成与模块装载的完整机制链路。重点不在“如何安装 Ajv 或写一个 JSON Schema”，而在“不可信数据与不可信 schema 进入 Ajv 后，哪些边界由严格模式、词表注册表、引用解析、数据路径构造、属性访问、自有属性判断、数据改写与可配置的正则引擎提供，哪些普通对象映射与默认 `for...in` 行为会把 `__proto__`、`constructor`、`prototype`、`toString` 等继承属性名带入语义，进而触及 JavaScript 原型链、生成代码、日志输出或资源消耗边界”。核心机制包括 `requiredOptions` 默认值与元 schema 编译时的选项剔除、`compileSchema` 与 `code.process`/`code.source`/`new Function`、CodeGen 的 `Name`/`str`/`safeStringify`/`getProperty`/`forIn`/`optimize`、`ValueScope`、`addKeyword`/`addRule` 与普通对象规则表、`getSchemaRefs`/`getJsonPointer`/动态引用、`$data` 的 `getData` 路径、`propertyInData`/`noPropertyInData`/`allSchemaProperties`/`splitDependencies`、`removeAdditional`/`useDefaults`/`coerceTypes` 原地改写、`unevaluatedProperties` 与动态 `props`、`format` 的 null 原型映射、`$data` `pattern` 的运行期 `new RegExp` 与 RE2 替换、错误对象字段与 `verbose`/`allErrors`/`messages`、`errorsText` 与 `ValidationError`、standalone 文本与 `require-from-string`、以及 `json-schema-secure.json` 的静态建议范围。

内容全部来自公开仓库固定提交的源码、文档、类型声明与测试文本的静态阅读和文本分析。没有安装、编译、启动或执行 Ajv、Node.js、npm 依赖、TypeScript、测试套件、构建工具或任何载荷；没有运行任何 schema 编译、校验、代码生成、数据改写、standalone 装载、ReDoS 或隔离实验；没有启动任何服务、脚本或探测环境。核对的是上游文件字节、行号与 SHA-256，不是运行结果；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（17 章）：固定版本/归档范围/静态方法、总体架构与主链路、选项默认值与严格模式、Schema 编译与 Function 构造/standalone、CodeGen 安全插值与优化/作用域、词表/关键字注册与规则表边界、`$ref`/动态引用/递归、`$data` 与数据路径/属性访问、数据改写与属性遍历原型链边界、`unevaluatedProperties`/evaluated 元数据、格式/正则/`json-schema-secure`、错误对象/路径/输出文本、文档与测试文本证据、静态边界清单、观测点与检测映射衔接、安全使用边界与结论、已知缺口 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、复验方法与 `SHA256SUMS.txt` 自身 SHA-256 |
| [拆解注释/01-选项与严格模式注释.md](拆解注释/01-选项与严格模式注释.md) | 选项默认值总表、`strict` 总开关、`strictSchema`/`strictNumbers`/`strictTypes`/`strictTuples`/`strictRequired` 文档与测试、`requiredOptions`、构造函数临时关闭 `validateFormats`、`getMetaSchemaOptions`、`checkStrictMode`、根默认值与组合规则默认值检查（20 处节选） |
| [拆解注释/02-编译与代码生成注释.md](拆解注释/02-编译与代码生成注释.md) | `compileSchema` 的 `sourceCode`/`code.process`/`new Function`、编译异常记录生成码、`Name`/`str`/`safeStringify`、`forIn` 两种遍历、`optimize`、`ValueScope`、`validateFunction` 参数形态与 `sourceURL`、standalone 生成与 `require-from-string`、`code.process` 与非法生成代码测试（23 处节选） |
| [拆解注释/03-词表与引用解析注释.md](拆解注释/03-词表与引用解析注释.md) | Ajv 默认/2019/2020 入口词表组装、规则表结构、`inlineRefs` 与引用收集、`$ref` 解析/编译中递归、`getJsonPointer` 直接属性读取、`$id` 与旧 `id`、动态引用与 anchor、`MissingRefError`、组合 schema 与测试断言（24 处节选） |
| [拆解注释/04-属性访问与原型链边界注释.md](拆解注释/04-属性访问与原型链边界注释.md) | `getProperty`、`propertyInData`/`noPropertyInData`、`toHash` 与 `for-in`、`$data` 路径、数据写回、properties/patternProperties/additionalProperties、dependencies、required、unevaluatedProperties、format、schemas/refs/formats/RULES 映射、discriminator、uniqueItems、`ownProperties` 与 `__proto__` 回归测试（28 处节选） |
| [拆解注释/05-校验错误与数据路径注释.md](拆解注释/05-校验错误与数据路径注释.md) | 错误对象生成与回填、`allErrors`/`verbose`/`messages`、顶层返回与 `ValidationError`、`$data` 路径解析与失败条件、自定义关键字 `modifying` 与元 schema、`MissingRefError`、`errorsText`、`ErrorObject` 类型、API 文档与测试断言、`coercion` 原地写回、`$data` `pattern` 的 ReDoS 与未知格式边界（23 处节选） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、核心日志/结果/文件/网络证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `8.19.0`、提交与 MIT 许可、选取与排除范围、4 个分组体量、90 个归档文件的完整清单（路径/字节/行数）、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `ajv-v8.19.0/lib/core.ts`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/Ajv验证器与原型污染边界.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～2 章，建立共同前提：上游固定为 `v8.19.0`（`git cat-file -t v8.19.0` 返回 `commit`，轻量标签直接指向提交 `154b58d690c6596e09ca676e12720ab8234ee3d2`，提交作者与提交者均为 Evgeny Poberezkin，作者/提交日期为 `2026-04-24T08:12:39+01:00`，提交消息 `8.19.0`，正文为空，取得日期 2026-12-22）；根目录 `LICENSE` 为 MIT（1,090 字节、22 行，含 `Copyright (c) 2015-2021 Evgeny Poberezkin` 与 MIT 正文）；`package.json` 声明版本 `8.19.0`、许可 `MIT`，运行依赖 `fast-deep-equal ^3.1.3`、`fast-uri ^3.0.1`、`json-schema-traverse ^1.0.0`、`require-from-string ^2.0.2`；固定提交对象树共 488 项，其中 486 个 blob、2 个 submodule（`spec/JSON-Schema-Test-Suite` 与 `spec/json-typedef-spec`），专题归档 90 个文件、仅登记未复制 396 个 blob；归档 90 个文件共 491,473 字节、14,834 行，单文件字节最大 `lib/core.ts`（30,790 字节、892 行），行数最多 `spec/errors.spec.ts`（29,587 字节、1,046 行）；`docs/security.md` 第 13～25 行把 schema 视为与应用代码同等可信，并指出不可信 schema 可能导致编译栈溢出、编译缓慢或校验缓慢。总体链路为“实例初始化与词表/关键字注册 → schema 登记与引用收集 → 编译、CodeGen 与 `new Function` → 运行期关键字校验与数据改写 → 错误对象输出或 standalone 生成”。
2. 读第 3 章与 [01 注释](拆解注释/01-选项与严格模式注释.md)：`requiredOptions` 中 `strictSchema` 与 `strictNumbers` 默认 true，`strictTypes` 与 `strictTuples` 默认 `"log"`，`strictRequired` 默认 false，`strict` 可统一覆盖；`strict:false` 关闭全部严格限制，`"log"` 只写警告，`true` 抛错；`MAX_EXPRESSION` 在 `lib/core.ts` 第 239 行为 200，`loopRequired`/`loopEnum` 默认取该值；构造函数先暂存并临时把 `validateFormats` 置为 false，完成内部初始化后再恢复；`getMetaSchemaOptions` 从元 schema 编译选项中剔除 `removeAdditional`、`useDefaults`、`coerceTypes`，避免改写元数据对象；根 schema 的 `default` 与组合关键字内的 `default` 受 `checkNoDefault`/`checkStrictMode` 检查，测试文本展示对应抛错或警告。严格模式改善 schema 质量与静默忽略，但不构成不可信 schema 的执行隔离。
3. 读第 4～5 章与 [02 注释](拆解注释/02-编译与代码生成注释.md)：`compileSchema` 在 `gen.optimize` 后把 `gen.toString()` 与 `gen.scopeRefs` 拼成 `sourceCode`，可经 `code.process` 改写后交给 `new Function(self, scope, sourceCode)` 得到校验函数，并挂载 `errors`/`schema`/`schemaEnv`/`source`/`evaluated`；编译失败时 `logger.error` 可能记录完整生成源码，`funcSourceUrl` 会把 `$id` 写入 `sourceURL` 注释；`CodeGen` 的 `Name` 校验标识符、`safeStringify` 在 `JSON.stringify` 基础上转义 U+2028/U+2029、`getProperty` 对合法标识符键生成点号访问；`forIn` 默认生成 `for...in`，`ownProperties:true` 才生成 `Object.keys` 循环；`optimize` 依赖无副作用假设；standalone 在 `code.source` 开启时生成独立模块文本，`AjvPack.getStandalone` 通过 `require-from-string` 装载；浏览器 CSP 下 `new Function` 需要 `'unsafe-eval'`，standalone 把动态求值风险转移到构建产物与模块加载边界。
4. 读第 6～7 章与 [03 注释](拆解注释/03-词表与引用解析注释.md)：词表把关键字编译为 `Rule`，`addRule`/`addBeforeRule` 维护 `RULES.keywords` 与 `RULES.all`；`checkKeyword` 直接查询普通对象 `RULES.keywords[kwd]`，`constructor`/`__proto__`/`toString` 等继承名在字符正则检查之前就可能被判为已定义；`checkUnknownRules` 用 `for...in` 与普通对象查规则表；`$ref` 解析经 `resolveRef`/`resolve`/`resolveSchema`/`getJsonPointer`，`getJsonPointer` 直接读取 `schema[unescapeFragment(part)]` 而无 `hasOwnProperty` 守卫；`inlineRefs` 决定内联或递归编译，编译中递归靠 `_compilations` 集合与 `sameSchemaEnv` 识别；动态 `dynamicAnchors` 默认为普通对象 `{}`；`MissingRefError` 区分 `missingRef` 与 `missingSchema`；旧 `id` 关键字直接抛 `NOT SUPPORTED`。
5. 读第 8～11 章与 [04 注释](拆解注释/04-属性访问与原型链边界注释.md)：`$data` 的 `getData` 按段用 `getProperty` 拼接属性读取，不检查自有属性或中间值类型；`format` 映射由 `Object.create(null)` 创建，`$data` 格式名取 `hasOwnProperty`/`constructor`/`toString` 等会得到 `undefined` 并校验失败，但未知格式在 `strictSchema:false` 时被忽略；`$data` 的 `pattern` 在运行期构造 `new RegExp`，无超时保护，RE2 需经 `code.regExp` 注入；`propertyInData`/`noPropertyInData` 默认只比较 `undefined`，`ownProperties:true` 才追加 `hasOwnProperty`；`allSchemaProperties` 只过滤 `__proto__`，`splitDependencies` 跳过 `__proto__`，`formats` 使用 null 原型，但 `toHash`、`evaluatedPropsToName`、动态 `props`、`discriminator` 的 `oneOfMapping`、`uniqueItems` 的 `indices = {}`、`schemas`/`refs`/`RULES.keywords` 仍是普通对象；`removeAdditional` 生成 `delete data[key]`，`useDefaults` 生成字面量赋值，`coerceTypes` 的 `assignParentData` 生成 `parentData[parentDataProperty] = expr`；`unevaluatedProperties` 的动态 `props` 用普通对象读写。`docs/security.md` 明确警示生产环境不要使用 `allErrors`，`json-schema-secure.json` 仅约束 `maxLength`/`maxItems`/`propertyNames` 等形状，不分析正则复杂度，也不保证不可信数据校验安全。
6. 读第 12～14 章与 [05 注释](拆解注释/05-校验错误与数据路径注释.md)：`ErrorObject` 必有 `keyword`、`instancePath`、`schemaPath`、`params`，可选 `propertyName`、`message`、`schema`、`parentSchema`、`data`；`messages:false` 不移除其他字段，`verbose:true` 才附带 schema/parentSchema/data；异步校验以 `ValidationError` 拒绝，固定 `message = "validation failed"` 并带 `errors`/`ajv`/`validation` 标记；`errorsText` 默认以 `", "` 连接 `dataVar + instancePath + " " + message`，空错误返回 `No errors`；归档测试覆盖 strict 选项、数据改写、`ownProperties`、报告字段、未知格式、引用解析、`__proto__` 删除、格式原型名、`$data` pattern ReDoS 与 evaluated 属性边界；第 14 章把静态边界归纳为“明确过滤/隔离、默认继承行为、普通对象映射差异、数据改写与遍历交互、运行期数据驱动正则”五类。
7. 读第 15～17 章，把上述机制映射到应用配置、schema/数据来源、编译异常与日志、运行期错误对象、数据变更与进程行为、standalone/模块加载六层观测点，并对照缺口：未选 396 个 blob 与 2 个 submodule 未逐文件核对；`fast-deep-equal`、`fast-uri`、`json-schema-traverse`、`require-from-string`、`re2`、`ajv-formats` 等依赖未读取源码；Node.js/V8/浏览器运行时行为、原型链相关分支的实际后果、`$data` ReDoS 耗时、standalone/CSP 行为均未实测；只浅克隆 `v8.19.0` 一个提交，未比较历史版本。
8. 读 [检测映射.md](检测映射.md)。先看“静态依据/未执行”的标注，再用 C1～C9 行为链检查观测点覆盖；第 6 节只是查询与验证方向的文字草稿，第 7 节是隔离验证设计，两节均明确未执行、不是可部署规则。需要核对原文或追溯缺口时，从 [上游原文/README.md](上游原文/README.md) 进入，按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验；仅登记未复制的内容与已知缺口见[来源说明](../../../参考资料/来源说明/红队与对抗/Ajv验证器与原型污染边界.md)。[拆解注释/README.md](拆解注释/README.md) 提供五篇注释的覆盖行号对照与复验方法。

## 证据状态

- 静态来源：GitHub 仓库 `ajv-validator/ajv` 标签 `v8.19.0`（轻量标签直接指向提交 `154b58d690c6596e09ca676e12720ab8234ee3d2`，提交日期 2026-04-24）的 90 个选定文件（根目录与元数据 6 个；文档 12 个；核心源码 48 个；测试与夹具 24 个），共 491,473 字节、14,834 行，单文件字节最大 `lib/core.ts`（30,790 字节、892 行），行数最多 `spec/errors.spec.ts`（29,587 字节、1,046 行），逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（清单自身 90 行、9,678 字节，SHA-256 为 `b29fe8ba96e033a473a8a4ba1e14e26dceac74dc3c864957d306879095dbfe23`）。行号均相对 `上游原文/ajv-v8.19.0/` 中的固定提交文件。
- 源码分析：机制主文（17 个二级章节，约 13,759 汉字）、五篇逐段注释（共 118 处上游原文精确节选，去重覆盖 63 个文件，代码字符未改动）与检测映射中的调用链、字段、默认值、分支、测试文本与差异均来自上述文件；所有编译、校验、数据改写、引用解析、错误生成、standalone 与原型链语义属于静态推演，**未执行验证**。
- 本机实测：无。未安装或运行 Ajv、Node.js、npm 依赖、TypeScript、测试套件、构建工具或任何载荷，未执行任何 schema 编译、校验、代码生成、standalone 装载、ReDoS 测试或隔离命令，未访问任何外部服务（仅从 GitHub 浅克隆固定标签并读取 Git 对象）。
- 已知缺口：未选的 396 个 blob（2,890,048 字节）与 2 个 submodule 链接（`spec/JSON-Schema-Test-Suite`、`spec/json-typedef-spec`）未复制或未逐文件核对；未归档的 VuePress 文档主题、字体、图片、JTD 专属实现、其余 refs meta 与词表、其余测试夹具内容未知；`fast-deep-equal`、`fast-uri`、`json-schema-traverse`、`require-from-string`、`re2`、`ajv-formats` 等依赖未安装、未读取源码；`getJsonPointer` 遇到 `constructor`/`__proto__` 等段、`$data` 路径经过继承属性、`dynamicAnchors` 使用特殊 anchor 名、动态 `props` 与运行时 `__proto__` 键交互、`assignParentData` 写回 `__proto__`、`discriminator` 对继承名 `tagValue` 的抛错、`checkKeyword` 注册继承属性名时的具体报错均只做源码静态推演，未构造最小复现；`json-schema-secure.json` 夹具中 `propertyNames.maxLength` 为字符串等细节未执行校验；CVE 测试中的耗时描述只是上游测试文本注释，未复现；只浅克隆 `v8.19.0`，未比较历史版本、其他分支或后续安全公告。详见[机制与源码拆解.md](机制与源码拆解.md) 第 8、13、17 章、[检测映射.md](检测映射.md) 第 7 节与[来源说明](../../../参考资料/来源说明/红队与对抗/Ajv验证器与原型污染边界.md)。

## 来源与许可摘要

- 上游：<https://github.com/ajv-validator/ajv>，标签 `v8.19.0`，轻量标签直接指向提交 `154b58d690c6596e09ca676e12720ab8234ee3d2`，提交作者与提交者均为 Evgeny Poberezkin，作者/提交日期为 `2026-04-24T08:12:39+01:00`，提交消息 `8.19.0`，取得日期 2026-12-22。根目录 `LICENSE` 为 MIT 许可正文（1,090 字节，22 行，含 `Copyright (c) 2015-2021 Evgeny Poberezkin` 与 MIT 条款）；`package.json` 的 `version` 为 `8.19.0`、`license` 为 `MIT`。归档同时保留 `README.md`、`package.json`、`tsconfig.json`、`.gitignore`、`.gitmodules` 等元数据。所选文件保持原样，未改动任何字符。
- 归档：`上游原文/ajv-v8.19.0/` 共 90 个文件、491,473 字节、14,834 行，单文件字节最大 `lib/core.ts`（30,790 字节、892 行），全部小于 5 MB。全部通过 `git -C <克隆目录> cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，未复制工作区副本，未检出 Git 历史；全部为 LF 换行、无 CR、均以换行结尾。
- 仅登记未复制：396 个未选 blob（2,890,048 字节）与 2 个 submodule 链接（`spec/JSON-Schema-Test-Suite`、`spec/json-typedef-spec`）、Node.js/npm 依赖与构建测试工具链（`fast-deep-equal`、`fast-uri`、`json-schema-traverse`、`require-from-string`、`ajv-formats`、`re2`、TypeScript、mocha 等）、检测规则/查询语言与真实 schema/数据/宿主服务；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/Ajv验证器与原型污染边界.md)。
- 本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、上游原文 README、来源说明）按项目约定采用 MIT；上游原文保持原样，未改动，其 MIT 条款与自写文档许可分别适用。
- 更完整的发布者、选定/排除范围、校验记录与引用入口见[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与[来源说明](../../../参考资料/来源说明/红队与对抗/Ajv验证器与原型污染边界.md)。

## 相邻目录

- 上级导航：[编码与解析](../README.md)、[Web安全](../../README.md)
- 相邻专题：[PyYAML 解析与标签构造边界](../PyYAML解析与标签构造边界/README.md)（Python YAML 解析、构造器与标签边界，可与 Ajv 的 schema 解析、编译与注册表边界对照）
- 相邻专题：[Jinja 模板渲染与沙箱边界](../../模板与反序列化/Jinja模板渲染与沙箱边界/README.md)（模板渲染与沙箱边界，可与 Ajv 的代码生成与不可信输入边界对照）
- 相邻专题：[Nginx 请求解析与访问控制](../../代理与请求解析/Nginx请求解析与访问控制/README.md)（请求解析与访问控制边界，可与 Ajv 的输入解析、路径与规则边界对照）

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
