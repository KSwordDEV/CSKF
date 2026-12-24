# ADCS ESC17 及后续变体补核

本页以 Certipy 固定提交 `3ae34426c58d266a1979ff9607514c3d7fe1aa21`（2026-07-30）的源码与同步核对的 Certipy Wiki 页面为材料，在 [ADCS 与 PKI 攻击](../../ADCS与PKI攻击/README.md) 已整理的 ESC1–ESC8 与 ESC9–ESC16 条目基础上，补核 ESC17 的成立条件、模板/CA 配置、版本时点与检测观测，并核对截至取得日期是否出现 ESC18 及以后编号。文中的事件 ID、字段名与注册表路径取自公开文档与源码语义，未在域控或 CA 上运行 Certipy、提交证书请求或采集事件；证据状态为 **静态摘录**。

## 机制与材料拆解

### 1. 判定链与字段来源

Certipy 把模板风险拆为“对象自身属性、发布与 CA 策略、请求主体权限、审批与签名门槛”四层，再叠加 CA 全局配置与打补丁状态。`find.py` 的 `get_template_vulnerabilities`（[find.py:1915-2031](上游原文/Certipy/certipy/commands/find.py#L1915-L2031)）先计算 `user_can_enroll` 与 `is_enabled`，再以 `requires_approval` 过滤：

```python
requires_approval = (
    template.get("requires_manager_approval")
    or template.get("authorized_signatures_required", 0) > 0
)
if is_enabled and user_can_enroll:
    if not requires_approval:
        ...
```

`_determine_template_capabilities`（[find.py:923-982](上游原文/Certipy/certipy/commands/find.py#L923-L982)）从 EKU 和标志位派生能力位：`any_purpose = "Any Purpose" in extended_key_usage or not extended_key_usage`；客户端认证集合为 `Client Authentication`、`Smart Card Logon`、`PKINIT Client Authentication`；服务端认证为 `"Server Authentication" in extended_key_usage or any_purpose`；`enrollee_supplies_subject` 来自 `CertificateNameFlag.ENROLLEE_SUPPLIES_SUBJECT`（常量值 `0x00000001`，见 [constants.py:307](上游原文/Certipy/certipy/lib/constants.py#L307)）；`no_security_extension` 来自 `EnrollmentFlag.NO_SECURITY_EXTENSION`（`0x00080000`，见 [constants.py:243](上游原文/Certipy/certipy/lib/constants.py#L243)）。

### 2. ESC17：服务端认证模板可自选主体

[find.py:2020-2031](上游原文/Certipy/certipy/commands/find.py#L2020-L2031) 的判定与 ESC1 同构，只是把客户端认证换成服务端认证：

```python
# ESC17: Server authentication with enrollee-supplied subject
if template.get("enrollee_supplies_subject") and template.get(
    "server_authentication"
):
    vulnerabilities["ESC17"] = (
        f"Enrollee supplies subject "
        "and template allows server authentication."
    )
```

条件必须同时满足：模板已启用；当前主体（或所属组）有注册权；未要求管理员审批且 `msPKI-RA-Signature`（authorized signatures）为 0；`msPKI-Certificate-Name-Flag` 含 `CT_FLAG_ENROLLEE_SUPPLIES_SUBJECT`；`pKIExtendedKeyUsage` 含 `Server Authentication`（OID `1.3.6.1.5.5.7.3.1`）、`Any Purpose` 或为空。Certipy Wiki《Privilege Escalation》把 ESC17 定位为“冒充服务器（如内部 WSUS）”，证书用于 TLS 服务端身份而非直接 Kerberos PKINIT 登录；利用结果取决于目标域内是否存在可被冒充且有价值的 TLS 服务，首次公开实践集中在内网 WSUS 场景（Wiki 记载的 2026 年 1 月公开研究）。可用的 EKU 与请求字段只说明签发能力，不等于任意环境都可直接取得域管理员权限，具体链式条件应在隔离环境核对。

与 ESC1 的边界：ESC1 需要客户端认证 EKU 并以 SAN/UPN 冒充用户，ESC17 的证书不含客户端认证用途；若模板同时具备客户端认证与服务端认证，Certipy 会分别输出 ESC1 与 ESC17 两条命中，审计时应逐项核对。与 ESC15 的边界：ESC15 关注 schema v1 的 Application Policy 注入（CVE-2024-49019，2024 年 11 月补丁），不要求服务端认证 EKU；[find.py:2007-2018](上游原文/Certipy/certipy/commands/find.py#L2007-L2018) 仅按 `enrollee_supplies_subject and schema_version == 1` 标记，并注明只在环境未打补丁时适用。

修补与缓解：ESC17 在 Certipy 源码与 Wiki 中没有独立 CVE 编号，属于配置类缺陷。修复重点是模板与权限：关闭 `CT_FLAG_ENROLLEE_SUPPLIES_SUBJECT`（改为从 AD 构建主体）、缩小注册权到具体账户/组而非 `Domain Users`/`Authenticated Users`/`Domain Computers`、对确需自选主体的模板启用管理员审批与授权签名；对已签发的服务端证书核对 SAN 与请求主体是否一致。若服务端证书用途本身无法移除，可配合服务侧证书固定、TLS 信任边界与服务日志审计降低影响；补丁核对以微软官方公告为准。

### 3. ESC9–ESC16 对照补核

| 编号 | Certipy 判定点（固定提交） | 条件与边界 | 补丁/版本时点与检测重点 |
| --- | --- | --- | --- |
| ESC9 | [find.py:1976-1984](上游原文/Certipy/certipy/commands/find.py#L1976-L1984)：`no_security_extension and client_authentication` | 模板 `msPKI-Enrollment-Flag` 含 `NO_SECURITY_EXTENSION`，签发客户端认证证书时不带 SID 安全扩展；需配合 UPN 改写与域控兼容模式 | 源自 KB5014754（2022-05）；检测模板标志位变更与异常证书 SAN/UPN；写卡时核对 `StrongCertificateBindingEnforcement` 值 |
| ESC10 | Certipy 不直接检测（[Wiki](https://github.com/ly4k/Certipy/wiki) 记需检查 Schannel 注册表） | 需先获得受害账户 UPN 改写能力，目标服务器的 `CertificateMappingMethods` 允许 UPN 映射（`0x4`）；依赖服务端配置而非 LDAP 模板 | 核对 `HKLM\SYSTEM\CurrentControlSet\Control\SecurityProviders\SCHANNEL\CertificateMappingMethods`；检测账户 UPN 修改与 Schannel 登录 |
| ESC11 | [find.py:2293-2297](上游原文/Certipy/certipy/commands/find.py#L2293-L2297)：`enforce_encrypt_icertrequest == "Disabled" and will_issue` | CA 未对 ICertPassage (RPC) 强制加密，可被 NTLM 中继到 RPC 端点；需请求处置为 `Issue`/`Unknown` | 配置核实 `IF_ENFORCEENCRYPTICERTREQUEST`；检测 135/tcp 上的中继请求与 4886/4887；写卡时核对 CA 注册表键 |
| ESC12 | 源码未做模板/CA 自动判定；Wiki 仅作特定 HSM 场景记录 | 与 YubiHSM2 等特定硬件/固件条件相关，不属于通用 LDAP 模板检查项 | 仅在明确使用对应 HSM 时按厂商公告核对固件与访问控制；检测 HSM 管理日志 |
| ESC13 | [find.py:1986-2005](上游原文/Certipy/certipy/commands/find.py#L1986-L2005)：`client_authentication` + `msPKI-Certificate-Policy` + `issuance_policies_linked_groups` | 证书策略 OID 关联到安全组，证书可携带组声明；需存在关联的发行策略对象与组链接 | 审计 `msPKI-Certificate-Policy` 与发行策略 ACL；检测 4887 签发包含组策略 OID |
| ESC14 | [find.py:1015](上游原文/Certipy/certipy/commands/find.py#L1015) 将 `trailing_output` 写入 `ESC14` 键；详细判定散见模板账户映射查询 | 依赖弱显式证书映射（如 `altSecurityIdentities` 中不安全的 X509 映射）与攻击者能写映射属性 | 审计 `altSecurityIdentities` 变更（5136）与 KDC 映射失败/冲突；写卡时核对具体映射格式 |
| ESC15 | [find.py:2007-2018](上游原文/Certipy/certipy/commands/find.py#L2007-L2018)：`enrollee_supplies_subject and schema_version == 1` | V1 模板在未打 2024-11 补丁的 CA 上接受 CSR 中的 Application Policy 注入（CVE-2024-49019） | 核对 CA 累计更新与 `msPKI-Template-Schema-Version`；检测 4887 中异常 EKU/Application Policies |
| ESC16 | [find.py:2299-2307](上游原文/Certipy/certipy/commands/find.py#L2299-L2307)：CA `disabled_extensions` 含 `1.3.6.1.4.1.311.25.2` | CA 全局禁用 SID 安全扩展（`DisableExtensionList`），使该 CA 全部客户端认证证书等效 ESC9；要求 `will_issue` 且可注册 | 补丁/配置核对 [ca.py:645-659](上游原文/Certipy/certipy/commands/ca.py#L645-L659) 读取的 `DisableExtensionList`；检测 CA 配置变更与 4887 |

### 4. 模板与 CA 配置速查

- 模板 LDAP 属性：`msPKI-Certificate-Name-Flag`（`ENROLLEE_SUPPLIES_SUBJECT`）、`msPKI-Enrollment-Flag`（`NO_SECURITY_EXTENSION`、`PEND_ALL_REQUESTS`）、`msPKI-RA-Signature`（`authorized_signatures_required`）、`pKIExtendedKeyUsage`、`msPKI-Certificate-Application-Policy`、`msPKI-Certificate-Policy`、`msPKI-Template-Schema-Version`、`nTSecurityDescriptor`（注册与修改权限）。CA 发布列表（`pKIEnrollmentService` 的 `certificateTemplates`）决定模板是否对该 CA 可用。
- CA 注册表/配置：`DisableExtensionList` 经 RRP 读取（[ca.py:645-659](上游原文/Certipy/certipy/commands/ca.py#L645-L659)）；Web Enrollment 的 HTTP/HTTPS 与 Channel Binding 状态由 `find.py:2257-2291` 归并为 ESC8；`enforce_encrypt_icertrequest` 决定 ESC11。
- CA 对象权限与模板 ACL：`find.py:2074-2147` 检查模板所有者/危险 ACE，`ca_has_vulnerable_acl` 检查 CA 对象。

### 5. 版本时点与“后续变体”核对

- Certipy `README.md` 第 7、46 行写明支持 “ESC1-ESC17”；`find.py` 头注释与 Wiki `06-‐-Privilege-Escalation.md`（取得日期 2026-12-24，Wiki 仓库提交 `46d2e699cec578b7053d5db7fea8a00300a9e675`）均只列到 ESC17，Wiki 开篇说明“as of 2026, 17 distinct escalation techniques”。
- 截至本次固定提交与取得日期，未发现公开的 ESC18 及以后编号进入源码或 Wiki；该结论只针对上述版本时点，后续若有新提交应重新核对此页与 [上游原文/README.md](上游原文/README.md)。
- 时间线要点：KB5014754 强映射更新为 2022 年 5 月；CVE-2024-49019 的 CA 更新为 2024 年 11 月；ESC17 的公开 WSUS 场景研究见 Wiki 记录的 2026 年 1 月博客。补丁 KB 号、受支持 OS 与默认启用时间须以微软公告为准，写卡时核对。

## 检测观测与核对清单

| 层面 | 信号/日志与字段 | 判据与误报边界 |
| --- | --- | --- |
| 模板配置 | LDAP 对象属性 `msPKI-Enrollment-Flag`、`msPKI-Certificate-Name-Flag`、`msPKI-RA-Signature`、`pKIExtendedKeyUsage`、`msPKI-Certificate-Policy`、`nTSecurityDescriptor` | ESC17 命中需同时具备 `EnrolleeSuppliesSubject`、服务端认证 EKU、可注册、无审批/签名；合法的内网 Web 服务器证书模板常故意开启 Supply in request，需结合注册主体与审批判断误报 |
| CA 配置 | `DisableExtensionList`（OID `1.3.6.1.4.1.311.25.2`）、`enforce_encrypt_icertrequest`、Web Enrollment 绑定点 | ESC16 需 `Request Disposition=Issue` 且主体可注册；CA 未安装 KB5014754 时表现类似，需查补丁历史 |
| 目录变更 | 5136/5137（Directory Service Changes，需开启 DS 变更审计与 SACL）、4662（对象访问，需 SACL） | 区分管理员正常维护与攻击者改模板/ACL；仅对敏感模板与 CA 对象开启审计可降低噪声 |
| CA 签发 | 4886（收到请求）、4887（批准并签发）、4885（更改请求处置）、4890 等 CA 审计事件；字段含 Requester、Request ID、Template、Subject/SAN；具体字段以 CA 事件 XML 为准（写卡时核对） | 正常服务证书续期也会有服务端认证 EKU；重点看“EnrolleeSuppliesSubject 模板 + SAN 与请求主体不一致 + 非维护窗口”，ESC17 以 TLS 服务冒充为目标，不一定出现 Kerberos 4768/4769 |
| 证书使用 | 服务端 TLS 证书链与 CA 匹配但 SAN 指向其他主机；WSUS/IIS 等服务的 TLS 指纹变化；内网主机访问目标服务的连接记录 | 误报来自合法多域名证书、负载均衡更换证书；需与 4887 签发时间、主体身份与变更单关联 |
| 注册表变更 | 4657（Registry Value Modified，需对 CA 服务键设置 SACL）；`DisableExtensionList` 变化 | 需确认 SACL 已开启；否则退化为仅能通过 4887 中证书缺少 SID 扩展间接发现 |
| ATT&CK | T1649（Steal or Forge Authentication Certificates） | 子技术与具体平台映射在写卡时核对 |

核对清单：

1. 用只读 LDAP 查询导出全部已发布模板，逐项核对 5 个配置字段与 CA 发布关系；不要修改任何对象。
2. 核对每台 CA 的 `DisableExtensionList`、RPC 加密强制与 Web Enrollment/Channel Binding 状态，并记录 CA 补丁级别（KB5014754、CVE-2024-49019 对应更新）。
3. 核对域控 `StrongCertificateBindingEnforcement` 与 Schannel `CertificateMappingMethods`；ESC10/ESC16 的可利用性依赖这些值，写卡时核对注册表值含义。
4. 在隔离实验域中，若需验证签发结果，仅使用自建模板/CA 与测试账户，先备份模板与 CA 配置；观察 4886/4887 与证书 SAN，不向任何真实服务发起冒充或中继。
5. 事件字段与规则阈值（尤其 4886/4887 的 XML 字段、4657 的 SACL 前提）在固定版本 Windows Server / CA 隔离环境落实前标为“写卡时核对”。

## 来源与许可

| 来源 | 固定版本 | 取得日期 | 许可 | 使用方式 |
| --- | --- | --- | --- | --- |
| ly4k/Certipy | 提交 `3ae34426c58d266a1979ff9607514c3d7fe1aa21`（2026-07-30） | 2026-12-24 | MIT | 源码静态摘录，副本与校验见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt) |
| Certipy Wiki | 提交 `46d2e699cec578b7053d5db7fea8a00300a9e675`（2026-07-14） | 2026-12-24 | 仓库无独立 LICENSE 文件，仅登记 URL | 文档核对，不复制正文 |
| 既有库内专题 | [ADCS 与 PKI 攻击](../../ADCS与PKI攻击/README.md) | 2026-12-20 | 自写 MIT；上游许可见该专题 | 对照 ESC1–ESC8 与既有 ESC9–ESC16 材料 |

适用条件：本页只针对上述提交的 Certipy 判定逻辑与同期 Wiki 文本；不同版本 Certipy、Windows Server/CA 累积更新或域控映射默认值变化可能改变阈值与可利用性。证据状态：**静态摘录**（引用源码原句与文档表格，未运行 Certipy、未实测事件与利用）。自写部分采用 MIT；上游文件保持原许可。
