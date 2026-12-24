# Omron NJ/CX-One 与 Ignition 8.1 Gateway 权限模型与日志基线

适用系统与版本：Omron CS/CJ/CP（CX-One/CX-Programmer，FINS over TCP/UDP 9600）与 NJ/NX（Sysmac Studio，EtherNet/IP CIP 为主，FINS 兼容按机型手册核对）；Ignition Gateway 8.1.x（Windows/Linux）；Windows 工程站事件日志；TShark 4.4+ ｜ 权限与前提：仅授权实验台/隔离环境的只读审计；读取工程站日志、PLC 配置与 Ignition Gateway 配置/日志副本；不连接生产 PLC、不发送 FINS 写/运行停止命令、不执行 CIP 写属性、不修改 Gateway 用户/角色/Tag Provider 配置 ｜ 完整命令：见「完整命令」，覆盖端口/会话抓包统计、Windows 审计事件查询、Ignition 日志与配置只读核对 ｜ 预期输出或字段样例：FINS 帧（ICF/RSV/GCT/DNA/DA1/DA2/SNA/SA1/SA2/SID+MRC/SRC）、CIP 显式报文（44818/tcp）、工程站登录/进程事件、Ignition 日志中的认证失败/Tag Provider 连接/项目保存记录 ｜ 失败或空结果判据：日志为空可能是时间窗/日志轮转/未启用审计；端口无流量可能是未连接/端口不同/网络过滤；权限不足或路径非默认须记录缺口 ｜ 对应事件与日志字段：Windows 4624/4625/4648/4672/4688/4663/4656/4670/5140/5145、Sysmon 1/3/11/23；Ignition `wrapper.log`/`ignition.log`（以现场日志目录为准）；PLC/交换机诊断日志 `<LOG_PATH>`；占位符 `<TARGET_IP>`、`<PLC_IP>`、`<ENG_HOST>`、`<GATEWAY_HOST>`、`<USER>`、`<IGNITION_HOME>` ｜ 来源与许可：Omron FINS/CX-One/Sysmac 公开手册与目录、EtherNet/IP CIP 公开规范摘要、Inductive Automation Ignition 8.1 官方文档、Windows 事件日志与 Sysmon 文档、库内 [PLC与SCADA平台/README.md](README.md) 与 [SiemensTIA与WinCC.md](SiemensTIA与WinCC.md)；自写 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

## 适用范围与事实边界

- 本页覆盖两类平台：Omron PLC/工程软件（FINS 与 EtherNet/IP CIP 通信、工程站连接）与 Inductive Automation Ignition 8.1 Gateway（用户/角色/安全区、Tag Provider、日志与审计）。
- 机型与工具对应关系需注意：CS/CJ/CP 系列常用 CX-One/CX-Programmer 与 FINS（TCP/UDP 9600）；NJ/NX 系列使用 Sysmac Studio 与内置 EtherNet/IP（CIP，TCP/UDP 44818、I/O 连接 UDP 2222，现场核对），部分机型支持 FINS 兼容选项。不要把 CX-One 套到 NJ 或把 FINS 默认端口未监听写成“无通信”。
- FINS 命令码、CIP 服务码与对象属性、Ignition 具体配置项与日志位置以厂商手册/8.1 官方文档为准；本页列出的命令码（如 FINS 内存区读 `0101`、内存区写 `0102`，CIP 符号读写方向）写卡时按手册核对。
- 安全边界：仅用于授权实验台/隔离网络和离线日志；不发送 FINS 运行/停止、内存写、CIP 写属性、不修改 Ignition 配置或用户角色；不对生产 PLC/Gateway 主动探测。

## 权限模型与观测要点

### Omron FINS 与 CIP

- FINS 帧头由 ICF（信息控制字段）、RSV、GCT、DNA/DA1/DA2（目的网络/节点/单元）、SNA/SA1/SA2（源网络/节点/单元）、SID 与 MRC/SRC（主/子命令码）构成，后接命令数据。观测上需记录源/目的 IP、FINS 节点号、命令码与方向，不能只看 TCP/UDP 9600 端口。
- 高风险命令方向（只记录检测字段，不在此执行）：内存区写（如 MRC/SRC `0102`，命令码以手册核对）、运行/停止或模式控制类命令、参数区/程序区写入、批量监控/强制类命令。合法工程站维护也会使用写命令，需结合工单、维护窗口与来源主机白名单区分。
- 工程站/网关接入基线：只有登记的工程站与 SCADA/采集主机可访问 9600/44818/2222；源 IP 变更、维护窗口外写命令、同一 PLC 多台工程站并发写/监控、大量 FINS 监控轮询或 FINS 节点扫描均为核查项。
- NJ/NX 的 EtherNet/IP CIP：观测显式报文（44818/tcp）、I/O 连接（UDP 2222）与符号/标签访问；CIP 服务码如 `GetAttributeSingle`（类/实例/属性）、`SetAttributeSingle`、标签读写服务（如常见 `Read Tag`/`Write Tag` 服务码，写卡时按 CIP 规范与 Omron 手册核对）只用于字段判据，不提供写调用命令。
- Omron 设备侧日志与错误记录：NJ/NX 单元/端口错误历史、事件日志、通信诊断计数；CX-Programmer/Sysmac Studio 也有操作/错误显示，是否可导出并保留到集中日志需现场核对。

### Ignition 8.1 Gateway 权限模型与 Tag Provider

- 身份与授权：Gateway 用户来源（内置 User Source、AD/LDAP 等 Identity Provider）、角色（Roles）与权限分配、Incoming/Outgoing Gateway Network 连接与 Security Zones、Perspective/Vision 项目权限、安全等级（Security Levels，具体版本引入与配置项写卡时核对）。权限核对关注最小权限、职责分离、无共享管理员账号、默认弱口令已改、远程 Designer/Gateway 访问来源限制。
- Tag Provider：Standard/Remote 等 Tag Provider 的读写权限由 Gateway 权限、标签/项目安全配置与底层数据库/PLC 连接账号共同决定；核对 Local/Remote Tag Provider 列表、连接目标、是否允许未授权客户端写入、数据库连接账号是否为只读或最小权限；变更 Tag Provider 配置需有变更记录。
- 审计与日志：Ignition 8.1 提供 Gateway 日志（位置与文件名以安装为准，如 `<IGNITION_HOME>/logs/wrapper.log`、`ignition.log`）与 Gateway 审计日志能力（是否启用 Audit Profile、审计记录存储到内部库/数据库/SQLite 以现场核对）。日志关注登录成功/失败、用户/角色变更、项目保存与发布、Tag Provider 连接/断开、Gateway 网络连接、安全区与证书变更、Audit 启停。
- 工程站与 Gateway 主机：Windows 事件日志与 Sysmon 记录登录、进程启动、文件/配置变更；Linux 主机用 `journalctl`/`auditd`；Gateway 配置目录（如 `<IGNITION_HOME>/data/` 下 `config.idb` 与配置文件）只读备份与哈希核对，不直接改库。

## 完整命令

```bash
# 1) 离线/短时抓包核对 FINS 与 EtherNet/IP 会话（仅授权实验台/镜像口）
tshark -i <IFACE> -f "udp port 9600 or tcp port 9600 or udp port 44818 or tcp port 44818" -a duration:60 -w <PCAP_FILE>
tshark -r <PCAP_FILE> -T fields -e ip.src -e ip.dst -e udp.srcport -e udp.dstport -e tcp.srcport -e tcp.dstport | sort | uniq -c | sort -nr | head -30
tshark -r <PCAP_FILE> -Y 'fins || cip' -T fields -e frame.time_epoch -e ip.src -e ip.dst -e udp.srcport -e tcp.srcport | head -30
tshark -G fields 2>/dev/null | grep -Ei 'fins|cip|enip' | head -60

# 2) Ignition Gateway 日志只读检索（路径与文件名按现场安装核对）
ls -l <IGNITION_HOME>/logs/ 2>/dev/null
grep -Ei 'login|auth|failed|unauthorized|role|user|tag provider|project|save|audit|error' <IGNITION_HOME>/logs/ignition.log 2>/dev/null | tail -200
grep -Ei 'login|auth|failed|role|user|project|audit' <IGNITION_HOME>/logs/wrapper.log 2>/dev/null | tail -100

# 3) Ignition 配置目录只读备份与哈希（不直接编辑）
ls -l <IGNITION_HOME>/data/ 2>/dev/null
sha256sum <IGNITION_HOME>/data/db/config.idb 2>/dev/null

# 4) Linux Gateway 主机时间线与服务状态（只读）
systemctl status ignition 2>/dev/null | head -40
journalctl -u ignition --since "<START_TIME>" --until "<END_TIME>" --no-pager 2>/dev/null | tail -200
```

```powershell
# 5) Windows 工程站/Gateway 主机审计事件查询（时间窗、账号与进程关键词按现场调整）
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4624,4625,4648,4672,4688,4663,4656,4670,5140,5145; StartTime=[datetime]'<START_TIME>'; EndTime=[datetime]'<END_TIME>'} -MaxEvents 1000 |
  Where-Object { $_.Message -match '<ENG_HOST>|<USER>|CX-Programmer|Sysmac|Studio 5000|ignition|java' } |
  Select-Object TimeCreated, Id, ProviderName, Message | Format-Table -Wrap

# 6) Sysmon 进程/网络/文件线索（若部署 Sysmon）
Get-WinEvent -LogName 'Microsoft-Windows-Sysmon/Operational' -MaxEvents 1000 |
  Where-Object { $_.Id -in 1,3,11,13,23 -and $_.Message -match 'CX-Programmer|Sysmac|ignition|wrapper\.exe|java' } |
  Select-Object TimeCreated, Id, Message

# 7) 工程站进程与监听端口快照（只读）
Get-Process | Where-Object { $_.ProcessName -match 'CX|Sysmac|ignition|java' } | Select-Object ProcessName,Id,Path
Get-NetTCPConnection -State Listen | Where-Object { $_.LocalPort -in 8088,8043,9600,44818 } | Select-Object LocalAddress,LocalPort,OwningProcess
```

参数就地说明：`tshark -Y 'fins || cip'` 依赖本机解析器与字段名（用 `-G fields` 核对）；`grep -Ei` 对上日志关键词做只读过滤；`sha256sum` 记录配置库哈希用于变更比对，不修改文件；Windows `Get-WinEvent` 用 `FilterHashtable` 按日志名、事件 ID 与时间窗筛选，`-MaxEvents` 限制样本量；`Get-NetTCPConnection` 只读列出监听端口。Ignition 默认 HTTP `8088`、HTTPS `8043`（以现场配置为准）。

## 预期输出或字段样例

- FINS 观测样例：源 `192.0.2.30` → PLC `192.0.2.50:9600/udp`，帧头显示 `DA1=0x01`（节点号占位）、`MRC/SRC=0101`（内存区读）或 `0102`（内存区写）；写命令来源非 `<ENG_HOST>` 或处于维护窗口外时进入核查。字段名以 Wireshark FINS 解析器实际输出为准。
- EtherNet/IP CIP 样例：`44818/tcp` 显式报文会话、CIP 类/实例/属性访问、符号访问服务码（占位）；`UDP 2222` I/O 周期帧；大量不同类对象枚举或配置类写属性需结合工程站记录判断。
- Windows 事件样例：`4624` 登录类型 3（网络）/10（RDP）来自 `<SRC_IP>`；`4688` 新进程 `CX-Programmer.exe`/`SysmacStudio.exe`/`java.exe`（含命令行时记录）；`4663` 对工程文件/配置库的访问；`4720`/`4738` 账号创建或变更；`1102` 日志清空。
- Ignition 日志样例（合成）：

```text
2026-12-24 02:40:00 INFO  [Gateway] User <USER> logged in from 192.0.2.30
2026-12-24 02:41:10 WARN  [Gateway] Authentication failed for user <USER> from 192.0.2.77
2026-12-24 02:45:00 INFO  [TagProvider] Remote provider <PROVIDER_NAME> connected to <TARGET_HOST>
```

- Tag Provider 配置基线样例：`provider_name=<PROVIDER_NAME>`、`type=Standard|Remote`、`target_gateway=<GATEWAY_HOST>`、`read_only=<true|false>`（以 8.1 配置项实际名称为准）、关联数据库/PLC 账号最小权限、允许访问角色列表已审批。

## 失败或空结果判据

- 抓包无 FINS/CIP 流量：端口非默认、设备未通信、镜像口未覆盖或协议未在解析器识别；`tshark -G fields` 确认字段名，先看全量协议层次再判断。
- 工程软件连接 PLC 但抓包只见其一方向：镜像口只抓单侧/SPAN 配置、UDP 单播路径不对称或 NAT；记录采集限制，不据此推断无写操作。
- Ignition 日志文件不存在：路径/文件名因安装方式（Windows 服务/Linux 包/Docker）不同；先列 `<IGNITION_HOME>/logs/` 与进程工作目录，不回退为空结论。
- 审计日志为空：Audit Profile 未启用、审计存储未配置、时间窗错误或日志轮转已覆盖；记录“未启用/无法核对”，并按合规要求评估缺口。
- Windows 事件缺失 `4688` 命令行或 `4663` 对象访问：未启用进程命令行审计或对象访问 SACL；事件空不等于未发生，需核对审计策略（`auditpol /get /category:*`）。
- 权限不足无法读取 Ignition 配置/日志：按授权由管理员在受控环境只读导出，不修改目录/文件 ACL。
- 未发现异常登录但存在配置变更：需结合 `config.idb`/项目文件哈希、备份与变更单核对，静态日志不足时补充配置比对。

## 对应事件与日志字段

- Omron/PLC 侧：`<LOG_PATH>` 中的通信诊断/错误历史、FINS 节点/端口错误、CIP 连接超时与对象访问错误；交换机/防火墙会话日志（源/目的 IP、端口 9600/44818/2222、字节数）；字段建议 `timestamp`、`src_ip`、`dst_ip`、`protocol`、`command_code`/`service_code`、`direction`、`result`。
- Ignition 侧：`<LOG_PATH>` 下的 Gateway 日志字段（时间、级别、线程/模块、用户、来源 IP、消息）；审计日志字段（事件时间、用户、操作类型、目标资源/项目/Tag Provider、结果、来源 IP）；配置变更记录（`config.idb` 哈希、项目文件版本）。
- 主机侧：Windows `4624`（`LogonType`、`IpAddress`、`TargetUserName`）、`4625`、`4648`、`4672`、`4688`（`NewProcessName`、`CommandLine`）、`4663`/`4656`、`4670`、`5140`/`5145`、`4720`/`4722`/`4738`、`1102`；Sysmon `1`（ProcessCreate）、`3`（NetworkConnect）、`11`（FileCreate）、`13`（RegistryEvent）、`23`（FileDelete）。
- 规则方向：非工程站/非白名单源对 FINS 9600 或 CIP 44818/2222 的写/控制类命令；维护窗口外 PLC 写或运行模式变化；Ignition 管理员账号在非常用来源登录、短时间多次失败后成功；用户/角色/安全区/Tag Provider 配置变更无工单；Gateway 审计关闭/配置文件哈希异常变化；工程站出现异常进程或 USB 文件写入。按主机+账号+来源 IP 建基线，规则输出要带工单关联。
- ATT&CK ID：写卡时核对（有效账号、远程服务利用、未授权命令消息等方向仅作参考）。

## 误报与调优

- 计划内工程下载、参数修改、HMI/采集系统重启、Tag Provider 重连、集群/冗余切换会产生日志与连接波动；先同步变更窗口。
- Sysmac/CX-Programmer 在线监控、多工程站并行调试会产生周期 FINS/CIP 读取；与写入/控制操作分开统计。
- Ignition 默认管理员在初始部署/恢复时登录或配置变更属正常，需核对安装单与维护记录；Docker/容器部署的日志路径与主机进程名不同。
- Windows 日志采集受审计策略影响：未开启命令行审计时会缺 `CommandLine`，应在规则中标注字段缺失并建议补采，而不是把缺字段当无事件。

## 来源与许可

- 来源 1：Omron 公开技术资料与手册目录（FINS 协议参考、CX-Programmer/Sysmac Studio 手册、NJ/NX 内置 EtherNet/IP 端口手册，https://www.ia.omron.com/ 或 https://automation.omron.com/）；具体命令码/端口/机型差异写卡时按持有手册核对；取得 2026-12-24；许可 Omron 手册版权，仅引用公开接口名称与观测方向。
- 来源 2：ODVA EtherNet/IP 与 CIP 公开规范摘要（https://www.odva.org/）；服务码与对象模型按公开摘要列出，具体属性写卡时按规范核对；取得 2026-12-24；许可 ODVA 规范版权，未复制正文。
- 来源 3：Inductive Automation Ignition 8.1 官方文档（https://docs.inductiveautomation.com/）；版本 8.1.x；取得 2026-12-24；许可文档版权（Ignition 软件自身另有许可），仅引用公开配置概念与日志方向。
- 来源 4：Microsoft Windows 事件日志/Sysmon 文档（https://learn.microsoft.com/）、Wireshark/TShark 文档与字段清单；取得 2026-12-24；许可 Microsoft 文档条款与 GPL-2.0-or-later。
- 来源 5：库内 [PLC与SCADA平台/README.md](README.md)、[SiemensTIA与WinCC.md](SiemensTIA与WinCC.md)、[Schneider与MELSEC.md](Schneider与MELSEC.md)、[Studio5000与FactoryTalk.md](Studio5000与FactoryTalk.md)。
- 自写正文：项目补写，MIT 许可；适用条件：仅用于授权实验台/隔离环境与离线日志的只读权限模型核对与日志字段设计；不连接生产 PLC/Gateway、不发送写/控制命令、不修改用户/角色/Tag Provider 配置；命令码、服务码与配置路径写卡时按厂商文档复核。
- 证据状态：文档核对（命令与字段对照厂商/官方文档，未在真实 PLC 或 Ignition 环境执行）。
