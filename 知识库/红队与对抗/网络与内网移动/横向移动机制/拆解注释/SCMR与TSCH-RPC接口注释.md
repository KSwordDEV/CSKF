# 拆解注释：SCMR 与 TSCH 的 RPC 接口封装（impacket）

- 原文件：`上游原文/impacket/impacket/dcerpc/v5/scmr.py`（1266–1281、1352–1365、1461–1475、1503–1512 行）；`上游原文/impacket/impacket/dcerpc/v5/tsch.py`（665–699、746–790 行）；`上游原文/impacket/impacket/dcerpc/v5/atsvc.py`（193–219 行）；`上游原文/impacket/impacket/dcerpc/v5/epm.py`（1183、1205–1216、1253 行）
- 上游与许可：fortra/impacket，commit `0b1d15555abfcc71c9990b84e7a50d5008488107`，**Apache 2.0 改写版**（`上游原文/impacket/LICENSE`）。
- 说明：仅逐行静态阅读，**未在任何环境调用这些 RPC**。这个文件是 `psexec.py`、`smbexec.py`、`atexec.py` 的“接口侧”对照：它们调用的就是下面这些封装。

## 1. SCMR：服务控制管理器（`\pipe\svcctl`）

```python
# scmr.py 1461–1466
def hROpenSCManagerW(dce, lpMachineName='DUMMY\x00', lpDatabaseName='ServicesActive\x00',
                     dwDesiredAccess=SERVICE_START | SERVICE_STOP | SERVICE_CHANGE_CONFIG |
                     SERVICE_QUERY_CONFIG | SERVICE_QUERY_STATUS | SERVICE_ENUMERATE_DEPENDENTS |
                     SC_MANAGER_ENUMERATE_SERVICE):              # 1461：默认请求的访问掩码
    openSCManager = ROpenSCManagerW()
    openSCManager['lpMachineName'] = checkNullString(lpMachineName)      # 1463
    openSCManager['lpDatabaseName'] = checkNullString(lpDatabaseName)    # 1464
    openSCManager['dwDesiredAccess'] = dwDesiredAccess                   # 1465
    return dce.request(openSCManager)                                    # 1466
```

注意默认 `dwDesiredAccess` 里**没有** `SC_MANAGER_CREATE_SERVICE (0x0002)`（该位定义见 `上游原文/win32/desktop-src/Services/service-security-and-access-rights.md:25`）；smbexec 的 `hRCreateServiceW` 之所以能成功，是因为 psexec/smbexec 在 `__init__` 里以 `SC_MANAGER_ALL_ACCESS` 重新打开了 SCM 句柄（`smbexec.py:188-205` 一带的 `hROpenSCManagerW` 调用传了 `SC_MANAGER_ALL_ACCESS`）——用默认参数直接调 `hRCreateServiceW` 在权限最小时会被拒。

```python
# scmr.py 1352（签名，节选）
def hRCreateServiceW(dce, hSCManager, lpServiceName, lpDisplayName,
                     dwDesiredAccess=SERVICE_ALL_ACCESS,
                     dwServiceType=SERVICE_WIN32_OWN_PROCESS,
                     dwStartType=SERVICE_AUTO_START,          # 1352：默认 AUTO_START（与文档示例的 DEMAND_START 不同）
                     dwErrorControl=SERVICE_ERROR_IGNORE,
                     lpBinaryPathName=NULL, ...):             # lpBinaryPathName 即“任意命令行”的载体
```

```python
# scmr.py 1271–1280、1474、1503–1506（节选）
def hRControlService(dce, hService, dwControl):        # 1271：STOP/SHUTDOWN 等控制码
def hRDeleteService(dce, hService):                    # 1277：删除服务对象
def hROpenServiceW(dce, hSCManager, lpServiceName, dwDesiredAccess=SERVICE_ALL_ACCESS)  # 1474
def hRStartServiceW(dce, hService, argc=0, argv=NULL): # 1503：启动（可带参数）
```

对照 `上游原文/win32/desktop-src/Services/installing-a-service.md:48-51,61` 的 Win32 写法：impacket 的 `hROpenSCManagerW`/`hRCreateServiceW`/`hRStartServiceW` 分别等价于 `OpenSCManager`/`CreateService`/`StartService`，区别只在默认访问掩码与默认启动类型。检测侧：服务创建 = 系统日志 7045，启动 = 7036/7000 等，删除 = 通常只有 7045 记录已存在、删除本身在 7040（若改了配置）之外少有专门事件，需靠 7045 与后续消失的服务名对照。

## 2. TSCH：任务计划 2.0 接口（`\pipe\atsvc` 的 `ITaskService` RPC）

```python
# tsch.py 665–678
def hSchRpcRegisterTask(dce, path, xml, flags, sddl, logonType, pCreds=()):
    request = SchRpcRegisterTask()
    request['path'] = checkNullString(path)        # 667：任务路径 \TaskName
    request['xml'] = checkNullString(xml)          # 668：整份任务 XML 文本
    request['flags'] = flags                       # 669：TASK_CREATE / TASK_UPDATE 等
    request['sddl'] = sddl                         # 670：任务安全描述符（NULL 用默认）
    request['logonType'] = logonType               # 671：TASK_LOGON_* 枚举，atexec 传 TASK_LOGON_NONE
    ...
    return dce.request(request)                    # 678
```

```python
# tsch.py 746–763、781–790（节选）
def hSchRpcRun(dce, path, pArgs=(), flags=0, sessionId=0, user=NULL):  # 746：立即运行；flags 可含 TASK_RUN_USE_SESSION_ID
def hSchRpcDelete(dce, path, flags=0):                                   # 759：删除任务
def hSchRpcGetLastRunInfo(dce, path):                                    # 781：查上次运行时间（atexec 用它轮询）
def hSchRpcGetTaskInfo(dce, path, flags=0):                              # 786：查任务状态
```

`hSchRpcRegisterTask` 的 `xml` 参数就是 atexec 在 `atexec.py:141-185` 拼出的 XML（含 `<Principal>` `S-1-5-18`、`<Hidden>true</Hidden>`、`<Actions><Exec>`），`hSchRpcRun` 对应 `atexec.py:196,199` 的 `flags=TASK_RUN_USE_SESSION_ID`，`hSchRpcGetLastRunInfo` 对应 `atexec.py:209` 的 `pLastRuntime` 轮询，`hSchRpcDelete` 对应 `atexec.py:216`。**接口封装本身没有任何“隐蔽”逻辑**——隐蔽与否完全取决于调用方传的 XML（`Author` 溢出、`Hidden`）。

## 3. ATSVC：旧版 AT 任务接口（对照）

```python
# atsvc.py 193–219（函数清单，节选）
def hNetrJobAdd(...)        # 193：增加 AT 任务（需给出命令与运行时间）
def hNetrJobDel(...)        # 199：删除
def hNetrJobEnum(...)       # 206：枚举
def hNetrJobGetInfo(...)    # 213：查询状态
```

旧 `atsvc` 的限制（只能建未来 24 小时内的定时任务、不能指定登录类型、不能立即触发）正是 atexec 改走 `tsch` 的原因；攻击者若用这个接口，日志上表现为旧 AT 服务的任务枚举/添加。

## 4. EPM：端点映射器（DCOM 与 RPC 的 135 端口入口）

```python
# epm.py 1183（opnum）
    opnum = 3                 # ept_map：把接口/对象 UUID 的端点映射请求发到 epmapper
# epm.py 1205–1216
def hept_lookup(destHost, inquiry_type=RPC_C_EP_ALL_ELTS, ...):
    if dce is None:
        stringBinding = r'ncacn_ip_tcp:%s[135]' % destHost     # 1207：固定 TCP 135
        rpctransport = transport.DCERPCTransportFactory(stringBinding)
        dce = rpctransport.get_dce_rpc(); dce.connect()          # 1209–1210
    dce.bind(MSRPC_UUID_PORTMAP)                                 # 1215：绑定端口映射接口
```

`hept_map`（`epm.py:1253`）随后以 `EPMTower` 构造查询，得到实际动态端口。对 DCOM（`dcomrt.py:1109` 的 `IRemoteSCMActivator(self.__portmap)`）来说，**任何** `dcomexec`/`wmiexec` 都会先发生一次到 TCP 135 的 RPC 绑定；这条 135 连接是网络侧判断“DCOM 激活”的第一信号，但正常域内管理（如 `services.msc` 远程服务、某些 GPO 操作）同样会触发，需与后续动态端口连接和主机侧原因联合判断。

## 5. 调用链总览

```
psexec.py/smbexec.py: timing = DCERPCTransportFactory('ncacn_np:<host>[\pipe\svcctl]')
    → smbrpc 会话（SMB 445）→ scmr.hROpenSCManagerW → hRCreateServiceW / hRStartServiceW / hRDeleteService
atexec.py: DCERPCTransportFactory('ncacn_np:<host>[\pipe\atsvc]') → tsch.hSchRpcRegisterTask/Run/GetLastRunInfo/Delete
wmiexec.py / dcomexec.py: dcomrt.DCOMConnection → epm.hept_lookup (TCP 135) → IRemoteSCMActivator.RemoteCreateInstance
    → 动态端口 → dcom/wmi.py IWbemLevel1Login.NTLMLogin → IWbemServices.GetObject → Win32_Process.Create
```

（上述调用链是**接口层**，不是可执行步骤；每一跳的权限、失败点与日志特征见 [机制与源码拆解.md](../机制与源码拆解.md) 第 4、6、7 节与 [检测映射.md](../检测映射.md)。）
