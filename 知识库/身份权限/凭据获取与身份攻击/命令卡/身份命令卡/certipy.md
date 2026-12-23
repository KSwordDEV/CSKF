# ADCS 枚举与利用（R-IDN-10）

- 服务：Active Directory Certificate Services（ADCS）模板、CA、证书申请与目录/票据认证操作 ｜ 端口：389/tcp、636/tcp、80/tcp、443/tcp、135/tcp、445/tcp ｜ 动作：查找易受攻击模板、申请证书、用证书做 LDAP/Kerberos 认证、读取和管理 Shadow Credentials 与 CA 模板 ｜ 工具：`certipy-ad` ｜ 适用系统与版本：Kali GNU/Linux Rolling（Certipy v5.1.0，命令名仅 `certipy-ad`，没有 `certipy` 别名） ｜ 前提：明确授权的 ADCS/AD 靶场；有效域账号或已有证书；具有查询/申请/管理权限；仅做授权验证，不进行未授权证书签发或持久化 ｜ 占位符：`<USER>`、`<DOMAIN>`、`<PASSWORD>`、`<DC_IP>`、`<OUTPUT_PREFIX>`、`<CA_NAME>`、`<TEMPLATE>`、`<TARGET_UPN>`、`<PFX_FILE>`、`<TARGET_ACCOUNT>` ｜ 证据状态：文档核对

## 枚举模板与 CA

`certipy-ad find -u '<USER>@<DOMAIN>' -p '<PASSWORD>' -dc-ip <DC_IP> -stdout -vulnerable`
条件：已授权测试域账号，需要快速筛查 ESC 类易受攻击模板和证书服务配置时使用。
作用：通过 LDAP 查询 ADCS 配置，输出易受攻击模板、CA、权限与 ESC 条件说明；若模板显示不可用或权限不足，应结合普通模板查询结果复核。

`certipy-ad find -u '<USER>@<DOMAIN>' -p '<PASSWORD>' -dc-ip <DC_IP> -output <OUTPUT_PREFIX> -json`
条件：需要保留完整枚举结果、供离线分析和复核模板字段时使用。
作用：将完整 JSON/文本结果输出到 `<OUTPUT_PREFIX>` 开头的文件；结果包含模板、CA、ACL 与 ESC 线索，属于敏感测试数据，应限制保存位置和访问权限。

`certipy-ad ca -u '<USER>@<DOMAIN>' -p '<PASSWORD>' -dc-ip <DC_IP> -ca <CA_NAME> -list-templates`
条件：已定位目标 CA，并且当前账号有查询 CA 模板配置的权限时使用。
作用：列出指定 CA 发布的模板；失败时检查 CA 名称、CA 服务可达性与认证权限。

## 申请证书与认证

`certipy-ad req -u '<USER>@<DOMAIN>' -p '<PASSWORD>' -dc-ip <DC_IP> -ca <CA_NAME> -template <TEMPLATE> -upn '<TARGET_UPN>'`
条件：仅在明确授权测试模板滥用路径（例如可申请高权限 UPN 的证书）时使用。
作用：向 `<CA_NAME>` 的指定模板提交证书请求并写入 `<TARGET_UPN>` 的 UPN；模板权限、申请审批和约束条件由 CA 策略决定，成功后会生成 PFX 文件。

`certipy-ad auth -pfx <PFX_FILE> -dc-ip <DC_IP> -ldap-shell`
条件：已获得合法授权测试证书，需要验证证书到的 Kerberos 或 LDAP 认证能力时使用。
作用：使用 PFX 证书认证并尝试进入 LDAP shell；证书口令按 `certipy-ad auth -h` 的交互提示提供，不把敏感口令写入命令行历史。认证结果取决于证书模板、PKINIT 配置与账号权限。

## Shadow Credentials 与配置读取

`certipy-ad shadow auto -u '<USER>@<DOMAIN>' -p '<PASSWORD>' -account <TARGET_ACCOUNT> -dc-ip <DC_IP>`
条件：明确授权测试 `msDS-KeyCredentialLink` 写入路径，且当前账号对目标账户或所属对象有写权限时使用。
作用：尝试为目标账户写入临时密钥凭据并走申请证书/PKINIT 流程；使用后应在授权范围内清理，并检查目标对象属性变化和目录日志。

`certipy-ad shadow list -u '<USER>@<DOMAIN>' -p '<PASSWORD>' -account <TARGET_ACCOUNT> -dc-ip <DC_IP>`
条件：只读检查目标账户是否存在 `msDS-KeyCredentialLink` 时使用。
作用：读取目标账户的 Shadow Credentials 条目，用于确认配置或验证清理结果；无写权限时仍可能可读，读取不到不能直接断定不存在。

## 预期输出与失败分支

- `certipy-ad: command not found`：本机 v5.1.0 只提供 `certipy-ad` 命令；不要使用旧文档中的 `certipy` 别名，可用 `certipy-ad --help` 核对子命令。
- LDAP 连接失败、`Signing required` 或通道绑定错误：检查 DC IP、LDAPS 端口与 LDAP 签名/通道绑定策略；只有在目标允许时才可能中继或匿名查询。
- 模板不可用或未显示 ESC：首先确认账号有读取模板权限、模板已由 CA 发布、目标域名与 `-dc-ip` 匹配；再用 `find -vulnerable` 与不带筛选的 `find` 对照。
- `req` 失败（权限不足、模板禁用、需要审批、CA 拒绝）：记录 CA 返回的失败原因，不绕过 CA 审批；证书签发受模板 ACL、发行要求与 CA 策略约束。
- 证书认证失败：核对 PFX 口令、证书 EKU、UPN/SID、时间有效性与 PKINIT 配置；不要把证书文件存在等同于认证成功。
- Shadow 操作报权限不足或属性不可写：检查账号对目标对象的 ACL 及 `msDS-KeyCredentialLink` 写入权限；未授权时停止并报告失败分支。

## 对应检测观测

- DC/CA 审计：证书模板修改（CA 日志与目录 5136）、证书申请/颁发失败与成功事件；关注异常模板、异常 UPN/SID 和证书请求来源。
- 目录：`msDS-KeyCredentialLink` 属性写入、对象属性读取与 ACL 变更；ADCS 中继常伴随 LDAP 绑定失败、Kerberos PKINIT 认证与 4768/4769 异常。
- Windows 事件：CA 的 `Microsoft-Windows-CertificateServices-Client` 与 `CertificationAuthority` 日志、4886/4887 等证书请求事件、账户登录与证书映射事件。
- 网络侧：短时间内大量 LDAP 查询、证书申请流量、LDAPS/HTTP 证书注册端点访问；针对异常 CA 管理接口的访问应纳入监控。

## 来源与许可

- Certipy v5.1.0 `certipy-ad find/req/auth/ca/shadow/template/relay/account/cert -h` 输出（本机核对）；ADCS ESC 条件参考公开 ADCS 安全研究与 Microsoft Learn 的证书服务文档；Certipy 许可按上游仓库执行。本文仅用于授权 ADCS 靶场。
