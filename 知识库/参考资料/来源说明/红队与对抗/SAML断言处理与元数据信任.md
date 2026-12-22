# SAML 断言处理与元数据信任（SimpleSAMLphp v2.5.6，固定提交归档）

本说明对应专题 [SAML 断言处理与元数据信任](../../../Web安全/SAML集成/SAML断言处理与元数据信任/README.md)，记录该专题归档的上游来源、许可依据、未复制全文的来源、取得与校验方式、未执行声明与已知缺口。取得日期为 2026-12-22。全部记录依据静态阅读与本地文件哈希校验，未安装、未编译、未执行、未实测 SimpleSAMLphp、PHP、Composer、任何依赖库、测试套件、检测查询或本地服务。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交/版本 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/simplesamlphp/simplesamlphp>（标签 `v2.5.6`） | SimpleSAMLphp 项目及贡献者 | 标签 `v2.5.6`（annotated tag 对象 `c035d4528ea18f662df65645971692181ee144ed`）解引用到提交 `fb4e0f9d5c7f303c4a9e24cd2af04c9545b50459`，提交信息 `Release v2.5.6`，提交时间 2026-12-15 00:21:04 +0100（UTC 2026-12-14） | GNU LGPL-2.1；根目录 `LICENSE`（GNU Lesser General Public License v2.1 全文，458 行）与 `COPYING`（21 行）原文保留；`composer.json` 的许可字段为 `LGPL-2.1-or-later`；所选源文件、配置模板与文档未改动任何字符 | [上游原文/simplesamlphp-v2.5.6](../../../Web安全/SAML集成/SAML断言处理与元数据信任/上游原文/README.md)（说明页；文件位于专题 `上游原文/simplesamlphp-v2.5.6/`） | 共 90 个内容文件、1,027,166 字节、29,363 个换行符：根目录、许可、配置与模块文档 14 个；协议入口、绑定与控制器 10 个；会话、状态与认证骨架 12 个；core 模块登录、登出与属性过滤 6 个；IdP 会话关联与登出存储 7 个；NameID 与属性过滤器 13 个；元数据加载、签名与信任链 17 个；错误、日志与工具 11 个。逐文件路径、字节、行数与 SHA-256 见 [上游原文 README](../../../Web安全/SAML集成/SAML断言处理与元数据信任/上游原文/README.md) 与 [SHA256SUMS.txt](../../../Web安全/SAML集成/SAML断言处理与元数据信任/上游原文/SHA256SUMS.txt) |

说明：

- 选取原则：以“SAML 断言处理与元数据信任”为主线，只取与元数据加载/解析/签名、协议入口与绑定开关、AuthnRequest/Response 判定、断言解密与条件验证、重放与注销关联、NameID/属性过滤、会话状态与错误传播直接相关的源文件、配置模板、路由与模块文档。未复制整仓，未检出历史与其它分支，未归档 `vendor/`、测试、模板资源、其余模块与未选类。
- 原文按仓库相对路径原样存放于专题 `上游原文/simplesamlphp-v2.5.6/`，字节未做任何修改；全部文件通过固定提交对象库的 `git cat-file blob HEAD:<路径>` 直接写出，避免工作树换行转换；归档前后逐文件哈希与源克隆对象库一致，全部小于 5 MB，最大文件为 `modules/saml/src/IdP/SAML2.php`（57,740 字节、1,481 个换行符）。
- 版本选择理由：`v2.5.6` 为固定归档标签；克隆取得后 `git rev-parse HEAD` 返回 `fb4e0f9d5c7f303c4a9e24cd2af04c9545b50459`，`git rev-parse v2.5.6` 返回 annotated tag 对象 `c035d4528ea18f662df65645971692181ee144ed`，`git cat-file -t` 为 `tag`，标签对象 `object` 为上述提交。固定该提交后，专题中所有行号与机制描述均以其为准。
- 许可注意：根目录 `LICENSE` 与 `COPYING` 已随 90 文件归档；本专题仅引用许可文本、源码头部许可声明与 `composer.json` 元数据，未对许可作法律解释。本库补写的机制主文、五篇逐段注释、拆解注释索引、检测映射、上游原文 README 与本来源说明全部另页写在知识库专题目录与来源说明目录中，不改动上游文件。归档文件、逐行节选与中文注释的再分发应自行核实 LGPL-2.1 义务。
- 引用入口：[专题 README](../../../Web安全/SAML集成/SAML断言处理与元数据信任/README.md)、[机制与源码拆解](../../../Web安全/SAML集成/SAML断言处理与元数据信任/机制与源码拆解.md)、[检测映射](../../../Web安全/SAML集成/SAML断言处理与元数据信任/检测映射.md)、[拆解注释索引](../../../Web安全/SAML集成/SAML断言处理与元数据信任/拆解注释/README.md)、[上游原文 README](../../../Web安全/SAML集成/SAML断言处理与元数据信任/上游原文/README.md) 与 [SHA256SUMS.txt](../../../Web安全/SAML集成/SAML断言处理与元数据信任/上游原文/SHA256SUMS.txt)。

## 二、仅登记来源、未复制全文的来源

| 上游/内容 | 固定版本 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| `simplesamlphp/saml2`（SAML 2.0 报文对象模型、Binding、XML 解析与签名辅助） | `v6.3.6`（`composer.lock` 锁定；`composer.json` 要求 `~6.3`），许可 `LGPL-2.1-or-later` | 属 Composer 依赖，位于 `vendor/`，不在上游仓库固定提交的对象树中；90 文件归档上限与专题边界均不纳入 | 仅登记版本与调用边界；主文第 1、9、10、16 章说明其承担报文 XML 解析、HTTP-Redirect/HTTP-POST/Artifact/SOAP/PAOS Binding 编解码、`SAML2\Response`/`Assertion`/`SubjectConfirmationData` 对象模型与 XMLDSig/解密算法；未读取其源码、未执行 |
| `simplesamlphp/xml-security`（XML 签名与加密辅助） | `v2.3.2`（`composer.lock` 锁定；`composer.json` 要求 `~2.3`），许可 `LGPL-2.1-or-later` | 属 Composer 依赖，未纳入 90 文件 | 仅登记版本与调用边界；未读取内部实现、未执行 |
| `simplesamlphp/xml-common`（XML 公共 DOM 工具） | `v2.8.4`（`composer.lock` 锁定；`composer.json` 要求 `~2.8`），许可 `LGPL-2.1-or-later` | 属 Composer 依赖，未纳入 90 文件 | 仅登记版本与调用边界；未读取内部实现、未执行 |
| `robrichards/xmlseclibs`（XMLDSig 底层实现） | `5.0.0`（`composer.lock` 锁定；`composer.json` 要求 `^5.0`），许可 `BSD-3-Clause` | 属 Composer 依赖，未纳入 90 文件 | 仅登记版本与许可标识；`XMLSecurityKey`/`XMLSecurityDSig`/`XMLSecEnc` 的调用点属于静态引用，未读取依赖源码、未执行 |
| `simplesamlphp/assert`（断言校验库） | `v2.0.3`（`composer.lock` 锁定；`composer.json` 要求 `~2.0`），许可 `LGPL-2.1-or-later` | 属 Composer 依赖，未纳入 90 文件 | 仅登记版本；上游 `Assert::*` 调用的异常语义只按调用点描述，不推断库内部实现 |
| `simplesamlphp/saml2-legacy`（旧版 SAML 兼容层） | `v4.21.4`（`composer.lock` 锁定；`composer.json` 要求 `~4.21`），许可 `LGPL-2.1-or-later` | 属 Composer 依赖，未纳入 90 文件 | 仅登记版本；专题未展开旧版兼容层机制 |
| `simplesamlphp/simplesamlphp-assets-base`、`simplesamlphp/composer-module-installer`、`simplesamlphp/composer-xmlprovider-installer` 等其它 Composer 依赖 | 以取得克隆内 `composer.lock` 为准（未归档） | 属运行期/安装期依赖或开发工具，未纳入 90 文件 | 仅记录依赖存在，不展开 |
| `composer.lock`、`composer.lock` 之外的根目录构建与静态分析配置（如 `phpunit.xml.dist`、`phpstan.neon`、`psalm.xml`、`.github/` 工作流等） | 固定提交 `fb4e0f9d5c7f303c4a9e24cd2af04c9545b50459` | 非机制主线，且归档上限固定为 90 文件 | 仅在版本核对时读取克隆内 `composer.lock` 的锁定条目；未复制全文，未执行任何工具 |
| `modules/saml/docs/*` 之外的上游文档、`docs/`、`modules/admin` 管理界面、`modules/core` 的其余认证源/模板/字典、`modules/saml` 的其余控制器与示例、`src/SimpleSAML/` 其余工具类、`tests/` 与夹具 | 固定提交 `fb4e0f9d5c7f303c4a9e24cd2af04c9545b50459` | 超出专题聚焦范围或体积约束 | 未复制全文；被正文引用但未归档的类/文件在专题主文第 1、16 章列为缺口 |
| SAML 2.0 规范、SAML2Int 规范与 MDQ 草案等外部标准文本 | 以公开规范为准（未复制） | 非本仓库文件，未归档 | 仅作为上游注释、文档与配置中的引用背景；本专题不复制规范原文，相关条款判断以仓库内文档与配置注释为限 |
| PHP 8.3 运行环境、Web 服务器与 TLS 终止层 | 未固定 | 运行环境不属于上游源码归档 | 未安装、未启动、未实测；HoK 客户端证书与 HTTPS 判定仅按源码中的 `$_SERVER`/`$httpUtils->isHTTPS()` 调用点静态描述 |

## 三、取得方式与校验

- 取得方式：在临时目录执行 `git clone --depth 1 --branch v2.5.6 https://github.com/simplesamlphp/simplesamlphp.git` 浅克隆；核对 `git rev-parse HEAD`、`git rev-parse v2.5.6`、`git cat-file -t` 与标签对象内容后，按固定 90 路径清单以 `git -C <克隆目录> cat-file blob HEAD:<路径>` 将原始字节写入专题 `上游原文/simplesamlphp-v2.5.6/`，未使用工作树复制，未检出历史与其它分支。
- 校验文件：`上游原文/SHA256SUMS.txt` 为 11,275 字节、90 行，UTF-8 无 BOM、LF；每行格式为 `<64 位小写 SHA-256><两个空格>simplesamlphp-v2.5.6/<相对路径>`，按路径升序排列；不含 `上游原文/README.md` 与自身。自身 SHA-256 为 `dbb07917c183689d9ae5ad44a85363b610251842aab43d01e421ebc04f7c9f3f`。
- 复验结果：本地脚本逐项重算 90 个归档文件的 SHA-256 与清单一致；归档目录文件集合恰为 90 个且路径与固定提交清单一致；字节合计 1,027,166，换行符合计 29,363，最大文件 57,740 字节；全部文件小于 5 MB。
- 文档一致性：五篇逐段注释中的每处节选均与归档文件对应闭区间逐行比对一致（仅去行尾回车符）；11 篇自写 Markdown 均为 UTF-8 无 BOM、LF，通过禁用字面量、标题结构、汉字数量与本地相对链接检查。以上均为本地文本与哈希校验，未运行上游程序。

## 四、未执行声明

- 未安装、未编译、未启动、未执行 PHP、Composer、SimpleSAMLphp、`simplesamlphp/saml2`、`xml-security`、`xmlseclibs` 或任何依赖、测试套件、诊断脚本、检测查询与本地 HTTP/TLS 服务。
- 未实际构造或发送 SAML AuthnRequest、Response、LogoutRequest、LogoutResponse、ArtifactResolve 等报文；未实际验证签名、解密、MDQ 请求、证书轮换或单点登出交互。
- 未执行 [检测映射](../../../Web安全/SAML集成/SAML断言处理与元数据信任/检测映射.md) 中的任何查询方向、隔离验证设计或时间窗测试；这些内容仅为静态设计草稿。
- 所有“默认值”“拒绝路径”“调用顺序”结论均来自固定提交源码文本、配置模板与仓库内文档的静态阅读；运行时行为、依赖内部实现与部署环境影响未实测。

## 五、已知缺口

- 依赖源码缺口：`vendor/` 未归档也未读取，`SAML2\Binding::getCurrentBinding()`/`receive()`/`send()` 的绑定细节、`SAML2\Response::isSuccess()`/`getAssertions()`、`SAML2\Assertion::getAssertion()`/`decryptNameId()`/`getValidAudiences()` 等对象模型内部实现、`XMLSecurityKey` 验签与解密算法细节均只能标注调用边界，不能作逐行断言。
- 归档范围缺口：90 个文件未包含 `modules/saml/src/Controller/Exception.php`（方法与 `ServiceProvider` 对 `Controller\Exception::methodNotAllowed` 的路由引用只在路由文件与注释中可见）、`modules/saml/src/Controller/Disco.php` 的主体逻辑仅在少数引用点出现、`modules/core/src/Auth/UserPassBase.php`、`SimpleSAML\Module`、`SimpleSAML\HTTP\RunnableResponse`、`SimpleSAML\XHTML\Template`、`SimpleSAML\Metadata\MetaDataStorageHandlerPdo`、`src/SimpleSAML/Utils/Arrays.php`、`src/SimpleSAML/Utils/Config` 的其余方法、`src/SimpleSAML/Error/BadRequest` 等错误子类以及全部测试与夹具；引用这些未归档对象时只能依赖本仓库调用点与命名约定，未核对实现。
- 版本差异缺口：未检出 `v2.5.6` 之前或之后的历史，无法通过源码 diff 确认版本间行为变化；主文第 16 章对版本边界的说明仅以当前固定提交中的注释、配置模板与文档为依据（例如 SAML2Int 策略文件与 `assertion.allowed_clock_skew` 的可用区间说明），未比较旧版本。
- 运行态缺口：未验证 PHP 会话处理器、Cookie 处理器、数据存储后端（phpsession/memcache/redis/sql）、时钟同步、TLS 客户端证书、`admin.protectmetadata` 管理会话等运行条件；HoK 分支中 `$_SERVER['SSL_CLIENT_CERT']` 的访问边界、未创建本地 `config/saml2int.conf.php` 时 `response.require_signed` 的实际默认行为、`metadata.sign.enable` 与实体密钥的关系等均为静态观察，需在实际部署中另行核实。
- 许可与规范缺口：未复制第三方依赖许可文本；未复制 SAML 2.0、SAML2Int 与 MDQ 规范原文；对规范条款的引用只限于上游仓库内文件中的文字描述，未与规范原文逐条核对。
