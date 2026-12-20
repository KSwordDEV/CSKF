# 拆解注释 04：API 解析、导出表与哈希定位对照

本注释对照 Donut [loader/peb.c](../上游原文/donut/loader/peb.c)、pe_to_shellcode [loader_v2/peb_lookup.h](../上游原文/pe_to_shellcode/loader_v2/peb_lookup.h) 与 pefile 导出解析，聚焦 PEB 模块枚举、导出表三数组、序号/名称、转发器与哈希/校验和。源码摘录保留归档行号，中文注释为补写。静态阅读，本机无实测。

## 1. PEB 与模块链布局

Donut 的 [loader/peb.h:60–90](../上游原文/donut/loader/peb.h#L60-L90) 定义 `PEB_LDR_DATA`、`LDR_DATA_TABLE_ENTRY` 与 `PEB`，其中模块链使用 `InLoadOrderModuleList`；`peb.c` 通过 `NtCurrentTeb()->ProcessEnvironmentBlock` 取 PEB。pe_to_shellcode 的 [peb_lookup.h:7–22](../上游原文/pe_to_shellcode/loader_v2/peb_lookup.h#L7-L22) 定义增强版 `LDR_DATA_TABLE_ENTRY1`，并在 `get_module_by_checksum` 中按 `__readgsqword(0x60)`（x64）或 `__readfsdword(0x30)`（x86）取 PEB，遍历 `InMemoryOrderModuleList`。两者共同依赖：

- 模块链表头与 `LIST_ENTRY` 偏移符合当前 Windows 架构；硬编码 PEB 偏移只在对应位宽成立。
- 列表项嵌入结构偏移固定，名称字段是 `UNICODE_STRING BaseDllName`。
- 导出目录中的 `VirtualAddress` 为 RVA；到内存定位要在模块基址加 RVA，不应混用文件偏移。

## 2. Donut：名称/序号解析、转发器与回退

### 2.1 `xGetProcAddress`（peb.c:76–157）

```c
92:   if (base == NULL) return NULL;
94:   dos = (PIMAGE_DOS_HEADER)base;
95:   nt  = RVA2VA(PIMAGE_NT_HEADERS, base, dos->e_lfanew);
96:   dir = (PIMAGE_DATA_DIRECTORY)nt->OptionalHeader.DataDirectory;
97:   rva = dir[IMAGE_DIRECTORY_ENTRY_EXPORT].VirtualAddress;
100:  if (rva==0) return NULL;
102:  exp = RVA2VA(PIMAGE_EXPORT_DIRECTORY, base, rva);
103:  adr = RVA2VA(PDWORD,base, exp->AddressOfFunctions);
104:  sym = RVA2VA(PDWORD,base, exp->AddressOfNames);
105:  ord = RVA2VA(PWORD, base, exp->AddressOfNameOrdinals);
107:  if (api_name != NULL) {
109:    cnt = exp->NumberOfNames;
111:    if (cnt==0) return NULL;
113:    do {
114:      api = RVA2VA(PCHAR, base, sym[cnt-1]);
116:      if (!_strcmp(api, api_name)) {
118:        addr = RVA2VA(LPVOID, base, adr[ord[cnt-1]]);
119:      }
120:    } while (--cnt && addr == NULL);
121:  } else {
123:    addr = RVA2VA(PVOID, base, adr[ordinal  - exp->Base]);
124:  }
127:  if ((PBYTE)addr >= (PBYTE)exp &&
128:      (PBYTE)addr <  (PBYTE)exp + 
129:      dir[IMAGE_DIRECTORY_ENTRY_EXPORT].Size)
130:  {
...
136:    for(i=0; p[i] != 0 && i < sizeof(dll_name)-4; i++) {
137:      dll_name[i] = p[i];
138:      if(p[i] == '.') break;
139:    }
141:    dll_name[i+1] = 'd';
142:    dll_name[i+2] = 'l';
143:    dll_name[i+3] = 'l';
144:    dll_name[i+4] = 0;
146:    p += i + 1;
149:    for(i=0; p[i] != 0 && i < sizeof(new_api)-1;i++) {
150:      new_api[i] = p[i];
151:    }
152:    new_api[i] = 0;
154:    addr = FindReference(inst, base, dll_name, new_api);
155:  }
156:  return addr;
```

- 94–105：按 DOS `e_lfanew` 取 NT 可选头，访问导出目录 `VirtualAddress`，把函数、名称、序号三张表的 RVA 转 VA。所有指针读取都信任模块镜像有效，未加 PE 签名校验。
- 107–120：按名称分支从名称表最后一项往前逐项 `_strcmp`，命中后以序号表 `ord[cnt-1]` 索引函数表。线性逆序让不需要按字母顺序构造列表；复杂度与导出数量线性。
- 121–124：按序号分支用 `ordinal - exp->Base` 直接索引函数表，没有检查 `ordinal` 是否落在 `Base..Base+NumberOfFunctions` 内，也没有检查 `NumberOfNames` 为 0 的情况（序号分支跳过名称数量检查）。这是静态可见的边界前提。
- 127–155：函数地址若落在导出目录 `[exp, exp+Size)` 区间，按微软规范是转发字符串。代码把 `DLL.API` 拆开，在 DLL 名之后补 `.dll`（141–144 行），调用 `FindReference` 去目标模块重新解析。静态细节：复制循环遇到 `.` 即 `break`，随后直接把 `i+1..i+4` 写成 `dll`；若转发字符串缺少 `.`，后续下标会指向原字符位置，出现不完整名称的边界输入。未见对目标名称长度与缓冲的严格校验。

### 2.2 `FindReference`（33–73）与 `xGetLibAddress`（160–221）

- `FindReference`：用 `InLoadOrderModuleList` 遍历已加载模块，跳过 `original_dll`，对每个 `DllBase` 调 `xGetProcAddress` 找名称；全扫失败后调用 `xGetLibAddress(inst, dll_name)` 并在结果上调用实例中保存的 `inst->api.GetProcAddress` 回退（64–69 行）。因此主路径不直接调用系统 `GetProcAddress`，但回退路径会。
- `xGetLibAddress`：在 PEB 模块链里按导出目录 `Name` 比较模块名（不区分大小写），必要时补 `.dll` 后缀；未找到则调用 `LoadLibraryA`。这解释了部分 API 解析动作会在动态加载器日志中留下 `LoadLibrary` 事件，而成功走 PEB 的查询只在内存读表。

### 2.3 哈希解析：`FindExport`（224–307）与 `xGetProcAddressByHash`（310–328）

```c
257:     // get hash of DLL string converted to lowercase
258:     for(i=0;dll[i]!=0;i++) {
259:       buf[i] = dll[i] | 0x20;
260:     }
261:     buf[i] = 0;
262:     dll_hash = maru(buf, iv);
264:     do {
266:       api = RVA2VA(PCHAR, base, sym[cnt-1]);
268:       if ((maru(api, iv) ^ dll_hash) == api_hash) {
270:         addr = RVA2VA(LPVOID, base, adr[ord[cnt-1]]);
273:         if ((PBYTE)addr >= (PBYTE)exp &&
274:             (PBYTE)addr <  (PBYTE)exp + 
275:             dir[IMAGE_DIRECTORY_ENTRY_EXPORT].Size)
276:         {
...
300:           addr = FindReference(inst, base, dll_name, api_name);
301:         }
302:         return addr;
303:       }
304:     } while (--cnt && addr == NULL);
```

- 模块哈希用导出目录的 `Name` 字符串（不是 `BaseDllName`），每个字符与 `0x20` 做按位或实现小写化；再与 API 名称哈希异或，与实例中预计算的 `api_hash` 比较。生成端在 [donut.c](../上游原文/donut/donut.c) 819–1078 行同样以 `maru(module, iv) ^ maru(api, iv)` 建表。
- 名称同样从末尾向前扫描；命中且落入导出目录区间就拆转发器并 `FindReference`，否则直接返回函数地址。未做序号解析路径，也不验证名称匹配度；哈希碰撞会提前返回第一个匹配项。
- `xGetProcAddressByHash` 遍历 `InLoadOrderModuleList` 的每个模块调 `FindExport`，命中即停。静态读取路径包括 PEB、模块头、导出名称与序号表；在没有回退的路径上不调用 `GetProcAddress`，但仍可能因转发器或其它调用进入 `FindReference`/`xGetLibAddress` 并触发 `LoadLibraryA`。

## 3. pe_to_shellcode：CRC-32 校验和定位

### 3.1 `calc_checksum`（peb_lookup.h:25–43）

```cpp
25: template<typename CHAR_TYPE>
26: inline DWORD calc_checksum(CHAR_TYPE* curr_name, bool case_sensitive)
28:     DWORD crc = 0xFFFFFFFF;
30:     for (k = 0; curr_name[k] != 0; k++) {
31:         CHAR_TYPE ch = curr_name[k];
32:         if (!case_sensitive) {
33:             ch = (ch <= 'Z' && ch >= 'A') ? (ch - 'A') + 'a' : ch;
34:         }
35:         for (size_t j = 0; j < 8; j++) {
36:             DWORD b = (ch ^ crc) & 1;
37:             crc >>= 1;
38:             if (b) crc = crc ^ 0xEDB88320;
39:             ch >>= 1;
40:         }
41:     }
42:     return ~crc;
43: }
```

- 标准反射 CRC-32（多项式 0xEDB88320、初值全 1、末取反），每字符固定 8 轮。
- 模板同时用于 `WCHAR* BaseDllName` 与 `LPSTR` 函数名。对 `WCHAR` 而言，8 轮只移出低 8 位，高位不参与；因此对 ASCII 宽字符模块名，其结果等于对相应 ASCII 字节序列（无额外零字节）的 CRC，与窄字符串函数名的计算一致。这一细节决定校验和常量只在该实现内部自洽。
- `case_sensitive=false` 仅在 `[A-Z]` 范围折叠大小写，然后按 8 位处理；函数名分支传 `true`，区分大小写。

### 3.2 `get_module_by_checksum` 与 `get_func_by_checksum`（45–106）

```cpp
55:     LIST_ENTRY *head = &ldr->InMemoryOrderModuleList;
56:     for(LIST_ENTRY *current = head->Flink; current != head; current = current->Flink){
57:         LDR_DATA_TABLE_ENTRY1* entry = CONTAINING_RECORD(current, LDR_DATA_TABLE_ENTRY1, InMemoryOrderLinks);
58:         if (!entry || !entry->DllBase) break;
60:         WCHAR* curr_name = entry->BaseDllName.Buffer;
61:         if (!curr_name) continue;
63:         DWORD curr_crc = calc_checksum(curr_name, false);
64:         if (curr_crc == checksum) return entry->DllBase;
68:     }
69:     return nullptr;
84:     DWORD expAddr = exportsDir->VirtualAddress;
85:     IMAGE_EXPORT_DIRECTORY* exp = (IMAGE_EXPORT_DIRECTORY*)(expAddr + (ULONG_PTR)module);
86:     SIZE_T namesCount = exp->NumberOfNames;
88:     DWORD funcsListRVA = exp->AddressOfFunctions;
89:     DWORD funcNamesListRVA = exp->AddressOfNames;
90:     DWORD namesOrdsListRVA = exp->AddressOfNameOrdinals;
93:     for (SIZE_T i = 0; i < namesCount; i++) {
94:         DWORD* nameRVA = (DWORD*)(funcNamesListRVA + (BYTE*)module + i * sizeof(DWORD));
95:         WORD* nameIndex = (WORD*)(namesOrdsListRVA + (BYTE*)module + i * sizeof(WORD));
96:         DWORD* funcRVA = (DWORD*)(funcsListRVA + (BYTE*)module + (*nameIndex) * sizeof(DWORD));
98:         LPSTR curr_name = (LPSTR)(*nameRVA + (BYTE*)module);
99:         DWORD curr_crc = calc_checksum(curr_name, true);
100:        if (curr_crc == checksum) {
102:            return (BYTE*)module + (*funcRVA);
104:    }
105:    return nullptr;
```

- 45–70：按 `InMemoryOrderModuleList` 从链表头绕回为止遍历，用 `CONTAINING_RECORD` 把链表节点还原为 `LDR_DATA_TABLE_ENTRY1`，以 `BaseDllName.Buffer` 计算不区分大小写的 CRC 比对。未检查模块数量，遇 `DllBase==0` 直接 `break`。
- 72–106：先检查 DOS `e_magic`、取导出目录、数量为零返回空；随后对 `NumberOfNames` 个名称逐项取名称 RVA、名称序号、函数 RVA，按区分大小写的 CRC 匹配后返回 `module + *funcRVA`。
- 显著差异：该函数未判断返回值是否落在导出目录区间（即转发器字符串）。若命中的导出是转发器，返回的是模块内指向 ASCII `DLL.API` 的地址而不是解析后的函数地址；调用它会导致跳到不可执行的数据。对 `LoadLibraryA`/`GetProcAddress` 这类常驻导出，是否碰到转发器取决于具体系统版本模块布局，属于运行时前提，静态阅读未在本机验证。

## 4. 与 pefile 的静态解析对照

- pefile 的 `parse_export_directory`（[pefile.py:5492–5751](../上游原文/pefile/pefile.py#L5492-L5751)）同样从三数组读出名称、序号与函数 RVA，但先约束每个数组读取长度到文件末尾或数量上限，并在地址落入导出目录区间时记录 `forwarder_str` 与 `forwarder_offset`，而不是把它当函数指针。
- pefile 还处理名称与序号不一致、`forwarded_only` 过滤、损坏条目的容忍计数等报告性输出；Donut 与 peb_lookup 只关心快速返回可调用地址，不做这些防御。
- Donut 支持名称/序号/哈希三种路径并处理转发器；peb_lookup 支持按校验和定位模块与函数，未处理转发器。
- 规范说明转发器字符串落在导出目录区间的语义（[pe-format.md:1523–1630](../上游原文/microsoft-win32/desktop-src/Debug/pe-format.md#L1523-L1630)），并指出导出目录的 `Name` 是 DLL 名称字符串 RVA。

## 5. 静态检测要点

- 三种解析的可见内存读模式都包含 PEB 模块链、模块 DOS/NT 头、导出目录三数组与名称字符串；其中 Donut 名称分支用 `_strcmp` 线性逆序，peb_lookup 用 CRC 线性正序，pefile 离线静态读文件。
- 预期推理：PDB/导出读取本身无独立系统调用事件，常见终端遥测难以单靠“读取导出表”区分正常解析与自定义解析；可结合无常规 `LoadLibrary` 的模块句柄、IAT 被改写、PEB 访问等上下文。
- 来源报告/静态事实：Donut `FindReference` 和 `xGetProcAddressByHash` 可能回退到 `LoadLibraryA`/`GetProcAddress`；peb_lookup 的模块/函数查找从已加载模块读取，不调用 `GetProcAddress`。本机未运行任何调用序列，未验证 EDR 可见性。

## 6. 出处与许可

- [TheWover/donut](https://github.com/TheWover/donut)，提交 `47758d787209dd1744f58c140102ac91b649df16`，BSD 3-Clause，取得日期 2026-12-20。
- [hasherezade/pe_to_shellcode](https://github.com/hasherezade/pe_to_shellcode)，提交 `49ba145dac7761c63563617db8d54cde39e4149d`，BSD 2-Clause，取得日期 2026-12-20。
- [erocarrera/pefile](https://github.com/erocarrera/pefile)，提交 `a69af8e7e7474232b70416909fd6bc6a40207df7`，MIT，取得日期 2026-12-20。
- [MicrosoftDocs/win32](https://github.com/MicrosoftDocs/win32)，提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`，CC BY 4.0，取得日期 2026-12-20。
