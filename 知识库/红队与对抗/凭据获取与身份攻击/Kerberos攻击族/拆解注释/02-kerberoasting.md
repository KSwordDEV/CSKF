# 拆解注释 02：Kerberoasting（Rubeus `kerberoast` 与 impacket `GetUserSPNs.py`）

- 上游位置：`上游原文/rubeus/Rubeus/lib/Roast.cs:299-1036`（`Kerberoast`、`GetTGSRepHash`、`DisplayTGShash`）、`上游原文/rubeus/Rubeus/Commands/Kerberoast.cs:150-253`、`上游原文/impacket/examples/GetUserSPNs.py:155-224` 与 `:229-470`
- 对应原文：[Roast.cs](../上游原文/rubeus/Rubeus/lib/Roast.cs)、[Kerberoast.cs](../上游原文/rubeus/Rubeus/Commands/Kerberoast.cs)、[GetUserSPNs.py](../上游原文/impacket/examples/GetUserSPNs.py)、[kerberosv5.py](../上游原文/impacket/impacket/krb5/kerberosv5.py)
- 固定提交：Rubeus `74215f68ea70bd6a66c008da91bf5fe21d20b154`；impacket `0b1d15555abfcc71c9990b84e7a50d5008488107`
- 代码围栏说明：代码块为摘录或行号摘要，`// 原文：` 行指向原文与行范围。
- 为什么拿它当样例：这是 Kerberos 攻击中"最容易发生、最难拦、覆盖面最大"的一条；它的代码分支（etype 选择、过滤条件、字符串格式）与检测字段直接对应。

## 1. 过滤条件：谁是可以 Kerberoast 的账户

```csharp
// 原文：上游原文/rubeus/Rubeus/lib/Roast.cs:458-537
// 摘要：userFilter = (!samAccountName=krbtgt)(!(UserAccountControl:1.2.840.113556.1.4.803:=2))
//       /rc4opsec 追加 (!msds-supportedencryptiontypes:1.2.840.113556.1.4.804:=24)   (:485-490)
//       /aes       追加   (msds-supportedencryptiontypes:1.2.840.113556.1.4.804:=24)   (:491-496)
//       pwdSetAfter/pwdSetBefore → pwdlastset 比较（:508-534）
//       最终 filter = (&(samAccountType=805306368)(servicePrincipalName=*){0}{1})      (:537)
```

【注】`805306368` = `0x30000000` 是用户对象（`SAM_USER_OBJECT`），排除 `0x30000001` 的计算机账户——所以默认不碰机器账户，但仍有 `servicePrincipalName=*`。`/rc4opsec` 的 `:1.2.840.113556.1.4.804:=24` 是"位不包含 24"：24 = AES128(8)+AES256(16)，用来找不能/不想用 AES 的账户；`/aes` 反之。`Roast.cs:498-506` 的注释说微软在部分版本会无视 `msDS-SupportedEncryptionTypes` 仍返回 RC4——即过滤器不是硬保证，需要看实际返回的 `etype`。

impacket 的对应过滤：

```python
# 原文：上游原文/impacket/examples/GetUserSPNs.py:240 与 :256-268
# filter_spn = "servicePrincipalName=*"
# searchFilter 分"人"与"计算机"两套，组合 (servicePrincipalName=*)(samAccountType=805306368) 一类
```

【注】impacket 全量返回再在本地打印（`:343`），不提供 Rubeus 那种 `pwdlastset` 过滤；靠 `printTable` 里的 `PasswordLastSet` 列让操作者自己判断（`GetUserSPNs.py:343`）。

## 2. 取得票据的三种路径（Rubeus）

```csharp
// 原文：上游原文/rubeus/Rubeus/lib/Roast.cs:311-340 与 :342-386
// 摘要：TGT 路径（:311）→ 各方式请求；tgtdeleg（:313-319）调用 LSA.RequestFakeDelegTicket("", false)；
//       delay/jitter（:332-340）；单 SPN（:342-362）；SPN 列表（:363-386）
```

【注】`tgtdeleg` 不产生网络请求给攻击者，而是向本机 LSASS 要一个"假委派票据"，因此它依赖本机已有 Kerberos 登录会话。使用它会对 LSASS 句柄与 TGT 缓存访问留下主机痕迹（Sysmon/ETW 可观测），这也是它与"纯远程 Kerberoast"的区别。

```csharp
// 原文：上游原文/rubeus/Rubeus/lib/Roast.cs:635-667
// 摘要：对每个用户按 supportedEType 决定 etype（:635-644）→ GetTGSRepHash（:646）
//       → autoenterprise 失败重试（:648-654）；无 TGT 时走 :659-667
```

【注】`supportedEType == rc4` 且账户 AES 位设时仍优先 `etype=rc4`（`:635-644`），因为 RC4 加密的服务票据就是 NT 哈希，最易爆破。

## 3. 从 TGS 响应到 `$krb5tgs$` 串

```csharp
// 原文：上游原文/rubeus/Rubeus/lib/Roast.cs:723-792
// 摘要：KerberosRequestorSecurityToken(spn)（:723-732）→ ticket.GetRequest() 得 GSSAPI 帧
//       → 检查 [15]==1 && [16]==0 为 AP-REQ（:734）→ 跳过 17 字节 GSSAPI 头（:741-742）
//       → AsnElt.Decode，TagValue==14 即 AP-REQ（:746）
//       → 循环取 encType（tag 0）与 cipher（tag 2）（:755-771）
```

【注】`KerberosRequestorSecurityToken` 是 .NET 的 SSPI 封装：这一重载**自己不发 88 端口包**，由 LSASS 代为取票，所以网络侧看不到 4769 的发起方 IP 是攻击机（而是被攻击主机的 IP），检测时 `ClientAddress` 反映的是运行 Rubeus 的机器。

```csharp
// 原文：上游原文/rubeus/Rubeus/lib/Roast.cs:774-784
// AES(17/18)：$krb5tgs$<etype>$<user>$<domain>$*<spn>*$<checksum24>$<cipher-rest>
// RC4(23)   ：$krb5tgs$<etype>$*<user>$<domain>$<spn>*$<first32>$<rest>
```

【注】AES 的密文尾部 24 个 hex 字符是 12 字节校验和；RC4 是密文开头 32 个 hex（16 字节）。这两种拆分决定了 hashcat 模式（RC4=13100，AES=19600/19700，未在本库实测，仅方向）与校验是否通过——如果拆错，`$krb5tgs$` 串会被工具拒收。`DisplayTGShash`（`:943-1036`）对从 `KRB_CRED` 或 AS-REP 来的票据做同样拆分（AES `:956-960`、DES `:962-965`、RC4 `:967-970`）。

impacket 的对应输出在 `GetUserSPNs.py:155-205`：

```python
# 原文：上游原文/impacket/examples/GetUserSPNs.py:174-202
# rc4_hmac: $krb5tgs$23$*<user>$<realm>$<spn with ':'→'~'>*$<checksum>$<cipher>
# aes128:   $krb5tgs$17$<user>$<realm>$*<spn>*$<checksum>$<cipher>
# aes256:   $krb5tgs$18$...
```

【注】impacket 同时用 `ccache.fromTGS(...)` 保存 `.ccache`（`:224`，`-save` 在 `:469`）——这条路径是"既有 hash 格式又有可用票据"，意味着同一批 4769 之后可能紧接 Pass-the-Ticket，检测要关联后续的 4769 使用。

## 4. 逐条对照：前提、失败条件与检测字段

| 观察 | 代码位置 | 对应日志字段 |
| --- | --- | --- |
| `servicePrincipalName=*` 且 `samAccountType=805306368` | `Roast.cs:537`；`GetUserSPNs.py:240` | DC LDAP 审计 1644/4662（查询特征） |
| 单账户/多账户大量 TGS 请求 | `Roast.cs:646`；`GetUserSPNs.py:368-373` | 4769 高频，同 `ClientAddress`、多个 `ServiceName` |
| 请求 RC4 etype | `Roast.cs:635-644`；`GetUserSPNs.py:174` | 4769 `TicketEncryptionType=0x17`、`TicketOptions=0x40810000` |
| `/opsec` 修改请求 | `Roast.cs:611-...`（`Ask` 内 opsec 分支）；Sigma 侧受限 | 4769 的 `TicketOptions`/`ClientAddress` 特征变弱，需基线 |
| 失败：SPN 不存在 | KDC 回 `KDC_ERR_S_PRINCIPAL_UNKNOWN` | 4769 `Status` 非 0 |
| 失败：etype 不支持 | KDC 回 `KDC_ERR_ETYPE_NOTSUPP` | 4769 `Status` 非 0 |
| 服务账户 `pwdLastSet` 极旧 | `Roast.cs:508-534`、`:672-690` | 配合 LDAP 侧属性判断"口令久未轮换" |

## 出处

- 机制见 [机制与源码拆解 第 3 节](../机制与源码拆解.md)；检测见 [检测映射.md](../检测映射.md)。
- 库内检测对照：`检测响应/Sigma规则/.../win_security_susp_rc4_kerberos.yml`。
- 许可见 [上游原文/README.md](../上游原文/README.md)。
