# Hell's Gate、Halo's Gate、Tartarus Gate、RecycledGate 算法对照

这四个仓库在 GitHub 上均无 `LICENSE` 文件（HellsGate、TartarusGate、RecycledGate 的仓库根目录只有 README 与示例工程；Halo's Gate 只有 SEKTOR7 的博文），因此本目录不复制其源码或 PDF，只在 [来源说明](../../../../参考资料/来源说明/红队与对抗/直接与间接系统调用.md) 登记链接。下面用伪代码复述算法，行号用于对照上游固定提交；示例工程里的 `Payload` 是演示用的占位 shellcode，不在讨论范围。

## 1. Hell's Gate（`am0nsec/HellsGate`，提交 `1d860c07`）

原文位置：`HellsGate/HellsGate/main.c:120-164`（`GetVxTableEntry`），`main.c:166-196`（`Payload`），`HellsGate/HellsGate/hellsgate.asm`。

```text
GetVxTableEntry(ntdll_base, export_dir, entry):       # entry.dwHash 预先算好（djb2，初值 0x7734773477347734）
  for 每个导出名 name（共 NumberOfNames 个）:
      if djb2(name) != entry.dwHash: continue
      fn = ntdll_base + AddressOfFunctions[NameOrdinals[i]]
      for cw = 0, 1, 2, ...:                           # 从函数入口逐字节后移
          if fn[cw] == 0F && fn[cw+1] == 05: return FALSE   # 撞到 syscall，走过头了
          if fn[cw] == C3:                   return FALSE   # 撞到 ret，也走过头了
          if fn[cw..] == 4C 8B D1 B8 && fn[cw+6] == 00 && fn[cw+7] == 00:
              entry.wSystemCall = fn[cw+4] | (fn[cw+5] << 8)  # 取 mov eax, imm32 的低 16 位
              break
      # 注：函数名命中但扫描失败时返回 FALSE，调用方退出；函数名完全未命中则循环结束后 return TRUE，
      #     wSystemCall 仍为 0，调用方会误以为成功（示例代码缺陷）
```

```text
HellsGate(ssn):    wSystemCall = 0; wSystemCall = ssn; ret        # 写全局变量
HellDescent(...):  mov r10, rcx; mov eax, [wSystemCall]; syscall; ret
```

- 优点：不依赖版本表与排序，直接读桩里的立即数；
- 依赖：目标桩入口保持 `mov r10, rcx; mov eax, imm32`；被 inline hook（入口为 `E9` 等）后扫描失效；
- 细节：`wSystemCall` 为全局 DWORD，`HellsGate`/`HellDescent` 分开两步，非线程安全；`main.c:52` 要求 `OSMajorVersion == 0xA`。

## 2. Halo's Gate（SEKTOR7 / Reenz0h，博文无仓库 LICENSE）

TartarusGate 的 `main.c:137-231` 是该思路的 C 实现，RecycledGate 的 `src/RecycledGate.c:73-122` 是另一份。伪代码：

```text
GetSsn(ntdll_base, fn):
  if fn[0] != E9:                       # 未被 hook
      return read_imm16_under_mov_eax(fn)     # 同 Hell's Gate
  for idx = 1 .. 500:
      for addr in [ fn + idx*0x20, fn - idx*0x20 ]:      # 先下后上（TartarusGate 用 DOWN=+32、UP=-32）
          if addr 呈现 4C 8B D1 B8 xx xx 00 00:
              ssn_n = imm16(addr)
              return ssn_n + idx   （addr 在高地址） 或 ssn_n - idx（addr 在低地址）
  return 失败
```

Tartarus Gate 相比 Halo's Gate 新增的判断（`main.c:165`、`main.c:197`）：除入口 `E9` 外，还检查 `fn + 3`（即 `mov eax` 之后）是否为 `E9`，两种 hook 位置都走邻居扫描。`main.c:6-7` 定义 `UP -32`、`DOWN 32`。

- 依赖：相邻桩间隔恰为 0x20、SSN 连续、`±idx×0x20` 落在可读页内（未做边界检查）；
- 邻居也被 hook 时继续向外找，500 步约 16 KB；
- 返回值缺陷：哈希未命中时 `main.c:230` 返回 TRUE，`wSystemCall` 仍为 0；
- `(high << 8) | low - idx` 的运算顺序为先减后按位或（`main.c:176, 189, 208, 220`）。

## 3. RecycledGate（`thefLink/RecycledGate`，提交 `66a18046`）

原文位置：`src/RecycledGate.c:3-154`（`getSyscall`），`src/GateTrampolin.asm`，`Sample/Main.c`。

```text
getSyscall(crypted_hash, out):
  ntdll = findNtDll()                                   # 遍历 InMemoryOrderModuleList，djb2+异或比对 "ntdll.dll"
  fn = 导出中 djb2(name) == crypted_hash ^ 0x41424344 的函数地址
  for i = 0 .. 31:                                      # 桩前 32 字节
      if fn[i] == E9: hooked = true; break
      if fn[i] == C3: 失败退出
      if fn[i..] == 4C 8B D1 B8 .. .. 00 00: ssn = imm16(fn+i); 找到的桩 = fn; break
  if hooked:                                            # Halo's Gate 找邻居，带首尾边界检查（第 77、97 行）
      向上下 ±idx*32 找未 hook 的邻居，ssn = 邻居的 imm16 ∓ idx，找到的桩 = 邻居地址
  for i = 0 .. 31:                                      # 在“找到的桩”里找 syscall; ret
      if 桩[i..i+2] == 0F 05 C3: gate = 桩 + i; break
  out.dwSyscallNr = ssn; out.pRecycledGate = gate
```

调用侧（`GateTrampolin.asm`）：

```asm
PrepareSyscall(ssn, gate):     ; rcx=ssn, rdx=gate
    xor r11, r11
    xor r10, r10
    mov r11, rcx               ; r11 = SSN（易失寄存器）
    mov r10, rdx               ; r10 = gate 地址（易失寄存器）
    ret

DoSyscall:                     ; 业务参数按 rcx, rdx, r8, r9, [rsp+0x28]...
    push r10                   ; 把 gate 地址压栈
    xor rax, rax
    mov r10, rcx               ; 参数 1 → r10
    mov eax, r11d              ; eax = SSN
    ret                        ; 弹出 gate 地址并跳转：进入 ntdll 的 syscall; ret
```

`ret` 跳到 `syscall; ret` 后，栈顶是调用方执行 `call DoSyscall` 的返回地址；`syscall` 在 ntdll 内执行，返回时 ntdll 的 `ret` 直接回到调用方。README 要求 `PrepareSyscall` 与 `DoSyscall` 之间不能插入任何代码，因为 `r10`/`r11` 会被普通调用破坏。

- 与 SysWhispers3 `jumper` 的区别：jumper 用目标/随机桩自己的 syscall 指令（`jmp r11`），RecycledGate 用被 hook 桩附近任意未 hook 邻居桩的 `syscall; ret`，因此 RIP 所在桩的 SSN 可能与 `eax` 不一致；
- 与 SysWhispers2 `rnd` 的区别：`rnd` 用 `call` 进 syscall 地址，栈顶是载荷 `.text` 里的返回地址；RecycledGate 用 `ret` 跳转，不产生新的返回地址，栈顶保持调用方的调用点；
- 依赖：`syscall; ret` 三字节未被 hook 覆盖（Win10 TH2+ 桩的 syscall 在 +0x12，常见的 14 字节跳转 hook 不会覆盖到它；更长的 hook 或 hotpatch 可能覆盖）。
