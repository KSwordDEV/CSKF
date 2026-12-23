# ADCS 扩展与 CA 持久化（R-LAT-19）

- 服务：Active Directory Certificate Services（ADCS）、CA Web Enrollment/RPC/DCOM、LDAP 与 PKINIT ｜ 端口：80/tcp、443/tcp、135/tcp、389/tcp、636/tcp ｜ 动作：枚举证书模板与 ESC9–16 线索、申请证书、证书认证、检查 CA/NTAuth 与持久化风险 ｜ 工具：`certipy-ad`、`certutil`、`ldapsearch`、PowerShell ADCS 管理命令 ｜ 适用系统与版本：Kali GNU/Linux Rolling（Certipy v5.1.0、OpenLDAP 2.6.14）；Windows Server（Certutil、ADCS 管理工具） ｜ 前提：仅限明确授权的 ADCS 靶场；CA 与模板状态可回滚；证书申请、模板修改或 NTAuth 变更单独记录授权与清理方案 ｜ 占位符：`<DOMAIN>`、`<USER>`、`<PASSWORD>`、`<DC_IP>`、`<CA_NAME>`、`<TEMPLATE>`、`<TARGET_UPN>`、`<TARGET_DNS>`、`<PFX_FILE>`、`<OUTPUT_PREFIX>`、`<TARGET_ACCOUNT>`、`<CERT_FILE>` ｜ 证据状态：文档核对

## 模板枚举与证书申请

`certipy-ad find -u <USER>@<DOMAIN> -p <PASSWORD> -dc-ip <DC_IP> -enabled -vulnerable -stdout`
条件：已取得授权域账号、LDAP/LDAPS 可达，并在授权 ADCS 靶场只读枚举已启用且可能存在脆弱配置的模板时使用。
作用：`-enabled` 只显示已启用模板，`-vulnerable` 过滤 Certipy 判定的 ESC 风险，`-stdout` 在终端输出结果。

`certipy-ad find -u <USER>@<DOMAIN> -p <PASSWORD> -dc-ip <DC_IP> -enabled -vulnerable -json -output <OUTPUT_PREFIX>`
条件：需要保存可复核查验结果、且不修改 ADCS 配置时使用。
作用：`-json` 输出结构化结果，`-output` 指定输出前缀；结果仍只是模板与权限线索，不代表可直接申请成功。

`certipy-ad req -u <USER>@<DOMAIN> -p <PASSWORD> -dc-ip <DC_IP> -ca <CA_NAME> -template <TEMPLATE> -upn <TARGET_UPN> -dns <TARGET_DNS>`
条件：仅在授权靶场验证指定模板的证书申请路径、且已确认不会影响共享 CA 或生产证书时使用。
作用：`-ca` 指定 CA 名称，`-template` 指定模板，`-upn`/`-dns` 指定 SAN 主体；成功后会生成 PFX，需按证据要求加密保存并安排清理。

`certipy-ad auth -pfx <PFX_FILE> -dc-ip <DC_IP>`
条件：已取得授权测试证书、需要验证 PKINIT 认证与证书主体映射时使用。
作用：`-pfx` 载入证书与私钥并尝试向域控做 PKINIT 认证；若模板允许 `UnPAC-the-hash`，输出中可能包含可核对的主体哈希信息，需用 `describeTicket` 交叉验证。

`certipy-ad ca -u <USER>@<DOMAIN> -p <PASSWORD> -dc-ip <DC_IP> -ca <CA_NAME> -list-templates`
条件：账号具备 CA 管理/读取权限且授权核对 CA 已发布模板与审批配置时使用。
作用：`-ca` 指定目标 CA，`-list-templates` 列出 CA 端模板；涉及启用/禁用模板、签发/拒绝请求或修改官员/经理的操作必须另行记录授权。

`certipy-ad shadow auto -u <USER>@<DOMAIN> -p <PASSWORD> -dc-ip <DC_IP> -account <TARGET_ACCOUNT>`
条件：仅在授权 ADCS 靶场验证 Shadow Credentials 与证书认证链时使用；会修改目标对象 `msDS-KeyCredentialLink`，需事先取得回滚授权。
作用：`-account` 指定目标账号，`shadow auto` 检查并尝试添加/清理 KeyCredential；执行前记录对象状态，执行后立即核对并回滚。

## CA 持久化与吊销边界核对

`certutil -dspublish -f <CERT_FILE> NTAuthCA`
条件：仅限在隔离授权的企业 CA/目录恢复演练中，经书面批准模拟 NTAuth 证书发布；禁止对生产 CA 或真实域执行。
作用：把 `<CERT_FILE>` 发布到 `NTAuthCA`，会影响域内对证书的信任判定；必须同时记录 CA/目录快照、恢复步骤和吊销措施。

判读：ADCS 基础枚举与证书申请见 [ADCS_ESC](ADCS_ESC.md)，Certipy 子命令与认证选项见 [certipy](../../../../../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/certipy.md)，Windows 侧 ADCS 查询见 [ADCS 命令](../Windows横向/ADCS命令.md)。ESC9–16、Certifried（CVE-2022-26923）、KB5014754 主体绑定、PKINIT UnPAC、DPERSIST/PERSIST、NTAuth 伪造与吊销盲区均应按本机补丁与 CA 配置逐项核对；本文不把公开利用前提当作已复现结果。

## 预期输出与失败分支

- `find` 输出 `Not vulnerable`、空结果或模板被拒绝访问：当前补丁/ACL 配置已阻断对应 ESC 路径；以输出中的模板权限和 CA 配置为准。
- `CERTSRV_E_TEMPLATE_DENIED`、`CERTSRV_E_ENROLL_DENIED`、`CERTSRV_E_SIGNATURE_REJECTED` 或 `Access is denied`：模板权限、审批、CA 策略或签名要求阻止申请，属于防护生效。
- `auth` 返回 `KDC_ERR_PREAUTH_FAILED`、证书不受信任、`KDC_ERR_CLIENT_NAME_MISMATCH` 或无法建立 PKINIT：证书映射、EKU、CA 信任、主体绑定或时间同步不满足，不能当作域认证成功。
- `certipy-ad shadow auto` 返回权限不足、对象不支持 KeyCredential 或清理失败：记录对象原有属性并停止继续写入，避免破坏账号状态。
- CA 模板/证书链变化后出现签发失败或全域名验证异常：立即按授权回滚流程恢复 CA/目录快照并核对 CRL 与 NTAuth 状态。

## 对应检测观测

- CA 主机：Certificate Services 4886/4887/4888 证书请求、签发、拒绝；证书模板与 CA 配置变更审计；`certutil`/`certipy` 的证书申请来源与异常 SAN。
- 域控与 LDAP：4662/5136/5137 对模板、`NTAuthCA`、CA 对象和对象属性的修改；异常 LDAP 绑定与证书模板读取。
- Kerberos/PKINIT：4768/4769/4770 异常证书主体、`PKINIT` 预认证、同一主体短时间内多次票据请求；结合终端证书存储变化。
- 端点：`msDS-KeyCredentialLink` 修改、异常 PFX 文件、证书存储新增；结合 [横向检测映射](../../检测映射.md) 与 [Sigma 规则](../../../../../检测响应/Sigma规则/README.md)。

## 来源与许可

- 本机核对 Kali GNU/Linux Rolling 中 Certipy v5.1.0 的 `find -h`、`req -h`、`auth -h`、`ca -h`、`shadow -h`，以及 `certutil`/OpenLDAP 命令帮助；未在真实 ADCS 环境申请证书或修改 CA 配置。
- ESC 分类、KB5014754、PKINIT 与 CA 审计语义参考 Certipy 上游说明及 Microsoft Learn ADCS/证书服务文档；Certipy 与 OpenLDAP 按各自开源许可执行。
