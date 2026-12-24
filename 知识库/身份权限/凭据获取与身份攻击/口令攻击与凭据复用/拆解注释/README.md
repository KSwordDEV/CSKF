# 拆解注释说明

本目录的三篇中文注释按函数/关键段逐条绑定到 [上游原文](../上游原文/README.md) 的固定提交副本。注释属于本知识库原创文案，遵循仓库 MIT 许可；上游源码仍遵循各自许可（hashcat 与 hashcat-utils 为 MIT，Microsoft Docs 为 CC BY 4.0，RFC 4757 为 IETF Trust 文头声明）。注释没有改写上游文件，只引用行号与简短片段。

| 文件 | 覆盖内容 | 上游位置 |
| --- | --- | --- |
| [模式01000-NTLM与01100-02100-DCC.md](模式01000-NTLM与01100-02100-DCC.md) | NTLM、DCC、DCC2 的哈希配方、预计算常量、加载/编码与 PBKDF2 式迭代 | `hashcat/src/modules/module_01000.c`、`module_01100.c`、`module_02100.c` 及对应 OpenCL 内核 |
| [模式05500-05600-NetNTLM与ESS.md](模式05500-05600-NetNTLM与ESS.md) | NetNTLMv1/ESS 的字段解析与 DES 验证、NetNTLMv2 的两层 HMAC-MD5 校验、hashcat-utils 转换脚本 | `hashcat/src/modules/module_05500.c`、`module_05600.c` 及内核；`hashcat-utils/src` 四个转换/规则相关文件 |
| [模式07500-13100-18200-19800-Kerberos离线验证.md](模式07500-13100-18200-19800-Kerberos离线验证.md) | etype 23 的三种票证/预认证位置、key usage 与 RC4-HMAC 校验；etype 17 的 PBKDF2 与 AES 解密比较 | `hashcat/src/modules/module_07500.c`、`module_13100.c`、`module_18200.c`、`module_19800.c` 及内核；`rfc/rfc4757.txt` |

## 行号约定与核对方式

文中的 `#Lx-Ly` 链接指向归档副本的具体行；同一源码行在原始仓库的提交 `beaf467cc8486d450404e5b58bc976684529ec35` 中一致。读取时以本目录副本为准，避免上游后续改动导致行号漂移。

回到 [专题 README](../README.md) 或继续阅读 [机制与源码拆解](../机制与源码拆解.md) 与 [检测映射](../检测映射.md)。

<!-- kb-navigation:start -->

- [模式01000-NTLM与01100-02100-DCC.md](模式01000-NTLM与01100-02100-DCC.md)
- [模式05500-05600-NetNTLM与ESS.md](模式05500-05600-NetNTLM与ESS.md)
- [模式07500-13100-18200-19800-Kerberos离线验证.md](模式07500-13100-18200-19800-Kerberos离线验证.md)

<!-- kb-navigation:end -->
