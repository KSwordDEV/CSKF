# 口令攻击与凭据复用：源码、协议与检测归档

## 状态与边界

本专题是对 hashcat、hashcat-utils、Microsoft Win32 认证文档与 RFC 4757 的固定提交静态阅读和源码拆解。归档内未编译或运行 hashcat/hashcat-utils，未执行在线喷洒、抓包、凭据提取或对真实账户的验证；上游示例哈希均为公开测试向量，不是真实凭据。检测映射中的事件、规则方向与隔离实验是设计和静态推导，本机实测为无。

## 阅读入口

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 凭据形态、SAM/缓存/LSASS/NTDS/网络材料、hashcat 模式与内核、候选生成、复用前提、版本差异、失败现象与证据状态 |
| [检测映射.md](检测映射.md) | 凭据读取、在线认证、离线验证三个平面的日志与规则方向、盲区、隔离验证设计 |
| [拆解注释/README.md](拆解注释/README.md) | 三篇源码注释的索引与阅读顺序 |
| [模式01000-NTLM与01100-02100-DCC.md](拆解注释/模式01000-NTLM与01100-02100-DCC.md) | NTLM、DCC、DCC2 模块与内核关键行注释 |
| [模式05500-05600-NetNTLM与ESS.md](拆解注释/模式05500-05600-NetNTLM与ESS.md) | NetNTLMv1/ESS、NetNTLMv2 解析、挑战与 DES/HMAC 链注释 |
| [模式07500-13100-18200-19800-Kerberos离线验证.md](拆解注释/模式07500-13100-18200-19800-Kerberos离线验证.md) | Kerberos etype 23/17、usage 1/2/8 与 RC4-HMAC/AES 路径注释 |
| [上游原文/README.md](上游原文/README.md) | 固定提交、收录范围、许可与校验说明 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 40 个上游文件的 SHA-256 清单 |
| [来源说明](../../../参考资料/来源说明/红队与对抗/口令攻击与凭据复用.md) | 通用来源、版本、许可、证据状态与未归档缺口 |

## 覆盖的模式与材料

- Windows 凭据形态：NT 哈希、LM、DCC/DCC2 缓存登录派生值、Kerberos 长期密钥与票据、网络挑战响应；区分“可直接用于 NTLM 哈希传递的材料”和“只能离线恢复口令的派生值”。
- hashcat 模式：源码级覆盖 1000、1100、2100、5500、5600、7500、13100、18200、19800；3000、19900、19600、19700 与 Unix crypt 模式仅在示例表登记，未复制对应模块/内核。
- 候选与辅助：攻击模式 0/1/3/4/5/6/7/8/9/10/12/13、mask/token mask、规则操作符、攻击顺序、hashcat-utils 的 NetNTLMv1 转换与规则/组合辅助；只整理上游文档与源码定义，不提供针对真实目标的操作命令。
- 复用与喷洒：离线破解、在线口令喷洒、NTLM 中继/哈希传递、Kerberos 票据复用的前提与失败分支；提取、中继、DPAPI、令牌等相邻主题在库内专题目录展开，本专题用相对链接引用。

相邻已归档专题：[NTLM 与认证中继](../NTLM与认证中继/README.md)、[DPAPI 与浏览器凭据](../DPAPI与浏览器凭据/README.md)、[令牌与权限模型](../令牌与权限模型/README.md)。

## 上游来源

| 来源 | 固定版本 | 许可 |
| --- | --- | --- |
| <https://github.com/hashcat/hashcat> | `beaf467cc8486d450404e5b58bc976684529ec35` | MIT |
| <https://github.com/hashcat/hashcat-utils> | `854e7d90f5e1393e9b2d53bcb94819ce1b3790bb` | MIT |
| <https://github.com/MicrosoftDocs/win32> | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | 文档 CC BY 4.0；代码示例 MIT |
| <https://www.rfc-editor.org/rfc/rfc4757.txt> | RFC 4757（2006-12，Informational） | IETF Trust；文头声明 distribution unlimited |

取得日期 2026-12-20。完整文件清单、选取范围与未复制内容见 [上游原文/README.md](上游原文/README.md)。

## 证据与已知缺口

- 证据分为：上游源码/文档的静态阅读、来源报告（模块算法、转换脚本输入输出、Win32/RFC 描述）、由静态结构推出的前提与失败条件；没有本机编译、运行、抓包或真实凭据验证。
- 未归档：hashcat 其他模式模块与公共头、构建产物；Credential Guard/LSA Protection/`CachedLogonsCount` 等实时 Learn 页面；`[MS-NLMP]`、`[MS-KILE]` 协议 PDF；Impacket/Mimikatz/Rubeus 等工具源码（库内其他专题已归档，本专题只链接）。
- 事件 ID、字段形态与规则有效性需在固定版本 Windows/域控隔离环境核对；离线候选验证在目标侧通常没有登录失败日志，检测重点是材料读取、认证复用与后续登录，而不是离线迭代本身。

## 出处

自写说明与注释采用 MIT；第三方原文与代码分别遵守上述许可。来源、版本、校验值与许可细节以 [来源说明](../../../参考资料/来源说明/红队与对抗/口令攻击与凭据复用.md) 和 [上游原文/README.md](上游原文/README.md) 为准。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
