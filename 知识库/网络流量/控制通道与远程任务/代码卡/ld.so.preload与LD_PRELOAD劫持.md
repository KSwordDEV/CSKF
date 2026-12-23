# Linux ld.so.preload 与 LD_PRELOAD 用户态劫持（R-C2X-263）
语言/运行时：C（GNU11，gcc 11+；glibc 动态链接器 ld-linux-x86-64.so.2 用户态预加载与符号覆盖） ｜ 平台与架构：Linux x86_64（ELF64；musl 与静态链接差异单独说明） ｜ 依赖与版本：gcc 11+（`-std=gnu11 -shared -fPIC -ldl`）、binutils 2.34+、glibc 开发头文件（`dlfcn.h`、`elf.h`、`sys/auxv.h`）、coreutils `cp -a`、glibc `ldconfig`；可选 `jq 1.7+` 校验 JSON/JSONL ｜ 前提与权限：仅在自备隔离 Linux 虚拟机与自备测试程序上操作，先做虚拟机快照并备份；方式一 `LD_PRELOAD` 普通用户可执行；方式二 `/etc/ld.so.preload` 需 root，且程序要求显式 `--execute`；不针对第三方生产主机 ｜ 动作：`__attribute__((constructor))` 预解析 `dlsym(RTLD_NEXT, "<SYMBOL>")` 并覆盖 `open`/`read`/`write` 写 `<LOG_PATH>` JSONL → 方式一 `LD_PRELOAD=<LIB_PATH> <TEST_PROGRAM>` 并观测 `/proc/<pid>/maps` → 方式二备份 `/etc/ld.so.preload` 到 `<PRELOAD_BACKUP>`（原本不存在则记录 `<ABSENT_FLAG>`）并追加条目 → 清理删除条目或还原备份并执行 `ldconfig` ｜ 占位符：`<LIB_PATH>`、`<TEST_PROGRAM>`、`<SYMBOL>`、`<PRELOAD_BACKUP>`、`<LOG_PATH>`、`<ABSENT_FLAG>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-263，给出单文件 C 源码 `ldso_preload_lab.c` 与配套实验流程，面向防守方与学习者解释 Linux 动态链接器的两条预加载通道：用户级环境变量 `LD_PRELOAD` 与系统级文件 `/etc/ld.so.preload`。同一份源码通过宏 `CSKF_HOOK_LIB` 编译两次：加 `-DCSKF_HOOK_LIB -shared -fPIC` 生成自备共享库 `<LIB_PATH>`（`libhook.so`），不加该宏生成测试/控制程序 `<TEST_PROGRAM>`（默认 `./ldso_preload_lab`）。共享库在 `__attribute__((constructor))` 初始化函数里用 `dlsym(RTLD_NEXT, ...)` 取出 `open`、`read`、`write` 的下一个实现并缓存，导出同名函数做参数与返回值转发，把事件按 D02 字段写成 JSON Lines 追加到 `<LOG_PATH>`；不隐藏文件、不篡改返回结果、不注入第三方进程、不连网。

控制程序提供五种运行方式：`test`（自备测试程序，显式调用 libc `open`/`read`/`write` 并用 `/proc/self/maps`、`getauxval(AT_SECURE)` 与 `dlsym`+`dladdr` 观测绑定归属）、`run-env`（方式一子进程运行器：给子进程设置 `LD_PRELOAD=<LIB_PATH>`，在子进程存活窗口读取 `/proc/<pid>/maps`，捕获子进程 stderr 中的 `cannot be preloaded` 告警）、`preload-append`（方式二追加：预检 ELF64 x86-64 `ET_DYN`、做 `cp -a` 备份或写 `<ABSENT_FLAG>` 标记后追加一行，不覆盖原文件）、`preload-clean`（方式二回滚：按 `<ABSENT_FLAG>` 删除新建文件，或从 `<PRELOAD_BACKUP>` 还原后执行 `ldconfig` 并复验）、`--selftest`（纯内存离线自检，不写系统文件）。

安全边界：只在已做快照的自备隔离虚拟机内、针对自备 `libhook.so` 与自备动态链接测试程序使用。`<LIB_PATH>` 等真实值通过命令行、`CSKF_*` 环境变量或 JSON 配置注入，不硬编码进源码；源码不写真实域名、公网 IP、凭据、令牌或外部服务地址。方式二会影响同一虚拟机里随后启动的**所有动态链接进程**（包括 root 的 `sudo`、`sshd`、shell 与包管理器），因此程序默认拒绝未加 `--execute` 的写入，并在追加前静态校验共享库 ELF 头。生产主机排查只需使用只读命令（`ls -l`、`stat`、`cat`、`ausearch`），不要为了“验证”在生产机上写入 `/etc/ld.so.preload`。

配置注入、JSON Lines 字段、退出码与短码按 [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../项目文档/写作规范.md)。机制依据库内归档的 [ld.so.8](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/上游原文/man-pages/man/man8/ld.so.8)、[Linux进程注入与内存执行/机制与源码拆解](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/机制与源码拆解.md) 第 7 节、[检测映射](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/检测映射.md) §3.3/§5.4/§6.4、[用户态钩子与解除/机制与源码拆解](../../../检测响应/终端检测机制深挖/用户态钩子与解除/机制与源码拆解.md) §7.1 与 [Linux提权/linPEAS 注释](../../../Linux/Linux与内核攻防/Linux提权/拆解注释/linPEAS-定时任务与ldso配置注释.md) §5。本卡为静态撰写与文档核对，**未在 Linux 虚拟机编译、未运行 `LD_PRELOAD`、未写入或删除 `/etc/ld.so.preload`、未采集 auditd 与 SELinux/AppArmor 日志**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **两个预加载入口的作用域与先后顺序**。`LD_PRELOAD` 是一个进程的环境变量，只影响携带该变量的当前 `execve` 及其后续继承该变量的子孙进程；`/etc/ld.so.preload` 是文件，动态链接器在**每次启动动态链接程序**时读取，对全系统所有动态链接进程生效（[ld.so.8](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/上游原文/man-pages/man/man8/ld.so.8) 第 801–820 行）。按 `ld.so(8)` 第 470–486 行，glibc 处理预加载的顺序为：(1) `LD_PRELOAD` 环境变量，(2) 直接调用动态链接器时的 `--preload` 选项（glibc 2.30 起，只作用于这一次装载、不传染子进程 exec，见第 267–283 行），(3) `/etc/ld.so.preload`。环境变量列表用空格或冒号分隔（不支持转义），对象按从左到右进入链接映射（link map）顺序排列（第 440–444 行）；`/etc/ld.so.preload` 是空白分隔的共享库路径列表，通常一行一个绝对路径（第 802 行）。已经在运行的进程不会因为你事后修改变量或文件而重新预加载——预加载发生在 `execve` 后 `ld.so` 初始化阶段；只有等旧进程退出并新起进程，或新起子进程 exec，才会加载新配置。

2. **`constructor` 时机与 `dlsym(RTLD_NEXT, ...)` 语义**。`__attribute__((constructor))` 函数在共享库被 `ld.so` 映射、重定位完成后、目标程序 `main` 之前执行。预加载库在链接映射中排在普通依赖库之前，因此它导出的全局符号 `open`/`read`/`write` 会先满足主程序 PLT/GOT 的重定位。钩子里调用 `dlsym(RTLD_NEXT, "<SYMBOL>")` 时，glibc 依据**调用者返回地址所在的模块**定位当前 link map 节点，返回该节点之后的下一个同名符号定义——即跳过 `libhook.so` 自身，取到 `libc.so.6` 中的原实现。若误用 `RTLD_DEFAULT`，可能再次找到钩子自身造成无限递归。`dlsym` 每次调用都有查找开销且惰性符号绑定阶段可能触及内部状态，本卡在 `constructor` 中一次性解析并用全局指针缓存，不在高频 `write` 包装函数内反复 `dlsym`（`constructor` 解析写法亦与库内 [xTap hooks/mod.rs](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/上游原文/xtap/src/hooks/mod.rs) 静态核对一致）。

3. **`dlsym` 返回 NULL 的判定与失败处理**。按 POSIX/`dlsym` 约定，不能仅凭返回值是否为 `NULL` 判断失败（合法符号地址理论上可能为 0），正确顺序是先调 `(void)dlerror()` 清空旧错误，再调 `dlsym(RTLD_NEXT, sym)`，最后检查 `dlerror()` 返回值与指针是否为空。本卡在任一符号解析失败时置 `g_init_failed=1`，向 `<LOG_PATH>` 写 `hook.resolve_failed`/`hook.init`（`level=ERROR`，`rc=3`），后续包装函数不跳转到空指针，而是直接返回 `-1` 并置 `errno=ENOSYS` 让调用方与测试程序观察到失败。**切忌在 `constructor` 里遇到 `dlsym` 失败就 `exit()`/`abort()`**：当库写在 `/etc/ld.so.preload` 中时，`exit` 会杀掉每一个新启动的动态链接进程（含 `sh`、`sudo`、`sshd`），把“预加载失败”升级成“整机无法启动新程序”。只让包装函数返回 `ENOSYS` 既让失败可观测，又不会主动杀死无关宿主进程（虽然业务自身仍可能因 `ENOSYS` 报错，这正是靶场必须快照的原因）。

4. **包装函数签名、`errno` 与可变参数易错点**。glibc `open` 原型是 `int open(const char *path, int flags, ...)`：第三个 `mode` 参数只有在 `flags` 含 `O_CREAT` 或 `__O_TMPFILE` 时才存在于调用栈上，无条件 `va_arg` 会读取未定义栈数据（ARM 等平台上甚至直接崩溃）。本卡只在需要时读取 `mode_t` 并转成 `mode_t`（默认参数提升中 `mode_t` 在 Linux x86_64 为 `unsigned int`，与 `va_arg(ap, mode_t)` 一致）。调用原函数后立即保存 `errno`，写日志用掉了多少库函数都不能覆盖原调用的 `errno`，失败返回前再恢复。`read`/`write` 日志只记录返回字节数和 `fd` 结果，**绝不把缓冲区内容写进日志**（满足 D02 脱敏要求，也避免读到非 NUL 结尾或不可读内存）。所有包装器用 `static __thread int t_in_hook` 做线程局部重入保护，避免同一线程在日志路径里再次进入钩子造成嵌套失控。

5. **日志为什么用原始 `syscall` 写 `<LOG_PATH>`**。如果在 `open`/`write` 包装函数里直接调 libc `open()`/`write()` 或 `fopen()`/`fprintf()` 写日志，就会再次命中自己的导出符号形成递归；即使不重入，`stdio` 缓冲也会改变写时序。本卡写 `<LOG_PATH>` 全程用 `syscall(SYS_openat, ...)`、`syscall(SYS_write, ...)`、`syscall(SYS_close, ...)` 直发内核系统调用，彻底绕过 libc 导出包装层；每次以 `O_WRONLY|O_CREAT|O_APPEND|O_CLOEXEC`、权限 `0600` 打开，单行 `snprintf` 拼成完整 JSON 后用循环原始 `write` 一次写出再关闭。`O_APPEND` 保证多进程并发追加时内核把文件偏移定位到末尾，单行小于 4 KiB 避免超长日志（D02 单条 ≤4 KiB）。若 `<LOG_PATH>` 打不开（例如 SELinux 拒绝、目录不可写、路径位于只读挂载），进程内只尝试一次向 stderr（fd 2）原始写出一条降级错误 JSON，方便 `run-env` 捕获并提示检查权限与 MAC 策略，而不是静默丢日志。

6. **`LD_PRELOAD`、setuid 与 `AT_SECURE`**。按 [ld.so.8](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/上游原文/man-pages/man/man8/ld.so.8) 第 291–341 行，当辅助向量 `AT_SECURE` 非零时动态链接器进入 secure-execution mode（安全执行模式），会**擦除** `LD_PRELOAD`、`LD_LIBRARY_PATH`、`LD_AUDIT` 等变量（连 `getenv("LD_PRELOAD")` 都读不到，`/proc/<pid>/environ` 里也看不到），因此它们不会继续传给子进程。触发 `AT_SECURE != 0` 的常见原因：实际/有效 UID 不同或实际/有效 GID 不同（典型如 setuid/setgid 二进制）、非 root 执行带文件 capabilities（`security.capability`）的程序、LSM 主动要求安全执行。对 `LD_PRELOAD` 本身的特殊规则见第 446–450 行：安全执行模式下**含 `/` 的路径直接忽略**，只从标准搜索目录预加载且共享库文件本身须带 set-user-ID 位（极少见）。`getauxval(AT_SECURE)` 可在测试程序里直接读到该值。因此用 `LD_PRELOAD=<绝对路径>` 去测 setuid 程序时，预期结果是**没有告警也没有加载**（静默忽略）；防守侧若只抓 `execve` 环境变量看到 `LD_PRELOAD` 就判定注入成功，会产生误报——必须结合 `AT_SECURE`/文件权限位与 `/proc/<pid>/maps` 实际映射核对（与 [检测映射](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/检测映射.md) §6.4 一致）。

7. **静态链接、musl 与符号覆盖边界**。静态链接 ELF 没有 `PT_INTERP`、启动时不运行 `ld.so`，`LD_PRELOAD` 和 `/etc/ld.so.preload` 对它都无效（`file <TEST_PROGRAM>` 或 `readelf -l <TEST_PROGRAM> | grep INTERP` 可确认是否动态链接）。脚本程序的覆盖取决于其解释器：解释器是动态链接时解释器进程会被预加载，但脚本内直接走的内建命令（如 bash builtin）或子进程自己 exec 的静态程序不一定按同样路径触发钩子。用户态符号覆盖只拦截**经由动态符号解析**到达该导出版本的调用：程序直接内联 `syscall` 指令（Go 运行时的系统调用、内联汇编）、glibc 内部隐藏别名调用（如 `fopen`/`fread` 在 libc 内部走内部打开/读取实现、stdio 内部缓冲刷新常走内部 `write` 别名而非主程序 PLT 的 `write`）、库内 `-Bsymbolic` 自绑定、以及不同符号名（如 `_FILE_OFFSET_BITS=64` 下的 `open64`）都可能绕过 `open` 包装。本卡测试程序在 `main` 里显式调 `open`/`read`/`write` 而不靠 `fopen`/`fprintf`，并在编译控制/测试端时加 `-fno-builtin`，使测试调用稳定经过 PLT 便于教学对照；真实防守不能把“钩子日志里没有”当成“没有发生该行为”，内核 audit 与 eBPF `sys_enter` 在用户态钩子之下观测，不受用户态符号覆盖影响（见 [用户态钩子与解除](../../../检测响应/终端检测机制深挖/用户态钩子与解除/机制与源码拆解.md) §7.3–7.4）。

8. **musl 与 glibc 差异**。以下 musl 条目属规范常识（本库未归档 musl `dynlink.c` 原文），须在 musl 靶机（如 Alpine）上实测核对：musl 的动态链接器通常是 `/lib/ld-musl-<arch>.so.1`（x86_64 为 `/lib/ld-musl-x86_64.so.1`，与 libc 为同一文件），不使用 glibc 的 `ld-linux-x86-64.so.2` 与 `/etc/ld.so.cache` 缓存机制，库搜索路径配置文件是 `/etc/ld-musl-<arch>.path`，部分系统上的 `ldconfig` 只是兼容脚本或不存在。musl 动态链接器支持 `LD_PRELOAD` 并对安全执行场景（`AT_SECURE` 或 UID/GID 不匹配）做限制，但 `/etc/ld.so.preload` 的支持与细节随 musl 版本及补丁不同，不能直接套用 glibc 行为。musl 不使用 glibc 的 `GLIBC_2.x` 符号版本命名，且 glibc 主机编出的 `libhook.so` 依赖 `libc.so.6`、不能拿去预加载到 musl 程序——针对 musl 目标的钩子必须在 musl 工具链/容器里重新编译。glibc 符号版本化引用（如 `dlvsym` 指定版本）与未版本化覆盖之间也可能有差异，遇到覆盖未命中时用 `objdump -T <TEST_PROGRAM> | grep -E 'open|read|write'` 查看未定义符号名与版本。

9. **方式二备份、`<ABSENT_FLAG>` 与 `ldconfig` 的真实作用**。`cp -a /etc/ld.so.preload <PRELOAD_BACKUP>` 中 `-a`（归档）保留原文件的属主、属组、权限位与时间戳，比单纯 `cp` 更适合回滚配置。多数发行版默认**不存在** `/etc/ld.so.preload`；实验前若原文件不存在，`cp -a` 会失败，所以清单要求改记 `<ABSENT_FLAG>`。本卡把 `<ABSENT_FLAG>` 实现为一个独占创建（`O_CREAT|O_EXCL`）的标记文件路径，内容为 `CSKF_PRELOAD_WAS_ABSENT=1`：清理时看到有效标记，只删除本次新建的 `/etc/ld.so.preload`（且仅当其全部非空条目都是本次 `<LIB_PATH>`，否则拒绝盲删以保护实验期间他人写入的配置）；没有标记时才要求 `<PRELOAD_BACKUP>` 存在并用 `cp -a` 还原。`ldconfig` 重建的是 `/etc/ld.so.cache`（库搜索缓存），**不激活也不清除** `/etc/ld.so.preload` 或 `LD_PRELOAD`；清单要求在清理后执行 `ldconfig`，本卡照做并检查退出码，但真正的卸载条件是“文件条目已删除/文件已恢复 + 旧进程退出、新进程重新 `execve`”。另外注意 auditd `-w` 是 inode 级 watch：原文件不存在时加不上 watch，或文件被删除重建后旧 watch 失效，生产规则应同时考虑 `/etc` 目录级 `wa` 审计或 pathname 规则（见「对应检测观测」）。

10. **`ERROR: ld.so: object ... cannot be preloaded` 是非致命告警**。glibc 常见完整格式为 `ERROR: ld.so: object '<LIB_PATH>' from LD_PRELOAD cannot be preloaded (原因): ignored.` 或 `... from /etc/ld.so.preload cannot be preloaded (...): ignored.`（清单写作 `ERROR: ld.so: object '<LIB_PATH>' cannot be preloaded`，本卡匹配更稳的子串 `cannot be preloaded` 与 `ERROR: ld.so`）。关键字是末尾的 `ignored.`：**加载器跳过该共享库后继续启动目标程序**，子进程自身 `main` 仍可能返回 0。因此判断预加载是否成功不能只看子进程退出码，`run-env` 同时检查子进程 stderr 是否含 `cannot be preloaded`、`/proc/<pid>/maps` 是否出现 `<LIB_PATH>` 绝对路径。触发原因常见四类：① 架构/ELF 类型不符（32 位 `ELFCLASS32`/`EM_386` 库预加载到 64 位进程、静态链接 `.a` 当 `.so`、非 `ET_DYN` 可执行文件、文件损坏）；② 路径错误（相对路径在目标进程 cwd 下找不到、路径拼错、文件名含空格被拆成多个条目、写入 `/etc/ld.so.preload` 时多了 CR 换行 `\r`）；③ 权限与挂载（`.so` 或父目录对目标 euid 无读/执行权限、目标挂载点带 `noexec` 导致可执行映射被拒、删除 `.so` 后新进程无法打开但旧进程 maps 仍显示 `(deleted)`）；④ MAC 拒绝（SELinux 的 `avc: denied` `map`/`execmod`/`open` 权限，典型如把 `.so` 放在 `/tmp` 带 `tmp_t` 标签、AppArmor profile 拒绝 mmap/open）。

11. **SELinux/AppArmor 与无 root 写 `/etc/ld.so.preload`**。普通用户写 `/etc/ld.so.preload` 时 `open(O_WRONLY|O_APPEND)` 返回 `EACCES`，本卡程序先查 `geteuid()!=0` 直接退出 4（`E_PERM`）；若 root 仍写失败并返回 `EPERM`/`EACCES`，除了文件属主/模式外，还要想到 `chattr +i` immutable 属性（返回 `EPERM`）与 SELinux/AppArmor 拒绝。SELinux 下 `LD_PRELOAD` 加载 `.so` 被拒常见报错是 `cannot restore segment prot after reloc: Permission denied` 或直接 `cannot be preloaded (cannot open shared object file)`；排查用只读命令 `getenforce`、`ls -lZ <LIB_PATH> /etc/ld.so.preload`、`ausearch -m avc -ts recent`；AppArmor 看 `journalctl -k` 或 audit 中的 `apparmor="DENIED" operation="open"`/`"mmap"` 与 `denied_mask`。教学靶场里应在快照 VM 内通过合适的目录标签或临时测试策略放行复现，**不把 `setenforce 0` 或全局卸载 AppArmor profile 写成常规步骤**。

12. **ATT&CK 映射核对**。本卡主映射 **`T1574.006`** 核对为 **Hijack Execution Flow: Dynamic Linker Hijacking**（父技术 `T1574` Hijack Execution Flow；战术覆盖 Persistence、Privilege Escalation、Execution、Stealth），官方页面 <https://attack.mitre.org/techniques/T1574/006/>。库内三处独立证据一致：① [检测映射](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/检测映射.md) §5.4 明写 `T1574.006 Dynamic Linker Hijacking` 与 `LD_PRELOAD` 相关；② 库内归档 [lnx_auditd_ld_so_preload_mod.yml](../../../检测响应/Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/linux/auditd/path/lnx_auditd_ld_so_preload_mod.yml) 第 16 行标签为 `attack.t1574.006`，第 6 行引用 Atomic Red Team `atomics/T1574.006/T1574.006.md`；③ linPEAS 脚本 `6_Misconfigured_ldso.sh` 第 18、141 行把 `ld.so.conf` 与 `/etc/ld.so.preload` 检查标为 `T1574.006`。不要把本卡与 `T1055`（Process Injection，跨进程内存写入/ptrace）混为一谈：预加载是动态链接器在目标进程自身启动时按其搜索与符号绑定规则装载共享库，发生在正常 exec 流程内，不产生 `ptrace` attach 或跨进程写内存事件。

## 配置、占位符与日志

本卡用到的占位符为清单行给定的卡级占位符（沿用 D02 `<NAME>`、JSON 小写下划线、`CSKF_<NAME>` 环境变量与 `CSKF_<NAME>_DEFAULT` 编译宏规则；跨卡复用前应先登记 D02 第 2 节）与两个 D02 入口/日志占位符。`<ABSENT_FLAG>` 在本卡是“原 `/etc/ld.so.preload` 不存在”的**标记文件路径**，不是空字符串布尔值。源码内不写 `<LIB_PATH>` 等尖括号字面量，只写 `CSKF_*_DEFAULT` 宏与隔离靶场默认值。

| 占位符 | 类型与默认值（本卡隔离默认值） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<LIB_PATH>`（卡级） | path，默认 `./libhook.so`；编译产物 `libhook.so` 路径；方式二须可解析为不含空格/冒号的绝对路径 | `lib_path` | `CSKF_LIB_PATH` | `CSKF_LIB_PATH_DEFAULT` | `--lib-path` | 自备预加载共享库；`preload-append`/`run-env` 默认先用 ELF64 x86-64 `ET_DYN` 预检；`run-env --allow-bad-lib` 可故意放行坏库观察 `cannot be preloaded` |
| `<TEST_PROGRAM>`（卡级） | path，默认 `./ldso_preload_lab`；可执行文件路径或 PATH 内名称 | `test_program` | `CSKF_TEST_PROGRAM` | `CSKF_TEST_PROGRAM_DEFAULT` | `--test-program` | 被预加载的测试程序；用本卡同名二进制时不加额外参数（检测到 `LD_PRELOAD` 自动进 `test`），或传 `test`；外部自备程序参数放在 `--` 之后 |
| `<SYMBOL>`（卡级） | string，默认 `open`；匹配 `^[A-Za-z_][A-Za-z0-9_]{0,63}$` | `symbol` | `CSKF_SYMBOL` | `CSKF_SYMBOL_DEFAULT` | `--symbol` | 指定核对绑定的符号名：传给 `dlsym(RTLD_NEXT, ...)` 的符号即 `open`/`read`/`write` 等名字；`test` 用 `dlsym(RTLD_DEFAULT, symbol)`+`dladdr` 检查 `<SYMBOL>` 是否绑定到 `<LIB_PATH>` |
| `<PRELOAD_BACKUP>`（卡级） | path，默认 `./ld.so.preload.bak`；`<LOG_PATH>`、`<ABSENT_FLAG>`、`/etc/ld.so.preload` 不得与之相同 | `preload_backup` | `CSKF_PRELOAD_BACKUP` | `CSKF_PRELOAD_BACKUP_DEFAULT` | `--preload-backup` | `cp -a /etc/ld.so.preload <PRELOAD_BACKUP>` 的备份目标；成功还原并复验后由清理程序删除 |
| `<LOG_PATH>`（卡级） | path，默认 `./hook.jsonl`；UTF-8 JSONL 追加写，库内以 `0600` 创建，长度 ≤4095，不能等于 `/etc/ld.so.preload` | `log_path` | `CSKF_LOG_PATH` | `CSKF_LOG_PATH_DEFAULT` | `--log-path` | 钩子库写 JSONL 的目标文件；`run-env` 把它作为 `CSKF_LOG_PATH` 传给子进程，方式二手工运行前也须在环境导出 `CSKF_LOG_PATH=<LOG_PATH>` |
| `<ABSENT_FLAG>`（卡级） | path，默认 `./ld.so.preload.absent`；标记文件路径，内容固定为 `CSKF_PRELOAD_WAS_ABSENT=1\n` | `absent_flag` | `CSKF_ABSENT_FLAG` | `CSKF_ABSENT_FLAG_DEFAULT` | `--absent-flag` | 原 `/etc/ld.so.preload` 不存在时以 `O_CREAT\|O_EXCL` 写入；若已存在则拒绝追加（防止覆盖上一轮未清理状态）；清理验证通过后删除 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、无 BOM、无内嵌 NUL、拒绝重复键与尾随内容 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 控制程序 `stderr` JSONL 与钩子侧 `DEBUG` 日志过滤阈值（钩子侧 `CSKF_LOG_LEVEL` 若导出给子进程亦生效，本卡示例默认不导出） |

合并顺序严格为：命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 编译期默认宏。配置文件路径按 `--config` > `CSKF_CONFIG` > `./cskf.json` 解析：默认文件不存在跳过 JSON 层；显式指定不存在退出 1（`E_ARG`），读取权限被拒退出 4（`E_PERM`），文件超大/内嵌 NUL/语法错误/BOM/重复键/尾随内容退出 3（`E_JSON`），已知 JSON 字段不是字符串退出 3（`E_VERIFY`），字段值越界或格式非法退出 1（`E_ARG`）。本卡程序专有选项：`--selftest`（纯内存自检）、`--execute`（方式二写入/清理的安全确认开关，必须显式给出）、`--allow-bad-lib`（`run-env` 跳过坏库预检以复现失败分支）、`--hold-ms <100..10000>`（`test` 输出就绪行后的存活毫秒数，默认 800，方便父进程读 `/proc/<pid>/maps`）、`--help`。

隔离靶场 `cskf.json` 示例（假设实验目录已建于 `/tmp/cskf-ldso-lab/` 并已把两个编译产物放入其中；合法 JSON，无注释与尾随逗号）：

```json
{
  "lib_path": "/tmp/cskf-ldso-lab/libhook.so",
  "test_program": "/tmp/cskf-ldso-lab/ldso_preload_lab",
  "symbol": "open",
  "preload_backup": "/tmp/cskf-ldso-lab/ld.so.preload.bak",
  "log_path": "/tmp/cskf-ldso-lab/hook.jsonl",
  "absent_flag": "/tmp/cskf-ldso-lab/ld.so.preload.absent",
  "log_level": "INFO"
}
```

条件：仅在已做快照的隔离虚拟机内使用；所有路径必须属于本机自备目录，不含真实令牌、凭据与主机名。若开启 SELinux enforcing，放在 `/tmp` 下的 `.so` 可能因 `tmp_t` 标签触发 `execmod`/`map` 拒绝（这本身可作为失败分支观测），需要正常加载时应在快照 VM 内放到标签合适的实验目录。
检测/噪声：读取 JSON 配置只产生普通文件读；控制程序向 `stderr` 输出 `config.loaded`（含日志级别、模式与是否加载 JSON，不打印配置全文），未知字段只记字段名不记值。

**两类 JSONL 输出位置**：钩子库（`libhook.so`）按上表把日志追加到 `<LOG_PATH>`；控制程序把自身 JSONL 写到 **`stderr`**（运行 `run-env` 时，子进程 stderr 已被管道捕获，只有预加载库自身的 `ld.so` 告警和降级钩子日志进入捕获缓冲，控制程序自身的 JSONL 写到控制进程原 stderr，不会混进捕获管道）。两者字段格式完全一致，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒、带 `Z`）、`level`（`DEBUG`/`INFO`/`WARN`/`ERROR`）、`component`（统一 `preloadlab`）、`event`、`session_id`（`""`）、`task_id`（`""`）、`rc`（0–4），`msg`（单行 ≤256 字节、经 JSON 转义），可选 `err`（`E_*` 短码加简短原因）与 `bytes`（读写字节数，非负才输出）。钩子侧事件：`hook.init`、`hook.init_failed`、`hook.resolve_failed`、`hook.fini`（`DEBUG`）、`hook.open`、`hook.read`、`hook.write`；控制侧事件：`config.loaded`、`config.unknown_field`、`config.default_missing`、`selftest.ok`、`preload.appended`、`preload.skip_duplicate`、`cleanup.ok`、`lab.run_env`、`fatal`。

下面是一组虚构的 JSONL 示例（时间戳为示意值，不是实测输出；前四条对应一次正常 `LD_PRELOAD` 测试会话中 `<LOG_PATH>` 的内容，最后一条为单独一次 `dlsym` 失败会话记录）：

```jsonl
{"ts":"2026-12-23T08:00:00.101Z","level":"INFO","component":"preloadlab","event":"hook.init","session_id":"","task_id":"","rc":0,"msg":"constructor resolved open/read/write via dlsym RTLD_NEXT"}
{"ts":"2026-12-23T08:00:00.102Z","level":"INFO","component":"preloadlab","event":"hook.open","session_id":"","task_id":"","rc":0,"msg":"open forwarded ok=1 file=.cskf_ldso_io fd=3"}
{"ts":"2026-12-23T08:00:00.103Z","level":"INFO","component":"preloadlab","event":"hook.write","session_id":"","task_id":"","rc":0,"msg":"write forwarded ok fd=3 errno=0","bytes":25}
{"ts":"2026-12-23T08:00:00.104Z","level":"INFO","component":"preloadlab","event":"hook.read","session_id":"","task_id":"","rc":0,"msg":"read forwarded ok fd=3 errno=0","bytes":25}
{"ts":"2026-12-23T08:00:00.201Z","level":"ERROR","component":"preloadlab","event":"hook.resolve_failed","session_id":"","task_id":"","rc":3,"msg":"dlsym RTLD_NEXT failed symbol=open","err":"E_VERIFY: dlsym returned NULL or dlerror non-empty","bytes":0}
```

条件：`<LOG_PATH>` 所在目录须对运行目标程序的用户可写（`run-env` 以当前用户运行；方式二下普通用户进程对 root 创建的 `<LOG_PATH>` 可能写不进，教学演示建议各进程用各自可写目录或事先设好目录权限）；可用 `jq -c . <LOG_PATH>` 逐行校验。钩子库只把符号名、`open` 的 `fd` 与文件名 basename（非全路径）写进 `msg`，不记录打开文件的具体内容。
检测/噪声：这些 JSONL 是钩子库自产的观测日志，**不是系统遥测**——钩子库本身可以删除或修改 `<LOG_PATH>`，防守方不能依赖被注入进程自愿写出的日志作为唯一证据。`bytes` 为可选字段：示例中的 `hook.open` 传 `-1` 故省略 `bytes`，`hook.read`/`hook.write` 记录实际读写字节数，`hook.resolve_failed` 显式传 `bytes=0`（D02 允许 `0`）。

| 退出码 | 短码 | 触发场景（本卡控制程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部断言通过；`test` 自身读写成功（不要求一定被预加载）；`run-env` 子进程退出 0、`/proc/<pid>/maps` 命中 `<LIB_PATH>` 且无预加载告警；`preload-append` 成功追加或已存在该条目；`preload-clean` 还原/删除并 `ldconfig` 成功且复验通过 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值；`--log-level` 非枚举；`<SYMBOL>` 非标识符；`log_path`/`preload_backup`/`absent_flag` 指向 `/etc/ld.so.preload` 或互相冲突；`lib_path` 含空白/冒号；`--hold-ms` 越界；显式 `--config` 不存在（文件读取 ENOENT 亦归 `E_NOT_FOUND` 1）；`preload-clean` 找不到 `<ABSENT_FLAG>` 且 `<PRELOAD_BACKUP>` 不存在；方式二忘记加 `--execute`（按参数确认缺失退出 1） |
| 2 | `E_TIMEOUT` / `E_INTERNAL` | `run-env` 等待子进程就绪行或排空管道超时（`E_TIMEOUT`）；`fork`/`pipe` 失败；`ldconfig` 退出非 0（库文件已还原但缓存刷新命令失败，需手工补跑并核对文件状态） |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、重复键、内嵌 NUL、超 1 MiB 或尾随内容（`E_JSON`）；JSON 已知字段非字符串（`E_VERIFY`）；`<LIB_PATH>` 不是 ELF64 x86-64 `ET_DYN`；`run-env` 捕获到 `cannot be preloaded`（即使子进程退出码为 0）、maps 未命中或 `<SYMBOL>` 未绑定到钩子库导致子进程自检失败；钩子 `dlsym` 返回 NULL（子进程内 `open`/`write` 返回 `ENOSYS`，子进程退出非 0 且 `<LOG_PATH>` 有 `hook.resolve_failed`）；`preload-clean` 在 `<ABSENT_FLAG>` 模式下发现文件含本实验以外条目而拒绝删除 |
| 4 | `E_PERM` | 非 root（`geteuid()!=0`）执行 `preload-append`/`preload-clean`；打开 `/etc/ld.so.preload`、`<ABSENT_FLAG>`、`<PRELOAD_BACKUP>` 返回 `EACCES`/`EPERM`（含 root 被 immutable 位或 SELinux/AppArmor 拒绝）；`cp -a` 子进程因权限退出 126；配置文件读取被拒 |

构建：`gcc -std=gnu11 -O2 -Wall -Wextra -shared -fPIC -DCSKF_HOOK_LIB -o libhook.so ldso_preload_lab.c -ldl && gcc -std=gnu11 -O2 -Wall -Wextra -fno-builtin -o ldso_preload_lab ldso_preload_lab.c -ldl`（gcc 11+、binutils 2.34+、glibc 开发包；`-DCSKF_LIB_PATH_DEFAULT` 等编译宏若含字符串需按 D02 6.1 用 `\"...\"` 传入；编译出的 `libhook.so` 与 `ldso_preload_lab` 即隔离靶场 `<LIB_PATH>` 与 `<TEST_PROGRAM>`，不提交二进制产物）
校验：`jq -e . cskf.json >/dev/null && ./ldso_preload_lab --selftest`（先执行 `构建：`；`--selftest` 只用内存样例核对 JSON 严格解析、ELF 预检、`ld.so.preload` 条目匹配、`<ABSENT_FLAG>` 判定与路径安全规则，不联网、不写 `/etc/ld.so.preload`，期望 `stdout` 末尾 `selftest ok` 且退出码 0；方式一实跑 `./ldso_preload_lab run-env --config cskf.json`，方式二实跑与回滚需 root 加 `--execute`，步骤与复验见文末四节）

## 代码单元

源码按职责分为 16 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。各段按源码顺序拼合（去掉各块首行的 `// ldso_preload_lab.c 第 n/16 段：...` 段标注注释）即得完整单文件 `ldso_preload_lab.c`：加 `-DCSKF_HOOK_LIB` 编译时预处理器只取第 1–3 段内的钩子分支，不加该宏时只取 `#else` 后的控制/测试分支。

### 1. 公共头文件、JSON/时间工具与钩子全局状态

本段给出双分支共用的头文件与纯工具函数（UTC 毫秒时间戳 `now_iso`、JSON 字符串内容转义 `json_escape`、errno 到 D02 `rc` 分类的映射 `errno_rc`），随后打开 `#ifdef CSKF_HOOK_LIB` 分支并声明 `libhook.so` 私有的函数指针类型、缓存的原函数指针、初始化失败标记、日志降级标记与线程局部重入标志 `t_in_hook`。所有钩子状态都留在 `libhook.so` 自己的数据段或线程栈上，不写目标程序内存。

```c
// ldso_preload_lab.c 第 1/16 段：公共工具与钩子全局状态
// 统一在包含系统头之前定义 _GNU_SOURCE：开启 RTLD_NEXT、RTLD_DEFAULT、Dl_info/dladdr、O_CLOEXEC 等 GNU 扩展声明。
// 依赖 glibc 开发头与 gcc 11+（-std=gnu11）；文件编码 UTF-8 无 BOM，按段序拼合后可直接编译。
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stddef.h>
#include <stdarg.h>
#include <errno.h>
#include <ctype.h>
#include <time.h>
#include <unistd.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <limits.h>
#include <dlfcn.h>
#include <elf.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <sys/auxv.h>

#ifndef PATH_MAX
#define PATH_MAX 4096  // Linux 路径上限兜底；limits.h 未给出时按内核常见值补齐
#endif

// now_iso：输出 RFC 3339 UTC 毫秒时间戳（形如 2026-12-23T08:00:00.123Z）到 out[32]；无时区歧义、不返回失败（时钟读取失败时回退纪元时间）。
static void now_iso(char out[32]) {
    // 取实时时钟并换算为 UTC 分解时间；毫秒部分只取 tv_nsec 的前三位
    struct timespec ts;
    struct tm tmv;
    clock_gettime(CLOCK_REALTIME, &ts);
    gmtime_r(&ts.tv_sec, &tmv);
    // 固定宽度格式保证 D02 要求的小数三位毫秒与 Z 后缀
    snprintf(out, 32, "%04d-%02d-%02dT%02d:%02d:%02d.%03ldZ",
             tmv.tm_year + 1900, tmv.tm_mon + 1, tmv.tm_mday,
             tmv.tm_hour, tmv.tm_min, tmv.tm_sec, ts.tv_nsec / 1000000L);
}

// json_escape：把 src 作为 JSON 字符串“内容”转义到 dst（不含外层引号），cap 为 dst 容量；返回写入长度（不含 NUL），超长部分截断且保证 NUL 结尾。
static size_t json_escape(char *dst, size_t cap, const char *src) {
    size_t w = 0;
    if (cap == 0) return 0;
    if (!src) src = "";
    // 逐字节处理：UTF-8 高位字节原样保留，只转义引号、反斜杠与 C0 控制字符
    for (const unsigned char *p = (const unsigned char *)src; *p && w + 7 < cap; ++p) {
        unsigned char c = *p;
        if (c == '"' || c == '\\') { dst[w++] = '\\'; dst[w++] = (char)c; }
        else if (c >= 0x20) dst[w++] = (char)c;
        else { snprintf(dst + w, cap - w, "\\u%04x", (unsigned int)c); w += 6; }
    }
    dst[w] = '\0';
    return w;
}

// errno_rc：把 POSIX errno 映射为 D02 事件结果分类 0–4；输入错误码非 0，返回 4（权限）、1（参数/不存在）或 2（内部/其他）。
static int errno_rc(int err) {
    if (err == EACCES || err == EPERM) return 4;   // 权限/MAC 拒绝归 E_PERM 分类
    if (err == ENOENT || err == EBADF || err == ENOTDIR) return 1;  // 路径不存在或无效描述符归参数/未找到分类
    return 2;  // 其余系统调用失败归入内部错误分类，不伪造 0 成功
}

#ifdef CSKF_HOOK_LIB
// 以下仅在编译 libhook.so（-DCSKF_HOOK_LIB）时参与编译；函数指针签名与 <fcntl.h>/<unistd.h> 中的原型一致。
typedef int (*open_fn_t)(const char *, int, ...);   // open 原函数类型（可变参数）
typedef ssize_t (*read_fn_t)(int, void *, size_t);  // read 原函数类型
typedef ssize_t (*write_fn_t)(int, const void *, size_t);  // write 原函数类型
static open_fn_t g_real_open = NULL;                // constructor 中缓存的下一个 open 实现
static read_fn_t g_real_read = NULL;                // constructor 中缓存的下一个 read 实现
static write_fn_t g_real_write = NULL;              // constructor 中缓存的下一个 write 实现
static int g_init_failed = 0;                       // 任一 dlsym(RTLD_NEXT) 失败时置 1，包装函数拒绝解引用空指针
static int g_log_open_warned = 0;                   // 保证 <LOG_PATH> 打不开时 stderr 降级告警只写一次，避免刷屏
static __thread int t_in_hook = 0;                  // 线程局部重入保护：防止同一执行线程在钩子内递归进入导出包装器

#ifndef CSKF_LOG_PATH_DEFAULT
#define CSKF_LOG_PATH_DEFAULT "./hook.jsonl"        // <LOG_PATH> 编译期默认宏；仅隔离靶场相对路径
#endif

// base_name：取路径最后一个 '/' 之后的 basename 视图（不修改字符串、不分配内存）；用于把日志 msg 中的路径缩短为文件名，减少本机目录信息写入。
static const char *base_name(const char *p) {
    if (!p) return "(null)";                 // 防御空指针入参（真实 open 调用方为 NULL 时原函数会报 EFAULT）
    const char *slash = strrchr(p, '/');
    return slash ? slash + 1 : p;            // 有斜杠取末段，无斜杠返回原串
}
```

条件：见卡头前提；本段另需 glibc 开发头文件（`<dlfcn.h>`、`<elf.h>`、`<sys/auxv.h>`）可用，`PATH_MAX` 取系统值或兜底 4096；公共辅助函数全部声明为 `static`，避免在 `libhook.so` 动态符号表里额外导出 `now_iso` 等名字而干扰符号观测。
检测/噪声：纯声明与内存字符串/时间格式化，不调用 `open`/`read`/`write`、不触碰 `/etc`；随第 2–3 段被 `libhook.so` 加载而驻留于目标进程地址空间，`/proc/<pid>/maps` 中表现为 `<LIB_PATH>` 的多段映射。

### 2. 钩子侧原始 JSONL 写日志与 `dlsym(RTLD_NEXT)` 解析

本段实现钩子库的自保护日志通道与解析辅助。`emit_hook` 先用 `json_escape` 转义 `msg`/`err` 并限制长度，再拼成一条 ≤1200 字节的单行 JSON；写文件走 `SYS_openat`/`SYS_write`/`SYS_close` 原始系统调用，完全绕开我们自己的 `open`/`write` 导出函数。`resolve_next_sym` 严格按“先清 `dlerror` → `dlsym(RTLD_NEXT, ...)` → 再查 `dlerror` 和空指针”解析并缓存符号地址；`hook_ctor_init`（`constructor`）在 `main` 前解析 `open`/`read`/`write`，失败只记日志并置 `g_init_failed`，绝不退出进程。

```c
// ldso_preload_lab.c 第 2/16 段：钩子侧原始日志与 dlsym(RTLD_NEXT) 解析
// emit_hook：向 <LOG_PATH> 追加一行 D02 JSONL；输入级别、事件名、rc(0-4)、msg、可选 err 与可选 bytes（<0 表示省略）。
// 无返回值；日志打开失败时仅在尚未降级过的情况下向 stderr 写一条固定降级 JSON（不关闭 fd 2），绝不调用被钩住的 libc open/write。
static void emit_hook(const char *level, const char *event, int rc,
                      const char *msg, const char *err, long long bytes) {
    char ts[32], em[512], ee[256], line[1200];
    now_iso(ts);
    json_escape(em, sizeof(em), msg);          // 预转义 msg，防止路径中的引号或反斜杠破坏 JSON 结构
    json_escape(ee, sizeof(ee), err ? err : "");  // err 为空时 ee 为空串，后续按指针再决定是否输出该字段

    // 先写固定字段；每次追加子串后都检查剩余容量，确保永不越界
    int n = snprintf(line, sizeof(line),
        "{\"ts\":\"%s\",\"level\":\"%s\",\"component\":\"preloadlab\",\"event\":\"%s\","
        "\"session_id\":\"\",\"task_id\":\"\",\"rc\":%d,\"msg\":\"%s\"",
        ts, level, event, rc, em);
    if (n < 0 || (size_t)n >= sizeof(line)) return;  // 理论上缓冲足够，防御性格式失败直接丢弃本条日志
    size_t used = (size_t)n;
    if (err && *err) {
        int m = snprintf(line + used, sizeof(line) - used, ",\"err\":\"%s\"", ee);
        if (m > 0 && (size_t)m < sizeof(line) - used) used += (size_t)m;
    }
    if (bytes >= 0) {  // bytes 非负才输出可选字段，负数表示本事件不带字节计数
        int m = snprintf(line + used, sizeof(line) - used, ",\"bytes\":%lld", bytes);
        if (m > 0 && (size_t)m < sizeof(line) - used) used += (size_t)m;
    }
    if (used + 3 > sizeof(line)) return;         // 预留 '}'、'\n' 与结尾 NUL 三个字节
    line[used++] = '}';
    line[used++] = '\n';
    line[used] = '\0';

    // 读取最终日志路径：CSKF_LOG_PATH 环境变量 > CSKF_LOG_PATH_DEFAULT 宏；getenv 在 constructor 中已可用
    const char *lp = getenv("CSKF_LOG_PATH");
    if (!lp || !*lp) lp = CSKF_LOG_PATH_DEFAULT;
    long fd = syscall(SYS_openat, AT_FDCWD, lp,
                      O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, (mode_t)0600);
    if (fd >= 0) {
        // 原始写循环：处理 EINTR 短写；使用 O_APPEND 由内核保证每次写入定位到文件末尾
        size_t off = 0;
        while (off < used) {
            long w = syscall(SYS_write, fd, line + off, used - off);
            if (w < 0 && errno == EINTR) continue;
            if (w <= 0) break;                   // 磁盘满或权限拒绝时停止写本条，不阻塞目标业务
            off += (size_t)w;
        }
        syscall(SYS_close, fd);                  // O_CLOEXEC 之外显式立即关闭，避免 fd 累积泄漏
        return;
    }
    // 日志文件打不开：只降级一次到 stderr（fd 2），内容固定且本身即合法 JSONL，供 run-env 捕获提示 MAC/权限问题
    if (!g_log_open_warned) {
        static const char fb[] = "{\"ts\":\"1970-01-01T00:00:00.000Z\",\"level\":\"ERROR\","
            "\"component\":\"preloadlab\",\"event\":\"hook.log_open_failed\",\"session_id\":\"\","
            "\"task_id\":\"\",\"rc\":4,\"msg\":\"cannot open hook log path\","
            "\"err\":\"E_PERM: check log_path directory and SELinux/AppArmor\"}\n";
        g_log_open_warned = 1;
        (void)!syscall(SYS_write, STDERR_FILENO, fb, sizeof(fb) - 1);  // 尽力写一次，返回值不影响主流程
    }
}

// resolve_next_sym：用 dlsym(RTLD_NEXT, name) 取当前共享库之后的同名实现并写入 out_fn（函数指针变量地址）。
// 返回 0 表示成功；dlerror 非空或指针为 NULL 返回 -1、写 hook.resolve_failed 错误日志并保持 out_fn 不被写入垃圾。
static int resolve_next_sym(const char *name, void *out_fn) {
    (void)dlerror();                             // 先清空历史 dlerror，避免上一次错误残留造成误判
    void *p = dlsym(RTLD_NEXT, name);            // RTLD_NEXT 以调用者所在对象（libhook.so）为锚点向后查找
    const char *de = dlerror();                  // 再读取本次 dlerror：非空才代表解析出错
    if (de != NULL || p == NULL) {
        char m[192];
        snprintf(m, sizeof(m), "dlsym RTLD_NEXT failed symbol=%.60s", name);
        emit_hook("ERROR", "hook.resolve_failed", 3, m,
                  "E_VERIFY: dlsym returned NULL or dlerror non-empty", 0);
        return -1;                               // 调用方据此标记 g_init_failed，禁止后续跳转空指针
    }
    // POSIX 保证 dlsym 结果可转换为函数指针；用 memcpy 按字节拷贝避免 -Wpedantic 下的指针类型转换告警
    memcpy(out_fn, &p, sizeof(p));
    return 0;
}

// hook_ctor_init：ELF constructor，libhook.so 被 ld.so 映射后、目标程序 main 前自动执行一次。
// 无入参/返回值；解析三个 libc 符号并缓存，任一失败置 g_init_failed=1 但不退出目标进程。
__attribute__((constructor)) static void hook_ctor_init(void) {
    t_in_hook = 1;                               // 初始化期间置重入标志，防止解析过程间接触发包装器
    int failed = 0;
    failed |= resolve_next_sym("open", &g_real_open);    // 按位或累积失败标记，三个符号全部尝试解析以完整记录日志
    failed |= resolve_next_sym("read", &g_real_read);
    failed |= resolve_next_sym("write", &g_real_write);
    g_init_failed = failed;                      // 保存给包装函数：非 0 时所有钩子返回 ENOSYS 而非跳 NULL
    if (failed) emit_hook("ERROR", "hook.init_failed", 3,
                          "constructor finished with unresolved symbols; hooks fail closed with ENOSYS",
                          "E_VERIFY: RTLD_NEXT symbol resolution incomplete", 0);
    else emit_hook("INFO", "hook.init", 0,
                   "constructor resolved open/read/write via dlsym RTLD_NEXT", NULL, -1);
    t_in_hook = 0;                               // 清除重入标志，恢复正常包装转发
}

// hook_dtor_unload：destructor，在进程正常退出卸载共享库阶段执行；仅记录一条 DEBUG 级卸载记录，不释放任何不属于本库的资源。
__attribute__((destructor)) static void hook_dtor_unload(void) {
    emit_hook("DEBUG", "hook.fini", 0, "destructor unloading preloaded library", NULL, -1);
}
```

条件：见卡头前提；本段另需 `CSKF_LOG_PATH` 指向的父目录存在且目标 euid 可写（默认创建权限 `0600`），`dlsym` 链接自 `libdl`/`libc`（glibc 2.34 起 `dlsym` 已并入 `libc.so.6`，`-ldl` 仍兼容保留）；`g_log_open_warned` 单线程写标志，多线程同时首次打开失败的极端情况下最多多写一条降级日志，不影响目标内存安全。
检测/噪声：`SYS_openat`/`SYS_write` 直接系统调用在内核 audit/eBPF `sys_enter` 层仍可见（打开路径为 `<LOG_PATH>`），但不会触发本库 `open`/`write` 包装；若 `<LOG_PATH>` 无权限或 MAC 拒绝，stderr 出现 `hook.log_open_failed`，`run-env` 的 stderr 捕获会看到该事件（但仅凭 `hook.log_open_failed` 不算预加载失败，库本身已完成映射）。

### 3. `open`/`read`/`write` 导出覆盖与原函数转发

本段定义三个非静态、默认可见的导出函数 `open`、`read`、`write`。外部程序链接到 `libhook.so` 时，动态符号解析优先命中这里的定义；包装器读取参数、在重入保护下调用 constructor 缓存的 `g_real_*` 原函数指针，保存原调用的 `errno`，把结果写入 `<LOG_PATH>`，最后恢复原 `errno` 再返回。若初始化曾失败或原指针为空，包装器返回 `-1`/`ENOSYS` 而不解引用 NULL。

```c
// ldso_preload_lab.c 第 3/16 段：open/read/write 覆盖与原函数转发
// open：覆盖 libc 可变参数函数 open(const char *, int, ...)；输入路径与 flags（及 O_CREAT/O_TMPFILE 时的 mode），返回原 open 的 fd 或 -1。
// 失败分支：原指针缺失或 init 失败返回 -1/ENOSYS；原 open 失败保持其 errno；同线程重入直接转发原函数不再写日志。
int open(const char *pathname, int flags, ...) {
    mode_t mode = 0;
    int need_mode = (flags & O_CREAT) != 0;       // 仅 O_CREAT 明确要求第三个参数 mode
#ifdef __O_TMPFILE
    if ((flags & __O_TMPFILE) == __O_TMPFILE) need_mode = 1;  // Linux O_TMPFILE 内核位也需 mode；注意 __O_TMPFILE 不带 O_DIRECTORY 位
#endif
    if (need_mode) {                              // 只有需要 mode 时才读 va_list，避免读取调用方未传的参数（未定义行为）
        va_list ap;
        va_start(ap, flags);
        mode = va_arg(ap, mode_t);
        va_end(ap);
    }
    if (t_in_hook) {                              // 重入路径：只转发、不记日志，且仍保护空指针
        if (!g_real_open) { errno = ENOSYS; return -1; }
        return g_real_open(pathname, flags, mode);
    }
    t_in_hook = 1;                                // 进入受控包装区，直到日志写完再清零
    if (g_init_failed || !g_real_open) {          // dlsym 失败或 constructor 未完成时拒绝跳转 NULL
        t_in_hook = 0;
        errno = ENOSYS;                           // ENOSYS 让调用方明确看到功能未实现，区别于真实 open 的 ENOENT
        return -1;
    }
    int fd = g_real_open(pathname, flags, mode);  // 调用 libc 原始 open 完成实际文件打开（语义、权限检查不变）
    int saved_errno = errno;                      // 在写日志前保存 errno：emit_hook 内的系统调用可能改写它

    // 构造 ≤220 字节的 msg：只带 fd 与 basename，不带完整宿主路径，不带文件内容
    char m[224];
    snprintf(m, sizeof(m), "open forwarded ok=%d file=%.80s fd=%d",
             fd >= 0 ? 1 : 0, base_name(pathname), fd);
    emit_hook(fd >= 0 ? "INFO" : "WARN", "hook.open", fd >= 0 ? 0 : errno_rc(saved_errno),
              m, NULL, -1);                       // open 事件省略可选 bytes 字段（bytes=-1）
    t_in_hook = 0;                                // 恢复重入状态供下一次调用
    if (fd < 0) errno = saved_errno;              // 仅失败路径需要恢复原 errno；成功时不强行把 errno 清零改变约定
    return fd;                                    // 原样返回 fd（0/1/2 等合法 fd 不被误判为失败）
}

// read：覆盖 ssize_t read(int, void *, size_t)；把调用转给 g_real_read 原函数并记录实际读到的字节数，不复制或输出 buf 内容。
ssize_t read(int fd, void *buf, size_t count) {
    if (t_in_hook) {                              // 重入时直接转发（日志本身用 SYS_read 不涉及此处，属防御保护）
        if (!g_real_read) { errno = ENOSYS; return -1; }
        return g_real_read(fd, buf, count);
    }
    t_in_hook = 1;
    if (g_init_failed || !g_real_read) {          // 原函数未解析成功：失败关闭并返回 ENOSYS
        t_in_hook = 0;
        errno = ENOSYS;
        return -1;
    }
    ssize_t n = g_real_read(fd, buf, count);      // 真正执行读：返回值 0 表示 EOF、>0 为字节数、-1 为错误
    int saved_errno = errno;                     // 保存 read 失败时的 errno，防日志写入覆盖
    char m[192];
    snprintf(m, sizeof(m), "read forwarded fd=%d errno=%d", fd, n < 0 ? saved_errno : 0);
    emit_hook(n >= 0 ? "INFO" : "WARN", "hook.read", n >= 0 ? 0 : errno_rc(saved_errno),
              m, NULL, n >= 0 ? (long long)n : 0);  // bytes 记录实际读取字节数（EOF/失败时为 0），不含缓冲区内容
    t_in_hook = 0;
    if (n < 0) errno = saved_errno;              // 恢复 read 自身 errno 给调用方检查
    return n;
}

// write：覆盖 ssize_t write(int, const void *, size_t)；先转发真实写入再记录字节数，写日志走原始 syscall 不会再次调用本函数。
ssize_t write(int fd, const void *buf, size_t count) {
    if (t_in_hook) {                              // 重入直接转发原 write
        if (!g_real_write) { errno = ENOSYS; return -1; }
        return g_real_write(fd, buf, count);
    }
    t_in_hook = 1;
    if (g_init_failed || !g_real_write) {         // 初始化失败时禁止解引用 g_real_write
        t_in_hook = 0;
        errno = ENOSYS;
        return -1;
    }
    ssize_t n = g_real_write(fd, buf, count);     // 先执行真实写，保证业务输出与 fd 偏移行为完全由原函数决定
    int saved_errno = errno;                     // 保存原写调用的 errno
    char m[192];
    snprintf(m, sizeof(m), "write forwarded fd=%d errno=%d", fd, n < 0 ? saved_errno : 0);
    emit_hook(n >= 0 ? "INFO" : "WARN", "hook.write", n >= 0 ? 0 : errno_rc(saved_errno),
              m, NULL, n >= 0 ? (long long)n : 0);  // 只记录写入字节数 n（部分写也如实记录），绝不把 buf 内容写入日志
    t_in_hook = 0;
    if (n < 0) errno = saved_errno;              // 恢复原 errno 再返回给应用层
    return n;
}
```

条件：见卡头前提；本段仅在 `-DCSKF_HOOK_LIB -shared -fPIC` 编译时生效，符号名必须与调用方引用的名字一致（`open` 而非 `open64`，`read`/`write` 未内联 syscall）；目标调用若来自 libc 内部别名、`-Bsymbolic` 或直接 syscall 指令，不会进入这些导出函数。
检测/噪声：每次目标程序通过 PLT/GOT 调用 `open`/`read`/`write` 时，`<LOG_PATH>` 新增对应 `hook.*` 行，同时真实文件读写在 auditd `openat`/`read`/`write` 或 eBPF `sys_enter` 中照常可见；失败关闭路径返回 `ENOSYS`，应用可能报 `Function not implemented`，`test` 模式据此把退出码置为非 0。

### 4. 控制器分支默认宏、配置结构、字段表与日志

本段以 `#else` 打开非 `CSKF_HOOK_LIB` 分支（即测试/控制程序 `ldso_preload_lab`），声明全部 `CSKF_*_DEFAULT` 编译宏、`Cfg`/`FieldSpec`/`Overrides`/`Err` 结构与字段表 `FIELDS[]`。7 个可注入字符串字段在表中带齐 JSON 名、`CSKF_*` 环境变量名、`--xxx` 选项名、结构体偏移与缓冲容量，后续默认值初始化、环境变量覆盖、命令行覆盖与 JSON 赋值共用这一张表，避免四处手写字段名导致拼写漂移。

```c
// ldso_preload_lab.c 第 4/16 段：控制器配置结构、字段表与日志
#else  /* !CSKF_HOOK_LIB —— 以下编译为测试程序与控制程序 ldso_preload_lab */

#ifndef CSKF_LIB_PATH_DEFAULT
#define CSKF_LIB_PATH_DEFAULT "./libhook.so"
#endif
#ifndef CSKF_TEST_PROGRAM_DEFAULT
#define CSKF_TEST_PROGRAM_DEFAULT "./ldso_preload_lab"
#endif
#ifndef CSKF_SYMBOL_DEFAULT
#define CSKF_SYMBOL_DEFAULT "open"
#endif
#ifndef CSKF_PRELOAD_BACKUP_DEFAULT
#define CSKF_PRELOAD_BACKUP_DEFAULT "./ld.so.preload.bak"
#endif
#ifndef CSKF_LOG_PATH_DEFAULT
#define CSKF_LOG_PATH_DEFAULT "./hook.jsonl"
#endif
#ifndef CSKF_ABSENT_FLAG_DEFAULT
#define CSKF_ABSENT_FLAG_DEFAULT "./ld.so.preload.absent"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif

#define PRELOAD_CFG_PATH "/etc/ld.so.preload"            // 系统预加载配置文件固定路径（不是占位符）
#define ABSENT_MARK_TEXT "CSKF_PRELOAD_WAS_ABSENT=1\n"  // <ABSENT_FLAG> 标记文件的固定正文，防误删他人文件
#define MAX_JSON_BYTES (1024 * 1024)                    // D02 配置文件上限 1 MiB
#define MAX_PRELOAD_BYTES (65536)                       // /etc/ld.so.preload 读取上限 64 KiB（正常只有几行）

enum { M_TEST = 0, M_RUN_ENV = 1, M_APPEND = 2, M_CLEAN = 3, M_SELFTEST = 4 };

// Cfg：合并并校验后的运行配置；字符串字段前 7 个必须与 FIELDS 表偏移一一对应。
typedef struct Cfg {
    char lib_path[PATH_MAX];         // <LIB_PATH>：预加载 .so 路径
    char test_program[PATH_MAX];     // <TEST_PROGRAM>：被测试可执行程序
    char symbol[64];                 // <SYMBOL>：核对绑定的符号名
    char preload_backup[PATH_MAX];   // <PRELOAD_BACKUP>：cp -a 备份目标
    char log_path[PATH_MAX];         // <LOG_PATH>：钩子 JSONL 文件
    char absent_flag[PATH_MAX];      // <ABSENT_FLAG>：原文件不存在标记文件
    char log_level[16];              // <LOG_LEVEL>：日志阈值枚举
    char config_path[PATH_MAX];      // <CONFIG_FILE>：最终配置文件路径
    int config_explicit;             // 1 表示 --config 或 CSKF_CONFIG 显式指定（缺失即报错）
    int execute;                     // 1 表示显式传入 --execute（方式二写/删安全闩锁）
    int allow_bad_lib;               // 1 表示 run-env 允许跳过坏库预检以复现失败分支
    int hold_ms;                     // test 模式输出就绪行后的保持毫秒数（方便父进程读 maps）
} Cfg;

// FieldSpec：把 JSON 字段名、CSKF_ 环境变量名、命令行选项名与 Cfg 成员偏移/容量绑定在一张表中。
typedef struct FieldSpec {
    const char *json, *env, *opt;
    size_t off, cap;
} FieldSpec;

static const FieldSpec FIELDS[] = {
    {"lib_path",       "CSKF_LIB_PATH",       "--lib-path",       offsetof(Cfg, lib_path),       PATH_MAX},
    {"test_program",   "CSKF_TEST_PROGRAM",   "--test-program",   offsetof(Cfg, test_program),   PATH_MAX},
    {"symbol",         "CSKF_SYMBOL",         "--symbol",         offsetof(Cfg, symbol),         64},
    {"preload_backup", "CSKF_PRELOAD_BACKUP", "--preload-backup", offsetof(Cfg, preload_backup), PATH_MAX},
    {"log_path",       "CSKF_LOG_PATH",       "--log-path",       offsetof(Cfg, log_path),       PATH_MAX},
    {"absent_flag",    "CSKF_ABSENT_FLAG",    "--absent-flag",    offsetof(Cfg, absent_flag),    PATH_MAX},
    {"log_level",      "CSKF_LOG_LEVEL",      "--log-level",      offsetof(Cfg, log_level),      16}
};
#define FIELD_COUNT (sizeof(FIELDS) / sizeof(FIELDS[0]))

typedef struct Overrides { const char *v[7]; } Overrides;  // CLI 显式覆盖值；v[i]==NULL 表示未给该项
typedef struct Err { int code; const char *short_code; char detail[256]; } Err;  // 受控错误传递结构
static int g_ctrl_level = 1;  // 控制端 stderr 日志阈值：0=DEBUG, 1=INFO, 2=WARN, 3=ERROR

// str_copy：有界字符串拷贝到 dst[cap]；输入非空指针，超长返回 -1（不写半截字符串），成功返回 0。
static int str_copy(char *dst, size_t cap, const char *src) {
    size_t n = strlen(src);                   // 先算长度再决定拷贝，避免 snprintf 静默截断后误以为成功
    if (n >= cap) return -1;
    memcpy(dst, src, n + 1);                  // 连同结尾 NUL 一次复制
    return 0;
}

// err_set：填写 Err 的退出码、D02 短码与简短原因并返回退出码，便于 `return err_set(...)` 一行返回。
static int err_set(Err *e, int code, const char *sc, const char *msg) {
    e->code = code; e->short_code = sc;
    snprintf(e->detail, sizeof(e->detail), "%s", msg ? msg : "");
    return code;                              // 返回 D02 退出码（1–4），调用方直接作为函数返回值
}

// level_num：把日志级别名映射为 0..3；非法枚举返回 -1，供配置校验拒绝非 D02 枚举值。
static int level_num(const char *s) {
    if (!strcmp(s, "DEBUG")) return 0;
    if (!strcmp(s, "INFO")) return 1;
    if (!strcmp(s, "WARN")) return 2;
    if (!strcmp(s, "ERROR")) return 3;
    return -1;
}

// ctrl_log：按 D02 第 4 节向 stderr 写单行 JSONL；低于 g_ctrl_level 丢弃，写 stderr 失败忽略不改退出码。
static void ctrl_log(const char *level, const char *event, int rc, const char *msg, const char *err) {
    int ln = level_num(level);                    // 未知内部调用者级别时 ln=-1，仍允许按阈值通过输出
    if (ln >= 0 && ln < g_ctrl_level) return;     // 低于当前阈值（如 DEBUG 低于 INFO）直接返回
    char ts[32], em[512], ee[256];
    now_iso(ts);
    json_escape(em, sizeof(em), msg);             // 统一转义，保证即使 msg 含换行也不会破坏单行 JSONL
    fprintf(stderr, "{\"ts\":\"%s\",\"level\":\"%s\",\"component\":\"preloadlab\",\"event\":\"%s\","
                    "\"session_id\":\"\",\"task_id\":\"\",\"rc\":%d,\"msg\":\"%s\"",
            ts, level, event, rc, em);
    if (err && *err) {
        json_escape(ee, sizeof(ee), err);
        fprintf(stderr, ",\"err\":\"%s\"", ee);   // err 为可选字段，空指针/空串不输出
    }
    fputs("}\n", stderr);
    fflush(stderr);                               // 立即落盘到重定向目标，保证退出码返回前日志已写出
}

// mono_ms：返回 CLOCK_MONOTONIC 毫秒数；供管道超时使用，不受系统时间被改影响，返回非负时间戳。
static long long mono_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (long long)ts.tv_sec * 1000LL + ts.tv_nsec / 1000000LL;
}
```

条件：见卡头前提；本段只在未定义 `CSKF_HOOK_LIB` 时编译，需 C11/GNU11 `offsetof`（`<stddef.h>`）与 POSIX `clock_gettime`；`FIELDS` 的 7 项顺序必须与 `Cfg` 前 7 个字符串成员、`Overrides.v` 下标完全一致（已按表内顺序固定）。
检测/噪声：无独立文件或系统改动；`ctrl_log` 只在控制程序 `stderr` 输出 JSONL（钩子库内部不编译本段）。字段表与默认值本身不产生遥测，随配置加载流程（`build_config`）触发。

### 5. JSON 词法解析：字符串、UTF-8 码点、数值与值跳过

本段实现 RFC 8259 子集的纯内存解析原语 `skip_ws`、`hex4`、`jstr`、`skip_num` 与 `skip_val`。`jstr` 支持 `out=NULL` 的“只校验不解码”模式供未知字段使用；已知字段值解码到调用方缓冲并拒绝超长，拒绝未闭合字符串、原始控制字符、未知转义与孤立代理项（`\u` 仅接受 BMP 非代理区码点并编码为 UTF-8；路径类配置也可直接写 UTF-8 字符）。`skip_val` 递归深度限制 32，严格按十进制文法检查数值，不接受 `NaN`/`Infinity` 或前导零。

```c
// ldso_preload_lab.c 第 5/16 段：JSON 词法与值跳过解析器
// skip_ws：就地推进游标跳过 RFC 8259 允许的四种空白（空格、Tab、CR、LF）；不跳过其他控制字符。
static void skip_ws(const char **p) {
    while (**p == ' ' || **p == '\t' || **p == '\r' || **p == '\n') ++(*p);
}

// hex4：读取游标处恰好 4 位十六进制字符并写入 *out；不足 4 位或含非十六进制字符返回 0（游标不推进到结果），成功返回 1。
static int hex4(const char **p, unsigned int *out) {
    unsigned int v = 0;
    const char *q = *p;
    for (int i = 0; i < 4; ++i) {
        unsigned char c = (unsigned char)q[i];
        if (c == '\0') return 0;                 // 遇到 NUL 表示输入提前结束
        int d = (c >= '0' && c <= '9') ? (int)(c - '0') :
                (c >= 'a' && c <= 'f') ? (int)(c - 'a' + 10) :
                (c >= 'A' && c <= 'F') ? (int)(c - 'A' + 10) : -1;
        if (d < 0) return 0;
        v = (v << 4) | (unsigned int)d;
    }
    *p = q + 4; *out = v;                        // 四位全部有效后才推进游标并写出结果
    return 1;
}

// jstr：解析 JSON 字符串字面量（含首尾双引号）；out!=NULL 时把解码字节写入 out[cap]，out==NULL 时只校验语法不写出。
// 成功返回 1 且游标停在闭合引号之后；未闭合、控制字符、坏转义、孤立代理或输出超长返回 0。
static int jstr(const char **p, char *out, size_t cap) {
    if (**p != '"') return 0;                    // 首字符必须是双引号
    ++(*p);
    size_t w = 0;
    for (;;) {
        unsigned char c = (unsigned char)**p;
        if (c == '\0') return 0;                 // 闭合引号前遇到字符串结尾：未闭合非法
        ++(*p);
        if (c == '"') {                          // 正常闭合：仅在解码模式下补结尾 NUL
            if (out) { if (w >= cap) return 0; out[w] = '\0'; }
            return 1;
        }
        unsigned char bytes[4];
        size_t nb = 0;
        if (c == '\\') {                         // 反斜杠转义序列
            unsigned char e = (unsigned char)**p;
            if (!e) return 0;                    // 转义符后无字符
            ++(*p);
            if (e == '"' || e == '\\' || e == '/') { bytes[0] = e; nb = 1; }
            else if (e == 'b') { bytes[0] = '\b'; nb = 1; }
            else if (e == 'f') { bytes[0] = '\f'; nb = 1; }
            else if (e == 'n') { bytes[0] = '\n'; nb = 1; }
            else if (e == 'r') { bytes[0] = '\r'; nb = 1; }
            else if (e == 't') { bytes[0] = '\t'; nb = 1; }
            else if (e == 'u') {
                unsigned int cp = 0;
                if (!hex4(p, &cp)) return 0;
                if (cp >= 0xD800 && cp <= 0xDFFF) return 0;  // 代理区码点（含孤立半代理）按本卡严格子集拒绝
                if (cp <= 0x7F) { bytes[0] = (unsigned char)cp; nb = 1; }
                else if (cp <= 0x7FF) { bytes[0] = (unsigned char)(0xC0 | (cp >> 6)); bytes[1] = (unsigned char)(0x80 | (cp & 0x3F)); nb = 2; }
                else { bytes[0] = (unsigned char)(0xE0 | (cp >> 12)); bytes[1] = (unsigned char)(0x80 | ((cp >> 6) & 0x3F)); bytes[2] = (unsigned char)(0x80 | (cp & 0x3F)); nb = 3; }
            } else return 0;                     // \a、\v、\x 等均为非法 JSON 转义
        } else {
            if (c < 0x20) return 0;              // 字符串内不允许原始控制字符（必须写成 \u00XX 或 \n 等转义）
            bytes[0] = c; nb = 1;                // 普通 ASCII 或 UTF-8 字节原样保留
        }
        if (out) {                               // 解码模式：写入前预留 nb 字节与结尾 NUL 的空间
            if (w + nb >= cap) return 0;
            memcpy(out + w, bytes, nb);
        }
        w += nb;                                 // 统计解码后字节偏移（跳过模式同样累加以检测一致性）
    }
}

// skip_num：按 RFC 8259 校验十进制数文法 -?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?；返回 1 表示合法并前移游标，否则 0。
static int skip_num(const char **p) {
    const char *s = *p;
    if (*s == '-') ++s;                          // 可选负号；后必须紧跟整数部分数字
    if (*s == '0') ++s;                          // 整数 0 不能跟其他数字（禁前导零）
    else { if (*s < '1' || *s > '9') return 0; while (*s >= '0' && *s <= '9') ++s; }
    if (*s == '.') { ++s; if (*s < '0' || *s > '9') return 0; while (*s >= '0' && *s <= '9') ++s; }  // 小数点后至少一位
    if (*s == 'e' || *s == 'E') { ++s; if (*s == '+' || *s == '-') ++s; if (*s < '0' || *s > '9') return 0; while (*s >= '0' && *s <= '9') ++s; }
    *p = s;
    return 1;
}

// skip_val：完整校验游标处任意 JSON 值并推进游标；depth 为嵌套深度（>32 拒绝），成功返回 1，语法错误或超深返回 0。
static int skip_val(const char **p, int depth) {
    if (depth > 32) return 0;                    // 限制嵌套深度，防恶意深嵌套数组/对象耗尽栈
    skip_ws(p);
    char ch = **p;
    if (ch == '"') return jstr(p, NULL, 0);      // 字符串：out=NULL 走纯语法校验分支
    if (ch == '{') {
        ++(*p); skip_ws(p);
        if (**p == '}') { ++(*p); return 1; }    // 空对象 {}
        for (;;) {
            skip_ws(p);
            if (!jstr(p, NULL, 0)) return 0;     // 对象键必须是字符串
            skip_ws(p);
            if (**p != ':') return 0;            // 键值之间必须有冒号
            ++(*p);
            if (!skip_val(p, depth + 1)) return 0;
            skip_ws(p);
            if (**p == ',') { ++(*p); continue; }
            if (**p == '}') { ++(*p); return 1; }
            return 0;                            // 逗号/右花括号之外或尾随逗号均拒绝
        }
    }
    if (ch == '[') {
        ++(*p); skip_ws(p);
        if (**p == ']') { ++(*p); return 1; }    // 空数组 []
        for (;;) {
            if (!skip_val(p, depth + 1)) return 0;
            skip_ws(p);
            if (**p == ',') { ++(*p); continue; }
            if (**p == ']') { ++(*p); return 1; }
            return 0;
        }
    }
    if (!strncmp(*p, "true", 4))  { *p += 4; return 1; }  // 三个合法字面量（长度固定，strncmp 遇 NUL 安全停止）
    if (!strncmp(*p, "false", 5)) { *p += 5; return 1; }
    if (!strncmp(*p, "null", 4))  { *p += 4; return 1; }
    return skip_num(p);                          // 其余情况尝试数值文法（NaN/Infinity/前导+ 会被 skip_num 拒绝）
}
```

条件：见卡头前提；输入文本已由 `read_small_file` 保证含结尾 NUL 且无内嵌 NUL（否则 `jstr`/`skip_num` 的 NUL 终止逻辑不适用），编码要求 UTF-8；本段纯内存操作，不读文件、不改全局状态。
检测/噪声：无独立系统行为，随配置加载（`parse_json_obj`）触发；所有非法 JSON 分支只返回 0，由上层统一归类退出码 3（`E_JSON`），不会把未初始化字段带入后续合并。

### 6. 配置文件读取、严格对象解析与默认初始化

本段实现通用小文件读取 `read_small_file`（拒绝内嵌 NUL 与超上限，返回 1 已读、0 文件不存在、负 errno 表示失败）、`find_field_idx` 与 `parse_json_obj`（只提取顶层对象中属于 `FIELDS` 的字符串字段，拒绝重复键、已知字段非字符串、尾随垃圾；未知字段做完整语法校验后忽略并只记键名 WARN）。`init_defaults` 用编译宏填充四层合并的最底层默认值。

```c
// ldso_preload_lab.c 第 6/16 段：配置文件读取与严格 JSON 对象解析
// read_small_file：读取 path 到调用方 buf（调用方保证容量 >= cap+1），最多 cap 字节；*out_len 返回实际字节数并补 NUL。
// 返回 1 成功读取（空文件也返回 1，交由上层判空）；文件不存在返回 0；其他失败返回 -errno，过大返回 -EFBIG，含内嵌 NUL 返回 -EINVAL。
static int read_small_file(const char *path, char *buf, size_t cap, size_t *out_len) {
    int fd = open(path, O_RDONLY | O_CLOEXEC);   // 只读打开；普通 open 在控制器进程无预加载时直达 libc
    if (fd < 0) return errno == ENOENT ? 0 : -errno;
    size_t total = 0;
    for (;;) {
        char tmp[8192];
        ssize_t n = read(fd, tmp, sizeof(tmp));  // 分块读取并用内存拷贝装入目标缓冲，防一次大分配
        if (n < 0 && errno == EINTR) continue;   // 被信号中断的系统调用按惯例重试
        if (n < 0) { int e = errno; close(fd); return -e; }
        if (n == 0) break;                       // EOF：正常结束
        if (memchr(tmp, '\0', (size_t)n) != NULL) { close(fd); return -EINVAL; }  // 文本配置不允许内嵌 NUL 截断
        if (total + (size_t)n > cap) { close(fd); return -EFBIG; }                // 超过调用方上限即拒绝
        memcpy(buf + total, tmp, (size_t)n);
        total += (size_t)n;
    }
    close(fd);
    buf[total] = '\0';                           // 补 NUL 供字符串解析器使用
    *out_len = total;
    return 1;
}

// find_field_idx：在 FIELDS 表中按 JSON 字段名精确查找下标；找不到（未知字段）返回 -1。
static int find_field_idx(const char *key) {
    for (size_t i = 0; i < FIELD_COUNT; ++i)
        if (!strcmp(FIELDS[i].json, key)) return (int)i;
    return -1;
}

// parse_json_obj：解析顶层 JSON 对象并把已知字符串字段写入 Cfg；输入 text 以 NUL 结尾，输出更新 c，失败填写 e 并返回退出码 3 或 1。
int parse_json_obj(const char *text, Cfg *c, Err *e) {
    const unsigned char *u = (const unsigned char *)text;
    if (u[0] == 0xEF && u[1] == 0xBB && u[2] == 0xBF)  // UTF-8 BOM 显式拒绝（D02：无 BOM）
        return err_set(e, 3, "E_JSON", "JSON must not contain UTF-8 BOM");
    char seen[64][128];                          // 记录顶层已见键名以检测重复键（最多 64 个顶层键）
    size_t nseen = 0;
    const char *p = text;
    skip_ws(&p);
    if (*p++ != '{') return err_set(e, 3, "E_JSON", "JSON root must be an object");
    skip_ws(&p);
    if (*p == '}') {                             // 空对象 {} 也须检查其后无尾随垃圾
        ++p; skip_ws(&p);
        return *p ? err_set(e, 3, "E_JSON", "trailing content after JSON object") : 0;
    }
    for (;;) {
        char key[128], val[PATH_MAX];
        skip_ws(&p);
        if (nseen >= 64 || !jstr(&p, key, sizeof(key)))
            return err_set(e, 3, "E_JSON", "invalid key or too many top-level keys");
        for (size_t k = 0; k < nseen; ++k)       // 线性比对已见键：发现同名键即按重复键拒绝
            if (!strcmp(seen[k], key)) return err_set(e, 3, "E_JSON", "duplicate JSON key");
        str_copy(seen[nseen++], 128, key);       // key 容量已保证 <128，拷贝不会失败
        skip_ws(&p);
        if (*p != ':') return err_set(e, 3, "E_JSON", "expected colon after key");
        ++p; skip_ws(&p);
        int fi = find_field_idx(key);
        if (fi >= 0) {
            if (*p != '"')                       // 已知字段类型必须是字符串：数字/布尔/对象/null 均归 E_VERIFY(3)
                return err_set(e, 3, "E_VERIFY", "known JSON field value must be string");
            if (!jstr(&p, val, sizeof(val)))
                return err_set(e, 3, "E_JSON", "invalid or overlong JSON string value");
            if (strlen(val) >= FIELDS[fi].cap)   // 字段自身缓冲容量限制（如 symbol 最长 63、log_level 最长 15）
                return err_set(e, 1, "E_ARG", "JSON string field exceeds field length limit");
            memcpy((char *)c + FIELDS[fi].off, val, strlen(val) + 1);  // 按表偏移写入对应 Cfg 成员
        } else {
            if (!skip_val(&p, 0))                // 未知字段只校验语法并忽略，不读取其内容
                return err_set(e, 3, "E_JSON", "invalid unknown JSON field value");
            ctrl_log("WARN", "config.unknown_field", 0, key, NULL);  // 只打印键名，绝不打印字段值
        }
        skip_ws(&p);
        if (*p == ',') { ++p; continue; }        // 逗号后进入下一轮键解析（尾随逗号会在下一轮因不是引号被拒）
        if (*p == '}') { ++p; break; }
        return err_set(e, 3, "E_JSON", "expected comma or closing brace");
    }
    skip_ws(&p);
    return *p ? err_set(e, 3, "E_JSON", "trailing content after JSON object") : 0;
}

// init_defaults：把编译期默认宏填入 Cfg 的前 7 个字符串字段并清零其余控制字段；供四层合并作为最底层。
static void init_defaults(Cfg *c) {
    const char *defs[7] = {CSKF_LIB_PATH_DEFAULT, CSKF_TEST_PROGRAM_DEFAULT, CSKF_SYMBOL_DEFAULT,
        CSKF_PRELOAD_BACKUP_DEFAULT, CSKF_LOG_PATH_DEFAULT, CSKF_ABSENT_FLAG_DEFAULT, CSKF_LOG_LEVEL_DEFAULT};
    memset(c, 0, sizeof(*c));
    for (size_t i = 0; i < FIELD_COUNT; ++i)
        (void)str_copy((char *)c + FIELDS[i].off, FIELDS[i].cap, defs[i]);
    c->hold_ms = 800;                            // 默认保持 800 ms，给父进程足够的 /proc/<pid>/maps 采样窗口
}
```

条件：见卡头前提；`parse_json_obj` 要求输入已通过 `read_small_file` 的无 NUL 检查且为 NUL 结尾 UTF-8 文本；`seen` 数组约 8 KiB 栈空间，调用方栈余量充足。默认 JSON 配置文件路径下文件不存在时不调用本段解析器。
检测/噪声：读取配置文件只产生一次普通文件 `openat`/`read`/`close`；`config.unknown_field` 是控制端自产 WARN 日志，只含未知键名，不含其值。

### 7. 命令行解析与帮助文本

本段实现 `parse_args`：识别五个子命令/模式（`test`、`run-env`、`preload-append`、`preload-clean`、`--selftest`）、`--config`、`--log-level` 及另外 6 个字段选项、`--execute`、`--allow-bad-lib`、`--hold-ms`、`--help`，以及把分隔符 `--` 之后的全部参数原样留给 `<TEST_PROGRAM>`。缺值、空值、重复子命令或未知参数统一返回退出码 1（`E_ARG`）。`usage` 只打印本卡实际支持的参数。

```c
// ldso_preload_lab.c 第 7/16 段：命令行解析与帮助文本
// Overrides 与 ParseOut：保存解析阶段的原始指针（均指向 argv 内部，生命周期覆盖整个 main），随后再做四层合并。
typedef struct ParseOut {
    int mode, mode_set, help;                    // 目标模式、是否显式给过子命令、是否 --help
    Overrides ov;                                // 7 个字符串字段的命令行覆盖值（NULL=未指定）
    const char *config_cli;                      // --config 路径（非空表示显式指定）
    int execute, allow_bad_lib, hold_ms;         // 布尔开关与 maps 观察保持时间（默认 800 ms）
    char **extra; int extra_n;                   // `--` 之后传给 <TEST_PROGRAM> 的参数数组与个数
} ParseOut;

// take_val：宏内联取当前选项的值；缺值或空字符串时调用 err_set 并返回 1 退出码。
#define NEED_ARG() do { \
    if (i + 1 >= argc || !argv[i + 1][0]) return err_set(e, 1, "E_ARG", a); \
} while (0)

// parse_args：扫描 argv（不含 argv[0]）填充 po；返回 0 成功或 1（E_ARG）。未知选项不静默忽略，防止拼错参数后被当成默认测试运行。
static int parse_args(int argc, char **argv, ParseOut *po, Err *e) {
    memset(po, 0, sizeof(*po));
    po->mode = M_SELFTEST; po->hold_ms = 800;     // 未指定子命令时默认纯内存自检；--help 直接退出 0
    for (int i = 1; i < argc; ++i) {
        const char *a = argv[i];
        if (!strcmp(a, "--")) {                  // 分隔符之后全部作为目标程序参数，不再解析本控制器选项
            po->extra = &argv[i + 1]; po->extra_n = argc - (i + 1); break;
        }
        if (!strcmp(a, "--help")) { po->help = 1; return 0; }
        int m = -1;                              // 先把子命令名映射成枚举值，再统一检查是否重复指定模式
        if (!strcmp(a, "test")) m = M_TEST;
        else if (!strcmp(a, "run-env")) m = M_RUN_ENV;
        else if (!strcmp(a, "preload-append")) m = M_APPEND;
        else if (!strcmp(a, "preload-clean")) m = M_CLEAN;
        else if (!strcmp(a, "--selftest")) m = M_SELFTEST;
        if (m >= 0) {
            if (po->mode_set) return err_set(e, 1, "E_ARG", "multiple subcommands specified");
            po->mode = m; po->mode_set = 1; continue;
        }
        if (!strcmp(a, "--config")) { NEED_ARG(); po->config_cli = argv[++i]; continue; }
        if (!strcmp(a, "--execute")) { po->execute = 1; continue; }
        if (!strcmp(a, "--allow-bad-lib")) { po->allow_bad_lib = 1; continue; }
        if (!strcmp(a, "--hold-ms")) {
            NEED_ARG();
            char *end = NULL; errno = 0;
            long v = strtol(argv[i + 1], &end, 10);  // 严格十进制解析，end 必须指向结尾 NUL
            if (errno || !end || *end != '\0' || v < 100 || v > 10000)
                return err_set(e, 1, "E_ARG", "--hold-ms must be integer 100..10000");
            po->hold_ms = (int)v; ++i; continue;
        }
        int matched = 0;                         // 用字段表统一匹配 7 个 --field 选项，避免七段重复 if
        for (size_t k = 0; k < FIELD_COUNT; ++k) {
            if (!strcmp(a, FIELDS[k].opt)) {
                NEED_ARG();
                po->ov.v[k] = argv[i + 1]; ++i; matched = 1; break;
            }
        }
        if (!matched) {
            char m[220];
            snprintf(m, sizeof(m), "unknown argument: %.150s", a);
            return err_set(e, 1, "E_ARG", m);
        }
    }
    return 0;
}

// usage：向 stdout 输出用法与四层配置优先级说明；无输入参数与失败分支。
static void usage(void) {
    fputs("ldso preload lab (R-C2X-263, isolated VM and self-built binaries only)\n"
          "  Modes: test | run-env | preload-append | preload-clean | --selftest | --help\n"
          "  Config: --config <file> (default ./cskf.json; precedence CLI > CSKF_* env > JSON > macro)\n"
          "  Fields: --lib-path <P> --test-program <P> --symbol <S> --preload-backup <P>\n"
          "          --log-path <P> --absent-flag <P> --log-level DEBUG|INFO|WARN|ERROR\n"
          "  Flags: --execute (required for preload-append/preload-clean)\n"
          "         --allow-bad-lib (run-env: run bad library to observe ld.so preload warning)\n"
          "         --hold-ms <100..10000> (test mode post-ready hold window for maps sampling)\n"
          "         -- <args...> (extra argv passed to <TEST_PROGRAM> under run-env)\n", stdout);
}
```

条件：见卡头前提；本段只读 `argv` 字符串，`--help` 在任何其他参数解析出错之前被遇到即立即返回 0 并打印帮助；`--` 之后不再接受 `--execute` 等控制端开关。
检测/噪声：纯内存 argv 扫描与 `stdout` 文本输出；非法参数不进入任何文件写入函数，`main` 会向 `stderr` 写一条 `fatal`（`E_ARG`）后返回 1。

### 8. 路径规范化、四层配置合并与字段安全校验

本段完成 D02 四层配置合并的后半：`build_config` 依次执行「编译宏默认值 → JSON 文件层 → `CSKF_*` 环境变量层 → 命令行层」覆盖，再调 `validate_cfg` 做格式与路径冲突校验。`canon_path` 优先用 `realpath` 解析已存在路径；对尚未创建的日志/备份/标记文件退回「`getcwd` + 相对路径」拼接（拒绝 `..` 段），使路径冲突比较按绝对形式进行。`validate_cfg` 禁止日志、备份或标记路径指向 `/etc/ld.so.preload` 或互相覆盖，禁止日志/备份覆盖 `<LIB_PATH>` 自身。

```c
// ldso_preload_lab.c 第 8/16 段：路径规范化、四层合并与配置校验
// canon_path：把输入路径解析为绝对路径写 out[PATH_MAX]；must_exist=1 时要求 realpath 成功（目标必须存在），否则返回 -1。
// must_exist=0 时允许目标尚不存在：拒绝 .. 路径段后用 getcwd 拼绝对路径（防 ../ 绕过路径相等比较）；返回 0 成功、-1 失败。
static int canon_path(const char *in, char out[PATH_MAX], int must_exist) {
    if (realpath(in, out) != NULL) return 0;     // 已存在路径直接取内核解析后的真实绝对路径（同时解掉符号链接）
    if (must_exist) return -1;                   // 调用方要求存在而 realpath 失败（不存在或目录不可达）
    if (!strcmp(in, "..") || !strncmp(in, "../", 3) ||
        strstr(in, "/../") || (strlen(in) >= 3 && !strcmp(in + strlen(in) - 3, "/..")))
        return -1;                               // 对不存在目标的回退拼接拒绝 .. 段，避免规范化歧义
    if (in[0] == '/') return str_copy(out, PATH_MAX, in) == 0 ? 0 : -1;  // 已是绝对路径直接有界复制
    char cwd[PATH_MAX];
    if (!getcwd(cwd, sizeof(cwd))) return -1;    // 当前目录不可获取时无法构造绝对路径
    int n = snprintf(out, PATH_MAX, "%s/%s", cwd, in);
    return (n >= 0 && (size_t)n < PATH_MAX) ? 0 : -1;  // 超长路径拒绝
}

// valid_ident：检查字符串是否为 1–63 字符 C 标识符形态（符号名约定）；返回 1 合法、0 非法。
static int valid_ident(const char *s) {
    if (!(*s == '_' || isalpha((unsigned char)*s))) return 0;  // 首字符必须是字母或下划线
    for (const unsigned char *p = (const unsigned char *)s + 1; *p; ++p)
        if (!(*p == '_' || isalnum(*p))) return 0;              // 后续只允许字母、数字或下划线（非空字符）
    return strlen(s) <= 63;
}

// validate_cfg：校验合并后的字段并设置全局日志阈值 g_ctrl_level；失败填 Err 并返回 1（E_ARG），成功返回 0。
static int validate_cfg(Cfg *c, Err *e) {
    for (size_t i = 0; i < FIELD_COUNT; ++i) {
        const char *s = (const char *)((const char *)c + FIELDS[i].off);  // 各字符串字段起始地址
        if (!*s || strchr(s, '\r') || strchr(s, '\n'))
            return err_set(e, 1, "E_ARG", "config string fields must be non-empty without CR/LF");
    }
    for (const unsigned char *p = (const unsigned char *)c->lib_path; *p; ++p)
        if (isspace(*p) || *p == ':') return err_set(e, 1, "E_ARG", "lib_path must not contain whitespace or colon");
    if (!valid_ident(c->symbol)) return err_set(e, 1, "E_ARG", "symbol must match ^[A-Za-z_][A-Za-z0-9_]{0,63}$");
    int lv = level_num(c->log_level);
    if (lv < 0) return err_set(e, 1, "E_ARG", "log_level must be DEBUG, INFO, WARN or ERROR");
    if (c->hold_ms < 100 || c->hold_ms > 10000)
        return err_set(e, 1, "E_ARG", "hold_ms must be within 100..10000");
    g_ctrl_level = lv;                           // 校验通过后再更新日志过滤阈值，避免配置报错被错误阈值吞掉

    char l_lib[PATH_MAX], l_bak[PATH_MAX], l_log[PATH_MAX], l_flag[PATH_MAX];
    if (canon_path(c->lib_path, l_lib, 0) || canon_path(c->preload_backup, l_bak, 0) ||
        canon_path(c->log_path, l_log, 0) || canon_path(c->absent_flag, l_flag, 0))
        return err_set(e, 1, "E_ARG", "unable to canonicalize config paths (avoid .. in non-existing paths)");
    // 关键防呆：任何写入型路径都不得指向 /etc/ld.so.preload，否则日志或备份会把系统预加载配置写坏
    if (!strcmp(l_bak, PRELOAD_CFG_PATH) || !strcmp(l_log, PRELOAD_CFG_PATH) || !strcmp(l_flag, PRELOAD_CFG_PATH))
        return err_set(e, 1, "E_ARG", "log/backup/absent_flag must not point to /etc/ld.so.preload");
    if (!strcmp(l_bak, l_log) || !strcmp(l_bak, l_flag) || !strcmp(l_log, l_flag))
        return err_set(e, 1, "E_ARG", "preload_backup, log_path and absent_flag must be pairwise distinct");
    if (!strcmp(l_lib, l_log) || !strcmp(l_lib, l_bak) || !strcmp(l_lib, l_flag))
        return err_set(e, 1, "E_ARG", "lib_path must not collide with log/backup/absent_flag paths");
    return 0;
}

// build_config：执行 D02 四层合并（编译宏 > JSON > CSKF_* 环境变量 > 命令行 的逆向覆盖顺序）并校验；返回 0 或 D02 退出码 1–4。
static int build_config(const ParseOut *po, Cfg *c, Err *e) {
    init_defaults(c);                            // 第 4 层：先用编译期宏填底
    const char *envc = getenv("CSKF_CONFIG");
    const char *cp = po->config_cli ? po->config_cli : (envc && *envc ? envc : CSKF_CONFIG_DEFAULT);
    if (str_copy(c->config_path, sizeof(c->config_path), cp) != 0)
        return err_set(e, 1, "E_ARG", "config file path too long");
    c->config_explicit = (po->config_cli != NULL || (envc && *envc)) ? 1 : 0;  // CLI 或环境变量任一显式给出即视为显式配置

    static char jbuf[MAX_JSON_BYTES + 1];        // 1 MiB 缓冲放静态存储区，避免占用主线程栈
    size_t jlen = 0;
    int rr = read_small_file(c->config_path, jbuf, MAX_JSON_BYTES, &jlen);
    int loaded = 0;
    if (rr == 1) {                               // 第 3 层：JSON 文件层（读取成功才合并；空文件会被 parse_json_obj 判 E_JSON）
        loaded = 1;
        int pr = parse_json_obj(jbuf, c, e);
        if (pr != 0) return pr;
    } else if (rr == 0) {                        // ENOENT：显式指定按 D02 退出 1；默认路径不存在只记 WARN 并跳过文件层
        if (c->config_explicit) return err_set(e, 1, "E_ARG", "explicit --config/CSKF_CONFIG not found");
        ctrl_log("WARN", "config.default_missing", 0, "default config missing; defaults used", NULL);
    } else {                                     // 其他读取失败按 errno 分类：权限 4、过大/NUL 3、其余 I/O 2
        int be = -rr;
        if (be == EACCES || be == EPERM) return err_set(e, 4, "E_PERM", "config read permission denied");
        if (be == EFBIG || be == EINVAL) return err_set(e, 3, "E_JSON", "config too large or contains NUL byte");
        return err_set(e, 2, "E_INTERNAL", "config file read failed");
    }

    for (size_t i = 0; i < FIELD_COUNT; ++i) {   // 第 2 层：非空 CSKF_* 环境变量覆盖 JSON/默认值
        const char *ev = getenv(FIELDS[i].env);
        if (ev && *ev && str_copy((char *)c + FIELDS[i].off, FIELDS[i].cap, ev) != 0)
            return err_set(e, 1, "E_ARG", "environment override exceeds field length limit");
    }
    for (size_t i = 0; i < FIELD_COUNT; ++i) {   // 第 1 层：命令行显式字段最后覆盖所有下层
        if (po->ov.v[i] && str_copy((char *)c + FIELDS[i].off, FIELDS[i].cap, po->ov.v[i]) != 0)
            return err_set(e, 1, "E_ARG", "command-line field exceeds field length limit");
    }
    c->execute = po->execute;                    // 布尔与数值专有开关不属于 D02 四字符串表，单独落到 Cfg
    c->allow_bad_lib = po->allow_bad_lib;
    c->hold_ms = po->hold_ms;
    int vr = validate_cfg(c, e);
    if (vr) return vr;                           // 校验失败已填 Err，不进入动作阶段
    char m[220];
    snprintf(m, sizeof(m), "config loaded: log_level=%s json_loaded=%d hold_ms=%d", c->log_level, loaded, c->hold_ms);
    ctrl_log("INFO", "config.loaded", 0, m, NULL);
    return 0;
}
```

条件：见卡头前提；本段只做配置读取与路径字符串运算（`realpath` 对已存在路径做文件系统元数据解析，不打开文件内容）；`--selftest` 调用 `validate_cfg` 使用 `must_exist=0`，因此即使 `<LIB_PATH>` 编译产物尚未放到配置指定位置也能离线自检。
检测/噪声：配置文件读取在 auditd `openat`（若配了路径规则）中可见；`config.loaded`/`config.default_missing`/`config.unknown_field` 为控制端 `stderr` 自产日志。若 `log_level` 配成 `ERROR`，`config.loaded`（INFO）按 D02 阈值规则被过滤而不输出。

### 9. ELF64 预检、全局可读权限检查与 `ld.so.preload` 条目匹配

本段提供方式二的静态预检与纯文本匹配工具：`check_elf_file` 读取 `Elf64_Ehdr`（64 字节 ELF 头）并用 `check_elf_hdr` 核对魔数、`ELFCLASS64`、小端、`ET_DYN` 与 `EM_X86_64`；`check_world_read_exec` 逐级检查 `.so` 文件 `o+r` 与所有祖先目录 `o+x`，防止 root 自测能读、普通用户加载时报 `Permission denied`。`preload_lists_path` 判断空白分隔列表中是否有**完整等于** `<LIB_PATH>` 的 token（不做子串误匹配），`preload_only_lib` 用于清理前确认文件里除本实验库外没有其它条目。

```c
// ldso_preload_lab.c 第 9/16 段：ELF 预检与 preload 文本条目工具
// check_elf_hdr：纯内存校验 64 位小端 x86-64 ET_DYN ELF 头；输入 h（至少 sizeof(Elf64_Ehdr) 字节），返回 0 合法或负原因码。
static int check_elf_hdr(const Elf64_Ehdr *h) {
    if (memcmp(h->e_ident, ELFMAG, SELFMAG) != 0) return -1;        // 不是 ELF 魔数（例如脚本或静态归档 ar 头）
    if (h->e_ident[EI_CLASS] != ELFCLASS64 || h->e_ident[EI_DATA] != ELFDATA2LSB) return -1;  // 32 位 ELFCLASS32 在此被拒
    if (h->e_type != ET_DYN) return -2;                             // ET_EXEC 静态/非 PIE 可执行文件不能当 .so 预加载
    if (h->e_machine != EM_X86_64) return -3;                       // EM_386 等其它架构与 x86_64 动态链接器不匹配
    return 0;
}

// check_elf_file：打开 path 读取 ELF 头并调用 check_elf_hdr；返回 0 合法或 D02 退出码 1/2/3/4（失败填 Err）。
static int check_elf_file(const char *path, Err *e) {
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);  // 调用方传入已 realpath 的路径，O_NOFOLLOW 防检查后换链
    if (fd < 0) {
        int er = errno;
        if (er == ENOENT || er == ENOTDIR) return err_set(e, 1, "E_NOT_FOUND", "lib_path not found before preload");
        if (er == EACCES || er == EPERM) return err_set(e, 4, "E_PERM", "lib_path open denied (EACCES/EPERM)");
        return err_set(e, 2, "E_INTERNAL", "lib_path open failed");
    }
    Elf64_Ehdr h;
    size_t got = 0;
    while (got < sizeof(h)) {                    // 循环读满固定 64 字节 ELF 头，处理短读与 EINTR
        ssize_t n = read(fd, (char *)&h + got, sizeof(h) - got);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) break;
        got += (size_t)n;
    }
    close(fd);
    if (got != sizeof(h)) return err_set(e, 3, "E_VERIFY", "lib_path smaller than Elf64_Ehdr (not an ELF shared library)");
    int cr = check_elf_hdr(&h);
    if (cr == -1) return err_set(e, 3, "E_VERIFY", "ELF magic/class mismatch: expect ELF64 LSB (ELFCLASS32 causes cannot be preloaded)");
    if (cr == -2) return err_set(e, 3, "E_VERIFY", "ELF e_type is not ET_DYN shared object");
    if (cr == -3) return err_set(e, 3, "E_VERIFY", "ELF machine is not EM_X86_64 (wrong architecture)");
    return 0;
}

// check_world_read_exec：检查 .so 本身 o+r 且各级父目录 o+x；输入绝对路径 lib_abs，返回 1 全部普通用户可读可遍历，否则 0。
static int check_world_read_exec(const char *lib_abs) {
    struct stat st;
    if (stat(lib_abs, &st) != 0 || !(st.st_mode & S_IROTH)) return 0;  // 文件本身需 other 读位（0644/0755 等）
    char part[PATH_MAX];
    if (str_copy(part, sizeof(part), lib_abs) != 0) return 0;
    for (char *p = part + 1; *p; ++p) {          // 从根目录逐级扫描到每个中间 '/'，检查前缀目录权限
        if (*p != '/') continue;
        *p = '\0';                               // 临时截断出目录前缀（part 为本地副本，不改原字符串）
        int ok = (stat(part, &st) == 0 && S_ISDIR(st.st_mode) && (st.st_mode & S_IXOTH));
        *p = '/';                                // 立即恢复原字符
        if (!ok) return 0;                       // 例如 /root 目录通常 0700，普通用户无法进入，会导致全局 preload 失败
    }
    return 1;
}

// preload_lists_path：判断空白分隔列表 text 中是否存在一个完整 token 等于 lib_abs；返回 1 存在、0 不存在。
static int preload_lists_path(const char *text, const char *lib_abs) {
    size_t nl = strlen(lib_abs);
    const char *p = text;
    while (*p) {
        while (*p && isspace((unsigned char)*p)) ++p;  // 跳过空格、Tab、CR、LF 等全部空白分隔符
        const char *start = p;
        while (*p && !isspace((unsigned char)*p)) ++p; // 取下一个完整 token（不支持含空白的路径）
        size_t tl = (size_t)(p - start);
        if (tl == nl && strncmp(start, lib_abs, nl) == 0) return 1;  // 必须整 token 相等，避免 /a.so 误配 /a.so.bak
    }
    return 0;
}

// preload_only_lib：检查非空文本中的全部 token 都等于 lib_abs（且至少有一个 token）；用于清理时防止误删他人追加的条目。
static int preload_only_lib(const char *text, const char *lib_abs) {
    size_t nl = strlen(lib_abs), count = 0;
    const char *p = text;
    while (*p) {
        while (*p && isspace((unsigned char)*p)) ++p;
        const char *start = p;
        while (*p && !isspace((unsigned char)*p)) ++p;
        size_t tl = (size_t)(p - start);
        if (tl == 0) break;
        if (tl != nl || strncmp(start, lib_abs, nl) != 0) return 0;  // 遇到任何其它路径立即判定含外部条目
        ++count;
    }
    return count > 0;                              // 空文件返回 0（调用方单独按空文件处理）
}
```

条件：见卡头前提；`check_elf_file` 只做 64 字节文件头静态解析，不执行 `ldd` 或 `dlopen`（避免运行不可信库代码），不能替代完整动态依赖检查——若 `.so` 依赖的其它库缺失，加载器仍会报 `cannot be preloaded` 或依赖解析失败，这类运行期问题由 `run-env` 的 stderr/maps 联合观测覆盖。
检测/噪声：只读打开 `<LIB_PATH>` 与 `stat` 各级目录，可能产生普通 `openat`/`newfstatat` 审计事件，但不写文件、不加载库；预检失败在写 `/etc/ld.so.preload` 之前退出，不会把系统置于报错状态。

### 10. `/proc/<pid>/maps` 解析与外部工具子进程执行

本段实现两个共用系统辅助：`maps_has_lib` 读取 `/proc/<pid>/maps`（`pid<=0` 时读 `/proc/self/maps`），跳过每行五个元数据字段后精确比较映射文件路径，兼容映射文件被删除后的 ` (deleted)` 后缀并返回 1（命中）/0（未命中）/-1（读取失败）；`run_tool` 用 `fork`+`execvp`+`waitpid` 执行外部命令（`cp -a` 或 `ldconfig`），对 `ldconfig` 额外回退 `/sbin/ldconfig`、`/usr/sbin/ldconfig` 以应对非登录 root shell 缺少 `sbin` PATH 的情况，返回子进程退出码或 126/127（exec 失败）。

```c
// ldso_preload_lab.c 第 10/16 段：maps 解析与外部工具子进程执行
// maps_has_lib：在目标 pid（pid<=0 表示自身）的 maps 文件中查找路径等于 lib_abs 的文件映射行。
// 返回 1 找到（含 (deleted) 后缀匹配）、0 文件可读但未找到、-1 文件打开失败（权限/ptrace 限制或进程已退出释放 mm）。
static int maps_has_lib(const char *lib_abs, pid_t pid) {
    char mpath[64];
    if (pid <= 0) (void)str_copy(mpath, sizeof(mpath), "/proc/self/maps");
    else (void)snprintf(mpath, sizeof(mpath), "/proc/%ld/maps", (long)pid);
    FILE *fp = fopen(mpath, "re");               // 只读打开 proc maps；"e" 让 glibc 设置 FD_CLOEXEC
    if (!fp) return -1;                          // 进程已退出成僵尸（mm 已释放）或跨 uid 受 ptrace_scope 限制时可能打不开
    size_t nl = strlen(lib_abs);
    int found = 0;
    char line[PATH_MAX + 256];
    while (fgets(line, sizeof(line), fp)) {      // 逐行扫描映射段（一个 .so 常对应 r--/r-x/rw- 多行同路径）
        char *s = line;
        int fields_ok = 1;
        for (int k = 0; k < 5; ++k) {            // 跳过 5 列：起止地址、权限 rwxp、文件偏移、主:次设备号、inode
            while (*s == ' ') ++s;
            if (*s == '\0' || *s == '\n') { fields_ok = 0; break; }
            while (*s && *s != ' ' && *s != '\n') ++s;
        }
        if (!fields_ok) continue;                // 匿名映射在 inode 列后无路径，但字段不足时跳过即可
        while (*s == ' ') ++s;                   // 跳过 inode 与路径之间的对齐空格，s 指向路径起点
        size_t len = strlen(s);
        while (len > 0 && (s[len - 1] == '\n' || s[len - 1] == '\r')) --len;  // 去掉行尾换行长度
        s[len] = '\0';                           // 把换行位置改写成 NUL，保证后续 strcmp 比较干净结尾的路径串
        if ((len == nl && strncmp(s, lib_abs, nl) == 0) ||
            (len == nl + 10 && strncmp(s, lib_abs, nl) == 0 && strcmp(s + nl, " (deleted)") == 0)) {
            found = 1;                           // 找到精确路径（含加载后被 unlink 的 deleted 映射）
            break;                               // 命中一行即可证明映射存在，无需继续读完所有 VMA
        }
    }
    fclose(fp);
    return found;
}

// run_tool：fork 执行 argv 指定的外部程序并等待结束；返回子进程正常退出码（0..255），exec 权限失败 126、找不到 127，fork/wait 失败返回 -1。
static int run_tool(char *const argv[]) {
    pid_t pid = fork();
    if (pid < 0) return -1;                      // 进程数上限或内存不足导致 fork 失败
    if (pid == 0) {                              // 子进程：只 exec 外部系统工具，不执行任何目标测试代码
        execvp(argv[0], argv);                   // 优先按 PATH 查找（如 /usr/bin/cp、/usr/sbin/ldconfig）
        if (!strcmp(argv[0], "ldconfig")) {      // 非登录 shell 下 PATH 常缺 /sbin，显式回退常见绝对路径
            execv("/sbin/ldconfig", argv);
            execv("/usr/sbin/ldconfig", argv);
        } else if (!strcmp(argv[0], "cp")) {
            execv("/bin/cp", argv);              // cp 的标准回退路径（ usrmerge 系统为同 inode 链接）
        }
        int er = errno;                          // 三次 exec 都失败：保留最后的 errno 区分子进程退出码
        _exit(er == EACCES || er == EPERM ? 126 : 127);  // 126 归权限错误，127 归命令不存在（父进程据此刻画失败）
    }
    int st = 0;
    for (;;) {                                   // waitpid 处理 EINTR 直到回收本工具子进程
        pid_t w = waitpid(pid, &st, 0);
        if (w < 0 && errno == EINTR) continue;
        if (w < 0) return -1;
        break;
    }
    if (WIFEXITED(st)) return WEXITSTATUS(st);
    if (WIFSIGNALED(st)) return 128 + WTERMSIG(st);  // 被信号杀死返回 128+sig，非 0 使调用方按失败处理
    return 2;                                    // 理论兜底分支（无 WSTOPPED 选项不会以停止态返回）
}

// run_ldconfig：无参封装调用 run_tool 执行系统 ldconfig；返回 0 成功、非 0 为 ldconfig 退出码或 -1（fork/wait 失败）。
static int run_ldconfig(void) {
    char *args[] = {"ldconfig", NULL};           // argv[0] 固定为 ldconfig；不调用 popen/system 避免 shell 拼接注入
    return run_tool(args);
}
```

条件：见卡头前提；读取**其他进程** `/proc/<pid>/maps` 受内核 `ptrace` 访问检查、`dumpable` 属性、`kernel.yama.ptrace_scope` 与挂载 `hidepid` 限制（跨 uid 常返回 EACCES，此时返回 -1 并在 `run-env` 中按未确认映射处理）；`run_tool` 只接收程序内写死的参数数组，路径参数作为独立 argv 元素传给 `execvp`/`execv`，不经过 `/bin/sh -c`，无 shell 元字符注入面。
检测/噪声：外部 `cp -a` 与 `ldconfig` 会产生独立的子进程 `execve`（auditd `EXECVE`、`sched_process_exec`、EDR 进程创建遥测可见 `cp`/`ldconfig` 命令行及父进程链）；`maps_has_lib` 是只读文件访问，不会修改目标进程内存或页保护。

### 11. 完整写、带超时读管道行与双管道排空辅助

本段是测试程序与 `run-env` 共用的阻塞/非阻塞边界 IO 辅助：`write_full` 循环处理短写与 `EINTR`；`read_pipe_line` 用 `poll` 在限定毫秒内读取一行（供父进程观察子进程 stdout 摘要行）；`drain_pipes` 用 `poll` 同时排空子进程 stdout 与 stderr 两个管道，只把 stderr 内容保存进有界缓冲（供 `cannot be preloaded` 检索），防止子进程因管道缓冲区写满而假死。所有函数都只操作调用方给定的 fd 和缓冲，不改文件系统内容。

```c
// ldso_preload_lab.c 第 11/16 段：文件与管道 IO 辅助
// err_from_errno：把 POSIX errno 映射为 Err 并返回 D02 退出码；EACCES/EPERM->4(E_PERM)，ENOENT->1(E_NOT_FOUND)，其余->2(E_INTERNAL)。
static int err_from_errno(Err *e, int er, const char *msg) {
    if (er == EACCES || er == EPERM) return err_set(e, 4, "E_PERM", msg);
    if (er == ENOENT || er == ENOTDIR) return err_set(e, 1, "E_NOT_FOUND", msg);
    return err_set(e, 2, "E_INTERNAL", msg);
}

// write_full：把 buf 的 len 字节完整写入 fd；输入 buf/len，无 stdout 输出，全部写完返回 0，遇到非 EINTR 错误或 0 写返回 -1（保留/设置 errno）。
static int write_full(int fd, const char *buf, size_t len) {
    size_t off = 0;
    while (off < len) {
        ssize_t n = write(fd, buf + off, len - off);  // 普通 write（控制器自身无预加载；测试程序若预加载则走第 3 段钩子）
        if (n < 0 && errno == EINTR) continue;        // 被信号打断且未写入字节：直接重试
        if (n < 0) return -1;                         // errno 已由 write 设置（如 EACCES/ENOSYS/EFBIG）
        if (n == 0) { errno = EIO; return -1; }       // 对非 0 长度返回 0 属异常行为，防死循环置 EIO
        off += (size_t)n;                             // 累加已写字节推进游标
    }
    return 0;
}

// read_pipe_line：在 timeout_ms 内从 fd 读到一行（\n 或 EOF）；返回 1 取得非空行（含截断行），0 立即 EOF 且无字节，-1 超时，-2 IO/poll 错误。
static int read_pipe_line(int fd, char *buf, size_t cap, long long timeout_ms) {
    long long deadline = mono_ms() + timeout_ms;     // 绝对截止时间：多次 EINTR 也不会把总等待时间无限拉长
    size_t w = 0;
    for (;;) {
        long long rem = deadline - mono_ms();
        if (rem <= 0) return -1;                     // 已到截止时刻仍未等到换行或 EOF，按超时交上层处理
        struct pollfd pf;
        pf.fd = fd; pf.events = POLLIN; pf.revents = 0;
        int pr = poll(&pf, 1, (int)rem);             // POLLIN 或有数据可读/挂断时唤醒；POLLHUP 亦由 poll 返回
        if (pr < 0) { if (errno == EINTR) continue; return -2; }
        if (pr == 0) continue;                       // 单次 poll 到期后回循环顶部重新核对绝对截止时间
        char ch = '\0';
        ssize_t n = read(fd, &ch, 1);                // 按 1 字节读不会“多读”掉后续内容，配合行上限逻辑简单可靠
        if (n < 0) { if (errno == EINTR) continue; return -2; }
        if (n == 0) {                                // EOF：子进程关闭 stdout 或退出
            if (w == 0) return 0;
            break;                                   // 已有部分内容无换行也返回部分行
        }
        if (w + 1 < cap) buf[w++] = ch;              // 缓冲满时继续吞掉行尾字符但不再写入，保证 buf 不溢出
        if (ch == '\n') break;                       // 收到完整行立即返回，父进程得以在子进程 sleep 窗口内读 maps
    }
    buf[w] = '\0';                                   // w 最大为 cap-1，写入位置始终在调用方缓冲内
    return 1;
}

// drain_pipes：同时读 out_fd 与 err_fd 直到两边 EOF 或到达 timeout_ms；stderr 内容追加到 err_buf（限长 cap-1 并 NUL 结尾），stdout 仅排空丢弃。
// 返回 0 两边均 EOF、-1 超时未排空、-2 读/poll 错误（errno 保留系统值）。
static int drain_pipes(int out_fd, int err_fd, char *err_buf, size_t err_cap, long long timeout_ms) {
    int eof_o = 0, eof_e = 0;
    size_t ew = 0;
    if (err_cap > 0) err_buf[0] = '\0';              // 一开始即保证可安全 strstr
    long long deadline = mono_ms() + timeout_ms;
    while ((!eof_o || !eof_e) && mono_ms() < deadline) {
        struct pollfd pf[2];
        pf[0].fd = out_fd; pf[0].events = POLLIN; pf[0].revents = 0;   // 数组下标 0 对应 stdout
        pf[1].fd = err_fd; pf[1].events = POLLIN; pf[1].revents = 0;   // 下标 1 对应 stderr
        int pr = poll(pf, 2, 200);                   // 200 ms 粒度轮询剩余截止时间，避免两个管道互等造成死锁
        if (pr < 0) { if (errno == EINTR) continue; return -2; }
        if (pr == 0) continue;
        for (int k = 0; k < 2; ++k) {
            if ((k == 0 && eof_o) || (k == 1 && eof_e)) continue;      // 已 EOF 的一路不再重复 read
            if (!(pf[k].revents & (POLLIN | POLLHUP | POLLERR))) continue;  // 只处理有数据或挂断的一路
            char tmp[4096];
            ssize_t n = read(pf[k].fd, tmp, sizeof(tmp));
            if (n < 0) { if (errno == EINTR) continue; return -2; }    // POLLHUP 后 read 返回剩余字节或 0
            if (n == 0) { if (k == 0) eof_o = 1; else eof_e = 1; continue; }
            if (k == 1 && err_cap > 0) {             // 仅 stderr 需要保存文本用于检索告警
                size_t room = (ew < err_cap - 1) ? (err_cap - 1 - ew) : 0;
                size_t take = (size_t)n < room ? (size_t)n : room;     // 超出 64 KiB 部分丢弃但仍从管道读走防堵塞
                memcpy(err_buf + ew, tmp, take);
                ew += take; err_buf[ew] = '\0';
            }
        }
    }
    return (eof_o && eof_e) ? 0 : -1;                // 两路均读到 EOF 才视为子进程正常关管退出
}
```

条件：见卡头前提；三个管道函数接收阻塞型管道 fd（`pipe()` 默认阻塞模式），`poll` 报告可读后再 `read` 不会无限期挂住；`err_buf` 容量由调用方保证 ≥`err_cap`。
检测/噪声：管道读不触发文件系统审计；无独立进程或文件动作，随 `run-env` 子进程观测流程触发。管道排空失败（超时）由 `run-env` 归类为退出码 2（`E_TIMEOUT`）。

### 12. 自备测试程序模式：`test`（触发钩子与观测自身）

本段实现自备动态链接测试程序 `test`：先读取辅助向量 `AT_SECURE` 与真实/有效 UID，再用 `dlsym(RTLD_DEFAULT, "<SYMBOL>")` + `dladdr` 查出 `<SYMBOL>` 当前绑定到哪个 `.so`，并用 `maps_has_lib` 检查 `/proc/self/maps`；随后在 `main` 中**显式调用 libc** `open`/`write`/`read` 对当前目录下的自备测试文件 `.cskf_ldso_io` 做 25 字节写入与回读比对，用原始显式 `write(STDOUT_FILENO, ...)` 向 stdout 打出一行 `TEST_RESULT ...` 摘要，接着 `nanosleep` 保持 `hold_ms` 毫秒供父进程读取 `/proc/<pid>/maps`。测试文件结束即 `unlink` 清理。测试返回 0 仅表示文件 IO 正常；是否被预加载由 `maps_self_hit`/`symbol_in_lib` 字段表达（因此不带 `LD_PRELOAD` 直接跑 `test` 也是正常的基线对照，退出 0）。

```c
// ldso_preload_lab.c 第 12/16 段：自备测试程序 test 模式
// run_test：在本进程内触发 open/write/read 并采集 AT_SECURE、maps 与 <SYMBOL> 符号归属；返回 0（IO 正常）或 3（IO 失败，如 ENOSYS）。
static int run_test(const Cfg *c) {
    uid_t ruid = 0, euid = 0, suid = 0;
    getresuid(&ruid, &euid, &suid);              // 读取实际/有效 UID 供判断 setuid（ruid != euid 时常触发 AT_SECURE）
    errno = 0;
    unsigned long ats = getauxval(AT_SECURE);    // 读取 ELF 辅助向量 AT_SECURE：非 0 表示动态链接器进入安全执行模式

    char lreal[PATH_MAX], sreal[PATH_MAX];
    if (canon_path(c->lib_path, lreal, 0) != 0) lreal[0] = '\0';  // 规范库路径供 maps 与 dladdr 对比
    void *sp = dlsym(RTLD_DEFAULT, c->symbol);   // 查整个进程全局符号解析结果中 <SYMBOL> 最终落在哪个定义
    Dl_info di;
    memset(&di, 0, sizeof(di));
    const char *sfile = (sp != NULL && dladdr(sp, &di) == 1) ? di.dli_fname : "";  // dladdr 给出包含该地址的 DSO 路径
    if (realpath(sfile, sreal) == NULL) (void)str_copy(sreal, sizeof(sreal), sfile);  // 已删库或特殊映射 realpath 失败时保留原串
    int maps_self = (lreal[0] ? maps_has_lib(lreal, 0) : -1);  // 在 /proc/self/maps 查 <LIB_PATH> 是否真实映射
    int sym_in_lib = (lreal[0] && sreal[0] && strcmp(lreal, sreal) == 0) ? 1 : 0;    // 1 表示 <SYMBOL> 绑定到了钩子库

    // 对固定自备文件名做真实 libc open/write/read；测试文件位于当前工作目录，O_CREAT 0600 仅属主可读写
    static const char payload[] = "CSKF_LAB_IO_0123456789AB\n";  // 固定 25 字节测试标记（非机密、非攻击载荷）
    char rbuf[64];
    memset(rbuf, 0, sizeof(rbuf));
    int fd = open(".cskf_ldso_io", O_RDWR | O_CREAT | O_TRUNC | O_CLOEXEC, (mode_t)0600);
    ssize_t wn = -1, rn = -1;
    int saved_errno = errno;
    if (fd >= 0) {
        wn = write(fd, payload, sizeof(payload) - 1);  // 显式 write：从主程序 PLT 调用，命中 LD_PRELOAD 的 write 包装
        saved_errno = (wn < 0) ? errno : 0;
        if (lseek(fd, 0, SEEK_SET) >= 0) rn = read(fd, rbuf, sizeof(rbuf));  // 回到文件头再显式 read 回读
        else saved_errno = errno;
        close(fd);                                   // close 未被本卡包装，直接关闭文件描述符
        if (rn < 0 && saved_errno == 0) saved_errno = errno;
    } else saved_errno = errno;
    int io_ok = (fd >= 0 && wn == (ssize_t)(sizeof(payload) - 1) &&
                 rn == (ssize_t)(sizeof(payload) - 1) &&
                 memcmp(rbuf, payload, sizeof(payload) - 1) == 0) ? 1 : 0;
    (void)unlink(".cskf_ldso_io");                  // 只删除本测试固定文件，不触碰任何外部指定路径

    // 摘要行用显式 write(1, ...) 直接写出而不靠 printf：既避开 stdio 内部 write 别名绕过钩子，又让 stdout 行成为父进程的观测信号
    char out[640];
    int on = snprintf(out, sizeof(out),
        "TEST_RESULT at_secure=%lu ruid=%lu euid=%lu maps_self_hit=%d symbol=%s symbol_in_lib=%d io_ok=%d io_errno=%d\n",
        ats, (unsigned long)ruid, (unsigned long)euid, maps_self, c->symbol, sym_in_lib, io_ok, saved_errno);
    if (on > 0) (void)write(STDOUT_FILENO, out, (size_t)on < sizeof(out) ? (size_t)on : sizeof(out) - 1);

    // 输出后立即保持存活 hold_ms：ld.so 早在 main 前已映射好 .so，此窗口供外部观测者稳定读到 /proc/<pid>/maps 和 <LOG_PATH>
    struct timespec req;
    req.tv_sec = c->hold_ms / 1000;
    req.tv_nsec = (long)(c->hold_ms % 100) * 1000000L;
    while (nanosleep(&req, &req) < 0 && errno == EINTR) { }  // 被信号打断时按剩余时间继续睡满窗口
    return io_ok ? 0 : 3;                            // IO 失败（例如 dlsym NULL 失败关闭产生 ENOSYS）返回 3，交由父进程归 E_VERIFY
}
```

条件：见卡头前提；以普通用户运行即可；若测试文件 `.cskf_ldso_io` 在 cwd 不可创建（例如只读目录）则 `io_ok=0` 返回 3，因此请在可写的自备实验目录下执行。若把 `test` 所在二进制做成 setuid 用于验证 `AT_SECURE`，`maps_self_hit`/`symbol_in_lib` 预期为 0（忽略预加载），但文件 IO 仍正常返回 0。
检测/噪声：进程内映射 `<LIB_PATH>` 时产生多段 `r--`/`r-x`/`rw-` VMA；显式 `open`/`read`/`write` 命中第 3 段钩子并向 `<LOG_PATH>` 写入 `hook.open`/`hook.write`/`hook.read` 三行（加上 constructor 的 `hook.init` 共四行 INFO）；若程序被 setuid/`AT_SECURE` 保护，`<LOG_PATH>` 不会新增本进程记录且 stdout 摘要显示 `at_secure=1` 与 `symbol_in_lib=0`。

### 13. 方式二追加：`preload-append`（备份/标记、防呆预检与失败回滚）

本段实现 `/etc/ld.so.preload` 的安全追加。执行顺序：要求 `--execute` 与 `geteuid()==0` → `realpath` 解析 `<LIB_PATH>` 并做 ELF64 x86-64 `ET_DYN` 与全局 `o+r`/`o+x` 检查 → 读取现有 `/etc/ld.so.preload`：若已包含 `<LIB_PATH>` 则幂等跳过不写；若原文件不存在则创建 `<ABSENT_FLAG>`（`O_EXCL` 防覆盖），存在则执行 `cp -a` 到 `<PRELOAD_BACKUP>` → 用 `O_APPEND` 追加一行绝对路径并 `fsync`。任一步失败都会撤销已建标记或从备份恢复，避免留下半截配置或悬空标记；写入被拒时退出码 4（`E_PERM`）。

```c
// ldso_preload_lab.c 第 13/16 段：方式二 preload-append
// append_preload_line：把 lib_abs 以单行追加写入 /etc/ld.so.preload；返回 0 成功或 -errno（含权限/只读文件系统/immutable 位）。
static int append_preload_line(const char *lib_abs) {
    // O_APPEND 不截断已有内容；O_NOFOLLOW 防止 /etc/ld.so.preload 被替换成指向其他文件的符号链接；新建时权限 0644 受 umask 约束
    int fd = open(PRELOAD_CFG_PATH, O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC | O_NOFOLLOW, (mode_t)0644);
    if (fd < 0) return -errno;
    char line[PATH_MAX + 2];
    int ln = snprintf(line, sizeof(line), "%s\n", lib_abs);  // 写入绝对路径加 LF（不写 CR，避免 \r 拼进库文件名）
    int rc = (ln > 0 && write_full(fd, line, (size_t)ln) == 0) ? 0 : -errno;
    if (rc == 0 && fsync(fd) != 0) rc = -errno;             // fsync 把内容刷入磁盘，确保掉电/强杀后已持久化
    if (close(fd) != 0 && rc == 0) rc = -errno;             // close 报错同样视为写入失败，由上层触发回滚
    return rc;
}

// preload_append：执行方式二预加载配置追加；输入已校验 Cfg，输出修改 /etc/ld.so.preload 及备份或标记文件；返回 D02 退出码 0/1/2/3/4。
static int preload_append(const Cfg *c, Err *e) {
    if (!c->execute) return err_set(e, 1, "E_ARG", "preload-append refuses without --execute");
    if (geteuid() != 0) return err_set(e, 4, "E_PERM", "non-root (geteuid!=0) cannot write /etc/ld.so.preload");
    char lib_abs[PATH_MAX];
    if (canon_path(c->lib_path, lib_abs, 1) != 0) return err_set(e, 1, "E_NOT_FOUND", "lib_path not found or not canonicalizable");
    for (const unsigned char *p = (const unsigned char *)lib_abs; *p; ++p)
        if (isspace(*p) || *p == ':') return err_set(e, 1, "E_ARG", "canonical lib_path contains whitespace/colon");
    int er = check_elf_file(lib_abs, e);         // 写入前先验证目标确实是 x86-64 ET_DYN，坏库绝不写进全局 preload 文件
    if (er) return er;
    if (!check_world_read_exec(lib_abs))         // root 能读不代表普通用户能读（如 /root 下 0600 文件会导致全局普通命令报错）
        return err_set(e, 3, "E_VERIFY", "lib_path or parent directory lacks o+r/o+x for non-root processes");

    static char cur[MAX_PRELOAD_BYTES + 1];      // 静态缓冲避免 64 KiB 压栈；仅在控制器进程单线程使用
    size_t clen = 0;
    int rr = read_small_file(PRELOAD_CFG_PATH, cur, MAX_PRELOAD_BYTES, &clen);
    int was_absent;
    if (rr == 1) was_absent = 0;                 // 原文件存在：稍后必须 cp -a 备份
    else if (rr == 0) { was_absent = 1; cur[0] = '\0'; }  // 原文件不存在：稍后写 <ABSENT_FLAG> 而不是备份不存在的文件
    else return err_from_errno(e, -rr, "cannot read existing /etc/ld.so.preload before backup");

    if (!was_absent && preload_lists_path(cur, lib_abs)) {
        ctrl_log("WARN", "preload.skip_duplicate", 0, "lib_path already listed in /etc/ld.so.preload; no duplicate appended", NULL);
        return 0;                                // 幂等返回：不重复追加、不新建备份，清理仍可用现有备份或人工核对
    }

    int flag_created = 0;                        // 记录本次是否新建了 <ABSENT_FLAG>，供后续失败精确撤销
    if (was_absent) {
        int ffd = open(c->absent_flag, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, (mode_t)0600);
        if (ffd < 0) {
            if (errno == EEXIST) return err_set(e, 3, "E_VERIFY", "absent_flag already exists: clean previous experiment first");
            return err_from_errno(e, errno, "cannot create absent_flag marker file");
        }
        int wrc = write_full(ffd, ABSENT_MARK_TEXT, sizeof(ABSENT_MARK_TEXT) - 1);
        int we = errno;
        close(ffd);
        if (wrc != 0) { unlink(c->absent_flag); return err_from_errno(e, we, "cannot write absent_flag content"); }
        flag_created = 1;                        // 标记落盘后才允许追加系统配置，保证崩溃后清理有据可查
    } else {
        char *cp_args[] = {"cp", "-a", "--", PRELOAD_CFG_PATH, (char *)c->preload_backup, NULL};
        int crc = run_tool(cp_args);             // cp -a 保留原 mode/owner/timestamp；子进程 argv 不经 shell
        if (crc != 0)
            return crc == 126 ? err_set(e, 4, "E_PERM", "cp -a backup denied (EACCES/EPERM)")
                              : err_set(e, 2, "E_INTERNAL", "cp -a backup of /etc/ld.so.preload failed");
        if (access(c->preload_backup, R_OK) != 0)
            return err_set(e, 2, "E_INTERNAL", "backup file missing or unreadable after cp -a; abort before append");
    }

    int arc = append_preload_line(lib_abs);
    if (arc != 0) {                              // 追加失败：立即回滚本次已做的部分修改，不把系统留在半改状态
        int rb_ok;
        if (was_absent) rb_ok = (access(PRELOAD_CFG_PATH, F_OK) != 0 || unlink(PRELOAD_CFG_PATH) == 0) ? 1 : 0;
        else { char *rb[] = {"cp", "-a", "--", (char *)c->preload_backup, PRELOAD_CFG_PATH, NULL}; rb_ok = (run_tool(rb) == 0); }
        if (flag_created && rb_ok) (void)unlink(c->absent_flag);  // 原文件已恢复不存在后同步撤掉标记
        char m[240];
        snprintf(m, sizeof(m), "append /etc/ld.so.preload failed; rollback %s; check root perms/chattr +i/SELinux", rb_ok ? "ok" : "FAILED-use-snapshot");
        return err_set(e, (-arc == EACCES || -arc == EPERM) ? 4 : 2, (-arc == EACCES || -arc == EPERM) ? "E_PERM" : "E_INTERNAL", m);
    }
    char m[260];
    snprintf(m, sizeof(m), "appended lib=%.120s was_absent=%d backup=%s", lib_abs, was_absent, was_absent ? "none(absent_flag)" : "cp-a");
    ctrl_log("INFO", "preload.appended", 0, m, NULL);
    return 0;
}
```

条件：见卡头前提；需 root（`geteuid()==0`）与 `--execute`，`<LIB_PATH>` 必须是全系统用户都能读取的 ELF64 x86-64 共享库（放在非 `noexec` 挂载点上）；调用前已完成虚拟机快照。追加生效不需要运行 `ldconfig`（`/etc/ld.so.preload` 由 `ld.so` 每次进程启动直接读取），写入后**新启动的动态链接进程**即开始加载 `<LIB_PATH>`。
检测/噪声：本段产生最强的内核与审计信号：`/etc/ld.so.preload` 的 `open(O_WRONLY|O_APPEND)`、`write` 与目录/文件 `PATH` 事件（auditd watch/`-F path=`）、`cp` 子进程 `execve`、文件内容变更（AIDE/FIM diff）以及随后每个新启动动态链接进程的 `ld.so` 映射；若写入包含不可加载路径或库缺依赖，新启动进程 stderr 普遍出现 `ERROR: ld.so: object ... cannot be preloaded`。

### 14. 方式二清理：`preload-clean`（按标记删除或还原备份、`ldconfig` 与复验）

本段实现可重复执行的回滚：无 `<ABSENT_FLAG>` 时要求 `<PRELOAD_BACKUP>` 存在并用 `cp -a` 覆盖还原；有 `<ABSENT_FLAG>` 时先核对标记正文确为 `CSKF_PRELOAD_WAS_ABSENT=1`，且当前 `/etc/ld.so.preload` 除空白外只含本实验 `<LIB_PATH>`（若混入其它条目则拒绝盲删并提示人工合并或恢复快照），然后 `unlink` 该文件。两条分支随后都运行 `ldconfig` 并重新读文件复验（备份分支额外比对内容与权限模式与备份一致）；复验全部通过后才删除 `<ABSENT_FLAG>` 与 `<PRELOAD_BACKUP>`，任一步失败保留标记/备份以便重跑或人工介入。

```c
// ldso_preload_lab.c 第 14/16 段：方式二 preload-clean
// copy_from_backup：用 cp -a 把备份文件恢复回 /etc/ld.so.preload；返回 0 成功，否则填 e 并返回 4（E_PERM）或 2（E_INTERNAL）。
static int copy_from_backup(const char *backup, Err *e) {
    char *args[] = {"cp", "-a", "--", (char *)backup, PRELOAD_CFG_PATH, NULL};
    int rc = run_tool(args);                     // cp -a 同时恢复备份里保存的原 owner/group/mode/mtime
    if (rc == 0) return 0;
    if (rc == 126) return err_set(e, 4, "E_PERM", "cp -a restore denied (check perms/immutable/MAC)");
    return err_set(e, 2, "E_INTERNAL", "cp -a restore failed; restore from VM snapshot if system unstable");
}

// preload_clean：按 <ABSENT_FLAG> 或 <PRELOAD_BACKUP> 回滚 /etc/ld.so.preload 并执行 ldconfig 复验；返回 D02 退出码 0–4。
static int preload_clean(const Cfg *c, Err *e) {
    if (!c->execute) return err_set(e, 1, "E_ARG", "preload-clean refuses without --execute");
    if (geteuid() != 0) return err_set(e, 4, "E_PERM", "non-root (geteuid!=0) cannot clean /etc/ld.so.preload");
    char lib_abs[PATH_MAX];
    if (canon_path(c->lib_path, lib_abs, 0) != 0)  // 清理时允许 .so 已被删（must_exist=0），只需字符串路径一致
        return err_set(e, 1, "E_ARG", "cannot canonicalize lib_path for cleanup comparison");

    char fb[256];
    size_t flen = 0;
    int fr = read_small_file(c->absent_flag, fb, sizeof(fb) - 1, &flen);
    if (fr < 0) return err_from_errno(e, -fr, "cannot read absent_flag file");
    int used_flag = (fr == 1);                   // 读到标记文件说明实验前 /etc/ld.so.preload 原本不存在
    if (used_flag && strcmp(fb, ABSENT_MARK_TEXT) != 0)  // 防呆：标记内容不对说明它可能是别人的文件，绝不按此删除系统文件
        return err_set(e, 3, "E_VERIFY", "absent_flag content mismatch; refusing cleanup");

    static char cur[MAX_PRELOAD_BYTES + 1], bak[MAX_PRELOAD_BYTES + 1], ver[MAX_PRELOAD_BYTES + 1];
    size_t clen = 0, blen = 0, vlen = 0;
    int rr = read_small_file(PRELOAD_CFG_PATH, cur, MAX_PRELOAD_BYTES, &clen);
    int cur_present;
    if (rr == 1) cur_present = 1;
    else if (rr == 0) cur_present = 0;           // 当前文件已经不存在（例如已手工删过一次）：清理应保持幂等可重跑
    else return err_from_errno(e, -rr, "cannot read /etc/ld.so.preload for cleanup");

    if (used_flag) {
        // 保护并发改动：只有当前文件为空或全部 token 都是本实验库时才允许 unlink，否则拒绝删除别人的配置
        int non_ws = 0;
        for (const char *q = cur; *q; ++q) if (!isspace((unsigned char)*q)) { non_ws = 1; break; }
        if (cur_present && non_ws && !preload_only_lib(cur, lib_abs))
            return err_set(e, 3, "E_VERIFY", "preload file has extra entries beyond lab lib; edit manually or restore VM snapshot");
        if (cur_present && unlink(PRELOAD_CFG_PATH) != 0)
            return err_from_errno(e, errno, "unlink newly-created /etc/ld.so.preload failed");
    } else {
        // 没有有效标记则必须走备份还原：先确认备份可读且内容本身合法（无 NUL/超大）
        int br = read_small_file(c->preload_backup, bak, MAX_PRELOAD_BYTES, &blen);
        if (br == 0) return err_set(e, 1, "E_NOT_FOUND", "preload_backup missing and no absent_flag present");
        if (br < 0) return err_from_errno(e, -br, "cannot read preload_backup before restore");
        (void)blen;
        int cr = copy_from_backup(c->preload_backup, e);  // cp -a 把备份覆盖回 /etc/ld.so.preload
        if (cr != 0) return cr;
    }

    int lrc = run_ldconfig();                     // 按清单要求清理后执行 ldconfig（刷新 /etc/ld.so.cache；不影响 preload 文件读取）
    if (lrc != 0) {                               // ldconfig 失败：保留标记与备份不删，允许直接重跑本清理命令（幂等）
        ctrl_log("ERROR", "cleanup.ldconfig_failed", 2, "ldconfig exited non-zero after preload file restore/remove", "E_INTERNAL: rerun preload-clean after fixing ldconfig");
        return err_set(e, 2, "E_INTERNAL", "ldconfig failed; preload file already processed, rerun clean or check ldconfig");
    }

    // 复验持久化结果：标记分支要求文件确实不存在；备份分支要求内容与权限模式均与备份一致
    int vr = read_small_file(PRELOAD_CFG_PATH, ver, MAX_PRELOAD_BYTES, &vlen);
    (void)vlen;
    if (used_flag) {
        if (vr != 0) return err_set(e, 3, "E_VERIFY", "post-clean verification failed: /etc/ld.so.preload still exists");
    } else {
        if (vr != 1 || strcmp(ver, bak) != 0) return err_set(e, 3, "E_VERIFY", "restored content differs from backup");
        struct stat sb, sv;
        if (stat(c->preload_backup, &sb) != 0 || stat(PRELOAD_CFG_PATH, &sv) != 0 || (sb.st_mode & 07777) != (sv.st_mode & 07777))
            return err_set(e, 3, "E_VERIFY", "restored permission mode differs from backup");
    }
    // 只有文件复验与 ldconfig 都通过才清掉辅助标记与备份，避免无凭据假报回滚成功
    if (used_flag) (void)unlink(c->absent_flag);
    (void)unlink(c->preload_backup);
    ctrl_log("INFO", "cleanup.ok", 0, "preload entry removed or backup restored, ldconfig rc=0 and file verified", NULL);
    return 0;
}
```

条件：见卡头前提；需 root 与 `--execute`。若 `<ABSENT_FLAG>` 与 `<PRELOAD_BACKUP>` 同时存在（例如之前手工混用），优先按 `<ABSENT_FLAG>` 分支处理；若发现混入其它条目而退出 3，程序**未删除任何文件**，请用 root 文本编辑器只去掉本实验那一行（或直接从虚拟机快照回滚）。清理只对回滚后**新启动**的进程恢复干净链接视图；已加载 `<LIB_PATH>` 的旧进程会继续带着该映射直到退出。
检测/噪声：产生 `/etc/ld.so.preload` 的删除或覆盖写（auditd `unlinkat`/`openat` `PATH`/`nametype=DELETE|CREATE`、FIM 变更），以及 `cp`/`ldconfig` 子进程 `execve` 与 `/etc/ld.so.cache` 更新（包管理器也会合法更新 `ld.so.cache`，故单独 `ldconfig` 事件是弱信号，应与前序 preload 变更关联）。

### 15. 方式一运行器：`run-env`（子进程 `LD_PRELOAD`、stderr 捕获与 `maps` 复核）

本段实现方式一的闭环运行：给子进程单独设置 `LD_PRELOAD=<LIB_PATH>`、`CSKF_LOG_PATH=<LOG_PATH>`（只改子进程环境，不改父 shell），exec `<TEST_PROGRAM>`（默认不加额外参数时，本卡二进制检测到 `LD_PRELOAD` 自动进 `test`；外部自备程序可在 `--` 后指定参数）。父进程先留 120 ms 装载窗口再两次采样 `/proc/<pid>/maps`，同时捕获子进程 stdout/stderr，检索 `cannot be preloaded`、`hook.log_open_failed`，并等待或回收超时子进程。判定成功（退出 0）必须同时满足：子进程退出 0、maps 命中 `<LIB_PATH>`、无预加载告警、日志路径可写；其他组合分别映射到退出码 3/4/2。

```c
// ldso_preload_lab.c 第 15/16 段：方式一 run-env 运行器
// run_env：fork 子进程注入 LD_PRELOAD 运行 <TEST_PROGRAM>，在存活窗口核对 /proc/<pid>/maps 与 stderr 告警；返回 D02 退出码 0–4。
static int run_env(const Cfg *c, const ParseOut *po, Err *e) {
    char lib_abs[PATH_MAX];
    // 默认要求 .so 存在并做 ELF 预检；--allow-bad-lib 时允许不存在/坏架构路径进入子进程以实测 cannot be preloaded 告警
    if (canon_path(c->lib_path, lib_abs, c->allow_bad_lib ? 0 : 1) != 0)
        return err_from_errno(e, errno ? errno : ENOENT, "lib_path canonicalization failed (missing or inaccessible)");
    if (!c->allow_bad_lib) { int cr = check_elf_file(lib_abs, e); if (cr) return cr; }
    // 含 '/' 的 test_program 直接查可执行权限；不含 '/' 的交给 execvp 按 PATH 查找，避免误判 cwd
    if (strchr(c->test_program, '/') != NULL && access(c->test_program, X_OK) != 0)
        return err_from_errno(e, errno, "test_program missing or not executable");

    int op[2], ep[2];                            // op：子进程 stdout 管道；ep：子进程 stderr 管道（捕获 ld.so 预加载告警）
    if (pipe(op) != 0) return err_from_errno(e, errno, "pipe(stdout) failed");
    if (pipe(ep) != 0) { int pe = errno; close(op[0]); close(op[1]); return err_from_errno(e, pe, "pipe(stderr) failed"); }
    pid_t pid = fork();
    if (pid < 0) { int fe = errno; close(op[0]); close(op[1]); close(ep[0]); close(ep[1]); return err_from_errno(e, fe, "fork failed"); }
    if (pid == 0) {                              // 子进程：重定向标准输出/错误到管道写端并设置预加载环境
        if (dup2(op[1], STDOUT_FILENO) < 0 || dup2(ep[1], STDERR_FILENO) < 0) _exit(125);
        close(op[0]); close(op[1]); close(ep[0]); close(ep[1]);  // 关闭多余管道 fd，防 EOF 延迟与 fd 泄漏
        if (setenv("LD_PRELOAD", lib_abs, 1) != 0 || setenv("CSKF_LOG_PATH", c->log_path, 1) != 0 ||
            setenv("CSKF_SYMBOL", c->symbol, 1) != 0)  // 把合并后的 <SYMBOL> 同步给本卡 test 子进程，避免 CLI/自定义 JSON 在子进程丢失
            _exit(124);                          // setenv 失败（内存不足）用特殊退出码 124 退出，不进入目标 main
        char *args[64];
        int ac = 0;
        args[ac++] = (char *)c->test_program;    // argv[0] 固定为 <TEST_PROGRAM>
        for (int k = 0; k < po->extra_n && ac < 62; ++k) args[ac++] = po->extra[k];  // `--` 后的参数逐项作为独立 argv
        args[ac] = NULL;                         // execvp 要求 NULL 结尾参数向量；po->extra 元素指向原 argv 字符串
        execvp(args[0], args);                   // 仅子进程带 LD_PRELOAD；父进程环境保持干净
        _exit(errno == EACCES || errno == EPERM ? 126 : 127);  // exec 失败：126=权限拒绝（归 E_PERM），127=找不到
    }

    close(op[1]); close(ep[1]);                  // 父进程关闭写端，之后只能读到子进程写的数据直至 EOF
    // 固定留 120 ms 给 ld.so 完成预加载映射（映射发生在 constructor/main 之前，无需等 stdout 打印）
    struct timespec t120 = {0, 120000000L};
    while (nanosleep(&t120, &t120) != 0 && errno == EINTR) { }
    int maps_hit = maps_has_lib(lib_abs, pid);   // 第一次采样 maps：1 命中、0 未命中、-1 打不开/已退出
    char ready[512];
    int rl = read_pipe_line(op[0], ready, sizeof(ready), 2000);  // 最多等 2 s 取子进程 stdout 首行（本卡 test 模式必打）
    int first_line_seen = (rl == 1) ? 1 : 0;
    if (maps_hit != 1) maps_hit = maps_has_lib(lib_abs, pid);    // 若子进程启动较慢，收到首行（仍在 hold_ms 内）再补采一次

    static char errbuf[65536];                   // 64 KiB stderr 捕获上限，超出由 drain_pipes 截断保留但继续排空
    int dr = drain_pipes(op[0], ep[0], errbuf, sizeof(errbuf), 5000);  // 排空并等子进程自然退出关管
    close(op[0]); close(ep[0]);

    int st = 0;
    pid_t w;
    do { w = waitpid(pid, &st, WNOHANG); } while (w < 0 && errno == EINTR);  // 子进程关管后通常已可立即回收
    int killed = 0;
    if (w == 0) {                                // 超时仍未退出：只终止本函数刚创建的自有测试子进程 pid，不碰任何外部进程
        (void)kill(pid, SIGKILL);
        while (waitpid(pid, &st, 0) < 0 && errno == EINTR) { }
        killed = 1;
    }
    int child_rc = (w >= 0 || killed) ? (WIFEXITED(st) ? WEXITSTATUS(st) : (WIFSIGNALED(st) ? 128 + WTERMSIG(st) : -1)) : -1;
    int preload_warn = strstr(errbuf, "cannot be preloaded") != NULL ? 1 : 0;      // 兼容带 from LD_PRELOAD 与省略 from 的写法
    int log_open_warn = strstr(errbuf, "hook.log_open_failed") != NULL ? 1 : 0;    // 库已映射但写不了 <LOG_PATH> 的降级标记

    // 汇总行输出到父进程 stdout（父进程自身无预加载），供脚本与学习者一眼对照四类观测证据
    int ok = (child_rc == 0 && maps_hit == 1 && !preload_warn && !log_open_warn && !killed) ? 1 : 0;
    printf("RUN_ENV maps_hit=%d preload_warn=%d log_open_warn=%d stdout_line=%d child_rc=%d ok=%d\n",
           maps_hit, preload_warn, log_open_warn, first_line_seen, child_rc, ok);
    fflush(stdout);
    if (ok) {
        ctrl_log("INFO", "lab.run_env", 0, "LD_PRELOAD mapped in test program and verified in /proc/<pid>/maps; see hook log", NULL);
        return 0;
    }

    // 失败分类按根因优先级返回对应 D02 短码与退出码，并在 fatal 前额外写一条带计数的 lab.run_env WARN 便于审计
    ctrl_log("WARN", "lab.run_env", 3, "LD_PRELOAD verification failed (see summary counters on stdout and hook log)", NULL);
    char dm[240];
    if (killed || dr == -1 || child_rc == 124 || child_rc == 125)
        return err_set(e, 2, "E_TIMEOUT", "run-env child timed out or setup failed (killed own child pid)");
    if (child_rc == 126)
        return err_set(e, 4, "E_PERM", "exec test_program returned permission denied (126) or EACCES");
    if (preload_warn)
        return err_set(e, 3, "E_VERIFY", "observed ld.so cannot be preloaded: check ELF class/arch, path, perms, noexec mount, SELinux/AppArmor");
    if (log_open_warn && maps_hit == 1)
        return err_set(e, 4, "E_PERM", "hook mapped but <LOG_PATH> could not be opened: check directory write perms or SELinux/AppArmor");
    if (child_rc != 0) {
        snprintf(dm, sizeof(dm), "test program exited non-zero rc=%d: check <LOG_PATH> hook.resolve_failed (dlsym NULL -> ENOSYS) or test IO", child_rc);
        return err_set(e, 3, "E_VERIFY", dm);
    }
    // 走到此处 child_rc==0 但 maps_hit!=1：典型为 setuid/AT_SECURE 静默忽略、静态链接程序或 maps 读取权限不足/进程太短命
    snprintf(dm, sizeof(dm), "maps_hit=%d (expected 1): LD_PRELOAD ignored under AT_SECURE/setuid/caps, static binary, or maps unreadable", maps_hit);
    return err_set(e, 3, "E_VERIFY", dm);
}
```

条件：见卡头前提；方式一以普通用户即可运行（不需要 root），前提是 `<LIB_PATH>` 与 `<TEST_PROGRAM>` 对当前用户可读可执行、`<LOG_PATH>` 父目录对当前用户可写。`--allow-bad-lib` 只建议在隔离虚拟机内用于复现 `ERROR: ld.so: object ... cannot be preloaded`（该参数给 `run-env` 一个坏路径或错误架构 `.so`，预期子进程退出 0 但控制程序因捕获告警/maps 未命中而退出 3）。若 `<TEST_PROGRAM>` 是 setuid 文件，父进程设置的 `LD_PRELOAD` 会被安全执行模式剥离，预期 `preload_warn=0`、`child_rc=0`、`maps_hit=0` 并返回退出码 3。
检测/噪声：子进程启动时出现 `execve` 进程事件；`/proc/<pid>/maps` 读取由父进程发起（跨 uid 时内核记 `ptrace` 访问检查）；目标进程内 `libhook.so` 映射多段 VMA，并在 `<LOG_PATH>` 写入钩子记录；失败时 stderr 含 `ld.so` 预加载告警（写全局文件方式下该告警还会出现在所有新起 shell/系统工具里，是本机制最响亮的暴露面）。

### 16. 离线内存自检 `--selftest` 与程序入口 `main`

本段收束整个非 `CSKF_HOOK_LIB` 分支：`run_selftest` 只用内存构造样例核对 `check_elf_hdr`（含 EM_386/ET_EXEC/ELFCLASS32 拒绝分支）、`preload_lists_path`/`preload_only_lib` 的整 token 边界、JSON 严格解析（重复键、已知字段类型错误、尾随逗号、非对象顶层拒绝）以及 `validate_cfg` 的路径防呆（禁止 `log_path` 指向 `/etc/ld.so.preload`、禁止 `lib_path` 含空格），不读写 `/etc`、不 fork、不联网。`main` 负责解析参数、`--help` 直退 0、加载合并配置、决定默认模式（显式子命令优先；未给子命令但环境已带 `LD_PRELOAD` 时默认 `test`，否则默认只读 `--selftest`）并把非零结果统一写成 D02 `fatal` JSONL。

```c
// ldso_preload_lab.c 第 16/16 段：离线内存自检与 main
// run_selftest：执行纯内存断言（不碰 /etc、不执行子进程、不写测试文件）；输入已合并的 c（仅用于最终恢复日志阈值），返回 0 或 3。
static int run_selftest(const Cfg *c, Err *e) {
    int fails = 0, checks = 0;
    // 1) ELF64 头纯内存断言：合法 ET_DYN/x86_64 通过，机器类型/类型/位宽各拒绝一种
    Elf64_Ehdr h;
    memset(&h, 0, sizeof(h));
    memcpy(h.e_ident, ELFMAG, SELFMAG); h.e_ident[EI_CLASS] = ELFCLASS64; h.e_ident[EI_DATA] = ELFDATA2LSB;
    h.e_type = ET_DYN; h.e_machine = EM_X86_64;
    checks += 4;
    if (check_elf_hdr(&h) != 0) fails++;
    h.e_machine = EM_386; if (check_elf_hdr(&h) != -3) fails++; h.e_machine = EM_X86_64;
    h.e_type = ET_EXEC; if (check_elf_hdr(&h) != -2) fails++; h.e_type = ET_DYN;
    h.e_ident[EI_CLASS] = ELFCLASS32; if (check_elf_hdr(&h) != -1) fails++; h.e_ident[EI_CLASS] = ELFCLASS64;

    // 2) ld.so.preload 条目匹配：整 token 相等、空白分隔、整文件纯本实验条目三类语义
    checks += 5;
    if (!preload_lists_path("  /lab/a.so\n/usr/lib/libc.so.6  ", "/lab/a.so")) fails++;
    if (preload_lists_path("/lab/a.so.bak\n", "/lab/a.so")) fails++;           // 前缀相同但文件名不同不得误判
    if (preload_lists_path("/lab/x/libhook.so\n", "/libhook.so")) fails++;     // 子串包含不等于完整路径相等
    if (!preload_only_lib("\t/lab/a.so  /lab/a.so\n", "/lab/a.so")) fails++;   // 多个同库 token 仍属本实验内容
    if (preload_only_lib("/lab/a.so /other.so\n", "/lab/a.so")) fails++;       // 混入其他库时清理必须拒绝盲删

    // 3) JSON 严格解析：合法对象+未知嵌套字段通过；类型非字符串、重复键、尾随逗号、尾随垃圾、非对象顶层拒绝
    Cfg jc;
    init_defaults(&jc);
    checks += 7;
    if (parse_json_obj("{\"lib_path\":\"/lab/x.so\",\"symbol\":\"read\",\"note\":{\"a\":[1,true,null]}}", &jc, e) != 0 ||
        strcmp(jc.lib_path, "/lab/x.so") != 0 || strcmp(jc.symbol, "read") != 0) fails++;
    if (parse_json_obj("{\"symbol\":123}", &jc, e) != 3 || e->code != 3) fails++;            // E_VERIFY 类型不符
    if (parse_json_obj("{\"symbol\":\"open\",\"symbol\":\"read\"}", &jc, e) != 3) fails++;     // 重复键 E_JSON
    if (parse_json_obj("{\"symbol\":\"open\",}", &jc, e) != 3) fails++;                        // 尾随逗号非法
    if (parse_json_obj("{} extra", &jc, e) != 3) fails++;                                      // 对象后尾随非空白
    if (parse_json_obj("[1,2]", &jc, e) != 3) fails++;                                         // 顶层不是对象
    if (parse_json_obj("\xEF\xBB\xBF{\"symbol\":\"open\"}", &jc, e) != 3) fails++;              // UTF-8 BOM 拒绝

    // 4) 路径安全规则：log_path 不得指向 /etc/ld.so.preload，lib_path 不得含空白/冒号；最后用配置副本验证正常配置可通过
    Cfg vc;
    init_defaults(&vc);
    checks += 3;
    str_copy(vc.log_path, sizeof(vc.log_path), PRELOAD_CFG_PATH);
    if (validate_cfg(&vc, e) != 1) fails++;                                                 // 防呆拒绝返回 1（E_ARG）
    init_defaults(&vc); str_copy(vc.lib_path, sizeof(vc.lib_path), "bad path/lib.so");
    if (validate_cfg(&vc, e) != 1) fails++;
    init_defaults(&vc);
    if (validate_cfg(&vc, e) != 0) fails++;
    g_ctrl_level = level_num(c->log_level);       // validate_cfg 在测试时动过全局阈值，这里恢复用户合并后的日志级别

    if (fails != 0) return err_set(e, 3, "E_VERIFY", "offline selftest assertion failed (see stderr config/fatal logs)");
    printf("selftest ok: checks=%d failures=%d system_writes=0 network_opens=0\n", checks, fails);
    ctrl_log("INFO", "selftest.ok", 0, "in-memory config/ELF/preload matching self-check passed without system writes", NULL);
    return 0;
}

// main：程序入口，按退出码与 D02 短码统一输出 fatal 日志；返回 0（成功）或 1–4（参数/内部/校验/权限失败）。
int main(int argc, char **argv) {
    Err e;
    memset(&e, 0, sizeof(e)); e.short_code = "E_VERIFY";  // 默认短码兜底，供 run_test 这类未填 Err 返回 3 的分支使用
    ParseOut po;
    int pr = parse_args(argc, argv, &po, &e);     // 先解析命令行，识别子命令、覆盖值与安全开关
    if (pr != 0) {
        char el[256]; snprintf(el, sizeof(el), "%s: %s", e.short_code, e.detail);
        ctrl_log("ERROR", "fatal", pr, "argument parse failed", el);  // 参数阶段日志阈值尚未合并，默认 INFO 会输出 ERROR
        return pr;                                // D02 参数错误固定返回 1
    }
    if (po.help) { usage(); return 0; }           // --help 不读配置、不碰文件，直接打印用法退出 0

    Cfg c;
    int br = build_config(&po, &c, &e);           // 合并四层配置并完成安全校验（JSON/字段/路径错误在动作前终止）
    if (br != 0) {
        char el[256]; snprintf(el, sizeof(el), "%s: %s", e.short_code, e.detail);
        ctrl_log("ERROR", "fatal", br, "config load or validation failed", el);
        return br;
    }

    // 模式选择：显式子命令优先；未给子命令时若进程环境已带 LD_PRELOAD 说明被当作 <TEST_PROGRAM> 直接启动，进入 test
    int mode = po.mode_set ? po.mode : ((getenv("LD_PRELOAD") && *getenv("LD_PRELOAD")) ? M_TEST : M_SELFTEST);
    int rc = 0;
    switch (mode) {
        case M_TEST:      rc = run_test(&c); break;                    // 自备测试程序（IO 失败返回 3，e.short_code 已为 E_VERIFY）
        case M_SELFTEST:  rc = run_selftest(&c, &e); break;            // 纯内存自检（失败填 Err 返回 3）
        case M_RUN_ENV:   rc = run_env(&c, &po, &e); break;            // 方式一 LD_PRELOAD 子进程闭环验证
        case M_APPEND:    rc = preload_append(&c, &e); break;          // 方式二追加（需 root + --execute）
        case M_CLEAN:     rc = preload_clean(&c, &e); break;           // 方式二回滚（需 root + --execute）
        default:          rc = err_set(&e, 1, "E_ARG", "invalid internal mode"); break;
    }
    if (rc != 0) {                                // 非零退出统一补一条 fatal：err 字段按 D02 写成 “E_*: 简短原因”
        char el[256];
        snprintf(el, sizeof(el), "%s: %.210s", e.short_code ? e.short_code : "E_VERIFY", e.detail);
        ctrl_log("ERROR", "fatal", rc, "lab operation returned non-zero exit code", el);
    }
    return rc;                                    // 严格返回 0–4 之一，不返回负数或 128+信号（内部已转换）
}
#endif  /* CSKF_HOOK_LIB */
```

条件：见卡头前提；本段只在控制器编译分支编译，需第 4–15 段全部拼合在其前（或全部代码块按序拼成同一文件）。`run_selftest` 中的两条 `symbol` 重复键/合法解析测试不会触发未知字段 WARN（测试键均为已知字段名），JSON 断言失败分支只写内存 `Err` 不写日志，因此自检正常时 `stderr` 只有 `config.loaded` 与 `selftest.ok`（若默认 `cskf.json` 不存在还有一条 `config.default_missing` WARN）。
检测/噪声：`--selftest` 除读可选 `./cskf.json` 与向 `stdout`/`stderr` 写文本外**零副作用**，不产生网络连接、不执行 `cp`/`ldconfig`、不改 `/etc`、不加载 `libhook.so`。`main` 返回的退出码与 `fatal` 日志里的 `rc` 数值一致（D02 要求）。

## 预期行为与失败分支

以下流程仅在**已做虚拟机快照**的隔离 Linux x86_64 虚拟机内执行；示例把编译产物放进临时实验目录 `/tmp/cskf-ldso-lab/`（也可用 `mktemp -d` 建自建目录后把配置路径改掉）。先执行「构建：」得到两个文件，再按下面顺序对照。

### 方式一：`LD_PRELOAD=<LIB_PATH> <TEST_PROGRAM>`（普通用户）

- **手工单命令对照**：在实验目录执行 `LD_PRELOAD=<LIB_PATH> CSKF_LOG_PATH=<LOG_PATH> ./ldso_preload_lab test`（把 `<LIB_PATH>` 换成 `libhook.so` 的绝对路径、`<LOG_PATH>` 换成实验目录内可写的日志路径）。本卡二进制在 `test` 模式下预期 stdout 打印 `TEST_RESULT at_secure=0 ruid=<uid> euid=<uid> maps_self_hit=1 symbol=open symbol_in_lib=1 io_ok=1 io_errno=0`（UID 数值按实际普通用户），进程退出码 0。`<LOG_PATH>` 追加 4 行核心 JSONL：`hook.init`（`rc=0`）、`hook.open`（`bytes` 省略）、`hook.write`（`bytes=25`）、`hook.read`（`bytes=25`；进程退出时 `hook.fini` 为 DEBUG 级，默认 `INFO` 阈值下不写）。
- **为什么不把 `ld.so` 启动时的库文件读取算作钩子漏报**：动态链接器 `ld-linux-x86-64.so.2` 在映射 `.so`、`/etc/ld.so.cache` 和 `libc.so.6` 时走的是加载器内部打开/映射路径，不经过主程序 PLT 上的导出 `open`；因此 `libhook.so` 的 `open` 钩子从 `hook.init` 之后才开始记录业务代码的 libc 调用，而不会把加载器自己找库的动作都记一遍。
- **用控制程序闭环**：在实验目录配好 `cskf.json`（字段见配置小节）后执行 `./ldso_preload_lab run-env --config cskf.json`，预期 stdout 依次出现子进程的 `TEST_RESULT ...` 行与控制程序的汇总行 `RUN_ENV maps_hit=1 preload_warn=0 log_open_warn=0 stdout_line=1 child_rc=0 ok=1`，最后退出码 0；`stderr` 上有控制端 `config.loaded` 与 `lab.run_env` JSONL。该方式只改子进程环境变量，父 shell 的 `env` 不残留 `LD_PRELOAD`。
- **外部自备 `<TEST_PROGRAM>`**：`run-env` 不加 `--` 参数时以 `<TEST_PROGRAM>` 原样无参启动；需要特定参数时写 `./ldso_preload_lab run-env --config cskf.json -- --self-flag`。外部程序若在 `exec` 后极短时间内退出，maps 采样可能扑空；它若是 setuid 程序（见下）则属预期不加载。外部自备程序仍须调用动态导出 `open`/`read`/`write` 才会触发对应钩子。
- **setuid / `AT_SECURE` 对照（只用自备测试副本）**：在隔离目录复制一份 `./ldso_preload_lab` 为 `./ldso_preload_suid`，由 root 设为 `chown root:root` 后 `chmod 4755`（仅自建文件），普通用户执行 `LD_PRELOAD=<LIB_PATH> ./ldso_preload_suid test`。glibc 因 `AT_SECURE=1` 剥离 `LD_PRELOAD`：预期无 `ld.so` 告警、进程正常退出 0、stdout 显示 `at_secure=1`（ruid 非 root、euid=0）且 `maps_self_hit=0`、`symbol_in_lib=0`，`<LOG_PATH>` 不新增该进程记录。若用 `run-env` 跑它则汇总为 `maps_hit=0 preload_warn=0 child_rc=0 ok=0` 并退出 3（`E_VERIFY`）——演示了“审计看到 `LD_PRELOAD` 设置≠钩子库被加载”。**不要**对系统自带 setuid 程序或第三方服务做持久预加载尝试；测完立即 `chmod u-s` 并删除该副本。
- **静态链接对照**：若另有一个用 `gcc -static` 编出的自备静态测试程序，对它设置 `LD_PRELOAD=<LIB_PATH>` 执行时 `ld.so` 根本不运行，表现为无告警、`maps_hit=0`、`symbol_in_lib=0`，静默无效。

### 方式二：`/etc/ld.so.preload`（需 root，先备份）

在隔离虚拟机 root shell（或 `sudo`）中按以下顺序操作。也可以直接使用本卡程序（推荐，自动做 `<ABSENT_FLAG>` 与幂等/回滚保护）：

1. **手工核对基线与备份（清单行原语义）**：先执行 `ls -l /etc/ld.so.preload 2>&1` 记录原文件是否存在。若原文件存在，执行 `cp -a /etc/ld.so.preload <PRELOAD_BACKUP>`（`<PRELOAD_BACKUP>` 选实验目录内专用新文件名）；若原文件不存在（`No such file or directory`），不要继续 `cp -a` 让备份失败，而是记录 `<ABSENT_FLAG>`（例如在本卡流程里由程序写入标记文件，手工流程中则在纸上/实验记录标明 `absent` 或自建同名标记文件）。
2. **手工追加**：`printf '%s\n' '<LIB_PATH>' >> /etc/ld.so.preload`（`<LIB_PATH>` 必须是绝对路径）。不要用 `>` 覆盖原文件：如果它原本已有别的合法预加载库，覆盖会破坏原配置。
3. **用本卡程序自动追加**：`./ldso_preload_lab preload-append --config cskf.json --execute`。成功退出 0，`stderr` 有 `preload.appended`（含 `was_absent=0/1`）。若 `lib_path` 已存在同名条目则幂等返回 0（`preload.skip_duplicate` WARN）且不重复追加、不新建备份。
4. **观察加载效果**：以普通用户在可写工作目录运行 `<TEST_PROGRAM>`（例如另开非 root 终端跑 `./ldso_preload_lab test` 或 `/usr/bin/cat /etc/hostname` 之类的自备/系统动态命令）。在目标进程运行期间看 `grep -F '<LIB_PATH>' /proc/<pid>/maps`，能看到多行 `r--p`/`r-xp`/`rw-p` 段且路径列为 `<LIB_PATH>`；同时 `<LOG_PATH>` 出现钩子事件。注意方式二下普通用户进程也要能写 `<LOG_PATH>`：若 `<LOG_PATH>` 在 root 独占 0700 目录内，普通用户进程的钩子日志会降级到 stderr 的 `hook.log_open_failed`（这是本卡设计的降级观测路径），库本身仍已映射；教学时建议为普通用户准备专用可写日志目录或分别用各自的 `<LOG_PATH>`。

### 失败分支总表

| 失败分支 | 现场表现与报错样例 | 本卡程序退出码与短码 | 判读要点 |
| --- | --- | --- | --- |
| 架构/位宽不符（32 位 `.so` 给 64 位进程、`EM_386`） | stderr `ERROR: ld.so: object '<LIB_PATH>' from LD_PRELOAD cannot be preloaded (wrong ELF class: ELFCLASS32): ignored.`；`preload-append` 在写全局文件前直接拒绝 | `preload-append` 退出 3 `E_VERIFY`；`run-env` 默认预检也退 3；加 `--allow-bad-lib` 实跑时捕获告警并因 `maps_hit=0 preload_warn=1` 退 3 `E_VERIFY` | 用 `file <LIB_PATH>` / `readelf -h <LIB_PATH>` 核对 `ELF64` 与 `Advanced Micro Devices X86-64`；目标 ELF 若带 `GNU_STACK`/`PT_INTERP` 信息可另核对位数 |
| 库文件不存在、相对路径 cwd 不符、文件名含空格被拆开、CRLF 多出 `\r` | `... cannot be preloaded (cannot open shared object file): ignored.`；列表含空格会被拆成两个条目分别尝试 | `run-env` 退 3 `E_VERIFY`；`preload-append` 对不存在路径退 1 `E_NOT_FOUND` | `ld.so` 告警尾部是 `ignored.`，子进程可能退出 0；`/etc/ld.so.preload` 里写坏路径会让**所有**新动态命令 stderr 都刷这一行 |
| `.so` 权限不足、`/root` 目录 0700 不可进入、`noexec` 挂载点 | `cannot be preloaded`（权限原因）或 `cannot restore segment prot after reloc`/`mmap` 拒绝；`maps` 无映射 | 权限 `EACCES`/`EPERM` 归 4 `E_PERM`（如 `log_open_warn` 或 exec 126）；`run-env` 观测到加载失败本身归 3 `E_VERIFY` | 用 `namei -l <LIB_PATH>` 看每一级目录权限与挂载；全局 `/etc/ld.so.preload` 中的库必须让非 root 用户也能穿过目录并读文件 |
| `<LIB_PATH>` 自身依赖缺失的其它 DSO | `cannot be preloaded` 或共享库依赖解析失败信息 | `run-env` 退 3 `E_VERIFY` | 本卡 `check_elf_file` 只查 ELF 头不查 `DT_NEEDED`；用 `readelf -d <LIB_PATH>` 查看 `NEEDED` 条目并在实验目录确认依赖齐备 |
| `dlsym(RTLD_NEXT, "<SYMBOL>")` 返回 NULL / `dlerror` 非空 | `<LOG_PATH>` 写 `hook.resolve_failed`（`rc=3`）与 `hook.init_failed`，stderr 在日志不可写时出现降级行；包装函数返回 `-1` 且 `errno=ENOSYS`（`test` 的 `io_ok=0 io_errno=38`，38 为 Linux `ENOSYS` 数值），**不会跳到空地址段错误** | 钩子调用返回 `-1`/`ENOSYS`；`test` 返回 3；`run-env` 因 `child_rc!=0` 退 3 `E_VERIFY` | `open`/`read`/`write` 在 glibc 必然存在，默认编译不会自然触发；教学验证可在副本中把 `resolve_next_sym("open", ...)` 的字符串临时改成 `"cskf_missing_sym_demo"` 重编 `.so` 观察，测完还原。绝不可在 constructor 里 `exit` |
| SELinux 拒绝（`avc: denied` `map`/`execmod`/`open`） | `.so` 位于 `tmp_t`/`user_tmp_t` 等非允许类型时被拒映射；常见 `cannot restore segment prot after reloc: Permission denied` 或 `cannot be preloaded`；audit 有 `type=AVC ... denied { map execmod }` 及进程/目标 `scontext`/`tcontext` | `run-env` 通常退 3 `E_VERIFY`（或 `.so` 连读都拒时预检退 4 `E_PERM`）；`<LOG_PATH>` 被 MAC 拒写且库已映射时 `run-env` 退 4 `E_PERM` | 用只读命令 `getenforce`、`ausearch -m avc -ts recent`、`ls -Z` 确认；快照 VM 内改用标签允许的实验目录验证，不把 `setenforce 0` 写成默认解法 |
| AppArmor 拒绝 | audit/journalctl 出现 `apparmor="DENIED" operation="open"` 或 `"mmap"`、`profile=...`、`name="<LIB_PATH>"`、`denied_mask="r"` 或 `"m"`；stderr 报权限或 preload 告警 | `run-env` 退 3 `E_VERIFY`；控制端文件打开 `EACCES` 时退 4 `E_PERM` | `journalctl -k`/`dmesg` 与 `aa-status` 只读核对生效 profile；只在自建 profile 或测试策略副本中放行 |
| 无 root 写 `/etc/ld.so.preload` | 直接 shell `>>` 重定向报 `...: Permission denied` 且不修改文件；本卡 `preload-append` 检查 `geteuid()!=0` 直接拒绝 | 本卡退出 4 `E_PERM`（无 shell 原始追加，文件零改动）；忘加 `--execute` 在非 root 检查前先按确认参数缺失退 1 `E_ARG` | 即使 `sudo` 到 root，若遇 `chattr +i`（EPERM）或 SELinux 拒绝仍退 4；只读挂载导致 `EROFS` 归退出码 2 `E_INTERNAL`，按现场原因区分 |
| `preload-clean` 时原标记丢失 / 备份丢失 / 混入他人条目 / `ldconfig` 失败 | 无标记无备份提示找不到备份；混入额外路径时拒绝删除；`ldconfig` 非零退出并写 `cleanup.ldconfig_failed` | 分别退 1 `E_NOT_FOUND`、1 `E_NOT_FOUND`、3 `E_VERIFY`（不删文件）、2 `E_INTERNAL`（保留标记与备份） | 文件内容若已还原但仅 `ldconfig` 失败，直接重跑同一 `preload-clean --execute` 即可幂等重试；极端失控用快照回滚 |

## 对应检测观测

以下观测按「文件配置面 → 进程环境与启动参数面 → 内存映射与库可信度面 → 动态链接器报错面 → 内核不可绕过观测面」组织。库内对照见 [Linux进程注入与内存执行/检测映射](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/检测映射.md) §3.3、§5.4、§6.4，[Linux提权/检测映射](../../../Linux/Linux与内核攻防/Linux提权/检测映射.md) §2.6，[Linux持久化全景/检测映射](../../../检测响应/持久化与启动链/Linux持久化全景/检测映射.md) §2.8，[Linux持久化排查](../../../数字取证/操作命令卡/Linux持久化排查.md)「动态链接器与内核模块」与 [持久化核对命令卡](../../../Linux/Linux攻击面/命令卡/持久化.md)。本卡只做文档核对，**未在靶机采集以下事件**，字段落点与阈值需在隔离环境核对后启用。

- **`/etc/ld.so.preload` 创建或内容变更（auditd watch / 文件完整性）——最强单点信号**：多数发行版默认不存在该文件，正常软件也极少写它，因此它的**新建、任何写入或追加、删除**都应产生高优先级告警（在包管理/手工排障变更窗口内先核对变更单）。
  - auditd watch 示例（在隔离审计测试 VM 的 `/etc/audit/rules.d/ldso.rules` 持久化后加载）：文件已存在时用 `-w /etc/ld.so.preload -p wa -k ldso_preload`（`w`=写、`a`=属性变更）。**两个已知坑**：① `-w` 绑定 inode，文件原本不存在时加不上规则；② 文件被删除后重建或整文件替换时旧 watch 失效。防守生产建议叠加目录级或路径级规则，例如 `-w /etc -p wa -k etc_wa`（覆盖 `/etc` 下变化，噪声较高，在采集/SIEM 侧过滤 `name="/etc/ld.so.preload"`）或 `openat` 路径规则（`-a always,exit -F arch=b64 -S openat -F path=/etc/ld.so.preload -F perm=wa -k ldso_preload`，使用前在目标发行版 `auditctl -R` 试载并 `ausearch` 验证字段）。规则改动前备份原文件，测试结束按「清理与回滚」卸载。
  - auditd 关键字段：`type=SYSCALL` 中的 `syscall`（`openat`/`openat2`/`creat`/`unlinkat`/`rename`/`renameat2` 等）、`a0`/`a1`/`a2`（`openat` 的 `a2` 为 flags，如 `O_WRONLY|O_APPEND` 或带 `O_TRUNC`，`-i` 解释模式可读化）、`pid`/`ppid`/`uid`/`euid`、`comm`/`exe`（谁改的：文本编辑器、`sh`/`tee`/`echo` 重定向、本卡 `preload-append` 等）、`key`；配套 `type=PATH` 的 `name`（`"/etc/ld.so.preload"`）、`nametype`（`CREATE`/`NORMAL`/`DELETE`）、`inode`、`mode`、`ouid`/`ogid`。查询用 `ausearch -k ldso_preload -ts recent -i`（只读）。内核 audit 在 syscall 层记录，攻击者用 `LD_PRELOAD` 钩子隐藏 `open`/`write` 也骗不过它。
  - 库内 Sigma 规则直接参考：[lnx_auditd_ld_so_preload_mod.yml](../../../检测响应/Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/linux/auditd/path/lnx_auditd_ld_so_preload_mod.yml)（id `4b3cb710-5e83-4715-8c45-8b2b5b3e5751`，`status: test`，`level: high`，标签 `attack.t1574.006`）。它的 selection 只有 `type: 'PATH'` 且 `name: '/etc/ld.so.preload'`、`condition: selection`，没有过滤 syscall 或打开标志，因此 `cat`、`ls`、linPEAS 只读排查（`6_Misconfigured_ldso.sh` 第 88 行 `cat /etc/ld.so.preload`）、FIM 读取**同样会命中**。**降噪方法**：结合同一事件的 `SYSCALL` 记录筛 `openat` 写标志/`unlinkat`/`renameat`，或限定 `key` 与触发进程白名单，再与后续 `<LIB_PATH>` 映射告警做时间窗关联，不把单条 PATH 事件等同于成功劫持。规则 YAML 原文许可为 DRL 1.1，不在此重发全文。
  - AIDE / Tripwire / EDR FIM：在 AIDE 配置中**显式**列出 `/etc/ld.so.preload`（不要只依赖匹配现存文件的通配，否则“原本不存在 → 新建”可能不被记录），对权限、属主、mtime、SHA-256 做基线 diff；定时 `aide --check` 报告新增/修改。注意 `rpm -V`/`dpkg -V` 主要校验软件包自带文件，而 `/etc/ld.so.preload` 通常不属于任何软件包，所以包校验查不出它，必须靠 FIM 与存在性基线。应急排查卡直接给出 `ls -l /etc/ld.so.preload 2>&1`，报 `No such file or directory` 在多数系统上是正常基线（见 [Linux持久化排查](../../../数字取证/操作命令卡/Linux持久化排查.md)）。
- **进程环境中的 `LD_PRELOAD`（`/proc/<pid>/environ`、exec 环境捕获与服务配置）**：
  - 运行中进程的 `/proc/<pid>/environ` 是以 NUL 分隔的环境块（读取受同 uid 或 root/ptrace 权限与 `dumpable` 限制）。用 `tr '\0' '\n' < /proc/<pid>/environ | grep '^LD_PRELOAD='` 可见明文值；但 glibc 安全执行模式会在启动早期把 `LD_PRELOAD` 从环境块剥除，所以 `/etc/ld.so.preload` 加载的库不会出现在 `LD_PRELOAD` 环境里，setuid 进程环境里没有也不代表干净。
  - **auditd `EXECVE` 默认记的是 `argv` 不是完整 `envp`**：shell 执行 `LD_PRELOAD=<LIB_PATH> <TEST_PROGRAM>` 时，若外层经过 `sh -c` 会在命令行里露出字符串，但程序直接调 `execve(path, argv, custom_envp)` 传入的 `LD_PRELOAD` 通常**不会**作为独立 `LD_PRELOAD=` 字段出现在标准 auditd `EXECVE` 记录里。要准确抓 exec 时的 `envp`，应在 eBPF `sys_enter`/`tracepoint syscalls:sys_enter_execve` 或具备环境块采集能力的进程传感器中显式读取 `envp` 指针并过滤 `LD_PRELOAD=`，并同时核对目标 ELF 权限位/`AT_SECURE` 结果。链路设计可对照 [Linux进程注入与内存执行/检测映射](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/检测映射.md) §4 第 4 条的 `LD_PRELOAD` 链思路，并补上 `AT_SECURE` 过滤。
  - **配置注入 `LD_PRELOAD` 的非命令行渠道**：systemd 服务 unit 的 `Environment=LD_PRELOAD=...` 或 `EnvironmentFile=`、用户会话 `~/.bashrc`/`~/.profile`/`/etc/environment`/`/etc/profile.d/*`、cron `crontab` 的 `LD_PRELOAD=` 行、sudoers `env_keep` 保留 `LD_PRELOAD`（见 [Linux提权/检测映射](../../../Linux/Linux与内核攻防/Linux提权/检测映射.md) 关于 `env_keep` 的条目与 [linPEAS 注释 §4](../../../Linux/Linux与内核攻防/Linux提权/拆解注释/linPEAS-定时任务与ldso配置注释.md) 对 `EnvironmentFile` 写权限和 `LD_PRELOAD` 关联的说明）。文件完整性覆盖这些 unit 与 shell 启动文件，告警 `Environment` 含 `LD_PRELOAD` 比只看 `/proc/<pid>/environ` 更前置。
  - 误报面：GPU/图形驱动、分配器替换（jemalloc/mimalloc）、`valgrind`/`ltrace`/覆盖率插桩与测试框架会合法用 `LD_PRELOAD`。判据应看库路径是否在包管理基线内、库文件属主与哈希、目标进程是否属于关键系统服务，以及是否伴随 `/etc/ld.so.preload` 变化。
- **`/proc/<pid>/maps` 异常库路径与“签名/基线”偏差**：
  - 每行格式为 `起始-结束地址 权限 文件偏移 设备号 inode 路径`。预加载成功后 `<LIB_PATH>` 至少出现 3–4 段连续映射（只读段、`r-xp` 可执行段、只读 RELRO、可写段），且路径在 `libc.so.6` 之前（加载顺序见 `ld.so --list <TEST_PROGRAM>` 或链接映射顺序说明；本卡 `run-env` 在运行窗口读取 `/proc/<pid>/maps` 核对路径精确出现）。异常特征：路径位于 `/tmp`、`/dev/shm`、隐藏点目录或用户可写家目录；不属于任何已安装包；文件名伪装成 `libc.so.6` 等系统库但路径不在标准库目录；带 `(deleted)` 后缀（库映射后文件被 unlink，用于减少磁盘文件暴露面，进程仍在跑）。
  - Linux 共享库一般没有 Windows PE 那样的 Authenticode 数字签名，因此本卡中的“签名基线偏差”具体落地为三类可核查基线：① **包管理器归属与哈希**（`dpkg -S <path>`/`rpm -qf <path>` 加 `dpkg -V`/`rpm -V` 对标准目录下包内库核对，自编第三方库用部署清单的 SHA-256）；② **启动前预采 SHA-256 白名单**（在实验/部署基线阶段对允许的 `.so` 取哈希，运行期映射文件与基线比对）；③ 若主机启用了 **IMA 签名校验**（`security.ima` xattr 与 IMA policy 强制）或 **fs-verity / dm-verity**，核对映射文件是否具备受信签名/度量（未启用这些内核特性时不要把“有签名”当成默认可查字段）。
  - 文件已删除时的取证技巧与权限：可用 inode + `dev` 对照 `/proc/<pid>/fd` 或 `/proc/<pid>/map_files/` 查看残留映射文件，但 `/proc/<pid>/map_files/` 通常需要 root 及相应能力并受 `ptrace_scope`/`dumpable` 限制；生产更可靠的做法是在库写入/删除前由 FIM/audit 拿到哈希和来源。`maps` 是瞬态快照，秒退进程可能在两次采样之间退出，跨 uid 读 `maps` 会 `Permission denied`；因此 `maps` 阴性只能配合进程启动事件、`LD_DEBUG=libs`（仅临时诊断，注意安全模式下受限）或内核 LSM/eBPF 观测使用。
- **`ld.so` 预加载警告的集中暴露面（stderr → journald / 服务日志 / cron）**：当 `/etc/ld.so.preload` 含坏路径/坏架构/不可读库，或 unit 的 `Environment=LD_PRELOAD=` 配错时，每次动态程序启动都会向 stderr 写 `ERROR: ld.so: object '<LIB_PATH>' ... cannot be preloaded (...): ignored.`。在 systemd 系统上，这些 stderr 会被 journald 收集到对应 unit 日志中，可用只读查询 `journalctl --since '-1 hour' | grep -F 'cannot be preloaded'`（或 `grep` 具体 `ld.so: object`）快速发现；无终端守护进程、sshd/sudo 子进程和 cron 邮件/syslog 同样可能记录。注意该告警也可能来自管理员误写或软件包配置事故，需结合告警前后的文件变更审计（谁在何时改了 `/etc/ld.so.preload`）定性。
- **用户态钩子挡不住的内核观测面**：`LD_PRELOAD` 只覆盖 libc 导出函数调用，覆盖不了内核侧记录。① auditd 对 `openat`/`execve` 的规则以及 `-w` watch 记录的是真实系统调用与路径，不依赖目标进程 libc 符号（见 [用户态钩子与解除 §7.3](../../../检测响应/终端检测机制深挖/用户态钩子与解除/机制与源码拆解.md)）；② eBPF 的 `sys_enter`/`sys_exit` tracepoint、`sched_process_exec` tracepoint 以及 BPF LSM 的 `bprm_check_security`、`mmap_file` hook（后者能看到 `.so` 经 `mmap` 建立映射时的文件指针与目标进程，设计方向见 [检测映射 §4 与链式规则](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/检测映射.md)）不受 `LD_PRELOAD` 改写用户态返回结果影响；③ 动态链接器层还可用 `LD_AUDIT` 审计库（独立 linker namespace，`la_objopen`/`la_symbind64` 回调观察符号绑定，见 [用户态钩子与解除 §7.1](../../../检测响应/终端检测机制深挖/用户态钩子与解除/机制与源码拆解.md) 与 `ld.so.8` 第 497–507 行），但 `LD_AUDIT` 同样受静态链接和 `AT_SECURE` 限制（`ld.so.8` 第 506–507 行明确其在安全执行模式下被忽略）。
- **ATT&CK 映射与规则回填状态**：主编号 **`T1574.006`**（Dynamic Linker Hijacking，父技术 Hijack Execution Flow）核对无误（依据见「调用链关键约定与易错点」第 12 条），战术标签 Persistence、Privilege Escalation、Execution、Stealth 与归档 Sigma 规则第 12–16 行的 `attack.persistence`/`attack.privilege-escalation`/`attack.execution`/`attack.stealth`/`attack.t1574.006` 完全一致。库内 [检测映射](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/检测映射.md) §5.4 的 ATT&CK 索引同样将 `T1574.006` 对应到 `LD_PRELOAD`。本卡不另写未验证的 Sigma 规则文件；除库内现成的 `lnx_auditd_ld_so_preload_mod.yml` 外，针对 `LD_PRELOAD` 环境捕获、`maps` 非基线路径与 journald `cannot be preloaded` 聚合的 SIEM 规则名称与阈值在隔离靶场采集基线后**写卡时回填/靶场核对后回填**（规则目录入口见 [Sigma规则 README](../../../检测响应/Sigma规则/README.md)，库内规则许可见归档 `LICENSE`）。

## 清理与回滚

所有清理动作都只针对本次在隔离虚拟机里新建的 `<LIB_PATH>`、`<LOG_PATH>`、`<PRELOAD_BACKUP>`、`<ABSENT_FLAG>`、测试副本与临时配置；删除前先确认路径就是本实验值，**不要对 `/etc` 执行模糊通配删除**。

1. **方式二自动回滚（推荐，程序已做防呆）**：在 root 终端执行 `./ldso_preload_lab preload-clean --config cskf.json --execute`。程序逻辑：有合法 `<ABSENT_FLAG>` 且 `/etc/ld.so.preload` 中无本实验外条目 → 删除该文件；否则用 `cp -a <PRELOAD_BACKUP> /etc/ld.so.preload` 还原（含原属主、权限、时间戳）→ 执行 `ldconfig` 并检查返回 0 → 重读文件核对已不存在（或内容与权限模式同备份一致）→ 删除 `<ABSENT_FLAG>` 与 `<PRELOAD_BACKUP>`，写 `cleanup.ok`，退出码 0。若返回 3 提示混入了其它 preload 条目，**文件尚未被删除**，用 `cat /etc/ld.so.preload` 手工核对并只移除本实验库那一行后再清理。
2. **手工回滚命令（与清单行等价）**：原本有备份时执行 `cp -a <PRELOAD_BACKUP> /etc/ld.so.preload && ldconfig`，再用 `cmp <PRELOAD_BACKUP> /etc/ld.so.preload`（应返回 0 且无输出）与 `ls -l /etc/ld.so.preload` 复验，确认后删除 `<PRELOAD_BACKUP>`。实验前文件原本不存在时，确认其中没有他人新增条目后执行 `rm -f /etc/ld.so.preload && ldconfig` 并删除 `<ABSENT_FLAG>` 标记文件。再次强调：`ldconfig` 只刷新 `/etc/ld.so.cache`，真正让新进程停止加载 `<LIB_PATH>` 的是 `/etc/ld.so.preload` 条目已被移除；清理前已加载库的旧进程仍保留映射直到退出，必要时重启本实验自己启动的测试进程。
3. **快照兜底与离线救援**：方式二如果在实验期让某个库在 constructor 阶段异常或破坏了 root 工具链，不要继续在被污染系统里反复试错——直接关闭虚拟机并回滚实验前快照。若未做快照且虚拟机内动态命令已无法启动，可用宿主机挂载虚拟磁盘，或从另一台干净的救援 Live 环境把本虚拟机的根文件系统挂到挂载点后离线删除其中的 `etc/ld.so.preload`（若原文件不存在）或拷回 `etc/ld.so.preload` 备份文件；离线修改不受故障机用户态 `ld.so` 状态影响。
4. **方式一与测试环境清理**：在跑过 `LD_PRELOAD=...` 或 `CSKF_*` 变量的测试 shell 中执行 `unset LD_PRELOAD CSKF_LOG_PATH CSKF_LIB_PATH CSKF_TEST_PROGRAM CSKF_SYMBOL CSKF_PRELOAD_BACKUP CSKF_ABSENT_FLAG CSKF_CONFIG CSKF_LOG_LEVEL`，再用 `env | grep -E '^(LD_PRELOAD|CSKF_)='` 确认无输出。若创建了 setuid 测试副本，先 `chmod u-s ./ldso_preload_suid` 去掉 SUID 位再删除文件。终止本实验自建的测试进程后删除 `<LOG_PATH>`、测试残留 `.cskf_ldso_io`、临时 `cskf.json`、重定向捕获的 stderr 日志、另存到实验目录的源码与 `libhook.so`/`ldso_preload_lab` 二进制（库若在进程运行中被删，先退出这些进程以释放内存映射）。仓库内只保留本卡 Markdown，不提交任何 `.so`、可执行文件或日志。
5. **审计与 FIM 配置回滚**：若只在隔离 VM 临时加了 auditd watch/规则，用对应的删除命令移除（如 `auditctl -W /etc/ld.so.preload -p wa -k ldso_preload` 移除同参数 watch，目录规则用 `auditctl -d ...` 删除精确匹配项），恢复事先备份的 `/etc/audit/rules.d/` 文件并重新加载规则（`augenrules --load` 或按发行版重启 auditd 流程）；执行 `auditctl -l` 复验测试键（`ldso_preload`/`etc_wa`）已不存在。若为 AIDE 新增过临时条目，在确认文件已恢复基线后再决定是否更新 AIDE 基线库（隔离 VM 中 `aide --update` 只覆盖经确认干净的基线，不要把被劫持时的哈希更新进基线！）。最干净的终态确认仍是回滚实验前虚拟机快照，或核对 `/etc/ld.so.preload` 状态与实验前完全一致、audit 规则列表恢复原样。

## 来源与许可

### 库内文件

- 规范与交接：[数据契约](../../../../项目文档/数据契约.md)「代码卡」（卡头 7 字段、分段、构建/校验、证据状态四级、收尾四节）、[代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：四层占位符注入、JSON Lines 字段、退出码 0–4 与 `E_*` 短码、第 7 节分段与注释规则）、[写作规范](../../../../项目文档/写作规范.md)、[RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)（R-C2X-263 需求行）。同主题参考卡：[HTML接触点.md](caldera/HTML接触点.md)（R-C2X-87，配置/日志/分段/收尾结构参照）、[Ekko计时器.md](../../../检测响应/免杀与终端规避/代码卡/规避/sleep/Ekko计时器.md)（R-C2X-37，格式范例）；目录入口 [代码卡 README](README.md)（本次按任务限制只写本卡文件，未改 README 与交接清单）。
- 动态链接器与 `LD_PRELOAD` 机制：
  - [ld.so.8](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/上游原文/man-pages/man/man8/ld.so.8)（Linux man-pages 归档原文）：`--preload` 第 267–283 行、安全执行模式与 `AT_SECURE` 第 291–341 行、`LD_PRELOAD` 分隔/安全模式限制/优先级第 434–486 行、`LD_AUDIT` 第 497–507 行、`/etc/ld.so.preload` 说明第 801–820 行。许可为 PUBLIC_DOMAIN（见 [来源说明：Linux进程注入与内存执行](../../../参考资料/来源说明/红队与对抗/Linux进程注入与内存执行.md) 第 1 节）。
  - [机制与源码拆解：Linux进程注入与内存执行](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/机制与源码拆解.md) §7（第 227–253 行：`LD_PRELOAD` 生效点、动态 ELF 边界、xTap 符号覆盖与 `dlsym(RTLD_NEXT)` 解析、重入保护与静态链接/musl/直接 syscall 绕过边界）、[检测映射](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/检测映射.md) §3.3/§4/§5.4/§6.4（`maps`、environ、`AT_SECURE` 与安全执行、`T1574.006` 索引、预加载库可信度与 `(deleted)` 说明）及 [README](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/README.md)。上游核对参考：[xTap hooks/mod.rs](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/上游原文/xtap/src/hooks/mod.rs)（`dlsym(RTLD_NEXT)` 解析与重入保护，MIT，固定提交 `028f636b9a46ecdd47d3fa32501ea3f82cacf3de`）。本卡 C 代码为独立编写的教学实现，未复制 xTap 代码。
  - [用户态钩子与解除/机制与源码拆解](../../../检测响应/终端检测机制深挖/用户态钩子与解除/机制与源码拆解.md) §7.1–7.4（`LD_PRELOAD` 符号替换 vs PLT/直接 syscall/静态链接边界、`LD_AUDIT` 对照、内核 audit 与 eBPF `sys_enter` 不受用户态钩子影响）。
- `ld.so.preload` 风险、提权标记与检测：
  - [linPEAS 定时任务与 ldso 配置注释](../../../Linux/Linux与内核攻防/Linux提权/拆解注释/linPEAS-定时任务与ldso配置注释.md) §4–§5、§7 与上游 [6_Misconfigured_ldso.sh](../../../Linux/Linux与内核攻防/Linux提权/上游原文/peass/linPEAS/builder/linpeas_parts/8_interesting_perms_files/6_Misconfigured_ldso.sh) 第 18、20–25、83–91 行（`/etc/ld.so.preload` 与 `.so` 可写检查、`T1574.006` 标注、`systemd EnvironmentFile` 与 `LD_PRELOAD` 关联；上游 PEASS-ng GPL-3.0，提交 `4de11b0bfd5fb1d58834172aa95afd2843d3b286`）。
  - [Linux提权/检测映射](../../../Linux/Linux与内核攻防/Linux提权/检测映射.md) §2.6（`/etc/ld.so.preload` watch、`ldconfig` 执行观测、误报说明）与 `env_keep` 条目；[Linux持久化全景/机制与源码拆解](../../../检测响应/持久化与启动链/Linux持久化全景/机制与源码拆解.md) §8 与 [检测映射](../../../检测响应/持久化与启动链/Linux持久化全景/检测映射.md) §2.8（`/etc/ld.so.preload` 文件完整性与 audit 规则方向）。
  - [SigmaHQ lnx_auditd_ld_so_preload_mod.yml](../../../检测响应/Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/linux/auditd/path/lnx_auditd_ld_so_preload_mod.yml)（规则 id `4b3cb710-5e83-4715-8c45-8b2b5b3e5751`，status test，author E.M. Anhaus / oscd.community，date 2019-10-24，modified 2021-11-27）、归档许可 [LICENSE](../../../检测响应/Sigma规则/跨平台日志检测规则-SigmaHQ/原文/LICENSE) 与 [许可补充 README](../../../检测响应/Sigma规则/跨平台日志检测规则-SigmaHQ/许可补充/README.md)（Detection Rule License 1.1）、[归档 README](../../../检测响应/Sigma规则/跨平台日志检测规则-SigmaHQ/README.md)（固定提交 `5ba74f214919cf937f1f1c37ea0044940913eca0`，取得 2026-12-20）。
  - [Linux持久化排查命令卡](../../../数字取证/操作命令卡/Linux持久化排查.md)（`ls -l /etc/ld.so.preload` 与 `No such file or directory` 正常结果说明）、[Linux 持久化核对命令卡](../../../Linux/Linux攻击面/命令卡/持久化.md)（`from /etc/ld.so.preload cannot be preloaded ...: ignored.` 告警形态与写入风险）。机制与应急视角还参考 [Linux提权/机制与源码拆解](../../../Linux/Linux与内核攻防/Linux提权/机制与源码拆解.md)（SUID 与 loader 配置面基线核对方向）。

### 官方文档与外部出处

| 来源 | 发布者 | 原始地址 | 版本与许可 | 核对说明与取得时间 |
| --- | --- | --- | --- | --- |
| ld.so(8) Linux 程序员手册 | Linux man-pages project | <https://man7.org/linux/man-pages/man8/ld.so.8.html>（库内归档全文见上） | man-pages 固定提交 `dafe817dae080f1b69f427ede6f396190a365fcf`（库内文件头 `(unreleased)` 快照）；PUBLIC_DOMAIN | 核对 `LD_PRELOAD`、`/etc/ld.so.preload`、安全执行模式与 `AT_SECURE`、`--preload`、`ldconfig`/cache 关系；库内归档取得 2026-12-20 |
| dlsym(3) / dlerror(3) Linux 手册 | Linux man-pages project | <https://man7.org/linux/man-pages/man3/dlsym.3.html> | 以官方页面当前版本为准；GPL-2.0-or-later（man-pages 该页） | 核对 `RTLD_NEXT`/`RTLD_DEFAULT` 语义与“先 `dlerror()` 清错、再 `dlsym`、后查 `dlerror`”判错顺序；本库未单独归档该页原文，按公开手册条目静态核对 |
| getauxval(3) Linux 手册 | Linux man-pages project | <https://man7.org/linux/man-pages/man3/getauxval.3.html> | 以官方页面当前版本为准；GPL-2.0-or-later | 核对 `AT_SECURE` 辅助向量读取接口；具体进入安全执行模式的条件以库内 `ld.so.8` 第 326–341 行为准 |
| musl libc 官方站点 | musl libc 项目 | <https://musl.libc.org/> | musl 官方站点（动态链接器行为随 musl 版本演进）；musl 许可证为 MIT（站点与发布说明） | 仅作 musl 与 glibc 动态链接器差异的官方入口；本卡 musl 细节已在正文标注为规范常识/待 musl 靶机核对，未写成已实测 |
| MITRE ATT&CK：T1574.006 Hijack Execution Flow: Dynamic Linker Hijacking | The MITRE Corporation | <https://attack.mitre.org/techniques/T1574/006/> | 页面版本以 MITRE 官方站点为准；CC BY-SA 4.0 | 核对编号、名称与战术归类（Persistence、Privilege Escalation、Execution、Stealth）；并与库内 `lnx_auditd_ld_so_preload_mod.yml` 标签及引用交叉核对（[Atomic Red Team T1574.006 引用](https://github.com/redcanaryco/atomic-red-team/blob/f339e7da7d05f6057fdfcdd3742bfcf365fee2a9/atomics/T1574.006/T1574.006.md)，URL 取自库内 Sigma 规则第 6 行） |
| SigmaHQ / PEASS-ng 上游项目页 | SigmaHQ；peass-ng | <https://github.com/SigmaHQ>（DRL：<https://github.com/SigmaHQ/Detection-Rule-License>）；<https://github.com/peass-ng/PEASS-ng> | Sigma 规则 DRL 1.1（按上述提交 `5ba74f21...` 固定）；PEASS-ng 提交 `4de11b0bfd5fb1d58834172aa95afd2843d3b286`，GPL-3.0 | 仅作机制出处与规则来源登记；未复制上游 GPL 脚本代码或 Sigma 规则全文；取得日期均为 2026-12-20（见各库内来源说明） |

### 许可

本卡正文与所附 `ldso_preload_lab.c` 源码均为项目原创内容（项目补写），采用 **MIT** 许可。库内归档的 `ld.so.8` 原文为 PUBLIC_DOMAIN；xTap 源码按归档选择的 MIT 选项引用机制、未并入本卡代码；PEASS-ng/linPEAS 脚本（GPL-3.0）仅在说明中引用路径、行号与检查判据，其许可归上游所有；SigmaHQ 规则 `lnx_auditd_ld_so_preload_mod.yml` 按 DRL 1.1 在库内归档引用，本卡只转述其字段与误报分析并保留作者与规则 ID；MITRE ATT&CK 编号与名称归 The MITRE Corporation 所有，按 CC BY-SA 4.0 标注。示例中的 `/tmp/cskf-ldso-lab/`、`./libhook.so`、`./hook.jsonl`、`.cskf_ldso_io` 与 `CSKF_LAB_IO_0123456789AB` 均为隔离靶场占位/测试标记，不含真实域名、公网 IP、令牌、凭据、密钥、主机名或单机运行记录；示例 JSONL 时间戳与日志行均为虚构示意值，不代表本机实测输出。

证据状态：**文档核对**（未在 Linux x86_64 虚拟机编译运行、未写 `/etc/ld.so.preload`、未实测 auditd/Sigma/SELinux/AppArmor 事件）。库内上游归档取得日期：2026-12-20；本卡编写与静态核对日期：2026-12-23。





