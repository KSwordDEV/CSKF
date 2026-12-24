# SNMPv3 USM / VACM 机制与 RFC 3414、3415 原文摘录（R-DEEP-103）

范围：SNMPv3 的 USM（User-based Security Model，RFC 3414）、VACM（View-based Access Control Model，RFC 3415）、`snmpEngineID` 与防重放时间窗，以及与 SNMPv1/v2c 社区串模型的安全边界差异。用于授权资产管理面协议核对；现有读卡见 [SNMP 系统信息读取](../命令卡/SNMP系统信息读取.md)，同目录其他管理面资料见 [管理面与AAA/README.md](README.md)。

## 机制与材料拆解

### 1. RFC 3414：权威引擎、engineID 与三对象状态

- [上游原文/文档/RFC3414.html](上游原文/文档/RFC3414.html) §1.5.1 / §2.2 原文：“Each SNMP engine maintains a value, snmpEngineID, which uniquely identifies the SNMP engine. This value is included in each message sent to/from the SNMP engine that is authoritative... On receipt of a message, an authoritative SNMP engine checks the value to ensure that it is the intended recipient, and a non-authoritative SNMP engine uses the value to ensure that the message is processed using the correct state information.”
- 同节列出每个 SNMP 引擎维护的三个对象：“snmpEngineID, which (at least within an administrative domain) uniquely and unambiguously identifies an SNMP engine.”；“snmpEngineBoots, which is a count of the number of times the SNMP engine has re-booted/re-initialized since snmpEngineID was last configured”；以及 `snmpEngineTime`。
- engineID 参与密钥本地化：USM 的认证/加密密钥由用户口令经 `usmUserAuthKeyChange` / `usmUserPrivKeyChange` 流程与 `snmpEngineID` 绑定，因此同一用户在不同 engineID 的引擎上不能复用同一派生密钥； discovering engineID 的交互由 Report PDU 完成，原文：“The response to this message will be a Report message containing the snmpEngineID of the authoritative SNMP engine as the value of the msgAuthoritativeEngineID field within the msgSecurityParameters”（§4、附录 A.2/A.3 相关段落）。
- [上游原文/net-snmp/snmpv3.c](上游原文/net-snmp/snmpv3.c) 的 `setup_engineID()`（第 445 行起）注释：“Create an snmpEngineID using text and the local IP address.”；文件头部第 88–94 行定义 `engineBoots = 1`、`engineIDType = ENGINEID_TYPE_NETSNMP_RND`、`engineID`、`engineIDLength` 与 `engineIDIsSet`。实现中 `engineIDIsSet = 1` 表示已从配置设定，避免重启后引擎身份变化导致 USM 密钥失效。
- RFC 3414 §3 给出 `UsmSecurityParameters` 序列字段：`msgAuthoritativeEngineID`、`msgAuthoritativeEngineBoots INTEGER (0..2147483647)`、`msgAuthoritativeEngineTime INTEGER (0..2147483647)`、`msgUserName OCTET STRING (SIZE(0..32))`、`msgAuthenticationParameters OCTET STRING`、`msgPrivacyParameters OCTET STRING`。原文对首字段的解释：“The msgAuthoritativeEngineID specifies the snmpEngineID of the authoritative SNMP engine involved in the exchange of the message.”
- 字段审计含义：`msgAuthoritativeEngineBoots` 与 `msgAuthoritativeEngineTime` 构成防重放时间基准；`msgAuthenticationParameters` 承载 HMAC 摘要（12 字节 HMAC-MD5-96 等，视协议而定）；`msgPrivacyParameters` 承载加密盐值（如 DES/CFB 的 salt）。抓包中这些字段明文可见，但摘要与密文不含可直接还原的用户口令。

### 2. RFC 3414：防重放、150 秒时间窗与时间同步

- [上游原文/文档/RFC3414.html](上游原文/文档/RFC3414.html) §2.2.3 原文：“The Time Window is a value that specifies the window of time in which a message generated on behalf of any user is valid. This memo specifies that the same value of the Time Window, 150 seconds, is used for all users.”
- §2.3 原文：“Time synchronization, required by a non-authoritative SNMP engine in order to proceed with authentic communications, has occurred when the non-authoritative SNMP engine has obtained a local notion of the authoritative SNMP engine's values of snmpEngineBoots and snmpEngineTime from the authoritative SNMP engine.” 超出时间窗时返回 `notInTimeWindow`：“If the message is considered to be outside of the Time Window then an error indication (notInTimeWindow) is returned to the calling module.”
- §1.5.2 / §2.2 说明防重放的两层校验：①同一权威引擎内用 `msgAuthoritativeEngineBoots` 与 `msgAuthoritativeEngineTime` 判定消息是否在时间窗内，并用 `msgID`/`request-id` 防复制（“An SNMP engine should perform time synchronization using authenticated messages in order to protect against the possibility of message duplication”）；②`msgAuthoritativeEngineID` 保证发给某权威引擎的消息不能被重放到另一权威引擎。
- [上游原文/net-snmp/snmpusm.h](上游原文/net-snmp/snmpusm.h) 第 32 行：`#define USM_TIME_WINDOW 150`。
- [上游原文/net-snmp/snmpusm.c](上游原文/net-snmp/snmpusm.c) 的 `usm_check_and_update_timeliness()`（第 2747 行起）逐条落地上述判定：本地权威引擎分支比较 `boots_uint == myBoots` 与 `time_difference > USM_TIME_WINDOW`，失败时递增 `STAT_USMSTATSNOTINTIMEWINDOWS` 并返回 `SNMPERR_USM_NOTINTIMEWINDOW`；远程引擎分支还拒绝 `theirBoots > boots_uint` 的回退启动计数，并在合法时调用 `set_enginetime()` 更新对端时间状态。
- 同文件 `usm_check_secLevel_vs_protocols()`（第 1368 行起）与 `usm_generate_out_msg()`（第 1428 行起）、`usm_parse_security_parameters()`（第 2506 行起）负责把 `noAuthNoPriv` / `authNoPriv` / `authPriv` 三个安全级别与用户认证、加密协议能力匹配；三个级别在 RFC 3414 中分别对应无认证无加密、认证不加密、认证且加密。
- RFC 3414 §4 的 engineID 发现流程：非权威引擎可发送 `securityLevel=noAuthNoPriv`、`msgUserName` 零长度、`msgAuthoritativeEngineID` 零长度、`varBindList` 为空的 Request；权威引擎返回 Report PDU，其中 `msgAuthoritativeEngineID` 字段携带自身 `snmpEngineID`。RFC 同节提示无认证 Report PDU 可能被用于放大或拒绝服务，部署时应评估风险，不向外部网络主动发起探测。

### 3. RFC 3415：VACM 分组、安全级别与 MIB 视图

- [上游原文/文档/RFC3415.html](上游原文/文档/RFC3415.html) §2.1 原文：“A group is a set of zero or more <securityModel, securityName> tuples on whose behalf SNMP management objects can be accessed. A group defines the access rights afforded to all securityNames which belong to that group.”；“The Access Control module assumes that the securityName has already been authenticated as needed and provides no further authentication of its own.” 即 USM 负责认证，VACM 只做授权。
- §3.1/§3.2 的 `isAccessAllowed` 判定链：由 `securityModel`、`securityName`、`contextName`、`viewType`（read/write/notify）与 `variableName` 依次查 `vacmSecurityToGroupTable`、`vacmAccessTable`、`vacmViewTreeFamilyTable`。返回码包括 `noSuchSecurityModel`、`noGroupName`、`noAccessEntry`、`noSuchView`、`noSuchContext`；原文示例：“noAccessEntry - no MIB view found because no entry has been configured in the vacmAccessTable for the specified combination of contextName, groupName (from vacmSecurityToGroupTable), securityModel and securityLevel.”
- §3.2 步骤 4 明确视图类型到权限的映射：“If the viewType is 'read', then the read view is used for checking access rights. ... If the viewType is 'write', then the write view is used... If the viewType is 'notify', then the notify view is used...”；空视图（零长度 `viewName`）返回 `noSuchView`。
- 附录 A 默认初始配置中，`noAuthNoPriv` 仅映射到 `<restricted>` 只读视图，`authNoPriv` 与 `authPriv` 才映射到 `<internet>` 读写通知视图；示例片段：“vacmAccessSecurityLevel noAuthNoPriv / vacmAccessReadViewName 'restricted' / vacmAccessWriteViewName ''”与“vacmAccessSecurityLevel authNoPriv / vacmAccessReadViewName 'internet' / vacmAccessWriteViewName 'internet'”。因此把用户降到 `noAuthNoPriv` 同时影响认证与可见 MIB 范围。
- RFC 3415 §3.2 给出 `isAccessAllowed` 的输入参数清单：`securityModel`、`securityName`、`securityLevel`、`viewType`（read/write/notify）、`contextName`、`variableName`；返回 `statusInformation` 包括 `accessAllowed`、`notInView`、`noSuchSecurityModel`、`noGroupName`、`noAccessEntry`、`noSuchView`、`noSuchContext` 等。把该返回码映射到设备日志可区分“认证通过但视图不允许”与“认证失败”。
- 同节说明 `vacmViewTreeFamilyTable` 的匹配与冲突处理：条目以 `vacmViewTreeFamilySubtree` 和 `vacmViewTreeFamilyMask` 决定 OID 子树的包含/排除；“if wildcarding is specified with the value of vacmViewTreeFamilyMask, then the lexicographically greatest instance of vacmViewTreeFamilyType determines the inclusion or exclusion.” 因此同一视图内既有 `included` 又有 `excluded` 条目时，需按最长/字典序最大匹配结果判断最终权限。
- [上游原文/net-snmp/vacm.c](上游原文/net-snmp/vacm.c) 中 `netsnmp_view_subtree_check()`（第 646 行）、`netsnmp_view_get()`（第 529 行）与 `netsnmp_vacm_simple_usm_add()`（第 1287 行）实现视图子树匹配与简化 USM 授权条目维护；`vacmViewTreeFamilyMask` 决定 OID 子树的包含/排除粒度。

### 4. 与 SNMPv1 / v2c 的安全模型差异

| 维度 | SNMPv1 / v2c | SNMPv3（USM + VACM） |
| --- | --- | --- |
| 身份与凭据 | 明文社区串随报文传输，无用户概念（`public`/`private` 类默认值属高危） | `securityName` + 认证/加密密钥；口令经 engineID 本地化，不直接上线路 |
| 认证与机密性 | 无认证、无加密；v2c 的 `GETBULK` 仅提升读取效率 | `noAuthNoPriv` / `authNoPriv` / `authPriv` 三级；RFC 3414 定义 HMAC-MD5-96/SHA 与 DES 等原型算法，现代实现应优先选择设备上可用的 SHA/AES 套件 |
| 访问控制 | 社区串与 MIB 视图的厂商本地映射，非 RFC 3415 统一模型 | VACM 三表按 `(securityModel, securityName, context, securityLevel)` 决定 read/write/notify 视图 |
| 抗重放 | 无时间窗校验 | `snmpEngineBoots` + `snmpEngineTime` + 150 秒 Time Window，越窗返回 `notInTimeWindow` |
| 审计口径 | 仅能按来源 IP 与社区串使用轨迹推断 | 可按用户名、安全级别、engineID 与 VACM 拒绝码核对 |

注：RFC 3414/3415 为 2002 年标准，其示例算法（MD5/DES）仅作协议机制说明；实际部署按设备支持与现行安全基线选择 SHA-2/AES 并实现密钥轮换，本文不给出具体口令或社区串。

### 5. 密钥本地化与 KeyChange 审计边界

- RFC 3414 附录 A.2“Password to Key Algorithm”给出从口令派生认证/加密密钥的示例流程，附录 A.3 给出 MD5 与 SHA 的样例结果；这些示例值仅用于协议一致性验证，不可作为设备凭据使用。
- 同文 `usmUserAuthKeyChange` / `usmUserOwnAuthKeyChange` 与 `usmUserPrivKeyChange` / `usmUserOwnPrivKeyChange` 定义密钥更新对象；`usmUserOwn*` 仅允许原本掌握旧密钥的主体修改自身密钥，可避免明文口令在管理通道上传输。
- [上游原文/net-snmp/snmpusm.c](上游原文/net-snmp/snmpusm.c) 的 `usm_set_priv_key()`（第 817 行）与 `usm_build_user()`（第 3603 行）体现本地用户密钥的加载与组装路径。审计重点不是读取密钥内容，而是确认配置中未出现共享明文口令、未使用默认用户/口令，以及 keyChange 操作是否有对应授权记录。
- 引擎重启与密钥关系：`snmpEngineBoots` 从 `snmpEngineID` 配置时起计数；若设备更换或重置 engineID，本地化密钥需重新配置，应记录为配置变更事件而不是直接判为账号被清除。

## 检测观测与核对清单

- 信号：设备仍启用 SNMPv1/v2c 或默认社区串；SNMPv3 用户被降级为 `noAuthNoPriv`；VACM 写入视图从空变为 `internet`；同一 `snmpEngineID` 在短时间内出现大量 `notInTimeWindow`；`snmpEngineBoots` 异常增长（重启/重置迹象）；来自非管理网段的 UDP/161 扫描与批量 `system` 子树读取。
- 日志与事件字段：优先核对设备 SNMP 认证失败、`notInTimeWindow`/`usmStatsNotInTimeWindows`、`authorizationError`/`noAccessEntry`、engineID/引擎重启记录与配置变更审计；具体字段名与 SIEM 映射写卡时核对。
- 核对顺序：①采集 `<DEVICE_IP>`、`<SNMP_VERSION>`、`<SECURITY_LEVEL>`、`<ENGINE_ID>`、`<ENGINE_BOOTS>`、`<VACM_GROUP>`；②确认 v1/v2c 是否已关闭或限制到管理 ACL；③核对 v3 用户安全级别、认证/加密协议与 VACM 读写视图；④核对 `usmStatsNotInTimeWindows` 等非权威引擎统计与来源地址。

| 核对项 | 只读证据 | 需关联判断 |
| --- | --- | --- |
| 协议版本 | 设备运行配置中 `snmp-server` / `snmpd.conf` 版本开关 | v1/v2c 是否仍对非管理网段开放 |
| 用户安全级别 | SNMPv3 用户表（用户名、认证/加密协议、级别） | 是否存在 `noAuthNoPriv` 或弱 MD5/DES 用户 |
| 引擎身份 | `snmpEngineID`、`snmpEngineBoots`、`snmpEngineTime` | 引擎重启/重置是否导致密钥本地化失效 |
| VACM 授权 | `vacmSecurityToGroupTable`、`vacmAccessTable`、`vacmViewTreeFamilyTable` | 写视图是否覆盖不应修改的 MIB 子树 |
| 统计与拒绝 | `usmStatsNotInTimeWindows`、`usmStatsWrongDigests`、`authorizationError` | 来源地址、时间窗异常与管理员操作是否吻合 |

- 误报边界一：150 秒时间窗导致的 `notInTimeWindow` 可能来自网络延迟、时钟/引擎重启或合法管理端时间同步失败，不等于攻击；需结合 `snmpEngineBoots` 与来源 IP 判断。
- 误报边界二：engineID 变更会使已本地化的 USM 用户密钥失效，表现为认证失败而非账号被删除。
- 误报边界三：SNMPv3 `noAuthNoPriv` 仍可做只读查询，不能把“已启用 v3”直接等同于“已启用认证与加密”。
- 权限/检测映射：ATT&CK ID 写卡时核对（本批仅做协议机制与 RFC 原文核对，未逐条映射 technique ID）。

## 来源与许可

- 来源：IETF RFC 3414《User-based Security Model (USM) for version 3 of the Simple Network Management Protocol (SNMPv3)》（Blumenthal & Wijnen，2002-12，Standards Track）与 RFC 3415《View-based Access Control Model (VACM) for the Simple Network Management Protocol (SNMP)》（Wijnen et al.，2002-12，Standards Track），官方 HTML 快照存于 [上游原文/文档/RFC3414.html](上游原文/文档/RFC3414.html)、[上游原文/文档/RFC3415.html](上游原文/文档/RFC3415.html)，版权归 IETF / The Internet Society，独立归档，不并入自写 MIT 内容。
- 来源：net-snmp（https://github.com/net-snmp/net-snmp），固定提交 `8b28ce6bb7b9a4f3ad2e821e4fc7dce420f14ab1`，库内 [上游原文/net-snmp/COPYING](上游原文/net-snmp/COPYING)（多段版权声明，BSD-like 等），独立归档，不并入自写 MIT 内容；目录总说明见 [上游原文/README.md](上游原文/README.md)。
- 取得时间：2026-12-24。
- 适用条件：仅用于授权资产管理面协议与授权模型核对；RFC 示例算法（MD5/DES）不代表当前推荐配置，实际密码套件写卡时按设备版本核对。
- 证据状态：静态摘录。
