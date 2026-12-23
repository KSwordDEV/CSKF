# macOS Mach-O 内存加载器（R-C2X-270）

语言/运行时：C11（C/Objective-C 工具链，clang 15+，单文件 `.c`，POSIX/pthreads；不依赖 Objective-C 运行时） ｜ 平台与架构：macOS 13/14 隔离虚拟机，arm64（Apple Silicon）或 x86_64 ｜ 依赖与版本：Xcode Command Line Tools（clang 15+、`codesign`、`plutil`、`vmmap`、`otool`、`nm`）、macOS SDK 13/14、libSystem（pthread、CommonCrypto、OSCacheControl）；自备载荷生成可选 `llvm-objcopy`/`objcopy`、`nasm`、`xxd` ｜ 前提与权限：仅自备测试程序与隔离虚拟机；当前用户普通权限；arm64 需 ad-hoc 签名 `codesign -s - --force --entitlements <ENTITLEMENTS_PLIST>`；只在本进程内映射与执行，不向其他进程注入 ｜ 动作：自备位置无关测试载荷（`clang -c -fPIC payload.c` 后用 `objcopy`/`xxd -i` 转字节，或 `nasm` 汇编函数） → 四层配置合并 → 读取 `<PAYLOAD_BIN>` 并校验 `<PAYLOAD_SIZE>` → x86_64：`mmap(RW)` → `memcpy` → `mprotect(RX)`；arm64：`mmap(RWX, MAP_JIT)` → `pthread_jit_write_protect_np(0)` 写入 → `sys_icache_invalidate` → `pthread_jit_write_protect_np(1)` 执行 → 执行 `<ITERATIONS>` 次（直接函数指针调用或 `pthread_create`→`pthread_join`） → `mprotect(PROT_READ)` 与 `munmap` 收尾 ｜ 占位符：`<PAYLOAD_BIN>`、`<PAYLOAD_SIZE>`、`<ITERATIONS>`、`<ENTITLEMENTS_PLIST>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应清单行 R-C2X-270，给出一个可构建的 macOS C11 单文件加载器，源文件保存为 `MachO内存加载器.c`（UTF-8 无 BOM）。程序在本进程内把「自备位置无关测试载荷字节」映射到匿名内存、复制、切换页保护并执行，用于防守方与学习者在隔离虚拟机中观察三件事：匿名可执行映射在 `vmmap` 中的形态、`mmap`/`mprotect` 调用序列与页保护变化、arm64 上 `MAP_JIT` 与 `pthread_jit_write_protect_np` 的线程级写保护切换。

「Mach-O 内存加载器」在本卡中限定为**加载从自备 Mach-O 目标文件提取的原始代码字节**，不解析 Mach-O 头、`LC_SEGMENT`、符号表、重定位或 `dyld` 绑定；它不加载 dylib、不修补导入表、不走 `dlopen`。载荷须自包含、位置无关（不调用 libc、不访问未随载荷携带的全局数据），入口遵循平台 ABI：直接调用按 `void (*)(void)` 传入，线程模式按 `void *(*)(void *)` 传入。程序只读 `<PAYLOAD_BIN>` 文件，不联网、不写文件、不创建持久化项、不读写其他进程内存、不修改系统二进制或签名。

- 只在自有隔离靶场、自建测试虚拟机或自用测试进程内运行；不向其他进程注入，不调用 `task_for_pid`/`mach_vm_write`/`thread_create_running` 等跨进程接口，不尝试绕过 SIP/AMFI/EndpointSecurity，不投毒第三方程序。
- 只存源码与说明，不提交编译产物、测试载荷 `.bin`/`.o`、签名副本与日志；`<PAYLOAD_BIN>`、`<ENTITLEMENTS_PLIST>` 在隔离虚拟机临时目录替换为自备测试文件。
- `--selftest` 只做四层配置合并、载荷文件读取与长度/摘要校验、页数换算与 entitlements plist 预检，并向 `stdout` 输出摘要；不调用 `mmap`/`mprotect`/`pthread_create`，不写入或执行任何映射，不向 `stderr` 之外写文件。
- 配置注入、JSON Lines 日志、退出码与短码按 [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../项目文档/写作规范.md)。清单行见 [RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)，目录见 [控制通道与远程任务 README](../../README.md)；Linux 侧同构的 `mmap RW → mprotect RX` 加载片段见 [内存保护.md](../../../二进制/漏洞利用与开发/Shellcode命令卡/内存保护.md) 与 [检测观测.md](../../../二进制/漏洞利用与开发/Shellcode命令卡/检测观测.md)，Windows 私有可执行页对照见 [私有可执行页与映像节偏好.md](memory/私有可执行页与映像节偏好.md)。
- 证据状态为 `文档核对`：源码按 macOS 13/14 SDK 的 `mmap(2)`、`mprotect(2)`、`pthread_jit_write_protect_np(3)`、`sys_icache_invalidate` 与 EndpointSecurity 事件名静态撰写，未在 macOS 上编译、运行或采集主机事件，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **载荷来源与格式边界**。自备测试载荷用 `clang -arch <arch> -O2 -fPIC -fno-stack-protector -c payload.c` 生成 Mach-O 目标文件，再用支持 Mach-O 的 `objcopy`/`llvm-objcopy --only-section=__TEXT,__text -O binary` 提取原始代码字节；需要手写汇编时用 `nasm -f macho64`，再提取 `__TEXT,__text`；`xxd -i` 用于查看字节或把字节嵌进其他测试宿主。C 函数型测试载荷不要调用 `printf`/`malloc` 等 libc、不要引用字符串常量或全局变量，否则 `.text` 中会留下对未映射页或 GOT/外部符号的引用，复制到匿名内存后执行会崩溃或跳到无意义地址。`-fno-stack-protector` 避免为没有栈保护运行时的裸映射引入 `__stack_chk_fail` 引用；`-fPIC` 让代码使用位置无关寻址。`<PAYLOAD_SIZE>` 为载荷字节数，`0` 表示采用文件实际大小，非 `0` 时必须与文件 `st_size` 一致，否则按 `E_VERIFY`（退出 3）拒绝。
2. **x86_64 的 RW→RX 两段式保护**。x86_64 路径先用 `mmap(NULL, map_len, PROT_READ|PROT_WRITE, MAP_PRIVATE|MAP_ANONYMOUS, -1, 0)` 申请匿名私有可写页，`memcpy` 写入载荷后调用 `mprotect(addr, map_len, PROT_READ|PROT_EXEC)` 去掉写权限、加上执行权限；`map_len` 由 `sysconf(_SC_PAGESIZE)` 向上取整到页边界（x86_64 通常 4 KiB），`mprotect` 的地址由 `mmap` 保证页对齐。若进程带 Hardened Runtime 且没有 `com.apple.security.cs.allow-unsigned-executable-memory` 授权，`mprotect` 可返回 `EACCES`（本卡记 `E_PERM`，退出 4）；`ENOMEM` 归 `E_INTERNAL`（退出 2）。RX 页不可回写，自修改载荷在该路径会触发访问异常。
3. **arm64 的 MAP_JIT 与线程级写保护**。Apple Silicon 在硬件层强制 W^X，JIT 代码页按 `mmap(NULL, map_len, PROT_READ|PROT_WRITE|PROT_EXEC, MAP_PRIVATE|MAP_ANONYMOUS|MAP_JIT, -1, 0)` 申请；写入前在当前线程调用 `pthread_jit_write_protect_np(0)`（关闭写保护，允许写），`memcpy` 后调用 `sys_icache_invalidate(addr, map_len)` 刷新指令缓存，再调用 `pthread_jit_write_protect_np(1)`（恢复写保护，允许执行）。这两个状态**按线程生效**：直接调用模式在主线程完成 `0→1` 后调用；`pthread` 模式在 `payload_thread_entry` 里先调用 `pthread_jit_write_protect_np(1)` 再跳入载荷。arm64 页大小通常为 16 KiB，本卡按 `sysconf(_SC_PAGESIZE)` 取整，可能把 256 字节载荷映射为 16 KiB 区域。`MAP_JIT` 在 Hardened Runtime 下需要 `com.apple.security.cs.allow-jit` 授权；授权缺失或 plist 未随签名嵌入时，`mmap` 可返回 `EPERM`/`EACCES`（记 `E_PERM`，退出 4）。若在 arm64 上绕过 `MAP_JIT` 改用普通 RW→RX 或直接执行非可执行页，可能观察到 `KERN_PROTECTION_FAILURE`（信号级终止，见「预期行为与失败分支」；本卡默认在 arm64 走 `MAP_JIT` 分支，不在正常路径制造该崩溃）。
4. **执行方式**。直接调用把 `addr` 转成函数指针 `((void (*)(void))addr)()`，循环 `<ITERATIONS>` 次；线程模式每次迭代 `pthread_create(&th, NULL, worker, &target) → pthread_join(th, &ret)`，`pthread_jit_write_protect_np` 在 worker 内对当前线程生效。若直接把 `addr` 作为 `pthread_create` 的入口（`pthread_create(&th, nullptr, (void *(*)(void *))addr, nullptr)`）也可在默认处于可执行状态的线程上工作，但本卡使用小包装函数以便在 arm64 上显式设置线程 JIT 状态并避免不同系统版本默认值差异。`pthread_create` 失败返回错误码（不是 `errno`）：`EAGAIN`/`ENOMEM` 归 `E_INTERNAL`（退出 2），`EPERM` 归 `E_PERM`（退出 4）；`pthread_join` 失败归 `E_INTERNAL`。载荷必须正常 `ret` 返回；若载荷执行 `exit`、非法指令或访问违例，进程会终止或崩溃，可能来不及输出 `exec.ok`、`protect.drop`、`map.unmapped` 与 `cleanup.ok`，因此 `<ITERATIONS>` 上限设为 1000，隔离虚拟机快照作为最终回滚。
5. **收尾与失败清理**。执行结束后先 `mprotect(addr, map_len, PROT_READ)` 去掉执行权限（失败记 WARN 并继续），再 `munmap(addr, map_len)`；`munmap` 失败记 `E_INTERNAL`（退出 2）。映射建立前读取的载荷堆缓冲区在 `memcpy` 后立即 `free`，不留在进程内存；`mprotect(RW→RX)` 或 `mmap(MAP_JIT)` 失败路径在返回前不会留下待解映区域（`mprotect` 失败时先 `munmap` 再返回）。若 `map_payload` 失败，`run` 直接退出，无需清理。
6. **失败分支与退出码映射**。D02 退出码取 `0` 成功、`1` 参数错误、`2` 内部/资源错误、`3` 校验失败、`4` 权限不足：`mmap` 返回 `MAP_FAILED` 且 `errno` 为 `EPERM`/`EACCES` → 4（`E_PERM`），`ENOMEM` → 2（`E_INTERNAL`）；`mprotect` 返回 `EACCES`（W^X 或 Hardened Runtime/硬签名限制）→ 4（`E_PERM`）；`pthread_create` 失败按上条；载荷文件缺失 → 1（`E_NOT_FOUND`），载荷读取被拒 → 4（`E_PERM`），载荷为空或超 16 MiB → 1（`E_ARG`），`payload_size` 与文件不符 → 3（`E_VERIFY`）；配置 JSON 语法/BOM/非 UTF-8/重复键/顶层非对象/空文件/超 1 MiB → 3（`E_JSON`），字段类型不符 → 3（`E_VERIFY`），数值格式或范围不符 → 1（`E_ARG`）。
7. **四层配置与日志脱敏**。`命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏`；`<CONFIG_FILE>` 按 `--config > CSKF_CONFIG > ./cskf.json` 解析，显式指定但不存在退出 1（`E_ARG`），默认路径缺失记一次 WARN 后继续。日志写 `stderr`，字段按 D02 第 4 节，`component` 固定 `macholoader`，`session_id`/`task_id` 为空串；只记录载荷字节数、SHA-256 前 8 位十六进制（前 4 字节）与映射长度，不记录载荷内容、映射地址、堆地址、配置路径、令牌或凭据；entitlements plist 只记两个键是否存在，不输出 plist 正文。
8. **`--selftest` 与检测边界**。`--selftest` 读取配置与载荷文件、计算 SHA-256 前缀、换算页数并预检 entitlements plist，不调用 `mmap`/`mprotect`/`pthread_create`/`sys_icache_invalidate`；运行它不会产生匿名可执行映射。ATT&CK 对应上，本卡属于本进程内的反射式/匿名代码加载（`T1620 Reflective Code Loading`）；`T1055 Process Injection` 描述的是跨进程注入，本卡不涉及，若扩展为向其他进程写入并执行才进入 `T1055` 的观测面，相关对照见 [T1620 与 T1106 反射加载注释](../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md) 与 [T1055 进程注入子技术对照](../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)。

## 自备测试载荷与签名

本卡的载荷是**位置无关、无外部符号**的原始代码字节，通常从自备 C 测试函数编译出的 Mach-O 目标文件 `__TEXT,__text` 节提取，或用 `nasm -f macho64` 汇编后提取。下面的命令只在隔离虚拟机的临时目录执行，生成的 `payload.c`、`payload.o`、`payload.bin`、`macho_loader` 与临时 entitlements plist 都不入库。

```bash
# 1) 自备最小 C 测试载荷：位置无关、不调用 libc、不访问全局数据，返回 120（1..15 求和）
printf '%s\n' '__attribute__((noinline)) int cskf_test_payload(void) { volatile int x = 0; for (int i = 1; i <= 15; i++) x += i; return x; }' > payload.c
clang -arch arm64 -O2 -fPIC -fno-stack-protector -c payload.c -o payload.o

# 2) 把 __TEXT,__text 节提取为原始字节；工具链需提供支持 Mach-O 的 objcopy/llvm-objcopy
#    某些 Xcode 版本不附带该工具，可改用 nasm -f macho64 汇编，或用本地脚本解析 Mach-O 节偏移
xcrun llvm-objcopy --only-section=__TEXT,__text -O binary payload.o payload.bin

# 3) 用 xxd 查看字节或生成 C 数组（仅用于核对或嵌入其他测试宿主；本加载器读取 payload.bin 文件）
xxd -i payload.bin | head -n 8

# 4) 生成签名用 entitlements plist 并用 plutil 校验（省略 DOCTYPE，避免引入外部地址）
cat > jit.entitlements.plist <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0">
<dict>
  <key>com.apple.security.cs.allow-jit</key>
  <true/>
  <key>com.apple.security.cs.allow-unsigned-executable-memory</key>
  <true/>
</dict>
</plist>
EOF
plutil -lint jit.entitlements.plist

# 5) 编译加载器并 ad-hoc 签名；x86_64 把 -arch arm64 与签名目标换成对应架构产物
clang -arch arm64 -std=c11 -O2 -Wall -Wextra -o macho_loader MachO内存加载器.c -lpthread
codesign -s - --force --entitlements jit.entitlements.plist macho_loader
codesign -d --entitlements :- macho_loader
```

条件：仅在自备 macOS 13/14 隔离虚拟机中执行；`-arch` 与虚拟机架构一致；`payload.bin` 为自备测试载荷（1 字节–16 MiB），不下载、不复制第三方载荷；`codesign -s -` 只对本机自建的 `macho_loader` 与测试 plist 使用，若启用 Hardened Runtime 可加 `--options runtime`。
检测/噪声：`clang`、`codesign` 与 `plutil` 只在构建机留下本地构建产物与本地签名记录（签名过程可能在统一日志/`amfid` 留下查询记录）；生成 `payload.bin` 不接触网络；加载器运行时对 `payload.bin` 的读取与匿名映射由下文观测点覆盖。

## 配置、占位符与日志

D02 第 2 节固定表未列 `<PAYLOAD_BIN>`、`<PAYLOAD_SIZE>`、`<ITERATIONS>`、`<ENTITLEMENTS_PLIST>`，本卡按 D02 尖括号命名规则在卡内声明（跨卡复用前先登记到 D02 第 2 节并同步 D18 术语表）；另两个是 D02 已有占位符。只列本卡用到的项：

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<PAYLOAD_BIN>`（本卡新增） | path，默认 `./payload/payload.bin`；路径 1–260 字符，不含控制字符 | `payload_bin` | `CSKF_PAYLOAD_BIN` | `CSKF_PAYLOAD_BIN_DEFAULT` | `--payload-bin` | 自备位置无关测试载荷原始字节文件；1 字节–16 MiB，按普通文件读取 |
| `<PAYLOAD_SIZE>`（本卡新增） | uint32，默认 `0`（0 表示按文件实际大小）；非 0 时范围 1–16777216 | `payload_size` | `CSKF_PAYLOAD_SIZE` | `CSKF_PAYLOAD_SIZE_DEFAULT` | `--payload-size` | 校验载荷字节数；非 0 且与文件大小不符退出 3（`E_VERIFY`）；映射长度按系统页大小向上取整 |
| `<ITERATIONS>`（本卡新增） | uint32，默认 `3`；范围 1–1000 | `iterations` | `CSKF_ITERATIONS` | `CSKF_ITERATIONS_DEFAULT` | `--iterations` | 载荷执行次数；直接或线程模式每次迭代执行一次，逐次 DEBUG 记耗时 |
| `<ENTITLEMENTS_PLIST>`（本卡新增） | path，默认 `./build/macho_loader.entitlements.plist`；路径 1–260 字符 | `entitlements_plist` | `CSKF_ENTITLEMENTS_PLIST` | `CSKF_ENTITLEMENTS_PLIST_DEFAULT` | `--entitlements` | 签名用 entitlements plist；程序只读检查 `allow-jit` 与 `allow-unsigned-executable-memory` 两个键是否存在，缺失只记 WARN，不阻止运行 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与尾随内容 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自有命令行选项（非占位符）：`--mode direct|thread`（执行方式，默认 `direct`；仅命令行，不进 JSON 与环境变量）、`--selftest`（只读自检）、`--help`。合并顺序：命令行 > 非空 `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏。错误分类：未知/缺值参数、路径长度越界、数值范围越界、`log_level` 非枚举、显式配置不存在退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB 退出 3（`E_JSON`）；JSON 字段类型不符退出 3（`E_VERIFY`）；环境变量数值解析失败退出 3（`E_VERIFY`）；配置读取被拒退出 4（`E_PERM`）；其他读取或分配错误退出 2（`E_INTERNAL`）。

隔离靶场 `cskf.json` 示例（只含本卡字段，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "payload_bin": "./payload/payload.bin",
  "payload_size": 0,
  "iterations": 3,
  "entitlements_plist": "./build/macho_loader.entitlements.plist",
  "log_level": "INFO"
}
```

条件：仅在隔离靶场临时目录使用，测试后删除，不提交入库；默认配置路径不存在时跳过 JSON 层并记 WARN；显式 `--config`/`CSKF_CONFIG` 不存在退出 1（`E_ARG`）；JSON 块按 RFC 8259 不支持注释与尾随逗号；`payload_size` 为 `0` 时采用文件大小。
检测/噪声：读取配置只产生一次受控的本地文件读取，不创建映射、不联网；`config.loaded` 只记合并后的日志级别、执行模式、迭代次数、配置的 `payload_size`、JIT 支持标志与 selftest 标志，不打印配置文件原文、载荷路径与内容。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `macholoader`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字节）；可选 `err`、`bytes`、`duration_ms`（不使用 `remote_addr`）。事件名：`config.loaded`、`config.unknown`、`payload.verified`、`entitlement.checked`、`entitlement.recommend`、`selftest.begin`、`selftest.ok`、`mmap.ok`、`payload.copied`、`icache.invalidated`、`protect.ok`、`exec.iteration`（DEBUG）、`exec.ok`、`protect.drop`、`map.unmapped`、`cleanup.ok`、`fatal`。

一条虚构的成功流程日志示例（时间戳、摘要前缀与字节数均为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.010Z","level":"INFO","component":"macholoader","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO mode=direct iterations=3 payload_size=0 jit_supported=1 selftest=0"}
{"ts":"2026-12-23T08:00:00.012Z","level":"INFO","component":"macholoader","event":"payload.verified","session_id":"","task_id":"","rc":0,"msg":"payload file verified: bytes=256 sha256_8=9f2c1a7d","bytes":256}
{"ts":"2026-12-23T08:00:00.013Z","level":"INFO","component":"macholoader","event":"entitlement.checked","session_id":"","task_id":"","rc":0,"msg":"entitlements plist checked: allow_jit=1 allow_unsigned_executable_memory=1"}
{"ts":"2026-12-23T08:00:00.016Z","level":"INFO","component":"macholoader","event":"mmap.ok","session_id":"","task_id":"","rc":0,"msg":"anonymous MAP_JIT RWX mapping created","bytes":16384}
{"ts":"2026-12-23T08:00:00.017Z","level":"INFO","component":"macholoader","event":"payload.copied","session_id":"","task_id":"","rc":0,"msg":"payload copied into MAP_JIT region","bytes":256}
{"ts":"2026-12-23T08:00:00.018Z","level":"INFO","component":"macholoader","event":"icache.invalidated","session_id":"","task_id":"","rc":0,"msg":"instruction cache invalidated via sys_icache_invalidate","bytes":16384}
{"ts":"2026-12-23T08:00:00.021Z","level":"DEBUG","component":"macholoader","event":"exec.iteration","session_id":"","task_id":"","rc":0,"msg":"payload iteration 1/3 executed via direct","duration_ms":0}
{"ts":"2026-12-23T08:00:00.022Z","level":"INFO","component":"macholoader","event":"exec.ok","session_id":"","task_id":"","rc":0,"msg":"payload executed: iterations=3 mode=direct"}
{"ts":"2026-12-23T08:00:00.023Z","level":"INFO","component":"macholoader","event":"protect.drop","session_id":"","task_id":"","rc":0,"msg":"mprotect(PROT_READ) removed execute permission","bytes":16384}
{"ts":"2026-12-23T08:00:00.024Z","level":"INFO","component":"macholoader","event":"map.unmapped","session_id":"","task_id":"","rc":0,"msg":"anonymous mapping removed","bytes":16384}
{"ts":"2026-12-23T08:00:00.025Z","level":"INFO","component":"macholoader","event":"cleanup.ok","session_id":"","task_id":"","rc":0,"msg":"mapping unmapped and process exiting without mapped payload"}
```

条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；`--log-level DEBUG` 才会出现 `exec.iteration`。
检测/噪声：日志为本程序自产记录，不是系统遥测，也不等于 EndpointSecurity/统一日志；`msg` 只含阶段、长度、摘要前缀与结果，不含载荷字节、映射地址、配置路径与 entitlements 正文。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 只读检查通过；映射、写入、执行与解映清理全部成功 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值、`--mode` 非 `direct`/`thread`、`log_level` 非枚举、路径长度越界、`iterations` 不在 1–1000、`payload_size` 不在 `0` 或 1–16777216、JSON 数值格式非法、显式配置不存在（`E_ARG`）；载荷文件不存在（`E_NOT_FOUND`）；载荷为空或超 16 MiB（`E_ARG`） |
| 2 | `E_INTERNAL` | `mmap` 返回 `ENOMEM` 或其他非权限错误；`mprotect` 返回非 `EACCES`/`EPERM`/`ENOMEM` 错误；`pthread_create`/`pthread_join` 失败（非 `EPERM`）；`munmap` 失败；配置/载荷读取的内部 I/O 或内存分配失败 |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB（`E_JSON`）；JSON 字段类型不符、`payload_size` 与文件大小不一致、非 `arm64` 构建请求 MAP_JIT、页大小异常（`E_VERIFY`）；环境变量数值解析失败（`E_VERIFY`） |
| 4 | `E_PERM` | `mmap` 返回 `EPERM`/`EACCES`（如 arm64 缺 `allow-jit` 授权、Hardened Runtime 限制）；`mprotect(RX)` 返回 `EACCES`/`EPERM`（W^X 或硬签名限制）；`pthread_create` 返回 `EPERM`；配置或载荷读取权限被拒 |

构建：`clang -arch arm64 -std=c11 -O2 -Wall -Wextra -o macho_loader MachO内存加载器.c -lpthread`（x86_64 将 `-arch arm64` 换成 `-arch x86_64`；clang 15+、macOS SDK 13/14；输出 `macho_loader` 放在仓库外或临时目录，不提交；arm64 签名用 `codesign -s - --force --entitlements <ENTITLEMENTS_PLIST> macho_loader`，自备测试载荷与 plist 生成见上文）。

校验：`clang -arch arm64 -std=c11 -O2 -Wall -Wextra -fsyntax-only MachO内存加载器.c`；在隔离虚拟机运行 `./macho_loader --selftest`（期望退出码 0，`stdout` 含 `selftest ok` 与 `no_memory_map=1`，`stderr` JSONL 可被 `jq -e .` 逐行解析），再用 `plutil -lint <ENTITLEMENTS_PLIST>` 与 `codesign -d --entitlements :- macho_loader` 核对签名。

## 代码单元

源码按职责分为 13 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉每块首行的 `// MachO内存加载器.c 第 n/13 段` 注释）即得可由 `构建：`/`校验：` 命令处理的单文件程序 `MachO内存加载器.c`。注释按 [写作规范](../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，说明意图、约束与失败走向；macOS 13/14 头文件与运行时行为均在解析与注释中标注待实机核对项。

### 1. 文件头、编译期默认宏、常量与共享类型

本段给出 `MachO内存加载器.c` 的用途与边界、系统头文件、`MAP_JIT`/`MAP_ANONYMOUS` 兜底宏、六个编译期默认宏、上限常量，以及 `CardError`、`Options`、`CliArgs`、`JsonFields` 四个共享类型和全局错误/日志级别。所有默认值仅用于隔离靶场，不写真实地址、凭据与密钥。

```c
// MachO内存加载器.c 第 1/13 段：文件头、编译期默认宏、常量与共享类型
// MachO内存加载器.c —— R-C2X-270 macOS Mach-O 内存加载器（仅自备测试程序与隔离虚拟机）
// 用途：把自备位置无关测试载荷（从自备 Mach-O __TEXT,__text 提取的原始字节）在
//       当前进程内映射为匿名可执行内存并执行，演示 x86_64 RW→RX 与 arm64 MAP_JIT 路径。
// 输入：--config/CSKF_CONFIG（D02 四层配置）、--log-level、--payload-bin、--payload-size、
//       --iterations、--entitlements、--mode direct|thread、--selftest、--help。
// 依赖：macOS 13/14（arm64 或 x86_64）、Xcode Command Line Tools clang 15+、libSystem、
//       CommonCrypto（SHA-256）、OSCacheControl（sys_icache_invalidate）；不依赖第三方库。
// 输出：stderr 上 JSON Lines 日志（D02 第 4 节），--help/--selftest 摘要写 stdout；
//       退出码 0–4 按 D02 第 5.1 节。不写真实地址、凭据、密钥；不执行真实恶意载荷。
//       只在本进程内映射与执行，不读写其他进程内存，不建立网络连接，不写持久化项。
#define _DARWIN_C_SOURCE 1
#include <CommonCrypto/CommonDigest.h>
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <libkern/OSCacheControl.h>
#include <limits.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

// 部分 SDK 头文件在严格 C11 下不暴露 MAP_ANONYMOUS，按 BSD 习惯回退到 MAP_ANON。
#ifndef MAP_ANONYMOUS
#define MAP_ANONYMOUS MAP_ANON
#endif
// MAP_JIT 在 macOS 10.14+ SDK 的 <sys/mman.h> 定义；此处兜底仅用于旧头文件编译。
#ifndef MAP_JIT
#define MAP_JIT 0x800
#endif

// ---- 编译期默认宏（CSKF_<NAME>_DEFAULT）；只使用隔离靶场默认值，不含真实地址与凭据 ----
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_PAYLOAD_BIN_DEFAULT
#define CSKF_PAYLOAD_BIN_DEFAULT "./payload/payload.bin"
#endif
#ifndef CSKF_PAYLOAD_SIZE_DEFAULT
#define CSKF_PAYLOAD_SIZE_DEFAULT 0u
#endif
#ifndef CSKF_ITERATIONS_DEFAULT
#define CSKF_ITERATIONS_DEFAULT 3u
#endif
#ifndef CSKF_ENTITLEMENTS_PLIST_DEFAULT
#define CSKF_ENTITLEMENTS_PLIST_DEFAULT "./build/macho_loader.entitlements.plist"
#endif

// 上限常量：载荷 ≤16 MiB（与 D02 <SHELLCODE_FILE> 上限一致），配置 ≤1 MiB，授权 plist ≤64 KiB
#define CSKF_MAX_PAYLOAD (16u * 1024u * 1024u)
#define CSKF_MAX_ITERATIONS 1000u
#define CSKF_MAX_CONFIG_BYTES (1024u * 1024u)
#define CSKF_MAX_ENTITLEMENTS_BYTES (64u * 1024u)
#define CSKF_MAX_PATH_CHARS 260u
#define CSKF_MSG_MAX 256u

// 日志级别阈值：数值越小越详细；emit_log 丢弃低于 g_log_level 的记录
enum { LOG_DEBUG = 0, LOG_INFO = 1, LOG_WARN = 2, LOG_ERROR = 3 };

// CardError：全局受控错误，code 为 D02 第 5.1 节退出码（0–4），short_code 为短码，
// detail 在 main 写 fatal 日志时拼进 err 字段；程序用 set_error 写入并返回对应退出码。
typedef struct {
    int code;
    char short_code[16];
    char detail[320];
} CardError;

// Options：四层合并后的运行期配置；路径字段长度上限 260 字符（D02 2.1 的 path 约束）
typedef struct {
    char config_path[CSKF_MAX_PATH_CHARS + 1];
    char log_level[16];
    char payload_bin[CSKF_MAX_PATH_CHARS + 1];
    uint32_t payload_size;      // 0 表示按载荷文件实际大小；非 0 时必须与文件大小一致
    uint32_t iterations;        // 执行次数，1–1000
    char entitlements_plist[CSKF_MAX_PATH_CHARS + 1];
    int mode_thread;            // 0=直接函数指针调用，1=pthread_create/pthread_join
    int selftest;
    int help;
} Options;

// CliArgs：命令行解析结果，has_* 标记是否由命令行显式给出，供四层合并覆盖低优先级来源
typedef struct {
    char config_path[CSKF_MAX_PATH_CHARS + 1];
    int has_config;
    char log_level[16];
    int has_log_level;
    char payload_bin[CSKF_MAX_PATH_CHARS + 1];
    int has_payload_bin;
    uint32_t payload_size;
    int has_payload_size;
    uint32_t iterations;
    int has_iterations;
    char entitlements_plist[CSKF_MAX_PATH_CHARS + 1];
    int has_entitlements;
    int mode_thread;
    int has_mode;
    int selftest;
    int help;
} CliArgs;

// JsonFields：JSON 配置文件层提取出的字段；has_* 表示该字段出现在 JSON 中；
// bad_type/bad_number 暂存类型或数值格式错误，以便已识别字段按 D02 归 E_VERIFY/E_ARG。
typedef struct {
    char payload_bin[CSKF_MAX_PATH_CHARS + 1];
    int has_payload_bin;
    uint32_t payload_size;
    int has_payload_size;
    uint32_t iterations;
    int has_iterations;
    char entitlements_plist[CSKF_MAX_PATH_CHARS + 1];
    int has_entitlements;
    char log_level[16];
    int has_log_level;
    int unknown_count;
    int bad_type;
    char bad_type_field[64];
    int bad_number;
    char bad_number_field[64];
} JsonFields;

// 全局受控错误与日志级别：日志与错误分类共用，避免层层返回错误字符串
static CardError g_err = { 0, "E_OK", "" };
static int g_log_level = LOG_INFO;

// 前置声明：JIT 支持探测在映射段定义，配置日志需要先记录该标志
static int jit_write_protect_supported(void);
```

条件：见卡头前提；本段另需以 macOS 13/14 SDK、clang 15+ 编译；`_DARWIN_C_SOURCE` 在包含头文件前定义，避免 BSD/POSIX 声明被隐藏；只使用系统头文件与 libSystem，不引入第三方库。
检测/噪声：无独立行为，随主流程（配置合并、载荷映射与执行）触发；本段只有宏、类型与静态存储，不产生文件、进程、网络或内存保护事件。

### 2. JSON Lines 日志、错误短码与时间辅助

本段实现 `stderr` 上的 D02 JSON Lines 日志与错误辅助：`level_name`/`level_of` 在字符串与阈值间转换，`json_escape` 转义消息，`utc_now` 生成带 `Z` 的 UTC 毫秒时间戳，`set_error` 填写全局错误并返回退出码，`emit_log` 按 `g_log_level` 过滤并输出固定字段行；`msg`/`err` 截断到 256 字节，`bytes`/`duration_ms` 为负时省略。

```c
// MachO内存加载器.c 第 2/13 段：JSON Lines 日志、错误短码与时间辅助
// level_name：把 0–3 日志级别映射为 D02 规定的字符串；未知值按 ERROR 处理，保证日志枚举合法。
static const char *level_name(int lvl) {
    switch (lvl) {
        case LOG_DEBUG: return "DEBUG";
        case LOG_INFO: return "INFO";
        case LOG_WARN: return "WARN";
        default: return "ERROR";
    }
}

// level_of：把配置字符串映射为阈值；返回 -1 表示不在 DEBUG/INFO/WARN/ERROR 集合中。
static int level_of(const char *s) {
    if (strcmp(s, "DEBUG") == 0) return LOG_DEBUG;
    if (strcmp(s, "INFO") == 0) return LOG_INFO;
    if (strcmp(s, "WARN") == 0) return LOG_WARN;
    if (strcmp(s, "ERROR") == 0) return LOG_ERROR;
    return -1;
}

// json_escape：按 RFC 8259 转义 msg/err 中的引号、反斜杠和 C0 控制字符；
// 输出截断到 cap-1 并补 NUL，输入为 UTF-8 文本（本卡日志文本均为 ASCII 或英文错误串）。
static void json_escape(const char *in, char *out, size_t cap) {
    if (cap == 0) return;
    size_t o = 0;
    for (const unsigned char *p = (const unsigned char *)in; *p != '\0' && o + 1 < cap; p++) {
        unsigned char c = *p;
        // 双引号与反斜杠前加转义符，防止截断单行 JSON 结构
        if (c == '"' || c == '\\') {
            if (o + 2 >= cap) break;
            out[o++] = '\\';
            out[o++] = (char)c;
        // 0x20 以上原样保留（含 UTF-8 多字节），其余控制字符转 \u00xx
        } else if (c >= 0x20) {
            out[o++] = (char)c;
        } else {
            char b[8];
            int n = snprintf(b, sizeof b, "\\u%04x", c);
            if (n < 0 || o + (size_t)n >= cap) break;
            memcpy(out + o, b, (size_t)n);
            o += (size_t)n;
        }
    }
    out[o] = '\0';
}

// utc_now：生成 D02 要求的 RFC 3339 UTC 毫秒时间戳（必须带 Z），写入 out；
// clock_gettime 失败时退化为秒级精度，gmtime_r 线程安全地分解 UTC 时间。
static void utc_now(char *out, size_t cap) {
    struct timespec ts;
    if (clock_gettime(CLOCK_REALTIME, &ts) != 0) {
        ts.tv_sec = time(NULL);
        ts.tv_nsec = 0;
    }
    struct tm utc;
    if (gmtime_r(&ts.tv_sec, &utc) == NULL) {
        snprintf(out, cap, "1970-01-01T00:00:00.000Z");
        return;
    }
    // 毫秒字段取 tv_nsec 的毫秒部分，补齐三位
    long ms = (long)(ts.tv_nsec / 1000000L);
    snprintf(out, cap, "%04d-%02d-%02dT%02d:%02d:%02d.%03ldZ",
             utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
             utc.tm_hour, utc.tm_min, utc.tm_sec, ms);
}

// set_error：写入全局 CardError（退出码、短码与 vsnprintf 格式化原因）并返回 code；
// 调用方统一用 return set_error(...) 返回，main 据 g_err 写 fatal 日志。
static int set_error(int code, const char *short_code, const char *fmt, ...) {
    g_err.code = code;
    snprintf(g_err.short_code, sizeof g_err.short_code, "%s", short_code);
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(g_err.detail, sizeof g_err.detail, fmt, ap);
    va_end(ap);
    return code;
}

// emit_log：按 D02 第 4 节向 stderr 写单行 JSON Lines；lvl 低于 g_log_level 时直接丢弃；
// msg/err 截断到 256 字节后转义；bytes/duration_ms 为负时省略；写失败不改变退出码与流程。
static void emit_log(int lvl, const char *event, int rc, const char *msg,
                     const char *err, long long bytes, long long duration_ms) {
    // 阈值过滤：低于当前日志级别的记录不输出
    if (lvl < g_log_level) return;
    char ts[40];
    utc_now(ts, sizeof ts);
    // msg 限长并转义，防止控制字符破坏单行 JSON 结构
    char mtmp[CSKF_MSG_MAX + 1];
    char emsg[CSKF_MSG_MAX * 6 + 1];
    snprintf(mtmp, sizeof mtmp, "%s", msg != NULL ? msg : "");
    json_escape(mtmp, emsg, sizeof emsg);
    char line[4096];
    int n = snprintf(line, sizeof line,
                     "{\"ts\":\"%s\",\"level\":\"%s\",\"component\":\"macholoader\","
                     "\"event\":\"%s\",\"session_id\":\"\",\"task_id\":\"\","
                     "\"rc\":%d,\"msg\":\"%s\"}",
                     ts, level_name(lvl), event, rc, emsg);
    // 去掉末尾预写的 '}'，按可选字段追加后再补回；先校验固定部分未截断
    if (n < 0 || (size_t)n >= sizeof line) return;
    size_t off = (size_t)n - 1;
    if (err != NULL) {
        char etmp[CSKF_MSG_MAX + 1];
        char eerr[CSKF_MSG_MAX * 6 + 1];
        snprintf(etmp, sizeof etmp, "%s", err);
        json_escape(etmp, eerr, sizeof eerr);
        int m = snprintf(line + off, sizeof line - off, ",\"err\":\"%s\"", eerr);
        if (m < 0 || (size_t)m >= sizeof line - off) return;
        off += (size_t)m;
    }
    // 可选 bytes 字段仅在非负时出现，用于记录映射/复制字节数
    if (bytes >= 0) {
        int m = snprintf(line + off, sizeof line - off, ",\"bytes\":%lld", bytes);
        if (m < 0 || (size_t)m >= sizeof line - off) return;
        off += (size_t)m;
    }
    // 可选 duration_ms 字段仅在非负时出现，用于记录执行耗时
    if (duration_ms >= 0) {
        int m = snprintf(line + off, sizeof line - off, ",\"duration_ms\":%lld", duration_ms);
        if (m < 0 || (size_t)m >= sizeof line - off) return;
        off += (size_t)m;
    }
    if (off + 2 > sizeof line) return;
    line[off++] = '}';
    line[off] = '\0';
    // 写 stderr；即使重定向失败也不影响程序退出码
    fprintf(stderr, "%s\n", line);
    fflush(stderr);
}
```

条件：见卡头前提；本段另需 `stderr` 可写；`emit_log` 写失败不改变退出码与流程；`err` 由 `main` 在失败时拼成 `短码: 原因`。
检测/噪声：无独立行为，随主流程各阶段触发；日志是本程序自产记录，不是系统遥测；重定向到文件时由调用方 shell 创建与写入该文件。

### 3. UTF-8 校验与解析器基础

本段提供配置 JSON 解析器的公共基础：`valid_utf8` 在解析前逐码点校验输入文本，拒绝截断序列、非法续字节、过长编码、越界码点与代理区；`fnv1a64` 用于顶层键重复检测；`JParser` 保存文本游标、嵌套深度、错误类别与短原因；`jp_fail` 记录首个解析错误，`jp_ws` 跳过 JSON 空白，`jp_hex4` 读取 `\u` 后的 4 位十六进制码元。`err_kind` 约定：1 语法错误（`E_JSON`）、2 字符串超字段上限（`E_ARG`）、3 类型不符（`E_VERIFY`）、4 数值词法/范围（`E_ARG`）。

```c
// MachO内存加载器.c 第 3/13 段：UTF-8 校验与解析器基础
// valid_utf8：按 RFC 3629 校验输入字节串；输入 s/n，返回 1 表示全部码点合法，
// 返回 0 表示序列截断、续字节非法、过长编码、越界或代理区码点；失败由配置加载归 E_JSON。
static int valid_utf8(const unsigned char *s, size_t n) {
    size_t i = 0;
    // 逐码点扫描，i 为当前码点首字节偏移
    while (i < n) {
        unsigned char c = s[i];
        // ASCII 单字节直接跳过
        if (c < 0x80) { i++; continue; }
        // 按首字节高位确定 2/3/4 字节长度，其余模式非法
        size_t need;
        if ((c & 0xE0) == 0xC0) need = 2;
        else if ((c & 0xF0) == 0xE0) need = 3;
        else if ((c & 0xF8) == 0xF0) need = 4;
        else return 0;
        // 剩余字节不足则拒绝截断序列
        if (i + need > n) return 0;
        unsigned int cp = c & (0x7Fu >> need);
        // 逐个校验续字节 10xxxxxx 并拼出码点
        for (size_t k = 1; k < need; k++) {
            unsigned char d = s[i + k];
            if ((d & 0xC0) != 0x80) return 0;
            cp = (cp << 6) | (d & 0x3F);
        }
        // 拒绝过长编码、超过 U+10FFFF 与 UTF-16 代理区码点
        if ((need == 2 && cp < 0x80) || (need == 3 && cp < 0x800) ||
            (need == 4 && cp < 0x10000) || cp > 0x10FFFF ||
            (cp >= 0xD800 && cp <= 0xDFFF)) return 0;
        i += need;
    }
    return 1;
}

// fnv1a64：对 NUL 结尾的键名计算 64 位 FNV-1a 哈希，用于顶层对象的重复键检测；
// 配置键数量有限，哈希碰撞概率可忽略，不保存完整键名列表以减少栈占用。
static uint64_t fnv1a64(const char *s) {
    uint64_t h = 1469598103934665603ULL;
    while (*s != '\0') {
        h ^= (unsigned char)(*s++);
        h *= 1099511628211ULL;
    }
    return h;
}

// JParser：单遍递归下降解析器状态；s/len 指向调用方持有的配置文本，pos 为当前字节游标，
// depth 限制未知值嵌套深度（上限 32），err_kind 与 detail 记录第一个失败原因。
typedef struct {
    const char *s;
    size_t len;
    size_t pos;
    int depth;
    int err_kind;
    char detail[96];
} JParser;

// jp_fail：记录第一个解析错误（保留首次失败上下文）并返回 -1；kind 取值见本段解析。
static int jp_fail(JParser *p, int kind, const char *detail) {
    if (p->err_kind == 0) {
        p->err_kind = kind;
        snprintf(p->detail, sizeof p->detail, "%s", detail);
    }
    return -1;
}

// jp_ws：跳过 JSON 允许的空格、制表、回车与换行，不改变其他字符与游标位置。
static void jp_ws(JParser *p) {
    while (p->pos < p->len) {
        char c = p->s[p->pos];
        if (c == ' ' || c == '\t' || c == '\r' || c == '\n') p->pos++;
        else break;
    }
}

// jp_hex4：从当前游标读取 4 位十六进制码元写入 out；不足 4 位或遇非法字符返回 -1。
static int jp_hex4(JParser *p, unsigned int *out) {
    if (p->pos + 4 > p->len) return jp_fail(p, 1, "truncated \\u escape");
    unsigned int v = 0;
    for (int i = 0; i < 4; i++) {
        char c = p->s[p->pos++];
        int d;
        if (c >= '0' && c <= '9') d = c - '0';
        else if (c >= 'a' && c <= 'f') d = c - 'a' + 10;
        else if (c >= 'A' && c <= 'F') d = c - 'A' + 10;
        else return jp_fail(p, 1, "invalid \\u escape");
        v = (v << 4) | (unsigned int)d;
    }
    *out = v;
    return 0;
}
```

条件：见卡头前提；本段为纯内存字节校验与词法基础，输入文本已由配置加载限制在 1 MiB 内并排除 BOM。
检测/噪声：无独立行为，随主流程（配置合并）触发；不产生文件、网络、进程或内存保护事件。

### 4. JSON 字符串与数值词法

本段实现 JSON 字符串与数值词法：`jp_append_utf8` 把码点编码为 UTF-8 并按字段上限检查容量；`jp_parse_string` 解析双引号字符串、常见转义与 `\uXXXX` 代理对，`keep=0` 时只校验不存储，`keep=1` 时解码写入调用方缓冲；`jp_parse_number` 按 RFC 8259 校验可选负号、整数、小数与指数语法并禁止前导零，`keep=1` 时把词法复制到 32 字节缓冲，具体整数范围与类型由顶层解析器判断。字符串超长返回 `err_kind=2`（`E_ARG`），语法错误返回 `err_kind=1`（`E_JSON`），过长的数值词法返回 `err_kind=4`（`E_ARG`）。

```c
// MachO内存加载器.c 第 4/13 段：JSON 字符串与数值词法
// jp_append_utf8：把码点按 1–4 字节 UTF-8 追加到 out；out 为 NULL 时只校验不存储；
// 容量不足返回 err_kind=2（字段超长），调用方按 E_ARG 处理。
static int jp_append_utf8(JParser *p, char *out, size_t cap, size_t *n, unsigned int cp) {
    if (out == NULL) return 0;
    unsigned char tmp[4];
    size_t need;
    if (cp <= 0x7F) {
        tmp[0] = (unsigned char)cp;
        need = 1;
    } else if (cp <= 0x7FF) {
        tmp[0] = (unsigned char)(0xC0 | (cp >> 6));
        tmp[1] = (unsigned char)(0x80 | (cp & 0x3F));
        need = 2;
    } else if (cp <= 0xFFFF) {
        tmp[0] = (unsigned char)(0xE0 | (cp >> 12));
        tmp[1] = (unsigned char)(0x80 | ((cp >> 6) & 0x3F));
        tmp[2] = (unsigned char)(0x80 | (cp & 0x3F));
        need = 3;
    } else {
        tmp[0] = (unsigned char)(0xF0 | (cp >> 18));
        tmp[1] = (unsigned char)(0x80 | ((cp >> 12) & 0x3F));
        tmp[2] = (unsigned char)(0x80 | ((cp >> 6) & 0x3F));
        tmp[3] = (unsigned char)(0x80 | (cp & 0x3F));
        need = 4;
    }
    // 预留结尾 NUL，容量不足即拒绝长字符串
    if (*n + need >= cap) return jp_fail(p, 2, "string value exceeds field limit");
    memcpy(out + *n, tmp, need);
    *n += need;
    return 0;
}

// jp_parse_string：解析以双引号起始的 JSON 字符串；keep=1 时解码写入 out（容量 cap，
// 结尾补 NUL），keep=0 时只校验语法不存储。返回 0 成功，-1 失败（err_kind 1 语法/2 超长）。
static int jp_parse_string(JParser *p, char *out, size_t cap, size_t *out_len, int keep) {
    if (p->pos >= p->len || p->s[p->pos] != '"') return jp_fail(p, 1, "expected string");
    p->pos++;
    size_t n = 0;
    while (p->pos < p->len) {
        unsigned char c = (unsigned char)p->s[p->pos++];
        if (c == '"') {
            if (keep) {
                out[n] = '\0';
                if (out_len != NULL) *out_len = n;
            }
            return 0;
        }
        // JSON 字符串中禁止未转义的 C0 控制字符
        if (c < 0x20) return jp_fail(p, 1, "control character in string");
        // 普通字节（含 UTF-8 多字节序列）原样复制；输入文本已由 valid_utf8 校验
        if (c != '\\') {
            if (keep) {
                if (n + 1 >= cap) return jp_fail(p, 2, "string value exceeds field limit");
                out[n++] = (char)c;
            }
            continue;
        }
        if (p->pos >= p->len) return jp_fail(p, 1, "truncated escape");
        char e = p->s[p->pos++];
        char lit = 0;
        switch (e) {
            case '"': lit = '"'; break;
            case '\\': lit = '\\'; break;
            case '/': lit = '/'; break;
            case 'b': lit = '\b'; break;
            case 'f': lit = '\f'; break;
            case 'n': lit = '\n'; break;
            case 'r': lit = '\r'; break;
            case 't': lit = '\t'; break;
            case 'u': {
                // \uXXXX 支持代理对；孤立高/低代理按非法转义拒绝
                unsigned int cp = 0;
                if (jp_hex4(p, &cp) != 0) return -1;
                if (cp >= 0xD800 && cp <= 0xDBFF) {
                    if (p->pos + 2 > p->len || p->s[p->pos] != '\\' || p->s[p->pos + 1] != 'u')
                        return jp_fail(p, 1, "unpaired high surrogate");
                    p->pos += 2;
                    unsigned int lo = 0;
                    if (jp_hex4(p, &lo) != 0) return -1;
                    if (lo < 0xDC00 || lo > 0xDFFF) return jp_fail(p, 1, "invalid low surrogate");
                    cp = 0x10000u + ((cp - 0xD800u) << 10) + (lo - 0xDC00u);
                } else if (cp >= 0xDC00 && cp <= 0xDFFF) {
                    return jp_fail(p, 1, "lone low surrogate");
                }
                if (jp_append_utf8(p, keep ? out : NULL, cap, &n, cp) != 0) return -1;
                continue;
            }
            default: return jp_fail(p, 1, "invalid escape");
        }
        if (keep) {
            if (n + 1 >= cap) return jp_fail(p, 2, "string value exceeds field limit");
            out[n++] = lit;
        }
    }
    return jp_fail(p, 1, "unterminated string");
}

// jp_parse_number：按 RFC 8259 校验可选负号、整数、小数与指数语法；禁止前导零；
// keep=1 时把原始词法复制到 tok（超 31 字节报 err_kind=4）；不负责把数值转为 uint32。
static int jp_parse_number(JParser *p, char *tok, size_t cap, int keep) {
    size_t start = p->pos;
    if (p->pos < p->len && p->s[p->pos] == '-') p->pos++;
    if (p->pos >= p->len) return jp_fail(p, 1, "invalid number");
    char c = p->s[p->pos];
    // 整数部分：允许单个 0 或 1–9 开头的数字串，拒绝 01 之类前导零
    if (c == '0') {
        p->pos++;
    } else if (c >= '1' && c <= '9') {
        p->pos++;
        while (p->pos < p->len && isdigit((unsigned char)p->s[p->pos])) p->pos++;
    } else {
        return jp_fail(p, 1, "invalid number");
    }
    // 小数部分：小数点后至少一位数字
    if (p->pos < p->len && p->s[p->pos] == '.') {
        p->pos++;
        if (p->pos >= p->len || !isdigit((unsigned char)p->s[p->pos]))
            return jp_fail(p, 1, "invalid fraction");
        while (p->pos < p->len && isdigit((unsigned char)p->s[p->pos])) p->pos++;
    }
    // 指数部分：e/E、可选正负号与至少一位数字
    if (p->pos < p->len && (p->s[p->pos] == 'e' || p->s[p->pos] == 'E')) {
        p->pos++;
        if (p->pos < p->len && (p->s[p->pos] == '+' || p->s[p->pos] == '-')) p->pos++;
        if (p->pos >= p->len || !isdigit((unsigned char)p->s[p->pos]))
            return jp_fail(p, 1, "invalid exponent");
        while (p->pos < p->len && isdigit((unsigned char)p->s[p->pos])) p->pos++;
    }
    if (keep) {
        size_t n = p->pos - start;
        if (n + 1 > cap) return jp_fail(p, 4, "number token too long");
        memcpy(tok, p->s + start, n);
        tok[n] = '\0';
    }
    return 0;
}
```

条件：见卡头前提；本段为纯内存解析辅助；`jp_parse_string` 大容量检查仅在 `keep=1` 时对字段缓冲生效，`jp_parse_number` 的 `tok` 容量为 32 字节。
检测/噪声：无独立行为，随主流程（配置合并）触发；不产生文件、网络、进程或内存保护事件。

### 5. JSON 未知值跳过

本段实现 `jp_skip_value`：递归校验并跳过一个任意 JSON 值（对象、数组、字符串、数字与 `true`/`false`/`null` 字面量），限制嵌套深度 32 以防栈耗尽；未知字段的键与值只做语法校验、不保存内容，对象与数组中的尾随逗号、截断文本与非法字面量按 `E_JSON` 拒绝。

```c
// MachO内存加载器.c 第 5/13 段：JSON 未知值跳过
// jp_skip_value：递归校验并跳过一个任意 JSON 值（对象/数组/字符串/数字/字面量）；
// 输入为游标所在值，成功返回 0 并前移游标，失败返回 -1；嵌套深度超过 32 拒绝以防栈耗尽。
static int jp_skip_value(JParser *p) {
    if (++p->depth > 32) return jp_fail(p, 1, "nesting too deep");
    jp_ws(p);
    if (p->pos >= p->len) return jp_fail(p, 1, "unexpected end of JSON");
    char c = p->s[p->pos];
    int ok = -1;
    if (c == '"') {
        // 字符串值只校验语法与转义，不分配存储
        ok = jp_parse_string(p, NULL, 0, NULL, 0);
    } else if (c == '{') {
        // 对象：逐对解析 "key": value，键只校验不存储
        p->pos++;
        jp_ws(p);
        if (p->pos < p->len && p->s[p->pos] == '}') {
            p->pos++;
            ok = 0;
        } else {
            for (;;) {
                jp_ws(p);
                if (jp_parse_string(p, NULL, 0, NULL, 0) != 0) { ok = -1; break; }
                jp_ws(p);
                if (p->pos >= p->len || p->s[p->pos] != ':') {
                    jp_fail(p, 1, "expected ':'");
                    ok = -1;
                    break;
                }
                p->pos++;
                if (jp_skip_value(p) != 0) { ok = -1; break; }
                jp_ws(p);
                if (p->pos >= p->len) { jp_fail(p, 1, "unexpected end of JSON object"); ok = -1; break; }
                if (p->s[p->pos] == ',') {
                    p->pos++;
                    jp_ws(p);
                    // 拒绝对象尾随逗号
                    if (p->pos < p->len && p->s[p->pos] == '}') {
                        jp_fail(p, 1, "trailing comma in object");
                        ok = -1;
                        break;
                    }
                    continue;
                }
                if (p->s[p->pos] == '}') { p->pos++; ok = 0; break; }
                jp_fail(p, 1, "expected ',' or '}'");
                ok = -1;
                break;
            }
        }
    } else if (c == '[') {
        // 数组：逐项递归跳过，允许空数组，拒绝尾随逗号
        p->pos++;
        jp_ws(p);
        if (p->pos < p->len && p->s[p->pos] == ']') {
            p->pos++;
            ok = 0;
        } else {
            for (;;) {
                if (jp_skip_value(p) != 0) { ok = -1; break; }
                jp_ws(p);
                if (p->pos >= p->len) { jp_fail(p, 1, "unexpected end of JSON array"); ok = -1; break; }
                if (p->s[p->pos] == ',') {
                    p->pos++;
                    jp_ws(p);
                    if (p->pos < p->len && p->s[p->pos] == ']') {
                        jp_fail(p, 1, "trailing comma in array");
                        ok = -1;
                        break;
                    }
                    continue;
                }
                if (p->s[p->pos] == ']') { p->pos++; ok = 0; break; }
                jp_fail(p, 1, "expected ',' or ']'");
                ok = -1;
                break;
            }
        }
    } else if (c == 't') {
        // true 字面量必须完整匹配
        if (p->pos + 4 <= p->len && memcmp(p->s + p->pos, "true", 4) == 0) { p->pos += 4; ok = 0; }
        else ok = jp_fail(p, 1, "invalid literal");
    } else if (c == 'f') {
        // false 字面量必须完整匹配
        if (p->pos + 5 <= p->len && memcmp(p->s + p->pos, "false", 5) == 0) { p->pos += 5; ok = 0; }
        else ok = jp_fail(p, 1, "invalid literal");
    } else if (c == 'n') {
        // null 字面量必须完整匹配
        if (p->pos + 4 <= p->len && memcmp(p->s + p->pos, "null", 4) == 0) { p->pos += 4; ok = 0; }
        else ok = jp_fail(p, 1, "invalid literal");
    } else if (c == '-' || (c >= '0' && c <= '9')) {
        ok = jp_parse_number(p, NULL, 0, 0);
    } else {
        ok = jp_fail(p, 1, "unexpected JSON value");
    }
    p->depth--;
    return ok;
}
```

条件：见卡头前提；未知字段的值可为任意合法 JSON（含嵌套对象/数组与字符串转义）；嵌套深度上限 32，未知值不保存到配置结构。
检测/噪声：无独立行为，随主流程（配置合并）触发；纯内存解析，不打开文件、不访问网络、不修改进程内存保护。

### 6. 顶层配置对象解析

本段实现 `parse_config_json`：解析顶层对象并拒绝重复键、尾随内容与尾随逗号，提取 `payload_bin`、`payload_size`、`iterations`、`entitlements_plist`、`log_level`，未知字段计数。字符串期望位置遇到非字符串、数值期望位置遇到非数值时标记类型不符（`E_VERIFY`）；数值含负号、小数、指数、超过 `uint32` 或词法超长时标记数值错误（`E_ARG`）。返回错误类别 1/2/3/4，分别由配置加载映射到 `E_JSON`、`E_ARG`、`E_VERIFY`、`E_ARG`。

```c
// MachO内存加载器.c 第 6/13 段：顶层配置对象解析
// parse_config_json：解析配置文本的顶层 JSON 对象并填充 JsonFields；
// 返回 0 成功，1 语法错误（E_JSON），2 字符串超字段上限（E_ARG），3 类型不符（E_VERIFY），
// 4 数值词法/范围错误（E_ARG）；失败时向 detail 写入短原因，供调用方拼进日志 err。
static int parse_config_json(const char *text, size_t len, JsonFields *out,
                             char *detail, size_t detail_cap) {
    memset(out, 0, sizeof *out);
    // 显式拒绝 UTF-8 BOM（EF BB BF），D02 规定非无 BOM 文本按 E_JSON 处理
    if (len >= 3 && (unsigned char)text[0] == 0xEF &&
        (unsigned char)text[1] == 0xBB && (unsigned char)text[2] == 0xBF) {
        snprintf(detail, detail_cap, "UTF-8 BOM is not allowed");
        return 1;
    }
    JParser p;
    p.s = text;
    p.len = len;
    p.pos = 0;
    p.depth = 0;
    p.err_kind = 0;
    p.detail[0] = '\0';
    jp_ws(&p);
    // 顶层必须是对象，数组/字符串/数字/null 均拒绝
    if (p.pos >= p.len || p.s[p.pos] != '{') {
        snprintf(detail, detail_cap, "top-level JSON value must be an object");
        return 1;
    }
    p.pos++;
    uint64_t seen[128];
    int seen_n = 0;
    int ok = 0;
    for (;;) {
        jp_ws(&p);
        if (p.pos < p.len && p.s[p.pos] == '}') { p.pos++; break; }
        // 键名最长 511 字节；过长按键语法错误处理
        char key[512];
        size_t klen = 0;
        if (jp_parse_string(&p, key, sizeof key, &klen, 1) != 0) {
            if (p.err_kind == 2) {
                p.err_kind = 1;
                snprintf(p.detail, sizeof p.detail, "object key exceeds %zu bytes", sizeof key - 1);
            }
            ok = -1;
            break;
        }
        // 顶层重复键按 E_JSON 拒绝，用 FNV-1a 哈希记录已见键
        uint64_t h = fnv1a64(key);
        int dup = 0;
        for (int i = 0; i < seen_n; i++) {
            if (seen[i] == h) { dup = 1; break; }
        }
        if (dup) { jp_fail(&p, 1, "duplicate JSON key"); ok = -1; break; }
        if (seen_n >= 128) { jp_fail(&p, 1, "too many object keys"); ok = -1; break; }
        seen[seen_n++] = h;
        jp_ws(&p);
        if (p.pos >= p.len || p.s[p.pos] != ':') { jp_fail(&p, 1, "expected ':'"); ok = -1; break; }
        p.pos++;
        jp_ws(&p);
        if (p.pos >= p.len) { jp_fail(&p, 1, "unexpected end of JSON object"); ok = -1; break; }
        // 按已知字段分派；字符串/数值位置类型不符时标记 bad_type 并跳过该值
        if (strcmp(key, "payload_bin") == 0) {
            if (p.s[p.pos] != '"') {
                out->bad_type = 1;
                snprintf(out->bad_type_field, sizeof out->bad_type_field, "%s", key);
                if (jp_skip_value(&p) != 0) { ok = -1; break; }
            } else if (jp_parse_string(&p, out->payload_bin, sizeof out->payload_bin, NULL, 1) != 0) {
                ok = -1;
                break;
            } else {
                out->has_payload_bin = 1;
            }
        } else if (strcmp(key, "entitlements_plist") == 0) {
            if (p.s[p.pos] != '"') {
                out->bad_type = 1;
                snprintf(out->bad_type_field, sizeof out->bad_type_field, "%s", key);
                if (jp_skip_value(&p) != 0) { ok = -1; break; }
            } else if (jp_parse_string(&p, out->entitlements_plist, sizeof out->entitlements_plist, NULL, 1) != 0) {
                ok = -1;
                break;
            } else {
                out->has_entitlements = 1;
            }
        } else if (strcmp(key, "log_level") == 0) {
            if (p.s[p.pos] != '"') {
                out->bad_type = 1;
                snprintf(out->bad_type_field, sizeof out->bad_type_field, "%s", key);
                if (jp_skip_value(&p) != 0) { ok = -1; break; }
            } else if (jp_parse_string(&p, out->log_level, sizeof out->log_level, NULL, 1) != 0) {
                ok = -1;
                break;
            } else {
                out->has_log_level = 1;
            }
        } else if (strcmp(key, "payload_size") == 0 || strcmp(key, "iterations") == 0) {
            // 数值字段要求十进制无符号整数；字符串等非数值按类型不符处理
            char first = p.s[p.pos];
            if (first != '-' && !(first >= '0' && first <= '9')) {
                out->bad_type = 1;
                snprintf(out->bad_type_field, sizeof out->bad_type_field, "%s", key);
                if (jp_skip_value(&p) != 0) { ok = -1; break; }
            } else {
                char tok[32];
                if (jp_parse_number(&p, tok, sizeof tok, 1) != 0) { ok = -1; break; }
                int good = 1;
                // 负号、小数与指数均不是 uint32 整数；strtoull 后检查范围与 ERANGE
                if (tok[0] == '-' || strchr(tok, '.') != NULL ||
                    strchr(tok, 'e') != NULL || strchr(tok, 'E') != NULL) {
                    good = 0;
                }
                unsigned long long v = 0;
                if (good) {
                    errno = 0;
                    v = strtoull(tok, NULL, 10);
                    if (errno != 0 || v > 0xFFFFFFFFull) good = 0;
                }
                if (!good) {
                    out->bad_number = 1;
                    snprintf(out->bad_number_field, sizeof out->bad_number_field, "%s", key);
                } else if (strcmp(key, "payload_size") == 0) {
                    out->payload_size = (uint32_t)v;
                    out->has_payload_size = 1;
                } else {
                    out->iterations = (uint32_t)v;
                    out->has_iterations = 1;
                }
            }
        } else {
            // 未知字段忽略但完整校验其 JSON 语法，并计数供 WARN 日志使用
            if (jp_skip_value(&p) != 0) { ok = -1; break; }
            out->unknown_count++;
        }
        if (ok != 0) break;
        jp_ws(&p);
        if (p.pos >= p.len) { jp_fail(&p, 1, "unexpected end of JSON object"); ok = -1; break; }
        // 值后只允许 ',' 或 '}'；',' 后紧跟 '}' 为尾随逗号
        if (p.s[p.pos] == ',') {
            p.pos++;
            jp_ws(&p);
            if (p.pos < p.len && p.s[p.pos] == '}') {
                jp_fail(&p, 1, "trailing comma in object");
                ok = -1;
                break;
            }
            continue;
        }
        if (p.s[p.pos] == '}') { p.pos++; break; }
        jp_fail(&p, 1, "expected ',' or '}'");
        ok = -1;
        break;
    }
    if (ok != 0) {
        snprintf(detail, detail_cap, "%s", p.detail[0] != '\0' ? p.detail : "JSON syntax error");
        return p.err_kind != 0 ? p.err_kind : 1;
    }
    // 对象结束后只允许空白；尾随内容按 E_JSON 拒绝
    jp_ws(&p);
    if (p.pos != p.len) {
        snprintf(detail, detail_cap, "trailing content after JSON object");
        return 1;
    }
    // 类型与数值错误在语法完整通过后再报告，保证先发现结构性损坏
    if (out->bad_type) {
        snprintf(detail, detail_cap, "field %s has wrong JSON type", out->bad_type_field);
        return 3;
    }
    if (out->bad_number) {
        snprintf(detail, detail_cap, "field %s is not a uint32 integer", out->bad_number_field);
        return 4;
    }
    return 0;
}
```

条件：见卡头前提；配置文本在进入本函数前已完成 UTF-8 校验；未知字段的值可为任意合法 JSON（含嵌套对象/数组与字符串转义），只校验语法不参与配置合并；顶层键最多 128 个、键长最多 511 字节。
检测/噪声：无独立行为，随主流程（配置合并）触发；纯内存解析，不打开文件、不访问网络、不修改进程内存保护。

### 7. 文件读取、路径校验与命令行解析

本段提供后续配置与载荷加载共用的辅助：`read_regular_file` 以只读方式打开普通文件并读入内存（上限由调用方给出，失败返回 `errno` 风格错误码），`copy_path_field`/`path_field_valid` 按 D02 的 1–260 字符路径约束复制与校验，`parse_u32_strict` 严格解析十进制无符号整数，`print_usage` 输出用法，`parse_cli` 解析本卡选项并把结果与显式标记写入 `CliArgs`；未知选项、缺值、空值、非法枚举或数值格式错误统一返回 `E_ARG`（退出 1）。

```c
// MachO内存加载器.c 第 7/13 段：文件读取、路径校验与命令行解析
// read_regular_file：只读打开普通文件并读入内存（末尾额外补 1 字节 NUL 便于文本检查）；
// 输入 path 与 max_bytes，成功时 *out 为 malloc 缓冲、*out_len 为文件字节数并返回 0；
// 失败返回 errno 风格正整数：ENOENT/EACCES/EINVAL（非普通文件）/EFBIG（超上限）/EIO/ENOMEM。
static int read_regular_file(const char *path, size_t max_bytes,
                             unsigned char **out, size_t *out_len) {
    // O_CLOEXEC 避免文件描述符泄漏给后续子进程；本程序不 exec 子进程，仍保留该习惯
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return errno != 0 ? errno : EIO;
    struct stat st;
    if (fstat(fd, &st) != 0) {
        int e = errno;
        close(fd);
        return e != 0 ? e : EIO;
    }
    // 只接受普通文件，目录/FIFO/设备等路径按 EINVAL 返回由调用方归类参数错误
    if (!S_ISREG(st.st_mode)) {
        close(fd);
        return EINVAL;
    }
    // 文件大小必须在 [0, max_bytes]；超过上限返回 EFBIG，避免无界分配
    if (st.st_size < 0 || (uint64_t)st.st_size > (uint64_t)max_bytes) {
        close(fd);
        return EFBIG;
    }
    size_t n = (size_t)st.st_size;
    unsigned char *buf = (unsigned char *)malloc(n + 1);
    if (buf == NULL) {
        close(fd);
        return ENOMEM;
    }
    // 循环读取直到读满预期长度；EINTR 重试，提前 EOF 视为文件变化（EIO）
    size_t off = 0;
    while (off < n) {
        ssize_t r = read(fd, buf + off, n - off);
        if (r < 0) {
            if (errno == EINTR) continue;
            int e = errno;
            free(buf);
            close(fd);
            return e != 0 ? e : EIO;
        }
        if (r == 0) break;
        off += (size_t)r;
    }
    close(fd);
    if (off != n) {
        free(buf);
        return EIO;
    }
    // 补 NUL 使文本配置与 entitlements plist 可直接按 C 字符串扫描；二进制载荷不依赖该字节
    buf[n] = '\0';
    *out = buf;
    *out_len = n;
    return 0;
}

// copy_path_field：把路径值复制到固定缓冲；要求长度 1..CSKF_MAX_PATH_CHARS 且不超过目标容量，
// 成功返回 0，失败返回 -1（调用方按 E_ARG 退出 1）。
static int copy_path_field(char *dst, size_t cap, const char *src) {
    size_t n = strlen(src);
    if (n == 0 || n > CSKF_MAX_PATH_CHARS || n + 1 > cap) return -1;
    memcpy(dst, src, n + 1);
    return 0;
}

// path_field_valid：校验合并后的路径字段非空、≤260 字符且不含控制字符/回车换行；
// 返回 1 有效、0 无效；不检查文件是否存在，存在性由各读取函数报告。
static int path_field_valid(const char *p) {
    size_t n = strlen(p);
    if (n == 0 || n > CSKF_MAX_PATH_CHARS) return 0;
    for (size_t i = 0; i < n; i++) {
        unsigned char c = (unsigned char)p[i];
        if (c < 0x20 || c == 0x7f) return 0;
    }
    return 1;
}

// parse_u32_strict：严格解析十进制无符号 32 位整数（只接受 0-9，拒绝符号/空白/小数）；
// 成功返回 1 并写入 out，失败返回 0；用于命令行与环境变量数值层。
static int parse_u32_strict(const char *s, uint32_t *out) {
    if (s == NULL || *s == '\0') return 0;
    uint64_t v = 0;
    for (const char *p = s; *p != '\0'; p++) {
        if (*p < '0' || *p > '9') return 0;
        v = v * 10u + (uint64_t)(*p - '0');
        if (v > 0xFFFFFFFFull) return 0;
    }
    *out = (uint32_t)v;
    return 1;
}

// print_usage：向 fp 输出本卡选项与边界说明；--help 时写 stdout 并返回 0，不读取配置。
static void print_usage(FILE *fp) {
    fprintf(fp,
            "Usage: macho_loader [options]\n"
            "  --config <file>          JSON config (default ./cskf.json; env CSKF_CONFIG)\n"
            "  --log-level <level>      DEBUG|INFO|WARN|ERROR (default INFO)\n"
            "  --payload-bin <file>     raw position-independent test payload (default ./payload/payload.bin)\n"
            "  --payload-size <bytes>   expected payload bytes; 0 = use file size (default 0)\n"
            "  --iterations <n>         executions, 1..1000 (default 3)\n"
            "  --entitlements <file>    signing entitlements plist checked in preflight\n"
            "  --mode <direct|thread>   execute via direct call or pthread_create/join (default direct)\n"
            "  --selftest               read-only checks; no mmap/mprotect/pthread_create\n"
            "  --help                   this message\n"
            "Boundary: in-process only; self-owned test payload in an isolated macOS VM.\n");
}

// parse_cli：解析 argv 到 CliArgs；无返回值，成功返回 0，出错通过 set_error 返回 1（E_ARG）。
// 支持 --help/-h、--selftest 与七个带值选项；未知选项、位置参数、缺值与空值均拒绝。
static int parse_cli(int argc, char **argv, CliArgs *cli) {
    memset(cli, 0, sizeof *cli);
    for (int i = 1; i < argc; i++) {
        const char *a = argv[i];
        // 无值开关：帮助与只读自检
        if (strcmp(a, "--help") == 0 || strcmp(a, "-h") == 0) { cli->help = 1; continue; }
        if (strcmp(a, "--selftest") == 0) { cli->selftest = 1; continue; }
        // 判断是否为带值选项；否则按未知选项或位置参数拒绝
        int needs_value = strcmp(a, "--config") == 0 || strcmp(a, "--log-level") == 0 ||
                          strcmp(a, "--payload-bin") == 0 || strcmp(a, "--payload-size") == 0 ||
                          strcmp(a, "--iterations") == 0 || strcmp(a, "--entitlements") == 0 ||
                          strcmp(a, "--mode") == 0;
        if (!needs_value) {
            if (a[0] == '-') return set_error(1, "E_ARG", "unknown option: %s", a);
            return set_error(1, "E_ARG", "unexpected positional argument");
        }
        if (i + 1 >= argc) return set_error(1, "E_ARG", "option %s requires a value", a);
        const char *v = argv[++i];
        if (v[0] == '\0') return set_error(1, "E_ARG", "option %s requires a non-empty value", a);
        // 按选项名分派：路径做长度检查，数值用严格十进制解析，模式只接受 direct/thread
        if (strcmp(a, "--config") == 0) {
            if (copy_path_field(cli->config_path, sizeof cli->config_path, v) != 0)
                return set_error(1, "E_ARG", "--config path length must be 1..260");
            cli->has_config = 1;
        } else if (strcmp(a, "--log-level") == 0) {
            if (strlen(v) >= sizeof cli->log_level)
                return set_error(1, "E_ARG", "--log-level value too long");
            snprintf(cli->log_level, sizeof cli->log_level, "%s", v);
            cli->has_log_level = 1;
        } else if (strcmp(a, "--payload-bin") == 0) {
            if (copy_path_field(cli->payload_bin, sizeof cli->payload_bin, v) != 0)
                return set_error(1, "E_ARG", "--payload-bin path length must be 1..260");
            cli->has_payload_bin = 1;
        } else if (strcmp(a, "--payload-size") == 0) {
            if (!parse_u32_strict(v, &cli->payload_size))
                return set_error(1, "E_ARG", "--payload-size must be a uint32 decimal");
            cli->has_payload_size = 1;
        } else if (strcmp(a, "--iterations") == 0) {
            if (!parse_u32_strict(v, &cli->iterations))
                return set_error(1, "E_ARG", "--iterations must be a uint32 decimal");
            cli->has_iterations = 1;
        } else if (strcmp(a, "--entitlements") == 0) {
            if (copy_path_field(cli->entitlements_plist, sizeof cli->entitlements_plist, v) != 0)
                return set_error(1, "E_ARG", "--entitlements path length must be 1..260");
            cli->has_entitlements = 1;
        } else if (strcmp(a, "--mode") == 0) {
            if (strcmp(v, "direct") == 0) cli->mode_thread = 0;
            else if (strcmp(v, "thread") == 0) cli->mode_thread = 1;
            else return set_error(1, "E_ARG", "--mode must be direct or thread");
            cli->has_mode = 1;
        }
    }
    return 0;
}
```

条件：见卡头前提；`--help` 在读取配置前返回；路径字段按 1–260 字符校验；`parse_cli` 只解析命令行，不检查文件是否存在。
检测/噪声：无独立行为，随主流程（配置与载荷准备）触发；参数解析阶段只读 `argv`，不打开载荷、不创建映射；`--help` 只向 `stdout` 打印用法。

### 8. 配置文件读取、JSON 层校验与字段应用

本段实现 `apply_json_fields` 与 `load_config_file`：按调用方给出的配置路径只读打开文件，处理默认缺失（记 WARN 后跳过）、显式缺失（`E_ARG`）、权限被拒（`E_PERM`）、超 1 MiB、空文件、BOM、非 UTF-8 与 JSON 解析错误；解析成功后把出现过的字段覆盖进 `Options`，未知字段只记一次 WARN 计数，不打印字段名与值。

```c
// MachO内存加载器.c 第 8/13 段：配置文件读取、JSON 层校验与字段应用
// apply_json_fields：把 JSON 层出现过的字段写入 Options；只覆盖 has_* 为 1 的字段，
// 目标数组容量与来源数组一致，比较后直接复制，log_level 截断风险由解析阶段字段上限排除。
static void apply_json_fields(Options *o, const JsonFields *jf) {
    // 逐字段判断是否在 JSON 中出现；只覆盖出现过的字段，未出现字段保留默认或更高层值
    if (jf->has_log_level)
        snprintf(o->log_level, sizeof o->log_level, "%s", jf->log_level);
    if (jf->has_payload_bin)
        memcpy(o->payload_bin, jf->payload_bin, sizeof o->payload_bin);
    // 数值字段与路径字段分别按原类型写入，字符串已完成 NUL 结尾与容量检查
    if (jf->has_payload_size)
        o->payload_size = jf->payload_size;
    if (jf->has_iterations)
        o->iterations = jf->iterations;
    if (jf->has_entitlements)
        memcpy(o->entitlements_plist, jf->entitlements_plist, sizeof o->entitlements_plist);
}

// load_config_file：读取并解析配置 JSON 层，成功后覆盖 Options；返回 0 或 D02 退出码 1/2/3/4。
// 失败归类：默认文件缺失跳过并 WARN；显式缺失 E_ARG(1)；读取被拒 E_PERM(4)；
// 超 1 MiB/空文件/BOM/非 UTF-8/JSON 语法错误 E_JSON(3)；字段类型 E_VERIFY(3)；数值/路径过长 E_ARG(1)。
static int load_config_file(const char *path, int explicit_config, Options *o) {
    unsigned char *buf = NULL;
    size_t len = 0;
    int rr = read_regular_file(path, CSKF_MAX_CONFIG_BYTES, &buf, &len);
    if (rr != 0) {
        // 默认路径不存在时只跳过文件层，继续环境变量/命令行/默认值合并
        if (rr == ENOENT) {
            if (explicit_config)
                return set_error(1, "E_ARG", "explicit config file not found");
            emit_log(LOG_WARN, "config.load", 0,
                     "default config missing; file layer skipped", NULL, -1, -1);
            return 0;
        }
        // 权限被拒与目录等非普通文件分别归类
        if (rr == EACCES || rr == EPERM)
            return set_error(4, "E_PERM", "config read denied (errno=%d)", rr);
        if (rr == EINVAL)
            return set_error(1, "E_ARG", "config path is not a regular file");
        if (rr == EFBIG)
            return set_error(3, "E_JSON", "config exceeds 1 MiB");
        return set_error(2, "E_INTERNAL", "config read failed (errno=%d)", rr);
    }
    // 空文件与 BOM 在 UTF-8 校验前拒绝；D02 将空配置、BOM 与非法 UTF-8 归 E_JSON
    if (len == 0) {
        free(buf);
        return set_error(3, "E_JSON", "config file is empty");
    }
    if (len >= 3 && buf[0] == 0xEF && buf[1] == 0xBB && buf[2] == 0xBF) {
        free(buf);
        return set_error(3, "E_JSON", "config file has UTF-8 BOM");
    }
    if (!valid_utf8(buf, len)) {
        free(buf);
        return set_error(3, "E_JSON", "config file is not valid UTF-8");
    }
    // 进入严格 JSON 解析；解析器返回错误类别与短原因，按 D02 映射退出码与短码
    JsonFields jf;
    char detail[128];
    detail[0] = '\0';
    int kind = parse_config_json((const char *)buf, len, &jf, detail, sizeof detail);
    free(buf);
    if (kind != 0) {
        if (kind == 1)
            return set_error(3, "E_JSON", "config JSON invalid: %s", detail);
        if (kind == 2)
            return set_error(1, "E_ARG", "config JSON: %s", detail);
        if (kind == 3)
            return set_error(3, "E_VERIFY", "config JSON: %s", detail);
        if (kind == 4)
            return set_error(1, "E_ARG", "config JSON: %s", detail);
        return set_error(3, "E_JSON", "config JSON invalid");
    }
    // JSON 层覆盖默认值，但优先级低于后续环境变量与命令行层
    apply_json_fields(o, &jf);
    // 未知字段只记数量，不打印键名与值（D02 3.1 与 4.3 脱敏要求）
    if (jf.unknown_count > 0) {
        char msg[128];
        snprintf(msg, sizeof msg, "unknown JSON fields ignored: count=%d", jf.unknown_count);
        emit_log(LOG_WARN, "config.unknown", 0, msg, NULL, (long long)jf.unknown_count, -1);
    }
    return 0;
}
```

条件：见卡头前提；配置路径由 `load_config` 按 `--config > CSKF_CONFIG > ./cskf.json` 决定并传入；JSON 文本在解析前完成空文件、BOM 与 UTF-8 检查；配置只读一次，不写回磁盘。
检测/噪声：读取配置会产生一次对配置路径的只读打开（`open`/`read`），默认路径缺失时无文件读取；`config.load`/`config.unknown` 只记状态与未知字段数量，不打印配置原文、路径与键名。

### 9. 四层配置合并、最终校验与配置日志

本段实现 `load_config`：先以编译期默认宏初始化 `Options`，按 `--config > CSKF_CONFIG > ./cskf.json` 确定配置文件并加载 JSON 层，再依次叠加非空 `CSKF_*` 环境变量与命令行显式值，最后校验日志级别枚举、路径长度、`iterations` 范围与 `payload_size` 范围并设置 `g_log_level`。合并完成后记一条 `config.loaded`，其中只含日志级别、执行模式、迭代次数、配置的 `payload_size`、JIT 支持标志与 selftest 标志。

```c
// MachO内存加载器.c 第 9/13 段：四层配置合并、最终校验与配置日志
// load_config：按 命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏 合并配置；
// 输入 cli（命令行解析结果），输出 o（运行期配置）并设置 g_log_level；
// 返回 0 成功，失败返回 D02 退出码 1/2/3/4（配置 JSON 错误由 load_config_file 给出）。
static int load_config(const CliArgs *cli, Options *o) {
    // 先装载编译期默认值，只含隔离靶场默认路径与数值
    memset(o, 0, sizeof *o);
    snprintf(o->log_level, sizeof o->log_level, "%s", CSKF_LOG_LEVEL_DEFAULT);
    snprintf(o->payload_bin, sizeof o->payload_bin, "%s", CSKF_PAYLOAD_BIN_DEFAULT);
    o->payload_size = CSKF_PAYLOAD_SIZE_DEFAULT;
    o->iterations = CSKF_ITERATIONS_DEFAULT;
    snprintf(o->entitlements_plist, sizeof o->entitlements_plist, "%s",
             CSKF_ENTITLEMENTS_PLIST_DEFAULT);
    o->mode_thread = 0;
    o->selftest = cli->selftest;
    o->help = cli->help;
    // 配置入口优先级：--config > 非空 CSKF_CONFIG > 编译期默认
    int explicit_cfg = 0;
    const char *env_cfg = getenv("CSKF_CONFIG");
    if (cli->has_config) {
        memcpy(o->config_path, cli->config_path, sizeof o->config_path);
        explicit_cfg = 1;
    } else if (env_cfg != NULL && *env_cfg != '\0') {
        if (copy_path_field(o->config_path, sizeof o->config_path, env_cfg) != 0)
            return set_error(1, "E_ARG", "CSKF_CONFIG path length must be 1..260");
        explicit_cfg = 1;
    } else {
        if (copy_path_field(o->config_path, sizeof o->config_path, CSKF_CONFIG_DEFAULT) != 0)
            return set_error(1, "E_ARG", "default config path invalid");
    }
    int rc = load_config_file(o->config_path, explicit_cfg, o);
    if (rc != 0) return rc;
    // 环境变量层：空串按未设置处理；数值解析失败按 D02 归 E_VERIFY（退出 3）
    const char *v;
    if ((v = getenv("CSKF_LOG_LEVEL")) != NULL && *v != '\0') {
        if (strlen(v) >= sizeof o->log_level)
            return set_error(1, "E_ARG", "CSKF_LOG_LEVEL value too long");
        snprintf(o->log_level, sizeof o->log_level, "%s", v);
    }
    if ((v = getenv("CSKF_PAYLOAD_BIN")) != NULL && *v != '\0') {
        if (copy_path_field(o->payload_bin, sizeof o->payload_bin, v) != 0)
            return set_error(1, "E_ARG", "CSKF_PAYLOAD_BIN path length must be 1..260");
    }
    if ((v = getenv("CSKF_PAYLOAD_SIZE")) != NULL && *v != '\0') {
        if (!parse_u32_strict(v, &o->payload_size))
            return set_error(3, "E_VERIFY",
                             "environment variable CSKF_PAYLOAD_SIZE is not a uint32");
    }
    if ((v = getenv("CSKF_ITERATIONS")) != NULL && *v != '\0') {
        if (!parse_u32_strict(v, &o->iterations))
            return set_error(3, "E_VERIFY",
                             "environment variable CSKF_ITERATIONS is not a uint32");
    }
    if ((v = getenv("CSKF_ENTITLEMENTS_PLIST")) != NULL && *v != '\0') {
        if (copy_path_field(o->entitlements_plist, sizeof o->entitlements_plist, v) != 0)
            return set_error(1, "E_ARG", "CSKF_ENTITLEMENTS_PLIST path length must be 1..260");
    }
    // 命令行层：仅在显式给出时覆盖环境变量与 JSON 层
    if (cli->has_log_level)
        snprintf(o->log_level, sizeof o->log_level, "%s", cli->log_level);
    if (cli->has_payload_bin)
        memcpy(o->payload_bin, cli->payload_bin, sizeof o->payload_bin);
    if (cli->has_payload_size)
        o->payload_size = cli->payload_size;
    if (cli->has_iterations)
        o->iterations = cli->iterations;
    if (cli->has_entitlements)
        memcpy(o->entitlements_plist, cli->entitlements_plist, sizeof o->entitlements_plist);
    if (cli->has_mode)
        o->mode_thread = cli->mode_thread;
    // 最终校验：枚举、路径与控制字符、迭代次数、载荷大小范围均按 D02 归 E_ARG（退出 1）
    int lvl = level_of(o->log_level);
    if (lvl < 0)
        return set_error(1, "E_ARG", "log_level must be DEBUG, INFO, WARN or ERROR");
    if (!path_field_valid(o->payload_bin))
        return set_error(1, "E_ARG", "payload_bin path length must be 1..260");
    if (!path_field_valid(o->entitlements_plist))
        return set_error(1, "E_ARG", "entitlements_plist path length must be 1..260");
    if (o->iterations < 1u || o->iterations > CSKF_MAX_ITERATIONS)
        return set_error(1, "E_ARG", "iterations must be in 1..%u", CSKF_MAX_ITERATIONS);
    if (o->payload_size != 0 && o->payload_size > CSKF_MAX_PAYLOAD)
        return set_error(1, "E_ARG", "payload_size must be 0 or in 1..%u", CSKF_MAX_PAYLOAD);
    // 校验通过后才应用日志级别，后续日志受该阈值过滤
    g_log_level = lvl;
    int jit = jit_write_protect_supported();
    // 配置日志只记合并结果摘要，不打印路径、载荷内容与外部地址
    char msg[200];
    snprintf(msg, sizeof msg,
             "config loaded: log_level=%s mode=%s iterations=%u payload_size=%u jit_supported=%d selftest=%d",
             o->log_level, o->mode_thread ? "thread" : "direct", o->iterations,
             o->payload_size, jit, o->selftest);
    emit_log(LOG_INFO, "config.loaded", 0, msg, NULL, -1, -1);
    return 0;
}
```

条件：见卡头前提；环境变量只在当前测试 shell 会话临时设置，不写入用户级配置；`log_level` 校验通过后才更新 `g_log_level`；路径长度按 1–260 字符、`iterations` 按 1–1000、`payload_size` 按 0 或 1–16777216 校验。
检测/噪声：本段不产生文件或系统事件；`config.loaded` 只含日志级别、模式、次数与大小数值；环境变量读取失败时 `g_log_level` 仍为默认 `INFO`，`fatal` 日志可见。

### 10. 载荷读取、SHA-256 前缀与 entitlements 预检

本段实现 `sha256_prefix8`、`load_payload` 与 `check_entitlements`：只读读取 `<PAYLOAD_BIN>`（1 字节–16 MiB），按 `errno` 把缺失、权限、非普通文件、超限与内部 I/O 错误分别归类，校验非零 `<PAYLOAD_SIZE>` 与文件大小一致，并计算 SHA-256 前 4 字节（8 个十六进制字符）写入 `payload.verified`；`check_entitlements` 只读扫描 `<ENTITLEMENTS_PLIST>` 是否包含两个签名授权键，文件缺失或不可读只记 WARN，不阻止运行，缺失对应平台的推荐键时记一条 `entitlement.recommend` WARN。

```c
// MachO内存加载器.c 第 10/13 段：载荷读取、SHA-256 前缀与 entitlements 预检
// sha256_prefix8：用 CommonCrypto 计算载荷 SHA-256，取前 4 字节格式化为 8 位小写十六进制；
// 输入 data/len，输出 out[9]；算法失败时写入 "00000000"（不改变流程，仅作日志摘要）。
static void sha256_prefix8(const unsigned char *data, size_t len, char out[9]) {
    unsigned char digest[CC_SHA256_DIGEST_LENGTH];
    if (CC_SHA256(data, (CC_LONG)len, digest) == NULL) {
        snprintf(out, 9, "00000000");
        return;
    }
    snprintf(out, 9, "%02x%02x%02x%02x", digest[0], digest[1], digest[2], digest[3]);
}

// load_payload：只读读取载荷文件并校验大小；成功返回 0 并输出 malloc 缓冲与字节数。
// 失败：缺失 E_NOT_FOUND(1)、权限 E_PERM(4)、非普通文件/空文件/超 16 MiB E_ARG(1)、
// 非零 payload_size 与文件不符 E_VERIFY(3)、其他 I/O 或分配失败 E_INTERNAL(2)。
static int load_payload(const Options *o, unsigned char **out, size_t *out_size) {
    unsigned char *buf = NULL;
    size_t n = 0;
    int rr = read_regular_file(o->payload_bin, CSKF_MAX_PAYLOAD, &buf, &n);
    if (rr != 0) {
        if (rr == ENOENT)
            return set_error(1, "E_NOT_FOUND", "payload file not found");
        if (rr == EACCES || rr == EPERM)
            return set_error(4, "E_PERM", "payload file read denied (errno=%d)", rr);
        if (rr == EINVAL)
            return set_error(1, "E_ARG", "payload path is not a regular file");
        if (rr == EFBIG)
            return set_error(1, "E_ARG", "payload file exceeds 16 MiB");
        return set_error(2, "E_INTERNAL", "payload read failed (errno=%d)", rr);
    }
    // 空载荷无法形成可执行函数，按参数范围拒绝
    if (n == 0) {
        free(buf);
        return set_error(1, "E_ARG", "payload file is empty");
    }
    // 配置了非零 payload_size 时必须与文件大小一致，否则按校验失败拒绝
    if (o->payload_size != 0 && (size_t)o->payload_size != n) {
        size_t configured = (size_t)o->payload_size;
        free(buf);
        return set_error(3, "E_VERIFY",
                         "configured payload_size %zu != file size %zu", configured, n);
    }
    char hex[9];
    sha256_prefix8(buf, n, hex);
    // 日志只记长度与摘要前缀，不打印载荷字节；D02 4.3 要求
    char msg[160];
    snprintf(msg, sizeof msg, "payload file verified: bytes=%zu sha256_8=%s", n, hex);
    emit_log(LOG_INFO, "payload.verified", 0, msg, NULL, (long long)n, -1);
    *out = buf;
    *out_size = n;
    return 0;
}

// check_entitlements：只读扫描 entitlements plist 是否包含两个授权键，结果写日志；
// 文件缺失/不可读仅 WARN；不解析 XML 结构、不输出 plist 正文；无返回值，不影响退出码。
static void check_entitlements(const Options *o, int use_jit) {
    unsigned char *buf = NULL;
    size_t n = 0;
    int rr = read_regular_file(o->entitlements_plist, CSKF_MAX_ENTITLEMENTS_BYTES, &buf, &n);
    if (rr != 0) {
        // 预检文件属于构建期签名产物，缺失不阻止运行，实际授权以签名与内核判定为准
        emit_log(LOG_WARN, "entitlement.checked", 0,
                 "entitlements plist not readable; preflight skipped", NULL, -1, -1);
        return;
    }
    // 以子串扫描授权键名；plist 文本已补 NUL，可直接使用 strstr
    int has_jit = strstr((const char *)buf, "com.apple.security.cs.allow-jit") != NULL;
    int has_unsigned = strstr((const char *)buf,
                              "com.apple.security.cs.allow-unsigned-executable-memory") != NULL;
    free(buf);
    char msg[200];
    snprintf(msg, sizeof msg,
             "entitlements plist checked: allow_jit=%d allow_unsigned_executable_memory=%d",
             has_jit, has_unsigned);
    emit_log(LOG_INFO, "entitlement.checked", 0, msg, NULL, -1, -1);
    // 仅对当前平台路径给出推荐键缺失提示；缺失不直接失败，留给 mmap/mprotect 实测报错
    if (use_jit && !has_jit) {
        emit_log(LOG_WARN, "entitlement.recommend", 0,
                 "arm64 MAP_JIT path expects com.apple.security.cs.allow-jit in signing plist",
                 NULL, -1, -1);
    }
    if (!use_jit && !has_unsigned) {
        emit_log(LOG_WARN, "entitlement.recommend", 0,
                 "unsigned executable memory path expects com.apple.security.cs.allow-unsigned-executable-memory in signing plist",
                 NULL, -1, -1);
    }
}
```

条件：见卡头前提；载荷文件按普通文件读取，大小 1 字节–16 MiB；entitlements plist 可不存在（只记 WARN）；`--selftest` 也会读取这两类文件并记录 `payload.verified` 与 `entitlement.*`，但不创建映射。
检测/噪声：对载荷文件与 plist 各产生一次只读打开（`open`/`read`），可在文件事件/`fs_usage` 中看到；日志只记长度、SHA-256 前 8 位与布尔结果，不打印文件内容与路径。

### 11. 匿名映射与写入（arm64 MAP_JIT / x86_64 RW→RX）

本段实现映射与保护切换：`jit_write_protect_supported` 判断当前平台是否支持线程级 JIT 写保护（arm64 macOS 13/14 返回 1，x86_64 返回 0）；`compute_map_len` 取系统页大小并把载荷长度向上取整；`map_payload_jit` 在 arm64 以 `MAP_JIT` 申请 RWX 匿名页，按 `pthread_jit_write_protect_np(0)` 写入、`sys_icache_invalidate` 刷新、`pthread_jit_write_protect_np(1)` 恢复可执行状态；`map_payload_plain` 在 x86_64 先申请 RW 页、复制后 `mprotect(RX)`，失败时先 `munmap` 再返回错误。`mmap` 的 `EPERM`/`EACCES` 归 `E_PERM`（退出 4），`ENOMEM` 与其他错误归 `E_INTERNAL`（退出 2），`mprotect` 返回 `EACCES` 按 W^X 或 Hardened Runtime 限制归 `E_PERM`（退出 4）。

```c
// MachO内存加载器.c 第 11/13 段：匿名映射与写入（arm64 MAP_JIT / x86_64 RW→RX）
// jit_write_protect_supported：探测当前平台是否支持 pthread JIT 写保护；
// arm64 目标调用 pthread_jit_write_protect_supported_np()，x86_64 返回 0 走 RW→RX 路径。
static int jit_write_protect_supported(void) {
#if defined(__arm64__)
    return pthread_jit_write_protect_supported_np() != 0;
#else
    return 0;
#endif
}

// compute_map_len：取系统页大小并把载荷长度向上取整到页边界；输入 payload_size（1..16 MiB），
// 输出 map_len 与 page；失败返回 D02 退出码（页大小异常 E_VERIFY(3)，大小越界 E_ARG(1)，溢出 E_INTERNAL(2)）。
static int compute_map_len(size_t payload_size, size_t *out_len, size_t *out_page) {
    long ps = sysconf(_SC_PAGESIZE);
    // 页大小必须为正的 2 的幂；arm64 常为 16 KiB，x86_64 常为 4 KiB
    if (ps <= 0 || (((size_t)ps & ((size_t)ps - 1)) != 0))
        return set_error(3, "E_VERIFY", "invalid system page size");
    size_t page = (size_t)ps;
    if (payload_size == 0 || payload_size > CSKF_MAX_PAYLOAD)
        return set_error(1, "E_ARG", "payload size out of range");
    // 防止向上取整时 size_t 溢出
    if (payload_size > SIZE_MAX - (page - 1))
        return set_error(2, "E_INTERNAL", "mapping size overflow");
    size_t len = (payload_size + page - 1) / page * page;
    *out_len = len;
    *out_page = page;
    return 0;
}

#if defined(__arm64__)
// map_payload_jit：arm64 路径；以 MAP_JIT 申请 RWX 匿名页，按线程写保护切换写入与执行。
// 输入 payload/payload_size/map_len（已页对齐），输出映射地址与长度；失败返回退出码并记 set_error。
static int map_payload_jit(const unsigned char *payload, size_t payload_size, size_t map_len,
                           void **out_addr, size_t *out_map_len) {
    // MAP_JIT 与 RWX 组合是 Apple Silicon 上可写可执行匿名页的约定入口；缺失时无法合法 JIT
    void *addr = mmap(NULL, map_len, PROT_READ | PROT_WRITE | PROT_EXEC,
                      MAP_PRIVATE | MAP_ANONYMOUS | MAP_JIT, -1, 0);
    if (addr == MAP_FAILED) {
        int e = errno;
        // 授权缺失/硬签名限制通常表现为 EPERM 或 EACCES；内存不足为 ENOMEM
        if (e == EPERM || e == EACCES)
            return set_error(4, "E_PERM",
                             "mmap(MAP_JIT) denied (errno=%d): check allow-jit entitlement and hardened runtime",
                             e);
        if (e == ENOMEM)
            return set_error(2, "E_INTERNAL", "mmap(MAP_JIT) failed: out of memory (errno=%d)", e);
        return set_error(2, "E_INTERNAL", "mmap(MAP_JIT) failed (errno=%d)", e);
    }
    // 0 关闭当前线程的 JIT 写保护（允许写入），复制载荷后刷新指令缓存，再以 1 恢复可执行状态。
    // 写保护按线程生效：直接调用模式本线程已处于可执行状态；线程模式在 worker 内再设一次。
    pthread_jit_write_protect_np(0);
    memcpy(addr, payload, payload_size);
    sys_icache_invalidate(addr, map_len);
    pthread_jit_write_protect_np(1);
    emit_log(LOG_INFO, "mmap.ok", 0, "anonymous MAP_JIT RWX mapping created",
             NULL, (long long)map_len, -1);
    emit_log(LOG_INFO, "payload.copied", 0, "payload copied into MAP_JIT region",
             NULL, (long long)payload_size, -1);
    emit_log(LOG_INFO, "icache.invalidated", 0,
             "instruction cache invalidated via sys_icache_invalidate",
             NULL, (long long)map_len, -1);
    *out_addr = addr;
    *out_map_len = map_len;
    return 0;
}
#endif

// map_payload_plain：x86_64 路径（也可用于支持 RW→RX 的环境）；先申请 RW 页写入，
// 再 mprotect 为 RX。注意：在 arm64 上绕过 MAP_JIT 走本路径可能执行期触发
// KERN_PROTECTION_FAILURE（信号级终止，详见收尾「预期行为与失败分支」），本卡默认不触发。
// 失败返回退出码：mmap 权限/内存错误、mprotect EACCES 等；mprotect 失败前先 munmap 当前映射。
static int map_payload_plain(const unsigned char *payload, size_t payload_size, size_t map_len,
                             void **out_addr, size_t *out_map_len) {
    // 先以 PROT_READ|PROT_WRITE 申请匿名私有页，写入窗口不可执行
    void *addr = mmap(NULL, map_len, PROT_READ | PROT_WRITE,
                      MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (addr == MAP_FAILED) {
        int e = errno;
        if (e == EPERM || e == EACCES)
            return set_error(4, "E_PERM", "mmap(RW) denied (errno=%d)", e);
        if (e == ENOMEM)
            return set_error(2, "E_INTERNAL", "mmap(RW) failed: out of memory (errno=%d)", e);
        return set_error(2, "E_INTERNAL", "mmap(RW) failed (errno=%d)", e);
    }
    emit_log(LOG_INFO, "mmap.ok", 0, "anonymous RW mapping created",
             NULL, (long long)map_len, -1);
    memcpy(addr, payload, payload_size);
    emit_log(LOG_INFO, "payload.copied", 0, "payload copied into RW region",
             NULL, (long long)payload_size, -1);
    // 复制完成后翻为 RX：去掉写权限以符合 W^X；Hardened Runtime 缺授权时可能返回 EACCES
    if (mprotect(addr, map_len, PROT_READ | PROT_EXEC) != 0) {
        int e = errno;
        munmap(addr, map_len);
        if (e == EACCES || e == EPERM)
            return set_error(4, "E_PERM",
                             "mprotect(RX) denied (errno=%d): W^X or hardened runtime restriction", e);
        if (e == ENOMEM)
            return set_error(2, "E_INTERNAL", "mprotect(RX) failed: out of memory (errno=%d)", e);
        return set_error(2, "E_INTERNAL", "mprotect(RX) failed (errno=%d)", e);
    }
    emit_log(LOG_INFO, "protect.ok", 0, "mprotect RW->RX completed",
             NULL, (long long)map_len, -1);
    *out_addr = addr;
    *out_map_len = map_len;
    return 0;
}

// map_payload：按平台与 use_jit 分派映射路径；先计算页对齐长度，再进入对应实现。
// 输入与输出同各分支；成功返回 0 并输出映射地址与长度，失败返回 D02 退出码。
static int map_payload(const unsigned char *payload, size_t payload_size, int use_jit,
                       void **out_addr, size_t *out_map_len) {
    size_t map_len = 0;
    size_t page = 0;
    int rc = compute_map_len(payload_size, &map_len, &page);
    if (rc != 0) return rc;
    (void)page; // 页大小仅用于换算，后续日志只记录 map_len
#if defined(__arm64__)
    if (use_jit)
        return map_payload_jit(payload, payload_size, map_len, out_addr, out_map_len);
#else
    (void)use_jit; // x86_64 构建固定走 RW→RX，无 JIT 分支
#endif
    return map_payload_plain(payload, payload_size, map_len, out_addr, out_map_len);
}
```

条件：见卡头前提；`use_jit` 在 arm64 由 `pthread_jit_write_protect_supported_np()` 决定，x86_64 恒为 0；映射长度按系统页大小向上取整（arm64 常见 16 KiB）；仅映射本进程匿名内存，不传入任何 fd 或偏移，不写文件。
检测/噪声：产生一次匿名 `mmap`（x86_64 为 `rw-`，arm64 为 `rwx` 且带 `MAP_JIT` 标志）；x86_64 随后产生一次 `mprotect(RW→RX)`，arm64 产生线程级 JIT 写保护切换与 `sys_icache_invalidate` 调用；随后 `memcpy` 写入映射页。用户态日志记 `mmap.ok`/`payload.copied`/`protect.ok`（x86_64）或 `mmap.ok`/`payload.copied`/`icache.invalidated`（arm64）。

### 12. 载荷执行、解映清理与只读自检

本段实现执行与收尾：`payload_thread_entry` 是线程入口，在 arm64 上先调用 `pthread_jit_write_protect_np(1)` 再经函数指针调用映射地址；`execute_payload` 按 `<ITERATIONS>` 循环执行，直接模式调用 `((void (*)(void))addr)()`，线程模式 `pthread_create`→`pthread_join`，逐次以 DEBUG 记录 `exec.iteration` 耗时，结束后记 `exec.ok`；`cleanup_mapping` 先 `mprotect(PROT_READ)` 去掉执行权限（失败记 WARN 继续），再 `munmap`；`run_selftest` 只读换算页数并向 `stdout` 输出 `selftest ok`，不创建映射、不创建线程。

```c
// MachO内存加载器.c 第 12/13 段：载荷执行、解映清理与只读自检
// ExecTarget：线程模式下传给 worker 的参数，包含映射地址与是否启用 JIT 写保护切换。
typedef struct {
    void *addr;
    int use_jit;
} ExecTarget;

// payload_thread_entry：pthread 线程入口；输入为 ExecTarget*，输出为载荷返回值（void*）。
// 在调用载荷前于当前线程设置 JIT 可执行状态（pthread_jit_write_protect_np 按线程生效）；
// 载荷按 void *(*)(void *) ABI 被调用并传入 NULL，返回值原样透传给 pthread_join。
static void *payload_thread_entry(void *arg) {
    ExecTarget *t = (ExecTarget *)arg;
#if defined(__arm64__)
    if (t->use_jit) pthread_jit_write_protect_np(1);
#endif
    typedef void *(*payload_thread_fn_t)(void *);
    payload_thread_fn_t fn = (payload_thread_fn_t)t->addr;
    return fn(NULL);
}

// monotonic_ms：取单调时钟毫秒值用于逐次执行耗时统计；失败返回 0，不影响执行。
static long long monotonic_ms(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) return 0;
    return (long long)ts.tv_sec * 1000LL + (long long)(ts.tv_nsec / 1000000L);
}

// execute_payload：按 iterations 执行映射地址，mode_thread=0 直接函数指针调用，
// mode_thread=1 每次 pthread_create + pthread_join。返回 0 成功；线程创建/等待失败返回
// E_INTERNAL(2)（pthread_create 返回 EPERM 时返回 E_PERM(4)），具体原因写入 g_err。
static int execute_payload(void *addr, int use_jit, uint32_t iterations, int mode_thread) {
    char msg[CSKF_MSG_MAX];
    for (uint32_t i = 0; i < iterations; i++) {
        long long t0 = monotonic_ms();
        if (!mode_thread) {
            // 直接调用：按无参无返回函数指针调用，实际返回寄存器内容被忽略
            typedef void (*payload_direct_fn_t)(void);
            payload_direct_fn_t fn = (payload_direct_fn_t)addr;
            fn();
        } else {
            // 线程模式：worker 内设置 JIT 可执行状态后调用载荷，主线程 join 等待返回
            ExecTarget target;
            target.addr = addr;
            target.use_jit = use_jit;
            pthread_t th;
            int prc = pthread_create(&th, NULL, payload_thread_entry, &target);
            if (prc != 0) {
                int code = (prc == EPERM) ? 4 : 2;
                return set_error(code, code == 4 ? "E_PERM" : "E_INTERNAL",
                                 "pthread_create failed: %s (code=%d)", strerror(prc), prc);
            }
            void *ret = NULL;
            int jrc = pthread_join(th, &ret);
            if (jrc != 0)
                return set_error(2, "E_INTERNAL",
                                 "pthread_join failed: %s (code=%d)", strerror(jrc), jrc);
            (void)ret; // 载荷返回值仅由测试载荷自身语义决定，本卡只等待其正常返回
        }
        long long t1 = monotonic_ms();
        long long dt = (t1 >= t0) ? (t1 - t0) : 0;
        snprintf(msg, sizeof msg, "payload iteration %u/%u executed via %s",
                 i + 1, iterations, mode_thread ? "pthread" : "direct");
        emit_log(LOG_DEBUG, "exec.iteration", 0, msg, NULL, -1, dt);
    }
    snprintf(msg, sizeof msg, "payload executed: iterations=%u mode=%s",
             iterations, mode_thread ? "thread" : "direct");
    emit_log(LOG_INFO, "exec.ok", 0, msg, NULL, -1, -1);
    return 0;
}

// cleanup_mapping：先以 mprotect(PROT_READ) 去掉执行权限（失败记 WARN 并继续），
// 再 munmap 解除匿名映射；输入映射地址与长度，成功返回 0，munmap 失败返回
// E_INTERNAL(2) 并写入 g_err；不执行任何载荷字节。
static int cleanup_mapping(void *addr, size_t map_len) {
    if (addr == NULL || map_len == 0) return 0;
    if (mprotect(addr, map_len, PROT_READ) != 0) {
        int e = errno;
        char msg[CSKF_MSG_MAX];
        snprintf(msg, sizeof msg,
                 "mprotect(PROT_READ) drop-exec failed (errno=%d); relying on munmap", e);
        emit_log(LOG_WARN, "protect.drop", 0, msg, NULL, -1, -1);
    } else {
        emit_log(LOG_INFO, "protect.drop", 0,
                 "mprotect(PROT_READ) removed execute permission",
                 NULL, (long long)map_len, -1);
    }
    if (munmap(addr, map_len) != 0) {
        int e = errno;
        return set_error(2, "E_INTERNAL", "munmap failed (errno=%d)", e);
    }
    emit_log(LOG_INFO, "map.unmapped", 0, "anonymous mapping removed",
             NULL, (long long)map_len, -1);
    return 0;
}

// run_selftest：--selftest 的只读路径；换算页数并输出摘要，不调用 mmap/mprotect/pthread_create，
// 不写入或执行任何映射。输入 Options、载荷字节数与 JIT 支持标志，返回 0 或页数校验失败码。
static int run_selftest(const Options *o, size_t payload_size, int use_jit) {
    size_t map_len = 0;
    size_t page = 0;
    int rc = compute_map_len(payload_size, &map_len, &page);
    if (rc != 0) return rc;
    emit_log(LOG_INFO, "selftest.begin", 0,
             "selftest started: read-only checks, no mmap/mprotect/execute", NULL, -1, -1);
    // stdout 只输出可迁移判读摘要，不写路径、载荷内容与地址
    fprintf(stdout,
            "selftest ok: mode=selftest jit=%d page_size=%zu payload_bytes=%zu "
            "map_bytes=%zu iterations=%u exec_mode=%s no_memory_map=1\n",
            use_jit, page, payload_size, map_len, o->iterations,
            o->mode_thread ? "thread" : "direct");
    fflush(stdout);
    emit_log(LOG_INFO, "selftest.ok", 0,
             "selftest passed: config, payload size and entitlements checked", NULL, -1, -1);
    return 0;
}
```

条件：见卡头前提；线程模式每次迭代创建并 join 一个新线程，`pthread_jit_write_protect_np(1)` 在 worker 线程调用；直接模式依赖 `map_payload_jit` 已在主线程切换到可执行状态；载荷必须正常返回，若载荷崩溃则进程被信号终止、后续清理日志可能缺失。
检测/噪声：直接模式表现为同一线程从匿名可执行页取指；线程模式出现短生命周期 pthread 创建/退出；收尾出现 `mprotect(PROT_READ)`（去掉执行位）与 `munmap`；`--selftest` 不创建映射、不创建线程，只读文件并写日志。

### 13. 主流程编排与异常兜底

本段实现 `run` 与 `main`：`run` 依次解析命令行、处理 `--help`、合并配置、读取并校验载荷、预检 entitlements、按 `--selftest` 分支返回或进入映射/执行/清理流程；映射建立后立即释放堆上的载荷副本，执行失败与清理失败分别保留首个错误，清理无论执行是否成功都执行。`main` 调用 `run`，失败时用 `g_err` 拼出 `短码: 原因` 写一条 `fatal` 日志并返回对应退出码 0–4。

```c
// MachO内存加载器.c 第 13/13 段：主流程编排与异常兜底
// run：主流程编排；返回 0 成功或 D02 退出码 1–4，失败细节由全局 g_err 携带；
// 顺序：parse_cli → help → load_config → load_payload → check_entitlements →
//       selftest 分支 → map_payload → execute_payload → cleanup_mapping。
static int run(int argc, char **argv) {
    CliArgs cli;
    int rc = parse_cli(argc, argv, &cli);
    if (rc != 0) return rc;
    // --help 只打印用法，不读取配置、不访问载荷文件
    if (cli.help) {
        print_usage(stdout);
        return 0;
    }
    Options o;
    rc = load_config(&cli, &o);
    if (rc != 0) return rc;
    int use_jit = jit_write_protect_supported();
    // 读取载荷文件并从堆拷贝校验；此阶段尚未建立任何可执行映射
    unsigned char *payload = NULL;
    size_t payload_size = 0;
    rc = load_payload(&o, &payload, &payload_size);
    if (rc != 0) return rc;
    // 预检 entitlements plist 只记日志，不改变退出码；之后按 selftest 分支决定是否映射
    check_entitlements(&o, use_jit);
    if (o.selftest) {
        rc = run_selftest(&o, payload_size, use_jit);
        free(payload);
        return rc;
    }
    void *addr = NULL;
    size_t map_len = 0;
    rc = map_payload(payload, payload_size, use_jit, &addr, &map_len);
    // 映射成功后堆上副本不再需要；无论成败都释放，避免进程内保留第二份载荷
    free(payload);
    if (rc != 0) return rc;
    // 执行阶段失败仍进入清理，保证匿名映射被 unmap；清理失败不覆盖首个执行错误
    int exec_rc = execute_payload(addr, use_jit, o.iterations, o.mode_thread);
    int clean_rc = cleanup_mapping(addr, map_len);
    if (exec_rc != 0) return exec_rc;
    if (clean_rc != 0) return clean_rc;
    emit_log(LOG_INFO, "cleanup.ok", 0,
             "mapping unmapped and process exiting without mapped payload", NULL, -1, -1);
    return 0;
}

// main：程序入口；调用 run，非 0 返回时把全局 CardError 拼成 "短码: 原因" 写 fatal 日志，
// 退出码与 D02 第 5.1 节分类一致（0 成功、1 参数、2 内部、3 校验、4 权限）；异常不在 C 中抛出，
// 信号级崩溃（如载荷非法执行或 KERN_PROTECTION_FAILURE）由内核终止，不经过本函数。
int main(int argc, char **argv) {
    int rc = run(argc, argv);
    if (rc != 0) {
        char ebuf[360];
        snprintf(ebuf, sizeof ebuf, "%s: %s", g_err.short_code, g_err.detail);
        emit_log(LOG_ERROR, "fatal", rc, "aborted", ebuf, -1, -1);
        return rc;
    }
    return 0;
}
```

条件：见卡头前提；`--help` 与 `--selftest` 成功返回 0；正常路径必须完成执行与清理才返回 0；若载荷导致信号终止，`main` 不会写 `fatal`，需从崩溃报告与虚拟机日志判断；退出码 0–4 按 D02 第 5.1 节。
检测/噪声：正常成功路径依次输出 `config.loaded`、`payload.verified`、`entitlement.checked`、映射/执行/清理事件与 `cleanup.ok`；失败路径在最后写一条 `fatal`，`err` 含短码与原因，不含载荷内容、映射地址与配置路径；进程退出后匿名映射随地址空间销毁。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 向 `stdout` 打印用法，不读配置、不打开载荷 | 0 | `E_OK`（无日志） |
| `--selftest` | 合并校验配置、只读读取载荷并校验大小/摘要、预检 entitlements、换算页数；`stdout` 输出 `selftest ok: ... no_memory_map=1`；不调用 `mmap`/`mprotect`/`pthread_create` | 0 | `E_OK`（`config.loaded`/`payload.verified`/`entitlement.*`/`selftest.*`） |
| 正常 x86_64 直接/线程模式 | `mmap(RW)` → `memcpy` → `mprotect(RX)` → 执行 `<ITERATIONS>` 次 → `mprotect(PROT_READ)` → `munmap` | 0 | `E_OK`（`mmap.ok`/`payload.copied`/`protect.ok`/`exec.ok`/`protect.drop`/`map.unmapped`/`cleanup.ok`） |
| 正常 arm64 直接/线程模式 | `mmap(RWX, MAP_JIT)` → `pthread_jit_write_protect_np(0)` → `memcpy` → `sys_icache_invalidate` → `pthread_jit_write_protect_np(1)` → 执行 → `mprotect(PROT_READ)` → `munmap` | 0 | `E_OK`（`mmap.ok`/`payload.copied`/`icache.invalidated`/`exec.ok`/`protect.drop`/`map.unmapped`/`cleanup.ok`） |
| `mmap` 返回 `MAP_FAILED` 且 `errno=EPERM`/`EACCES` | 未建立映射；arm64 常见于缺 `allow-jit` 授权或 Hardened Runtime 限制，x86_64 见于沙箱/策略拒绝 | 4 | `E_PERM`（`fatal`） |
| `mmap` 返回 `MAP_FAILED` 且 `errno=ENOMEM` 或其他错误 | 未建立映射，进程退出 | 2 | `E_INTERNAL`（`fatal`） |
| x86_64 `mprotect(RX)` 返回 `EACCES` | W^X 或硬签名/Hardened Runtime 限制；先 `munmap` 已建映射再退出 | 4 | `E_PERM`（`fatal`） |
| arm64 未加 `MAP_JIT` 或执行非可执行页 | 属于绕过本卡默认路径的人工改码/环境差异：`mmap`/`mprotect` 可能放行，但取指时内核以 `KERN_PROTECTION_FAILURE` 终止进程；表现为 SIGSEGV/SIGBUS 类信号终止与崩溃报告，不经过 `fatal` 与清理逻辑 | 信号终止（无 D02 退出码） | 无 `fatal`；崩溃报告/统一日志按目标版本核对（写卡时核对） |
| `pthread_create` 失败 | `EAGAIN`/`ENOMEM` 归内部错误；`EPERM` 归权限不足；不执行该次载荷 | 2 或 4 | `E_INTERNAL` / `E_PERM`（`fatal`） |
| `pthread_join` 失败 | 线程可能已结束或状态异常，返回内部错误；随后仍执行 `cleanup_mapping` | 2 | `E_INTERNAL`（`fatal`） |
| 载荷执行非法指令/越界访问/调用 `exit` | 进程由信号终止或提前退出；`exec.ok`、`protect.drop`、`map.unmapped` 可能缺失；内核回收映射 | 信号终止或载荷退出码 | 无 `fatal`；需恢复虚拟机快照 |
| `<PAYLOAD_BIN>` 不存在 / 读取被拒 / 非普通文件 / 空 / 超 16 MiB | 在映射前拒绝，不创建映射 | 1 / 4 / 1 / 1 / 1 | `E_NOT_FOUND` / `E_PERM` / `E_ARG` |
| `<PAYLOAD_SIZE>` 非 0 且与文件大小不符 | 校验失败，不创建映射 | 3 | `E_VERIFY`（`fatal`） |
| 配置 JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB | 文件层拒绝 | 3 | `E_JSON`（`fatal`） |
| 配置字段类型不符 / 环境变量数值解析失败 | 合并前拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 未知参数、缺值、`--mode` 非法、路径超长、`log_level` 非枚举、`iterations`/`payload_size` 越界、显式配置不存在 | 参数校验失败 | 1 | `E_ARG`（`fatal`） |
| entitlements plist 缺失或不含推荐键 | 只记 `WARN`（`entitlement.checked`/`entitlement.recommend`），继续执行，由实际 `mmap`/`mprotect` 结果决定成败 | 不影响 | `E_OK` 流程或后续 `E_PERM` |

## 对应检测观测

本节按 macOS 13/14 的公开接口与库内资料整理观测方向；本卡为静态撰写，未在实机采集 EndpointSecurity/统一日志或运行 `vmmap`，事件可用性、字段名与规则阈值以目标 macOS SDK `<EndpointSecurity/EndpointSecurity.h>`、`man` 页与实机复测为准，规则名与阈值**写卡时回填**。

- **匿名可执行映射（`vmmap <PID>`）**：运行期间用 `vmmap <PID>`（或 `vmmap --wide <PID>`、`vmmap -summary <PID>`）查看地址空间，样本特征是**无文件路径背书的匿名区**带可执行权限：x86_64 在 `mprotect(RX)` 后为 `r-x`，arm64 的 `MAP_JIT` 区为 `rwx`；正常已签名可执行映像的代码页显示为 `__TEXT` 下的 r-x 映射并带可执行文件路径。对照 `HEAD` 等 JIT 进程的 `rwx` 区可排除语言运行时/浏览器 JIT 误报。进程生命周期短，轮询 `vmmap` 容易漏采；隔离靶场调试时可在 `lldb` 对 `mmap`/`mprotect` 下断点，或在 `--iterations` 较大时于执行阶段采集。`vmmap` 属点查快照，不能单凭一次快照判定。
- **`mmap` RW 转 `mprotect` RX 与映射参数**：x86_64 路径产生「匿名 `mmap(PROT_READ|PROT_WRITE, MAP_PRIVATE|MAP_ANONYMOUS)` → 写 → `mprotect(PROT_READ|PROT_EXEC)` → 执行 → `mprotect(PROT_READ)` → `munmap`」序列；arm64 路径产生「匿名 `mmap(PROT_READ|PROT_WRITE|PROT_EXEC, MAP_PRIVATE|MAP_ANONYMOUS|MAP_JIT)` → 写入 → 执行 → `mprotect(PROT_READ)` → `munmap`」，没有 RW→RX 的 `mprotect` 而是 `MAP_JIT` 映射与线程写保护切换。EndpointSecurity 客户端可订阅 `ES_EVENT_TYPE_NOTIFY_MMAP` 与 `ES_EVENT_TYPE_NOTIFY_MPROTECT`（需 root、ES 授权/允许列表；目标 macOS 13/14 的实际事件类型、参数结构与是否包含 `MAP_JIT` 标志位按 SDK 与实机核对，**写卡时核对**），结合进程 PID、`protection`、匿名映射标志与调用时间关联；`ES_EVENT_TYPE_NOTIFY_OPEN` 可关联载荷文件读取。DTrace/`dtruss` 受 SIP 限制，仅在隔离虚拟机关闭 SIP 或使用允许的调试配置时可用，不作为生产遥测前提。
- **`MAP_JIT` 区与 `pthread_jit_write_protect_np` 调用**：`MAP_JIT` 区在 `vmmap` 中呈匿名 `rwx`；`pthread_jit_write_protect_np` 是 libSystem 的用户态/线程级接口，不是独立 syscall，运行时调用面较窄，静态线索更稳定：`nm -u macho_loader`、`otool -L macho_loader`、`otool -Iv macho_loader` 会看到 `_pthread_jit_write_protect_np`、`_pthread_jit_write_protect_supported_np`、`_mmap`、`_mprotect`、`_sys_icache_invalidate`、`_pthread_create` 等符号；`codesign -d --entitlements :- macho_loader` 会显示 `com.apple.security.cs.allow-jit` 与 `com.apple.security.cs.allow-unsigned-executable-memory`。合法 JIT 引擎（JavaScriptCore/WebKit、浏览器、部分语言运行时与调试器）也会导入这些符号并持有 `allow-jit`，需要结合二进制来源、签名主体、载荷读取行为与映射区生命周期判断；规则名与阈值**写卡时回填**。
- **无文件背书的可执行内存与行为时序**：程序只读 `<PAYLOAD_BIN>` 一次后关闭文件（`read_regular_file` 在读完后立即 `close`），随后才出现匿名可执行映射；`lsof -p <PID>` 看不到已关闭的载荷文件描述符，`vmmap` 中该可执行区没有 vnode/路径。可观测链为「读取测试载荷文件 → 匿名可执行映射 → 执行/线程创建 → 解映」；用 PID 与时间戳把文件打开事件（EndpointSecurity `ES_EVENT_TYPE_NOTIFY_OPEN` 或 `fs_usage`/`opensnoop`）、映射事件与进程退出关联。`payload.bin` 位于临时目录且进程很快退出是旁证；`--iterations` 较大时可延长可观测窗口。
- **崩溃与签名拒绝事件**：arm64 绕过 `MAP_JIT` 执行、载荷非法指令或越界访问会以信号终止，系统在用户/系统诊断报告中记录崩溃类型与出错地址（不同版本路径与字段不同，**写卡时核对**）；Hardened Runtime/代码签名校验失败可能在统一日志或 `amfid`/`taskgated` 相关记录中体现，具体 subsystem/category 与字段名不在本卡编造。检测上把短命进程的崩溃报告与非系统路径加载器的映射/签名事件关联，而不是只看单条崩溃报告。
- **误报与基线**：`MAP_JIT`、`rwx` 匿名区与 `pthread_jit_write_protect_np` 本身是系统提供的 JIT 机制，浏览器、WebKit、JavaScriptCore、部分编译器/调试器与自研解释器都会使用；`mprotect` 从 RW 到 RX 也见于动态链接器合法映射与自修改代码场景。判定应组合：非系统/非应用签名的临时路径可执行文件、临时目录读取原始载荷字节、匿名可执行区在该文件读取后立即出现、缺少 `__TEXT` 映像路径、短生命周期线程入口位于匿名区、以及是否存在 `allow-jit`/`allow-unsigned-executable-memory` 授权。库内 [检测观测.md](../../../二进制/漏洞利用与开发/Shellcode命令卡/检测观测.md) 的匿名可执行页与权限切换条目可与本节互相参照。
- **ATT&CK 回填**：`T1620`（Reflective Code Loading，<https://attack.mitre.org/techniques/T1620/>）对应本卡在进程内把自备原始代码加载进匿名内存并执行；`T1055`（Process Injection，<https://attack.mitre.org/techniques/T1055/>）的跨进程写入/远程线程语义**不适用于本卡当前实现**（本卡只操作本进程，不建立跨进程映射或线程），仅当改编为向其他进程映射并执行时才纳入其观测面；编号、名称与子技术适用性**写卡时核对**。库内对照见 [T1620 与 T1106 反射加载注释](../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)、[T1055 进程注入子技术对照](../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md) 与 [macOS 持久化检测映射](../../../检测响应/持久化与启动链/macOS持久化/检测映射.md) 的 macOS 遥测说明。

## 清理与回滚

- 程序内正常清理：执行结束后 `cleanup_mapping` 调用 `mprotect(addr, map_len, PROT_READ)` 去掉执行权限（失败只记 WARN 并继续），再 `munmap(addr, map_len)`；`run` 在 `map_payload` 返回后立即 `free(payload)` 释放堆上副本。进程退出后不保留匿名映射、不写文件、不创建线程或后台任务。
- 异常与崩溃回滚：映射阶段失败时 `map_payload_plain` 在 `mprotect` 失败路径先 `munmap`，`run` 不再持有映射；若载荷崩溃或触发 `KERN_PROTECTION_FAILURE` 导致进程被信号终止，内核在进程退出时回收其地址空间。若崩溃报告或系统状态可疑，恢复隔离虚拟机快照；不手工修改系统二进制、AMFI/SIP 配置或第三方进程。若为了观测临时关闭 SIP 或启用 DTrace/EndpointSecurity 客户端，按虚拟机快照或备份配置恢复并停掉自建采集。
- 删除测试产物：删除隔离虚拟机临时目录中的 `macho_loader`（及其 dSYM，如有）、`payload.c`、`payload.o`、`payload.bin`、`jit.entitlements.plist`、`cskf.json` 与重定向的 JSONL 日志；核对仓库中只保留本卡 Markdown，没有编译产物、签名副本、样例 `.bin`/`.o`、plist、日志或配置残留。
- 签名与权限回滚：`codesign -s -` 只作用于临时目录中的自建 `macho_loader`；清理时删除该文件即可移除测试签名与 `allow-jit`/`allow-unsigned-executable-memory` 授权；若曾把测试二进制复制到共享位置（不建议），删除副本并复核 `codesign -d --entitlements :-` 不再指向测试文件。
- 恢复环境变量：清除当前测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_PAYLOAD_BIN`、`CSKF_PAYLOAD_SIZE`、`CSKF_ITERATIONS`、`CSKF_ENTITLEMENTS_PLIST`（Bash：`unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_PAYLOAD_BIN CSKF_PAYLOAD_SIZE CSKF_ITERATIONS CSKF_ENTITLEMENTS_PLIST`）；复验 `env | grep '^CSKF_'` 为空，且测试前的用户级环境未被修改。
- 复验方法：运行 `--selftest` 确认配置、载荷大小/摘要与 plist 预检通过且未创建映射；正常执行后检查最后一条日志为 `cleanup.ok` 或 `fatal`，进程退出后无残留进程；`jq -e .` 校验重定向日志逐行合法；`plutil -lint` 校验 plist；不需要保留测试目录时整体删除临时目录。

## 来源与许可

### 库内文件

- [数据契约](../../../../项目文档/数据契约.md)（代码卡格式、卡头、代码单元与收尾四节）、[写作规范](../../../../项目文档/写作规范.md)（写法与详尽注释）、[代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：四层注入、占位符、JSON Lines 字段、退出码 0–4 与错误短码）。
- [RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)（R-C2X-270 需求行与交付约定）、[控制通道与远程任务 README](../../README.md)、[macOS 持久化检测映射](../../../检测响应/持久化与启动链/macOS持久化/检测映射.md)（macOS 遥测与统一日志说明）。
- [内存保护.md](../../../二进制/漏洞利用与开发/Shellcode命令卡/内存保护.md)、[检测观测.md](../../../二进制/漏洞利用与开发/Shellcode命令卡/检测观测.md)（`mmap RW → mprotect RX` / RWX 权限差异与匿名可执行页检测方向）、[私有可执行页与映像节偏好.md](memory/私有可执行页与映像节偏好.md)（同族内存映射观测）。
- [T1620 与 T1106 反射加载注释](../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)、[T1055 进程注入子技术对照](../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)（ATT&CK 技术语义与跨进程边界）。

### 官方文档与工具（文档核对，取得日期 2026-12-23）

| 来源 | 版本/位置 | 本卡用途与核对方式 |
| --- | --- | --- |
| Apple `mmap(2)`、`mprotect(2)` BSD System Calls Manual | macOS 13/14 SDK 与系统 `man` 页 | `MAP_PRIVATE`/`MAP_ANONYMOUS`/`MAP_JIT`、`PROT_READ`/`PROT_WRITE`/`PROT_EXEC` 与 `EACCES`/`EPERM`/`ENOMEM` 语义；本卡按公开 man 页与 XNU 行为静态核对，写卡时未在 macOS 本机重读 man 页 |
| Apple `pthread_jit_write_protect_np` / `pthread_jit_write_protect_supported_np` | macOS 11+ `<pthread.h>`，目标 macOS 13/14 arm64 | 按线程切换 JIT 写保护（`0` 允许写、`1` 恢复可执行）；x86_64 支持探测返回 0；具体声明与可用性按目标 SDK 头文件核对 |
| Apple `<libkern/OSCacheControl.h>` 的 `sys_icache_invalidate` | macOS SDK 13/14 | 写入 JIT 页后刷新指令缓存；头文件路径与原型按目标 SDK 核对 |
| Apple EndpointSecurity：`ES_EVENT_TYPE_NOTIFY_MMAP`、`ES_EVENT_TYPE_NOTIFY_MPROTECT`、`ES_EVENT_TYPE_NOTIFY_OPEN` | macOS 13/14 SDK `<EndpointSecurity/EndpointSecurity.h>` | 匿名映射/改保护/文件打开遥测方向；事件枚举、结构体字段与授权要求以目标 SDK 与实机为准（**写卡时核对**） |
| Apple `codesign(1)`、`plutil(1)`、`vmmap(1)`、`otool(1)`、`nm(1)` | Xcode Command Line Tools（clang 15+） | ad-hoc 签名与 entitlements 核验、plist 语法检查、地址空间映射与静态符号/导入查询；输出字段随版本变化，写卡时未采集实机输出 |
| Apple Hardened Runtime 与授权键 `com.apple.security.cs.allow-jit`、`com.apple.security.cs.allow-unsigned-executable-memory` | Apple 平台文档/entitlements 说明 | ARM64 JIT 与 x86_64 无签名可执行内存的授权前提；本卡仅按名称核对，写卡时未联网复核页面原文 |
| C/Objective-C 工具链：Apple clang 15+、LLVM `llvm-objcopy`/`objcopy`、NASM、`xxd` | Xcode Command Line Tools 与第三方公开工具 | 自备测试载荷编译、`__TEXT,__text` 节提取与字节查看；`llvm-objcopy`/`nasm` 许可分别为 Apache-2.0 with LLVM Exception、BSD-2-Clause，工具本身不随卡分发 |
| MITRE ATT&CK：T1620 Reflective Code Loading；T1055 Process Injection | <https://attack.mitre.org/techniques/T1620/>；<https://attack.mitre.org/techniques/T1055/> | 技术编号、名称与跨进程适用边界仅作出处标注；页面版本以官方站点为准（**写卡时核对**） |

### 许可

本文与所附 C11 源码 `MachO内存加载器.c` 为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Apple 产品名称、API 名称、工具名称、EndpointSecurity 事件名、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；未复制任何第三方源码或样本二进制。示例时间戳、摘要前缀、字节数为虚构或运行时派生；文中不包含真实 C2 地址、公网 IP、令牌、凭据、密钥、真实域名与恶意载荷，所有示例只使用占位符路径、回环/隔离虚拟机与本机自建测试文件。

取得日期：2026-12-23。
