# ltrace 与动态库调用（R-LDIAG-02）

- 服务：Linux 用户态进程与动态链接器 ｜ 端口：— ｜ 动作：跟踪库函数调用与系统调用、附加进程、查看动态库依赖与链接器查找过程 ｜ 工具：`ltrace`、`ldd`、`gcc`、`LD_DEBUG` ｜ 适用系统与版本：Linux glibc 动态链接；ltrace 0.7.x（核对版本 0.7.91）、gcc ｜ 前提：可编译最小程序或已有动态链接目标；ltrace 依赖目标动态链接 libc，静态链接无效；附加进程需 ptrace 权限 ｜ 占位符：`<PID>`、`<PROG>` ｜ 证据状态：靶场实测

## 跟踪库函数调用

`ltrace -e malloc+free <PROG> >/dev/null`
条件：只关注指定库函数调用、避免全量输出时使用；`<PROG>` 取待测动态链接可执行文件（如 `/bin/ls`）。
作用：-e 只记录名字匹配的库函数，多个用 `+` 连接；`>/dev/null` 丢弃程序自身输出，只看调用行。

```bash
cat > lt_demo.c <<'EOF'
#include <stdio.h>
#include <string.h>
int main(int argc,char**argv){ char *p = strdup("hello"); printf("%s %zu\n", p, strlen(p)); return 0; }
EOF
```
条件：需要自写最小程序观察明确的库调用时使用；在可写临时目录创建，源码文件名 `lt_demo.c`。
作用：heredoc 写入含 `strdup`/`strlen` 调用的 C 源码，作为下一步编译与跟踪输入。

`gcc -o lt_demo lt_demo.c`
条件：已创建 `lt_demo.c` 时使用。
作用：-o 指定输出可执行文件名并完成编译。

`ltrace -e strdup+strlen ./lt_demo`
条件：运行示例并只看 strdup/strlen 调用时使用。
作用：-e 过滤这两个库函数，输出调用参数与返回值，如 `lt_demo->strdup("hello" <unfinished ...>`、`libc.so.6->strlen("hello") = 5`；`lt_demo->` 表示程序自身 PLT 桩导出的符号，`libc.so.6->` 是实际库实现，`<unfinished ...>` / `resumed` 是并行调用挂起与恢复，不是异常。

## 同时看系统调用

`ltrace -S -e strdup ./lt_demo`
条件：需要把库调用与底层系统调用串起来看时使用。
作用：-S 追加显示系统调用（带 `@SYS` 后缀），如 `brk@SYS(nil)`、`access@SYS("/etc/ld.so.preload", 04) = -2`；`-2` 即 ENOENT，是动态链接器启动阶段的固定探测，不代表故障。

## 附加到进程

`ltrace -p <PID>`
条件：目标进程已存在且当前用户有 ptrace 权限时使用；非 root 且 `ptrace_scope=1` 时只允许附加自己的子进程。
作用：-p 附加到指定 PID；被拒时输出 `Cannot attach to pid <PID>: Operation not permitted`，内核日志记录 `ptrace attach of ... was attempted by "ltrace ..."`。
`sudo ltrace -p <PID>`
条件：需要以 root 越过 Yama 限制附加其他用户进程时使用。
作用：以 root 执行可成功附加，退出时与被跟踪进程分离。

## 查看动态库依赖

`ldd <PROG>`
条件：确认可执行文件依赖哪些共享库时使用；只对可信二进制直接运行，或改用 `readelf -d <PROG>`。
作用：ldd 以加载器方式运行目标解析依赖，输出 `linux-vdso.so.1`、`libselinux.so.1 => /usr/lib/.../libselinux.so.1`、`libc.so.6 => /usr/lib/.../libc.so.6`、`/lib64/ld-linux-x86-64.so.2` 等；静态链接程序输出 `not a dynamic executable`。

## 观察动态链接器查找过程

`LD_DEBUG=libs <PROG> 2>&1 | head -12`
条件：需要看每个库的搜索路径、缓存命中与加载结果时使用；输出走 stderr，故用 2>&1。
作用：LD_DEBUG=libs 打印 `find library=... searching`、`search cache=/etc/ld.so.cache`、`trying file=...` 等行；搜索顺序异常（如先搜当前目录）说明存在 `LD_LIBRARY_PATH`/`/etc/ld.so.preload` 劫持。
`LD_DEBUG=statistics <PROG> 2>&1 | head -10`
条件：观察链接器启动与重定位耗时统计时使用。
作用：LD_DEBUG=statistics 打印链接器加载、重定位次数与耗时。

## 预期输出与失败分支

- `Can't open <路径>: No such file or directory`：目标路径不存在，ltrace 在 exec 前就失败。
- `Cannot attach to pid <PID>: Operation not permitted`：Yama 限制；确认是否 root，或把跟踪改成 `ltrace ./prog` 从启动开始。
- 只看到 `@SYS` 看不到库调用：目标为静态链接，或动态符号表被 stripped；改用 `strace` / `objdump -d`。
- 程序通过 `LD_PRELOAD` 替换了 libc 符号（见 [内存驻留与进程执行](../../检测响应/内存驻留与进程执行/README.md)）：ltrace 显示的是实际被解析到的符号，要结合 `/proc/<PID>/maps` 核对加载的库路径。

## 对应检测观测

- ltrace/strace 的 ptrace 行为共享同一内核观测面；`LD_DEBUG=libs` 的搜索顺序异常（如先搜当前目录）说明存在 `LD_LIBRARY_PATH`/`/etc/ld.so.preload` 劫持。
- 检查 `/etc/ld.so.preload` 是否被写入是持久化排查点，可见 `access@SYS("/etc/ld.so.preload", 04) = -2` 这类固定探测。

## 来源与许可

- 命令来自 ltrace 0.7.91（GPL-2.0）、glibc ldd、gcc 与 `ltrace --help`、`man` 页及隔离靶场实测。
- 项目补写部分采用 MIT 许可。
