# Certipy `find` 漏洞判定逐段注释

对应上游文件：[certipy/commands/find.py](../上游原文/Certipy/certipy/commands/find.py)。固定提交 `3ae34426c58d266a1979ff9607514c3d7fe1aa21`，许可 MIT。以下行号均以该提交为准；只摘录判定关键行，不整篇复制。

## 1. 模板归一化：能力字段如何得到

`_process_template_properties()` 先计算“已发布”，再处理有效期、flags 和策略（[find.py:799-921](../上游原文/Certipy/certipy/commands/find.py#L799-L921)）。`enabled` 不是证书模板对象自带属性，而是 `_link_cas_and_templates()` 根据各 CA 的 `certificateTemplates` 列表反向填写 `cas` 后推导出来的（[find.py:336-372](../上游原文/Certipy/certipy/commands/find.py#L336-L372)、[find.py:806-810](../上游原文/Certipy/certipy/commands/find.py#L806-L810)）：

```text
# find.py:808-810
template_cas = template.get("cas")
enabled = template_cas is not None and len(template_cas) > 0
template.set("enabled", enabled)
```

因此“输出里是否有该模板”与“该模板能否在某 CA 上签发”分开：模板 LDAP 对象存在但未被任何已发现 CA 发布时，`enabled=False`。扫描若漏掉某台 CA（权限、LDAP 范围、主机解析失败），某模板在结果中可能被误标为未启用。

标志与缺省值（[find.py:844-889](../上游原文/Certipy/certipy/commands/find.py#L844-L889)）逐个处理：`msPKI-Certificate-Name-Flag`、`msPKI-Enrollment-Flag`、`msPKI-Private-Key-Flag` 转成枚举列表，缺失按 0；`msPKI-RA-Signature` 缺失按 0；`msPKI-Template-Schema-Version` 缺失按 1。`msPKI-RA-Application-Policies` 与 `pKIExtendedKeyUsage` 从原始字节解码，再经 `OID_TO_STR_MAP` 映射显示名（[find.py:898-918](../上游原文/Certipy/certipy/commands/find.py#L898-L918)）。OID 映射不到时保留原 OID，因此本地化模板或未知 EKU 可能不被识别成 `Client Authentication`。

`_determine_template_capabilities()` 的布尔关系（[find.py:923-975](../上游原文/Certipy/certipy/commands/find.py#L923-L975)）可整理为：

| 字段 | 计算 | 说明 |
| --- | --- | --- |
| `any_purpose` | `"Any Purpose" in eku or not eku` | 空 EKU 与 Any Purpose 同归为任意用途 |
| `client_authentication` | `any_purpose` 或 EKU 含 Client Authentication、Smart Card Logon、PKINIT Client Authentication | 这是模板能力，不是 CA 一定接受 |
| `server_authentication` | `"Server Authentication" in eku or any_purpose` | 用于 ESC17 等扩展判定 |
| `enrollment_agent` | `any_purpose` 或含 Certificate Request Agent | ESC3 入口 |
| `enrollee_supplies_subject` | `CertificateNameFlag.ENROLLEE_SUPPLIES_SUBJECT` 出现在归一化列表中 | ESC1 的核心字段 |
| `requires_manager_approval` | `EnrollmentFlag.PEND_ALL_REQUESTS` 出现 | 模板审批 |
| `no_security_extension` | `EnrollmentFlag.NO_SECURITY_EXTENSION` 出现 | 与 ESC9 相关，源码列出但没有在 ESC1–8 中直接使用 |

这里将“空 EKU”当成任意用途，会扩大击杀面，但它的实际可认证性仍取决于依赖方对 EKU 的校验与证书的 Key Usage。审计时应查看原始 `pKIExtendedKeyUsage` 是否缺失还是显式为空，不能只看归一化布尔值。

## 2. 模板漏洞函数：先门控，后分类

`get_template_vulnerabilities()` 的主干（[find.py:1913-2094](../上游原文/Certipy/certipy/commands/find.py#L1913-L2094)）：

1. 调用 `can_user_enroll_in_template()` 取得 `(user_can_enroll, enrollable_sids)`；
2. 取 `enabled`；
3. `requires_approval = requires_manager_approval or authorized_signatures_required > 0`（[find.py:1948-1951](../上游原文/Certipy/certipy/commands/find.py#L1948-L1951)）；
4. 只有 `enabled and user_can_enroll` 才继续判断可立即签发类漏洞（[find.py:1953](../上游原文/Certipy/certipy/commands/find.py#L1953)）。

```text
# find.py:1948-1960（压缩排布）
requires_approval = requires_manager_approval or authorized_signatures_required > 0
if is_enabled and user_can_enroll:
    if not requires_approval:
        if enrollee_supplies_subject and client_authentication: # ESC1
```

随后在无审批分支里，ESC1/2/3 分别是：

- ESC1：`enrollee_supplies_subject and client_authentication`（[find.py:1958-1964](../上游原文/Certipy/certipy/commands/find.py#L1958-L1964)）；
- ESC2：`any_purpose`（[find.py:1966-1968](../上游原文/Certipy/certipy/commands/find.py#L1966-L1968)）；
- ESC3：`enrollment_agent`（[find.py:1970-1974](../上游原文/Certipy/certipy/commands/find.py#L1970-L1974)）；
- 同一分支后段还输出 ESC9、ESC13、ESC15、ESC17（[find.py:1976-2031](../上游原文/Certipy/certipy/commands/find.py#L1976-L2031)）。选定版本中 ESC15 明确要求 `enrollee_supplies_subject and schema_version == 1`，备注关联 CVE-2024-49019 与补丁状态，这提醒读报告的人不要把旧 schema 模板一概视为安全，也不要忽略补丁信息。

### 2.1 目标模板备注

当 `enabled and user_can_enroll` 为真但 `requires_approval` 为真时，函数不会打 ESC1/2/3 标签，而是在 2033–2072 行给 ESC2/ESC3 的目标模板备注（[find.py:2033-2072](../上游原文/Certipy/certipy/commands/find.py#L2033-L2072)）。注释代码中 ESC2 目标条件包括客户端认证，以及 `schema_version == 1` 或（`schema_version > 1`、有 RA 签名、应用策略含 Any Purpose）的组合；ESC3 目标条件要求启用、可注册、签名数需求匹配且 `enrollment_agent`。这些备注证明工具的发现集不是二进制“有/无漏洞”，而是含角色与链式条件的图。若报告消费者只抓关键词，会把目标模板误当入口模板。

### 2.2 ESC4：与发布/审批解耦

`security.owner in user_sids or template_has_vulnerable_acl(template)` 即可加班 ESC4（[find.py:2074-2094](../上游原文/Certipy/certipy/commands/find.py#L2074-L2094)）。它不受 `enabled`、`user_can_enroll`、`requires_approval` 限制，因为低权主体若能改模板，可以先打开注册权限和名称标志，再去走 ESC1。危险 ACE 的列表和扩展权限匹配在 `template_has_vulnerable_acl()`（[find.py:2096-2147](../上游原文/Certipy/certipy/commands/find.py#L2096-L2147)）：

- 危险普通权限：`GENERIC_ALL`、`WRITE_OWNER`、`WRITE_DACL`、`GENERIC_WRITE`；
- 对 `WRITE_PROPERTY`，还需扩展权限对象 GUID 为全对象 GUID `00000000-0000-0000-0000-000000000000` 且权限包含 `EXTENDED_RIGHT`，否则可能是对某属性的受控写，不同等全模板控制。

`can_user_enroll_in_template()` 的等价权限判断（[find.py:2149-2202](../上游原文/Certipy/certipy/commands/find.py#L2149-L2202)）包括 Enroll GUID、All-Extended-Rights GUID、标准控制访问与 `GENERIC_ALL`。结果对 SID 去重；若 `security` 读不到，行为会退化为不可注册而不是报错，需要看调用链的警告。

## 3. CA 漏洞函数：签发状态、注册权与协议面

`get_ca_vulnerabilities()`（[find.py:2204-2309](../上游原文/Certipy/certipy/commands/find.py#L2204-L2309)）先从 CA 属性取 `request_disposition`：

```text
# find.py:2229-2231
will_issue = request_disposition in ["Issue", "Unknown"]
user_can_enroll, enrollable_sids = self.can_user_enroll_in_ca(ca)
```

把 `Unknown` 纳入 `will_issue` 是有意偏保守：配置读取失败时宁可多报。后果是 RRP 失败或自定义策略模块返回意外值时，ESC6/ESC11 会与真正读取成功混淆。`can_user_enroll_in_ca()` 在 `security is None` 时返回 `(None, [])`（[find.py:2352-2382](../上游原文/Certipy/certipy/commands/find.py#L2352-L2382)），于是需要 `user_can_enroll` 的 ESC6 不会成立，但不需要它的 ESC7 仍可成立。

各分支：

- **ESC6**（[find.py:2236-2241](../上游原文/Certipy/certipy/commands/find.py#L2236-L2241)）：`user_specified_san == 'Enabled' and will_issue and user_can_enroll`。注意三个条件缺一，表示“标志存在于 CA”不一定“当前身份能用”。
- **非默认策略**（[find.py:2243-2249](../上游原文/Certipy/certipy/commands/find.py#L2243-L2249)）：只加 remark，不改变是否输出漏洞；自定义策略模块可能不遵守默认 `EditFlags` 解释。
- **ESC7**（[find.py:2251-2255](../上游原文/Certipy/certipy/commands/find.py#L2251-L2255)）：`ca_has_vulnerable_acl()` 只看当前用户 SID 是否拥有 `MANAGE_CA` 或 `MANAGE_CERTIFICATES`（[find.py:2311-2350](../上游原文/Certipy/certipy/commands/find.py#L2311-L2350)）。它不检查 owner。与 Certify 不同，若当前用户只是 CA 对象 owner 但未在 DACL 中显式有 Manage 权限，Certipy 该函数可能不报，需结合所有权单独审计。
- **ESC8**（[find.py:2258-2291](../上游原文/Certipy/certipy/commands/find.py#L2258-L2291)）：读取 `web_enrollment` 中 `http.enabled`、`https.enabled`、`https.channel_binding`。HTTPS 检查返回 None 时被转为字符串 `Unknown`（[find.py:586-594](../上游原文/Certipy/certipy/commands/find.py#L586-L594)），因此 `not channel_binding_enforced` 对 `Unknown` 为假，不会直接报；对应分支只加 remark。该模块不覆盖 RPC 中继判定，ESC8 标签的范围在报告中应写明是 Web Enrollment 面。
- **ESC11**（[find.py:2293-2297](../上游原文/Certipy/certipy/commands/find.py#L2293-L2297)）：只按 `enforce_encrypt_icertrequest == 'Disabled' and will_issue`，不要求 `user_can_enroll`。

## 4. Web Enrollment 与 channel binding 探测

`check_web_enrollment()`（[find.py:640-689](../上游原文/Certipy/certipy/commands/find.py#L640-L689)）构造 URL 时用解析出的 CA IP 作目标，同时把 `Host` 头设为 CA DNS 名，关闭重定向跟随，关闭证书校验，只有 401 才算启用。它对超时返回 False，对其他异常只记录后返回 False。这个函数的名称叫“check enabled”，实际测的是“未认证请求是否返回 401”，不是读 IIS 站点绑定；遇到 403 WAF 拦截、302 到登录页、静态维护页或代理超时都会误判为未启用。

`check_channel_binding()`（[find.py:691-786](../上游原文/Certipy/certipy/commands/find.py#L691-L786)）流程：

1. 选 NTLM 或 Kerberos（取决于 `do_kerberos`），先创建 `channel_binding=False` 的认证会话；
2. GET `https://<ip>/certsrv/`；若状态不是 401，说明服务器接受了不带绑定的认证，返回 False；
3. 否则用 `channel_binding=True` 的会话再 GET；非 401 返回 True（可认证且必须绑定）；仍为 401 则返回 None；
4. `NtlmNotSupportedError` 等异常会跳过（[find.py:784-786](../上游原文/Certipy/certipy/commands/find.py#L784-L786)）。

它的误差来源：测试账号密码错误或未授权会两次 401；IIS 认证配置与 HTTP 状态码可能被自定义错误页改变；Kerberos/NTLM 选择与工作站实际中继能力不同。因此 `Unknown` 不应被解读为“EPA 已启用”，而应回看 IIS 的 Extended Protection、`authPersistNonNTLM`、绑定证书和站点认证提供程序。

## 5. 小结

这份代码把“模板存在”“模板已发布”“当前用户能注册”“无需审批”“有客户端认证能力”等条件拆开判断，降低了把单字段当漏洞的噪音，但也暴露三个边界：读取失败（Unknown/None）与真正安全混在同一输出层；只按当前用户 SID；ESC8 只测 Web Enrollment 而不覆盖 RPC 全貌。检测设计应围绕这些边界安排原始配置采集与日志关联，而不是只复刻标签。

## 来源与许可

ly4k/Certipy，MIT，提交 `3ae34426c58d266a1979ff9607514c3d7fe1aa21`，取得日期 2026-12-20。原文和 LICENSE 保存在 [上游原文/Certipy](../上游原文/Certipy/README.md)。
