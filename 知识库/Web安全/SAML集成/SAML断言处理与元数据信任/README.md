# SAML 断言处理与元数据信任：SimpleSAMLphp v2.5.6 源码拆解

本专题以开源 SAML 身份联邦实现 SimpleSAMLphp 的固定标签 **v2.5.6** 为样本，拆解“SAML 元数据加载与信任锚定 → AuthnRequest 构造与绑定 → IdP 接收与 ACS 端点选择 → SP 响应入口与状态恢复 → 签名校验、断言解密与条件验证 → 重放缓存与多断言聚合 → NameID 与属性过滤 → 会话建立与单点登出 → 错误传播”的完整机制链路，并记录各判定点的默认值、失败路径、观测点与静态分析边界。全部内容固定到 `simplesamlphp/simplesamlphp` 标签 `v2.5.6`（annotated tag 对象 `c035d4528ea18f662df65645971692181ee144ed` 解引用到提交 `fb4e0f9d5c7f303c4a9e24cd2af04c9545b50459`，提交时间 2026-12-15 00:21:04 +0100，即 UTC 2026-12-14；许可 GNU LGPL-2.1；取得日期 2026-12-22）。所有行号均指上述固定提交的原文件；上游原文、中文逐段注释与本库补写正文分开保存。本文及配套文档只做静态阅读与源码文本分析，未安装、未编译、未执行、未实测 PHP、Composer、SimpleSAMLphp、SAML2 依赖库或任何测试与检测查询；结论仅来自源码文本，不代表运行时验证结果。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（17 章）：范围与依赖边界、协议处理总览、元数据来源与加载、解析与签名验证、实体元数据生成与签名、AuthnRequest 构造、IdP 接收与 ACS 选择、SP 响应入口、消息与签名策略、断言解密与条件验证、重放聚合与会话建立、NameID 与属性过滤、会话状态存储、单点登出与错误传播、默认值速查、观测点与版本差异、证据状态与未执行声明 |
| [拆解注释/README.md](拆解注释/README.md) | 五篇逐段注释的索引、原文件与覆盖行范围对照、与主文章节对应、复验方法 |
| [拆解注释/01-请求构造绑定与响应入口注释.md](拆解注释/01-请求构造绑定与响应入口注释.md) | `Message.php`、`SP.php`、`Controller/ServiceProvider.php`、`WebBrowserSingleSignOn.php`、`IdP/SAML2.php`、路由文件、`saml2int.conf.php.dist` 与 `config.php.dist`：签名开关、Redirect 签名、AuthnRequest 字段与默认绑定、SP 构造校验、元数据证书输出、ACS/SLO 端点、startSSO2 状态保存、IdP 端点选择与 AuthnRequest 接收、SP 登录入口与 ACS 前半段（22 处节选） |
| [拆解注释/02-断言校验与条件验证注释.md](拆解注释/02-断言校验与条件验证注释.md) | `Message.php` 与 `ServiceProvider.php`：多候选密钥验签、validateMessage 强制验签条件、解密密钥顺序、黑名单算法、非加密断言拒绝、解密循环、属性解密、状态错误转换、Response 校验链、Response 签名策略、InResponseTo 强策略、断言签名与时钟偏斜、时间/Audience 校验、SubjectConfirmation 与 HoK、NameID 解密、重放缓存与多断言聚合（22 处节选） |
| [拆解注释/03-NameID属性映射与会话建立注释.md](拆解注释/03-NameID属性映射与会话建立注释.md) | `SP.php`、`IdP/SAML2.php`、`BaseNameIDGenerator.php`、`AttributeNameID.php`、`PersistentNameID.php`、`SQLPersistentNameID.php`、`SubjectID.php`、`PairwiseID.php`、`AttributeMap.php`、`AttributeLimit.php`、`Session.php`、`Auth/State.php`、`Auth/Source.php`、core `Login.php`：处理链收尾、IdP 断言生成、NameID 回退、断言加密、NameID 生成器与隐私边界、属性映射与白名单、会话登录与数据存储、状态保存与加载、认证完成与登录控制器（25 处节选） |
| [拆解注释/04-元数据加载签名与信任链注释.md](拆解注释/04-元数据加载签名与信任链注释.md) | `MetaDataStorageHandler.php`、`FlatFile.php`、`XML.php`、`MetaDataStorageSource.php`、`MDQ.php`、`SAMLParser.php`、`Metadata/Signer.php`、`XML/Signer.php`、`XML/Validator.php`、`Utils/XML.php`、`Utils/Crypto.php`、`Configuration.php`、`Controller/Metadata.php`：数据源分派、flatfile 本地 include、XML 元数据解析、实体过期与签名密钥告警、MDQ 缓存与 entityID 绑定、SP/IdP 描述符映射、KeyDescriptor 解析、签名验证、签名密钥与算法选择、元数据签名结构、XMLDSig 校验与节点覆盖、DTD 拒绝与 XSD 验证、密钥加载、端点与公钥提取、元数据发布控制器（27 处节选） |
| [拆解注释/05-单点登出与错误处理注释.md](拆解注释/05-单点登出与错误处理注释.md) | `Controller/ServiceProvider.php`、`Controller/SingleLogout.php`、`IdP/SAML2.php`、`IdP.php`、`TraditionalLogoutHandler.php`、`IFrameLogoutHandler.php`、`LogoutStore.php`、`core/Controller/Logout.php`、`core/Controller/Exception.php`、`Error.php`、`ErrorCodes.php`、`modules/saml/src/Error.php`、`Session.php`、`Auth/Source.php`、`config.php.dist`：SP 注销入口与响应构造、IdP 注销控制器、注销请求/响应收发、注销 URL 选择、Session 注销处理与关联存储、传统与 iframe 注销处理器、登出回调、错误对象与报告 ID、错误码常量表、SAML 状态异常转换、错误展示与调试开关（26 处节选） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键字段/日志与判据、C1～C9 行为链、观测盲区与证据局限、查询方向与隔离验证设计草稿（未执行）、检测工程使用建议与风险、未验证范围与限制 |
| [上游原文/README.md](上游原文/README.md) | 固定版本、许可、选取与排除范围、分组体量、90 个文件清单、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个上游内容文件的 SHA-256 清单（路径相对 `上游原文/`，格式为两空格分隔的 `sha256  path`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/SAML断言处理与元数据信任.md) | 已归档来源与选取原则、仅登记未复制来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1、2 章，确认固定版本、LGPL-2.1 许可、90 个归档文件边界（根目录与配置 14、协议入口与控制器 10、会话与认证骨架 12、core 登录登出与属性过滤 6、IdP 会话关联与登出存储 7、NameID 与属性过滤器 13、元数据加载与信任链 17、错误日志与工具 11），并把握主线：`MetaDataStorageSource → MetaDataStorageHandler → SAMLParser/MDQ → Configuration 公钥端点 → Message.buildAuthnRequest/validateMessage/processResponse → ServiceProvider ACS → Session/Auth State/LogoutStore`。
2. 再读第 3～5 章与第 6～10 章，重点区分两层边界：SimpleSAMLphp 本仓库负责元数据信任选择、消息策略、状态机与错误传播；SAML 报文 XML 解析、HTTP-Redirect/POST/Artifact/SOAP/PAOS 绑定编解码、`SAML2\Response`/`Assertion`/`SubjectConfirmationData` 对象模型、XMLDSig 验签与解密算法实现位于 Composer 依赖（`simplesamlphp/saml2 v6.3.6`、`simplesamlphp/xml-security v2.3.2`、`robrichards/xmlseclibs 5.0.0` 等），这些依赖原文未纳入 90 文件归档，本专题不对其内部实现作逐行判断。
3. 对高风险判定点，按编号进入五篇注释核对原行：签名开关与验签强制（01、02）、密钥选择与算法黑名单（02）、时间与 SubjectConfirmation 校验（02）、MDQ 实体绑定与元数据签名密钥（04）、NameID 持久化与隐私（03）、注销关联与部分注销（05）。
4. 接着读 [检测映射.md](检测映射.md) 的 C1～C9 行为链与观测盲区；其中的查询方向和隔离验证设计只是静态设计草稿，全部未执行、未实测，不应直接当作已验证规则部署。
5. 最后读 [上游原文/README.md](上游原文/README.md) 与 [来源说明](../../../参考资料/来源说明/红队与对抗/SAML断言处理与元数据信任.md)，了解选取范围、被排除模块、校验方法、已知缺口与许可注意。

## 证据状态

| 项目 | 状态 |
| --- | --- |
| 上游仓库与固定提交 | 已通过浅克隆与 `git rev-parse`/`git cat-file` 核对标签、annotated tag 对象、提交对象与提交时间（本地命令行元数据核对，未执行上游代码） |
| 90 个归档文件 | 已从固定提交对象库以 `git cat-file blob HEAD:<路径>` 写出原始字节（LF），逐文件计算 SHA-256，生成 90 行 `SHA256SUMS.txt`，全部小于 5 MB |
| 原文与注释逐行一致性 | 已通过本地脚本比对每处节选与归档文件闭区间行（逐行去行尾回车符后相等） |
| 文档格式与禁用字面量自检 | 已通过本地脚本检查 UTF-8 无 BOM、LF、禁用字面量、主文汉字与 H2、检测映射 H2 与 C1～C9、链接目标、SHA-256 复算与归档集合 |
| 上游程序执行 | 未安装、未执行、未实测；未运行 PHP、Composer、SimpleSAMLphp、任何测试套件、任何检测查询或本地服务 |
| 依赖内部实现 | 未读取 vendor 目录（归档不含 vendor），仅依据本仓库调用点与 `composer.json`/`composer.lock` 元数据描述接口边界 |

## 来源与许可摘要

- 上游：`simplesamlphp/simplesamlphp`，标签 `v2.5.6`，annotated tag 对象 `c035d4528ea18f662df65645971692181ee144ed`，解引用提交 `fb4e0f9d5c7f303c4a9e24cd2af04c9545b50459`，提交时间 2026-12-15 00:21:04 +0100（UTC 2026-12-14），取得日期 2026-12-22。
- 许可：GNU Lesser General Public License v2.1（根目录 `LICENSE`、`COPYING` 已归档；归档文件未改字节）。本专题的逐行节选与中文注释属于引用与说明性文字，再分发前请阅读 [上游 LICENSE](上游原文/simplesamlphp-v2.5.6/LICENSE) 与 [COPYING](上游原文/simplesamlphp-v2.5.6/COPYING)，本专题不提供法律意见。
- 依赖边界：`composer.json` 要求 `php ^8.3`、`simplesamlphp/saml2 ~6.3`、`simplesamlphp/saml2-legacy ~4.21`、`robrichards/xmlseclibs ^5.0`、`simplesamlphp/xml-security ~2.3`、`simplesamlphp/xml-common ~2.8`、`simplesamlphp/assert ~2.0`；`composer.lock` 锁定 `simplesamlphp/saml2 v6.3.6`、`simplesamlphp/xml-security v2.3.2`、`simplesamlphp/xml-common v2.8.4`、`robrichards/xmlseclibs 5.0.0`（BSD-3-Clause）、`simplesamlphp/assert v2.0.3`、`simplesamlphp/saml2-legacy v4.21.4`。这些依赖的源码不在 90 个归档文件内。
- 归档统计：90 个文件、1,027,166 字节、29,363 个换行符（按文件换行计数）；最大文件为 `modules/saml/src/IdP/SAML2.php`（57,740 字节、1,481 个换行符）。`SHA256SUMS.txt` 为 11,275 字节、90 行，自身 SHA-256 见上游原文 README。

## 相邻目录

- 上游专题汇总：[SAML集成](../README.md)（当前仅有一级标题，未改动）。
- 参考样式专题：[Slither 0.11.6 智能合约静态分析](../../../安全开发/智能合约与区块链安全/Slither智能合约静态分析/README.md)。
- 归档来源说明：[SAML 断言处理与元数据信任（来源说明）](../../../参考资料/来源说明/红队与对抗/SAML断言处理与元数据信任.md)。

## 出处

- 上游仓库：<https://github.com/simplesamlphp/simplesamlphp>，标签 <https://github.com/simplesamlphp/simplesamlphp/releases/tag/v2.5.6>（静态归档取得入口）。
- 归档路径：`上游原文/simplesamlphp-v2.5.6/`，校验清单：[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 撰写日期：2026-12-22。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
