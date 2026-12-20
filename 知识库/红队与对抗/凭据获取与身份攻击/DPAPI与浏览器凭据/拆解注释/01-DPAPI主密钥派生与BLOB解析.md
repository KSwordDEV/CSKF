# 拆解注释 01：DPAPI 主密钥派生与 BLOB 解析

注释对象：`上游原文/SharpDPAPI/lib/Dpapi.cs`，固定提交 `4428263fe85bb1fde1640b6208d11dff6db4fb55`，许可 BSD 3-Clause（原文与许可见 [上游原文/README.md](../上游原文/README.md)）。

读法：每节先给定位与原文片段（片段是从归档文件中原样摘出的连续若干行，行号取自同一提交），再逐行说明它在保护链里承担什么、失败会怎样、哪些地方容易读错。原文完整文本在 `上游原文/SharpDPAPI/lib/Dpapi.cs`，本文件只做对照，不替换原文。

---

## 1. `CalculateKeys` 的整体形状：两条互斥的 prekey 路径

定位：[lib/Dpapi.cs:1775-1855](../上游原文/SharpDPAPI/lib/Dpapi.cs#L1775-L1855)。

```csharp
if (!String.IsNullOrEmpty(machineMasterKeys)) { ... }   // 机器主密钥：直接给 SHA1 值，跳过派生
else if (domainMasterKeys) { ... }                      // 域备份密钥：走 pvk，见第 6 节
else if (String.IsNullOrEmpty(credkey)) { ... }         // 本机用户：口令或 NTLM
else { ... }                                            // 直接给定 credkey
```

要点：

- 这个函数返回的是「主密钥 GUID 到 SHA1(主密钥) 十六进制」的映射，**不返回主密钥本身**。后续解 BLOB 用的是这份 SHA1（[lib/Dpapi.cs:993-996](../上游原文/SharpDPAPI/lib/Dpapi.cs#L993-L996)），所以工具命令行里到处是 `GUID:SHA1` 形式的参数。
- 四个分支互斥：机器主密钥分支拿到的已经是 SHA1 值，不再做 PBKDF2；域备份分支走 RSA；只有「本机用户」与「直给 credkey」两个分支才需要口令材料。
- 分支判断顺序意味着：只要给了 `machineMasterKeys`，口令、pvk 都不参与；这在读代码时容易误判为「多条路径叠加」。

## 2. 本机用户的 prekey：口令哈希当 HMAC 密钥

定位：[lib/Dpapi.cs:1787-1797](../上游原文/SharpDPAPI/lib/Dpapi.cs#L1787-L1797)。

```csharp
// Calculate SHA1 from user password
byte[] sha1bytes_password;
using (var sha1 = new SHA1Managed())
{
    sha1bytes_password = sha1.ComputeHash(utf16pass);
}
var combined = Helpers.Combine(sha1bytes_password, utf16sidfinal);
using (var hmac = new HMACSHA1(sha1bytes_password))
{
    return hmac.ComputeHash(utf16sidfinal);
}
```

逐行说明：

- `utf16pass` 是 UTF-16LE 编码的口令字节。先做一次 SHA1，得到 20 字节。**注意这里没有加盐、没有迭代**——DPAPI 靠后面的 PBKDF2（主密钥子块里的 `rounds`）拖慢穷举，而不是靠这一步。
- `utf16sidfinal` 是「UTF-16LE 的 SID 字符串 + 两个 0 字节」（NUL 结尾），它既是 HMAC 的消息，也在别处被用作 PBKDF2 的盐。
- 真正的返回值是 `HMAC-SHA1(key = SHA1(口令), msg = SID∥NUL)`，20 字节，这就是本机用户的 prekey。
- `combined` 计算出来后**没有参与任何后续运算**（`:1793`），是遗留代码。它曾经可能用于「口令哈希拼接 SID」的旧算法，现版本已不用；如果照着它写复现脚本，算出的 prekey 必然解不开主密钥。

为什么是 HMAC 而不是直接哈希：把 SID 混进密钥材料，等价于给 prekey 加了一层「账户绑定」。同一台机器上换一个账户，即使口令相同，prekey 也不同。

## 3. 直接给 credkey 的分支：等价于已解锁

定位：[lib/Dpapi.cs:1780-1783](../上游原文/SharpDPAPI/lib/Dpapi.cs#L1780-L1783)。

```csharp
// using the local credkey specifically
using (var hmac = new HMACSHA1(Helpers.ConvertHexStringToByteArray(credkey)))
{
    return hmac.ComputeHash(utf16sidfinal);
}
```

- 这里的 `credkey` 是十六进制字符串（命令行 `/credkey:` 传入），转换后直接当 HMAC 密钥，消息仍是 `SID∥NUL`。
- 语义上：`credkey` 就是上一节里 `SHA1(UTF-16LE(口令))` 那 20 字节。所以「拿到 credkey」与「拿到口令」在本机账户上等价，这也是为什么公开资料里 credkey 被当作高价值材料对待——它绕过了口令猜测的计算成本。
- 与第 4 节的域用户 `credkey`（16 字节）不是同一个东西：一个是口令哈希，一个是由 NTLM 派生的 16 字节值。同名不同义是读这段代码最容易混淆的地方。

## 4. 域用户：NTLM 经两轮 PBKDF2 变成 16 字节 credkey

定位：[lib/Dpapi.cs:1826-1841](../上游原文/SharpDPAPI/lib/Dpapi.cs#L1826-L1841)。

```csharp
using (var hMACSHA256 = new HMACSHA256())
{
    var deriveBytes = new Pbkdf2(hMACSHA256, ntlmBytes, utf16sid, 10000);
    tmpbytes = deriveBytes.GetBytes(32, "sha256");
}

using (var hMACSHA256 = new HMACSHA256())
{
    var deriveBytes = new Pbkdf2(hMACSHA256, tmpbytes, utf16sid, 1);
    credkey_bytes = deriveBytes.GetBytes(16, "sha256");
}

using (var hmac = new HMACSHA1(credkey_bytes))
{
    return hmac.ComputeHash(utf16sidfinal);
}
```

逐行说明：

- 第一轮：`PBKDF2-HMAC-SHA256(password = NTLM 哈希 16 字节, salt = UTF-16LE(SID), rounds = 10000)`，输出 32 字节存进 `tmpbytes`。NTLM 本身已经是口令的单次 MD4，这里再叠加一万轮，把「拿到哈希就能瞬间解」的成本重新抬起来。
- 第二轮：以第一轮结果为口令、同样以 SID 为盐、**只做 1 轮**，输出 16 字节，即域用户的 `credkey`。这一步的作用是定长与域内一致性，不是增加强度。
- 最后：`prekey = HMAC-SHA1(credkey, SID∥NUL)`，与本机分支结构完全一致，只是密钥材料不同。
- 结论：**域账户只要拿到 NTLM 与 SID 就能算 prekey**；SID 可从目录或本地缓存取得，因此这条路径在凭据分析里权重很高。本机账户则必须拿到口令原文（或已算好的 credkey）。

## 5. `DerivePreKey`：PBKDF2-HMAC-SHA512 输出 48 字节，前 32 当密钥、后 16 当 IV

定位：[lib/Dpapi.cs:1963-1994](../上游原文/SharpDPAPI/lib/Dpapi.cs#L1963-L1994)。

```csharp
switch (algHash)
{
    // CALG_SHA_512 == 32782
    case 32782:
        {
            using (var hmac = new HMACSHA512())
            {
                var df = new Pbkdf2(hmac, shaBytes, salt, rounds);
                derivedPreKey = df.GetBytes(48);
            }
        }
    case 32777:
        {
            using (var hmac = new HMACSHA1())
            {
                var df = new Pbkdf2(hmac, shaBytes, salt, rounds);
                derivedPreKey = df.GetBytes(32);
            }
        }
```

- `shaBytes` 就是前面算出的 prekey（20 字节），`salt`、`rounds` 来自主密钥子块的头（见第 6 节）。
- `32782` 是 `CALG_SHA_512`，输出 48 字节 = 32 字节 AES-256 密钥 + 16 字节 IV；`32777` 是 `CALG_SHA1`，输出 32 字节 = 24 字节 3DES 密钥 + 8 字节 IV。切分在调用方完成（[lib/Dpapi.cs:2001-2008](../上游原文/SharpDPAPI/lib/Dpapi.cs#L2001-L2008)、[:2032-2036](../上游原文/SharpDPAPI/lib/Dpapi.cs#L2032-L2036)）。
- 两个分支的派生函数不同（HMAC-SHA512 vs HMAC-SHA1），不是「同一算法不同长度」。若把 SHA1 分支当成 SHA512 截断，解出来的 IV 会错，表现为「HMAC 校验失败」而不是解密异常。
- `default` 分支直接抛异常（[:1990-1991](../上游原文/SharpDPAPI/lib/Dpapi.cs#L1990-L1991)）：遇到不认识的 `algHash` 就停，不做猜测式回退。

## 6. 域备份分支：从 `domainKey` 子块到主密钥

定位：[lib/Dpapi.cs:1858-1904](../上游原文/SharpDPAPI/lib/Dpapi.cs#L1858-L1904)。

```csharp
var guidMasterKey = $"{{{Encoding.Unicode.GetString(masterKeyBytes, 12, 72)}}}";

var offset = 4;
var domainKeyBytes = GetDomainKey(masterKeyBytes);
var secretLen = BitConverter.ToInt32(domainKeyBytes, offset);
offset += 4;
var accesscheckLen = BitConverter.ToInt32(domainKeyBytes, offset);
offset += 4;
// the guid
offset += 16;

// extract out the RSA private key
var rsaPriv = new byte[backupKeyBytes.Length - 24];
Array.Copy(backupKeyBytes, 24, rsaPriv, 0, rsaPriv.Length);

var domainKeyBytesDec = Crypto.RSADecrypt(rsaPriv, secretBytes);

var masterKeyLen = BitConverter.ToInt32(domainKeyBytesDec, 0);
var suppKeyLen = BitConverter.ToInt32(domainKeyBytesDec, 4);
```

逐行说明：

- `:1862`：主密钥文件偏移 12 开始是 **UTF-16LE 的 GUID 字符串**（36 字符 = 72 字节），外面再补上花括号。这与 BLOB 里那 16 字节二进制 GUID 不是同一种表示，二者要分别处理。
- `offset = 4`：`domainKey` 子块从自身偏移 4 开始就是长度字段（前 4 字节是版本/类型）。
- `secretLen` 后是 `accesscheckLen`，然后跳过 16 字节 GUID 才是 `secret` 密文；这段密文用域备份私钥的 RSA 解开。
- `backupKeyBytes` 是 `.pvk` 文件内容，`-24` 表示跳过 24 字节私钥头，剩下的按 PKCS#1 私钥解析——这一步是「拿到 `BCKUPKEY_P` 后如何使用」的具体落点。
- 解出的明文以两个 32 位长度开头（`masterKeyLen`、`suppKeyLen`），主密钥紧跟在 8 字节头之后；返回的仍是 `SHA1(masterKey)`。
- 注意 `a`、`sec` 两个变量（[:1888-1890](../上游原文/SharpDPAPI/lib/Dpapi.cs#L1888-L1890)）只是把字节转成十六进制字符串，未参与运算，属于调试残留：读代码时不要以为有额外变换。

## 7. `IsValidHMAC`：双重 HMAC 如何同时验证口令与完整性

定位：[lib/Dpapi.cs:2058-2083](../上游原文/SharpDPAPI/lib/Dpapi.cs#L2058-L2083)。

逻辑对照（原文为顺序拼装 + 两次 `TransformFinalBlock`）：

```text
输入：prekey(20B)、hmacSalt(16B)、masterKey(64B)、待校验的 HMAC
round1 = HMAC(prekey, hmacSalt)
round2 = HMAC(round1, masterKey)
比较 round2 与文件中的 HMAC 字段
```

- 第一层把 `prekey` 与随机 `hmacSalt` 结合：即使两个用户口令相同，`hmacSalt` 不同也会得到不同的 `round1`。
- 第二层把 `round1` 与主密钥结合：主密钥被改一个字节，`round2` 就对不上，**不需要额外校验主密钥自身**。
- 因此失败只有两种解释：prekey 不对（口令/credkey/分支选错），或主密钥子块被改动。排查时先怀疑前者。
- 常量比较用 `Helpers.ByteArrayEquals` 之类的定长比较，不区分「长度不符」与「内容不符」，日志里只会看到「HMAC 校验失败」。

## 8. `DescribeDPAPIBlob`：一次顺序走查就是格式规范

定位：[lib/Dpapi.cs:880-1000](../上游原文/SharpDPAPI/lib/Dpapi.cs#L880-L1000)。

这个函数把 BLOB 逐字段读出来打印，读它等于读格式定义。按顺序：

| 步骤 | 代码位置 | 读出的东西 | 读法要点 |
| --- | --- | --- | --- |
| 起始偏移 | `:889-896` | 36（凭据容器）或 24（其他） | 外层容器决定内层 BLOB 从哪开始 |
| GUID | `:903-905` | 16 字节 | 二进制小端 GUID，要转成带花括号的字符串 |
| flags | `:918-926` | 32 位 | `0x20000000` 单独判定为系统保护 |
| 描述 | `:930-940` | 长度 + UTF-16 | 空描述意味着 `CRYPTPROTECT_AUDIT` 不会产生事件 |
| 算法 | `:941-950` | `algCrypt`、`algCryptLen` | `26128` 是 AES-256，`26115` 是 3DES |
| 盐 | `:951-956` | 长度 + 字节 | 参与会话密钥派生 |
| HMAC 材料 | `:957-964` | 两段长度 + 数据 | 解析时整体跳过，不解密 |
| 数据 | `:965-969` | 长度 + 密文 | 最后一段必须正好到文件尾 |

实用判断：把一个未知文件丢进这套顺序读，若中途长度越界或末尾对不齐，就不是 DPAPI BLOB（或外层容器偏移猜错）。这比按文件扩展名判断可靠。

## 9. 读这段代码时最容易犯的四个错

1. 把 `combined`（[:1793](../上游原文/SharpDPAPI/lib/Dpapi.cs#L1793)）当成 prekey 的一部分。它是死代码。
2. 把主密钥文件偏移 12 的 GUID 当成 16 字节二进制。它是 72 字节 UTF-16 字符串。
3. 把 `credkey` 一律当成 20 字节。本机分支是 `SHA1(口令)`（20 字节），域分支是 16 字节派生值。
4. 以为机器主密钥也要走 PBKDF2。`machineMasterKeys` 分支拿到的已经是 SHA1 值，直接进映射表。

以上结论均来自静态阅读该提交的源码；本机未编译 SharpDPAPI，也未在任何主机上执行解密。

