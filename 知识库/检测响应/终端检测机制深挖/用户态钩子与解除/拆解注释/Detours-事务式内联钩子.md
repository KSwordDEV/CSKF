# Detours：事务式内联钩子的拆解注释

- 上游位置：`Detours/`，即 <https://github.com/microsoft/Detours> 提交 `8ec477064c39a260fb6d9916c3e602168e63c0a4`，MIT，取得日期 2026-12-20。
- 对应原文：[上游原文/Detours/src/detours.cpp](../上游原文/Detours/src/detours.cpp)、[detours.h](../上游原文/Detours/src/detours.h)、[disasm.cpp](../上游原文/Detours/src/disasm.cpp)。
- 代码围栏内为上游节选（行号指 `detours.cpp` 原文）；`// 【注】` 整行与行尾中文注释为本库补写。`detours.cpp` 同时包含 IA64、ARM、ARM64、ARM64EC 分支，下文只读 `DETOURS_X64`/`DETOURS_X86` 部分。
- 上游架构说明与 API 教程在 GitHub Wiki，不在仓库树内，本目录未保存。

## 1. `_DETOUR_TRAMPOLINE`：跳板里保存什么

```c
// 原文：上游原文/Detours/src/detours.cpp:368-392（X64 分支）
struct _DETOUR_TRAMPOLINE
{
    // An X64 instruction can be 15 bytes long.
    // In practice 11 seems to be the limit.
/* ... */
    BYTE            rbCode[30];     // target code + jmp to pbRemain.
    BYTE            cbCode;         // size of moved target code.
    BYTE            cbCodeBreak;    // padding to make debugging easier.
    BYTE            rbRestore[30];  // original target code.
    BYTE            cbRestore;      // size of original target code.
    BYTE            cbRestoreBreak; // padding to make debugging easier.
    _DETOUR_ALIGN   rAlign[8];      // instruction alignment array.
    PBYTE           pbRemain;       // first instruction after moved code. [free list]
    PBYTE           pbDetour;       // first instruction of detour function.
    BYTE            rbCodeIn[8];    // jmp [pbDetour]
};

/* ... */
C_ASSERT(sizeof(_DETOUR_TRAMPOLINE) == 96);
enum {
    SIZE_OF_JMP = 5,
/* ... */
};
```

【注】与 MinHook 的“跳板+relay”相比，Detours 多了几样东西：`rbRestore`/`cbRestore` 备份被覆盖的原始字节（用于卸载时不依赖文件）；`rAlign[8]` 记录每条被迁指令在目标与跳板之间的对齐关系（用于线程指令指针修正）；`rbCodeIn[8]` 是跳板内的 8 字节“中转跳转”（`jmp qword ptr [pbDetour]`）；`pbRemain` 指向目标函数里第一条没有被覆盖的指令。`C_ASSERT` 在编译期确认结构体大小为 96 字节。

```c
// 原文：上游原文/Detours/src/detours.cpp:407-422
inline PBYTE detour_gen_jmp_immediate(PBYTE pbCode, PBYTE pbJmpVal)
{
    PBYTE pbJmpSrc = pbCode + 5;
    *pbCode++ = 0xE9;   // jmp +imm32
    *((INT32*&)pbCode)++ = (INT32)(pbJmpVal - pbJmpSrc);
    return pbCode;
}

inline PBYTE detour_gen_jmp_indirect(PBYTE pbCode, PBYTE *ppbJmpVal)
{
    PBYTE pbJmpSrc = pbCode + 6;
    *pbCode++ = 0xff;   // jmp [+imm32]
    *pbCode++ = 0x25;
    *((INT32*&)pbCode)++ = (INT32)((PBYTE)ppbJmpVal - pbJmpSrc);
    return pbCode;
}
```

【注】`detour_gen_jmp_immediate` 生成 5 字节 `E9 rel32`，位移相对“指令末尾（源码中 `pbCode + 5`）”；`detour_gen_jmp_indirect` 生成 6 字节 `FF 25 rel32`，位移相对 6 字节指令后的 `[rip+disp32]`，读出的是 64 位绝对地址。前者只能跳 ±2 GB，用来从目标跳到同区域的跳板；后者用来从跳板（或 `rbCodeIn`）跳到任意 64 位地址。

```c
// 原文：上游原文/Detours/src/detours.cpp:424-430
inline PBYTE detour_gen_brk(PBYTE pbCode, PBYTE pbLimit)
{
    while (pbCode < pbLimit) {
        *pbCode++ = 0xcc;   // brk;
    }
    return pbCode;
}
```

【注】`detour_gen_brk` 把剩余空间全部填成 `CC`（`int 3`）。提交挂钩时它把目标函数里“5 字节跳转之后、`pbRemain` 之前”的残余字节填成 `CC`（见第 4 节 `2043-2044`），避免执行流落进半条被覆盖的指令；卸载时 `cbRestore` 字节的回写会把 `CC` 一并恢复。

## 2. 先跳过已有的跳转：`detour_skip_jmp`

```c
// 原文：上游原文/Detours/src/detours.cpp:432-494（X64 分支，节选）
inline PBYTE detour_skip_jmp(PBYTE pbCode, PVOID *ppGlobals)
{
/* ... */
    // First, skip over the import vector if there is one.
    if (pbCode[0] == 0xff && pbCode[1] == 0x25) {   // jmp [+imm32]
        // Looks like an import alias jump, then get the code it points to.
        PBYTE pbTarget = pbCode + 6 + *(UNALIGNED INT32 *)&pbCode[2];
        if (detour_is_imported(pbCode, pbTarget)) {
            PBYTE pbNew = *(UNALIGNED PBYTE *)pbTarget;
/* ... */
            pbCode = pbNew;
        }
    }

    // Then, skip over a patch jump
    if (pbCode[0] == 0xeb) {   // jmp +imm8
        PBYTE pbNew = pbCode + 2 + *(CHAR *)&pbCode[1];
/* ... */
        pbCode = pbNew;
        pbCodeOriginal = pbCode;
/* ... */
        else if (pbCode[0] == 0xe9) {   // jmp +imm32
            pbNew = pbCode + 5 + *(UNALIGNED INT32 *)&pbCode[1];
/* ... */
            pbCode = pbNew;

            // Patches applied by the OS will jump through an HPAT page to get
            // the target function in the patch image. The jump is always performed
            // to the target function found at the current instruction pointer +
            // PAGE_SIZE - 6 (size of jump).
            // If this is an OS patch, we want to detour at the point of the target function
            // in the base image. Since we need 5 bytes to perform the jump, detour at the
            // point of the long jump instead of the short jump at the start of the target.
            if (pbCode[0] == 0xff &&
                pbCode[1] == 0x25 &&
                *(UNALIGNED INT32 *)&pbCode[2] == 0xFFA) {   // jmp [rip+PAGE_SIZE-6]

                DETOUR_TRACE(("%p->%p: OS patch encountered, reset back to long jump 5 bytes prior to target function.\n", pbCode, pbCodeOriginal));
                pbCode = pbCodeOriginal;
            }
        }
    }
    return pbCode;
}
```

【注】`DetourCodeFromPointer`（`detours.cpp:1778-1788`）只是 `detour_skip_jmp` 的包装。它解决三种“入口已经不是函数本体”的情况：

1. 导入跳转：编译器给外部函数生成的 `FF 25` 桩先读 IAT，再跳到 DLL。`detour_is_imported` 检查读出的地址是否在该导入表槽位内；若是则取出真实目标地址。挂钩 `kernel32!CreateFileW` 时正是靠它穿过 `kernel32 → kernelbase` 的转发/导入桩，落到实际代码。
2. 短跳：入口是 `EB xx`（热补丁函数的 2 字节跳转，或别的钩子），顺位移走到 2 字节后面的位置。
3. 操作系统热补丁：Windows 热补丁（Hotpatch，简称 HPAT）在基础映像函数前留 5 字节填充，运行时用短跳转到“另一页里函数副本”的 5 字节长跳。`*(INT32*)&pbCode[2] == 0xFFA` 判断“jmp [rip+PAGE_SIZE-6]”这一特征。注释说明：Detours 需要连续 5 字节写跳转，所以不挂 2 字节短跳，而是退回到 5 字节长跳所在位置（`pbCodeOriginal`）。

这段逻辑同时说明一个前提：如果目标入口的字节不符合上述形态（例如已经被改成 14 字节绝对跳转或 `push/ret`），`detour_skip_jmp` 不会识别，Detours 会把入口当作普通指令搬迁，结果取决于反汇编器的判断。

## 3. 跳板必须落在 ±2 GB 内

```c
// 原文：上游原文/Detours/src/detours.cpp:496-532（节选）
inline void detour_find_jmp_bounds(PBYTE pbCode,
                                   PDETOUR_TRAMPOLINE *ppLower,
                                   PDETOUR_TRAMPOLINE *ppUpper)
{
    // We have to place trampolines within +/- 2GB of code.
    ULONG_PTR lo = detour_2gb_below((ULONG_PTR)pbCode);
    ULONG_PTR hi = detour_2gb_above((ULONG_PTR)pbCode);
/* ... */
    // And, within +/- 2GB of relative jmp vectors.
    if (pbCode[0] == 0xff && pbCode[1] == 0x25) {   // jmp [+imm32]
        PBYTE pbNew = pbCode + 6 + *(UNALIGNED INT32 *)&pbCode[2];

        if (pbNew < pbCode) {
            hi = detour_2gb_above((ULONG_PTR)pbNew);
        }
        else {
            lo = detour_2gb_below((ULONG_PTR)pbNew);
        }
/* ... */
    }
    // And, within +/- 2GB of relative jmp targets.
    else if (pbCode[0] == 0xe9) {   // jmp +imm32
        PBYTE pbNew = pbCode + 5 + *(UNALIGNED INT32 *)&pbCode[1];

        if (pbNew < pbCode) {
            hi = detour_2gb_above((ULONG_PTR)pbNew);
        }
        else {
            lo = detour_2gb_below((ULONG_PTR)pbNew);
        }
/* ... */
    }

    *ppLower = (PDETOUR_TRAMPOLINE)lo;
    *ppUpper = (PDETOUR_TRAMPOLINE)hi;
}
```

【注】`detour_2gb_below/above`（`detours.cpp:105-117`）把边界收缩到不超过 ±2 GB。若入口原本是 `FF 25` 或 `E9`（转发桩或已有钩子），还要保证跳板与“跳转目标”也在 ±2 GB 内，因为搬进跳板的相对跳转会以新位置重新计算位移。`detour_alloc_trampoline`（`detours.cpp:1599` 起）在这个区间里用 `VirtualAlloc` 找空位，整块区域设为 `PAGE_EXECUTE_READWRITE` 写入，之后 `detour_runnable_trampoline_regions`（`1339-1361`）把空闲区域改回 `PAGE_EXECUTE_READ`。区域大小由 `DETOUR_REGION_SIZE` 与每个 trampoline 96 字节决定。

## 4. `DetourAttachEx`：复制指令、生成跳板、临时改权限

```c
// 原文：上游原文/Detours/src/detours.cpp:2495-2529（节选）
    while (cbTarget < cbJump) {
        PBYTE pbOp = pbSrc;
        LONG lExtra = 0;

        DETOUR_TRACE((" detour_copy_target_instruction(%p,%p)\n",
                      pbTrampoline, pbSrc));
        pbSrc = (PBYTE)detour_copy_target_instruction(
            pbTrampoline, (PVOID*)&pbPool, pbSrc, NULL, &lExtra, fTargetArm64Ec);
/* ... */
        pbTrampoline += (pbSrc - pbOp) + lExtra;
        cbTarget = (LONG)(pbSrc - pbTarget);
        pTrampoline->rAlign[nAlign].obTarget = (BYTE)cbTarget;
        pTrampoline->rAlign[nAlign].obTrampoline = (BYTE)(pbTrampoline - pTrampoline->rbCode);
        nAlign++;
/* ... */
        if (detour_does_target_code_end_function(pbOp, fTargetArm64Ec)) {
            break;
        }
    }

    // Consume, but don't duplicate padding if it is needed and available.
    while (cbTarget < cbJump) {
        LONG cFiller = detour_is_target_code_filler(pbSrc, fTargetArm64Ec);
        if (cFiller == 0) {
            break;
        }

        pbSrc += cFiller;
        cbTarget = (LONG)(pbSrc - pbTarget);
    }
```

【注】`cbJump` 在 x64/x86 下是 `SIZE_OF_JMP`，即 5。循环条件 `cbTarget < 5`：每轮调用 `detour_copy_target_instruction`，其内部转到 `disasm.cpp` 的 `DetourCopyInstruction`；该函数返回复制后的源位置，`lExtra` 是重写指令时额外占用的字节数（如需要展开 `call rel32`、`jmp`、`jcc` 等），所以下一轮源位置是 `pbSrc`，跳板写指针推进 `(pbSrc - pbOp) + lExtra`。`rAlign` 记录“源函数偏移 → 跳板内偏移”，最多 8 条。若遇到 `ret`/`jmp` 等（`detour_does_code_end_function`，`detours.cpp:534-561`）会在不足 5 字节时提前停止。第二段循环“吃掉”函数入口后的 `NOP`/`int3` 填充，使覆盖长度达到 5 字节而不必在跳板里复制填充。`cbTarget` 仍不足 5 字节时，`DetourAttachEx` 返回 `ERROR_INVALID_BLOCK`（`detours.cpp:2550-2561`）；这一错误是 Detours 处理“太短函数”的方式，与 MinHook 的 `patchAbove` 是两种设计取舍。

```c
// 原文：上游原文/Detours/src/detours.cpp:2567-2581
    pTrampoline->cbCode = (BYTE)(pbTrampoline - pTrampoline->rbCode);
    pTrampoline->cbRestore = (BYTE)cbTarget;
    CopyMemory(pTrampoline->rbRestore, pbTarget, cbTarget);
/* ... */
    pTrampoline->pbRemain = pbTarget + cbTarget;
    pTrampoline->pbDetour = (PBYTE)pDetour;
```

【注】此时备份的是 `cbTarget` 字节（可能大于 5，取决于最后一条指令长度与填充）；`pbRemain` 是未被覆盖的第一条完整指令。

```c
// 原文：上游原文/Detours/src/detours.cpp:2632-2633
    pbTrampoline = detour_gen_jmp_indirect(pbTrampoline, &pTrampoline->pbRemain);
    pbTrampoline = detour_gen_brk(pbTrampoline, pbPool);
```

【注】跳板主体（迁走的指令）写完后，追加 `FF 25 ...` 绝对间接跳转回到 `pbRemain`，后面用 `CC` 填满到 `pbPool`。

```c
// 原文：上游原文/Detours/src/detours.cpp:2656-2661
    DWORD dwOld = 0;
    if (!VirtualProtect(pbTarget, cbTarget, PAGE_EXECUTE_READWRITE, &dwOld)) {
        error = GetLastError();
        DETOUR_BREAK();
        goto fail;
    }
```

【注】`DetourAttachEx` 在准备阶段就调用 `VirtualProtect` 把目标改成可写，但这只是权限修改；真正写字节在 `DetourTransactionCommitEx`。`o->dwPerm = dwOld`（`2690`）记录旧权限，提交或回滚后恢复（见下）。

## 5. 提交（Commit）：真正改写字节

```c
// 原文：上游原文/Detours/src/detours.cpp:1998-2000（X64 分支）
#ifdef DETOURS_X64
            *o->ppbPointer = o->pbTarget;
#endif // DETOURS_X64
```

```c
// 原文：上游原文/Detours/src/detours.cpp:2032-2050（节选）
#ifdef DETOURS_X64
/* ... */
            detour_gen_jmp_indirect(o->pTrampoline->rbCodeIn, &o->pTrampoline->pbDetour);
            PBYTE pbCode = detour_gen_jmp_immediate(o->pbTarget, o->pTrampoline->rbCodeIn);
            pbCode = detour_gen_brk(pbCode, o->pTrampoline->pbRemain);
            *o->ppbPointer = o->pTrampoline->rbCode;
/* ... */
#endif // DETOURS_X64
```

【注】提交时写入分几处：

1. `rbCodeIn` 处生成 `FF 25` 间接跳转到 `pbDetour`（真替身函数）。
2. 目标 `pbTarget` 处生成 `E9 rel32`，跳到 `rbCodeIn`。因为 `rbCodeIn` 位于就近分配的跳板里，这条 5 字节相对跳转一定在范围内。
3. 从 `pbTarget + 5` 到 `pbRemain` 的残余字节填 `CC`。
4. `*o->ppbPointer = rbCode`：如果调用方传入的是导入表槽位（宏 `DETOUR_ATTACH` 的常见用法是 `DetourAttach(&(PVOID&)RealFunc, MyFunc)`，`RealFunc` 原本指向目标），提交后该指针改为指向跳板，于是原函数指针调用的是“被迁走的指令 + 跳回 `pbRemain`”，相当于 MinHook 的 `ppOriginal`。

```c
// 原文：上游原文/Detours/src/detours.cpp:2160-2199（节选）
        CONTEXT cxt;
        cxt.ContextFlags = DETOURS_CONTEXT_FLAGS;
        if (GetThreadContext(t->hThread, &cxt)) {
            for (o = s_pPendingOperations; o != NULL; o = o->pNext) {
                if (o->fIsRemove) {
                    if (cxt.DETOURS_EIP >= (DETOURS_EIP_TYPE)(ULONG_PTR)o->pTrampoline &&
/* ... */
                        cxt.DETOURS_EIP = (DETOURS_EIP_TYPE)
                            ((ULONG_PTR)o->pbTarget
                             + detour_align_from_trampoline(o->pTrampoline,
                                                            (BYTE)(cxt.DETOURS_EIP
                                                                   - (DETOURS_EIP_TYPE)(ULONG_PTR)
                                                                   o->pTrampoline)));
                        SetThreadContext(t->hThread, &cxt);
                    }
                }
                else {
                    if (cxt.DETOURS_EIP >= (DETOURS_EIP_TYPE)(ULONG_PTR)o->pbTarget &&
                        cxt.DETOURS_EIP < (DETOURS_EIP_TYPE)((ULONG_PTR)o->pbTarget
                                                             + o->pTrampoline->cbRestore)
                       ) {
                        cxt.DETOURS_EIP = (DETOURS_EIP_TYPE)
                            ((ULONG_PTR)o->pTrampoline
                             + detour_align_from_target(o->pTrampoline,
                                                        (BYTE)(cxt.DETOURS_EIP
                                                               - (DETOURS_EIP_TYPE)(ULONG_PTR)
                                                               o->pbTarget)));
                        SetThreadContext(t->hThread, &cxt);
                    }
                }
            }
        }
```

【注】与 MinHook 自动枚举线程不同，Detours 要求调用方在 `DetourTransactionBegin()` 之后、`DetourTransactionCommit()` 之前，对每个需要安全迁移的线程调用 `DetourUpdateThread(hThread)`。`DetourUpdateThread`（`detours.cpp:2248-2287`）会立即 `SuspendThread` 并把句柄加入 `s_pPendingThreads`（当前线程会被跳过）。提交时逐个 `GetThreadContext`：挂载时，若指令指针落在去掉 `CC` 后的 `cbRestore` 覆盖区，按 `rAlign` 换算到跳板内对应位置；卸载时反向换算回目标。这样被挂起的线程恢复后不会从半条指令或 `CC` 上继续执行。

```c
// 原文：上游原文/Detours/src/detours.cpp:2201-2207
    // Restore all of the page permissions and flush the icache.
    HANDLE hProcess = GetCurrentProcess();
    for (o = s_pPendingOperations; o != NULL;) {
        // We don't care if this fails, because the code is still accessible.
        DWORD dwOld;
        VirtualProtect(o->pbTarget, o->pTrampoline->cbRestore, o->dwPerm, &dwOld);
        FlushInstructionCache(hProcess, o->pbTarget, o->pTrampoline->cbRestore);
```

【注】写入完成后恢复旧页权限并刷新指令缓存；之后 `1919-1931` 处的收尾把跳板区域从可写改回可执行，并 `ResumeThread` 恢复先前挂起的线程。卸载路径（`o->fIsRemove`）在 `1986-1989` 处把 `rbRestore` 的 `cbRestore` 字节写回目标，`2209-2213` 释放跳板。

## 6. 读源码时容易混淆的点

- **Detours 的“hot patch”不是 MinHook 的 `patchAbove`**。Detours 不主动在函数上方 5 字节放长跳；它是在 `detour_skip_jmp` 里识别 OS 热补丁留下的 `EB` 短跳与 `FF 25 ... FFA` 形态，并把挂钩点后退到 5 字节长跳处。遇到普通短函数，Detours 直接以 `ERROR_INVALID_BLOCK` 失败。
- **两条 5 字节跳转**：目标处的 `E9` 跳到跳板内的 `rbCodeIn`；`rbCodeIn` 处是 6 字节 `FF 25`，再跳到真正的 `pDetour`。所以 x64 下替身函数可以位于任何地址，而跳板只需在目标 ±2 GB 内。
- **指针改写**：`DetourAttach(&(PVOID&)Target, Detour)` 传入的是保存函数指针的变量地址时，提交后该变量本身被改成跳板地址；`DetourAttachEx` 的 `ppRealTarget`/`ppRealDetour` 返回真实目标与真实替身，便于调试。
- **代码页保护**：`VirtualProtect` 只在提交阶段短暂改成 `PAGE_EXECUTE_READWRITE`，并在同一事务内恢复；如果进程里有其它组件监视 `.text` 权限变化或字节变化，这两个时点都可能被看到。
