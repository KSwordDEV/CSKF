# ltrace 与动态库调用（R-LDIAG-02）

- 适用系统与版本：Linux；实测 ltrace 0.7.91、ldd（glibc 2.43）、gcc（Kali GNU/Linux Rolling 2026.3，WSL2）。
- 前提：可编译小程序或已存在目标可执行文件；ltrace 依赖被跟踪进程动态链接到 libc，静态链接无效。
- 占位符：`<PID>`、`<PROG>`、`<LIB_FUNC>`。
- 证据状态：靶场实测（`work/redteam/lab-20261225/raw/run2.txt` 第 66–129 行、`raw/run9.txt` 第 43–44 行）。

## 跟踪库函数调用

```bash
# -e 只记录名字匹配的库函数，多个用 + 连接；没有 -e 时输出量很大
ltrace -e malloc+free /bin/ls >/dev/null
# 用自写小程序观察明确的库调用
cat > lt_demo.c <<'EOF'
#include <stdio.h>
#include <string.h>
int main(int argc,char**argv){ char *p = strdup("hello"); printf("%s %zu\n", p, strlen(p)); return 0; }
EOF
gcc -o lt_demo lt_demo.c
ltrace -e strdup+strlen ./lt_demo
```

实测输出：

```text
lt_demo->strdup("hello" <unfinished ...>
libc.so.6->strlen("hello")                       = 5
<... strdup resumed> )                           = 0x60ac940ff010
lt_demo->strlen("hello")                         = 5
libc.so.6->strlen("hello")                       = 5
hello 5
```

判读：`lt_demo->` 表示 `lt_demo` 自身导出的符号（PLT 桩），`libc.so.6->` 是实际库实现；`<unfinished ...>`/`resumed` 是并行排队的符号解析，不是异常。

## 同时看系统调用

```bash
# -S 追加显示系统调用（带 @SYS 后缀），把库调用与底层 syscall 串起来
ltrace -S -e strdup ./lt_demo
```

实测前几行（动态链接器加载阶段）：

```text
brk@SYS(nil)                                     = 0x5e354491a000
access@SYS("/etc/ld.so.preload", 04)             = -2
openat@SYS(AT_FDCWD, "/etc/ld.so.cache", 0x80000, 00) = 3
```

## 附加到进程

```bash
# 与 strace 一样需要 ptrace 权限；非 root 且 ptrace_scope=1 会被拒绝
ltrace -p <PID>
sudo ltrace -p <PID>
```

实测（非 root）：`Cannot attach to pid 24276: Operation not permitted`，内核日志记录 `ptrace attach of "python3 ..."[701] was attempted by "ltrace -p 24276"[703]`。以 root 执行时附加成功（`attach_rc=0`）。

## 查看动态库依赖

```bash
# ldd 会实际以加载器方式运行目标程序来解析依赖，不要对不可信二进制直接跑；只读依赖时可改用 readelf -d
ldd /usr/bin/ls
# 静态链接程序 ldd 会提示不是动态可执行文件
ldd ./lt_static
```

实测：

```text
	linux-vdso.so.1 (0x0000752aa1c81000)
	libselinux.so.1 => /usr/lib/x86_64-linux-gnu/libselinux.so.1 (0x0000752aa1bf9000)
	libc.so.6 => /usr/lib/x86_64-linux-gnu/libc.so.6 (0x0000752aa1a03000)
	/lib64/ld-linux-x86-64.so.2 (0x0000752aa1c82000)
```

静态程序输出：`not a dynamic executable`。

## 观察动态链接器查找过程

```bash
# LD_DEBUG=libs 打印每个库的搜索路径、命中缓存与加载结果；输出走 stderr
LD_DEBUG=libs /bin/ls /etc/hostname 2>&1 | head -12
# LD_DEBUG=statistics 打印链接器启动与重定位耗时
LD_DEBUG=statistics /bin/true 2>&1 | head -10
```

实测 `libs` 片段：

```text
   24301:	find library=libc.so.6 [0]; searching
   24301:	 search cache=/etc/ld.so.cache
   24301:	  trying file=/usr/lib/x86_64-linux-gnu/libc.so.6
```

## 失败输出与下一分支

- `Can't open /nonexistent/cmd: No such file or directory`：目标路径不存在，ltrace 在 exec 前就失败。
- `Cannot attach to pid ...: Operation not permitted`：Yama 限制；确认是否 root，或把跟踪改成 `ltrace ./prog` 从启动开始。
- 只看到 `@SYS` 看不到库调用：目标为静态链接，或 stripped 掉了动态符号表；改用 `strace` / `objdump -d`。
- 程序通过 `LD_PRELOAD` 替换了 libc 符号（见 [内存驻留与进程执行](../../检测响应/内存驻留与进程执行/README.md)）：ltrace 显示的是实际被解析到的符号，要结合 `/proc/<pid>/maps` 核对加载的库路径。

## 对应检测观测

- ltrace/strace 的 ptrace 行为共享同一内核观测面；`LD_DEBUG=libs` 的搜索顺序异常（如先搜当前目录）说明存在 `LD_LIBRARY_PATH`/`/etc/ld.so.preload` 劫持。
- 检查 `/etc/ld.so.preload` 是否被写入是持久化排查点，可见 `access@SYS("/etc/ld.so.preload", 04) = -2` 这类固定探测。

## 来源与许可

- 命令来自 ltrace 0.7.91（GPL-2.0）、glibc ldd、gcc 实测与 `ltrace --help`。
- 靶场配置与原始输出在 `work/redteam/lab-20261225/`（本地，被 `.gitignore` 忽略）。
