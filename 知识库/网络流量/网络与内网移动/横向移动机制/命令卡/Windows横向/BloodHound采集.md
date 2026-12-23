# BloodHound 数据采集（R-WIN-15）

- 服务：Active Directory 对象、权限关系与会话数据采集 ｜ 端口：389/636/tcp（LDAP）、88/tcp+udp（Kerberos）、445/tcp（SMB 会话/LocalAdmin 采集）、53/tcp+udp（DNS） ｜ 动作：使用 bloodhound-python/BloodHound CE 版采集器或 SharpHound 采集 Group、LocalAdmin、Session、Trusts、ACL、ObjectProps 等数据并生成压缩包 ｜ 工具：`bloodhound-python`、`bloodhound-ce-python`、`SharpHound.exe`/`SharpHound.ps1`（SharpHound 2.17.1.0） ｜ 适用系统与版本：Linux Kali 上的 bloodhound-python/bloodhound-ce-python；Windows 上的 SharpHound.exe 2.17.1.0（兼容 BloodHound 5.0.0）；面向 Active Directory 域 ｜ 前提：已获授权域账户、域控 LDAP/DNS/Kerberos 可达；采集可由域账户完成，但 Session/LocalAdmin 等主机侧采集需相应 SMB/RPC 权限；输出 JSON 或 ZIP 属于敏感 AD 拓扑数据，控制在授权目录并测试后清理 ｜ 占位符：`<DC>`、`<DOMAIN>`、`<DNS_SERVER>`、`<USER>`、`<PASSWORD>`、`<OUTPUT_DIR>`、`<OUTPUT_PREFIX>`、`<ZIP_NAME>`、`<CCACHE_FILE>`、`<LMHASH>`、`<NTHASH>` ｜ 证据状态：文档核对

## Python 采集器

`bloodhound-python --help`
条件：需要确认本机采集器属于 BloodHound Legacy 还是 Community Edition，以及支持的采集方法和认证参数时使用。
作用：显示 Python 采集器帮助；`bloodhound-python` 与 `bloodhound-ce-python` 的 usage 与主要参数一致，均支持 `-c/--collectionmethod`、`-u/--username`、`-p/--password`、`-d/--domain`、`-ns/--nameserver`、`-dc/--domain-controller`、`-k/--kerberos`、`--hashes`、`-no-pass`、`--auth-method`、`--zip` 与 `-op/--outputprefix`。
`bloodhound-python -u <USER> -p <PASSWORD> -d <DOMAIN> -ns <DNS_SERVER> -c All`
条件：已获授权域账户口令、DNS 可由指定服务器解析且需要采集常规 AD 关系时使用。
作用：默认以域控/LDAP 查询采集 `All` 集合并输出 JSON；`All` 包含 Group、LocalAdmin、Session、Trusts、ObjectProps、ACL 等，但不含 LoggedOn，实际结果受账户权限影响。
`bloodhound-python -u <USER> -p <PASSWORD> -d <DOMAIN> -ns <DNS_SERVER> -dc <DC> -c Default -op <OUTPUT_PREFIX> --zip`
条件：需要指定域控、控制输出文件名前缀并打包为 ZIP 时使用。
作用：按 `Default` 集合采集并生成带 `<OUTPUT_PREFIX>` 的压缩包；`Default` 适合先获得基础对象关系，`--zip` 生成的包可直接导入 BloodHound。
`bloodhound-python -u <USER> -p <PASSWORD> -d <DOMAIN> -ns <DNS_SERVER> -c DCOnly`
条件：只允许 LDAP 查询、不能从主机侧采集会话或本地管理员关系时使用。
作用：仅通过域控 LDAP 采集，不连接成员主机；适合低噪声或受限范围，但不会产生 Session/LocalAdmin 的完整结果。
`bloodhound-ce-python -u <USER> -p <PASSWORD> -d <DOMAIN> -ns <DNS_SERVER> -c All --zip`
条件：使用 BloodHound Community Edition 采集器且输入 ZIP 包导入 CE 时使用。
作用：与 Legacy 版参数基本一致，输出数据面向 CE；确认采集器类型与 BloodHound 实例版本匹配，避免导入不兼容数据。
`bloodhound-python -u <USER> -d <DOMAIN> -ns <DNS_SERVER> -k -no-pass --auth-method kerberos -dc <DC> -c Default`
条件：已有有效 ccache、希望使用 Kerberos 而非口令认证时使用。
作用：通过 Kerberos 认证采集；`KRB5CCNAME=<CCACHE_FILE>` 环境变量指定缓存文件，缓存过期或 SPN 不匹配会导致 LDAP 认证失败。
`KRB5CCNAME=<CCACHE_FILE> bloodhound-python -u <USER>@<DOMAIN> -d <DOMAIN> -ns <DNS_SERVER> -k -no-pass -c Default`
条件：需要显式指定 Kerberos 缓存文件且避免口令出现在命令行时使用。
作用：从指定缓存读取票据进行采集；缓存文件权限应限制为当前用户，采集完成后清理缓存与输出文件。
`bloodhound-python -u <USER> -d <DOMAIN> -ns <DNS_SERVER> --hashes <LMHASH>:<NTHASH> --auth-method ntlm -c Default`
条件：已有有效 NTLM 哈希、需要验证 NTLM 认证采集路径时使用。
作用：使用哈希而非明文口令采集；`--hashes` 格式为 `LM:NTLM`，认证失败与 LDAP 查询权限不足需分开记录。
`bloodhound-python --zip --dns-tcp -u <USER> -p <PASSWORD> -d <DOMAIN> -ns <DNS_SERVER> -c LoggedOn`
条件：仅在已授权并且需要采集登录会话信息时使用。
作用：启用 DNS over TCP 并采集 LoggedOn 会话数据；LoggedOn 依赖主机侧远程查询，SMB/RPC 权限不足时部分主机无结果。

## SharpHound Windows 采集

`SharpHound.exe --help`
条件：在 Windows 采集机上需要核对 SharpHound 版本、采集集合与配置参数时使用。
作用：显示 SharpHound 2.17.1.0 帮助；包含 `-c/--collectionmethods`、`-d/--domain`、`-s/--searchforest`、`--stealth`、`--outputdirectory`、`--zipfilename`、`--ldapusername`、`--ldappassword`、`--domaincontroller`、`--ldapport`、`--forcesecureldap`、`--skipportcheck`、`--skippasswordcheck`、`--excludedcs`、`--throttle`、`--jitter`、`-t/--threads` 与 `--nozip` 等。
`SharpHound.exe -c All -d <DOMAIN> --outputdirectory <OUTPUT_DIR> --zipfilename <ZIP_NAME>`
条件：在已授权 Windows 采集机、具备域账户和所需 SMB/LDAP 权限时使用。
作用：按 `All` 集合采集并输出到指定目录和 ZIP 名称；`All` 采集范围大，容易触发大量 LDAP/SMB 日志，应先确认授权窗口和主机范围。
`SharpHound.exe -c DCOnly --stealth -d <DOMAIN> --outputdirectory <OUTPUT_DIR>`
条件：需要低噪声、仅针对域控采集 LDAP 数据时使用。
作用：`--stealth` 优先采用 DCOnly 策略，减少对成员主机的连接；结果不包含完整会话/本地管理员数据。
`SharpHound.exe -c Default -d <DOMAIN> --domaincontroller <DC> --ldapusername <USER> --ldappassword <PASSWORD> --outputdirectory <OUTPUT_DIR>`
条件：当前 Windows 登录账户不适合采集、需要显式指定域控与 LDAP 凭据时使用。
作用：使用指定账户连接指定域控并按 `Default` 采集；口令出现在命令行会暴露在进程记录中，应使用受控会话并避免在共享主机执行。
`SharpHound.exe -c Group,LocalAdmin,Session,Trusts,ACL -d <DOMAIN> --throttle 500 --jitter 20 -t 20 --outputdirectory <OUTPUT_DIR>`
条件：需要缩小采集集合、限制请求速率和并发时使用。
作用：按指定集合采集并降低请求压力；`--throttle`、`--jitter` 与 `-t` 过小会增加采集时长，过大则可能造成目标负载与告警。
判读：本机已核对 `bloodhound-python --help`、`bloodhound-ce-python --help` 与 Windows 上的 `SharpHound.exe --help`（SharpHound 2.17.1.0 / SharpHound Common 4.9.0.0，兼容 BloodHound 5.0.0）；Linux 上直接运行 Mono 版 SharpHound 会在读取注册表时出现 `No access to the given key` / `UnixRegistryApi` 异常，Windows 本机 `--help` 正常。`bloodhound-python`/`bloodhound-ce-python` 与 SharpHound 的实际域采集中未在本机验证，本卡按帮助与官方参数记录，采集结果需结合 BloodHound 导入、数据完整性与域控日志判断。

## 预期输出与失败分支

- `bloodhound-python` 认证失败：核对 `<DOMAIN>`、`<USER>`、`-ns` 指向的 DNS、Kerberos 时钟偏差与 `KRB5CCNAME`；`-k -no-pass` 缓存缺失时会直接失败。
- LDAP 连接超时或 DNS 解析失败：使用 `-ns <DNS_SERVER>`、`--dns-tcp` 或 `-dc <DC>` 指定正确域控/DNS；确认 389/636 可达。
- `-c All` 结果缺少 Session/LocalAdmin：采集账户或主机侧权限不足、SMB/RPC 被阻断或使用了 `DCOnly`/`--stealth`；核对采集方法与权限边界。
- SharpHound 在 Linux Mono 下运行业务采集报 `UnixRegistryApi`、`No access to the given key`：属于平台注册表访问限制；在 Windows 采集机运行或用 `--help` 核对参数。
- 输出 ZIP 无法导入：采集器与 BloodHound 版本不匹配（Legacy 与 CE 数据格式不同）或输出不完整；核对 `bloodhound-python`、`bloodhound-ce-python` 与导入端版本。
- 采集产生大量 4624/4625、LDAP 查询或 SMB 连接：说明采集范围过宽或并发过高；按授权窗口降低 `--throttle`/线程数并保留日志证据。

## 对应检测观测

- 域控与 LDAP：389/636/tcp 查询、LDAP 审计与 Security 4624/4625；大量对象属性、ACL、委派与组关系查询可能表现为集中 LDAP 读操作。
- SMB/主机侧：445/tcp 连接、Remote Registry/SMB 会话与本地管理员查询；SharpHound 的 LocalAdmin/Session/RDP/DCOM/PSRemote 采集会产生成员主机侧连接与登录尝试。
- Kerberos：88/tcp+udp KDC 流量、4768/4769/4771 组合；使用 ccache 认证时关注票据来源主机与异常服务请求。
- 端点与文件：`bloodhound-python`、`bloodhound-ce-python`、`SharpHound.exe`、`SharpHound.ps1` 进程与命令行；输出 JSON/ZIP、临时缓存、LDAP 凭据参数可作为检测线索，ZIP 文件应纳入敏感数据清理核查。

## 来源与许可

- BloodHound Legacy/CE Python Ingestor：本机 Kali `bloodhound-python --help`、`bloodhound-ce-python --help` 输出；采集方法、认证参数与 `All`/`Default`/`DCOnly` 语义核对（2026-12-23）。
- SpecterOps SharpHound 2.17.1.0：Windows 本机 `SharpHound.exe --help` 输出；版本、兼容 BloodHound 5.0.0、采集集合、输出与缓存参数核对。
- BloodHound 官方文档：数据采集、ACL/Session/LocalAdmin 等采集方法、Legacy 与 CE 版本与导入流程。
- 许可：BloodHound/SharpHound 按其 SpecterOps 开源许可与使用条款；本卡仅用于已授权 AD 安全评估与检测验证。
