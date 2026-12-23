# Kerberos 票据申请、缓存与转换（R-WIN-13）

- 服务：Kerberos 认证、TGT/TGS 票据、ccache/kirbi 票据缓存 ｜ 端口：88/tcp+udp（KDC）、389/636/tcp（LDAP）、445/tcp（依赖 Kerberos 的 SMB 等） ｜ 动作：申请 TGT 与服务票据、设置 `KRB5CCNAME`、查看与描述票据、ccache 与 kirbi 互转、识别时间偏差与票据格式错误 ｜ 工具：`kinit`、`klist`、`kdestroy`、`impacket-getTGT`、`impacket-getST`、`impacket-describeTicket`、`impacket-ticketConverter`（Impacket 0.13.1） ｜ 适用系统与版本：Kerberos 5 客户端（WSL Kali）、Impacket 0.13.1；面向 Windows 10/11、Windows Server 与 Active Directory ｜ 前提：已获授权的域账户、口令/哈希或有效票据；KDC 88 可达、DNS/SPN 可解析、客户端与 KDC 时间偏差在允许窗口内；票据文件等同凭据，仅存放在受控临时位置并在测试后删除 ｜ 占位符：`<TARGET>`、`<DOMAIN>`、`<REALM>`、`<KDC_IP>`、`<USER>`、`<PASSWORD>`、`<LMHASH>`、`<NTHASH>`、`<SPN>`、`<SERVICE>`、`<CCACHE_FILE>`、`<KIRBI_FILE>`、`<KRB5_CONF>`、`<KEYTAB_FILE>`、`<COMMAND>` ｜ 证据状态：靶场实测

## 票据申请与缓存环境

`kinit <USER>@<REALM>`
条件：已获授权的域账户、KDC 88/tcp+udp 可达且系统默认 `krb5.conf` 指向正确 realm 时使用。
作用：请求初始 TGT 并写入当前凭据缓存；口令错误返回 `Preauthentication failed` 或 `Password incorrect`，realm/用户不存在则返回对应客户端未知错误。
`KRB5_CONFIG=<KRB5_CONF> kinit <USER>@<REALM>`
条件：隔离测试需要显式指定独立 `krb5.conf` 或避免修改系统默认配置时使用。
作用：仅本次命令使用指定配置文件请求 TGT；`KRB5_CONFIG` 应指向受控配置文件，测试后删除临时票据缓存。
`kinit -k -t <KEYTAB_FILE> <USER>@<REALM>`
条件：已有授权服务账户 keytab、需要无交互获取 TGT 时使用。
作用：使用 keytab 中的密钥申请票据；keytab 权限过宽或主体不匹配会失败，应限制文件权限并纳入清理。
`klist`
条件：需要确认默认缓存中是否存在 TGT、服务票据及有效期时使用。
作用：列出默认凭据缓存内容；默认 `krb5cc` 不存在时会显示 `No credentials cache found`。
`klist -e`
条件：需要查看票据使用的加密类型时使用。
作用：显示票据的 encryption types；出现 RC4 等较弱类型时需结合目标策略判断是否为降级或兼容。
`export KRB5CCNAME=<CCACHE_FILE>`
条件：需要让后续 Kerberos 工具使用指定缓存而不是默认缓存时使用；仅影响当前 shell 会话。
作用：设置 `KRB5CCNAME` 环境变量；路径错误或权限不足时后续工具报缓存未找到或权限错误。
`KRB5CCNAME=<CCACHE_FILE> klist`
条件：需要在不修改当前 shell 环境的情况下核对指定缓存时使用。
作用：临时指定缓存文件查看票据主体、服务名与有效期；文件权限应与当前用户匹配。
`kdestroy`
条件：测试结束时需要从当前缓存中移除票据，避免凭据被后续命令误用时使用。
作用：销毁当前默认缓存中的票据；缓存文件仍需手工确认删除，不能仅依赖环境变量失效。

## Impacket 申请与使用票据

`impacket-getTGT -dc-ip <KDC_IP> <DOMAIN>/<USER>:<PASSWORD>`
条件：已获授权域账户口令、KDC 可达且需要生成 ccache 票据时使用。
作用：向 KDC 请求 TGT 并默认在当前目录保存 `<USER>.ccache`；目标、时间偏差、账户状态或 AS-REP 编码异常都会导致请求失败。
`impacket-getTGT -dc-ip <KDC_IP> -hashes <LMHASH>:<NTHASH> <DOMAIN>/<USER>`
条件：已有有效 NTLM 哈希、目标允许 Kerberos 预认证且需要申请 TGT 时使用。
作用：使用哈希完成 Kerberos 预认证并保存 ccache；哈希格式错误与 KDC 拒绝需区分记录。
`impacket-getTGT -dc-ip <KDC_IP> -k -no-pass <DOMAIN>/<USER>`
条件：已有有效 ccache、需要通过 `KRB5CCNAME` 或当前目录缓存继续请求或转换票据时使用。
作用：从已有缓存读取凭据并跳过口令提示；缓存缺失时输出 `CCache file is not found`。
`impacket-getST -dc-ip <KDC_IP> -spn <SPN> -k -no-pass <DOMAIN>/<USER>`
条件：已持有有效 TGT、SPN 可解析且目标允许对应服务票据请求时使用。
作用：使用 TGT 请求指定 SPN 的服务票据并保存为 ccache；SPN 拼写、服务主体不存在或委派限制会返回 KDC 错误。
`impacket-getST -dc-ip <KDC_IP> -spn <SPN> -altservice <SERVICE> -k -no-pass <DOMAIN>/<USER>`
条件：仅在已获授权验证服务票据转换/别名行为时使用。
作用：请求服务票据并把 sname/SPN 设置为指定服务名；`-altservice` 会改变票据的服务名，需确认目标授权与票据使用范围。
`KRB5CCNAME=<CCACHE_FILE> impacket-psexec -k -no-pass <DOMAIN>/<USER>@<TARGET> <COMMAND>`
条件：已有针对目标服务 SPN 的有效票据、DNS/主机名匹配且目标接受 Kerberos 认证时使用。
作用：以 Kerberos 票据而非明文口令发起远程执行；票据过期、SPN 不匹配或时钟偏差会导致认证失败，命令仍应在授权隔离环境执行。
`impacket-describeTicket <CCACHE_FILE>`
条件：需要离线查看票据主体、服务名、Flags、KeyType 或尝试解密票据内容时使用。
作用：解析 ccache 并输出票据元数据；未提供服务账户密钥时会提示 `Could not find the correct encryption key!`，这是未提供解密密钥的正常分支。
`impacket-ticketConverter <CCACHE_FILE> <KIRBI_FILE>`
条件：需要把 Linux 侧 ccache 转换为 Windows 侧可导入的 kirbi 格式时使用。
作用：转换票据格式并保留主体与票据内容；输出文件仍属于敏感凭据，使用后立即清理。
`impacket-ticketConverter <KIRBI_FILE> <CCACHE_FILE>`
条件：需要把 kirbi 格式票据转换回 ccache 供 Impacket/Linux 工具使用时使用。
作用：反向转换票据格式；可用 `-b` 处理 base64 包裹的 kirbi 输入，转换后应核对文件权限与内容。

## 本地核对与判读

`impacket-getTGT -h`
条件：需要核对当前 Impacket 版本的 `-hashes`、`-no-pass`、`-k`、`-aesKey`、`-dc-ip`、`-service` 参数时使用。
作用：显示 getTGT 帮助与身份格式 `[domain/]username[:password]`；版本不同会影响参数与错误提示。
`impacket-getST -h`
条件：需要核对 `-spn`、`-altservice`、`-impersonate`、`-self`、`-u2u`、`-renew` 等参数时使用。
作用：显示 getST 帮助；S4U2Self/委派类参数属于改变票据身份语义的高敏感操作，只能在明确授权的测试中使用。
`impacket-describeTicket -h`
条件：需要核对票据解析与可选的 `-p`、`--rc4`、`--aes`、`--asrep-key` 解密参数时使用。
作用：显示描述工具的票据解密凭据选项；未提供密钥时只能读取缓存元数据，不能据此判断票据内容无效。
`impacket-ticketConverter -h`
条件：需要核对 ccache/kirbi 转换的方向、`-b` base64 输入选项时使用。
作用：显示转换工具帮助；输入格式错误会报 `is_kirbi_file` 相关异常，应先用 `klist` 或 `describeTicket` 确认输入。

判读：本机 WSL Kali 隔离环境使用本地 MIT KDC 生成的 ccache 进行实测：`klist` 能显示默认 principal 与 `krbtgt/<REALM>@<REALM>`，`klist -e` 可核对加密类型；`impacket-describeTicket` 能读取主体、服务名、起止时间、Flags 与 KeyType，在未提供服务账户密钥时输出 `Could not find the correct encryption key!`；`impacket-ticketConverter` 完成 ccache→kirbi 与 kirbi→ccache 往返转换，并输出 `converting ...`、`[+] done`，转换后的 ccache 仍可由 `describeTicket` 解析出相同主体与会话密钥信息。`impacket-getTGT` 对本地 MIT KDC 测试返回 ASN.1 `TagSet` 与 `EncASRepPart` 不匹配的兼容性错误，`getST` 未对真实服务 SPN 验证成功；相关命令语法与参数按 Impacket 0.13.1 帮助核对，不能把本地兼容性失败当作用户凭据错误。

## 预期输出与失败分支

- `klist` 返回 `No credentials cache found`：当前 `KRB5CCNAME` 未设置、缓存路径不存在或已销毁；核对环境变量与文件权限后再申请票据。
- `kinit` 返回 `Cannot find KDC for realm`、`Client not found in Kerberos database` 或 `Preauthentication failed`：realm/DNS 配置、用户名、口令或账户状态不匹配；不要连续盲试导致锁定。
- `Clock skew too great`、`KRB_AP_ERR_SKEW`：客户端与 KDC 时间偏差超出策略；在隔离环境核对时间同步，不能通过关闭安全策略掩盖问题。
- `impacket-getTGT` 出现 ASN.1/TagSet 解析异常：可能是客户端库与 KDC 实现/协议扩展不兼容；记录版本与响应分支，改用兼容客户端或授权靶机验证。
- `impacket-getST` 返回 `KDC_ERR_S_PRINCIPAL_UNKNOWN`、`KDC_ERR_BADOPTION` 或委派相关错误：SPN 不存在、服务账号不允许委派或票据请求超出授权范围；检查 SPN 与账户属性。
- `describeTicket` 提示 `Could not find the correct encryption key!`：说明票据加密部分未被解密，并非文件损坏；提供对应服务账户密钥或只使用元数据。
- `ticketConverter` 报输入格式错误或找不到文件：输入既不是有效 ccache 也不是 kirbi，或路径/权限错误；先用 `file`、`klist` 或工具帮助核对。
- 使用票据远程认证失败：核对目标 SPN、DNS 主机名、票据有效期、`KRB5CCNAME` 指向及目标是否接受 Kerberos；票据过期或被撤销时重新在授权范围申请。

## 对应检测观测

- 域控 Kerberos 日志：Security 4768（TGT 请求，关注客户端地址、加密类型与账户）、4769（服务票据请求，关注 SPN、服务名、加密类型与重复请求）、4770（票据续期）、4771（预认证失败）；失败集中在 4771 时需关注锁定与探测行为。
- Security 4624 登录类型 3（网络登录）与 4648（显式凭据使用）：Kerberos 网络认证通常与 TGS 请求时间线对应；结合账户、来源主机与服务类型判断。
- 异常票据特征：4769 中出现大量不同 SPN、RC4 加密降级、服务票据请求与正常业务不匹配、票据有效期或客户端地址异常；需结合授权测试窗口和账户基线。
- 网络与端点：88/tcp+udp、389/636/tcp、445/tcp 的 KDC/LDAP/SMB 流量；客户端侧 `kinit`、`impacket-getTGT`、`getST` 进程与票据文件，EDR 可对凭据缓存访问或异常票据操作告警。
- 本地票据文件：`ccache`、`kirbi` 文件出现在非预期目录、权限过宽或与其他凭据文件同目录，应纳入主机取证与清理核查。

## 来源与许可

- MIT Kerberos 文档：`kinit`、`klist`、`kdestroy`、keytab 与 `KRB5CCNAME` 行为；Kerberos 5 票据与时钟偏差要求。
- Impacket 0.13.1：本地 WSL Kali 执行 `getTGT/getST/describeTicket/ticketConverter -h` 与隔离 MIT KDC 环境票据解析、格式转换测试（2026-12-23）；ASN.1 TagSet 兼容性错误与未解密分支按本地输出记录。
- Microsoft 文档：Active Directory Kerberos 认证、4768/4769/4770/4771 事件与票据策略；Windows 安全审计登录类型说明。
- 许可：MIT Kerberos 按其 MIT 许可；Impacket 按其仓库 Apache-2.0 许可；Microsoft 文档按其 CC BY 4.0 条款；本卡仅用于已授权演练与防御验证。
