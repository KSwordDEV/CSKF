# Kerberos 攻击场景命令（R-WIN-20）

- 服务：Kerberos 域认证、票据请求与离线口令校验（KDC/AS/TGS） ｜ 端口：88/tcp+udp（Kerberos）、389/636/tcp（LDAP/LDAPS）、445/tcp（SMB）、135/tcp（RPC） ｜ 动作：枚举 SPN、请求 AS-REP/TGS 票据、转换 ccache/kirbi、离线破解与票据使用测试 ｜ 工具：`impacket-GetUserSPNs`、`impacket-GetNPUsers`、`impacket-getTGT`、`impacket-getST`、`impacket-ticketConverter`、`impacket-describeTicket`、`hashcat`、`klist` ｜ 适用系统与版本：Kali Linux Impacket v0.13.1、hashcat v7.1.2、MIT Kerberos 客户端；Windows 10/11/Server 内置 `klist.exe` ｜ 前提：已获授权域靶场；域账户或可匿名请求的账户；KDC 88/tcp+udp 可达；仅对授权的服务主体和测试账户操作 ｜ 占位符：`<DC>`、`<DOMAIN>`、`<USER>`、`<PASSWORD>`、`<NTHASH>`、`<TARGET_USER>`、`<SPN>`、`<CCACHE_FILE>`、`<KIRBI_FILE>`、`<HASH_FILE>`、`<WORDLIST>`、`<OUTPUT_FILE>`、`<USER_FILE>` ｜ 证据状态：文档核对

## SPN 与可 Kerberoast 账户枚举

`impacket-GetUserSPNs '<DOMAIN>/<USER>:<PASSWORD>' -dc-ip <DC> -request`
条件：已获授权域账户可查询 LDAP，需要核对具有 SPN 的服务账户是否可请求 TGS 时使用。
作用：枚举 SPN 对应账户并发起 TGS-REP 请求；先不加 `-request` 查看账户清单，再确认授权范围。
`impacket-GetUserSPNs '<DOMAIN>/<USER>:<PASSWORD>' -dc-ip <DC> -request-user <TARGET_USER> -outputfile <OUTPUT_FILE>`
条件：已定位单个授权测试服务账户，需要保存 Kerberoast 哈希时使用。
作用：仅对指定账户请求 TGS 并写入文件；请求会在 KDC 留下 4769 事件。
`impacket-GetUserSPNs '<DOMAIN>/<USER>@<DC>' -hashes :<NTHASH> -dc-ip <DC> -stealth`
条件：已持有有效 NTLM 哈希且希望减少请求噪声的授权测试场景使用。
作用：以哈希认证降低请求频率枚举 SPN；`-stealth` 只查看不直接请求票据。

## AS-REP 与票据请求

`impacket-GetNPUsers '<DOMAIN>/<USER>:<PASSWORD>' -dc-ip <DC> -request -outputfile <OUTPUT_FILE>`
条件：已获授权域账户，需要查找未启用 Kerberos 预认证的测试账户时使用。
作用：识别 `DONT_REQ_PREAUTH` 账户并请求 AS-REP 哈希；输出文件包含可离线校验数据。
`impacket-GetNPUsers '<DOMAIN>/' -dc-ip <DC> -usersfile <USER_FILE> -format hashcat -request`
条件：已获授权账户列表文件，需要批量核对预认证配置时使用。
作用：对文件中账户逐一检查；错配会触发 4768/4771 等认证失败日志，应控制范围与速率。
`impacket-getTGT '<DOMAIN>/<USER>:<PASSWORD>' -dc-ip <DC>`
条件：需要为授权测试账户获取 TGT 并保存 ccache 时使用。
作用：向 KDC 发起 AS-REQ 并写入当前目录或 `KRB5CCNAME` 指定的 ccache；随后可测试票据使用。
`impacket-getST '<DOMAIN>/<USER>:<PASSWORD>' -spn '<SPN>' -dc-ip <DC>`
条件：已获授权服务主体 SPN，需要模拟申请服务票据的测试流程时使用。
作用：通过 AS-REQ/TGS-REQ 申请指定 SPN 的票据；不同 SPN 类型与 S4U 场景需对照目标服务与授权范围。

## 票据转换与离线校验

`impacket-ticketConverter <KIRBI_FILE> <CCACHE_FILE>`
条件：需要在 Windows kirbi 与 MIT ccache 格式之间转换授权测试票据时使用。
作用：按文件扩展名或格式转换票据，便于在 Linux 客户端注入或分析。
`impacket-ticketConverter <CCACHE_FILE> <KIRBI_FILE>`
条件：已有 Linux ccache，需要转换为 Windows 可导入的 kirbi 时使用。
作用：生成 kirbi 文件；导入票据前核对服务、域和有效期，避免跨出授权范围。
`impacket-describeTicket <CCACHE_FILE>`
条件：需要核对票据主体、服务、加密类型和有效期时使用。
作用：显示票据元数据，辅助判断票据是否可用于目标服务。
`klist -c <CCACHE_FILE>`
条件：Linux 主机已设置 `KRB5CCNAME` 或需要检查指定 ccache 时使用。
作用：列出缓存中的 principal、服务票据和到期时间。
`hashcat -m 13100 '<HASH_FILE>' '<WORDLIST>'`
条件：已通过授权测试获得 Kerberos etype 23 TGS-REP 哈希，且有合法字典用于离线校验时使用。
作用：以 hashcat 模式 13100 校验 TGS-REP 哈希强度；仅用于授权测试和防御基线评估。
`hashcat -m 18200 '<HASH_FILE>' '<WORDLIST>'`
条件：已通过授权测试获得 Kerberos etype 23 AS-REP 哈希时使用。
作用：以 hashcat 模式 18200 校验 AS-REP 哈希强度；本机 hashcat 7.1.2 已通过 `--example-hashes` 核对模式编号。
`klist purge`
条件：Windows 主机需要清理当前测试会话中缓存的 Kerberos 票据时使用。
作用：清除当前登录会话的票据缓存，测试结束后减少凭据残留。

## 本机测量与判读说明

本机 WSL Kali 已核对 Impacket v0.13.1 的 `GetUserSPNs`、`GetNPUsers`、`getTGT`、`getST`、`ticketConverter`、`describeTicket` 工具存在及帮助；hashcat v7.1.2 已核对模式 `#13100 Kerberos 5, etype 23, TGS-REP` 与 `#18200 Kerberos 5, etype 23, AS-REP`；`klist`/`kinit`/`kvno` 可用。本机隔离的 MIT KDC 测试中 `impacket-getTGT` 出现 ASN.1 解码兼容性错误（`TagSet ... tags 0:32:16-64:32:26 not in asn1Spec`），因此 Kerberos 请求全链路在 AD 靶场验证，当前卡证据按文档核对。`GetUserSPNs -hashes`、`GetNPUsers -no-pass` 等哈希/Kerberos 认证分支仅在授权域环境使用。

## 预期输出与失败分支

- `KDC_ERR_PREAUTH_FAILED`、`Pre-authentication failed` 或 `KRB_AP_ERR_BAD_INTEGRITY`：口令错误、时钟偏差过大或预认证配置不匹配；先检查时间同步。
- `KDC_ERR_C_PRINCIPAL_UNKNOWN`、`KDC_ERR_S_PRINCIPAL_UNKNOWN`：账户或 SPN 不存在、域名语法错误；核对 `<USER>` 与 `<SPN>`。
- `KRB_AP_ERR_SKEW`（时钟偏差）或 `Clock skew too great`：客户端与 KDC 时间差超过默认策略；同步 NTP 后重试。
- `impacket-GetNPUsers` 输出空或 `no entries found`：账户已启用预认证、过滤条件不匹配或目录查询权限不足。
- `impacket-getTGT` 出现 ASN.1 解码错误：客户端与 KDC 实现/选项兼容性问题，换版本或在授权 AD 靶场重测。
- `hashcat` 报 `No hashes loaded`、`Token length exception`：哈希格式与 `-m 13100/18200` 不匹配；检查是否包含 etype 23，以及与 `-m` 模式对应。
- `pending checkpoints` 或速度异常：硬件/驱动不匹配；测试哈希校验只需确认流程，不应在共享主机长时间占用 GPU。

## 对应检测观测

- KDC：4768（AS-REQ/TGT 请求）、4769（TGS 请求，含加密类型 0x17/0x18）、4771（预认证失败）、4772（TGT 续期失败）；关注异常高的 TGS 请求、etype 23 降级和批量账户 AS-REP 请求。
- 目录与 SPN：LDAP 查询 `servicePrincipalName` 属性、4662 对象访问、SPN 枚举工具账户；Kerberoast 常表现为短时间内同账户请求多个 SPN 的 4769。
- 端点与网络：Impacket/hashcat 进程命令行、`KRB5CCNAME`/ccache 文件、kirbi 文件生成与读取；88/tcp+udp、389/636/tcp 的连接基线变化。
- 后续横向：拿到票据后的 SMB/WinRM/LDAP 访问会产生 4624/4625、5140/5145 或服务登录事件；关注票据主体与实际访问主机一致性。

## 来源与许可

- Impacket v0.13.1（Kali Linux 本机安装）：`GetUserSPNs`、`GetNPUsers`、`getTGT`、`getST`、`ticketConverter`、`describeTicket` 工具存在性与 `-h` 输出核对（2026-12-23）。
- hashcat v7.1.2 本机 `--example-hashes`：模式 13100（Kerberos 5, etype 23, TGS-REP）与 18200（Kerberos 5, etype 23, AS-REP）编号核对（2026-12-23）。
- MIT Kerberos 客户端 `klist`/`kinit`/`kvno` 与 Windows `klist` 文档；授权隔离 MIT KDC 上 `impacket-getTGT` 的 ASN.1 兼容性错误记录。
- 相关导航：[Windows 横向命令卡](README.md) ｜ [Kerberos 基础](../../../../../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/Kerberos基础.md) ｜ [票据申请与转换](../../../../../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/票据申请与转换.md) ｜ [Kerberoast 与 AS-REP](../../../../../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/Kerberoast与ASREP.md) ｜ [横向检测映射](../../检测映射.md) ｜ [RED-HANDOFF](../../../../../../RED-HANDOFF.md)
- 许可：Impacket 按其 BSD 风格许可；hashcat 按其 MIT 许可；MIT Kerberos 按其许可；本卡仅用于已授权测试与防御验证。
