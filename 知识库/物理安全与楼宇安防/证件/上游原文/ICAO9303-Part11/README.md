# ICAO 9303 Part 11 eMRTD 机制与源码摘录（R-DEEP-144）

## 1. 标题与范围

本文对应 [RED-HANDOFF.md](../../../../../RED-HANDOFF.md) 的 R-DEEP-144 行，围绕 ICAO Doc 9303 Part 11 电子机读旅行证件（eMRTD）的安全机制，逐点拆解 `smartcard-go/icao9303` 的静态原文：BAC（Basic Access Control）、PACE（Password Authenticated Connection Establishment）、Secure Messaging、EF/DG 逻辑数据结构、CSCA/DSC 信任链与 Passive Authentication。

范围限定为证件侧协议与数据结构的离线阅读与安全核对，不提供读卡器驱动、证卡克隆、伪造证件或绕过边检的操作步骤；EAC（Extended Access Control，芯片认证与终端认证）在归档实现中未包含，仅标注边界并在核对清单中列出需查证的条款。本文证据状态为 **静态摘录**：仅阅读固定提交源码，未连接任何真实证件、NFC 读卡器或 CSCA 名录，未执行 Go 代码或 `icao9303` CLI。

上游原文与校验清单见 [上游原文/README.md](../README.md)、[SHA256SUMS.txt](../SHA256SUMS.txt) 及下文逐文件相对链接。

## 2. 机制与材料拆解

### 2.1 应用标识符与 EF/DG 清单

[icao9303.go L16-30](icao9303.go#L16-L30) 定义 LDS1 应用 AID 与 7 个常用基本文件标识符；[icao9303.go L32-39](icao9303.go#L32-L39) 给出标准状态码与读取上限 `maxFileSize = 4 << 20`。

摘录（`icao9303.go` L16-30）：

```go
// AID is the ICAO Doc 9303 eMRTD LDS1 application identifier.
var AID = []byte{0xA0, 0x00, 0x00, 0x02, 0x47, 0x10, 0x01}
const (
	FIDCardAccess FileID = 0x011C // MF-resident EF.CardAccess (PACE SecurityInfos)
	FIDCOM        FileID = 0x011E // EF.COM (LDS version and present DG list)
	FIDDG1        FileID = 0x0101 // EF.DG1 (MRZ)
	FIDDG2        FileID = 0x0102 // EF.DG2 (Encoded facial image)
	FIDDG11       FileID = 0x010B // EF.DG11 (Additional personal details)
	FIDDG12       FileID = 0x010C // EF.DG12 (Additional document details)
	FIDSOD        FileID = 0x011D // EF.SOD (Document Security Object, CMS SignedData)
)
```

- `EF.CardAccess`（`0x011C`）驻留主文件 MF，不经安全消息即可读取，承载 PACE 的 DER 编码 `SecurityInfos`；`Card.CardAccess`（[icao9303.go L134-143](icao9303.go#L134-L143)）先尽力 `SelectMF` 再以 `rawCh` 明文读取，注释指出部分卡片拒绝 SELECT MF 但允许直接选择该文件。
- `EF.COM`（`0x011E`）记录 LDS 版本、Unicode 版本与现存 DG 列表；`ParseCOM`（[lds.go L42-63](lds.go#L42-L63)）用 `dgTagToNumber` 将 `0x61..0x70` 映射为 DG1..DG16。
- `Card.readRawOn`（[icao9303.go L236-299](icao9303.go#L236-L299)）先以 `SELECT EF`（`INS=0xA4, P1=0x02`）定位，再读前 8 字节经 `berTLVTotalLen` 解出 BER-TLV 总长度；`statusSecNotSat = 0x6982` 单独映射为 `ErrAuthFailed`，`0x6A82`/`0x6A83` 映射为 `ErrFileNotFound`。偏移大于 `0x7FFF` 时走奇 INS 的 `READ BINARY (0xB1)` 与 tag `0x54` 偏移 DO、响应取 tag `0x53`（`readBinaryChunk`，L301-340），用于大于 32 KiB 的 DG2 人脸文件。

### 2.2 认证方式协商：CAN、MRZ 与 BAC 回退

`AccessKey`（[icao9303.go L44-51](icao9303.go#L44-L51)）接受 6 位 CAN 或 MRZ 字段，并以 `BACOnly` 强制回退；`Card.Authenticate`（[icao9303.go L186-212](icao9303.go#L186-L212)）的决策顺序为：设 `CAN` → `PACE-CAN`；否则若 `!BACOnly` 且 `EF.CardAccess` 宣告支持的 `PACE-ECDH-GM` → `PACE-MRZ`；否则 `AuthenticateBAC`。`Card.Close`（[icao9303.go L74-80](icao9303.go#L74-L80)）清零会话密钥，且不关闭底层传输。

### 2.3 BAC：基于 MRZ 的双向认证（Part 11 §4.3）

[bac.go L19-20](bac.go#L19-L20) 注释明确 `performBAC` 对应 ICAO Doc 9303 Part 11 §4.3，流程分四步：

1. `input.BACKeySeed()` 派生种子，经 `proto.Suite3DES.KDF` 生成 `kEnc`、`kMAC`（[bac.go L22-31](bac.go#L22-L31)）。
2. `GET CHALLENGE`（`INS=0x84, Ne=8`）取 8 字节 `RND.IC`，终端随机生成 8 字节 `RND.IFD` 与 16 字节 `K.IFD`（[bac.go L33-58](bac.go#L33-L58)）。
3. `buildBACMutualAuth`（[bac.go L122-142](bac.go#L122-L142)）拼 `s = RND.IFD || RND.IC || K.IFD`，3DES-CBC 加密得 `E.IFD`，再算 Retail MAC 得 `M.IFD`，组成 40 字节经 `MUTUAL AUTHENTICATE`（`INS=0x82, Ne=40`）发送；卡片返回 32 字节 `eIC` 与 8 字节 `mIC`，用 `subtle.ConstantTimeCompare` 校验 MAC，解密并比对 `r[0:8]==RND.IC`、`r[8:16]==RND.IFD`，取 `K.IC = r[16:32]`（[bac.go L66-101](bac.go#L66-L101)）。
4. 会话密钥由 `K.IFD XOR K.IC` 再 KDF 得到 `ksEnc`/`ksMAC`，`SSC = RND.IC[4:8] || RND.IFD[4:8]`，交给 `newSMSession`（[bac.go L103-119](bac.go#L103-L119)）。

BAC 的信任根只是机器可读区（MRZ）的数字与校验位，防护目标是「未持有证件机读信息者的被动嗅探」，不提供防克隆或防复制能力。

### 2.4 PACE：ECDH-GM 与口令引用（Part 11 §4.4、§4.4.4）

[pace.go L16-22](pace.go#L16-L22) 按 §4.4.4 定义 `PasswordMRZ = 0x01` 与 `PasswordCAN = 0x02`；`ParseCardAccess`（[pace.go L59-106](pace.go#L59-L106)）解析 DER `SecurityInfos SET`，筛 OID 前缀 `0.4.0.127.0.7.2.2.4`，`bestPACE`（[pace.go L108-136](pace.go#L108-L136)）按 AES-256 > AES-192 > AES-128 > 3DES 选择最强且 `version == 2` 的条目。

`performPACE`（[pace.go L138-300](pace.go#L138-L300)）按 §4.4 执行四步 `GENERAL AUTHENTICATE`（`INS=0x86`，外层 `0x7C` 包裹）：

- `MSE:SET AT`（`INS=0x22, P1=0xC1, P2=0xA4`）携带 OID 值 `0x80`、口令引用 `0x83`、曲线参数 `0x84`（L157-175）。
- 第一步 `CLA=0x10` 请求加密随机数 `0x80`，用 `kPI = suite.KDF(secret, KDFCounterPI)` 解密得到 `sInt`（L200-214）。
- 第二步 Generic Mapping：在原始生成元 `G` 上临时 ECDH，取卡片映射公钥 `0x82`，计算 `G' = [sInt]G + [skMap]pkMapIC`，拒绝无穷远点（L216-241）。
- 第三步在 `G'` 上做 ECDH 密钥协商，拒绝卡片回显终端临时公钥（`pkIC == pkPCD`），以 `FixedX` 得共享秘密并派生 `ksEnc`/`ksMAC`（L243-274）。
- 第四步 `CLA=0x00` 用 `paceAuthToken` 计算 `MAC(ksMAC, 7F49[06<oidVal>||86<pk>])`，比对卡片令牌 `0x86`；PACE 的 `SSC` 从全零开始（[pace.go L276-310](pace.go#L276-L310)）。

摘录（`pace.go` L16-22）：

```go
// PasswordRef identifies the PACE password type (ICAO Doc 9303 Part 11 §4.4.4).
type PasswordRef byte

const (
	PasswordMRZ PasswordRef = 0x01
	PasswordCAN PasswordRef = 0x02
)
```

### 2.5 Secure Messaging：DO 封装与 fail-closed（Part 11 §9.8.6）

[sm.go L20-21](sm.go#L20-L21) 声明 `smSession` 实现 ISO/IEC 7816-4 Secure Messaging（§9.8.6）。`wrap`（[sm.go L92-172](sm.go#L92-L172)）先递增 SSC，将 `CLA | 0x0C` 置位；命令数据按 `INS` 奇偶写入 `DO'87`（带 `0x01` 填充指示字节）或 `DO'85`；`DO'97` 承载 Le；按 §9.8.6.1 对 `SSC || pad(CmdHeader) [|| pad(DO'87/DO'85||DO'97)]` 做 ISO 9797-1 Method 2 填充并计算 MAC，写入 `DO'8E`。`unwrap`（[sm.go L174-249](sm.go#L174-L249)）要求同时存在 `DO'99`（2 字节 SW）与 `DO'8E`（8 字节 MAC），恒定时间比对失败或解析出错即调用 `s.fail()` 清零密钥并关闭会话。

### 2.6 CSCA/DSC 信任链与 Passive Authentication（Part 11 §5.2）

[sod.go L22-52](sod.go#L22-L52) 定义 `OIDLDSSecurityObject = 2.23.136.1.1.1` 与 `LDSSecurityObject`（版本、哈希算法、DG 摘要列表、可选 LDS 版本信息）；`ParseSOD`（[sod.go L54-80](sod.go#L54-L80)）先取外层 tag `0x77`，解析 CMS SignedData 并校验内容类型，随后解出 `LDSSecurityObject` 与哈希算法。

`SOD.Verify`（[sod.go L102-164](sod.go#L102-L164)）对应 §5.2：校验 CMS 签名 → 对传入的每个 DG 原文计算摘要并与签名内 `DataGroupHashValues` 恒定时间比对 → 若 `opts.Roots != nil`，把 CMS 内证书作为中间证书池，用 `x509.VerifyOptions` 验证 Document Signer（DSC）证书链至 Country Signing CA（CSCA），`KeyUsages` 为 `ExtKeyUsageAny`。`LoadCSCA`（[sod.go L166-231](sod.go#L166-L231)）从文件或目录加载 PEM/DER CSCA 证书；`VerifyOptions.Roots` 为空时 `ChainVerified` 保持 `false`，即仅验证签名与 DG 摘要而不验证签发国信任链。

信任链语义：CSCA 自签根证书 → DSC 证书 → DSC 对 `EF.SOD` 的 `LDSSecurityObject` 签名 → `EF.SOD` 内 DG 哈希绑定各 DG 内容。修改 DG1/DG2 而未重签 SOD 会在摘要比对处失败；若 CSCA/DSC 私钥泄露或验签方未加载可信 CSCA 列表，被动认证不能发现「整体合法签发」的伪造。EAC 的终端认证与芯片认证不在本上游实现内。

## 3. 检测观测与核对清单

| 观测面 | 信号与日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| PC/SC 与读卡器层 | `pcscd --foreground --debug` 的 APDU：`SELECT AID A0000002471001`、`SELECT EF 011C/011E/0101/0102/011D`、`GET CHALLENGE (0x84)`、`MUTUAL AUTHENTICATE (0x82)`、`MSE:SET AT (0x22)`、`GENERAL AUTHENTICATE (0x86)`、`READ BINARY (0xB0/0xB1)` | 边检自助通道、门禁/考勤读卡、发卡personalization 终端产生同一套 APDU；无业务上下文不能判定越权 | 写卡时核对 |
| 主机事件日志 | Windows `Microsoft-Windows-SmartCard/Card` 的卡插入/ATR/读卡器名字段；Linux `pcscd` 进程与读卡器状态行 | 合法用户登录、驱动重载、读卡器热插拔同样触发 | 写卡时核对 |
| 应用与协议状态 | `AuthMethod()` 返回 `"BAC"` 或 `"PACE-..."`；SW `6982`（安全状态未满足）、`6A82`（文件不存在）、`6282`（EOF）；`VerifyResult.SignatureValid`/`ChainVerified`/`VerifiedDGs` | MRZ 输入错误、卡面污损、卡片不支持 PACE 而产生 `6982`；未提供 CSCA 名录时 `ChainVerified=false` 属配置缺失而非伪造 | 写卡时核对 |
| 认证强度与数据面 | `EF.CardAccess` 中 PACE OID 强度（3DES/AES-128/192/256）、`EF.COM` 的 DG 列表与 `EF.SOD` 的 DG 哈希集合是否一致 | 各国签发机关对可选 DG 的取舍不同，DG 缺失不等于异常 | 写卡时核对 |

核对清单（逐项确认后再写卡）：

1. 读卡器为接触式 NFC（非仅接触式插槽），且 `pcscd` 运行；`EF.CardAccess` 可读是 PACE 协商前提。
2. 区分 `BAC`（MRZ 派生 3DES 会话）与 `PACE`（CAN/MRZ 派生 ECDH 会话），记录实际协商的 OID 与曲线参数 ID。
3. 核对 `EF.SOD` 是否通过 CMS 签名、DG 摘要与 CSCA 链三层验证；`Roots=nil` 时不得把 `SignatureValid=true` 表述为「证件真实」。
4. 归档实现不含 EAC；涉及芯片认证/终端认证条款、证书策略与失效列表时写卡时核对 ICAO Doc 9303 Part 11 原文及签发国规范。
5. 仅对自有测试证件或公开测试向量做静态/隔离环境核对，不针对真实旅客证件与边检系统开展主动读取或绕过测试。

## 4. 来源与许可

- 来源项目：`smartcard-go/icao9303`（纯 Go eMRTD 库与 CLI），<https://github.com/smartcard-go/icao9303>；固定提交 `1dadf77e9f17224abfad7e54cae02a22174c0bd4`（`git clone --depth 1` 取得）；取得时间 2026-12-24；许可 MIT（见 [LICENSE](LICENSE)），许可与署名要求以固定提交原文为准。
- 上游原文归档：[../README.md](../README.md) 与 [../SHA256SUMS.txt](../SHA256SUMS.txt)；本目录 `icao9303.go`、`bac.go`、`pace.go`、`sm.go`、`sod.go`、`lds.go` 均为逐字节未改动原文，文中行号对应上述固定提交。
- 标准依据：ICAO Doc 9303 Part 11（eMRTD 安全机制）；归档实现注释引用的条款为 §4.3（BAC）、§4.4 与 §4.4.4（PACE）、§5.2（Passive Authentication）、§9.8.6 与 §9.8.6.1（Secure Messaging）；ISO/IEC 19794-5 人脸记录头见 `lds.go` L125-141。标准正文未逐字复制，其余条款号写卡时核对。
- 适用条件：本目录第三方原文独立归档，不并入自写 MIT 内容；仅作协议与数据结构静态摘录，不含可执行读卡、认证或证件操作脚本。本文补写部分为项目原创，采用 MIT 许可（见 [本项目自写片段](../../../../参考资料/来源说明/本项目自写片段.md)）。
- 证据状态：**静态摘录**（仅阅读归档源码；未连接证件、读卡器、CSCA 服务，未运行任何程序，未验证真实证件或误报率）。
