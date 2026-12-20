# NTLM 与认证中继：来源说明

本说明对应专题 [NTLM 与认证中继](../../../红队与对抗/凭据获取与身份攻击/NTLM与认证中继/README.md)。记录该专题已归档与仅登记的来源、固定提交、取得日期、许可依据、选定与排除范围，以及校验和未执行情况。取得日期统一为 **2026-12-20**。

## 一、已归档并复制选定文件的来源

| 发布者 / 仓库 | 仓库或固定 URL | 固定提交 | 许可依据 | 归档目录 | 选取与排除 |
|---|---|---|---|---|---|
| MicrosoftDocs / windowsserverdocs | <https://github.com/MicrosoftDocs/windowsserverdocs> | `2bba87e96cb3fca7eecb177c4a75686160c4742d` | 仓库根 `LICENSE` 为 Creative Commons Attribution 4.0 International（CC BY 4.0），归档 `LICENSE` 原文，引用需保留署名；来源为 Microsoft Learn 文档。 | [microsoft-windowsserverdocs](../../../红队与对抗/凭据获取与身份攻击/NTLM与认证中继/上游原文/microsoft-windowsserverdocs/LICENSE) | 选 `WindowsServerDocs/identity/ad-ds/ldap-signing.md`、`ldap-channel-binding.md`、`WindowsServerDocs/storage/file-server/smb-signing.md` 与 `LICENSE`，共 4 个文件；排除其余文档、图片、历史/本地化目录与构建文件。 |
| RFC Editor | <https://www.rfc-editor.org/rfc/rfc4178.txt>、<https://www.rfc-editor.org/rfc/rfc4559.txt>、<https://www.rfc-editor.org/rfc/rfc5929.txt> | 无 Git 提交；按 RFC 编号固定 | 保留原文版权声明：RFC 4178（2005）与 RFC 4559（2006）为 The Internet Society，分发声明 unlimited，并受 BCP 78 条款约束；RFC 5929（2010）为 IETF Trust，受 BCP 78 及 IETF Trust 法律条款约束，其中代码组件声明 Simplified BSD License。 | [rfc](../../../红队与对抗/凭据获取与身份攻击/NTLM与认证中继/上游原文/rfc/rfc4178.txt) | 选 SPNEGO（4178）、HTTP Negotiate（4559）、TLS 通道绑定（5929）三篇纯文本；排除其他 RFC、PDF/HTML 版本及其余内容。 |
| fortra / impacket | <https://github.com/fortra/impacket> | `0b1d15555abfcc71c9990b84e7a50d5008488107` | 修改版 Apache 许可证：归档 `LICENSE` 原文说明将 Apache/Apache Software Foundation 名称替换为 Impacket/Fortra 等；保留原始通知与条款。 | [impacket](../../../红队与对抗/凭据获取与身份攻击/NTLM与认证中继/上游原文/impacket/LICENSE) | 选 `LICENSE`、`impacket/ntlm.py`、`impacket/ldap/ldap.py`、`examples/ntlmrelayx.py`，以及 `impacket/examples/ntlmrelayx/` 下 `clients/ldaprelayclient.py`、`clients/smbrelayclient.py`、`servers/httprelayserver.py`、`servers/smbrelayserver.py`、`utils/config.py`，共 9 个文件；排除测试、示例数据、其余攻击模块/服务器、文档、构建与缓存。 |
| lgandx / Responder | <https://github.com/lgandx/Responder> | `424fbe53d6a61824e3c7685fe5f69668721b821e` | GNU General Public License v3.0；归档 `LICENSE` 原文（GPL-3.0）。 | [responder](../../../红队与对抗/凭据获取与身份攻击/NTLM与认证中继/上游原文/responder/LICENSE) | 选 `LICENSE`、`README.md`、`Responder.py`、`settings.py`、`packets.py`、`servers/SMB.py`、`servers/HTTP.py`、`servers/LDAP.py`，共 8 个文件；排除其余服务模块（如 DNS、WPAD、其他协议的服务器）、配置文件、Docker/CI、二进制/缓存与 .git。 |

归档目录统一由 [上游原文/README.md](../../../红队与对抗/凭据获取与身份攻击/NTLM与认证中继/上游原文/README.md) 说明来源、上游路径、许可与校验。归档复制文件未作内容修改；中文注释、机制解释与检测设计均另写在专题目录。Impacket 的入口 `.py` 与包内路径保持上游相对层级；Microsoft 文档将 `WindowsServerDocs/` 前缀压平到 `microsoft-windowsserverdocs/`，具体对应见该说明。

### 归档数量与体量

| 来源 | 文件数（含 LICENSE/README） | 字节数 | 关键文件 |
|---|---|---|---|
| `microsoft-windowsserverdocs` | 4 | 52,181 | 3 篇文档 + LICENSE；最大 `ldap-channel-binding.md` 14,446 字节 |
| `rfc` | 3 | 96,634 | rfc4178.txt（46,485 字节）、rfc4559.txt（16,088）、rfc5929.txt（34,061） |
| `impacket` | 9 | 306,332 | `ntlm.py` 44,398；`ldap.py` 51,993；`smbrelayserver.py` 53,498；`ldaprelayclient.py` 31,462 等 |
| `responder` | 8 | 310,093 | `packets.py` 143,467（最大单文件）；`LDAP.py` 33,268；`SMB.py` 16,592；`HTTP.py` 11,197 等 |
| **合计** | **24 个上游文件** | **765,240** | 全部小于 5 MB；不含 `.git`、二进制、构建产物、日志、真实凭据或个人信息 |

本专题自写的 `上游原文/README.md` 与 `上游原文/SHA256SUMS.txt` 不计入上述 24 个上游文件。

## 二、只登记 URL、未复制正文的来源

以下来源因许可未明确、未找到可随附的 LICENSE 或页面不提供复制条件，只作链接登记；正文不复述其原文的大段内容，只使用可独立核实的协议文档、归档源码或概念性引用：

1. Microsoft Learn **`[MS-NLMP]`** 规范页：<https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-nlmp/b38c36ed-2804-4868-a9ff-8dd3182128e4>；概述页：<https://learn.microsoft.com/en-us/windows/win32/secauthn/microsoft-ntlm>。本次访问页面可见，但历史 PDF 未能取得可归档副本，因而不复制规范正文；页面访问核对日期 2026-12-20。
2. Microsoft Learn **ADV190023 LDAP 会话安全要求与排查**：<https://learn.microsoft.com/en-us/troubleshoot/windows-server/active-directory/ldap-session-security-settings-requirements-adv190023>；KB4520412：<https://support.microsoft.com/topic/2020-2023-and-2024-ldap-channel-binding-and-ldap-signing-requirements-for-windows-kb4520412-ef185fb8-00f7-167d-744c-f299a66fc00a>。仅登记，正文网页未复制。
3. Microsoft Learn 审计事件页 **4624、4776、5136**（仅在线阅读核对事件字段，未复制入库）：<https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-4624>、<https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-4776>、<https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-5136>。核对日期 2026-12-21。
4. Dirk-jan Mollema 的公开研究文章：<https://dirkjanm.io/ntlm-relaying-to-ad-certificate-services/>、<https://dirkjanm.io/worst-of-both-worlds-ntlm-relaying-and-kerberos-delegation/>；页面未发现明确复制许可，仅登记 URL。
5. Black Hills Information Security 的 **Bypass NTLM Message Integrity Check - Drop the MIC**：<https://www.blackhillsinfosec.com/bypass-ntlm-message-integrity-check-drop-the-mic/>；无明确复制许可，仅登记 URL。
6. **topotam/PetitPotam**：<https://github.com/topotam/PetitPotam>；仓库未找到 LICENSE，不复制正文。README 中可见的接口线索（MS-EFSRPC `EfsRpcOpenFileRaw`、LSARPC/EFSRPC 命名管道、CVE-2021-36942 修补不完整）仅在正文作为公开研究背景引用。
7. **Wh04m1001/DFSCoerce**：<https://github.com/Wh04m1001/DFSCoerce>；仓库未找到 LICENSE，仅登记 URL 与 README 提及的 MS-DFSNM `NetrDfsRemoveStdRoot` / `NetrDfsAddStdRoot` 研究主题。
8. **Synacktiv** 关于 CVE-2025-33073（NTLM 反射与签名条件）的公开研究：<https://halloween.synacktiv.com/en/publications/ntlm-reflection-is-dead-long-live-ntlm-reflection-an-in-depth-analysis-of-cve-2025>、<https://halloween.synacktiv.com/en/publications/bypassing-windows-authentication-reflection-mitigations-for-system-shells-part-1>；以及 **Praetorian** 的相邻分析：<https://www.praetorian.com/blog/cve-2025-33073-ntlm-reflection-one-hop/>。仅登记链接，未复制正文，未在本机验证补丁版本或利用细节。
9. 相邻但本次未复制：**dirkjanm/krbrelayx**：<https://github.com/dirkjanm/krbrelayx>。其为 Kerberos 中继/委派工具，与本专题相邻；仓库有 LICENSE，但本次聚焦 NTLM 中继，未选入上游原文目录，只在此登记。

上述材料的发布日期、最终许可状态与内容可用性未在离线副本中完整确认，因此正文不依赖其具体措辞、代码行或利用步骤。

## 三、官方文档与归档源码要点

### 3.1 LDAP 签名、CBT 与 SMB 签名（Microsoft 文档原文）

- **LDAP 签名**：为非 TLS SASL 会话中的 LDAP 消息提供真实性与完整性，不提供机密性；不保护 simple bind，文档推荐 SASL Kerberos（`ldap-signing.md:15,23-27`）。强制签名时，DC 拒绝不请求签名的 SASL bind，并拒绝未加密连接上的 simple bind（`ldap-signing.md:44-46`）。
- **默认值**：Windows Server 2025 或以后的新 AD 部署默认要求 LDAP 签名；策略的 enforcement 项在新部署中默认启用并优先于 signing-level 项。Windows Server 2022 及以前服务端默认可选，客户端请求签名但可回退到未加密、未签名连接（`ldap-signing.md:48-91`）。
- **LDAP 签名事件**：`2886` 启动警告；`2887` 24 小时允许的未签名/明文绑定汇总；`2888` 24 小时因强制签名被拒的汇总；`2889` 需将 `16 LDAP Interface Events` 诊断级别设为 2，逐客户端记录尝试未签名或明文 bind 的 IP 与身份；调查后建议关闭该诊断以避免性能影响（`ldap-signing.md:95-119`）。
- **CBT / EPA**：CBT 将 SASL 认证绑定到外层 TLS 会话，防止攻击者终止客户端 TLS、另开 TLS 再转发 NTLM；LDAP 实现还讨论 certificate-based 与 service-based binding（服务端无法访问 TLS 会话密钥时基于名称校验）（`ldap-channel-binding.md:15-30`）。仅适用于 TLS 上的 SASL；simple bind over TLS、非 TLS SASL 不在约束内（`ldap-channel-binding.md:34-48`）。
- **CBT 策略**：`LdapEnforceChannelBinding` 值 0 Never、1 When supported、2 Always；`When supported` 对支持 CBT 的客户端要求提供、对不支持者仍允许；`Always` 对适用客户端要求有效 CBT。新部署 WS2025 默认 `When supported` 并默认记录审计事件；WS2022 及以前为 `Never`，2023 年起对应更新默认开启 CBT 审计（`ldap-channel-binding.md:78-108`）。
- **CBT 事件**：`3039`/`3074`/`3075` 只在策略 1 或 2 时生成，且逐客户端需要诊断级别 2；`3074`/`3075` 另需文内列出的 2023 更新。`3040`（24 小时汇总，策略 Never，至少一次未受保护绑定）与 `3041`（启动/24 小时提醒，策略 Never）为诊断级别 0（`ldap-channel-binding.md:104-120`）。
- **场景表的关键口径**：`389+SASL+LDAP signing` 的凭据中继保护写明“with NTLM, signing doesn't prevent relay”；`389+SASL+LDAP sealing` 对 NTLM 中继也不缓解，因为攻击者可自行建立封签会话；`LDAPS+SASL` 无 CBT 时对 NTLM 中继脆弱；`LDAPS+SASL+CBT` 才是对应场景的绑定（`ldap-channel-binding.md:122-136`）。
- **SMB 签名**：使用会话密钥与密码套件对消息签名，签名包含双方身份，可检测篡改并帮助防中继/欺骗。outbound 与 inbound 是独立要求；Windows 11 24H2 Enterprise/Pro/Education 要求两者，Windows Server 2025 要求 outbound，Windows 11 24H2 Home 两者均不要求（`smb-signing.md:14-22`）。错误症状与访客访问限制见 `smb-signing.md:26-57`；文档还提示身份级保护应使用 Kerberos（而非 NTLMv2）并注意 IP/CNAME 与 SPN（`smb-signing.md:63-76`）。
- **SMB 文档原文包含的核心事实** 在正文按来源报告标注；由于未在本机测试，未推定具体 SMB 事件通道 ID。

### 3.2 RFC 原文

- **RFC 4178**：SPNEGO GSS-API 协商，`negTokenInit`、`negTokenResp` 与 `mechListMIC` 用于协商机制列表并保护机制选择；为 NTLM 在 SPNEGO 中被选为协商机制提供背景。
- **RFC 4559**：HTTP `Negotiate` 认证方案使用 GSS-API/SPNEGO 初始 token，通过 401 `WWW-Authenticate` 与 `Authorization` 往返，客户端可抢先发送；文内安全考虑提到头部在路径上不受保护、需要 HTTPS、代理与连接复用风险。
- **RFC 5929**：定义 `tls-unique`、`tls-server-end-point` 等通道绑定类型；`tls-server-end-point` 使用服务端证书哈希，哈希算法按证书签名哈希选择，MD5/SHA-1 需替换为 SHA-256；原文讨论 TLS 终止代理下通道绑定适用性，与 LDAP CBT 的 `SEC_CHANNEL_BINDINGS` 计算相关。

### 3.3 归档源码观察（静态阅读，不是运行结果）

- Impacket `impacket/ntlm.py`：消息类型 1/2/3 的序列化、NTLMv1/NTLMv2 响应计算、会话密钥、签名/封签名 MAC 与 KeyExchangeKey 分支；NTLMv2 的属性对可携带 TargetName、时间戳、Channel Bindings（`AV_PAIR` `0x0a`）及 MIC 标志。
- Impacket `impacket/ldap/ldap.py`：`compute_channel_binding()` 按服务端证书哈希构造 `tls-server-end-point:` 的 `SEC_CHANNEL_BINDINGS`；SASL NTLM 生成 Type 3 时带 channel binding 值并计算 MIC/`mechListMIC`；启用 signing 的会话对 LDAPMessage 逐个签名/加密。
- Impacket ntlmrelayx：SMB 中继处理的 SPNEGO/NTLM、MIC 移除标志、LDAP 目标转发与 `reauth_bypass` 的 `mechListMIC` 处理；`ldaprelayclient.py` 对 LDAP signing 错误的消息与标志处理。机制依据是源码文本，不代表任何目标可被利用。
- Responder：SMB/HTTP/LDAP 的 Type 1/Type 3 捕获与 hash 输出格式；LDAP 对非 NTLM 机制的降级响应文本；固定 challenge 与随机 challenge 的配置路径。捕获和输出仅在静态代码中核对，未运行。

## 四、取得方式、校验与未执行声明

- **取得方式**：MicrosoftDocs、Impacket、Responder 通过公开 Git 仓库浅克隆并核对 `git rev-parse HEAD` 为表中固定提交；Microsoft 文档三个文件与固定提交中的 Git blob 核对，确认内容一致。RFC 从 RFC Editor 固定编号 URL 直接下载。取得日期 2026-12-20。
- **校验清单**：`上游原文/SHA256SUMS.txt` 共 **24** 条，覆盖 24 个上游文件（包括 Responder `README.md` 与各 LICENSE），相对 `上游原文/` 路径、按 `LC_ALL=C` 排序。在 `上游原文/` 执行 `sha256sum -c SHA256SUMS.txt`，实际 **24 行全部 OK，退出码 0**。
- **体量**：24 个上游文件共 **765,240** 字节，最大单文件 `responder/packets.py` 为 **143,467** 字节；加上自写文件后仍全部小于 5 MB。
- **未复制项**：许可不明/未核实的文章、规范 PDF、审计事件网页，仓库其余源码、测试、构建产物、二进制、图片、`.git`，以及任何真实凭据、日志或个人数据。
- **未执行声明**：本专题只做静态文件阅读、源码文本分析、RFC/文档对照、行号定位与 SHA-256 校验。未编译 Impacket/Responder，未运行任何上游脚本、服务器、客户端、载荷、中继、强制认证、重放、利用或攻击命令，未对真实或仿真的 DC、文件服务器、CA、HTTP 服务发起认证或探测，未加载或运行任何 Sigma/YARA/Suricata 规则。检测映射逐条区分来源报告、预期推理与本机实测，“本机实测”为无。

## 五、已知缺口与注意事项

1. **`[MS-NLMP]` 规范 PDF 未归档**：Learn 规范页面已核对可见，但 PDF 下载未取得可用归档正文，因此逐字段/逐算法权威原文需离线看 Learn 页面；本专题的协议细节主要依据归档 Impacket 源码与 RFC/文档，未逐条对照 MS-NLMP 的每个字段约束。
2. **审计事件网页未归档**：4624/4776/5136 的字段核对基于 2026-12-21 在线阅读，正文只以链接登记；其字段解析依 Windows 版本和 SIEM 映射，需在实验环境验证。
3. **检测规则未实测**：Sigma/YARA/Suricata 均为草稿，没有在本机加载、调误报或在目标版本采集真实事件；ETW provider GUID、SMB 日志事件 ID、字段形态未实测。
4. **策略默认值随版本与部署改变**：正文引用的是归档文档所述固定提交时的口径；生产环境应核对实际组策略、注册表值、补丁级别与升级继承情况。
5. **NTLM 中继在不同链路的前提不同**：LDAP、LDAPS、SMB、HTTP 各自受不同配置约束；文档场景表对 NTLM 的表述（签名/封签不防中继）需与具体部署结合，正文已明确区分，未被其他目录的通用缓解表述替代。
6. **公开研究未归档、未实测**：CVE-2019-1040、CVE-2025-33073、PetitPotam、DFSCoerce、AD CS 中继等公开材料仅作链接登记与背景线索；正文不声称验证其利用条件、补丁差异或攻击效果。
7. **没有隔离实验结果**：所有“预期推理”的验证设计见 `检测映射.md` 第五节，尚未执行。
