# SysWhispers2 关键代码注释：地址排序解析 SSN 与 WhisperMain

对应原文：`上游原文/SysWhispers2/data/base.c`、`data/base.h`、`syswhispers.py`。上游 `jthuraisamy/SysWhispers2`，提交 `05ad0d9ec769fac2776c992d2cb55b09bd604f9a`，Apache-2.0。代码块保留原文，行号指原文行号；`//` 或 `;` 后的中文为库内补写注释。

## 1. 哈希与表结构（`base.h:11-30`，`base.c:18-30`）

```c
#define SW2_SEED <SEED_VALUE>          // 生成时替换为 2^28..2^32-1 的随机种子，每个载荷不同
#define SW2_ROR8(v) (v >> 8 | v << 24) // 32 位循环右移 8 位；SW2_ROX8 依种子奇偶选左/右移
#define SW2_MAX_ENTRIES 500            // 列表上限，Zw* 导出超过 500 个时会被截断
#define SW2_RVA2VA(Type, DllBase, Rva) (Type)((ULONG_PTR) DllBase + Rva)

typedef struct _SW2_SYSCALL_ENTRY {
    DWORD Hash;    // 函数名的 32 位滚动哈希
    DWORD Address; // 函数 RVA，用于按地址排序
} SW2_SYSCALL_ENTRY;
```

```c
DWORD SW2_HashSyscall(PCSTR FunctionName)          // base.c:18：输入 "ZwXxx\0"
{
    DWORD i = 0;
    DWORD Hash = SW2_SEED;
    while (FunctionName[i])
    {
        // 每次从当前字节起读一个 WORD（越过 1 字节，即按 2 字节段滑动），
        // 末尾不足 2 字节时读到的是 '\0' 加后续 1 字节，仍按原文算法执行
        WORD PartialName = *(WORD*)((ULONG64)FunctionName + i++);
        Hash ^= PartialName + SW2_ROR8(Hash);       // 异或前先做循环右移，种子决定初值
    }
    return Hash;
}
```

`syswhispers.py:820-829` 的 `_get_function_hash` 是同一算法的生成端实现：名字先 `replace('Nt','Zw',1)` 并追加 `\0`，按 2 字节 `struct.unpack('<H')` 分块，`hash ^= partial + ror8(hash)`。生成端与运行端必须完全一致，否则运行时找不到函数。32 位哈希存在碰撞可能，种子随机化防的是静态特征而不是碰撞。

## 2. 遍历 PEB 找 ntdll（`base.c:32-75`）

```c
BOOL SW2_PopulateSyscallList(void)
{
    if (SW2_SyscallList.Count) return TRUE;      // 已填充过直接返回，列表是进程级缓存

#if defined(_WIN64)
    PSW2_PEB Peb = (PSW2_PEB)__readgsqword(0x60); // x64：gs:[60h] = PEB
#else
    PSW2_PEB Peb = (PSW2_PEB)__readfsdword(0x30); // x86：fs:[30h] = PEB
#endif
    PSW2_PEB_LDR_DATA Ldr = Peb->Ldr;
    ...
    // 从 InMemoryOrderModuleList 尾部（Reserved2[1]）沿 Reserved1[0] 走；
    // 不假设 ntdll 是第几个模块，而是解析每个模块的导出目录名来确认
    for (LdrEntry = (PSW2_LDR_DATA_TABLE_ENTRY)Ldr->Reserved2[1]; LdrEntry->DllBase != NULL; LdrEntry = ...)
    {
        ...
        PCHAR DllName = SW2_RVA2VA(PCHAR, DllBase, ExportDirectory->Name);
        if ((*(ULONG*)DllName | 0x20202020) != 'ldtn') continue;   // 前 4 字节转小写后应为 "ntdl"
        if ((*(ULONG*)(DllName + 4) | 0x20202020) == 'ld.l') break; // 后 4 字节为 "l.dl" → ntdll.dll
    }
```

`Reserved1`/`Reserved2` 是作者为避开结构体字段名差异而起的占位名：`LDR_DATA_TABLE_ENTRY` 里 `Reserved1[0]` 对应 `InMemoryOrderLinks.Flink`（下一个节点），`Reserved2[1]` 对应 `InMemoryOrderLinks.Blink` 方向遍历的起点。用 `| 0x20202020` 把 ASCII 大写转小写再比较，避免模块名大小写差异。

## 3. 收集 `Zw*` 导出并排序（`base.c:77-125`）

```c
    DWORD NumberOfNames = ExportDirectory->NumberOfNames;
    PDWORD Functions = SW2_RVA2VA(PDWORD, DllBase, ExportDirectory->AddressOfFunctions);
    PDWORD Names     = SW2_RVA2VA(PDWORD, DllBase, ExportDirectory->AddressOfNames);       // 名字 RVA 数组
    PWORD Ordinals   = SW2_RVA2VA(PWORD, DllBase, ExportDirectory->AddressOfNameOrdinals); // 名字→函数索引

    DWORD i = 0;
    PSW2_SYSCALL_ENTRY Entries = SW2_SyscallList.Entries;
    do
    {
        PCHAR FunctionName = SW2_RVA2VA(PCHAR, DllBase, Names[NumberOfNames - 1]); // 从后往前遍历
        if (*(USHORT*)FunctionName == 'wZ')    // 小端下 'wZ' 即字节 'Z','w'，只收 Zw* 前缀
        {
            Entries[i].Hash = SW2_HashSyscall(FunctionName);
            Entries[i].Address = Functions[Ordinals[NumberOfNames - 1]]; // 函数 RVA
            i++;
            if (i == SW2_MAX_ENTRIES) break;   // 上限 500
        }
    } while (--NumberOfNames);

    SW2_SyscallList.Count = i;

    // 按函数地址升序冒泡排序；排序后的下标 i 即该 Zw* 桩的 SSN
    for (i = 0; i < SW2_SyscallList.Count - 1; i++)
        for (DWORD j = 0; j < SW2_SyscallList.Count - i - 1; j++)
            if (Entries[j].Address > Entries[j + 1].Address) { /* 交换 Hash 与 Address */ }
```

要点：只取 `Zw*` 就不会把 `Nt*` 与 `Zw*` 两个名字各算一次；`NumberOfNames` 递减遍历不影响排序结果。`Address` 存的是 RVA（相对 ntdll 基址），同一模块内比较 RVA 与比较 VA 等价。

## 4. 查号（`base.c:128-142`）

```c
EXTERN_C DWORD SW2_GetSyscallNumber(DWORD FunctionHash)
{
    if (!SW2_PopulateSyscallList()) return -1;   // 填充失败返回 0xFFFFFFFF
    for (DWORD i = 0; i < SW2_SyscallList.Count; i++)
        if (FunctionHash == SW2_SyscallList.Entries[i].Hash)
            return i;                            // 排序下标 = SSN
    return -1;                                   // 名字不存在或哈希不匹配
}
```

调用方拿到 `-1`（`eax=0xFFFFFFFF`）直接 `syscall` 时，内核范围检查不通过，通常返回 `STATUS_INVALID_SYSTEM_SERVICE`（`0xC000001C`）；若截断或碰撞导致拿到“偏小的错误号”，则会调用到别的服务。

## 5. 随机 syscall 地址（`base.c:144-178`）

```c
    srand(time(0));                              // 以秒为种子，同秒启动的进程序列相同
    do
    {
        int randNum = (rand() % (SW2_SyscallList.Count + 1)); // 注意 +1，可能取到 Count 越界一项
        if (*(unsigned char*)(ntdllBase + SW2_SyscallList.Entries[randNum].Address + instructOffset) == instructValue)
            return (ntdllBase + SW2_SyscallList.Entries[randNum].Address + instructOffset);
    } while(1);
```

x64 下 `instructOffset = 0x12`、`instructValue = 0x0F`：随机挑一个桩，检查 +0x12 处是否为 `syscall` 的首字节 `0F`（`0F 05`）。`% (Count + 1)` 会以约 1/(Count+1) 的概率取到下标 `Count`，读到相邻数组内容；多数情况下该字节不是 `0F` 而继续循环。该值被写成 `ntdll基址 + 随机桩syscall地址`，供 `rnd` 版 WhisperMain 用 `call qword ptr [syscallAddress]` 调用。

## 6. 生成的 x64 std 桩（`syswhispers.py:346-369, 410-413`）

```asm
.data
currentHash DWORD 0                  ; 包装函数把本次调用的函数哈希写到这里

.code
EXTERN SW2_GetSyscallNumber: PROC

WhisperMain PROC
    pop rax                          ; 弹出包装函数 call 压入的返回地址；此后 rsp 指向调用方 return address
    mov [rsp+ 8], rcx                ; 保存 4 个参数寄存器到调用方阴影区（此时 rsp 指向 C 调用者的返回地址）
    mov [rsp+16], rdx
    mov [rsp+24], r8
    mov [rsp+32], r9
    sub rsp, 28h                     ; 为 SW2_GetSyscallNumber 准备 0x20 阴影 + 8 对齐
    mov ecx, currentHash
    call SW2_GetSyscallNumber        ; 返回 eax = SSN
    add rsp, 28h
    mov rcx, [rsp+ 8]                ; 恢复参数
    mov rdx, [rsp+16]
    mov r8, [rsp+24]
    mov r9, [rsp+32]
    mov r10, rcx                     ; x64 syscall 约定：第 1 个参数放 r10
    syscall                          ; 此刻 rsp 指向 C 调用者返回地址，[rsp+0x28] 为第 5 个参数
    ret                              ; 直接返回 C 调用者（跳过包装函数剩余部分）
WhisperMain ENDP

NtXxx PROC
    mov currentHash, 0xxxxxxxxh       ; 包装：写入哈希后进入公共桩
    call WhisperMain
NtXxx ENDP
```

`syscall` 时 RIP 在载荷 `.text`；栈布局与正常 ntdll 调用相同（栈顶是调用方返回地址，第 5 个参数在 `[rsp+0x28]`）。`currentHash` 是全局变量，多线程并发调用不同 API 时存在与 Hell's Gate `wSystemCall` 类似的竞态。

## 7. 生成的 x64 rnd 桩（`syswhispers.py:372-407`）

```asm
WhisperMain PROC
    pop rax
    ... 保存 rcx/rdx/r8/r9 ...
    sub rsp, 28h
    mov ecx, currentHash
    call SW2_GetSyscallNumber
    mov dword ptr [syscallNumber], eax     ; 暂存 SSN 到全局
    xor rcx, rcx
    call SW2_GetRandomSyscallAddress       ; 返回 ntdll 某桩 +0x12（syscall 指令地址）
    mov qword ptr [syscallAddress], rax
    xor rax, rax
    mov eax, syscallNumber                 ; eax = SSN
    add rsp, 28h
    ... 恢复参数寄存器 ...
    mov r10, rcx
    pop qword ptr [returnAddress]          ; 把 [rsp] 的 C 调用者返回地址弹出存到全局，rsp 上移 8
    call qword ptr [syscallAddress]        ; call 压入 WhisperMain 内下一条地址 → 栈顶为载荷 .text
    push qword ptr [returnAddress]         ; 恢复 C 调用者返回地址
    ret
WhisperMain ENDP
```

与 std 版的差别：`syscall` 指令在 ntdll（随机某个桩），但栈顶是载荷 WhisperMain 内的返回地址；`pop` 一次再 `call` 一次使 `[rsp+0x28]` 仍对应第 5 个参数。
