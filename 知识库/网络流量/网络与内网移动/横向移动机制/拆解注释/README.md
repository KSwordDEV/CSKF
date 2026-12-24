# 拆解注释：对应表

本目录是对 [机制与源码拆解.md](../机制与源码拆解.md) 所引用的上游源码与官方文档的逐段中文注释。全部为**静态阅读**，未编译、未运行、未连接任何目标；引用行号以 `上游原文/SHA256SUMS.txt` 校验过的文件为准。库内已有同提交副本的 `psexec.py`、`smbexec.py`、`wmiexec.py`、`atexec.py` 不重复复制，注释中以 `../../../开源红队工具手册/impacket/examples/` 相对链接引用。

| 注释文件 | 对应上游文件 | 对应机制文节 | 覆盖要点 |
| --- | --- | --- | --- |
| [psexec与smbexec服务执行链注释.md](psexec与smbexec服务执行链注释.md) | 库内 `开源红队工具手册/impacket/examples/psexec.py`（45–63、89–100、102–119、121–223）、`smbexec.py`（57–59、173–186、264–302） | §4.1、§4.2、§6.1、§6.2 | RemCom 结构体与三根管道、`svcctl` 绑定、`openPipe` 的 50×2s 轮询、`ServiceInstall`/`copy_file`；smbexec 的 `lpBinaryPathName=command` 拼装与 SHARE/SERVER 两种输出回读 |
| [DCOM-Exec三大对象激活链注释.md](DCOM-Exec三大对象激活链注释.md) | `上游原文/impacket/examples/dcomexec.py`（12–25、84–102、134–178、372–383、437–485）、`上游原文/impacket/impacket/dcerpc/v5/dcomrt.py`（995–1012、1108–1112、1132–1137、1829–1856） | §4.5、§6.5 | 三个 CLSID 与 `IDispatch` 调用链、`OBJREF` 四类解析、MMC20 `ExecuteShellCommand` 的 4 参数逆序压栈、`DCOMConnection` 默认 `PKT_PRIVACY`、`RemoteCreateInstance` 的 `activationBLOB` 四结构 |
| [SCMR与TSCH-RPC接口注释.md](SCMR与TSCH-RPC接口注释.md) | `上游原文/impacket/impacket/dcerpc/v5/scmr.py`（1266–1281、1352–1365、1461–1475、1503–1512）、`tsch.py`（665–699、746–790）、`atsvc.py`（193–219）、`epm.py`（1183、1205–1216、1253） | §3.1、§3.2、§3.3、§4.8、§4.9 | `hROpenSCManagerW` 默认访问掩码缺 `CREATE_SERVICE`、`hRCreateServiceW` 默认 `AUTO_START`、`hSchRpcRegisterTask` 的 `xml`/`logonType`、旧 `atsvc` 对照、端口映射器 135 |
| [winrmattack-WSMan协议交互注释.md](winrmattack-WSMan协议交互注释.md) | `上游原文/impacket/impacket/examples/ntlmrelayx/attacks/winrmattack.py`（26–99、101–200、202–243、249–260） | §3.5、§4.4、§6.4 | 四个 SOAP 动作（`transfer/Create`、`windows/shell/Command`、`Receive`、`transfer/Delete`）、`ResourceURI .../windows/shell/cmd`、`WINRS_CODEPAGE=437`、`ShellId`/`CommandId` 正则、base64 流 |
| [WinRM与WMI安全配置文档注释.md](WinRM与WMI安全配置文档注释.md) | `上游原文/win32/desktop-src/WinRM/authentication-for-remote-connections.md`、`installation-and-configuration-for-windows-remote-management.md`、`quotas.md`；`WmiSdk/creating-processes-remotely.md`、`securing-a-remote-wmi-connection.md`、`tracing-wmi-activity.md`、`logging-wmi-activity.md`；`com/enabledcom.md`、`launchpermission.md`、`defaultlaunchpermission.md`；`Services/service-security-and-access-rights.md`、`installing-a-service.md`；`TaskSchd/taskfolder-registertask.md`、`security-contexts-for-running-tasks.md` | §3.1、§3.3、§3.4、§3.5、§7、§8 | WinRM 默认认证与准入、`quickconfig` 与配额、`Win32_Process.Create` 不可交互与权限、WMI ETW 通道、`EnableDCOM`/`LaunchPermission`/`DefaultLaunchPermission` 优先级、SCM 访问位、`TASK_LOGON_*` 与默认 DACL |

补充：`wmiexec.py` 与 `atexec.py` 的逐行注释未单独成篇，其关键行（`wmiexec.py:45,69-118,127,254-297`、`atexec.py:65,116-125,128-139,141-185,189-253`）已在 [机制与源码拆解.md](../机制与源码拆解.md) §4.3、§4.4、§6.3、§6.6 中以行号逐段说明；接口侧见 [SCMR与TSCH-RPC接口注释.md](SCMR与TSCH-RPC接口注释.md)。

<!-- kb-navigation:start -->

- [DCOM-Exec三大对象激活链注释.md](DCOM-Exec三大对象激活链注释.md)
- [SCMR与TSCH-RPC接口注释.md](SCMR与TSCH-RPC接口注释.md)
- [WinRM与WMI安全配置文档注释.md](WinRM与WMI安全配置文档注释.md)
- [psexec与smbexec服务执行链注释.md](psexec与smbexec服务执行链注释.md)
- [winrmattack-WSMan协议交互注释.md](winrmattack-WSMan协议交互注释.md)

<!-- kb-navigation:end -->
