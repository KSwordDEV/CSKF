# WAMR 运行时与 WebAssembly 沙箱边界

本专题以 `bytecodealliance/wasm-micro-runtime`（WAMR）标签 `WAMR-2.4.6` 为样本，拆解“不可信 WebAssembly 模块进入运行时、经过加载、实例化与多模式执行，再调用宿主原生函数或 WASI 能力”这条链路中的边界：WASM 二进制头部、段顺序与缓冲区读取，类型/导入导出/表/元素/数据/代码/开始段约束，字节码准备与操作数栈，线性内存分配、应用地址与原生地址校验、越界检查与扩页，实例化、app heap、多模块与 WASI 初始化，经典/快速解释器、AOT、LLVM JIT 与 Fast JIT 的执行和异常路径，Native interface 签名解析与符号注册，WASI/SSP 的权限、文件描述符、路径、环境、套接字与地址池，共享堆、共享内存、线程入口签名以及异常/陷阱模型。重点不在“如何编写一个 WAMR 应用”，而在“哪些边界在加载期固化、哪些推迟到实例化或运行期”“哪些检查依赖构建开关或硬件陷阱”“畸形模块、越界偏移、伪造导入、恶意路径与错误签名会落到哪一层拒绝”“嵌入方在默认构建与显式开启 JIT/多模块/共享堆/线程时分别暴露什么能力面”。

上游仓库为 <https://github.com/bytecodealliance/wasm-micro-runtime>。标签 `WAMR-2.4.6` 是轻量标签，直接指向固定提交 `0fa421193212b3fb45c7f59ec53662cc2851fcc7`；提交作者为 `liang.he <liang.he@intel.com>`，提交者为 `GitHub <noreply@github.com>`，作者与提交时间戳为 `1794895391`（`2026-11-17T14:03:11+08:00`），提交主题为 `bump version to 2.4.6 (#5210)`，提交正文为空；取得与归档日期为 2026-12-23。版本声明见 `build-scripts/version.cmake` L9-11 与 `core/version.h` L19-21（均为 2.4.6）。根目录 `LICENSE`（219 行、12,242 字节）为 Apache License 2.0 并附 LLVM Exception（L1-40、L204-218），根目录 `README.md` L108-113 说明 WAMR 与 LLVM 采用相同许可，`ATTRIBUTIONS.md` L1-39 列出第三方组件，`SECURITY.md`（3 行、268 字节）指向 Bytecode Alliance 安全报告渠道。

内容全部来自公开仓库固定提交的源码、文档、构建文本与发布说明的静态阅读和本地字节哈希校验。未安装、未编译、未启动或执行 WAMR、CMake、wamrc、LLVM、Fast JIT、WASI 运行时、测试驱动或任何依赖；未运行任何模块加载、实例化、解释执行、AOT/JIT 编译、文件/网络操作或隔离验证；未访问任何外部公告或网络服务。全部机制、检测映射与隔离验证设计均未执行、未实测。

## 核心机制摘要

- 加载期：`wasm_loader.c` 以 `check_buf`/`check_buf1`/`CHECK_BUF` 控制每次读取，`load` 校验魔数与版本，`create_sections` 按 `section_ids[]` 拒绝未知、重复或乱序段；`wasm_loader_common.c` 校验内存标志/值类型/LEB 编码；类型、导入、导出、表段、数据段、数据计数、代码段与开始段分别校验数量、索引、类型与长度；`wasm_loader_load` 在启用 WASI 时执行 ABI 兼容检查；`WASM_BUILD_SHRUNK_MEMORY` 与无多模块模式会在加载后调整内存页/字节计数。
- 字节码准备：`wasm_loader_prepare_bytecode` 通过 `WASMLoaderContext` 维护操作数/类型栈、最大栈深与不可达多态状态，入栈上限为 `UINT16_MAX`，弹出与帧引用检查、PUSH/POP 宏族与分支/索引校验共同决定函数帧与运行期栈约束。
- 线性内存：`wasm_allocate_linear_memory` 按共享/最大页数、页对齐、8 字节对齐与硬件边界陷阱映射分配地址空间；`validate_app_addr`/`validate_app_str_addr`/`validate_native_addr` 与地址转换构成宿主接口边界；`wasm_enlarge_memory_internal` 检查页数回绕、最大页数、共享堆重叠并处理平台提交/重映射/迁移与边界字节刷新。
- 实例化与多模块：`wasm_runtime.c` 创建内存、应用堆、`__heap_base` 调整与边界标记；`set_running_mode` 在解释器、Fast JIT、LLVM JIT 与多级 JIT 之间选择；`wasm_runtime_init_wasi` 初始化 argv/environ、fd/preopen 表、地址池与解析白名单；`wasm_runtime_load_depended_module` 与 `wasm_runtime_sub_module_instantiate` 在多模块默认关闭的前提下提供依赖加载与导入绑定。
- 执行与异常：经典/快速解释器通过内存越界、批量内存、原子访问、指令计量宏与统一异常标签处理错误；`CALL_INDIRECT` 检查表越界、空表项与类型不匹配；导入调用检查链接状态；`wasm_interp_call_wasm` 检查参数、native 栈边界、操作数栈与帧分配；AOT/LLVM/Fast JIT 分别通过运行时检查、生成越界分支与统一 `got_exception` 块、Fast JIT 内存边界宏接入同一异常模型。
- Native 与 WASI：`wasm_native_resolve_symbol` 按模块名/符号名解析，`compare_type_with_signature` 与 `check_symbol_signature` 校验 `i`/`I`/`f`/`F`/`r`/`*`/`~`/`$` 等签名，签名不符保持未链接；`libc_wasi_wrapper.c` 对 guest 地址与 iovec 做校验和快照，SSP `posix.c` 通过 `fd_table`、`rights.h`、`path_get`、`addr_pool` 与解析白名单限制文件、目录和网络访问；`wasi_ssp_sock_connect` 静态请求 `__WASI_RIGHT_SOCK_BIND` 的现象仅作审计线索。
- 共享与线程：共享堆由 `shared_heap.cmake` 启用、`wasm_runtime_create_shared_heap` 建立并挂入锁保护的共享链表，`shared_heap_wrapper.c` 在释放前用 `validate_native_addr` 校验指针；共享内存由 `wasm_shared_memory.c` 维护引用计数、写保护与等待映射；`pthread_create_wrapper` 要求线程入口 `(param i32) (result i32)`，WASI 线程要求 `(param i32 i32)` 且无返回值，入口签名不合法即拒绝创建。
- 默认构建面：`CMakeLists.txt` L52-90 默认开启解释器、AOT、快速解释器与 libc-wasi，默认关闭 JIT、Fast JIT 与多模块；硬件边界检查、共享堆、线程、指令计量、收缩内存等开关会改变实际保护路径，检测与审计必须先固定构建配置。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（16 章）：专题定位/固定版本/静态边界、仓库取舍/归档分组/总体架构、构建默认与安全声明、WASM 加载与缓冲区边界、类型/导入导出/表/数据/代码段约束、字节码准备与操作数栈、线性内存与扩页、实例化/app heap/多模块/WASI 初始化、解释器执行、Native interface、AOT 加载与运行时边界、AOT/LLVM 边界生成与异常、Fast JIT 流水线与代码缓存、WASI/SSP 文件与网络边界、共享堆/共享内存/线程/异常模型、检测衔接与缺口 |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、核心日志/结果/文件/网络证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行）；全文无代码围栏与可部署规则字段 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、每篇节选数与覆盖文件/行号范围、与主文章节对应、复验方法与 `SHA256SUMS.txt` 自身哈希 |
| [拆解注释/01-加载、段与字节码校验注释.md](拆解注释/01-加载、段与字节码校验注释.md) | `wasm_loader.c` 的缓冲区检查、段顺序与段创建、类型/导入/导出/表段/数据段/代码段/开始段、内存尺寸、收缩内存与多页合并、WASI ABI 兼容、操作数栈与字节码准备入口；`wasm_loader_common.c` 的内存标志、值类型与 LEB 校验（26 处节选） |
| [拆解注释/02-内存、实例化与多模块注释.md](拆解注释/02-内存、实例化与多模块注释.md) | `wasm.h` 表/内存/数据段/参数/模块结构、`wasm_memory.c` 边界开关/共享堆创建/线性内存分配/地址校验与转换/扩页、`wasm_runtime.c` 实例化内存布局与运行模式、`wasm_runtime_common.c` 加载/实例化/WASI 初始化/多模块、`wasm_exec_env` 结构/栈尺寸/创建销毁、`wasm_shared_memory.c` 引用计数与等待映射、WASM C API 内存接口、分配器转发（28 处节选） |
| [拆解注释/03-解释器、Native接口与异常注释.md](拆解注释/03-解释器、Native接口与异常注释.md) | 经典解释器越界/批量内存宏、native/多模块调用、`call_indirect`、函数加载、异常出口、LLVM JIT 调用字节码包装、`wasm_interp_call_wasm`；快速解释器越界/原子/计量宏、入口、函数加载、异常出口；`wasm_native.c` 类型比较/签名检查/二分查找/解析/注册/初始化；异常消息表与设置、native 注册转发、WASM C API trap/func_call、native 栈边界（26 处节选） |
| [拆解注释/04-AOT、LLVM与Fast-JIT注释.md](拆解注释/04-AOT、LLVM与Fast-JIT注释.md) | AOT 校验器、机器/特性/目标信息/段顺序/版本与写保护加载、AOT 数据初始化/异常/扩页转发/native 与间接调用/应用地址与批量内存；LLVM 越界快速与动态路径、边界开关与异常块、`i32.load`、`memory.grow`、模块验证、LLVM 上下文与边界默认、memory64；Fast JIT 流水线/代码缓存/内存边界/前端/x86-64 生成（28 处节选） |
| [拆解注释/05-WASI、共享堆、线程与构建安全注释.md](拆解注释/05-WASI、共享堆、线程与构建安全注释.md) | WASI 包装地址校验宏、fd_read/fd_write/path_open/iovec 快照与符号表、`rights.h` 权限集合、SSP 头、fd 表/fd_read/renumber/fd_write/`path_get`/`path_open`/套接字绑定/解析/连接/发送（含权限位静态观察）、共享堆包装与构建片段、libc-builtin 字符串转换、pthread/WASI 线程入口与创建、POSIX mmap/mremap/mprotect/icache、CMake 默认开关、安全说明与内存模型文档（28 处节选） |
| [上游原文/README.md](上游原文/README.md) | 固定版本与许可、选取与排除（含未选 1,805 路径按目录计数）、4 组体量、90 文件完整清单、单文件最大、3 个无末尾换行文件、SHA 清单统计与首末行、逐文件禁用词行号（类别码）、非 UTF-8 为 0、复验方法与静态边界 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `wamr-2.4.6/ATTRIBUTIONS.md`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/WAMR运行时与WebAssembly沙箱边界.md) | 90 个已归档文件来源、仅登记未复制来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～3 章，固定共同前提：标签 `WAMR-2.4.6` 为轻量标签，直接指向提交 `0fa421193212b3fb45c7f59ec53662cc2851fcc7`（作者 `liang.he`，提交者 `GitHub`，时间戳 `1794895391` 即 `2026-11-17T14:03:11+08:00`，主题 `bump version to 2.4.6 (#5210)`，取得与归档日期 2026-12-23）；固定提交树共 1,895 个 blob，195 个含 CR、10 个空文件、0 个不小于 5 MB、1,600 个合法 UTF-8（295 个非 UTF-8）、574 个无末尾换行、822 处禁用语汇分布在 143 个文件；归档 90 个文件共 5,144,498 字节、147,950 行，分 A/B/C/D 四组（19/27/27/17），单文件最大 `core/iwasm/interpreter/wasm_loader.c`（642,009 字节、16,909 行），3 个文件无末尾换行按原字节保留；`CMakeLists.txt` L52-90 默认开启解释器、AOT、快速解释器与 libc-wasi，默认关闭 JIT、Fast JIT 与多模块；许可为 Apache 2.0 + LLVM Exception。
2. 读第 4～6 章，对照 [01 注释](拆解注释/01-加载、段与字节码校验注释.md)：`check_buf`/`CHECK_BUF` 控制所有读取；`load` 校验魔数 `\0asm` 与版本；`section_ids[]`/`create_sections` 拒绝未知、重复与乱序段；`load_type_section` 限制参数/结果不超过 `UINT16_MAX`；导入导出与重复导出检查；表段/数据段/数据计数一致性/代码段总长/开始段签名；`wasm_loader_common.c` 检查内存标志、值类型与 LEB 表示过长/过大；`WASM_ENABLE_SHRUNK_MEMORY` 按 `__heap_base` 收缩、无多模块将多页并为一页；`wasm_loader_prepare_bytecode` 通过 `WASMLoaderContext` 维护类型栈与多态状态，入栈上限 `UINT16_MAX`，弹出/帧引用与 PUSH/POP 宏族完成准备期索引与栈边界。
3. 读第 7～8 章与第 15 章前半，对照 [02 注释](拆解注释/02-内存、实例化与多模块注释.md)：`wasm_allocate_linear_memory` 按共享/最大页、页对齐、8 字节对齐与硬件边界 8 GiB 映射分配；`validate_app_addr`/`validate_app_str_addr`/`validate_native_addr` 与地址转换；`wasm_enlarge_memory_internal` 的页数回绕、最大页、共享堆重叠、平台提交/`mremap`/迁移与边界字节刷新；实例化的内存/app heap/`__heap_base` 布局；`set_running_mode` 的模式分派；`wasm_runtime_init_wasi` 的 argv/environ/fd/preopen/地址池；多模块 `load_depended_module`/`sub_module_instantiate`；`WASMExecEnv` 栈与 native 栈边界；共享内存引用计数与等待映射。
4. 读第 9～10 章与第 15 章后半，对照 [03 注释](拆解注释/03-解释器、Native接口与异常注释.md)：经典/快速解释器的越界、批量内存、原子访问与指令计量宏；native 导入调用与未链接异常；多模块执行环境切换；`call_indirect` 的表越界、空表项与类型不匹配；`wasm_interp_call_wasm` 的参数/栈/帧检查与模式分派；`wasm_native.c` 的类型到签名字符映射、`check_symbol_signature` 的上下文检查、二分查找、解析时的签名警告与注册流程；异常消息表与设置函数；WASM C API 的 `wasm_trap_new`/`wasm_func_call`；native 栈边界。
5. 读第 11～13 章，对照 [04 注释](拆解注释/04-AOT、LLVM与Fast-JIT注释.md)：AOT 加载的机器/特性/目标信息/段顺序/版本严格匹配与写保护切换；AOT 校验器只检查内存信息；AOT 数据初始化、异常、扩页转发、native/间接调用、应用地址与 `memory.init`/`data.drop` 边界；LLVM 上下文与 `bounds_checks` 默认（64 位非 SGX 默认关、其余默认开、memory64 强制开）；`aot_emit_memory` 的常量快速路径、加法溢出、越界分支、共享堆/segue 分支与异常块；`aot_emit_exception` 的统一 `got_exception` 块；Fast JIT 的 pass 管线、按函数加锁与 `mem_space_unchanged`、RWX 代码缓存、函数指针回填、内存边界宏、前端入口与 x86-64 代码生成。
6. 读第 3 章与第 14 章，对照 [05 注释](拆解注释/05-WASI、共享堆、线程与构建安全注释.md)：WASI 包装层地址校验宏、`wasi_fd_read`/`wasi_fd_write` 的 iovec 快照、`wasi_path_open` 参数检查、`snapshot_iovec_app`/`allocate_iovec_app_buffer` 的边界；`rights.h` 的 `RIGHTS_ALL` 与目录/文件/套接字/TTY 权限；SSP `fd_table_get_entry`、`fd_read`/`fd_renumber`/`fd_write`、`path_get` 的目录栈与 `..` 越界拒绝、`path_open` 的权限推导与裁剪、`sock_bind`/`addr_resolve`/`sock_connect`/`sock_send_to` 的地址池与白名单；共享堆包装/构建片段、libc-builtin 的 endptr 校验、pthread/WASI 线程入口签名、POSIX mmap/mremap/mprotect/icache、CMake 默认开关与安全/内存模型文档。
7. 读 [检测映射.md](检测映射.md)：先确认声明句“未执行、未实测，不构成可部署的 Sigma、YARA、Suricata 或 SIEM 规则”，再看第 1～3 节的观测层次、配置字段与结果/文件/网络证据；C1～C9 依次覆盖加载头/段/缓冲区、类型与各段约束、字节码准备与栈、线性内存与扩页、实例化/多模块/WASI 初始化、解释器表/native/异常、Native 签名与 WASI 权限/路径/网络、AOT/LLVM/Fast JIT 边界与代码缓存、共享堆/共享内存/线程与异常。第 6 节只是查询与验证方向文字草稿，第 7 节隔离验证设计未执行。
8. 需要核对原文或追溯缺口时，进入 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)，按行号与 SHA-256 校验；仅登记未复制的 1,805 个路径、第三方工具链、许可依赖与已知缺口见[来源说明](../../../参考资料/来源说明/红队与对抗/WAMR运行时与WebAssembly沙箱边界.md)；五篇注释的覆盖行号与统计见[拆解注释/README.md](拆解注释/README.md)。

## 证据状态

- 静态来源：`bytecodealliance/wasm-micro-runtime` 标签 `WAMR-2.4.6`（轻量标签，固定提交 `0fa421193212b3fb45c7f59ec53662cc2851fcc7`，提交日期 2026-11-17，取得与归档日期 2026-12-23）的 90 个选定文件，共 5,144,498 字节、147,950 行；A 组 19 个、207,511 字节、4,283 行；B 组 27 个、2,653,934 字节、75,378 行；C 组 27 个、1,828,004 字节、53,348 行；D 组 17 个、455,049 字节、14,941 行；单文件最大 `core/iwasm/interpreter/wasm_loader.c`（642,009 字节、16,909 行），最小 `SECURITY.md`（268 字节、3 行）。逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（90 行、10,203 字节，自身 SHA-256 `777dbe339e94d27b996f126f0d9498287796b8ca5e05efdcb0222688bf22abca`，首行 `b678717b5ed13844946754407d258727019b3731f44315886bb1c857ed18649c  wamr-2.4.6/ATTRIBUTIONS.md`，末行 `1ad1f14b1616b5c099123264ab5e28acda3c6097317b814939089750c4d52753  wamr-2.4.6/doc/xip.md`）。90 个归档文件均无 CR、非空、小于 5 MB、UTF-8；其中 3 个文件无末尾换行，按原始字节保留：`core/iwasm/libraries/libc-wasi/libc_wasi_wrapper.h`（2,393 字节、63 行）、`core/iwasm/libraries/shared-heap/shared_heap.cmake`（348 字节、8 行）、`doc/memory_tune.md`（5,863 字节、35 行）。
- 归档禁用词：33 个归档文件共 124 处出现上游自带的占位注记、修正注记或待定短词，属于自写文档禁用语汇；本专题一律用类别码 `T`/`F`/`B` 表示并逐行列于 [上游原文/README.md](上游原文/README.md)“禁用语汇行号”表，五篇注释的节选区间与全部自写 Markdown 均未出现这些字面量，归档原文保持原样。
- 源码分析：主文 16 个二级章节、非代码块汉字 11,217 字；五篇逐段注释共 136 处原文精确节选（26/28/26/28/28），覆盖 39 个不同归档文件，代码块由构建脚本按 1-based 闭区间抽取，未改动字符；检测映射 7 个二级章节、C1～C9 九条行为链、无代码围栏。所有机制、调用链、分支差异与安全判断均基于静态阅读，未执行验证。
- 本机实测：无。未安装或运行 WAMR、CMake、wamrc、LLVM、Fast JIT、WASI 运行时、测试驱动或任何依赖；未执行任何编译、加载、实例化、解释执行、AOT/JIT 编译、文件/网络系统调用或隔离命令；未访问任何外部服务、漏洞公告或网络资源；未修改 `sub_wamr` 与仓库既有文件；临时核对脚本与统计文件均以 `wamr_` 前缀保存在仓库外会话工作目录，不在知识库正文建立链接。

## 来源与许可摘要

- 上游仓库：<https://github.com/bytecodealliance/wasm-micro-runtime>，标签 `WAMR-2.4.6`（轻量标签），固定提交 `0fa421193212b3fb45c7f59ec53662cc2851fcc7`；提交作者 `liang.he <liang.he@intel.com>`，提交者 `GitHub <noreply@github.com>`，时间戳 `1794895391`（`2026-11-17T14:03:11+08:00`），主题 `bump version to 2.4.6 (#5210)`，正文为空；取得与归档日期 2026-12-23。
- 版本一致性：`build-scripts/version.cmake` L9-11 定义 2.4.6，`core/version.h` L19-21 定义 2.4.6；归档文件全部由 `git -C sub_wamr cat-file blob HEAD:<路径>` 读取原始字节写入 `上游原文/wamr-2.4.6/`，未重新克隆、未做工作区换行转换、未改动字节。
- 许可：根目录 `LICENSE`（219 行、12,242 字节）为 Apache License 2.0 并附 LLVM Exception（L1-40、L204-218）；`README.md` L108-113 说明 WAMR 采用与 LLVM 相同许可；`ATTRIBUTIONS.md` L1-39 列出 llvm、wasm-c-api、wasmtime、uvwasi、asmjit、zydis 等第三方组件与许可；`SECURITY.md`（3 行、268 字节）指向 Bytecode Alliance 安全报告渠道。归档的上游源码、文档与注释节选的再分发应保留 `LICENSE`、`ATTRIBUTIONS.md` 与源文件中的版权/许可声明；本知识库自写 Markdown 按项目约定采用 MIT。本专题只引用许可文本与发布声明，未对许可作法律解释。
- 引用入口：[机制与源码拆解.md](机制与源码拆解.md)、[检测映射.md](检测映射.md)、[拆解注释/README.md](拆解注释/README.md)、[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与[来源说明](../../../参考资料/来源说明/红队与对抗/WAMR运行时与WebAssembly沙箱边界.md)。

## 相邻目录

- 上级分类导航：[二进制 · 沙箱边界](../README.md)、[二进制总览](../../README.md)。
- 同目录相邻专题：[CTF-Wiki](../CTF-Wiki/README.md)。
- 邻近专题：[FreeMarker 模板渲染与沙箱边界](../../../Web安全/模板与反序列化/FreeMarker模板渲染与沙箱边界/README.md)、[Jinja 模板渲染与沙箱边界](../../../Web安全/模板与反序列化/Jinja模板渲染与沙箱边界/README.md)、[PCRE2 回溯与匹配资源边界](../../../Web安全/编码与解析/PCRE2回溯与匹配资源边界/README.md)、[pdf.js 解析与脚本沙箱边界](../../../Web安全/文件上传/pdf.js解析与脚本沙箱边界/README.md)。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
