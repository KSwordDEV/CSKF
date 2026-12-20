# ptrace-inject：shellcode 调用与恢复注释

本文只做静态注释，绑定 `上游原文/ptrace-inject/src/injection.rs` 的实际行号。代码块是上游原文的节选（标题标出源行范围），保留的语句和字段名未改动，`// ...` 表示删去的中间行；代码块外的段落是补写说明。完整原文以 [injection.rs](../上游原文/ptrace-inject/src/injection.rs) 为准。上游为 MIT 许可，提交与取得日期见文末。未编译任何代码，也未在目标进程上执行注入。

## 1. 6 字节壳代码与远程调用协议

原文摘录，`injection.rs:6-14`：

```rust
const SHELLCODE: [u8; 6] = [
    // Nop slide to make up for the fact that jumping is imprecise.
    0x90, 0x90, // nop; nop
    // The tracer does most of the work by putting the arguments into the
    // relevant registers, and the function pointer into `r9`.
    0x41, 0xff, 0xd1, // call r9
    // Trap so that the tracer can set up the next call.
    0xcc, // int3
];
```

注释：

- 两个 `nop` 令状态保持原样，提供“写入点 + 2 字节”的稳定入口。若直接把 `rip` 设为 `injected_at` 也能执行到 `call r9`，这里保留偏移是为了绕过作者注释里提到的恢复运行/RIP 递减行为；它把入口约定固定为 `injected_at + 2`。
- `41 ff d1` 是 `call r9`：x86-64 下把返回地址压到当前栈，保存的下一条地址仍是 `int3`。被调函数从 `rdi`、`rsi` 取前两个整数/指针参数，返回值留在 `rax`。
- `0xcc` 是软件断点，目标恢复执行后内核会向 tracer 交付 `SIGTRAP`。这要求该映射本来可执行，或者对应页上的执行权限/远程写入在当时条件下得到允许；这里的实现依赖“文本页本来可执行”。
- 该协议只覆盖一个函数指针 + 两个参数的调用；浮点/向量参数、结构体返回值、可变参数与第三个以上参数不在这次寄存器布置里，需要另行实现。

## 2. 注入时保存现场与覆盖顺序

原文摘录，`injection.rs:40-73`（节选）：

```rust
    pub(crate) fn inject(
        proc: &Process,
        tracer: &'a mut pete::Ptracer,
        mut tracee: pete::Tracee,
    ) -> Result<Self> {
        let injected_at = proc
            .find_executable_space()
            .wrap_err("couldn't find region to write shellcode")?;
        log::debug!("Injecting shellcode at {injected_at:x}");
        let saved_memory = tracee
            .read_memory(injected_at, SHELLCODE.len())
            .wrap_err("failed to read memory we were going to overwrite")?;
        log::trace!("Read memory to overwrite: {saved_memory:x?}");
        tracee
            .write_memory(injected_at, &SHELLCODE)
            .wrap_err("failed to write shellcode to tracee")?;
        log::trace!("Written shellcode");
        let saved_registers = tracee
            .registers()
            .wrap_err("failed to save original tracee registers")?;
        log::trace!("Saved registers: {saved_registers:x?}");
        let libc = LibcAddrs::for_process(proc)
            .wrap_err("couldn't get libc function addresses for tracee")?;
        log::trace!("Found libc addresses: {libc:x?}");
        log::debug!("Injected shellcode into tracee");
        Ok(Self {
            saved_registers,
            saved_memory,
            injected_at,
            libc,
            tracer,
            tracee,
            removed: false,
        })
    }
```

注释：

- 保存顺序是“读原 6 字节 → 写 shellcode → 保存寄存器 → 解析远程 libc 地址”。在写 shellcode 之后才保存寄存器；若 `tracee.write_memory` 成功而随后的 `registers()` 或 `LibcAddrs::for_process` 失败，返回 `Err` 时尚未构造 `Injection`，内存中的 6 字节不会被本对象的 `Drop` 恢复。这是错误路径上的中间状态，静态可见。
- `saved_memory` 长度固定为 `SHELLCODE.len()`（6），没有检查原位置是否位于跨页边界；如果 6 字节跨越两页，`write_memory` 是否支持跨页依赖 `pete` 实现，阅读其上游时需核对。
- `find_executable_space` 的选择在 [process.rs](../上游原文/ptrace-inject/src/process.rs) 中；该地址来自 `/proc/<pid>/maps`（非原子快照），目标线程可能在此期间改写映射或执行该处代码。
- `saved_registers` 来自被 attach/stop 的那个 `Tracee`（通常是主线程）；`Injection` 没有在每个线程复制这套寄存器，因此其他线程的寄存器不参与恢复。
- 地址解析见 [libc_addresses.rs](../上游原文/ptrace-inject/src/libc_addresses.rs)：以本地加载库导出的符号地址相对本地 libc 基址的差值，平移到目标 libc 基址。没做文件哈希/构建 ID 校验。

## 3. 在目标进程内调用 malloc / dlopen / free

原文摘录，`injection.rs:92-116`、`120-130`、`144-171`（节选）：

```rust
    fn write_filename(&mut self, filename: &std::path::Path) -> Result<u64> {
        // Get the absolute path since the tracee's CWD could be anything.
        let mut filename = std::fs::canonicalize(filename)
            .wrap_err("couldn't get absolute path of given library")?
            .into_os_string()
            .into_vec();
        // Null-terminate the filename.
        filename.push(0);
        // RSI is unused, 0 is arbitrary.
        let address = self
            .call_function(self.libc.malloc, filename.len() as u64, 0)
            .wrap_err("calling malloc in tracee failed")?;
        if address == 0 {
            return Err(eyre!("malloc within tracee returned NULL"));
        }
        // ...
        self.tracee
            .write_memory(address, &filename)
            .wrap_err("writing library name to tracee failed")?;
        Ok(address)
    }
```

```rust
    fn open_library(&mut self, filename_address: u64) -> Result<()> {
        let result = self
            .call_function(self.libc.dlopen, filename_address, 1) // flags = RTLD_LAZY
            .wrap_err("calling dlopen in tracee failed")?;
        log::debug!("Called dlopen in tracee, result = {result:x}");
        if result == 0 {
            Err(eyre!("dlopen within tracee returned NULL"))
        } else {
            Ok(())
        }
    }
```

```rust
    fn call_function(&mut self, fn_address: u64, rdi: u64, rsi: u64) -> Result<u64> {
        self.tracee
            .set_registers(pete::Registers {
                // Jump to the start of the shellcode. `rip` seems to be
                // decremented when the tracee is resumed, so we make up for that.
                rip: self.injected_at + 2,
                r9: fn_address,
                rdi,
                rsi,
                rsp: self.saved_registers.rsp & !0xf,
                ..self.saved_registers
            })
            .wrap_err("setting tracee registers to run shellcode failed")?;
        self.run_until_trap()
            .wrap_err("waiting for shellcode in tracee to trap failed")?;
        let result = self
            .tracee
            .registers()
            .wrap_err("reading shellcode call result from tracee registers failed")?
            .rax;
        Ok(result)
    }
```

注释：

- `write_filename` 用 `canonicalize` 取绝对路径，避免 `dlopen` 按目标进程的当前工作目录误解析；路径补 NUL 后调用目标进程的 `malloc`（size 放 `rdi`，`rsi=0` 仅作为未用参数约定）。`malloc` 返回地址为 0 被判失败。随后 `write_memory` 将路径字节写入目标堆。
- 注意 `write_memory` 面向的是已注入 shellcode 的 `tracee`，但调用 `call_function` 只切换一个线程，`dlopen` 可能运行构造函数/获取锁/分配内存；在多线程目标中，其他线程的状态以及 libc 锁是否安全，取决于 attach 后线程们的运行状态，代码没有额外同步设计。
- `open_library` 调用 `dlopen(path, 1)`，1 对应 `RTLD_LAZY`（glibc 的 `RTLD_LAZY = 1`）；它仅检查非 NULL。`dlopen` 返回的 handle 不保存，后续不 `dlclose`；`dlopen` 若失败可能返回 NULL 并设置目标进程的 `dlerror`/`errno`，这些线程局部状态不被检查或恢复。
- `free_alloc`（133-141 行）调用 `free(address, 0)`，失败时仍返回 `Ok`（注释说清理步骤可选）。`free` 没有 RET instruction 的显式返回值，读出的 `rax` 只是残留值，因此结果日志不足以说明释放成功。
- `call_function` 每次把 `rip` 设为 `injected_at + 2`，从 `nop` 后的 `call r9` 执行；`rsp` 用 `saved_registers.rsp & !0xf` 对齐到 16 字节边界。`call r9` 再压入 8 字节返回地址，目标函数入口处得到 `rsp % 16 == 8`，与 System V x86-64 ABI 的调用点约定一致。
- `..self.saved_registers` 保留 `rbx`、`rbp`、`r12`–`r15` 等值，未给 `r8`、`r9` 以外的 caller-saved 寄存器清零；`rax` 是调用前旧值，`rdx`/`rcx`/`r8`/`r10`/`r11` 及 XMM 由被调函数按 ABI 当作可破坏，但初始值没有定义，对可变参数或依赖寄存器垃圾值的少数函数有影响。
- 被调函数返回后执行 `int3`，`rip` 指向 trap 之后，`rax` 是其返回值。`run_until_trap` 在读取 `registers()` 后把结果返回给下一次 `call_function`；下一次调用再次覆盖寄存器，如此重复三次（malloc、dlopen、free）。

## 4. 等待 trap 与异常识别

原文摘录，`injection.rs:175-207`：

```rust
    fn run_until_trap(&mut self) -> Result<()> {
        self.tracer
            .restart(self.tracee, pete::Restart::Continue)
            .wrap_err("resuming tracee to wait for trap failed")?;
        while let Some(tracee) = self
            .tracer
            .wait()
            .wrap_err("waiting for tracee trap failed")?
        {
            match tracee.stop {
                pete::Stop::SignalDelivery {
                    signal: pete::Signal::SIGTRAP,
                } => {
                    self.tracee = tracee;
                    return Ok(());
                }
                pete::Stop::SignalDelivery { signal } | pete::Stop::Group { signal } => {
                    let rip = tracee.registers().unwrap().rip;
                    return Err(eyre!(
                        "shellcode running in tracee sent unexpected signal {signal:?} at rip={rip:x}",
                    ));
                }
                _ => {
                    self.tracer
                        .restart(tracee, pete::Restart::Continue)
                        .wrap_err("re-resuming tracee to wait for trap failed")?;
                }
            };
        }
        Err(eyre!("tracee exited while we were waiting for trap"))
    }
```

注释：

- 入口 `restart(Continue)` 后进入等待循环；`Stop::SignalDelivery { SIGTRAP }` 为唯一成功条件。这里未检查 `rip` 是否恰好在 `injected_at + 6`，因此被调函数内部产生的 `int3`（如断点或 `__builtin_trap`/调试器插入的断点）也会被当成调用返回，造成假完成；这是静态可判定的判据不足。
- 其他 `SignalDelivery`/`Group` 信号直接报错，错误文本附带 `rip` 便于定位；但 `registers().unwrap()` 在目标退出/读取失败时会 panic，进一步掩盖原始错误。
- `_` 分支包括 `Stop::Stopped`、`SyscallStop`、`PtraceEvent` 等；代码会无条件 `Continue`，不区分是否需要转发信号或处理 `PTRACE_EVENT_*`，所以如果其他线程/tracer 选项产生事件，可能被静默放行。
- 没有设置超时的等待：目标若阻塞在函数调用、等锁或无限执行，tracer 停在 `wait()`。`wait()` 返回 `None` 时返回“目标已退出”错误。

## 5. 恢复与 Drop

原文摘录，`injection.rs:219-235`、`238-246`：

```rust
    fn _remove(&mut self) -> Result<()> {
        if self.removed {
            return Ok(());
        }
        self.tracee
            .write_memory(self.injected_at, &self.saved_memory)
            .wrap_err("restoring original code to tracee failed")?;
        self.tracee
            .set_registers(self.saved_registers)
            .wrap_err("restoring original registers to tracee failed")?;
        self.removed = true;
        Ok(())
    }
}

impl<'a> Drop for Injection<'a> {
    fn drop(&mut self) {
        if !self.removed {
            log::warn!("Injection dropped without being removed, removing now");
        }
        self._remove()
            .wrap_err("removing injection from drop impl failed")
            .unwrap();
    }
}
```

注释：

- 恢复只覆盖原 6 字节与寄存器快照；目标进程中被 `dlopen` 新增的库映射、堆分配内容（`free` 尝试释放但结果不检查）以及 TLS/锁状态都不回滚。对目标而言这不是事务性恢复。
- `write_memory` 恢复原代码位于恢复寄存器之前；若代码恢复成功而 `set_registers` 失败，`removed` 仍为 false，`Drop` 会再次尝试恢复（可能覆盖首次错误）；最终 `unwrap()` 可能 panic。
- 成功路径上 `inject()`（lib.rs:169）先显式 `remove()`，随后对象被消耗，`Drop` 看到 `removed=true` 仅调用 `_remove()` 返回 `Ok`。

配套说明：注入入口、attach 到所有线程和 detach 在 [lib.rs](../上游原文/ptrace-inject/src/lib.rs) 的 83-185 行；权限前提、`/proc/pid/mem` 对照与内核不变量见 [机制与源码拆解](../机制与源码拆解.md)。

---
出处：ptrace-inject，<https://github.com/Artemis21/ptrace-inject>，提交 `e11f1bfd2e6114cb71ecd8fcbde2be2f10212f85`，MIT License（`上游原文/ptrace-inject/LICENSE`）；取得日期 2026-12-20。本文为静态补写注释，未编译或运行上游代码。
