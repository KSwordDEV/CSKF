# open62541 v1.5.11 OPC UA 安全机制：SecureChannel、安全策略、证书与 PKI、会话身份认证、访问控制与默认配置

本专题以开源 OPC UA 协议栈 open62541 的固定版本 **v1.5.11** 为样本，拆解「HEL/ACK 与 OPN 打开及续期 SecureChannel → 安全策略与加密后端（None、mbedTLS、OpenSSL，密钥派生、签名与加密）→ 证书验证、信任列表、PKI 目录与拒收列表 → CreateSession/ActivateSession 的证书、随机数、签名绑定与用户身份令牌 → 访问控制与属性权限 → 客户端连接、端点与令牌策略匹配 → 服务端与客户端默认配置及资源限制」的完整机制与安全取舍。全部内容固定到 `open62541/open62541` 标签 `v1.5.11`（提交 `0efcedd79fde32de822acac48d1fc38007cea9ea`，许可 MPL-2.0，部分插件文件头为 CC0-1.0），源码、随仓库文档与许可文件均取自同一提交。所有行号均指上述固定提交的原文件；上游原文、中文逐段注释与本库补写正文分开保存。**未安装、编译、链接、启动或运行 open62541 或任何 OPC UA 客户端、服务端、命令行工具、证书或密码学工具；未执行任何握手、加解密、签名验签、抓包、日志采集或检测步骤。**

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（14 章）：研究对象与归档边界、OPC UA 安全模型与实现总览、SecureChannel 生命周期、安全策略与加密后端、消息安全封装、证书与 PKI、会话建立、用户身份认证、访问控制、客户端连接、默认配置与安全默认值、传输与资源限制、检测映射概览、证据边界与缺口 |
| [拆解注释/README.md](拆解注释/README.md) | 五篇逐段中文注释的索引、28 个原文件与行范围对照、节选数与体量、与主文章节对应、体例与复验方法 |
| [拆解注释/01-SecureChannel握手与消息分块注释.md](拆解注释/01-SecureChannel握手与消息分块注释.md) | `src/ua_securechannel.h`、`src/ua_securechannel.c`、`src/server/ua_services_securechannel.c`、`src/server/ua_server_binary.c`：安全头常量与续期状态、策略与模式约束、OPN 发送与异步头处理、OpenSecureChannel 签发/续期、HEL/ACK、OPN/MSG、会话绑定、分块抽取、序号规则、消息聚合与网络回调 |
| [拆解注释/02-加密套件与安全策略后端注释.md](拆解注释/02-加密套件与安全策略后端注释.md) | `include/open62541/plugin/securitypolicy.h`、`plugins/crypto/ua_securitypolicy_none.c`、`src/ua_securechannel_crypto.c`、mbedTLS `securitypolicy_basic256sha256.c`/`securitypolicy_common.c`、OpenSSL `securitypolicy_aes128sha256rsaoaep.c`/`securitypolicy_common.c`：策略接口、None 策略、非对称/对称加密封装、填充与解密验证、信道绑定签名、算法头、令牌与超时状态机、PSS/HKDF 密钥派生 |
| [拆解注释/03-证书校验信任列表与PKI注释.md](拆解注释/03-证书校验信任列表与PKI注释.md) | `include/open62541/plugin/certificategroup.h`、`plugins/crypto/ua_certificategroup_none.c`、`ua_certificategroup_filestore.c`、`src/server/ua_server_utils.c`、mbedTLS/OpenSSL `certificategroup.c`、`plugins/ua_config_default.c`：AcceptAll、`validateCertificate`、Memorystore 链验证/CRL/拒收列表、Filestore 目录与重载、TrustList 初始化与文档差异 |
| [拆解注释/04-会话建立身份认证与访问控制注释.md](拆解注释/04-会话建立身份认证与访问控制注释.md) | `src/server/ua_services_session.c`、`src/server/ua_session.c`、`include/open62541/plugin/accesscontrol.h`、`plugins/ua_accesscontrol_default.c`、`src/server/ua_server.c`：CreateSession 响应签名与证书/随机数校验、ActivateSession 签名/令牌策略/四类身份令牌、会话与信道绑定、默认访问控制插件与启动检查 |
| [拆解注释/05-默认配置客户端连接与安全边界注释.md](拆解注释/05-默认配置客户端连接与安全边界注释.md) | `plugins/ua_config_default.c`、`include/open62541/server.h`、`include/open62541/client.h`、`src/client/ua_client_connect.c`、`src/server/ua_services_discovery.c`、`src/server/ua_services_attribute.c`：服务端与客户端默认配置、端点组合、Memorystore 上限传递、客户端 OPN 校验与端点/令牌匹配、EKU 预检、默认加密策略选择、属性读写权限检查 |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键字段/日志与判据、9 条行为链 C1～C9、查询与验证方向、误报与盲区、隔离验证设计（未执行）、证据边界与缺口（恰好 7 节，未包含可部署规则） |
| [上游原文/README.md](上游原文/README.md) | 固定版本与取得方式、许可提示、选取与排除范围、分组体量、90 个文件清单、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个上游内容文件的 SHA-256 清单（路径相对 `上游原文/`，两空格分隔，UTF-8 无 BOM、LF） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/OPCUA安全机制.md) | 已归档来源与选取原则、仅登记未复制来源、取得方式与校验、未执行声明、已知缺口 |

## 阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1、2 章，确认固定版本、MPL-2.0 与部分文件头 CC0-1.0、90 个文件的归档边界（根目录 5、`doc/security/` 6、`include/open62541/` 11、`src/` 7、`src/server/` 14、`src/client/` 4、`plugins/` 3、`plugins/crypto/` 6、`plugins/crypto/mbedtls/` 15、`plugins/crypto/openssl/` 16、`arch/` 3）、归档取得方式（Git blob 原始字节、LF 行尾、未改字节）以及主线：`HEL/ACK → OPN（策略选择、证书验证、签发/续期）→ 对称消息（安全头、分块、序号、签名加密、令牌轮换）→ CreateSession/ActivateSession（证书、随机数、签名绑定、用户令牌）→ 访问控制 → 属性读写`。
2. 读第 3 章并对照 [拆解注释/01-SecureChannel握手与消息分块注释.md](拆解注释/01-SecureChannel握手与消息分块注释.md)，核对消息头常量、续期状态、`setSecurityPolicy`/`setSecurityMode` 约束、`processOPN_AsymHeader`、`Service_OpenSecureChannel`、HEL/ACK、OPN/MSG、`getBoundSession`、分块抽取与聚合、序号规则（旧式阈值 4294966271 与非旧式回绕）、网络缓冲处理。
3. 读第 4、5 章并对照 [拆解注释/02-加密套件与安全策略后端注释.md](拆解注释/02-加密套件与安全策略后端注释.md)，核对策略接口回调、None 策略空操作与非密码学随机、Basic256Sha256 与 Aes128_Sha256_RsaOaep 套件、mbedTLS HMAC 迭代与 OpenSSL HKDF、ECC 盐、IKM、信道绑定签名布局、非对称/对称加解密与填充、`checkSymHeader`/`checkTimeout`、序号与令牌过渡窗口。
4. 读第 6 章并对照 [拆解注释/03-证书校验信任列表与PKI注释.md](拆解注释/03-证书校验信任列表与PKI注释.md)，核对 `validateCertificate` 的 URI/EKU/证书链检查顺序、AcceptAll 默认值、Memorystore 默认 65535/100 与满列表清空、无 CRL 跳过吊销检查、Filestore 目录与拒收落盘、非 Linux 重载限制，以及 `doc/security/certificates.rst` 与代码默认值/默认配置入口传入 0 的差异。
5. 读第 7、8、9 章并对照 [拆解注释/04-会话建立身份认证与访问控制注释.md](拆解注释/04-会话建立身份认证与访问控制注释.md)，核对 CreateSession 的证书一致性、ClientNonce 32–128 字节、ServerNonce 32 字节与首字节置 0、`sessionSp` 唯一性、响应签名；ActivateSession 的首激活同信道、增强/旧式签名布局、UserTokenPolicy 前缀与明文限制、X.509 临时上下文与 `sessionPKI`、身份变更拒绝、信道重绑；默认访问控制插件的全权限回调、匿名条件、订阅转移约束与启动检查。
6. 读第 10、11、12 章并对照 [拆解注释/05-默认配置客户端连接与安全边界注释.md](拆解注释/05-默认配置客户端连接与安全边界注释.md)，核对客户端端点过滤、令牌策略精确匹配与明文拒绝、`initSecurityPolicy` 证书/EKU 预检、OPN 响应 nonce/时钟/75% 续期/本地密钥、服务端默认配置与 `setDefaultWithSecurityPolicies` 重初始化、TrustList 上限被 0 覆盖、客户端默认仅 None 与 AcceptAll、`tcpMaxMsgSize`/`tcpMaxChunks` 不限与各项配额、发现服务默认加密策略与属性读写检查。
7. 读第 13、14 章与 [检测映射.md](检测映射.md)，把网络元数据、日志/StatusCode、诊断计数、配置面、PKI 文件与会话属性对应到 C1～C9 行为链、查询方向和误报/盲区；需要复核原文时查 [拆解注释/README.md](拆解注释/README.md)、[上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 证据状态

- **静态阅读与源码分析**：上游源码、随仓库文档与许可文件按固定版本取得并保留 Git blob 原始字节，90 个文件、2,863,063 字节、70,994 行（按 LF 分行统计），SHA-256 清单逐项复算 90/90 一致。机制主文 14 个二级章节、17,123 个汉字（不含代码块）；五篇注释共 135 处原文节选（25 + 28 + 26 + 28 + 28），覆盖 28 个不同原文件；注释代码块由仓库外构建脚本从归档原文按行抽取并断言范围、字符一致与禁用字面量为零，归档原文为 LF 行尾、未改动代码字符。`上游原文/SHA256SUMS.txt` 共 10,914 字节、90 行，SHA-256 为 `013709ac78fda084afb60412c485279600999dc6bafe2e7716267e0681e5f72b`；检测映射恰好 7 个二级章节并含 C1～C9，未包含可部署规则或规则字段结构。自检脚本还在仓库外工作区运行，未纳入版本库。
- **未执行**：未安装、编译、链接、导入或启动 open62541、任何 OPC UA 客户端/服务端/命令行工具、示例或测试程序；未调用 mbedTLS、OpenSSL 或证书工具生成密钥、证书、CRL、随机数、签名或密文；未访问或操作任何被分析系统的 CLI/API；未建立 TCP/OPC UA 连接、未发送 HEL/OPN/MSG/CLO/ERR、未进行 TLS 握手、代理转发或抓包；未生成、修改或验证任何真实或测试用证书、私钥、信任列表、拒收列表或 PKI 目录；未读取或修改任何真实配置、日志或会话属性；未部署或执行任何 Sigma/YARA/Suricata 或其它检测规则、查询方向、行为链判定或隔离验证步骤。
- **未实测**：HEL/OPN/MSG/CLO 实际交互与分块行为、mbedTLS 与 OpenSSL 各套件的加解密/签名/HKDF/P_SHA 输出、ECC 临时密钥与盐、证书链与 CRL/EKU 实际判定、`eventLoop` 超时与续期调度、线程/锁并发、内存与 CPU 消耗、超大消息/分块压力响应、Linux inotify 与非 Linux Filestore 重载差异、平台与编译宏（加密开关、后端、日志级别、诊断开关）的影响、真实日志格式/级别/输出目标、诊断计数与会话属性导出、网络抓包可见性（加密负载、反代/TLS、端口差异）均未在运行环境验证。文中与 [检测映射.md](检测映射.md) 中标注“方向”“可观测”“判据”“隔离验证设计”的内容均为基于固定源码的静态推理与草稿，不是实测结果或已验证规则。

## 来源与许可

| 来源 | 固定版本 | 许可 | 库内位置 |
| --- | --- | --- | --- |
| [open62541/open62541](https://github.com/open62541/open62541) | 标签 `v1.5.11`，提交 `0efcedd79fde32de822acac48d1fc38007cea9ea` | MPL-2.0（根目录 [`LICENSE`](上游原文/open62541-v1.5.11/LICENSE) 已归档）；归档范围内部分插件源文件头声明 CC0-1.0（如 `plugins/ua_accesscontrol_default.c`、`plugins/crypto/ua_certificategroup_none.c`）；上游根目录另有 `LICENSE-CC0`，未纳入本次 90 个归档文件 | [上游原文（90 个文件）](上游原文/README.md) |
| 本库补写的机制主文、五篇注释、注释索引、检测映射、专题索引、上游原文说明与来源说明 | 本项目 | MIT | 本目录各 Markdown 文件与 [来源说明](../../../参考资料/来源说明/红队与对抗/OPCUA安全机制.md) |

上游版权头与 `LICENSE` 保留原样；部分插件文件头声明 CC0-1.0。取得日期为 2026-12-21。引用或再分发本专题原文或派生内容前请阅读 `LICENSE` 与相关文件头声明并履行相应条款；本专题不构成法律意见。

## 相邻目录

- 上级：[知识库](../../../README.md)、[网络流量](../../README.md)
- 来源登记：[OPC UA 安全机制（open62541 v1.5.11）](../../../参考资料/来源说明/红队与对抗/OPCUA安全机制.md)

## 出处

- 上游仓库：<https://github.com/open62541/open62541>，标签 `v1.5.11`，提交 `0efcedd79fde32de822acac48d1fc38007cea9ea`，取得日期 2026-12-21，许可 MPL-2.0（部分插件文件头为 CC0-1.0）。
- 选取文件与原文对应：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 本页为项目自行补写，许可 MIT。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
