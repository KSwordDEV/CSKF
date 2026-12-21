# 拆解注释 03：黄金/白银票据（Rubeus `ForgeTicket` 与 impacket `ticketer.py`）

- 上游位置：`上游原文/rubeus/Rubeus/lib/ForgeTicket.cs:17-1010`、`上游原文/rubeus/Rubeus/Commands/Golden.cs:394-438`、`上游原文/rubeus/Rubeus/Commands/Silver.cs:234-512`、`上游原文/impacket/examples/ticketer.py:108-1050`、`上游原文/impacket/examples/secretsdump.py:22-360`
- 对应原文：[ForgeTicket.cs](../上游原文/rubeus/Rubeus/lib/ForgeTicket.cs)、[Golden.cs](../上游原文/rubeus/Rubeus/Commands/Golden.cs)、[Silver.cs](../上游原文/rubeus/Rubeus/Commands/Silver.cs)、[ticketer.py](../上游原文/impacket/examples/ticketer.py)、[secretsdump.py](../上游原文/impacket/examples/secretsdump.py)、[EncTicketPart.cs](../上游原文/rubeus/Rubeus/lib/krb_structures/EncTicketPart.cs)、[PACTYPE.cs](../上游原文/rubeus/Rubeus/lib/krb_structures/pac/PACTYPE.cs)
- 固定提交：Rubeus `74215f68ea70bd6a66c008da91bf5fe21d20b154`；impacket `0b1d15555abfcc71c9990b84e7a50d5008488107`
- 代码围栏说明：代码块为摘录或行号摘要，`// 原文：` 行指向原文与行范围。
- 为什么拿它当样例：它是"密钥 → 票据"的离线合成器，协议字段（`EncTicketPart`、PAC、校验和、加密 usage）在这里全部显式出现，是理解票据结构与 PAC 校验的最好样本。

## 1. 入口：一份密钥伪造一张票据

```csharp
// 原文：上游原文/rubeus/Rubeus/Commands/Golden.cs:394-438
// 摘要：ForgeTickets.ForgeTicket(...) call；sname = String.Format("krbtgt/{0}", domain)  (:396)
```

【注】黄金票据的 `sname` 固定为 `krbtgt/<DOMAIN>`，`serviceKey` 传 krbtgt 的密钥（NT 哈希或 AES key），`krbKey` 同样传 krbtgt 密钥（让它能算出正确的 KDC 校验和）。白银票据则传目标 SPN 与服务账户密钥：

```csharp
// 原文：上游原文/rubeus/Rubeus/Commands/Silver.cs:234-238 与 :464-512
// 摘要：/service 必填（:234-238）；ForgeTicket 调用（:464-512）；/s4uproxytarget :424-426；/s4utransitedservices :428-430
```

【注】银票据的 `sname` 就是 `service` 的值。若未给 `krbKey`，`kdcSig` 与 `fullPacSig` 只能用空/不可用的密钥，服务端 PAC 校验会失败——这解释了"银票据在现代 DC 上越来越不灵"。

## 2. `KERB_VALIDATION_INFO`：PAC 里写什么

```csharp
// 原文：上游原文/rubeus/Rubeus/lib/ForgeTicket.cs:89-117
// kvi = Ndr._KERB_VALIDATION_INFO.CreateDefault()  (:89)
// EffectiveName = user (:90)；UserId = 500 (:106)；PrimaryGroupId = 513 (:107)
// 默认组 520 / 512 / 513 / 519 / 518 (:110-117)
```

【注】`UserId=500` 是 Administrator 的 RID；`PrimaryGroupId=513` 是 Domain Users；默认组里 512=Domain Admins、519=Enterprise Admins、518=Schema Admins、520=Group Policy Creator Owners。这些 ID 进入 `PAC_LOGON_INFO` 后由服务/DC 读作"用户所属组"，也是事件 4624 里 `Transmitted Services` 之外的审计差异所在。若给 `/ldap`，代码会查真实用户并覆盖这些字段（`:194-511`），使票据更"合理"。`uac` 的逐位映射在 `:223-317`。

## 3. 签名：谁能算出哪个校验和

```csharp
// 原文：上游原文/rubeus/Rubeus/lib/ForgeTicket.cs:715-742
// RC4   : KERB_CHECKSUM_HMAC_MD5，长 16  (:719-729)
// AES256: HMAC_SHA1_96_AES256，长 12  (:730-737)
// 其他 etype 直接报错返回 (:738-742)
```

【注】校验和长度随 etype 变（RC4 16 字节、AES 12 字节），写入 `PAC_SIGNATURE_DATA`（`SignatureData.cs:9`）。`krbKey` 被指定时 kdc/full 校验算法改用它（`:745-759`）。

```csharp
// 原文：上游原文/rubeus/Rubeus/lib/ForgeTicket.cs:919-964
// 摘要：先以临时 PACTYPE 算 full-pac 签名（:919-927）；
//       ptBytes = PACTYPE 编码（:928）；svrSig = checksum(serviceKey, ptBytes)（:932）；
//       kdcSig = checksum(krbKey, svrSig)（:933）；重建 PAC 写入这两签名（:936-961）；
//       decTicketPart.SetPac(pt)（:964）
```

【注】关键在 `:933`：KDC 校验和是对 `svrSig`（而非 PAC 全文）再做的 HMAC，密钥是 **krbtgt**。因此只有服务密钥的白银票据无法在这条上正确——检测侧对应"缺 4769 的 4624 / 服务端 Kerberos 错误事件"。`PAC_FULL_CHECKSUM`（`:919-927`）则用 krbtgt 覆盖"票据+ PAC"，是 2012+ 的票据签名。

## 4. 加密票据与组装

```csharp
// 原文：上游原文/rubeus/Rubeus/lib/ForgeTicket.cs:967-983
// encTicketData = EncTicketPart 编码；
// Crypto.KerberosEncrypt(etype, KRB_KEY_USAGE_AS_REP_TGS_REP, serviceKey, encTicketData)  (:970)
// ticket.enc_part = EncryptedData(etype, encTicketPart, 3)（kvno；RODC 左移 16 位，:974-983）
```

【注】加密 usage=3（AS-REP 与 TGS-REP 的票据 enc-part）。`EncTicketPart` 的构造在 `:818-840`：`new EncTicketPart(randKeyBytes, etype, cRealm.ToUpperInvariant(), cName, flags, cn.ClientId)`，并填 `authtime/starttime/endtime/renew_till`。`flags` 默认 `forwardable|renewable|pre_authent`（`:36`）；`S4U` 委派标记在 `:812-816` 加入。`KrbCredInfo` 填在 `:987-1010`，最终产出一个 `.kirbi`（`KRB_CRED`）。

## 5. impacket `ticketer.py` 对照

```python
# 原文：上游原文/impacket/examples/ticketer.py:108 / :158 / :252 / :396 / :546 / :958 / :1034
# __init__: self.__service = 'krbtgt'（:108，默认黄金票据）
# createBasicValidationInfo (:158) → createBasicPac (:252) → createBasicTicket (:396)
# signEncryptTicket (:958)：PAC 校验和 + 票据加密；saveTicket (:1034) 写 .ccache
# getKerberosS4U2SelfU2U (:546)：-request 时用 S4U2Self 拿真实 PAC 再改
```

【注】`ticketer.py:21-31` 的用法注释说明 `-nthash`（RC4 密钥）与 `-aesKey`（AES128/256 密钥）两条路线；两者都缺时用 `-request`。`secretsdump.py` 提供拿到 krbtgt 密钥的 DCSync 路径：文件头注释 `:22` 提及 `[MS-DRDS] DRSGetNCChanges()`，`NTDSHashes` 类在 `:333`，`DRSUAPI` 在 `:350`/`:360` 附近——它产生的 4662 复制权限访问是黄金票据的前置信号。

## 6. 逐条对照：前提、失败条件与检测

| 观察 | 代码位置 | 含义 / 日志线索 |
| --- | --- | --- |
| 需要 krbtgt 密钥 | `Golden.cs:394-438`；`ticketer.py:108` | 通常来自 DCSync/`ntds.dit`；产生 4662（复制权限 GUID） |
| 银票据需要服务密钥 | `Silver.cs:464-512` | 服务账户口令或哈希 |
| etype 仅 rc4_hmac / aes256 | `ForgeTicket.cs:738-742` | AES128 走不了 forge 路径 |
| KDC 校验和需 krbtgt | `ForgeTicket.cs:932-933` | 缺 krbtgt 时银票据被服务/PAC 校验拒 |
| 黄金票据不产生 4768 | `Golden.cs` 全程无 AS-REQ | 4769 缺前置 4768 |
| 银票据不产生 4769 | `Silver.cs` 无 TGS-REQ | 4624（Type 3 Kerberos）缺对应 4769 |
| `renew_till`/时间窗 | `ForgeTicket.cs:823-840` | 异常有效期/无 renew_till 的票据 |
| kvno | `ForgeTicket.cs:974-983` | kvno 不匹配密钥版本会解密失败 |

## 出处

- 机制见 [机制与源码拆解 第 4 节](../机制与源码拆解.md)；检测见 [检测映射.md](../检测映射.md)。
- 协议原文：`上游原文/rfc/rfc4120.txt`（§5.3 Ticket、§5.2.6 AuthorizationData）。
- 许可见 [上游原文/README.md](../上游原文/README.md)。
