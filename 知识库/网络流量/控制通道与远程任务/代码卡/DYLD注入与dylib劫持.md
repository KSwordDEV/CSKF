# macOS DYLD_INSERT_LIBRARIES 与 dylib 劫持（R-C2X-268）
语言/运行时：C11（Darwin BSD/POSIX API、`dlfcn`、Mach-O dyld 接口；链接 `-framework Foundation`） ｜ 平台与架构：macOS 13/14 arm64（Apple Silicon）或 x86_64（Intel）隔离虚拟机，dylib 与目标程序同架构 Mach-O 64 位 ｜ 依赖与版本：Xcode Command Line Tools（`clang` 15+、`otool`、`codesign`；官方获取 `xcode-select --install` 或 Apple 开发者 CLT 安装包，`pkgutil --check-signature` 核对签名、`clang --version` 核对版本；不在 D02 第 8 节表内故注明来源）、系统自带 `/usr/bin/csrutil`、`/usr/bin/vmmap`、`/usr/bin/log`、libSystem（`dlsym`/`dlopen`/`csops`）；可选 `jq` 1.7+ 校验 JSON/JSONL ｜ 前提与权限：已做快照的自备隔离虚拟机与自备测试程序；正常预加载路径仅针对未启用 hardened runtime/library validation 的未受限程序，普通用户权限且目录对当前用户可写；绝不在 SIP 保护路径替换系统 dylib，不针对第三方应用实际部署 ｜ 动作：构建自备钩子 dylib（`__attribute__((constructor))` 写 `<LOG_PATH>` JSONL、导出 `open`/`read` 并以 `dlsym(RTLD_NEXT, ...)` 转发）→ 只读核对 `otool -L`/`otool -l`/`codesign -dv --verbose=2`/`csrutil status` → 方式一 `DYLD_INSERT_LIBRARIES=<DYLIB_PATH>` 启动 `<TEST_PROGRAM>`（含 `missing`/`restricted` 预期失败分支与自备副本 hardened runtime 对照）→ 变体 A 在 `@rpath`/`@loader_path` 搜索目录放置同名 `<DYLIB_NAME>`（先备份到 `<BACKUP_PATH>` 或写 `<BACKUP_PATH>.absent` 标记）并验证 → 变体 B `dlopen("<DYLIB_NAME>", RTLD_LAZY)` 从用户可写目录加载 → 按 `<BACKUP_PATH>`/标记还原并删除测试产物 ｜ 占位符：`<DYLIB_PATH>`、`<DYLIB_NAME>`、`<SEARCH_DIR>`、`<TEST_PROGRAM>`、`<LOG_PATH>`、`<BACKUP_PATH>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-268 的单文件教学实现，对应源码保存为 `dyld_dylib_lab.c`（UTF-8 无 BOM，纯 C11 + Darwin 系统接口）。同一份源码编译出两种产物：加 `-DCSKF_DYLIB_HOOK` 以 `-dynamiclib` 链接得到自备测试 dylib（清单行中的自备 `evil.dylib`，也可按下文提取命令生成独立 `evil.c` 后原样执行清单命令 `clang -dynamiclib -o <DYLIB_NAME> evil.c -framework Foundation`）；不加该宏编译得到控制程序兼自备被测程序 `<TEST_PROGRAM>`（默认 `./dyld_dylib_lab`）。钩子 dylib 在 constructor 中向 `<LOG_PATH>` 追加一条 D02 JSONL 并设置进程内环境标记 `CSKF_HOOK_CTOR_RAN`，同时缓存 `dlsym(RTLD_NEXT, ...)` 解析到的 `open`/`read` 原实现并导出同名包装函数转发；不联网、不读写凭据、不做持久化、不改第三方进程。

控制程序子命令：`inspect`（只读执行 `otool -L`、`otool -l` 提取 `LC_RPATH`、`codesign -dv --verbose=2`、`csrutil status`）；`run-insert`（以 `DYLD_INSERT_LIBRARIES=<DYLIB_PATH>` 启动 `<TEST_PROGRAM>`，支持 `--expect ok|missing|restricted` 预期结果判定与 `--harden-copy` 在自备临时副本上加 hardened runtime 做对照）；`hijack-setup`/`hijack-run`/`hijack-clean`（`--search-dir` 目录同名放置与 `<BACKUP_PATH>` 回滚）；`run-dlopen`（在用户可写目录经 `DYLD_LIBRARY_PATH` 与 `dlopen("<DYLIB_NAME>", RTLD_LAZY)` 加载，或加 `--dlopen-rpath` 测试 `dlopen("@rpath/<DYLIB_NAME>", ...)`）；`clean`（同 `hijack-clean` 的幂等清理）；`child`（被测子进程模式，由控制命令自动传入）；`--selftest`（纯内存自检，不写文件、不启动子进程、不加载 dylib）。

安全边界：只在已做快照、已授权隔离 macOS 虚拟机中对**自备**测试程序和**自备**编译的 dylib 使用。写入仅限显式 `--search-dir` 与 `<LOG_PATH>`、`<BACKUP_PATH>` 指向的非系统目录（程序用 `realpath`/前缀黑名单拒绝 `/System`、`/usr`、`/bin`、`/sbin`、`/etc`、`/Library`、`/Applications`、`/private/etc` 等路径，含符号链接解析后校验）。本卡实验**不需要关闭 SIP**；默认在 SIP `enabled` 下核对系统二进制对 `DYLD_*` 的剥离行为。示例只用回环/本地路径、占位符与虚构时间戳，不含真实域名、公网 IP、密钥、令牌或外部服务地址。

配置注入、JSON Lines 字段、退出码与短码按 [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、分段与收尾四节按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../项目文档/写作规范.md)。本卡编写环境不是 macOS 靶机，**未编译、未运行、未采集统一日志、`vmmap` 或 Endpoint Security 事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **dyld 加载顺序与 `DYLD_INSERT_LIBRARIES` 生效点**。`DYLD_INSERT_LIBRARIES` 是 Mach-O 动态链接器 `dyld` 的环境变量（`DYLD_INSERT_LIBRARIES` 可用冒号 `:` 或空格分隔多个库路径，路径含空格时极易被拆成多个条目，因此本卡只用单一路径且拒绝路径内换行/控制字符）。dyld 在主程序重定位与初始化阶段先把插入库映射进进程并运行其 `__attribute__((constructor))`（Mach-O 的 `__mod_init_func` 段），再运行主程序及普通依赖库的初始化函数，最后进入 `main`。已运行进程不会因事后修改变量而补加载；只对之后新 `exec` 的进程生效。`constructor` 里可以用 `dladdr` 取自身映像路径，但**不要调用 `exit()`/`abort()`**：预加载库在宿主早期执行，主动退出会直接杀掉宿主进程并掩盖真实原因。
2. **SIP、restricted 进程与 `DYLD_*` 剥离**。`csrutil status` 输出 `System Integrity Protection status: enabled.` 是生产正常基线。开启 SIP 时，受 SIP 保护的系统二进制（如 `/usr/bin/true`、`/bin/ls` 等平台二进制）、setuid/setgid 二进制、带受限 entitlements 或 hardened runtime 限制的进程会被 dyld 判为 **restricted process**：`DYLD_INSERT_LIBRARIES`、`DYLD_LIBRARY_PATH`、`DYLD_PRINT_LIBRARIES` 等 `DYLD_*` 变量会被忽略或从进程环境剥除。因此教学预期是「`/usr/bin` 系统命令看不到插入库，甚至 `getenv("DYLD_INSERT_LIBRARIES")` 读不到」，这是防护机制正常工作，不是命令写错；本卡只用 `<TEST_PROGRAM>` 自备程序验证成功路径，对系统二进制的剥离只做只读说明与对照核对，绝不替换系统 dylib。
3. **hardened runtime、Library Validation 与两层门**。开启 hardened runtime（`codesign -dv` 输出 `flags=0x10000(runtime)`）默认带来两道限制：① 若进程被判 restricted（无 `com.apple.security.cs.allow-dyld-environment-variables` entitlement），`DYLD_*` 环境变量直接不生效或被剥离；② 即使允许读取 `DYLD_*`（有上述 entitlement）或走 `dlopen`，**library validation** 仍要求加载的 dylib 与主程序属于同一 **Team ID**（或为 Apple 平台签名库），除非主程序另有 `com.apple.security.cs.disable-library-validation` entitlement。ad-hoc 签名（`Signature=adhoc`）没有 Team ID，插入到要求 Team ID 匹配的进程时会出现 `Library not loaded: ...`、`mapped file has no Team ID and is not a platform binary` 或 `mapping process and mapped file ... have different Team IDs` 一类拒绝文本（具体措辞随 macOS 版本 dyld 变化）。本卡 `run-insert --harden-copy` 把 `<TEST_PROGRAM>` 复制成临时副本后用 `codesign --force --sign - --options runtime` 加 hardened runtime 做对照（ad-hoc 副本与 Developer ID 签名副本在 library validation 严格度上可能有差异，判定采用「未加载即受限」宽口径并输出实测 stderr 供核对），用完立即 `unlink` 删除副本，不改原 `<TEST_PROGRAM>`。
4. **arm64 代码签名强制与 `codesign -s -`**。Apple Silicon（arm64）强制所有可执行页具备有效代码签名：用 `clang -dynamiclib` 链接时 ld64 默认自动写入 **ad-hoc** 签名；若之后用工具改写 dylib 字节、裁剪或拼接文件，签名失效会导致 `code signature invalid`（或被内核拒绝执行/映射）。x86_64 对 ad-hoc 的要求较宽松，但在 hardened runtime / library validation 下同样会因无 Team ID 被拒。排查或重签自备副本用 `codesign --force --sign - <DYLIB_PATH>`，复验用 `codesign -v --verbose=2 <DYLIB_PATH>`。破坏签名测试只允许针对临时副本，不要在唯一编译产物上做不可逆字节修改。
5. **报错前缀与失败退出码形态**。经典报错写法为 `dyld: could not load inserted library '<路径>' because ...`；现代 macOS（含 13/14 的新版 dyld）许多 dyld 诊断行前缀是 `dyld[<pid>]: ...`，例如 `dyld[123]: Library not loaded: ...` 后接 `Reason: ...`。因此本卡匹配特征用 `could not load inserted library`、`Library not loaded`、`code signature invalid`、`mapped file has no Team ID`、`different Team IDs` 等稳定子串，**同时兼容 `dyld:` 与 `dyld[` 前缀**，不死匹配整行。加载器在启动阶段拒绝插入库时通常使进程以非 0 退出（常见为 1）或直接终止，不进入 `main`；这与 Linux `LD_PRELOAD` 的 `cannot be preloaded ...: ignored.` 非致命告警**不同**，macOS 插入库失败多数情况下是致命的。
6. **two-level namespace 与 `open`/`read` 钩子不一定被直接调用命中**（macOS 与 Linux `LD_PRELOAD` 最大的实战差异）。Mach-O 默认采用 **two-level namespace**：主程序在链接期记录的导入符号 `open` 绑定到指定依赖库（通常是 `libSystem.B.dylib`），`DYLD_INSERT_LIBRARIES` 插入的库虽然加载顺序靠前，其同名导出 `open` **默认不会替换主程序已按两级命名空间绑定的 `open` 调用**，而 constructor 仍会正常执行。插入库同名导出更容易在以下路径命中：目标代码用 `dlsym(RTLD_DEFAULT, "open")` 做运行时符号查找（`RTLD_DEFAULT` 按加载顺序找第一个定义）、目标或相关库以 flat namespace 链接（已过时）、或显式设置 `DYLD_FORCE_FLAT_NAMESPACE=1`（受限进程忽略）。因此本卡测试子进程同时提供两种调用：`--dlsym-call` 让 child 用 `dlsym(RTLD_DEFAULT, ...)` 解析 `open`/`read` 调用以演示符号查找命中；不加该开关直接 C 调用 `open`/`read` 作为对照，读者会看到「`ctor_seen=1`、`image_loaded=1`，但直接调用的 `hook.open` 不一定增加」这一正常现象，不能据此误判注入失败。`dlsym(RTLD_NEXT, ...)` 在钩子内部表示「调用者所在模块之后的下一个定义」，用来跳过自身拿到 libSystem 原实现；不要用 `RTLD_DEFAULT`（可能再次找到钩子自身造成无限递归）。
7. **`open` 可变参数与 Darwin `mode_t`、防递归与 `errno` 保存**。`open(const char *path, int flags, ...)` 的第三个参数仅在 `flags & O_CREAT` 存在（Darwin 无 Linux 的 `O_TMPFILE`）；Darwin 的 `mode_t` 是 16 位无符号类型，经 C 默认参数提升后以 `int` 传参，故必须写 `va_arg(ap, int)` 再转 `mode_t`，直接 `va_arg(ap, mode_t)` 属未定义行为。钩子里写 `<LOG_PATH>` 一律用 `syscall(SYS_open, ...)`、`syscall(SYS_write, ...)`、`syscall(SYS_close, ...)` 直发内核系统调用（`SYS_open` 等编号见 `<sys/syscall.h>`；`syscall()` 在 macOS 头文件标记 deprecated，编译加 `-Wno-deprecated-declarations` 消除告警），绕开 libc/libSystem 导出层防止再次进入自己的 `open` 包装；配合 `static __thread int t_in_hook` 线程局部重入标志。包装函数调用原函数后立即保存 `errno`，写日志结束恢复 `errno` 再返回；`read` 日志只记 `fd` 和返回字节数（`bytes`），绝不记录缓冲区内容。`dlsym` 判错顺序必须先 `(void)dlerror()` 清错、再 `dlsym`、后查 `dlerror()`；解析失败置 `g_hookInitFailed=1`，包装函数返回 `-1`/`ENOSYS`，不跳 NULL 指针。
8. **dylib 劫持成立前提与 `@rpath`/`@loader_path`/`dlopen` 语义**。把同名 `<DYLIB_NAME>` 放进目录**不会自动被加载**：dyld 只在需要解析某个库依赖（`LC_LOAD_DYLIB`、`LC_LOAD_WEAK_DYLIB`）或执行 `dlopen` 时才搜索目录。`@loader_path` 指 Mach-O 主二进制所在目录（若出现在依赖库自身命令里，相对于该依赖所在目录解析）；`@executable_path` 指主可执行文件目录；`@rpath` 由主可执行文件（或加载链中各 dylib）的 `LC_RPATH` 列表依次展开，用 `otool -l` 查 `LC_RPATH` 下的 `path` 行、`otool -L` 查库依赖名（`DYLD_PRINT_RPATHS=1` 可让 dyld 把 rpath 展开诊断输出到 stderr，格式随版本变化）。弱链接 `LC_LOAD_WEAK_DYLIB` 缺失时宿主仍能启动（符号未绑定则访问会崩，纯预加载 constructor 依赖则不崩），因此缺失库一旦在搜索目录出现就会被抢先加载——这是经典 dylib 劫持面。`dlopen("<DYLIB_NAME>", RTLD_LAZY)` 传裸文件名（不含 `/`）时 dyld 按 `DYLD_LIBRARY_PATH`、（非受限进程的）当前工作目录及默认回退路径搜索；`RTLD_LAZY` 表示函数符号延迟到首次调用时绑定（非函数符号与重定位初始化仍在加载期处理），`constructor` 无论 `RTLD_LAZY` 还是 `RTLD_NOW` 都在 `dlopen` 返回前执行。`otool -l` 的 `LC_RPATH` 用 `@loader_path/rpath_lab` 时，本卡 `hijack-run --search-dir <展开后目录>` 放置同名库，并通过 `dlopen`/`child` 或宿主自身引用验证加载。
9. **`codesign` 输出走 stderr 与 `otool`/`csrutil` 判读**。`codesign -dv --verbose=2 <路径>` 的 `Identifier`、`Format`、`CodeDirectory ... flags=0x...( ...)`、`Signature=adhoc`（或签名信息）、`TeamIdentifier=<值或 not set>` 均写到 **stderr**，stdout 为空；只看 stdout 会误以为命令没输出。`codesign` 返回码 0 只表示命令执行成功（如 `-d` 显示模式对已签名文件返回 0），验证签名完整性须另用 `codesign -v --strict <路径>`。`otool -L` 与 `otool -l` 主要输出到 stdout。`csrutil status` 输出到 stdout，普通用户可读；`log show` 默认受日志隐私与保留策略限制（部分字段显示 `<private>`，历史窗口短，查询进程为 `dyld` 的日志时非管理员/无完整磁盘访问权限可能只能看到部分条目或需加权限），不能因 `log show` 没查到就断定未发生预加载失败。`vmmap <pid>` 需目标进程存活且当前用户有权检查该进程（对 hardened runtime `get-task-allow` 关闭或他用户进程会受限），秒退目标容易采空，本卡提供 `--hold-ms` 拉长 child 存活窗口便于外部 `vmmap` 采样。
10. **ATT&CK 编号核对结论**。① **`T1574.006`** = Hijack Execution Flow: **Dynamic Linker Hijacking**（<https://attack.mitre.org/techniques/T1574/006/>）：`DYLD_INSERT_LIBRARIES` 这类动态链接器预加载环境变量属于动态链接器劫持范畴；库内 Linux 侧交叉证据见 [Linux进程注入与内存执行/检测映射](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/检测映射.md)（`T1574.006 Dynamic Linker Hijacking`）与归档 Sigma 规则 `lnx_auditd_ld_so_preload_mod.yml`（标签 `attack.t1574.006`），库内未归档 macOS 专用规则页，macOS 归属按 MITRE 官方条目与 dyld 机制核对。② **`T1574.004`** = Hijack Execution Flow: **Dylib Hijacking**（<https://attack.mitre.org/techniques/T1574/004/>）：对应在 `@rpath`/`@loader_path` 搜索路径放置同名 `<DYLIB_NAME>` 及利用可写目录 `dlopen` 加载的 dylib 劫持变体（库内未归档该子技术专页，编号与名称按官方公开条目核对，不写成库内原文摘录）。③ **`T1059.004`** = Command and Scripting Interpreter: **Unix Shell**（<https://attack.mitre.org/techniques/T1059/004/>）：库内 [02-脚本解释器测试定义注释](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/02-脚本解释器测试定义注释.md)「T1059.004：Unix Shell」已核对名称；它对应 `sh -c 'DYLD_INSERT_LIBRARIES=... <TEST_PROGRAM>'` 或脚本包装设置环境变量并启动程序这一**落地执行手段**，是辅助映射而非每次 shell 调用都算劫持。预加载与搜索路径注入发生在正常 `exec`/加载流程内，**不等于**跨进程内存写入型进程注入 `T1055`，一般不产生跨进程内存写入行为。

## 配置、占位符与日志

本卡用到的占位符如下：`<CONFIG_FILE>`、`<LOG_LEVEL>` 为 D02 第 2.4 节已登记项；`<DYLIB_PATH>`、`<DYLIB_NAME>`、`<TEST_PROGRAM>`、`<LOG_PATH>`、`<BACKUP_PATH>` 为清单行给定的卡级占位符（沿用 D02 四层注入、JSON 小写下划线字段与 `CSKF_<NAME>` 环境变量规则；跨卡复用前应由维护者登记 D02 第 2 节并同步术语表，本卡按要求只写目标文件、不改公共表）。源码不写尖括号字面量，只读合并后的值与 `CSKF_*_DEFAULT` 宏。

| 占位符 | 类型与默认值（本卡隔离默认值） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<DYLIB_PATH>`（清单行） | path，默认 `./evil.dylib`；≤1023 字符、不含控制字符 | `dylib_path` | `CSKF_DYLIB_PATH` | `CSKF_DYLIB_PATH_DEFAULT` | `--dylib-path` | 自备钩子 dylib 完整路径；`run-insert` 注入值，`--expect ok` 要求存在，`--expect missing` 允许不存在 |
| `<DYLIB_NAME>`（清单行） | string（文件名），默认 `evil.dylib`；以 `.dylib` 结尾、仅 `[A-Za-z0-9_.-]`、不含 `..` 与 `/`、长度 6–128 | `dylib_name` | `CSKF_DYLIB_NAME` | `CSKF_DYLIB_NAME_DEFAULT` | `--dylib-name` | 搜索路径放置的同名文件与 `dlopen`/加载列表核对名；若 rpath 宿主导入名不同须改成宿主依赖名 |
| `<TEST_PROGRAM>`（清单行） | path，默认 `./dyld_dylib_lab`（本程序自身，自动以 `child` 模式调用）；外部自备程序用 `--` 传参 | `test_program` | `CSKF_TEST_PROGRAM` | `CSKF_TEST_PROGRAM_DEFAULT` | `--test-program` | 被测宿主可执行文件；正常注入路径要求未启用 hardened runtime/library validation |
| `<LOG_PATH>`（清单行） | path，默认 `./hook_dylib.jsonl`；非系统目录、UTF-8 JSONL 追加写、权限 `0600` | `log_path` | `CSKF_LOG_PATH` | `CSKF_LOG_PATH_DEFAULT` | `--log-path` | 钩子写 JSONL 与 child 读写临时 `.io` 文件的基准路径；经子进程环境变量传入 |
| `<BACKUP_PATH>`（清单行） | path，默认 `./evil.dylib.bak`；非系统目录，不得与库/程序/日志路径相同 | `backup_path` | `CSKF_BACKUP_PATH` | `CSKF_BACKUP_PATH_DEFAULT` | `--backup-path` | 同名文件覆盖前备份位置；原同名文件不存在时改用 `<BACKUP_PATH>.absent` 独占标记文件 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与尾随逗号 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 控制程序 `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自有选项（非 D02 占位符，不扩展公共表）：`--search-dir <dir>`（`hijack-*`/`run-dlopen` 使用的用户可写自建搜索目录；默认 `hijack-*` 用 `./rpath_lab`，`run-dlopen` 用 `<DYLIB_PATH>` 所在目录）、`--expect ok|missing|restricted`（默认 `ok`）、`--harden-copy`（仅作用于 `<TEST_PROGRAM>` 临时副本加 `--options runtime`）、`--dlsym-call`（child 经 `dlsym(RTLD_DEFAULT, ...)` 调用 `open`/`read` 演示符号查找顺序）、`--dlopen-rpath`（`dlopen("@rpath/<DYLIB_NAME>", RTLD_LAZY)` 对照 `@rpath` 展开）、`--dyld-print-libs`（子进程设 `DYLD_PRINT_LIBRARIES=1`）、`--hold-ms <0..30000>`（child 退出前停留毫秒数，默认 0，便于外部 `vmmap` 采样）、`--selftest`、`--help`。

合并顺序严格为命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 编译期默认宏。默认配置不存在跳过文件层并记 WARN；显式 `--config` 或 `CSKF_CONFIG` 指定但不存在退出 1（`E_ARG`），读取被拒退出 4（`E_PERM`）；JSON 语法错误、BOM、非 UTF-8、重复键、尾随内容或超 1 MiB 退出 3（`E_JSON`），已知 JSON 字段非字符串退出 3（`E_VERIFY`），字段值格式或枚举非法退出 1（`E_ARG`）。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验；不含真实令牌、凭据与主机名）：

```json
{
  "dylib_path": "/tmp/cskf-dyld-lab/evil.dylib",
  "dylib_name": "evil.dylib",
  "test_program": "/tmp/cskf-dyld-lab/dyld_dylib_lab",
  "log_path": "/tmp/cskf-dyld-lab/hook_dylib.jsonl",
  "backup_path": "/tmp/cskf-dyld-lab/evil.dylib.bak",
  "log_level": "INFO"
}
```

条件：仅在已做快照的隔离虚拟机与自建 `/tmp/cskf-dyld-lab` 目录使用（`/tmp` 在 macOS 经 `realpath` 解析为 `/private/tmp`，本卡路径黑名单放行 `/private/tmp`，拒绝 `/private/etc` 等系统子路径）；JSON 不支持注释与尾随逗号；测试后删除，不提交入库。
检测/噪声：读取配置只产生本地文件读；控制程序 `stderr` 的 `config.loaded` 只记日志级别、库名与各路径 basename 前缀摘要，不打印完整配置原文或环境变量全量；未知字段仅计数记一次 WARN，不打印字段值。

钩子库向 `<LOG_PATH>`、控制程序向 **`stderr`** 写 D02 第 4 节 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（钩子为 `dyldlab_hook`，控制端为 `dyldlab`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符、JSON 转义），可选 `err`（`E_*` 短码加简短原因）与 `bytes`（非负才输出，无该值时省略）。钩子事件：`hook.ctor`、`hook.init_failed`、`hook.open`、`hook.read`、`hook.dtor`、`hook.log_open_failed`；控制端事件：`config.loaded`、`config.default_missing`、`config.unknown_fields`、`inspect.codesign`、`inspect.rpath`、`inspect.sip`、`inspect.otool`、`insert.ok`、`insert.expected_missing`、`insert.expected_restricted`、`insert.rejected`、`hijack.placed`、`hijack.cleaned`、`dlopen.ok`、`dlopen.failed`、`selftest.ok`、`fatal`。

一组虚构的 JSONL 示例（时间戳为示意值，前两条在 `<LOG_PATH>`，其余为控制端 `stderr`，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.101Z","level":"INFO","component":"dyldlab_hook","event":"hook.ctor","session_id":"","task_id":"","rc":0,"msg":"constructor ran open_read_resolved=1 image=evil.dylib"}
{"ts":"2026-12-23T08:00:00.104Z","level":"INFO","component":"dyldlab_hook","event":"hook.open","session_id":"","task_id":"","rc":0,"msg":"open forwarded file=hook_dylib.jsonl.io flags=0x202 fd=3 errno=0"}
{"ts":"2026-12-23T08:00:00.110Z","level":"INFO","component":"dyldlab","event":"inspect.codesign","session_id":"","task_id":"","rc":0,"msg":"codesign target flags=0x2 hardened_runtime=0 team=not set"}
{"ts":"2026-12-23T08:00:00.145Z","level":"INFO","component":"dyldlab","event":"insert.ok","session_id":"","task_id":"","rc":0,"msg":"insert observed: child_rc=0 ctor_seen=1 image_loaded=1 log_added=412","bytes":412}
{"ts":"2026-12-23T08:00:00.211Z","level":"ERROR","component":"dyldlab","event":"fatal","session_id":"","task_id":"","rc":3,"msg":"aborted","err":"E_VERIFY: inserted dylib rejected by dyld: Library not loaded"}
```

条件：`<LOG_PATH>` 所在目录对运行子进程的用户可写；钩子日志权限为 `0600`（`O_CREAT` 时按 umask 收敛，已存在文件权限沿用）；用 `jq -c .` 逐行校验。若 `<LOG_PATH>` 打不开，钩子只向 `stderr`（fd 2）降级写一次 `hook.log_open_failed` 单行 JSON 后继续运行，不杀死宿主。
检测/噪声：`<LOG_PATH>` 与 `stderr` JSONL 都是实验自产记录，**不是系统遥测**，被注入进程可以伪造、删除或阻断；防守定性必须结合系统侧 `vmmap`、dyld/统一日志、签名核对或 Endpoint Security 事件交叉验证。`hook.open` 只记录文件名 basename、flags 与 fd/errno，不记录文件内容或绝对路径全文。

| 退出码 | 短码 | 触发场景（本卡控制程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；`inspect` 核对完成；`run-insert --expect ok` 观测到加载，`--expect missing` 复现 `could not load inserted library`/`Library not loaded`，`--expect restricted` 确认库未加载；`run-dlopen` 加载成功；`hijack-setup`/`hijack-run`（含自动还原）/`hijack-clean`/`clean` 成功 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知子命令或参数、缺值；`--log-level`/`--expect` 非枚举；`<DYLIB_NAME>` 非 `.dylib` 纯文件名或含 `..`；`<LOG_PATH>`/`<BACKUP_PATH>` 指向系统目录或相互冲突；`--hold-ms` 越界；显式 `--config` 不存在；`--expect ok` 或 `run-dlopen` 找不到指定库文件；`hijack-setup` 目标目录不可写或已有未清理备份 |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | `posix_spawn`/`pipe`/`fork` 失败；`runCapture` 子进程超时（已 `SIGKILL` 回收并记 `E_TIMEOUT`）；`codesign` 给临时 hardened 副本签名失败以外的内部工具异常；配置读取出非权限 I/O 错误 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 非法/BOM/非 UTF-8/重复键/超 1 MiB/尾随内容（`E_JSON`）；JSON 已知字段非字符串（`E_VERIFY`）；`--expect ok` 下 dyld 拒绝加载（`could not load inserted library`/`Library not loaded`/`code signature` 等）或库未映射且无钩子日志；`--expect missing`/`restricted` 现象与预期相反；`run-dlopen` 的 `dlopen` 失败；`<TEST_PROGRAM>` 非 Mach-O 导致 `otool` 核对失败；自检断言失败 |
| 4 | `E_PERM` | 配置文件读取权限被拒；`open`/`O_NOFOLLOW` 打开日志、备份、标记或放置文件遇 `EACCES`/`EPERM`（含沙盒/隐私保护拒绝）；`codesign` 因权限无法写临时副本（非权限原因归 3） |

构建：按序拼合各段（去掉段标注行或直接用完整文本）保存为 `dyld_dylib_lab.c` 后执行：`clang -std=c11 -O2 -Wall -Wno-deprecated-declarations -DCSKF_DYLIB_HOOK -dynamiclib -o evil.dylib dyld_dylib_lab.c -framework Foundation && codesign -s - evil.dylib && clang -std=c11 -O2 -Wall -Wno-deprecated-declarations -o dyld_dylib_lab dyld_dylib_lab.c -framework Foundation`（Xcode CLT `clang` 15+；arm64 链接默认已 ad-hoc 签名，`codesign -s -` 幂等确保签名有效；若目标有 `LC_RPATH` 需求，编译自备宿主可加 `-Wl,-rpath,@executable_path/rpath_lab`；本卡控制端 `-dynamiclib` 分支不引用 child/主入口，控制端二进制也不导出钩子 `open`/`read`，互不污染；产物不提交）
清单 `evil.c` 原命令等价提取与构建：`sed -n -e '/^\/\/ CSKF_EXTRACT_INCLUDES_BEGIN$/,/^\/\/ CSKF_EXTRACT_INCLUDES_END$/p' -e '/^\/\/ CSKF_EXTRACT_HOOK_BEGIN$/,/^\/\/ CSKF_EXTRACT_HOOK_END$/p' dyld_dylib_lab.c | sed -e '/^\/\/ CSKF_EXTRACT_/d' -e '/^\/\/ dyld_dylib_lab\.c 第 /d' > evil.c && clang -dynamiclib -o <DYLIB_NAME> evil.c -framework Foundation`（提取出的 `evil.c` 为自包含纯 C 钩子文件，不含控制端代码与 `#ifdef` 包装，可直接执行清单原命令；`codesign -s - <DYLIB_NAME>` 可在字节被改动后补 ad-hoc 签名）
校验：`clang -fsyntax-only -std=c11 -Wall -Wno-deprecated-declarations dyld_dylib_lab.c && clang -fsyntax-only -std=c11 -Wall -Wno-deprecated-declarations -DCSKF_DYLIB_HOOK dyld_dylib_lab.c`（macOS CLT 下两种分支零语法错误退出 0；拼合后未定义宏校验可加 `-Werror=undef` 不适用，故用 `-Werror` 非必需）；离线自检：`./dyld_dylib_lab --selftest`（只合并内存/可选默认配置并跑纯内存断言，期望 stdout 末尾 `selftest ok` 且退出码 0，不联网、不启动子进程、不加载 dylib、不写文件）；`jq -e . cskf.json >/dev/null && jq -c . hook_dylib.jsonl >/dev/null` 校验配置与钩子日志格式

## 代码单元

源码按职责分为 15 段，每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。各段按源码顺序拼合（去掉每块首行 `// dyld_dylib_lab.c 第 n/15 段：...` 标注）即得完整单文件 `dyld_dylib_lab.c`：加 `-DCSKF_DYLIB_HOOK` 只编译第 1 段公共区与第 2–3 段钩子分支（生成 `evil.dylib`），不加该宏只编译第 1 段与第 4–15 段控制/被测分支（生成 `<TEST_PROGRAM>`）。源码所有路径与名称都从四层配置读取，不硬编码清单尖括号占位符。

### 1. 文件头、公共头文件提取区与编译期默认宏

本段给出 `_DARWIN_C_SOURCE`（使 `-std=c11` 严格模式下仍声明 `RTLD_NEXT`、`Dl_info`、`strdup`、`clock_gettime` 等 Darwin 接口）与双分支共用的头文件，夹在 `CSKF_EXTRACT_INCLUDES_BEGIN/END` 标记之间供清单 `evil.c` 提取；随后是钩子用到的 `CSKF_LOG_PATH_DEFAULT` 宏（同样放在提取区内）与其余 6 个控制端默认宏，最后打开 `#ifdef CSKF_DYLIB_HOOK` 并放置钩子提取起点标记。所有默认值只是当前目录下的隔离相对路径/文件名，可通过四层注入覆盖。

```c
// dyld_dylib_lab.c 第 1/15 段：文件头、公共头文件提取区与编译期默认宏
// CSKF_EXTRACT_INCLUDES_BEGIN
#ifndef _DARWIN_C_SOURCE
#define _DARWIN_C_SOURCE 1  // 暴露 Darwin/POSIX 扩展：RTLD_NEXT、Dl_info、dladdr、strdup、clock_gettime
#endif
#include <stdio.h>          // snprintf / vsnprintf / fprintf（仅内存格式化与 stderr，不在钩子里用 stdio 写日志）
#include <stdlib.h>         // getenv / setenv / atoi / strtoul / malloc / free / exit
#include <string.h>         // strlen / strcmp / strncmp / strstr / strrchr / memcpy / memcmp / memchr
#include <stdint.h>         // uint64_t 等定宽整数类型
#include <stdbool.h>        // bool / true / false
#include <stdarg.h>         // va_list：open 的 mode 参数与格式化助手
#include <errno.h>          // errno 保存与 EACCES/EPERM/ENOENT/EINTR/ENOSYS 分类
#include <ctype.h>          // isspace / isdigit / isxdigit / isalnum（转 unsigned char 后调用）
#include <limits.h>         // PATH_MAX 上限参考
#include <unistd.h>         // read / write / close / unlink / chdir / lseek / usleep / getpid / syscall
#include <fcntl.h>          // open 标志 O_CREAT/O_TRUNC/O_NOFOLLOW 与 F_SETFL/O_NONBLOCK
#include <dlfcn.h>          // dlopen / dlclose / dlsym / dlerror / dladdr / RTLD_NEXT / RTLD_LAZY
#include <spawn.h>          // posix_spawn 与 file_actions，避免 fork 后多线程/ObjC 子进程风险
#include <signal.h>         // SIGKILL：超时回收卡住的被测子进程
#include <poll.h>           // poll：同时排空 stdout/stderr 两个管道防管道缓冲满死锁
#include <time.h>           // clock_gettime / gmtime_r / nanosleep
#include <sys/time.h>       //  timeval 兼容声明
#include <sys/types.h>      // ssize_t / mode_t / pid_t
#include <sys/wait.h>       // waitpid / WNOHANG / WIFEXITED / WEXITSTATUS / WIFSIGNALED / WTERMSIG
#include <sys/stat.h>       // stat / lstat / chmod（大小、权限与文件类型核对）
#include <sys/syscall.h>    // SYS_open / SYS_write / SYS_close：绕过导出包装直发 BSD 系统调用
#include <mach-o/dyld.h>    // _dyld_image_count / _dyld_get_image_name / _NSGetExecutablePath
extern char **environ;      // 进程环境指针数组（构造子进程 envp 时复制非 DYLD_* 项）
#ifndef CSKF_LOG_PATH_DEFAULT
#define CSKF_LOG_PATH_DEFAULT "./hook_dylib.jsonl"  // 隔离默认日志，可被 CSKF_LOG_PATH 覆盖
#endif
// CSKF_EXTRACT_INCLUDES_END
#ifndef CSKF_DYLIB_PATH_DEFAULT
#define CSKF_DYLIB_PATH_DEFAULT "./evil.dylib"
#endif
#ifndef CSKF_DYLIB_NAME_DEFAULT
#define CSKF_DYLIB_NAME_DEFAULT "evil.dylib"
#endif
#ifndef CSKF_TEST_PROGRAM_DEFAULT
#define CSKF_TEST_PROGRAM_DEFAULT "./dyld_dylib_lab"
#endif
#ifndef CSKF_BACKUP_PATH_DEFAULT
#define CSKF_BACKUP_PATH_DEFAULT "./evil.dylib.bak"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifdef CSKF_DYLIB_HOOK
// CSKF_EXTRACT_HOOK_BEGIN
```

条件：见卡头前提；需 Xcode CLT `clang` 15+ 与 macOS 13/14 SDK 头文件；所有默认宏值只指向当前目录普通文件，不含真实主机、凭据或尖括号占位字面量。
检测/噪声：无独立行为，随主流程触发；本段只有头文件包含、宏与 `environ` 声明，不产生文件、进程或网络事件。

### 2. 钩子分支（一）：JSONL 内存拼接与原始系统调用落盘

本段只在 `-DCSKF_DYLIB_HOOK` 下编译，实现钩子专用的时间格式化 `hookIsoTime`、字符串 JSON 转义 `hookEsc`、截断安全的追加格式化 `bufAddf` 与日志写出 `hookEmit`。`hookEmit` 全程使用 `syscall(SYS_open/SYS_write/SYS_close, ...)` 直发 BSD 系统调用而不走 `open`/`write` 导出符号，避免触发本库的同名包装器造成递归；日志权限 `0600`、追加写、单行小于 4 KiB，`<LOG_PATH>` 不可写时仅向 fd 2 降级写一次错误记录，绝不 `exit` 或抛错杀死宿主进程。

```c
// dyld_dylib_lab.c 第 2/15 段：钩子分支（一）日志内存拼接与原始系统调用落盘
static int (*g_real_open)(const char *, int, ...) = NULL;   // dlsym(RTLD_NEXT,"open") 缓存
static ssize_t (*g_real_read)(int, void *, size_t) = NULL;  // dlsym(RTLD_NEXT,"read") 缓存
static volatile int g_hookInitFailed = 0, g_hookResolved = 0, g_hookFallbackDone = 0;
static __thread int t_in_hook = 0;  // 线程局部重入保护：防止包装函数间接调用自身

// bufAddf：在 buf[0..cap) 的 off 偏移处追加格式化文本并返回新偏移；超出剩余容量时截断写入且偏移不超过 cap。
static size_t bufAddf(char *buf, size_t cap, size_t off, const char *fmt, ...) {
    if (off >= cap) return cap - 1;  // 始终保留结尾 NUL 位置
    va_list ap; va_start(ap, fmt);
    int n = vsnprintf(buf + off, cap - off, fmt, ap);
    va_end(ap);
    if (n < 0) return off;  // 编码异常保持原偏移，不制造负长度
    size_t wrote = (size_t)n < cap - off ? (size_t)n : cap - off - 1;
    return off + wrote;     // 返回实际写入长度，后续调用从安全位置继续覆盖 NUL
}

// hookEsc：把 msg/err 转义为不含外层引号的 JSON 字符串内容；截断至 cap-1，绝不越界。
static void hookEsc(char *dst, size_t cap, const char *src) {
    size_t o = 0;
    for (const unsigned char *p = (const unsigned char *)(src ? src : ""); *p && o + 7 < cap; ++p) {
        if (*p == '"' || *p == '\\') { dst[o++] = '\\'; dst[o++] = (char)*p; }
        else if (*p < 0x20) { o += (size_t)snprintf(dst + o, cap - o, "\\u%04x", *p); }
        else dst[o++] = (char)*p;  // UTF-8 多字节按字节原样保留
    }
    dst[o] = '\0';
}

// hookIsoTime：生成 RFC 3339 UTC 毫秒时间戳写入 out[40]；clock_gettime 失败退化为零时间占位而非崩溃。
static void hookIsoTime(char out[40]) {
    struct timespec ts; struct tm tmv;
    if (clock_gettime(CLOCK_REALTIME, &ts) != 0) { strcpy(out, "1970-01-01T00:00:00.000Z"); return; }
    gmtime_r(&ts.tv_sec, &tmv);  // gmtime_r 为可重入版本，不碰全局时区静态缓冲
    snprintf(out, 40, "%04d-%02d-%02dT%02d:%02d:%02d.%03ldZ",
             tmv.tm_year + 1900, tmv.tm_mon + 1, tmv.tm_mday, tmv.tm_hour, tmv.tm_min, tmv.tm_sec, ts.tv_nsec / 1000000);
}

// rawWriteAll：用 SYS_write 循环写完 n 字节；EINTR 重试，其他失败立即返回（返回值忽略，日志失败不改宿主退出码）。
static void rawWriteAll(int fd, const char *buf, size_t n) {
    while (n > 0) {
        long w = syscall(SYS_write, fd, buf, n);
        if (w < 0) { if (errno == EINTR) continue; break; }
        if (w == 0) break;
        buf += w; n -= (size_t)w;  // 处理部分写入，推进剩余长度
    }
}

// hookEmit：按 D02 第 4 节向 <LOG_PATH> 追加单行 JSON Lines；失败仅向 stderr 降级一次。bytes < 0 时省略可选 bytes 字段。
static void hookEmit(const char *level, const char *event, int rc, const char *msg,
                     const char *err, long long bytes) {
    char ts[40], emsg[512], eerr[512], line[3600];
    hookIsoTime(ts); hookEsc(emsg, sizeof(emsg), msg); hookEsc(eerr, sizeof(eerr), err);
    size_t off = bufAddf(line, sizeof(line), 0,
        "{\"ts\":\"%s\",\"level\":\"%s\",\"component\":\"dyldlab_hook\",\"event\":\"%s\","
        "\"session_id\":\"\",\"task_id\":\"\",\"rc\":%d,\"msg\":\"%s\"", ts, level, event, rc, emsg);
    if (err) off = bufAddf(line, sizeof(line), off, ",\"err\":\"%s\"", eerr);
    if (bytes >= 0) off = bufAddf(line, sizeof(line), off, ",\"bytes\":%lld", bytes);
    off = bufAddf(line, sizeof(line), off, "}\n");
    const char *path = getenv("CSKF_LOG_PATH");  // 每次读取以支持调用方按子进程注入路径
    if (!path || !*path) path = CSKF_LOG_PATH_DEFAULT;
    int fd = (int)syscall(SYS_open, path, O_WRONLY | O_CREAT | O_APPEND, 0600);
    if (fd < 0) {  // 降级路径仅写一次，避免在每次 read 中刷 stderr
        if (!g_hookFallbackDone) {
            g_hookFallbackDone = 1;
            char fb[512]; size_t fl = (size_t)snprintf(fb, sizeof(fb),
                "{\"ts\":\"%s\",\"level\":\"WARN\",\"component\":\"dyldlab_hook\",\"event\":\"hook.log_open_failed\","
                "\"session_id\":\"\",\"task_id\":\"\",\"rc\":4,\"msg\":\"CSKF_LOG_PATH open failed, fallback to stderr\"}\n", ts);
            rawWriteAll(2, fb, fl);
        }
        return;
    }
    rawWriteAll(fd, line, off);
    syscall(SYS_close, fd);
}
```
条件：见卡头前提；`evil.dylib` 需已链接或可被 dyld 加载（无额外私有依赖），`CSKF_LOG_PATH` 指向当前用户可写目录；`syscall` 直发 BSD 调用在 SIP `enabled` 的普通用户态同样可用。
检测/噪声：每次 `hookEmit` 产生一次对 `<LOG_PATH>` 的打开、追加写与关闭（EDR/Endpoint Security 文件事件或 FIM 可观测）；日志内容只含时间、事件名、rc 与调用方传入的短摘要，`err` 字段限 512 字节转义缓冲。

### 3. 钩子分支（二）：`dlsym(RTLD_NEXT)` 解析、`constructor`/`destructor` 与 `open`/`read` 转发

本段实现符号解析 `resolveHookSyms`、库入口/出口构造函数与两个导出包装函数。`constructor` 在 `main` 前执行：记录自身 `dladdr` 路径到 `CSKF_HOOK_IMAGE` 环境标记、写入 `<LOG_PATH>` 并解析 `open`/`read`；解析失败只置失败标志返回 `ENOSYS`，不退出宿主。`open` 只在 `O_CREAT` 时读 `va_arg(ap, int)` 转换 `mode_t`；包装函数保存原调用 `errno`，只记录 basename 与数值结果后恢复 `errno`。段末 `// CSKF_EXTRACT_HOOK_END` 与 `#else` 保证钩子提取块完整闭合且拼合文件分支互斥。

```c
// dyld_dylib_lab.c 第 3/15 段：钩子分支（二）dlsym 解析、ctor/dtor 与 open/read 包装转发
// resolveHookSyms：用 RTLD_NEXT 查找调用者之后的 open/read 实现并缓存；返回 1 成功，0 失败并置 g_hookInitFailed。
static int resolveHookSyms(void) {
    if (g_hookResolved) return !g_hookInitFailed;  // 幂等：只解析一次
    (void)dlerror();  // 清掉历史 dlerror，遵循「先清错、后 dlsym、再查错」顺序
    void *symOpen = dlsym(RTLD_NEXT, "open");
    const char *err1 = dlerror();
    (void)dlerror();
    void *symRead = dlsym(RTLD_NEXT, "read");
    const char *err2 = dlerror();
    g_hookResolved = 1;
    if (err1 || err2 || !symOpen || !symRead) { g_hookInitFailed = 1; return 0; }
    // 用 memcpy 把 void* 拷入函数指针，避免 C 标准严格别名与 -Wcast-function-type 告警
    memcpy(&g_real_open, &symOpen, sizeof(g_real_open));
    memcpy(&g_real_read, &symRead, sizeof(g_real_read));
    return 1;
}

// cskfHookCtor：库加载初始化入口；写环境标记供 child 核对，解析原函数并记录 hook.ctor；失败只记日志不 exit。
__attribute__((constructor)) static void cskfHookCtor(void) {
    Dl_info info; memset(&info, 0, sizeof(info));
    // dladdr 以当前函数地址定位所属 Mach-O 映像，取 dli_fname 作为实际加载路径
    dladdr((const void *)&cskfHookCtor, &info);
    const char *selfPath = info.dli_fname ? info.dli_fname : "unknown";
    setenv("CSKF_HOOK_CTOR_RAN", "1", 1);  // 子进程内 getEnv 可核对的加载标记，不依赖外部文件
    setenv("CSKF_HOOK_IMAGE", selfPath, 1);
    int ok = resolveHookSyms();
    char base[256]; snprintf(base, sizeof(base), "%s", strrchr(selfPath, '/') ? strrchr(selfPath, '/') + 1 : selfPath);
    hookEmit(ok ? "INFO" : "ERROR", ok ? "hook.ctor" : "hook.init_failed", ok ? 0 : 3,
             ok ? "constructor ran; open/read resolved via RTLD_NEXT" : "dlsym RTLD_NEXT failed; wrappers return ENOSYS",
             ok ? NULL : "E_VERIFY: dlsym RTLD_NEXT returned error", (long long)strlen(base));
}

// cskfHookDtor：进程退出或 dlclose 真正卸载库时执行，只写一条 DEBUG 记录证明析构时机。
__attribute__((destructor)) static void cskfHookDtor(void) {
    hookEmit("DEBUG", "hook.dtor", 0, "destructor entered (process exit or dlclose)", NULL, -1);
}

// open：覆盖 libSystem 导出符号 open；仅 O_CREAT 读取 mode，经原函数打开后写 hook.open 并恢复原 errno。
int open(const char *path, int flags, ...) {
    mode_t mode = 0;
    if (flags & O_CREAT) {  // Darwin 无 O_TMPFILE；mode_t 经默认提升以 int 传入
        va_list ap; va_start(ap, flags);
        int rawMode = va_arg(ap, int);
        va_end(ap);
        mode = (mode_t)rawMode;
    }
    if (!t_in_hook && !g_real_open) (void)resolveHookSyms();  // 防 ctor 前已有调用进入：惰性兜底解析
    if (g_hookInitFailed || !g_real_open) { errno = ENOSYS; return -1; }
    int fd; int savedErrno;
    t_in_hook = 1;  // 进入包装区，内部若间接触发同库符号不再重复记日志
    fd = (flags & O_CREAT) ? g_real_open(path, flags, mode) : g_real_open(path, flags);
    savedErrno = errno;  // 立即保存原调用 errno，写日志的系统调用可能改写它
    const char *bn = path ? strrchr(path, '/') : NULL;
    bn = bn ? bn + 1 : (path ? path : "<null>");
    char msg[256]; snprintf(msg, sizeof(msg), "open forwarded file=%.100s flags=0x%x fd=%d errno=%d",
                            bn, (unsigned)flags, fd, savedErrno);
    hookEmit(fd >= 0 ? "INFO" : "WARN", "hook.open", fd >= 0 ? 0 : (savedErrno == EACCES || savedErrno == EPERM ? 4 : 1),
             msg, fd >= 0 ? NULL : "open returned -1 (errno preserved)", -1);
    t_in_hook = 0;
    errno = savedErrno;  // 恢复调用方可见 errno，保持与未挂钩行为一致
    return fd;
}

// read：覆盖导出 read；只记录 fd 与返回字节数到 bytes/msg，绝不读取或输出 buf 内容（D02 脱敏）。
ssize_t read(int fd, void *buf, size_t nbyte) {
    if (!t_in_hook && !g_real_read) (void)resolveHookSyms();
    if (g_hookInitFailed || !g_real_read) { errno = ENOSYS; return -1; }
    t_in_hook = 1;
    ssize_t r = g_real_read(fd, buf, nbyte);
    int savedErrno = errno;
    char msg[256]; snprintf(msg, sizeof(msg), "read forwarded fd=%d ret=%zd errno=%d", fd, r, savedErrno);
    hookEmit("DEBUG", "hook.read", r >= 0 ? 0 : (savedErrno == EACCES || savedErrno == EPERM ? 4 : 1), msg, NULL,
             r >= 0 ? (long long)r : 0);
    t_in_hook = 0;
    errno = savedErrno;
    return r;
}
// CSKF_EXTRACT_HOOK_END
#else  /* CSKF_DYLIB_HOOK：以下第 4–15 段为控制程序与自备被测子进程分支 */
```
条件：见卡头前提；`constructor` 由 dyld 在重定位完成后、`main` 前自动调用；包装函数仅在 `CSKF_DYLIB_HOOK` 下编译，不会污染控制程序自身符号。
检测/噪声：`hook.ctor` 与 `hook.open`/`hook.read` 写入 `<LOG_PATH>`（自产可篡改证据）；`setenv` 修改的是目标进程内环境块，`CSKF_HOOK_CTOR_RAN` 可由同进程 `child` 读取核对；`read` 默认 DEBUG 级且钩子内部不按 `CSKF_LOG_LEVEL` 过滤 DEBUG——注意大量读会写多行 `<LOG_PATH>`（隔离测试文件仅 24 字节，量很小）。

### 4. 控制端常量、配置/结果结构体与 JSON Lines 日志

本段开始 `#else` 控制端分支：定义 6 个可配置字段索引、`CfgItem`（保存四层来源候选与合并结果）与 `Options`（命令、开关、搜索目录与外部参数）；全局捕获缓冲 `g_capOut`/`g_capErr` 供第 9 段执行器复用。实现级别映射 `levelOf`、控制端 `bufAddf`/`jsonEsc`/`utcNow`、`emitLog`（写 `stderr`，组件名固定 `dyldlab`）与 `failRc`（记录短码和原因并返回对应退出码，不立即 `exit`，以便调用方先清理临时副本）。

```c
// dyld_dylib_lab.c 第 4/15 段：控制端常量、配置/结果结构体与 JSON Lines 日志
enum { IDX_DYLIB_PATH = 0, IDX_DYLIB_NAME, IDX_TEST_PROGRAM, IDX_LOG_PATH, IDX_BACKUP_PATH, IDX_LOG_LEVEL, IDX_COUNT };
typedef struct {
    const char *name, *jsonKey, *envKey, *defVal;  // 逻辑名、JSON 键、CSKF_ 环境变量名、编译默认宏
    char cli[1024], jsonVal[1024], value[1024];     // 命令行候选、JSON 候选、最终合并值
    int jsonHas, jsonTypeBad;                      // JSON 是否存在字符串值、是否类型非字符串
} CfgItem;
typedef struct {
    CfgItem items[IDX_COUNT];                      // 六项配置按枚举下标索引
    char configPath[1024], searchDir[1024];        // 配置文件路径、同名放置搜索目录
    int explicitConfig, searchDirSet;              // 是否显式指定 config / search-dir
    const char *command, *expectMode;              // 子命令名、预期模式 ok|missing|restricted
    int selftest, hardenCopy, dlsymCall, rpathMode, dyldPrintLibs;  // 布尔开关
    unsigned holdMs;                               // child 退出前停留毫秒数 0..30000
    char extraArgs[16][512]; int extraArgc;        // `--` 之后传给外部 <TEST_PROGRAM> 的参数
} Options;
#define CAP_MAX 65536
typedef struct { char b[CAP_MAX]; size_t n; int truncated; } Cap;  // 子进程 stdout/stderr 定长捕获
static Cap g_capOut, g_capErr;                   // 单线程顺序执行子进程，复用全局捕获缓冲
static int g_logThreshold = 1;                   // 0=DEBUG,1=INFO,2=WARN,3=ERROR
static char g_errMsg[512]; static const char *g_errShort = "E_INTERNAL";

// levelOf：级别字符串映射为 0..3；非法字符串返回 -1（由校验层归类 E_ARG）。
static int levelOf(const char *s) {
    if (!strcmp(s, "DEBUG")) return 0;
    if (!strcmp(s, "INFO")) return 1;
    if (!strcmp(s, "WARN")) return 2;
    if (!strcmp(s, "ERROR")) return 3;
    return -1;
}
// bufAddf：控制端截断安全追加格式化，返回新偏移（与钩子同名函数位于互斥分支，拼合无冲突）。
static size_t bufAddf(char *buf, size_t cap, size_t off, const char *fmt, ...) {
    if (off >= cap) return cap - 1;
    va_list ap; va_start(ap, fmt);
    int n = vsnprintf(buf + off, cap - off, fmt, ap); va_end(ap);
    if (n < 0) return off;
    size_t w = (size_t)n < cap - off ? (size_t)n : cap - off - 1;
    return off + w;
}
// jsonEsc：控制端 JSON 字符串内容转义，输入 src 最长读入 maxIn 字节，输出不超 cap。
static void jsonEsc(char *dst, size_t cap, const char *src, size_t maxIn) {
    size_t o = 0;
    for (size_t i = 0; src && src[i] && i < maxIn && o + 7 < cap; ++i) {
        unsigned char c = (unsigned char)src[i];
        if (c == '"' || c == '\\') { dst[o++] = '\\'; dst[o++] = (char)c; }
        else if (c < 0x20) o += (size_t)snprintf(dst + o, cap - o, "\\u%04x", c);
        else dst[o++] = (char)c;
    }
    dst[o] = '\0';
}
// utcNow：生成 UTC 毫秒时间戳写入 out[40]；失败写固定零时刻占位。
static void utcNow(char out[40]) {
    struct timespec ts; struct tm tmv;
    if (clock_gettime(CLOCK_REALTIME, &ts) != 0) { strcpy(out, "1970-01-01T00:00:00.000Z"); return; }
    gmtime_r(&ts.tv_sec, &tmv);
    snprintf(out, 40, "%04d-%02d-%02dT%02d:%02d:%02d.%03ldZ",
             tmv.tm_year + 1900, tmv.tm_mon + 1, tmv.tm_mday, tmv.tm_hour, tmv.tm_min, tmv.tm_sec, ts.tv_nsec / 1000000);
}
// emitLog：向 stderr 写一行 D02 JSONL；低于阈值或写失败不改退出码；bytes<0 省略可选字段。
static void emitLog(int lvl, const char *levelName, const char *event, int rc, const char *msg, const char *err, long long bytes) {
    if (lvl < g_logThreshold) return;
    char ts[40], emsg[640], eerr[640], line[3800];
    utcNow(ts); jsonEsc(emsg, sizeof(emsg), msg, 200); jsonEsc(eerr, sizeof(eerr), err ? err : "", 200);
    size_t o = bufAddf(line, sizeof(line), 0,
        "{\"ts\":\"%s\",\"level\":\"%s\",\"component\":\"dyldlab\",\"event\":\"%s\","
        "\"session_id\":\"\",\"task_id\":\"\",\"rc\":%d,\"msg\":\"%s\"",
        ts, levelName, event, rc, emsg);
    if (err) o = bufAddf(line, sizeof(line), o, ",\"err\":\"%s\"", eerr);
    if (bytes >= 0) o = bufAddf(line, sizeof(line), o, ",\"bytes\":%lld", bytes);
    o = bufAddf(line, sizeof(line), o, "}\n");
    (void)o; fwrite(line, 1, strlen(line), stderr); fflush(stderr);
}
// failRc：保存退出码对应短码与原因到全局错误槽并返回 rc；由 main 统一发 fatal 日志。
static int failRc(int rc, const char *shortCode, const char *fmt, ...) {
    va_list ap; va_start(ap, fmt);
    vsnprintf(g_errMsg, sizeof(g_errMsg), fmt, ap); va_end(ap);
    g_errShort = shortCode;
    return rc;
}
```
条件：见卡头前提；`Options` 在 `parseArgs` 中先 `memset` 清零再使用；`emitLog` 的 `msg`/`err` 分别限制转义前输入 200 字节以防 JSON 转义膨胀超单行 4 KiB。
检测/噪声：`emitLog` 向 `stderr` 写日志（若调用方重定向 `2>file` 由 shell 建文件）；本段其余为内存声明与纯函数，无文件、网络或模块加载动作。

### 5. 路径白名单边界、同名文件复制与字节大小核对

本段提供安全防呆工具：`hasDirPrefix` 按目录边界匹配前缀（避免 `/usr` 误伤 `/usr2` 这类误判），`pathAllowed` 拒绝 SIP 与系统配置目录（显式放行 `/tmp` 经 `realpath` 得到的 `/private/tmp`），`validDylibName` 限制 `<DYLIB_NAME>` 为无目录、无 `..` 的 `.dylib` 纯文件名；`copyFileBytes` 用 `O_NOFOLLOW` 防符号链接逃逸逐块复制并保留权限，`fileSizeBytes` 与 `containsAny` 供日志增量与 dyld 报错特征匹配使用。

```c
// dyld_dylib_lab.c 第 5/15 段：路径边界校验、文件复制与匹配工具
// hasDirPrefix：判断路径 p 是否等于目录前缀 pre 或位于其目录子树下；按 '/' 边界比较防止相邻目录名误判。
static int hasDirPrefix(const char *p, const char *pre) {
    size_t n = strlen(pre);
    return strncmp(p, pre, n) == 0 && (p[n] == '\0' || p[n] == '/');
}

// pathAllowed：校验路径长度与字符可打印，并拒绝系统/SIP 目录；返回 1 允许、0 拒绝。注意 realpath('/tmp/...') 为 '/private/tmp/...'。
static int pathAllowed(const char *p) {
    if (!p || !*p || strlen(p) > 1023 || strcmp(p, "/") == 0) return 0;
    for (const unsigned char *c = (const unsigned char *)p; *c; ++c)
        if (*c < 0x20 || *c == 0x7f) return 0;  // 拒绝换行/控制字符污染日志与路径
    static const char *const deny[] = {"/System", "/usr", "/bin", "/sbin", "/etc", "/Library",
        "/Applications", "/private/etc", "/private/var/db", "/private/var/root", NULL};
    for (int i = 0; deny[i]; ++i) if (hasDirPrefix(p, deny[i])) return 0;
    return 1;  // 其余如 ./rel、/tmp/...（/private/tmp）、用户主目录均允许，调用方仍须确认属自建目录
}

// validDylibName：<DYLIB_NAME> 须为纯 .dylib 文件名；禁止路径分隔符与 '..'，字符限 [A-Za-z0-9_.-]。
static int validDylibName(const char *n) {
    if (!n) return 0;
    size_t len = strlen(n);
    if (len < 6 || len > 128 || strcmp(n + len - 6, ".dylib") != 0 || strstr(n, "..")) return 0;
    for (size_t i = 0; i < len; ++i) {
        unsigned char c = (unsigned char)n[i];
        if (!(isalnum(c) || c == '_' || c == '-' || c == '.')) return 0;
    }
    return 1;
}

// fileSizeBytes：返回普通文件字节数；不存在、目录或 stat 失败返回 -1（供日志前后增量对比）。
static long long fileSizeBytes(const char *path) {
    struct stat st;
    if (!path || stat(path, &st) != 0 || !S_ISREG(st.st_mode)) return -1;
    return (long long)st.st_size;
}

// copyFileBytes：以 O_NOFOLLOW 逐块复制 src 到 dst 并设置权限 mode；返回 0 成功，失败返回 D02 退出码并写 g_errMsg。
static int copyFileBytes(const char *src, const char *dst, mode_t mode) {
    int in = open(src, O_RDONLY | O_NOFOLLOW);
    if (in < 0) return failRc(errno == EACCES ? 4 : 2, errno == EACCES ? "E_PERM" : "E_INTERNAL", "open source failed: %s", src);
    int out = open(dst, O_WRONLY | O_CREAT | O_TRUNC | O_NOFOLLOW, mode);
    if (out < 0) { int e = errno; close(in); return failRc(e == EACCES || e == EPERM ? 4 : 2, e == EACCES || e == EPERM ? "E_PERM" : "E_INTERNAL", "open dest failed: %s", dst); }
    char buf[16384]; int rc = 0;  // rc 非 0 表示中途失败，跳出后统一关闭两个 fd
    for (;;) {
        ssize_t r = read(in, buf, sizeof(buf));
        if (r == 0) break;
        if (r < 0) { if (errno == EINTR) continue; rc = failRc(2, "E_INTERNAL", "read failed during copy"); break; }
        for (ssize_t off = 0; off < r;) {
            ssize_t w = write(out, buf + off, (size_t)(r - off));
            if (w < 0 && errno == EINTR) continue;
            if (w <= 0) { rc = failRc(w < 0 && (errno == EACCES || errno == EPERM) ? 4 : 2, w < 0 && (errno == EACCES || errno == EPERM) ? "E_PERM" : "E_INTERNAL", "write failed during copy"); break; }
            off += w;
        }
        if (rc) break;
    }
    close(in); close(out);
    if (!rc && chmod(dst, mode) != 0) rc = failRc(2, "E_INTERNAL", "chmod failed after copy");
    return rc;
}

// containsAny：返回 hay 中首次出现的任一特征子串指针；全部未命中返回 NULL。
static const char *containsAny(const char *hay, const char *const list[]) {
    for (int i = 0; list[i]; ++i) if (strstr(hay, list[i])) return list[i];
    return NULL;
}
```
条件：见卡头前提；`copyFileBytes` 只用于自建目录下的普通测试文件，目标为符号链接时 `O_NOFOLLOW` 直接使 `open` 失败（macOS 上返回 `ELOOP` 归 2 `E_INTERNAL`），不会跟随写到系统文件。
检测/噪声：`copyFileBytes` 产生源文件读与目标文件创建/截断写（可能触发 FIM/Endpoint Security 文件事件）；`pathAllowed` 为纯内存字符串判断无系统副作用。

### 6. 严格 JSON 配置解析（UTF-8 校验、重复键拒绝与字段类型标记）

本段实现不依赖第三方库的严格 JSON 校验：先查空文本、1 MiB 上限、UTF-8 BOM、内嵌 NUL 与非法 UTF-8 序列；再用递归下降解析器 `mSkipVal`/`mStr` 校验全部语法，限定空白仅 RFC 8259 允许的四种字符，拒绝尾随逗号、注释、`NaN/Infinity`、重复键（每层最多 32 键，超限同样拒绝）与超深嵌套（24 层）。顶层对象按 `jsonKey` 匹配 6 个已知字段：字符串值解码保存，非字符串值仅做语法校验并置 `jsonTypeBad=1` 供上层归 `E_VERIFY`；未知字段统计数量但不打印键值。

```c
// dyld_dylib_lab.c 第 6/15 段：严格 JSON 解析器（UTF-8、重复键与已知字段提取）
// validUtf8：按 RFC 3629 校验 UTF-8 序列，拒绝截断、非法续字节、过长编码、超 U+10FFFF 与 D800..DFFF 代理区。
static int validUtf8(const char *s, size_t n) {
    size_t i = 0;
    while (i < n) {
        unsigned char c = (unsigned char)s[i];
        if (c < 0x80) { ++i; continue; }
        size_t k = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!k || i + k > n) return 0;
        unsigned cp = c & (0x7F >> k);
        for (size_t j = 1; j < k; ++j) {
            unsigned char d = (unsigned char)s[i + j];
            if ((d & 0xC0) != 0x80) return 0;
            cp = (cp << 6) | (d & 0x3F);
        }
        if ((k == 2 && cp < 0x80) || (k == 3 && cp < 0x800) || (k == 4 && cp < 0x10000) || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return 0;
        i += k;
    }
    return 1;
}
typedef struct { const char *s; size_t n, p; int depth; } MJ;  // JSON 解析游标与嵌套深度

static void mWs(MJ *m) {  // JSON 只允许空格、制表、LF、CR 四种空白，不用 isspace 放通其他字符
    while (m->p < m->n && (m->s[m->p] == ' ' || m->s[m->p] == '\t' || m->s[m->p] == '\n' || m->s[m->p] == '\r')) ++m->p;
}
static int mHex4(MJ *m, unsigned *out) {  // 读取 \u 后的 4 位十六进制
    if (m->p + 4 > m->n) return 0;
    *out = 0;
    for (int i = 0; i < 4; ++i) {
        unsigned char c = (unsigned char)m->s[m->p++];
        int d = isdigit(c) ? c - '0' : (c >= 'a' && c <= 'f') ? c - 'a' + 10 : (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
        if (d < 0) return 0;
        *out = (*out << 4) | (unsigned)d;
    }
    return 1;
}
// mStr：解析双引号字符串并校验全部转义；out 非空时解码写入（超长即失败），out 为 NULL 仅校验不保存。
static int mStr(MJ *m, char *out, size_t cap) {
    if (m->p >= m->n || m->s[m->p++] != '"') return 0;
    size_t o = 0;
    while (m->p < m->n) {
        unsigned char c = (unsigned char)m->s[m->p++];
        if (c == '"') { if (out) { if (o >= cap) return 0; out[o] = '\0'; } return 1; }
        if (c < 0x20) return 0;  // 字符串内禁止原始控制字符
        if (c == '\\') {
            if (m->p >= m->n) return 0;
            char e = m->s[m->p++];
            if (e == 'u') {
                unsigned cp = 0;
                if (!mHex4(m, &cp) || (cp >= 0xD800 && cp <= 0xDFFF)) return 0;  // 配置键值拒绝代理项编码
                if (out) {  // 非代理 BMP 按 1–3 字节 UTF-8 编码写出
                    if (cp <= 0x7F) { if (o + 1 >= cap) return 0; out[o++] = (char)cp; }
                    else if (cp <= 0x7FF) { if (o + 2 >= cap) return 0; out[o++] = (char)(0xC0 | (cp >> 6)); out[o++] = (char)(0x80 | (cp & 0x3F)); }
                    else { if (o + 3 >= cap) return 0; out[o++] = (char)(0xE0 | (cp >> 12)); out[o++] = (char)(0x80 | ((cp >> 6) & 0x3F)); out[o++] = (char)(0x80 | (cp & 0x3F)); }
                }
                continue;
            }
            const char *esc = "\"\\/bfnrt", *hit = strchr(esc, e);  // 仅 RFC 允许的 8 种单字符转义
            if (!hit) return 0;
            if (out) { if (o + 1 >= cap) return 0; out[o++] = e == 'b' ? '\b' : e == 'f' ? '\f' : e == 'n' ? '\n' : e == 'r' ? '\r' : e == 't' ? '\t' : e; }
        } else if (out) { if (o + 1 >= cap) return 0; out[o++] = (char)c; }
    }
    return 0;  // 缺少闭合引号
}
// mSkipVal：跳过并严格校验任意 JSON 值（对象/数组/字符串/数字/true/false/null）；返回 1 合法。
static int mSkipVal(MJ *m) {
    mWs(m);
    if (m->p >= m->n || ++m->depth > 24) return 0;
    char c = m->s[m->p]; int ok = 0;
    if (c == '{') {
        ++m->p; mWs(m); ok = 1; int nkeys = 0; char seen[32][64];
        if (m->p < m->n && m->s[m->p] == '}') ++m->p;
        else for (;;) {
            char key[64]; mWs(m);
            if (nkeys >= 32 || !mStr(m, key, sizeof(key))) { ok = 0; break; }
            for (int i = 0; i < nkeys; ++i) if (!strcmp(seen[i], key)) { ok = 0; break; }  // 拒绝重复键
            if (!ok) break;
            memcpy(seen[nkeys++], key, strlen(key) + 1); mWs(m);
            if (m->p >= m->n || m->s[m->p++] != ':') { ok = 0; break; }
            if (!mSkipVal(m)) { ok = 0; break; }
            mWs(m);
            if (m->p < m->n && m->s[m->p] == ',') { ++m->p; continue; }
            if (m->p < m->n && m->s[m->p] == '}') { ++m->p; break; }
            ok = 0; break;  // 尾随逗号后会回到键解析并失败，这里统一非逗号非右括号即错
        }
    } else if (c == '[') {
        ++m->p; mWs(m); ok = 1;
        if (m->p < m->n && m->s[m->p] == ']') ++m->p;
        else for (;;) {
            if (!mSkipVal(m)) { ok = 0; break; }
            mWs(m);
            if (m->p < m->n && m->s[m->p] == ',') { ++m->p; continue; }
            if (m->p < m->n && m->s[m->p] == ']') { ++m->p; break; }
            ok = 0; break;
        }
    } else if (c == '"') ok = mStr(m, NULL, 0);
    else if (m->n - m->p >= 4 && !memcmp(m->s + m->p, "true", 4)) { m->p += 4; ok = 1; }
    else if (m->n - m->p >= 5 && !memcmp(m->s + m->p, "false", 5)) { m->p += 5; ok = 1; }
    else if (m->n - m->p >= 4 && !memcmp(m->s + m->p, "null", 4)) { m->p += 4; ok = 1; }
    else {  // RFC 8259 数字：可选负号，整数禁前导零，可选小数与指数
        size_t s0 = m->p; if (m->s[m->p] == '-') ++m->p;
        if (m->p < m->n && m->s[m->p] == '0') ++m->p;
        else { size_t d0 = m->p; while (m->p < m->n && isdigit((unsigned char)m->s[m->p])) ++m->p; if (m->p == d0) ok = 0; else ok = 1; }
        if (ok && m->p < m->n && m->s[m->p] == '.') { ++m->p; size_t d0 = m->p; while (m->p < m->n && isdigit((unsigned char)m->s[m->p])) ++m->p; if (m->p == d0) ok = 0; }
        if (ok && m->p < m->n && (m->s[m->p] == 'e' || m->s[m->p] == 'E')) { ++m->p; if (m->p < m->n && (m->s[m->p] == '+' || m->s[m->p] == '-')) ++m->p; size_t d0 = m->p; while (m->p < m->n && isdigit((unsigned char)m->s[m->p])) ++m->p; if (m->p == d0) ok = 0; }
        (void)s0;
    }
    --m->depth; return ok;
}
// parseConfigJson：校验整个配置文本并填充 o->items 的 JSON 候选；返回 0 成功或 3（E_JSON），*unknown 返回未知键数。
static int parseConfigJson(const char *text, size_t n, Options *o, int *unknown) {
    *unknown = 0;
    if (!n || n > 1048576 || (n >= 3 && !memcmp(text, "\xef\xbb\xbf", 3)) || memchr(text, '\0', n) || !validUtf8(text, n))
        return failRc(3, "E_JSON", "config empty/too large/BOM/NUL/bad UTF-8");
    MJ m = {text, n, 0, 0}; mWs(&m);
    if (m.p >= m.n || m.s[m.p++] != '{') return failRc(3, "E_JSON", "JSON root must be object");
    int nkeys = 0; char seen[32][64]; mWs(&m);
    if (m.p < m.n && m.s[m.p] == '}') ++m.p;
    else for (;;) {
        char key[64]; mWs(&m);
        if (nkeys >= 32 || !mStr(&m, key, sizeof(key))) return failRc(3, "E_JSON", "bad root key");
        for (int i = 0; i < nkeys; ++i) if (!strcmp(seen[i], key)) return failRc(3, "E_JSON", "duplicate key");
        memcpy(seen[nkeys++], key, strlen(key) + 1); mWs(&m);
        if (m.p >= m.n || m.s[m.p++] != ':') return failRc(3, "E_JSON", "missing colon");
        int idx = -1; for (int i = 0; i < IDX_COUNT; ++i) if (!strcmp(o->items[i].jsonKey, key)) idx = i;
        mWs(&m);
        if (idx >= 0) {
            if (m.p < m.n && m.s[m.p] == '"') { if (!mStr(&m, o->items[idx].jsonVal, sizeof(o->items[idx].jsonVal))) return failRc(3, "E_JSON", "string too long"); o->items[idx].jsonHas = 1; }
            else { o->items[idx].jsonTypeBad = 1; if (!mSkipVal(&m)) return failRc(3, "E_JSON", "bad field value"); }
        } else { *unknown += 1; if (!mSkipVal(&m)) return failRc(3, "E_JSON", "bad unknown value"); }
        mWs(&m);
        if (m.p < m.n && m.s[m.p] == ',') { ++m.p; continue; }
        if (m.p < m.n && m.s[m.p] == '}') { ++m.p; break; }
        return failRc(3, "E_JSON", "object syntax error");
    }
    mWs(&m);
    return m.p == m.n ? 0 : failRc(3, "E_JSON", "trailing characters after JSON");
}
```
条件：见卡头前提；输入缓冲由 `loadMergedConfig` 读取后传入并保证生命周期覆盖本段调用；为保持解析器紧凑，每个对象最多 32 个键、键名 ≤63 字节、嵌套 ≤24 层、`\u` 不接受 UTF-16 代理项（路径/库名均为 ASCII 不受影响），超出按 `E_JSON` 拒绝并在卡内明示。
检测/噪声：无独立行为，随配置加载触发；纯内存字节解析，不读写文件、不执行配置中的任何字符串值。

### 7. 配置文件读取、四层合并与最终值校验

本段实现 `loadMergedConfig`：解析 `--config` > `CSKF_CONFIG` > 默认宏确定配置路径，读取（上限 1 MiB，用 `O_NOFOLLOW` 防跟随意外链接）并调用第 6 段解析器，随后按「命令行 > `CSKF_*` 环境变量（非空）> JSON 字段 > 编译默认宏」合并 6 个字段，最后做类型（非字符串 `E_VERIFY`）、枚举、文件名校验与路径冲突防呆（`backup_path`/`log_path` 不得指向系统目录，也不得与 `dylib_path`/`test_program` 相同，避免备份清理误删库或宿主）。未知字段仅记一次计数 WARN。

```c
// dyld_dylib_lab.c 第 7/15 段：配置文件读取、四层合并与最终值校验
// cleanToken：判断路径类字符串非空、长度 <1024 且无控制字符；返回 1 合法。
static int cleanToken(const char *s) {
    if (!s || !*s || strlen(s) > 1023) return 0;
    for (const unsigned char *p = (const unsigned char *)s; *p; ++p) if (*p < 0x20 || *p == 0x7f) return 0;
    return 1;
}

// loadMergedConfig：读取 JSON（可选）并完成四层合并与校验；返回 0 成功，否则返回 D02 退出码并设好短码。
static int loadMergedConfig(Options *o) {
    static const char *names[IDX_COUNT] = {"dylib_path","dylib_name","test_program","log_path","backup_path","log_level"};
    static const char *envs[IDX_COUNT] = {"CSKF_DYLIB_PATH","CSKF_DYLIB_NAME","CSKF_TEST_PROGRAM","CSKF_LOG_PATH","CSKF_BACKUP_PATH","CSKF_LOG_LEVEL"};
    static const char *defs[IDX_COUNT] = {CSKF_DYLIB_PATH_DEFAULT,CSKF_DYLIB_NAME_DEFAULT,CSKF_TEST_PROGRAM_DEFAULT,CSKF_LOG_PATH_DEFAULT,CSKF_BACKUP_PATH_DEFAULT,CSKF_LOG_LEVEL_DEFAULT};
    for (int i = 0; i < IDX_COUNT; ++i) { o->items[i].name = names[i]; o->items[i].jsonKey = names[i]; o->items[i].envKey = envs[i]; o->items[i].defVal = defs[i]; }
    // 配置入口优先级：命令行 --config > CSKF_CONFIG > 编译默认；前两者视为显式指定
    const char *ec = getenv("CSKF_CONFIG");
    const char *cfgPath = o->configPath[0] ? o->configPath : (ec && *ec ? ec : CSKF_CONFIG_DEFAULT);
    int explicitCfg = o->configPath[0] != '\0' || (ec && *ec != '\0');
    o->explicitConfig = explicitCfg; snprintf(o->configPath, sizeof(o->configPath), "%s", cfgPath);
    static char buf[1048577]; size_t len = 0; int unknown = 0;  // 静态缓冲避免 1 MiB 栈占用
    int fd = open(cfgPath, O_RDONLY | O_NOFOLLOW);
    if (fd < 0) {
        int e = errno;
        if (e == ENOENT || e == ENOTDIR) {
            if (explicitCfg) return failRc(1, "E_ARG", "explicit config not found: %s", cfgPath);
            emitLog(2, "WARN", "config.default_missing", 1, "default cskf.json missing; using defaults", NULL, -1);
        } else return failRc((e == EACCES || e == EPERM) ? 4 : 2, (e == EACCES || e == EPERM) ? "E_PERM" : "E_INTERNAL", "open config failed errno=%d", e);
    } else {
        while (len < sizeof(buf) - 1) {
            ssize_t r = read(fd, buf + len, sizeof(buf) - 1 - len);
            if (r == 0) break;
            if (r < 0) { if (errno == EINTR) continue; close(fd); return failRc(errno == EACCES ? 4 : 2, errno == EACCES ? "E_PERM" : "E_INTERNAL", "read config failed"); }
            len += (size_t)r;
        }
        close(fd);
        int prc = parseConfigJson(buf, len, o, &unknown);
        if (prc) return prc;
    }
    for (int i = 0; i < IDX_COUNT; ++i) {  // 按四层优先级合并；环境变量空串视为未设置
        CfgItem *it = &o->items[i];
        if (it->jsonTypeBad) return failRc(3, "E_VERIFY", "config field must be string: %s", it->name);
        const char *v = getenv(it->envKey);
        const char *chosen = it->cli[0] ? it->cli : (v && *v) ? v : it->jsonHas ? it->jsonVal : it->defVal;
        if (strlen(chosen) >= sizeof(it->value)) return failRc(1, "E_ARG", "value too long: %s", it->name);
        strcpy(it->value, chosen);
    }
    // 合并完成后校验：日志级别枚举、库名规则、路径非系统目录及路径互不相同
    int lv = levelOf(o->items[IDX_LOG_LEVEL].value);
    if (lv < 0) return failRc(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    if (!validDylibName(o->items[IDX_DYLIB_NAME].value)) return failRc(1, "E_ARG", "dylib_name must be plain .dylib filename without ..");
    const char *dp = o->items[IDX_DYLIB_PATH].value, *tp = o->items[IDX_TEST_PROGRAM].value;
    const char *lp = o->items[IDX_LOG_PATH].value, *bp = o->items[IDX_BACKUP_PATH].value;
    if (!cleanToken(dp) || !cleanToken(tp)) return failRc(1, "E_ARG", "dylib_path or test_program invalid");
    if (!pathAllowed(lp) || !pathAllowed(bp)) return failRc(1, "E_ARG", "log_path/backup_path must not target system dirs");
    if (!strcmp(lp, bp) || !strcmp(bp, dp) || !strcmp(bp, tp) || !strcmp(dp, tp)) return failRc(1, "E_ARG", "dylib/log/backup/test_program paths must be distinct");
    if (strcmp(o->expectMode, "ok") && strcmp(o->expectMode, "missing") && strcmp(o->expectMode, "restricted")) return failRc(1, "E_ARG", "--expect must be ok|missing|restricted");
    g_logThreshold = lv;
    if (unknown > 0) { char m[128]; snprintf(m, sizeof(m), "ignored %d unknown top-level config fields", unknown); emitLog(2, "WARN", "config.unknown_fields", 1, m, NULL, -1); }
    char m[256]; snprintf(m, sizeof(m), "config loaded: name=%.40s log_level=%s json_has_fields=%d", o->items[IDX_DYLIB_NAME].value, o->items[IDX_LOG_LEVEL].value, len > 0);
    emitLog(1, "INFO", "config.loaded", 0, m, NULL, -1);
    return 0;
}
```
条件：见卡头前提；显式配置路径含符号链接（`O_NOFOLLOW`）会打开失败并返回非 0 错误，默认 `./cskf.json` 若被替换成符号链接同样拒绝，符合靶场防链接替换教学预期。
检测/噪声：读取配置文件产生普通文件读；日志只输出库名与日志级别、未知字段计数，不输出完整路径或配置原文。

### 8. 用法文本与表驱动命令行解析

本段提供 `usage` 与 `parseArgs`：先扫描 `--help`（直接打印并退出 0），支持把子命令放在第一个参数（或直接 `--selftest`）；五个清单占位符与 `<LOG_LEVEL>` 的命令行覆盖统一用映射表处理，`--` 后的参数留给外部 `<TEST_PROGRAM>`。缺值、未知参数、`--hold-ms` 越界或缺子命令均返回 1（`E_ARG`），不静默忽略拼写错误。

```c
// dyld_dylib_lab.c 第 8/15 段：用法文本与表驱动命令行解析
static void usage(void) {
    printf("macOS DYLD_INSERT_LIBRARIES & dylib hijack lab (R-C2X-268, isolated VM & own test binaries only)\n"
           "usage: ./dyld_dylib_lab <command> [options] [-- args_for_external_TEST_PROGRAM...]\n"
           "commands:\n"
           "  inspect          read-only: otool -L/-l, codesign -dv --verbose=2, csrutil status\n"
           "  run-insert       run TEST_PROGRAM with DYLD_INSERT_LIBRARIES=<DYLIB_PATH>\n"
           "  run-dlopen       run TEST_PROGRAM with dlopen(<DYLIB_NAME>, RTLD_LAZY) from search dir\n"
           "  hijack-setup     place same-name <DYLIB_NAME> into --search-dir with backup to <BACKUP_PATH>\n"
           "  hijack-run       place -> run TEST_PROGRAM -> automatically restore/remove placed file\n"
           "  hijack-clean     remove placed file or restore from <BACKUP_PATH> (also: clean)\n"
           "  clean            idempotent alias of hijack-clean\n"
           "  child            self-test child mode (auto-used when TEST_PROGRAM is this binary)\n"
           "  --selftest       pure in-memory assertions (no file write, no child, no dylib load)\n"
           "options:\n"
           "  --config <file> --log-level <L> --dylib-path <p> --dylib-name <n> --test-program <p>\n"
           "  --log-path <p> --backup-path <p> --search-dir <dir> --expect ok|missing|restricted\n"
           "  --harden-copy --dlsym-call --dlopen-rpath --dyld-print-libs --hold-ms <0..30000>\n");
}

// parseArgs：解析子命令与选项到清零后的 Options；返回 0 成功或 1（E_ARG）。--help 打印用法后 exit(0)。
static int parseArgs(int argc, char **argv, Options *o) {
    memset(o, 0, sizeof(*o)); o->expectMode = "ok";
    for (int i = 1; i < argc; ++i) if (!strcmp(argv[i], "--help")) { usage(); exit(0); }
    int start = 1;
    if (argc >= 2 && argv[1][0] != '-') { o->command = argv[1]; start = 2; }
    static const struct { const char *flag; int idx; } fmap[] = {
        {"--dylib-path", IDX_DYLIB_PATH}, {"--dylib-name", IDX_DYLIB_NAME}, {"--test-program", IDX_TEST_PROGRAM},
        {"--log-path", IDX_LOG_PATH}, {"--backup-path", IDX_BACKUP_PATH}, {"--log-level", IDX_LOG_LEVEL}, {NULL, 0}};
    for (int i = start; i < argc; ++i) {
        const char *a = argv[i];
        if (!strcmp(a, "--")) {  // 分隔符之后全部作为外部测试程序原样参数
            for (int j = i + 1; j < argc; ++j) {
                if (o->extraArgc >= 16 || strlen(argv[j]) >= sizeof(o->extraArgs[0])) return failRc(1, "E_ARG", "too many/long extra args");
                strcpy(o->extraArgs[o->extraArgc++], argv[j]);
            }
            break;
        }
        if (!strcmp(a, "--selftest")) { o->selftest = 1; continue; }
        if (!strcmp(a, "--harden-copy")) { o->hardenCopy = 1; continue; }
        if (!strcmp(a, "--dlsym-call")) { o->dlsymCall = 1; continue; }
        if (!strcmp(a, "--dlopen-rpath")) { o->rpathMode = 1; continue; }
        if (!strcmp(a, "--dyld-print-libs")) { o->dyldPrintLibs = 1; continue; }
        // 以下均为需要一个非空值参数的选项：先检查是否有下一个参数
        if (i + 1 >= argc || !argv[i + 1][0]) return failRc(1, "E_ARG", "option missing value: %s", a);
        const char *val = argv[++i]; int matched = 0;
        for (int k = 0; fmap[k].flag; ++k) if (!strcmp(a, fmap[k].flag)) { snprintf(o->items[fmap[k].idx].cli, 1024, "%s", val); matched = 1; break; }
        if (matched) continue;
        if (!strcmp(a, "--config")) { snprintf(o->configPath, sizeof(o->configPath), "%s", val); continue; }
        if (!strcmp(a, "--search-dir")) { snprintf(o->searchDir, sizeof(o->searchDir), "%s", val); o->searchDirSet = 1; continue; }
        if (!strcmp(a, "--expect")) { o->expectMode = val; continue; }
        if (!strcmp(a, "--hold-ms")) { char *end = NULL; unsigned long v = strtoul(val, &end, 10); if (!end || *end != '\0' || v > 30000) return failRc(1, "E_ARG", "--hold-ms must be 0..30000"); o->holdMs = (unsigned)v; continue; }
        return failRc(1, "E_ARG", "unknown option: %s", a);
    }
    if (o->selftest && !o->command) o->command = "selftest";  // 允许直接 ./prog --selftest
    if (!o->command) return failRc(1, "E_ARG", "subcommand required (see --help)");
    static const char *const cmds[] = {"inspect","run-insert","run-dlopen","hijack-setup","hijack-run","hijack-clean","clean","child","selftest",NULL};
    for (int i = 0; cmds[i]; ++i) if (!strcmp(o->command, cmds[i])) return 0;
    return failRc(1, "E_ARG", "unknown subcommand: %s", o->command);
}
```
条件：见卡头前提；子命令应放在首参，若首参以 `-` 开头程序只接受 `--selftest` 或 `--help`；`--expect` 的值与配置合并后的合法性在第 7 段末尾统一校验。
检测/噪声：`--help` 输出纯文本到 stdout 并 `exit(0)`，不读配置、不查签名；其余参数解析纯内存完成，非法参数只写一条 `fatal` JSONL 到 `stderr`。

### 9. `posix_spawn` 双管道超时捕获执行器

本段实现 `runCapture`：不经 shell、直接以参数数组 `posix_spawn` 启动工具或测试程序，通过两根管道分别捕获 stdout 与 stderr，父进程以非阻塞读加 `poll` 同时排空两侧，防止任何一根管道写满 64 KiB 造成子进程死锁。子进程超时被 `SIGKILL` 并回收；子进程已退出但管道被后代继承未关闭时，提供 1 秒收尾宽限后停止读取，避免挂死控制端。注意 `posix_spawn` 直接返回错误码而非设置 `errno`，本函数在 spawn 失败时把返回值写入 `errno` 供外层区分。

```c
// dyld_dylib_lab.c 第 9/15 段：posix_spawn 双管道捕获与超时回收
// capAppend：向定长 Cap 追加字节并补 NUL；超出 CAP_MAX-1 的部分丢弃并置 truncated。
static void capAppend(Cap *c, const char *p, size_t n) {
    size_t room = CAP_MAX - 1 - c->n, take = n < room ? n : room;
    if (take) { memcpy(c->b + c->n, p, take); c->n += take; c->b[c->n] = '\0'; }
    if (take < n) c->truncated = 1;  // 记录截断标志，判读时知道输出可能不完整
}
// monoMs：CLOCK_MONOTONIC 毫秒数，用于超时计时（不受系统时钟回拨影响）。
static long long monoMs(void) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return (long long)ts.tv_sec * 1000 + ts.tv_nsec / 1000000; }

// runCapture：同步运行 argv[0]（不经 shell），捕获输出到 g_capOut/g_capErr；返回子进程退出码（信号为 128+sig），spawn 失败 -1 且设 errno，超时 -2。
static int runCapture(const char *const argv[], char *const envp[], int timeoutMs) {
    g_capOut.n = g_capErr.n = 0; g_capOut.b[0] = g_capErr.b[0] = '\0'; g_capOut.truncated = g_capErr.truncated = 0;
    int op[2], ep[2];
    if (pipe(op) != 0) return failRc(2, "E_INTERNAL", "pipe failed"), -1;
    if (pipe(ep) != 0) { close(op[0]); close(op[1]); return failRc(2, "E_INTERNAL", "pipe failed"), -1; }
    posix_spawn_file_actions_t fa; posix_spawn_file_actions_init(&fa);
    // 子进程把 stdout(1) 指向 op[1]、stderr(2) 指向 ep[1]，随后关闭继承的原始管道描述符
    posix_spawn_file_actions_adddup2(&fa, op[1], 1); posix_spawn_file_actions_adddup2(&fa, ep[1], 2);
    posix_spawn_file_actions_addclose(&fa, op[0]); posix_spawn_file_actions_addclose(&fa, ep[0]);
    posix_spawn_file_actions_addclose(&fa, op[1]); posix_spawn_file_actions_addclose(&fa, ep[1]);
    pid_t pid = -1; int st = 0;
    int sp = posix_spawn(&pid, argv[0], &fa, NULL, (char *const *)argv, envp ? envp : environ);
    posix_spawn_file_actions_destroy(&fa); close(op[1]); close(ep[1]);
    if (sp != 0) { close(op[0]); close(ep[0]); errno = sp; failRc(sp == ENOENT ? 1 : sp == EACCES ? 4 : 2, sp == ENOENT ? "E_NOT_FOUND" : sp == EACCES ? "E_PERM" : "E_INTERNAL", "posix_spawn error=%d path=%s", sp, argv[0]); return -1; }
    fcntl(op[0], F_SETFL, O_NONBLOCK); fcntl(ep[0], F_SETFL, O_NONBLOCK);
    long long t0 = monoMs(); int exited = 0, grace = 0, rc = 1;
    while (1) {
        struct pollfd pf[2] = {{op[0], POLLIN, 0}, {ep[0], POLLIN, 0}};
        (void)poll(pf, 2, 50);
        // 逐个非阻塞排空可读字节；read 返回 0（EOF）或对端全关时关闭读端
        for (int k = 0; k < 2; ++k) {
            int fd = k == 0 ? op[0] : ep[0]; if (fd < 0) continue;
            char tmp[4096]; ssize_t r;
            while ((r = read(fd, tmp, sizeof(tmp))) > 0) capAppend(k == 0 ? &g_capOut : &g_capErr, tmp, (size_t)r);
            if (r == 0 || (r < 0 && errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR)) {
                close(fd); if (k == 0) op[0] = -1; else ep[0] = -1;
            }
        }
        if (!exited && waitpid(pid, &st, WNOHANG) == pid) exited = 1;
        if (exited) { grace++; if ((op[0] < 0 && ep[0] < 0) || grace > 20) break; }  // 管道被孙进程继承时最多再等 1 秒
        if (!exited && monoMs() - t0 > timeoutMs) { kill(pid, SIGKILL); waitpid(pid, &st, 0); if (op[0] >= 0) close(op[0]); if (ep[0] >= 0) close(ep[0]); return -2; }
    }
    if (op[0] >= 0) close(op[0]); if (ep[0] >= 0) close(ep[0]);
    if (WIFEXITED(st)) rc = WEXITSTATUS(st); else if (WIFSIGNALED(st)) rc = 128 + WTERMSIG(st);
    return rc;
}
```
条件：见卡头前提；`argv` 必须以 NULL 结尾且 `argv[0]` 为可执行文件路径；固定输出上限各 64 KiB，超出置 `truncated`（`codesign -dv`、`otool -L/-l`、`csrutil status` 与 child 报告远小于该值）。
检测/噪声：每次调用创建子进程（`posix_spawn` 产生 `exec` 类事件，可被 Endpoint Security `ES_EVENT_TYPE_NOTIFY_EXEC` 或 OpenBSM 进程审计捕获）与临时匿名管道（不落盘）；超时子进程会收到 `SIGKILL` 退出信号，属本卡主动回收自备进程的正常行为。

### 10. 测试目标参数构造与只读签名/依赖/SIP 核对（`inspect`）

本段实现 `buildTestArgv`（判断 `<TEST_PROGRAM>` 是否就是当前二进制自身：用 `_NSGetExecutablePath` + `realpath` 比对，是则自动加 `child` 子命令，否则原样附带 `--` 后外部参数）与 `inspectTarget`（只读核对 `csrutil status`、`otool -L`、`otool -l` 中的 `LC_RPATH`、`codesign -dv --verbose=2`）。`codesign -dv` 信息从 stderr 捕获解析 `flags` 与 `TeamIdentifier`，`flags & 0x10000` 即 hardened runtime 标志；所有工具路径写死为 `/usr/bin/...` 绝对路径防止 PATH 劫持伪造核对结果。

```c
// dyld_dylib_lab.c 第 10/15 段：测试参数构造与 inspect 只读核对
// flatCopy：把 src 复制到 dst（限 cap 字节）并把换行/回车替换为空格，供单行 msg 使用。
static void flatCopy(char *dst, size_t cap, const char *src, size_t maxIn) {
    size_t o = 0;
    for (size_t i = 0; src && src[i] && i < maxIn && o + 1 < cap; ++i) dst[o++] = (src[i] == '\n' || src[i] == '\r') ? ' ' : src[i];
    dst[o] = '\0';
}
// buildTestArgv：构造目标子进程 argv（out 容量至少 20）；progBuf 保存程序路径供 posix_spawn 使用。
static void buildTestArgv(const Options *o, char *progBuf, size_t cap, char *out[20]) {
    snprintf(progBuf, cap, "%s", o->items[IDX_TEST_PROGRAM].value);
    char selfP[1024] = {0}, selfR[1024] = {0}, progR[1024] = {0}; uint32_t sz = sizeof(selfP);
    int isSelf = 0;
    if (_NSGetExecutablePath(selfP, &sz) == 0 && realpath(selfP, selfR) && realpath(progBuf, progR) && !strcmp(selfR, progR)) isSelf = 1;
    out[0] = progBuf; int n = 1;
    if (isSelf) out[n++] = "child";  // 自身二进制作为被测目标时进入 child 模式
    else for (int i = 0; i < o->extraArgc && n < 19; ++i) out[n++] = o->extraArgs[i];  // 外部程序附 -- 后参数
    out[n] = NULL;
}
// parseRpathsFromOtool：扫描 otool -l 输出中的 LC_RPATH 块，stdout 打印 RPATH= 行供对照 --search-dir；返回条目数。
static int parseRpathsFromOtool(const char *text) {
    const char *p = text; int inR = 0, lines = 0, count = 0;
    while (*p) {
        const char *nl = strchr(p, '\n'); size_t len = nl ? (size_t)(nl - p) : strlen(p);
        char line[512]; size_t l = len < sizeof(line) - 1 ? len : sizeof(line) - 1;
        memcpy(line, p, l); line[l] = '\0';
        if (strstr(line, "cmd LC_RPATH")) { inR = 1; lines = 0; }
        else if (inR) {
            char *ph = strstr(line, " path ");
            if (ph) {
                ph += 6; char *sp = strchr(ph, ' '); if (sp) *sp = '\0';
                printf("RPATH[%d]=%s\n", count++, ph); inR = 0;
            } else if (++lines > 5) inR = 0;
        }
        p = nl ? nl + 1 : p + len;
    }
    fflush(stdout); return count;
}

// inspectTarget：只读核对 SIP、依赖库、LC_RPATH 与代码签名；工具失败写 WARN 日志，otool -L 失败返回 3（非 Mach-O 或不存在）。
static int inspectTarget(const Options *o) {
    const char *tp = o->items[IDX_TEST_PROGRAM].value, *dp = o->items[IDX_DYLIB_PATH].value;
    char msg[256];
    const char *csr[] = {"/usr/bin/csrutil", "status", NULL};
    int rcsr = runCapture(csr, environ, 15000);
    flatCopy(msg, sizeof(msg), g_capOut.b, 150);
    emitLog(rcsr == 0 ? 1 : 2, rcsr == 0 ? "INFO" : "WARN", "inspect.sip", rcsr == 0 ? 0 : 3, msg, rcsr == 0 ? NULL : "csrutil status non-zero (check privileges)", -1);

    const char *ol[] = {"/usr/bin/otool", "-L", tp, NULL};
    int rol = runCapture(ol, environ, 15000);
    emitLog(rol == 0 ? 1 : 3, rol == 0 ? "INFO" : "WARN", "inspect.otool", rol == 0 ? 0 : 3, "otool -L finished; library dependencies printed on stdout", NULL, (long long)g_capOut.n);
    printf("--- otool -L %s ---\n%.8000s\n", tp, g_capOut.b); fflush(stdout);

    const char *ob[] = {"/usr/bin/otool", "-l", tp, NULL};
    int rob = runCapture(ob, environ, 15000);
    int nrp = rob == 0 ? parseRpathsFromOtool(g_capOut.b) : 0;
    emitLog(nrp >= 0 && rob == 0 ? 1 : 2, rob == 0 ? "INFO" : "WARN", "inspect.rpath", rob == 0 ? 0 : 3, "otool -l LC_RPATH scan completed", NULL, -1);

    const char *cs[] = {"/usr/bin/codesign", "-dv", "--verbose=2", tp, NULL};
    int rcs = runCapture(cs, environ, 15000);  // codesign -d 输出在 stderr（g_capErr）
    unsigned long flags = 0; const char *fp = strstr(g_capErr.b, "flags=0x"); if (fp) flags = strtoul(fp + 8, NULL, 16);
    char team[64] = "unknown"; const char *tm = strstr(g_capErr.b, "TeamIdentifier=");
    if (tm) { const char *nl = strchr(tm + 15, '\n'); size_t tl = nl ? (size_t)(nl - (tm + 15)) : strlen(tm + 15); if (tl >= sizeof(team)) tl = sizeof(team) - 1; memcpy(team, tm + 15, tl); team[tl] = '\0'; }
    int hr = (flags & 0x10000UL) != 0;  // 0x10000 对应 codesign flags 中 runtime（hardened runtime）位
    snprintf(msg, sizeof(msg), "codesign target rc=%d flags=0x%lx hardened_runtime=%d team=%.40s", rcs, flags, hr, team);
    emitLog(rcs == 0 ? 1 : 2, rcs == 0 ? "INFO" : "WARN", "inspect.codesign", rcs == 0 ? 0 : 3, msg, NULL, -1);
    if (hr) { printf("NOTE: TEST_PROGRAM has hardened runtime flag (0x10000); plain DYLD_INSERT_LIBRARIES may be blocked.\n"); fflush(stdout); }

    if (fileSizeBytes(dp) >= 0) {  // 自备库存在时补充核对库自身签名（不存在留给 missing 分支演示）
        const char *cl[] = {"/usr/bin/codesign", "-dv", "--verbose=2", dp, NULL};
        int rcl = runCapture(cl, environ, 15000); flatCopy(msg, sizeof(msg), g_capErr.b, 120);
        emitLog(rcl == 0 ? 1 : 2, rcl == 0 ? "INFO" : "WARN", "inspect.codesign_lib", rcl == 0 ? 0 : 3, msg, NULL, -1);
    }
    return rol == 0 ? 0 : failRc(3, "E_VERIFY", "otool -L failed: target missing or not a Mach-O executable (rc=%d)", rol);
}
```
条件：见卡头前提；`inspect` 全部为只读命令，普通用户即可执行；查询其他用户进程或受保护系统项不是本卡目标，`<TEST_PROGRAM>` 必须是自备可执行文件。
检测/噪声：`inspect` 只启动 `csrutil`/`otool`/`codesign` 子进程读取文件元数据，不修改目标；`inspect.codesign` 记录 hardened runtime 标志与 Team ID（非基线 `flags` 或无 Team ID 是后续受限分支的解释依据）。

### 11. 自备被测子进程 `child`：csops 标志、环境剥离、`open`/`read` 与 `dlopen` 观测

本段实现被测子进程 `childMain`：调用 `csops(getpid(), CS_OPS_STATUS, ...)` 读取自身进程代码签名运行时标志（`CS_RESTRICT=0x800`、`CS_REQUIRE_LV=0x2000`、`CS_RUNTIME=0x10000`），读取 `DYLD_INSERT_LIBRARIES` 与钩子 constructor 设置的 `CSKF_HOOK_CTOR_RAN`/`CSKF_HOOK_IMAGE`，枚举 `_dyld_image_count()`/`_dyld_get_image_name()` 核对 `<DYLIB_NAME>` 是否映射。IO 测试写一个固定 23 字节标记到 `<LOG_PATH>.io` 并回读比对（结束后删除该临时文件）：默认直接 C 调用（展示 two-level namespace 绑定），`--dlsym-call` 时用 `dlsym(RTLD_DEFAULT, ...)` 函数指针调用（展示符号查找顺序）。若环境设 `CSKF_DO_DLOPEN` 则额外做 `dlopen` 测试。结果以固定键名打到 stdout 供父进程解析。

```c
// dyld_dylib_lab.c 第 11/15 段：child 被测子进程逻辑
#ifndef CS_OPS_STATUS
#define CS_OPS_STATUS 0
#endif
#ifndef CS_RESTRICT
#define CS_RESTRICT 0x00000800
#define CS_REQUIRE_LV 0x00002000
#define CS_RUNTIME 0x00010000
#endif
extern int csops(pid_t pid, unsigned int ops, void *useraddr, size_t usersize);  // libSystem 导出接口

// findLoadedImage：在 dyld 已加载映像路径中查找包含 needle 的项，返回路径指针（NULL 表示未加载）。
static const char *findLoadedImage(const char *needle) {
    uint32_t cnt = _dyld_image_count();
    for (uint32_t i = 0; i < cnt; ++i) { const char *p = _dyld_get_image_name(i); if (p && needle && strstr(p, needle)) return p; }
    return NULL;
}

typedef int (*OpenFn)(const char *, int, ...);
typedef ssize_t (*RwFn)(int, void *, size_t);  // read 与 write 前两参兼容用于演示指针（write 第二参实际 const void*，见下方独立类型）
typedef ssize_t (*WriteFn)(int, const void *, size_t);

// childMain：执行环境/签名/映像观测、open/read IO 测试与可选 dlopen 测试；返回 0 表示 IO 正常，3 表示 IO 失败。
static int childMain(const Options *o) {
    (void)o;
    const char *dname = getenv("CSKF_DYLIB_NAME"); if (!dname || !*dname) dname = CSKF_DYLIB_NAME_DEFAULT;
    const char *lpath = getenv("CSKF_LOG_PATH"); if (!lpath || !*lpath) lpath = CSKF_LOG_PATH_DEFAULT;
    unsigned csflags = 0; (void)csops(getpid(), CS_OPS_STATUS, &csflags, sizeof(csflags));
    const char *ins = getenv("DYLD_INSERT_LIBRARIES"); int insertEnvSeen = (ins && *ins) ? 1 : 0;
    int ctorSeen = getenv("CSKF_HOOK_CTOR_RAN") ? 1 : 0; const char *hookImg = getenv("CSKF_HOOK_IMAGE");
    int dlopenOk = 0; char dlErr[220]; dlErr[0] = '\0'; void *dlHandle = NULL;
    const char *doDl = getenv("CSKF_DO_DLOPEN");
    if (doDl && *doDl) {  // 两种 dlopen 教学：裸文件名+工作目录搜索，或 "@rpath/<名>" 展开 LC_RPATH
        char target[160]; dlErr[0] = '\0';
        if (!strcmp(doDl, "rpath")) snprintf(target, sizeof(target), "@rpath/%s", dname);
        else { if (chdir(doDl) != 0) snprintf(dlErr, sizeof(dlErr), "chdir to dlopen dir failed"); snprintf(target, sizeof(target), "%s", dname); }
        if (!dlErr[0]) {
            (void)dlerror(); dlHandle = dlopen(target, RTLD_LAZY); const char *de = dlerror();
            if (dlHandle && !de) dlopenOk = 1;
            else { snprintf(dlErr, sizeof(dlErr), "%.200s", de ? de : "dlopen returned NULL"); if (dlHandle) { dlclose(dlHandle); dlHandle = NULL; } }
        }
    }
    char ioFile[1100]; snprintf(ioFile, sizeof(ioFile), "%.1000s.io", lpath);
    const char *marker = "CSKF_DYLD_IO_0123456789"; const size_t mlen = strlen(marker);
    char rbuf[64]; memset(rbuf, 0, sizeof(rbuf)); int fd = -1, wOk = 0, rOk = 0;
    const char *dc = getenv("CSKF_TEST_DLSYM_CALL"); int useDlsym = dc && strcmp(dc, "0");
    if (useDlsym) {  // RTLD_DEFAULT 按加载顺序查找符号：插入库导出排在前面时会先命中钩子
        OpenFn fo = NULL; WriteFn fw = NULL; RwFn fr = NULL; void *s1 = dlsym(RTLD_DEFAULT, "open"), *s2 = dlsym(RTLD_DEFAULT, "write"), *s3 = dlsym(RTLD_DEFAULT, "read");
        if (s1 && s2 && s3) { memcpy(&fo, &s1, sizeof(fo)); memcpy(&fw, &s2, sizeof(fw)); memcpy(&fr, &s3, sizeof(fr)); fd = fo(ioFile, O_RDWR | O_CREAT | O_TRUNC, 0600); if (fd >= 0) { wOk = fw(fd, marker, mlen) == (ssize_t)mlen; } }
    } else {  // 直接 C 调用：Mach-O two-level 绑定通常直达 libSystem，钩子的 open 包装可能不被触发
        fd = open(ioFile, O_RDWR | O_CREAT | O_TRUNC, 0600); if (fd >= 0) wOk = write(fd, marker, mlen) == (ssize_t)mlen;
    }
    if (fd >= 0 && wOk) {
        if (lseek(fd, 0, SEEK_SET) < 0) rOk = 0;
        else {
            ssize_t got;
            if (useDlsym) { RwFn fr = NULL; void *s3 = dlsym(RTLD_DEFAULT, "read"); if (s3) memcpy(&fr, &s3, sizeof(fr)); got = fr ? fr(fd, rbuf, mlen) : -1; }
            else got = read(fd, rbuf, mlen);
            rOk = got == (ssize_t)mlen && memcmp(rbuf, marker, mlen) == 0;
        }
        close(fd);
    }
    unlink(ioFile);  // 清理本次测试临时输入文件，不残留磁盘样本
    int imageLoaded = findLoadedImage(dname) != NULL;  // 在 dlclose 前采样，确认 dlopen 后的映射状态
    const char *hm = getenv("CSKF_CHILD_HOLD_MS"); unsigned hold = hm ? (unsigned)strtoul(hm, NULL, 10) : o->holdMs;
    if (hold > 30000) hold = 30000;
    if (hold) usleep(hold * 1000);  // 拉长存活窗口供外部 vmmap <pid> 采样加载库
    char himg[200]; flatCopy(himg, sizeof(himg), hookImg ? hookImg : "", 180);
    printf("CHILD_ENV ctor_seen=%d insert_env_seen=%d hook_image=%s\n", ctorSeen, insertEnvSeen, himg);
    printf("CHILD_RESULT image_loaded=%d io_ok=%d dlopen_ok=%d csflags=0x%x\n", imageLoaded, wOk && rOk, dlopenOk, csflags);
    if (dlErr[0]) { char e1[220]; flatCopy(e1, sizeof(e1), dlErr, 200); printf("DLOPEN_ERR=%s\n", e1); }
    fflush(stdout);
    if (dlHandle) dlclose(dlHandle);  // 在 summary 输出之后卸载：dlclose 触发的析构不再改变已打印结果
    return (wOk && rOk) ? 0 : 3;
}
```
条件：见卡头前提；由控制端自动带上 `CSKF_LOG_PATH`/`CSKF_DYLIB_NAME` 等环境变量调用，也可直接 `./dyld_dylib_lab child` 做未注入基线对照；`csops` 读取自身标志无需 root。
检测/噪声：`child` 创建一个固定内容的 23 字节测试文件 `<LOG_PATH>.io` 并在同一运行内删除（文件审计可见短生命周期 create/unlink）；若 `dlopen` 加载了自备 dylib，constructor 与 IO 调用（取决于绑定路径）向 `<LOG_PATH>` 写 `hook.*` 记录；`csflags` 与 `image_loaded` 输出是本进程自报，防守需配合外部只读工具核对。

### 12. 子进程环境组装、hardened 临时副本与 `run-insert` 预期分支判定

本段实现 `buildChildEnv`/`freeChildEnv`（复制父进程环境但剔除旧的 `DYLD_*` 注入项与本实验标记，按参数显式加入新值，避免上次 shell 残留污染测试）、`makeHardenedCopy`（把 `<TEST_PROGRAM>` 复制到用户可写临时目录副本并用 `codesign --force --sign - --options runtime` 开启 hardened runtime，绝不改原文件）以及 `runInsert`（运行后按 `--expect ok|missing|restricted` 三类预期分别核对 `dyld` stderr 特征、child 自报 `image_loaded`/`ctor_seen` 与 `<LOG_PATH>` 字节增量；临时副本无论成败都在返回前删除）。

```c
// dyld_dylib_lab.c 第 12/15 段：子进程环境、hardened 临时副本与 run-insert 判定
// envPush：把已拼好的 "KEY=VALUE" 用 strdup 拷入新环境数组；容量满或分配失败时丢弃该项（始终预留 NULL 结尾槽）。
static void envPush(char **out, size_t *n, size_t maxOut, const char *kv) {
    if (*n + 1 >= maxOut) return;
    char *dup = strdup(kv); if (dup) out[(*n)++] = dup;
}
static void freeChildEnv(char **envp) { if (envp) { for (size_t i = 0; envp[i]; ++i) free(envp[i]); envp[0] = NULL; } }

// buildChildEnv：构造干净子进程 envp（malloc/strdup 分配，调用方用 freeChildEnv 释放）；显式写入本卡相关变量。
static void buildChildEnv(const Options *o, const char *insertVal, const char *libDir, const char *doDl, char **out, size_t maxOut) {
    static const char *const skip[] = {"DYLD_INSERT_LIBRARIES=", "DYLD_LIBRARY_PATH=", "DYLD_PRINT_LIBRARIES=", "DYLD_PRINT_RPATHS=",
        "CSKF_LOG_PATH=", "CSKF_DYLIB_NAME=", "CSKF_TEST_DLSYM_CALL=", "CSKF_CHILD_HOLD_MS=", "CSKF_DO_DLOPEN=",
        "CSKF_HOOK_CTOR_RAN=", "CSKF_HOOK_IMAGE=", NULL};
    size_t n = 0;
    // 逐个变量只按 skip 中完整 "前缀=" 匹配剔除，防止把仅包含同子串的其他变量误删
    for (char **e = environ; *e && n < maxOut - 16; ++e) {
        int drop = 0; for (int i = 0; skip[i]; ++i) { size_t l = strlen(skip[i]); if (!strncmp(*e, skip[i], l)) { drop = 1; break; } }
        if (!drop) envPush(out, &n, maxOut, *e);
    }
    char kv[1300]; snprintf(kv, sizeof(kv), "CSKF_LOG_PATH=%s", o->items[IDX_LOG_PATH].value); envPush(out, &n, maxOut, kv);
    snprintf(kv, sizeof(kv), "CSKF_DYLIB_NAME=%s", o->items[IDX_DYLIB_NAME].value); envPush(out, &n, maxOut, kv);
    if (insertVal) { snprintf(kv, sizeof(kv), "DYLD_INSERT_LIBRARIES=%s", insertVal); envPush(out, &n, maxOut, kv); }
    if (libDir) { snprintf(kv, sizeof(kv), "DYLD_LIBRARY_PATH=%s", libDir); envPush(out, &n, maxOut, kv); }
    if (doDl) { snprintf(kv, sizeof(kv), "CSKF_DO_DLOPEN=%s", doDl); envPush(out, &n, maxOut, kv); }
    if (o->dlsymCall) envPush(out, &n, maxOut, "CSKF_TEST_DLSYM_CALL=1");
    if (o->dyldPrintLibs) envPush(out, &n, maxOut, "DYLD_PRINT_LIBRARIES=1");
    snprintf(kv, sizeof(kv), "CSKF_CHILD_HOLD_MS=%u", o->holdMs); envPush(out, &n, maxOut, kv);
    out[n] = NULL;  // 保证 envp 以 NULL 指针结束供 posix_spawn 读取
}

// makeHardenedCopy：复制 <TEST_PROGRAM> 到临时路径并 ad-hoc 加 --options runtime；成功返回 0，失败删除副本并返回错误码。
static int makeHardenedCopy(const Options *o, char *outPath, size_t cap) {
    const char *dir = o->searchDirSet ? o->searchDir : ".";
    if (!pathAllowed(dir)) return failRc(1, "E_ARG", "temp dir for --harden-copy rejected by pathAllowed");
    snprintf(outPath, cap, "%.900s/.cskf_hardened_child_%ld", dir, (long)getpid());
    int rc = copyFileBytes(o->items[IDX_TEST_PROGRAM].value, outPath, 0755); if (rc) return rc;
    const char *cs[] = {"/usr/bin/codesign", "--force", "--sign", "-", "--options", "runtime", outPath, NULL};
    int crc = runCapture(cs, environ, 15000);
    if (crc != 0) { unlink(outPath); return failRc(crc == -1 && errno == EACCES ? 4 : 3, crc == -1 && errno == EACCES ? "E_PERM" : "E_VERIFY", "codesign --options runtime failed on temp copy rc=%d", crc); }
    return 0;
}
// parseKeyInt：从 child stdout 报告中找 "key="（如 "ctor_seen="）解析十进制整数；找不到返回 -1。
static int parseKeyInt(const char *text, const char *key) {
    const char *p = strstr(text, key); return p ? (int)strtol(p + strlen(key), NULL, 10) : -1;
}

// runInsert：执行 DYLD_INSERT_LIBRARIES 预加载测试并按 --expect 核对预期现象；临时 hardened 副本在返回前统一删除。
static int runInsert(const Options *o) {
    const char *dp = o->items[IDX_DYLIB_PATH].value, *lp = o->items[IDX_LOG_PATH].value;
    if (!strcmp(o->expectMode, "ok") && fileSizeBytes(dp) < 0) return failRc(1, "E_NOT_FOUND", "dylib_path not found (build first or pass --expect missing)");
    long long before = fileSizeBytes(lp); if (before < 0) before = 0;
    Options tmp = *o; char hardPath[1100]; hardPath[0] = '\0';
    if (o->hardenCopy) {
        int hrc = makeHardenedCopy(o, hardPath, sizeof(hardPath)); if (hrc) return hrc;
        snprintf(tmp.items[IDX_TEST_PROGRAM].value, 1024, "%s", hardPath);
    }
    char progBuf[1024]; char *argv[20], *envp[300];
    buildTestArgv(&tmp, progBuf, sizeof(progBuf), argv); buildChildEnv(&tmp, dp, NULL, NULL, envp, 300);
    int rc = runCapture((const char *const *)argv, envp, 25000);
    freeChildEnv(envp);
    if (o->hardenCopy && hardPath[0]) { unlink(hardPath); emitLog(0, "DEBUG", "harden_copy.cleaned", 0, "removed temporary hardened-runtime copy", NULL, -1); }
    if (rc == -1) return failRc(errno == EACCES ? 4 : 1, errno == EACCES ? "E_PERM" : "E_NOT_FOUND", "cannot exec TEST_PROGRAM (errno=%d)", errno);
    if (rc == -2) return failRc(2, "E_TIMEOUT", "TEST_PROGRAM timed out under DYLD_INSERT_LIBRARIES");

    long long after = fileSizeBytes(lp); long long added = (after >= 0 && after > before) ? after - before : 0;
    static const char *const loadErrs[] = {"could not load inserted library", "Library not loaded", "image not found", NULL};
    static const char *const sigErrs[] = {"code signature invalid", "mapped file has no Team ID", "different Team IDs", NULL};
    const char *loadHit = containsAny(g_capErr.b, loadErrs), *sigHit = containsAny(g_capErr.b, sigErrs);
    int ctorSeen = parseKeyInt(g_capOut.b, "ctor_seen="), imgLoaded = parseKeyInt(g_capOut.b, "image_loaded=");
    int envSeen = parseKeyInt(g_capOut.b, "insert_env_seen=");
    printf("RUN_INSERT child_rc=%d expect=%s ctor_seen=%d image_loaded=%d insert_env_seen=%d log_added=%lld\n", rc, o->expectMode, ctorSeen, imgLoaded, envSeen, added);
    fflush(stdout);
    char m[256]; int result = 0;
    if (!strcmp(o->expectMode, "ok")) {
        if (loadHit || sigHit) result = failRc(3, "E_VERIFY", "inserted dylib rejected by dyld (%s); check path/arch/arm64 signature/Team ID/hardened runtime", loadHit ? loadHit : sigHit);
        else if ((ctorSeen >= 0 || imgLoaded >= 0) && ctorSeen != 1 && imgLoaded != 1 && added == 0) result = failRc(3, "E_VERIFY", "dylib not observed in target (ctor/image/log all negative); check restrictions");
        else if (rc != 0) result = failRc(3, "E_VERIFY", "child exited nonzero rc=%d during insert", rc);
        else { snprintf(m, sizeof(m), "insert ok: child_rc=0 ctor=%d image=%d", ctorSeen, imgLoaded); emitLog(1, "INFO", "insert.ok", 0, m, NULL, added); }
    } else if (!strcmp(o->expectMode, "missing")) {
        if (loadHit) { flatCopy(m, sizeof(m), g_capErr.b, 180); printf("EXPECTED_DYLD_ERROR=%s\n", m); fflush(stdout); emitLog(1, "INFO", "insert.expected_missing", 0, loadHit, NULL, added); }
        else result = failRc(3, "E_VERIFY", "expected missing-dylib dyld error not seen (child_rc=%d)", rc);
    } else {  // restricted：库未加载即说明受限机制生效，进一步区分 Team ID/签名校验拒绝与环境剥离
        if (ctorSeen == 1 || imgLoaded == 1 || added > 0) result = failRc(3, "E_VERIFY", "restricted test loaded dylib unexpectedly; target is not restricted");
        else { const char *why = sigHit ? "blocked by library validation / Team ID check" : (envSeen == 0 ? "DYLD_* stripped or ignored for restricted process" : "dyld skipped/rejected insert without ctor"); emitLog(1, "INFO", "insert.expected_restricted", 0, why, NULL, 0); }
    }
    return result;
}
```
条件：见卡头前提；`--harden-copy` 只对自建临时副本签名（需对当前目录或 `--search-dir` 有写权限）；`missing` 预期失败在 `<DYLIB_PATH>` 文件不存在时最容易复现；`restricted` 适合搭配 `--harden-copy` 或读者自建的 SIP/受限测试副本。
检测/噪声：`run-insert` 产生的子进程环境含 `DYLD_INSERT_LIBRARIES`（exec 环境捕获/Endpoint Security 可见，子进程若在运行早期被钩子或未剥离则可观察），dyld 加载失败时向子进程 stderr 写 `dyld[...]: could not load inserted library` 或 `Library not loaded`（`log show` 中 dyld 进程记录旁证）；`RUN_INSERT` stdout 行是控制端汇总而非系统遥测。

### 13. 同名库放置、`<BACKUP_PATH>` 备份与幂等回滚

本段实现 rpath/搜索目录同名劫持变体的文件生命周期：`effectiveSearchDir` 解析 `--search-dir`（`realpath` 展开符号链接后校验非系统目录；默认 hijack 用 `./rpath_lab`），`placeDylib` 在放置前先检查目标同名文件——若已存在则复制备份到 `<BACKUP_PATH>`，若原本不存在则独占创建 `<BACKUP_PATH>.absent` 标记；已有旧备份/标记时拒绝覆盖以防丢失上一轮回滚依据。复制失败时当场尽力回滚；`restoreDylib` 按标记删除新增文件或从 `<BACKUP_PATH>` 还原并核对字节大小，两者皆无时幂等返回 0。

```c
// dyld_dylib_lab.c 第 13/15 段：同名库放置、备份与回滚
// effectiveSearchDir：计算搜索目录写入 out；forHijack=1 默认 ./rpath_lab，=0 默认 <DYLIB_PATH> 所在目录。返回 0 或退出码。
static int effectiveSearchDir(const Options *o, int forHijack, char *out, size_t cap) {
    if (o->searchDirSet) {
        char rp[1024]; const char *use = realpath(o->searchDir, rp) ? rp : o->searchDir;
        snprintf(out, cap, "%s", use);
    } else if (forHijack) snprintf(out, cap, "./rpath_lab");
    else {
        const char *dp = o->items[IDX_DYLIB_PATH].value, *sl = strrchr(dp, '/');
        if (!sl) snprintf(out, cap, ".");
        else if (sl == dp) snprintf(out, cap, "/");
        else snprintf(out, cap, "%.*s", (int)(sl - dp), dp);
    }
    return pathAllowed(out) ? 0 : failRc(1, "E_ARG", "search dir rejected by pathAllowed: %s", out);
}

// placeDylib：把 <DYLIB_PATH> 复制为 <SEARCH_DIR>/<DYLIB_NAME>，并按原文件是否存在做备份或 .absent 标记；拒绝覆盖旧备份。
static int placeDylib(const Options *o) {
    char dir[1024], dest[1200], marker[1100]; int srcExists = fileSizeBytes(o->items[IDX_DYLIB_PATH].value) >= 0;
    int drc = effectiveSearchDir(o, 1, dir, sizeof(dir)); if (drc) return drc;
    if (!srcExists) return failRc(1, "E_NOT_FOUND", "dylib_path missing: build hook dylib first");
    snprintf(dest, sizeof(dest), "%.900s/%s", dir, o->items[IDX_DYLIB_NAME].value);
    if (!pathAllowed(dest)) return failRc(1, "E_ARG", "destination path rejected");
    snprintf(marker, sizeof(marker), "%.1000s.absent", o->items[IDX_BACKUP_PATH].value);
    if (access(o->items[IDX_BACKUP_PATH].value, F_OK) == 0 || access(marker, F_OK) == 0)
        return failRc(1, "E_ARG", "stale backup or .absent marker exists; run hijack-clean first");
    // 防止把源 dylib 复制到自身（同 inode 或同 realpath）：否则 O_TRUNC 会清空源库
    struct stat stSrc, stDst;
    if (stat(o->items[IDX_DYLIB_PATH].value, &stSrc) == 0 && stat(dest, &stDst) == 0 && stSrc.st_dev == stDst.st_dev && stSrc.st_ino == stDst.st_ino)
        return failRc(1, "E_ARG", "source dylib equals destination; choose different --search-dir or <DYLIB_NAME>");

    int backedUp = 0; long long srcSize = fileSizeBytes(o->items[IDX_DYLIB_PATH].value);
    if (lstat(dest, &stDst) == 0) {
        if (!S_ISREG(stDst.st_mode)) return failRc(3, "E_VERIFY", "existing dest is not regular file; refusing to touch");
        int crc = copyFileBytes(dest, o->items[IDX_BACKUP_PATH].value, stDst.st_mode & 0777); if (crc) return crc;
        backedUp = 1;  // 原同名文件已备份到 <BACKUP_PATH>
    } else {
        int mf = open(marker, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);  // 独占创建，不覆盖已有标记
        if (mf < 0) return failRc(errno == EACCES || errno == EPERM ? 4 : 2, errno == EACCES || errno == EPERM ? "E_PERM" : "E_INTERNAL", "cannot create .absent marker");
        const char *txt = "CSKF_DYLIB_WAS_ABSENT=1\n"; ssize_t w = write(mf, txt, strlen(txt)); close(mf);
        if (w != (ssize_t)strlen(txt)) { unlink(marker); return failRc(2, "E_INTERNAL", "write .absent marker short"); }
    }
    int prc = copyFileBytes(o->items[IDX_DYLIB_PATH].value, dest, 0755);
    if (prc) {  // 放置失败立即回滚到放置前状态，避免留下半截备份状态
        if (backedUp) (void)copyFileBytes(o->items[IDX_BACKUP_PATH].value, dest, 0755); else { unlink(dest); unlink(marker); }
        return prc;
    }
    char m[256]; snprintf(m, sizeof(m), "placed same-name dylib: backed_up=%d dir=%.60s", backedUp, dir);
    emitLog(1, "INFO", "hijack.placed", 0, m, NULL, srcSize);
    printf("HIJACK_PLACED dest=%s backup_or_marker=%s\n", dest, backedUp ? o->items[IDX_BACKUP_PATH].value : marker); fflush(stdout);
    return 0;
}

// restoreDylib：按 .absent 标记删除本次新增文件，或从 <BACKUP_PATH> 还原同名文件；无状态记录时幂等返回 0。
static int restoreDylib(const Options *o) {
    char dir[1024], dest[1200], marker[1100]; int drc = effectiveSearchDir(o, 1, dir, sizeof(dir)); if (drc) return drc;
    snprintf(dest, sizeof(dest), "%.900s/%s", dir, o->items[IDX_DYLIB_NAME].value);
    snprintf(marker, sizeof(marker), "%.1000s.absent", o->items[IDX_BACKUP_PATH].value);
    if (!pathAllowed(dest)) return failRc(1, "E_ARG", "restore dest rejected by pathAllowed");
    int hasMarker = access(marker, F_OK) == 0, hasBackup = fileSizeBytes(o->items[IDX_BACKUP_PATH].value) >= 0;
    if (hasMarker && hasBackup) return failRc(3, "E_VERIFY", "both backup and .absent marker exist; manual check required");
    if (hasMarker) {
        struct stat st;
        if (lstat(dest, &st) == 0) { if (S_ISDIR(st.st_mode)) return failRc(3, "E_VERIFY", "dest is a directory; refusing to remove"); if (unlink(dest) != 0) return failRc(errno == EACCES ? 4 : 2, errno == EACCES ? "E_PERM" : "E_INTERNAL", "unlink placed file failed"); }
        if (unlink(marker) != 0) return failRc(2, "E_INTERNAL", "unlink marker failed");
        emitLog(1, "INFO", "hijack.cleaned", 0, "removed newly placed dylib and .absent marker", NULL, -1); return 0;
    }
    if (hasBackup) {
        int rc = copyFileBytes(o->items[IDX_BACKUP_PATH].value, dest, 0755); if (rc) return rc;
        if (fileSizeBytes(dest) != fileSizeBytes(o->items[IDX_BACKUP_PATH].value)) return failRc(3, "E_VERIFY", "restored size mismatch; backup retained for manual recovery");
        if (unlink(o->items[IDX_BACKUP_PATH].value) != 0) return failRc(2, "E_INTERNAL", "unlink backup failed after restore");
        emitLog(1, "INFO", "hijack.cleaned", 0, "restored original same-name file from backup", NULL, -1); return 0;
    }
    emitLog(1, "INFO", "hijack.cleaned", 0, "nothing to restore (no backup or marker)", NULL, -1); return 0;
}
```
条件：见卡头前提；`--search-dir` 目录本身须已存在且对当前用户可写（默认 `./rpath_lab` 需 `mkdir -p` 创建，或指向宿主 `LC_RPATH` 展开后的自建目录）；`<BACKUP_PATH>` 与其 `.absent` 标记父目录可写。
检测/噪声：`placeDylib` 在搜索目录创建同名 `.dylib`（若宿主弱链接该库，下一次宿主启动即触发加载）并在 `<BACKUP_PATH>` 或标记处写回滚凭据；`restoreDylib` 的删除与还原同样属于文件系统写事件，可被 FIM/Endpoint Security 记录。清理完成后 `<BACKUP_PATH>` 与 `.absent` 标记均被删除。

### 14. `run-dlopen` 与搜索路径劫持完整演练 `hijack-run`

本段实现 `runDlopen`（不设置 `DYLD_INSERT_LIBRARIES`，只设置 `DYLD_LIBRARY_PATH` 与 `CSKF_DO_DLOPEN` 让 child 执行 `dlopen("<DYLIB_NAME>", RTLD_LAZY)`；`--dlopen-rpath` 时不设 `DYLD_LIBRARY_PATH`，改用 `dlopen("@rpath/<DYLIB_NAME>", RTLD_LAZY)` 纯测 `LC_RPATH` 展开）与 `runHijack`（`hijack-setup` 仅放置并返回；`hijack-run` 放置后在**不带**预加载变量的环境中运行 `<TEST_PROGRAM>` 验证搜索路径加载，随后无论成功失败都调用 `restoreDylib` 自动还原并返回综合结果）。要演示 `@rpath` 同名库被静态依赖加载的场景，编译 `<TEST_PROGRAM>` 时应带 `-Wl,-rpath,@executable_path/rpath_lab`（或指向宿主自身 `LC_RPATH` 目录）；若宿主自带 `LC_LOAD_WEAK_DYLIB` 引用 `<DYLIB_NAME>`，无需 `CSKF_DO_DLOPEN` 也会在 `main` 前加载。

```c
// dyld_dylib_lab.c 第 14/15 段：run-dlopen 与 hijack-run 编排
// runDlopen：在用户可写目录通过 dlopen(RTLD_LAZY) 加载同名 dylib；成功返回 0，失败返回 3（E_VERIFY）并打印 dlerror 摘要。
static int runDlopen(const Options *o) {
    char dir[1024]; int drc = effectiveSearchDir(o, 0, dir, sizeof(dir)); if (drc) return drc;
    const char *doDl = o->rpathMode ? "rpath" : dir;  // rpath 模式由 child 拼 "@rpath/<DYLIB_NAME>"
    char progBuf[1024]; char *argv[20], *envp[300];
    buildTestArgv(o, progBuf, sizeof(progBuf), argv);
    buildChildEnv(o, NULL, o->rpathMode ? NULL : dir, doDl, envp, 300);  // insertVal=NULL：不设 DYLD_INSERT_LIBRARIES
    int rc = runCapture((const char *const *)argv, envp, 20000); freeChildEnv(envp);
    if (rc == -1) return failRc(errno == EACCES ? 4 : 1, errno == EACCES ? "E_PERM" : "E_NOT_FOUND", "spawn failed for run-dlopen");
    if (rc == -2) return failRc(2, "E_TIMEOUT", "run-dlopen child timed out");
    int dlOk = parseKeyInt(g_capOut.b, "dlopen_ok=");
    const char *ep = strstr(g_capOut.b, "DLOPEN_ERR="); char dlText[200] = ""; if (ep) { const char *nl = strchr(ep, '\n'); size_t n = nl ? (size_t)(nl - ep - 11) : strlen(ep + 11); if (n > 180) n = 180; memcpy(dlText, ep + 11, n); dlText[n] = '\0'; }
    printf("RUN_DLOPEN child_rc=%d dlopen_ok=%d err=%s\n", rc, dlOk, dlText); fflush(stdout);
    if (rc == 0 && dlOk == 1) { emitLog(1, "INFO", "dlopen.ok", 0, "dlopen(RTLD_LAZY) succeeded from user-writable search path", NULL, -1); return 0; }
    return failRc(3, "E_VERIFY", "dlopen failed (dlopen_ok=%d): %s", dlOk, dlText[0] ? dlText : "target did not execute child dlopen test (external program?)");
}

// runHijack：执行 hijack-setup（仅放置）或 hijack-run（放置 -> 无预加载环境运行 -> 强制回滚 -> 判定加载结果）。
// 外部 <TEST_PROGRAM> 若不含本卡 child 逻辑：stdout 无 image_loaded/dlopen_ok 字段，parseKeyInt 返回 -1；
// 此时若宿主静态依赖命中同名库，可用 --dyld-print-libs 配合观察，但程序本身不凭外部程序 rc=0 单独判成功，
// 因为外部程序 rc=0 只说明宿主正常跑完，不能证明同名 dylib 被映射（对齐 ld.so.preload 卡「rc=0 不等于加载成功」原则）。
// 回滚优先级高于结果判定：restoreDylib 失败时返回码固定非 0，并把「先清理/恢复快照」写入 err，绝不把脏搜索目录留给下一轮。
static int runHijack(const Options *o) {
    int prc = placeDylib(o); if (prc) return prc;  // 放置阶段失败已在 placeDylib 内完成本地回滚
    if (!strcmp(o->command, "hijack-setup")) return 0;  // 保留放置供读者手工观察，随后须运行 hijack-clean/clean
    char dir[1024]; if (effectiveSearchDir(o, 1, dir, sizeof(dir))) dir[0] = '\0';
    Options tmp = *o;  // 纯搜索路径验证：不带 DYLD_INSERT_LIBRARIES，也不继承外部 DYLD_LIBRARY_PATH（buildChildEnv 已剔除）
    char progBuf[1024]; char *argv[20], *envp[300]; buildTestArgv(&tmp, progBuf, sizeof(progBuf), argv);
    // 给 child 设 CSKF_DO_DLOPEN 测试 dlopen 路径；若宿主静态依赖同名 dylib，constructor 在 main 前早已运行
    buildChildEnv(&tmp, NULL, NULL, o->rpathMode ? "rpath" : dir, envp, 300);
    int rc = runCapture((const char *const *)argv, envp, 20000); freeChildEnv(envp);
    int img = parseKeyInt(g_capOut.b, "image_loaded="), ctor = parseKeyInt(g_capOut.b, "ctor_seen="), dlOk = parseKeyInt(g_capOut.b, "dlopen_ok=");
    int crc = restoreDylib(o);  // 无论运行成败都执行回滚，优先暴露回滚失败风险
    if (crc != 0) return failRc(crc, "E_VERIFY", "hijack-run rollback failed; run clean manually or restore VM snapshot");
    emitLog(1, "INFO", "hijack.run_done", rc == 0 ? 0 : 3, "hijack-run child finished and search dir restored", NULL, -1);
    if (rc == -2) return failRc(2, "E_TIMEOUT", "hijack-run child timed out (already restored)");
    if (ctor == 1 || img == 1 || dlOk == 1) return 0;
    return failRc(3, "E_VERIFY", "same-name dylib was not observed loaded (check LC_RPATH with inspect, or external program behavior; rc=%d)", rc);
}
```
条件：见卡头前提；`hijack-run` 的自动还原只处理本卡通过 `<BACKUP_PATH>`/`.absent` 记录的这一个同名文件，不清理目录内其他文件；若子进程超时返回 `E_TIMEOUT`（退出码 2）但在返回前已尝试回滚。
检测/噪声：`hijack-run` 在运行窗口内让同名 `<DYLIB_NAME>` 短暂出现在搜索路径中——这正是防御侧应捕获的**窗口期文件与模块加载关联**（若目录/文件生命周期短于采样间隔，`codesign`/事后查文件可能扑空，需依赖写入时审计或 ES 文件事件）；运行结束后文件被删除或还原，验证状态干净。

### 15. 纯内存 `--selftest` 与 `main` 入口

本段实现 `runSelftest`（在内存样例上核对 JSON 合法/重复键/BOM/尾随逗号拒绝与字段提取、`validDylibName`/`pathAllowed` 边界、dyld 报错特征匹配，不写文件、不启动进程、不加载 dylib）与 `main`（依次处理 `--help`、被测 `child` 直通、四层配置合并、子命令分派与统一 `fatal` 日志）。`child` 在 `loadMergedConfig` 之前直通执行，只从父进程显式注入的 `CSKF_*` 环境变量取值，避免控制端配置层给它增加额外文件读取。所有非零退出码在返回前输出一行 `err` 形如 `E_*: 原因` 的 D02 JSONL。

```c
// dyld_dylib_lab.c 第 15/15 段：纯内存 selftest 与 main 入口
// runSelftest：纯内存断言自检，不读写文件、不 spawn、不 dlopen；全部通过返回 0，失败返回 3（E_VERIFY）。
static int runSelftest(const Options *o) {
    (void)o; Options t; memset(&t, 0, sizeof(t));
    const char *keys[IDX_COUNT] = {"dylib_path","dylib_name","test_program","log_path","backup_path","log_level"};
    for (int i = 0; i < IDX_COUNT; ++i) t.items[i].jsonKey = keys[i];
    int unknown = 0, fails = 0;
    // 1) 合法嵌套值 + 已知字符串字段提取
    const char *okJson = "{\"dylib_name\":\"evil.dylib\",\"nested\":[1,true,null,{\"x\":-1.5e2}]}";
    if (parseConfigJson(okJson, strlen(okJson), &t, &unknown) != 0 || !t.items[IDX_DYLIB_NAME].jsonHas || strcmp(t.items[IDX_DYLIB_NAME].jsonVal, "evil.dylib") || unknown != 1) fails++;
    // 2) 重复键、BOM、尾随逗号、非对象根均须 E_JSON(3)
    const char *dup = "{\"dylib_name\":\"a.dylib\",\"dylib_name\":\"b.dylib\"}";
    if (parseConfigJson(dup, strlen(dup), &t, &unknown) != 3 || strcmp(g_errShort, "E_JSON")) fails++;
    const char *bom = "\xef\xbb\xbf{}"; if (parseConfigJson(bom, 5, &t, &unknown) != 3) fails++;
    if (parseConfigJson("{\"a\":1,}", 8, &t, &unknown) != 3) fails++;
    if (parseConfigJson("[1,2]", 5, &t, &unknown) != 3) fails++;
    // 3) 已知字段非字符串：解析本身语法合法并置 jsonTypeBad，交由 loadMergedConfig 判 E_VERIFY(3)
    memset(&t, 0, sizeof(t)); for (int i = 0; i < IDX_COUNT; ++i) t.items[i].jsonKey = keys[i];
    if (parseConfigJson("{\"log_level\":123}", 17, &t, &unknown) != 0 || !t.items[IDX_LOG_LEVEL].jsonTypeBad) fails++;
    // 4) 库名与系统路径黑名单边界
    if (!validDylibName("evil.dylib") || validDylibName("../evil.dylib") || validDylibName("a/b.dylib") || validDylibName("evil.txt")) fails++;
    if (pathAllowed("/System/Library/x.dylib") || pathAllowed("/usr/lib/x.dylib") || pathAllowed("/private/etc/x") || !pathAllowed("/private/tmp/cskf-lab/x") || !pathAllowed("./rpath_lab")) fails++;
    // 5) 特征子串匹配：兼容 'dyld: ' 与 'dyld[<pid>]: ' 两类报错前缀及 Team ID 文本
    static const char *const le[] = {"could not load inserted library", "Library not loaded", NULL};
    static const char *const se[] = {"mapped file has no Team ID", "different Team IDs", NULL};
    if (!containsAny("dyld[42]: could not load inserted library 'x.dylib'", le)) fails++;
    if (!containsAny("dyld: Library not loaded: @rpath/x.dylib", le)) fails++;
    if (!containsAny("Reason: mapped file has no Team ID and is not a platform binary", se)) fails++;
    if (containsAny("ordinary program stdout", le)) fails++;
    if (fails) return failRc(3, "E_VERIFY", "selftest assertion failures=%d", fails);
    emitLog(1, "INFO", "selftest.ok", 0, "pure in-memory self-check passed (no file write, no child, no dylib)", NULL, -1);
    printf("selftest ok\n"); fflush(stdout);
    return 0;
}

// main：程序入口；先 parseArgs（--help 内 exit 0），child 直通 childMain，其余合并配置后分派并统一输出 fatal。
int main(int argc, char **argv) {
    Options o;
    int rc = parseArgs(argc, argv, &o);
    if (!rc && !strcmp(o.command, "child")) return childMain(&o);  // 被测子进程直通：不读配置、不输出控制端日志
    if (!rc) rc = loadMergedConfig(&o);
    if (!rc) {
        if (!strcmp(o.command, "selftest")) rc = runSelftest(&o);
        else if (!strcmp(o.command, "inspect")) rc = inspectTarget(&o);
        else if (!strcmp(o.command, "run-insert")) rc = runInsert(&o);
        else if (!strcmp(o.command, "run-dlopen")) rc = runDlopen(&o);
        else if (!strcmp(o.command, "hijack-setup") || !strcmp(o.command, "hijack-run")) rc = runHijack(&o);
        else if (!strcmp(o.command, "hijack-clean") || !strcmp(o.command, "clean")) rc = restoreDylib(&o);
        else rc = failRc(1, "E_ARG", "unsupported subcommand");
    }
    if (rc) { char ef[600]; snprintf(ef, sizeof(ef), "%s: %s", g_errShort, g_errMsg); emitLog(3, "ERROR", "fatal", rc, "aborted", ef, -1); }
    return rc;  // rc 只取 0..4（D02 第 5.1 节）
}
#endif /* CSKF_DYLIB_HOOK */
```
条件：见卡头前提；`main` 返回值只取 0–4；`runSelftest` 使用局部新 `Options` 不复用已污染状态，样例中的文件路径/库名均为虚构字符串，不在磁盘创建。
检测/噪声：除 `--selftest` 外子命令都会按各自逻辑启动子进程或写文件（见对应各段）；所有失败分支统一只发一条 `fatal` JSONL（`rc` 与退出码一致，`err` 为 `E_*: 原因`），不包含 dyld stderr 全文或任何文件内容。

## 预期行为与失败分支

正常完整实验链（全部在隔离虚拟机自建目录进行；以 `/tmp/cskf-dyld-lab` 为例，命令中的路径即对应 `<DYLIB_PATH>`、`<TEST_PROGRAM>` 等占位值）：

1. 准备自建目录并编译：`mkdir -p /tmp/cskf-dyld-lab/rpath_lab && cd /tmp/cskf-dyld-lab`，按「构建：」与清单 `evil.c` 提取命令产出 `evil.dylib`（ad-hoc 签名）和 `dyld_dylib_lab`（若要演示 `@rpath` 搜索，编译控制端时加 `-Wl,-rpath,@executable_path/rpath_lab`，这样 `otool -l` 可见 `LC_RPATH` 为 `@executable_path/rpath_lab`，即 `./rpath_lab`）。
2. `./dyld_dylib_lab inspect --config cskf.json`：stdout 打印 `otool -L` 依赖表与 `RPATH[n]=...` 行，并输出提示（若检测到 `flags` 含 `0x10000` 则提示 hardened runtime）；`stderr` 有 `inspect.sip`、`inspect.codesign`（期望自备基线 `hardened_runtime=0`、`team=not set`）与 `inspect.codesign_lib`。这一步本身不注入任何库。
3. 成功预加载：`./dyld_dylib_lab run-insert --config cskf.json`（子进程为 `child`，未开 hardened runtime 且非 SIP 保护二进制）→ `<LOG_PATH>` 新增 `hook.ctor` 记录，stdout 打印 `CHILD_RESULT image_loaded=1 ...` 与控制端 `RUN_INSERT ... ctor_seen=1 image_loaded=1` 及 `insert.ok`。加 `--dlsym-call` 后 child 通过 `dlsym(RTLD_DEFAULT, ...)` 调 `open`/`read`，`<LOG_PATH>` 还会看到 `hook.open`/`hook.read`；不加该开关时直接 C 调用 `open`/`read` 在 two-level namespace 下通常仍走 libSystem 原实现，因此 `<LOG_PATH>` 主要体现 `hook.ctor`（这是预期机制，见易错点第 6 条）。
4. `@rpath`/搜索目录同名劫持变体：`./dyld_dylib_lab hijack-run --config cskf.json --search-dir ./rpath_lab --dlopen-rpath` 把 `evil.dylib` 复制为 `./rpath_lab/evil.dylib`，先写 `<BACKUP_PATH>.absent`（若原本已有同名文件则备份到 `<BACKUP_PATH>`），运行 `<TEST_PROGRAM>`（本卡 child 调用 `dlopen("@rpath/evil.dylib", RTLD_LAZY)`，若宿主本身有 `LC_LOAD_WEAK_DYLIB` 引用该名则由 dyld 启动期直接加载），随后自动从 `<BACKUP_PATH>` 还原原文件或删除新增的 `evil.dylib` 并移除标记。中间检查 `./rpath_lab` 为空或恢复原状即证明回滚成功。
5. `dlopen` 裸文件名变体：先执行 `hijack-setup` 放置同名库，再执行 `./dyld_dylib_lab run-dlopen --config cskf.json --search-dir ./rpath_lab`（child `chdir` 到该目录并设 `DYLD_LIBRARY_PATH` 后 `dlopen("evil.dylib", RTLD_LAZY)`），看到 `dlopen.ok` 返回 0 后执行 `./dyld_dylib_lab clean --search-dir ./rpath_lab` 还原。

| 失败/对照分支 | 复现条件（仅自备隔离环境） | 现场表现 | 本卡程序结果与判读 |
| --- | --- | --- | --- |
| 插入库路径不存在、相对路径 cwd 不符、路径含空格被拆开 | `--dylib-path ./does_not_exist.dylib run-insert --expect missing`（或环境直接 `DYLD_INSERT_LIBRARIES=...` 传给非 SIP 程序） | stderr 出现 `dyld: could not load inserted library ...` 或 `dyld[<pid>]: Library not loaded: ...`（常伴 `Reason: ... no such file`），进程在 `main` 前失败退出（通常非 0） | 命中 `loadErrs` 子串即判「预期失败复现成功」，退出 0（`insert.expected_missing`）；若误以为成功加载则 `E_VERIFY` 退出 3 |
| 架构不匹配或文件不是 Mach-O dylib（如传了可执行文件、文本文件或另一架构 `.dylib`） | 构造坏副本 `--dylib-path bad_copy.dylib run-insert`（默认 `--expect ok`） | dyld 报 `Library not loaded`、`incompatible architecture (have 'arm64', need 'x86_64')` 或 `could not load inserted library` | 默认 `--expect ok` 判注入失败，退出 3（`E_VERIFY`），`insert.rejected`/`fatal`；可用 `--expect missing` 的宽口径只核对特定库不存在，架构类报错不在 `missing` 成功判据内 |
| arm64 未签名或签名被改动破坏 | 临时副本修改字节后不重签（勿改唯一产物），或 `codesign --remove-signature` 临时副本后重拷 | arm64 强制代码签名，常见 `code signature invalid`、`CS_KILL` 或被拒映射；x86_64 普通非受限进程对 ad-hoc 较宽松但签名损坏仍可能被拒 | `run-insert` 捕获 `Library not loaded`/`code signature` 类信号归 `3 E_VERIFY`；处理办法是对自备库执行 `codesign --force --sign - <DYLIB_PATH>`（arm64 ad-hoc 签名）再重测 |
| hardened runtime 与 Library Validation 拒绝 | `run-insert --harden-copy`（临时副本 `codesign -s - --options runtime`）或把 `--expect restricted` 配给已有 hardened runtime 的自备测试副本 | 两种典型形态：① `DYLD_*` 被受限策略忽略/剥离（child `insert_env_seen=0`、无报错但 `image_loaded=0`）；② 库加载阶段 library validation 拒绝（stderr 含 `Library not loaded` 与 Team ID 相关原因） | `--expect restricted` 下「库未加载且无钩子日志增量」即判受限机制生效，退出 0（`insert.expected_restricted`）；若用 `--expect ok` 强测被拒则返回 3 `E_VERIFY` 并提示 Team ID/签名限制。注意 ad-hoc 签名本身无 Team ID，与 Developer ID 签名宿主的 library validation 组合表现可能不同 |
| `mapped file has no Team ID` / `different Team IDs` 文本形态 | 宿主为要求 Team ID 的签名（如带有效 Team ID 的 hardened runtime 自签或开发证书副本）而插入库仅 ad-hoc 无 Team ID | `log show` 或 stderr 中出现 `mapped file has no Team ID and is not a platform binary` 或 `different Team IDs` | 本卡 `sigErrs` 已包含这两个子串用于分类；`run-insert --expect ok` 将其归入签名/校验拒绝 `E_VERIFY`，在检测观测中作为高价值预加载被拒线索（文本措辞随系统版本可能微调，需在靶机核对） |
| SIP 对系统二进制的剥离（`csrutil status` 为 `enabled`） | 在 shell 对 `/usr/bin/true` 或 `/bin/echo` 临时设置 `DYLD_INSERT_LIBRARIES=<DYLIB_PATH>` 运行（只读观察，本卡不向系统路径写任何文件） | 插入库不加载、不运行 constructor，多数情况下系统命令照常执行，环境变量被 dyld 在受限进程中剥除；`log show` 可能有 strip 记录也可能静默 | 这是 SIP 正常防护效果，**不算注入成功**。本卡程序刻意拒绝以非自备测试程序做成功断言，也不替换 SIP 路径文件；生产中 `csrutil status` 期望保持 `enabled` |
| 库放进搜索目录但宿主不加载 | `hijack-setup` 后宿主 `otool -L` 无对应依赖、`LC_LOAD_WEAK_DYLIB` 名也不匹配，且没有运行期 `dlopen` 该名 | 宿主正常启动但 `image_loaded=0`、`ctor_seen=0` | 原因是没有触发搜索的依赖项（易错点第 8 条）；核对 `otool -L` 与 `LC_RPATH`，换用匹配的 `<DYLIB_NAME>`，或加 `--dlopen-rpath` 演示 `dlopen` 查找路径 |
| `dlopen("<DYLIB_NAME>", RTLD_LAZY)` 失败 | `run-dlopen` 指向未放置同名库的用户可写目录，或库缺依赖/签名被 library validation 拒 | child 打印 `DLOPEN_ERR=...`（常见 `image not found` 或 dyld 拒绝原因），`dlopen_ok=0` | 返回 3（`E_VERIFY`），`fatal` 日志说明 `dlopen` 失败；`DYLD_LIBRARY_PATH` 在 restricted 进程中会被忽略，`--dlopen-rpath` 模式则不依赖 `DYLD_LIBRARY_PATH` |
| two-level namespace 下直接调用 `open` 未见 `hook.open` | 不加 `--dlsym-call` 跑 `run-insert` | `hook.ctor` 有记录、`image_loaded=1`，但 `<LOG_PATH>` 中 `hook.open`/`hook.read` 数量少或没有 | 非失败：这是 Mach-O two-level 符号绑定的正常表现；用 `--dlsym-call` 对照可看到经 `dlsym(RTLD_DEFAULT, ...)` 查找时命中钩子导出并 `dlsym(RTLD_NEXT, ...)` 正常转发 |
| 备份/标记残留或路径冲突 | 上一轮 `hijack-setup` 后未 `clean` 再次 `hijack-setup`；或 `<BACKUP_PATH>` 与 `<LOG_PATH>` 相同 | 拒绝覆盖旧备份/标记；配置校验阶段拒绝路径相同 | 前者退出 1（`E_ARG`，提示先 `clean`），后者退出 1（`E_ARG`）；原同名文件与备份均未被破坏 |
| 目录或日志不可写、权限被拒 | `--log-path`/`--search-dir`/`--backup-path` 指向无写权限目录或系统保护目录 | 配置阶段系统目录黑名单退出 1；文件创建/复制返回 `EACCES`/`EPERM` | 系统目录在参数校验阶段拒绝（1 `E_ARG`）；权限被拒归 4（`E_PERM`）；钩子运行期打不开 `<LOG_PATH>` 时不退出宿主，只向 stderr 降级写一次 `hook.log_open_failed` |

## 对应检测观测

以下观测点按「进程环境与命令行 → 加载库与签名基线 → dyld 统一日志与 stderr 报错 → 静态签名与 SIP 状态 → 文件与配置变更面 → 平台遥测边界与 ATT&CK」整理。本卡为文档核对，**未在靶机采集统一日志、`vmmap` 或 Endpoint Security 事件**；规则名称、阈值与字段落点需在隔离靶场取基线后确定并回填。macOS 遥测平台限制（现代 macOS 无通用 eBPF，OpenBSM `auditd` 默认覆盖有限，DTrace 受 SIP 约束）参照库内 [macOS持久化/检测映射](../../../检测响应/持久化与启动链/macOS持久化/检测映射.md) 第 1、5 节，本卡沿用其「优先统一日志、Endpoint Security、文件事件与平台状态核对」的口径。

- **进程环境与命令行中的 `DYLD_INSERT_LIBRARIES`**：
  - 命令行可见面：`sh -c 'DYLD_INSERT_LIBRARIES=<DYLIB_PATH> <TEST_PROGRAM>'` 这类 shell 前缀赋值方式，字符串会出现在外层 shell 的 `argv` 中；通过 `launchctl setenv DYLD_INSERT_LIBRARIES ...` 或 plist `EnvironmentVariables` 设置时，启动器进程命令行本身可能完全不含该字符串，必须看 exec 时的 `envp` 或配置源文件。
  - 运行期 `ps eww <pid>`、`/usr/bin/env` 或自读 `environ` 能看到 `DYLD_INSERT_LIBRARIES` 的前提是 dyld **没有剥除它**：SIP、setuid 或 hardened runtime 限制会剥除 `DYLD_*`，因此运行中进程的 `environ` 读不到该变量**不能排除**它在 `exec` 时传入过（加载也可能早已完成或同样被剥离）。另外调用方在子进程 constructor 之后主动 `unsetenv` 也会使事后 `environ` 不可见。
  - 采集建议：使用具备环境块采集能力的进程传感器，或在 Endpoint Security `ES_EVENT_TYPE_NOTIFY_EXEC` 事件中核对环境/参数（是否能取到完整环境变量取决于传感器实现与授权，不把 OS 自带工具当成默认可查）；`DYLD_INSERT_LIBRARIES` 值指向非标准目录（如 `/tmp`、隐藏目录、用户可写目录）或值不是 `/` 开头绝对路径时优先级更高。误报面：Xcode/Instruments 调试注入、开发期调试工具与部分第三方性能分析工具也会合法设置 `DYLD_*`，需结合开发者机器/测试机标签与路径白名单降噪。
- **加载库不在签名基线（`vmmap`、dyld 输出与 `_dyld_*`）**：
  - `vmmap <pid>`：在目标进程存活窗口（可用本卡 `--hold-ms 3000` 延长）执行 `vmmap <pid>`，输出中按文件路径列出的映射区域可见自备 dylib 绝对路径及其段权限；`/tmp`、用户可写目录、隐藏目录或不在已安装软件包内的路径，对比应用 bundle 内正常 Frameworks 列表即属「非基线路径加载库」。`vmmap` 跨用户或访问 hardened runtime 且未开 `get-task-allow` 的进程可能失败，秒退进程可能在采样前退出（库加载失败导致进程根本没启动成功时也不会留下映射）。
  - `DYLD_PRINT_LIBRARIES=1` 与 `DYLD_PRINT_RPATHS=1`：非受限进程启动时在 stderr 输出 dyld 已加载映像列表和 rpath 展开诊断，可对照基线依赖清单发现多余库路径（生产机器上这两个变量同样受 SIP/restricted 限制）。
  - 进程内 `_dyld_image_count`/`_dyld_get_image_name`：本卡 `child` 的 `image_loaded` 就是这个接口的结果，但属于目标进程自报；防守取证用外部只读观测（`vmmap`、EDR 模块/库加载事件）交叉核对，不单独相信目标自报。
  - 签名基线判据：对映射出的库路径执行 `codesign -v --strict <路径>`（验签是否完好）与 `codesign -dv --verbose=2 <路径>`（看 `TeamIdentifier` 是否与宿主一致、`Signature` 是否为 `adhoc`、`flags` 是否含 `0x2(adhoc)` 或缺失有效团队签名）。「宿主有正式 Team ID 而加载了 ad-hoc 无 Team ID 的库」或「库 Team ID 与宿主 `TeamIdentifier` 不同」是高置信异常，除非宿主明确有 `com.apple.security.cs.disable-library-validation` entitlement（可用 `codesign -d --entitlements :- <TEST_PROGRAM>` 只读查看 entitlement 白名单，结合变更审批判断）。
- **统一日志与 stderr 中的 dyld 预加载失败/`Team ID` 记录**：
  - 统一日志查询（只读）：`log show --last 5m --predicate 'process == "dyld"'`（可加 `--style compact` 便于文本筛选；保留窗口按需缩到 `--last 30s` 紧贴测试时刻）。重点检索特征词：`could not load inserted library`、`Library not loaded`、`code signature`、`mapped file has no Team ID`、`different Team IDs`、`DYLD_INSERT_LIBRARIES` 或环境变量 strip 相关消息（具体文本以 macOS 13/14 当前 build 输出为准）。
  - 已知限制：dyld 的部分日志类别默认只在特定级别写入统一日志，保留时间短、量大，部分路径或字符串在默认隐私策略下显示为 `<private>`；无管理员权限或缺少相应隐私配置时只能看到公开子集。`log show` 读到历史日志需本机有访问权限，后台无头服务若未接 stderr 收集，直接标准输出/stderr 里的 `dyld[<pid>]: ...` 行可能被丢弃——由 launchd 启动的测试进程可在自建 job 配置中临时指定 `StandardErrorPath`（仅隔离靶场）捕获 stderr。
  - 判读价值：`could not load inserted library` / `Library not loaded` 命中说明存在**预加载尝试但因路径、格式或策略失败**，不应因目标未成功被注入就忽略——它可能是一次失败的试探；而 `ctor_seen` 类自产日志或 `<LOG_PATH>` 增长只说明目标执行过本卡构造函数，两者证据等级不同。
- **`codesign -dv` 与 `csrutil status` 静态核对**：定期或应急响应时对关键应用二进制采集 `codesign -dv --verbose=2`（核对 `flags` 是否意外多出 `0x10000(runtime)`、`TeamIdentifier` 是否变化）与 `codesign -d --entitlements :-`（检查是否被加入 `disable-library-validation` 或 `allow-dyld-environment-variables`）；对宿主导入与搜索路径跑 `otool -L` / `otool -l` 建立 `LC_LOAD_WEAK_DYLIB` 与 `LC_RPATH` 基线（弱链接条目一旦在对应目录出现同名文件即值得告警）。`csrutil status` 核对 SIP 是否保持 `enabled`——生产机若非授权维护窗口变为 `disabled` 本身就是严重安全降级信号（见 [持久化检测映射与回滚](../../../检测响应/持久化与启动链/命令卡/检测映射与回滚.md) 中 `log show` 与只读核对的用法，以及 [Sparkle 检测映射](../../../桌面客户端/Sparkle应用更新与签名校验/检测映射.md) 中 macOS 代码签名 Team ID/entitlement 校验语境）。
- **文件与持久化配置变更面**：监控用户可写 `@rpath`/`@loader_path` 目录下 `.dylib` 文件的创建与修改（特别是原本因弱链接缺失而不存在、突然出现的同名库）；关注 shell 初始化文件（如 `~/.zshrc`、`~/.zshenv`）、`launchd` plist 的 `EnvironmentVariables` 字典新增 `DYLD_INSERT_LIBRARIES`/`DYLD_LIBRARY_PATH`，以及 `launchctl setenv` 行为（可通过统一日志 launchd 域或审计观测方向跟踪，具体子系统字段需按版本核对，不编造固定字段名）。这些文件与持久化位置变更产生早于进程 exec 的信号，比运行后查环境块更前置。
- **Endpoint Security 与 OpenBSM 边界**：具备完整磁盘访问/Endpoint Security 授权的传感器可订阅进程 exec（`ES_EVENT_TYPE_NOTIFY_EXEC`）、文件创建/写入/重命名（`ES_EVENT_TYPE_NOTIFY_CREATE`/`WRITE`/`RENAME`）及库加载相关事件类型（如 `ES_EVENT_TYPE_NOTIFY_DYLD_LOAD` 的可用性取决于 macOS 版本与传感器订阅配置，需在目标版本核对）；Endpoint Security 事件由内核子系统发出，即使目标内 `open` 被用户态钩子覆盖也不影响内核侧事件产生。OpenBSM `auditd` 不是现代 macOS 默认全量可靠来源，不应把 Linux `auditd` 字段或规则直接平移（同见 [macOS持久化/检测映射](../../../检测响应/持久化与启动链/macOS持久化/检测映射.md) 第 1 节）。
- **ATT&CK 映射与规则回填状态**：
  - **`T1574.006`（Dynamic Linker Hijacking，<https://attack.mitre.org/techniques/T1574/006/>）**：对应 `DYLD_INSERT_LIBRARIES` 动态链接器预加载路径；与库内 Linux 侧 `T1574.006` 引用（[检测映射](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/检测映射.md) 和归档 `lnx_auditd_ld_so_preload_mod.yml`）口径一致，macOS 侧归属依据 ATT&CK 对动态链接器环境变量的描述核对。
  - **`T1574.004`（Dylib Hijacking，<https://attack.mitre.org/techniques/T1574/004/>）**：对应在 `@rpath`/`@loader_path` 搜索路径放置同名 `<DYLIB_NAME>` 以及利用可写目录被 `dlopen("<DYLIB_NAME>", RTLD_LAZY)` 加载的 dylib 劫持变体（库内未归档 T1574.004 专页，编号名称按官方条目核对，写卡时已完成编号与名称核对）。
  - **`T1059.004`（Unix Shell，<https://attack.mitre.org/techniques/T1059/004/>）**：对应通过 Unix shell（如 `sh -c "DYLD_INSERT_LIBRARIES=..."`、shell 脚本包装）设置环境变量并执行测试程序的落地方式，名称已由库内 [02-脚本解释器测试定义注释](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/02-脚本解释器测试定义注释.md) 交叉核对；它是辅助执行技术，不应把每次正常 shell 调用都当成劫持。跨进程内存写入类 `T1055` 与本机制不同（无跨进程内存写入、无 `task_for_pid`/远程线程）。
  - 库内 [Sigma 规则目录](../../../检测响应/Sigma规则/README.md) 归档中未收录针对 macOS `DYLD_INSERT_LIBRARIES` 的现成规则（已检索归档规则正文无 `DYLD_INSERT_LIBRARIES` 匹配），因此本卡不编造已存在的规则名或 ID。SIEM 规则方向（供靶场核对后编写，非已验证规则）：进程 exec 环境含 `DYLD_INSERT_LIBRARIES`；统一日志 `process == "dyld"` 且消息匹配上述失败/Team ID 特征；非系统目录同名 `.dylib` 新建且对应宿主含 `LC_LOAD_WEAK_DYLIB` 或同目录 `LC_RPATH`。具体规则名称、ID 与阈值在靶机采集基线后**写卡时回填/靶场核对后回填**。

## 清理与回滚

本卡编写与静态核对未修改任何系统状态。以下步骤用于在隔离虚拟机实际跑过实验后的清理与复验；**不要对 `/System`、`/usr` 或任何第三方应用目录执行删除/替换**，最终兜底是回滚实验前虚拟机快照。

- **程序内自动回滚（已内建）**：`hijack-run` 无论子进程成功、非零退出还是超时被杀，在返回前都调用 `restoreDylib` 还原；`--harden-copy` 创建的 `.cskf_hardened_child_<pid>` 临时副本在 `runInsert` 返回前 `unlink` 删除；`child` 每次结束 `unlink` 自己的 `<LOG_PATH>.io` 测试文件（若进程被外部 `kill -9` 强杀，需按下面手工步骤清理残留的 `.io` 文件和备份状态）。
- **搜索路径放置的手工清理与还原（重点）**：
  - 优先用程序幂等清理：`./dyld_dylib_lab clean --config cskf.json --search-dir <自建搜索目录>`（等价 `hijack-clean`，须与 `placeDylib` 时一致的 `<BACKUP_PATH>`、`<DYLIB_NAME>`、`--search-dir` 配置）。程序逻辑：有 `<BACKUP_PATH>.absent` 标记 → 只删除本次新增的 `<SEARCH_DIR>/<DYLIB_NAME>` 并删标记；有 `<BACKUP_PATH>` → 拷回 `<SEARCH_DIR>/<DYLIB_NAME>` 并核对大小后删 `<BACKUP_PATH>`；两者皆无 → 不改动文件，退出 0。
  - 若文件状态混乱需手工处理（先 `ls -l <BACKUP_PATH>* <自建搜索目录>` 核对路径确实指向自建实验目录，确认不含他人文件）：原本有备份时执行 `cp -p <BACKUP_PATH> <自建搜索目录>/<DYLIB_NAME>` 并用 `cmp <BACKUP_PATH> <自建搜索目录>/<DYLIB_NAME>`（返回 0 且无输出）复验，成功后 `rm <BACKUP_PATH>`；原本不存在同名文件且残留 `.absent` 标记时，确认 `<自建搜索目录>/<DYLIB_NAME>` 是本次自备库（可用 `shasum -a 256 <自建搜索目录>/<DYLIB_NAME> <DYLIB_PATH>` 对比哈希一致）后 `rm <自建搜索目录>/<DYLIB_NAME> <BACKUP_PATH>.absent`。若两者都在、状态不明，不要盲删，直接回滚虚拟机快照。
- **删除自备 dylib 与临时文件**：确认实验子进程全部退出后（被映射进仍存活进程的 dylib 文件虽可 unlink，但进程内存仍持有映像，退出前行为不变），删除编译产物与源码副本：`rm -f evil.dylib evil.c dyld_dylib_lab`，清理实验目录 `<LOG_PATH>`（如 `./hook_dylib.jsonl`）、可能残留的 `.io` 文件、`<BACKUP_PATH>`、`<BACKUP_PATH>.absent`、临时 `cskf.json`、重定向得到的 `stderr` JSONL 捕获文件、`vmmap`/`log show` 导出文本与临时 hardened 副本（`ls -la .cskf_hardened_child_*` 确认无残留）。编译出的二进制与 dylib 一律不提交入库。
- **环境变量与 launchd 会话恢复**：在跑过测试的 shell 中执行 `unset DYLD_INSERT_LIBRARIES DYLD_LIBRARY_PATH DYLD_PRINT_LIBRARIES DYLD_PRINT_RPATHS DYLD_FORCE_FLAT_NAMESPACE CSKF_DYLIB_PATH CSKF_DYLIB_NAME CSKF_TEST_PROGRAM CSKF_LOG_PATH CSKF_BACKUP_PATH CSKF_CONFIG CSKF_LOG_LEVEL`，再用 `env | grep -E '^(DYLD_|CSKF_)'` 确认无输出（`grep` 无匹配返回 1 属正常）。若曾为 GUI 会话实验执行过 `launchctl setenv DYLD_INSERT_LIBRARIES ...`，**必须执行 `launchctl unsetenv DYLD_INSERT_LIBRARIES`**（以及自己设置过的其他 `DYLD_*` 变量）清除用户会话级环境，否则后续从 Dock/Spotlight 启动的进程可能继续继承；清理前后用 `launchctl getenv DYLD_INSERT_LIBRARIES` 核对输出为空。若手工在 `~/.zshrc`/`~/.zshenv` 或自建 launchd plist 写过 `DYLD_*`，只移除本次添加的行，并重启自建测试进程使其不再继承。
- **SIP 与快照复验**：本卡实验全程在 SIP 开启下完成。若读者自行在隔离 VM 对照关闭过 SIP（恢复模式 `csrutil disable`），实验后应在恢复模式执行 `csrutil enable` 或**直接回滚实验前快照**，进入正常系统后用 `csrutil status` 复验输出 `System Integrity Protection status: enabled.`。最终复验清单：`otool -L <TEST_PROGRAM>` 与 `codesign -dv --verbose=2 <TEST_PROGRAM>` 与实验前记录一致（自建测试程序未被重签或覆写）、`--search-dir` 目录文件列表与放置前一致、无 `CSKF_*`/`DYLD_*` 残留环境变量；对照最稳妥的方式仍是恢复快照。

## 来源与许可

### 库内文件

- 规范与交接：[数据契约](../../../../项目文档/数据契约.md)（「代码卡」卡头 7 字段、分段、退出码、证据状态四级与收尾四节）、[代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：第 2 节占位符规则、第 3 节四层合并、第 4 节 JSON Lines 字段与脱敏、第 5 节退出码 `0`–`4` 与 `E_*` 短码、第 7 节分段与详尽注释规则、第 8 节依赖基线说明）、[写作规范](../../../../项目文档/写作规范.md)、[建设目标](../../../../项目文档/建设目标.md)、[RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)（R-C2X-268 需求行；按任务要求本次只写本卡文件，未改清单、README 或公共表）。
- 格式与同类参考卡：[Ekko计时器.md](../../../检测响应/免杀与终端规避/代码卡/规避/sleep/Ekko计时器.md)（R-C2X-37，新版格式与四节收尾范例）、[HTML接触点.md](caldera/HTML接触点.md)（R-C2X-87，占位符表与条件/检测两行参考）、[ld.so.preload与LD_PRELOAD劫持.md](ld.so.preload与LD_PRELOAD劫持.md)（R-C2X-263，Linux 对应机制、双分支单文件编译与失败分支表写法对照）、[ELF构造器注入与修补.md](ELF构造器注入与修补.md)（R-C2X-264，`constructor` 与备份还原参考）、[代码卡 README](README.md)。
- 机制、遥测与 ATT&CK 交叉核对：
  - [Linux进程注入与内存执行/检测映射](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/检测映射.md)：`T1574.006 Dynamic Linker Hijacking` 库内交叉索引、预加载库与运行期 `maps` 观测对比思路（Linux `ld.so` 机制不等同于 macOS dyld，本卡仅作跨平台对照，macOS 差异已在易错点逐条说明）。
  - [macOS持久化/检测映射](../../../检测响应/持久化与启动链/macOS持久化/检测映射.md) 与 [机制与源码拆解](../../../检测响应/持久化与启动链/macOS持久化/机制与源码拆解.md)：macOS 遥测面边界（无通用 eBPF、OpenBSM `auditd` 与 DTrace 受限、优先统一日志/Endpoint Security/平台状态）、统一日志保留窗口与字段漂移注意事项；[来源说明：macOS持久化](../../../参考资料/来源说明/红队与对抗/macOS持久化.md)（Apple 文档版权保留、MITRE ATT&CK 页面只登记与转述的库内处理口径）。
  - [02-脚本解释器测试定义注释](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/02-脚本解释器测试定义注释.md)（「T1059.004：Unix Shell」小节核对编号与名称）；[检测映射与回滚（持久化命令卡）](../../../检测响应/持久化与启动链/命令卡/检测映射与回滚.md)（macOS 统一日志 `log show --predicate` 使用形态与回滚核对风格）；[Sparkle应用更新与签名校验/检测映射](../../../桌面客户端/Sparkle应用更新与签名校验/检测映射.md)（macOS 代码签名、Team ID 与 entitlement 校验判读语境）。
  - [Sigma规则 README](../../../检测响应/Sigma规则/README.md)（库内规则归档入口；经检索库内 Sigma 归档未含 macOS `DYLD_INSERT_LIBRARIES` 规则）。本次编写环境不是 macOS，库内也没有归档 `dyld` 源码或 Apple 官方 dyld 手册全文，因此 dyld 行为描述基于 Apple 公开文档/dyld 手册的公开机制与 macOS 13/14 已知行为做静态核对，全部标为 `文档核对`。

### 官方文档与外部出处（Apple 文档版权保留，仅登记地址与转述要点，未复制正文）

| 来源 | 发布者 | 原始地址或手册入口 | 版本与许可 | 核对内容与说明 |
| --- | --- | --- | --- | --- |
| dyld(1) / Dyld Man Page Reference | Apple Inc. | <https://developer.apple.com/library/archive/documentation/DeveloperTools/Reference/Dyld_ManpageRef/index.html>（另见目标机 `man dyld`） | Apple 归档开发者文档，版本随系统/SDK；Apple 版权保留 | `DYLD_INSERT_LIBRARIES`、`DYLD_LIBRARY_PATH`、`DYLD_PRINT_LIBRARIES`、`DYLD_PRINT_RPATHS` 等环境变量名称与作用；本库未归档全文，具体拒绝文本以 macOS 13/14 实测为准 |
| `dlsym`/`dlopen`/`dlerror`/`dladdr` 手册 | Apple Inc. | 目标机 `man dlsym`、`man dlopen`、`man dladdr` | 随 macOS/Xcode CLT 提供；Apple 版权 | `RTLD_NEXT`/`RTLD_DEFAULT`/`RTLD_LAZY` 语义、`dlerror` 判错顺序与 `Dl_info` 结构 |
| Hardened Runtime 文档 | Apple Inc. | <https://developer.apple.com/documentation/security/hardened_runtime> | 以官方在线页面为准；Apple 版权保留 | hardened runtime 默认限制 `DYLD_*` 环境变量与动态库加载；`com.apple.security.cs.allow-dyld-environment-variables` 与 `com.apple.security.cs.disable-library-validation` entitlement 的作用分层 |
| Code Signing Guide 与 `codesign(1)` | Apple Inc. | <https://developer.apple.com/library/archive/documentation/Security/Conceptual/CodeSigningGuide/index.html>（另见目标机 `man codesign`） | Apple 归档文档/手册；Apple 版权保留 | `codesign -dv --verbose=2`（输出至 stderr）、`--options runtime` 设置 hardened runtime 标志、ad-hoc 签名 `codesign -s -` 与 `TeamIdentifier` 字段含义 |
| `otool(1)` 手册与 Mach-O Loader 头文件 | Apple Inc. | 目标机 `man otool`；SDK `<mach-o/loader.h>`、`<mach-o/dyld.h>` | 随 Xcode CLT / macOS SDK；Apple 版权/头文件许可 | `LC_RPATH`、`LC_LOAD_DYLIB`、`LC_LOAD_WEAK_DYLIB` 与 `@rpath`/`@loader_path`/`@executable_path` 展开、`LC_RPATH` 在 `otool -l` 的输出格式 |
| About System Integrity Protection on your Mac 与 `csrutil(8)` | Apple Inc. | <https://support.apple.com/HT204899>（另见目标机 `man csrutil`） | 以官方支持页面/系统手册为准；Apple 版权保留 | SIP 对受保护路径与系统二进制 `DYLD_*` 环境变量的限制、`csrutil status` 输出含义；本卡建议保持 `enabled` |
| Xcode Command Line Tools 下载与安装 | Apple Inc. | <https://developer.apple.com/download/all/> 或 `xcode-select --install` | Xcode CLT（卡头基线 `clang` 15+，随 CLT 包发行）；Apple 软件许可协议 | `clang`、`otool`、`codesign` 工具来源；安装包可用 `pkgutil --check-signature` 核对 Apple 签名（不在 D02 第 8 节第三方包表内，故在此写明官方获取与校验方式） |
| `jq` 官方仓库（可选校验工具） | jq contributors | <https://github.com/jqlang/jq> | 1.7+（符合 D02 第 8 节基线）；MIT | 可选校验 `cskf.json` 与 JSONL，非本卡程序运行依赖 |
| MITRE ATT&CK：T1574.006 Dynamic Linker Hijacking | The MITRE Corporation | <https://attack.mitre.org/techniques/T1574/006/> | 页面版本以 MITRE 官方站点为准；版权归 MITRE（编号与名称仅作出处标注） | 核对 `DYLD_INSERT_LIBRARIES` 所属动态链接器劫持子技术编号与名称 |
| MITRE ATT&CK：T1574.004 Dylib Hijacking | The MITRE Corporation | <https://attack.mitre.org/techniques/T1574/004/> | 同上 | 核对 macOS dylib 劫持（搜索路径/可写目录同名库加载）子技术编号与名称 |
| MITRE ATT&CK：T1059.004 Unix Shell | The MITRE Corporation | <https://attack.mitre.org/techniques/T1059/004/> | 同上 | 核对 `T1059.004` = Command and Scripting Interpreter: Unix Shell；与库内 T1059.004 注释文件交叉一致 |

### 许可

本文与所附 `dyld_dylib_lab.c` 源码（含提取得到的 `evil.c`）均为项目原创内容（项目补写），采用 **MIT** 许可。文中引用的 Apple 文档、`dyld`/`codesign`/`otool`/`csrutil`/`vmmap`/`log` 工具名称、Mach-O 常量与系统接口版权归 Apple Inc. 所有，Apple 开发者文档与支持页面版权保留，本卡仅以链接与中文转述方式说明机制，未复制原文段落；MITRE ATT&CK 编号、名称与 URL 归 The MITRE Corporation 所有，仅作出处标注。示例中的 `/tmp/cskf-dyld-lab/`、`./evil.dylib`、`./rpath_lab`、`evil.dylib`、测试标记 `CSKF_DYLD_IO_0123456789` 与时间戳均为隔离靶场占位或虚构值，不含真实域名、公网 IP、令牌、凭据、密钥、真实主机名或实机运行记录。

证据状态：**文档核对**（编写环境非 macOS，未在 macOS 13/14 arm64/x86_64 虚拟机编译运行、未执行 `DYLD_INSERT_LIBRARIES` 或搜索路径放置、未采集统一日志/`vmmap`/`codesign`/`csrutil` 实机输出或 Endpoint Security 事件）。本卡编写与静态核对日期：2026-12-23。

