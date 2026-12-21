# UnhookMe：动态导入解析与按文件恢复字节的拆解注释

- 上游位置：`UnhookMe/`，即 <https://github.com/mgeeky/UnhookMe> 提交 `ff8dc75967381e6bdfb6820cca564ee5250cce58`，MIT，取得日期 2026-12-20。作者 Mariusz Banach（mgeeky）。
- 对应原文：[上游原文/UnhookMe/README.md](../上游原文/UnhookMe/README.md)、[UnhookMe/UnhookMe.cpp](../上游原文/UnhookMe/UnhookMe/UnhookMe.cpp)、[UnhookMe/resolver.h](../上游原文/UnhookMe/UnhookMe/resolver.h)、[UnhookMe/resolver.cpp](../上游原文/UnhookMe/UnhookMe/resolver.cpp)。
- 代码围栏内为上游节选（行号指对应原文文件）；`// 【注】` 整行与行尾中文注释为本库补写。上游 `PE.cpp`（自制 PE 解析器实现）与 `usings.h` 未随附，引用到 `PE` 类方法时只按调用点说明。
- 这是一个“调用前即时去钩”的示例实现：把 `RESOLVE(user32, MessageBoxW)` 展开为一个临时对象，它在构造时解析导出、检查 IAT/EAT/prologue 三类挂钩并修复，然后把解析到的地址交给调用者。它不修改自己进程里已有的普通 `GetProcAddress` 调用路径。

## 1. 上游自述的流程

```markdown
<!-- 原文：上游原文/UnhookMe/README.md:142-154，节选；行内 ... 表示本库省略，其余按原文 -->
## How does it work?

The underlaying resolver leverages custom PE headers parser, that processes every referenced DLL module to map their exports and verify that module's PE headers integrity as well as integrity of referenced function's stub bytes.

The idea is following:

1) Firstly we issue `LoadLibrary` to load referenced by the user library ...
2) Then we process loaded/referenced library's PE headers, map its exports ...
3) If address of a routine defined in DLL's Export Address Table doesn't correspond to what we would expect, the export is considered EAT hooked. ...
4) Assuming no hooks were found so far, we fetch first N bytes of the function's prologue and compare them to what's in DLL's file stored in disk. ...
5) If the function was considered hooked - we return original export's address ... and/or unhook the entry. ...
6) Finally, in order to optimize resolver's performance impact - we cache all of the loaded modules imagebases and resolved functions addresses ...
```

【注】上游把“EAT 地址与预期不符”“IAT 项与预期不符”“函数开头 N 字节与磁盘文件不符”三类分别判为 EAT 挂钩、IAT 挂钩和内联补丁（README 中称 “hot-patched”）。这里的 “hot-patch” 是上游对“入口被改写”的泛称，不等同于 Windows 的热补丁机制（函数前留 5 字节填充、入口 2 字节 `mov edi, edi`）。

## 2. 解析阶段：不用 `GetProcAddress`，自己查导出表

```c
// 原文：上游原文/UnhookMe/UnhookMe/resolver.h:355-378（构造函数）
            FARPROC func;
            this->funcOriginal = ::GetProcAddress(this->hModule, funcName.c_str());

            if (unhook)
            {
                func = manualExportLookup();
/* ... */
                auto prevModule = this->hModule;
                uintptr_t offset = reinterpret_cast<uintptr_t>(funcOriginal)
                    - reinterpret_cast<uintptr_t>(this->hModule);

                assertLibraryLoaded();

                if (this->hModule != prevModule)
                {
                    auto a = (uintptr_t)(this->hModule);
                    auto b = (uintptr_t)(offset);
                    func = FARPROC(a + b);
                }
            }
```

【注】`funcOriginal` 来自常规 `GetProcAddress`，`func` 来自 `manualExportLookup()`（`resolver.h:590-741`）：读取已加载模块的 PE 头，取导出目录里该名字对应函数的 RVA，加上模块基址，得到“导出表声称的地址”。后续 `unhookImport(func)` 用这个地址查 IAT/EAT/字节。`assertLibraryLoaded()` 之后如果 `hModule` 被换掉（例如解析 `api-ms-win-core-*` 转发时加载了 `kernelbase.dll`），按旧基址算出的偏移会重新加到新基址上。

```c
// 原文：上游原文/UnhookMe/UnhookMe/resolver.h:326-333（构造函数）
            if (IsProcessWow64())
            {
                // BUG: Hours of debugging led me to conclusion, that Resolver currently doesn't play very well
                // on Wow64 processes (x86 processes running on top of x64 OS).
                // 
                // TODO: Until I get it sorted, need to remove unhooking logic for Wow64 :-(
                this->unhook = false;
            }
```

【注】WOW64 进程下关闭去钩，只做解析。原因是 32 位进程的 `ntdll` 经过 WOW64 转换层，磁盘文件、转发规则与内存布局的关系更复杂，上游说明未解决。这一点对复现很重要：在 32 位宿主（例如 32 位 PowerShell）里该实现不会恢复字节。

```c
// 原文：上游原文/UnhookMe/UnhookMe/resolver.h:690-741（节选，manualExportLookup 的转发处理）
            else
            {
                IMPORTED_FUNCTION importEntry;

                if (peModule.getImport(this->funcName.c_str(), &importEntry))
                {
                    // Probably there is API SET redirection involved, example:
                    // kernel32!CreateFileW -> jmp <api-ms-win-core-file-l1-1-0!CreateFileW> -> kernelbase.dll!CreateFileW
/* ... */
                        if (moduleFwd.find(OBFI_ASCII("api-ms-win-core-"), 0) == 0)
                        {
                            auto _dllNameShort = this->dllNameShort;
                            auto _dllName = this->dllName;
                            auto _hModule = this->hModule;

                            this->dllNameShort = OBFI_ASCII("kernelbase.dll");
                            this->dllName += this->dllNameShort;
                            this->hModule = LoadLibraryA(this->dllNameShort.c_str());

                            auto out = manualExportLookup();
                            if (!out)
                            {
                                this->dllNameShort = _dllNameShort;
                                this->dllName = _dllName + _dllNameShort;
                                this->hModule = _hModule;
                                unhook = false;

                                return ::GetProcAddress(_hModule, this->funcName.c_str());
                            }

                            return out;
                        }
                }
            }

            return reinterpret_cast<FARPROC>(resolved);
```

【注】`manualExportLookup` 的处理顺序（`resolver.h:590-741`）：`AnalyseProcessModule` 读取目标模块 → `getExport` 查导出 → 若导出项是转发（`bIsForwarded`）或导入目录里出现 `api-ms-win-core-*` 转发，则改到 `kernelbase.dll` 或转发到的 DLL 递归查找；失败的退路是 `GetProcAddress` 并把 `unhook` 置 `false`。它需要“已加载模块”的 PE 头与导出表；Expanded API set 的 `api-ms-win-core-*` 被简化为 `kernelbase.dll`，这覆盖了 Windows 10 以后大多数内核 API 的实际落点，但不是完整的 API set 解析。转发链如果走到 `unhook == false`，后续不会做任何恢复。

## 3. 三类检查与恢复：`unhookImport`

```c
// 原文：上游原文/UnhookMe/UnhookMe/resolver.h:833-873（节选）
        bool unhookImport(FARPROC funcAddress)
        {
            if (!this->unhook) return true;

            const size_t Max_Bytes_Of_Function_To_Check = 32;

            uint8_t currentImportStub[Max_Bytes_Of_Function_To_Check] = { 0 };
            uint8_t inFileImportStub[Max_Bytes_Of_Function_To_Check] = { 0 };

            memcpy(currentImportStub, funcAddress, sizeof(currentImportStub));

            PE peLibraryFile;
            if (!peLibraryFile.AnalyseFile(dllName, true))
            {
                return false;
            }

            if (!peLibraryFile.ApplyAllRelocs((ULONGLONG)this->hModule))
            {
                return false;
            }

            EXPORTED_FUNCTION exportEntry;

            if (peLibraryFile.getExport(this->funcName.c_str(), &exportEntry))
            {
                DWORD funcAddr = 0;
                if (!peLibraryFile.ReadBytes(&funcAddr, sizeof(DWORD), exportEntry.dwThunkRVA, PE::AccessMethod::File_Begin))
                {
                    return false;
                }

                if (!peLibraryFile.ReadBytes(inFileImportStub, sizeof(inFileImportStub), peLibraryFile.RVA2RAW(funcAddr), PE::AccessMethod::File_Begin))
                {
                    return false;
                }
            }
```

【注】`funcAddress` 是前面由导出表算出的地址；先把内存中该地址起 32 字节复制到 `currentImportStub`，同时把磁盘上的 DLL 文件读进 `PE peLibraryFile`：`AnalyseFile(dllName, true)` 打开文件、解析 PE，`ApplyAllRelocs(hModule)` 按当前实际加载基址做重定位（否则文件里按首选基址编码的绝对地址与内存不同，正常 DLL 也会被误判为被改），再读导出表中的 RVA `funcAddr`，从文件偏移读 32 字节到 `inFileImportStub`。比较基准因此不是“上次看到的字节”，而是“磁盘文件按当前基址重定位后的前 32 字节”。

```c
// 原文：上游原文/UnhookMe/UnhookMe/resolver.h:875-919（Step 1）
            // Step 1: Inspect current process' IAT entry
            {
                std::vector<MEMORY_BASIC_INFORMATION> flippedPages;
                if (!flipPageGuards(true, 0, &flippedPages))
                {
                    return false;
                }

                PE currProcess;
                if (!currProcess.AnalyseProcess(0, false))
                {
                    flipPageGuards(false, 0, &flippedPages);
                    return false;
                }

                IMPORTED_FUNCTION importedFunc;

                if (currProcess.getImport(this->funcName.c_str(), &importedFunc))
                {
                    const DWORD origExportRVA = exportEntry.dwPtrValueRVA;
                    const DWORD currThunkRVA = static_cast<DWORD>(reinterpret_cast<uintptr_t>(funcAddress) - reinterpret_cast<uintptr_t>(hModule));

                    if (origExportRVA != currThunkRVA)
                    {
                        if (wasItHooked != nullptr)
                        {
                            *wasItHooked = true;
                        }

                        // IAT hijacked
                        const ULONGLONG restore = reinterpret_cast<uintptr_t>(hModule) + origExportRVA;

                        currProcess.HookIAT(funcName, restore);
                    }
                }
/* ... */
                if (!flipPageGuards(false, 0, &flippedPages))
                {
                    return false;
                }
            }
```

【注】Step 1 比较“磁盘导出表里该函数的 RVA”和“解析到的地址相对模块基址的 RVA”。若不等，说明本进程的 IAT 中该函数项被改到了别的地址；`currProcess.HookIAT(funcName, restore)`（实现位于未随附的 `PE.cpp`）把 IAT 项写回 `模块基址 + 原始导出 RVA`。检查前后各调用一次 `flipPageGuards` 临时去掉 `PAGE_GUARD` 再恢复（见第 4 节）。注意：只有“当前进程自身导入表里存在这个函数”时才会命中；动态加载的 DLL 或通过 `LoadLibrary`/`GetProcAddress` 走的路径不在 IAT 里，这一步自然跳过。

```c
// 原文：上游原文/UnhookMe/UnhookMe/resolver.h:921-967（Step 2，节选）
            // Step 2: Check for hijacked EAT entries.
            {
                std::vector<MEMORY_BASIC_INFORMATION> flippedPages;
                if (!flipPageGuards(true, (uintptr_t)hModule, &flippedPages))
                {
                    return false;
                }

                PE mappedLib;
                if (!mappedLib.AnalyseProcessModule(0, hModule, false, true))
                {
                    flipPageGuards(false, (uintptr_t)hModule, &flippedPages);
                    return false;
                }

                EXPORTED_FUNCTION inMemoryExportEntry;

                if (mappedLib.getExport(funcName.c_str(), &inMemoryExportEntry))
                {
                    auto addr = static_cast<DWORD>(mappedLib.RVA2RAW(inMemoryExportEntry.dwThunkRVA));
                    const DWORD origExportRVA = exportEntry.dwPtrValueRVA;
                    const DWORD currThunkRVA = inMemoryExportEntry.dwPtrValueRVA;

                    if (origExportRVA != currThunkRVA && !inMemoryExportEntry.bIsForwarded)
                    {
                        if (wasItHooked != nullptr)
                        {
                            *wasItHooked = true;
                        }

                        // EAT hijacked
                        const DWORD restore = origExportRVA;
                        mappedLib.HookEAT(funcName, restore);
                    }
                }
/* ... */
            }
```

【注】Step 2 读内存中已加载模块的导出目录（`AnalyseProcessModule(0, hModule, false, true)`），把内存里 `AddressOfFunctions` 对应项的 RVA 与磁盘文件中的值比较。不等且内存项不是转发项时判为 EAT 被改，`mappedLib.HookEAT` 把该双字写回文件里的 RVA。EAT 挂钩影响该模块的所有调用者，因此只修自己的导入表不够；但这里只修“被解析的这一个函数”。

```c
// 原文：上游原文/UnhookMe/UnhookMe/resolver.h:969-994（Step 3）
            // Step 3: Check for hooked import's stub.
            if (memcmp(currentImportStub, inFileImportStub, Max_Bytes_Of_Function_To_Check) != 0)
            {
                if (wasItHooked != nullptr)
                {
                    *wasItHooked = true;
                }

                DWORD old, old2;
                if (VirtualProtect(funcAddress, Max_Bytes_Of_Function_To_Check, PAGE_EXECUTE_READWRITE, &old))
                {
                    //if (peLibraryFile.ApplyRelocsInBuffer(reinterpret_cast<ULONGLONG>(hModule), 
                    //    exportEntry.dwThunkRVA, inFileImportStub, Max_Bytes_Of_Function_To_Check))
                    {
                        for (size_t u = 0; u < Max_Bytes_Of_Function_To_Check; u++)
                        {
                            if (currentImportStub[u] != inFileImportStub[u])
                            {
                                reinterpret_cast<uint8_t*>(funcAddress)[u] = inFileImportStub[u];
                            }
                        }
                    }

                    return VirtualProtect(funcAddress, Max_Bytes_Of_Function_To_Check, old, &old2);
                }
            }

            if (wasItHooked != nullptr)
            {
                *wasItHooked = false;
            }

            return true;
```

【注】Step 3 是内联补丁检查兼恢复：32 字节有任何差异就逐字节把“文件重定位后的值”写回内存。它只改不同的字节，不改整段；`ApplyRelocsInBuffer` 那一行被上游注释掉，说明作者曾尝试只重定位 32 字节内的地址字段而未启用，当前做法是整段比较、整段按文件回写。成功时函数直接 `return VirtualProtect(...)`，不再把 `wasItHooked` 置回 `false`（已在上面置 `true`）。失败条件：文件打不开（`AnalyseFile` 失败，例如受保护目录、路径不是本地磁盘）、模块基址与文件不匹配、函数在磁盘文件中是转发项（读不到 32 字节桩）、`VirtualProtect` 失败。`return true` 只在“无差异”路径到达。

## 4. 辅助：临时翻掉 `PAGE_GUARD`

```c
// 原文：上游原文/UnhookMe/UnhookMe/resolver.h:766-831（节选）
        bool flipPageGuards(bool disable, uintptr_t hModule, std::vector<MEMORY_BASIC_INFORMATION>* guardedAllocs)
        {
/* ... */
            if (hModule == 0) hModule = (uintptr_t)GetModuleHandle(NULL);
/* ... */
            if (disable)
            {
                while (reinterpret_cast<size_t>(address) < MaxSize)
                {
                    MEMORY_BASIC_INFORMATION mbi = { 0 };
                    if (!VirtualQuery(address, &mbi, sizeof(mbi)))
                    {
                        break;
                    }

                    if ((uintptr_t)mbi.BaseAddress >= (uintptr_t)hModule
                        && (uintptr_t)((uintptr_t)mbi.BaseAddress + mbi.RegionSize) < (uintptr_t)((uintptr_t)hModule + sizeOfImage))
                    {
                        if (mbi.Protect & PAGE_GUARD)
                        {
                            DWORD oldProtect = 0;
                            DWORD newProtect = mbi.Protect & (~PAGE_GUARD);

                            VirtualProtect(mbi.BaseAddress, mbi.RegionSize, newProtect, &oldProtect);
                            if (guardedAllocs != nullptr) guardedAllocs->push_back(mbi);
                        }
                    }

                    address += mbi.RegionSize;
                }
            }
            else
            {
                if (guardedAllocs != nullptr && guardedAllocs->size() > 0)
                {
                    for (const auto& mbi : *guardedAllocs)
                    {
                        DWORD oldProtect = 0;
                        VirtualProtect(mbi.BaseAddress, mbi.RegionSize, mbi.Protect, &oldProtect);
                    }
                }
            }

            return true;
        }
```

【注】`VirtualQuery` 从 0 遍历到用户态地址上限（`MaxSize`），只挑落在 `hModule` 到 `hModule + SizeOfImage` 之间的区域；若区域属性含 `PAGE_GUARD`，用 `VirtualProtect` 去掉 `PAGE_GUARD` 并把原 `MEMORY_BASIC_INFORMATION` 记入 `guardedAllocs`，恢复时逐个写回原属性。它把 `PAGE_GUARD` 当成“正常读取/写入前要先拆掉的门”，因为带 Guard 的页被访问会抛 `STATUS_GUARD_PAGE_VIOLATION`。这段代码本身也说明：读取别人用 Guard 页保护的代码前，会短暂改掉它的保护属性，这个动作是可观测的。`flipPageGuards` 只对 `hModule == 0`（当前 EXE）和指定模块生效，且 `_DEBUG` 下直接 `return true`。

## 5. 示例程序做了什么

```c
// 原文：上游原文/UnhookMe/UnhookMe/UnhookMe.cpp:59-77
    //
    // Step 1: Make MessageBoxW's stub RWX
    //
    DWORD old, old2;
    if (!VirtualProtect(ptr, 10, PAGE_EXECUTE_READWRITE, &old)) {
        return 0;
    }

    // xor rax, rax
    // ret
    std::wcout << L"4. Patching MessageBoxW's stub with (xor rax, rax; ret / 48 31 c0 c3)" << std::endl;
    unsigned char patch[] = { 0x48, 0x31, 0xC0, 0xC3 };

    //
    // Imagine instead of simple "return 0" hot patch, the Cylance EDR introduces here
    // their API inspection logic trampoline. We'll be able to easily wipe it out
    //
    memcpy(ptr, patch, _countof(patch));
    VirtualProtect(ptr, 10, old, &old2);
```

```c
// 原文：上游原文/UnhookMe/UnhookMe/UnhookMe.cpp:96-113
    std::wcout << L"7. Resolving MessageBoxW's address dynamically, unhooking it along the way" << std::endl;

    RESOLVE(user32, MessageBoxW);
    unsigned char* ptr2 = reinterpret_cast<unsigned char*>(_MessageBoxW.getAddress());
    
    std::wcout << std::endl << L"8. 3rd MessageBox - the one that is unpatched, unhooked, invisible to user-mode API monitoring" << std::endl;
    std::wcout << L"9. Restored MessageBoxW stub bytes:" << std::endl << getHexdump(ptr, 16) << std::endl;

    if (ptr != ptr2)
    {
        std::wcout << L"10. MessageBoxW address: Hooked (0x" << std::hex << ptr << L"), Unhooked: (0x" << std::hex << ptr2 << L")" << std::endl;
    }
    else
    {
        std::wcout << L"10. MessageBoxW address: (0x" << std::hex << ptr << L") - was never really hooked, only trampolined." << std::endl;
    }

    _MessageBoxW(0, L"Look Ma! I'm unhooked!", L"Third - Unhooked", 0);
```

【注】示例先把 `user32!MessageBoxW` 入口 10 字节改为可写，写入 `48 31 C0 C3`（`xor rax, rax; ret`，4 字节）模拟一个内联钩子，使第二次调用直接返回 0；随后 `RESOLVE` 构造解析器，`unhookImport` 的 Step 3 发现入口与磁盘文件不符，把文件字节写回；第三次调用通过 `_MessageBoxW` 函数指针进入已恢复的 `MessageBoxW`。上游输出（README 第 38–43 行）显示 `[#] Found trampoline hook in symbol: MessageBoxW . Restored original bytes from file.`。该示例没有演示 IAT/EAT 两类恢复，也没有对比 EDR 真实钩子的形态；它验证的是“从磁盘文件恢复函数入口字节”这条路径本身。

## 6. 局限

- 只处理被解析的单个函数，不处理同模块其它函数上的钩子；不处理 `kernelbase`/`kernel32` 上层模块里的钩子（除非解析目标本身就是那个模块）。
- 以磁盘文件为准，若系统文件被 EDR 的过滤驱动/微过滤保护、或磁盘文件版本与内存中已加载版本不同（例如热补丁后的映像），比较结果会失真；上游没有校验文件版本与时间戳。
- 32 字节窗口外的补丁看不到；对以 `FF 25`/`E9` 在入口前 5 字节热补丁区改写的情形，`funcAddress` 指向入口（`EB F9`），比较会把它当内联补丁覆盖掉，而不区分是 OS 热补丁还是安全产品钩子。
- `unhook` 为 `false` 的路径（WOW64、转发解析失败、找不到模块）静默退回 `GetProcAddress`，没有错误提示，调用方需自己检查 `wasItHooked` 或输出。
