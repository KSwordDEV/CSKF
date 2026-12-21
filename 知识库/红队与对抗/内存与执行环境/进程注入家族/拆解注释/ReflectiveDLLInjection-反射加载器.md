# ReflectiveDLLInjection：反射加载器的逐段拆解

- 上游位置：`ReflectiveDLLInjection/`，<https://github.com/stephenfewer/ReflectiveDLLInjection> 提交 `178ba2a6a9feee0a9d9757dcaa65168ced588c12`，许可 BSD 风格（`ReflectiveDLLInjection/LICENSE.txt`，2011 Stephen Fewer / Harmony Security），取得日期 2026-12-21。
- 对应原文：[上游原文/ReflectiveDLLInjection/dll/src/ReflectiveLoader.c](../上游原文/ReflectiveDLLInjection/dll/src/ReflectiveLoader.c)（496 行）；辅助：[ReflectiveLoader.h](../上游原文/ReflectiveDLLInjection/dll/src/ReflectiveLoader.h)、[ReflectiveDll.c](../上游原文/ReflectiveDLLInjection/dll/src/ReflectiveDll.c)、[inject/src/LoadLibraryR.c](../上游原文/ReflectiveDLLInjection/inject/src/LoadLibraryR.c)。
- 代码围栏为上游节选，行号指原文行号。本库未编译、未运行。

## 1. 它在做什么

`ReflectiveLoader` 是放入 DLL 的一个导出函数（在 DllMain 之外，由 `ReflectiveDll.c` 定义导出表），被调用时**在自身进程内**找到“自己”在内存里的 DLL 映像（通过读调用者返回地址向前扫描），解析 PEB 哈希找出 kernel32/ntdll 的几个 API 地址，然后 `VirtualAlloc` 一块 `SizeOfImage` 的 RWX 内存、按节拷贝、修导入、修重定位、刷新指令缓存、调用入口点。它不经过 `LoadLibrary`，所以 DLL 不需要在磁盘上有文件路径，PEB 的模块链表里也不会有它的记录。

它由 `inject/src/LoadLibraryR.c` 的 `LoadRemoteLibraryR` 使用：先用 `GetReflectiveLoaderOffset` 从 RAW 文件字节里算出 `ReflectiveLoader` 导出的 RVA（`:53`），再用 `VirtualAllocEx`+`WriteProcessMemory` 写入目标进程，最后 `CreateRemoteThread` 到该 RVA（`:222`）。

## 2. 入口：`caller()` 与签名

```c
// 原文：上游原文/ReflectiveDLLInjection/dll/src/ReflectiveLoader.c:38
__declspec(noinline) ULONG_PTR caller( VOID ) { return (ULONG_PTR)_ReturnAddress(); }
// 【注】noinline 保证能看到真实的返回地址（即调用 ReflectiveLoader 的 CreateRemoteThread 栈帧返回点）
```

```c
// 原文：上游原文/ReflectiveDLLInjection/dll/src/ReflectiveLoader.c:48-52
#ifdef REFLECTIVEDLLINJECTION_VIA_LOADREMOTELIBRARYR
DLLEXPORT ULONG_PTR WINAPI ReflectiveLoader( LPVOID lpParameter )
#else
DLLEXPORT ULONG_PTR WINAPI ReflectiveLoader( VOID )
#endif
// 【注】默认无参；DLL 作为“自己的加载器”时由宿主调用，带一个参数。
```

## 3. STEP 0：找到自己的 MZ 头（`:85-105`）

```c
// 原文：上游原文/ReflectiveDLLInjection/dll/src/ReflectiveLoader.c:85-105（节选）
uiLibraryAddress = caller();                                  // 【注】当前线程的返回地址，落在 DLL 映像内
while( TRUE ) {
    if( *(USHORT*)uiLibraryAddress == IMAGE_DOS_SIGNATURE )   // 【注】向上按字节对齐找 "MZ"
    {
        pDOSHeader = (PIMAGE_DOS_HEADER)uiLibraryAddress;
        if( pDOSHeader->e_lfanew >= sizeof( IMAGE_DOS_HEADER ) && pDOSHeader->e_lfanew < 1024 )
        {
            pNtHeaders = (PIMAGE_NT_HEADERS)((ULONG_PTR)pDOSHeader + pDOSHeader->e_lfanew);
            if( pNtHeaders->Signature == IMAGE_NT_SIGNATURE )
                break;                                        // 【注】"PE\0\0" 匹配才认为找到了映像基址
        }
    }
    uiLibraryAddress--;                                       // 【注】逐字节后退
}
```

这一步的脆弱点：如果 `caller()` 不在 DLL 映像内（例如反射加载器被复制到一段不是 DLL 的内存里执行），或向上遇到别的 `MZ`/`PE` 恰好在 1024 内，或 `uiLibraryAddress` 下穿到未映射页，会触发访问冲突崩溃。没有长度上界（比如最多退 64MB），也没有用 `VirtualQuery` 校验页可读。加载器被调用方必须保证返回地址落在映像内。

## 4. STEP 1：解析 PEB 找 API（`:110-259`）

```c
// 原文：上游原文/ReflectiveDLLInjection/dll/src/ReflectiveLoader.c:110-147（节选）
#ifdef WIN_X64
    pLdr = (PLDR_DATA_TABLE_ENTRY)((PBYTE)__readgsqword( 0x60 ))->Ldr;   // 【注】x64 PEB.Ldr 偏移 0x18，gs:[0x60] 是 PEB
#else
    pLdr = (PLDR_DATA_TABLE_ENTRY)((PBYTE)__readfsdword( 0x30 ))->Ldr;   // 【注】x86 PEB 在 fs:[0x30]
#endif
    pModule = (PBYTE)pLdr->InMemoryOrderModuleList.Flink->Flink;      // 【注】跳过自身，从链表第二个模块开始
    while( pModule ) {
        pDllName = (PNON_ACL_STRING)pModule->BaseDllName.Buffer;
        // 【注】把宽字符模块名转大写并逐字符 ROR 计算哈希（与 sRDI 的 ROTR 不同：这里是按位右旋）
        if( uiNameHash == KERNEL32DLL_HASH ) {
            pBaseDll = pModule->DllBase; ...
            for( uiCounter = 0; uiCounter < 3; uiCounter++ ) {  // 【注】遍历 kernel32 导出表，找三个函数
                // LOADLIBRARYA_HASH / GETPROCADDRESS_HASH / VIRTUALALLOC_HASH
            }
        }
        else if( uiNameHash == NTDLLDLL_HASH ) {
            // 【注】ntdll 导出表找 NTFLUSHINSTRUCTIONCACHE_HASH
        }
        if( pLoadLibraryA && pGetProcAddress && pVirtualAlloc && pNtFlushInstructionCache )
            break;
        pModule = (PBYTE)pModule->InMemoryOrderLinks.Flink;
    }
```

用哈希而不是字符串来匹配 `kernel32.dll`/`ntdll.dll` 和导出名，避免把 API 名以明文留在内存里；但导出名遍历本身是逐项拿 `AddressOfNames` 去算，字符串表里仍然有真实的导出名（这是目标 DLL 自己的导出表，不是本 DLL 的常量）。`InMemoryOrderModuleList` 里排第一的是可执行映像、第二是 `ntdll`，所以 `pModule` 多跳一次 `Flink` 以跳过第一个。

## 5. STEP 2/3：分配与拷贝（`:267-304`）

```c
// 原文：上游原文/ReflectiveDLLInjection/dll/src/ReflectiveLoader.c:271
uiBaseAddress = (ULONG_PTR)pVirtualAlloc( NULL, pNtHeaders->OptionalHeader.SizeOfImage,
                                           MEM_RESERVE|MEM_COMMIT, PAGE_EXECUTE_READWRITE );
// 【注】不尝试首选基址：永远任意地址，因此重定位必然走；整体 RWX，之后也不降权限
```

```c
// 原文：上游原文/ReflectiveDLLInjection/dll/src/ReflectiveLoader.c:274-304（节选）
uiHeaderSize = pNtHeaders->OptionalHeader.SizeOfHeaders;
for( i = 0; i < uiHeaderSize; i++ ) ((PBYTE)uiBaseAddress)[i] = ((PBYTE)uiLibraryAddress)[i]; // 【注】整头拷贝
ptr = (PBYTE)uiBaseAddress + pNtHeaders->OptionalHeader.SizeOfHeaders;
pSection = IMAGE_FIRST_SECTION( pNtHeaders );
for( i = 0; i < pNtHeaders->FileHeader.NumberOfSections; i++, pSection++ ) {
    copySize = pSection->SizeOfRawData;
    if( copySize ) {
        dst = (PBYTE)uiBaseAddress + pSection->VirtualAddress;
        src = (PBYTE)uiLibraryAddress + pSection->PointerToRawData;   // 【注】源是内存映像，按 RVA→文件偏移假设一致
        for( j = 0; j < copySize; j++ ) dst[j] = src[j];
    }
}
```

注意源地址用的是 `pSection->PointerToRawData` 而不是 `VirtualAddress`：反射加载器要求输入的 DLL 映像在内存中保持“磁盘布局”（即 RAW 文件被整体读入内存，LoadLibraryR.c 正是这么写进去的），节数据按文件偏移取。

## 6. STEP 4：导入（`:306-357`）

```c
// 原文：上游原文/ReflectiveDLLInjection/dll/src/ReflectiveLoader.c:309-357（节选）
pImportDesc = (PIMAGE_IMPORT_DESCRIPTOR)(uiBaseAddress + pNtHeaders->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT].VirtualAddress);
while( pImportDesc->Name ) {
    szName = (LPSTR)(uiBaseAddress + pImportDesc->Name);
    hLibrary = pLoadLibraryA( szName );                            // 【注】依赖 DLL 仍走正常的 LoadLibrary
    if( hLibrary ) {
        pThunk = (PIMAGE_THUNK_DATA)(uiBaseAddress + pImportDesc->FirstThunk);
        // 【注】按 OriginalFirstThunk 遍历：序数或名字，用 pGetProcAddress 取地址写入 FirstThunk(IAT)
    }
    pImportDesc++;
}
```

与 sRDI 不同，这里直接用 `pLoadLibraryA`/`pGetProcAddress`（不做导入顺序混淆，也不调用 `LdrLoadDll`），并且每解析到一个依赖就把 IAT 写好。

## 7. STEP 5：重定位（`:369-450`）

```c
// 原文：上游原文/ReflectiveDLLInjection/dll/src/ReflectiveLoader.c:369-450（节选）
if( pNtHeaders->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_BASERELOC].Size ) {
    pReloc = (PIMAGE_BASE_RELOCATION)(uiBaseAddress + ...VirtualAddress);
    while( pReloc->VirtualAddress ) {
        // 遍历块内 WORD 表项：
        //   IMAGE_REL_BASED_DIR64  (x64)  : *(ULONGLONG*) += uiBaseAddress - ImageBase
        //   IMAGE_REL_BASED_HIGHLOW(x86/64): *(DWORD*)     += diff
        //   IMAGE_REL_BASED_ARM_MOV32T    : ARM 经典 MOVW/MOVT 对
        //   IMAGE_REL_BASED_HIGH / LOW    : 加高/低 16 位
        pReloc = (PIMAGE_BASE_RELOCATION)((ULONG_PTR)pReloc + pReloc->SizeOfBlock);
    }
}
```

`ARM_MOV32T` 分支（`:407`）说明该仓库很老（支持 Windows CE/ARMv7 Thumb）。x64 分支用 `IMAGE_REL_BASED_DIR64` 是常规做法。

## 8. STEP 6：调用入口与收尾（`:455-470`）

```c
// 原文：上游原文/ReflectiveDLLInjection/dll/src/ReflectiveLoader.c:455-470（节选）
ulValue = (ULONG_PTR)(uiBaseAddress + pNtHeaders->OptionalHeader.AddressOfEntryPoint);
pNtFlushInstructionCache( (HANDLE)-1, NULL, 0 );      // 【注】改完内存后刷指令缓存
((DLLMAIN)ulValue)( (HINSTANCE)uiBaseAddress, DLL_PROCESS_ATTACH, lpParameter );  // 【注】调用 DllMain
if( lpParameter && ((DLLMAIN)ulValue)( ... DLL_QUERY_HMODULE ... ) ) ...   // 【注】如带参数，可回填 HMODULE
return uiValueA;                                       // 【注】返回新映像基址（部分版本）
```

默认的 `DllMain`（`:475-493`）在 `DLL_PROCESS_ATTACH` 时把 `hAppInstance` 存起来，在 `DLL_QUERY_HMODULE` 时把 `hAppInstance`（或 `lpReserved`）回填给调用者，用来让反射加载的 DLL 拿到自己的模块句柄（因为 PEB 中没有它，`GetModuleHandle(NULL)` 得不到它）。

## 9. 与 sRDI 的差异对照

| 项目 | `ReflectiveLoader.c` | `ShellcodeRDI.c` |
| --- | --- | --- |
| API 解析 | `kernel32` `LoadLibraryA/GetProcAddress/VirtualAlloc` + `ntdll!NtFlushInstructionCache` | `ntdll!LdrLoadDll/LdrGetProcedureAddress` 解析出更多 API（`VirtualProtect`、`GetNativeSystemInfo`、`Sleep`、`RtlAddFunctionTable`、`LoadLibraryA`） |
| 内存保护 | 全程 `PAGE_EXECUTE_READWRITE` | 先 `PAGE_READWRITE`，逐节 `VirtualProtect` 恢复 |
| 镜像校验 | 无（只有 STEP0 的 MZ/PE 搜索） | 校验 `Machine`、`SectionAlignment`、`SizeOfImage` 一致性 |
| TLS 回调 / 异常表 | 无 | 有（STEP 8 / STEP 9） |
| 导出哈希分发 | 无（固定返回 `DllMain`） | 有（`dwFunctionHash` 按导出名哈希分发） |
| 多态/清理 | 无 | `SRDI_CLEARHEADER`、`SRDI_CLEARMEMORY`、`SRDI_OBFUSCATEIMPORTS` |

一句话：`ReflectiveLoader` 是“最小可用反射加载”，sRDI 是它的工程化裁剪版。

## 10. 检测与易错点

- **强特征**：`VirtualAlloc(SizeOfImage, PAGE_EXECUTE_READWRITE)`、随后大量内存写入、`FlushInstructionCache`、`LoadLibraryA` 在非正常时机被调用（由反射加载器调用，调用栈回溯落在私有内存里）、`DLL_PROCESS_ATTACH` 由用户态代码而非 `Ldrp` 调用。ETW-TI 的 `NtProtectVirtualMemory`/`VirtualAlloc` 与“映像加载”事件中该 DLL 不会出现在模块列表里。
- **易错点**：`caller()` 依赖真实返回地址，若 `ReflectiveLoader` 被内联或作为回调（非直接 call）调用，`_ReturnAddress` 可能不在映像内；`ReflectiveLoader` 必须用 `DLLEXPORT` 导出以便 `GetReflectiveLoaderOffset` 扫描原始字节找到它；输入必须是完整 RAW 文件布局（`LoadLibraryR.c` 读文件后整体写过去）；目标进程与 DLL 必须同位宽。
