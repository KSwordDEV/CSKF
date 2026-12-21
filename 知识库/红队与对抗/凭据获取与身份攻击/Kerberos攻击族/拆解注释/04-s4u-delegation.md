# 拆解注释 04：S4U2Self / S4U2Proxy 与委派（Rubeus `S4U` 与 impacket `getST.py`）

- 上游位置：`上游原文/rubeus/Rubeus/lib/S4U.cs:9-600`、`上游原文/rubeus/Rubeus/lib/krb_structures/TGS_REQ.cs:24-396`、`上游原文/impacket/examples/getST.py:268-520`、`上游原文/impacket/examples/getPac.py:53-198`
- 对应原文：[S4U.cs](../上游原文/rubeus/Rubeus/lib/S4U.cs)、[TGS_REQ.cs](../上游原文/rubeus/Rubeus/lib/krb_structures/TGS_REQ.cs)、[getST.py](../上游原文/impacket/examples/getST.py)、[getPac.py](../上游原文/impacket/examples/getPac.py)、[PA_PAC_OPTIONS.cs](../上游原文/rubeus/Rubeus/lib/krb_structures/PA_PAC_OPTIONS.cs)
- 固定提交：Rubeus `74215f68ea70bd6a66c008da91bf5fe21d20b154`；impacket `0b1d15555abfcc71c9990b84e7a50d5008488107`
- 代码围栏说明：代码块为摘录或行号摘要，`// 原文：` 行指向原文与行范围。
- 为什么拿它当样例：S4U 是"一条 4769 里的秘密"——请求看起来完全合法，字段里却有 `PA-FOR-USER`、`constrained-delegation`、`PA-PAC-OPTIONS` 的痕迹，理解它才能把日志字段读对。

## 1. 两个请求的分工

| 步骤 | 请求 | 关键输入 | 代码 |
| --- | --- | --- | --- |
| S4U2Self | TGS-REQ，`sname`=服务自己，`padata` 加 `PA-FOR-USER` | 服务 TGT、目标用户（可无其口令） | `S4U.cs:440-600`；`getST.py:404-520` |
| S4U2Proxy | TGS-REQ，`kdc-options` 置 `constrained-delegation`，`additional-tickets` 放 S4U2Self 票据 | S4U2Self 票据、目标 SPN | `S4U.cs:90-438`；`getST.py:268-355` |

## 2. Rubeus `S4U.Execute` 的分派

```csharp
// 原文：上游原文/rubeus/Rubeus/lib/S4U.cs:11-85
// Execute(...) 先 Ask.TGT（:14），再调重载（:30）：
//   tgs 非空 → 直接 S4U2Proxy（:45-49）
//   targetUser → S4U2Self（:75），成功且 targetSPN 非空 → S4U2Proxy（:82-85）
//   失败打印 "S4U2Self failed..."（:78）
```

【注】`tgs` 参数允许"用已有票据直接做 S4U2Proxy"，配合 `/bronzebit` 时绕过"票据不可转发"的限制（见 §4）。

## 3. S4U2Proxy 的请求体

```csharp
// 原文：上游原文/rubeus/Rubeus/lib/S4U.cs:107-135
// 从 kirbi 取 userName / domain / ticket / clientKey / etype  (:107-111)
// TGS_REQ s4u2proxyReq = new TGS_REQ(!opsec)  (:114)
// kdcOptions |= CONSTRAINED_DELEGATION        (:116)
// sname 按目标 SPN 拆为 NT_SRV_INST           (:120-127)
// etypes = AES128 / AES256 / RC4              (:130-132)
// additional_tickets.Add(tgs.tickets[0])      (:135)
```

【注】`additional_tickets` 是 S4U2Proxy 的"证据票"：KDC 会检查它是否由该服务为某用户签发、是否 `forwardable`、以及目标 SPN 是否在服务的 `msDS-AllowedToDelegateTo`（或 RBCD 的 `msDS-AllowedToActOnBehalfOfOtherIdentity`）内。这就是 `KDC_ERR_BADOPTION` 的来源。

```csharp
// 原文：上游原文/rubeus/Rubeus/lib/S4U.cs:141-198
// /opsec 分支：去 RENEWABLEOK（:144）、加 CANONICALIZE（:145）、till=now+15min（:148-150）
// 追加老 etype（:153-154）；enc-authorization-data：ADIfRelevant→ADRestrictionEntry→ADKerbLocal（:168-185）
// KERB_CHECKSUM_RSA_MD5 + usage TGS_REQ_CHECKSUM 对 req-body 校验（:187-192）
// PA_DATA（:196）；PA_DATA(false,false,false,true) 构造 PA-PAC-OPTIONS 的 rbcd 位（:198）
```

【注】`PA-PAC-OPTIONS`（`PA_PAC_OPTIONS.cs:18-38`）的 `resource_based_constrained_delegation` 位是 RBCD 的关键标志：请求在 4769 里会体现为 `TicketOptions` 的 `0x...` 位（见检测映射）。`opsec` 所做的（缩短 `till`、补兼容 etype、加校验和）是把请求伪装得更像一个正常客户端——所以检测不能只靠"单一异常字段"。

```csharp
// 原文：上游原文/rubeus/Rubeus/lib/S4U.cs:212
// code snippet from S4U.cs
// Networking.SendBytes(dc, 88, s4u2proxyReq.Encode())   （:212）
```

## 4. S4U2Self 与 Bronze Bit

```csharp
// 原文：上游原文/rubeus/Rubeus/lib/S4U.cs:451-500
// TGS_REQ.NewTGSReq(... subkey_keymaterial, false, targetUser, false, false, opsec)（:451）
// SendBytes（:460）→ 解析 TGS_REP（:486）
// 用 KRB_KEY_USAGE_TGS_REP_EP_SESSION_KEY（=8）解密 enc_part（:488）
// altService 时改 sname（:496-500）
```

【注】`s4uUser` 非空时 `TGS_REQ.NewTGSReq` 会在 `padata` 中加 `PA_FOR_USER_ENC`（`TGS_REQ.cs:283` 附近），其 `cksum` 是对 `S4UByteArray` 的 HMAC-MD5（impacket 侧见下）。S4U2Self 的票据如果 `forwardable` 位没置（KDC 在"用户未预先认证"时常不给），`/bronzebit` 会：解密票据 → 置 `forwardable` → 用服务密钥重加密：

```csharp
// 原文：上游原文/rubeus/Rubeus/lib/S4U.cs:519-538
// 摘要：info.flags |= TicketFlags.forwardable（:522）；解密票据长期密钥（:528）；重加密 usage 3（:535）
// 成功打印 "Got a TGS for ..."（:576）；写文件（:594-600）
```

【注】该绕过依赖未打补丁的 KDC（CVE-2020-17049）；已修补的 DC 会拒绝 `forwardable=false` 的转发票据。`S4U.cs:676` 附近的 `CrossDomainS4U2Self` 处理跨域 S4U2Self。

## 5. impacket `getST.py` 与 `getPac.py`

```python
# 原文：上游原文/impacket/examples/getST.py:404-520（S4U2Self）
# padata[0] = PA_TGS_REQ（AP_REQ）（:411-412）
# S4UByteArray = struct.pack('<I', NT_PRINCIPAL) + impersonate + domain + b'Kerberos'（:419-420）
# checkSum = _HMACMD5.checksum(sessionKey, 17, S4UByteArray)（:473）
# PA_FOR_USER_ENC{userName, userRealm, cksum, cksumtype=hmac_md5, auth-package='Kerberos'}（:479-485）
# padata[1] = PA_FOR_USER（:492-497）；kdc-options = forwardable|renewable|canonicalize（:501-512）
# 另有 dMSA 分支：S4UUserID / PA_S4U_X509_USER（:429-467）
```

【注】`S4UByteArray` 的组成是 RFC 4120 之外的微软扩展（`S4UUserID` 的校验和输入）；若组装错位，KDC 会以 `KDC_ERR_PREAUTH_FAILED`/`KDC_ERR_BADOPTION` 拒绝。`getST.py:268-355` 的 S4U2Proxy 把 `PA_PAC_OPTIONS` 置 `resource_based_constrained_delegation`（`:322-327`），`Requesting S4U2Proxy`（`:354`），`sendReceive`（`:355`）。`getPac.py:172-198` 做同样的 S4U2Self 只为拿到票据后解密打印 PAC 字段（`printPac` `:55` 起，`dump` `:119` 起）。

## 6. 逐条对照：前提、失败与检测

| 观察 | 代码位置 | 含义 / 日志线索 |
| --- | --- | --- |
| 网格委派要求 `TRUSTED_TO_AUTH_FOR_DELEGATION` | KDC 判定，非代码 | 4769 `Status` 失败（`KDC_ERR_BADOPTION`） |
| 目标 SPN 不在允许列表 | `S4U.cs:114-127` | `KDC_ERR_BADOPTION` |
| `PA-FOR-USER` 痕迹 | `S4U.cs:451`；`getST.py:479-485` | 4769 `TicketOptions` 的 `0x40000000`（S4U2Self 标记） |
| `additional-tickets` | `S4U.cs:135` | 4769 `Additional Tickets` / `Transited Services` 字段 |
| RBCD 位 | `S4U.cs:198`；`getST.py:322-327` | 4769 `TicketOptions` 含 `constrained delegation`/`PA-PAC-OPTIONS` 相关位 |
| Bronze Bit 翻转 forwardable | `S4U.cs:519-538` | 补丁后失效；TGT 篡改类事件/失败 4769 |
| `opsec` 伪装 | `S4U.cs:141-192` | 需叠加基线检测（频率、`ClientAddress`、SPN 分布） |
| `altService` 换 SPN | `S4U.cs:496-500`；`getST.py:103-125` | 请求的 `ServiceName` 与预期服务不一致 |

## 出处

- 机制见 [机制与源码拆解 第 5 节](../机制与源码拆解.md)；检测见 [检测映射.md](../检测映射.md)。
- 许可见 [上游原文/README.md](../上游原文/README.md)。
