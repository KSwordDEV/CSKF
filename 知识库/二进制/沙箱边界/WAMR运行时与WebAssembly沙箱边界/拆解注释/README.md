# 拆解注释索引：WAMR 运行时与 WebAssembly 沙箱边界

本目录包含五篇逐段拆解注释，对 WAMR 标签 `WAMR-2.4.6`（轻量标签，固定提交 `0fa421193212b3fb45c7f59ec53662cc2851fcc7`，提交日期 2026-11-17，取得与归档日期 2026-12-23）的 WASM 加载与段校验、内存与实例化/多模块、解释器与 Native interface、AOT/LLVM/Fast JIT、WASI/SSP 与共享堆/线程/构建安全文档做原文节选和导读。五篇共 136 处节选，覆盖 39 个归档文件，全部节选由构建脚本从 `上游原文/wamr-2.4.6/` 按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 WAMR、CMake、wamrc、LLVM、Fast JIT 或任何依赖，未运行任何加载、编译、执行或测试，所有结论未执行、未实测。

## 篇目与对应上游

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围 |
| --- | --- | --- | --- |
| [01-加载、段与字节码校验注释.md](01-加载、段与字节码校验注释.md) | 26 | 2 | `core/iwasm/interpreter/wasm_loader.c` L99-L10286（节选 99-136、6895-6938、6774-6798、6814-6868、2162-2250、3508-3560、4398-4433、4436-4493、4792-4880、5036-5047、5050-5215、5325-5352、5354-5391、6498-6511、6513-6553、6555-6586、2966-3017、6946-6995、8286-8366、8711-8776、8836-8928、10154-10286、7088-7127）<br>`core/iwasm/common/wasm_loader_common.c` L22-L227（节选 22-92、132-180、185-227） |
| [02-内存、实例化与多模块注释.md](02-内存、实例化与多模块注释.md) | 28 | 9 | `core/iwasm/interpreter/wasm.h` L533-L947（节选 533-573、797-830、883-947）<br>`core/iwasm/common/wasm_memory.c` L130-L1999（节选 130-142、165-249、1939-1999、1002-1051、1053-1118、1120-1170、1173-1268、1536-1604、1606-1726）<br>`core/iwasm/interpreter/wasm_runtime.c` L290-L2365（节选 290-480、2251-2365）<br>`core/iwasm/common/wasm_runtime_common.c` L1438-L7825（节选 1438-1501、1624-1645、3353-3398、3656-3800、7620-7736、7738-7825）<br>`core/iwasm/common/wasm_exec_env.h` L37-L166（节选 37-166）<br>`core/iwasm/common/wasm_exec_env.c` L31-L210（节选 31-73、137-210）<br>`core/iwasm/common/wasm_shared_memory.c` L80-L247（节选 80-118、176-247）<br>`core/iwasm/common/wasm_c_api.c` L2369-L4477（节选 2369-2390、4432-4477）<br>`core/shared/mem-alloc/mem_alloc.c` L13-L58（节选 13-58） |
| [03-解释器、Native接口与异常注释.md](03-解释器、Native接口与异常注释.md) | 26 | 6 | `core/iwasm/interpreter/wasm_interp_classic.c` L51-L7515（节选 51-125、1202-1319、1343-1406、2343-2444、4400-4470、6872-6897、7252-7382、7386-7515）<br>`core/iwasm/interpreter/wasm_interp_fast.c` L44-L7824（节选 44-84、86-103、1496-1576、3735-3806、7809-7824）<br>`core/iwasm/common/wasm_native.c` L78-L600（节选 78-102、107-174、183-199、205-260、262-325、481-600）<br>`core/iwasm/common/wasm_runtime_common.c` L3160-L4819（节选 3160-3189、3191-3228、3231-3238、4797-4819）<br>`core/iwasm/common/wasm_c_api.c` L2018-L3374（节选 2018-2039、3348-3374）<br>`core/iwasm/common/wasm_exec_env.c` L280-L300（节选 280-300） |
| [04-AOT、LLVM与Fast-JIT注释.md](04-AOT、LLVM与Fast-JIT注释.md) | 28 | 12 | `core/iwasm/aot/aot_validator.c` L1-L45（节选 1-45）<br>`core/iwasm/aot/aot_loader.c` L445-L4516（节选 445-470、472-517、534-610、3973-4063、4411-4516）<br>`core/iwasm/aot/aot_runtime.c` L1317-L3613（节选 1317-1357、2777-2800、3217-3316、3319-3395、3529-3613）<br>`core/iwasm/compilation/aot_emit_memory.c` L660-L1514（节选 660-787、789-884、1025-1093、1433-1514）<br>`core/iwasm/compilation/aot_emit_exception.c` L12-L135（节选 12-135）<br>`core/iwasm/compilation/aot_compiler.c` L136-L4037（节选 136-167、3988-4037）<br>`core/iwasm/compilation/aot_llvm.c` L2740-L3310（节选 2740-2830、3146-3172、3300-3310）<br>`core/iwasm/fast-jit/jit_compiler.c` L12-L183（节选 12-101、123-183）<br>`core/iwasm/fast-jit/jit_codecache.c` L14-L86（节选 14-34、56-86）<br>`core/iwasm/fast-jit/fe/jit_emit_memory.c` L15-L182（节选 15-182）<br>`core/iwasm/fast-jit/jit_frontend.c` L2596-L2615（节选 2596-2615）<br>`core/iwasm/fast-jit/cg/x86-64/jit_codegen_x86_64.cpp` L7575-L7665（节选 7575-7665） |
| [05-WASI、共享堆、线程与构建安全注释.md](05-WASI、共享堆、线程与构建安全注释.md) | 28 | 13 | `core/iwasm/libraries/libc-wasi/libc_wasi_wrapper.c` L20-L2493（节选 20-53、477-534、652-710、775-799、2040-2102、2398-2493）<br>`core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/src/rights.h` L1-L113（节选 1-113）<br>`core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/include/wasmtime_ssp.h` L35-L100（节选 35-100）<br>`core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/src/posix.c` L334-L2941（节选 334-371、894-1001、1143-1180、1302-1410、1673-1757、2488-2518、2520-2570、2572-2603、2904-2941）<br>`core/iwasm/libraries/shared-heap/shared_heap_wrapper.c` L1-L57（节选 1-57）<br>`core/iwasm/libraries/shared-heap/shared_heap.cmake` L1-L8（节选 1-8）<br>`core/iwasm/libraries/libc-builtin/libc_builtin_wrapper.c` L730-L772（节选 730-772）<br>`core/iwasm/libraries/lib-pthread/lib_pthread_wrapper.c` L535-L654（节选 535-654）<br>`core/iwasm/libraries/lib-wasi-threads/lib_wasi_threads_wrapper.c` L51-L168（节选 51-77、92-168）<br>`core/shared/platform/common/posix/posix_memmap.c` L41-L302（节选 41-120、252-302）<br>`CMakeLists.txt` L52-L90（节选 52-90）<br>`doc/security_need_to_know.md` L5-L33（节选 5-33）<br>`doc/memory_tune.md` L7-L35（节选 7-35） |
| 合计 | 136 | 39 | 五篇合计覆盖 39 个不同归档文件 |

上表中的“覆盖文件与行号范围”先给出该文件在各篇中涉及的完整区间，再在括号内列出具体节选区间；同一文件在不同篇目中若重复出现，按篇目分别统计，合计行的覆盖文件数为五篇去重后的数量。节选数量与每篇导语“节选 N 处”以及本表统计一致。所有行号均相对于归档根目录 `上游原文/wamr-2.4.6/`，不是相对于专题目录。需要直接核对原文时，可按 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt) 校验文件字节。

## 与主文的对应关系

| 注释篇目 | 对应主文章节 | 主要说明的机制 |
| --- | --- | --- |
| [01](01-加载、段与字节码校验注释.md) | 第 4、5、6 章 | 加载器缓冲区检查、内存标志与值类型校验、LEB 编码边界、段顺序与段创建、类型/导入/导出/表段/数据段/代码段/开始段、内存尺寸声明、收缩内存与多页合并、WASI ABI 兼容、操作数栈与字节码准备入口 |
| [02](02-内存、实例化与多模块注释.md) | 第 7、8、15 章 | `wasm.h` 模块/内存/数据段/参数结构、边界检查开关、共享堆创建、线性内存分配、应用地址与原生地址校验/转换、内存扩容、实例化内存布局、运行模式、加载与实例化入口、WASI 初始化、多模块加载/实例化、执行环境、共享内存引用计数与等待、WASM C API 内存接口、分配器转发 |
| [03](03-解释器、Native接口与异常注释.md) | 第 9、10、15 章 | 经典/快速解释器的内存边界与原子/计量宏、native 导入与多模块调用、`call_indirect` 边界与类型检查、函数加载与调用入口、异常出口、LLVM JIT 调用字节码函数、Native 签名比较/检查/二分查找/解析/注册/初始化、异常消息表与设置、native 注册转发、WASM C API trap/func_call、native 栈边界 |
| [04](04-AOT、LLVM与Fast-JIT注释.md) | 第 11、12、13 章 | AOT 校验器、机器/特性/目标信息/段顺序/版本校验与写保护加载、AOT 数据初始化、异常、扩页转发、native/间接调用、应用地址转换与批量内存、LLVM 内存越界快速与动态路径、边界检查开关与异常块、`memory.grow`、模块验证、LLVM JIT 边界默认与 memory64、Fast JIT 流水线/代码缓存/内存边界/翻译入口/x86-64 代码生成 |
| [05](05-WASI、共享堆、线程与构建安全注释.md) | 第 3、14、15 章 | WASI 包装地址校验宏、fd_read/fd_write/path_open/poll/iovec 快照与符号表、`rights.h` 权限集合、SSP 头与 fd 表、fd_read/renumber/fd_write、`path_get`/`path_open`、sock_bind/addr_resolve/connect/send_to（含权限位静态观察）、共享堆包装与构建片段、libc-builtin 字符串转换、pthread/WASI 线程入口签名与线程创建、POSIX mmap/mremap/mprotect/icache、CMake 默认开关、安全说明与内存模型文档 |

主文第 1、2、3、16 章提供版本、归档取舍、构建默认值、检测衔接与缺口，五篇注释分别覆盖主文第 3 至 15 章的核心源码、构建配置与官方文档；[检测映射.md](../检测映射.md) 的 C1～C9 把注释中的加载边界、内存与地址转换、解释器/JIT/AOT 执行、native 签名、WASI 能力与共享内存边界转成观测方向。

## 使用说明

先读主文对应章节建立机制轮廓，再打开对应注释篇目，按“原文件 `路径` L起-止：”定位到节选代码，随后阅读下方讲解。每处节选的标记行与代码块之间没有空行，代码块由构建脚本从归档原文抽取，行尾 `\r` 会被去除，其余字节与内容保持原样；因此核验时请直接对 `上游原文/wamr-2.4.6/` 对应文件取相同闭区间比较，不要用编辑器自动格式化后的文本比较。注释中的行号、错误文本、常量值与分支描述都来自这一固定提交；阅读 [上游原文/README.md](../上游原文/README.md) 可对照分组体量、90 文件完整清单、SHA-256 与无末尾换行文件说明。

需要特别留意归档边界与禁用语汇：本专题聚焦根目录/许可/构建/文档、WASM 加载/内存/解释器/原生接口、AOT/LLVM/Fast JIT 与 WASI/SSP/共享堆/线程平台原语，`tests/`、`samples/`、`product-mini/`、`language-bindings/`、`test-tools/`、`wamr-sdk/`、`wamr-wasi-extensions/`、`.github/`、根目录其余文档与 `core/` 其余子目录未归档；未归档不代表功能不存在，而是不在本次 90 文件边界内。归档中 33 个文件共 124 处出现上游自带的占位注记、修正注记或待定短词（具体逐文件行号见 [上游原文/README.md](../上游原文/README.md) 的“禁用语汇行号”表），五篇节选的闭区间均已避开这些行，讲解与自写文档也未复述原词。归档中有 3 个文件末尾没有换行（`core/iwasm/libraries/libc-wasi/libc_wasi_wrapper.h`、`core/iwasm/libraries/shared-heap/shared_heap.cmake`、`doc/memory_tune.md`），均按原始字节保存；五篇注释的围栏只还原 `splitlines()` 口径的内容，不补末尾换行。

## 复验方法

1. 核对归档完整性：`上游原文/SHA256SUMS.txt` 共 90 行、10,203 字节，自身 SHA-256 为 `777dbe339e94d27b996f126f0d9498287796b8ca5e05efdcb0222688bf22abca`，首行为 `b678717b5ed13844946754407d258727019b3731f44315886bb1c857ed18649c  wamr-2.4.6/ATTRIBUTIONS.md`，末行为 `1ad1f14b1616b5c099123264ab5e28acda3c6097317b814939089750c4d52753  wamr-2.4.6/doc/xip.md`；在 `上游原文/` 目录用 `sha256sum -c` 或等价工具校验 90 个路径，应全部通过。
2. 核对节选原文：对每篇注释中形如“原文件 `路径` L起-止：”的标记，按路径从 `上游原文/wamr-2.4.6/` 读取 1-based 闭区间，逐行与代码块比较；归档文件无 CR，构建脚本不改动内容。无末尾换行的 3 个文件按原始字节保留，节选比较以 `splitlines()` 行为准。
3. 核对节选数量与索引：五篇导语分别声明“节选 26 处”“节选 28 处”“节选 26 处”“节选 28 处”“节选 28 处”，应能在各篇中数出对应数量的“原文件”标记行，并与本页“篇目与对应上游”表的节选数列一致；合计应为 136 处、去重覆盖 39 个归档文件。
4. 核对格式约束：五篇注释每处标记行后紧接代码围栏，围栏后空行再起讲解；11 篇自写 Markdown 均为 UTF-8 无 BOM、LF 换行、末尾有换行，不含零宽字符；所有自写文档均可在正文找到“静态阅读”“未安装”“未执行”“未实测”四个声明词。
5. 核对哈希与字节：对 `上游原文/SHA256SUMS.txt` 自身计算 SHA-256 与字节数，结果应为上述 `777dbe339e94d27b996f126f0d9498287796b8ca5e05efdcb0222688bf22abca` 与 10,203 字节；若归档文件被重新编码或编辑器改写，清单校验会失败，应还原原始字节而不是更新清单。
6. 核对范围边界：本目录不包含任何可执行程序、构建脚本、测试或数据载荷；五篇注释、主文、检测映射与来源说明中的机制判断均为静态阅读，未安装 WAMR、CMake、wamrc、LLVM 或任何依赖，未执行任何编译、加载、解释、JIT/AOT 执行或探测命令，结论未执行、未实测。

<!-- kb-navigation:start -->

- [01-加载、段与字节码校验注释.md](01-加载、段与字节码校验注释.md)
- [02-内存、实例化与多模块注释.md](02-内存、实例化与多模块注释.md)
- [03-解释器、Native接口与异常注释.md](03-解释器、Native接口与异常注释.md)
- [04-AOT、LLVM与Fast-JIT注释.md](04-AOT、LLVM与Fast-JIT注释.md)
- [05-WASI、共享堆、线程与构建安全注释.md](05-WASI、共享堆、线程与构建安全注释.md)

<!-- kb-navigation:end -->
