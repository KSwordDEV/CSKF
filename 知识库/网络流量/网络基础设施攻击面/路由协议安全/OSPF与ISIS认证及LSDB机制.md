# OSPF 与 IS-IS 认证及 LSDB 机制（R-DEEP-108）

范围：按 RFC 2328 核对 OSPFv2 的报文头、LSA/LSDB、邻接条件与附录 D 认证；按 RFC 5340/7166 核对 OSPFv3 的认证迁移与 LSA 变化；按 RFC 1142/5308 核对 IS-IS 的 IPv6 扩展，并补充其认证规范 RFC 5304/5310。材料为静态摘录与文档核对，不抓包、不注入协议报文，不修改任何路由设备；示例地址只使用回环、私网或 RFC 5737 文档网段。

## 机制与材料拆解

### 1. OSPFv2 报文头与认证字段（RFC 2328）

- RFC 2328 附录 A.3.1 定义 16 字节 OSPFv2 报文头：Version #、Type（1 Hello、2 Database Description、3 Link State Request、4 Link State Update、5 Link State Acknowledgment）、Packet length、Router ID、Area ID、Checksum、AuType 与 64 位 Authentication 字段；各报文随后接各自的消息体。
- 认证类型在附录 D 定义，常用取值：0 Null、1 Simple password、2 Cryptographic authentication，其余由 IANA 分配。D.1 说明 Null 认证不验证来源，仅用校验和检测数据损坏。
- D.2 简单口令：64 位字段在每条 OSPF 报文中原样携带口令，使用同一网络的所有路由器必须配置一致。RFC 原文指出“simple password authentication is vulnerable to passive attacks currently widespread in the Internet ... Anyone with physical access to the network can learn the password and compromise the security of the OSPF routing domain.”
- D.3 加密认证：使用共享密钥对 OSPF 报文生成摘要并附在报文末尾，共享密钥不以明文传输；64 位认证字段改为 `0 | Key ID | Auth Data Len` 与 32 位 Cryptographic sequence number（图 18）。原文说明“The OSPF Cryptographic authentication option does not provide confidentiality.”；序列号用于抗重放，并提醒序号回绕会使邻居在一段 RouterDeadInterval 内拒绝报文、需重建邻接。
- 认证覆盖范围：所有 OSPF 报文交换都应认证，不同网络/子网可使用不同认证方案；密钥可按接口配置。

| OSPFv2 报文 Type | 名称 | 关键字段/用途 | 认证检查位置 |
| --- | --- | --- | --- |
| 1 | Hello | Network Mask、HelloInterval、RouterDeadInterval、Options、DR/BDR | 报文头认证字段 + 报文体校验 |
| 2 | Database Description | Options、Interface MTU、DD sequence、LSA 头摘要 | 报文头认证字段 + 报文体校验 |
| 3 | Link State Request | LS type、Link State ID、Advertising Router | 报文头认证字段 |
| 4 | Link State Update | LSA 数量与完整 LSA | 报文头认证字段 + 尾部摘要 |
| 5 | Link State Acknowledgment | 泛洪确认的 LSA 头 | 报文头认证字段 |

### 2. OSPFv2 的 LSA 与 LSDB

- 所有 LSA 以 20 字节 LSA 头开始：LS age、Options、LS type、Link State ID、Advertising Router、LS sequence number、LS checksum、length。第 12.1 节原文：“The LSA header contains the LS type, Link State ID and Advertising Router fields. The combination of these three fields uniquely identifies the LSA.”
- 同一 LSA 可能有多个实例；第 12.1 节规定通过 LS sequence number、LS checksum 与 LS age 判断哪个更新，LS age 达到 MaxAge 的实例在路由计算中不使用并会被泛洪清除；年龄差超过 MaxAgeDiff 时以更小年龄为更新。
- 常见 OSPFv2 LSA 类型包括 Router-LSA（Type 1）、Network-LSA（Type 2）、Summary-LSA（Type 3/4）、AS-external-LSA（Type 5），NSSA 场景另有 Type 7（RFC 3101，未归档）。路由器把区域/AS 范围内的 LSA 收集到 LSDB，再运行 SPF 计算；LS age、序列号与校验和的异常变化是 LSDB 篡改或异常泛洪的主要观测点。

| 字段 | 长度 | 在 LSDB 判新旧/排查中的作用 |
| --- | --- | --- |
| LS age | 16 位 | 泛洪与老化计时；达到 MaxAge 时从路由计算剔除并清除 |
| Options | 8 位（OSPFv2） | 区域/能力标志；与 Hello 的 E-bit 等一致性判断相关 |
| LS type | 8 位（OSPFv2）/16 位（OSPFv3） | 决定 LSA 功能与泛洪范围 |
| Link State ID | 32 位 | 与 LS type、Advertising Router 共同唯一标识 LSA |
| Advertising Router | 32 位 | 发起该 LSA 的路由器 ID |
| LS sequence number | 32 位 | 优先比较的实例新旧依据 |
| LS checksum | 16 位 | 序列号相同后的比较依据与完整性校验 |
| Length | 16 位 | LSA 总长度，用于边界检查与截断判断 |

### 3. OSPFv2 邻接条件与状态

- 第 10.5 节给出 Hello 报文接收检查原文：“the values of the Network Mask, HelloInterval, and RouterDeadInterval fields in the received Hello packet must be checked against the values configured for the receiving interface. Any mismatch causes processing to stop and the packet to be dropped.” 例外是点到点网络与虚链路忽略 Network Mask。
- 同节还要求 Hello 的 Options 中 E-bit 与区域 ExternalRoutingCapability 匹配：stub 区域必须为 0，非 stub 区域必须为 1，否则丢弃报文；其余 Options 位在此步骤忽略。
- 邻居状态机包含 Down、Attempt、Init、2-Way、ExStart、Exchange、Loading、Full；只有达到 Full 才能同步完整 LSDB。广播/NBMA 网络通过 Hello 的 Router Priority 与 Designated Router/Backup Designated Router 字段进行 DR/BDR 选举，邻接并非所有邻居都会形成（第 10 节说明部分邻居只停留 2-Way）。
- 第 10 节同时定义 Inactivity Timer 长度为 RouterDeadInterval，Database Description 交换在 ExStart 协商 Master/Slave；这些参数与认证配置不匹配会表现为邻居停在 Init/2-Way/ExStart 或反复 Down。

### 4. OSPFv3 的变化与认证（RFC 5340/7166）

- RFC 5340 第 2.6 节原文：“In OSPF for IPv6, authentication has been removed from the OSPF protocol. The "AuType" and "Authentication" fields have been removed from the OSPF packet header ... OSPF relies on the IP Authentication Header ... and the IP Encapsulating Security Payload ... to ensure integrity and authentication/confidentiality of routing exchanges.”
- 第 2.7 节说明 OSPFv3 直接运行于 IPv6 之上，报文头基本为网络协议无关；附录 A.3.1 给出 16 字节头：Version #（3）、Type、Packet length、Router ID、Area ID、Checksum、Instance ID、保留字节。
- 第 2.8 节与 4.4.2 节说明 LSA 变化：Options 从 LSA 头移入部分 LSA 体；LS type 扩展为 16 位，高 3 位编码泛洪范围与未知类型处理；地址改用前缀+前缀长度；LSDB 按泛洪范围拆分为顶层（AS 范围）、区域结构与接口结构三个部分。
- 常见 OSPFv3 LSA 类型标识（附录 A.4）：Router-LSA `0x2001`、Network-LSA `0x2002`、Inter-Area-Prefix-LSA `0x2003`、Inter-Area-Router-LSA `0x2004`、AS-external-LSA `0x4005`、NSSA-LSA `0x2007`、Link-LSA `0x0008`、Intra-Area-Prefix-LSA `0x2009`。LSA 仍以 LS type、Link State ID、Advertising Router 识别，按序列号/校验和/年龄判新旧。
- RFC 7166 为无法部署 IPsec 的环境定义 OSPFv3 Authentication Trailer（认证尾部）：原文说明“defines an alternative mechanism to authenticate OSPFv3 protocol packets so that OSPFv3 does not depend only upon IPsec for authentication.” 写卡时应区分设备启用的是 IPsec AH/ESP 还是认证尾部，二者观测字段不同。

### 5. IS-IS 的报文、TLV 与认证（RFC 1142/5308/5304/5310）

- RFC 1142 是 1990 年发布的 OSI IS-IS 域内路由协议文本，第 1 节说明其目标是让 ISO 8473 网络层实体在单一路由域内交换配置与路由信息，并规定 PDU 编码。实际 IPv4/IPv6 部署以 ISO/IEC 10589 与 RFC 1195/5308 的扩展为准；本页归档 RFC 1142 作为历史参考。
- IS-IS PDU 包括 Level 1/Level 2 LAN Hello（IIH）、点到点 Hello、LSP、CSNP 与 PSNP；LSP 用 LSP ID（System ID、伪节点 ID、分片号）、序列号、校验和与剩余生存时间标识实例与新旧。LSP 由 TLV 组成，邻接与 LSDB 同步依赖 CSNP/PSNP 摘要交换与 LSP 泛洪。
- RFC 5308 为 IS-IS 增加 IPv6 支持：第 2 节定义 IPv6 Reachability TLV，类型 236（`0xEC`），包含 Metric、U/X/S 位、Prefix Len 与 Prefix 等字段；第 4 节定义 IPv6 NLPID 为 142（`0x8E`）。注意：RFC 5308 本身是 IPv6 路由扩展，不是认证规范。
- IS-IS 认证以 TLV 10（Authentication Information）承载：RFC 5304 第 1 节说明第一字节为认证类型，0 保留、1 明文口令、255 为域私有方法；RFC 5304 分配 HMAC-MD5 类型 54（`0x36`），长度为 17（1 字节类型 + 16 字节认证值）；RFC 5310 分配通用加密认证 CRYPTO_AUTH 类型 3，并在值中携带两字节 Key ID。
- RFC 5304 第 2 节原文：HMAC-MD5 的输入文本 T 是把 Authentication Value 置零后的整个 IS-IS PDU，且认证类型已设为 54、TLV 长度设为 17；对 LSP 计算时还要把 Checksum 与 Remaining Lifetime 字段置零。Level 1 Sequence Number PDU 使用区域认证字符串，Level 2 使用域认证字符串，Hello PDU 使用链路级认证字符串（可与 LSP 不同）。实现可同时检查多个口令，用于分批轮换密钥。
- RFC 5304 还规定：实现 HMAC-MD5 的 IS 不得接受未认证的 LSP purge；purge 不能携带除认证 TLV 之外的 TLV，否则攻击者可把 LSP 剩余生存时间改为 0 并泛洪。RFC 5310 第 2 节定义 IS-IS Security Association（SA），包含两字节 Key ID 等参数，接收方按 PDU 中的 Key ID 选择活动 SA。RFC 5304 第 3.2 节说明安全性依赖算法与密钥强度以及所有邻居实现正确；MD5 本身已有碰撞研究，部署应评估迁移到 RFC 5310 支持的更强算法。

### 6. OSPFv3 与 IS-IS 补充核对点

- OSPFv3 的 Instance ID 是报文头字段，写卡时应与接口配置核对；不同实例的报文即使 Area ID 与 Router ID 相同也不应互相处理。
- OSPFv3 未知 LS type 的处理取决于 LS type 中的 U-bit 与泛洪范围位，异常未知 LSA 大量出现时应核对是否出现非标准类型或错误编码。
- IS-IS 的 Level 1 与 Level 2 可使用不同认证字符串：Level 1 LSP/CSNP 用区域认证串，Level 2 用域认证串，Hello 用链路级认证串；排障时不要只看全局配置。
- IS-IS LSP purge 必须带认证 TLV 且不得夹带其他 TLV；发现零剩余生存时间且无有效认证的 LSP 应按异常事件记录完整 PDU 字段。
- RFC 5304 允许同时配置多个口令用于密钥轮换；轮换期间出现短暂认证失败应结合变更工单判断，不能直接定为攻击。
- OSPFv2 虚链路与点到点网络忽略 Hello 的 Network Mask；在虚链路或点对点接口上看到“掩码不一致但邻居正常”属预期行为。

### 7. 认证与邻接核对表

| 协议 | 认证位置 | 关键参数 | 邻接/同步条件 | 依据 |
| --- | --- | --- | --- | --- |
| OSPFv2 | 报文头 AuType + 认证字段/尾部摘要 | Null/Simple/Crypto；Key ID、密码/密钥、序列号 | 区域、掩码、Hello/Dead 间隔、Options E-bit、认证匹配；达到 Full | RFC 2328 §10.5、§12.1、附录 D |
| OSPFv3 | 协议本身无认证字段；IPsec AH/ESP 或认证尾部 | IPsec SA/SPI/算法，或 RFC 7166 尾部参数 | Instance ID、Hello/Dead、Options、LSA 范围；邻接状态同 OSPF 状态机 | RFC 5340 §2.6–2.8、4.4.2；RFC 7166 |
| IS-IS | TLV 10（认证信息） | 类型 1/54/3；HMAC-MD5 或 CRYPTO_AUTH Key ID、口令/密钥 | Level 1/2 匹配、System ID/区域地址、Hello 间隔与认证类型一致；LSP/CSNP/PSNP 泛洪 | RFC 1142；RFC 5304 §1–2；RFC 5310 §2 |

## 检测观测与核对清单

- OSPF 信号：邻居状态异常升降（`ADJCHG`）、停留在 Init/ExStart/Loading、Hello 参数不匹配导致报文丢弃、认证失败/校验和错误递增、非预期邻居或 DR 变化、LSA 序列号突增或 MaxAge 泛洪、LSA 数量/类型异常、Router ID 冲突。
- OSPFv3 信号：IPsec SA 缺失或策略不匹配、认证尾部校验失败、Instance ID 不一致、未知 LS type 的 U-bit 泛洪、Link-LSA/Intra-Area-Prefix-LSA 异常变化。
- IS-IS 信号：Level 1/2 邻接异常、TLV 10 认证类型变化（如明文字符串类型 1 出现在现网）、HMAC-MD5 或 CRYPTO_AUTH 校验失败导致的 PDU 丢弃、LSP 序列号跳变/零年龄 purge、CSNP/PSNP 摘要不一致、LSP 分片缺失、NLPID 或 IPv6 Reachability TLV 异常。
- 日志与字段：路由器日志中的协议进程、接口、邻居 System ID/Router ID、Area/Level、认证类型/Key ID、LSA/LSP ID、序列号、Checksum、剩余生存时间、事件时间；抓包侧关注源/目的组播地址（OSPFv2 `224.0.0.5/6`、OSPFv3 `ff02::5/6`；IS-IS 链路层组播）与协议类型。
- 误报边界：计划内密钥轮换（RFC 5304 允许多口令过渡）、MTU 不一致导致 DBD 卡在 ExStart、接口抖动、维护窗口内邻居重建、虚拟链路/Stub/NSSA 的 Options 合法差异、OSPFv3 使用 IPsec 时抓包看不到认证尾部、IS-IS Level 1/2 各自的认证字符串不同。应结合接口配置、变更记录与多事件时间关联判断。
- 关联观测：[BGP 机制与劫持复现边界](BGP机制与劫持复现边界.md) 与 [RPKI 与 ROV 校验配置拆解](RPKI与ROV校验配置拆解.md) 覆盖域间路由；[路由协议与分段绕过检测](../../防守检查命令卡/路由协议与分段绕过检测.md) 与 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md) 提供检测字段入口。
- ATT&CK ID：写卡时核对（本页未逐条映射 technique ID）。

## 来源与许可

- 来源：IETF RFC 2328（OSPFv2）、RFC 5340（OSPFv3）、RFC 7166（OSPFv3 认证尾部）、RFC 1142（OSI IS-IS 域内路由）、RFC 5308（使用 IS-IS 路由 IPv6）、RFC 5304（IS-IS HMAC-MD5 认证）、RFC 5310（IS-IS 通用加密认证），https://www.rfc-editor.org/ ，许可见 RFC 文档版权条款；官方 HTML 快照与 SHA-256 见 [上游原文清单](上游原文/README.md)。
- 取得时间：2026-12-24。
- 核对说明：批次条目将 IS-IS 认证列在 RFC 1142/5308 下；经核对，RFC 5308 是 IPv6 路由扩展，IS-IS 认证规范为 RFC 5304/5310，本页已同时归档并在正文注明；OSPFv3 的认证机制见 RFC 5340 §2.6 与 RFC 7166。
- 适用条件：仅作协议字段与检测观测的静态摘录；不进行报文注入、邻居伪造、路由注入或对第三方网络的探测；实际厂商实现、抓包字段与日志格式写卡时按设备版本核对。
- 证据状态：静态摘录。
