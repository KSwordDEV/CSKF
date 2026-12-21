# sRDI：反射加载的 Shellcode 化——拆解注释

- 上游位置：`sRDI/`，即 <https://github.com/monoxgas/sRDI> 提交 `9fdd5c44383039519accd1e6bac4acd5a046a92c`，组合许可（`sRDI/LICENSE`，含 PIC_BindShell/Matthew Graeber 声明等），取得日期 2026-12-21。
- 对应原文：[上游原文/sRDI/ShellcodeRDI/ShellcodeRDI.c](../上游原文/sRDI/ShellcodeRDI/ShellcodeRDI.c)（604 行）、[上游原文/sRDI/Python/ShellcodeRDI.py](../上游原文/sRDI/Python/ShellcodeRDI.py)（224 行）、[上游原文/sRDI/ShellcodeRDI/GetProcAddressWithHash.h](../上游原文/sRDI/ShellcodeRDI/GetProcAddressWithHash.h)。
- 代码围栏内为上游节选，行号指原文行号；行尾 `// 【注】` 为本库补写，其余字符未改动。未编译或运行该仓库。

## 1. 目标与整体结构

sRDI（Shellcode Reflective DLL Injection）把“反射加载”（第 4 节）做成**可从任意进程、任意可执行内存调用的 shellcode**：Python 脚本把 DLL 字节与一段 x64/x86 引导器拼成 shellcode；注入后引导器按 x64 调用约定把 DLL 地址、函数名哈希、用户数据、flags 传给内嵌的 `LoadDLL` 函数。`LoadDLL` 不依赖 `LoadLibrary`/`GetProcAddress`，而是自解析 PEB 取 `ntdll` 的 `LdrLoadDll`/`LdrGetProcedureAddress`，再完成完整的 PE 手动映射、重定位、导入、TLS 回调、异常表注册、入口点调用与导出函数分发。

与 `ReflectiveDLLInjection/dll/src/ReflectiveLoader.c` 相比，sRDI 增加的东西：`SRDI_CLEARHEADER`、`SRDI_CLEARMEMORY`、`SRDI_OBFUSCATEIMPORTS`、`SRDI_PASS_SHELLCODE_BASE` 四个选项；延迟导入；节权限按 PE 特征恢复；TLS 回调；x64 异常表（`RtlAddFunctionTable`）；导出名哈希分发；以及对镜像大小和节对齐的一致性校验。

## 2. 标志位与 API 哈希（`ShellcodeRDI.c:11-44`）

```c
// 原文：上游原文/sRDI/ShellcodeRDI/ShellcodeRDI.c:11-14
#define SRDI_CLEARHEADER 0x1        // 【注】不拷贝完整 DOS 头：只保留 e_lfanew 之后的头，并把 e_lfanew 指回原处
#define SRDI_CLEARMEMORY 0x2        // 【注】加载完成后释放调用方传入的 shellcode 自身内存（VirtualFree，失败回退 LocalFree）
#define SRDI_OBFUSCATEIMPORTS 0x4   // 【注】打乱导入描述符顺序，每个 DLL 加载后按 flags 高 16 位休眠
#define SRDI_PASS_SHELLCODE_BASE 0x8 // 【注】导出函数第一参数改为 shellcode 基址，而非用户数据
```

```c
// 原文：上游原文/sRDI/ShellcodeRDI/ShellcodeRDI.c:23-44（节选）
#define KERNEL32DLL_HASH 0x6A4ABC5B   // 【注】"KERNEL32.DLL" 按 ROTR13+大写归一后的哈希
#define NTDLLDLL_HASH 0x3CFA685D      // 【注】"NTDLL.DLL" 的哈希
// LOADLIBRARYA_HASH / GETPROCADDRESS_HASH / VIRTUALALLOC_HASH / VIRTUALPROTECT_HASH /
// LDRLOADDLL_HASH / LDRGETPROCADDRESS_HASH 等函数名哈希在 L26-41 定义
#define HASH_KEY 13                   // 【注】ROTR 移位量；与 ShellcodeRDI.py:24-29 的 HashFunctionName 一致
```

哈希算法是“每字符：`h = ROTR32(h, 13); h += c`”，模块名先转大写再以 UTF-16LE 参与（`GetProcAddressWithHash.h:63-91` 对模块名、`:106-115` 对函数名）。它的价值是不把字符串常量留在 shellcode 里，代价是算力与可读性；注意 `GetProcAddressWithHash.h:52/54` 用 `gs:[0x60]` / `fs:[0x30]` 读 PEB，偏好 `InLoadOrderModuleList`（`:58`）。

## 3. 入口函数签名与 API 解析（`ShellcodeRDI.c:118-255`）

```c
// 原文：上游原文/sRDI/ShellcodeRDI/ShellcodeRDI.c:118
ULONG_PTR LoadDLL(PBYTE pbModule, DWORD dwFunctionHash, LPVOID lpUserData, DWORD dwUserdataLen, PVOID pvShellcodeBase, DWORD dwFlags)
// 【注】参数依次：DLL 在内存中的基址、目标导出函数名哈希（0 表示不调用）、用户数据指针与长度、shellcode 基址、flags
```

```c
// 原文：上游原文/sRDI/ShellcodeRDI/ShellcodeRDI.c:217-255（节选）
pLdrLoadDll = (LDRLOADDLL)GetProcAddressWithHash(LDRLOADDLL_HASH);            // 【注】从 ntdll 解析 LdrLoadDll
pLdrGetProcAddress = (LDRGETPROCADDRESS)GetProcAddressWithHash(LDRGETPROCADDRESS_HASH); // 【注】以及 LdrGetProcedureAddress
uString.Buffer = sKernel32;                                                  // 【注】L188 的 L"kernel32.dll" 宽字符数组
uString.MaximumLength = sizeof(sKernel32); uString.Length = sizeof(sKernel32);
pLdrLoadDll(NULL, 0, &uString, &library);                                    // 【注】用 ntdll 原生加载 kernel32，绕开已挂钩的 LoadLibrary
FILL_STRING_WITH_BUF(aString, sVirtualAlloc);
pLdrGetProcAddress(library, &aString, 0, (PVOID*)&pVirtualAlloc);            // 【注】相同方式解析 VirtualAlloc / VirtualProtect /
// ... FlushInstructionCache / GetNativeSystemInfo / Sleep / RtlAddFunctionTable / LoadLibraryA
if (!pVirtualAlloc || !pVirtualProtect || !pSleep ||
    !pFlushInstructionCache || !pGetNativeSystemInfo) {
    return 0;                                                                // 【注】关键函数缺失即失败；RtlAddFunctionTable/LoadLibraryA 可缺省
}
```

这里用 `ntdll!LdrLoadDll` 与 `ntdll!LdrGetProcedureAddress` 而不是 `LoadLibraryA`/`GetProcAddress`，是因为后者可能被 EDR 用户态钩子挂钩；`Ldr*` 同样可能被挂钩，但误报面与调用栈不同。字符串以 `BYTE[]` 数组定义（`:188-199`），注释说明短于 15 字符的 `CHAR` 字符串会被编译器内联/优化成常量。

## 4. 镜像校验（`ShellcodeRDI.c:261-296`）

```c
// 原文：上游原文/sRDI/ShellcodeRDI/ShellcodeRDI.c:261-296（节选）
ntHeaders = RVA(PIMAGE_NT_HEADERS, pbModule, ((PIMAGE_DOS_HEADER)pbModule)->e_lfanew);
if (ntHeaders->Signature != IMAGE_NT_SIGNATURE) return 0;                   // 【注】PE 签名不对
if (ntHeaders->FileHeader.Machine != HOST_MACHINE) return 0;                // 【注】只支持与加载器同位数的 DLL
if (ntHeaders->OptionalHeader.SectionAlignment & 1) return 0;               // 【注】节对齐必须是偶数页对齐
// 逐节计算 lastSectionEnd：SizeOfRawData 为 0 时按 SectionAlignment 占位
pGetNativeSystemInfo(&sysInfo);
alignedImageSize = (DWORD)AlignValueUp(ntHeaders->OptionalHeader.SizeOfImage, sysInfo.dwPageSize);
if (alignedImageSize != AlignValueUp(lastSectionEnd, sysInfo.dwPageSize)) return 0; // 【注】SizeOfImage 必须与节的页对齐末端一致
```

与 `ReflectiveLoader.c` 相比，这里多了两道一致性检查（`:271` 的 `SectionAlignment & 1` 和 `:293-296` 的大小一致）。它们源自 `MemoryModule` 的做法，目的是确保按节逐段 `VirtualProtect` 时不会漏掉或越界。后果是某些加壳/手工改过的 DLL（`SizeOfImage` 与节布局不一致）会直接返回 0，而不是崩溃。

## 5. 分配、拷贝（`ShellcodeRDI.c:298-341`）

```c
// 原文：上游原文/sRDI/ShellcodeRDI/ShellcodeRDI.c:300-327（节选）
baseAddress = (ULONG_PTR)pVirtualAlloc((LPVOID)(ntHeaders->OptionalHeader.ImageBase),
                                        alignedImageSize, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE); // 【注】先尝试首选基址，减少重定位
if (baseAddress == 0) {
    baseAddress = (ULONG_PTR)pVirtualAlloc(NULL, alignedImageSize,
                                           MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);            // 【注】失败则任意地址，后面靠重定位
}
if (dwFlags & SRDI_CLEARHEADER) {
    ((PIMAGE_DOS_HEADER)baseAddress)->e_lfanew = ((PIMAGE_DOS_HEADER)pbModule)->e_lfanew;   // 【注】清头：保留 e_lfanew 字段
    for (i = ((PIMAGE_DOS_HEADER)pbModule)->e_lfanew; i < ntHeaders->OptionalHeader.SizeOfHeaders; i++)
        ((PBYTE)baseAddress)[i] = ((PBYTE)pbModule)[i];                                    // 【注】只拷贝 NT 头起的内容
} else {
    for (i = 0; i < ntHeaders->OptionalHeader.SizeOfHeaders; i++)
        ((PBYTE)baseAddress)[i] = ((PBYTE)pbModule)[i];                                    // 【注】默认拷贝完整头
}
```

开头就用 `PAGE_READWRITE`，之后 STEP 7 再按节设置 `PAGE_EXECUTE_READ` 等权限——比 ReflectiveLoader 的“整体 RWX”更隐蔽，也避免长时间持有 RWX。`SRDI_CLEARHEADER` 的产物不是完整 `MZ` 头，内存扫描时需自己判断 `e_lfanew` 指向的位置；但 `e_lfanew` 字段本身被写回，`RVA` 宏仍可用。

```c
// 原文：上游原文/sRDI/ShellcodeRDI/ShellcodeRDI.c:337-341
for (i = 0; i < ntHeaders->FileHeader.NumberOfSections; i++, sectionHeader++) {
    for (c = 0; c < sectionHeader->SizeOfRawData; c++)
        ((PBYTE)(baseAddress + sectionHeader->VirtualAddress))[c] =
            ((PBYTE)(pbModule + sectionHeader->PointerToRawData))[c];   // 【注】逐字节拷节；未初始化的尾部保持清零（VirtualAlloc 已清零）
}
```

## 6. 重定位（`ShellcodeRDI.c:347-372`）

```c
// 原文：上游原文/sRDI/ShellcodeRDI/ShellcodeRDI.c:347-372（节选）
baseOffset = baseAddress - ntHeaders->OptionalHeader.ImageBase;      // 【注】实际落点与首选基址的差
dataDir = &ntHeaders->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_BASERELOC];
if (baseOffset && dataDir->Size) {                                   // 【注】在首选基址处则跳过
    relocation = RVA(PIMAGE_BASE_RELOCATION, baseAddress, dataDir->VirtualAddress);
    while (relocation->VirtualAddress) {
        relocList = (PIMAGE_RELOC)(relocation + 1);
        while ((PBYTE)relocList != (PBYTE)relocation + relocation->SizeOfBlock) {
            if (relocList->type == IMAGE_REL_BASED_DIR64)
                *(PULONG_PTR)((PBYTE)baseAddress + relocation->VirtualAddress + relocList->offset) += baseOffset;
            // 【注】HIGHLOW 只加 DWORD(baseOffset)；HIGH/LOW 分别加高 16 位/低 16 位
            relocList++;
        }
        relocation = (PIMAGE_BASE_RELOCATION)relocList;
    }
}
```

注意 `relocation` 只处理 `IMAGE_REL_BASED_*`，未处理 `IMAGE_REL_BASED_ABSOLUTE`（类型 0，padding）：它走不进任何 `if`，等价于跳过，正确。

## 7. 导入与混淆（`ShellcodeRDI.c:378-430`）

```c
// 原文：上游原文/sRDI/ShellcodeRDI/ShellcodeRDI.c:391-424（节选）
if (dwFlags & SRDI_OBFUSCATEIMPORTS && importCount > 1) {
    sleep = (dwFlags & 0xFFFF0000); sleep = sleep >> 16;          // 【注】高 16 位是每 DLL 的休眠秒数
    for (i = 0; i < importCount - 1; i++) {
        randSeed = (214013 * randSeed + 2531011);                 // 【注】MSVC LCG，种子为 pbModule 地址
        rand = (randSeed >> 16) & 0x7FFF;
        selection = i + rand / (32767 / (importCount - i) + 1);
        tempDesc = importDesc[selection];                         // 【注】Fisher-Yates 风格原地交换：打乱导入顺序
        importDesc[selection] = importDesc[i]; importDesc[i] = tempDesc;
    }
}
// ...
library = pLoadLibraryA((LPSTR)(baseAddress + importDesc->Name));
firstThunk = RVA(PIMAGE_THUNK_DATA, baseAddress, importDesc->FirstThunk);
origFirstThunk = RVA(PIMAGE_THUNK_DATA, baseAddress, importDesc->OriginalFirstThunk);
for (; origFirstThunk->u1.Function; firstThunk++, origFirstThunk++) {
    if (IMAGE_SNAP_BY_ORDINAL(origFirstThunk->u1.Ordinal))
        pLdrGetProcAddress(library, NULL, (WORD)origFirstThunk->u1.Ordinal, (PVOID *)&(firstThunk->u1.Function)); // 【注】按序号
    else {
        importByName = RVA(PIMAGE_IMPORT_BY_NAME, baseAddress, origFirstThunk->u1.AddressOfData);
        FILL_STRING(aString, importByName->Name);
        pLdrGetProcAddress(library, &aString, 0, (PVOID*)&(firstThunk->u1.Function));                          // 【注】按名字
    }
}
// 每个 DLL 后：if (sleep && ... ) pSleep(sleep * 1000);
```

`SRDI_OBFUSCATEIMPORTS` 的目的是让内存扫描/ETL 里“依次 `LoadLibrary` 每个 DLL”的序列变成随机顺序并夹带 `Sleep`。缺点是顺序仍然包含全部 DLL、`Sleep` 本身也可观测。

## 8. 延迟导入、节权限、TLS、异常表（`ShellcodeRDI.c:436-539`）

```c
// 原文：上游原文/sRDI/ShellcodeRDI/ShellcodeRDI.c:436-459（节选：延迟导入）
dataDir = &ntHeaders->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT];
for (; delayDesc->DllNameRVA; delayDesc++) {
    library = pLoadLibraryA((LPSTR)(baseAddress + delayDesc->DllNameRVA));
    // 【注】按 ImportNameTableRVA 解析、写入 ImportAddressTableRVA；与常规导入相同，但描述符字段名不同
}
```

```c
// 原文：上游原文/sRDI/ShellcodeRDI/ShellcodeRDI.c:468-509（节选：节权限）
executable = (sectionHeader->Characteristics & IMAGE_SCN_MEM_EXECUTE) != 0;  // 【注】三个布尔位 → 8 种 PAGE_*
readable = (sectionHeader->Characteristics & IMAGE_SCN_MEM_READ) != 0;
writeable = (sectionHeader->Characteristics & IMAGE_SCN_MEM_WRITE) != 0;
// [其他组合映射略：!e!r!w→NOACCESS，e&&r&&!w→PAGE_EXECUTE_READ 等]
if (sectionHeader->Characteristics & IMAGE_SCN_MEM_NOT_CACHED) protect |= PAGE_NOCACHE;  // 【注】保留不可缓存标志
pVirtualProtect((LPVOID)(baseAddress + sectionHeader->VirtualAddress),
                sectionHeader->SizeOfRawData, protect, &protect);
pFlushInstructionCache((HANDLE)-1, NULL, 0);                                 // 【注】改完保护后刷指令缓存
```

```c
// 原文：上游原文/sRDI/ShellcodeRDI/ShellcodeRDI.c:515-539（节选：TLS 与异常表）
if (dataDir->Size) {
    tlsDir = RVA(PIMAGE_TLS_DIRECTORY, baseAddress, dataDir->VirtualAddress);
    callback = (PIMAGE_TLS_CALLBACK *)(tlsDir->AddressOfCallBacks);
    for (; *callback; callback++)
        (*callback)((LPVOID)baseAddress, DLL_PROCESS_ATTACH, NULL);          // 【注】手工执行 TLS 回调，模拟加载器行为
}
#ifdef _WIN64
if (pRtlAddFunctionTable && dataDir->Size) {
    rfEntry = RVA(PIMAGE_RUNTIME_FUNCTION_ENTRY, baseAddress, dataDir->VirtualAddress);
    pRtlAddFunctionTable(rfEntry, (dataDir->Size / sizeof(IMAGE_RUNTIME_FUNCTION_ENTRY)) - 1, baseAddress);
}                                                                            // 【注】注册 .pdata 异常表，否则 SEH/throw 会崩
#endif
```

`RtlAddFunctionTable` 的第二个参数用了 `Size/sizeof(...) - 1`，因为表尾通常有一个哨兵项；少减一不会崩，但多算会读到未初始化表项。这一行也是检测上的强特征：正常进程里动态注册异常表的情况很少。

## 9. 入口调用、导出哈希分发与清理（`ShellcodeRDI.c:545-603`）

```c
// 原文：上游原文/sRDI/ShellcodeRDI/ShellcodeRDI.c:545-546
dllMain = RVA(DLLMAIN, baseAddress, ntHeaders->OptionalHeader.AddressOfEntryPoint);
dllMain((HINSTANCE)baseAddress, DLL_PROCESS_ATTACH, (LPVOID)1);       // 【注】第三参数传 1 表示“由我们调用”，区别于系统加载器
```

```c
// 原文：上游原文/sRDI/ShellcodeRDI/ShellcodeRDI.c:567-593（节选：导出名哈希）
for (i = 0; i < exportDir->NumberOfNames; i++, expName++, expOrdinal++) {
    expNameStr = RVA(LPCSTR, baseAddress, *expName);
    funcHash = 0;
    for (; *expNameStr; expNameStr++) {
        funcHash += *expNameStr;
        funcHash = ROTR32(funcHash, 13);            // 【注】顺序：先加后转；与 GetProcAddressWithHash 的“先转后加”相反
    }
    if (dwFunctionHash == funcHash && expOrdinal) {
        exportFunc = RVA(EXPORTFUNC, baseAddress, *(PDWORD)(baseAddress + exportDir->AddressOfFunctions + (*expOrdinal * 4)));
        if (dwFlags & SRDI_PASS_SHELLCODE_BASE)
            exportFunc(pvShellcodeBase, sizeof(PVOID));   // 【注】传 shellcode 基址（用于自定位）
        else
            exportFunc(lpUserData, dwUserdataLen);        // 【注】传用户数据（Python 侧 userData）
        break;
    }
}
```

注意导出名哈希的循环顺序（先 `+=` 后 `ROTR32`）与 `GetProcAddressWithHash.h` 中的模块/函数名字哈希（先 `ROTR32` 后 `+=`）**不同**，Python 侧 `HashFunctionName`（`ShellcodeRDI.py:24-29`）用的是 `ROTR` 在前的形式。实际调用方必须用 Python 的 `HashFunctionName` 去生成 `dwFunctionHash`，否则找不到导出——这是一个容易踩的坑。

```c
// 原文：上游原文/sRDI/ShellcodeRDI/ShellcodeRDI.c:597-603
if (dwFlags & SRDI_CLEARMEMORY && pVirtualFree && pLocalFree) {
    if (!pVirtualFree((LPVOID)pbModule, 0, 0x8000))    // 【注】0x8000 = MEM_RELEASE；shellcode 常由 VirtualAlloc 或加载器分配
        pLocalFree((LPVOID)pbModule);                  // 【注】回退 LocalFree（若 shellcode 来自资源/GlobalAlloc）
}
return baseAddress;                                    // 【注】返回新映像基址，调用方可见
```

## 10. Python 侧：DLL 字节 → shellcode（`ShellcodeRDI.py`）

- `:13-15` `is64BitDLL`：`e_lfanew = <L at [60:64]`，`Machine = <H at e_lfanew+4`；决定用 x64 还是 x86（x86 拼装代码在文件后半，本库只归档源码未改）。
- `:24-29` `HashFunctionName(name, module=None)`：函数名字符串以 `\0` 结尾，模块名大写后 `UTF-16LE` 并加 `\0\0`；`ROTR32(h,13)` 后加字符。
- `:56-61` `ConvertToShellcode(dllBytes, functionHash=0x10, userData=b'None', flags=0)`：在 `ShellcodeRDI.c` 的文本中找 `#MARKER:S` / `#MARKER:E` 之间的 `rdiShellcode` 块（`:58/61`），把编译好的引导器与 DLL 字节、userData 拼接。
- `:68-123` x64 引导器：`bootstrapSize = 69`；`call +0`（`e8 00 00 00 00`）→ `pop rcx`（`59`，取当前 RIP 作为基址）；`r9d = len(userData)`（`41 b9`，`:93`）；`r8 = userDataLocation`（`49 81 c0`，`:88`）；`rdx = functionHash`（`ba`，`:83`）；`rcx += dllOffset`（`48 81 c1`，`:114`）；`mov rsi, rsp` 保存栈（`:99`）；`and rsp, -16` 对齐（`:103`）；`sub rsp, 0x30` 给影子空间与第 5、6 参数（`:106-107`）；`mov [rsp+0x28], rsi` 保存旧栈（`:110`）；`mov dword [rsp+0x20], flags` 第 5 参数（`:118`）；`call rdiShellcode`（`:123`）。第 6 参数 `pvShellcodeBase` 通过寄存器/栈按 x64 约定补上。

## 11. 检测视角与易错点

- **可观测特征**：`VirtualAlloc` 出 `PAGE_READWRITE` 的私有内存、随后 `VirtualProtect` 把其中若干页改为可执行、`FlushInstructionCache`、`RtlAddFunctionTable`、`LoadLibraryA` 调用序列（`ntdll` 的 `LdrLoadDll` 也会在 ETW-TI 的映像加载事件中出现）；`SRDI_CLEARHEADER` 后私有内存里没有 `MZ`，但存在 `PE\0\0` 签名与节表。
- **常见误解**：以为 sRDI 等于“无文件”。DLL 字节仍在某处（内存中或磁盘上的 shellcode blob）；且 sRDI 最终仍调用 `LoadLibraryA` 把依赖 DLL 正常加载进进程，这些依赖是有文件路径的。
- **易错点**：导出哈希算法与 `GetProcAddressWithHash` 不一致（见第 9 节）；32 位目标必须用 32 位 DLL 与 32 位引导器；`SRDI_OBFUSCATEIMPORTS` 的 `sleep` 来自 flags 高 16 位，传超过 65535 的 flags 会得到极长休眠；`VirtualFree(..., 0x8000)` 要求 `pbModule` 是分配基址，嵌入式 shellcode 在栈上则失败并回退 `LocalFree`（也可能失败，属泄漏）。
