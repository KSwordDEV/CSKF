# Kerberos 委派与票据（R-LAT-03）

- 服务：Active Directory Kerberos 委派（非约束、约束、RBCD）与 S4U2Self/S4U2Proxy ｜ 端口：88/tcp、389/tcp、636/tcp、445/tcp、135/tcp ｜ 动作：查询委派配置、申请服务票据、测试 S4U2Self/U2U、转换与校验 ccache 票据 ｜ 工具：`impacket-findDelegation`、`impacket-getST`、`impacket-getTGT`、`impacket-ticketer`、`impacket-ticketConverter`、`klist` ｜ 适用系统与版本：Kali GNU/Linux Rolling（Impacket 0.13.1、MIT krb5 工具） ｜ 前提：仅限明确授权的 AD 靶场；已有可用域账号或票据；目标账户/SPN 允许对应委派路径；时钟偏差需在域默认容忍窗口内 ｜ 占位符：`<DOMAIN>`、`<USER>`、`<PASSWORD>`、`<NTHASH>`、`<DC_IP>`、`<SPN>`、`<TARGET_USER>`、`<DELEGATE_USER>`、`<DOMAIN_SID>`、`<TICKET_FILE>`、`<CCACHE_FILE>` ｜ 证据状态：文档核对

## 查询与申请服务票据

`impacket-findDelegation '<DOMAIN>/<USER>:<PASSWORD>' -dc-ip <DC_IP> -target-domain <DOMAIN>`
条件：已授权测试域账号，且域控 LDAP 可达时使用。
作用：枚举非约束、约束与基于资源的委派关系，输出账户、委派类型和目标 SPN；查询结论需要结合 `userAccountControl` 位与 ACL 复核，不能只看单一命令行输出。

`impacket-getTGT -hashes :<NTHASH> -dc-ip <DC_IP> '<DOMAIN>/<USER>'`
条件：已获得授权测试账号的 NTLM 哈希，准备获取 TGT 供后续 S4U2Proxy 或票据转换测试时使用。
作用：向 `<DC_IP>` 请求该账号 TGT 并保存为 ccache；本机使用精简 MIT KDC 时曾出现 ASN.1 `TagSet` 兼容性错误，真实域控与 MIT KDC 的兼容性需分别记录。

`impacket-getST -spn <SPN> -impersonate <TARGET_USER> -dc-ip <DC_IP> '<DOMAIN>/<DELEGATE_USER>:<PASSWORD>'`
条件：已确认 `<DELEGATE_USER>` 对目标 SPN 具备约束委派/RBCD 权限，并明确授权测试 S4U2Self 与 S4U2Proxy 时使用。
作用：以 `<DELEGATE_USER>` 身份请求针对 `<SPN>` 的服务票据并模拟 `<TARGET_USER>`；成功后把工具输出的 ccache 文件路径作为 `<CCACHE_FILE>` 使用。

`impacket-getST -self -spn <SPN> -impersonate <TARGET_USER> -dc-ip <DC_IP> '<DOMAIN>/<USER>:<PASSWORD>'`
条件：只验证 S4U2Self 阶段、不请求 S4U2Proxy 转发票据时使用。
作用：仅发起 S4U2Self 请求以观察服务能否为 `<TARGET_USER>` 获取服务票据；这一步成功不代表已经获得可转发的最终票据。

## 票据构造、转换与校验

`impacket-ticketer -nthash <NTHASH> -domain <DOMAIN> -domain-sid <DOMAIN_SID> -spn <SPN> -user-id 500 <TARGET_USER>`
条件：仅在授权靶场验证服务票据伪造检测、且持有目标服务密钥或相关密钥材料时使用。
作用：使用服务账户密钥构造带 `<SPN>` 的 Silver Ticket；省略 `-spn` 会转为 Golden Ticket 构造路径，二者都需要域 SID、密钥与目标 SPN 前提，禁止在未授权环境测试。

`impacket-ticketConverter <TICKET_FILE> <CCACHE_FILE>`
条件：已取得 kirbi 或 ccache 格式票据，且需要转换为当前 Impacket 工具可读取的 ccache 格式时使用。
作用：在两种票据格式间转换并写入 `<CCACHE_FILE>`；转换只改变文件格式，不修复过期、签名错误或 SPN 不匹配的票据。

`KRB5CCNAME=<CCACHE_FILE> klist`
条件：环境已安装 MIT krb5 客户端，且需要确认 `<CCACHE_FILE>` 中票据主体、服务 SPN 与有效期时使用。
作用：列出指定 ccache 中的票据并检查是否即将过期；若票据与目标 SPN、账号或域不匹配，后续 SMB/Kerberos 服务认证会失败。

判读：委派属性查询与 PowerShell/LDAP 方法见 [委派查询](../../../../../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/委派查询.md)；RBCD 和 Shadow Credentials 的写入与清理见 [RBCD 与 Shadow Credentials](../Windows横向/RBCD与ShadowCredentials.md)；基础票据申请与 Kerberos 命令见 [票据申请与转换](../../../../../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/票据申请与转换.md)。

## 预期输出与失败分支

- `KDC_ERR_S_PRINCIPAL_UNKNOWN` 或 `Server not found in Kerberos database`：目标 SPN 拼写、服务账号或 DNS 名称不匹配；先核对目标主机 FQDN 与 SPN。
- `KDC_ERR_BADOPTION`：委派关系不允许该 S4U2Self/S4U2Proxy 请求，或受保护用户/策略限制；检查委派配置与目标账户限制。
- 认证或票据校验失败并提示时钟偏差：本地时间与域控偏差超过容忍范围；校正时间后重新申请，不要修改票据时间字段。
- `KRB5CCNAME` 指向的文件不存在或权限错误：确认 `getST`/`getTGT`/`ticketConverter` 实际输出路径，并以当前用户可读权限保存。
- 本机使用 MIT KDC 测试时出现 ASN.1 `TagSet` 解析错误：这是 Impacket 与简化 KDC 的兼容性失败分支，不代表真实 AD 域控返回相同结果；需在授权 AD 靶场复核。

## 对应检测观测

- 域控：4768 TGT 请求、4769 服务票据请求、4771 预认证失败、4776 NTLM 认证；关注异常 SPN、异常主体组合与短时间大量 S4U2Self/S4U2Proxy。
- 目录：委派属性 `msDS-AllowedToDelegateTo`、`msDS-AllowedToActOnBehalfOfOtherIdentity` 与 `userAccountControl` 的读取记录，以及 5136 属性修改事件。
- 主机：服务账户登录 4624、可疑 Kerberos 服务票据使用、服务进程与异常访问目标 SPN 的关联。
- 票据异常：同一账号在短时间内请求多个 SPN、票据主体与实际登录主机不一致、过期/伪造票据导致的认证失败。

## 来源与许可

- 本机核对 Kali GNU/Linux Rolling 中 Impacket 0.13.1 的 `findDelegation`、`getST`、`getTGT`、`ticketer`、`ticketConverter` 帮助信息；在精简 MIT KDC 上观察到 TGT 请求的 ASN.1 兼容性失败。
- 委派机制参考 Microsoft Learn 的 Kerberos 委派文档与公开 AD 安全研究；Impacket 按上游 BSD 风格许可，MIT krb5 按 MIT 许可执行。
