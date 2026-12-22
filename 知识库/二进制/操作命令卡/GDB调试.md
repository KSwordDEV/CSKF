# 动态调试 GDB（R-BIN-06）

- 适用系统与版本：Linux；实测 GDB 18.1，Kali GNU/Linux Rolling 2026.3。
- 前提：样本可执行；调试属于本地隔离实验，不对外网。
- 占位符：`<ELF>`、`<ARG>`。
- 证据状态：靶场实测（`work/redteam/lab-20261229/raw/run2.txt` 第 28–92 行）。

## 断点、运行、回溯

```bash
gdb -q ./<ELF>
(gdb) set args <ARG>
(gdb) break greet          # 按符号名下断点
(gdb) run
(gdb) bt                   # 调用栈
(gdb) info registers       # 寄存器快照
```

实测（`run2.txt:28-49`）：`break greet` 命中在 `greet (s=0x7fffffffde1e "AAAAAAAABBBBBBBB") at /tmp/lab9/src/vuln.c:7`，`bt` 显示 `#0 greet`、`#1 main`；`rip 0x55555555518b <greet+12>`（PIE 基址 `0x555555554000` 已加载），`rbp 0x7fffffffda20`、`rsp 0x7fffffffd9d0`。判读：`x/8gx $rsp` 和 `0x7fffffffd9d0` 一致，确认栈帧从 `rsp` 到 `rbp` 是 `0x50` 字节（`sub $0x50,%rsp`）。

## 看栈与内存

```bash
(gdb) x/8gx $rsp           # 按 8 字节十六进制看 8 个 qword
(gdb) x/16bx $rdi          # 按字节看 rdi 指向的参数内容
(gdb) info frame           # 当前栈帧边界、saved rip/rbp
```

实测（`run2.txt:43-48`）：`x/16bx $rdi` 得到 `0x41`×8 然后 `0x42`×8，和命令行参数 `AAAAAAAABBBBBBBB` 对应；`hello AAAAAAAABBBBBBBB` 正常退出（`exited normally`）。判读：`x/16bx` 的地址从 `rdi` 开始，说明 `strcpy` 调用前参数在 `rdi`。

## 观察点（watch）

```bash
(gdb) watch buf            # 监视局部数组 buf 的写入
(gdb) continue
```

实测（`run2.txt:28-79` 内的 watch 段）：`watch buf` 在 `strcpy` 写入时停下，输出 `Old value` / `New value` 对比，定位哪条指令改了缓冲区。

## 崩溃现场

```bash
(gdb) set args <OVERFLOW_INPUT>
(gdb) run
(gdb) info registers rip rsp rbp
(gdb) x/4gx $rsp
```

实测（`run2.txt:80-92`）：40 个 `A` 触发 `SIGSEGV`，`rip 0x55555555518a <main+65>`、`rbp 0x4141414141414141`，`x/4gx $rsp` 显示栈上被 `0x41` 覆盖。判读：`rbp` 全为 `0x41414141...` 说明溢出覆盖到了保存的 `rbp`；`rip` 停在 `ret` 附近则是返回地址被改。

## 失败输出与下一分支

- 断点没命中 → 符号被 strip（`nm` 无输出）；改用地址断点 `break *main+0x20` 或靠 `catch exec` / `starti`。
- PIE 基址每次不同 → 在 GDB 里用符号名断点（GDB 自动加基址），地址要配合 `info proc mappings`。
- 输入含非可打印字节 → 用 `printf 'A%.0s' {1..40}` 或 Python 生成，避免 shell 吞掉。

## 对应检测观测

- 调试本身会在 Linux 留 ptrace 痕迹（`TracerPid` 非 0）；在恶意样本里内建反调试会读 `/proc/self/status`。
- 崩溃时寄存器被模式化字节（`0x41414141`）填满是溢出测试的典型特征，可在 EDR/崩溃转储里当 IOC。

## 来源与许可

- GDB 18.1 实测；项目自行补写，许可 MIT。原始输出 `work/redteam/lab-20261229/raw/run2.txt`（本地）。相关笔记：[二进制/调试](../调试/README.md)。
