# 拆解注释：`AddressHunter.h`（PEB 遍历、导出表解析与异常目录定位）

- 原文件：`上游原文/SilentMoonwalk/SilentMoonwalk/include/AddressHunter.h`，行范围 1–356（全文）
- 配套：`上游原文/SilentMoonwalk/SilentMoonwalk/include/Common.h`（被 `#include`，行 9）、`SilentMoonwalk.cpp:57-61`（调用 `GetModule`、`GetExceptionDirectoryAddress`）
- 上游：klezvirus/SilentMoonwalk，commit `c9ad49f9d0a0e84c6345a991b82e011b03f6f8a6`，BSD-3-Clause（`上游原文/SilentMoonwalk/LICENSE`）
- 来源标注：文件第 1 行注明 `// https://raw.githubusercontent.com/paranoidninja/PIC-Get-Privileges/main/addresshunter.h`，随 SilentMoonwalk 以 BSD-3-Clause 分发
- 说明：代码为节选，行号对应上游文件；注释为整理者所加。仅静态阅读，未编译、未运行。

## 1. 摘要与哈希常量（行 1–22）

```cpp
// https://raw.githubusercontent.com/paranoidninja/PIC-Get-Privileges/main/addresshunter.h   // 1
#define DEREF( name )*(UINT_PTR *)(name)     // 7  按指针宽度解引用
#define DEREF_64( name )*(DWORD64 *)(name)   // 8
#define DEREF_32( name )*(DWORD *)(name)     // 9
#define DEREF_16( name )*(WORD *)(name)      // 10
#define DEREF_8( name )*(BYTE *)(name)       // 11
#define KERNELBASE_HASH 0xc42f2982           // 13  各模块名的大写/小写归一化哈希
#define KERNEL32DLL_HASH 0xbc5d4571          // 14
#define MSVCRTDLL_HASH 0xc3222c90            // 15
#define ADVAPI32DLL_HASH 0x8353484b          // 16
#define NTDLL_HASH 0x4f576ca1                // 17
#define FH_RND_SEED 0xDC072B8A               // 19  哈希初值（作者从某处借鉴的“随机”种子）
#define ROL8(v) (v << 8 | v >> 24)           // 20
#define ROR8(v) (v >> 8 | v << 24)           // 21
#define ROX8(v) ((FH_RND_SEED % 2) ? ROL8(v) : ROR8(v)) // 22  固定走 ROR8
```

模块名哈希不存字符串，避免在二进制里出现 `kernelbase.dll` 明文；`FH_RND_SEED % 2 == 0` 故 `ROX8` 恒为 `ROR8`（行 22），行 147 的 `HashModule` 实际用的就是 `ROR8`。

## 2. 自定的 PEB 结构（行 25–136）

```cpp
typedef struct _UNICODE_STR {                // 25-30  替代 UNICODE_STRING，字段布局与系统一致
    USHORT Length; USHORT MaximumLength; PWSTR pBuffer;
} UNICODE_STR, * PUNICODE_STR;
```

其后跟着自定义的 `PEB_LDR_DATA`、`LDR_DATA_TABLE_ENTRY`、`_PEB` 等（行 25–136）。这些只取用到的前缀字段（如 `InMemoryOrderModuleList`、`BaseDllName`、`DllBase`），没有包含完整官方结构；因此不需要 `winternl.h`/`ntdll` 的导出。

## 3. `HashModule` 与 `GetModule`（行 139–192）

```cpp
DWORD HashModule(PCSTR ModuleName, size_t length) {   // 139
    DWORD i = 0;
    DWORD Hash = FH_RND_SEED;                         // 142
    while (i < length / 2) {                          // 144 按 UTF-16 每 2 字节取一个 WORD
        WORD PartialName = *(WORD*)((ULONG64)ModuleName + i++) | 0x20202020; // 146 转小写（|0x20）
        Hash ^= PartialName + ROR8(Hash);             // 147
    }
    return Hash;
}
```

```cpp
UINT64 GetModule(DWORD TargetHash) {                  // 154
    DWORD firstHash = 0;                              // 159 用来识别“列表回到起点”（首项重复）
    dll = __readgsqword(0x60);                        // 163 GS:[0x60] = PEB（x64）
    dll = (ULONG_PTR)((_PPEB)dll)->pLdr;              // 165 PEB->Ldr
    val1 = (ULONG_PTR)((PPEB_LDR_DATA)dll)->InMemoryOrderModuleList.Flink; // 166
    while (NULL != val1) {                            // 168
        val2 = (PWSTR)((PLDR_DATA_TABLE_ENTRY)val1)->BaseDllName.pBuffer; // 169 模块文件名
        usCounter = (USHORT)((PLDR_DATA_TABLE_ENTRY)val1)->BaseDllName.Length; // 170
        DWORD Hash = HashModule((PCSTR)val2, usCounter); // 173
        if (firstHash == 0) { firstHash = Hash; }     // 174
        else if (firstHash == Hash) { break; }        // 177 绕回起点就停止
        if (Hash == TargetHash) {
            dll = (ULONG_PTR)((PLDR_DATA_TABLE_ENTRY)val1)->DllBase; // 186
            return dll;
        }
        val1 = DEREF(val1);                           // 189 Flink
    }
    return 0;                                         // 191
}
```

要点：
- 不用 `GetModuleHandle`/`LoadLibrary`，直接走 `GS:[0x60]`，避免任何导入表痕迹；因此 SilentMoonwalk 能在“还没有正常加载的进程环境”里完成模块定位。
- 按 `InMemoryOrderModuleList`（而不是 `InLoadOrderModuleList`）遍历；列表项的 `InMemoryOrderLinks` 是结构体第一个指针（`DEREF(val1)` 即 Flink），所以这里直接解引用 val1。
- 用 `BaseDllName`（文件名，不含路径）而不是 `FullDllName`。
- `firstHash` 仅靠哈希是否相同判断“绕回”，理论上若两个不同模块哈希碰撞会提前停，实际概率低。

## 4. `my_strcmp` 与导出表解析（行 197–334）

```cpp
int my_strcmp(const char* p1, const char* p2) {   // 197 自制 strcmp：调用 GetSymbolAddress 时 msvcrt 可能还没加载
    ...
}
```

注释（行 194–196）说明这是为了避免“chicken-and-egg”：`GetSymbolAddress` 需要比较字符串，但若调用 `strcmp` 就得先加载 msvcrt.dll，与“不依赖导入”的设计冲突。

随后 `GetSymbolAddress`（行 211–253）、`GetSymbolOffset`（行 256–298）、`GetSymbolNameByOffset`（行 300–334）三个函数依次解析：

- 通过 `GetExportDirectoryAddress`（行 348–356）拿 `DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT]`（编号 0）的 `IMAGE_EXPORT_DIRECTORY`；
- 遍历 `AddressOfNames`（名称表）、`AddressOfNameOrdinals`（序数表）找出名字所在下标，再经 `AddressOfFunctions` 取 RVA；
- `GetSymbolNameByOffset` 反向从地址找名字（用于把 `.pdata` 里的 BeginAddress 还原成函数名，`SilentMoonwalk.cpp:993` 的 `LookupSymbolFromRTIndex` 用）。

```cpp
PVOID GetSymbolAddress(HMODULE hModule, PCSTR symbolName) { ... }  // 211-253（略，按导出表名称表查找）
PVOID GetSymbolOffset(HMODULE hModule, PCSTR symbolName) { ... }   // 256-298
PCSTR GetSymbolNameByOffset(HMODULE hModule, DWORD64 offset) { ... } // 300-334
```

## 5. 异常目录与导出目录定位（行 337–356）

```cpp
PVOID GetExceptionDirectoryAddress(HMODULE hModule, DWORD* tSize) { // 337
    PIMAGE_DOS_HEADER dosHeader = (PIMAGE_DOS_HEADER)hModule;        // 339
    PIMAGE_NT_HEADERS ntHeader = (PIMAGE_NT_HEADERS)((DWORD64)hModule + dosHeader->e_lfanew); // 340
    DWORD64 exceptionDirectoryRVA = ntHeader->OptionalHeader.DataDirectory[3].VirtualAddress;  // 341
    *tSize = ntHeader->OptionalHeader.DataDirectory[3].Size;                                  // 342
    DWORD64 imageExceptionDirectory = (DWORD64)((DWORD_PTR)hModule + exceptionDirectoryRVA);   // 343
    return (PVOID)imageExceptionDirectory;                                                     // 344
}

PVOID GetExportDirectoryAddress(HMODULE hModule) {                  // 348
    ...
    DWORD_PTR exportDirectoryRVA = ntHeader->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT].VirtualAddress; // 352
    ...
}
```

`DataDirectory[3]` 即 `IMAGE_DIRECTORY_ENTRY_EXCEPTION`（x64 的 `.pdata`），返回的是 RUNTIME_FUNCTION 数组的首地址，Size 除以 12 得到项数——这是 `SilentMoonwalk.cpp:60-61` 的取数来源，也是本专题“帧素材全部在线枚举”的入口。

## 6. 要点

- 整个文件是“无导入依赖”的定位工具：PEB 取模块、PE 头取两个目录、导出表找符号。
- 相对注册版实现（`SilentMoonwalk.cpp` 与 `AddressHunter.h` 一起）的目标：尽量少用 `LoadLibrary`/`GetProcAddress`，让伪造与素材发现都在不依赖正常 API 路径的环境里完成。
- 潜在问题：`DataDirectory[3]` 的 size 不保证是 12 的整数倍；`GetModule` 的 `firstHash` 碰撞终止判断；自定义 PEB 结构偏移随 Windows 版本与 `PEB_LDR_DATA` 字段顺序变化（在 x64 Windows 10/11 上稳定，但非官方契约）。
