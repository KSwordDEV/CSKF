# 拆解注释 02：Donut RunPE 内存加载链逐段注释

对象：[donut/loader/inmem_pe.c](../上游原文/donut/loader/inmem_pe.c) 的 `VOID RunPE(PDONUT_INSTANCE inst, PDONUT_MODULE mod)`（57–619 行）。本文按执行阶段摘录原始代码并加中文注释；摘录保留源码行号，省略号表示中间未展示的日志/语句，原文内容未改。调用方、DONUT_INSTANCE 字段定义在相邻专题已归档的 loader.c / include/donut.h 中，本目录可参见 [include/pe.h](../上游原文/donut/include/pe.h) 与 [loader/peb.c](../上游原文/donut/loader/peb.c)。所有结论均来自静态阅读，未运行加载器，本机无实测。

## 0. 入口前提与兼容性检查

```c
 99:     base = mod->data;
100:     dos  = (PIMAGE_DOS_HEADER)base;
101:     nt   = RVA2VA(PIMAGE_NT_HEADERS, base, dos->e_lfanew);
104:     host    = inst->api.GetModuleHandle(NULL);
105:     doshost = (PIMAGE_DOS_HEADER)host;
106:     nthost  = RVA2VA(PIMAGE_NT_HEADERS, host, doshost->e_lfanew);
108:     if (nt->FileHeader.Machine != nthost->FileHeader.Machine) {
111: 		  if ((nt->FileHeader.Machine == IMAGE_FILE_MACHINE_I386 && nthost->FileHeader.Machine == IMAGE_FILE_MACHINE_IA64)
112: 			  && !CheckForILOnly(nthost, (ULONG_PTR)host)) {
113: 			  DPRINT("Host process %08lx and file %08lx are not compatible...cannot load.",
114: 				nthost->FileHeader.Machine, nt->FileHeader.Machine);
115: 			  return;
116: 		  }
117: 	  }
```

同函数 124–131 行继续判断重定位目录：

```c
124:     // check if the binary has relocation information
125:     size = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_BASERELOC].Size;
126:     has_reloc = size == 0? FALSE : TRUE;
127:     if (!has_reloc)
128:     {
129:       DPRINT("No relocation information present, setting the base to: 0x%p", (PVOID)nt->OptionalHeader.ImageBase);
130:       cs = (PVOID)nt->OptionalHeader.ImageBase;
131:     }
```

- 99–101：模块源数据就在 `mod->data`；`RVA2VA` 用模块基址 + RVA 换算头指针，说明进入 `RunPE` 前模块已按原文件布局读入内存。
- 108–117：先比 `Machine`。通常宿主与映像同为 x86 或兼容；源码为 IA64 宿主与 I386 目标留了一个带 `CheckForILOnly` 的例外分支，若条件不满足即退出。该分支是版本/平台特定判断，静态阅读不足以推断所有平台都支持。
- 124–131：重定位目录大小为 0 时把首次 Section 视图请求地址锁在 `OptionalHeader.ImageBase`，为后续“无重定位必须装回首选基址”做准备；有重定位时 `cs` 先保持空值，由内核选择地址。

## 1. Section 创建、映射与头/节复制（119–255 行）

```c
135:     if (inst->decoy[0] == 0) {
136:       status = inst->api.NtCreateSection(&hSection, SECTION_ALL_ACCESS, 0, &liSectionSize, PAGE_EXECUTE_READWRITE, SEC_COMMIT, NULL);
139:     } else {
142:       HANDLE hDecoy = inst->api.CreateFileA(inst->decoy, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
161:         if (nt->OptionalHeader.SizeOfImage > max.u.LowPart) {
180:       status = inst->api.NtCreateSection(&hSection, SECTION_ALL_ACCESS, 0, NULL, PAGE_READONLY, SEC_IMAGE, hDecoy);
189:     status = inst->api.NtMapViewOfSection(hSection, inst->api.GetCurrentProcess(), &cs, 0, 0, 0, &viewSize, ViewUnmap, 0, PAGE_READWRITE);
192:     ntnew = RVA2VA(PIMAGE_NT_HEADERS, cs, dos->e_lfanew);
201:     if (inst->decoy[0] != 0) 
204:       inst->api.VirtualProtect(cs, viewSize, PAGE_READWRITE, &oldprot);
208:       origmod = inst->api.VirtualAlloc(NULL, nt->OptionalHeader.SizeOfHeaders, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
211:       Memcpy(origmod, cs, nt->OptionalHeader.SizeOfHeaders);
214:       Memset(cs, 0, viewSize);
223:     Memcpy(cs, base, nt->OptionalHeader.SizeOfHeaders);
229:     ntnew->OptionalHeader.ImageBase = (ULONGLONG)cs;
235:     for(i=0; i<ntnew->FileHeader.NumberOfSections; i++) {
236:       PBYTE dest = (PBYTE)cs + sh[i].VirtualAddress;
237:       PBYTE source = (PBYTE)base + sh[i].PointerToRawData;
243:       Memcpy(dest, source, sh[i].SizeOfRawData);
248:       sh[i].Misc.PhysicalAddress = (DWORD)*dest;
255:     }
```

- 135–186：`liSectionSize.QuadPart = SizeOfImage`（122 行）。常规路径创建 `SEC_COMMIT` 匿名可执行 Section；`decoy` 路径要求诱饵文件大小不小于 `SizeOfImage`，然后以 `SEC_IMAGE` 打开文件并建 Section。两种 Section 的后续映像归属不同，直接影响本地取证看到的映像类型。
- 189–199：把 Section 映进当前进程；若 `status` 非成功但等于 `0x40000003` 仍继续（NTSTATUS 兼容处理），并检查 `cs` 非空。
- 201–215：decoy 模式下先把整视图改 `PAGE_READWRITE`，把 decoy 头备份到 `origmod`，随后清零视图，以便写入目标 PE。
- 217–255：复制 `SizeOfHeaders` 头字节，改内存头的 `ImageBase` 为 `cs`（后续重定位差值 `ofs` 的来源），再按节表把磁盘 `SizeOfRawData` 复制到 `VirtualAddress`。这与 pefile 的“补零、截断”不同：它只复制原始大小，节内未初始化尾部依赖 Section 视图初值（非 decoy 为新建 Section 零页，decoy 已清零）。

## 2. 基址重定位（259–292 行）

```c
259:     ofs  = (PBYTE)cs - nt->OptionalHeader.ImageBase;
262:     if (has_reloc && ofs != 0) {
265:       rva  = ntnew->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_BASERELOC].VirtualAddress;
266:       ibr = RVA2VA(PIMAGE_BASE_RELOCATION, cs, rva);
268:       while ((PBYTE)ibr < ((PBYTE)cs + rva + size) && ibr->SizeOfBlock != 0) {
269:         list = (PIMAGE_RELOC)(ibr + 1);
271:         while ((PBYTE)list != (PBYTE)ibr + ibr->SizeOfBlock) {
273:           if (ibr->VirtualAddress + list->offset < ntnew->OptionalHeader.SizeOfImage) {
274:             PULONG_PTR address = (PULONG_PTR)((PBYTE)cs + ibr->VirtualAddress + list->offset);
275:             if (list->type == IMAGE_REL_BASED_DIR64) {
276:               *address += (ULONG_PTR)ofs;
277:             } else if (list->type == IMAGE_REL_BASED_HIGHLOW) {
278:               *address += (DWORD)(ULONG_PTR)ofs;
279:             } else if (list->type == IMAGE_REL_BASED_HIGH) {
280:               *address += HIWORD(ofs);
281:             } else if (list->type == IMAGE_REL_BASED_LOW) {
282:               *address += LOWORD(ofs);
283:             } else if (list->type != IMAGE_REL_BASED_ABSOLUTE) {
284:               DPRINT("ERROR: Unrecognized Relocation type %08lx.", list->type);
285:               goto pe_cleanup;
286:             }
287:           }
288:           list++;
289:         }
290:         ibr = (PIMAGE_RELOC)list;
291:       }
292:     }
```

- `ofs` 是“新视图地址 − 原首选基址”；`has_reloc && ofs != 0` 才动手。
- 外循环以块指针不超过 `rva + size` 且 `SizeOfBlock != 0` 为条件；内循环按 16 位 `PIMAGE_RELOC` 项踩到块尾。
- 支持 DIR64、HIGHLOW、HIGH、LOW，`ABSOLUTE` 当填充无动作，其它类型一律 `goto pe_cleanup`。
- 目标边界只用 `VirtualAddress + offset < SizeOfImage` 判定，没有检查 `SizeOfBlock` 至少 2、也没有验证块大小是否越过重定位目录尾（外循环只在下一轮头上检查）。这些是静态读数可确认的信任假设，真实畸形样本可能导致越界读或清理路径异常。
- `inmem_pe.c` 未就地支持 `IMAGE_REL_BASED_HIGHADJ`；与 pefile 的修正类型集合不同。

## 3. 普通导入与延迟导入（294–372 行）

### 3.1 普通导入

```c
294:     rva = ntnew->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT].VirtualAddress;
296:     if(rva != 0) {
302:       for (;imp->Name!=0; imp++) {
303:         name = RVA2VA(PCHAR, cs, imp->Name);
305:         dll = xGetLibAddress(inst, name);
308:         oft = RVA2VA(PIMAGE_THUNK_DATA, cs, imp->OriginalFirstThunk);
309:         ft  = RVA2VA(PIMAGE_THUNK_DATA, cs, imp->FirstThunk);
312:         for (;; oft++, ft++) {
314:           if (oft->u1.AddressOfData == 0) break;
318:             ft->u1.Function = (ULONG_PTR)xGetProcAddress(inst, dll, NULL, oft->u1.Ordinal);
321:             ibn = RVA2VA(PIMAGE_IMPORT_BY_NAME, cs, oft->u1.AddressOfData);
324:             if(mod->thread != 0) {
326:               if(IsExitAPI(inst, ibn->Name)) {
328:                 ft->u1.Function = (ULONG_PTR)inst->api.RtlExitUserThread;
329:                 continue;
332:             ft->u1.Function = (ULONG_PTR)xGetProcAddress(inst, dll, ibn->Name, 0);
333:           }
334:         }
335:       }
336:     }
```

- `xGetLibAddress` 取 DLL 句柄（内部走 PEB 遍历，回退 `LoadLibraryA`，详见注释 04）；`OriginalFirstThunk` 是名称来源，`FirstThunk` 是待填 IAT。
- 循环以 `oft->u1.AddressOfData == 0` 结束；第 315 行附近按 `IMAGE_SNAP_BY_ORDINAL` 区分序号/名称分支（摘录省略该行，见原文 315–318）。
- 线程模式（`mod->thread != 0`）下，若当前命名导入是退出相关 API（`IsExitAPI`），把 IAT 指向 Donut 实例已解析的 `RtlExitUserThread`，让入口所在线程退出时只结束线程而不是整进程。
- 该循环未对 `imp->OriginalFirstThunk` 为 0 的旧式/手工样本做回退到 `FirstThunk` 的分支；pefile 在导入解析里会做该兼容。

### 3.2 延迟导入

```c
338:     rva = ntnew->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT].VirtualAddress;
340:     if(rva != 0) {
343:       del = RVA2VA(PIMAGE_DELAYLOAD_DESCRIPTOR, cs, rva);
346:       for (;del->DllNameRVA != 0; del++) {
347:         name = RVA2VA(PCHAR, cs, del->DllNameRVA);
349:         dll = xGetLibAddress(inst, name);
351:         if(dll == NULL) continue;
354:         oft = RVA2VA(PIMAGE_THUNK_DATA, cs, del->ImportNameTableRVA);
355:         ft  = RVA2VA(PIMAGE_THUNK_DATA, cs, del->ImportAddressTableRVA);
358:         for (;; oft++, ft++) {
360:           if (oft->u1.AddressOfData == 0) break;
363:           if (IMAGE_SNAP_BY_ORDINAL(oft->u1.Ordinal)) {
364:             ft->u1.Function = (ULONG_PTR)xGetProcAddress(inst, dll, NULL, oft->u1.Ordinal);
366:           } else {
367:             ibn = RVA2VA(PIMAGE_IMPORT_BY_NAME, cs, oft->u1.AddressOfData);
368:             ft->u1.Function = (ULONG_PTR)xGetProcAddress(inst, dll, ibn->Name, 0);
369:           }
370:         }
371:       }
372:     }
```

- `RunPE` 在入口前把延迟导入 IAT 一次填完，属于“eager 解析”；格式上使用 `DllNameRVA/ImportNameTableRVA/ImportAddressTableRVA` 字段，未判断 pefile 注意到的那类旧式 i386 VA 归一分支。
- `dll == NULL` 时跳过该 DLL 的剩余项，不报错退出；后续若 entry 用到该 IAT 会落到未解析值，这是静态可见的失败路径。

## 4. 头处理、重映射与内存保护（374–478 行）

```c
375:     Start = RVA2VA(Start_t, cs, ntnew->OptionalHeader.AddressOfEntryPoint);
378:     ntc = *nt;
380:     shcp = inst->api.VirtualAlloc(NULL, ntc.FileHeader.NumberOfSections * sizeof(IMAGE_SECTION_HEADER), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
383:     Memcpy(shcp, sh, ntc.FileHeader.NumberOfSections * sizeof(IMAGE_SECTION_HEADER));
385:     if(inst->headers == 1)
388:       if (inst->decoy[0] == 0) {
391:         Memset(cs,   0, nt->OptionalHeader.SizeOfHeaders);
392:         Memset(base, 0, nt->OptionalHeader.SizeOfHeaders);
393:       } else {
398:           Memcpy(cs, origmod, nt->OptionalHeader.SizeOfHeaders);
402:     }
404:     if (inst->decoy[0] == 0) {
406:       status = inst->api.NtUnmapViewOfSection(inst->api.GetCurrentProcess(), cs);
410:       if (has_reloc) {
413:         cs = NULL;
414:       }
415:       viewSize = 0;
418:       status = inst->api.NtMapViewOfSection(hSection, inst->api.GetCurrentProcess(), &cs, 0, 0, 0, &viewSize, ViewUnmap, 0, PAGE_EXECUTE_WRITECOPY);
424:     }
429:     inst->api.VirtualProtect(cs, viewSize, PAGE_WRITECOPY, &oldprot);
433:     for (i = 0; i < ntc.FileHeader.NumberOfSections; i++) {
435:       BOOL isRead = (shcp[i].Characteristics & IMAGE_SCN_MEM_READ) ? TRUE : FALSE;
436:       BOOL isWrite = (shcp[i].Characteristics & IMAGE_SCN_MEM_WRITE) ? TRUE : FALSE;
437:       BOOL isExecute = (shcp[i].Characteristics & IMAGE_SCN_MEM_EXECUTE) ? TRUE : FALSE;
439:       if (isWrite & isExecute) continue;
441:       else if (isRead & isExecute) newprot = PAGE_EXECUTE_READ;
445:         if (inst->decoy[0] == 0) newprot = PAGE_WRITECOPY; else newprot = PAGE_READWRITE;
450:       else if (!isRead & !isWrite & isExecute) newprot = PAGE_EXECUTE;
452:       else if (isRead & !isWrite & !isExecute) newprot = PAGE_READONLY;
457:       if (i < (ntc.FileHeader.NumberOfSections - 1))
458:         numBytes = ((PBYTE)cs + shcp[i+1].VirtualAddress) - ((PBYTE)cs + shcp[i].VirtualAddress);
459:       else
460:         numBytes = shcp[i].SizeOfRawData;
470:       if (!(inst->api.VirtualProtect(baseAddress, numBytes, newprot, &oldprot)))
471:         DPRINT("VirtualProtect failed: %d", inst->api.GetLastError());
472:     }
478:     inst->api.VirtualProtect(cs, ntc.OptionalHeader.BaseOfCode, PAGE_READONLY, &oldprot);
```

- 378–383：入口地址先按 `cs + RVA` 算出；在清理前把原 NT 头与节表备份到堆上，节表副本用于后续权限恢复。
- 385–402：`inst->headers == 1` 时，若没有 decoy 则清空内存视图与模块副本的头（抹去 MZ/PE 头），有 decoy 则用备份的诱饵头覆盖。该动作改变内存扫描可见的 PE 头，但仍保留节与入口。
- 404–424：无 decoy 时解除临时视图；`has_reloc` 为真时把 `cs` 置空以重新请求视图（无重定位则保留首选地址请求），再以 `PAGE_EXECUTE_WRITECOPY` 重映射。此处**没有**在重映射后重算 `ImageBase` 与重定位差值；静态前提是新视图落在与首次视图相同地址，真实运行需验证。有 decoy 时跳过该段，保留 `SEC_IMAGE` 诱饵视图。
- 429–472：整视图先置 `PAGE_WRITECOPY`，按节 `Characteristics` 给 `R/W/X` 组合赋权；每节大小取下一节起始减本节起始（末节取 `SizeOfRawData`），把节间 padding 也纳入保护区域，避免 padding 留在可写可执行。
- 478：头区按 `OptionalHeader.BaseOfCode` 长置 `PAGE_READONLY`。

## 5. TLS 回调、DLL 入口与导出方法调用（480–547 行）

```c
484:     rva = ntnew->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_TLS].VirtualAddress;
485:     if(rva != 0) {
488:       tls = RVA2VA(PIMAGE_TLS_DIRECTORY, cs, rva);
491:       callbacks = (PIMAGE_TLS_CALLBACK*)tls->AddressOfCallBacks;
496:       if(callbacks) {
497:         while(*callbacks != NULL) {
500:           (*callbacks)((LPVOID)cs, DLL_PROCESS_ATTACH, NULL);
501:           callbacks++;
503:       }
504:     }
506:     if(mod->type == DONUT_MODULE_DLL) {
507:       DllMain = RVA2VA(DllMain_t, cs, ntc.OptionalHeader.AddressOfEntryPoint);
510:       DllMain(cs, DLL_PROCESS_ATTACH, NULL);
513:       if(mod->method[0] != 0) {
516:         rva = ntc.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT].VirtualAddress;
517:         exp = RVA2VA(PIMAGE_EXPORT_DIRECTORY, cs, rva);
520:           cnt = exp->NumberOfNames;
525:             adr = RVA2VA(PDWORD,cs, exp->AddressOfFunctions);
526:             sym = RVA2VA(PDWORD,cs, exp->AddressOfNames);
527:             ord = RVA2VA(PWORD,cs, exp->AddressOfNameOrdinals);
533:             do {
534:               str = RVA2VA(PCHAR, cs, sym[cnt-1]);
535:               if(!_strcmp(str, mod->method)) {
536:                 DllParam = RVA2VA(DllParam_t, cs, adr[ord[cnt-1]]);
537:                 break;
538:               }
539:             } while (--cnt);
542:             if(DllParam != NULL) {
545:               if(mod->args[0] != 0) {
```

- 484–504：读 TLS 目录，`AddressOfCallBacks` 是绝对 VA，依赖此前重定位已修正；循环按 `(base, DLL_PROCESS_ATTACH, NULL)` 调每个非空回调。源码注释说明只在进程启动时机调用，未覆盖线程附加/分离、进程结束与 DLL 卸载回调。
- 506–510：DLL 模块调入口点 `DllMain(cs, DLL_PROCESS_ATTACH, NULL)`，没有把返回值分派为失败重试；EXE 走其他分支（原文 548 行以后，本摘录未展开）。
- 512–539：若模块包指定 `method`，只在导出 `AddressOfNames` 中从后往前线性比较（534 行 `sym[cnt-1]`），命中后用 `AddressOfNameOrdinals` 索引 `AddressOfFunctions`。该查找不处理转发器字符串分支，导出名需为本地实现；若名称表乱序/含转发器，行为取决于命中项。
- 542–547：解析出函数后按 `args`、`unicode` 准备参数并调用（后续在原文 545–619 行）；该导出调用是 native DLL 的“执行入口”，与 `DllMain` 的加载通知相区别。

## 6. 上游显式限制与静态缺口

- 来源报告：Donut 上游项目 README（未随本目录归档）与 [inmem_pe.c:480–483](../上游原文/donut/loader/inmem_pe.c#L480-L483) 的注释说明该 RunPE 路径处理普通导入、延迟导入、仅进程启动时的 TLS 与 DLL/EXE；本专题只讨论 Windows 内存加载路径。
- 预期推理：Donut 加载器假定节数据完整、所有导入可由 PEB/回退解析；对 `OriginalFirstThunk == 0`、重定位块畸形、重映射落点变化等缺少完整保底。
- 本机实测：无。未编译或运行 Donut，未构造测试 PE。

## 7. 出处与许可

- [TheWover/donut](https://github.com/TheWover/donut)，提交 `47758d787209dd1744f58c140102ac91b649df16`，BSD 3-Clause，取得日期 2026-12-20；归档文件见 [donut/loader/inmem_pe.c](../上游原文/donut/loader/inmem_pe.c)。
