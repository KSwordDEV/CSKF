# 上游原文说明：DOMPurify 3.5.2 固定提交归档

本目录是专题 [DOMPurify 清洗与命名空间边界](../README.md) 的上游原文归档区。全部内容依据固定提交对象库的静态读取与本地哈希核对，未安装、未编译、未启动或执行 DOMPurify、Node.js、浏览器、测试、构建工具或任何依赖，未运行任何清洗、构建、测试或探测命令，结论未执行、未实测。

## 一、固定标签与提交元数据

- 上游仓库：`https://github.com/cure53/DOMPurify.git`；本地浅克隆目录位于知识库外工作区 `sub_dompurify/`，不在正文建立链接。
- 固定标签：`3.5.2`。`git cat-file -t refs/tags/3.5.2` 返回 `tag`，表明它是带独立对象与消息的 annotated tag；标签对象为 `e7a434eaebefd300c64be69f4634684cd5f385aa`，tagger 为 `Mario Heiderich <mario@cure53.de>`，tagger 时间戳为 `1797767111 +0100`（`2026-12-20T12:45:11+01:00`），标签消息为 `DOMPurify 3.5.2` 并附 PGP 签名。
- 解引用提交：`cca1200842c1ceaa4c427ae82a7059f558c60213`，等于浅克隆 `HEAD`。提交作者为 `Cure53 <mario@cure53.de>`，提交者为 `GitHub <noreply@github.com>`，作者时间与提交时间均为 `2026-12-20T12:44:35+01:00`，提交主题为 `release: 3.5.2 (#1793)`。
- 版本声明核对：`package.json` 的 `version` 为 `3.5.2`；`README.md` 声明版本 `v3.5.2`；`src/license_header` 含 `DOMPurify VERSION` 占位，由构建配置在打包时替换。归档包含的是未替换占位符的源码许可头。
- 许可：`package.json` 的 `license` 字段为 `(MPL-2.0 OR Apache-2.0)`，README 徽章与 `src/license_header` 同声明确认双许可。归档包含 Apache License 2.0 全文 `LICENSE`（11,358 字节、202 行）与 Mozilla Public License 2.0 全文 `LICENSE-MPL`（16,726 字节、373 行）；`src/license_header` 为 1 行、192 字节。本专题只归档与核对许可文本，不作法律解释或法律意见。

## 二、选取原则、全树统计与未选 31 个文件

固定提交对象树共 121 个文件、2,248,853 字节；按 Python `splitlines()` 口径共 52,501 行。全树检查结果为：0 个文件含 CR、0 个文件带 UTF-8 BOM、0 个空文件、0 个文件不小于 5 MB。全树共有 12 个文件原始字节没有末尾换行，其中 10 个位于未归档的 `dist/` 与 `demos/`，归档内 2 个无末尾换行文件见下文。

选取原则：保留能直接证明清洗与边界机制的核心源码、类型声明、配置与构建脚本、核心测试与模糊测试文本、类型兼容性验证项目、CI 工作流、根目录项目与许可元数据以及官方测试页面，共 90 个文件；排除可由源码重建的生成分发物、演示辅助页面、第三方演示库与编辑器/提交钩子辅助文件，共 31 个文件。

分组统计（与逐文件表合计一致）：

| 分组 | 文件数 | 字节数 | 行数 | 说明 |
| --- | ---: | ---: | ---: | --- |
| 根目录元数据与许可 | 13 | 485,921 | 12,330 | `.babelrc`、`.gitignore`、`.nvmrc`、`CODEOWNERS`、`CODE_OF_CONDUCT.md`、`CONTRIBUTING.md`、`LICENSE`、`LICENSE-MPL`、`README.md`、`SECURITY.md`、`osv-scanner.toml`、`package.json`、`package-lock.json` |
| .github 工作流与模板 | 12 | 29,429 | 818 | `.github/FUNDING.yml`、议题/PR 模板、Dependabot 配置与七个工作流 |
| config 构建与测试配置 | 4 | 6,304 | 198 | `config/playwright.config.js`、`config/rolldown.config.js`、`config/rolldown.coverage.config.js`、`config/tsconfig.json` |
| scripts 构建与基准辅助脚本 | 3 | 12,032 | 365 | `scripts/benchmark.js`、`scripts/commit-amend-build.sh`、`scripts/fix-types.js` |
| src 核心源码与类型 | 9 | 154,143 | 5,286 | `src/purify.ts`、`src/in-place.ts`、`src/utils.ts`、`src/regexp.ts`、`src/tags.ts`、`src/attrs.ts`、`src/config.ts`、`src/types.ts`、`src/license_header` |
| test 测试、夹具与运行器 | 20 | 504,736 | 12,906 | `test/test-suite.js`、`test/bootstrap-test-suite.js`、`test/fixtures/expect.mjs`、`test/fuzz/sanitize.fast-check.js`、jsdom/happy-dom/purify-edge 运行器、Playwright 与浏览器入口、旧浏览器运行器及依赖清单、`test/config/setup.js` |
| typescript 消费方类型验证项目 | 28 | 9,281 | 368 | commonjs、ESM、NodeNext、无类型、指定类型与 TypeScript 4.4 等目录项目及 `typescript/verify.js` |
| website 官方测试页面 | 1 | 23,305 | 778 | `website/index.html` |
| 合计 | 90 | 1,225,151 | 33,049 | 90 个内容文件 |

未归档的 31 个文件及原因如下（均只登记，不复制正文）：

1. `dist/` 生成分发物 10 个：`dist/purify.cjs.d.ts`、`dist/purify.cjs.js`、`dist/purify.cjs.js.map`、`dist/purify.es.d.mts`、`dist/purify.es.mjs`、`dist/purify.es.mjs.map`、`dist/purify.js`、`dist/purify.js.map`、`dist/purify.min.js`、`dist/purify.min.js.map`。它们由 `src/` 经 Rolldown、Babel 与 `scripts/fix-types.js` 生成，属于可重建产物；其中 9 个文件原始字节无末尾换行（`purify.cjs.d.ts` 除外）。本专题静态阅读源码与构建配置，不复制生成物，故无法核对最终压缩包字节与 source map 映射。
2. `demos/` 演示文件 17 个：`demos/README.md`、`demos/advanced-config-demo.html`、`demos/basic-demo.html`、`demos/config-demo.html`、`demos/hooks-demo.html`、`demos/hooks-link-proxy-demo.html`、`demos/hooks-mentaljs-demo.html`、`demos/hooks-node-removal-demo.html`、`demos/hooks-node-removal2-demo.html`、`demos/hooks-proxy-demo.html`、`demos/hooks-removal-demo.html`、`demos/hooks-sanitize-css-demo.html`、`demos/hooks-scheme-allowlist.html`、`demos/hooks-svg-demo.html`、`demos/hooks-target-blank-demo.html`、`demos/trusted-types-demo.html`、`demos/lib/Mental.js`。它们用于交互演示与第三方 Mental.js 展示；其中 `demos/trusted-types-demo.html` 原始字节无末尾换行。核心机制由已归档的 `src/`、`README.md` 与测试文本证明。
3. 编辑器与提交钩子辅助文件 4 个：`.editorconfig`、`.gitattributes`、`.prettierrc`、`.husky/pre-commit`。它们不参与清洗、测试或类型语义，故不复制。

归档内逐文件路径、字节数、行数、SHA-256 与末尾换行状态见下文第四节；完整路径、哈希、字节与行数也见 [SHA256SUMS.txt](SHA256SUMS.txt) 与 [来源说明](../../../../参考资料/来源说明/红队与对抗/DOMPurify清洗与命名空间边界.md)。

## 三、字节保持、末尾换行与禁用词分布

90 个文件全部通过固定提交的 `git cat-file blob HEAD:<路径>` 从对象库读取原始字节并写入 `上游原文/dompurify-3.5.2/<仓库相对路径>`，不经过工作区换行转换，未补写、删除或重排任何字节；全部 90 个文件均为 LF 换行、无 CR、无 BOM、非空且小于 5 MB。最大文件为 `package-lock.json`（390,372 字节、10,653 行）。其中 88 个文件末尾以 LF 结束；以下 2 个文件原始字节没有末尾换行，归档按原样保留且没有补换行：`test/browser/server.js`（3,225 字节、93 行，无末尾换行）、`test/fuzz/sanitize.fast-check.js`（13,313 字节、378 行，无末尾换行）。核对或展示这些文件时应按原始字节处理，不得把末尾换行当作缺陷补齐，否则将与固定提交对象及 SHA-256 清单不一致。

SHA-256 清单 [SHA256SUMS.txt](SHA256SUMS.txt) 恰好 90 行；每行格式为 `<64 位小写十六进制哈希><两个空格>dompurify-3.5.2/<仓库相对路径>`，按路径（含标签目录前缀）的 Unicode 码点升序排序；文件编码 UTF-8 无 BOM、LF 换行、末尾有换行；不包含本 README 与清单自身。清单大小 9,881 字节、90 行，自身 SHA-256 为 `34b576f9b8e585b1ca09d40a92905b8387b605a6a7243847ef98b4d6a630b356`；首行为 `dompurify-3.5.2/.babelrc`，末行为 `dompurify-3.5.2/website/index.html`。所有哈希均由 Python `hashlib.sha256` 对归档文件字节计算并与写入前对象字节复核一致，未使用外部校验服务。

归档中另有 11 个文件、共 65 行含有本专题自写文档的禁用标记或占位词（全树 29 个文件、137 行），这些内容来自上游自带注释、HTML 模板、测试夹具、基准脚本或锁文件，归档原文按原字节保留，自写文档与五篇节选均已避开且不引用原词。命中位置按文件和行号列出如下，不引用原行文本：

| 归档文件 | 命中行数 | 行号（1-based） |
| --- | ---: | --- |
| `.github/PULL_REQUEST_TEMPLATE.md` | 4 | 3, 7, 11, 19 |
| `package-lock.json` | 1 | 10104 |
| `scripts/benchmark.js` | 2 | 133, 135 |
| `src/in-place.ts` | 1 | 479 |
| `src/purify.ts` | 1 | 2757 |
| `test/browser/index.html` | 7 | 15, 22, 27, 30, 34, 37, 42 |
| `test/browser/index.min.html` | 1 | 22 |
| `test/fixtures/expect.mjs` | 23 | 159, 163, 369, 372, 385, 457, 529, 558, 568, 570, 608, 647, 719, 727, 734, 740, 744, 746, 747, 871, 875, 895, 915 |
| `test/fuzz/sanitize.fast-check.js` | 1 | 47 |
| `test/test-suite.js` | 21 | 2008, 2009, 2300, 2317, 2334, 2346, 2357, 5377, 5379, 5387, 5389, 5398, 5400, 5402, 5962, 6010, 6043, 9672, 9703, 9706, 9737 |
| `website/index.html` | 3 | 740, 745, 748 |
| 合计 | 65 | 11 个文件 |

本说明自身及本目录其他自写 Markdown 均未写出上述禁用词字面量；原始文件保持原样。

## 四、90 个归档文件明细

| 文件（相对 `dompurify-3.5.2/`） | 字节 | 行数 | 末尾 | SHA-256 |
| --- | ---: | ---: | --- | --- |
| `.babelrc` | 252 | 17 | 有换行 | `e4ff6557d4d70fbeb26c468e06bac13608e513cd371942f9b1eca2c675b7fd86` |
| `.github/FUNDING.yml` | 15 | 1 | 有换行 | `74c12d1306258aee76226ee8fc57b680b99c30c62db19bde5d3af1167b1f131f` |
| `.github/ISSUE_TEMPLATE.md` | 498 | 23 | 有换行 | `98132dbad82394d14708c80e5e6d66f749cdbe5e40066dfd6826e98ad7f636e3` |
| `.github/PULL_REQUEST_TEMPLATE.md` | 474 | 22 | 有换行 | `58e5c651bb769c61e3fae599b0b7723d7dd9454767702a67aa5d2a0de9a4a271` |
| `.github/dependabot.yml` | 3,157 | 96 | 有换行 | `65a53067105b5afcfdcbe8e2419e455e6360f0e6d5272ab200166ada04983ff9` |
| `.github/workflows/build-and-test.yml` | 7,725 | 226 | 有换行 | `4e1836aeb5062e3efe82338d8d410de0174c43d7f940453dbe7fae835575091e` |
| `.github/workflows/codeql-analysis.yml` | 1,527 | 54 | 有换行 | `651540e166d0eb3a99a02044302f27775b23b66bce08db8c4e685f2a92c72829` |
| `.github/workflows/dependency-review.yml` | 1,452 | 37 | 有换行 | `81f701e1faaba8bd2744888334edf636941db68dd1f1683f4b9f1df551c61cc9` |
| `.github/workflows/fuzz.yml` | 1,472 | 56 | 有换行 | `c42c58bece3b84524aeeb616138af3ec177449bae3c616bd6d068bd41f9c2f2a` |
| `.github/workflows/legacy-browsers.yml` | 4,460 | 101 | 有换行 | `afe766d7862b5770074c9321afb06dc8c47508589e218fffb7755d69315438c7` |
| `.github/workflows/scorecard.yml` | 4,761 | 96 | 有换行 | `3e613e035d6dc9fcb3727324652cae724a100712a06b02d4f67c55f80484947f` |
| `.github/workflows/sign-release.yml` | 1,084 | 30 | 有换行 | `96fed21316bce3568f5ebbc3c48a6a806a789430c62629389c421849fb7fc0e9` |
| `.github/workflows/slsa-provenance.yml` | 2,804 | 76 | 有换行 | `6e43ba246836ef052afdd2f915c5eed6c391731a46322e050bc09388922c35a5` |
| `.gitignore` | 317 | 17 | 有换行 | `ddffcff0bbc91cc8ab3861e2a0078f9802144237b93d4580543fa15b0df48c23` |
| `.nvmrc` | 6 | 1 | 有换行 | `69a93b3f302f4e68b7708e1ab60681b63f0a9468e9b1ae4af8ca1f4ffe0cd321` |
| `CODEOWNERS` | 64 | 2 | 有换行 | `68451438583770b0adb0cfa684880e36ea043bf6fe021cb3ae9dc16b3ac15ddc` |
| `CODE_OF_CONDUCT.md` | 1,620 | 42 | 有换行 | `b5c06a355242a50233d552bfff8042ed0fb76af60e98d7f5e26a9a2787e7e06b` |
| `CONTRIBUTING.md` | 939 | 26 | 有换行 | `06431544ee7c8c0190706c67c3e3eebd3c60343a2d96ccd5d73e542a986c777f` |
| `LICENSE` | 11,358 | 202 | 有换行 | `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30` |
| `LICENSE-MPL` | 16,726 | 373 | 有换行 | `fab3dd6bdab226f1c08630b1dd917e11fcb4ec5e1e020e2c16f83a0a13863e85` |
| `README.md` | 47,955 | 620 | 有换行 | `bf65f0e02c1a0fe582f953a7ac62ea6ab2c6d9863552975fb679b3a15f8df397` |
| `SECURITY.md` | 6,746 | 130 | 有换行 | `7be97953494ff38487c6c50e44bc7b83264de42a41a620d2780bddfeb9c13bff` |
| `config/playwright.config.js` | 1,325 | 42 | 有换行 | `570483790d15dc3f89619e484813fe5c866701eb4c5dc73b01e2c8e5a3338984` |
| `config/rolldown.config.js` | 2,936 | 95 | 有换行 | `fb3edccdf1cf7b8fc21cab4cca2d7fe0a43dfdea0663c8fa02566b394000d64a` |
| `config/rolldown.coverage.config.js` | 1,822 | 50 | 有换行 | `b2c44ee7273180b5e27d85632de6bef4f778e74295660804b60b2fc2a7757d78` |
| `config/tsconfig.json` | 221 | 11 | 有换行 | `ca983e8d43c8fe119e4951de71912d56466924670ef6a5a6d86475f6508b16fc` |
| `osv-scanner.toml` | 2,487 | 42 | 有换行 | `864128f45d3884f3e7fc1e1e7cbbeae951226bbb1eee972ca22bf589848a64b9` |
| `package-lock.json` | 390,372 | 10,653 | 有换行 | `cde631211f23d8fbd6542ee64c8982229fa07baa5580f285c3a0de0548d21ded` |
| `package.json` | 7,079 | 205 | 有换行 | `60ba3c5d8bdc64a3a8d5418daacd2c4b9b74b6c1721cdc6dab22639d048f36b7` |
| `scripts/benchmark.js` | 8,560 | 271 | 有换行 | `0c45fbf932528fd398aa3fc5996c36d2233eefc001a1af9e26a4b4a1cf0cc810` |
| `scripts/commit-amend-build.sh` | 273 | 3 | 有换行 | `a0cab418c4fc118ee0c6503a5e40a31d687f9d087f54272518ebee8ccb34d119` |
| `scripts/fix-types.js` | 3,199 | 91 | 有换行 | `3490f563f8040713779c1ffce32f53462bc13648c775f05646d76ca61857d73d` |
| `src/attrs.ts` | 5,421 | 382 | 有换行 | `2c15077a49f25308de8630ec4b29014a3c9eecb3f96cd9b5073809c08200caf4` |
| `src/config.ts` | 7,899 | 264 | 有换行 | `e9ffb5ea8e341274590abfc523831d6932d6852d7a485a8f05dc1f8675098ec1` |
| `src/in-place.ts` | 16,213 | 548 | 有换行 | `37cbf12060770d323b551d995a70f63c90e44ecd9979530cc20a9eda5d69a8de` |
| `src/license_header` | 192 | 1 | 有换行 | `5803fa925ae1703b9c752921c95a321570e6cabf06fcf2de895ddaf1687cebef` |
| `src/purify.ts` | 99,903 | 3,048 | 有换行 | `f1fb7c58be733e1405922953893aa9d0108521cf01da57e71db6456c6c80b55d` |
| `src/regexp.ts` | 2,133 | 38 | 有换行 | `7853ef7994503d8f2b60c7737162404ef932905dfc2f7c79f5e62537d04430eb` |
| `src/tags.ts` | 3,742 | 280 | 有换行 | `6eacf386adbc825afce2360a34a6401395451d0a3195571ad14abf79d3ce2a33` |
| `src/types.ts` | 9,014 | 357 | 有换行 | `be576a06ec70e903f4c8251753d7bc95023d45513e2fc64dbcf1dc360205ab73` |
| `src/utils.ts` | 9,626 | 368 | 有换行 | `4b3f583a928a45482e6b50a45559ee46a9280ddcf7bfda97c380b8362218acd9` |
| `test/bootstrap-test-suite.js` | 17,329 | 602 | 有换行 | `4c32af94ced302e0be97d0030933980bab0eb542ff586d8b5107be2027ea8426` |
| `test/browser.spec.js` | 3,262 | 91 | 有换行 | `2984f79b1af6f6d1e3aac9ca13a3887539db8680f6b61dd305b5749ee7aeb487` |
| `test/browser/entry.js` | 1,448 | 51 | 有换行 | `b1653ca9c52ca754f02a4ee8f1c6ffc1659def3ff63cfd603b933aa73c9df2c1` |
| `test/browser/index.html` | 1,527 | 45 | 有换行 | `3d01486a78e940fa62752590d897f5f3f132a85a0bf8b6a4bb8f2e3c05d6663a` |
| `test/browser/index.min.html` | 835 | 34 | 有换行 | `b334cf700c252f9ddd90c1bcf10307f352dd63487fd85a357223b1155b077810` |
| `test/browser/legacy-runner.js` | 5,271 | 186 | 有换行 | `bc6e9925c01e0e4298429ac76f92cdf790697d41c2ed144a4b41dd807ebb1c02` |
| `test/browser/server.js` | 3,225 | 93 | 无末尾换行 | `aa220a807dc621c644ac5a1ab3b47aed16ac7d148522fa1aaed416cf29124358` |
| `test/config/setup.js` | 352 | 16 | 有换行 | `5643b993f7d0eb8f076d377df7fb200a47f04774c11ae8ae14aa01eef37f2a9c` |
| `test/fixtures/expect.mjs` | 82,332 | 962 | 有换行 | `1c8f8dad1874fcd375665070a8e2be8e011b63a6d6b2ce27ab08585e324eef75` |
| `test/fuzz/sanitize.fast-check.js` | 13,313 | 378 | 无末尾换行 | `c7fdc94554225acf3ad9ab9ca4becb2c3ea402531256fc4178b9e27a9fd9881a` |
| `test/happydom-node-runner.js` | 480 | 24 | 有换行 | `ec41b6be34dcec4c2beb0c32fb5c392489dc0adf69fe25aae44b6a6abbc023c2` |
| `test/happydom-node.js` | 2,860 | 89 | 有换行 | `41f7579df391daeeaf11324d9dae7891c90fb1d3abc8d5489025bc2319fd55ea` |
| `test/jsdom-node-runner.js` | 477 | 24 | 有换行 | `489bd51f47a109d11492f1d0ba7d4a83d7874abfb8fe8b87cfb477156f52ee42` |
| `test/jsdom-node.js` | 1,984 | 74 | 有换行 | `4027390490b35645c834372848d9a39af445a9bfebf2ad559bb07a636427e234` |
| `test/legacy-playwright/osv-scanner.toml` | 754 | 10 | 有换行 | `a7bbcec00d40df0baa8dbe690499324d3ec0f507606369226fbfcfe56260332c` |
| `test/legacy-playwright/package-lock.json` | 6,025 | 184 | 有换行 | `e979146eee912132936911f5a936b2fb464c45cdbdefcd8b9afa1e1560c65874` |
| `test/legacy-playwright/package.json` | 714 | 14 | 有换行 | `47dda5ee409b7c1ec3cd11a87e758a58426dd802c50f571cad12f416b88e2bff` |
| `test/purify-edge-node-runner.js` | 483 | 24 | 有换行 | `8d44819a14137125fca40c73614669ec7dd289cb0142a85075bd420bf51e93e1` |
| `test/purify-edge-node.js` | 3,654 | 102 | 有换行 | `b55c2bdbb6af060f6bc5872c66f36c816c2294893bab9976501cb3bae1bdf01f` |
| `test/test-suite.js` | 358,411 | 9,903 | 有换行 | `12a877b1c250c9ae6859d3567cc321bc28058c47242ed576311950645438cba8` |
| `typescript/commonjs-typescript-4.4/index.ts` | 413 | 10 | 有换行 | `d94c4421021b9a3e2e8d2753989ead2c8b9510a8976d6506f22bee83968c9fb2` |
| `typescript/commonjs-typescript-4.4/package.json` | 37 | 3 | 有换行 | `012c5db19f9ed469e99f1a809f81bc3f4aa1ad57817ec32d1759f14522c65f87` |
| `typescript/commonjs-typescript-4.4/tsconfig.json` | 108 | 7 | 有换行 | `7b2efb4179c3dadfaa980ea0cb5874729c28904d097a2d8fa3a7817570172ea6` |
| `typescript/commonjs-with-no-types/index.ts` | 97 | 4 | 有换行 | `d5ff25459b066448028716c77e5c72b774411fe1174d4713df6183d8adf0df7b` |
| `typescript/commonjs-with-no-types/tsconfig.json` | 108 | 7 | 有换行 | `7b2efb4179c3dadfaa980ea0cb5874729c28904d097a2d8fa3a7817570172ea6` |
| `typescript/commonjs-with-no-types/types/readme.md` | 60 | 1 | 有换行 | `fff1c14022926377ecbe07efd8a958b14441358af1206ecbdbee89b90c1c5b44` |
| `typescript/commonjs-with-specific-types/index.ts` | 97 | 4 | 有换行 | `d5ff25459b066448028716c77e5c72b774411fe1174d4713df6183d8adf0df7b` |
| `typescript/commonjs-with-specific-types/tsconfig.json` | 103 | 7 | 有换行 | `45ef11280fc72381bb664c9a4df88f0cb4f68f2a86b5e5b4c4aae829ec21ce9b` |
| `typescript/commonjs/index.ts` | 97 | 4 | 有换行 | `d5ff25459b066448028716c77e5c72b774411fe1174d4713df6183d8adf0df7b` |
| `typescript/commonjs/tsconfig.json` | 80 | 6 | 有换行 | `23fed2ee941c58405a726e50e38fdebdc92cbbf2be281b0182d67bda49308084` |
| `typescript/esm-strict/index.ts` | 661 | 20 | 有换行 | `e368a161888875d2752dfda05f68021cd6943de447d4d2d8abc7c03abbcc7344` |
| `typescript/esm-strict/package.json` | 23 | 3 | 有换行 | `3ca9d4afd21425087cf31893b8f9f63c81b0b8408db5e343ca76e5f8aa26ab9a` |
| `typescript/esm-strict/tsconfig.json` | 109 | 7 | 有换行 | `8c16dce9bc44f3195968c49a8d3e164587cc313dfb9263e49d02963bdb37fc43` |
| `typescript/esm-with-no-types/index.ts` | 92 | 4 | 有换行 | `173d0287916004bc1f51f02b4c6f2e27071ed0f027c5b07cf8c93d6e97526778` |
| `typescript/esm-with-no-types/package.json` | 23 | 3 | 有换行 | `3ca9d4afd21425087cf31893b8f9f63c81b0b8408db5e343ca76e5f8aa26ab9a` |
| `typescript/esm-with-no-types/tsconfig.json` | 117 | 7 | 有换行 | `b72048fc424c7cbc99312caeb10f21d4b4c4ba86fd24c48afe5017587aa38117` |
| `typescript/esm-with-no-types/types/readme.md` | 60 | 1 | 有换行 | `fff1c14022926377ecbe07efd8a958b14441358af1206ecbdbee89b90c1c5b44` |
| `typescript/esm-with-specific-types/index.ts` | 92 | 4 | 有换行 | `173d0287916004bc1f51f02b4c6f2e27071ed0f027c5b07cf8c93d6e97526778` |
| `typescript/esm-with-specific-types/package.json` | 23 | 3 | 有换行 | `3ca9d4afd21425087cf31893b8f9f63c81b0b8408db5e343ca76e5f8aa26ab9a` |
| `typescript/esm-with-specific-types/tsconfig.json` | 112 | 7 | 有换行 | `71e903c0c8b1162ffc7d2e54f2c053d019e7877f4ce906b59eb0756731948938` |
| `typescript/esm/index.ts` | 92 | 4 | 有换行 | `173d0287916004bc1f51f02b4c6f2e27071ed0f027c5b07cf8c93d6e97526778` |
| `typescript/esm/package.json` | 23 | 3 | 有换行 | `3ca9d4afd21425087cf31893b8f9f63c81b0b8408db5e343ca76e5f8aa26ab9a` |
| `typescript/esm/tsconfig.json` | 89 | 6 | 有换行 | `980841dfa2b8e6f084b7410b356bfa9dea63841fb9fcc7efa893cd6f834ee461` |
| `typescript/nodenext/index.ts` | 92 | 4 | 有换行 | `173d0287916004bc1f51f02b4c6f2e27071ed0f027c5b07cf8c93d6e97526778` |
| `typescript/nodenext/tsconfig.json` | 92 | 6 | 有换行 | `8ef681a484d3f3d6f9b66b7d8614a85d566cf57682db5ec09c945c003c0733e0` |
| `typescript/package-lock.json` | 1,887 | 67 | 有换行 | `8de30c9c802054664740d5167ae47228a34be3021aa1a91074e344e7e6b6dc4e` |
| `typescript/package.json` | 99 | 6 | 有换行 | `2b369c4889332695389ecef29313f9c3f024c68c4941dca6fd0939427de243ae` |
| `typescript/verify.js` | 4,395 | 160 | 有换行 | `ae9e6d53c8731cca1e614dad9433df465e0df27ca4ac61d2ec730ef463ce64d4` |
| `website/index.html` | 23,305 | 778 | 有换行 | `41ca103b891497e98ee0df7cca78e5947e312f409905a071bdc538fab12d6249` |
| 合计 | 1,225,151 | 33,049 | 90 个文件 | `34b576f9b8e585b1ca09d40a92905b8387b605a6a7243847ef98b4d6a630b356`（清单自身） |

## 五、读取与复验边界

- 归档内容为不可变冻结快照；专题注释、主文、检测映射、README 与来源说明中的行号、字节数与哈希均以本目录文件为准。若需核对单个节选，按注释标记行中的相对路径与 1-based 闭区间直接读取 `上游原文/dompurify-3.5.2/` 对应文件，不要使用编辑器自动格式化或改写后的副本。
- 建议在获准环境中使用等价于 `sha256sum -c` 的只读哈希工具在 `上游原文/` 目录逐行验证清单；本专题在构建期只用 Python 计算哈希与字节数，未安装校验工具、未执行任何上游程序或测试。
- 本目录不包含可执行产物、测试日志、数据库或真实目标数据；所有机制结论来自固定提交源码、测试文本、文档与构建元数据的静态阅读，未安装、未执行、未实测。
- 引用入口：[专题 README](../README.md)、[机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md)、[拆解注释索引](../拆解注释/README.md)、[来源说明](../../../../参考资料/来源说明/红队与对抗/DOMPurify清洗与命名空间边界.md)。

<!-- kb-navigation:start -->

- [dompurify-3.5.2/](dompurify-3.5.2/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
