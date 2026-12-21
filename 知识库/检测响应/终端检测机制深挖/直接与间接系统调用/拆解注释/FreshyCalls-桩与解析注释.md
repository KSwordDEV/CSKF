# FreshyCalls 关键代码注释：序号映射、两种桩与 syscall 定位

对应原文：`上游原文/FreshyCalls/syscall.cpp`、`syscall.hpp`、`native.hpp`。上游 `crummie5/FreshyCalls`，提交 `112bdf0db63a5f7104ba5243af6a672bc098a1ad`，MPL-2.0（`LICENSE.md` 原文保留；源码头部有 `Copyright (c) 2020 ElephantSe4l` 与 MPL-2.0 声明）。中文注释为库内补写。

## 1. 两个手写桩的字节码（`syscall.cpp:18-62`）

`ALLOC_ON_CODE`（`syscall.cpp:8-15`）把数组放到 `.text` 节，使它们在 PE 里属于可执行代码段而不是私有 RWX 内存。

### 1.1 `manual_syscall_stub`（直接 syscall）

C++ 侧按 `stub(syscall_no, args...)` 调用（`syscall.hpp:102-109`），进入桩时 `rcx`=SSN、`rdx`=业务参数 1、`r8`=参数 2、`r9`=参数 3、`[rsp+0x28]`=参数 4、`[rsp+0x30]`=参数 5。

```text
48 89 C8                 mov rax, rcx            ; rax = SSN（syscall 读 eax）
48 89 D1                 mov rcx, rdx            ; 参数整体前移一位：参数1 → rcx
4C 89 C2                 mov rdx, r8             ; 参数2 → rdx
4D 89 C8                 mov r8, r9              ; 参数3 → r8
4C 8B 4C 24 28           mov r9, [rsp+28h]       ; 参数4 → r9
49 89 CA                 mov r10, rcx            ; 参数1 同时放 r10（内核约定）
48 83 C4 08              add rsp, 8              ; rsp 上移 8：使 [rsp+0x28] 恰为参数5；返回地址留在 [rsp-8]
0F 05                    syscall                 ; 直接系统调用，RIP 在本模块 .text；栈顶不是返回地址
48 83 EC 08              sub rsp, 8              ; 恢复 rsp 指向返回地址
C3                       ret                     ; 返回 InternalCaller
```

要点：`add rsp, 8` 让内核按 `[rsp+0x28]` 读取第 5 个参数时正好落在原 `[rsp0+0x30]`；因此 `syscall` 执行瞬间 `[rsp]` 是调用方阴影区而不是代码地址，返回地址在 `[rsp-8]`。

### 1.2 `masked_syscall_stub`（跳到 ntdll 目标桩的 syscall 指令）

`CallSyscall` 以 `stub(SSN, syscall_inst_addr, args...)` 调用（`syscall.hpp:175`）：`rcx`=SSN、`rdx`=ntdll 中 `syscall` 指令地址、`r8`=参数 1、`r9`=参数 2、`[rsp+0x28]`=参数 3、`[rsp+0x30]`=参数 4、`[rsp+0x38]`=参数 5。

```text
41 55                    push r13                ; 保存被调者现场（rsp = rsp0-8）
41 56                    push r14                ; rsp = rsp0-0x10
49 89 D6                 mov r14, rdx            ; r14 = ntdll 的 syscall 指令地址
49 89 CD                 mov r13, rcx            ; r13 = SSN
4C 89 C1                 mov rcx, r8             ; rcx = 参数1（供尾部块放 r10）
4C 89 CA                 mov rdx, r9             ; rdx = 参数2
4C 8B 44 24 38           mov r8, [rsp+38h]       ; r8 = 参数3（原 [rsp0+0x28]）
4C 8B 4C 24 40           mov r9, [rsp+40h]       ; r9 = 参数4（原 [rsp0+0x30]）
48 83 C4 28              add rsp, 28h            ; rsp = rsp0+0x18
4C 8D 1D 0C 00 00 00     lea r11, [rip+0x0C]     ; r11 → 尾部块（下一条 call 之后的 3 条指令）
41 FF D3                 call r11                ; 压入桩内返回地址（sub rsp,28h 处），rsp = rsp0+0x10
48 83 EC 28              sub rsp, 28h            ; ← syscall 通过 ntdll 的 ret 回到这里
41 5E                    pop r14
41 5D                    pop r13
C3                       ret                     ; 返回 InternalCaller
4C 89 E8                 mov rax, r13            ; 尾部块：rax = SSN
49 89 CA                 mov r10, rcx            ; r10 = 参数1
41 FF E6                 jmp r14                 ; 跳入 ntdll 原桩的 syscall 指令
```

`jmp r14` 之后执行的是 ntdll 桩内的 `0F 05`，此时 `rsp = rsp0+0x10`，`[rsp]` 是 masked 桩内 `call r11` 下一条的地址（载荷 `.text`），`[rsp+0x28]` 是原 `[rsp0+0x38]`=参数 5，符合内核取参布局。`syscall` 后的 `ret` 弹出的就是桩内返回地址，回到 `sub rsp,28h` 并恢复 `r13/r14`。效果：内核记录的“返回 RIP”在 ntdll，InstrumentationCallback 不再看到载荷 `.text`；但栈顶返回地址仍指向载荷 `.text` 的通用桩。

## 2. 收集 `Nt*` 桩并按地址排序（`syscall.cpp:65-97`，`syscall.hpp:50-72`）

```cpp
void freshycalls::Syscall::ExtractStubs() noexcept {
  const auto peb = reinterpret_cast<native::PEB *>(__readgsqword(0x60));      // gs:[60h] = PEB
  // InLoadOrderModuleList 的第 2 个节点：假设“主映像在前、ntdll 在后”
  const auto ntdll_ldr_entry = reinterpret_cast<native::LdrDataEntry *>(peb->Ldr->InLoadOrderModuleList.Flink->Flink);
  const auto ntdll_base = reinterpret_cast<uintptr_t>(ntdll_ldr_entry->DllBase);
  // 依次取 DOS 头、NT 头、导出目录与三张表
  ...
  for (size_t i = 0; i < export_dir->NumberOfNames; i++) {
    function_name = reinterpret_cast<const char *>(ntdll_base + names_table[i]);
    // 只收 "Nt" 开头；排除 "Ntdll*" 用户态导出与不占服务表的 NtGetTickCount
    if (function_name.rfind("Nt", 0) == 0 && function_name.rfind("Ntdll", 0) == std::string::npos && function_name.compare("NtGetTickCount")) {
      stub_ordinal = names_ordinals_table[i];
      stub_address = ntdll_base + functions_table[stub_ordinal];
      stub_map.insert({stub_address, function_name});   // std::map 以地址为键，插入即按地址升序
    }
  }
}
```

```cpp
static inline void ExtractSyscallsNumbers() noexcept {  // syscall.hpp:65-72
    uint32_t syscall_no = 0;
    for (const auto &pair : stub_map) {                  // 地址最低的桩序号为 0，逐项 +1
      syscall_map.insert({pair.second, syscall_no});
      syscall_no++;
    }
}
```

`stub_map` 是 `std::map<uintptr_t, std::string>`（`syscall.hpp:25`），键序即地址序；`syscall_map` 是名字到序号的哈希表。与 SysWhispers2 用 `Zw*` 不同，FreshyCalls 用 `Nt*` 并显式排除两个例外；两者对 `Nt*`/`Zw*` 同址导出的处理只要“只取一套”就等价。

## 3. 定位桩内 `syscall` 指令（`syscall.hpp:78-96`）

```cpp
static inline uintptr_t FindSyscallInstruction(uintptr_t stub_addr) noexcept {
    uintptr_t instruction_addr;
    // Windows 10 TH2 起：mov r10,rcx(3) + mov eax,imm32(5) + test(8) + jne(2) = 0x12
    if (*(unsigned char *)(stub_addr + 0x12) == 0x0F && *(unsigned char *)(stub_addr + 0x13) == 0x05) {
      instruction_addr = stub_addr + 0x12;
    }
    // Windows XP ～ Win10 TH2 前：mov r10,rcx(3) + mov eax,imm32(5) = 0x8
    else if (*(unsigned char *)(stub_addr + 0x8) == 0x0F && *(unsigned char *)(stub_addr + 0x9) == 0x05) {
      instruction_addr = stub_addr + 0x8;
    } else {
      instruction_addr = 0;                              // 布局不认识 → 调用方回退 manual stub
    }
    return instruction_addr;
}
```

这里只检查 `0F 05` 两字节，不校验前面的 `test/jne` 或 `mov eax, imm`；若 EDR 在相同偏移放置了别的 `0F 05` 字节会误认，但不校验号是否与 SSN 一致。

## 4. 调用分派与回退（`syscall.hpp:147-176`）

```cpp
template<typename... ServiceArgs>
FunctionResult<NtStatus> DirectCallSyscall(std::string_view stub_name, ServiceArgs... args) {
    uint32_t syscall_no = GetSyscallNumber(stub_name);   // 名字不存在时抛异常
    return InternalCaller(syscall_no, reinterpret_cast<uintptr_t>(&manual_syscall_stub), args...); // 总是直接 syscall
}

template<typename... ServiceArgs>
FunctionResult<NtStatus> CallSyscall(std::string_view stub_name, ServiceArgs... args) {
    stub_addr = GetStubAddr(stub_name);                  // 按名查地址（线性遍历 stub_map）
    syscall_no = GetSyscallNumber(stub_name);
    syscall_inst_addr = FindSyscallInstruction(stub_addr);
    if (!syscall_inst_addr)                              // 找不到 syscall 指令（hook/新布局）→ 直接 syscall
      return InternalCaller(syscall_no, reinterpret_cast<uintptr_t>(&manual_syscall_stub), args...);
    return InternalCaller(syscall_no, reinterpret_cast<uintptr_t>(&masked_syscall_stub), syscall_inst_addr, args...);
}
```

`InternalCaller`（`syscall.hpp:102-109`）把桩地址强转成 `NtStatus(__stdcall *)(uint32_t, ServiceArgs...)` 调用，返回 `FunctionResult`。`__stdcall` 在 x64 被忽略，仅对 32 位有意义。异常路径：`GetStubAddr`/`GetSyscallNumber` 找不到名字时 `throw std::runtime_error`，没有异常处理的调用方会终止进程。
