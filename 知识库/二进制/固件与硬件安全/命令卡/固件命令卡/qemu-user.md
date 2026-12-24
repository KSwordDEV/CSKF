# qemu-user 跨架构模拟命令卡（R-HW-10）

- 服务：本地跨架构 ELF 的 qemu-user 执行与 gdb-multiarch 调试 ｜ 端口：不适用（调试时可监听本地 gdbstub 端口） ｜ 动作：确认 ELF 架构、用对应 qemu 模拟执行、用 strace 观察系统调用并连接 gdb-multiarch ｜ 工具：`qemu-arm`、`qemu-aarch64`、`qemu-mipsel`、`qemu-mips`、`file`、`readelf`、`gdb-multiarch` ｜ 适用系统与版本：Linux x86-64；QEMU 11.1.2（user-mode）、gdb-multiarch 18.1、clang 21.1.8 + ld.lld 21.1.8 用于构造测试样本 ｜ 前提：只对授权固件中的程序或自建样本做模拟；qemu-user 模拟用户态程序，不模拟完整硬件外设 ｜ 占位符：`<ELF_FILE>`、`<ROOTFS_DIR>`、`<QEMU_ARCH>`、`<GDB_PORT>`、`<GDB_ARCH>` ｜ 证据状态：靶场实测

## 确认架构与基础执行

`file <ELF_FILE>`
条件：拿到固件中的 ELF 或自建交叉编译样本后，先确认架构、位宽、静态/动态链接和解释器时使用。
作用：打印 ELF 文件属性；本机实测可区分 ARM 32 位与 AArch64，并用架构匹配决定使用 `qemu-arm` 还是 `qemu-aarch64`。架构不匹配时 qemu 可能报 `Invalid ELF image for this architecture`。
`readelf -h <ELF_FILE>`
条件：`file` 输出不够明确，或需要查看 ELF machine、entry、program headers 时使用。
作用：显示 ELF 头字段，辅助判断 `e_machine` 和端序；对 MIPS 还需注意大小端对应 `qemu-mips`/`qemu-mipsel`。
`<QEMU_ARCH> <ELF_FILE>`
条件：已匹配架构且程序为静态链接或依赖可在默认路径找到时使用；`<QEMU_ARCH>` 取 `qemu-arm`、`qemu-aarch64`、`qemu-mipsel` 等。
作用：以用户态 CPU 模拟执行 ELF；本机实测 ARM32、AArch64 和 MIPS 小端静态样本分别输出预期成功文本并返回 0。它会执行目标程序，仍需在隔离环境运行。

## sysroot、strace 与调试

`qemu-arm -L <ROOTFS_DIR> <ELF_FILE>`
条件：动态链接程序在主机默认路径找不到目标架构 loader 或 libc，需要指定固件根文件系统作为 sysroot 时使用。
作用：通过 `-L` 设置前缀查找解释器和库；本机实测静态样本在指定 `-L` 后仍正常返回 0。动态样本还要求 rootfs 中存在对应的 `ld-linux` 和 libc，仅指定目录本身不保证可运行。
`<QEMU_ARCH> -strace <ELF_FILE>`
条件：需要观察模拟程序发出的系统调用序列、写入内容或失败原因时使用。
作用：把 guest 的 syscall 和参数打印到 stderr；本机实测可看到 `write(1, ...)` 和 `exit_group(0)` 等输出。`-strace` 会显著拖慢执行，只用于短程序或复现片段。
`<QEMU_ARCH> -g <GDB_PORT> <ELF_FILE>`
条件：需要在模拟执行前暂停并让 gdb-multiarch 通过网络调试桩连接时使用；端口仅在本机使用。
作用：在 gdbstub 端口等待调试器；本机实测先用它启动 MIPS 样本，再用 gdb-multiarch 连接成功读取 pc 并反汇编当前指令。程序会停在入口附近，未连接或断开前不会继续运行。
`gdb-multiarch -q -batch -ex 'set architecture <GDB_ARCH>' -ex 'target remote :<GDB_PORT>' -ex 'info registers pc' -ex 'x/i $pc' -ex 'detach'`
条件：gdb 需支持目标架构（原生 gdb 可能无 aarch64/mips），且已用 `-g` 启动 qemu 时使用；`<GDB_ARCH>` 取 `arm`、`aarch64`、`mips` 等。
作用：连接 gdbstub 并读取入口状态、寄存器与当前指令；本机实测 `set architecture mips` 后 `target remote` 成功，`info registers pc` 和 `x/i $pc` 返回 `_start` 附近信息。gdb-multiarch 不能直接运行目标架构系统调用，通常配合 qemu gdbstub 使用。

## 预期输出与失败分支

- `Invalid ELF image for this architecture` 多见于选错 qemu 工具（例如把 AArch64 给 `qemu-arm`）或 ELF 位宽/端序不符；先用 `file` 和 `readelf -h` 核对，再换对应 `qemu-*`。手写 ELF 若没有正确入口、程序头或由兼容链接器生成，也可能报 `Exec format error`。
- 动态 ELF 常见报错是找不到解释器或 libc（例如 `Could not open .../ld-linux...`）；需要使用 `-L <ROOTFS_DIR>` 或 `QEMU_LD_PREFIX=<ROOTFS_DIR>`，并确认解包根目录中 loader、库和符号链接完整。qemu-user 只模拟 CPU 与部分系统调用，不模拟真实设备寄存器、外设、内核模块和完整网络栈。
- 自建 MIPS 样本时若链接模式不匹配，可能出现 `R_MIPS_GOT16` 警告或运行时 segfault；本机用 `clang --target=mipsel-linux-gnu -fno-pic -mno-abicalls -c` 与 `ld.lld -m elf32ltsmip -e _start -static` 后运行正常。普通 gdb 缺少多架构支持时会报 `Undefined item: "aarch64"`，需改用 gdb-multiarch 或对应交叉 gdb。
- 调试端口只绑定回环地址，任务结束后关闭 qemu/gdb；不要在未授权主机开放调试端口或被外部连接。运行固件程序前先做静态检查，避免样本尝试破坏宿主机文件。

## 对应检测观测

- qemu 进程、gdbstub 本地监听端口和大量 syscall 打印属于分析主机侧可见痕迹；`-strace` 输出可能包含访问路径、字节内容和错误码，应按敏感日志管理。
- 模拟目标是用户态程序，默认不是完整虚拟机；若程序通过 socket 连接外部服务，连接会从分析主机发出，应在隔离网络或阻断出网条件下运行。

## 来源与许可

- 项目自行补写，MIT 许可；QEMU 11.1.2 user-mode、gdb-multiarch 18.1、clang/ld.lld 交叉编译与调试行为基于隔离合成 ARM/AArch64/MIPS 样本实测。
- QEMU 采用 GPL-2.0（以发行版为准），gdb 采用 GPL，clang/LLD 采用 Apache-2.0 with LLVM Exceptions；仅模拟授权样本。
