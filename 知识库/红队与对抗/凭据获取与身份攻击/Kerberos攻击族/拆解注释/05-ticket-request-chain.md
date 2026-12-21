# 拆解注释 05：票据请求链——TGT/TGS 获取、PA-ENC-TIMESTAMP 与 PKINIT（Rubeus `Ask`、impacket `kerberosv5.py`、Certipy `pkinit.py`/`kerberos.py`）

- 上游位置：`上游原文/rubeus/Rubeus/lib/Ask.cs:37-416`、`上游原文/rubeus/Rubeus/lib/krb_structures/AS_REQ.cs:23-318`、`上游原文/rubeus/Rubeus/lib/krb_structures/PA_ENC_TS_ENC.cs:29-42`、`上游原文/impacket/impacket/krb5/kerberosv5.py:83-466`、`上游原文/impacket/examples/getTGT.py:77-87`、`上游原文/certipy/certipy/lib/pkinit.py:69-324`、`上游原文/certipy/certipy/lib/kerberos.py:209-881`
- 对应原文：[Ask.cs](../上游原文/rubeus/Rubeus/lib/Ask.cs)、[AS_REQ.cs](../上游原文/rubeus/Rubeus/lib/krb_structures/AS_REQ.cs)、[kerberosv5.py](../上游原文/impacket/impacket/krb5/kerberosv5.py)、[getTGT.py](../上游原文/impacket/examples/getTGT.py)、[pkinit.py](../上游原文/certipy/certipy/lib/pkinit.py)、[kerberos.py](../上游原文/certipy/certipy/lib/kerberos.py)
- 固定提交：Rubeus `74215f68ea70bd6a66c008da91bf5fe21d20b154`；impacket `0b1d15555abfcc71c9990b84e7a50d5008488107`；Certipy `3ae34426c58d266a1979ff9607514c3d7fe1aa21`
- 代码围栏说明：代码块为摘录或行号摘要，`// 原文：` 行指向原文与行范围。
- 为什么拿它当样例：AS-REP Roasting、Kerberoasting、S4U、Pass the Ticket 全部建立在"先正常拿 TGT、再用 TGT 拿 TGS"这条链上；这一篇把 TGT/TGS 的获取路径讲清，其余四篇只讲"偏离正常链"的部分。

## 1. 正常 AS-REQ：口令 + PA-ENC-TIMESTAMP

impacket `kerberosv5.py` 的 `getKerberosTGT`（`:129` 起）：

```python
# 原文：上游原文/impacket/impacket/krb5/kerberosv5.py:167-177 与 :337-342
# padata[0] = PA-PAC-REQUEST（include-pac = requestPAC）
# 返回 KRB_ERROR 且为 KDC_ERR_PREAUTH_REQUIRED 时，从 e-data 取 PA-ETYPE-INFO2 得 salt
# 再用口令派生的密钥 → PA_ENC_TIMESTAMP 加密时间戳重发 AS-REQ
```

【注】这是 RFC 4120 §3.1 的预认证流程：第一次 AS-REQ 不带预认证（或无正确时间戳）时，KDC 回 `KDC_ERR_PREAUTH_REQUIRED` + `PA-ETYPE-INFO2`（salt）；客户端用 salt 派生密钥、加密 `PA-ENC-TS-ENC`（`patimestamp`、`pausec`）再发。Rubeus 的同路径在 `Ask.cs:223` 的 `TGTWithPassword`；`Ask.TGT`（`:37`）按凭据类型分派到 `TGTWithPassword`、`TGT(certFile)`（`:354`，PKINIT）或 `NoPreAuthTGT`（`:87`/`:93`）。

```csharp
// 原文：上游原文/rubeus/Rubeus/lib/krb_structures/PA_ENC_TS_ENC.cs:29-42
// 摘要：PA-ENC-TS-ENC 只编码 patimestamp（GeneralizedTime，:29-37）；pausec 字段声明但未编码（:42）
```

【注】Rubeus 省略 `pausec` 是合法的（RFC 4120：`pausec` 可选）。服务器侧容忍度差异会影响「时钟偏差」类错误 `KDC_ERR_CLOCK_SKEW`（4771 `Status=0x25`）。

```csharp
// 原文：上游原文/rubeus/Rubeus/lib/Ask.cs:416-825
// InnerTGT（:416）→ HandleASREP（:825）：把 AS-REP 的 enc-part 解密（用口令密钥）得会话密钥，
// 组装 KRB_CRED（.kirbi），写文件或注入当前会话
```

【注】`HandleASREP` 必须用**相同的 key usage 2**解密 `enc-part`；`RODC` 场景 kvno 处理不同。impacket 侧 `getTGT.py:85-87` 调 `getKerberosTGT(...)` 后 `saveTicket`（`:77`）写 ccache；证书 PKINIT 入口注释在 `:33`。

## 2. AP-REQ 与 TGS-REQ

```python
# 原文：上游原文/impacket/impacket/krb5/kerberosv5.py:431-466
# AP_REQ = ticket.to_asn1 + Authenticator（用会话密钥，usage 7 加密，:458）
# TGS_REQ 的 padata[0] = PA_TGS_REQ（encodedApReq）（:466 起）
```

【注】`usage 7` 即 `KRB_KEY_USAGE_TGS_REQ_AUTHENTICATOR`。这是 RFC 4120 §5.5.1 的规定，`PA-TGS-REQ` 的定义在 `rfc4120.txt:3391`。`sendReceive`（`:83` 起）按 DC 地址 88 端口 TCP 发包并处理 KRBPROT 4 字节长度前缀。TGS-REP 的 `enc-part` 用 TGT 的会话密钥加密，usage 8（`getKerberosTGS` 内解密处，`:411` 起）；服务票据的 `enc-part` 用服务密钥，usage 2（AS-REP 的 enc-part）或 3（TGS 票据）。

## 3. PKINIT：用证书换 TGT

Certipy `pkinit.py`：

```python
# 原文：上游原文/certipy/certipy/lib/pkinit.py:69-324
# PKINIT_OID (:69)；DirtyDH (:79) 处理 Diffie-Hellman 参数；sign_authpack (:149) 签 AuthPack
# build_pkinit_as_req (:225)：AS-REQ 里加 PA_PK_AS_REQ（:323-324）与 PA_PAC_REQUEST（:317）
```

【注】PKINIT（RFC 4556，本库未归档）用证书签名/加密的 `AuthPack` 证明身份，不需要口令；`DirtyDH` 是处理某些 CA 证书中异常 DH 参数的兼容代码。Certipy 的 `kerberos.py` 提供 `getKerberosTGT`（`:833`）/`getKerberosTGS`（`:881`）/`get_tgs`（`:682`）/`get_kerberos_type1`（`:576`）与 `HttpxKerberosAuth`（`:471`）——用于在拿到证书后通过 PKINIT 得 TGT，再走 Kerberos 认证（含 LDAP over Kerberos 与 ADCS Web 端点）。`forge.py:181` 的 `load_ca_certificate_and_key`、`:257` 的 `create_sid_extension`（`NTDS_CA_SECURITY_EXT` 生成 SID 安全扩展，`:287`）属于证书伪造 → PKINIT 的前半段——本专题只到"证书→TGT"这一接口。

## 4. 逐条对照：正常链与攻击链的分叉点

| 阶段 | 正常 | 攻击变体 | 差异所在 |
| --- | --- | --- | --- |
| AS-REQ | 带 `PA-ENC-TIMESTAMP` | AS-REP Roasting：不带 | `Ask.cs:93`；`GetNPUsers.py:116` |
| AS-REP 之后 | 用口令密钥解密得 TGT | 把 enc-part 拿去离线爆破 | `Roast.cs:131-238` |
| TGT 来源 | DC 签发 | 伪造（黄金）/ 凭据无关（`tgtdeleg`） | `ForgeTicket.cs:17`；`Roast.cs:313-319` |
| TGS-REQ | 普通 SPN | Kerberoast：挑 RC4、批量；S4U：`PA-FOR-USER`/`constrained-delegation` | `Roast.cs:635-646`；`S4U.cs:114-135` |
| 票据使用 | 正常 4624 | 白银票据（无 4769）/ 注入 | 4624 缺 4769 |
| TGT 传递 | 用户登录 | Pass the Ticket：注入 .kirbi/ccache | atomic-red-team `T1550.003` |

## 5. 失败条件与日志

| 现象 | 代码位置 | 日志 |
| --- | --- | --- |
| 口令错 | `Ask.cs:223` 起；`kerberosv5.py:337-342` | 4771 `Status=0x18` |
| 时钟偏差 | `PA_ENC_TS_ENC.cs:29-37` | 4771 `Status=0x25`（`KDC_ERR_CLOCK_SKEW`） |
| 账户禁用/过期 | KDC 判定 | 4771 `Status=0x12`；4768 `Status` |
| etype 不支持 | `AS_REQ.cs:91`/`:164` | 4768 `Status=0x0E`（`KDC_ERR_ETYPE_NOTSUPP` 一类） |
| PKINIT 证书无效 | `pkinit.py:149-225` | 4768 `Status` + `CertThumbprint` 字段 |
| 无预认证被拒 | `Ask.cs:141-176` | 4768 失败/4771 |

## 出处

- 机制见 [机制与源码拆解 第 1、5.1 节](../机制与源码拆解.md)；检测见 [检测映射.md](../检测映射.md)。
- 协议原文：`上游原文/rfc/rfc4120.txt`、`rfc3961.txt`、`rfc4757.txt`、`rfc4121.txt`。
- 许可见 [上游原文/README.md](../上游原文/README.md)。
