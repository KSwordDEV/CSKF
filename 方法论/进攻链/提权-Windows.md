# Windows 提权索引（TA0004，R-PRIV-01）

范围：以 MITRE ATT&CK Enterprise `v20.2` 的 `TA0004 Privilege Escalation` 为基准，按 UAC、令牌/特权、服务/计划任务、ACL/安装器、漏洞利用与账号域策略五条主线整理 Windows 提权索引，并指向库内 `R-PE`、`R-CRD` 与 `R-WIN` 命令卡。适用前提是书面授权的隔离靶场与只读/可回滚核对；不提供针对真实第三方主机的提权步骤。占位符统一为 `<TARGET_HOST>`、`<TARGET_USER>`、`<SERVICE_NAME>`、`<SERVICE_EXE>`、`<TARGET_EXE>`、`<REG_PATH>`、`<PAYLOAD_PATH>`，示例仅用 `192.0.2.0/24`、`lab.test`。

证据状态：**静态摘录**。本文只摘录 MITRE ATT&CK 官方页面静态文本与库内既有命令卡/机制索引；未在本机执行任何提权利用、未修改服务、任务、ACL 或 UAC 配置。

## 1. TA0004 战术定义与 Windows 相关父技术

上游 [TA0004.html](上游原文/文档/TA0004.html) 原文：「Privilege Escalation consists of techniques that adversaries use to gain higher-level permissions on a system or network. Adversaries can often enter and explore a network with unprivileged access but require elevated permissions to follow through on their objectives. Common approaches are to take advantage of system weaknesses, misconfigurations, and vulnerabilities. Examples of elevated access include: SYSTEM/root level; local administrator; user account with admin-like access; user accounts with access to specific system or perform specific function.」

`TA0004` 页面列出的父技术包括 `T1548` Abuse Elevation Control Mechanism、`T1134` Access Token Manipulation、`T1098` Account Manipulation、`T1547` Boot or Logon Autostart Execution、`T1037` Boot or Logon Initialization Scripts、`T1543` Create or Modify System Process、`T1484` Domain or Tenant Policy Modification、`T1611` Escape to Host、`T1546` Event Triggered Execution、`T1068` Exploitation for Privilege Escalation、`T1055` Process Injection、`T1053` Scheduled Task/Job、`T1078` Valid Accounts。其中 `T1484`、`T1055`、`T1547`、`T1546` 等同时出现在 `TA0003 Persistence`，写卡时按实际行为分别回填，不重复造编号。

## 2. 机制与材料拆解

### 2.1 UAC 绕过（T1548.002）

上游 [T1548.002.html](上游原文/文档/T1548.002.html) 原文：「Windows User Account Control (UAC) allows a program to elevate its privileges (tracked as integrity levels ranging from low to high) to perform a task under administrator-level permissions, possibly by prompting the user for confirmation. ... If the UAC protection level of a computer is set to anything but the highest level, certain Windows programs are allowed to elevate or auto-elevate their execution without user interaction.」页面同时引用 `T1559.001` Component Object Model、`T1218.011` Rundll32、`T1574.001` DLL 等关联技术；检测策略 `DET0388` / `AN1094` 关注 auto-elevated 二进制（如 `eventvwr.exe`、`sdclt.exe`）、UAC 相关注册表键修改与异常父子进程链。库内只读核对与配置清单见 [UAC绕过.md](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/UAC绕过.md)（R-CRD-10，只读注册表与 autoElevate 清单，未执行绕过利用）。

### 2.2 令牌与特权（T1134 / 特权位）

上游 [T1134.html](上游原文/文档/T1134.html) 原文：「Windows uses access tokens to determine the ownership of a running process. A user can manipulate access tokens to make a running process appear as though it is the child of a different process or belongs to someone other than the user that started the process. When this occurs, the process also takes on the security context associated with the new token. An adversary can use built-in Windows API functions to copy access tokens from existing processes; this is known as token stealing.」子技术：`T1134.001` Token Impersonation/Theft、`.002` Create Process with Token、`.003` Make and Impersonate Token、`.004` Parent PID Spoofing、`.005` SID-History Injection。检测策略 `DET0283` / `AN0786` 关注 `LogonUser`、`DuplicateTokenEx`、`runas` 等令牌 API/命令后以不同安全上下文派生进程。

库内落点：[Windows令牌.md](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/Windows令牌.md)（R-CRD-09，`whoami /all`、完整性级别与特权枚举）、[Potato家族.md](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/Potato家族.md)（R-PE-01，SeImpersonate 前提与版本矩阵）、[特权与备份.md](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/特权与备份.md)（R-PE-02，SeBackup/SeRestore/SeTakeOwnership/SeDebug）、[令牌与权限模型](../../知识库/身份权限/凭据获取与身份攻击/令牌与权限模型/README.md)。

### 2.3 服务、计划任务、ACL 与安装器（T1543.003 / T1574 / T1546 / T1053.005）

- 上游 [T1543.003.html](上游原文/文档/T1543.003.html) 原文：「Windows service configuration information, including the file path to the service's executable or recovery programs/commands, is stored in the Windows Registry. Adversaries may install a new service or modify an existing service to execute at startup in order to persist on a system. Service configurations can be set or modified using system utilities (such as sc.exe), by directly modifying the Registry, or by interacting directly with the Windows API.」检测策略 `DET0552` / `AN1527` 关注 `sc.exe`/PowerShell 创建服务、`HKLM\System\CurrentControlSet\Services` 注册表变更与服务可执行路径。
- 上游 [T1574.html](上游原文/文档/T1574.html) 原文：「Hijacking execution flow can be for the purposes of persistence, since this hijacked execution may reoccur over time. Adversaries may also use these mechanisms to elevate privileges or evade defenses, such as application control or other restrictions on execution.」Windows 相关子技术：`.001` DLL、`.005` Executable Installer File Permissions Weakness、`.008` Path Interception by Search Order Hijacking、`.009` Path Interception by Unquoted Path、`.010` Services File Permissions Weakness、`.011` Services Registry Permissions Weakness、`.012` COR_PROFILER、`.013` KernelCallbackTable、`.014` AppDomainManager。检测策略 `DET0218` / `AN0609` 关注服务二进制路径、注册表键与 DLL 加载路径异常修改。
- 关联 `T1546` 的 Windows 子技术：`.008` Accessibility Features、`.010` AppInit DLLs、`.011` Application Shimming、`.012` Image File Execution Options Injection、`.015` Component Object Model Hijacking、`.016` Installer Packages；`T1053.005` Scheduled Task 用于定时触发。页面未在本目录单独抓取，具体检测字段 **写卡时核对**。
- 库内落点：[服务与ACL.md](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/服务与ACL.md)（R-PE-03）、[服务与安装器.md](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/服务与安装器.md)（R-CRD-11）、[任务与COM.md](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/任务与COM.md)（R-CRD-12）、[Windows服务组件.md](../../知识库/检测响应/持久化与启动链/命令卡/Windows服务组件.md)、[Windows冷门启动点.md](../../知识库/检测响应/持久化与启动链/命令卡/Windows冷门启动点.md)、[Windows端点攻防/代码卡](../../知识库/Windows/Windows端点攻防/代码卡/README.md)。

### 2.4 漏洞利用与中继（T1068 / T1611）

上游 [T1068.html](上游原文/文档/T1068.html) 原文：「Exploitation of a software vulnerability occurs when an adversary takes advantage of a programming error in a program, service, or within the operating system software or kernel itself to execute adversary-controlled code. ... When initially gaining access to a system, an adversary may be operating within a lower privileged process which will prevent them from accessing certain resources on the system.」检测策略 `DET0514` / `AN1419` 关注内核驱动/OS 组件利用后出现的异常进程或令牌行为。

Windows 侧的 `T1611` Escape to Host 关注容器/虚拟化到宿主边界，`T1484` Domain or Tenant Policy Modification 关注 GPO、域信任与租户策略修改；两者均需结合主机/域审计事件与变更单核对，具体子技术与检测策略编号 **写卡时核对**。

库内落点：[漏洞与中继提权.md](../../知识库/身份权限/凭据获取与身份攻击/代码卡/漏洞与中继提权.md)（R-PE-04，PrintNightmare、HiveNightmare、PetitPotam、KrbRelayUp 前提与检测，文档核对）、[检测与修复映射.md](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/检测与修复映射.md)（R-PE-08，事件 ID/日志/修复回滚对照）、[Windows审计证据](../../知识库/检测响应/Windows审计证据/README.md)、[Windows 日志分析](../../知识库/检测响应/Windows日志分析/README.md)。

### 2.5 账号、认证与域策略（T1098 / T1556 / T1078）

上游 [T1098.html](上游原文/文档/T1098.html) 原文：「Account manipulation may consist of any action that preserves or modifies adversary access to a compromised account, such as modifying credentials or permission groups. ... In order to create or manipulate accounts, the adversary must already have sufficient permissions on systems or the domain.」检测策略 `DET0096` / `AN0265`–`AN0269` 覆盖账号属性、组成员、服务主体与角色变更。`T1556` Modify Authentication Process（[T1556.html](上游原文/文档/T1556.html)）的 Windows 面（LSASS、SAM、密码过滤 DLL、网络提供者）见 `DET0104` / `AN0287`。`T1078` Valid Accounts（[T1078.html](上游原文/文档/T1078.html)）的 Windows 登录异常见 `DET0560` / `AN1543`。库内落点：[凭据获取与身份攻击](../../知识库/身份权限/凭据获取与身份攻击/README.md)、[Windows持久化.md](../../知识库/身份权限/凭据获取与身份攻击/后渗透命令卡/Windows持久化.md)、[Windows认证与扩展.md](../../知识库/检测响应/持久化与启动链/代码卡/Windows认证与扩展.md)。

## 3. 与 R-PE / R-CRD / R-WIN 命令卡映射

| 主线 | 命令卡/代码卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| 令牌与特权 | [R-CRD-09 Windows令牌](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/Windows令牌.md)、[R-PE-01 Potato家族](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/Potato家族.md)、[R-PE-02 特权与备份](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/特权与备份.md) | 特权枚举、SeImpersonate 版本矩阵、SeBackup/SeDebug 等 | 靶场实测 |
| UAC | [R-CRD-10 UAC绕过](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/UAC绕过.md) | UAC 注册表 5 项、autoElevate 清单；只读 | 靶场实测 |
| 服务/ACL/安装器 | [R-PE-03 服务与ACL](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/服务与ACL.md)、[R-CRD-11 服务与安装器](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/服务与安装器.md)、[R-CRD-12 任务与COM](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/任务与COM.md) | 未加引号路径、ACL、AlwaysInstallElevated、任务与 COM | 靶场实测（只读） |
| 漏洞与中继 | [R-PE-04 漏洞与中继提权](../../知识库/身份权限/凭据获取与身份攻击/代码卡/漏洞与中继提权.md)、[R-PE-05 Linux新链](../../知识库/身份权限/凭据获取与身份攻击/代码卡/Linux新链.md) | 公开漏洞前提、版本与检测；代码卡 | 文档核对 |
| 云/K8s 跨面 | [R-PE-06 云IAM提权](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/云IAM提权.md)、[R-PE-07 K8s提权](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/K8s提权.md) | 云 IAM 角色链、RBAC 与 kubelet | 靶场实测 |
| 检测与修复 | [R-PE-08 检测与修复映射](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/检测与修复映射.md) | 事件 ID/日志、注册表/文件痕迹、失败原因与回滚 | 文档核对 |
| R-WIN 对象与远程入口 | [R-WIN-18 ACL查询](../../知识库/网络流量/网络与内网移动/横向移动机制/命令卡/Windows横向/ACL查询.md)、[R-WIN-09 计划任务](../../知识库/网络流量/网络与内网移动/横向移动机制/命令卡/Windows横向/计划任务.md)、[R-WIN-10 远程服务](../../知识库/网络流量/网络与内网移动/横向移动机制/命令卡/Windows横向/远程服务.md)、[R-WIN-16 AD枚举](../../知识库/网络流量/网络与内网移动/横向移动机制/命令卡/Windows横向/AD枚举.md)、[R-WIN-17 域与信任](../../知识库/网络流量/网络与内网移动/横向移动机制/命令卡/Windows横向/域与信任.md)、[R-WIN-19 ADCS命令](../../知识库/网络流量/网络与内网移动/横向移动机制/命令卡/Windows横向/ADCS命令.md) | 对象权限、计划任务、远程服务、AD/域信任与证书服务查询 | 靶场实测 |

Windows 侧其他命令入口：[Windows 操作命令卡](../../知识库/Windows/操作命令卡/README.md)、[Windows 服务管理](../../知识库/Windows/服务管理/README.md)、[Windows横向命令卡/README.md](../../知识库/网络流量/网络与内网移动/横向移动机制/命令卡/Windows横向/README.md)、[提权命令卡/README.md](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/README.md)。

## 4. 检测观测与核对清单

| 主线 | 信号 | 日志/事件字段 | 误报边界 | ATT&CK ID | 上游检测策略 |
| --- | --- | --- | --- | --- | --- |
| UAC 绕过 | auto-elevated 程序异常派生高完整性进程、UAC 键修改 | 4688/Sysmon 1 父子进程、Sysmon 12/13 注册表、安全 4688/4672 | 合法安装器/系统工具自提升与测试签名程序会误报；按签名与安装窗口核对 | `T1548.002`、`T1559.001`、`T1218.011` | [T1548.002 DET0388](上游原文/文档/T1548.002.html) / AN1094 |
| 令牌操纵 | 令牌 API 调用、不同安全上下文派生进程、runas 异常 | 4688/Sysmon 10（ProcessAccess）、4672、令牌/特权审计 | 运维工具、服务账户与远程管理会使用令牌 API；按父进程与目标账号基线核对 | `T1134`、`T1134.001`–`.005` | [T1134 DET0283](上游原文/文档/T1134.html) / AN0786 |
| 服务创建/修改 | `sc.exe`/PowerShell 写服务、服务键与路径变更 | 7045、4697、Sysmon 13、`HKLM\System\CurrentControlSet\Services` | 软件安装、驱动更新与补丁会触发；按签名、路径与变更单核对 | `T1543.003`、`T1574.005`/`.009`/`.010`/`.011` | [T1543.003 DET0552](上游原文/文档/T1543.003.html) / AN1527；[T1574 DET0218](上游原文/文档/T1574.html) / AN0609 |
| 漏洞利用/中继 | 内核/驱动异常、特权进程异常行为、认证中继后提权 | Sysmon 1/7/10、4688、系统日志与崩溃/驱动事件、认证日志 | 补丁窗口、旧驱动兼容与测试签名环境会触发；结合版本与补丁状态 | `T1068`、`T1611` | [T1068 DET0514](上游原文/文档/T1068.html) / AN1419 |
| 账号/认证修改 | 账号属性、组成员、密码过滤/认证包变更 | 4720/4722/4724/4728/4732、Sysmon 注册表与 DLL 加载、LSASS 访问 | 入离职、权限审批与合法认证组件更新会误报；按审批与操作者基线核对 | `T1098`、`T1556`、`T1078` | [T1098 DET0096](上游原文/文档/T1098.html) / AN0265–AN0269；[T1556 DET0104](上游原文/文档/T1556.html) / AN0287 |

核对清单：

- [ ] 先在隔离靶场确认当前完整性级别、账号组与 UAC 策略；只读核对优先，任何修改须有快照与回滚步骤。
- [ ] 服务/ACL 类检查同时核对 `ImagePath`、服务注册表 ACL、可执行文件/目录权限与安装器策略，不只看单一命令输出。
- [ ] 令牌类结论区分「拥有特权」与「可触发利用」；SeImpersonate 等前提需结合补丁版本与目标进程实际令牌。
- [ ] 远程/域入口核对使用只读查询，R-WIN 命令只在授权主机与账号上执行；不采集真实凭据或哈希。
- [ ] 未抓取页面的 `T1484`、`T1546`、`T1053.005`、`T1611` Windows 子面检测字段写「写卡时核对」。

## 5. 来源与许可

- **证据状态**：`静态摘录`。仅摘录 MITRE ATT&CK 官方页面静态文本与库内既有命令卡/代码卡索引；未执行任何提权利用或配置修改。
- **上游文档**：MITRE ATT&CK <https://attack.mitre.org/>，页面内容 `ATT&CK content v20.2`（网站 `v5.2.2`），取得时间 2026-12-24，许可 MITRE ATT&CK 许可（[上游原文/ATTACK-LICENSE.txt](上游原文/ATTACK-LICENSE.txt)），**独立归档，不并入自写 MIT 内容**。归档与哈希见 [上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- **库内材料**：提权命令卡与代码卡为项目补写（MIT）并依据隔离靶场实测或文档核对，具体证据状态以各卡卡头为准；Windows 横向 R-WIN 命令卡见 [Windows横向命令卡/README.md](../../知识库/网络流量/网络与内网移动/横向移动机制/命令卡/Windows横向/README.md)。
- **本项目补写**：五条主线归纳、R-PE/R-WIN 映射表与检测核对清单为原创内容，采用 MIT 许可；仅用于授权演练、隔离靶场与检测规则设计。
