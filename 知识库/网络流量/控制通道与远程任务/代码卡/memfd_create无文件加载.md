# Linux memfd_create 无文件加载（R-C2X-262）
语言/运行时：C11（gcc 11+、glibc 2.31+，可直接 `syscall` 回退） ｜ 平台与架构：Linux 5.15+/6.x x86_64 隔离虚拟机 ｜ 依赖与版本：gcc 11+、glibc 2.31+（`memfd_create`、`fexecve`）、Linux 内核头文件（`SYS_memfd_create`、`SYS_execveat`、`AT_EMPTY_PATH`、`MFD_CLOEXEC`）、binutils 2.34+ ｜ 前提与权限：普通用户可执行，受 `/proc/sys/vm/memfd_noexec` 与 seccomp 策略影响；仅自备 ELF/脚本，仅自建隔离虚拟机 ｜ 动作：`memfd_create("<MEMFD_NAME>", MFD_CLOEXEC)`（失败回退 `syscall(SYS_memfd_create, ...)`）→ `ftruncate(fd, size)` → `write(fd, buf, size)` 写入自备 ELF 或脚本 → `lseek(fd, 0, SEEK_SET)` → `fexecve(fd, argv, envp)`，无 `fexecve` 时用 `execveat(fd, "", argv, envp, AT_EMPTY_PATH)` 或 `/proc/self/fd/<fd>` 路径执行；脚本变体验证 `execveat` 对 shebang 的处理；失败分支：`ENOSYS`（内核过旧或 seccomp 拦截 `memfd_create`）、`EPERM`/`EACCES`（`vm.memfd_noexec=1/2` 限制，需先读取该 sysctl）、`ETXTBSY`、`EINVAL`；`MFD_CLOEXEC` 使 fd 在 exec 时关闭，`fexecve` 前不要先 exec 其他程序 ｜ 占位符：`<MEMFD_NAME>`、`<ELF_PATH>`、`<SCRIPT_PATH>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 `R-C2X-262`，是 [RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md) 第十六节「跨平台规避与云容器旁路」中 Linux `memfd_create` 无文件加载的完整单文件 C11 实现，源文件保存为 `memfd_loader.c`（UTF-8 无 BOM）。程序读取**自备** `<ELF_PATH>` 或 `<SCRIPT_PATH>`，写入匿名 `memfd` 后经 `fexecve`、`execveat(AT_EMPTY_PATH)` 或 `/proc/self/fd/<fd>` 执行，用于在隔离虚拟机中学习该机制的组成、运行条件与检测观测：匿名文件描述符如何产生、为什么它仍会触发内核 `exec`、`MFD_CLOEXEC` 对脚本 shebang 的影响，以及 `vm.memfd_noexec`、seccomp 与 `ETXTBSY` 等失败面。

**边界**：只在自建隔离测试虚拟机内加载自备 ELF/脚本，不加载第三方二进制、真实恶意样本或系统工具；不写盘、不持久化、不外连、不走网络，不涉及真实域名、公网 IP、令牌、凭据与密钥。`memfd` 并非「磁盘上没有文件就不可观测」：它仍在内核中持有 `memfd:<name>` 匿名 shmem inode、文件描述符与页缓存，执行仍走 `fs/exec.c` 的 `binfmt`/`begin_new_exec` 路径，留下 `memfd_create`/`execveat` 审计、`/proc/<pid>/exe`、`/proc/<pid>/maps`、`/proc/<pid>/fd` 等观测面（见 [机制与源码拆解](../../../../知识库/Linux/Linux与内核攻防/Linux进程注入与内存执行/机制与源码拆解.md) 第 5.1–5.3 节与 [检测映射](../../../../知识库/Linux/Linux与内核攻防/Linux进程注入与内存执行/检测映射.md) 第 2–5 节）。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../项目文档/写作规范.md)。内核与手册页依据库内归档的 Linux v6.12 源码（`mm/memfd.c`、`fs/exec.c`）与 man-pages（`memfd_create.2`），见 [来源说明：Linux 进程注入与内存执行](../../../../知识库/参考资料/来源说明/红队与对抗/Linux进程注入与内存执行.md)。

自备测试载荷（不提交二进制与样本）：ELF 用自备最小程序 `demo.c`（例如输出 `argv[0]` 与 `/proc/self/exe` 后退出）经 `gcc -O2 -o ./payload/demo.elf demo.c` 生成；脚本写入 `./payload/demo.sh`，第一行为 `#!/bin/sh`、末尾保留换行并 `chmod 0755`。本卡为静态撰写与源码/文档核对，**未编译、未在虚拟机运行、未采集 auditd/eBPF 实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **`memfd_create` 与匿名 inode**。`memfd_create(2)` 创建无路径名、以匿名 shmem（或 hugetlb）页面为后备的文件描述符，初始大小为 0，需 `ftruncate` 或写入才有内容；名字仅用于调试显示，最终 inode 名为 `memfd:<name>`（归档 [mm/memfd.c:301-303、369-371](../../../../知识库/Linux/Linux与内核攻防/Linux进程注入与内存执行/上游原文/linux/mm/memfd.c)）。`MFD_CLOEXEC`（`0x0001`）通过 `get_unused_fd_flags(O_CLOEXEC)` 给 fd 置 close-on-exec（同文件 381 行）；它只决定 exec 成功后 fd 是否自动关闭，与 `MFD_NOEXEC_SEAL` 的封存/执行许可（inode 去掉 `0111` 并置 `F_SEAL_EXEC`，401-409 行）不是同一层。
2. **libc 包装与 `syscall` 回退**。首选 glibc 的 `memfd_create()`；若返回 `ENOSYS` 再用 `syscall(SYS_memfd_create, name, flags)` 复核一次，兼容缺少包装或运行期符号不可用的旧环境（x86_64 上 `SYS_memfd_create=319`）。seccomp 按系统调用号过滤，两条路径最终都进入同一 `memfd_create` 系统调用，因此 seccomp 拦截时回退仍失败，不能把回退当作绕过 seccomp 的手段。
3. **`vm.memfd_noexec` 必须先读后判**。程序启动后先读 `/proc/sys/vm/memfd_noexec` 并记 `sysctl.read` 日志，再尝试创建；文件缺失（<6.3 或未挂 procfs）只记 `WARN`，最终以系统调用实际返回为准。归档 v6.12 的 `check_sysctl_memfd_noexec()`（[mm/memfd.c:307-328](../../../../知识库/Linux/Linux与内核攻防/Linux进程注入与内存执行/上游原文/linux/mm/memfd.c)）在本轮调用既未带 `MFD_EXEC` 也未带 `MFD_NOEXEC_SEAL` 时：策略值达到 `NOEXEC_SEAL` 档则自动补 `MFD_NOEXEC_SEAL`（inode 失去执行位，随后 exec 在 `do_open_execat()` 的 `path_noexec` 处返回 `EACCES`），达到 `NOEXEC_ENFORCED` 档则直接在 `memfd_create()` 返回 `EACCES` 并打印 `pr_err_ratelimited`。不同内核/发行版对 `1`、`2` 等数值档位的定义与阈值随版本变化，卡片不写死数值；程序把 `EPERM`/`EACCES` 归为退出 4（`E_PERM`），日志 `err` 同时带出 `errno` 名称。
4. **写入、偏移与 `ETXTBSY`**。顺序固定为 `ftruncate(fd, size)` → 循环 `write(fd, buf, size)`（处理部分写与 `EINTR`，不靠单次 `write` 假定写满）→ `lseek(fd, 0, SEEK_SET)` 核对返回 0 → `fstat` 核对类型、大小与执行位，并用 `fcntl(F_GETFD)` 核对 `FD_CLOEXEC` 与配置一致。若同一 memfd 正被其他进程/线程执行或同时以可写方式共享，写入可能得到 `ETXTBSY`，程序按退出 2（`E_INTERNAL`）记录并关闭 fd；不要在写一半时执行同一 fd。
5. **`MFD_CLOEXEC` 与「exec 前不要先 exec 其他程序」**。带 `MFD_CLOEXEC` 的 fd 在任意一次成功 exec 时被内核关闭；`fexecve`/`execveat` 自身在关闭前已取得文件引用，ELF 场景仍可完成装载。但若在创建 memfd 与 `fexecve` 之间先 `exec` 了其他程序，CLOEXEC fd 已消失，后续 `fexecve` 只会得到 `EBADF`（或 fd 号被复用）。本卡在同一次 `main` 流程内完成后立即执行，不插入中间 exec；`--no-cloexec` 只用于脚本对照实验，会让 fd 残留到新映像中。
6. **脚本变体与 shebang**。`fexecve` 通常落到 `execveat(fd, "", argv, envp, AT_EMPTY_PATH)`；内核 `alloc_bprm()` 对空路径构造 `/dev/fd/%d`，若 fd 带 close-on-exec 就置 `BINPRM_FLAGS_PATH_INACCESSIBLE`（归档 [fs/exec.c:1521-1545](../../../../知识库/Linux/Linux与内核攻防/Linux进程注入与内存执行/上游原文/linux/fs/exec.c)），`binfmt_script` 在该标志下返回 `ENOENT`，因为解释器无法在 exec 后重新打开已关闭的 `/dev/fd/N`。因此默认 `MFD_CLOEXEC` 下脚本经 `fexecve`/`execveat(AT_EMPTY_PATH)` 会失败并报 `ENOENT`（本卡映射为退出 1 `E_NOT_FOUND`）；用 `--no-cloexec` 去掉 `MFD_CLOEXEC` 后，fd 在执行期间保持打开，解释器才能打开 `/dev/fd/N` 或 `/proc/self/fd/N` 读取脚本，脚本成功运行且新映像中仍能看到该 fd。`/proc/self/fd/<fd>` 路径方法配合 CLOEXEC 时，`execve` 可能成功启动解释器，解释器随后因 fd 已关闭而报错退出，loader 已不在；脚本执行建议统一使用 `--no-cloexec`。
7. **ELF 动态/静态装载与 argv/envp**。memfd 中的 ELF 进入常规 `load_elf_binary`：主映像映射来自 `memfd:<name> (deleted)`，若为动态 ELF，其 `PT_INTERP`（如 `/lib64/ld-linux-x86-64.so.2`）与共享库仍从磁盘加载；若为静态 ELF 则不需要解释器。`argv[0]` 传入 `<MEMFD_NAME>`；脚本场景下内核会把解释器作为 `argv[0]` 并把脚本路径（`/dev/fd/<fd>` 或 `/proc/self/fd/<fd>` 等）插入参数，`envp` 沿用当前 `environ`。
8. **先校验、后落内核**。读取载荷后先校验格式：ELF 必须是 x86_64 小端 ELF64、类型 `ET_EXEC`/`ET_DYN`、程序头表完全落在文件内；脚本必须以 `#!` 开头且前 256 字节内含换行与非空解释器（Linux `binfmt_script` 只读首 256 字节，无换行会以 `ENOEXEC` 失败）。格式不符在创建 memfd 之前返回退出 3（`E_VERIFY`），不改任何内核对象。
9. **`--selftest` 只读路径**。仅做四层配置合并、字段校验、`/proc/sys/vm/memfd_noexec` 读取、编译期接口探查与两条载荷路径的 `stat`，向 `stdout` 输出摘要；不创建 memfd、不写文件、不调用 `fexecve`/`execveat`、不要求载荷存在。

## 配置、占位符与日志

占位符只列本卡实际使用的项；`<MEMFD_NAME>`、`<ELF_PATH>`、`<SCRIPT_PATH>` 来自 `R-C2X-262` 交接行，`<CONFIG_FILE>`、`<LOG_LEVEL>` 来自 D02 第 2 节。五项均按 D02 第 2.1 节四层顺序注入：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏，默认值只用于隔离靶场。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<MEMFD_NAME>` | string，默认 `cskf-lab-memfd`；1–200 字符，仅 `[A-Za-z0-9._-]` | `memfd_name` | `CSKF_MEMFD_NAME` | `CSKF_MEMFD_NAME_DEFAULT` | 传给 `memfd_create` 的显示名，inode 与 `/proc` 中呈现为 `memfd:<MEMFD_NAME>` |
| `<ELF_PATH>` | path，默认 `./payload/demo.elf`；1–260 字符 | `elf_path` | `CSKF_ELF_PATH` | `CSKF_ELF_PATH_DEFAULT` | `--mode elf` 读取的自备 ELF 路径 |
| `<SCRIPT_PATH>` | path，默认 `./payload/demo.sh`；1–260 字符 | `script_path` | `CSKF_SCRIPT_PATH` | `CSKF_SCRIPT_PATH_DEFAULT` | `--mode script` 读取的自备脚本路径 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | JSON 配置路径；≤1 MiB、UTF-8 无 BOM、顶层对象 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | JSONL 日志过滤阈值 |

本卡自有命令行选项（不扩展 D02 占位符表）：`--mode elf|script`（默认 `elf`）、`--method auto|fexecve|execveat|procfd`（默认 `auto`：`fexecve` → `execveat` → `procfd`，仅 `ENOSYS` 自动回退）、`--cloexec on|off`（默认 `on`，等价默认带 `MFD_CLOEXEC`；`--no-cloexec` 为 `off`）、`--selftest`（只读自检）、`--config <path>`、`--memfd-name <name>`、`--elf-path <path>`、`--script-path <path>`、`--log-level <level>`、`--help`。

隔离靶场 `cskf.json` 示例（只含本卡字段）：

```json
{
  "memfd_name": "cskf-lab-memfd",
  "elf_path": "./payload/demo.elf",
  "script_path": "./payload/demo.sh",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；不含真实令牌、凭据与主机信息，测试后删除，不提交入库。
检测/噪声：读取配置文件不产生目标侧改动；`config.loaded` 只记录模式、方法、开关、日志级别与 memfd 名称，不打印载荷字节与绝对路径。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `memfdload`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`。事件名：`config.load`、`config.loaded`、`sysctl.read`、`selftest.begin`、`selftest.ok`、`payload.verified`、`memfd.flags`、`memfd.created`、`memfd.fallback`、`memfd.written`、`exec.attempt`、`exec.fallback`、`exec.failed`、`cleanup.done`、`fatal`。

一条虚构的成功流程与一条脚本 CLOEXEC 失败示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"memfdload","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: mode=elf method=auto cloexec=1 log_level=INFO name=cskf-lab-memfd"}
{"ts":"2026-12-22T08:00:00.128Z","level":"INFO","component":"memfdload","event":"sysctl.read","session_id":"","task_id":"","rc":0,"msg":"vm.memfd_noexec=0"}
{"ts":"2026-12-22T08:00:00.130Z","level":"INFO","component":"memfdload","event":"payload.verified","session_id":"","task_id":"","rc":0,"msg":"payload verified: kind=elf size=16384","bytes":16384}
{"ts":"2026-12-22T08:00:00.131Z","level":"INFO","component":"memfdload","event":"memfd.created","session_id":"","task_id":"","rc":0,"msg":"memfd created via libc: name=cskf-lab-memfd flags=0x1 fd=3"}
{"ts":"2026-12-22T08:00:00.132Z","level":"INFO","component":"memfdload","event":"memfd.written","session_id":"","task_id":"","rc":0,"msg":"payload written: size=16384 lseek=0 mode=0777 cloexec=1","bytes":16384}
{"ts":"2026-12-22T08:00:00.133Z","level":"INFO","component":"memfdload","event":"exec.attempt","session_id":"","task_id":"","rc":0,"msg":"trying method=fexecve fd=3 mode=elf cloexec=1"}
{"ts":"2026-12-22T08:00:00.140Z","level":"ERROR","component":"memfdload","event":"exec.failed","session_id":"","task_id":"","rc":1,"msg":"method=fexecve failed; loader still alive","err":"E_NOT_FOUND: ENOENT (2); script with CLOEXEC fd: interpreter cannot reopen /dev/fd/N"}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 与 `err` 只含阶段、模式、标志、大小、errno 名称与结果，不含载荷字节、令牌或真实主机信息。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；exec 成功（内核替换进程映像后不再返回 loader） |
| 1 | `E_ARG` | 未知参数或缺值；`--mode`/`--method`/`--log-level`/`--cloexec` 非法；memfd 名称字符集或长度非法；路径超长；显式 `--config`/`CSKF_CONFIG` 不存在或参数长度越界；配置/路径打开失败的其他参数类错误 |
| 1 | `E_NOT_FOUND` | 载荷路径不存在；脚本配合 `MFD_CLOEXEC` 经 `fexecve`/`execveat(AT_EMPTY_PATH)` 返回 `ENOENT`；`/proc/self/fd/<fd>` 路径方法返回 `ENOENT` |
| 2 | `E_INTERNAL` | `ENOSYS`（内核过旧或 seccomp 返回 `ENOSYS`）；`ETXTBSY`（memfd 正被并发执行/写入）；`EIO`/`ENOMEM`/`ENOSPC`/`EFBIG`、`write` 返回 0、内部接口错误等 |
| 3 | `E_JSON` | 配置文件为空、超 1 MiB、带 UTF-8 BOM、含 NUL 或非法 UTF-8、JSON 语法错误、顶层非对象、重复键、尾随内容 |
| 3 | `E_VERIFY` | JSON 已知字段类型不符或超长；ELF 非 x86_64 小端 ELF64/程序头越界；脚本无 `#!`、前 256 字节无换行或解释器为空；memfd 大小不符；`FD_CLOEXEC` 与配置不一致；`ENOEXEC` |
| 4 | `E_PERM` | `memfd_create` 返回 `EPERM`/`EACCES`（`vm.memfd_noexec` 或 seccomp 限制）；memfd inode 无执行位；exec 返回 `EACCES`/`EPERM`；配置文件或载荷打开被拒；`write`/`ftruncate` 权限被拒 |

构建：`gcc -std=c11 -O2 -Wall -Wextra -Werror -D_GNU_SOURCE -o memfd_loader memfd_loader.c`（gcc 11+、glibc 2.31+、Linux 5.15+/6.x x86_64 头文件；输出 `memfd_loader`，编译产物与自备载荷不提交）。
校验：`./memfd_loader --selftest`（只读核对四层配置、字段校验、`/proc/sys/vm/memfd_noexec` 与编译期接口并输出摘要，不创建 memfd、不执行载荷；退出 0 表示自检通过）。

## 代码单元

源码按职责分为 12 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `memfd_loader.c`。

### 1. 文件头、编译期默认宏、配置结构与错误状态

本段给出 `memfd_loader.c` 的用途说明、头文件集合、`MFD_*` 与 `CSKF_*_DEFAULT` 编译期后备宏、容量上限常量、最终配置 `struct config`、日志阈值与统一错误状态。`set_error` 把 D02 退出码与短码带到 `main` 统一写 `fatal` 日志；所有全局状态只存在于当前进程内，不写盘、不联网。

```c
// memfd_loader.c 第 1/12 段：文件头、编译期默认宏、配置结构与错误状态
// memfd_loader.c —— R-C2X-262 Linux memfd_create 无文件加载教学卡（仅隔离虚拟机）
// 用途：把自备 ELF/脚本写入 memfd，再经 fexecve/execveat(AT_EMPTY_PATH)//proc/self/fd 执行。
// 输入：D02 四层配置（--config、CSKF_*、JSON、宏默认）与 --mode/--method/--cloexec/--selftest。
// 依赖：gcc 11+、glibc 2.31+、Linux 5.15+/6.x x86_64 头文件；不链额外库。
// 输出：stderr JSON Lines 日志，stdout 仅 --help/--selftest 摘要，退出码 0-4（D02 5.1）。
#define _GNU_SOURCE
#include <ctype.h>
#include <elf.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>
// 兼容旧头文件缺少 MFD_* 常量时的编译；数值与 Linux uapi/linux/memfd.h 一致
#ifndef MFD_CLOEXEC
#define MFD_CLOEXEC 0x0001U
#endif
#ifndef MFD_ALLOW_SEALING
#define MFD_ALLOW_SEALING 0x0002U
#endif
#ifndef MFD_NOEXEC_SEAL
#define MFD_NOEXEC_SEAL 0x0008U
#endif
#ifndef MFD_EXEC
#define MFD_EXEC 0x0010U
#endif
// 编译期默认宏：只为隔离靶场默认值，命令行/环境变量/JSON 可覆盖
#ifndef CSKF_MEMFD_NAME_DEFAULT
#define CSKF_MEMFD_NAME_DEFAULT "cskf-lab-memfd"
#endif
#ifndef CSKF_ELF_PATH_DEFAULT
#define CSKF_ELF_PATH_DEFAULT "./payload/demo.elf"
#endif
#ifndef CSKF_SCRIPT_PATH_DEFAULT
#define CSKF_SCRIPT_PATH_DEFAULT "./payload/demo.sh"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
// 容量上限：配置 1 MiB（D02）、载荷 64 MiB、memfd 名 200 字符、路径 260 字符
#define MAX_CFG_BYTES (1024 * 1024)
#define MAX_PAYLOAD_BYTES (64u * 1024u * 1024u)
#define MAX_NAME_LEN 200
#define MAX_PATH_LEN 260
// D02 日志级别：数值越大越严重，低于 g_log_level 的消息不写出
enum { LOG_DEBUG = 0, LOG_INFO = 1, LOG_WARN = 2, LOG_ERROR = 3 };
// config：程序最终使用的配置；字符串为空表示尚未由命令行/环境/JSON 设置
struct config {
    char memfd_name[MAX_NAME_LEN + 1];   // <MEMFD_NAME>，memfd inode 显示为 memfd:<name>
    char elf_path[MAX_PATH_LEN + 1];     // <ELF_PATH>，自备 ELF 载荷路径
    char script_path[MAX_PATH_LEN + 1];  // <SCRIPT_PATH>，自备脚本载荷路径
    char log_level[16];                  // <LOG_LEVEL>，DEBUG/INFO/WARN/ERROR
    char mode[8];                        // elf 或 script（命令行专有，默认 elf）
    char method[16];                     // auto/fexecve/execveat/procfd（命令行专有）
    int cloexec;                         // 1=带 MFD_CLOEXEC（默认），0=不带（脚本变体）
    int selftest;                        // 1=只读自检，不创建 memfd、不执行
    int help;                            // 1=打印用法后退出 0
    char config_path[PATH_MAX];          // <CONFIG_FILE> 最终路径
    int config_explicit;                 // 1=路径来自 --config/CSKF_CONFIG，缺失即报错
};
// 全局日志阈值与统一错误状态：函数失败时调用 set_error 填入 D02 退出码与短码
static int g_log_level = LOG_INFO;
static int g_err_code = 2;               // 默认 E_INTERNAL，避免未设置时返回 0
static char g_err_short[16] = "E_INTERNAL";
static char g_err_detail[512] = "";
```
条件：见卡头前提；本段另需以 gcc 11+、glibc 2.31+ 在 Linux x86_64 隔离虚拟机上编译；宏默认值只作靶场默认，不含真实地址、凭据与密钥。
检测/噪声：无独立行为，随主流程（配置合并、memfd 创建与执行）触发；本段只有编译期声明与静态存储，不产生文件、进程或系统调用事件。

### 2. 日志级别、JSON 转义、UTC 时间戳与 JSON Lines 输出

本段实现 `parse_log_level`、`level_name`、`json_escape_to`、`utc_now_ms`、`errno_name`、`set_error` 与 `emit_log`：前者把 `DEBUG/INFO/WARN/ERROR` 映射为 0–3，`emit_log` 按 D02 第 4 节把固定字段与可选 `err`/`bytes` 写成单行 JSONL 到 `stderr`，`set_error` 记录退出码、短码与原因供 `main` 统一收口。

```c
// memfd_loader.c 第 2/12 段：日志级别、JSON 转义、UTC 时间戳与 JSON Lines 输出
// parse_log_level：把级别名映射为 0..3；输入配置字符串，返回 0 成功、-1 非法枚举。
static int parse_log_level(const char *s, int *out) {
    if (!s) return -1;
    // 仅接受 D02 第 4.1 节四个枚举值，大小写敏感
    if (!strcmp(s, "DEBUG")) { *out = LOG_DEBUG; return 0; }
    if (!strcmp(s, "INFO"))  { *out = LOG_INFO;  return 0; }
    if (!strcmp(s, "WARN"))  { *out = LOG_WARN;  return 0; }
    if (!strcmp(s, "ERROR")) { *out = LOG_ERROR; return 0; }
    return -1;
}
// level_name：把级别数值转成 JSONL 中的字符串；输入 0..3，越界回退 ERROR。
static const char *level_name(int lvl) {
    switch (lvl) {
    case LOG_DEBUG: return "DEBUG";
    case LOG_INFO:  return "INFO";
    case LOG_WARN:  return "WARN";
    default:        return "ERROR";
    }
}
// json_escape_to：按 RFC 8259 转义字符串（引号、反斜杠、控制字符），输出不含外层引号；
// 输入 src 与输出缓冲，无返回值；超长时截断并保证 NUL 结尾，UTF-8 多字节原样保留。
static void json_escape_to(const char *src, char *dst, size_t cap) {
    if (!dst || cap == 0) return;
    size_t o = 0;
    // 逐字节处理；为转义序列预留空间，保证不会写出缓冲区
    for (const unsigned char *p = (const unsigned char *)src; p && *p && o + 7 < cap; ++p) {
        if (*p == '"' || *p == '\\') { dst[o++] = '\\'; dst[o++] = (char)*p; }
        else if (*p == '\n') { dst[o++] = '\\'; dst[o++] = 'n'; }
        else if (*p == '\r') { dst[o++] = '\\'; dst[o++] = 'r'; }
        else if (*p == '\t') { dst[o++] = '\\'; dst[o++] = 't'; }
        else if (*p < 0x20) { o += (size_t)snprintf(dst + o, cap - o, "\\u%04x", (unsigned)*p); }
        else dst[o++] = (char)*p;
    }
    dst[o] = '\0';
}
// utc_now_ms：输出 RFC 3339 UTC 毫秒时间戳 YYYY-MM-DDTHH:MM:SS.mmmZ；无返回值。
static void utc_now_ms(char *out, size_t cap) {
    struct timespec ts;
    // CLOCK_REALTIME 失败概率极低；失败时回退固定占位时间并保持 JSON 合法
    if (clock_gettime(CLOCK_REALTIME, &ts) != 0) { snprintf(out, cap, "1970-01-01T00:00:00.000Z"); return; }
    struct tm tm;
    gmtime_r(&ts.tv_sec, &tm);
    // tv_nsec 取毫秒部分，保证三位小数且带 Z
    snprintf(out, cap, "%04d-%02d-%02dT%02d:%02d:%02d.%03ldZ",
             tm.tm_year + 1900, tm.tm_mon + 1, tm.tm_mday,
             tm.tm_hour, tm.tm_min, tm.tm_sec, ts.tv_nsec / 1000000L);
}
// errno_name：把常见 errno 映射为名称用于日志 err 字段；未知值返回 EUNKNOWN。
static const char *errno_name(int e) {
    switch (e) {
    case ENOSYS: return "ENOSYS"; case EPERM: return "EPERM"; case EACCES: return "EACCES";
    case ENOENT: return "ENOENT"; case ETXTBSY: return "ETXTBSY"; case EINVAL: return "EINVAL";
    case EBADF: return "EBADF"; case EIO: return "EIO"; case ENOMEM: return "ENOMEM";
    case ENOSPC: return "ENOSPC"; case EFBIG: return "EFBIG"; case E2BIG: return "E2BIG";
    case ENAMETOOLONG: return "ENAMETOOLONG"; case ELOOP: return "ELOOP"; case ENOEXEC: return "ENOEXEC";
    case EFAULT: return "EFAULT"; default: return "EUNKNOWN";
    }
}
// set_error：记录统一的 D02 退出码、短码与原因；后续由 main 写 fatal 日志并返回该码。
// 输入 code 取 0-4，short_code 为 5.2 节短码，detail 为 fmt 可变参数；无返回值。
static void set_error(int code, const char *short_code, const char *fmt, ...) {
    g_err_code = code;
    snprintf(g_err_short, sizeof(g_err_short), "%s", short_code ? short_code : "E_INTERNAL");
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(g_err_detail, sizeof(g_err_detail), fmt ? fmt : "", ap);
    va_end(ap);
}
// emit_log：按 D02 第 4 节向 stderr 写一行 JSONL；低于 g_log_level 直接丢弃。
// event 为小写点分事件名，msg ≤256 字符，err/bytes 可选（err 为 NULL、bytes<0 时省略）。
static void emit_log(int lvl, const char *event, int rc, const char *msg, const char *err, long long bytes) {
    if (lvl < g_log_level) return;
    char ts[40], emsg[600], eerr[600];
    utc_now_ms(ts, sizeof(ts));
    json_escape_to(msg ? msg : "", emsg, sizeof(emsg));
    // 固定字段：component 统一 memfdload，session_id/task_id 本卡无会话与任务上下文
    fprintf(stderr, "{\"ts\":\"%s\",\"level\":\"%s\",\"component\":\"memfdload\",\"event\":\"%s\","
                    "\"session_id\":\"\",\"task_id\":\"\",\"rc\":%d,\"msg\":\"%s\"",
            ts, level_name(lvl), event, rc, emsg);
    // 可选 err 字段：保存短码与原因，同样做 JSON 转义并限长
    if (err && *err) {
        json_escape_to(err, eerr, sizeof(eerr));
        fprintf(stderr, ",\"err\":\"%s\"", eerr);
    }
    // 可选 bytes 字段：只记录本轮载荷/写入字节数，不记录缓冲区容量
    if (bytes >= 0) fprintf(stderr, ",\"bytes\":%lld", bytes);
    fputc('}', stderr);
    fputc('\n', stderr);
    // 立即刷新，保证 exec 替换进程映像前日志已落到底层文件或终端
    fflush(stderr);
}
```
条件：见卡头前提；本段只依赖 libc 与系统时钟；`msg`/`err` 截断在内部缓冲内，单条日志不超过约 2 KiB。
检测/噪声：无独立行为，随主流程触发；日志写到 `stderr`，不写盘、不访问网络，不包含载荷字节、令牌或真实主机信息。

### 3. 轻量 JSON 解析器

本段实现 RFC 8259 的递归下降子集：空白、字符串（含 `\uXXXX` 与代理对解码）、数字、字面量、对象/数组递归跳过，嵌套深度上限 16。解析错误返回 `JP_SYNTAX`（对应 `E_JSON`），由下一段区分类型错误与内存不足；不依赖第三方 JSON 库。

```c
// memfd_loader.c 第 3/12 段：轻量 JSON 解析器（RFC 8259 子集，覆盖配置文件语法校验）
// 解析结果码：0=成功，1=语法错误（E_JSON），2=类型错误（E_VERIFY），3=内存不足（E_INTERNAL）
enum { JP_OK = 0, JP_SYNTAX = 1, JP_TYPE = 2, JP_NOMEM = 3 };
// jp：解析游标，s/n 为只读文本，p 为当前偏移；不拥有输入内存
typedef struct { const char *s; size_t n; size_t p; } jp;
// jp_ws：跳过 RFC 8259 允许的四种空白字符；无返回值。
static void jp_ws(jp *j) {
    while (j->p < j->n && (j->s[j->p] == ' ' || j->s[j->p] == '\t' ||
                           j->s[j->p] == '\n' || j->s[j->p] == '\r')) j->p++;
}
// hexval：把一个十六进制字符转 0..15，非法返回 -1；供 \uXXXX 解码使用。
static int hexval(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}
// utf8_append：把 Unicode 码点编码成 UTF-8 追加到 out（受 cap 限制）；无返回值。
static void utf8_append(unsigned cp, char *out, size_t cap, size_t *o) {
    unsigned char b[4]; int n;
    // 按码点范围选择 1-4 字节 UTF-8 编码
    if (cp < 0x80) { b[0] = (unsigned char)cp; n = 1; }
    else if (cp < 0x800) { b[0] = 0xC0 | (cp >> 6); b[1] = 0x80 | (cp & 0x3F); n = 2; }
    else if (cp < 0x10000) { b[0] = 0xE0 | (cp >> 12); b[1] = 0x80 | ((cp >> 6) & 0x3F); b[2] = 0x80 | (cp & 0x3F); n = 3; }
    else { b[0] = 0xF0 | (cp >> 18); b[1] = 0x80 | ((cp >> 12) & 0x3F); b[2] = 0x80 | ((cp >> 6) & 0x3F); b[3] = 0x80 | (cp & 0x3F); n = 4; }
    for (int i = 0; i < n; i++) if (out && *o + 1 < cap) out[(*o)++] = (char)b[i];
}
// jp_string：校验并解码一个 JSON 字符串；out 可传 NULL 只校验，返回是否成功。
static bool jp_string(jp *j, char *out, size_t cap) {
    if (j->p >= j->n || j->s[j->p] != '"') return false;
    j->p++;
    size_t o = 0;
    // 逐字符读取直到未转义的双引号；未闭合、裸控制字符或非法转义均失败
    while (j->p < j->n) {
        unsigned char c = (unsigned char)j->s[j->p++];
        if (c == '"') { if (out && cap) out[o < cap ? o : cap - 1] = '\0'; return true; }
        if (c < 0x20) return false;
        if (c != '\\') { if (out && o + 1 < cap) out[o++] = (char)c; continue; }
        if (j->p >= j->n) return false;
        char e = j->s[j->p++];
        // \u 分支：读取 4 位十六进制并处理 UTF-16 代理对，拒绝孤立代理项
        if (e == 'u') {
            if (j->p + 4 > j->n) return false;
            unsigned cp = 0;
            for (int k = 0; k < 4; k++) { int h = hexval(j->s[j->p++]); if (h < 0) return false; cp = (cp << 4) | (unsigned)h; }
            if (cp >= 0xD800 && cp <= 0xDBFF) {
                if (j->p + 6 > j->n || j->s[j->p] != '\\' || j->s[j->p + 1] != 'u') return false;
                j->p += 2; unsigned lo = 0;
                for (int k = 0; k < 4; k++) { int h = hexval(j->s[j->p++]); if (h < 0) return false; lo = (lo << 4) | (unsigned)h; }
                if (lo < 0xDC00 || lo > 0xDFFF) return false;
                cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
            } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
            utf8_append(cp, out, cap, &o);
            continue;
        }
        // 常见单字符转义映射；未知转义序列是语法错误
        char ch;
        if (e == '"' || e == '\\' || e == '/') ch = e;
        else if (e == 'b') ch = '\b'; else if (e == 'f') ch = '\f';
        else if (e == 'n') ch = '\n'; else if (e == 'r') ch = '\r';
        else if (e == 't') ch = '\t'; else return false;
        if (out && o + 1 < cap) out[o++] = ch;
    }
    return false;
}
// jp_number：按 RFC 8259 文法校验数字并跳过；返回是否成功。
static bool jp_number(jp *j) {
    if (j->p < j->n && j->s[j->p] == '-') j->p++;
    if (j->p >= j->n) return false;
    // 整数部分：0 后不得直接跟数字，否则须以 1-9 开头
    if (j->s[j->p] == '0') j->p++;
    else if (j->s[j->p] >= '1' && j->s[j->p] <= '9') { while (j->p < j->n && j->s[j->p] >= '0' && j->s[j->p] <= '9') j->p++; }
    else return false;
    // 可选小数与指数部分：各自要求至少一位数字
    if (j->p < j->n && j->s[j->p] == '.') {
        j->p++; size_t st = j->p;
        while (j->p < j->n && j->s[j->p] >= '0' && j->s[j->p] <= '9') j->p++;
        if (j->p == st) return false;
    }
    if (j->p < j->n && (j->s[j->p] == 'e' || j->s[j->p] == 'E')) {
        j->p++; if (j->p < j->n && (j->s[j->p] == '+' || j->s[j->p] == '-')) j->p++;
        size_t st = j->p;
        while (j->p < j->n && j->s[j->p] >= '0' && j->s[j->p] <= '9') j->p++;
        if (j->p == st) return false;
    }
    return true;
}
// jp_literal：匹配 true/false/null 字面量；返回是否匹配。
static bool jp_literal(jp *j, const char *lit) {
    size_t len = strlen(lit);
    if (j->p + len > j->n || memcmp(j->s + j->p, lit, len) != 0) return false;
    j->p += len; return true;
}
// jp_value：校验并跳过一个任意 JSON 值；depth 限制嵌套不超过 16 层防栈耗尽。
static bool jp_value(jp *j, int depth) {
    if (depth > 16) return false;
    jp_ws(j);
    if (j->p >= j->n) return false;
    char c = j->s[j->p];
    // 标量：字符串、数字与三个字面量
    if (c == '"') return jp_string(j, NULL, 0);
    if (c == 't') return jp_literal(j, "true");
    if (c == 'f') return jp_literal(j, "false");
    if (c == 'n') return jp_literal(j, "null");
    if (c == '-' || (c >= '0' && c <= '9')) return jp_number(j);
    // 对象与数组：递归校验内部元素与逗号/括号配对，对象成员必须为 "key": value
    if (c == '{' || c == '[') {
        char close = (c == '{') ? '}' : ']';
        j->p++; jp_ws(j);
        if (j->p < j->n && j->s[j->p] == close) { j->p++; return true; }
        for (;;) {
            if (c == '{') {
                if (!jp_string(j, NULL, 0)) return false;
                jp_ws(j);
                if (j->p >= j->n || j->s[j->p] != ':') return false;
                j->p++;
            }
            if (!jp_value(j, depth + 1)) return false;
            jp_ws(j);
            if (j->p >= j->n) return false;
            if (j->s[j->p] == ',') { j->p++; continue; }
            if (j->s[j->p] == close) { j->p++; return true; }
            return false;
        }
    }
    return false;
}
```
条件：见卡头前提；本段为纯内存解析，`jp` 只引用调用方提供的配置文本，调用结束前文本必须保持有效。
检测/噪声：无独立行为，随主流程（配置加载）触发；不产生文件、进程或系统调用事件。

### 4. 顶层配置对象解析与 UTF-8 校验

本段定义 JSON 配置层 `struct json_layer`，实现限长复制 `copy_trunc`、UTF-8 校验 `valid_utf8` 与顶层对象解析 `parse_config_json`：只抽取 `memfd_name`、`elf_path`、`script_path`、`log_level` 四个已知字符串字段并记录是否出现；重复键、尾随内容、非法转义归 `JP_SYNTAX`，已知字段类型不符或超长归 `JP_TYPE`，未知字段只计数且不打印值。

```c
// memfd_loader.c 第 4/12 段：顶层配置对象解析与 UTF-8 校验
// json_layer：保存配置文件里出现过的四个字段；has_* 区分“未出现”和“空串”
struct json_layer {
    char memfd_name[MAX_NAME_LEN + 1];
    char elf_path[MAX_PATH_LEN + 1];
    char script_path[MAX_PATH_LEN + 1];
    char log_level[32];
    int has_name, has_elf, has_script, has_level;
    int unknown_fields;
};
// copy_trunc：把字符串限长复制到固定缓冲并保证 NUL 结尾；无返回值。
static void copy_trunc(char *dst, size_t cap, const char *src) {
    if (!dst || cap == 0) return;
    snprintf(dst, cap, "%s", src ? src : "");
}
// valid_utf8：校验字节串是否为合法 UTF-8（拒绝过长编码、孤立续字节与代理区）。
static bool valid_utf8(const unsigned char *s, size_t n) {
    for (size_t i = 0; i < n; ) {
        unsigned c = s[i];
        if (c < 0x80) { i++; continue; }
        // 根据首字节判断 2/3/4 字节序列并检查续字节、最小码点与上下界
        if ((c & 0xE0) == 0xC0) {
            if (i + 1 >= n || (s[i + 1] & 0xC0) != 0x80) return false;
            unsigned cp = ((c & 0x1F) << 6) | (s[i + 1] & 0x3F);
            if (cp < 0x80) return false;
            i += 2;
        } else if ((c & 0xF0) == 0xE0) {
            if (i + 2 >= n || (s[i + 1] & 0xC0) != 0x80 || (s[i + 2] & 0xC0) != 0x80) return false;
            unsigned cp = ((c & 0x0F) << 12) | ((s[i + 1] & 0x3F) << 6) | (s[i + 2] & 0x3F);
            if (cp < 0x800 || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
            i += 3;
        } else if ((c & 0xF8) == 0xF0) {
            if (i + 3 >= n || (s[i + 1] & 0xC0) != 0x80 || (s[i + 2] & 0xC0) != 0x80 || (s[i + 3] & 0xC0) != 0x80) return false;
            unsigned cp = ((c & 0x07) << 18) | ((s[i + 1] & 0x3F) << 12) | ((s[i + 2] & 0x3F) << 6) | (s[i + 3] & 0x3F);
            if (cp < 0x10000 || cp > 0x10FFFF) return false;
            i += 4;
        } else return false;
    }
    return true;
}
// parse_config_json：解析顶层对象到 json_layer，拒绝重复键、非法值类型与尾随内容。
// 返回值取 JP_OK/JP_SYNTAX/JP_TYPE/JP_NOMEM；未知字段只计数，不打印字段值。
static int parse_config_json(const char *text, size_t len, struct json_layer *jl) {
    jp j = { text, len, 0 };
    jp_ws(&j);
    if (j.p >= j.n || j.s[j.p] != '{') return JP_SYNTAX;
    j.p++;
    char **keys = NULL;
    size_t nkeys = 0, cap = 0;
    int rc = JP_OK, type_err = 0;
    jp_ws(&j);
    // 空对象直接进入尾部空白与尾随内容检查
    if (j.p < j.n && j.s[j.p] == '}') { j.p++; goto tail; }
    for (;;) {
        char key[128];
        if (!jp_string(&j, key, sizeof(key))) { rc = JP_SYNTAX; goto out; }
        // 重复键按 D02 归 E_JSON；只比较键名，不把键值写入日志
        for (size_t i = 0; i < nkeys; i++) if (!strcmp(keys[i], key)) { rc = JP_SYNTAX; goto out; }
        if (nkeys == cap) {
            size_t nc = cap ? cap * 2 : 8;
            char **nk = realloc(keys, nc * sizeof(*nk));
            if (!nk) { rc = JP_NOMEM; goto out; }
            keys = nk; cap = nc;
        }
        keys[nkeys] = strdup(key);
        if (!keys[nkeys]) { rc = JP_NOMEM; goto out; }
        nkeys++;
        jp_ws(&j);
        if (j.p >= j.n || j.s[j.p] != ':') { rc = JP_SYNTAX; goto out; }
        j.p++; jp_ws(&j);
        // 已知字段编号：1=memfd_name、2=elf_path、3=script_path、4=log_level
        int known = !strcmp(key, "memfd_name") ? 1 : !strcmp(key, "elf_path") ? 2 :
                    !strcmp(key, "script_path") ? 3 : !strcmp(key, "log_level") ? 4 : 0;
        if (!known) {
            // 未知字段：只做语法跳过并计数，不把字段值写进日志
            jl->unknown_fields++;
            if (!jp_value(&j, 1)) { rc = JP_SYNTAX; goto out; }
        } else if (j.p < j.n && j.s[j.p] == '"') {
            // 已知字段必须是字符串；超长按类型/校验错误记录，后续仍继续校验 JSON 语法
            char buf[1024];
            if (!jp_string(&j, buf, sizeof(buf))) { rc = JP_SYNTAX; goto out; }
            size_t blen = strlen(buf);
            if ((known == 1 && blen > MAX_NAME_LEN) || (known == 4 && blen > 15) ||
                ((known == 2 || known == 3) && blen > MAX_PATH_LEN)) {
                type_err = 1;
            } else if (known == 1) { copy_trunc(jl->memfd_name, sizeof(jl->memfd_name), buf); jl->has_name = 1; }
            else if (known == 2) { copy_trunc(jl->elf_path, sizeof(jl->elf_path), buf); jl->has_elf = 1; }
            else if (known == 3) { copy_trunc(jl->script_path, sizeof(jl->script_path), buf); jl->has_script = 1; }
            else { copy_trunc(jl->log_level, sizeof(jl->log_level), buf); jl->has_level = 1; }
        } else {
            // 非字符串值：完整校验值语法以区分语法错误与类型错误，最后归 JP_TYPE
            if (!jp_value(&j, 1)) { rc = JP_SYNTAX; goto out; }
            type_err = 1;
        }
        jp_ws(&j);
        if (j.p >= j.n) { rc = JP_SYNTAX; goto out; }
        if (j.s[j.p] == ',') { j.p++; jp_ws(&j); continue; }
        if (j.s[j.p] == '}') { j.p++; break; }
        rc = JP_SYNTAX; goto out;
    }
tail:
    jp_ws(&j);
    // 顶层对象结束后只允许空白；任何尾随内容都是语法错误
    if (j.p != j.n) rc = JP_SYNTAX;
    if (rc == JP_OK && type_err) rc = JP_TYPE;
out:
    for (size_t i = 0; i < nkeys; i++) free(keys[i]);
    free(keys);
    return rc;
}
```
条件：见卡头前提；输入文本已通过 BOM、NUL 与 UTF-8 校验且 ≤1 MiB；`json_layer` 由调用方清零，解析期间键数组为堆分配。
检测/噪声：无独立行为，随主流程（配置加载）触发；纯内存解析，不产生文件、进程或系统调用事件。

### 5. 命令行解析与用法说明

本段实现 `set_str_arg`、`print_help`、`need_arg` 与 `parse_cli`：只把显式传入的命令行选项写入 `struct config`，字符串留空表示未设置、留给配置层补齐；`--config` 优先于 `CSKF_CONFIG`，两者都视为显式路径；未知选项、缺值、超长值与非枚举值统一报 `E_ARG`（退出 1）。

```c
// memfd_loader.c 第 5/12 段：命令行解析与用法说明
// set_str_arg：限长复制字符串参数，超长设置 E_ARG 并返回 -1，成功返回 0。
static int set_str_arg(char *dst, size_t cap, size_t limit, const char *src, const char *name) {
    // 先判长度再复制，避免截断后的值绕过后续长度校验
    if (strlen(src) > limit) {
        set_error(1, "E_ARG", "%s exceeds %zu characters", name, limit);
        return -1;
    }
    snprintf(dst, cap, "%s", src);
    return 0;
}
// print_help：输出用法、选项与环境变量说明到 stdout，不读取配置也不访问内核。
static void print_help(void) {
    printf("memfd_loader (R-C2X-262) - write a self-prepared ELF/script to memfd and exec it\n"
           "Usage: memfd_loader [--mode elf|script] [--method auto|fexecve|execveat|procfd]\n"
           "                    [--cloexec on|off|--no-cloexec] [--memfd-name <MEMFD_NAME>]\n"
           "                    [--elf-path <ELF_PATH>] [--script-path <SCRIPT_PATH>]\n"
           "                    [--log-level DEBUG|INFO|WARN|ERROR] [--config <CONFIG_FILE>]\n"
           "                    [--selftest] [--help]\n"
           "Env: CSKF_CONFIG CSKF_MEMFD_NAME CSKF_ELF_PATH CSKF_SCRIPT_PATH CSKF_LOG_LEVEL\n"
           "Lab only: isolated x86_64 VM, self-prepared payloads; placeholders are not real targets.\n");
}
// need_arg：取当前选项的下一个参数并前移游标；缺值返回 NULL，由调用方报 E_ARG。
static const char *need_arg(int argc, char **argv, int *i) {
    if (*i + 1 >= argc) return NULL;
    (*i)++;
    return argv[*i];
}
// parse_cli：解析命令行到 cfg，只设置显式传入项；未设置字段保持空串由配置层补齐。
// 返回 0 成功、-1 参数错误（E_ARG）；--help 置 cfg->help=1 后正常返回。
static int parse_cli(int argc, char **argv, struct config *cfg) {
    // 初始值：字符串留空表示未设置；mode/method/cloexec 为命令行专有默认
    memset(cfg, 0, sizeof(*cfg));
    copy_trunc(cfg->mode, sizeof(cfg->mode), "elf");
    copy_trunc(cfg->method, sizeof(cfg->method), "auto");
    cfg->cloexec = 1;
    // 配置路径优先级：--config > CSKF_CONFIG > 编译默认（显式指定缺失才报错）
    const char *env_cfg = getenv("CSKF_CONFIG");
    if (env_cfg && *env_cfg) {
        if (set_str_arg(cfg->config_path, sizeof(cfg->config_path), MAX_PATH_LEN, env_cfg, "CSKF_CONFIG") != 0) return -1;
        cfg->config_explicit = 1;
    } else {
        copy_trunc(cfg->config_path, sizeof(cfg->config_path), CSKF_CONFIG_DEFAULT);
    }
    for (int i = 1; i < argc; i++) {
        const char *a = argv[i];
        // 逐项匹配长选项；优先处理无需取值的标志与 --help
        if (!strcmp(a, "--help") || !strcmp(a, "-h")) { cfg->help = 1; return 0; }
        if (!strcmp(a, "--selftest")) { cfg->selftest = 1; continue; }
        if (!strcmp(a, "--no-cloexec")) { cfg->cloexec = 0; continue; }
        // 其余选项都要求一个非空值；未知选项直接报参数错误
        if (strcmp(a, "--config") && strcmp(a, "--memfd-name") && strcmp(a, "--elf-path") &&
            strcmp(a, "--script-path") && strcmp(a, "--log-level") && strcmp(a, "--mode") &&
            strcmp(a, "--method") && strcmp(a, "--cloexec")) {
            set_error(1, "E_ARG", "unknown argument: %.64s", a);
            return -1;
        }
        const char *v = need_arg(argc, argv, &i);
        if (!v || !*v) { set_error(1, "E_ARG", "option %s requires a non-empty value", a); return -1; }
        int rc = 0;
        // 按选项写入对应字段，各自限制到 D02 规定的最大长度
        if (!strcmp(a, "--config")) {
            rc = set_str_arg(cfg->config_path, sizeof(cfg->config_path), MAX_PATH_LEN, v, "--config");
            cfg->config_explicit = 1;
        } else if (!strcmp(a, "--memfd-name")) {
            rc = set_str_arg(cfg->memfd_name, sizeof(cfg->memfd_name), MAX_NAME_LEN, v, "--memfd-name");
        } else if (!strcmp(a, "--elf-path")) {
            rc = set_str_arg(cfg->elf_path, sizeof(cfg->elf_path), MAX_PATH_LEN, v, "--elf-path");
        } else if (!strcmp(a, "--script-path")) {
            rc = set_str_arg(cfg->script_path, sizeof(cfg->script_path), MAX_PATH_LEN, v, "--script-path");
        } else if (!strcmp(a, "--log-level")) {
            rc = set_str_arg(cfg->log_level, sizeof(cfg->log_level), 15, v, "--log-level");
        } else if (!strcmp(a, "--mode")) {
            rc = set_str_arg(cfg->mode, sizeof(cfg->mode), 7, v, "--mode");
        } else if (!strcmp(a, "--method")) {
            rc = set_str_arg(cfg->method, sizeof(cfg->method), 15, v, "--method");
        } else if (!strcmp(a, "--cloexec")) {
            // 只接受 on/off（及 1/0）；其余值按 E_ARG 拒绝
            if (!strcmp(v, "on") || !strcmp(v, "1")) cfg->cloexec = 1;
            else if (!strcmp(v, "off") || !strcmp(v, "0")) cfg->cloexec = 0;
            else { set_error(1, "E_ARG", "--cloexec expects on|off"); return -1; }
        }
        if (rc != 0) return -1;
    }
    return 0;
}
```
条件：见卡头前提；本段只解析 `argv` 与 `getenv("CSKF_CONFIG")`，不打开配置文件、不访问 `/proc` 或网络。
检测/噪声：无独立行为，随主流程（配置合并）触发；命令行参数会出现在进程 `cmdline` 与审计 `execve` 记录中，属正常启动噪声。

### 6. 配置读取、四层合并与字段校验

本段实现 `read_cfg_file`（带 1 MiB 上限、普通文件与权限检查）、`env_nonempty`、`validate_config` 与 `load_config`：读取 JSON 文件层并拒绝 BOM/NUL/非法 UTF-8/语法错误/重复键，再按「命令行 > 环境变量 > JSON 字段 > 编译期默认宏」合并五项配置，最后校验名称字符集、路径长度、模式、方法与日志级别并写 `config.loaded` 日志。

```c
// memfd_loader.c 第 6/12 段：配置读取、四层合并与字段校验
// read_cfg_file：按上限读取配置文件；成功返回 0 并写出 malloc 缓冲，失败设置错误返回 -1。
// 默认路径不存在时跳过文件层（返回 0 且 *out=NULL）；显式路径不存在、被拒或超限按 D02 分类。
static int read_cfg_file(const struct config *cfg, char **out, size_t *out_len) {
    int fd = open(cfg->config_path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) {
        int e = errno;
        if (e == ENOENT) {
            if (cfg->config_explicit) { set_error(1, "E_ARG", "config not found: %.120s", cfg->config_path); return -1; }
            // 默认路径不存在时跳过文件层，继续用环境变量/编译默认
            emit_log(LOG_DEBUG, "config.load", 0, "default config absent; skipping file layer", NULL, -1);
            *out = NULL; *out_len = 0; return 0;
        }
        if (e == EACCES || e == EPERM) set_error(4, "E_PERM", "config open denied: %s (%d)", errno_name(e), e);
        else set_error(1, "E_ARG", "config open failed: %s (%d)", errno_name(e), e);
        return -1;
    }
    struct stat st;
    // 用 fstat 判定普通文件与大小上限，避免特殊文件阻塞读取
    if (fstat(fd, &st) != 0) {
        int e = errno; close(fd); set_error(1, "E_ARG", "config fstat failed: %s (%d)", errno_name(e), e); return -1;
    }
    if (!S_ISREG(st.st_mode)) { close(fd); set_error(1, "E_ARG", "config is not a regular file"); return -1; }
    if (st.st_size <= 0 || (unsigned long long)st.st_size > MAX_CFG_BYTES) {
        close(fd); set_error(3, "E_JSON", "config size out of range (1..%d bytes)", MAX_CFG_BYTES); return -1;
    }
    size_t len = (size_t)st.st_size;
    char *buf = malloc(len + 1);
    if (!buf) { close(fd); set_error(2, "E_INTERNAL", "out of memory reading config"); return -1; }
    size_t off = 0;
    // 循环读取并处理 EINTR；提前 EOF 视为文件变化，按解析失败处理
    while (off < len) {
        ssize_t n = read(fd, buf + off, len - off);
        if (n < 0) {
            if (errno == EINTR) continue;
            int e = errno; free(buf); close(fd);
            set_error(2, "E_INTERNAL", "config read failed: %s (%d)", errno_name(e), e); return -1;
        }
        if (n == 0) break;
        off += (size_t)n;
    }
    close(fd);
    if (off != len) { free(buf); set_error(3, "E_JSON", "config short read"); return -1; }
    buf[len] = '\0';
    *out = buf; *out_len = len;
    return 0;
}
// env_nonempty：取非空环境变量；未设置或空串返回 NULL（空串不覆盖低优先级层）。
static const char *env_nonempty(const char *name) {
    const char *v = getenv(name);
    return (v && *v) ? v : NULL;
}
// validate_config：校验最终配置的枚举、长度与字符集；任何非法项设置 E_ARG 并返回 -1。
static int validate_config(const struct config *cfg) {
    if (strcmp(cfg->mode, "elf") && strcmp(cfg->mode, "script")) {
        set_error(1, "E_ARG", "mode must be elf or script"); return -1;
    }
    // method 只允许 auto 与三种显式方法；auto 仅在 ENOSYS 时逐级回退
    if (strcmp(cfg->method, "auto") && strcmp(cfg->method, "fexecve") &&
        strcmp(cfg->method, "execveat") && strcmp(cfg->method, "procfd")) {
        set_error(1, "E_ARG", "method must be auto/fexecve/execveat/procfd"); return -1;
    }
    // memfd 名只允许可打印安全字符，且长度不超过 200，避免不可见名字干扰日志
    size_t nlen = strlen(cfg->memfd_name);
    if (nlen == 0 || nlen > MAX_NAME_LEN) {
        set_error(1, "E_ARG", "memfd_name length must be 1..%d", MAX_NAME_LEN); return -1;
    }
    for (size_t i = 0; i < nlen; i++) {
        unsigned char c = (unsigned char)cfg->memfd_name[i];
        if (!(isalnum(c) || c == '.' || c == '_' || c == '-')) {
            set_error(1, "E_ARG", "memfd_name contains invalid character"); return -1;
        }
    }
    // 两条载荷路径都必须非空且 ≤260 字符；内容合法性留到实际读取时按模式检查
    if (strlen(cfg->elf_path) == 0 || strlen(cfg->elf_path) > MAX_PATH_LEN ||
        strlen(cfg->script_path) == 0 || strlen(cfg->script_path) > MAX_PATH_LEN) {
        set_error(1, "E_ARG", "payload paths must be 1..%d characters", MAX_PATH_LEN); return -1;
    }
    int lvl = 0;
    if (parse_log_level(cfg->log_level, &lvl) != 0) {
        set_error(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR"); return -1;
    }
    return 0;
}
// load_config：读取 JSON 文件层，再按 命令行 > 环境变量 > JSON > 编译宏 合并并校验；
// 成功返回 0 并写 config.loaded 日志；失败设置统一错误并返回 -1。
static int load_config(struct config *cfg) {
    char *text = NULL; size_t len = 0;
    if (read_cfg_file(cfg, &text, &len) != 0) return -1;
    struct json_layer jl;
    memset(&jl, 0, sizeof(jl));
    if (text) {
        // 拒绝 BOM、NUL 与非法 UTF-8；这些均按 JSON 非法归 E_JSON
        if (len >= 3 && (unsigned char)text[0] == 0xEF && (unsigned char)text[1] == 0xBB && (unsigned char)text[2] == 0xBF) {
            free(text); set_error(3, "E_JSON", "config has UTF-8 BOM"); return -1;
        }
        if (memchr(text, '\0', len) != NULL || !valid_utf8((const unsigned char *)text, len)) {
            free(text); set_error(3, "E_JSON", "config is not valid UTF-8 text"); return -1;
        }
        int prc = parse_config_json(text, len, &jl);
        free(text);
        if (prc == JP_SYNTAX) { set_error(3, "E_JSON", "config JSON syntax error"); return -1; }
        if (prc == JP_TYPE) { set_error(3, "E_VERIFY", "config field type mismatch"); return -1; }
        if (prc == JP_NOMEM) { set_error(2, "E_INTERNAL", "out of memory parsing config"); return -1; }
        if (jl.unknown_fields > 0) emit_log(LOG_WARN, "config.load", 0, "unknown config fields ignored", NULL, -1);
    }
    // 逐字段合并：已有值（命令行）不覆盖；否则按 环境变量 > JSON > 编译默认 取首个非空值
    if (cfg->memfd_name[0] == '\0') {
        const char *v = env_nonempty("CSKF_MEMFD_NAME");
        if (v) {
            if (strlen(v) > MAX_NAME_LEN) { set_error(1, "E_ARG", "CSKF_MEMFD_NAME exceeds %d characters", MAX_NAME_LEN); return -1; }
            snprintf(cfg->memfd_name, sizeof(cfg->memfd_name), "%s", v);
        } else if (jl.has_name) snprintf(cfg->memfd_name, sizeof(cfg->memfd_name), "%s", jl.memfd_name);
        else snprintf(cfg->memfd_name, sizeof(cfg->memfd_name), "%s", CSKF_MEMFD_NAME_DEFAULT);
    }
    if (cfg->elf_path[0] == '\0') {
        const char *v = env_nonempty("CSKF_ELF_PATH");
        if (v) {
            if (strlen(v) > MAX_PATH_LEN) { set_error(1, "E_ARG", "CSKF_ELF_PATH exceeds %d characters", MAX_PATH_LEN); return -1; }
            snprintf(cfg->elf_path, sizeof(cfg->elf_path), "%s", v);
        } else if (jl.has_elf) snprintf(cfg->elf_path, sizeof(cfg->elf_path), "%s", jl.elf_path);
        else snprintf(cfg->elf_path, sizeof(cfg->elf_path), "%s", CSKF_ELF_PATH_DEFAULT);
    }
    if (cfg->script_path[0] == '\0') {
        const char *v = env_nonempty("CSKF_SCRIPT_PATH");
        if (v) {
            if (strlen(v) > MAX_PATH_LEN) { set_error(1, "E_ARG", "CSKF_SCRIPT_PATH exceeds %d characters", MAX_PATH_LEN); return -1; }
            snprintf(cfg->script_path, sizeof(cfg->script_path), "%s", v);
        } else if (jl.has_script) snprintf(cfg->script_path, sizeof(cfg->script_path), "%s", jl.script_path);
        else snprintf(cfg->script_path, sizeof(cfg->script_path), "%s", CSKF_SCRIPT_PATH_DEFAULT);
    }
    if (cfg->log_level[0] == '\0') {
        const char *v = env_nonempty("CSKF_LOG_LEVEL");
        if (v) {
            if (strlen(v) > 15) { set_error(1, "E_ARG", "CSKF_LOG_LEVEL exceeds 15 characters"); return -1; }
            snprintf(cfg->log_level, sizeof(cfg->log_level), "%s", v);
        } else if (jl.has_level) snprintf(cfg->log_level, sizeof(cfg->log_level), "%s", jl.log_level);
        else snprintf(cfg->log_level, sizeof(cfg->log_level), "%s", CSKF_LOG_LEVEL_DEFAULT);
    }
    // 合并完成后再做统一校验，防止环境变量等层绕过长度/字符集检查
    if (validate_config(cfg) != 0) return -1;
    parse_log_level(cfg->log_level, &g_log_level);
    // config.loaded 只记录模式、方法与开关，不打印载荷内容与完整路径
    char msg[192];
    snprintf(msg, sizeof(msg), "config loaded: mode=%s method=%s cloexec=%d log_level=%s name=%s",
             cfg->mode, cfg->method, cfg->cloexec, cfg->log_level, cfg->memfd_name);
    emit_log(LOG_INFO, "config.loaded", 0, msg, NULL, -1);
    return 0;
}
```
条件：见卡头前提；JSON 文件读取依赖当前工作目录相对路径与进程对配置文件的可读权限；默认配置缺失可继续，显式路径缺失退出 1。
检测/噪声：读取 `cskf.json` 只产生自身文件访问，不改变目标系统状态；隐藏字段与环境变量中的值不写入日志，未知字段只记一次 `WARN` 计数。

### 7. `vm.memfd_noexec` 读取、接口探查与只读自检

本段实现 `read_memfd_noexec`、`probe_api`、`stat_present` 与 `run_selftest`：在创建 memfd 之前读取 `/proc/sys/vm/memfd_noexec` 原值并记录日志，文件缺失或值异常时只记 `WARN` 继续；`--selftest` 只合并配置、读该 sysctl、检查编译期接口与两条载荷路径是否存在，不创建 memfd、不写文件、不执行任何载荷。

```c
// memfd_loader.c 第 7/12 段：vm.memfd_noexec 读取、接口探查与 --selftest 只读自检
// read_memfd_noexec：读取 /proc/sys/vm/memfd_noexec 并记录日志；返回非负策略值，不可读返回 -1。
// 说明：策略档位随内核版本变化（6.3+ 引入），本函数只报告原值，不替代实际 syscall 返回码。
static int read_memfd_noexec(void) {
    int fd = open("/proc/sys/vm/memfd_noexec", O_RDONLY | O_CLOEXEC);
    if (fd < 0) {
        int e = errno;
        // 旧内核（<6.3）或未挂 procfs 时该文件不存在；继续执行，由 memfd_create 实际返回值判定
        emit_log(LOG_WARN, "sysctl.read", 0, "vm.memfd_noexec unavailable; assuming kernel default",
                 e == ENOENT ? NULL : "check procfs mount", -1);
        return -1;
    }
    char buf[32];
    ssize_t n = read(fd, buf, sizeof(buf) - 1);
    close(fd);
    if (n <= 0) {
        emit_log(LOG_WARN, "sysctl.read", 0, "vm.memfd_noexec read failed", "E_INTERNAL: read error", -1);
        return -1;
    }
    buf[n] = '\0';
    char *end = NULL;
    errno = 0;
    long v = strtol(buf, &end, 10);
    // 解析失败或越界按不可用处理，不阻断；日志只写原始小整数
    if (errno != 0 || end == buf || v < 0 || v > 3) {
        emit_log(LOG_WARN, "sysctl.read", 0, "vm.memfd_noexec has unexpected value", "E_VERIFY: non-integer sysctl", -1);
        return -1;
    }
    char msg[96];
    snprintf(msg, sizeof(msg), "vm.memfd_noexec=%ld", v);
    // 非 0 档位可能限制可执行 memfd，先以 WARN 提示，实际行为仍以 syscall 为准
    emit_log(v == 0 ? LOG_INFO : LOG_WARN, "sysctl.read", 0, msg, NULL, -1);
    return (int)v;
}
// probe_api：返回编译期可见接口位图：bit0 memfd_create，bit1 SYS_execveat，bit2 glibc fexecve；
// 仅用于 selftest 摘要，不调用任何系统调用。
static unsigned probe_api(void) {
    unsigned bits = 0;
#ifdef SYS_memfd_create
    bits |= 1u;  // syscall 号存在（x86_64 为 319）
#endif
#ifdef SYS_execveat
    bits |= 2u;  // execveat 系统调用号存在（x86_64 为 322）
#endif
    bits |= 4u;      // 本文件直接链接 glibc fexecve（glibc 2.31+ 基线）
    return bits;
}
// stat_present：只读 stat 指定路径，判断是否存在普通文件；返回 1/0，不打开内容。
static int stat_present(const char *path) {
    struct stat st;
    return (stat(path, &st) == 0 && S_ISREG(st.st_mode)) ? 1 : 0;
}
// run_selftest：只做配置/接口/sysctl/路径存在性检查，不创建 memfd、不写文件、不替换映像。
// 成功输出摘要到 stdout 并写 selftest.begin/selftest.ok 日志，返回 0；配置错误已在前面返回。
static int run_selftest(const struct config *cfg) {
    emit_log(LOG_INFO, "selftest.begin", 0, "read-only selftest start", NULL, -1);
    int sysctl_val = read_memfd_noexec();
    unsigned api = probe_api();
    int elf_present = stat_present(cfg->elf_path);
    int script_present = stat_present(cfg->script_path);
    char sysctl_text[16];
    // 不可读的 sysctl 在摘要中写 unavailable，不作为自检失败条件
    if (sysctl_val < 0) snprintf(sysctl_text, sizeof(sysctl_text), "unavailable");
    else snprintf(sysctl_text, sizeof(sysctl_text), "%d", sysctl_val);
    // 标准输出只放可迁移摘要，不打印载荷内容、绝对地址或运行环境细节
    printf("selftest ok: mode=%s name=%s method=%s cloexec=%d sysctl=%s memfd_syscall=%d execveat=%d fexecve=%d elf_present=%d script_present=%d\n",
           cfg->mode, cfg->memfd_name, cfg->method, cfg->cloexec, sysctl_text,
           (api & 1u) ? 1 : 0, (api & 2u) ? 1 : 0, (api & 4u) ? 1 : 0, elf_present, script_present);
    emit_log(LOG_INFO, "selftest.ok", 0, "read-only selftest passed", NULL, -1);
    return 0;
}
```
条件：见卡头前提；`/proc/sys/vm/memfd_noexec` 可读时返回其整数档位，不可读（旧内核、未挂 procfs、无权限）时返回 -1 并记 `WARN`，不中止自检。
检测/噪声：本段对内核只读：读取 `vm.memfd_noexec` 与 `stat` 两条载荷路径，不调用 `memfd_create`/`fexecve`/`execveat`，不创建或删除任何对象。

### 8. 自备载荷读取与格式校验

本段实现 `struct payload_info`、`validate_elf`、`validate_script` 与 `load_payload`：以 `O_RDONLY|O_CLOEXEC` 打开自备载荷，`fstat` 拒绝非普通文件、空文件与超过 64 MiB 的输入，循环读入堆缓冲后关闭源 fd；ELF 校验魔数、小端 ELF64、`EM_X86_64`、`ET_EXEC`/`ET_DYN` 与程序头表边界，脚本校验 `#!`、前 256 字节内换行与非空解释器。

```c
// memfd_loader.c 第 8/12 段：自备载荷读取、尺寸边界与 ELF/脚本格式校验
// payload_info：堆上载荷字节与长度；data 由调用方释放，不落盘、不打印内容。
struct payload_info {
    unsigned char *data;
    size_t size;
    int is_script;
};
// validate_elf：检查 x86_64 小端 ELF64 头、类型与程序头边界；合法返回 0，非法设置 E_VERIFY 返回 -1。
static int validate_elf(const unsigned char *buf, size_t len) {
    if (len < sizeof(Elf64_Ehdr)) { set_error(3, "E_VERIFY", "payload too small for ELF64 header"); return -1; }
    const Elf64_Ehdr *eh = (const Elf64_Ehdr *)buf;
    // 魔数、64 位、小端、x86_64 与可执行/共享目标类型逐项核对
    if (memcmp(eh->e_ident, ELFMAG, SELFMAG) != 0) { set_error(3, "E_VERIFY", "payload is not ELF (bad magic)"); return -1; }
    if (eh->e_ident[EI_CLASS] != ELFCLASS64) { set_error(3, "E_VERIFY", "ELF is not 64-bit"); return -1; }
    if (eh->e_ident[EI_DATA] != ELFDATA2LSB) { set_error(3, "E_VERIFY", "ELF is not little-endian"); return -1; }
    if (eh->e_machine != EM_X86_64) { set_error(3, "E_VERIFY", "ELF machine is not x86_64"); return -1; }
    if (eh->e_type != ET_EXEC && eh->e_type != ET_DYN) { set_error(3, "E_VERIFY", "ELF type is not EXEC or DYN"); return -1; }
    if (eh->e_ehsize != sizeof(Elf64_Ehdr) || eh->e_phentsize != sizeof(Elf64_Phdr) || eh->e_phnum == 0) {
        set_error(3, "E_VERIFY", "ELF program header table malformed"); return -1;
    }
    // 程序头表必须完全落在文件内，避免截断载荷到内核 exec 阶段才失败
    unsigned long long ph_end = (unsigned long long)eh->e_phoff + (unsigned long long)eh->e_phnum * eh->e_phentsize;
    if (eh->e_phoff > len || ph_end > len) { set_error(3, "E_VERIFY", "ELF program headers exceed payload size"); return -1; }
    return 0;
}
// validate_script：要求以 #! 开头且前 256 字节内含换行与非空解释器；合法返回 0，非法返回 -1。
static int validate_script(const unsigned char *buf, size_t len) {
    if (len < 3 || buf[0] != '#' || buf[1] != '!') { set_error(3, "E_VERIFY", "script must start with #! shebang"); return -1; }
    // Linux binfmt_script 只检查首 256 字节；无换行会以 ENOEXEC 失败，这里提前判为校验失败
    size_t scan = len < 256 ? len : 256;
    size_t nl = 0; int found = 0;
    for (size_t i = 2; i < scan; i++) if (buf[i] == '\n') { nl = i; found = 1; break; }
    if (!found) { set_error(3, "E_VERIFY", "script shebang missing newline within first 256 bytes"); return -1; }
    // 解释器路径必须非空；不解析可选参数、也不执行解释器
    size_t p = 2;
    while (p < nl && (buf[p] == ' ' || buf[p] == '\t')) p++;
    if (p >= nl) { set_error(3, "E_VERIFY", "script shebang has empty interpreter"); return -1; }
    return 0;
}
// load_payload：打开并读入自备 ELF/脚本到内存；成功返回 0，失败设置错误并返回 -1。
// 输入 path、is_script；失败分支：ENOENT→E_NOT_FOUND(1)，权限→E_PERM(4)，空/过大/格式错→E_VERIFY(3)。
static int load_payload(const char *path, int is_script, struct payload_info *out) {
    memset(out, 0, sizeof(*out));
    out->is_script = is_script;
    // O_CLOEXEC 防止载荷源文件 fd 泄漏到新映像；O_RDONLY 只读，不修改自备文件
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) {
        int e = errno;
        if (e == ENOENT) set_error(1, "E_NOT_FOUND", "payload not found: %s", errno_name(e));
        else if (e == EACCES || e == EPERM) set_error(4, "E_PERM", "payload open denied: %s (%d)", errno_name(e), e);
        else set_error(2, "E_INTERNAL", "payload open failed: %s (%d)", errno_name(e), e);
        return -1;
    }
    // fstat 读取大小并拒绝非普通文件、空文件与超过 64 MiB 的载荷
    struct stat st;
    if (fstat(fd, &st) != 0) {
        int e = errno; close(fd); set_error(2, "E_INTERNAL", "payload fstat failed: %s (%d)", errno_name(e), e); return -1;
    }
    if (!S_ISREG(st.st_mode)) { close(fd); set_error(3, "E_VERIFY", "payload is not a regular file"); return -1; }
    if (st.st_size <= 0 || (unsigned long long)st.st_size > MAX_PAYLOAD_BYTES) {
        close(fd); set_error(3, "E_VERIFY", "payload size out of range (1..%u bytes)", MAX_PAYLOAD_BYTES); return -1;
    }
    size_t size = (size_t)st.st_size;
    unsigned char *data = malloc(size);
    if (!data) { close(fd); set_error(2, "E_INTERNAL", "out of memory allocating payload"); return -1; }
    size_t off = 0;
    // 循环读满预期大小，EINTR 重试；提前 EOF 视为文件在读取期间被截断
    while (off < size) {
        ssize_t n = read(fd, data + off, size - off);
        if (n < 0) {
            if (errno == EINTR) continue;
            int e = errno; free(data); close(fd);
            set_error(2, "E_INTERNAL", "payload read failed: %s (%d)", errno_name(e), e); return -1;
        }
        if (n == 0) break;
        off += (size_t)n;
    }
    close(fd);
    if (off != size) { free(data); set_error(3, "E_VERIFY", "payload short read (%zu of %zu bytes)", off, size); return -1; }
    // 按模式校验格式：脚本查 shebang，ELF 查 ELF64 x86_64 头与程序头边界
    int vrc = is_script ? validate_script(data, size) : validate_elf(data, size);
    if (vrc != 0) { free(data); return -1; }
    out->data = data; out->size = size;
    char msg[128];
    snprintf(msg, sizeof(msg), "payload verified: kind=%s size=%zu", is_script ? "script" : "elf", size);
    emit_log(LOG_INFO, "payload.verified", 0, msg, NULL, (long long)size);
    return 0;
}
```
条件：见卡头前提；只读取自备 `<ELF_PATH>`/`<SCRIPT_PATH>`，源文件以只读方式打开并在读取后关闭，不写入、不修改时间戳以外的任何属性。
检测/噪声：位于父进程内读取本地文件，只产生普通 `openat`/`read`/`close` 文件事件；不落盘子进程文件，不创建 memfd、不触发 exec。

### 9. memfd 创建、`syscall` 回退与失败分类

本段实现 `create_memfd`：先用 glibc 的 `memfd_create(<MEMFD_NAME>, flags)`，仅在 `ENOSYS` 时改用 `syscall(SYS_memfd_create, ...)` 复核；按 errno 把 `EPERM`/`EACCES` 归为退出 4（`E_PERM`，提示检查 `vm.memfd_noexec` 或 seccomp）、`EINVAL` 归为退出 1（`E_ARG`）、`ENOSYS` 与其他系统错误归为退出 2（`E_INTERNAL`），成功则写 `memfd.created`/`memfd.fallback` 日志。

```c
// memfd_loader.c 第 9/12 段：memfd_create 调用、syscall 回退与失败分类
// classify_memfd_errno：把 memfd_create 失败的 errno 映射为 D02 退出码与短码；无返回值。
static void classify_memfd_errno(int e) {
    // 权限策略类（vm.memfd_noexec 或 seccomp）归 E_PERM(4)；参数类归 E_ARG(1)；其余归 E_INTERNAL(2)
    if (e == EPERM || e == EACCES)
        set_error(4, "E_PERM", "memfd_create denied: %s (%d); check vm.memfd_noexec or seccomp", errno_name(e), e);
    else if (e == EINVAL)
        set_error(1, "E_ARG", "memfd_create invalid argument: name or flags rejected (%s)", errno_name(e));
    else if (e == ENOSYS)
        set_error(2, "E_INTERNAL", "memfd_create unavailable: ENOSYS (old kernel or seccomp)");
    else
        set_error(2, "E_INTERNAL", "memfd_create failed: %s (%d)", errno_name(e), e);
}
// create_memfd：以 MFD_CLOEXEC（或脚本变体的 0）创建匿名 memfd 并写日志；
// 返回 fd，失败设置错误并返回 -1；used_fallback 回传是否走了 syscall 回退。
static int create_memfd(const struct config *cfg, unsigned flags, int *used_fallback) {
    *used_fallback = 0;
#ifdef SYS_memfd_create
    // 首选 glibc 包装；若返回 ENOSYS（旧库或 seccomp 模拟拦截），再用裸 syscall 复核一次
    errno = 0;
    int fd = memfd_create(cfg->memfd_name, flags);
    if (fd >= 0) {
        char msg[160];
        snprintf(msg, sizeof(msg), "memfd created via libc: name=%s flags=0x%x fd=%d", cfg->memfd_name, flags, fd);
        emit_log(LOG_INFO, "memfd.created", 0, msg, NULL, -1);
        return fd;
    }
    int first_err = errno;
    if (first_err != ENOSYS) {
        // 非 ENOSYS：不再重试，直接按 EACCES/EPERM/EINVAL 等分类
        classify_memfd_errno(first_err);
        return -1;
    }
    // 回退路径：SYS_memfd_create 与 libc 包装指向同一系统调用，若 seccomp 返回 ENOSYS 仍会失败
    errno = 0;
    long r = syscall(SYS_memfd_create, cfg->memfd_name, flags);
    if (r >= 0) {
        int fd2 = (int)r;
        *used_fallback = 1;
        char msg[160];
        snprintf(msg, sizeof(msg), "memfd created via syscall fallback: name=%s flags=0x%x fd=%d", cfg->memfd_name, flags, fd2);
        emit_log(LOG_INFO, "memfd.fallback", 0, msg, NULL, -1);
        return fd2;
    }
    int e = errno;
#else
    // 无 SYS_memfd_create 宏表示内核头文件过旧或非 Linux；按 ENOSYS 处理
    int e = ENOSYS;
#endif
    classify_memfd_errno(e);
    return -1;
}
```
条件：见卡头前提；须先读过 `vm.memfd_noexec`（`run` 在调用前执行 `read_memfd_noexec`），普通用户即可调用；`flags` 只取 `MFD_CLOEXEC` 或 0，不带 `MFD_EXEC`/`MFD_NOEXEC_SEAL`。
检测/噪声：触发 `memfd_create` 系统调用（`SYS_memfd_create=319`）；auditd `-S memfd_create` 与 eBPF `raw_syscalls:sys_enter/sys_exit` 可见进程 pid、名字用户指针与 flags；若走 `syscall` 回退仍产生同一系统调用记录，策略拒绝时内核可打印 `memfd_create() requires MFD_NOEXEC_SEAL` 限速错误日志。

### 10. 载荷写入、`lseek` 回卷与 `fstat`/`FD_CLOEXEC` 核对

本段实现 `write_payload_to_memfd`：先循环 `ftruncate(fd, size)`（处理 `EINTR`），再循环 `write(fd, buf, size)` 处理部分写并显式分类 `ETXTBSY`、`EACCES`/`EPERM` 等 errno，随后 `lseek(fd, 0, SEEK_SET)` 回卷到开头，`fstat` 核对普通文件大小与执行位，`fcntl(F_GETFD)` 核对 `FD_CLOEXEC` 与配置一致并写 `memfd.written` 日志。

```c
// memfd_loader.c 第 10/12 段：ftruncate、write、lseek 与 fstat/FD_CLOEXEC 核对
// write_payload_to_memfd：把已验证载荷写入 fd 并回卷偏移；成功返回 0，失败分类设置错误返回 -1。
// 说明：ftruncate 设定精确大小；write 处理部分写与 EINTR；lseek 归零交给 fexecve/execveat 读取。
static int write_payload_to_memfd(int fd, const struct payload_info *pl, int want_cloexec) {
    // ftruncate 设大小可能被信号中断，EINTR 重试；EACCES/EPERM 归权限，EINVAL 归参数
    while (ftruncate(fd, (off_t)pl->size) != 0) {
        int e = errno;
        if (e == EINTR) continue;
        if (e == EPERM || e == EACCES) set_error(4, "E_PERM", "ftruncate denied on memfd: %s (%d)", errno_name(e), e);
        else if (e == EINVAL) set_error(1, "E_ARG", "ftruncate invalid size: %s", errno_name(e));
        else set_error(2, "E_INTERNAL", "ftruncate failed on memfd: %s (%d)", errno_name(e), e);
        return -1;
    }
    size_t off = 0;
    // write 循环：memfd 当前偏移从 0 开始，部分写后继续；ETXTBSY 表示同 inode 正被并发执行
    while (off < pl->size) {
        ssize_t n = write(fd, pl->data + off, pl->size - off);
        if (n < 0) {
            int e = errno;
            if (e == EINTR) continue;
            if (e == ETXTBSY) set_error(2, "E_INTERNAL", "write returned ETXTBSY: memfd is busy with concurrent exec");
            else if (e == EPERM || e == EACCES) set_error(4, "E_PERM", "write denied on memfd: %s (%d)", errno_name(e), e);
            else if (e == EFBIG || e == ENOSPC || e == EIO || e == ENOMEM)
                set_error(2, "E_INTERNAL", "write failed on memfd: %s (%d)", errno_name(e), e);
            else set_error(2, "E_INTERNAL", "write failed on memfd: %s (%d)", errno_name(e), e);
            return -1;
        }
        // write 返回 0 不应发生；按 I/O 状态异常处理，避免死循环
        if (n == 0) { set_error(2, "E_INTERNAL", "write returned 0 at offset %zu", off); return -1; }
        off += (size_t)n;
    }
    // 写完后回卷到文件开头；保留本步以符合调用链约定并核对偏移确为 0
    off_t pos = lseek(fd, 0, SEEK_SET);
    if (pos != 0) { set_error(2, "E_INTERNAL", "lseek SEEK_SET failed: %s (%d)", errno_name(errno), errno); return -1; }
    // fstat 核对 inode 类型、大小、执行位，并读取 FD_CLOEXEC 标志供日志与脚本变体说明
    struct stat st;
    if (fstat(fd, &st) != 0) { set_error(2, "E_INTERNAL", "fstat on memfd failed: %s (%d)", errno_name(errno), errno); return -1; }
    if (!S_ISREG(st.st_mode) || (uint64_t)st.st_size != (uint64_t)pl->size) {
        set_error(3, "E_VERIFY", "memfd size mismatch after write");
        return -1;
    }
    int fdf = fcntl(fd, F_GETFD);
    if (fdf < 0) { set_error(2, "E_INTERNAL", "fcntl(F_GETFD) failed: %s (%d)", errno_name(errno), errno); return -1; }
    int cloexec = (fdf & FD_CLOEXEC) ? 1 : 0;
    // 执行位缺失通常来自 vm.memfd_noexec 自动补 MFD_NOEXEC_SEAL；提前给出明确 E_PERM 而不是等到 exec EACCES
    if ((st.st_mode & S_IXUSR) == 0) {
        set_error(4, "E_PERM", "memfd inode has no execute bit (mode=0%o); check vm.memfd_noexec",
                  (unsigned)(st.st_mode & 07777));
        return -1;
    }
    // 期望标志与实际不一致说明配置或内核状态异常，按校验失败处理
    if (cloexec != want_cloexec) {
        set_error(3, "E_VERIFY", "FD_CLOEXEC mismatch: expected=%d actual=%d", want_cloexec, cloexec);
        return -1;
    }
    char msg[160];
    snprintf(msg, sizeof(msg), "payload written: size=%zu lseek=0 mode=0%o cloexec=%d",
             pl->size, (unsigned)(st.st_mode & 07777), cloexec);
    emit_log(LOG_INFO, "memfd.written", 0, msg, NULL, (long long)pl->size);
    return 0;
}
```
条件：见卡头前提；仅操作本进程新建的 memfd，不写磁盘；`ftruncate` 与 `write` 需在 `exec` 之前完成，写入失败或 inode 无执行位时关闭 fd 退出。
检测/噪声：本段只产生对 memfd inode 的 `ftruncate`/`write`/`lseek`/`fstat`/`fcntl` 系统调用，不产生磁盘路径；若与并发 exec 冲突可出现 `ETXTBSY`；`vm.memfd_noexec` 自动加封存时 `fstat` 的 `st_mode` 无执行位，程序在 exec 前以 `E_PERM` 拒绝。

### 11. `fexecve`、`execveat(AT_EMPTY_PATH)` 与 `/proc/self/fd/<fd>` 执行

本段实现 `raw_execveat`、`exec_error_reason`、`classify_exec_errno`、`call_plan_step` 与 `do_exec`：按 `--method` 或 `auto` 顺序调用 `fexecve(fd, argv, envp)`、`syscall(SYS_execveat, fd, "", argv, envp, AT_EMPTY_PATH)` 或 `execve("/proc/self/fd/<fd>", argv, envp)`；仅当 errno 为 `ENOSYS` 时自动回退到下一方法，其余失败保存 errno、映射 D02 退出码、补脚本 CLOEXEC 提示并写 `exec.failed` 日志。

```c
// memfd_loader.c 第 11/12 段：fexecve、execveat(AT_EMPTY_PATH) 与 /proc/self/fd/<fd> 执行
// raw_execveat：用 syscall(SYS_execveat) 调用 execveat，避免部分旧 glibc 缺包装声明的问题；
// 参数与 execveat(2) 一致，成功不返回，失败返回 -1 并保留 errno；无可用调用号时置 ENOSYS。
static int raw_execveat(int fd, char *const argv[], char *const envp[]) {
#ifdef SYS_execveat
    return (int)syscall(SYS_execveat, fd, "", argv, envp, AT_EMPTY_PATH);
#else
    (void)fd; (void)argv; (void)envp;
    errno = ENOSYS;
    return -1;
#endif
}
// exec_error_reason：根据模式、cloexec 与 errno 生成不含短码前缀的可读原因；返回 buf。
static const char *exec_error_reason(int e, int is_script, int cloexec, char *buf, size_t cap) {
    // 脚本 + CLOEXEC 走 AT_EMPTY_PATH 时，内核以 PATH_INACCESSIBLE 返回 ENOENT；提示改 --no-cloexec
    if (e == ENOENT && is_script && cloexec)
        snprintf(buf, cap, "%s (%d); script with CLOEXEC fd: kernel marks /dev/fd/N inaccessible", errno_name(e), e);
    else if (e == EACCES || e == EPERM)
        snprintf(buf, cap, "%s (%d); check vm.memfd_noexec, executable bit, or seccomp", errno_name(e), e);
    else if (e == ETXTBSY)
        snprintf(buf, cap, "ETXTBSY (%d); memfd open for write or executing concurrently", e);
    else
        snprintf(buf, cap, "%s (%d): %s", errno_name(e), e, strerror(e));
    return buf;
}
// classify_exec_errno：把 exec 失败 errno 映射到 D02 退出码与短码；无返回值。
static void classify_exec_errno(int e) {
    // 权限类→4/E_PERM，ENOENT→1/E_NOT_FOUND，格式类→3/E_VERIFY，参数类→1/E_ARG，其余→2/E_INTERNAL
    if (e == EACCES || e == EPERM) set_error(4, "E_PERM", "exec denied: %s (%d)", errno_name(e), e);
    else if (e == ENOENT) set_error(1, "E_NOT_FOUND", "exec target unavailable: %s (%d)", errno_name(e), e);
    else if (e == ENOEXEC) set_error(3, "E_VERIFY", "exec format rejected: %s (%d)", errno_name(e), e);
    else if (e == E2BIG || e == EINVAL || e == ENAMETOOLONG || e == ELOOP)
        set_error(1, "E_ARG", "exec argument rejected: %s (%d)", errno_name(e), e);
    else set_error(2, "E_INTERNAL", "exec failed: %s (%d)", errno_name(e), e);
}
// call_plan_step：执行单个方法；成功不返回，失败返回 -1 并通过 out_errno 交回保存的 errno。
static int call_plan_step(const char *method, int fd, char *const argv[], char *const envp[], int *out_errno) {
    int r = -1;
    // 每个分支在调用前清 errno，失败时立即保存，避免后续日志覆盖 errno
    if (!strcmp(method, "fexecve")) {
        errno = 0;
        r = fexecve(fd, argv, envp);
    } else if (!strcmp(method, "execveat")) {
        errno = 0;
        r = raw_execveat(fd, argv, envp);
    } else {
        // /proc/self/fd/<fd> 路径执行需要 procfs；ELF 在 CLOEXEC 下仍可成功，脚本需非 CLOEXEC
        char path[64];
        snprintf(path, sizeof(path), "/proc/self/fd/%d", fd);
        errno = 0;
        r = execve(path, argv, envp);
    }
    // exec 成功不返回；此处统一保存失败 errno，成功时防御性写 0
    *out_errno = (r == 0) ? 0 : errno;
    return r;
}
// do_exec：按 --method 或 auto 顺序（fexecve→execveat→procfd）执行 memfd；
// 仅在 ENOSYS 时自动回退，其他失败立即记录 exec.failed 并返回 -1；成功替换进程映像不返回。
static int do_exec(int fd, const struct config *cfg) {
    extern char **environ;
    int is_script = !strcmp(cfg->mode, "script");
    // argv[0] 使用 <MEMFD_NAME>；脚本经 shebang 执行后解释器还会收到 /dev/fd/<fd> 等内核参数
    char *const argv_child[] = { (char *)cfg->memfd_name, NULL };
    const char *plan[3]; int nplan = 0;
    // 显式方法只用一项；auto 依次尝试三种，必要时逐级回退
    if (!strcmp(cfg->method, "auto")) {
        plan[0] = "fexecve"; plan[1] = "execveat"; plan[2] = "procfd"; nplan = 3;
    } else {
        plan[0] = cfg->method; nplan = 1;
    }
    for (int i = 0; i < nplan; i++) {
        char msg[160];
        snprintf(msg, sizeof(msg), "trying method=%s fd=%d mode=%s cloexec=%d", plan[i], fd, cfg->mode, cfg->cloexec);
        emit_log(LOG_INFO, "exec.attempt", 0, msg, NULL, -1);
        fflush(stderr);
        int saved = 0;
        (void)call_plan_step(plan[i], fd, argv_child, environ, &saved);
        // auto 且失败为 ENOSYS 时提示回退到下一方法；其他 errno 不掩盖真实原因
        if (i + 1 < nplan && saved == ENOSYS) {
            char fm[96];
            snprintf(fm, sizeof(fm), "method %s returned ENOSYS; falling back to %s", plan[i], plan[i + 1]);
            emit_log(LOG_WARN, "exec.fallback", 0, fm, NULL, -1);
            continue;
        }
        // 到达此处说明 exec 失败；先分类退出码，再生成原因与日志，由 main 统一返回
        char hbuf[256];
        classify_exec_errno(saved);
        const char *reason = exec_error_reason(saved, is_script, cfg->cloexec, hbuf, sizeof(hbuf));
        char detail[320];
        snprintf(detail, sizeof(detail), "%s: %s", g_err_short, reason);
        char emsg[160];
        snprintf(emsg, sizeof(emsg), "method=%s failed; loader still alive", plan[i]);
        emit_log(LOG_ERROR, "exec.failed", g_err_code, emsg, detail, -1);
        return -1;
    }
    // 理论上 auto 列表至少有一项且最后一项失败必返回；防御性兜底
    set_error(2, "E_INTERNAL", "no exec method attempted");
    return -1;
}
```
条件：见卡头前提；ELF 在 `MFD_CLOEXEC` 下三种方法均可执行；脚本须 `--no-cloexec` 才能经 `fexecve`/`execveat` 成功，否则 `fexecve`/`execveat` 返回 `ENOENT`（退出 1）；`--method procfd` 在 `CLOEXEC` 下可能由解释器自行报错，建议脚本统一 `--no-cloexec`。
检测/噪声：ELF 成功时新映像的 `/proc/<pid>/exe` 指向 `/memfd:<MEMFD_NAME> (deleted)`，`/proc/<pid>/maps` 出现带 `x` 权限的 `memfd:<MEMFD_NAME> (deleted)` 映射；`execveat` 在 auditd 中表现为 `pathname` 为空、`flags` 含 `AT_EMPTY_PATH`，`procfd` 方法表现为 `execve("/proc/self/fd/<fd>")`；脚本成功时进程映像变为解释器，非 CLOEXEC fd 在新映像的 `/proc/<pid>/fd/<fd>` 中可见，指向 `memfd:<MEMFD_NAME> (deleted)`。

### 12. 主流程编排、清理与 `main` 退出码收口

本段实现 `run` 与 `main`：`run` 按 `parse_cli` → `load_config` → 可选 `run_selftest` → `read_memfd_noexec` → `load_payload` → `create_memfd` → `write_payload_to_memfd` → `do_exec` 编排；写失败或 exec 失败时关闭 fd、释放缓冲并记 `cleanup.done`；`main` 统一把失败拼成 `err` 写 `fatal` 日志并按 D02 0–4 退出码返回。

```c
// memfd_loader.c 第 12/12 段：主流程编排、失败清理与 main 退出码收口
// run：执行配置解析→按需自检→读取 sysctl→读取并校验载荷→创建 memfd→写载荷→执行；
// 返回 0 表示自检/帮助成功或 exec 已替换进程，返回 -1 表示失败（错误状态由 set_error 记录）。
static int run(int argc, char **argv) {
    struct config cfg;
    if (parse_cli(argc, argv, &cfg) != 0) return -1;
    if (cfg.help) { print_help(); return 0; }
    if (load_config(&cfg) != 0) return -1;
    if (cfg.selftest) return run_selftest(&cfg);
    // 先读 vm.memfd_noexec 并记录原值；策略可能拒绝可执行 memfd 或不带 NOEXEC_SEAL 的调用
    (void)read_memfd_noexec();
    int is_script = !strcmp(cfg.mode, "script");
    const char *payload_path = is_script ? cfg.script_path : cfg.elf_path;
    struct payload_info pl;
    // 读取并校验自备载荷；任何失败在 load_payload 内设置错误，此时尚未创建 memfd
    if (load_payload(payload_path, is_script, &pl) != 0) return -1;
    // 默认 MFD_CLOEXEC；脚本变体需显式 --no-cloexec 才能让解释器重开 /dev/fd/<fd>
    unsigned flags = cfg.cloexec ? (unsigned)MFD_CLOEXEC : 0u;
    if (!cfg.cloexec) emit_log(LOG_WARN, "memfd.flags", 0, "MFD_CLOEXEC disabled: fd will survive exec", NULL, -1);
    int used_fallback = 0;
    int fd = create_memfd(&cfg, flags, &used_fallback);
    if (fd < 0) { free(pl.data); return -1; }
    // 写入并回卷偏移；失败时关闭 fd 并释放缓冲，不把半写 memfd 交给 exec
    if (write_payload_to_memfd(fd, &pl, cfg.cloexec) != 0) {
        close(fd); free(pl.data);
        emit_log(LOG_INFO, "cleanup.done", 0, "memfd closed after write failure; payload buffer freed", NULL, -1);
        return -1;
    }
    // 载荷字节已写入 memfd，释放原缓冲；exec 前清理工作完成
    free(pl.data); pl.data = NULL;
    fflush(stderr);
    // 执行：成功后新映像接管进程，fd（CLOEXEC 时）由内核关闭、无路径载荷留在 shmem inode 中
    if (do_exec(fd, &cfg) != 0) {
        close(fd);
        emit_log(LOG_INFO, "cleanup.done", 0, "memfd closed after exec failure; loader exiting", NULL, -1);
        return -1;
    }
    return 0;
}
// main：程序入口，统一把 run 的失败转成 fatal 日志并按 D02 0-4 退出码返回；成功返回 0。
int main(int argc, char **argv) {
    if (run(argc, argv) == 0) return 0;
    // 组合「短码: 原因」写入 err 字段，便于调用方按 D02 短码归类；不打印令牌、载荷与绝对地址
    char err[600];
    snprintf(err, sizeof(err), "%s: %s", g_err_short, g_err_detail);
    emit_log(LOG_ERROR, "fatal", g_err_code, "aborted", err, -1);
    return g_err_code;
}
```
条件：见卡头前提；正常路径在同一次 `main` 流程内从创建 memfd 直接进入 `exec`，不插入中间 exec；`--help`/`--selftest` 不创建 memfd、不写文件、不执行载荷。
检测/噪声：成功路径在 `exec` 前最后一条 loader 日志为 `exec.attempt`，其后进程映像被替换，loader 不产生退出清理记录；失败路径（写失败或 exec 返回）关闭 memfd 并记 `cleanup.done`，随后 `main` 记 `fatal` 并以对应退出码结束。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法到 `stdout`，不解析配置、不读取 `/proc`、不创建 memfd | 0 | `E_OK` |
| `--selftest` | 合并配置、读取 `/proc/sys/vm/memfd_noexec`、探查编译期接口、`stat` 两条载荷路径，`stdout` 输出 `selftest ok: ...`；不创建 memfd、不执行、不要求载荷存在 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `--mode elf` 默认（`--method auto`、`MFD_CLOEXEC`） | 读 `<ELF_PATH>` → 校验 ELF64 x86_64 → `memfd_create` → `ftruncate`/`write`/`lseek` → `fexecve`；`fexecve` 返回 `ENOSYS` 才依次回退 `execveat(AT_EMPTY_PATH)`、`/proc/self/fd/<fd>`；成功装载新 ELF，同 PID 替换进程映像 | 0（由新映像决定后续退出码） | 成功前最后 loader 日志为 `exec.attempt`；`memfd.created`/`memfd.written`/`payload.verified` |
| `--mode script --no-cloexec --method fexecve` 或 `execveat` | memfd 不带 `MFD_CLOEXEC`，写入脚本并通过 `AT_EMPTY_PATH` 执行；内核按 shebang 启动解释器，fd 保留到新映像，`/proc/<pid>/fd/<fd>` 指向 `memfd:<MEMFD_NAME> (deleted)`，解释器可读取脚本 | 由解释器/脚本决定 | `memfd.flags`（`MFD_CLOEXEC disabled`）、`exec.attempt`；新映像继续存活 |
| `--mode script` 默认 `MFD_CLOEXEC` + `fexecve`/`execveat` | 内核 `alloc_bprm` 置 `BINPRM_FLAGS_PATH_INACCESSIBLE`，脚本处理返回 `ENOENT`；loader 捕获错误、关闭 fd、记 `exec.failed` 与 `fatal` | 1 | `E_NOT_FOUND`（`err` 提示脚本需 `--no-cloexec`） |
| `--mode script` 默认 `MFD_CLOEXEC` + `--method procfd` | `execve("/proc/self/fd/<fd>")` 可能成功启动解释器，随后解释器因 fd 已关闭无法打开 `/proc/self/fd/<fd>` 而报错退出；loader 已不在，不能观察到 loader 退出码 | 由解释器决定 | 无 loader `exec.failed`；应改用 `--no-cloexec` 做脚本实验 |
| `vm.memfd_noexec` 强制档或 seccomp 拦截 | `memfd_create` 返回 `EACCES`/`EPERM`（seccomp 也可能返回 `ENOSYS`），或策略自动补 `MFD_NOEXEC_SEAL` 使 `fstat` 无执行位；程序分别以 `E_PERM` 或 `E_INTERNAL` 拒绝 | 4（或无执行位时 4）或 2 | `E_PERM`（`check vm.memfd_noexec or seccomp`）/ `E_INTERNAL`（`ENOSYS`） |
| 内核过旧或 seccomp 返回 `ENOSYS` | `memfd_create` 返回 `ENOSYS` 后 `syscall` 回退仍 `ENOSYS`；`--method` 显式指定时 `exec` 的 `ENOSYS` 也按失败处理；auto 在 exec 阶段仅对 `ENOSYS` 回退 | 2 | `E_INTERNAL`（`memfd_create unavailable: ENOSYS` 或 `exec failed: ENOSYS`） |
| `ETXTBSY`（同 inode 并发执行/写入） | `write` 或 `exec` 返回 `ETXTBSY`，程序关闭 fd、释放载荷缓冲并以内部状态冲突退出；等待并发执行结束后重试 | 2 | `E_INTERNAL`（`err` 注明 busy） |
| `EINVAL` | 名称/标志非法时 `memfd_create` 返回 `EINVAL`，或 `exec` 路径参数非法；本程序通常已在配置或校验阶段提前拒绝 | 1 | `E_ARG` |
| 载荷缺失或权限不足 | `<ELF_PATH>`/`<SCRIPT_PATH>` 不存在返回 `ENOENT`；无读权限返回 `EACCES`/`EPERM`，在创建 memfd 前退出 | 1 或 4 | `E_NOT_FOUND` / `E_PERM` |
| 载荷格式/大小非法 | 空文件、超过 64 MiB、ELF 非 x86_64 小端 ELF64 或程序头越界、脚本无 `#!`/前 256 字节无换行/解释器为空，在创建 memfd 前拒绝 | 3 | `E_VERIFY` |
| 配置文件错误 | 显式 `--config`/`CSKF_CONFIG` 不存在退出 1；JSON 语法错误、BOM、非 UTF-8、重复键、空文件、超 1 MiB 退出 3 `E_JSON`；字段类型不符或超长退出 3 `E_VERIFY`；访问被拒退出 4 `E_PERM` | 1、3 或 4 | `E_ARG` / `E_JSON` / `E_VERIFY` / `E_PERM` |
| 命令行参数错误 | 未知参数、缺值、`--mode`/`--method`/`--log-level`/`--cloexec` 非枚举、memfd 名含非法字符或过长、路径超长 | 1 | `E_ARG` |
| 被 seccomp 以 `SECCOMP_RET_KILL_PROCESS`/`SIGSYS` 终止 | 进程由内核信号终止，无法写 `fatal` 日志；shell 观察为信号退出（常见 `SIGSYS`，`$?=159`） | 信号终止（非 0–4） | 无 JSONL `fatal`；由外层监控记录信号与 seccomp 审计 |

## 对应检测观测

以下观测点按库内 [检测映射：Linux 进程注入与内存执行](../../../../知识库/Linux/Linux与内核攻防/Linux进程注入与内存执行/检测映射.md) 第 2–5 节、[机制与源码拆解](../../../../知识库/Linux/Linux与内核攻防/Linux进程注入与内存执行/机制与源码拆解.md) 第 5 节与 [Linux 审计日志 README](../../../../知识库/Linux/审计日志/README.md) 整理；本卡只做静态与文档核对，未在实机采集事件，规则名与阈值**写卡时回填**。

- **匿名可执行映射与 `/proc` 痕迹（ELF 变体）**：ELF 经 memfd 执行后，`/proc/<pid>/exe` 指向 `/memfd:<MEMFD_NAME> (deleted)`；`/proc/<pid>/maps` 出现路径名为 `/memfd:<MEMFD_NAME> (deleted)` 的映射，其中代码段带 `x` 权限（如 `r-xp`），数据段为 `r--p`/`rw-p`。这类映射没有磁盘路径可做文件哈希或签名校验；动态 ELF 的 `ld.so`/libc 映射仍来自磁盘，不能把「maps 中有正常库」当作未使用 memfd 的依据。短生命周期进程可能在采样前退出，连续轮询或 eBPF 事件更可靠。
- **脚本变体的观测差异**：脚本经 shebang 执行后，新进程的 `/proc/<pid>/exe` 指向解释器（如 `/usr/bin/dash`、`/bin/bash`），`maps` 主要是解释器与 libc 的磁盘映射，**不会**出现 memfd 的可执行代码映射；可观测线索是 `execveat(fd, "", ..., AT_EMPTY_PATH)` 审计、解释器参数中出现 `/dev/fd/<N>` 或 `/proc/self/fd/<N>`，以及 `--no-cloexec` 时 `/proc/<pid>/fd/<N>` 链接到 `/memfd:<MEMFD_NAME> (deleted)`。带 `MFD_CLOEXEC` 时 fd 在 exec 时关闭，只能靠审计/`sched_process_exec` 与短时间窗口关联。
- **auditd 系统调用审计**：在测试机启用 `memfd_create`、`execveat`、`execve` 规则（示例见 [检测映射](../../../../知识库/Linux/Linux与内核攻防/Linux进程注入与内存执行/检测映射.md) 第 3.2 节：`-a always,exit -F arch=b64 -S memfd_create -F key=memfd_create`、`-a always,exit -F arch=b64 -S execveat -F key=execveat`、`-a always,exit -F arch=b64 -S execve -F key=execve`）。`memfd_create` 记录的 `a0` 是用户态名字指针、`a1` 是 flags，审计原始指针不等于字符串，需 eBPF 读取用户内存或读取 `/proc/<pid>/fd`；`fexecve`/`execveat(AT_EMPTY_PATH)` 常见呈现为 `execveat` 的 `pathname` 为空、`flags` 含 `AT_EMPTY_PATH`；`/proc/self/fd/<fd>` 方法表现为 `execve` 路径含 `/proc/self/fd/`。这三类规则会把 shell、容器运行时、Java/字体服务等正常调用一并记录，需按同 pid、时间窗口与 fd/文件指针关联，且不能假定 `memfd_create` 返回值一定出现在同一审计记录中。
- **eBPF 关联链**：`raw_syscalls:sys_enter` 记录 `memfd_create` 名字、flags、调用者 pid/tgid/comm，`sys_exit` 或 `raw_syscalls:sys_exit` 取返回 fd（寄存器 `rax`）；同一 pid 短窗口内出现 `execveat(dfd=fd, pathname="", flags&AT_EMPTY_PATH)` 且随后 `sched_process_exec` 的 `exe`/filename 指向 `/memfd:<MEMFD_NAME> (deleted)`（ELF）或解释器（脚本）可提高置信度；fd 号可能复用，需带创建时间或 `struct file *` 指针校验。BPF LSM 的 `bprm_check_security`、`mmap_file`、`file_mprotect` 可作为补充，但 `mmap`/`mprotect` 事件量极大，应按目标进程与 W→X 转换过滤。
- **无子进程文件落地与进程血缘**：本卡 loader 不 `fork`/`clone`，成功时同 PID 经 `exec` 变成新映像；父进程未创建子进程 PE/ELF 文件，文件监控目录（工作目录、`/tmp`、`/dev/shm` 普通文件）看不到对应载荷落地。`sched_process_exec`、`proc_exec_connector` 或 auditd `EXECVE` 能看到执行事件；`ps` 中 `/exe` 与实际命令行（脚本参数含 `/dev/fd/N`）不匹配、或命令行与 `/proc/<pid>/cwd`/父进程关系异常，是调查线索而非单独阻断依据。
- **共享内存与资源线索**：memfd 页面计入 shmem/内存而非磁盘文件；可在授权测试机对比 `/proc/<pid>/smaps` 的 `Shmem`/匿名映射变化或 cgroup `memory.stat` 的 `shmem` 增长，但 JIT、共享内存数据库与字体缓存有同类特征，误报较高，只作辅助线索。
- **策略拒绝的内核日志**：`vm.memfd_noexec` 强制档拒绝未带 `MFD_NOEXEC_SEAL` 的调用时，内核 `check_sysctl_memfd_noexec()` 以 `pr_err_ratelimited` 输出 `"<comm>[<pid>]: memfd_create() requires MFD_NOEXEC_SEAL with vm.memfd_noexec=<n>"`（归档 [mm/memfd.c:320-325](../../../../知识库/Linux/Linux与内核攻防/Linux进程注入与内存执行/上游原文/linux/mm/memfd.c)），可在 `dmesg`/journald 中看到限速记录；是否可读取决于 `kernel.dmesg_restrict`、`CAP_SYSLOG` 与 journal 权限。
- **检测规则方向与误报**：库内检测映射建议的高置信方向是「同 pid 短时间出现 `memfd_create` 与 `execveat(AT_EMPTY_PATH)` / `/proc/<pid>/exe` 指向 `memfd:`」；需把容器运行时、Java/字体服务、自解包安装器、`ld.so` 缓存、部分自更新程序纳入白名单或基线，否则误报高。工具类规则与阈值（auditd 字段解析、eBPF 程序、Falco/Sigma 规则名）**写卡时回填**并链接库内检测映射。
- **ATT&CK 回填（写卡时核对）**：本卡核对并标注 `T1620`（Reflective Code Loading，<https://attack.mitre.org/techniques/T1620/>）、`T1059.004`（Command and Scripting Interpreter: Unix Shell，<https://attack.mitre.org/techniques/T1059/004/>）与 `T1105`（Ingress Tool Transfer，<https://attack.mitre.org/techniques/T1105/>）。边界说明：`memfd_create`+`fexecve` 仍走内核 `exec`（替换 `mm`、提交凭证、触发执行事件），与纯用户态反射映射/`ulexecve` 默认路径不同，`T1620` 映射按「匿名内存映像装载执行」归类，需结合场景核对；脚本变体由 shebang 拉起 Unix shell，对应 `T1059.004`；本卡不涉及网络下载，`T1105` 仅在将自备/外部载荷字节引入 memfd 的完整链路中按实际来源核对。库内相关说明见 [T1620 与 T1106 反射加载和本机 API 执行注释](../../../../知识库/检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md) 与 [检测映射](../../../../知识库/Linux/Linux与内核攻防/Linux进程注入与内存执行/检测映射.md) 第 5 节。

## 清理与回滚

- 程序内正常清理：创建或写入失败时关闭 memfd、释放载荷堆缓冲并写 `cleanup.done`；exec 失败时同样关闭 fd 后由 `main` 写 `fatal` 并返回 0–4 退出码。exec 成功时进程映像被替换，带 `MFD_CLOEXEC` 的 fd 由内核在执行成功时关闭；带 `--no-cloexec` 时 fd 随新映像存活，需由该自备脚本/解释器退出或关闭 fd 后，memfd inode 与 shmem 页才会在所有 fd/映射释放后回收（必要时结束自建的测试进程）。
- 无系统持久化：本卡不写磁盘文件、不改 `/etc`、systemd、cron、`ld.so.preload`、内核模块或 sysctl，不创建服务与注册表项；测试后只需清理构建产物与自备载荷，不需要恢复系统配置。若实验中临时修改过 `vm.memfd_noexec`（root），先记录原值（`cat /proc/sys/vm/memfd_noexec`），结束后用 `sysctl -w vm.memfd_noexec=<原值>` 还原并复读核对；只读 `/proc/sys` 或只用于隔离实验时优先用虚拟机快照回滚。
- 删除测试产物：删除 `memfd_loader`、`.o`、重定向的 JSONL 日志、临时 `cskf.json`、自备 `./payload/demo.elf` 与 `./payload/demo.sh`，以及采集到的 auditd/eBPF 输出副本；核对仓库只保留本卡 Markdown，不提交二进制、载荷、日志与配置。
- 复验方法：先运行 `./memfd_loader --selftest` 确认退出 0 且摘要字段符合预期；ELF 成功后检查 `/proc/<pid>/exe`、`/proc/<pid>/maps` 是否出现 `/memfd:<MEMFD_NAME> (deleted)`，脚本 `--no-cloexec` 成功后检查 `/proc/<pid>/fd/<fd>` 链接与解释器参数；结束自建进程后核对对应 `/proc/<pid>` 消失、`/proc/*/fd` 中无 `memfd:` 残留（受权限限制时只看自建用户进程）。
- 清除环境变量：测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_MEMFD_NAME`、`CSKF_ELF_PATH`、`CSKF_SCRIPT_PATH`、`CSKF_LOG_LEVEL` 用 `unset CSKF_CONFIG CSKF_MEMFD_NAME CSKF_ELF_PATH CSKF_SCRIPT_PATH CSKF_LOG_LEVEL`（PowerShell 用 `Remove-Item Env:CSKF_*`）清除，并用 `env | grep '^CSKF_'` 或 `Get-ChildItem Env:CSKF_*` 复验为空；若实验添加了 audit 规则，仅删除本实验新增的规则（`auditctl -d ...` 或还原规则备份）并核对 `auditctl -l`，不批量清空既有审计规则。

## 来源与许可

### 库内文件

- [数据契约](../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md) 第十六节 `R-C2X-262` 行（本次按限制只写卡文件，未改 README 与交接表）。
- [机制与源码拆解：Linux 进程注入与内存执行](../../../../知识库/Linux/Linux与内核攻防/Linux进程注入与内存执行/机制与源码拆解.md)、[检测映射：Linux 进程注入与内存执行](../../../../知识库/Linux/Linux与内核攻防/Linux进程注入与内存执行/检测映射.md)、[上游原文/README.md](../../../../知识库/Linux/Linux与内核攻防/Linux进程注入与内存执行/上游原文/README.md) 与 [SHA256SUMS.txt](../../../../知识库/Linux/Linux与内核攻防/Linux进程注入与内存执行/上游原文/SHA256SUMS.txt)：`memfd_create`、`MFD_CLOEXEC`/`MFD_NOEXEC_SEAL`/`MFD_EXEC`、`vm.memfd_noexec`、`execveat`/`AT_EMPTY_PATH` 与 shebang 路径处理、检测观测面与归档校验（均为静态阅读，未实机验证）。
- [来源说明：Linux 进程注入与内存执行](../../../../知识库/参考资料/来源说明/红队与对抗/Linux进程注入与内存执行.md)：Linux 内核与 man-pages 的固定提交、文件范围、许可与未实测声明。
- [Linux 审计日志 README](../../../../知识库/Linux/审计日志/README.md) 与 [Linux审计规则与说明-Neo23x0 原文 audit.rules](../../../../知识库/Linux/审计日志/Linux审计规则与说明-Neo23x0/原文/audit.rules)：审计规则写法与字段限制参考。
- [T1620 与 T1106 反射加载和本机 API 执行注释](../../../../知识库/检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)：ATT&CK T1620 在库内的上下文与边界。

### 官方文档与上游出处

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| Linux kernel：`mm/memfd.c`、`fs/exec.c`、`include/uapi/linux/memfd.h`（v6.12） | Linux kernel project（Linus Torvalds 维护） | <https://github.com/torvalds/linux> | 库内归档 commit `adc218676eef25575469234709c2d87185ca223a`（v6.12）；取得 2026-12-20 | 文件头 `GPL-2.0-only` / `GPL-2.0 WITH Linux-syscall-note`；库内随附 `COPYING`、`LICENSES/preferred/GPL-2.0`、`LICENSES/exceptions/Linux-syscall-note` |
| Linux man-pages：`memfd_create.2` | Linux man-pages project 维护者 | <https://github.com/mkerrisk/man-pages> | 库内归档 commit `dafe817dae080f1b69f427ede6f396190a365fcf`；取得 2026-12-20 | `GPL-2.0-or-later`（文件头声明） |
| Linux 手册页：`memfd_create(2)`、`execveat(2)`、`fexecve(3)`、`execve(2)`（官方在线版） | Linux man-pages project | <https://man7.org/linux/man-pages/man2/memfd_create.2.html> ；<https://man7.org/linux/man-pages/man2/execveat.2.html> ；<https://man7.org/linux/man-pages/man3/fexecve.3.html> | 以官方页面当前版本为准（本卡仅取系统调用与行为说明，未复制页面正文） | 各页面声明其许可；仅作事实核对与出处标注 |
| MITRE ATT&CK：T1620 Reflective Code Loading；T1059.004 Unix Shell；T1105 Ingress Tool Transfer | The MITRE Corporation | <https://attack.mitre.org/techniques/T1620/> ；<https://attack.mitre.org/techniques/T1059/004/> ；<https://attack.mitre.org/techniques/T1105/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号、名称与描述仅作出处标注） |
| GCC / GNU C Library（`memfd_create`、`fexecve`、`execveat` 基线） | Free Software Foundation / GCC 与 glibc 项目 | <https://gcc.gnu.org/> ；<https://www.gnu.org/software/libc/> | 卡头基线按交接需求行：gcc 11+、glibc 2.31+；不同 glibc 的 `fexecve` 内部分派（`execveat` 或 `/proc/self/fd` 回退）可能与描述有差异，运行时以 `strace -e trace=execveat,execve,openat` 核对 | 工具与库按其各自许可分发；本卡未复制其源码 |

### 许可

本文与所附 C11 源码（`memfd_loader.c`）为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Linux 内核源码、man-pages 页面、GCC/glibc 名称、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；内核源码与手册页未并入本卡源码、不构成再授权。文中不包含真实 C2 地址、令牌、凭据、密钥、真实恶意代码或可执行样本；示例时间戳、名称与路径均为隔离靶场示意值。

取得日期：2026-12-23。
