# 拆解注释索引：LSASS 保护与凭据读取

本目录是 mimikatz `sekurlsa` 相关源码的逐段中文注释，4 篇。每篇的代码围栏为上游节选（行号指 [上游原文/](../上游原文/README.md) 内的文件），以 `// 【注】` 开头的行与行尾注释为本库补写，其余字符未改动；未编译、未运行任何源码。

| 注释文件 | 对应上游文件（相对 `上游原文/`） | 行范围 | 讲什么 |
| --- | --- | --- | --- |
| [msv1_0-主凭据结构与版本偏移.md](msv1_0-主凭据结构与版本偏移.md) | `mimikatz/mimikatz/modules/sekurlsa/packages/kuhl_m_sekurlsa_msv1_0.c`、`kuhl_m_sekurlsa_msv1_0.h` | `.c:8–10、20–40、50–86、101–136、138–165`；`.h:12–113` | MSV1_0 主凭据与 CredentialKeys 的字段、五个版本的 `MSV1_0_PRIMARY_CREDENTIAL` 结构、`MSV1_0_PRIMARY_HELPER` 12 个偏移与按 build 选 helper、PTH 回调的加解密与写回五步 |
| [nt6-LSA内存加密与密钥获取.md](nt6-LSA内存加密与密钥获取.md) | `mimikatz/mimikatz/modules/sekurlsa/crypto/kuhl_m_sekurlsa_nt6.c`、`kuhl_m_sekurlsa_nt6.h` | `.c:14–25、55–90、126–150、152–211、220–275`；`.h:10–52` | `LsaInitializeProtectedMemory` 特征码与 `{iv,3des,aes}` 偏移、两个 BCrypt 提供程序、`LsaEncryptMemory` 按长度选 3DES-CBC/AES-CFB、`acquireKeys` 的 RIP 相对解析、`acquireKey` 的 `'UUUR'`/`'MSSK'` tag 校验与 `BCryptGenerateSymmetricKey` |
| [utils-LogonSessionList特征定位.md](utils-LogonSessionList特征定位.md) | `mimikatz/mimikatz/modules/sekurlsa/kuhl_m_sekurlsa_utils.c` | `13–43、70–99、102–129、173–202、204–244` | 每个 build 的 `LogonSessionList`/`LogonSessionListCount` 特征码与偏移、24H2 二次解析、x64 RIP 位移换算、按 LUID 走 `LIST_ENTRY`、AVL 表递归查找 |
| [wdigest-包回调与明文口令去向.md](wdigest-包回调与明文口令去向.md) | `mimikatz/mimikatz/modules/sekurlsa/packages/kuhl_m_sekurlsa_wdigest.c`、`kuhl_m_sekurlsa_wdigest.h` | `.c:12–40、47–71` | 一个 sekurlsa 包的最小骨架（`WDigestReferences`、`KUHL_M_SEKURLSA_PACKAGE`、按 LUID 取条目、只读主凭据长度后 `genericCredsOutput`）、`KO` 的含义、WDigest 明文取决于 `UseLogonCredential` |

说明：

- 上述行范围是注释中引用原文的区间，有的地方只节选了其中几行（代码围栏首行标出精确范围，如 `// 原文：上游原文/...:50-81（节选，省略空行）`）。
- 未随本专题归档、但在注释里被提到的上游文件：`kuhl_m_sekurlsa.h`、`kuhl_m_patch.c`、`kull_m_crypto_system.h`、`kull_m_memory.h` 等；需要时回上游 <https://github.com/gentilkiwi/mimikatz> 提交 `7663c7cad24c964beb4e6601b7559388ac65edd4` 核对。
- 机制层面的整体叙述见 [../机制与源码拆解.md](../机制与源码拆解.md)，检测侧见 [../检测映射.md](../检测映射.md)。

## 出处

上游：Benjamin Delpy（gentilkiwi），<https://github.com/gentilkiwi/mimikatz>，提交 `7663c7cad24c964beb4e6601b7559388ac65edd4`（2026-12-12），CC BY 4.0（README「Licence」段），取得日期 2026-12-20。本页为库内自写索引；校验见 [../上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。

<!-- kb-navigation:start -->

- [msv1_0-主凭据结构与版本偏移.md](msv1_0-主凭据结构与版本偏移.md)
- [nt6-LSA内存加密与密钥获取.md](nt6-LSA内存加密与密钥获取.md)
- [utils-LogonSessionList特征定位.md](utils-LogonSessionList特征定位.md)
- [wdigest-包回调与明文口令去向.md](wdigest-包回调与明文口令去向.md)

<!-- kb-navigation:end -->
