# EDRSandblast 内存原语与 PPL 保护字段注释

## 归档对象与许可说明

- 上游：wavestone-cdt/EDRSandblast，固定提交 `0710fad92dbcdf373ed30c536b99012fcd46dbcc`。
- 许可：上游仓库根目录无独立 `LICENSE` 文件；README.md 末尾 `## Licence`（`:807-809`）声明 `CC BY 4.0 licence - https://creativecommons.org/licenses/by/4.0/`。归档保留了 README、`LICENSE-NOTE.txt` 与选定源文件；本库未修改源码，注释为本库另写。
- 以下路径相对 `知识库/红队与对抗/终端检测机制深挖/终端篡改与驱动滥用/上游原文/`，行号按固定提交原文计。
- 本机未编译 EDRSandblast，未运行任何驱动或内存原语；下文“检测线索”均为依据接口语义的推理。

## 1. 漏洞驱动后端选择：`KernelMemoryPrimitives.h`

`EDRSandblast/EDRSandblast/Includes/KernelMemoryPrimitives.h:5-31` 在编译期选择后端：

| 宏/分支 | 驱动文件 | 宏映射 | 写入粒度注释 |
| --- | --- | --- | --- |
| `RTCore`（`#define VULN_DRIVER GDRV` 默认选 GDRV） | `RTCore64.sys` | `CloseDriverHandle_RTCore`、`ReadMemoryPrimitive_RTCore`、`WriteMemoryPrimitive_RTCore` | `WriteMemoryPrimitiveIsAtomic 0`，注释：RTCore 单次最多写一个 DWORD（`:13-18`） |
| `DBUtil` | `DBUtil_2_3.sys` | `..._DBUtil` 三个宏 | `WriteMemoryPrimitiveIsAtomic 1`，注释：DBUtil 可写任意长度（`:19-24`） |
| `GDRV` | `gdrv.sys` | `..._GDRV` 三个宏 | `WriteMemoryPrimitiveIsAtomic 1`（`:25-31`） |

此处容易误读的点：`#define VULN_DRIVER GDRV` 是文件内默认值（`:9`），而运行/编译时可切换宏分支；README `:602` 附近说明实际使用的驱动在编译前决定。驱动文件路径由 `DEFAULT_DRIVER_FILE` 控制，不随后端函数自动下载——需要使用者事先准备对应文件。

头文件还声明了 `ReadMemoryBYTE/WORD/DWORD/DWORD64`、`ReadKernelMemoryBYTE/...`、`ReadMemory/WriteMemory` 以及 `CloseDriverHandle` 等包装（`:33-59`），说明上层功能只依赖按字节/字/双字/四字访问的统一抽象，而不直接感知 IOCTL 码。

## 2. RTCore64 读写原语：`Drivers/DriverRTCore.c`

### 2.1 请求结构与 IOCTL 常量（`:11-35`）

| 项 | 原文行 | 值/注释 |
| --- | --- | --- |
| `RTCORE64_MEMORY_READ` | `:11` 起 | 48 字节；字段含 `Pad0[8]`、`Address`、`Pad1`、`Offset`、`ReadSize`、`Value`、`Pad3[16]`（具体字段名见原文） |
| `RTCORE64_MEMORY_WRITE` | `:21` 起 | 48 字节；布局对称，写长度字段为 `WriteSize` |
| `RTCORE64_MEMORY_READ_CODE` | `:31` | `0x80002048` |
| `RTCORE64_MEMORY_WRITE_CODE` | `:32` | `0x8000204c` |
| 编译期断言 | `:34-35` | `sizeof` 必须为 48 字节；结构布局变化时编译失败 |

这些 `Pad` 字段与固定大小断言说明请求布局对驱动版本是契约的一部分；请求结构多一字节、少一字节都会改变驱动解析出的地址/长度（预期推理）。

### 2.2 打开设备（`:38-48` 附近）

`GetDriverHandle_RTCore` 首次调用时构造服务设备路径 `TEXT("\\\\.\\RTCore64")`（原文 `service` 变量），以 `GENERIC_READ | GENERIC_WRITE`、共享模式 0、`OPEN_EXISTING` 调用 `CreateFile`（`:41`）。打开失败打印 `Unable to obtain a handle to the vulnerable driver, exiting...` 并 `exit(EXIT_FAILURE)`；成功后缓存句柄，`CloseDriverHandle_RTCore` 关闭并重置缓存（`:50-53` 附近）。

判读：这是对设备对象 `\Device\RTCore64`（符号链接形式 `\\.\RTCore64`）的常规 Win32 文件打开语义，访问控制由设备对象 DACL 与驱动决定；`OPEN_EXISTING` 表示设备对象已经存在，因此这里的失败通常发生在驱动未加载、设备名变化或权限被拒时。

### 2.3 读路径（`:57-93` 附近）

1. **循环与栈上请求**（`:60-62`）：函数以 `while (Size)` 按剩余长度分块；每次在栈上声明并清零 `struct RTCORE64_MEMORY_READ ReadCommand`。读结构没有独立的 `Buffer` 字段，数据通过 `Value` 字段返回。
2. **选择粒度并填请求**（`:63-73`）：填入 `Address`；剩余 `Size >= 4` 时 `ReadSize=4`，`>=2` 时 `ReadSize=2`，否则 `ReadSize=1`；`Offset` 置 0。
3. **地址检查（`:77-84`）**：每一轮发送前检查 `Address`：小于 `0x0000800000000000` 时打印 `Userland address used: ...` 并 `exit(1)`；小于 `0xFFFF800000000000` 时打印 `Non canonical address used: ... Aborting to avoid a BSOD...` 并 `exit(1)`。这两层检查体现作者对 x64 内核地址空间的预期：低地址区和不符合规范形式的地址直接终止，避免把无效地址交给驱动导致蓝屏。
4. **发送 IOCTL 并取回结果**（`:86-107`）：以 `RTCORE64_MEMORY_READ_CODE`、输入输出均为 `&ReadCommand`、长度均为 `sizeof(ReadCommand)` 调用 `DeviceIoControl`；随后 `Address += ReadCommand.ReadSize`，按本轮 `ReadSize` 从 `ReadCommand.Value` 取 DWORD/WORD/BYTE 写入调用者 `Buffer`，递减 `Size` 并推进 `Buffer`。代码未检查 `DeviceIoControl` 的返回值和 `BytesReturned`，也未根据驱动返回的错误分支退出（除非地址检查触发）。

### 2.4 写路径（`:103-147` 附近）

与读路径对称（`:110-155`）：函数以 `while (Size)` 循环，在栈上清零 `RTCORE64_MEMORY_WRITE WriteCommand`；按剩余长度选择 `WriteSize` 为 4/2/1，并从调用者 `Buffer` 取对应宽度的 DWORD/WORD/BYTE 写入 `WriteCommand.Value`（`:117-128`），`Offset` 置 0（`:129`）；执行同样的两层地址检查（`:133-140`）；再以 `RTCORE64_MEMORY_WRITE_CODE`、`sizeof(WriteCommand)` 发 `DeviceIoControl`（`:142-149`）；最后推进 `Address`、递减 `Size`、推进 `Buffer`（`:151-153`）。源码注释 `:110-112` 写明该驱动允许每次写 1、2 或 4 字节；代码同样未检查 `DeviceIoControl` 返回值或 `BytesReturned`。

**粒度注意事项**：写请求结构只有一个 `Value` 字段承载数据（`:21-29`），大块写入由上述 4/2/1 字节循环完成，因此单次写入不是原子操作。`KernelMemoryPrimitives.h:18` 的 `WriteMemoryPrimitiveIsAtomic 0` 与这一实现一致。

## 3. DBUtil 读写原语：`Drivers/DriverDBUtil.c`

### 3.1 样本标识与摘要类型

文件顶部注释 `:8-10` 给出目标文件名 `DBUtil_2_3.sys` 与 SHA-256 `0296e2ce999e67c76352613a718e11516fe1b0efc3ffdb8918fc999dd76a73a5`。对照 LOLDrivers 的 `dbutil_2_3.sys` 记录：

- 原始文件 SHA-256 位于 `yaml/a4eabc75-edf6-4b74-9a24-6a26187adabf.yaml:69`，同为 `0296e2ce...`；
- Authentihash SHA-256 位于同一 YAML `:25-27`，为 `fe4270a61dbed978c28b2915fcc2826d011148dcb7533fa8bd072ddce5944cef`。

两者相同名称里“hash”一词，但语义不同：原始文件哈希匹配磁盘字节，Authenticode 哈希匹配 PE 的 Authenticode 摘要；用错集合会漏报或误报（见 [LOLDrivers 注释](LOLDrivers-指标安全边界与样本记录对照.md)）。

### 3.2 结构与 IOCTL 常量（`:12-32`）

```c
// DriverDBUtil.c:12-18（读请求结构，节选）
struct DBUTIL23_MEMORY_READ {
    DWORD64 field0;
    DWORD64 Address;
    DWORD Offset;
    DWORD field14;
    BYTE Buffer[1];
};
```

- 写请求 `DBUTIL23_MEMORY_WRITE` 布局对称（`:20-26`）；
- 读 IOCTL 常量 `0x9B0C1EC4`、写常量 `0x9B0C1EC8`（`:28-29`）；
- `Buffer` 偏移在 `:31-32` 的 `static_assert` 中固定为 `0x18`，因此发送的输入/输出缓冲区长度是 `0x18 + Size`，与结构体头部精确对齐。

### 3.3 读路径（`:57-86`）

1. `calloc(1, Size + sizeof(struct DBUTIL23_MEMORY_READ))` 分配请求（`:58`）；
2. 设置 `Address = Address`、`Offset = 0`（`:63-64`）；
3. 地址检查与 RTCore 版本同阈值：`< 0x0000800000000000` 视为用户态退出；`< 0xFFFF800000000000` 视为非规范退出（`:68-75`）；
4. `DeviceIoControl(GetDriverHandle_DBUtil(), DBUTIL23_MEMORY_READ_CODE, ReadCommand, offsetof(..., Buffer) + (DWORD)Size, ReadCommand, offsetof(..., Buffer) + (DWORD)Size, &BytesReturned, NULL)`（`:77-84`）；
5. `memcpy(Buffer, ReadCommand->Buffer, Size)` 把响应拷回（`:85`）。

### 3.4 写路径（`:89-118`）

先 `calloc` 请求，填 `Address`、`Offset=0`，把调用者数据拷入 `WriteCommand->Buffer`（`:109`），执行同样地址检查（`:100-107`），再发 `DeviceIoControl(..., DBUTIL23_MEMORY_WRITE_CODE, ...)`（`:110-117`）。与 RTCore 不同，这个结构允许在一次请求里携带 `Size` 字节的 `Buffer`，因此上层可以按任意大小写入，正对应 `KernelMemoryPrimitives.h:24` 的 `WriteMemoryPrimitiveIsAtomic 1`。

### 3.5 设备路径与打开（`:34-48`、`:50-53`）

- `GetDriverHandle_DBUtil` 打开 `TEXT("\\\\.\\DBUtil_2_3")`，访问模式 `GENERIC_READ | GENERIC_WRITE`、共享 0、`OPEN_EXISTING`（`:37-38`）；失败则打印 `Unable to obtain a handle to the vulnerable driver, exiting...` 后退出（`:40-43`）。
- `CloseDriverHandle_DBUtil` 关闭并重置全局句柄。

**与 KDU 的差异**：KDU 的 Dell provider 走 PnP 包安装分支（`dbutildrv2.inf`/`.cat`，`ROOT\DBUtilDrv2`）并使用其自身的 `IOCTL_DBUTIL_READVM` 等符号常量与 `DBUTIL_READWRITE_REQUEST`；EDRSandblast 的 `DriverDBUtil.c` 则直接定义 `DBUTIL23_*` 结构、以 `0x9B0C1EC4`/`0x9B0C1EC8` 直接打开 `\\.\DBUtil_2_3`。二者同属 Dell DBUtil 驱动家族线索，但样本/版本/请求布局彼此不等同。

## 4. PPL 保护级别写入：`LSASSProtectionBypass/RunAsPPL.c`

### 4.1 通过自身句柄表定位 EPROCESS（`:15-85`）

函数 `GetSelfEPROCESSAddress(BOOL verbose)` 的步骤：

| 行号 | 动作 | 注释 |
| --- | --- | --- |
| `:17` | `GetCurrentProcessId()` | 取得当前 PID 用于后续匹配 |
| `:20` | `OpenProcess(SYNCHRONIZE, FALSE, currentProcessID)` | 只请求 `SYNCHRONIZE` 权限打开的自身句柄；该句柄值随后作为句柄表查找键 |
| `:27-36` | 读取 `ntdll` 并解析 `NtQuerySystemInformation` | 动态获取原生系统调用入口 |
| `:43-64` | 分配 `SystemHandleInformation` 缓冲区，`STATUS_INFO_LENGTH_MISMATCH` 时倍增重试 | 句柄表大小随系统状态变化，固定大小一次查询可能不足 |
| `:68-81` | 遍历 `Handles[]`：先过滤 `UniqueProcessId == currentProcessID`（`:72-74`），再匹配 `HandleValue == (USHORT)((ULONG_PTR)selfProcessHandle)`（`:76-80`），取出 `handleInfo.Object` | 这是该函数把公开的句柄信息中“对象指针”字段当作本进程 `EPROCESS` 地址的来源；本专题未独立验证该假设在不同 Windows build 上的成立条件 |
| `:82-84` | 释放句柄表缓冲并关闭自身句柄，返回找到的地址（未找到为 0） | 返回值 0 时上层报错返回 -1 |

### 4.2 构造并写入保护字节（`:87-104`）

```c
// RunAsPPL.c:95-101（节选）
// Sets the current process EPROCESS's ProtectionLevel as Light WinTcb (PS_PROTECTED_WINTCB_LIGHT, currently 0x61).
DWORD64 processSignatureLevelAddress = processEPROCESSAddress + g_ntoskrnlOffsets.st.eprocess_protection;
UCHAR flagPPLWinTcb = ((UCHAR)((PsProtectedSignerWinTcb) << 4)) | ((UCHAR)(PsProtectedTypeProtectedLight));
WriteMemoryWORD(processSignatureLevelAddress, flagPPLWinTcb);
```

逐点注释：

- **偏移来源**（`:96`）：`g_ntoskrnlOffsets.st.eprocess_protection` 来自项目按 ntoskrnl 版本生成的偏移表；换言之，该写入依赖目标 build 的 `_EPROCESS` 布局匹配。偏移不匹配时，写位置会落到错误字段。
- **标志构造**（`:99`）：源码注释明确给出值 `0x61`；按位看，高 4 位为 Signer、低 4 位为 Type。`PsProtectedTypeProtectedLight` 对应低 4 位的 Light 类型。
- **写入宽度**（`:101`）：函数名是 `WriteMemoryWORD`，写入宽度为 16 位；变量本身是 `UCHAR`，在实际调用中会被提升/零扩展成 WORD。因此该操作覆盖保护字节及其相邻字节的低位，精确的字段边界需结合目标 build 的 `_EPROCESS` 偏移核对（预期推理）。
- **返回值**（`:103`）：写入完成后返回 0；函数没有回读校验保护字段，也没有检查 `WriteMemoryWORD` 的返回值（原函数声明为 void），因此“写调用完成”不等于“保护状态已生效”。
- **README 声明**（`:494-522`）：该项目的说明称 `WinTcb-Light` 级别足以打开以 RunAsPPL 保护的 LSASS（Lsa-Light）。这是上游来源报告，本专题未实测。

### 4.3 相关驱动服务操作：`Utils/DriverOps.c`

| 行号 | 代码 | 注释 |
| --- | --- | --- |
| `:29`、`:129` | `allocAndGenerateRandomString(SERVICE_NAME_LENGTH)` | 驱动服务名随机生成，降低对固定服务名的依赖 |
| `:49`、`:149` | `ServiceInstall(svcName, svcName, driverPath, SERVICE_KERNEL_DRIVER, SERVICE_AUTO_START, TRUE)` | 参数依次表达服务名、显示名、驱动路径、内核驱动类型、自动启动、立即启动；`TRUE` 表示安装后尝试启动。ERR 0x5 时打印 Access Denied 提示（`:51-53`、`:151-153`） |
| `:61`、`:162` | `ServiceUninstall(svcName, 0)` | 卸载服务；`InstallEvilDriver` 的提示文本说明“用完应手动 `sc stop`/`sc delete`”，说明该类“evi 驱动服务”路径不会自动清理 |
| `:70-117` | `IsDriverServiceRunning` | 通过 `OpenSCManager(SC_MANAGER_ENUMERATE_SERVICE | SC_MANAGER_CONNECT)` 枚举 `SERVICE_DRIVER`、`SERVICE_STATE_ALL` 的驱动服务；跳过自己的随机服务名（`:85`），用 `QueryServiceConfig` 取 `lpBinaryPathName`，以 `PathFindFileName` 比较文件名（`:93`）；匹配则返回 TRUE 并可通过出参返回服务名。函数名虽含 Running，代码实际比较的是服务配置，不读取 `ServiceStatusProcess` 的当前运行状态（预期推理） |

**检测线索（预期推理）**：`ServiceInstall` 使用 `SERVICE_AUTO_START` 且安装即启动，可能产生服务创建/启动事件；而查找既有驱动服务的 `EnumServicesStatusEx`、`OpenService(... SERVICE_QUERY_CONFIG)`、`QueryServiceConfig` 属于服务枚举/查询，不一定留下明确的“安全”告警，需要服务对象访问审计或 EDR 行为遥测才能覆盖。

## 5. 常见失败节点与本机未验证项

| 节点 | 代码依据 | 典型失败表现 | 证据类型 |
| --- | --- | --- | --- |
| 打开 RTCore64 设备 | `DriverRTCore.c:41` | `INVALID_HANDLE_VALUE`，打印 Unable to obtain... 并退出 | 源码事实 |
| 打开 DBUtil 设备 | `DriverDBUtil.c:37-43` | 同上 | 源码事实 |
| 地址检查 | `DriverRTCore.c:77-84`、`DriverDBUtil.c:68-75` | 用户态/非规范地址直接退出，避免蓝屏 | 源码事实 + 预期推理 |
| 句柄表查询 | `RunAsPPL.c:50-64` | 分配不足时循环倍增；仍失败时返回 0；上层返回 -1 | 源码事实 |
| EPROCESS 偏移 | `RunAsPPL.c:96` | 保护字段位置错误可能导致写入无效或破坏相邻字段 | 预期推理 |
| 驱动服务安装 | `DriverOps.c:49-53` | 返回 0x5 时提示 Access Denied（管理员上下文/权限/策略） | 源码事实（提示文本） |
| 服务/驱动加载策略拦截 | 上游未覆盖 | WDAC/App Control blocklist、HVCI、系统 build 不支持等可能导致 `ServiceInstall` 或驱动启动失败；具体错误码依系统而异 | 预期推理 |

本机未编译 EDRSandblast，未生成/加载任何驱动，未修改任何 `_EPROCESS` 字段，未运行偏移表生成器。

## 出处、版本、许可

- 上游：wavestone-cdt/EDRSandblast，`https://github.com/wavestone-cdt/EDRSandblast`，固定提交 `0710fad92dbcdf373ed30c536b99012fcd46dbcc`。
- 许可：README `:807-809` 声明 CC BY 4.0；仓库无独立 LICENSE 文件，归档保留 README 与 `LICENSE-NOTE.txt`。CC BY 4.0 要求署名，本项目作者为 Thomas DIOT (Qazeer) 与 Maxime MEIGNAN (themaks)（README `:797-800`）。
- 取得日期：2026-12-20；校验值见 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。
- 适用条件：README 与源码面向 Windows x64；不同 build 的 `_EPROCESS` 偏移与驱动版本需另行核对；本文为静态源码注释，未编译运行。
