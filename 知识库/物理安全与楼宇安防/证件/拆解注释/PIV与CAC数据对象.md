# PIV/CAC 数据对象与只读枚举拆解注释（R-DEEP-145）

## 1. 标题与范围

本文对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 的 R-DEEP-145 行，拆解 FIPS 201-2 与 NIST SP 800-73（PIV）数据对象及 CAC 卡片标签差异，并说明 PC/SC 与 PIV 槽位只读枚举的边界。配套命令卡见 [PIV只读枚举](../../命令卡/PIV只读枚举.md)；签名侧路径关联库内 [Cosign 制品签名与验证](../../../供应链/构建与发布信任链/Cosign制品签名与验证/README.md)（`pkg/cosign/pivkey/pivkey.go` 使用 PIV 9A 槽位私钥签名，本文只补证件侧数据对象）。

证据状态：**文档核对**。对照 OpenSC 固定提交源码逐行核对对象 OID、tag、容器 ID、访问标志与 `GET DATA` APDU，未在真实卡片、PC/SC 读卡器或 PKCS#11 环境运行；仅允许在自有测试卡上按命令卡做只读枚举，不触碰真实政府/企业发证卡。原文归档见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 2. 机制与材料拆解

### 2.1 数据对象表：OID、tag、容器 ID 与访问标志

[card-piv.c L653-670](上游原文/OpenSC/src/libopensc/card-piv.c#L653-L670) 定义对象类型与策略标志：`PIV_OBJECT_TYPE_CERT (0x01)`、`PIV_OBJECT_TYPE_PUBKEY (0x02)`、`PIV_OBJECT_NOT_PRESENT (0x04)`、`PIV_OBJECT_TYPE_CVC (0x08)`、`PIV_OBJECT_NEEDS_PIN (0x10)`、`PIV_OBJECT_NEEDS_VCI (0x20)`。注释指出 SP 800-73-4 要求非接触式接口对带 `NEEDS_VCI` 的对象进行虚拟接触百分比（VCI）校验。

[card-piv.c L673-709](上游原文/OpenSC/src/libopensc/card-piv.c#L673-L709) 的 `piv_objects[]` 是核心映射表，逐项给出对象名、响应 tag、`2.16.840.1.101.3.7.*` OID、3 字节数据对象 tag、2 字节容器 ID 与标志。摘录关键 5 项：

```c
	{ PIV_OBJ_CCC, "Card Capability Container",
			SC_ASN1_APP | 0x13,
			"2.16.840.1.101.3.7.1.219.0", 3, {0x5F, 0xC1, 0x07}, {0xDB, 0x00}, PIV_OBJECT_NEEDS_VCI},
	{ PIV_OBJ_CHUI, "Card Holder Unique Identifier",
			SC_ASN1_APP | 0x13,
			"2.16.840.1.101.3.7.2.48.0", 3, {0x5F, 0xC1, 0x02}, {0x30, 0x00}, 0},
	{ PIV_OBJ_X509_PIV_AUTH, "X.509 Certificate for PIV Authentication",
			SC_ASN1_APP | 0x13,
			"2.16.840.1.101.3.7.2.1.1", 3, {0x5F, 0xC1, 0x05}, {0x01, 0x01}, PIV_OBJECT_TYPE_CERT | PIV_OBJECT_NEEDS_VCI} ,
	{ PIV_OBJ_X509_DS, "X.509 Certificate for Digital Signature",
			SC_ASN1_APP | 0x13,
			"2.16.840.1.101.3.7.2.1.0", 3, {0x5F, 0xC1, 0x0A}, {0x01, 0x00}, PIV_OBJECT_TYPE_CERT | PIV_OBJECT_NEEDS_VCI},
	{ PIV_OBJ_X509_KM, "X.509 Certificate for Key Management",
			SC_ASN1_APP | 0x13,
			"2.16.840.1.101.3.7.2.1.2", 3, {0x5F, 0xC1, 0x0B}, {0x01, 0x02}, PIV_OBJECT_TYPE_CERT},
	{ PIV_OBJ_X509_CARD_AUTH, "X.509 Certificate for Card Authentication",
			SC_ASN1_APP | 0x13,
			"2.16.840.1.101.3.7.2.5.0", 3, {0x5F, 0xC1, 0x01}, {0x05, 0x00}, PIV_OBJECT_TYPE_CERT},
```

- `CHUID`（`0x5FC102`，容器 `3000`）标志为 `0`：默认策略下无需 PIN/VCI 即可读，内含 FASC-N、GUID、签发机关与有效期；[pkcs15-piv.c L696-709](上游原文/OpenSC/src/libopensc/pkcs15-piv.c#L696-L709) 明确注释「`We will use the FASC-N from the CHUID` / `Note we are not verifying CHUID, belongs to this card`」，即读到的 FASC-N 仅是卡片自报字段，未做密码学校验。
- 四类证书分别绑定槽位 `9A`（PIV Authentication，容器 `0101`）、`9C`（Digital Signature，`0100`）、`9D`（Key Management，`0102`）、`9E`（Card Authentication，`0500`）；`CHF`（指纹，`5FC103`）、`PI`（`5FC109`）、`CHFI`（人脸，`5FC108`）同时带 `PIV_OBJECT_NEEDS_PIN | PIV_OBJECT_NEEDS_VCI`，属敏感生物特征对象，只读枚举不得绕过 PIN 访问。
- `Discovery Object`（`7E`，容器 `6050`）与 `Key History Object`（`5FC10C`，容器 `6060`）用于能力发现与历史证书列表；[card-piv.c L711-809](上游原文/OpenSC/src/libopensc/card-piv.c#L711-L809) 继续列出 SP 800-73-3 新增的 20 个退役密钥管理证书（`2.16.840.1.101.3.7.2.16.<n>`，tag `5FC10D..5FC123`）。

### 2.2 PKCS#15 视图：容器 ID 与私有标志

[sc_pkcs15emu_piv_init（pkcs15-piv.c L273-308）](上游原文/OpenSC/src/libopensc/pkcs15-piv.c#L273-L308) 把同一批对象映射为 PKCS#15 数据对象，给出容器 ID 字符串与 `SC_PKCS15_CO_FLAG_PRIVATE` 标志：

```c
	{"02", "Card Holder Unique Identifier",
			"2.16.840.1.101.3.7.2.48.0", NULL, "3000", 0},
	{"04", "X.509 Certificate for PIV Authentication",
			"2.16.840.1.101.3.7.2.1.1", NULL, "0101", 0},
	{"05", "Cardholder Fingerprints",
			"2.16.840.1.101.3.7.2.96.16", "01", "6010", SC_PKCS15_CO_FLAG_PRIVATE},
```

`pkcs15-piv.c` L457-474 与 L574-591 对应 4 个密钥槽位：`9A06`（`PIV_9A_KEY`，私钥私有标志）、`9C06`（`PIV_9C_KEY`，签名 PIN 与 user consent）、`9D06`（`PIV_9D_KEY`，管理密钥用途）、`9E06`（`PIV_9E_KEY`，注释 `no pin, and avail in wireless`，非接触式无 PIN 可用）。Cosign PIV 签名依赖的私钥即位于 `9A` 槽；只读枚举只列证书与对象，不导出私钥。

### 2.3 GET DATA 的 APDU 组装与标签校验

[piv_get_data（card-piv.c L3100-3209）](上游原文/OpenSC/src/libopensc/card-piv.c#L3100-L3209) 在 `sc_lock` 事务内以 `sc_asn1_put_tag(0x5c, piv_objects[enumtag].tag_value, ...)` 编码数据对象 tag，随后调用 `piv_general_io(card, 0xCB, 0x3F, 0xFF, tagbuf, ...)`，即 ISO/IEC 7816-4 的 `GET DATA`（`INS=0xCB, P1=0x3F, P2=0xFF`），命令数据为 `5C 03 <tag>`。返回后 `sc_asn1_read_tag` 校验响应标签是否等于 `piv_objects[enumtag].resp_tag`（`SC_ASN1_APP | 0x13` 即 `53`，Discovery 为 `7E`），不符则返回 `SC_ERROR_FILE_NOT_FOUND`。L3149-3168 的 `ENABLE_PIV_SM` 分支说明：接触式读卡器在默认策略下允许非敏感对象明文读取；带 `PIV_OBJECT_NEEDS_PIN` 的对象或非接触式场景不允许该明文回退。

### 2.4 CAC 差异：TLV 文件与 READ FILE

[card-cac.c L2、L57-104](上游原文/OpenSC/src/libopensc/card-cac.c#L57-L104) 开头注明 `Support for CAC from NIST SP800-73`，与 PIV 共用 SP 800-73 体系但卡片文件系统不同：`CAC_INS_READ_FILE = 0x52`（读 TL 或 V 文件）、`CAC_INS_GET_ACR = 0x4c`、`CAC_INS_GET_PROPERTIES = 0x56`，`CAC_FILE_TAG = 1`、`CAC_FILE_VALUE = 2`，`CAC_MAX_CHUNK_SIZE = 240`。CAC 标签 `CAC_TAG_CERTIFICATE 0x70`、`CAC_TAG_CERTINFO 0x71`、`CAC_TAG_MSCUID 0x72`、`CAC_TAG_CUID 0xF0`、`CAC_TAG_CC_VERSION_NUMBER 0xF1`、`CAC_TAG_ACCESS_CONTROL 0xF6`；CCC（Card Capability Container）经 `CAC_TAG_APPLET_ENTRY 0x93`、`CAC_TAG_APPLET_AID 0x92` 给出各 applet 与对象入口。因此 CAC 的只读枚举不能照搬 PIV 的 `GET DATA 0xCB` 对象 tag，需先按 SP 800-73 Part 2 的 CCC/TLV 结构发现 applet。

## 3. 检测观测与核对清单

| 观测面 | 信号与日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| PC/SC 与 APDU | `00:CB:3F:FF:05:5C:03:5F:C1:02`（CHUID）、`5F:C1:05`（PIV Auth 证书）、`5F:C1:0A`/`0B`/`0C:01`（9C/9D/9E 证书）；CAC 侧 `INS=0x52` 分段读 TL/V 文件 | 合法登录、Windows Hello for Business、PAM 认证、Cosign PIV 签名都会发相同 `GET DATA`；不能仅凭 APDU 判定凭证窃取 | 写卡时核对 |
| 操作系统日志 | Windows `Microsoft-Windows-SmartCard/Card` 插入/ATR/读卡器名；`Microsoft-Windows-SmartCard-TPM` 相关服务事件；Linux `pcscd` 调试输出与 `opensc` 应用日志 | 读卡器热插拔、驱动重启与正常登录产生同类事件 | 写卡时核对 |
| 卡侧访问控制与失败码 | `6982`（安全状态未满足，常因 VCI/PIN 未满足）、`6A82`（对象不存在）、`6A88`（数据对象不存在，写卡时核对）；`piv_get_data` 将响应 tag 不符映射为 `SC_ERROR_FILE_NOT_FOUND` | 卡片不支持 SP 800-73-4 或禁用非接触式证书明文读取时，`NEEDS_VCI`/`NEEDS_PIN` 字段按版本变化，需按卡片 CCC 核对 | 写卡时核对 |
| 敏感对象边界 | `CHF 5FC103`、`PI 5FC109`、`CHFI 5FC108` 与 `CHUID 5FC102` 的读取请求是否越权或连续高分贝枚举 | 自有测试卡上的合规只读枚举与批量探测在 APDU 层面相似，须结合授权范围与读卡进程上下文判断 | 写卡时核对 |

核对清单：

1. 确认卡片类型为 PIV（FIPS 201-2 / SP 800-73）还是 CAC；CAC 与 PIV 的读取指令不同，不混用对象 tag。
2. 只读枚举前核对卡片 `CCC` 与 `Discovery Object`，记录卡片支持的协议、VCI 策略与已存在证书槽位，不尝试 PIN 验证或解锁。
3. 区分 `CHUID` 自报字段与经过验证的证书链；`pkcs15-piv.c` L696-697 明确指出未验证 CHUID 归属，不能作为身份真伪结论。
4. 不读取或导出 `CHF`/`PI`/`CHFI` 生物特征对象与私钥；仅在自有测试卡验证只读命令，不针对他人证件做批量枚举或克隆。
5. 记录 SP 800-73 与 FIPS 201-2 的具体修订版、卡片固件版本与读卡器型号；条款号与失败码在写卡时核对标准原文。

## 4. 来源与许可

- 来源项目：`OpenSC/OpenSC`，<https://github.com/OpenSC/OpenSC>；固定提交 `c86fbc11451738020ad0e9bb3a088df9fc1dd231`（`git clone --depth 1` 取得）；取得时间 2026-12-24；许可 LGPL-2.1-or-later（含 OpenSSL 例外，见 [COPYING](上游原文/OpenSC/COPYING)）。
- 上游原文归档：[上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)；归档 5 个文件，文中行号对应上述固定提交。
- 标准依据：FIPS 201-2（PIV 凭证标准）、NIST SP 800-73（PIV 数据对象与接口，含 Part 2 的 CCC/TLV 结构）与 NIST SP 800-78（密码算法）；标准正文未逐字复制，条款号与算法参数写卡时核对。Cosign PIV 签名路径见 [Cosign制品签名与验证/README.md](../../../供应链/构建与发布信任链/Cosign制品签名与验证/README.md)。
- 适用条件：第三方原文独立归档，不并入自写 MIT 内容；仅用于自有测试卡的静态拆解与只读枚举设计，不含 PIN 绕过、私钥导出或真实证件操作。本文补写部分为项目原创，采用 MIT 许可（见 [本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)）。
- 证据状态：**文档核对**（仅对照固定提交源码核对字段与 APDU，未在真实卡片或 PC/SC 读卡器执行任何命令）。
