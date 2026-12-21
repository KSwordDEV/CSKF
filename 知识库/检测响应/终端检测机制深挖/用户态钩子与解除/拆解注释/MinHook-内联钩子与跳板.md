# MinHook：5 字节内联钩子与跳板的拆解注释

- 上游位置：`MinHook/`，即 <https://github.com/TsudaKageyu/minhook> 提交 `6c159f4e551edaff1bc00b4dd267fa53bfabca74`，BSD-2-Clause，取得日期 2026-12-20。
- 对应原文：[上游原文/MinHook/src/hook.c](../上游原文/MinHook/src/hook.c)、[trampoline.c](../上游原文/MinHook/src/trampoline.c)、[trampoline.h](../上游原文/MinHook/src/trampoline.h)、[buffer.c](../上游原文/MinHook/src/buffer.c)。
- 本节代码围栏内为上游节选，行号指原文行号；以 `// 【注】` 开头的整行与行尾 `// 【注】 ...` 为本库补写，其余字符未改动。未编译或运行该库。
- 平台：源码同时支持 x86 与 x64；下文按 x64（`_M_X64`）阅读，x86 差异在注释中点出。

## 1. 一次挂钩保存了什么

`hook.c:61-75` 的 `HOOK_ENTRY` 是整条机制的核心状态：目标地址、替身函数、跳板地址、被覆盖前的原始字节、是否使用函数上方的热补丁区、当前与排队中的启用状态，以及用于修正被挂起线程指令指针的指令边界表。

```c
// 原文：上游原文/MinHook/src/hook.c:61-75
typedef struct _HOOK_ENTRY
{
    LPVOID pTarget;             // 【注】目标函数入口，挂钩时从这里开始覆盖
    LPVOID pDetour;             // 【注】替身函数地址；x64 下这里存的是 pRelay（中转入口），见 hook.c:606-610
    LPVOID pTrampoline;         // 【注】跳板：保存被覆盖指令的副本，后面接一条跳回“目标+已迁走长度”的跳转
    UINT8  backup[8];           // 【注】覆盖前的原始字节；普通情形存 5 字节（JMP_REL），patchAbove 时存 7 字节

    UINT8  patchAbove  : 1;     // 【注】1 = 目标函数自身放不下 5 字节跳转，改为占用函数上方 5 字节填充区
    UINT8  isEnabled   : 1;     // 【注】当前是否已写入跳转
    UINT8  queueEnable : 1;     // 【注】MH_QueueEnableHook/MH_QueueDisableHook 排队的期望状态

    UINT   nIP : 4;             // 【注】记录的指令边界个数，最多 8 个（oldIPs/newIPs 数组长度）
    UINT8  oldIPs[8];           // 【注】每条被迁走指令相对 pTarget 的偏移
    UINT8  newIPs[8];           // 【注】对应指令在跳板内相对 pTrampoline 的偏移
} HOOK_ENTRY, *PHOOK_ENTRY;
```

创建挂钩的顺序在 `hook.c:579-674` 的 `MH_CreateHook`：`AllocateBuffer(pTarget)` 先准备跳板内存（`hook.c:592`）→ `CreateTrampolineFunction(&ct)` 做指令搬迁与边界记录（`hook.c:600`）→ 写入 `HOOK_ENTRY` 并备份原始字节（`hook.c:602-631`）→ 把跳板地址作为“原始函数”返回给调用者（`hook.c:633-634`）。此时目标函数还没有被改写；真正写入跳转的是 `MH_EnableHook`。

```c
// 原文：上游原文/MinHook/src/hook.c:619-634
                            // Back up the target function.

                            if (ct.patchAbove)
                            {
                                memcpy(
                                    pHook->backup,
                                    (LPBYTE)pTarget - sizeof(JMP_REL),
                                    sizeof(JMP_REL) + sizeof(JMP_REL_SHORT));
                            }
                            else
                            {
                                memcpy(pHook->backup, pTarget, sizeof(JMP_REL));
                            }

                            if (ppOriginal != NULL)
                                *ppOriginal = pHook->pTrampoline;
```

【注】`patchAbove` 为真时，要改写的区域是“目标上方 5 字节 + 目标开头 2 字节”，共 7 字节，所以备份从 `pTarget - 5` 起读 7 字节；否则只备份开头 5 字节。备份用于 `MH_DisableHook` 时按字节写回，不依赖磁盘文件。

## 2. 写进目标的到底是什么字节

`trampoline.h:33-88` 用 `#pragma pack(push, 1)` 定义了固定长度的指令模板。它们决定“跳转”如何编码。

```c
// 原文：上游原文/MinHook/src/trampoline.h:42-56
// 32-bit direct relative jump/call.
typedef struct _JMP_REL
{
    UINT8  opcode;      // E9/E8 xxxxxxxx: JMP/CALL +5+xxxxxxxx
    INT32  operand;     // Relative destination address
} JMP_REL, *PJMP_REL, CALL_REL;

// 64-bit indirect absolute jump.
typedef struct _JMP_ABS
{
    UINT8  opcode0;     // FF25 00000000: JMP [+6]
    UINT8  opcode1;
    UINT32 dummy;
    UINT64 address;     // Absolute destination address
} JMP_ABS, *PJMP_ABS;
```

【注】`JMP_REL` 占 5 字节，这是所有内联钩子要凑齐的最小长度，也是 `sizeof(JMP_REL)` 在 `EnableHookLL` 里作为 `patchSize` 的原因。`operand` 是相对“下一条指令”的有符号 32 位位移，所以可跳范围约为目标前后各 2 GB；超过这个范围的替身函数不能直接写 `E9`，x64 下改用 `JMP_ABS`：`FF 25 00 00 00 00`（`jmp qword ptr [rip+0]`）后跟 8 字节绝对地址，共 14 字节，只能放在跳板或中转区里。

`trampoline.h:77-86` 的 `JCC_ABS` 处理 x64 没有“绝对间接条件跳转”的问题：先用 `7* 0E`（短条件跳转到跳过 14 字节的位置），再接一条 `FF 25` 绝对跳转。`JCC_ABS` 的 `jcc.opcode = 0x71 ^ cond`（`trampoline.c:243-247`）把条件取反，因为模板里的短跳是“条件不成立时跳过绝对跳转”。

## 3. 长度反汇编与指令搬迁

`trampoline.c:77` 的 `CreateTrampolineFunction` 从目标入口逐条取指令，直到累计长度首次达到或超过 5 字节，且停在一个完整指令边界上。

```c
// 原文：上游原文/MinHook/src/trampoline.c:120-146
    do
    {
        HDE       hs;
        UINT      copySize;
        LPVOID    pCopySrc;
        ULONG_PTR pOldInst = (ULONG_PTR)ct->pTarget     + oldPos;
        ULONG_PTR pNewInst = (ULONG_PTR)ct->pTrampoline + newPos;

        copySize = HDE_DISASM((LPVOID)pOldInst, &hs);
        if (hs.flags & F_ERROR)
            return FALSE;

        pCopySrc = (LPVOID)pOldInst;
        if (oldPos >= sizeof(JMP_REL))
        {
            // The trampoline function is long enough.
            // Complete the function with the jump to the target function.
#if defined(_M_X64) || defined(__x86_64__)
            jmp.address = pOldInst;
#else
            jmp.operand = (INT32)(pOldInst - (pNewInst + sizeof(jmp)));
#endif
            pCopySrc = &jmp;
            copySize = sizeof(jmp);

            finished = TRUE;
        }
```

【注】`hde64_disasm`（`src/hde/hde64.c`）返回长度并填充 `hde64s`；`F_ERROR` 表示遇到无法解码的字节，此时整个挂钩失败，返回 `MH_ERROR_UNSUPPORTED_FUNCTION`。`oldPos` 是已经在目标函数里“吃掉”的字节数，`newPos` 是跳板里已写入的字节数。累计长度够 5 字节后，不再复制下一条目标指令，而是追加一条跳回 `pTarget + oldPos` 的跳转：x64 用 14 字节的 `JMP_ABS` 填绝对地址，x86 用 5 字节的 `E9` 填相对位移。跳板末尾的这条跳转让调用者通过“原始函数指针”回到目标函数未受影响的后续逻辑。

```c
// 原文：上游原文/MinHook/src/trampoline.c:147-171
#if defined(_M_X64) || defined(__x86_64__)
        else if ((hs.modrm & 0xC7) == 0x05)
        {
            // Instructions using RIP relative addressing. (ModR/M = 00???101B)

            // Modify the RIP relative address.
            PUINT32 pRelAddr;

            // Avoid using memcpy to reduce the footprint.
#ifndef ALLOW_INTRINSICS
            memcpy(instBuf, (LPBYTE)pOldInst, copySize);
#else
            __movsb(instBuf, (LPBYTE)pOldInst, copySize);
#endif
            pCopySrc = instBuf;

            // Relative address is stored at (instruction length - immediate value length - 4).
            pRelAddr = (PUINT32)(instBuf + hs.len - ((hs.flags & 0x3C) >> 2) - 4);
            *pRelAddr
                = (UINT32)((pOldInst + hs.len + (INT32)hs.disp.disp32) - (pNewInst + hs.len));

            // Complete the function if JMP (FF /4).
            if (hs.opcode == 0xFF && hs.modrm_reg == 4)
                finished = TRUE;
        }
#endif
```

【注】`(hs.modrm & 0xC7) == 0x05` 表示 ModR/M 的 mod=00、r/m=101，即 `[rip+disp32]` 寻址。指令被搬到跳板后 RIP 变了，原位移必须重算：`((hs.flags & 0x3C) >> 2)` 从 HDE 的标志位取出立即数长度，位移字段位于“指令末尾 - 立即数长度 - 4”处；新位移 = 原目标地址 - 新下一条指令地址。若该 RIP 相对指令本身是 `FF /4`（间接 `jmp`），说明控制流在 5 字节内已经离开，函数到此结束。这一段只处理“取数据”的 RIP 相对指令；若被迁走的指令里包含 `call`/`jmp` 到明显无关位置，将在下面分支转为绝对跳转。

```c
// 原文：上游原文/MinHook/src/trampoline.c:173-215（节选）
        else if (hs.opcode == 0xE8)
        {
            // Direct relative CALL
            ULONG_PTR dest = pOldInst + hs.len + (INT32)hs.imm.imm32;
/* ... */
            pCopySrc = &call;
            copySize = sizeof(call);
        }
        else if ((hs.opcode & 0xFD) == 0xE9)
        {
            // Direct relative JMP (EB or E9)
            ULONG_PTR dest = pOldInst + hs.len;

            if (hs.opcode == 0xEB) // isShort jmp
                dest += (INT8)hs.imm.imm8;
            else
                dest += (INT32)hs.imm.imm32;

            // Simply copy an internal jump.
            if ((ULONG_PTR)ct->pTarget <= dest
                && dest < ((ULONG_PTR)ct->pTarget + sizeof(JMP_REL)))
            {
                if (jmpDest < dest)
                    jmpDest = dest;
            }
            else
            {
/* ... */
                pCopySrc = &jmp;
                copySize = sizeof(jmp);

                // Exit the function if it is not in the branch.
                finished = (pOldInst >= jmpDest);
            }
        }
```

【注】`E8` 是近调用，迁到跳板后改用 `CALL_ABS`（`FF 15 00 00 00 02` 后接一条跳过 8 字节的短跳，再放 8 字节目标地址），保持“调用后回到跳板内下一条指令”的行为。`E9`/`EB` 是近跳或短跳：如果目的地仍落在这 5 字节被覆盖区内，就记录 `jmpDest` 并原样复制（`copySize == hs.len`），这是函数开头的紧凑循环；如果跳到覆盖区之外，就在跳板里放 `JMP_ABS` 转过去，并且当已经越过了循环出口后结束搬迁。`trampoline.c:216-255` 对 `Jcc` 和 `LOOP/JCXZ` 做同类处理：跳到外部的小循环指令不支持（`return FALSE`），条件跳转在 x64 下改写为“取反条件 + 短跳 + 绝对跳转”。

```c
// 原文：上游原文/MinHook/src/trampoline.c:256-283（节选）
        else if ((hs.opcode & 0xFE) == 0xC2)
        {
            // RET (C2 or C3)

            // Complete the function if not in a branch.
            finished = (pOldInst >= jmpDest);
        }
        else if (hs.flags & F_RELATIVE)
        {
            // Other relative instructions, such as XBEGIN, are not supported.
            return FALSE;
        }

        // Can't alter the instruction length in a branch.
        if (pOldInst < jmpDest && copySize != hs.len)
            return FALSE;

        // Trampoline function is too large.
        if ((newPos + copySize) > TRAMPOLINE_MAX_SIZE)
            return FALSE;

        // Trampoline function has too many instructions.
        if (ct->nIP >= ARRAYSIZE(ct->oldIPs))
            return FALSE;

        ct->oldIPs[ct->nIP] = oldPos;
        ct->newIPs[ct->nIP] = newPos;
        ct->nIP++;
```

【注】`C2`/`C3` 是 `ret`，在非循环体内遇到即可结束搬迁；`F_RELATIVE` 覆盖 XBEGIN 等其它相对指令，不支持（返回失败）。循环体内不允许改变指令长度（`copySize != hs.len` 即失败），因为循环的跳转位移仍按原长度计算。`TRAMPOLINE_MAX_SIZE` 在 x64 下是 `MEMORY_SLOT_SIZE - sizeof(JMP_ABS)`（`trampoline.c:55`），即 64 字节槽位留出末尾绝对跳转后最多 50 字节；`oldIPs[8]` 限制最多记录 8 个边界。任一限制触发都使 `MH_CreateHook` 返回 `MH_ERROR_UNSUPPORTED_FUNCTION`，调用方需要换挂钩点或换引擎。

## 4. 函数太短时的热补丁区（patchAbove）

```c
// 原文：上游原文/MinHook/src/trampoline.c:295-324（节选）
    // Is there enough place for a long jump?
    if (oldPos < sizeof(JMP_REL)
        && !IsCodePadding((LPBYTE)ct->pTarget + oldPos, sizeof(JMP_REL) - oldPos))
    {
        // Is there enough place for a short jump?
        if (oldPos < sizeof(JMP_REL_SHORT)
            && !IsCodePadding((LPBYTE)ct->pTarget + oldPos, sizeof(JMP_REL_SHORT) - oldPos))
        {
            return FALSE;
        }

        // Can we place the long jump above the function?
        if (!IsExecutableAddress((LPBYTE)ct->pTarget - sizeof(JMP_REL)))
            return FALSE;

        if (!IsCodePadding((LPBYTE)ct->pTarget - sizeof(JMP_REL), sizeof(JMP_REL)))
            return FALSE;

        ct->patchAbove = TRUE;
    }

#if defined(_M_X64) || defined(__x86_64__)
    // Create a relay function.
    jmp.address = (ULONG_PTR)ct->pDetour;

    ct->pRelay = (LPBYTE)ct->pTrampoline + newPos;
    memcpy(ct->pRelay, &jmp, sizeof(jmp));
#endif

    return TRUE;
```

【注】`IsCodePadding`（`trampoline.c:61-74`）只接受整段相同的 `00`、`90` 或 `CC` 填充。当函数开头能在 5 字节内以 `ret`/`jmp` 结束（`oldPos < 5`）时，5 字节跳转放不下：如果函数开头已自带 2 字节短跳空间（`JMP_REL_SHORT`），再看函数入口上方 5 字节是否可执行且全是填充。两处都满足时 `patchAbove = TRUE`，启停时按 `hook.c:400-427`：长跳转写到 `pTarget - 5`，目标开头 2 字节写 `EB F9`（`0xF9 = -7`，短跳回上方长跳转），这样用满 7 字节也绕开了“函数太短”。

x64 下无论是否 patchAbove，都会在跳板尾部追加一个 `pRelay`：内容是 `FF 25 00 00 00 00` + `pDetour` 地址。`hook.c:606-610` 把 `pHook->pDetour` 设为 `ct.pRelay` 而不是用户传入的替身地址。原因是跳板本身就分配在目标 ±1 GB 内，从目标写 `E9 rel32` 可以直接跳到同区域的 `pRelay`，再由 `pRelay` 做 64 位绝对间接跳转去任何地址；替身函数不必受 ±2 GB 约束。

## 5. 启停：冻结线程、写 5 字节、改指令指针

```c
// 原文：上游原文/MinHook/src/hook.c:393-439
static MH_STATUS EnableHookLL(UINT pos, BOOL enable)
{
    PHOOK_ENTRY pHook = &g_hooks.pItems[pos];
    DWORD  oldProtect;
    SIZE_T patchSize    = sizeof(JMP_REL);
    LPBYTE pPatchTarget = (LPBYTE)pHook->pTarget;

    if (pHook->patchAbove)
    {
        pPatchTarget -= sizeof(JMP_REL);
        patchSize    += sizeof(JMP_REL_SHORT);
    }

    if (!VirtualProtect(pPatchTarget, patchSize, PAGE_EXECUTE_READWRITE, &oldProtect))
        return MH_ERROR_MEMORY_PROTECT;

    if (enable)
    {
        PJMP_REL pJmp = (PJMP_REL)pPatchTarget;
        pJmp->opcode = 0xE9;
        pJmp->operand = (INT32)((LPBYTE)pHook->pDetour - (pPatchTarget + sizeof(JMP_REL)));

        if (pHook->patchAbove)
        {
            PJMP_REL_SHORT pShortJmp = (PJMP_REL_SHORT)pHook->pTarget;
            pShortJmp->opcode = 0xEB;
            pShortJmp->operand = (INT8)(0 - (sizeof(JMP_REL_SHORT) + sizeof(JMP_REL)));
        }
    }
    else
    {
        if (pHook->patchAbove)
            memcpy(pPatchTarget, pHook->backup, sizeof(JMP_REL) + sizeof(JMP_REL_SHORT));
        else
            memcpy(pPatchTarget, pHook->backup, sizeof(JMP_REL));
    }

    VirtualProtect(pPatchTarget, patchSize, oldProtect, &oldProtect);

    // Just-in-case measure.
    FlushInstructionCache(GetCurrentProcess(), pPatchTarget, patchSize);

    pHook->isEnabled   = enable;
    pHook->queueEnable = enable;

    return MH_OK;
}
```

【注】`operand` 以 `pPatchTarget + 5` 为基准计算，即相对跳转按“下一条指令”寻址。写入前把 5 或 7 字节临时改为 `PAGE_EXECUTE_READWRITE`，写完恢复旧保护值并刷新指令缓存。停用时按备份原样回写，因此对“本来就有其它钩子”的目标会覆盖掉先前内容（见第 7 节限制）。x86 下 5 字节写入不是原子操作，启用和停用都必须让其它线程停在安全位置，这由外层 `EnableHook` 的 `Freeze`/`Unfreeze` 保证，`EnableHookLL` 自身不冻结线程。

```c
// 原文：上游原文/MinHook/src/hook.c:163-183（节选）
static DWORD_PTR FindOldIP(PHOOK_ENTRY pHook, DWORD_PTR ip)
{
    UINT i;

    if (pHook->patchAbove && ip == ((DWORD_PTR)pHook->pTarget - sizeof(JMP_REL)))
        return (DWORD_PTR)pHook->pTarget;

    for (i = 0; i < pHook->nIP; ++i)
    {
        if (ip == ((DWORD_PTR)pHook->pTrampoline + pHook->newIPs[i]))
            return (DWORD_PTR)pHook->pTarget + pHook->oldIPs[i];
    }

#if defined(_M_X64) || defined(__x86_64__)
    // Check relay function.
    if (ip == (DWORD_PTR)pHook->pDetour)
        return (DWORD_PTR)pHook->pTarget;
#endif

    return 0;
}
```

【注】`FindOldIP` 与 `FindNewIP`（`hook.c:186-196`）成对使用：停用钩子时，若某个线程的 RIP/RIP 落在跳板内被迁走指令的边界上（`pTrampoline + newIPs[i]`），要改回目标函数的对应边界；若停在 `pRelay` 入口，改回 `pTarget`；若停在 `pTarget - 5`（patchAbove 的长跳转），改回 `pTarget`。启用时反向把 `pTarget + oldIPs[i]` 改到跳板里的新位置。这就是 `MEMORY_SLOT_SIZE` 跳板必须记录每个指令边界的原因：线程可能停在半条指令中间吗？不会，线程只在指令边界被挂起，但边界可能正好落在被覆盖的 5 字节内。

```c
// 原文：上游原文/MinHook/src/hook.c:328-366（节选）
static MH_STATUS Freeze(PFROZEN_THREADS pThreads, UINT pos, UINT action)
{
/* ... */
    if (!EnumerateThreads(pThreads))
    {
        status = MH_ERROR_MEMORY_ALLOC;
    }
    else if (pThreads->pItems != NULL)
    {
        UINT i;
        for (i = 0; i < pThreads->size; ++i)
        {
            HANDLE hThread = OpenThread(THREAD_ACCESS, FALSE, pThreads->pItems[i]);
            BOOL suspended = FALSE;
            if (hThread != NULL)
            {
                DWORD result = SuspendThread(hThread);
                if (result != 0xFFFFFFFF)
                {
                    suspended = TRUE;
                    ProcessThreadIPs(hThread, pos, action);
                }
                CloseHandle(hThread);
            }

            if (!suspended)
            {
                // Mark thread as not suspended, so it's not resumed later on.
                pThreads->pItems[i] = 0;
            }
        }
    }

    return status;
}
```

【注】`EnumerateThreads`（`hook.c:263-325`）用 `CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0)` 取系统线程快照，只挑当前进程、排除当前线程；`THREAD_ACCESS`（`hook.c:57-58`）要求 `THREAD_SUSPEND_RESUME | THREAD_GET_CONTEXT | THREAD_QUERY_INFORMATION | THREAD_SET_CONTEXT`。`SuspendThread` 失败的线程不会被恢复也不会被修改。这套做法有已知窗口：新线程可能在枚举之后、写入之前创建，而 MinHook 不拦截 `CreateThread`；对刚创建尚未运行的线程也未必能改到上下文。因此它是“尽力降低竞争窗口”，不是原子替换。

## 6. 跳板内存从哪里来

```c
// 原文：上游原文/MinHook/src/buffer.c:32-36
// Size of each memory block. (= page size of VirtualAlloc)
#define MEMORY_BLOCK_SIZE 0x1000

// Max range for seeking a memory block. (= 1024MB)
#define MAX_MEMORY_RANGE 0x40000000
```

```c
// 原文：上游原文/MinHook/src/buffer.c:151-172（节选）
static PMEMORY_BLOCK GetMemoryBlock(LPVOID pOrigin)
{
    PMEMORY_BLOCK pBlock;
#if defined(_M_X64) || defined(__x86_64__)
    ULONG_PTR minAddr;
    ULONG_PTR maxAddr;

    SYSTEM_INFO si;
    GetSystemInfo(&si);
    minAddr = (ULONG_PTR)si.lpMinimumApplicationAddress;
    maxAddr = (ULONG_PTR)si.lpMaximumApplicationAddress;

    // pOrigin +/- 512MB
    if ((ULONG_PTR)pOrigin > MAX_MEMORY_RANGE && minAddr < (ULONG_PTR)pOrigin - MAX_MEMORY_RANGE)
        minAddr = (ULONG_PTR)pOrigin - MAX_MEMORY_RANGE;

    if (maxAddr > (ULONG_PTR)pOrigin + MAX_MEMORY_RANGE)
        maxAddr = (ULONG_PTR)pOrigin + MAX_MEMORY_RANGE;

    // Make room for MEMORY_BLOCK_SIZE bytes.
    maxAddr -= MEMORY_BLOCK_SIZE - 1;
#endif
```

【注】注释写 “pOrigin +/- 512MB”，而常量 `MAX_MEMORY_RANGE` 是 `0x40000000`（1 GiB）；以常量与比较表达式为准，注释与数值不一致。搜索范围限制在目标地址前后各 1 GiB 内，是为了让跳板与目标之间能用 5 字节 `E9 rel32` 互跳。随后 `FindPrevFreeRegion` / `FindNextFreeRegion`（`buffer.c:89-147`）按 `si.dwAllocationGranularity`（通常 64 KiB）向下、向上找 `MEM_FREE` 区域，再以 `VirtualAlloc(pAlloc, 0x1000, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE)` 申请（`buffer.c:197-198`、`214-215`）。

```c
// 原文：上游原文/MinHook/src/buffer.c:226-241（节选）
    if (pBlock != NULL)
    {
        // Build a linked list of all the slots.
        PMEMORY_SLOT pSlot = (PMEMORY_SLOT)pBlock + 1;
        pBlock->pFree = NULL;
        pBlock->usedCount = 0;
        do
        {
            pSlot->pNext = pBlock->pFree;
            pBlock->pFree = pSlot;
            pSlot++;
        } while ((ULONG_PTR)pSlot - (ULONG_PTR)pBlock <= MEMORY_BLOCK_SIZE - MEMORY_SLOT_SIZE);

        pBlock->pNext = g_pMemoryBlocks;
        g_pMemoryBlocks = pBlock;
    }

    return pBlock;
```

【注】一块 4 KiB 页被切成若干 `MEMORY_SLOT_SIZE` 字节的槽位（x64 为 64 字节，x86 为 32 字节，见 `buffer.h:33-35`），整块以 `PAGE_EXECUTE_READWRITE` 提交且申请后长期保留。从检测视角看，这会在模块之外留下“无镜像后备、可写又可执行、内容以 `E8`/`E9`/`FF 25` 开头”的小块内存；`UninitializeBuffer`（`buffer.c:74-85`）在 `MH_Uninitialize` 时整块 `VirtualFree(MEM_RELEASE)`。

## 7. 能做什么、做不到什么

- **同一目标重复挂钩**：`MH_CreateHook` 通过 `FindHookEntry` 查重（`hook.c:589-590`），已有条目返回 `MH_ERROR_ALREADY_CREATED`，不会在原钩子上叠加第二层。若目标入口已经被第三方改成 `E9`，HDE 会把这条 `E9` 当作一条 5 字节跳转搬进跳板并转为绝对跳转，等于“保留原钩子并把自己的钩子挂在它前面”；但 `MH_DisableHook` 时用备份 `E9` 原样写回，第三方钩子同样恢复，第二层的状态取决于谁先停用。
- **线程与上下文**：只处理同一进程内的线程；跨进程写代码需要 `WriteProcessMemory`/`VirtualProtectEx`，不在库内。
- **不受 2 GB 限制的是替身函数**（经 relay），受限制的是跳板必须就近分配；地址空间碎片化时可能返回 `MH_ERROR_MEMORY_ALLOC`（`hook.c:592-593`、`653`）。
- **不处理** `syscall` 指令本身、不处理内核回调、也不判断目标是否已被 EDR 挂钩；它只忠实地把“入口前若干完整指令”搬走。
