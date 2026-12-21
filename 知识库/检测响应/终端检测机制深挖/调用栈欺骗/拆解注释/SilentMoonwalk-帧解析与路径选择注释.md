# 拆解注释：`SilentMoonwalk.cpp` 的帧解析与路径选择（含 `Common.h`、`Spoof.h`、`Functions.h`）

- 原文件：`上游原文/SilentMoonwalk/SilentMoonwalk/SilentMoonwalk.cpp`，行范围 1–1248（本注释覆盖 11–207、211–348、359–585、587–786、788–983、1095–1124）
- 配套：`上游原文/SilentMoonwalk/SilentMoonwalk/include/Common.h`（`UNWIND_INFO`/`UNWIND_CODE`/`UNWIND_OP_CODES`，行 81–213，自定义 `rand` 行 327–338）、`include/Spoof.h`（行 3–59）、`include/Functions.h`（行 42–60）
- 上游：klezvirus/SilentMoonwalk，commit `c9ad49f9d0a0e84c6345a991b82e011b03f6f8a6`，BSD-3-Clause（`上游原文/SilentMoonwalk/LICENSE`）
- 说明：代码为节选，行号对应上游文件；注释为整理者所加。仅静态阅读，未编译、未运行。

## 1. 模式切换与入口（行 12–30、57–92）

```cpp
#define TARGET 1                  // 12 0=getchar, 1=MessageBoxA(4 参), 2=ShellExecuteA(6 参)
// 0: We use JOP gadget to desync the stack
// 1: We use two artificial frames to emulate thread stack initialization
#define CALL_STACK_TYPE 0         // 18 默认 DESYNC；改为 1 走 Synthetic
#if (CALL_STACK_TYPE == 1)
#define SPOOF_CALL spoof_call_synthetic
#else
#define SPOOF_CALL spoof_call
#endif
SPOOFER sConfig;                  // 29 全局配置，汇编直接读它的字段
PVOID returnAddress;              // 30
```

```cpp
    ntdllBase       = (HMODULE)GetModule(NTDLL_HASH);        // 57-59 用哈希遍历 PEB 取模块基址
    kernelBase      = (HMODULE)GetModule(KERNELBASE_HASH);
    kernel32Base    = (HMODULE)GetModule(KERNEL32DLL_HASH);
    pRuntimeFunctionTable = (PERF)(GetExceptionDirectoryAddress(kernelBase, &runtimeFunctionTableSize)); // 60 .pdata 414 号目录项
    rtLastIndex     = (DWORD)(runtimeFunctionTableSize / 12); // 61 每项 RUNTIME_FUNCTION 12 字节
    addRspGadget    = ADD_RSP_0x38;                           // 67 0x4883C438
```

```cpp
    custom_memset(&sConfig, 0, sizeof(SPOOFER)); // 79
    sConfig.KernelBaseAddress = (PVOID)kernelBase; // 82
    sConfig.KernelBaseAddressEnd = (PVOID)((UINT64)kernelBase + 0x368cc4); // 84 作者注：completely useless
    srand(SEED);                                 // 87 SEED=123456，Common.h:11
    if (CALL_STACK_TYPE != 1) {
        skip_pop_rsp_frame++;                    // 89-92 注释：多数 Windows 上第一个 pop rbp 帧不合适
    }
```

行 60–61 是整份代码的地基：`GetExceptionDirectoryAddress`（`AddressHunter.h:337-346`）读 `DataDirectory[3]`（IMAGE_DIRECTORY_ENTRY_EXCEPTION，即 `.pdata`），`/12` 是把“字节数”换成“项数”的朴素写法（作者没有校验大小是否能整除 12）。

## 2. 线程入口两帧的帧大小（行 99–135）

```cpp
    PVOID pBaseThreadInitThunk = (PVOID)GetSymbolAddress(kernel32Base, "BaseThreadInitThunk"); // 99
    PVOID pRtlUserThreadStart  = (PVOID)GetSymbolAddress(ntdllBase, "RtlUserThreadStart");      // 100
    f = RTFindFunctionByAddress((UINT64)kernel32Base, (UINT64)pBaseThreadInitThunk - (UINT64)kernel32Base); // 106
    if (NULL != f) {
        ui = (PUNWIND_INFO)((UINT64)kernel32Base + (DWORD)f->UnwindData); // 109
        GetStackFrameSizeIgnoringUwopSetFpreg(kernel32Base, (PVOID)ui, &stackSizeOf); // 110
        sConfig.BaseThreadInitThunkAddress  = (PVOID)pBaseThreadInitThunk;   // 113
        sConfig.BaseThreadInitThunkFrameSize = (UINT64)stackSizeOf;           // 114
    }
```

对 `RtlUserThreadStart` 行 121–135 重复同一流程，存入 `RtlUserThreadStartAddress`/`RtlUserThreadStartFrameSize`。这两个值只有 Synthetic 路径用（`SyntheticSpoofer.asm:126-150`）。

## 3. 目标函数与栈上参数（行 145–185）

```cpp
    if (TARGET == 1){                                      // 149 MessageBoxA 4 参：全在寄存器
        sConfig.SpoofFunctionPointer = (PVOID)GetProcAddress(user32, "MessageBoxA");
        sConfig.Nargs = 4;
        sConfig.Arg01 = NULL; sConfig.Arg02 = (PVOID)&"This call was spoofed successfully!";
        sConfig.Arg03 = (PVOID)&"Result of the call"; sConfig.Arg04 = MB_OK;
    } else if (TARGET == 2){                               // 157 ShellExecuteA 6 参：2 个栈参数
        sConfig.SpoofFunctionPointer = (PVOID)GetProcAddress(shell32, "ShellExecuteA");
        sConfig.Nargs = 6;
        sConfig.Arg05 = NULL; sConfig.Arg06 = (PVOID)5;
    }
    addRspGadget += ((0x08 * sConfig.Nargs) << 24);        // 175 把 (8*Nargs) 加进 add rsp 的立即数字节（第 3 字节）
    custom_memset(&addRspGadget, 0, 8);                    // 178 清栈上残留
    returnAddress = (PVOID)_AddressOfReturnAddress();      // 182 不用 _ReturnAddress（行 181 注释说它“doesn't work as expected”）
    sConfig.ReturnAddress = (PVOID)returnAddress;          // 185
```

行 175 是全文件最“巧”的一处：`add rsp, imm8` 的机器码是 `48 83 C4 XX`，`XX` 在最高字节（小端序下即第 4 字节）。`ADD_RSP_0x38 = 0x4883C438`，`+ ((8*Nargs) << 24)` 就是把 `0x38` 改成 `0x38 + 8*Nargs`，让 gadget 在返回前额外弹掉 Nargs 个栈参数（x64 调用约定要求调用者清栈）。注意这只对 Nargs ≤ 12（`0x38+8*12 = 0x98` ≤ 0xFF）成立；`FindGadget` 里同样的计算（行 297–299）只在 `CALL_STACK_TYPE == 1`（Synthetic）时执行，而 main 行 175 的 `addRspGadget` 是一个未被后续使用的局部变量（实际生效的是 `FindGadget` 内部的局部同名变量）。

## 4. 主循环（行 190–207）

```cpp
    for (int iterations = 0; iterations < 10; iterations++) { // 190
        sConfig.FirstFrameRandomOffset  = ((UINT64)rand());   // 194
        sConfig.SecondFrameRandomOffset = ((UINT64)rand());   // 195
        FindProlog(kernelBase, pRuntimeFunctionTable, rtLastIndex, &stackSize, &rtSaveIndex, &skip_prolog_frame, &rtTargetOffset); // 197
        stackOffsetWhereRbpIsPushed = FindPushRbp(kernelBase, pRuntimeFunctionTable, rtLastIndex, &stackSize, &rtSaveIndex, &skip_pop_rsp_frame, &rtTargetOffset); // 198
        FindGadget(kernelBase, pRuntimeFunctionTable, rtLastIndex, &stackSize, &rtSaveIndex, &skip_jmp_gadget, 0);     // 202
        FindGadget(kernelBase, pRuntimeFunctionTable, rtLastIndex, &stackSize, &rtSaveIndex, &skip_stack_pivot_gadget, 1); // 203
        SPOOF_CALL(&sConfig);                                 // 205
        Sleep(2000);                                          // 206
    }
```

10 次迭代每次都换一对随机偏移与换一组候选帧/gadget（`skip_*` 持久化并递增），所以从外部看每次调用栈都不同。`FindProlog` 写 `FirstFrameFunctionPointer`/`FirstFrameSize`，`FindPushRbp` 写 `SecondFrameFunctionPointer`/`SecondFrameSize`/`StackOffsetWhereRbpIsPushed`，两个 `FindGadget` 分别写 `JmpRbx*` 与 `AddRspX*`。

## 5. 三类“候选帧”的筛选（行 211–348）

```cpp
DWORD FindProlog(...) {                              // 211
    for (DWORD i = 0; i < rtLastIndex; i++) {        // 217
        unwindInfo = (PUNWIND_INFO)((UINT64)moduleBase + (DWORD)pRuntimeFunctionTable[i].UnwindData); // 220
        status = GetStackFrameSize(moduleBase, (PVOID)unwindInfo, stackSize); // 221
        if (status != 0) {                           // 223 非 0 即“以 UWOP_SET_FPREG 收尾”的对外帧
            suitableFrames++;
            if (*skip >= suitableFrames) continue;   // 225-228
            *skip = suitableFrames; *prtSaveIndex = i; break; // 229-233
        }
    }
    *rtTargetOffset = (DWORD64)((UINT64)moduleBase + pRuntimeFunctionTable[*prtSaveIndex].BeginAddress); // 237
    sConfig.FirstFrameFunctionPointer = (PVOID)*rtTargetOffset; // 238
    sConfig.FirstFrameSize = *stackSize;                        // 239
}
```

`GetStackFrameSize` 的返回值不是“大小”，而是 `UWOP_SET_FPREG_HIT`（行 880–885、980）：即该函数在 prolog 里用 `lea rbp, [rsp+…]` 建立了帧指针，而不是“只有 push/alloca”的普通叶函数。作者用这类帧当“第一帧”，是因为它们最像“一个我方的合法中间函数”。

```cpp
DWORD FindPushRbp(...) {                             // 249
    ...
    status = GetStackFrameSizeWhereRbpIsPushedOnStack(moduleBase, (PVOID)unwindInfo, stackSize); // 259
    if (0 != status) { ... 跳过 *skip 个后选中 ... *prtSaveIndex = i; break; } // 261-272
    sConfig.SecondFrameFunctionPointer = (PVOID)*rtTargetOffset; // 276
    sConfig.SecondFrameSize = *stackSize;                        // 277
    sConfig.StackOffsetWhereRbpIsPushed = status;                 // 278 返回值即 rbp 被推入栈的位置
}
```

`SecondFrame` 必须是“push rbp”型函数：因为第一帧的返回地址要写在“第二帧的 push rbp 位置”（`DesyncSpoofer.asm:115-117`）。`GetStackFrameSizeWhereRbpIsPushedOnStack` 的返回值（行 359–585）既是候选标记也是那个偏移。

```cpp
VOID FindGadget(..., DWORD gadgetType) {             // 290
    DWORD addRspGadget = ADD_RSP_0x38;               // 294
    if(CALL_STACK_TYPE == 1) addRspGadget += ((0x08 * sConfig.Nargs) << 24); // 297-299
    for (DWORD i = 0; i < rtLastIndex; i++) {        // 301
        for (UINT64 j = moduleBase + BeginAddress; j < moduleBase + EndAddress; j++) { // 304 逐字节扫函数体
            if ((*(DWORD*)j == addRspGadget && *(BYTE*)(j+4) == RET && gadgetType == 1)
                || (*(WORD*)j == JMP_RBX && gadgetType == 0)) { // 306 命中两种 gadget 之一
                *stackSize = 0;
                unwoundInfo = ...;
                status = GetStackFrameSizeIgnoringUwopSetFpreg(moduleBase, unwindInfo, stackSize); // 310
                if (status != 0) { gadgets++; if (*skip >= gadgets) continue; *skip = gadgets;
                    if (gadgetType == 1) { sConfig.AddRspXGadget = (PVOID)j; sConfig.AddRspXGadgetFrameSize = *stackSize; }
                    else { sConfig.JmpRbxGadget = (PVOID)j; sConfig.JmpRbxGadgetFrameSize = *stackSize; }
                    break; // 338
                }
            }
        }
        if (gadgetFound) break;                      // 342-344
    }
}
```

要点：gadget 必须落在“能被 unwind”的函数体内（行 310 的 frame size != 0），这样回溯器扫到 mid-function 的 gadget 地址时，仍能用该函数的 `.pdata` 反推出一个正常帧，不会出现“找不到函数表项”。逐字节扫描且只认 `0x23 0xff` 两字节，可能误命中数据区或更长指令的中间字节，这是粗糙但可用的做法。

## 6. 三个帧大小/偏移解析器（行 359–983）

三者共享同一骨架：`while (nodeIndex < countOfCodes)` 遍历 `UNWIND_CODE`，用 `UNWIND_OP_CODES`（`Common.h:156-213`）逐操作数累加 `*targetStackOffset`；`UNW_FLAG_CHAININFO`（`Common.h:41` `BitChainInfo`）时递归到 `GetChainedFunctionEntry`（`Common.h:114-115`）指向的父函数。

```cpp
DWORD GetStackFrameSizeWhereRbpIsPushedOnStack(...) { // 359
    ...
    case UWOP_PUSH_NONVOL:                            // 388
        if (unwindCode->OpInfo == RSP) return 0;      // 390 压 rsp 的帧不可用
        if (unwindCode->OpInfo == RBP && RBP_PUSHED) return 0; // 394 重复 push rbp
        else if (unwindCode->OpInfo == RBP) {          // 397 找到 push rbp：记下偏移
            saveStackOffset = *targetStackOffset; RBP_PUSHED = 1;
        }
        *targetStackOffset += 8;                      // 402
        break;
    case UWOP_ALLOC_SMALL:                            // 443
        *targetStackOffset += 8 * (unwindCode->OpInfo + 1); // 447
        break;
    case UWOP_SET_FPREG:                              // 451
        return 0;                                     // 452 本路径不接受建立帧指针的帧
    case UWOP_SAVE_NONVOL:                            // 455
        ...                                           // 455-492 恢复 backupStackOffset，并把 saveStackOffset 记在 rbp 上
    case UWOP_SAVE_XMM128: /* TODO */                 // 528-538
    case UWOP_PUSH_MACH_FRAME:                        // 550 机器帧：条件 +0x40 或 +0x48
    ...
    if (BitChainInfo(unwindInfo->Flags)) { ... return GetStackFrameSize(...); } // 571-580
    return saveStackOffset;                           // 582 返回值 = push rbp 位置；0 表示不合用
}
```

```cpp
DWORD GetStackFrameSizeIgnoringUwopSetFpreg(...) {    // 587
    ...
    case UWOP_SET_FPREG:                              // 670
        // IGNORED                                      // 671 忽略“建立帧指针”，继续累计
        break;
    ...
    return *targetStackOffset;                        // 帧大小
}
```

```cpp
DWORD GetStackFrameSize(...) {                        // 788
    ...
    case UWOP_PUSH_NONVOL:                            // 815
        if (unwindCode->OpInfo == RSP && !UWOP_SET_FPREG_HIT) return 0; // 817
        *targetStackOffset += 8; break;               // 821
    case UWOP_SET_FPREG:                              // 870
        if (BitEHandler(unwindInfo->Flags) && BitChainInfo(unwindInfo->Flags)) return 0; // 877
        UWOP_SET_FPREG_HIT = TRUE;                    // 881
        frameSize = -0x10 * (unwindInfo->FrameOffset); // 883 帧指针相对 rsp 的偏移
        *targetStackOffset += frameSize;              // 884
        break;
    case UWOP_SAVE_NONVOL:                            // 888
        if (unwindCode->OpInfo == RBP || unwindCode->OpInfo == RSP) return 0; // 893
        ...
    ...
    if (BitChainInfo(unwindInfo->Flags)) { ... return GetStackFrameSize(...); } // 969-978
    return UWOP_SET_FPREG_HIT;                        // 980 返回值是“是否为 SET_FPREG 帧”的标记
}
```

三个函数共同处理的 `UNWIND_CODE` 结构来自 `Common.h:81-88`（位域：`CodeOffset` 1 字节，`UnwindOp:4`、`OpInfo:4`）。注意 `UWOP_EPILOG`、`UWOP_SAVE_XMM128` 等被作者标注 TODO 直接跳过（行 528–538），`UWOP_ALLOC_LARGE` 在 `OpInfo==1` 时要再读一个 slot 拼 32 位大小（行 845–857）。这些取舍意味着：遇到使用了未处理 opcode 的现代 Windows 函数（如带 shrink-wrapping 或 AVX 保存的），返回值可能不合用，但作者用“多候选、跳过前 N 个”的循环来绕过个别坏帧。

## 7. 定位函数的两个 helpers（行 1095–1124）

```cpp
PIMAGE_RUNTIME_FUNCTION_ENTRY RTFindFunctionByAddress(UINT64 modulelBase, DWORD64 functionOffset) { // 1095
    pRuntimeFunctionTable   = (PRUNTIME_FUNCTION)(GetExceptionDirectoryAddress((HMODULE)modulelBase, &tSize)); // 1101
    pImageExportDirectory   = (PIMAGE_EXPORT_DIRECTORY)(GetExportDirectoryAddress((HMODULE)modulelBase)); // 1102
    for (DWORD i = 0; i < pImageExportDirectory->NumberOfFunctions; i++) { // 1104 注意：用“导出函数数”而非“异常表项数”
        if (pRuntimeFunctionTable[i].BeginAddress == functionOffset) return pRuntimeFunctionTable + i; // 1106-1108
    }
    return NULL;
}
```

行 1104 的上界用错了表：循环上界是导出表项数 `NumberOfFunctions`，却去访问 `.pdata` 的 `pRuntimeFunctionTable[i]`。对 kernel32/ntdll 来说导出数通常远小于异常表项数，所以结果“碰巧能工作”，但这是明显写法的缺陷，换版本可能提前返回 NULL，导致 行 117–119/133–135 打印 “Function ... not found”，进而 Synthetic 路径 `FrameSize=0`、造出的栈会错位。

## 8. 要点

- `CALL_STACK_TYPE` 决定走 `spoof_call`（Desync）或 `spoof_call_synthetic`；`TARGET` 决定被“顶替”的目标函数与参数。
- 伪造所需的三类素材全部从 kernelbase 的 `.pdata`（异常目录）在线发现：SET_FPREG 帧、push rbp 帧、函数体内的 `jmp [rbx]` / `add rsp, X; ret` gadget。没有硬编码任何偏移，除了 `ADD_RSP_0x38` 的初值和两个帧入口的 `+0x21`/`+0x14`。
- 帧大小解析器只覆盖了 10 个 x64 opcode 的一部分，`EPILOG`/`SAVE_XMM128` 等直接跳过；`UWOP_SET_FPREG` 在三个函数里语义不同（desync 用来排除、ignoring 用来忽略、GetStackFrameSize 用它判定“对外帧”）。
- `rtLastIndex = size/12`、`RTFindFunctionByAddress` 的导出数上界、`0x368cc4` 硬编码、`+0x21/+0x14` 经验偏移，都是与具体 Windows 版本强绑定的点。
