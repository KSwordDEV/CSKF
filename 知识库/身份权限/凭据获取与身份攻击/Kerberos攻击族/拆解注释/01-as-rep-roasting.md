# 拆解注释 01：AS-REP Roasting（Rubeus `asreproast` 与 impacket `GetNPUsers.py`）

- 上游位置：`上游原文/rubeus/Rubeus/lib/Roast.cs:16-250`（`ASRepRoast` / `GetASRepHash`）、`上游原文/rubeus/Rubeus/lib/Ask.cs:87-221`（无预认证 AS-REQ 与 `KDC_ERR_PREAUTH_REQUIRED`）、`上游原文/impacket/examples/GetNPUsers.py:98-196`（`getTGT`）
- 对应原文：[Roast.cs](../上游原文/rubeus/Rubeus/lib/Roast.cs)、[Ask.cs](../上游原文/rubeus/Rubeus/lib/Ask.cs)、[GetNPUsers.py](../上游原文/impacket/examples/GetNPUsers.py)、[AS_REQ.cs](../上游原文/rubeus/Rubeus/lib/krb_structures/AS_REQ.cs)、[kerberosv5.py](../上游原文/impacket/impacket/krb5/kerberosv5.py)
- 固定提交：Rubeus `74215f68ea70bd6a66c008da91bf5fe21d20b154`；impacket `0b1d15555abfcc71c9990b84e7a50d5008488107`
- 代码围栏说明：以下代码块是摘录，行首 `// 原文：` 注释给出原文文件与行范围，非原文内容；省略号表示中间省略。
- 为什么拿它当样例：它是"协议正常响应即可离线破解"的最小完整路径——不含漏洞、不压缩包、不注入，只发一条 AS-REQ 并读回 AS-REP。

## 1. 触发条件：账户的 `DONT_REQ_PREAUTH` 位

Rubeus 在 LDAP 侧用 `userAccountControl` 的位与查找这类账户：

```csharp
// 原文：上游原文/rubeus/Rubeus/lib/Roast.cs:48
// code snippet from Roast.cs (LDAP filter)
string userSearchFilter = "(&(samAccountType=805306368)(userAccountControl:1.2.840.113556.1.4.803:=4194304))";
```

【注】`4194304` = `0x400000` = `UF_DONT_REQUIRE_PREAUTH`。`1.2.840.113556.1.4.803` 是 AD 的"位与"匹配规则。impacket 使用同一个常量：

```python
# 原文：上游原文/impacket/examples/GetNPUsers.py:229-233
# 摘要：LDAP 过滤器 = DONT_REQUIRE_PREAUTH 为真 且 未禁用 且 非计算机
# (&(UserAccountControl:1.2.840.113556.1.4.803:=4194304)(!(UserAccountControl:1.2.840.113556.1.4.803:=2))(!(objectCategory=computer)))
```

【注】排除 `UF_ACCOUNTDISABLE`（2）和 `computer` 对象。计算机账户默认也设 `DONT_REQ_PREAUTH`，若不排除，结果会被机器账户的随机口令淹没。

## 2. 发出不带走 `PA-ENC-TIMESTAMP` 的 AS-REQ

Rubeus `Ask.NoPreAuthTGT`：

```csharp
// 原文：上游原文/rubeus/Rubeus/lib/Ask.cs:93-106
// 构造无预认证 AS-REQ 并发送到 88 端口
AS_REQ request = AS_REQ.NewASReq(userName, domain, suppEtype, opsec, service, principalType);
...
byte[] response = Networking.SendBytes(dc, 88, request.Encode());
```

【注】`NewASReq` 的 `opsec=true` 会加一组伪装用的 `PA-PAC-REQUEST` 与 `kdc-options`（见 `AS_REQ.cs:164` 重载）。因为 `NewASReq` 的 no-preauth 重载不填 `PA-ENC-TIMESTAMP`，KDC 若发现账户要求预认证就回 `KRB_ERROR`：

```csharp
// 原文：上游原文/rubeus/Rubeus/lib/Ask.cs:141-145 与 :176
// code snippet from Ask.cs (KRB_ERROR branch)
//   解析 PA-ETYPE-INFO2（各 etype 的 salt）
//   打印 "Pre-Authentication required!" 并返回失败
```

【注】`Ask.cs:145-171` 遍历 `PA-ETYPE-INFO2` 取出 salt 并 `PrintSalt`（`:178-207`）——这是给攻击者参考账户的 salt，便于用口令 + salt 重新派生 AES 密钥。impacket 的同位置在 `kerberosv5.py:129-...` 的 `getKerberosTGT`，其 `padata[0]` 只填 `PA-PAC-REQUEST`（`:167-177`），当 `preAuth=false` 时跳过 `PA_ENC_TIMESTAMP`（`:337-342` 才是正常路径的填充）。

## 3. 拿到 AS-REP 之后：拼 `$krb5asrep$` 串

```csharp
// 原文：上游原文/rubeus/Rubeus/lib/Roast.cs:120-238
// 摘要：GetASRepHash 选 etype（rc4 默认 :120；aes128 :151-152；aes256 :174-175；des :123-131），
//       发 AS-REQ（:131）、收 AS-REP（:132），再按 john（:208-224）或 hashcat（:226-238）格式打印
```

【注】AS-REP 的 `enc-part` 用账户口令派生的密钥加密 `EncASRepPart`。要离线验证口令候选，需要 etype、realm、用户名以及 `enc-part` 的密文与 salt 信息。Rubeus 对 RC4 输出 `$krb5asrep$23$user@realm:checksum$cipher`（基于 NT 哈希直接派生），对 AES 输出带 salt 的形式（两者末尾字段不同，见 `Roast.cs:226-238` 的 hashcat 分支）。impacket 的两种格式在：

```python
# 原文：上游原文/impacket/examples/GetNPUsers.py:175-192
# john:    $krb5asrep$%d$%s%s$%s$%s  (etype, domain, user, checksum, cipher)
# hashcat: $krb5asrep$%d$%s$%s$%s$%s
```

【注】`%d` 为 etype；`%s%s` 是 domain+user（john 版连写，hashcat 版分开并加 `$`）。Checksum 来自 `EncASRepPart` 加密后的尾部结构（对 RC4 是 16 字节 HMAC，对 AES 是 12 字节），拆分逻辑与 Kerberoasting 的 `$krb5tgs$` 同理，见 [拆解注释 02](02-kerberoasting.md)。

## 4. 逐条对照：前提与失败条件

| 观察 | 代码位置 | 含义 |
| --- | --- | --- |
| 账户要求预认证 | `Ask.cs:142-176`；`GetNPUsers.py:159-168` | 返回 `KDC_ERR_PREAUTH_REQUIRED`，此账户不能 AS-REP Roast；impacket 抛 `User %s doesn't have UF_DONT_REQUIRE_PREAUTH set` |
| 账户禁用 | `GetNPUsers.py:229-233` 过滤 | 过滤掉；单个用户时仍会请求，KDC 回 `KDC_ERR_CLIENT_REVOKED` 一类错误 |
| 只请求 RC4 失败 | `Roast.cs:120` vs `:151-175` | 域禁用 RC4 或账户 `msDS-SupportedEncryptionTypes` 只允许 AES 时，`/aes` 才成功 |
| 需要用户列表 | `GetNPUsers.py:236` 分页 1000、`:240` 取属性 | 无凭据时可用 `-usersfile`（`:307` 附近）只请求不查 LDAP |
| 无凭据 | `Ask.cs:87-106` | Rubeus 不需要先拿 TGT，直接向 88 发 AS-REQ |

## 出处

- 协议背景见 [机制与源码拆解 第 1.1、2 节](../机制与源码拆解.md)；检测观测见 [检测映射.md](../检测映射.md)。
- 上游文件清单与许可见 [上游原文/README.md](../上游原文/README.md)；hash 见 [SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。
