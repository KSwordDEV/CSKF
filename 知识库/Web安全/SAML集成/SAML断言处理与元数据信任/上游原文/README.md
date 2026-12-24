# 上游原文：simplesamlphp/simplesamlphp v2.5.6

本目录保存本专题引用的 SimpleSAMLphp 上游原文、随仓库配置与文档、工程元数据与许可文件，供静态阅读与复核使用。全部文件取自 `simplesamlphp/simplesamlphp` 标签 `v2.5.6`（annotated tag 对象 `c035d4528ea18f662df65645971692181ee144ed` 解引用到提交 `fb4e0f9d5c7f303c4a9e24cd2af04c9545b50459`，提交时间 2026-12-15 00:21:04 +0100，即 UTC 2026-12-14；提交信息 `Release v2.5.6`；许可 GNU LGPL-2.1；取得日期 2026-12-22）。本目录仅作原文归档与校验，全部结论来自静态阅读与源码文本分析，未安装、未编译、未执行、未实测 SimpleSAMLphp、PHP、Composer 或任何依赖与测试。

## 固定版本与取得方式

- 仓库：<https://github.com/simplesamlphp/simplesamlphp>，标签 `v2.5.6`，annotated tag 对象 `c035d4528ea18f662df65645971692181ee144ed`，解引用提交 `fb4e0f9d5c7f303c4a9e24cd2af04c9545b50459`，提交时间 2026-12-15 00:21:04 +0100（UTC 2026-12-14），取得日期 2026-12-22。该标签为 annotated tag，标签对象类型为 `tag`，其 `object` 指向上述提交。
- 取得方式：在临时目录使用 `git clone --depth 1 --branch v2.5.6 https://github.com/simplesamlphp/simplesamlphp.git` 浅克隆标签对应提交，未检出其它标签、分支或历史。归档时按预先确定的 90 个路径清单，通过 `git -C <克隆目录> cat-file blob HEAD:<路径>` 直接从固定提交对象库写出原始字节，不复制工作树文件，因此不受本机 `core.autocrlf` 换行转换影响；归档文件统一为 LF 行尾，字节与提交对象一致。
- 行尾与字节说明：`SHA256SUMS.txt` 按归档文件原始字节计算；文件清单中的“行数”为文件内换行符（`0x0A`）个数，与 `wc -l` 语义一致。专题 Markdown 注释中的代码块在抽取时逐行只去掉行尾回车符（`\r`），其余字符不改动。
- 版本状态说明：`composer.json` 要求 `php ^8.3`、`simplesamlphp/saml2 ~6.3`、`simplesamlphp/saml2-legacy ~4.21`、`robrichards/xmlseclibs ^5.0`、`simplesamlphp/xml-security ~2.3`、`simplesamlphp/xml-common ~2.8`、`simplesamlphp/assert ~2.0`；取得克隆内 `composer.lock`（未纳入本归档）锁定 `simplesamlphp/saml2 v6.3.6`、`simplesamlphp/xml-security v2.3.2`、`simplesamlphp/xml-common v2.8.4`、`robrichards/xmlseclibs 5.0.0`、`simplesamlphp/assert v2.0.3`、`simplesamlphp/saml2-legacy v4.21.4`。这些 Composer 依赖的源码不在本归档内；本专题对报文 XML 解析、绑定编解码、XMLDSig 与解密算法实现只标注调用边界，不作 vendor 内部逐行结论。

## 许可提示

- 根目录 `LICENSE`（24,487 字节、458 行）为 GNU Lesser General Public License v2.1 全文；`COPYING`（964 字节、21 行）为许可副本说明。两者按固定提交原样归档。
- 上游源码与文档采用 LGPL-2.1；本目录文件未改动任何字节。专题中逐行节选与中文注释属于说明性引用，引用或再分发派生内容前应先阅读 [LICENSE](simplesamlphp-v2.5.6/LICENSE) 与 [COPYING](simplesamlphp-v2.5.6/COPYING)，并自行核实许可义务；本专题不提供法律意见。
- 归档的 `composer.json` 与配置文件中的依赖名称、许可标识仅用于版本与边界记录；`composer.lock` 未纳入 90 文件归档，依赖锁定版本引用自取得克隆内 `composer.lock` 的只读核对。第三方依赖（如 `robrichards/xmlseclibs` 的 BSD-3-Clause）的许可文本不在本归档中。

## 选取与排除范围

- 选取原则：围绕“SAML 断言处理与元数据信任”主线，选取元数据加载与解析、签名与验签、配置默认值、SP/IdP 协议入口、断言与注销处理、会话与状态存储、NameID 与属性过滤、错误与日志工具，以及与这些机制直接相关的配置模板与模块文档，共 90 个文件、1,027,166 字节、29,363 个换行符；全部小于 5 MB，最大文件为 `modules/saml/src/IdP/SAML2.php`（57,740 字节、1,481 个换行符）。
- 分组构成：A 根目录、许可、配置与模块文档 14 个（137,118 字节）；B 协议入口、绑定与控制器 10 个（201,987 字节）；C 会话、状态与认证骨架 12 个（139,417 字节）；D core 模块登录、登出与属性过滤 6 个（61,763 字节）；E IdP 会话关联与登出存储 7 个（53,869 字节）；F NameID 与属性过滤器 13 个（47,221 字节）；G 元数据加载、签名与信任链 17 个（265,476 字节）；H 错误、日志与工具 11 个（120,315 字节）。
- 排除（未归档）：`vendor/` 全部第三方依赖源码（含 `simplesamlphp/saml2`、`xml-security`、`xml-common`、`assert`、`xmlseclibs`）；`tests/` 与测试夹具；模板、前端静态资源、翻译与主题文件；`bin/`、`public/`、入口脚本与服务器配置；`modules/core`、`modules/admin`、`modules/exampleauth`、`modules/cron` 等模块的其余控制器、模板、认证源与处理过滤器；`modules/saml` 其余控制器、认证源、过滤器、模板、字典、测试与示例；`src/SimpleSAML/` 其余核心类（如 `Utils/Arrays.php`、`XHTML/Template.php`、`Module.php`、`HTTP/RunnableResponse.php`、其余 `Error/*`、`Metadata/MetaDataStorageHandlerPdo.php` 等）；`docs/`、`tools/`、`vendor-bin/`、构建与静态分析配置、CI 工作流、历史与标签对象本身。
- 归档未包含被引用但未选入的依赖与类（例如 `SAML2\Binding`、`SAML2\Response`、`SAML2\Assertion`、`SAML2\AuthnRequest`、`SAML2\LogoutRequest`、`SAML2\LogoutResponse`、`SAML2\XML\saml\*`、`XMLSecurityKey`、`XMLSecurityDSig`、`XMLSecEnc`、`SimpleSAML\HTTP\RunnableResponse`、`SimpleSAML\Module`、认证源 `UserPassBase`/`UserPassOrgBase` 等）。主文第 1 章、第 16 章与来源说明把这些列为静态证据缺口，而不对其内部行为作断言。
- 所有路径均在固定提交对象库中逐一验证存在；未纳入的源文件不在本目录，`simplesamlphp-v2.5.6/` 内仅包含下表 90 个内容文件，`上游原文/` 目录另含本 `README.md` 与 `SHA256SUMS.txt`。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| A 根目录、许可、配置与模块文档 | 14 | 137,118 | 3,468 |
| B 协议入口、绑定与控制器 | 10 | 201,987 | 5,413 |
| C 会话、状态与认证骨架 | 12 | 139,417 | 4,323 |
| D core 模块登录、登出与属性过滤 | 6 | 61,763 | 1,787 |
| E IdP 会话关联与登出存储 | 7 | 53,869 | 1,734 |
| F NameID 与属性过滤器 | 13 | 47,221 | 1,612 |
| G 元数据加载、签名与信任链 | 17 | 265,476 | 7,469 |
| H 错误、日志与工具 | 11 | 120,315 | 3,557 |
| **合计** | **90** | **1,027,166** | **29,363** |

## 校验文件

- 校验清单：[SHA256SUMS.txt](SHA256SUMS.txt)，11,275 字节、90 行，UTF-8 无 BOM、LF 行尾，自身 SHA-256 为 `dbb07917c183689d9ae5ad44a85363b610251842aab43d01e421ebc04f7c9f3f`。
- 格式：每行 `<64 位小写 SHA-256><两个空格>simplesamlphp-v2.5.6/<相对路径>`，按相对路径字节序升序排列；包含 90 个内容文件，不包含本 `README.md`，也不包含 `SHA256SUMS.txt` 自身。
- 复验方式：在 `上游原文/` 目录下对每一行取路径重新计算 SHA-256 并比对；归档文件集合、字节数、换行符数与清单一致。复验只做本地文件哈希与字节比对，未安装、未执行、未实测上游程序。
- 备注：以上复验由本库自写脚本完成并记录于专题 README；未调用上游工具或外部校验服务。

## 文件清单

| 分组 | 相对路径 | 字节 | 行数 |
| --- | --- | ---: | ---: |
| A | `LICENSE` | 24487 | 458 |
| A | `COPYING` | 964 | 21 |
| A | `README.md` | 1408 | 18 |
| A | `composer.json` | 6461 | 161 |
| A | `config/config.php.dist` | 49573 | 1360 |
| A | `config/saml2int.conf.php.dist` | 428 | 18 |
| A | `config/authsources.php.dist` | 12660 | 346 |
| A | `metadata/saml20-idp-hosted.php.dist` | 1526 | 52 |
| A | `metadata/saml20-sp-remote.php.dist` | 2770 | 77 |
| A | `modules/saml/docs/sp.md` | 19747 | 489 |
| A | `modules/saml/docs/nameid.md` | 5841 | 163 |
| A | `modules/saml/docs/keyrollover.md` | 5915 | 123 |
| A | `modules/saml/docs/saml2int.md` | 1417 | 42 |
| A | `modules/saml/routing/routes/routes.yml` | 3921 | 140 |
| B | `modules/saml/src/Message.php` | 47360 | 1183 |
| B | `modules/saml/src/Auth/Source/SP.php` | 45721 | 1269 |
| B | `modules/saml/src/IdP/SAML2.php` | 57740 | 1481 |
| B | `modules/saml/src/Controller/ServiceProvider.php` | 29311 | 769 |
| B | `modules/saml/src/Controller/SingleLogout.php` | 4413 | 138 |
| B | `modules/saml/src/Controller/WebBrowserSingleSignOn.php` | 4877 | 136 |
| B | `modules/saml/src/Controller/Metadata.php` | 4087 | 126 |
| B | `modules/saml/src/Controller/Disco.php` | 979 | 43 |
| B | `modules/saml/src/Controller/Proxy.php` | 3993 | 122 |
| B | `modules/core/routing/routes/routes.yml` | 3506 | 146 |
| C | `src/SimpleSAML/Session.php` | 37585 | 1204 |
| C | `src/SimpleSAML/SessionHandler.php` | 5211 | 172 |
| C | `src/SimpleSAML/SessionHandlerPHP.php` | 13620 | 387 |
| C | `src/SimpleSAML/SessionHandlerCookie.php` | 4645 | 165 |
| C | `src/SimpleSAML/Store/StoreFactory.php` | 2541 | 87 |
| C | `src/SimpleSAML/Store/StoreInterface.php` | 1013 | 43 |
| C | `src/SimpleSAML/Store/SQLStore.php` | 15776 | 479 |
| C | `src/SimpleSAML/Auth/State.php` | 14220 | 432 |
| C | `src/SimpleSAML/Auth/Source.php` | 16842 | 503 |
| C | `src/SimpleSAML/Auth/Simple.php` | 13084 | 396 |
| C | `src/SimpleSAML/Auth/ProcessingChain.php` | 12004 | 359 |
| C | `src/SimpleSAML/Auth/ProcessingFilter.php` | 2876 | 96 |
| D | `modules/core/src/Controller/Login.php` | 19165 | 532 |
| D | `modules/core/src/Controller/Logout.php` | 14526 | 410 |
| D | `modules/core/src/Controller/Exception.php` | 6488 | 212 |
| D | `modules/core/src/Auth/Process/AttributeMap.php` | 4740 | 153 |
| D | `modules/core/src/Auth/Process/AttributeLimit.php` | 9920 | 262 |
| D | `modules/core/src/Auth/Process/AttributeAlter.php` | 6924 | 218 |
| E | `src/SimpleSAML/IdP.php` | 16162 | 555 |
| E | `src/SimpleSAML/IdP/TraditionalLogoutHandler.php` | 3404 | 115 |
| E | `src/SimpleSAML/IdP/IFrameLogoutHandler.php` | 2898 | 103 |
| E | `modules/saml/src/SP/LogoutStore.php` | 15400 | 398 |
| E | `modules/saml/src/IdP/SQLNameID.php` | 8613 | 298 |
| E | `modules/core/src/Auth/Process/AttributeCopy.php` | 2148 | 81 |
| E | `modules/core/src/Auth/Process/TargetedID.php` | 5244 | 184 |
| F | `modules/saml/src/BaseNameIDGenerator.php` | 3361 | 124 |
| F | `modules/saml/src/Auth/Process/AttributeNameID.php` | 3779 | 109 |
| F | `modules/saml/src/Auth/Process/PersistentNameID.php` | 3455 | 110 |
| F | `modules/saml/src/Auth/Process/SQLPersistentNameID.php` | 6455 | 199 |
| F | `modules/saml/src/Auth/Process/TransientNameID.php` | 996 | 44 |
| F | `modules/saml/src/Auth/Process/PersistentNameID2TargetedID.php` | 1927 | 76 |
| F | `modules/saml/src/Auth/Process/NameIDAttribute.php` | 3883 | 148 |
| F | `modules/saml/src/Auth/Process/SubjectID.php` | 8374 | 284 |
| F | `modules/saml/src/Auth/Process/PairwiseID.php` | 2298 | 86 |
| F | `modules/saml/src/Auth/Process/ScopedIssuer.php` | 4705 | 157 |
| F | `modules/saml/src/Auth/Process/ExpectedAuthnContextClassRef.php` | 3213 | 112 |
| F | `modules/saml/src/Auth/Process/AuthnContextClassRef.php` | 1408 | 54 |
| F | `modules/saml/src/Auth/Process/FilterScopes.php` | 3367 | 109 |
| G | `src/SimpleSAML/Metadata/MetaDataStorageHandler.php` | 15965 | 424 |
| G | `src/SimpleSAML/Metadata/MetaDataStorageHandlerFlatFile.php` | 4873 | 155 |
| G | `src/SimpleSAML/Metadata/MetaDataStorageHandlerXML.php` | 3944 | 123 |
| G | `src/SimpleSAML/Metadata/MetaDataStorageSource.php` | 11828 | 330 |
| G | `src/SimpleSAML/Metadata/MetaDataStorageHandlerDirectory.php` | 5864 | 176 |
| G | `src/SimpleSAML/Metadata/MetaDataStorageHandlerSerialize.php` | 8483 | 280 |
| G | `src/SimpleSAML/Metadata/Sources/MDQ.php` | 14040 | 401 |
| G | `src/SimpleSAML/Metadata/SAMLParser.php` | 50152 | 1339 |
| G | `src/SimpleSAML/Metadata/SAMLBuilder.php` | 25579 | 715 |
| G | `src/SimpleSAML/Metadata/Signer.php` | 12296 | 306 |
| G | `src/SimpleSAML/XML/Signer.php` | 9735 | 291 |
| G | `src/SimpleSAML/XML/Validator.php` | 5431 | 162 |
| G | `src/SimpleSAML/XML/Parser.php` | 3150 | 120 |
| G | `src/SimpleSAML/Utils/Crypto.php` | 18838 | 500 |
| G | `src/SimpleSAML/Utils/XML.php` | 12887 | 371 |
| G | `src/SimpleSAML/Utils/Config/Metadata.php` | 10395 | 280 |
| G | `src/SimpleSAML/Configuration.php` | 52016 | 1496 |
| H | `src/SimpleSAML/Error/ErrorCodes.php` | 22138 | 542 |
| H | `src/SimpleSAML/Error/Error.php` | 8878 | 304 |
| H | `src/SimpleSAML/Error/Exception.php` | 8309 | 311 |
| H | `src/SimpleSAML/Error/ErrorHandler.php` | 1899 | 70 |
| H | `src/SimpleSAML/Error/ExceptionHandler.php` | 1569 | 51 |
| H | `src/SimpleSAML/Logger.php` | 15798 | 552 |
| H | `src/SimpleSAML/Utils/HTTP.php` | 48160 | 1271 |
| H | `src/SimpleSAML/Utils/Config.php` | 3176 | 99 |
| H | `src/SimpleSAML/Utils/Time.php` | 5460 | 166 |
| H | `src/SimpleSAML/Utils/Random.php` | 588 | 29 |
| H | `modules/saml/src/Error.php` | 4340 | 162 |

## 相关入口

- [专题 README](../README.md)
- [机制与源码拆解](../机制与源码拆解.md)
- [检测映射](../检测映射.md)
- [拆解注释索引](../拆解注释/README.md)
- [来源说明](../../../../参考资料/来源说明/红队与对抗/SAML断言处理与元数据信任.md)

<!-- kb-navigation:start -->

- [simplesamlphp-v2.5.6/](simplesamlphp-v2.5.6/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
