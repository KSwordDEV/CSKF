# SysWhispers3 关键代码注释：恢复方式与 `SC_Address`

对应原文：`上游原文/SysWhispers3/data/base.c`、`data/base.h`、`syswhispers.py`、`example-output/Syscalls-asm.x64.asm`。上游 `klezvirus/SysWhispers3`，提交 `31cfc93c9466b52ae79d60925b0b5e0a1f653b88`，Apache-2.0，README 声明沿用 SysWhispers 的 Apache-2.0。中文注释为库内补写。

## 1. 四种恢复方式（`syswhispers.py:121-151`）

```python
class SyscallRecoveryType(Enum):
    EMBEDDED = 0            # 载荷 .text 内自带 syscall; ret（与 SysWhispers2 相同）
    EGG_HUNTER = 1          # 用 4 个随机字节占位，运行时由外部替换成 syscall; nop; nop; ret
    JUMPER = 2              # jmp 到目标 ntdll 桩内的 syscall 指令
    JUMPER_RANDOMIZED = 3   # jmp 到随机另一个 API 桩内的 syscall 指令
```

x64 的 `jumper` 生成 `call SW3_GetSyscallAddress` 取目标桩的 syscall 地址放 `r11`，最后 `jmp r11`（`syswhispers.py:690-709`）；`jumper_randomized` 换成 `SW3_GetRandomSyscallAddress`。`egg_hunter` 生成的占位字节来自构造时随机选的两个小写字母加 `0x0`、`0x0`（`syswhispers.py:174-175`），`validate()` 打印的替换表为 `0f 05 90 90 c3 90 cc cc`（x64）或 `0f 34 ...`（x86）（`syswhispers.py:289-298`）。

## 2. 生成的目标代码（`example-output/Syscalls-asm.x64.asm`，默认 embedded）

```asm
.code
EXTERN SW3_GetSyscallNumber: PROC

NtCreateProcess PROC
	mov [rsp +8], rcx          ; 保存参数到阴影区（移植自 SysWhispers2）
	mov [rsp+16], rdx
	mov [rsp+24], r8
	mov [rsp+32], r9
	sub rsp, 28h
	mov ecx, 029943818h        ; 函数哈希（种子随机，每次生成不同）
	call SW3_GetSyscallNumber  ; eax = 排序得到的 SSN
	add rsp, 28h
	mov rcx, [rsp+8]
	mov rdx, [rsp+16]
	mov r8, [rsp+24]
	mov r9, [rsp+32]
	mov r10, rcx               ; 参数 1 → r10
	syscall                    ; 直接 syscall：RIP 在本模块 .text
	ret
NtCreateProcess ENDP
```

若改用 `-m jumper`，同一位置变为 `jmp r11`；该文件开头还会多出 `EXTERN SW3_GetSyscallAddress: PROC`（`syswhispers.py:356-359`）。

## 3. `SC_Address`：为每个 `Zw*` 桩预先找 `syscall; ret`（`base.c:43-126`）

```c
#ifndef JUMPER
PVOID SC_Address(PVOID NtApiAddress) { return NULL; }   // 非 jumper 模式不找地址
#else
PVOID SC_Address(PVOID NtApiAddress)
{
    DWORD searchLimit = 512;                             // 上下各最多 512 个 0x20 步长（约 32 KB）
    PVOID SyscallAddress;

   #ifdef _WIN64
    BYTE syscall_code[] = { 0x0f, 0x05, 0xc3 };          // syscall; ret
    ULONG distance_to_syscall = 0x12;                    // Win10 TH2+ 桩内 syscall 偏移
   #else
    BYTE syscall_code[] = { 0x0f, 0x34, 0xc3 };          // sysenter; ret
    ULONG distance_to_syscall = 0x0f;
   #endif

  #ifdef _M_IX86
    if (local_is_wow64())
    {
// JUMP_TO_WOW32Reserved                                    // 生成时替换为取 fs:[0xC0] 并 return
    }
  #endif

    // 先看目标桩 +0x12 处是否正好是 syscall; ret（不关心中间有没有 jmp）
    SyscallAddress = SW3_RVA2VA(PVOID, NtApiAddress, distance_to_syscall);
    if (!memcmp((PVOID)syscall_code, SyscallAddress, sizeof(syscall_code)))
        return SyscallAddress;

    // 目标被 hook 或布局不符：按 ±0x20×n 向上下找邻居桩里的 syscall; ret（类似 Halo's Gate）
    for (ULONG32 num_jumps = 1; num_jumps < searchLimit; num_jumps++)
    {
        SyscallAddress = SW3_RVA2VA(PVOID, NtApiAddress, distance_to_syscall + num_jumps * 0x20);
        if (!memcmp(...)) return SyscallAddress;

        SyscallAddress = SW3_RVA2VA(PVOID, NtApiAddress, distance_to_syscall - num_jumps * 0x20);
        if (!memcmp(...)) return SyscallAddress;
    }
    return NULL;                                         // 找不到时返回 NULL
}
#endif
```

注意：这里只验证“目标地址 3 字节是 `0F 05 C3`”，不检查邻居的 `mov eax, imm`，也不检查返回值是否为 `NULL`；因此找到的 syscall 指令可能属于任意一个相邻 API。`SW3_GetSyscallAddress`（`base.c:237-251`）按哈希返回该地址，`SW3_GetRandomSyscallAddress`（`base.c:253-265`）随机取一个 `.SyscallAddress`，并排除哈希等于目标的那项：

```c
    DWORD index = ((DWORD) rand()) % SW3_SyscallList.Count;
    while (FunctionHash == SW3_SyscallList.Entries[index].Hash)   // 随机到自身则重取
        index = ((DWORD) rand()) % SW3_SyscallList.Count;
    return SW3_SyscallList.Entries[index].SyscallAddress;
```

## 4. 列表构建（`base.c:129-219`）

流程与 SysWhispers2 相同：PEB → 遍历 `InMemoryOrderModuleList` 比 `0x6c64746e`（"ntdl"）/`0x6c642e6c`（"l.dl"）找 ntdll → 收集 `0x775a`（"Zw"）导出 → 按地址冒泡排序。唯一新增是在收集时为每项调用 `SC_Address` 计算 `SyscallAddress` 字段（`base.c:183`），排序交换时一并携带该字段（`base.c:201-213`）。`SW3_MAX_ENTRIES` 为 600（`base.h:20`）。`GetSyscallNumber` 与 SysWhispers2 一致，返回排序下标（`base.c:221-235`）。

## 5. x86/WOW64 相关生成逻辑（`syswhispers.py:742-789`，`base.c:8-16`）

- x86 进程若在 WOW64 下运行（`fs:[0xC0] != 0`），`--wow64` 版本会先调 `internal_cleancall_wow64_gate` 取 `__readfsdword(0xC0)`，把返回地址压两次后 `jmp ecx` 进入 `wow64cpu` 转换（注释说明这是为匹配 `ntdll!NtWriteFile+0xc` 处 `ret 24h` 的栈清理）；
- 32 位包装按 `mov ecx, 参数个数` 循环 `push [ebp + 8 + ecx*4]` 把栈参数逐个推入，再走 `sysenter` 或 `jmp edi`（jumper）；
- `local_is_wow64` 用内联汇编读 `fs:[0xC0]` 判断，MSVC 与 MinGW 各生成一份。
