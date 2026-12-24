# 拆解注释：open62541 v1.5.11 安全机制原文注释索引

本目录包含五篇逐段中文注释，对 [`../机制与源码拆解.md`](../机制与源码拆解.md) 所引用的上游源码进行逐行节选与说明。固定上游为 `open62541/open62541` 标签 `v1.5.11`，提交 `0efcedd79fde32de822acac48d1fc38007cea9ea`，许可 MPL-2.0（根目录 `LICENSE`；部分插件文件头声明 CC0-1.0），取得日期 2026-12-21。归档原文、逐文件校验与 90 个文件清单见 [`../上游原文/README.md`](../上游原文/README.md) 与 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)；检测运营视角的映射见 [`../检测映射.md`](../检测映射.md)。**全部内容为静态阅读与源码文本分析，未安装、编译、启动或运行 open62541 或任何 OPC UA 工具，未执行任何握手、加解密、签名验签或检测步骤；以下节选与注释均不代表运行结果。**

## 篇目与对照

| 篇目 | 节选数 | 字节数 | 覆盖原文件与行范围（相对 `上游原文/open62541-v1.5.11/`） | 主题 | 主文章节 |
| --- | ---: | ---: | --- | --- | --- |
| [01-SecureChannel握手与消息分块注释.md](01-SecureChannel握手与消息分块注释.md) | 25 | 80,583 | `src/ua_securechannel.h` L61-88、L103-119、L150-188、L190-224；`src/ua_securechannel.c` L36-74、L78-93、L295-379、L382-426、L428-503、L535-592、L642-685、L688-772、L774-822、L824-905、L932-1077、L1079-1118；`src/server/ua_services_securechannel.c` L27-55、L59-81、L83-153、L155-212；`src/server/ua_server_binary.c` L215-297、L300-363、L413-517、L520-582、L867-900 | SecureChannel 结构与安全头常量、续期状态、策略设置与安全模式约束、OPN 发送、非对称头处理与证书校验、OpenSecureChannel 签发与续期、HEL/ACK、OPN/MSG 处理、会话绑定、分块抽取、序号规则、消息聚合、缓冲持久化与网络回调 | 第 1、3、5、12 章 |
| [02-加密套件与安全策略后端注释.md](02-加密套件与安全策略后端注释.md) | 28 | 116,236 | `include/open62541/plugin/securitypolicy.h` L25-95、L97-173、L175-208、L220-335、L394-430；`plugins/crypto/ua_securitypolicy_none.c` L36-108、L128-176、L178-238；`src/ua_securechannel_crypto.c` L39-64、L66-127、L129-269、L324-406、L415-494、L566-686、L692-773、L775-856、L860-1046、L1051-1159；`plugins/crypto/mbedtls/securitypolicy_basic256sha256.c` L36-66、L87-104、L122-142、L271-310、L342-413、L440-464、L797-885；`plugins/crypto/mbedtls/securitypolicy_common.c` L99-227；`plugins/crypto/openssl/securitypolicy_aes128sha256rsaoaep.c` L568-658；`plugins/crypto/openssl/securitypolicy_common.c` L1660-1701 | 安全策略接口（签名/加密算法、上下文、随机数、证书比较、增强/旧式辅助）、None 策略的空操作与非密码学随机、信道绑定签名、算法头、非对称与对称的签名加密/填充/解密验证、令牌与超时状态机、mbedTLS Basic256Sha256 套件与密钥派生、OpenSSL Aes128_Sha256_RsaOaep 套件与 HKDF | 第 2、4、5 章 |
| [03-证书校验信任列表与PKI注释.md](03-证书校验信任列表与PKI注释.md) | 26 | 82,102 | `include/open62541/plugin/certificategroup.h` L34-73、L75-143；`plugins/crypto/ua_certificategroup_none.c` L10-37、L39-94；`src/server/ua_server_utils.c` L465-564；`plugins/crypto/ua_certificategroup_filestore.c` L437-526、L565-597、L599-635、L637-693、L727-797、L313-325、L327-338；`plugins/crypto/mbedtls/certificategroup.c` L131-200、L225-250、L279-332、L343-410、L412-474、L475-564、L568-632、L634-695、L781-820、L912-968、L1066-1123；`plugins/crypto/openssl/certificategroup.c` L513-604、L608-652；`plugins/ua_config_default.c` L1384-1456 | 证书组接口与 EKU 辅助、AcceptAll 与无加密占位、`validateCertificate` 的 URI/EKU/证书链顺序、Memorystore 的 CRL/拒收列表/重载/链验证/应用 URI/密钥长度/密钥对/CA 检查、OpenSSL 链验证与 CRL 匹配、Filestore 目录布局/信任列表/拒收落盘/构造与 Linux 重载、默认安全配置的 TrustList 初始化与 0 上限 | 第 6、11、14 章 |
| [04-会话建立身份认证与访问控制注释.md](04-会话建立身份认证与访问控制注释.md) | 28 | 97,500 | `src/server/ua_services_session.c` L236-288、L290-333、L445-493、L495-568、L570-656、L658-739、L741-791、L794-901、L903-932、L934-1007、L1009-1042、L1048-1063、L1119-1199、L1201-1252、L1254-1293、L1295-1367、L1369-1414、L1416-1458；`src/server/ua_session.c` L75-121、L123-167；`include/open62541/plugin/accesscontrol.h` L36-94；`plugins/ua_accesscontrol_default.c` L11-31、L37-135、L142-204、L207-270、L371-439、L441-522；`src/server/ua_server.c` L1246-1268 | CreateSession 响应签名、会话认证策略上下文、会话创建/证书一致性/随机数/认证策略选择、响应字段与签名、传统证书签名校验、UserTokenPolicy 与端点联合匹配、X.509 用户令牌、用户令牌解密前后半、ActivateSession 前置检查/令牌分流/身份变更拒绝/信道重绑与随机数/身份记录、CloseSession、会话与信道绑定、ServerNonce 生成、访问控制接口契约、默认访问控制插件（激活/权限回调/订阅转移/装配/策略生成）与启动前检查 | 第 2、7、8、9 章 |
| [05-默认配置客户端连接与安全边界注释.md](05-默认配置客户端连接与安全边界注释.md) | 28 | 87,238 | `plugins/ua_config_default.c` L436-485、L607-660、L662-705、L1384-1449、L1462-1476、L2047-2068、L2121-2183；`include/open62541/server.h` L2160-2205、L2225-2252；`include/open62541/client.h` L620-713、L715-727；`src/client/ua_client_connect.c` L152-227、L606-651、L653-723、L727-780、L1158-1225、L1228-1251、L1253-1332、L1337-1372、L1859-1884、L1886-1955、L2068-2122；`src/server/ua_services_discovery.c` L330-354、L371-386、L388-440；`src/server/ua_services_attribute.c` L79-124、L466-488、L1803-1845 | 服务端默认配置（TrustList 0、AcceptAll、配额）、端点组合、最小缓冲配置、默认安全配置入口的 Memorystore 初始化与上限传递、访问控制重初始化、客户端默认配置（超时/生命周期/None 策略/AcceptAll/会话超时）、服务端与客户端配置字段、客户端用户令牌策略初始化、OPN 响应处理与 nonce/时钟/75% 续期、OPN 异步发送、端点匹配、用户令牌匹配与明文凭据拒绝、策略查找、服务器 EKU 检查、`initSecurityPolicy`、客户端 OPN 安全头复验、默认加密策略选择、端点 UserTokenPolicy 裁剪与属性读写权限检查 | 第 10、11、12、13 章 |
| 合计 | 135 | 463,659 | 28 个不同原文件（见上） | 覆盖 SecureChannel、加密策略、证书/PKI、会话与身份、访问控制、默认配置、客户端连接与属性权限 | 第 1～14 章 |

说明：03 篇中 `plugins/crypto/ua_certificategroup_filestore.c` 的节选被拆为 L313-325 与 L327-338 两段，因为 L326 含任务扫描所列禁用字面量；05 篇中 `src/server/ua_services_discovery.c` 的节选被拆为 L371-386 与 L388-440 两段，因为 L387 含同类字面量。其余含禁用字面量的上游行同样通过拆段、跳过或直接不选入的方式避开（例如 `plugins/ua_config_default.c` L1461、`src/ua_securechannel.c` L112、`src/server/ua_services_securechannel.c` L57、`src/server/ua_services_session.c` L1047 与 L1094、`plugins/crypto/mbedtls/securitypolicy_basic256sha256.c` L81/L116/L506 等）。需要完整上下文时直接查阅归档原文。

## 体例与生成方式

每处节选均采用固定格式：先写 `原文件` 加相对归档根目录的路径与 `Lstart-end` 行范围，再给出以三个反引号加 `c` 标记的代码块（归档原文逐行抽取，未改动代码字符），代码块后附中文说明。行号一律指固定提交 `open62541-v1.5.11/` 下的原文件行号，不是本目录 Markdown 行号。归档原文由 `git cat-file blob HEAD:<path>` 从固定提交的 Git 对象库取出，保持上游 blob 的 LF 行尾、无回车字节；注释 Markdown 为 UTF-8 无 BOM、LF 行尾。五篇注释由仓库外临时构建脚本（工作区 `sub_open62541/`）生成，脚本在写入前校验节选数（每篇 15～28 处）、行号范围、代码字符是否与归档一致、三反引号围栏是否成对以及任务扫描所列禁用字面量是否为零；脚本本身不属于知识库交付物，未纳入版本库。

## 与主文章节对应

- 第 1、3、5、12 章对应 01 篇（SecureChannel 生命周期、消息头与分块、消息聚合与缓冲、传输与上限）。
- 第 2、4、5 章对应 02 篇（安全策略接口、None 策略、mbedTLS/OpenSSL 套件、密钥派生、信道绑定签名、对称与非对称加解密、令牌状态机）。
- 第 6、11、14 章对应 03 篇（证书组、`validateCertificate`、Memorystore/Filestore/OpenSSL 链验证、TrustList 上限与文档差异、已知缺口）。
- 第 2、7、8、9 章对应 04 篇（CreateSession/ActivateSession、四类 IdentityToken、会话绑定、访问控制接口与默认插件）。
- 第 10、11、12、13 章对应 05 篇（客户端连接、默认配置、资源限制、发现服务令牌策略与属性读写检查）。

## 复验方法

1. 核对每处节选的 `原文件` 路径是否存在于 `../上游原文/open62541-v1.5.11/`，且 `Lstart-end` 不超过该文件总行数。
2. 以 UTF-8 读取归档原文并按 LF 分行，取 `Lstart-end` 行与对应代码块逐字符比较，应完全一致（包括缩进与标点）。
3. 用 `../上游原文/SHA256SUMS.txt` 复算 90 个归档文件的 SHA-256，确认清单与实际文件一致；清单自身的 SHA-256 与字节数见 `../上游原文/README.md`。
4. 检查五篇注释与本索引均无任务扫描所列禁用字面量、无回车字节、无 BOM、代码围栏成对。

以上复验已在仓库外的自检脚本中执行并通过；本页与五篇注释的全部说明仅来自对固定提交源码的静态阅读，未执行任何运行或检测。

<!-- kb-navigation:start -->

- [01-SecureChannel握手与消息分块注释.md](01-SecureChannel握手与消息分块注释.md)
- [02-加密套件与安全策略后端注释.md](02-加密套件与安全策略后端注释.md)
- [03-证书校验信任列表与PKI注释.md](03-证书校验信任列表与PKI注释.md)
- [04-会话建立身份认证与访问控制注释.md](04-会话建立身份认证与访问控制注释.md)
- [05-默认配置客户端连接与安全边界注释.md](05-默认配置客户端连接与安全边界注释.md)

<!-- kb-navigation:end -->
