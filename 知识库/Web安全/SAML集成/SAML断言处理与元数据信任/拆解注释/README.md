# 拆解注释索引

本目录收 5 篇逐段注释，均为静态阅读固定提交源码所得；未安装、编译或运行 PHP、Composer、SimpleSAMLphp、任何依赖库、测试套件或检测查询，未执行任何上游程序，所有结论未实测。代码块为上游原文行节选（由本地构建脚本从归档原文按行抽取，仅去掉行尾回车符以保持 Markdown 为 LF），未改动代码字符；中文说明写在代码块后的要点列表里。行号均指下列固定提交中的原文件行号，不是本目录文件的页内行号。

固定上游：

- `simplesamlphp/simplesamlphp`，标签 `v2.5.6`（annotated tag 对象 `c035d4528ea18f662df65645971692181ee144ed` 解引用到提交 `fb4e0f9d5c7f303c4a9e24cd2af04c9545b50459`），提交信息 `Release v2.5.6`，提交时间 2026-12-15 00:21:04 +0100（UTC 2026-12-14），许可 GNU LGPL-2.1（仓库根 `LICENSE` 与 `COPYING`），取得日期 2026-12-22。

原文位于 [`../上游原文/`](../上游原文/README.md)，文件清单、分组体量与 SHA-256 见 [`../上游原文/README.md`](../上游原文/README.md) 与 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)；机制主文见 [`../机制与源码拆解.md`](../机制与源码拆解.md)，检测映射见 [`../检测映射.md`](../检测映射.md)，归档来源说明见 [`../../../../参考资料/来源说明/红队与对抗/SAML断言处理与元数据信任.md`](../../../../参考资料/来源说明/红队与对抗/SAML断言处理与元数据信任.md)。

## 注释篇目与原文件对照

| 序号 | 注释文件 | 原文件（上游路径，相对 `simplesamlphp-v2.5.6/`） | 覆盖行范围（代码块节选） | 主题 |
| --- | --- | --- | --- | --- |
| 01 | [01-请求构造绑定与响应入口注释.md](01-请求构造绑定与响应入口注释.md) | `config/saml2int.conf.php.dist`；`config/config.php.dist`；`modules/saml/routing/routes/routes.yml`；`modules/saml/src/Message.php`；`modules/saml/src/Auth/Source/SP.php`；`modules/saml/src/Controller/ServiceProvider.php`；`modules/saml/src/Controller/WebBrowserSingleSignOn.php`；`modules/saml/src/IdP/SAML2.php` | `saml2int.conf.php.dist` L10-17；`config.php.dist` L263-274；`routes.yml` L24-51；`Message.php` L47-89、L99-128、L491-546；`SP.php` L98-138、L168-210、L367-415、L424-452、L486-560、L651-695、L786-827；`Controller/ServiceProvider.php` L110-126、L139-212、L267-360、L362-418；`WebBrowserSingleSignOn.php` L118-135；`IdP/SAML2.php` L386-453、L464-532、L198-255、L257-296 | 签名开关、Redirect 签名、AuthnRequest 字段与默认绑定、SP 构造校验、元数据证书输出、ACS/SLO 端点、startSSO2 状态保存、IdP 端点选择与 AuthnRequest 接收、SP 登录入口与 ACS 前半段 |
| 02 | [02-断言校验与条件验证注释.md](02-断言校验与条件验证注释.md) | `modules/saml/src/Message.php`；`modules/saml/src/Controller/ServiceProvider.php` | `Message.php` L141-215、L228-268、L305-337、L350-359、L380-392、L398-424、L436-467、L477-481、L626-670、L672-707、L709-732、L762-801、L803-832、L882-913、L915-929、L970-1002、L1004-1027、L1029-1077、L1089-1104、L1106-1146、L1158-1182；`Controller/ServiceProvider.php` L431-476 | 多候选密钥验签、validateMessage 强制验签条件、解密密钥顺序、黑名单算法、非加密断言拒绝、解密循环、属性解密、状态错误转换、Response 校验链、Response 签名策略、InResponseTo 硬策略、断言签名与时钟偏斜、时间/Audience 校验、SubjectConfirmation 与 HoK、NameID 解密、重放缓存与多断言聚合 |
| 03 | [03-NameID属性映射与会话建立注释.md](03-NameID属性映射与会话建立注释.md) | `modules/saml/src/Auth/Source/SP.php`；`modules/saml/src/IdP/SAML2.php`；`modules/saml/src/BaseNameIDGenerator.php`；`modules/saml/src/Auth/Process/AttributeNameID.php`；`modules/saml/src/Auth/Process/PersistentNameID.php`；`modules/saml/src/Auth/Process/SQLPersistentNameID.php`；`modules/saml/src/Auth/Process/SubjectID.php`；`modules/saml/src/Auth/Process/PairwiseID.php`；`modules/core/src/Auth/Process/AttributeMap.php`；`modules/core/src/Auth/Process/AttributeLimit.php`；`src/SimpleSAML/Session.php`；`src/SimpleSAML/Auth/State.php`；`src/SimpleSAML/Auth/Source.php`；`modules/core/src/Controller/Login.php` | `SP.php` L1155-1191、L1220-1227、L1235-1268；`IdP/SAML2.php` L1139-1165、L1167-1196、L1251-1271、L1283-1333、L1356-1406；`BaseNameIDGenerator.php` L57-72、L88-123；`AttributeNameID.php` L70-108；`PersistentNameID.php` L56-108；`SQLPersistentNameID.php` L103-127、L171-198；`SubjectID.php` L138-157；`PairwiseID.php` L61-85；`AttributeMap.php` L122-152；`AttributeLimit.php` L136-193；`Session.php` L620-668、L912-950；`Auth/State.php` L217-233、L279-327；`Auth/Source.php` L172-202、L212-234；`Login.php` L151-257 | 处理链收尾、IdP 断言生成、NameID 回退、断言加密、NameID 生成器与隐私边界、属性映射与白名单、会话登录与数据存储、状态保存与加载、认证完成与登录控制器 |
| 04 | [04-元数据加载签名与信任链注释.md](04-元数据加载签名与信任链注释.md) | `src/SimpleSAML/Metadata/MetaDataStorageHandler.php`；`src/SimpleSAML/Metadata/MetaDataStorageHandlerFlatFile.php`；`src/SimpleSAML/Metadata/MetaDataStorageHandlerXML.php`；`src/SimpleSAML/Metadata/MetaDataStorageSource.php`；`src/SimpleSAML/Metadata/Sources/MDQ.php`；`src/SimpleSAML/Metadata/SAMLParser.php`；`src/SimpleSAML/Metadata/Signer.php`；`src/SimpleSAML/XML/Signer.php`；`src/SimpleSAML/XML/Validator.php`；`src/SimpleSAML/Utils/XML.php`；`src/SimpleSAML/Utils/Crypto.php`；`src/SimpleSAML/Configuration.php`；`modules/saml/src/Controller/Metadata.php` | `MetaDataStorageHandler.php` L317-358；`MetaDataStorageHandlerFlatFile.php` L95-116、L128-154；`MetaDataStorageHandlerXML.php` L41-103；`MetaDataStorageSource.php` L78-118；`MDQ.php` L292-326、L328-370；`SAMLParser.php` L553-584、L611-634、L655-705、L1197-1228、L1309-1338；`Metadata/Signer.php` L43-68、L93-120、L139-155、L173-220、L269-305；`XML/Signer.php` L253-290；`XML/Validator.php` L78-121、L145-161；`Utils/XML.php` L44-78、L312-370；`Utils/Crypto.php` L204-232、L261-291；`Configuration.php` L1412-1481、L1202-1268；`Controller/Metadata.php` L76-125 | 数据源分派、flatfile 本地 include、XML 元数据解析、实体过期与签名密钥告警、MDQ 缓存与 entityID 绑定、SP/IdP 描述符映射、KeyDescriptor 解析、签名验证、签名密钥与算法选择、元数据签名结构、XMLDSig 校验与节点覆盖、DTD 拒绝与 XSD 验证、密钥加载、端点与公钥提取、元数据发布控制器 |
| 05 | [05-单点登出与错误处理注释.md](05-单点登出与错误处理注释.md) | `modules/saml/src/Controller/ServiceProvider.php`；`modules/saml/src/Controller/SingleLogout.php`；`modules/saml/src/IdP/SAML2.php`；`modules/saml/src/SP/LogoutStore.php`；`src/SimpleSAML/IdP.php`；`src/SimpleSAML/IdP/TraditionalLogoutHandler.php`；`src/SimpleSAML/IdP/IFrameLogoutHandler.php`；`modules/core/src/Controller/Logout.php`；`src/SimpleSAML/Error/Error.php`；`src/SimpleSAML/Error/ErrorCodes.php`；`modules/saml/src/Error.php`；`modules/core/src/Controller/Exception.php`；`src/SimpleSAML/Session.php`；`src/SimpleSAML/Auth/Source.php`；`config/config.php.dist` | `Controller/ServiceProvider.php` L558-600、L601-657、L659-708；`Controller/SingleLogout.php` L80-108、L117-137；`IdP/SAML2.php` L542-568、L577-628、L637-701、L713-742、L1420-1446；`LogoutStore.php` L272-316、L327-397；`IdP.php` L425-441、L470-495、L507-517；`TraditionalLogoutHandler.php` L40-82；`IFrameLogoutHandler.php` L40-76；`core/Controller/Logout.php` L185-244；`Error/Error.php` L84-114、L193-227；`ErrorCodes.php` L19-89；`modules/saml/src/Error.php` L90-141；`core/Controller/Exception.php` L68-117；`Session.php` L740-765；`Auth/Source.php` L376-391；`config.php.dist` L337-341 | SP 注销入口与响应构造、IdP 注销控制器、注销请求/响应收发、注销 URL 选择、Session 注销处理与关联存储、传统与 iframe 注销处理器、登出回调、错误对象与报告 ID、错误码常量表、SAML 状态异常转换、错误展示与调试开关 |

说明：

- 五篇注释共 122 处代码块节选：22 + 22 + 25 + 27 + 26；每处代码块前的“原文件 `路径` L起-止”标注与节选范围一一对应，“覆盖行范围”列按原文件在篇内出现顺序汇总全部范围。各篇去重原文件数分别为 8、2、14、13、15，五篇合计去重后涉及 43 个归档原文件；节选闭区间按长度累加共 4,628 行（996 + 692 + 905 + 1,038 + 997），同一文件的不同节选区间互不重叠。
- 为使代码块由归档原文逐行抽取且不含上游遗留标记注释，少量节选范围避开或分段：`modules/saml/src/Message.php` 避开 L289 与 L394（两行含遗留标记注释），对应表现为 02 的 L305-337、L380-392、L398-424 等分段；`src/SimpleSAML/Error/ErrorCodes.php` 只节选 L19-89，避开 L113 起多处含遗留标记注释的行；`src/SimpleSAML/IdP.php` 与 `src/SimpleSAML/Auth/Source.php` 的节选范围同样避开各自含遗留标记注释的行（如 `IdP.php` L175、`Auth/Source.php` L455）。`modules/saml/src/Auth/Process/ScopedIssuer.php` 已归档但未纳入逐段节选。代码字符未改动，需要完整上下文时请直接查阅原文对应文件。
- 本次 122 处节选内容不含 Markdown 代码围栏字面量，外层代码围栏统一为三个反引号；构建脚本按节选内容中最长反引号串动态选择围栏长度（至少三个），以保持代码块不被截断。
- 部分原文件已归档但未做逐段节选，或以文字说明引用（例如 `modules/saml/src/Auth/Source/SP.php` 的 `reauthenticate` 与 `startSLO2`、`modules/saml/src/IdP/SAML2.php` 的 `getHostedMetadata` 与 `sendResponse`、`src/SimpleSAML/Metadata/SAMLBuilder.php`、`src/SimpleSAML/Metadata/MetaDataStorageHandlerDirectory.php` 与 `MetaDataStorageHandlerSerialize.php`、`src/SimpleSAML/XML/Parser.php`、`src/SimpleSAML/Store/` 各存储实现、`modules/saml/src/Auth/Process/` 的其余过滤器与 `src/SimpleSAML/Utils/` 的其余工具类等）；它们已在主文相应章节与 [`../上游原文/README.md`](../上游原文/README.md) 的清单中登记，范围缺口见来源说明。
- 各篇要点均来自静态源码阅读与源码文本分析，未运行 PHP、Composer、SimpleSAMLphp、依赖库或任何测试与检测查询，未做运行时验证。

## 与 `机制与源码拆解.md` 的对应

- 第 1 章（范围、版本与依赖边界）：对应各篇开头的固定上游声明、[`../上游原文/README.md`](../上游原文/README.md) 的文件清单与来源说明的已知缺口。
- 第 2 章（协议处理总览）：对应注释 01 第 2、4、5 节（消息装配、SP/ACS 入口、IdP 接收）、注释 02 第 3、4 节（Response 与 Assertion 处理）与注释 05 第 1、2 节（注销消息收发）。
- 第 3 章（元数据来源与加载信任边界）：对应注释 04 第 1 节（MetaDataStorageHandler、FlatFile、XML、MetaDataStorageSource、MDQ）。
- 第 4 章（元数据解析、密钥描述与签名验证）：对应注释 04 第 2 节（SAMLParser 描述符/KeyDescriptor/验签）与第 3.7 节（`XML\Validator` 验证链）。
- 第 5 章（实体元数据生成与签名）：对应注释 01 第 3.2～3.4 节（SP 托管元数据与 ACS/SLO 端点）、注释 04 第 3 节（`Metadata\Signer`、`XML\Signer`）与第 4.7 节（元数据发布控制器）。
- 第 6 章（请求构造与绑定）：对应注释 01 第 1 节（策略与绑定默认值）、第 2 节（`addSign`、`addRedirectSign`、`buildAuthnRequest`）与第 3.5～3.7 节（`startSSO2`、`authenticate`）。
- 第 7 章（IdP 接收 AuthnRequest 与 ACS 端点选择）：对应注释 01 第 5 节（`singleSignOnService`、`receiveAuthnRequest`、`getAssertionConsumerService`）。
- 第 8 章（响应入口与状态恢复）：对应注释 01 第 4 节（`login`、`loginHandler`、ACS 前半段）与注释 02 第 6 节（ACS 重放缓存与多断言聚合）。
- 第 9 章（签名校验与消息级策略）：对应注释 02 第 1 节（`checkSign`、`validateMessage`、密钥候选、算法黑名单）与第 3 节（Response 校验链）；另见注释 04 第 2.5 节（元数据签名验证）。
- 第 10 章（断言解密、签名与条件验证）：对应注释 02 第 2 节（断言/属性解密）、第 4 节（签名策略、时间窗与 Audience）、第 5 节（Holder-of-Key 与加密密钥选择）。
- 第 11 章（重放缓存、多断言聚合与会话建立）：对应注释 02 第 6 节与注释 03 第 4 节（`Session::doLogin`、`setData`、`Auth\State`、`Auth\Source`、core `Login` 控制器）。
- 第 12 章（NameID 生成、属性过滤器与隐私边界）：对应注释 03 第 1 节（`buildAssertion`、`generateNameId`、`encryptAssertion`）、第 2 节（NameID 生成器与隐私相关实现）与第 3 节（`AttributeMap`、`AttributeLimit`）。
- 第 13 章（会话与状态存储）：对应注释 03 第 4 节（会话数据与状态保存）与注释 05 第 3 节（`LogoutStore`、IdP 注销关联与处理器、core `Logout`）。
- 第 14 章（单点登出链路与错误传播）：对应注释 05 第 1 节（SP 注销入口）、第 2 节（注销控制器与消息收发）、第 4 节（错误对象、错误码、SAML 错误转换、异常控制器、注销回调与调试默认值）。
- 第 15 章（默认值速查与安全影响）：对应注释 01 第 1 节、注释 02 第 1.2/4.1/4.2/5.1 节、注释 04 第 3.3 节、注释 05 第 4.8 节等处的配置与代码默认值节选。
- 第 16 章（观测点、盲区与版本差异）：对应各篇要点中的静态观察与 [`../检测映射.md`](../检测映射.md) 的观测层次与盲区说明。
- 第 17 章（证据状态、限制与未执行声明）：对应各篇开头与说明、[`../检测映射.md`](../检测映射.md) 第 7 节与来源说明的已知缺口。

## 复验方法

1. 在 `上游原文/` 目录核对 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)：清单列出 90 个内容文件，路径形如 `simplesamlphp-v2.5.6/modules/saml/src/Message.php`，两空格分隔、UTF-8 无 BOM、LF、按路径排序；可用 `sha256sum -c SHA256SUMS.txt`（按 `上游原文/` 目录解析）或 Python `hashlib.sha256` 逐项比对。清单不含 `上游原文/README.md` 与自身；其自身 11,275 字节、90 行，SHA-256 为 `dbb07917c183689d9ae5ad44a85363b610251842aab43d01e421ebc04f7c9f3f`。90 个归档文件合计 1,027,166 字节、29,363 个换行符（按文件换行计数），最大文件为 `simplesamlphp-v2.5.6/modules/saml/src/IdP/SAML2.php`（57,740 字节、1,481 个换行符）。
2. 需要与上游仓库比对时，使用固定提交 `fb4e0f9d5c7f303c4a9e24cd2af04c9545b50459`（标签 `v2.5.6`，annotated tag 对象 `c035d4528ea18f662df65645971692181ee144ed`）核对 `simplesamlphp/simplesamlphp`，按文中相对路径与行号定位；`上游原文/simplesamlphp-v2.5.6/<路径>` 应与该提交 `git cat-file blob` 输出逐字节一致（归档为 Git blob 原始字节，LF 行尾）。
3. 抽查各篇代码块：每个代码块前的“原文件 `路径` L起-止”后应为空行与围栏，围栏内逐行与归档文件对应闭区间相等（比较时仅去掉行尾回车符）；五篇节选数应分别为 22、22、25、27、26。若发现行号或字符不符，以固定提交原文为准并在专题修订中更正。
4. 所有运行时行为、策略默认值、签名与解密结果、测试套件与检测查询均未在运行环境验证；各篇要点、主文第 16、17 章、[`../检测映射.md`](../检测映射.md) 第 7 节及来源说明的已知缺口共同构成当前证据边界。

<!-- kb-navigation:start -->

- [01-请求构造绑定与响应入口注释.md](01-请求构造绑定与响应入口注释.md)
- [02-断言校验与条件验证注释.md](02-断言校验与条件验证注释.md)
- [03-NameID属性映射与会话建立注释.md](03-NameID属性映射与会话建立注释.md)
- [04-元数据加载签名与信任链注释.md](04-元数据加载签名与信任链注释.md)
- [05-单点登出与错误处理注释.md](05-单点登出与错误处理注释.md)

<!-- kb-navigation:end -->
