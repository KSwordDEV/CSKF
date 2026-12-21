# 拆解注释：WinRM / WMI / DCOM / 服务 / 任务计划官方文档的安全配置段落

- 原文件（均在 `上游原文/win32/desktop-src/` 下）：
  - `WinRM/authentication-for-remote-connections.md`（22、35–38、40、46、50、56–58、62 行）
  - `WinRM/installation-and-configuration-for-windows-remote-management.md`（25–26、43–48、88 行）
  - `WinRM/quotas.md`（30、69、71、88、94 行）
  - `WmiSdk/creating-processes-remotely.md`（12、19、21 行）
  - `WmiSdk/securing-a-remote-wmi-connection.md`（26、50–58、94–96 行）
  - `WmiSdk/tracing-wmi-activity.md`（29–66 行）、`WmiSdk/logging-wmi-activity.md`（12、23、37 行）
  - `com/enabledcom.md`（17–20、30–31 行）、`com/launchpermission.md`（18–20、25 行）、`com/defaultlaunchpermission.md`（23–24、33–37 行）
  - `Services/service-security-and-access-rights.md`（24–27 行）、`Services/installing-a-service.md`（48–51、61 行）
  - `TaskSchd/taskfolder-registertask.md`（124–129 行）、`TaskSchd/security-contexts-for-running-tasks.md`（15、44–45、53 行）
- 上游与许可：MicrosoftDocs/win32，commit `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`，**文档 CC BY 4.0**（`上游原文/win32/LICENSE`），代码样本 MIT（`上游原文/win32/LICENSE-CODE`）。本库未改动原文，只在下方以中文摘述并标注行号。
- 说明：仅静态阅读，**未在真实主机上配置这些项、未验证任何设置的效果**。

## 1. WinRM：认证与访问准入（authentication-for-remote-connections.md）

- **22 行**：`WinRMRemoteWMIUsers__` 本地组限制谁能远程访问 WinRM（开启后只有该组成员可远程用 WinRM/WMI）。
- **35 行**：域内（且目标不是 localhost/127.0.0.1/[::1]）时默认 **Kerberos**。
- **36 行**：非域或访问 localhost 时默认 **Negotiate**。
- **38 行**：显式提供凭据时 Negotiate 默认生效，由客户端决定走 Kerberos 还是 NTLM——这决定 4624 的 `AuthPackageName` 是 `Kerberos` 还是 `NTLM`，也决定 PtH/OptH 哪个可行。
- **40 行**：未启用 HTTPS 时必须把目标加入客户端 `TrustedHosts` 才允许非本地 WinRM 连接。
- **46 行**：**Basic** 认证默认关闭（且需 HTTPS）；**50 行**：Digest 不被服务端支持，仅客户端支持。
- **56–58 行**：UAC 的远程限制；`LocalAccountTokenFilterPolicy=1` 可让本地账户的远程管理访问拿到完整令牌（默认非 RID 500 的本地管理员在远程被削减令牌）。
- **62 行**：Kerberos 认证不能用 IP 地址，须用主机名——这解释了用 IP 连接 WinRM 时常见“退回 NTLM 或直接失败”。

## 2. WinRM：安装配置与配额（installation-and-configuration / quotas）

- `installation-and-configuration-for-windows-remote-management.md:25`：`WinRM` 服务随系统自动启动；**26 行**：默认**没有** listener（要 `winrm quickconfig` 才建）。
- **43–48 行**：`winrm quickconfig` 三件事——启动服务、配置 HTTP/HTTPS listener、添加防火墙例外；**88 行**：`winrm quickconfig -transport:https`。
- `quotas.md:30`：`IdleTimeout` 默认 180000 毫秒（空闲 shell 超过即删除）；**71 行**：`winrm get winrm/config` 可查看配额；示例配置在 **88 行** `MaxConcurrentUsers = 10`、**94 行** `MaxShellsPerUser = 30`；**69 行**：WinRM 2.0 把 `MaxShellRunTime` 设成只读。
- 检测含义：未启 listener 的目标上 WinRM 500 类错误属正常；一旦在 WinRM 日志里看到壳，配额是天然限额（短时间内大量 shell 或 shell 长期不关 = 异常）。

## 3. WMI：远程进程的语义与权限（WmiSdk）

- `creating-processes-remotely.md:12`：`Win32_Process.Create` 可在远程执行脚本或程序，但**出于安全原因该进程不能交互**；
- **19 行**：远程创建的进程无界面，但会显示在**任务管理器**中；调用者须对 `root\cimv2` 命名空间有 **Execute Method** 权限并有 **Remote Enable**；
- **21 行**：`Win32_ScheduledJob.Create` 可远程创建**可交互**进程，但它以 `LocalSystem` 运行。
- `securing-a-remote-wmi-connection.md:26`：WMI 有默认的 DCOM 模拟、认证与认证服务设置要求，**32 行**起是默认值表；**50–58 行**：DCOMCnfg 远程启动与激活权限；**94–96 行**：命名空间可要求 `RPC_C_AUTHN_LEVEL_PKT_PRIVACY`（`pktPrivacy`）才返回数据。
- 日志侧：`tracing-wmi-activity.md:29–31` 启用 Trace 通道 `Applications and Service Logs | Microsoft | Windows | WMI Activity`；**33–66 行** 给出事件 1（`GroupOperationID`、`OperationId`、`Operation`、`User`、`Namespace`）、事件 2（`ProviderName`、`Path`）、事件 3 的字段。`logging-wmi-activity.md:12`：自 Vista 起 WMI 只用 ETW，不再支持文本日志；**23、37 行** 是 Vista 前的 `%windir%\system32\wbem\logs` 与注册表开关。→ 现代主机上应看 **`Microsoft-Windows-WMI-Activity/Operational`**，而不是找文本日志。

## 4. DCOM 的三个开关（com）

- `enabledcom.md:17–20`：`HKLM\SOFTWARE\Microsoft\Ole\EnableDCOM`（REG_SZ）——`N` 阻止所有远程 DCOM（**30 行**），`Y` 按 `LaunchPermission` 逐类允许（**31 行**）。
- `launchpermission.md:18–20`：按 `AppID{GUID}` 的 `LaunchPermission`；**25 行**：REG_BINARY（ACL），校验时模拟客户端——没写这个值时不是“全拒”，而是回退到 `DefaultLaunchPermission`。
- `defaultlaunchpermission.md:23–24`：`HKLM\SOFTWARE\Microsoft\Ole\DefaultLaunchPermission`；**33–37 行**：默认给 `Administrators`、`SYSTEM`、`INTERACTIVE` 允许启动；`LaunchPermission` 优先于它。
- 检测提示：`EnableDCOM=N` 能挡 dcomexec/wmiexec 但挡不住 SMB 上的 SCM（psexec/smbexec）；`DefaultLaunchPermission` 把 `INTERACTIVE` 列入了允许，因此**交互登录会话中的普通用户也可能激活某些类**——这正说明只看“是不是管理员”不够，还要看具体 AppID 的 `LaunchPermission`。

## 5. SCM 访问权与服务安装（Services）

- `service-security-and-access-rights.md:24` `SC_MANAGER_ALL_ACCESS (0xF003F)`；**25 行** `SC_MANAGER_CREATE_SERVICE (0x0002)`（调用 `CreateService` 所必需）；**26 行** `SC_MANAGER_CONNECT (0x0001)`；**27 行** `SC_MANAGER_ENUMERATE_SERVICE (0x0004)`。
- `installing-a-service.md:48–51`：`OpenSCManager(NULL, NULL, SC_MANAGER_ALL_ACCESS)`；**61 行**：`CreateService(..., SERVICE_ALL_ACCESS, SERVICE_WIN32_OWN_PROCESS, SERVICE_DEMAND_START, SERVICE_ERROR_NORMAL, szPath, ...)`——对照 impacket `scmr.py:1352,1461` 的默认值：`dwStartType` 默认是 `SERVICE_AUTO_START`（比文档示例更“持久”），smbexec 才显式改成 `SERVICE_DEMAND_START`（`smbexec.py:293`）。这条差异本身可用于区分工具（AUTO_START 的服务是持久化信号，DEMAND_START 更像一次性执行）。

## 6. 任务计划的登录上下文与 DACL（TaskSchd）

- `taskfolder-registertask.md:124–129`：`TASK_LOGON_NONE=0`、`TASK_LOGON_PASSWORD=1`、`TASK_LOGON_S4U=2`、`TASK_LOGON_INTERACTIVE_TOKEN=3`、`TASK_LOGON_GROUP=4`、`TASK_LOGON_SERVICE_ACCOUNT=5`——atexec 用 `TASK_LOGON_NONE` + 任务 XML 的 `S-1-5-18`（`atexec.py:189,152-156`），即“无需凭据、以 SYSTEM 运行”。
- `security-contexts-for-running-tasks.md:15,44`：`TASK_LOGON_PASSWORD` 需保存密码；**45 行** `TASK_LOGON_S4U`；**53 行**：默认只有创建者可读、改、删、运行自己的任务——这解释了 atexec “注册→运行→删除”三步都能用同一个网络登录会话完成，无需额外的所有者/权限。
- 结合 `starting-an-executable-when-a-task-is-registered.md`（Registration Trigger）与 `registrationinfo-xmltext.md:23–29`（`RegistrationInfo.XmlText`）：atexec 写 `<Author>`（`atexec.py:128-139`）改的是任务注册信息文本，而它恰恰是任务计划操作日志 106 事件的来源之一。
