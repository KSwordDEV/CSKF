# SNMP 系统信息读取（R-NET-01）

- 服务：SNMP（v1/v2c 社区串与 v3 USM 用户） ｜ 端口：161/udp（目标地址后冒号指定非默认端口） ｜ 动作：读取系统子树、v3 authPriv 加密认证读取、读写社区区分与受控 SET 核对、超时重试控制与 `snmp-check` 服务枚举 ｜ 工具：`snmpwalk`、`snmpget`、`snmpbulkwalk`、`snmpset`、Kali 命令 `snmp-check`（源包名 `snmpcheck`） ｜ 适用系统与版本：Linux NET-SNMP 5.9.x（原 R-NET-01 靶场实测 5.9.5.2；补写核对 Kali 源包 `net-snmp 5.9.5.2+dfsg-5`，现行二进制包同名同版本）与 `snmpcheck 1.9-0kali2`（Ruby `snmpcheck.rb` v1.9） ｜ 前提：UDP 161 可达且已书面授权；v3 authPriv 需设备已配置对应 USM 用户名与认证/加密口令且口令均不少于 8 字节；任何 `snmpset` SET 写入仅限隔离授权靶场专用测试对象并先记录原值；生产网络只做只读核对 ｜ 占位符：`<TARGET_IP>`、`<COMMUNITY>`、`<WRONG_COMMUNITY>`、`<RW_COMMUNITY>`、`<USER>`、`<AUTH_PASS>`、`<PRIV_PASS>`、`<OID>`、`<VALUE>` ｜ 证据状态：文档核对（R-KALI-150 补写；原 R-NET-01 段落保留原靶场实测）

## 系统子树读取

`snmpwalk -v2c -c <COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.1`
条件：已知 SNMPv2c 社区串，需要读取 system 子树的基本身份信息时使用。
作用：`-v2c` 指定 SNMPv2c，`-c` 指定社区串，末尾数字 OID `1.3.6.1.2.1.1` 是 system 子树。
`snmpget -v2c -c <COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.1.1.0 1.3.6.1.2.1.1.5.0`
条件：只需要 `sysDescr` 与 `sysName` 两个标量值时使用。
作用：`snmpget` 一次读取给定 OID 列表，末尾 `.0` 表示该对象实例。
`snmpbulkwalk -v2c -c <COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.1`
条件：需要更高效地一次取回整棵子树时使用（支持 GETBULK 的设备）。
作用：`snmpbulkwalk` 使用 SNMPv2 批量读取机制，参数同 `snmpwalk`。

## 失败分支探测

`snmpwalk -v2c -c <WRONG_COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.1`
条件：验证设备是否不响应错误社区串时使用；结果用于区分服务未响应与社区串错误。
作用：`-c` 换成错误社区串，其余参数不变。
`snmpwalk -v3 -u <USER> -l noAuthNoPriv <TARGET_IP>:161 1.3.6.1.2.1.1`
条件：确认设备是否配置 SNMPv3 用户时使用；`-l noAuthNoPriv` 为无认证无加密级别。
作用：`-v3` 启用 SNMPv3，`-u` 指定用户名，`-l` 指定安全级别。
`snmpget -v2c -c <RW_COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.1.6.0`
条件：需要判断读写社区串是否存在时使用；读出后不要进行写入变更。
作用：`-c` 使用读写社区串读取 `sysLocation` 标量。

## 预期输出与失败分支

- 成功：逐行 `iso.3.6.1.2.1.1.1.0 = STRING: "Linux <主机名> <内核版本> ..."`、`...1.5.0 = STRING: "<主机名>"`、`...1.6.0 = STRING: "<位置>"`、`...1.4.0 = STRING: "<联系人>"`。
- 符号名失败（MIB 未安装）：`sysDescr.0: Unknown Object Identifier (Sub-id not found: (top) -> sysDescr)`；改用数字 OID。
- 错误社区串：`Timeout: No Response from <TARGET_IP>:161`，`rc=1`。
- v3 用户不存在：`snmpwalk: Unknown user name`。
- 版本不匹配/访问列表限制：`Timeout`、`No Such Object` 或 `authorizationError`；检查目标 ACL 与版本。

## 对应检测观测

- 网络 IDS 的 SNMP 社区串爆破、UDP 161 扫描与 `system` 子树批量读取。
- 设备日志中的 SNMP 认证失败与系统组变更，见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。
- 从非预期的业务网段访问设备管理面，见 [横向移动机制检测映射](../../网络与内网移动/横向移动机制/检测映射.md)。

## authPriv、超时重试与受控写入补写（R-KALI-150）
`snmpwalk -v3 -l authPriv -u <USER> -a SHA -A <AUTH_PASS> -x AES -X <PRIV_PASS> -t 3 -r 1 <TARGET_IP>:161 1.3.6.1.2.1.1`
条件：目标已开启 SNMPv3 USM 认证加隐私加密（`authPriv`），且你有明确的用户名与认证、加密两个口令时使用；两个口令都必须不少于 8 字节（USM 最小口令长度硬约束），建议先小步核对单标量再遍历 system 子树。
作用：本单元各选项在 NET-SNMP 5.9.5.2 源码中全部核对存在且拼写正确：`-l` 安全级别不区分大小写接受 `noAuthNoPriv`/`authNoPriv`/`authPriv`（`snmplib/snmpv3.c` 249–266 行），`-u` 设 USM 用户名，`-a SHA` 指定 HMAC-SHA1 认证（`-a` 经 `usm_lookup_auth_type` 用 `strncasecmp` 不区分大小写查表，接受 `SHA`/`SHA1`/`MD5`/`SHA-224`/`SHA256`/`SHA-512` 等，且存在前缀匹配行为），`-x AES` 指定 AES-128 加密（Kali `debian/rules` 带 `--enable-blumenthal-aes`，另支持 `AES-192`/`AES-256` 变体；不带 `-x` 时若配置文件未设默认加密算法则回落编译默认 DES——见 `SNMP_DEFAULT_PRIV_PROTO`）。`-A`/`-X` 是明文口令，源码用 `generate_Ku` 本地生成主密钥 Ku 再按目标 engineID 本地化出 Kul（`snmpusm.c` 3590–3648 行），全程**不会弹出交互式口令提示**；口令少于 8 字节时 `keytools.c` 报 `Error: passphrase chosen is below the length requirements of the USM (min=8)`，并接 `Error generating a key (Ku) from the supplied authentication/privacy pass phrase.` 直接退出码 **1**（不发出包）。`-t 3` 设每次网络等待 3 秒，`-r 1` 设重传 1 次。
`snmpwalk -v3 -l authPriv -u <USER> -a SHA -A <AUTH_PASS> -x AES -X <PRIV_PASS> -t 0.5 -r 0 <TARGET_IP>:161 1.3.6.1.2.1.1.1.0`
条件：在高延迟或不稳定 UDP 链路排查“到底是用户/级别不对还是单纯超时”时，需要先用单次快速尝试探测 `sysDescr.0` 标量、不反复等待重传时使用；`-r 0` 表示只发首轮不重传。
作用：`-t` 在源码 `snmp_parse_args.c` 417–424 行用 `atof(optarg) * 1000000` 转微秒——因此**支持小数秒（如 `-t 0.5` 即 500 毫秒）**，只有换算后小于等于 0 才报 `Invalid timeout in seconds after -t flag.` 退出码 1。`-r` 用 `atoi` 解析，要求非负且首字符为数字（426–433 行），默认未指定时超时为 1 秒（`DEFAULT_TIMEOUT = ONE_SEC`）、重试为 5 次（`DEFAULT_RETRIES`）。**`-r N` 是重传 N 次而不是总共尝试 N 次**：源码请求记录初始 `rp->retries = 0`，定时器到期若 `rp->retries >= sp->retries` 才判最终超时（6917 行），否则重发并递增计数，所以 `-r N` 实际最多发送 N+1 个请求包（`-r 0` 只发 1 次、`-r 1 -t 3` 最坏单 PDU 等待约 6 秒）；v3 初次通信还会有 engineID 发现或 `notInTimeWindow` Report 触发的即时额外往返（5846 行 Report 重发分支），总耗时不能机械按子树长度乘一次超时估算。`snmpwalk` 底层循环发的是 GETNEXT（`snmpwalk.c` 307 行），末尾越出子树或遇到 `endOfMibView`/`noSuchObject`/`noSuchInstance` 正常停止且退出码 0；`numprinted == 0` 且状态成功时还会对根 OID 补发一次 GET 兜底（409–417 行）。
`snmpwalk -v1 -c <COMMUNITY> -t 3 -r 1 <TARGET_IP>:161 1.3.6.1.2.1.1`
条件：设备只支持老版本 SNMPv1（不支持 GETBULK 或 v2c），需要把清单候选 `snmpwalk -v1 -c <COMMUNITY> ...` 展开成可直接运行的数字 OID system 子树读取时使用。
作用：`-v` 只接受 `1`、`2c`（不区分大小写）和 `3`，写其他值报 `Invalid version specified after -v flag` 走 usage 退出码 **1**（364 行）。`-v1` 下 `snmpwalk` 使用基础 GETNEXT 循环逐行取下一对象，不像 `snmpbulkwalk` 依赖 v2 才有的 GETBULK。注意：v1 收到 PDU 错误 `noSuchName`（`SNMP_ERR_NOSUCHNAME`）时源码打印 `End of MIB` 并保持 `exitval = 0`（373–374 行不进入置 2 的 else 分支），所以 v1 越界结束退出码也是 0；错误社区串/无监听/ACL 丢弃导致超时时输出 `Timeout: No Response from ...` 退出码 **1**；若对端返回其他错误状态（如 `authorizationError`、`genErr` 等）则打印 `Error in packet.`、`Reason:` 和 `Failed object:` 并返回退出码 **2**（389 行）。另外 net-snmp 命令行 v1/v2c 未传 `-c` 时，除非 `snmp.conf` 配置了默认社区（`defCommunity`）或开启忽略选项，否则直接报 `No community name specified.` 退出码 1（`snmp_parse_args.c` 662–675 行）——不要误以为 net-snmp 命令行像某些工具一样默认自动带 `public`。端口必须写成目标地址后的 `IP:端口` 形式；独立选项 `-p` 已废弃，源码遇到 `-p` 只打 `Warning: -p option is no longer used - specify the remote host as HOST:PORT` 并报参数错误退出码 1（368–372 行）。
`snmpset -v2c -c <RW_COMMUNITY> -t 3 -r 1 <TARGET_IP>:161 <OID> i <VALUE>`
条件：**仅限明确书面授权的隔离靶场**，确认持有真正的读写（RW）社区串且需要对专用可写 INTEGER 测试对象 `<OID>` 做受控变更时使用；执行前先读记录 `<OID>` 原值、备好恢复命令，严禁在生产设备或他人网络试写。
作用：NET-SNMP 的 `snmpset` 参数按 `OID 类型字母 值` 三个连续 token 一组解析（`apps/snmpset.c` 167–209 行），类型字母不是任意字符：候选的 `i` 确实存在（`ASN_INTEGER`），其他常见合法字母为 `u`（Unsigned32）、`s`（OCTET STRING 字符串）、`o`（OBJECT IDENTIFIER）、`t`（Timeticks）、`a`（IPv4 IpAddress）、`x`（十六进制字节串）、`d`（十进制字节串）、`b`（BITS）及源码标注 undocumented 的 `n`（NULL，语法解析仍会消费一个 value 占位 token，写时第三项给个占位如 `0` 即可；多数类型不接受值不对等）。类型首字符不在上述集合直接报 `Bad object type` 进入 `out`，因初始 `exitval = 1` 尚未清零而返回 **1**；缺类型或缺值报 `Needs type and value`/`Needs value` 同样返回 **1**。值校验在 `snmplib/snmp_api.c` `snmp_add_var`（7449 行起）：`i` 走 `strtol(value, &ecp, 10)` 十进制转换，尾部有残留非数字字符时会尝试查 MIB 枚举标签，匹配不到记值错误；加载了 MIB 且 `check` 开启时还会先核对目标 OID 的 MIB 语法类型是否为 INTEGER 以及 `_check_range` 范围约束。任何一组 OID/值转换失败计入 `failures` 后，**在循环组装完 PDU 后、真正调 `snmp_synch_response` 发包之前直接跳到 `close_session` 返回退出码 1，不会发出部分或完整 SET 写请求**（214 行只是 `snmp_open` 建会话句柄，240 行 `if (failures) goto close_session;` 拦在 243 行 `exitval = 0` 和 248 行发送之前）。真正发送后：成功（`errstat == noError`）默认打印回写后的 varbind 退出码 **0**（加 `-Cq` 可静默）；对端返回 `notWritable`、`noAccess`（只读社区或无写视图）、`wrongType`、`inconsistentValue` 等 SNMP 错误时打印 `Error in packet.` 与 `Reason: ...` 和 `Failed object:` 并返回退出码 **2**；网络超时打印 `Timeout: No Response from ...` 返回 **1**。特别注意 **“只读社区返回错误”的退出码是 2，超时/网络失败是 1，命令行或值语法错误也是 1**——写权限判断应看 `Reason:` 是否具体为 `notWritable`/`noAccess` 而非 `noSuchObject`，不能把任何非零一概当成“目标不支持写”。v3 加密写同样支持（把 `-v2c -c <RW_COMMUNITY>` 换成上面的 `-v3 -l authPriv -u <USER> -a SHA -A <AUTH_PASS> -x AES -X <PRIV_PASS>`），v3 下 `-c` 只是被解析后忽略的社区参数（`snmp_parse_args.c` 657–660 行仅对 v1/v2c 赋给会话），**v3 的 contextName 要用 `-n` 指定，不是 `-c`**。
`snmpget -v2c -c <RW_COMMUNITY> -t 2 -r 1 <TARGET_IP>:161 <OID>`
条件：在决定执行任何写测试之前，先用疑似读写社区 `<RW_COMMUNITY>` 只读目标 `<OID>` 记录基线值、或写测试后回读核对恢复结果时使用（纯 GET 请求不修改任何配置）。
作用：写测试前用同一 `<RW_COMMUNITY>` 跑一遍 GET 可同时验证“社区串可达目标”与“该社区是否有该 OID 的读视图”，区分后面 SET 失败究竟是社区/ACL 问题还是对象只读（`notWritable`）。例如先对 `sysLocation` 实例 `1.3.6.1.2.1.1.6.0`（类型为字符串，写时需用 `s` 而不是 `i`）读原值，比盲目拿 `<OID>` 试 SET 安全得多；需要提醒：能用某社区读出标量不代表能写它（net-snmp `snmpd` 的 `rocommunity`/`rwcommunity` 或 VACM `access` 组把读/写视图分开，原卡第 6 单元用 `snmpget` 带 `<RW_COMMUNITY>` 读 `sysLocation` 只能确认读权限，确认写权限仍须授权靶场内受控验证）。超时重试 `-t 2 -r 1` 最多发送 2 次 GET，最坏约 4 秒放弃。
`snmp-check -t 3 -c <COMMUNITY> <TARGET_IP>`
条件：已安装 Kali `snmpcheck` 包（命令名带连字符为 `snmp-check`），希望用可读的中文标题分组/友好英文键值格式一次性枚举目标主机名、描述、网络接口、路由、监听端口、进程与存储等信息时使用；本候选基础命令只做只读枚举（不加 `-w`）。
作用：**候选的 `snmp-check` 拼写核对结论——命令名确实存在，但源包/二进制包名是 `snmpcheck`**：`debian/rules` 把上游单文件 Ruby 脚本 `snmpcheck-1.9.rb` 安装为 `/usr/bin/snmp-check`，并打补丁 `fix-script-name.patch` 把 banner 名改为 `snmp-check`。Kali `Packages.gz` 显示 `snmpcheck` 在 `kali-linux-headless` 的 `Depends` 中（`kali-linux-default` 依赖 `kali-linux-headless`），默认桌面/完整安装通常已带（依赖 `ruby`、`ruby-snmp` 等）。源码 `snmpcheck-1.9.rb` 用 Ruby `GetoptLong` 核对：`-t`（秒整数默认 5，`arg.to_i` 会截断小数——写 `-t 0.5` 会变 0）与 `-c`（默认 `public`）均有效；`-v` 仅接受 `1` 与 `2c`，**默认版本是 SNMPv1 而不是 2c**，要 v2c 请写 `snmp-check -v 2c -t 3 -c <COMMUNITY> <TARGET_IP>`，传其他版本值只打警告回退 v1（不支持 SNMPv3）。超时或连接被拒时它同样存在问题——见下一节失败分支。

## 退出码、写权限探测与排错判读补写（R-KALI-150）

- **`snmp-check` 反直觉退出码（排错最容易踩的坑）**：源码参数校验失败几乎全写 `exit 0`——缺目标或给了多个位置参数（`ARGV.length != 1`）、目标不符合严格 IPv4 点分四段正则（不支持 IPv6 或主机名）、社区串长度 ≥ 25 字符（`community.length >= 25` 判无效）、端口不在 0–65535、`-r` 不在 0–10 之间，全部只打印一行 `[!] ...` 然后**退出码 0**；只有 `GetoptLong` 解析遇到未知选项、缺选项值或多余参数才 `exit 1`（`-h`/`-i` 正常 `exit 0`）。更关键的是脚本末尾的异常处理：`SNMP::RequestTimeout` 打印 以 `[!]` 开头、列出目标 IP 和端口后接 `SNMP request timeout` 的错误行、`SNMP::ConnectionError` 打印 `Connection refused`、未知异常打印 `[!] Unknown error: ...` 后都不调用非零 `exit`——**枚举超时也返回退出码 0**！且 `begin...rescue` 包在整段 `SNMP::Manager.open` 块外层，枚举中途任何一次查询超时/异常都会**提前中断后续所有字段收集**直接跳到 rescue 打印。因此判断 `snmp-check` 是否成功只能看输出里是否有完整的 `System information:` 表格及末尾字段，绝不能看 `$?`。
- **`snmp-check -w`（`--write`）的真实写测试行为（本卡只说明原理，不建议未经授权使用）**：候选说明提到写社区——`snmp-check` 的 `-w` 不是“只探测不写”，源码先 `manager.get_value('1.3.6.1.2.1.1.5.0')` 读出 `sysName`，然后立即用 `VarBind.new("1.3.6.1.2.1.1.5.0", OctetString.new(sysName.strip))` 调 `manager.set(varbind)` **把 strip 后的原主机名真写回 `sysName`**，按 `resp.error_status == :noError` 打印 `[*] Write access permitted!` 或 `Write access not permitted!`。它会在设备上产生真实 SNMP SET 与日志事件（若原 `sysName` 带首尾空白还会被 `.strip` 改掉），随后还会继续跑完整枚举（用户账号、网络服务、软件组件等大量 GET，默认很吵；`-d`/`--disable_tcp` 只关闭 TCP connections 枚举项）。设备不支持 SET 导致超时时还会直接抛异常被外层 rescue 截断整轮枚举。
- **口令与凭据泄漏边界**：`-A`/`-X` 口令与 `-c` 社区串出现在命令行时对本机同用户（部分系统对同机其他用户也可读 `/proc/pid/cmdline` 或进程列表）可见；源码 `snmp_parse_args.c` 对 `-c` 做了把 `argv` 中明文字节 `memset` 清零的 `zero_sensitive` 处理（435–440 行），但 `-A`/`-X` 是拷到 `Apsz`/`Xpsz` 后 `free`，命令行参数仍可能留在 shell 历史文件中。建议在脚本化时改用权限为 600 的 `snmp.conf`（配置 `defAuthPassphrase`/`defPrivPassphrase`/`defPassphrase` 等——`usm_session_init` 3387–3444 行会读这些配置回退项）或交互环境注入，不在共享终端直接回显含真实口令的完整命令；本卡所有示例仅用占位符。离线生成密钥说明：`-3` 或 `-3e` 等扩展选项可覆盖 engine 参数，但普通远端读取不需要手动指定 `-e`（SNMPv3 首次请求会自动做 engineID discovery），只有对端强制特殊 context 才需要加 `-n`。
- **协议与工具密码套件版本差异**：NET-SNMP 5.9.5.2 中 `SHA` 代表 HMAC-SHA1（`snmpusm.c` 166–168 行 `SHA`/`SHA-1`/`SHA1` 同指 `NETSNMP_USMAUTH_HMACSHA1`），写 `SHA256`/`SHA-256` 才是 HMAC-SHA-256；许多设备网管/固件只支持 `MD5` 或 `SHA`+`DES`/`AES`（经典 `authPriv` 组合），而 `AES-192`/`AES-256` 属于非 RFC 标准扩展（Blumenthal 草案与 Cisco 变体分开，源码里有普通 `AES-256` 和 `AES-256-C` 两种标签），对不支持草案扩展的设备强写 `AES-256` 会认证/解密失败；优先用设备文档标明的 `AES`（128）与 `SHA` 组合先打通再核对高级算法。`usm_lookup_alg_type` 用 `strncasecmp(label, str, strlen(str))` 做前缀比较，所以输短前缀（如单字母）也可能被意外接受，但脚本里应写完整算法名保证可读与明确。
- **v3 失败现象与排错顺序**：源码 `snmpusm.c` 在密钥生成阶段失败（口令 <8 字节）报 `passphrase chosen is below the length` 与 `Error generating a key (Ku)...` 返回 1，不发出网络包；参数齐全发出包之后：用户不存在通常收到 Report 报文 `usmStatsUnknownUserNames`、引擎时间不同步报 `usmStatsNotInTimeWindows`（工具会自动做时间同步重试一次；若时钟偏移持续失败或防火墙丢弃 Report 则最终 `Timeout` 返回 1）、口令/认证错误报 `usmStatsWrongDigests`、隐私算法或加密口令不匹配导致解密失败、目标 USM/VACM 视图不允许读子树则返回 `authorizationError`（此时 `snmpwalk` 打印 `Error in packet. Reason: authorizationError` 返回 **2**）。因此看到 `Timeout`（rc 1）既可能是错社区、ACL 丢包、UDP 不可达，也可能是未配 SNMP 服务——用 `-v2c` 已知只读社区加 `-t 1 -r 0` 先探活端口，再切 `-v3` authPriv 逐级排错；不要用高 `-r` 在慢链路上对整棵子树反复重试放大流量。
- **与防守侧检查的分工**：本卡补写进攻/审计侧命令；仅做本地配置安全基线（默认社区是否改、`snmpd` 监听绑定地址与 ACL、v3 是否禁用低强度组合等）核对时参考库内既有防守检查卡；命令输出中的设备序列号、内网拓扑、路由与软件版本属于敏感资产信息，贴回工单或知识库前应脱敏，不要把真实 RW 社区或口令写进任何笔记或提交。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 NET-SNMP 5.9.5.2 靶场实测及 `snmpwalk --help`、`man snmpd.conf`。
- R-KALI-150 补写来源（取得 2026-12-30，静态核对未发送任何 SNMP 报文）：Kali 源包 `net-snmp` `5.9.5.2+dfsg-5`（<https://http.kali.org/kali/pool/main/n/net-snmp/>，Kali rolling 二进制包 `snmp` 版本同为 `5.9.5.2+dfsg-5`；本地重算 SHA-256 与 `.dsc` 一致：orig `net-snmp_5.9.5.2+dfsg.orig.tar.xz` = `ca1d12ac950eb64ba3b7a5f3ef193e5c16118652551f2b963be987490691ebed`，debian tar `net-snmp_5.9.5.2+dfsg-5.debian.tar.xz` = `6315b5ed842cca8517faaa2db2a2e026f426451102a25c28561be55259a9c536`）中的 `apps/snmpwalk.c`（GETNEXT 循环、`exitval` 0/1/2 分支、`numprinted==0` 补发 GET）、`apps/snmpset.c`（OID/类型/值三 token 解析、合法类型字母、`failures` 预发送拦截、`errstat` 退出码 2、超时 1）、`snmplib/snmp_parse_args.c`（`-v`/`-p`/`-t` atof 微秒与 `-r` atoi 校验、`-c` 内存清零与 v1/v2c 赋值范围、`No community name specified.`、`No hostname specified.`、`generate_Ku` 主密钥生成及默认 auth/priv 算法回退）、`snmplib/snmpv3.c`（`-l`/`-n`/`-u`/`-a`/`-x`/`-A`/`-X` 解析与错误文本）、`snmplib/snmpusm.c`（`usm_auth_type`/`usm_priv_type` 算法表与 `strncasecmp` 前缀匹配、`usm_session_init` 配置回退、`usm_build_user` Kul 本地化）、`snmplib/keytools.c` 与 `include/net-snmp/library/keytools.h`（`USM_LENGTH_P_MIN = 8`）、`snmplib/snmp_api.c`（`DEFAULT_TIMEOUT`/`DEFAULT_RETRIES`、`SNMP_DEFAULT_AUTH_PROTO`/`SNMP_DEFAULT_PRIV_PROTO`、重传计数判定 `rp->retries >= sp->retries` 与 `SNMP_MSG_REPORT` 立即重发、`snmp_add_var` 类型转换与 MIB 范围检查）、`include/net-snmp/library/snmp_api.h` 及 `man/snmpcmd.1.def`、`man/snmpset.1.def`；Kali `debian/rules`（`--with-openssl`、`--enable-blumenthal-aes` 等编译参数）。`snmp-check` 核对自 Kali 源包 `snmpcheck` `1.9-0kali2`（<https://http.kali.org/kali/pool/main/s/snmpcheck/>，SHA-256 核对 `.dsc` 一致：orig `snmpcheck_1.9.orig.tar.gz` = `3a5f2ad1d733fbf9c8bc41648258fca0b2b61ad4e8ee182c15e5524c64cdb1c3`，debian tar `snmpcheck_1.9-0kali2.debian.tar.xz` = `ced7086819737ed03c94e2b1af02d824124e8e3c9f5d0cbe7ac9378d4834bf7f`）的 `snmpcheck-1.9.rb`、`debian/rules`、`debian/snmp-check.1`、`debian/patches/fix-script-name.patch`、`debian/copyright`、`debian/control` 与 Kali rolling `Packages.gz`（`kali-linux-headless`/`kali-linux-default` 依赖关系）。许可：NET-SNMP 为混合开源许可（上游 `COPYING`，含 BSD 风格与 MIT 风格等条款），`snmpcheck` 上游脚本为 GPL-3+；补写文字 MIT。
