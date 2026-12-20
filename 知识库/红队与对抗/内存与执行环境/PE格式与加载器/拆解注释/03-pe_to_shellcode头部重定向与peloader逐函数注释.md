# 拆解注释 03：pe_to_shellcode 头部重定向与 loader_v2 逐函数注释

对象为 [pe2shc/main.cpp](../上游原文/pe_to_shellcode/pe2shc/main.cpp)、[loader_v2/peloader.h](../上游原文/pe_to_shellcode/loader_v2/peloader.h)、[loader_v2/peloader.cpp](../上游原文/pe_to_shellcode/loader_v2/peloader.cpp)。本文摘录关键源码并附中文注释，行号保持归档原样。STUB32/STUB64 二进制资源与 peconv 子模块未归档，涉及资源内部实现的内容只按上游 README 和可见文本标注。静态阅读，本机无实测。

## 1. `overwrite_hdr`：在 PE 头写入重定向入口（main.cpp:10–77）

```cpp
10: bool overwrite_hdr(BYTE *my_exe, size_t exe_size, DWORD raw, bool is64b)
11: {
12: 	const size_t value_pos = 8;
13: 	size_t redir_size = 0;
14: 	BYTE* redir_code = nullptr;
16: 	BYTE redir_code32_64[] = "\x4D" //dec ebp
...
20: 		"\xE8\x00\x00\x00\x00" //call <next_line>
21: 		"\x5B" // pop ebx
22: 		"\x48\x83\xEB\x09" // sub ebx,9
...
24: 		"\x48\x81\xC3" // add ebx,
25: 		"\x59\x04\x00\x00" // value
26: 		"\xFF\xD3" // call ebx
27: 		"\xc3"; // ret
29: 	BYTE redir_code32[] = "\x4D" //dec ebp
...
33: 		"\xE8\x00\x00\x00\x00" //call <next_line>
34: 		"\x58" // pop eax
35: 		"\x83\xE8\x09" // sub eax,9
...
37: 		"\x05" // add eax,
38: 		"\x59\x04\x00\x00" // value
39: 		"\xFF\xD0" // call eax
40: 		"\xc3"; // ret
42: 	BYTE redir_code64[] = "\x4D\x5A" //pop r10
43: 		"\x45\x52" //push r10
44: 		"\xE8\x00\x00\x00\x00" //call <next_line>
45: 		"\x59" // pop rcx
46: 		"\x48\x83\xE9\x09" // sub rcx,9 (rcx -> Image Base)
47: 		"\x48\x8B\xC1" // mov rax,rcx 
48: 		"\x48\x05" // add eax,
49: 		"\x59\x04\x00\x00" // value
50: 		"\xFF\xD0" // call eax
51: 		"\xc3"; // ret
53: #ifdef OLD_LOADER
54: 	redir_code = redir_code32_64;
...
56: #else
57: 	redir_code = redir_code32;
...
60: 	if (is64b) {
61: 		redir_code = redir_code64;
...
65: 	if (!redir_code) return false;
66: 	if (redir_size > MAX_REDIR_SIZE) {
67: 		std::cerr << "The selected redir stub exceed the maximal size: " << std::dec << MAX_REDIR_SIZE << "\n";
68: 		return false;
69: 	}
70: 	size_t offset = redir_size - value_pos;
71: 	memcpy(redir_code + offset, &raw, sizeof(DWORD));
73: 	min_hdr_t* my_hdr = (min_hdr_t*)my_exe;
74: 	memcpy(my_hdr->redir, redir_code, redir_size);
75: 	my_hdr->load_status = LDS_CLEAN;
76: 	return true;
77: }
```

- 16–51：三份重定向桩（`redir_code32_64` 是 `OLD_LOADER` 下的旧合并版，默认构建取 `redir_code32` 或 `redir_code64`）。前 4 字节在 x86/x64 上被当指令或 REX 前缀消费，同时拼成 DOS 魔数 `MZ` + “ER”，使文件仍以 `MZ` 开头。桩用 `call $+5` 取指令指针，再 `sub` 9 得映像基址，取基址处保存的返回地址，将其加 `raw` 作为追加段入口，最后 `call` 并 `ret`。
- 12、70–71：`value_pos = 8` 是桩中立即数相对桩尾的位置；用 `redir_size - value_pos` 定位立即数并写入 4 字节 `raw`。这里写入的是源码局部字节数组，之后才复制到头里。
- 66–69：检查桩大小不超过 [peloader.h](../上游原文/pe_to_shellcode/loader_v2/peloader.h#L4) 的 `MAX_REDIR_SIZE`（32）。
- 73–75：`min_hdr_t` 覆盖 PE 起始 33 字节（`redir[32] + load_status`），状态初始化为 `LDS_CLEAN`（0）。由于该结构与 PE 的 `e_lfanew`（偏移 0x3c）不重叠，原有 DOS/NT 头布局得以保留；`exe_size` 参数在本函数体内未使用。

## 2. `shellcodify`：合入 PE 与追加段（main.cpp:79–102）

```cpp
79: BYTE* shellcodify(BYTE *my_exe, size_t exe_size, size_t &out_size, bool is64b)
80: {
83: 	int res_id = is64b ? STUB64 : STUB32;
84: 	BYTE *stub = peconv::load_resource_data(stub_size, res_id);
85: 	if (!stub) {
86: 		std::cerr << "[ERROR] Stub not loaded" << std::endl;
87: 		return nullptr;
88: 	}
89: 	size_t ext_size = exe_size + stub_size;
90: 	BYTE *ext_buf = peconv::alloc_aligned(ext_size, PAGE_READWRITE);
94: 	memcpy(ext_buf, my_exe, exe_size);
95: 	memcpy(ext_buf + exe_size, stub, stub_size);
97: 	DWORD raw_addr = exe_size;
98: 	overwrite_hdr(ext_buf, ext_size, raw_addr, is64b);
100: 	out_size = ext_size;
101: 	return ext_buf;
102: }
```

- 83–88：32/64 位分别从资源 ID `STUB32`/`STUB64` 读取追加段；资源读取来自 peconv。资源缺失时打印 `[ERROR] Stub not loaded` 并返回空指针。
- 89–95：分配 `exe_size + stub_size` 的可读可写对齐缓冲，前段是原 PE，尾部追加 stub；`raw_addr` 即原 PE 长度。
- 98–100：把头重定向到 `exe_size`，使从头执行时跳到追加段；返回 `ext_size`。补充：`main` 在写输出前经 `dump_pe(..., PE_DUMP_REALIGN)`（233–236 行附近注释）做重排，使输出节数据的 `raw` 与 `virtual` 对齐，从而装入时无需 remap。上述 STUB 资源本体未随仓库文本归档，内部指令不在此断言。

## 3. `min_hdr_t` 与状态机（peloader.h:4–14；peloader.cpp:136–212）

```cpp
4: #define MAX_REDIR_SIZE 32
6: #define LDS_CLEAN 0
7: #define LDS_LOADED 1
8: #define LDS_RUN 2
9: #define LDS_ATTACHED 3
11: typedef struct _min_hdr {
12: 	BYTE redir[MAX_REDIR_SIZE];
13: 	BYTE load_status;
14: } min_hdr_t;
```

状态转换可画成：`CLEAN → (重定位/导入/TLS) → LOADED → RUN → (DLL 入口成功) ATTACHED`；`ATTACHED → (DLL DETACH 成功) RUN`；`RUN` 再次进入直接返回 `ERROR_ALREADY_INITIALIZED`。以下为 `main` 主体。

```cpp
136: int __stdcall main(void *module_base)
137: {
138:     t_mini_iat iat;
139:     if (!init_iat(iat)) {
140:         return (-1);
141:     }
142:     IMAGE_DOS_HEADER* mz = (IMAGE_DOS_HEADER*)module_base;
143:     if (mz->e_magic != IMAGE_DOS_SIGNATURE) {
144:         return (-2);
145:     }
146:     IMAGE_NT_HEADERS* pe = (IMAGE_NT_HEADERS*)(mz->e_lfanew + (ULONG_PTR)module_base);
147:     if (pe->Signature != IMAGE_NT_SIGNATURE) {
148:         return (-2);
149:     }
151:     min_hdr_t* my_hdr = (min_hdr_t*)module_base;
152:     if (my_hdr->load_status == LDS_RUN) {
154:         return ERROR_ALREADY_INITIALIZED;
155:     }
156:     if (my_hdr->load_status == LDS_ATTACHED) {
157:         if ((pe->FileHeader.Characteristics & IMAGE_FILE_DLL) == 0) {
159:             return ERROR_ALREADY_INITIALIZED;
160:         }
161:         DWORD ep_rva = pe->OptionalHeader.AddressOfEntryPoint;
162:         ULONG_PTR ep_va = (ULONG_PTR)module_base + ep_rva;
163:         BOOL(WINAPI * my_DllMain)(HINSTANCE, DWORD, LPVOID)
164:             = (BOOL(WINAPI*)(HINSTANCE, DWORD, LPVOID)) ep_va;
165:         BOOL is_ok = my_DllMain((HINSTANCE)module_base, DLL_PROCESS_DETACH, 0);
166:         if (is_ok) {
168:             my_hdr->load_status = LDS_RUN;
169:         }
170:         return is_ok;
171:     }
172:     if (my_hdr->load_status == LDS_CLEAN) {
173:         IMAGE_DATA_DIRECTORY& relocDir = pe->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_BASERELOC];
174:         if (!relocDir.VirtualAddress) {
175:             return (-3);
176:         }
177:         const ULONG_PTR oldBase = pe->OptionalHeader.ImageBase;
178:         if (!relocate(relocDir, (BYTE*)module_base, oldBase)) {
179:             return (-4);
180:         }
181:         IMAGE_DATA_DIRECTORY& importDir = pe->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
182:         if (importDir.VirtualAddress) {
183:             if (!load_imports(iat, importDir, (BYTE*)module_base)) {
184:                 return (-5);
185:             }
186:         }
187:         IMAGE_DATA_DIRECTORY& tlsDir = pe->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_TLS];
188:         if (tlsDir.VirtualAddress) {
189:             run_tls_callbacks(tlsDir, (BYTE*)module_base);
190:         }
191:     }
192:     my_hdr->load_status = LDS_LOADED;
194:     DWORD ep_rva = pe->OptionalHeader.AddressOfEntryPoint;
195:     ULONG_PTR ep_va = (ULONG_PTR)module_base + ep_rva;
198:     my_hdr->load_status = LDS_RUN;
199:     if (pe->FileHeader.Characteristics & IMAGE_FILE_DLL) {
202:         is_ok = my_DllMain((HINSTANCE)module_base, DLL_PROCESS_ATTACH, 0);
203:         if (is_ok) {
204:             my_hdr->load_status = LDS_ATTACHED;
205:         }
206:     }
207:     else {
208:         int(*my_main)() = (int(*)()) (ep_va);
209:         is_ok = my_main();
210:     }
211:     return is_ok;
212: }
```

- 138–149：先 `init_iat` 解析三个引导函数（见下节），随后校验 `MZ` 与 NT 签名，错误返回 -1/-2。注意这发生在读取 `min_hdr_t` 状态之前，重定位尚未做。
- 151–171：`RUN` 直接返回已初始化错误；`ATTACHED` 仅允许 DLL，以 `DLL_PROCESS_DETACH` 调入口，成功则回 `RUN`；入口通过 `module_base + AddressOfEntryPoint` 计算，未按重定位表改入口地址（入口为 RVA，基址实时相加）。
- 172–191：仅 `CLEAN` 状态执行加载三步——重定位目录缺失返回 -3；`relocate` 失败 -4；有导入目录则 `load_imports` 失败 -5；TLS 回调失败信号未用返回值接收（`run_tls_callbacks` 恒返回 true）。
- 192–211：统一置 `LOADED` 后计算入口；先把状态置 `RUN` 再调用入口，DLL 返回真置 `ATTACHED`，EXE 当 `int main()` 调用。若 EXE 入口返回后再进入，`RUN` 分支阻止重复执行；若 DLL 的 `DllMain` 返回假，状态保持 `RUN`，同样阻止再次 `DLL_PROCESS_ATTACH`。

## 4. `init_iat`、`relocate`、`load_imports`、`run_tls_callbacks`

### 4.1 `init_iat`（31–50 行）

```cpp
31: bool init_iat(t_mini_iat &iat)
32: {
33:     LPVOID base = get_module_by_checksum(CRC_kernel32);
34:     if (!base) {
35:         return false;
36:     }
38:     LPVOID load_lib = get_func_by_checksum((HMODULE)base, CRC_LoadLibraryA);
...
42:     LPVOID get_proc = get_func_by_checksum((HMODULE)base, CRC_GetProcAddress);
...
47:     iat._LoadLibraryA = reinterpret_cast<decltype(&LoadLibraryA)>(load_lib);
48:     iat._GetProcAddress = reinterpret_cast<decltype(&GetProcAddress)>(get_proc);
49:     return true;
50: }
```

- 用 [peb_lookup.h](../上游原文/pe_to_shellcode/loader_v2/peb_lookup.h) 的 CRC 校验和先在 PEB 模块链中定位 `kernel32`，再在它的导出表定位 `LoadLibraryA`/`GetProcAddress`，存入迷你 IAT。不调用 Windows 的 `GetProcAddress` 来解析这两个引导函数，因此入口早期不经过常规名字 API 调用。

### 4.2 `relocate`（52–78 行）

```cpp
52: bool relocate(IMAGE_DATA_DIRECTORY& relocationsDirectory, BYTE* image, FIELD_PTR oldBase)
54:     PIMAGE_BASE_RELOCATION ProcessBReloc = (PIMAGE_BASE_RELOCATION)(relocationsDirectory.VirtualAddress + (FIELD_PTR)image);
56:     while (ProcessBReloc->VirtualAddress != 0)
58:         const DWORD page = ProcessBReloc->VirtualAddress;
59:         if (ProcessBReloc->SizeOfBlock < sizeof(IMAGE_BASE_RELOCATION)) {
60:             continue;
61:         }
62:         size_t count = (ProcessBReloc->SizeOfBlock - sizeof(IMAGE_BASE_RELOCATION)) / sizeof(WORD);
63:         BASE_RELOCATION_ENTRY* list = (BASE_RELOCATION_ENTRY*)(LPWORD)(ProcessBReloc + 1);
64:         for (size_t i = 0; i < count; i++)
66:             if (list[i].Type == 0) break;
67:             if (list[i].Type != RELOC_FIELD) return false;
70:             DWORD rva = list[i].Offset + page;
71:             PULONG_PTR p = (PULONG_PTR)((LPBYTE)image + rva);
73:             *p = ((*p) - oldBase) + (FIELD_PTR)image;
75:         ProcessBReloc = (PIMAGE_BASE_RELOCATION)((LPBYTE)ProcessBReloc + ProcessBReloc->SizeOfBlock);
77:     return true;
```

- 56 行以 `VirtualAddress != 0` 判定链表终止，不按目录 `Size` 截断；59–61 行 `SizeOfBlock` 小于头长时 `continue` 却没有推进指针，属于静态可见的无限循环风险。
- 64–68 行只接受当前位宽的 `RELOC_FIELD`（x86=3、x64=0xA），遇 `Type==0`（`ABSOLUTE` 填充）即 `break`，块中位于其后的非零项会被忽略；其它类型直接返回 false。
- 70–73 行直接按 `image + rva` 写入，未显式检查 `rva` 是否在映像内；`*p - oldBase + image` 是重定位的核心算术，异位映射会改变目标指针。

### 4.3 `load_imports`（80–115 行）

```cpp
80: bool load_imports(t_mini_iat iat, IMAGE_DATA_DIRECTORY importsDirectory, BYTE* image)
82:     PIMAGE_IMPORT_DESCRIPTOR importDescriptor = (PIMAGE_IMPORT_DESCRIPTOR)(importsDirectory.VirtualAddress + (FIELD_PTR)image);
84:     while (importDescriptor->Name != NULL)
86:         LPCSTR libraryName = (LPCSTR)((ULONG_PTR)importDescriptor->Name + (ULONG_PTR)image);
87:         HMODULE library = iat._LoadLibraryA(libraryName);
91:         thunk = (PIMAGE_THUNK_DATA)((FIELD_PTR)image + importDescriptor->FirstThunk);
93:         while (thunk->u1.AddressOfData != NULL)
97:             if (IMAGE_SNAP_BY_ORDINAL(thunk->u1.Ordinal)) {
98:                 functionName = (LPCSTR)IMAGE_ORDINAL(thunk->u1.Ordinal);
100:             else {
101:                 PIMAGE_IMPORT_BY_NAME functionByName = (PIMAGE_IMPORT_BY_NAME)((FIELD_PTR)image + thunk->u1.AddressOfData);
102:                 functionName = functionByName->Name;
104:             if (!functionName) return false;
106:             functionAddress = (FIELD_PTR)iat._GetProcAddress(library, functionName);
107:             if (!functionAddress) return false;
109:             thunk->u1.Function = functionAddress;
110:             ++thunk;
112:         importDescriptor++;
114:     return (importDescriptor > 0);
```

- 只遍历 `FirstThunk` 指向的 thunk 数组（91–110 行），不读取 `OriginalFirstThunk`；对加载时 IAT 已被绑定/改写的手工样本，看的是改写后的结果。
- 序号分支把 `IMAGE_ORDINAL` 值强转为 `LPCSTR` 传给 `GetProcAddress`（Windows 对 `lpProcName < 0x10000` 的约定），名称分支读取 `IMAGE_IMPORT_BY_NAME->Name`（Hint 占 2 字节后才是名字）。
- 任一阶段解析失败直接返回 false；最终返回值实际反映描述符循环指针是否越过起点，因循环至少进入一次才返回真，导入目录为空时循环不入，返回 false 的反向语义不影响正常非空情形。

### 4.4 `run_tls_callbacks`（117–134 行）

```cpp
117: bool run_tls_callbacks(IMAGE_DATA_DIRECTORY& tlsDir, BYTE* image)
119:     PIMAGE_TLS_DIRECTORY tls_dir = (PIMAGE_TLS_DIRECTORY)(tlsDir.VirtualAddress + (FIELD_PTR)image);
120:     FIELD_PTR *callbacks_ptr = (FIELD_PTR*) tls_dir->AddressOfCallBacks; // this is VA...
121:     if (!callbacks_ptr) return true;
123:     while (callbacks_ptr != nullptr) {
124:         FIELD_PTR callback_va = *callbacks_ptr;
125:         if (!callback_va) break;
127:         void(NTAPI * callback_func)(PVOID DllHandle, DWORD dwReason, PVOID) 
128:             = (void(NTAPI*)(PVOID, DWORD, PVOID)) callback_va;
129:         callback_func(image, DLL_PROCESS_ATTACH, NULL);
131:         callbacks_ptr++;
134:     return true;
```

- `AddressOfCallBacks` 是绝对 VA，已在 `relocate` 中修正，所以代码直接解引用为指针数组，不按 RVA 转基址。
- 以 `DLL_PROCESS_ATTACH` 逐项调用到空指针为止；只覆盖进程附加一次，不处理线程附加/分离或进程退出。

## 5. 上游 README 的限制声明与未归档物的边界

上游 [README](../上游原文/pe_to_shellcode/README.md) 写明支持 relocation、imports 与 TLS 回调（入口前调用一次），并列出 exceptions、Delay Load Imports、MUI 未支持；这与源码中无延迟导入分支、无异常目录登记、无资源本地化处理相符。STUB32/STUB64 二进制与 peconv 模块未随本目录归档，因此从 `pe2shc/main.cpp` 到实际追加段的编译/链接细节、资源内是否直接包含上述 `peloader.cpp` 的编译结果，需要上游构建环境或产物核对；本文只对可见文本作静态结论。

## 6. 出处与许可

- [hasherezade/pe_to_shellcode](https://github.com/hasherezade/pe_to_shellcode)，提交 `49ba145dac7761c63563617db8d54cde39e4149d`，BSD 2-Clause，取得日期 2026-12-20。
