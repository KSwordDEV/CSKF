# pe-sieve：内存代码与磁盘映像比对、钩子类型识别的拆解注释

- 上游位置：`pe-sieve/`，即 <https://github.com/hasherezade/pe-sieve> 提交 `7517ed395b2cc26cff8069f2b819417aaf8d5d11`（`hasherezade/hook_finder` 在该提交指向同一仓库），BSD-2-Clause，作者 @hasherezade，取得日期 2026-12-20。
- 对应原文：[上游原文/pe-sieve/scanners/code_scanner.cpp](../上游原文/pe-sieve/scanners/code_scanner.cpp)、[patch_analyzer.cpp](../上游原文/pe-sieve/scanners/patch_analyzer.cpp)、[iat_scanner.cpp](../上游原文/pe-sieve/scanners/iat_scanner.cpp)、[hook_targets_resolver.cpp](../上游原文/pe-sieve/scanners/hook_targets_resolver.cpp)、[patch_list.h](../上游原文/pe-sieve/scanners/patch_list.h)。
- 代码围栏内为上游节选（行号指对应原文文件）；`// 【注】` 整行与行尾中文注释为本库补写。依赖库 `libpeconv` 的 `PeSection`、`ModuleData`、`ExportsMapper`、`PatchList` 等未随附；`patch_list.cpp` 未保存，涉及它的行为只按调用点说明。
- 这批代码是防守/取证侧的参照实现：不注入目标，而是读取目标进程模块的映像，与“按磁盘文件重建并重定位后的干净副本”逐字节比较，再对差异做指令级分类。它检测的是结果（代码被改），不判断是谁改的。

## 1. 扫描入口：先重定位干净副本，再逐节比较

```cpp
// 原文：上游原文/pe-sieve/scanners/code_scanner.cpp:298-337（节选）
t_scan_status pesieve::CodeScanner::scanUsingBase(
	IN ULONGLONG load_base,
	IN std::map<size_t, PeSection*> &remote_code,
	OUT std::map<DWORD, CodeScanReport::t_section_status> &sectionToResult,
	OUT PatchList &patchesList)
{
	t_scan_status last_res = SCAN_NOT_SUSPICIOUS;

	// before scanning, ensure that the original module is relocated to the base where it was loaded
	if (!moduleData.relocateToBase(load_base)) {
		return SCAN_ERROR;
	}
/* ... */
	for (itr = remote_code.begin(); itr != remote_code.end(); ++itr) {
		size_t sec_indx = itr->first;
		PeSection *remoteSec = itr->second;

		PeSection originalSec(moduleData, sec_indx);

		CodeScanReport::t_section_status sec_status = scanSection(originalSec, *remoteSec, patchesList);
/* ... */
	}
```

【注】`remote_code` 是从目标进程读出的可执行节（`collectExecutableSections`，`code_scanner.cpp:235-286`：判断节带 `IMAGE_SCN_MEM_EXECUTE`、或包含入口点、或 `isSectionExecutable`）。`moduleData` 是从磁盘文件加载的原始模块，`relocateToBase(load_base)` 先把它的重定位表按实际加载基址应用一遍，`PeSection originalSec(moduleData, sec_indx)` 再取对应节的“干净内容”。`scanRemote()`（`339-393`）里还有一段：如果模块头记录的 ImageBase 与实际加载基址不同且发现了补丁，会用头里的基址再扫一遍，取补丁数更少的那次结果（`369-385`）。

```cpp
// 原文：上游原文/pe-sieve/scanners/code_scanner.cpp:179-233（节选）
CodeScanReport::t_section_status pesieve::CodeScanner::scanSection(PeSection &originalSec, PeSection &remoteSec, OUT PatchList &patchesList)
{
	if (!originalSec.isInitialized() || !remoteSec.isInitialized()) {
		return CodeScanReport::SECTION_SCAN_ERR;
	}
	clearIAT(originalSec, remoteSec);
	clearExports(originalSec, remoteSec);
	clearLoadConfig(originalSec, remoteSec);
	//TODO: handle sections that have inside Delayed Imports (they give false positives)

	const size_t smaller_size = originalSec.loadedSize > remoteSec.loadedSize ? remoteSec.loadedSize : originalSec.loadedSize;
/* ... */
	//check if the code of the loaded module is same as the code of the module on the disk:
	int res = memcmp(remoteSec.loadedSection, originalSec.loadedSection, smaller_size);

	if ((originalSec.rawSize == 0 || peconv::is_padding(originalSec.loadedSection, smaller_size, 0))
		&& !peconv::is_padding(remoteSec.loadedSection, smaller_size, 0))
	{
		return pesieve::CodeScanReport::SECTION_UNPACKED; // modified
	}

	if (res != 0) {
		collectPatches(originalSec.rva, originalSec.loadedSection, remoteSec.loadedSection, smaller_size, patchesList);
	}

	if (remoteSec.loadedSize > originalSec.loadedSize) {
		
		const size_t diff = remoteSec.loadedSize - originalSec.loadedSize;
		const BYTE *diff_bgn = remoteSec.loadedSection + originalSec.loadedSize;
		
		BYTE *not_padding = first_different(diff_bgn, diff, 0);

		if (not_padding) {
			const DWORD found_offset = MASK_TO_DWORD((ULONG_PTR)not_padding - (ULONG_PTR)remoteSec.loadedSection);
			const DWORD found_rva = remoteSec.rva + found_offset;
			PatchList::Patch* currPatch = new(std::nothrow) PatchList::Patch(moduleData.moduleHandle, patchesList.size(), found_rva);
			if (currPatch) {
				currPatch->setEnd(MASK_TO_DWORD(remoteSec.rva + remoteSec.loadedSize));
				patchesList.insert(currPatch);
			}
		}
	}
	if (patchesList.size()) {
		return pesieve::CodeScanReport::SECTION_PATCHED; // modified
	}
	if (res == 0) {
		return pesieve::CodeScanReport::SECTION_NOT_MODIFIED; //not modified
	}
	return pesieve::CodeScanReport::SECTION_UNPACKED; // modified
}
```

【注】比较前先做三件“合法差异清零”，否则大量误报：

- `clearIAT`（`code_scanner.cpp:31-52`）：把该节内所有导入 thunk 对应字段在两侧都写 0。加载器会把 IAT 槽填成解析后的真实地址，磁盘文件里只是 RVA 或 0，两者必然不同。
- `clearExports`（`94-127`）：如果导出目录正好落在代码节内，把 `AddressOfFunctions` 数组在两侧都写 0；导出地址是加载后由加载器写定的（重定位后亦然）。
- `clearLoadConfig`（`54-92`）：启用 CFG（DllCharacteristics 的 `0x4000`）且 Load Config 为 Win8/Win10 版本时，把 `GuardCFCheckFunctionPointer` 字段写 0；它是加载器改写的函数指针。上游注释也说明，延迟导入（Delayed Imports）在代码节内的情况未处理，会误报。

`memcmp` 相等返回 `SECTION_NOT_MODIFIED`；不等则进入 `collectPatches` 细分；节大小比磁盘映像大、且多出的内容不是全 0 填充时，直接生成一个从旧末尾延伸到新末尾的补丁对象（通常意味着节被扩展/解包）。注意：`memcmp` 对不可达页可能失败，`SECTION_SCAN_ERR` 就是读取失败。

## 2. 找出差异区间并识别是哪种跳转

```cpp
// 原文：上游原文/pe-sieve/scanners/code_scanner.cpp:129-165（节选）
size_t pesieve::CodeScanner::collectPatches(DWORD section_rva, PBYTE orig_code, PBYTE patched_code, size_t code_size, OUT PatchList &patchesList)
{
	PatchAnalyzer analyzer(moduleData, section_rva, patched_code, code_size);
	PatchList::Patch *currPatch = nullptr;

	for (DWORD i = 0; i < (DWORD) code_size; i++) {
		if (orig_code[i] == patched_code[i]) {
			if (currPatch != nullptr) {
				// close the patch
				currPatch->setEnd(section_rva + i);
				analyzer.analyzeOther(*currPatch);
				currPatch = nullptr;
			}
			continue;
		}
		if (currPatch == nullptr) {
			//open a new patch
			currPatch = new(std::nothrow) PatchList::Patch(moduleData.moduleHandle, patchesList.size(), (DWORD) section_rva + i);
			if (!currPatch) continue;
			patchesList.insert(currPatch);
			DWORD parsed_size = (DWORD) analyzer.analyzeHook(*currPatch);
			if (parsed_size > 0) {
				currPatch->setEnd(section_rva + i + parsed_size);
				currPatch = nullptr; // close this patch
				i += (parsed_size - 1); //subtract 1 because of i++ executed after continue
				continue;
			}
		}
	}
	// if there is still unclosed patch, close it now:
	if (currPatch != nullptr) {
		currPatch->setEnd(section_rva + (DWORD) code_size);
		currPatch = nullptr;
	}
	return patchesList.size();
}
```

【注】逐字节找差异。遇到新差异起点先建 `Patch`，立即尝试 `analyzeHook`：若能在该点解析出一条已知跳转，就按解析出的指令长度直接跳过整段（`i += parsed_size - 1`），避免把 5 字节 `E9` 的位移字节误算成多个零散补丁；解析不出就把连续差异字节合并成一个补丁，结束后交给 `analyzeOther` 归类为填充或断点。

```cpp
// 原文：上游原文/pe-sieve/scanners/patch_analyzer.cpp:149-177
size_t pesieve::PatchAnalyzer::_analyzeHook(PatchList::Patch &patch, BYTE* patch_ptr, ULONGLONG patch_va)
{
	BYTE op = patch_ptr[0];
	if (op == OP_JMP || op == OP_CALL_DWORD) {
		return parseJmp(patch, patch_ptr, patch_va);
	}
	if (op == OP_SHORTJMP) {
		return parseShortJmp(patch, patch_ptr, patch_va);
	}
	if (op == OP_PUSH_DWORD) {
		return parsePushRet(patch, patch_ptr);
	}
	if (op == OP_JMP_VIA_ADDR_B1 && patch_ptr[1] == OP_JMP_VIA_ADDR_B2) {
		return parseJmpViaAddr(patch, patch_ptr, patch_va);
	}

	bool is_long = false;
	if (is64Modifier(op)) { // mov modifier
		if (isLongModifier(op)) {
			is_long = true;
		}
		op = patch_ptr[1];
	}

	if (op >= 0xB8 && op <= 0xBF) { // is mov
		return parseMovJmp(patch, patch_ptr, is_long);
	}
	return 0;
}
```

【注】`patch_analyzer.h:14-19` 定义 `OP_SHORTJMP = 0xEB`、`OP_JMP = 0xE9`、`OP_CALL_DWORD = 0xE8`、`OP_PUSH_DWORD = 0x68`、`OP_JMP_VIA_ADDR_B1 = 0xFF`、`OP_JMP_VIA_ADDR_B2 = 0x25`。`_analyzeHook` 按首字节分派到五种入口改写形态，解析成功后调用 `patch.setHookTarget(目标地址)` 记录跳转去向，并返回该跳转指令占用的字节数；无法归类返回 0。

```cpp
// 原文：上游原文/pe-sieve/scanners/patch_analyzer.cpp:26-52（节选）
size_t pesieve::PatchAnalyzer::parseJmp(PatchList::Patch &patch, BYTE* patch_ptr, ULONGLONG patch_va)
{
	const size_t instr_size = 5;
	if (!peconv::validate_ptr(this->patchedCode, this->codeSize, patch_ptr, instr_size)) {
		return 0;
	}
	DWORD *lval = reinterpret_cast<DWORD*>((ULONG_PTR) patch_ptr + 1);
	ULONGLONG addr = getJmpDestAddr<DWORD>(patch_va, instr_size, (*lval));

	patch.setHookTarget(addr);
	return instr_size;
}

size_t pesieve::PatchAnalyzer::parseJmpViaAddr(PatchList::Patch &patch, BYTE* patch_ptr, ULONGLONG patch_va)
{
	const size_t instr_size = 6;
	
	DWORD *lval = reinterpret_cast<DWORD*>((ULONG_PTR) patch_ptr + 2);
	if (!isModule64bit) { //32bit
		patch.setHookTarget(*lval, false);
	}
	else { //64bit
		ULONGLONG addr = getJmpDestAddr<DWORD>(patch_va, instr_size, (*lval));
		patch.setHookTarget(addr, false);
	}
	return instr_size;
}
```

【注】`parseJmp` 处理 `E9`/`E8`：取第 2–5 字节的 `rel32`，按 `目标 = 当前地址 + 5 + rel32` 算出跳转目标（`getJmpDestAddr`，`patch_analyzer.cpp:5-11`）。`parseJmpViaAddr` 处理 `FF 25`（x64 下是 `jmp qword ptr [rip+disp32]`）：`isModule64bit` 为真时按 `当前地址 + 6 + disp32` 算出指针槽地址，`setHookTarget(addr, false)` 的第二个参数表示“这是存放目标的指针槽而不是目标本身”；32 位下 `FF 25` 后跟绝对地址，直接取出。`patch_analyzer.cpp:115-129` 的 `parsePushRet` 识别 `68 imm32 C3`（`push 目标; ret`，6 字节，常见于 32 位钩子）；`54-113` 的 `parseMovJmp` 识别 `B8+r imm32/imm64` 后接 `FF E0+r`/`FF D0+r`（`mov reg, imm; jmp/call reg`，x64 下 `48 B8` 为 10 字节 + 2 字节，共 12 字节）。这些模式与 MinHook 的 `E9`、Detours 的 `E9`+`FF 25` 完全对应，也能识别常见 EDR 钩子与 32 位 `push/ret` 钩子。

```cpp
// 原文：上游原文/pe-sieve/scanners/patch_analyzer.cpp:221-246（节选）
size_t pesieve::PatchAnalyzer::analyzeHook(PatchList::Patch &patch)
{
	const ULONGLONG patch_va = moduleData.rvaToVa(patch.startRva);
	const size_t patch_offset = patch.startRva - sectionRVA;
	BYTE* patch_ptr = this->patchedCode + patch_offset;

	size_t size = _analyzeRelocated(patch, patch_ptr);
	if (size) {
		return size;
	}
	const size_t kMinSize = 3;
	if (!peconv::validate_ptr(this->patchedCode, this->codeSize, patch_ptr, kMinSize)) {
		return 0;
	}
	size = _analyzeHook(patch, patch_ptr, patch_va);
	if (size == 0 && patch_offset > 0) {
		//it may happen that the address of an existing JMP/CALL was replaced
		//try to parse a byte before the patch...
		size = _analyzeHook(patch, patch_ptr -1, patch_va - 1);
		if (size > 0) {
			// subtract the added position:
			size--;
		}
	}
	return size;
}
```

【注】`analyzeHook` 先试 `_analyzeRelocated`（`179-192`：若差异起点正好是重定位表里记录的 32/64 位字段地址，判为 `HOOK_ADDR_REPLACEMENT`，即“重定位项被改写”，而非跳转）；再要求至少 3 字节可读后走 `_analyzeHook`；最后考虑“已存在的 `E9`/`FF 25` 指令的位移字段被改”的情况，从差异点前 1 字节再试一次并相应减 1。`analyzeOther`（`194-219`）把无法归类的连续差异判为 `PATCH_PADDING`（整段相同值）或 `PATCH_BREAKPOINT`（`0xCC`）。结果类型见 `patch_list.h:11-18`：`PATCH_UNKNOWN`、`HOOK_INLINE`、`HOOK_ADDR_REPLACEMENT`、`PATCH_PADDING`、`PATCH_BREAKPOINT`。

## 3. 跳转去向归到哪个模块

```cpp
// 原文：上游原文/pe-sieve/scanners/hook_targets_resolver.cpp:9-27
bool pesieve::HookTargetResolver::resolveTarget(PatchList::Patch* currPatch)
{
	if (!currPatch) return false;

	const ULONGLONG searchedAddr = currPatch->getHookTargetVA();
	const ScannedModule* foundMod = processReport.getModuleContaining(searchedAddr);
	if (!foundMod) return false;

	if (processReport.exportsMap) {
		const peconv::ExportedFunc* expFunc = processReport.exportsMap->find_export_by_va(searchedAddr);
		if (expFunc) {
			const std::string targetName = foundMod->getModName() + "." + expFunc->nameToString();
			currPatch->setHookTargetInfo(foundMod->getStart(), foundMod->isSuspicious(), targetName);
			return true;
		}
	}
	currPatch->setHookTargetInfo(foundMod->getStart(), foundMod->isSuspicious(), foundMod->getModName());
	return true;
}
```

【注】`resolveAllHooks`（`29-50`）遍历所有代码报告里的补丁，把 `hookTargetVA` 换算成“所在模块 + 导出名（若命中导出）+ 该模块是否可疑”。落不到任何已扫描模块的目标会被记为未解析。对分析者而言，这一步把“`ntdll!NtCreateFile` 开头被改成 `E9`，跳到 `\??\C:\...\unknown.dll+0x1a20`”与“跳到另一个系统 DLL 的合法导出”区分开；`isSuspicious` 的判定来自 pe-sieve 对模块路径、签名、备份状态的其它扫描器，不在本节代码内。

## 4. IAT 扫描：与“按名字应解析到哪”比较

```cpp
// 原文：上游原文/pe-sieve/scanners/iat_scanner.cpp:217-262（节选）
	for (itr = collection.thunkToFunc.begin(); itr != collection.thunkToFunc.end(); ++itr) {
		DWORD thunk_rva = itr->first;

		ULONGLONG filled_val = 0;
		if (moduleData.is64bit()) {
			filled_val = get_thunk_at_rva<ULONGLONG>(remoteModData.imgBuffer, remoteModData.imgBufferSize, thunk_rva);
		}
		else {
			filled_val = get_thunk_at_rva<DWORD>(remoteModData.imgBuffer, remoteModData.imgBufferSize, thunk_rva);
		}
		peconv::ExportedFunc* defined_func = itr->second;
/* ... */
		const std::set<peconv::ExportedFunc>* possibleExports = exportsMap.find_exports_by_va(filled_val);
		// no export at this thunk:
		if (!possibleExports || possibleExports->size() == 0) {
/* ... */
			not_covered.insert(thunk_rva, filled_val);
/* ... */
			continue;
		}

		// check if the defined import matches the possible ones:
		bool is_covered = false;
		std::set<peconv::ExportedFunc>::const_iterator cItr;
		for (cItr = possibleExports->begin(); cItr != possibleExports->end(); ++cItr) {
			const peconv::ExportedFunc possibleFunc = *cItr;
			if (isValidFuncFilled(filled_val, *defined_func, possibleFunc)){
				is_covered = true;
				break;
			}
		}

		if (!is_covered) {
			not_covered.insert(thunk_rva, filled_val);
/* ... */
		}
	}
```

【注】`scanByOriginalTable`（`iat_scanner.cpp:189-277`）的做法：用磁盘原始文件的导入表列出每个 thunk 的 RVA 与“按名字应导入的函数”（`collection.thunkToFunc`）；从目标进程读该槽当前值 `filled_val`；在 `exportsMap`（全进程已知模块导出地址索引）里反查这个地址落在哪些导出上。查不到任何导出，或查到的导出与“按名字应导入的函数”不一致（`isValidFuncFilled`，`168-187`：先比函数名，再比所在 DLL 名，允许重定向到另一个系统 DLL），就把 `thunk_rva` 与 `filled_val` 记为未覆盖项 `not_covered`。把 `NotCovered` 写到报告即“IAT hooks”列表。它检测的是“这一项最终指向了不该指向的导出”，因此对跳到非导出地址（如私有跳板）会因 `possibleExports` 为空而命中；对指向另一个系统 DLL 同名函数的重定向则用 `isInSystemDir` 放行。

## 5. 这份实现能说明的检测边界

- 只比对可执行节；`.data` 中的数据指针改写（如全局函数指针、回调表）不在 `CodeScanner` 范围内，要看 IAT 扫描或其它扫描器。
- 钩子如果写在“磁盘副本经重定位后本来就不同”的位置，或写入的是与原值相同的字节，不会被发现；反过来，用 `PAGE_GUARD`/硬件断点实现、不改任何字节的观测方式不会产生差异。
- 不判断改写者是 EDR：合法安全产品的用户态钩子同样会以 `HOOK_INLINE` 出现在报告里，结论要靠“目标模块是否可疑、是否系统模块、是否有磁盘文件备份”等旁证。
- `pe-sieve` 是单进程快照式扫描，不实时拦截；它需要能打开目标进程并读取其内存，受 PPL/受保护进程与权限约束。
