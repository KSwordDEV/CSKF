# VMDE：CPU、固件、PCI 与 Sandboxie 指纹注释

对应上游：hfiref0x/VMDE，提交 `57b1f5851e3a149039e976b8b1f856d3c714e218`，MIT。核心文件是 [上游原文/VMDE/src/vmde/detect.c](../上游原文/VMDE/src/vmde/detect.c)；入口 [main.c](../上游原文/VMDE/src/vmde/main.c)，辅助对象操作在 [sup.c](../上游原文/VMDE/src/vmde/sup.c)/[sup.h](../上游原文/VMDE/src/vmde/sup.h)。未复制含占位符常量的 `detect.h`，因此部分设备/VID 常量名只按源码注释和取值描述。

## 1. 全局字符串与机器码（[:20-98](../上游原文/VMDE/src/vmde/detect.c#L20-L98)）

- 固件厂商串（[:20-25](../上游原文/VMDE/src/vmde/detect.c#L20-L25)）：`VirtualBox`、`Oracle`、`innotek`、`VMware`、`S3 Corp.`（注释对应 Virtual PC）、`Parallels(R)`。
- SMBIOS 串（[:27-31](../上游原文/VMDE/src/vmde/detect.c#L27-L31)）：`VMware, Inc.`、`VS2005R2`（注明 Microsoft Virtual Server 2005 R2）、`Parallels Software International`、通用的 `Virtual`。
- `.poi` 段声明为 `read,execute`（[:35](../上游原文/VMDE/src/vmde/detect.c#L35)），两个 32/34 字节机器码数组由函数指针调用。**安全/镜像事实**：可执行且可读，属于数据转指令；读源码即可识别字节，不应在宿主机执行。

### 1.1 `query_vpc`（[:39-62](../上游原文/VMDE/src/vmde/detect.c#L39-L62)）

逐条注释与实际字节对应：`53` push ebx；`31 DB` xor ebx,ebx；`31 C0` xor eax,eax；`B0 01` mov al,1；`0F 3F 0D 00` 四字节，源码注释先写 `#ud` 再写 magic opcode；`31 C0` 再清 eax；`85 DB` test ebx,ebx；`0F 94 C0` setz al；`5B` pop ebx；`C3` ret。**返回值**：若指令后 `EBX==0`，`AL=1`；否则 0。这是 Virtual PC 的指令级探测序列，返回值供 `IsVPCGuest` 解释。注释中的 `#ud` 与引用块“magic opcode”是作者的标注，非本文对指令编码的最新验证。

### 1.2 `query_vmware`（[:64-95](../上游原文/VMDE/src/vmde/detect.c#L64-L95)）

`53` push ebx；`B8 68 58 4D 56` mov eax,'VMXh'；`31 DB` xor ebx,ebx；`F7 D3` not ebx（-1）；`31 C9` xor ecx,ecx；`B1 0A` mov cl,0xA；`31 D2` xor edx,edx；`B2 58` mov dl,0x58；`B6 56` mov dh,0x56（DX=0x5658）；`ED` in eax,dx；`31 C0` xor eax,eax；`81 FB 68 58 4D 56` cmp ebx,'VMXh'；`0F 94 C0` setz al；`5B` pop；`C3` ret。**输入常数**：EAX=0x564D5868、EBX=-1、ECX=0xA、DX=0x5658；**返回**：`EBX` 被 hypervisor 改回魔数则 AL=1。`53/B8` 注释写 `rbx/ebx` 与 `mov eax, 0564D5868`，实际 EAX 目标确定；这些字节没有 REX 前缀。

`IsVMWareGuest` / `IsVPCGuest`（[:108-137](../上游原文/VMDE/src/vmde/detect.c#L108-L137)）把调用放进 `__try`，`__except(EXCEPTION_EXECUTE_HANDLER)` 捕获特权/非法指令异常并返回 FALSE。**前提**：SEH 过滤正常、异常可被分发展开；若进程被调试、异常被拦截或运行在 x64 不兼容模式，行为可能不同。

## 2. PCI VID 提取（[:146-195](../上游原文/VMDE/src/vmde/detect.c#L146-L195)）

- `vIsInList(DWORD VendorID)`（[:146-162](../上游原文/VMDE/src/vmde/detect.c#L146-L162)）：从 `VendorsListHead` 开始以实现链表遍历，用 `CONTAINING_RECORD(entry, VENDOR_ENTRY, ListEntry)` 还原节点；命中返回节点指针，结束返回 FALSE（以 0 当空指针用）。
- `vExtractID(VENDOR_ENTRY *entry)`（[:172-195](../上游原文/VMDE/src/vmde/detect.c#L172-L195)）：`VendorFullName` 为空则返回；用 `_strcpy_w` 从偏移 4 拷到缓冲区，置 `[4]=0`，`hextou64_w` 解析成 `VendorID`；再从偏移 13 拷 4 字符解析成 `DeviceID`。**依赖格式**：注释示例 `VEN_XXXX&DEV_XXXX&SUBSYS_...`；字符串长度不足或前缀变化会越界读取或解析错误；输入来自枚举的注册表 PCI 键名，源码未做长度校验。

`EnumPCIDevsReg`（[:795-869](../上游原文/VMDE/src/vmde/detect.c#L795-L869)）从 `\REGISTRY\MACHINE\SYSTEM\CurrentControlSet\Enum\PCI` 用 `NtOpenKey`/`NtEnumerateKey` 取 `KeyBasicInformation`，为每个键调用 `vExtractID` 建链表。**前提**：权限足够枚举；PCI 设备注册表键存在；链表初始化先于调用（见 main）。**故障现象**：分配/打开失败时应检查路径返回值；读取键名长度假设由辅助代码保证。

## 3. 虚拟 PC、VMware、Parallels、VirtualBox 的分平台检查

### 3.1 Virtual PC（[:207-259](../上游原文/VMDE/src/vmde/detect.c#L207-L259)）

`CheckForVirtualPC`：

1. `supMutexExist(MUTEX_VPCXPMODE)` → `DETECT_MUTEX_NAME`（XP Mode 的 mutex）。
2. `IsVPCGuest()` → `DETECT_INSTRUCTION_BACKDOOR`。
3. `supIsObjectExists(DEVICELINK, DEVICE_VIRTUALPC)` → `DETECT_DEVICE_OBJECT_NAME`。
4. `supIsObjectExists(DRIVERLINK, DRIVER_VIRTUALPC)` → `DETECT_DRIVER_OBJECT_NAME`。
5. `supGetFirmwareTable(FIRM,0xC0000)` 成功则 `supScanDump` 查 `S3 Corp.`，释放后命中记 `DETECT_SIGNATURE_SCAN_FIRM`。
6. `RSMB` 扫描 `VS2005R2` → `DETECT_SIGNATURE_SCAN_RSMB`。
7. `vIsInList(VID_S3MS)` → `DETECT_PCI_HWID`（S3 显卡厂商 ID 作 Virtual PC 迹象）。

**注释**：固件表分配失败时直接跳过，不视作“未命中”；对象打开失败也是同样效果。`*VirtualPC = Type` 是位或合并，任何一项即可非零。

### 3.2 VMware（[:269-312](../上游原文/VMDE/src/vmde/detect.c#L269-L312)）

`CheckForVMWareVM`：设备 `DEVICE_VMWARE`（源码常量名；[pafish](../上游原文/pafish/pafish/vmware.c) 具体检查 `\Device` 下的 `\\.\HGFS`、`\\.\vmci` 一类对象，本文件对象名由常量传入）→ 设备位；`IsVMWareGuest` → 指令后门位；`FIRM` 查 `VMware`；`RSMB` 先查 `VMware`，未中再查 `VMware, Inc.`；`vIsInList(VID_VMWARE)` → PCI 位。

**静态观察**：RSMB 扫描是顺序二次扫描；如果 `VMware` 已命中就不再查长串，减少读取。第一项 `VMware` 是长串前缀，命中即置位。`IsVMWareGuest` 每次直接发 IN，可能引发异常；`__except` 只包围该调用，其他对象/固件读取不在异常保护里。

### 3.3 Parallels（[:322-362](../上游原文/VMDE/src/vmde/detect.c#L322-L362)）

依次检查 `DEVICE_PARALLELS1/2/3` 三个设备对象（任一命中同一位）；`FIRM` 查 `Parallels(R)`；`RSMB` 查 `Parallels Software International`；PCI 列表查 `VID_PRLS`。无指令后门项。**源码命名**：三个设备对象常量表明作者知道多种 Parallels 设备名，但 `detect.h` 未复制，具体字符串不在此列出。

### 3.4 VirtualBox（[:462-522](../上游原文/VMDE/src/vmde/detect.c#L462-L522)）

设备检查 `DEVICE_VIRTUALBOX1`、`DEVICE_VIRTUALBOX2`；驱动检查 `DRIVER_VIRTUALBOX1`、`DRIVER_VIRTUALBOX2`；`FIRM` 依次查 `VirtualBox`、`Oracle`、`innotek`（前一个未中查下一个）；`RSMB` 同样三项；`vIsInList(VID_ORACLE)` → `DETECT_PCI_HWID`。**前提**：Guest Additions 设备/驱动已安装会更容易命中；仅用基础镜像未装 additions 时可只靠固件串/VID。捕获的 `IsVM` 每次循环前/中的值传给 `supScanDump`，**注意**：代码在 `FIRM` 块里未显式把 `IsVM` 重置为 FALSE 再第二次扫描（除非 `supScanDump` 在未命中时写回 FALSE）；读该实现时要确认 `supScanDump` 的赋值语义，不能只看 if 结构判断“逐项重新判定”。

## 4. Hypervisor 与类型（[:372-452](../上游原文/VMDE/src/vmde/detect.c#L372-L452)）

- `IsHypervisor`：`__cpuid(CPUInfo,1)` 后取 `(CPUInfo[2]>>31)&1`（ECX bit31）置 `DETECT_HYPERVISOR_BIT`；再查设备 `\Device\VmGenerationCounter` 置 `DETECT_DEVICE_OBJECT_NAME`。返回 `Type != DETECT_BASE_NOTHING`。源码注释“be aware this detection can be bogus”：物理机上的 VBS、虚拟化安全功能或部分设备名即可让它为真，不能单独作为沙箱证据。
- `GetHypervisorType`：`__cpuid(0x40000000)`，从寄存器拼出 12 字节厂商，逐个字符串比较（大小写不敏感），映射见 [:408-452](../上游原文/VMDE/src/vmde/detect.c#L408-L452)。源码中的 Parallels 串以空格开头（` lrpepyh vr`），与 pafish/al-khaser 的 `prl hyperv  ` 不同；这只是本提交实现里的字面量，不推广为通用常量。

## 5. Sandboxie：对象、虚拟注册表、句柄与内存标记

### 5.1 `IsSandboxiePresent`（[:532-571](../上游原文/VMDE/src/vmde/detect.c#L532-L571)）

按对象类型检查：设备 `\Device\SandboxieDriverApi`（设备/符号链接）、目录 `\Sandbox`（`NtOpenDirectoryObject`，`DIRECTORY_QUERY`）、两个 mutex、RPC 端口 `SbieSvcPort`、驱动对象 `SbieDrv`。**返回**：只要任一辅助检查成功就 TRUE。`supIsObjectExists` 的打开具体参数由 `sup.c` 决定；权限不足会漏报。**误报**：如果有同名对象或驱动残留（未卸载干净、旧版本驱动），即使没有活跃沙箱也可能命中。

### 5.2 `IsSandboxieVirtualRegistryPresent`（[:581-606](../上游原文/VMDE/src/vmde/detect.c#L581-L606)）

`NtOpenKey(&hKey, MAXIMUM_ALLOWED, &\REGISTRY\USER 对象属性)` 后 `supQueryObjectName` 取内核对象名；若与原名 `REGISTRY_KEY_USER`（源码用 `REGSTR_KEY_USER`）不同返回 TRUE。**语义**：Sandboxie 的文件/注册表虚拟化可能让进程看到带沙箱前缀的路径，因此“对象名与请求名不一致”是重定向证据。**前提**：`supQueryObjectName` 成功；若 Open/Query 失败，按代码路径返回 FALSE（无法判断）。关闭句柄等资源处理见上下文。

### 5.3 `AmISandboxed`（[:616-719](../上游原文/VMDE/src/vmde/detect.c#L616-L719)）

两个探测：

1. **句柄表**：打开 `\Device\Null` 得到 `hDummy`，查其对象类型索引；遍历当前进程句柄表，对同类型句柄用 `supQueryObjectName` 查对象名，包含 `Sandboxie` 记 `DETECT_HANDLE_TABLE`。
2. **内存标签**：从 `lpMinimumApplicationAddress` 到 `lpMaximumApplicationAddress` 用 `NtQueryVirtualMemory`/保护属性查看区域；对可执行区域逐 DWORD 比较 `'kuzt'` 与 `'xobs'`（小端写入读出，对应 ASCII `tuzk`/`sbxo` 的字节布局），命中记 `DETECT_MEMORY_TAG`。具体实现未复制 `detect.h` 的情况下按本文件循环可读；扫描成本高、可能触碰访问保护和边界。

末尾：

- `IsSB = IsSandboxieVirtualRegistryPresent();`
- `if (IsSB) Type |= DETECT_VIRTUAL_REGISTRY;`

**来源缺陷**：前两项已用 `IsSB |= ...` 累计，这里普通赋值用最后一项覆盖了返回值。最终 `return IsSB` 只反映虚拟注册表；`*IsAppSandboxed = Type` 仍保留设备/句柄/内存标志位。**阅读结论**：调用者若只看返回值会漏掉句柄与内存标签；报告生成应使用 `Type` 位掩码。

## 6. 未知 VM、调试输出与主流程

- `IsUnknownVM`（[:729-748](../上游原文/VMDE/src/vmde/detect.c#L729-L748)）：取 `RSMB` 固件表，扫描 `Virtual` 子串。**误报**：真实厂商字符串含 `Virtual`、固件描述中的通用词；**漏报**：虚拟机厂商隐藏字符串或固件表读取失败。
- `DumpFirmwareTable`（[:758-785](../上游原文/VMDE/src/vmde/detect.c#L758-L785)）：把 `FIRM`/`RSMB` 写为 `firm.dat`/`rsmb.dat`，用于调试。**静态归档不运行**；在只读目录或权限不足时会失败，并对磁盘写入留下痕迹。
- [main.c:155-227](../上游原文/VMDE/src/vmde/main.c#L155-L227)：`DetectVMS` 先 `IsSandboxiePresent`，若 Found 才调用 `AmISandboxed` 输出类型；再 `IsHypervisor`，为真时用 `GetHypervisorType` 输出 Microsoft Hv/VMWare Hv/Parallels Hv/VirtualBox Hv/Unknown Hv；随后 Parallels、VMware、VirtualBox，Virtual PC 仅在 x86 构建调用（源码注释 x64 不支持）。main 后半初始化链表、枚举 PCI 设备、调用检测，`#ifdef _DEBUG` 才写固件转储（[:237 起](../上游原文/VMDE/src/vmde/main.c#L237)）。**预期推理**：if Found 的短路意味着若 Sandboxie 对象未打开成功，就不会运行更深的句柄/内存探测，权限或版本差异会改变上报。

## 7. 汇总表

| 机制 | 探针 | 位标志 | 失败/盲区 |
| --- | --- | --- | --- |
| 虚拟机厂商 | FIRM/RSMB 字符串、PCI VID | SIGNATURE_SCAN_FIRM/RSMB、PCI_HWID | 字符串/VID 伪装、权限、表读取失败 |
| 指令后门 | VMware IN、VPC 指令 | INSTRUCTION_BACKDOOR | 异常处理、hypervisor 屏蔽、x64 |
| hypervisor | leaf1 bit31、leaf 0x40000000 | HYPERVISOR_BIT | VBS/虚拟桌面误报、未知厂商 |
| Sandboxie 存在 | 设备、目录、mutex、RPC、driver | DEVICE/DRIVER_OBJECT_NAME 等 | 未安装/权限、残留误报 |
| Sandboxie 虚拟化 | 注册表对象名、句柄对象、内存标签 | VIRTUAL_REGISTRY、HANDLE_TABLE、MEMORY_TAG | 返回值覆盖缺陷、扫描成本、权限 |

## 出处与许可

来源 hfiref0x/VMDE，MIT，提交 `57b1f5851e3a149039e976b8b1f856d3c714e218`，取得日期 2026-12-20。原文与校验见 [上游原文/README.md](../上游原文/README.md)、[上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。本文为自行注释，未编译执行。
