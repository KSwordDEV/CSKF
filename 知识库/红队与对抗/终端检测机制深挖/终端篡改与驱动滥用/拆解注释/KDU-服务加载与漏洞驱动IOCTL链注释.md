# KDU 服务加载与漏洞驱动 IOCTL 链注释

## 归档对象与阅读范围

- 上游：hfiref0x/KDU，固定提交 `0827d72e2dd0dad314d6a95f520320ec283178e4`，MIT 许可（`上游原文/KDU/LICENSE.txt`）。
- 本文引用的路径均相对 `知识库/红队与对抗/终端检测机制深挖/终端篡改与驱动滥用/上游原文/`；行号按该固定提交的原始文件计。
- 读法说明：以下只摘录说明机理所需的短代码片段，并在每段给出原文行号；完整原文见 [KDU 归档](../上游原文/KDU/)。本文是注释与对照，不是源码改写，也不构成执行步骤。
- 本机未编译 KDU，未加载任何驱动，未写注册表；文中“可观测”指依据 Windows 记录机制推导的日志线索，未实测。

## 1. 入口与前置条件：`main.cpp`

`main.cpp:903-916` 中，`KDUMain` 先用 `RtlGetVersion` 读取版本，低于 Windows 7 时退出；随后用 `ntsupUserIsFullAdmin()` 检查管理员身份，不满足时打印：

```c
// main.cpp:911-916
if (!ntsupUserIsFullAdmin()) {
    supPrintfEvent(kduEventError, "[!] Administrator privileges are required to continue.\r\n"\
        "[!] Verify that you have sufficient privileges and you are not running program under any compatibility layer.\r\n");
    iResult = ERROR_PRIVILEGE_NOT_HELD;
    break;
}
```

此处提供两个判读要点：

1. KDU 在入口即要求完整管理员上下文，后续 API 还要启用 `SeDebugPrivilege` 与 `SeLoadDriverPrivilege`（`kduprov.cpp:1097-1107`）；仅具备普通用户权限的进程会在权限准备阶段退出，进不到驱动加载段。
2. `ERROR_PRIVILEGE_NOT_HELD` 是 KDU 主动返回的入口错误，不应与驱动加载阶段由内核返回的 `STATUS_ACCESS_DENIED`、`STATUS_IMAGE_ALREADY_LOADED` 等混为一谈。

`main.cpp:966-973` 在 Windows 10 RS5 之后的 build 上调用 `supDetectMsftBlockList(&bEnabled, FALSE, osv.dwBuildNumber, hvciActive)` 并打印 `MSFT Driver block list` 状态。该调用只读注册表状态，不会修改 blocklist 配置；需要看 KDU 判断分支时跳到本文第 9 节。

`main.cpp` 的命令分发在 `:700-855` 一带：`-ps`、`-pse`、`-psw`、`-pho`、`-dmp`、`-map`、`-dse` 等选项分别进入内核内存/对象改写、进程句柄继承、DMP 交换、驱动映射或 DSE 控制处理函数；`-list`/`-listcsv` 用于列出 provider。本文只分析其中的驱动加载与 IOCTL 调用链，不对具体攻击功能展开操作步骤。

## 2. Provider 选择与上下文：`KDUProviderCreate`

`kduprov.cpp:969-1185` 的 `KDUProviderCreate` 负责把 provider 条目、系统版本和系统环境校验串联起来：

| 位置 | 行为 | 注释 |
| --- | --- | --- |
| `kduprov.cpp:989` | `KDUEnsureProviderIdValid(ProviderId)` | 将传入的 provider Id 归一化/校验到内置表范围 |
| `kduprov.cpp:994` | `KDUDetectHypervisor()` | 检测 hypervisor 环境，供后续兼容性判断使用 |
| `kduprov.cpp:1004-1031` | 加载 provider 数据库、取条目并绑定 `prov->LoadData` | 条目的 `DriverName`、`DeviceName`、支持 shellcode 标志、HVCI 支持、最小/最大 build 等字段决定后续路径 |
| `kduprov.cpp:1034-1037` | 检查 `ShellCodeVersion` 与 `SupportedShellFlags` | shellcode 掩码不匹配时中止，说明驱动原语与后续内核代码存在版本耦合 |
| `kduprov.cpp:1061-1064` | HVCI 活动且 provider 声明 `SupportHVCI == 0` 时中止 | 这是 provider 层面的兼容性检查，不是通用内核安全校验 |
| `kduprov.cpp:1073-1093` | 比较 `NtBuildNumber` 与 `MinNtBuildNumberSupport`/`MaxNtBuildNumberSupport` | 条目可限定 Windows build 范围；越界时返回错误 |
| `kduprov.cpp:1094-1095` | `KDUProviderVerifyActionType(prov, ActionType)` | 动作类型与 provider 不匹配时中止 |
| `kduprov.cpp:1097-1107` | 启用 `SE_DEBUG_PRIVILEGE`、`SE_LOAD_DRIVER_PRIVILEGE` | 前者用于进程/对象相关操作，后者是加载内核驱动所需特权；失败分别打印对应的 `Abort` 文本 |
| `kduprov.cpp:1118-1150` | 分配 `KDU_CONTEXT`，绑定 provider、可选 victim 与 prerequisite 回调 | `ValidatePrerequisites` 失败时释放上下文并中止 |
| `kduprov.cpp:1152-1180` | 取当前进程 `PEB` 的当前目录，拼 `DriverName + ".sys"` 成 `DriverFileName` | 说明驱动文件默认落在**调用进程当前目录**，不是固定的 `System32\drivers`；这对文件落地遥测和权限最小化都有意义 |
| `kduprov.cpp:1182-1184` | 调用 `Callbacks.StartVulnerableDriver(Context)`，成功后状态置为 `StateLoaded` | provider 的启动回调决定走内置资源加载还是 PnP/服务路径 |

`kduprov.cpp` 的启动回调链随后调用 `KDUProvStartVulnerableDriver`（见第 5 节）。因为默认路径在 `StartVulnerableDriver` 中先落地 `.sys` 文件再加载，运行区若只监控 `System32\drivers` 目录，会漏掉落在用户当前目录或临时目录的驱动副本。

## 3. 从内置资源提取驱动：`KDUProvExtractVulnerableDriver`

函数范围：`kduprov.cpp:149-193`。

```c
// kduprov.cpp:154-166（节选）
ULONG    resourceSize = 0, writeBytes;
ULONG    uResourceId = Context->Provider->LoadData->ResourceId;
LPWSTR   lpFullFileName = Context->DriverFileName;
PBYTE    drvBuffer;

drvBuffer = (PBYTE)KDULoadResource(uResourceId,
    Context->ModuleBase,
    &resourceSize,
    PROVIDER_RES_KEY,
    Context->Provider->LoadData->IgnoreChecksum ? FALSE : TRUE);
```

逐段注释：

1. **资源来源**：`KDULoadResource` 从 `Context->ModuleBase`（KDU 自身模块）中按 `ResourceId` 取资源；`PROVIDER_RES_KEY` 与 `IgnoreChecksum` 共同决定资源校验方式。该路径取的是 KDU 随程序资源携带的驱动副本，不是从外部下载。
2. **空指针检查**：资源找不到时打印资源 ID 查找失败的错误日志并以 FALSE 返回（`:168-174`）。
3. **落盘**：`supWriteBufferToFile(lpFullFileName, drvBuffer, resourceSize, TRUE, FALSE, &ntStatus)`（`:178-183`），文件名来自第 2 节拼出的当前目录 + `<DriverName>.sys`。写入后会释放 `drvBuffer`（`:185`），并检查 `resourceSize == writeBytes`（`:187-190`）。
4. **可观测推论（预期推理）**：若驱动未加载或加载失败，提取函数可能先成功写出完整文件，随后加载失败时由调用方 `DeleteFile` 删除；因此即便最终加载失败，文件系统审计或 Sysmon Event ID 11 仍可能记录到一次短暂的写入/删除，仅凭加载事件缺失不足以判定没有落盘。

## 4. 加载与失败清理：`KDUProvLoadVulnerableDriver`

函数范围：`kduprov.cpp:203-233`。

| 位置 | 行为 | 注释 |
| --- | --- | --- |
| `:214-215` | `KDUProvExtractVulnerableDriver(Context)` | 提取失败则直接返回，不进入加载 |
| `:220` | `supLoadDriver(lpDriverName, lpFullFileName, FALSE)` | `UnloadPreviousInstance=FALSE`；若驱动对象已存在，`supLoadDriverEx` 的 `STATUS_OBJECT_NAME_EXISTS` 特判会把它当作成功（`sup.cpp:997-1000`），因此这条调用更适合“未预装时首次加载”的路径 |
| `:221-225` | 成功时打印 `[+] Vulnerable driver "%ws" loaded`，并置 `bLoaded=TRUE` | 成功标志来自 `NT_SUCCESS(ntStatus)`，无二级设备访问校验；设备打开在 `KDUProvOpenVulnerableDriverAndRunCallbacks` 进行 |
| `:226-230` | 失败时 `supShowHardError` 并 `DeleteFile(lpFullFileName)` | 清理落盘副本，但注册表服务键由 `supLoadDriverEx` 在失败路径删除；若失败发生在键创建后，键和文件都由两级清理覆盖 |
| `:232` | 返回 `bLoaded` | 仅表示 `NtLoadDriver` 调用成功，不保证后续设备句柄可用 |

**判读要点**：`NT_SUCCESS(NtLoadDriver)` 与“成功打开设备并拿到 IOCTL 句柄”是不同阶段。KDU 的启动函数随后仍要对设备对象做存在性检查并调用 `supOpenDriver`；安全产品若只在驱动加载时拦截，没有继续检查设备访问行为，检测层次可能停在更早且可被绕过的一环。

## 5. 已加载判断、打开设备与回调：`KDUProvIsAlreadyLoaded` / `KDUProvStartVulnerableDriver` / `KDUProvOpenVulnerableDriverAndRunCallbacks`

### 5.1 存在性检查（`kduprov.cpp:243-259`）

```c
// kduprov.cpp:250-258
switch (Context->Provider->LoadData->ProviderId) {
case KDU_PROVIDER_DELL_PCDOC:
    lpRootDirectory = (LPWSTR)L"\\GLOBAL??";
    break;
default:
    lpRootDirectory = (LPWSTR)L"\\Device";
    break;
}
return supIsObjectExists(lpRootDirectory, lpDeviceName);
```

该检查只探测设备对象命名空间下的对象是否存在，调用 `supIsObjectExists(root, deviceName)`。Dell PCDOC provider 查 `\GLOBAL??`，其余 provider 查 `\Device`。它不验证服务正在运行、驱动签名状态或驱动版本；因此只能作为“设备对象已存在”的线索。

### 5.2 启动逻辑（`kduprov.cpp:269-302`）

| 分支 | 行为 | 潜在检测/失败语义 |
| --- | --- | --- |
| 设备对象已存在 | 打印 `[!] Vulnerable driver is already loaded`，置 `bLoaded=TRUE` | 复用系统已有驱动；不会产生新的驱动加载事件或新的服务注册表写入。若该对象由另一安全产品/正常驱动创建，也可能被误判为可复用，随后以 `supOpenDriver` 结果为准 |
| 不存在 | 调用 `KDUProvLoadVulnerableDriver` | 产生文件落地、服务键、`NtLoadDriver` 等痕迹 |
| `bLoaded` 为真 | 调用 `KDUProvOpenVulnerableDriverAndRunCallbacks` | 若打开失败，`DeviceHandle` 保持 NULL，函数最终返回 FALSE |

函数最终以 `return (Context->DeviceHandle != NULL);` 判定启动成功（`:301`）。

### 5.3 打开与回调（`kduprov.cpp:312-358`）

1. **PreOpen 回调**（`:321-324`）：若 provider 定义 `PreOpenDriver`，在打开前以 `Context` 调用。此回调属于 provider 定制逻辑；本文不展开其具体动作。
2. **`supOpenDriver` 访问掩码**（`:326-328`）：

```c
// kduprov.cpp:326-328
NTSTATUS ntStatus = supOpenDriver(Context->Provider->LoadData->DeviceName,
    SYNCHRONIZE | WRITE_DAC | GENERIC_WRITE | GENERIC_READ,
    &deviceHandle);
```

这里请求 `WRITE_DAC` 是为了让通用 PostOpen 能够调整设备对象 DACL；`GENERIC_READ`/`GENERIC_WRITE` 用于后续 IOCTL。检查 `NT_SUCCESS` 后，`Context->DeviceHandle = deviceHandle`（`:344`），再运行可选 `PostOpenDriver`（`:349-353`）。这一段是“驱动加载成功后实际拿到设备访问权”的关键转折。

3. **句柄语义（预期推理）**：以该访问掩码调用 `supOpenDriver` 成功后，用户态进程具备对设备对象的安全描述符写权限；通用 PostOpen 随后会收窄句柄权限（见第 6 节）。因此“打开时请求 `WRITE_DAC`”与“最终保留句柄只有读写权限”是两个不同时间点，句柄审计需结合调用时刻与之后是否 `NtSetSecurityObject` 判断。

## 6. 设备 DACL 调整与权限收窄：`KDUProviderPostOpen`

函数范围：`kduprov.cpp:404-474`（从注释块起为 `404`，函数体判断从 `419` 起）。

```c
// kduprov.cpp:419-433（节选）
if (Context->Provider->LoadData->NoForcedSD == FALSE) {
    NTSTATUS ntStatus;
    ntStatus = supCreateSystemAdminAccessSD(&driverSD, &defaultAcl);
    if (NT_SUCCESS(ntStatus)) {
        ntStatus = NtSetSecurityObject(deviceHandle,
            DACL_SECURITY_INFORMATION,
            driverSD);
```

逐段注释：

- `NoForcedSD == TRUE` 的 provider 跳过 DACL 改写；其余 provider 先调用 `supCreateSystemAdminAccessSD` 构造仅系统/管理员可访问的描述符，再以 `DACL_SECURITY_INFORMATION` 设置到设备对象（`:419-433`）。该步骤的注释原文是 `At least make less mess.`（`:422`），说明上游把它视为一种治理性收尾，并不意味着设备从此安全。
- `NtSetSecurityObject` 失败时仅打印错误（`:435-442`）；即使该步骤失败，代码仍继续执行句柄权限收窄逻辑。
- 句柄收窄（`:456-473`）：`NtDuplicateObject` 以 `SYNCHRONIZE | GENERIC_WRITE | GENERIC_READ` 掩码创建新句柄，成功后关闭旧 `deviceHandle`，用新句柄替换 `Context->DeviceHandle`；失败则打印错误。旧句柄在打开时带有 `WRITE_DAC`，新句柄去掉该权限，完成“打开—调整 DACL—收窄句柄”的顺序。

**检测映射（预期推理）**：设备对象 DACL 修改通常不会进入常规用户态进程日志；Sysmon 的注册表/文件事件也不覆盖设备对象安全描述符。若安全产品要观察此类行为，需要内核设备对象审计、对象管理器回调或供应商遥测；单看文件/服务日志不足以发现 DACL 改写。

## 7. 卸载与清理：`KDUProvStopVulnerableDriver` 与 `supUnloadDriver`

`kduprov.cpp:368-394`：

1. `supUnloadDriver(lpDriverName, TRUE)`（`:376`）：第二个参数表示卸载成功后删除注册表服务键。
2. 卸载失败时打印错误（`:377-380`）；成功时打印 `Vulnerable driver "..." unloaded`，等待并删除落盘文件（`:388-389`），然后把 `ProviderState` 置为 `StateUnloaded`（`:391`）。
3. `sup.cpp:1045-1083` 的 `supUnloadDriver` 重建同一服务项（`:1058-1072`），调用 `NtUnloadDriver`（`:1075`）；`NtUnloadDriver` 成功后按 `fRemove` 删除键（`:1077-1079`）。这与加载路径共用 `supxCreateDriverEntry`，即使服务键曾被删除也会重新创建以完成卸载调用。

**可观测推论**：一次完整的“加载—使用—卸载”在系统日志/Sysmon 中可能留下两次服务键创建/删除、驱动加载/卸载和文件写入/删除的成对痕迹；若程序异常退出或跳过清理，这些痕迹会变成持续存在的服务项/驱动对象/文件。仅看“当前是否存在可疑服务”会漏掉已清理的路径。

## 8. `supLoadDriverEx` 与 `supxCreateDriverEntry` 的行级拆解

### 8.1 `supLoadDriverEx`（`sup.cpp:937-1008`）

| 行号 | 代码/动作 | 说明 |
| --- | --- | --- |
| `:951-954` | 参数空值检查 | `DriverName`/`DriverPath` 必须非空 |
| `:958-966` | `StringCchPrintf(szBuffer, ..., DRIVER_REGKEY, NT_REG_PREP, DriverName)` | 构造注册表服务键路径；`NT_REG_PREP` 前缀供随后 `RtlInitUnicodeString` 生成本地服务路径 |
| `:968-972` | `supxCreateDriverEntry(DriverPath, &szBuffer[keyOffset])` | 创建 `Services` 下子键并写入类型、启动类型、ImagePath；失败即返回 |
| `:974-982` | 初始化 `UNICODE_STRING driverServiceName`；可选 `Callback` | 若调用者提供回调且回调失败，会删除刚建的键后返回 |
| `:984` | `NtLoadDriver(&driverServiceName)` | 正式加载；内核侧会做路径、签名、策略与兼容性检查 |
| `:986-995` | `UnloadPreviousInstance` 分支 | 若返回 `STATUS_IMAGE_ALREADY_LOADED`/`STATUS_OBJECT_NAME_COLLISION`/`STATUS_OBJECT_NAME_EXISTS`，先 `NtUnloadDriver` 再 `NtLoadDriver` |
| `:997-1000` | 非卸载重载分支 | 仅把 `STATUS_OBJECT_NAME_EXISTS` 视作成功；其他错误保持原状 |
| `:1003-1005` | 最终失败时删除键 | 清理服务项；不删除调用方已落盘的驱动文件（由 `KDUProvLoadVulnerableDriver` 删除） |

函数注释（`sup.cpp:933-935`）明确写 `SE_LOAD_DRIVER_PRIVILEGE is required to be assigned and enabled.`；该特权在 `kduprov.cpp:1103-1107` 被启用。

### 8.2 `supxCreateDriverEntry`（`sup.cpp:825-924`）

| 行号 | 行为 | 说明 |
| --- | --- | --- |
| `:837-845` | `RtlDosPathNameToNtPathName_U(DriverPath, &driverImagePath, ...)` | 把用户态 DOS 路径转为 NT 路径；`DriverPath` 为 NULL 的卸载调用会跳过 |
| `:847-855` | `RegCreateKeyEx(HKEY_LOCAL_MACHINE, KeyName, ..., KEY_ALL_ACCESS, ...)` | 建服务键；失败映射为 `STATUS_ACCESS_DENIED` |
| `:865-873` | `ErrorControl = SERVICE_ERROR_NORMAL` | 设置服务错误控制 |
| `:875-883` | `Type = SERVICE_KERNEL_DRIVER` | 标记为内核驱动服务 |
| `:885-891` | `Start = SERVICE_DEMAND_START` | 按需启动；加载由后续 `NtLoadDriver` 触发 |
| `:896-903` | `ImagePath = driverImagePath.Buffer`（`REG_EXPAND_SZ`） | 驱动路径写入；卸载调用 `DriverPath=NULL` 时跳过，保留原值或只建空项 |
| `:907-915` | 关闭键，设置 status | 任一 `RegSetValueEx` 失败最终归为 `STATUS_ACCESS_DENIED` |

**检测对照**：`supxCreateDriverEntry` 的三处 `RegSetValueEx`（`ErrorControl`、`Type`、`Start`、`ImagePath`）会在服务键上留下明确键值模式。KDU 在失败路径和成功卸载后都会删除键，所以审计/EDR 需要关注“创建后删除”的短生命周期，而不是只对持久服务键做快照。

## 9. Microsoft blocklist 状态检测：`supDetectMsftBlockList`

函数范围：`sup.cpp:3457-3540`。

```c
// sup.cpp:3479-3481
isWin11 = (NtBuildNumber >= NT_WIN11_22H2);
if (Enabled)
    *Enabled = isWin11 ? TRUE : (HvciActive ? TRUE : FALSE);
```

逐段注释：

1. **默认值分支**（`:3479-3481`）：Windows 11 22H2 及以上，若调用者未提供覆盖值，默认按启用；旧 Windows 10 只有在 HVCI 活动时，缺少注册表值才按启用。
2. **注册表读取**（`:3486-3515`）：打开 `HKLM\System\CurrentControlSet\Control\CI\Config`，查询 `VulnerableDriverBlocklistEnable` DWORD；读取成功且类型为 DWORD 时用值覆盖默认值。读取不到值时返回 `ERROR_SUCCESS` 并保留默认（`:3517-3519`）。
3. **写零分支**（`:3521-3530`）：仅当 `Disable` 为真且值非 0 或不存在时，写 `VulnerableDriverBlocklistEnable=0`；`main.cpp:968` 调用时 `Disable=FALSE`，所以正常启动只查询。若某处以 `Disable=TRUE` 调用，则会修改 CI Config 注册表，属于高影响配置操作。
4. **检测意义**：该函数把“注册表缺失”“HVCI 是否活动”“Windows build”三者合并判定。若只查注册表 `VulnerableDriverBlocklistEnable=1` 而忽略缺失时的默认启用，会把 Windows 11 22H2+ 误判为未启用；反过来，旧 Windows 10 未启 HVCI 且缺值时应视为未启用。检测规则应对照版本与 HVCI 状态，而不是只看单一 DWORD。

## 10. IOCTL 与 provider 回调接口

`kduprov.h` 定义了 provider 回调表的关键原型与结构槽位：

| 行号 | 声明 | 作用 |
| --- | --- | --- |
| `kduprov.h:29-36` | `provReadKernelVM(HANDLE, ULONG_PTR, PVOID, ULONG)` 返回 BOOL | 虚拟内存读回调；provider 可选 |
| `kduprov.h:38-45` | `provWriteKernelVM(...)` | 虚拟内存写回调；provider 可选 |
| `kduprov.h:101-106` | `provPostOpenDriver(PVOID)` | 设备打开后回调；通用 PostOpen 可做 DACL/句柄处理 |
| `kduprov.h:108-113` | `provStartVulnerableDriver(PVOID)` | 自定义启动/加载入口；KDU 默认 provider 使用资源加载，Dell DBUtil 使用 PnP 包 |
| `kduprov.h:168/174/178/179` | 结构字段 `StartVulnerableDriver`、`PostOpenDriver`、`ReadKernelVM`、`WriteKernelVM` | 回调表把“如何加载”与“如何读写”解耦 |

两个与本文最相关的 provider 实现：

- **`idrv/rtcore.cpp`**：`RTCoreCallDriver`（`:35` 起）以 `NtDeviceIoControlFile` 发 IOCTL；调用点包括 `IOCTL_RTCORE_READMSR`（`:82-83`）、`IOCTL_RTCORE_READVM`（`:125-126`）、`IOCTL_RTCORE_WRITEVM`（`:166-167`）。虚拟内存读写路径把请求地址与值封装为 `RTCORE_REQUEST`，并以 WORD/ULONG 为读写粒度；`ULONG64` 需要两次分段访问。
- **`idrv/dell.cpp`**：`DbUtilStartVulnerableDriver`（`:38-88`）优先检查 `\Device` 下设备对象，未找到时配置 PnP 驱动包与 `INSTALLFLAG_FORCE | INSTALLFLAG_NONINTERACTIVE` 并调用 `supSetupManagePnpDriverPackage`；随后打开设备并运行回调。`DbUtilReadVirtualMemory`/`DbUtilWriteVirtualMemory`（`:121-214`）构造 `DBUTIL_READWRITE_REQUEST`，以 `Unused=0xDEADBEEF` 作为字段填充，发送 `IOCTL_DBUTIL_READVM`/`IOCTL_DBUTIL_WRITEVM`；物理内存与 PCDSRVC 注册分别走 `IOCTL_PCDCSRVC_READPHYSMEM`/`WRITEPHYSMEM`/`REGISTER`（`:244-340`）。

注：KDU 使用符号化 IOCTL 名（如 `IOCTL_DBUTIL_READVM`、`IOCTL_RTCORE_READVM`），实际数值定义在 KDU 的 provider/全局头文件中；本文未展开这些头文件，引用时需与第 3.3 节 EDRSandblast 的数值区分。

## 11. 小结与检测对照

| 阶段 | 关键源码位置 | 留下的典型线索（预期推理） |
| --- | --- | --- |
| 入口权限 | `main.cpp:911-916`；`kduprov.cpp:1097-1107` | 管理员上下文、`SeDebugPrivilege`/`SeLoadDriverPrivilege` 启用（进程令牌审计/EDR 遥测） |
| 选择 provider | `kduprov.cpp:989-1095` | 命令行参数、provider 资源拷贝/内部数据库（行为遥测） |
| 驱动落盘 | `kduprov.cpp:149-193`、`:1152-1180` | 当前目录 `*.sys` 写入/删除（Sysmon 11、文件审计） |
| 服务键创建 | `sup.cpp:825-924` | `Services\<name>` 下 `Type=1`、`Start=3`、`ImagePath=<NT 路径>` 的创建（Sysmon 13、注册表审计、7045/4697） |
| 加载/卸载 | `sup.cpp:937-1008`、`:1045-1083` | Sysmon Event ID 6 驱动加载；卸载/服务键删除 |
| 打开与 DACL | `kduprov.cpp:312-358`、`:404-474` | 设备对象打开、请求 `WRITE_DAC`、`NtSetSecurityObject`、句柄收窄（内核对象审计/供应商遥测；常规日志覆盖有限） |
| IOCTL 调用 | `idrv/rtcore.cpp`、`idrv/dell.cpp` | 设备句柄上的 `DeviceIoControl`/`NtDeviceIoControlFile`；普通 Sysmon 与安全日志缺少 IOCTL 参数级遥测 |
| blocklist 状态 | `sup.cpp:3457-3540` | 读取 `CI\Config\VulnerableDriverBlocklistEnable`（注册表访问审计/EDR）；写 0 才是配置变更 |

以上“典型线索”是依据 Windows 日志机制与 KDU 代码路径的**预期推理**，不是本机实测；隔离验证设计见 [检测映射.md](../检测映射.md)。

## 出处、版本、许可

- 上游：hfiref0x/KDU，`https://github.com/hfiref0x/KDU`，固定提交 `0827d72e2dd0dad314d6a95f520320ec283178e4`。
- 许可：MIT；`上游原文/KDU/LICENSE.txt` 为原许可全文，本库未修改 KDU 源码。
- 取得日期：2026-12-20；归档文件校验值见 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。
- 适用条件：KDU README 自述支持 x64 Windows 7–11、需要管理员；不同版本/不同 provider 的行为可能变化。本文所有内容为静态源码注释，未编译运行。
