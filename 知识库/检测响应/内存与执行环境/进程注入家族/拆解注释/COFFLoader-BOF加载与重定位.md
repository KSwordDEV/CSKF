# COFFLoader：BOF 的加载、重定位与符号解析——逐段拆解

- 上游位置：`COFFLoader/`，<https://github.com/trustedsec/COFFLoader> 提交 `edfa7639a137bee639e535732a1aa67cc2b33549`，许可 BSD 风格（`COFFLoader/LICENSE.txt`，TrustedSec 2020），取得日期 2026-12-21。
- 对应原文：[上游原文/COFFLoader/COFFLoader.c](../上游原文/COFFLoader/COFFLoader.c)（672 行）、[上游原文/COFFLoader/beacon.h](../上游原文/COFFLoader/beacon.h)、[上游原文/COFFLoader/COFFLoader.h](../上游原文/COFFLoader/COFFLoader.h)、[上游原文/COFFLoader/beacon_compatibility.c](../上游原文/COFFLoader/beacon_compatibility.c)、[上游原文/COFFLoader/test.c](../上游原文/COFFLoader/test.c)。
- 代码围栏为上游节选，行号指原文行号。本库未编译、未运行。

## 1. BOF 是什么、COFFLoader 做了什么

BOF（Beacon Object File）是 Cobalt Strike 体系的“小型 COFF 目标文件 + 入口函数 + 参数缓冲”的进程内执行格式：BOF 字节是被编译成 COFF `.obj` 的代码与数据（没有链接），由一个在 Beacon 进程内的加载器（`COFFLoader`）负责：为每个节分配可执行内存、把节数据拷进去、按 COFF 重定位表修正引用、解析外部符号（Beacon 内建 API 如 `BeaconPrintf`、`BeaconDataParse` 以及少量 Windows API）、找到入口函数并以 `(char *argumentdata, int argumentSize)` 调用。它不发网络、不写盘，整个 BOF 在调用者进程内运行——这是它与“注入”类技术最大的区别：**不跨进程，只做进程内代码装载**。

`COFFLoader.c` 是 `RunCOFF` 的独立实现，并提供 `COFF_STANDALONE` 的 `main`（`:630-670`）用于命令行：`argv[1]` 函数名、`argv[2]` COFF 文件、`argv[3]` 十六进制参数。

## 2. 内建符号表与 `process_symbol`（`:120-176`）

```c
// 原文：上游原文/COFFLoader/COFFLoader.c:120-176（节选）
void* process_symbol(char *symbol) {
    // 【注】内建函数表（L131-156）：Beacon 兼容 API 与少数 Windows API
    //   "__C_specific_handler" -> (L135-139) 交给 MSVC 的异常处理例程（x64 SEH 需要）
    //   "BeaconPrintf" / "BeaconDataParse" / "BeaconDataExtract" / "BeaconDataInt" / "BeaconDataShort"
    //   / "BeaconDataLength" / "BeaconDataStore" / "BeaconFormatAlloc" / "BeaconFormatPrintf"
    //   / "BeaconFormatToString" / "BeaconFormatFree" / "BeaconFormatInt" / "BeaconOutput"
    //   / "BeaconGetOutputData" / "BeaconIsAdmin" / "BeaconAddValue" / "BeaconGetValue" / "BeaconRemoveValue"
    //   / "BeaconInformation" / "BeaconErrorString" / "BeaconUtf16String" / "BeaconUtf8String"
    //   / "BeaconInputData" / "BeaconUseToken" / "BeaconRevertToken" / "BeaconIsAdmin"
    //   -> beacon_compatibility.c 的实现
    // 【注】L158-166："lib$func@N" 形式的名字被拆成 DLL 名与函数名（用于显式导入）
    //   LoadLibraryA(lib) + GetProcAddress(h, func) 返回地址（L169-171）
    return NULL;   // 【注】找不到则返回 NULL，由调用方把 retcode 置 1
}
```

`beacon_compatibility.c` 把 `Beacon*` 系列符号映射到加载器的内部状态（输出缓冲、数据解析状态机、格式缓冲），而 `beacon.h` 用 `DECLSPEC_IMPORT` 声明它们，使 BOF 在编译期把它们当外部符号。`__C_specific_handler` 的出现说明 x64 BOF 可能使用 SEH/`__try`，每个 BOF 的异常处理都要落到这个内建符号上。

## 3. `RunCOFF` 主流程（`:191-627`）

```c
// 原文：上游原文/COFFLoader/COFFLoader.c:191-226（节选）
int RunCOFF(char *functionname, const char *coff_data, size_t coff_size, char *argumentdata, int argumentSize) {
    // 【注】校验 COFF 头：Machine 为 AMD64 或 I386（L200-226），
    //      检查节数/符号表/字符串表指针是否在 coff_size 范围内；不合规 return retcode。
```

### 3.1 节分配与拷贝（`:285-333`）

```c
// 原文：上游原文/COFFLoader/COFFLoader.c:285-333（节选）
for (i = 0; i < coff_header->NumberOfSections; i++) {
    PIMAGE_SECTION_HEADER section = &sections[i];
    // 【注】每个节：VirtualAlloc(NULL, SizeOfRawData, MEM_COMMIT|MEM_RESERVE, PAGE_EXECUTE_READWRITE)（L305）
    //   —— 全部节统一 RWX，不做 .text/.data 区分
    memcpy(sectionMapping[i], coff_data + section->PointerToRawData, section->SizeOfRawData); // 【注】节原始字节拷入
}
functionMapping = VirtualAlloc(NULL, sizeof(void*) * num_symbols, ...); // 【注】L326-333 外部符号地址表
```

节全部 RWX 是 BOF 加载的常见特征：加载器无法（也不会）按节特征页对齐，因为 COFF 节本身是任意对齐的原始字节，不是 PE 节。节数据紧挨着拷贝，所以 BOF 的一条 `jmp` 走远一点就可能踩到未分配内存——BOF 作者需自己用 `goto`/内联汇编控制范围。

### 3.2 重定位与符号解析（`:337-533`）

```c
// 原文：上游原文/COFFLoader/COFFLoader.c:337-408（节选）
for each section {
    reloc = (PIMAGE_RELOC)(coff_data + section->PointerToRelocations);   // 【注】L340
    for (i = 0; i < section->NumberOfRelocations; i++, reloc++) {
        // 【注】L347-369 取符号名：长名（first.value[0]==0）走字符串表，短名是 8 字节内联名；
        //      短名 8 字节无 NUL 时 strncpy_s 到 symbol_shortname_buffer（L358-366）
        if (symbol->SectionNumber > 0) {            // 【注】已定义符号（节内）：L378-382
            funcptrlocation = (uint8_t*)sectionMapping[symbol->SectionNumber - 1] + symbol->Value;
        } else if (symbol->Value == 0) {            // 【注】外部 undefined 符号：L383-391
            funcptrlocation = process_symbol(name);
            if (!funcptrlocation) { retcode = 1; goto cleanup; }      // 【注】L387-391 解析失败立即失败
            functionMapping[functionMappingCount] = funcptrlocation; // 【注】L394 记入表（供清理）
            funcptrlocation = &functionMapping[functionMappingCount]; // 【注】L398 重定位指向表项
            functionMappingCount++;                                   // 【注】L401
        } else { retcode = 1; goto cleanup; }     // 【注】L406-407 其余 undefined 视为错误
```

外部符号地址不是直接写入重定位位点，而是**间接**写入：先放到 `functionMapping[k]`，让重定位位点指向这个表项。这样做的原因：重定位的目标位点大小有限（见下），而表项是固定 8 字节指针；但更关键的是 BOF 的 `Beacon*` 调用通常通过 `call qword ptr [rip+off]` 之类的间接引用，位点上存的是“指向函数指针的地址”。这也要求调用方（加载器）事先知道哪些符号是“函数表项”。

```c
// 原文：上游原文/COFFLoader/COFFLoader.c:413-529（节选：x64 重定位）
switch (reloc->Type) {
    case IMAGE_REL_AMD64_ADDR64:  // 【注】L413-419 64 位绝对地址：*(uint64_t*)loc += (uint64_t)target
    case IMAGE_REL_AMD64_ADDR32NB: // 【注】L421-435 32 位 RVA；结果 > 0xffffffff 则失败退出
    case IMAGE_REL_AMD64_REL32:   // 【注】L438-451 32 位相对：target - (loc + 4)；差超出 UINT_MAX 时 goto cleanup（注意：此处未设 retcode=1，L443-446）
    case IMAGE_REL_AMD64_REL32_1 .. REL32_5: // 【注】L452-529 分别按 loc+4+1 .. loc+4+5 计算
}
```

x86 分支只有 `DIR32`（`:536-543`）与 `REL32`（`:544-551`）。未知类型仅 `DEBUG_PRINT`（`:531-533`）并继续；例如 COMDAT/`SECREL`/`SECTION` 类重定位不支持。注意 `IMAGE_REL_AMD64_REL32` 的越界分支（`:443-446`）只 `goto cleanup` 而没有设置 `retcode = 1`，与其它分支不一致——是一个可被利用的逻辑瑕疵（返回 0，调用方以为成功）。

### 3.3 入口查找与调用（`:580-596`）

```c
// 原文：上游原文/COFFLoader/COFFLoader.c:580-596（节选）
for (tempcounter = 0; tempcounter < coff_header->NumberOfSymbols; tempcounter++) {
    if (!strcmp(coff_sym_ptr[tempcounter].first.Name, entryfuncname)) {   // 【注】符号名匹配入口函数
        foo = (void(*)(char*, unsigned long))(sectionMapping[SectionNumber - 1] + Value); // 【注】L589
        foo((char*)argumentdata, argumentSize);                            // 【注】L593 以 param 缓冲调用
    }
}
```

入口函数可以是任意 `void entry(char*, int)`。`argumentdata` 通常不是 C 字符串而是 Beacon 的打包格式（大小前缀的打包参数），由 `BeaconDataParse` 系列解析。若找不到入口名，循环结束后直接进 `cleanup`，返回 0（不报错）——调用方需自行确认函数确实执行了。

### 3.4 清理（`:601-626`）

```c
// 原文：上游原文/COFFLoader/COFFLoader.c:601-626（节选）
cleanup:
    for (i = 0; i < num_sections; i++) VirtualFree(sectionMapping[i], 0, MEM_RELEASE); // 【注】L605 逐节释放
    free(sectionMapping);                                                               // 【注】L608
    if (functionMapping) VirtualFree(functionMapping, 0, MEM_RELEASE);                  // 【注】L618
    free(entryfuncname);                                                                // 【注】L621-623
    return retcode;                                                                     // 【注】L626
```

清理只在 `RunCOFF` 返回时发生，也就是 BOF 全部同步执行完毕之后。若 BOF 里起线程或注册了回调，节内存会在 BOF 继续运行时被释放——BOF 作者必须自己 `BeaconOutput`/`BeaconFormat*` 或阻塞到任务完成。

## 4. 单机入口（`:630-670`）

```c
// 原文：上游原文/COFFLoader/COFFLoader.c:630-670（节选）
// 【注】COFF_STANDALONE 下 main：argv[1]=函数名，argv[2]=COFF 文件路径，argv[3]=hex 字符串参数
// 【注】L652 调 RunCOFF；L656-659 用 BeaconGetOutputData 取输出并打印
```

这段说明 `COFFLoader` 既能被 Beacon 调用，也能作为独立 exe 加载 BOF（后者就是“不注入也能跑 BOF”的本地加载方式）。

## 5. 与其他上游的横向对照

| 维度 | COFFLoader（BOF） | sRDI / ReflectiveDLLInjection | donut |
| --- | --- | --- | --- |
| 输入 | COFF `.obj`（未链接） | 完整 PE DLL | 完整 PE / .NET / 脚本 |
| 内存模型 | 每节独立 `VirtualAlloc` RWX、无 PE 头 | 单一 `VirtualAlloc(SizeOfImage)` | 实例块 + 运行模块 |
| 重定位 | 手写 COFF 重定位 + 外部符号表 | PE 基址重定位 | 由内部 RunPE/CLR 处理 |
| 入口 | 按符号名找任意 `entry(char*,int)` | `DllMain` 或导出哈希 | 类型分派（EXE/DLL/scripts） |
| 是否跨进程 | 否（进程内） | 取决于注入方式 | 取决于注入方式 |
| 主要检测点 | 单进程内 RWX 节 + 大量 `VirtualAlloc` + `Beacon*` 行为 | 私有可执行内存 + `LoadLibraryA` 时机 | CLR 装配加载无路径、AMSI/WLDP/ETW patch |

## 6. 检测视角与易错点

- **强特征**：同一进程短时间大量小 `VirtualAlloc(PAGE_EXECUTE_READWRITE)`（每个节一块）、紧接着内存写入 + 立即执行；`Beacon*` API 无对应文件导入表（通过外部符号表间接解析）；`LoadLibraryA`/`GetProcAddress` 由 COFF 内 `lib$func@1` 形式的 import 触发；`BeaconGetOutputData` 之类的输出缓冲调用。
- **易错点**：不支持 COMDAT/`SECREL` 等重定位；外部符号解析失败即整单失败（`retcode=1`）；`REL32` 越界分支不设 `retcode`；节 RWX 导致 CFG/CIG 下可能被拦截；入口找不到时静默返回 0；BOF 异步工作时可能访问已释放的节内存；x86/x64 由 `Machine` 决定，必须匹配加载器位宽（`RunCOFF` 按 `Machine` 校验）。
