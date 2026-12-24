# 上游原文说明：WAMR 2.4.6

本目录保存从 `bytecodealliance/wasm-micro-runtime` 固定版本 `WAMR-2.4.6` 选取的 90 个上游文件，供 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md)、[拆解注释索引](../拆解注释/README.md) 与[专题 README](../README.md) 做行号核对；上游来源、未复制内容与缺口另见[来源说明](../../../../参考资料/来源说明/红队与对抗/WAMR运行时与WebAssembly沙箱边界.md)。所有内容为静态阅读与本地文件哈希校验，未安装、未编译、未启动或执行 WAMR、CMake、编译器、测试、运行时、编译工具链或任何依赖，未运行任何加载、校验、解释、JIT、AOT 编译或网络探测，结论未执行、未实测。

## 固定版本与许可

- 上游仓库：<https://github.com/bytecodealliance/wasm-micro-runtime>
- 标签：`WAMR-2.4.6`（轻量标签，直接指向固定提交，`git cat-file -t` 返回 `commit`，不是带独立对象的 annotated tag）
- 固定提交：`0fa421193212b3fb45c7f59ec53662cc2851fcc7`
- 提交作者：`liang.he <liang.he@intel.com>`
- 提交者：`GitHub <noreply@github.com>`
- 作者与提交时间：时间戳 `1794895391`（`2026-11-17T14:03:11+08:00`）
- 提交主题：`bump version to 2.4.6 (#5210)`；提交正文为空
- 取得与归档日期：2026-12-23
- 版本声明：`build-scripts/version.cmake` L9-11 声明主版本 2、次版本 4、修订 6；`core/version.h` L19-21 同样定义 2.4.6；根目录 `README.md` L10-16 说明组件与运行时定位
- 许可：根目录 `LICENSE`（219 行、12,242 字节）为 Apache License 2.0 并附 LLVM Exception（许可正文开头与文末例外条款分别在 L1-40 与 L204-218）；根目录 `README.md` L108-113 说明 WAMR 与 LLVM 采用相同许可，应用与库可在宽松条件下使用；`ATTRIBUTIONS.md` L1-39 列出 llvm、wasm-c-api、wasmtime、uvwasi、asmjit、zydis 等第三方组件与许可；`SECURITY.md`（3 行、268 字节）指向 Bytecode Alliance 安全报告渠道

固定提交下工作树对象扫描共统计 1,895 个 blob 文件：其中 195 个含 CR、10 个为空文件、0 个不小于 5 MB、1,600 个为合法 UTF-8（295 个不是合法 UTF-8）、574 个原始字节没有末尾换行；扫描命中的上游禁用语汇共 822 处、分布在 143 个文件。本目录归档其中 90 个文件，共 5,144,498 字节、147,950 行；其余 1,805 个路径仅登记未复制，按目录计数见下一节。

## 选取与排除

选取原则是保留“根目录许可/版本/构建/安全文档 → WASM 加载与校验、内存、解释器、原生接口 → AOT/LLVM/Fast JIT 执行链 → WASI/SSP、共享堆、线程、网络与平台原语”这条主链上可直接引用的文件。归档 90 个文件分为四组：

- A 组「根目录、许可、版本、构建与安全文档」19 个：根目录 `ATTRIBUTIONS.md`、`CMakeLists.txt`、`LICENSE`、`README.md`、`RELEASE_NOTES.md`、`SECURITY.md`，`build-scripts/version.cmake`，`core/version.h`，以及 `doc/` 下 10 篇构建、嵌入、内存、多模块、安全、XIP、SGX、稳定性说明；
- B 组「WASM 加载、校验、内存、解释器与原生接口」27 个：`core/iwasm/interpreter/` 与 `core/iwasm/common/` 下的加载器、公共加载工具、模块与实例结构、内存管理与地址转换、经典/快速解释器入口与边界宏、执行环境、原生符号解析与映射、WASM C API、共享内存，以及 `core/shared/mem-alloc/` 分配器；
- C 组「AOT、LLVM 编译与 Fast JIT 执行链」27 个：`core/iwasm/aot/` 的校验器、加载器、运行时、边界与异常代码生成，`core/iwasm/compilation/` 的 LLVM 上下文、函数/内存/异常发射与模块编译入口，以及 `core/iwasm/fast-jit/` 的编译器、前端、IR、代码缓存、内存边界与 x86-64 代码生成；
- D 组「WASI/SSP、共享堆、线程网络与平台原语」17 个：`libc-wasi` 包装与符号表、`rights.h`、SSP 头与 `posix.c` 文件/路径/套接字实现、`shared-heap` 包装与构建片段、`libc-builtin` 字符串转换、`lib-pthread` 与 `lib-wasi-threads` 校验、socket 扩展头与源码、POSIX 平台内存映射/文件/线程原语。

未归档的 1,805 个路径按顶层目录分布如下（根目录条目单列）：

| 顶层目录 | 未选文件数 |
| --- | ---: |
| `tests` | 670 |
| `core` | 479 |
| `samples` | 225 |
| `test-tools` | 129 |
| `product-mini` | 96 |
| `language-bindings` | 58 |
| `.github` | 38 |
| `doc` | 34 |
| `wamr-sdk` | 19 |
| `wamr-wasi-extensions` | 17 |
| `build-scripts` | 13 |
| `(根目录)` | 12 |
| `wamr-compiler` | 7 |
| `ci` | 5 |
| `.devcontainer` | 2 |
| `zephyr` | 1 |
| 合计 | 1805 |

其中 `core` 下未选的 479 个再分为 `core/iwasm` 317 个、`core/shared` 159 个、`core/deps` 2 个与 `core/config.h` 1 个；`tests` 下未选的 670 个包含 `tests/unit` 201、`tests/regression` 164、`tests/standalone` 126、`tests/malformed` 52、`tests/fuzz` 40、`tests/benchmarks` 31、`tests/requirement-engineering` 28、`tests/wamr-test-suites` 25、`tests/wamr-compiler` 3；`samples` 未选 225 个分布在 26 个子目录与 1 个 README；`product-mini` 未选 96 个（`platforms` 89、`app-samples` 6、`README.md` 1）；`language-bindings` 未选 58 个（`python` 36、`go` 21、`rust` 1）；`doc` 未选 34 个（`pics` 16 与 18 篇其它文档）。这些路径不参与行号引用，未复制、未逐行核对。

本目录 90 个归档文件全部通过 `git -C sub_wamr cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节并写入，未经过工作区换行转换、未做任何字符改动；全部为无 CR、非空、小于 5 MB、合法 UTF-8。全部文件保留原始行分隔方式，其中 3 个文件末尾没有换行，已按原始字节保留并逐一点名于后文。单文件最大为 `core/iwasm/interpreter/wasm_loader.c`（642,009 字节、16,909 行），最小为 `SECURITY.md`（268 字节、3 行）。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| A 组：根目录、许可、版本、构建与安全文档 | 19 | 207511 | 4283 |
| B 组：WASM 加载、校验、内存、解释器与原生接口 | 27 | 2653934 | 75378 |
| C 组：AOT、LLVM 编译与 Fast JIT 执行链 | 27 | 1828004 | 53348 |
| D 组：WASI/SSP、共享堆、线程网络与平台原语 | 17 | 455049 | 14941 |
| 合计 | 90 | 5144498 | 147950 |

四个分组合计 90 个文件、5,144,498 字节、147,950 行；A 组 19 个 / 207,511 字节 / 4,283 行，B 组 27 个 / 2,653,934 字节 / 75,378 行，C 组 27 个 / 1,828,004 字节 / 53,348 行，D 组 17 个 / 455,049 字节 / 14,941 行。行数统一按 Python `splitlines()` 口径统计，字节数为归档磁盘字节数。归档文件本身未做任何字符改动。

## 校验文件说明

`SHA256SUMS.txt` 位于本目录，共 90 行、10,203 字节，自身 SHA-256 为 `777dbe339e94d27b996f126f0d9498287796b8ca5e05efdcb0222688bf22abca`。清单每行格式为“64 位小写十六进制 SHA-256 + 两个空格 + 相对 `上游原文/` 的路径”，路径形如 `wamr-2.4.6/ATTRIBUTIONS.md`，按路径码点排序，UTF-8 无 BOM、LF 换行且末尾有换行；首行为 `b678717b5ed13844946754407d258727019b3731f44315886bb1c857ed18649c  wamr-2.4.6/ATTRIBUTIONS.md`，末行为 `1ad1f14b1616b5c099123264ab5e28acda3c6097317b814939089750c4d52753  wamr-2.4.6/doc/xip.md`。清单不包含本说明文件与自身，只列出 90 个归档内容文件。校验时在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt` 或等价工具，应全部通过；若手动核对，可对任一文件计算 SHA-256 后与清单对应行比较。清单只证明字节完整性，不证明上游语义或运行结果；本专题未编译或执行任何归档文件。

## 禁用语汇行号

归档原文中有 33 个文件、共 124 处出现上游自带的占位注记、修正注记或待定短词，这些词属于本专题自写文档的禁用语汇。为不在自写文档中复述字面量，下表使用类别码：`T` 表示原文占位注记词，`F` 表示原文修正注记词，`B` 表示原文待定短词，具体字面量见对应归档行。归档中未出现第四类中文占位记号（0 处）。所有归档原文保持原样未改动；五篇逐段注释的节选区间均避开下表列出的行，自写文档也未引用原词。行号相对 `wamr-2.4.6/` 根且为 1-based；未命中的文件明确记为 0。

| 归档文件（相对 `wamr-2.4.6/`） | 禁用语汇行号（类别码） |
| --- | --- |
| `ATTRIBUTIONS.md` | 0 |
| `CMakeLists.txt` | 0 |
| `LICENSE` | 0 |
| `README.md` | 0 |
| `RELEASE_NOTES.md` | 0 |
| `SECURITY.md` | 0 |
| `build-scripts/version.cmake` | 0 |
| `core/iwasm/aot/aot_intrinsic.c` | 0 |
| `core/iwasm/aot/aot_loader.c` | L417:T、L828:T、L830:T、L1476:T、L1541:T、L1885:T、L2001:T、L2032:T、L2811:T、L3010:T、L3961:T |
| `core/iwasm/aot/aot_reloc.h` | 0 |
| `core/iwasm/aot/aot_runtime.c` | L861:T、L1111:T、L2998:T、L3076:T、L3136:T、L3203:T、L3646:T、L4387:T、L4696:T |
| `core/iwasm/aot/aot_runtime.h` | L309:T |
| `core/iwasm/aot/aot_validator.c` | 0 |
| `core/iwasm/aot/aot_validator.h` | 0 |
| `core/iwasm/common/wasm_c_api.c` | L2822:T、L3519:T、L3934:T、L4150:T、L4158:T |
| `core/iwasm/common/wasm_exec_env.c` | 0 |
| `core/iwasm/common/wasm_exec_env.h` | 0 |
| `core/iwasm/common/wasm_loader_common.c` | 0 |
| `core/iwasm/common/wasm_memory.c` | 0 |
| `core/iwasm/common/wasm_memory.h` | 0 |
| `core/iwasm/common/wasm_native.c` | L103:T |
| `core/iwasm/common/wasm_native.h` | 0 |
| `core/iwasm/common/wasm_runtime_common.c` | L135:T、L342:T、L1502:T、L2327:T、L4905:T、L6101:T、L7030:T、L7040:T |
| `core/iwasm/common/wasm_runtime_common.h` | 0 |
| `core/iwasm/common/wasm_shared_memory.c` | 0 |
| `core/iwasm/common/wasm_shared_memory.h` | 0 |
| `core/iwasm/compilation/aot.c` | 0 |
| `core/iwasm/compilation/aot.h` | 0 |
| `core/iwasm/compilation/aot_compiler.c` | L907:T、L987:T、L1551:T、L4038:T |
| `core/iwasm/compilation/aot_emit_aot_file.c` | L1621:T、L1623:T、L1776:T、L1998:T、L3211:T、L3217:T、L4433:T、L4438:T |
| `core/iwasm/compilation/aot_emit_control.c` | 0 |
| `core/iwasm/compilation/aot_emit_exception.c` | 0 |
| `core/iwasm/compilation/aot_emit_function.c` | L2521:T、L3033:T |
| `core/iwasm/compilation/aot_emit_memory.c` | L788:T、L888:T、L1432:T、L1634:T、L1701:T |
| `core/iwasm/compilation/aot_emit_table.c` | 0 |
| `core/iwasm/compilation/aot_llvm.c` | L2395:T、L3296:T |
| `core/iwasm/fast-jit/cg/x86-64/jit_codegen_x86_64.cpp` | L706:T、L710:T、L5531:T、L5902:T、L7861:T、L7867:T |
| `core/iwasm/fast-jit/fe/jit_emit_memory.c` | L605:T |
| `core/iwasm/fast-jit/jit_codecache.c` | 0 |
| `core/iwasm/fast-jit/jit_compiler.c` | 0 |
| `core/iwasm/fast-jit/jit_compiler.h` | 0 |
| `core/iwasm/fast-jit/jit_frontend.c` | L207:T、L224:T、L1457:T |
| `core/iwasm/fast-jit/jit_frontend.h` | 0 |
| `core/iwasm/fast-jit/jit_ir.c` | L537:T |
| `core/iwasm/fast-jit/jit_ir.def` | 0 |
| `core/iwasm/fast-jit/jit_ir.h` | 0 |
| `core/iwasm/include/wasm_c_api.h` | L87:T、L192:T、L541:T |
| `core/iwasm/include/wasm_export.h` | L255:B、L256:B、L257:B、L278:T |
| `core/iwasm/interpreter/wasm.h` | L657:T、L996:T |
| `core/iwasm/interpreter/wasm_interp.h` | 0 |
| `core/iwasm/interpreter/wasm_interp_classic.c` | L1644:T、L3031:T、L5787:T、L5815:T、L5930:T |
| `core/iwasm/interpreter/wasm_interp_fast.c` | L1391:T、L1577:T、L2431:T、L3686:T、L3993:T、L6001:T |
| `core/iwasm/interpreter/wasm_loader.c` | L43:T、L2526:T、L3382:T、L4494:T、L5531:T、L5533:T、L15882:T |
| `core/iwasm/interpreter/wasm_loader.h` | 0 |
| `core/iwasm/interpreter/wasm_mini_loader.c` | L33:T、L782:T、L2235:T、L2237:T、L3881:T、L4165:T、L7176:T、L8437:T |
| `core/iwasm/interpreter/wasm_opcode.h` | L318:T、L320:T |
| `core/iwasm/interpreter/wasm_runtime.c` | L1155:T、L2068:T、L3316:T、L3800:T、L3865:T、L3919:T、L3976:T |
| `core/iwasm/interpreter/wasm_runtime.h` | L155:T |
| `core/iwasm/libraries/lib-pthread/lib_pthread_wrapper.c` | L1202:T |
| `core/iwasm/libraries/lib-socket/inc/wasi_socket_ext.h` | L1014:T |
| `core/iwasm/libraries/lib-socket/src/wasi/wasi_socket_ext.c` | L513:T |
| `core/iwasm/libraries/lib-wasi-threads/lib_wasi_threads_wrapper.c` | L78:T |
| `core/iwasm/libraries/libc-builtin/libc_builtin_wrapper.c` | L168:F |
| `core/iwasm/libraries/libc-wasi/libc_wasi_wrapper.c` | 0 |
| `core/iwasm/libraries/libc-wasi/libc_wasi_wrapper.h` | 0 |
| `core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/include/wasmtime_ssp.h` | 0 |
| `core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/src/posix.c` | L38:T、L2136:T、L2748:T |
| `core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/src/posix.h` | 0 |
| `core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/src/rights.h` | 0 |
| `core/iwasm/libraries/shared-heap/shared_heap.cmake` | 0 |
| `core/iwasm/libraries/shared-heap/shared_heap_wrapper.c` | 0 |
| `core/shared/mem-alloc/ems/ems_alloc.c` | 0 |
| `core/shared/mem-alloc/ems/ems_gc.c` | L337:T、L452:T、L464:T |
| `core/shared/mem-alloc/mem_alloc.c` | 0 |
| `core/shared/platform/common/posix/posix_file.c` | L610:T |
| `core/shared/platform/common/posix/posix_memmap.c` | 0 |
| `core/shared/platform/common/posix/posix_socket.c` | 0 |
| `core/shared/platform/common/posix/posix_thread.c` | 0 |
| `core/version.h` | 0 |
| `core/version.h.in` | 0 |
| `doc/build_wamr.md` | 0 |
| `doc/embed_wamr.md` | 0 |
| `doc/export_native_api.md` | 0 |
| `doc/linux_sgx.md` | 0 |
| `doc/memory_tune.md` | 0 |
| `doc/multi_module.md` | 0 |
| `doc/security_issue_runbook.md` | 0 |
| `doc/security_need_to_know.md` | 0 |
| `doc/stability_wasm_proposals.md` | 0 |
| `doc/xip.md` | 0 |

以上共 33 个文件、124 处命中，其余 57 个文件为 0 处。

## 无末尾换行文件清单

归档保留原始字节，其中以下 3 个文件最后一行末尾没有换行符，不能用编辑器自动补齐，也不得概括为所有归档文件均有末尾换行：

| 归档文件（相对 `wamr-2.4.6/`） | 字节数 | 行数 | 换行情况 |
| --- | ---: | ---: | --- |
| `core/iwasm/libraries/libc-wasi/libc_wasi_wrapper.h` | 2,393 | 63 | 无末尾换行 |
| `core/iwasm/libraries/shared-heap/shared_heap.cmake` | 348 | 8 | 无末尾换行 |
| `doc/memory_tune.md` | 5,863 | 35 | 无末尾换行 |

这 3 个文件的原始字节与固定提交对象一致；行数仍按 Python `splitlines()` 统计，最后一行计入行数。

## 非 UTF-8 文件

归档 90 个文件全部通过 UTF-8 严格解码校验，非 UTF-8 文件为 0 个。固定提交全树中有 295 个非 UTF-8 文件未选入归档，因此不需要在注释或列表中做字节转码。

## 完整文件清单

以下清单按四组列出 90 个归档文件，路径相对 `wamr-2.4.6/`，字节与行数为归档文件实测值：

### A 组：根目录、许可、版本、构建与安全文档（19 个）

| 归档文件（相对 `wamr-2.4.6/`） | 字节数 | 行数 |
| --- | ---: | ---: |
| `ATTRIBUTIONS.md` | 4,666 | 105 |
| `CMakeLists.txt` | 5,639 | 191 |
| `LICENSE` | 12,242 | 219 |
| `README.md` | 10,104 | 120 |
| `RELEASE_NOTES.md` | 83,770 | 1805 |
| `SECURITY.md` | 268 | 3 |
| `build-scripts/version.cmake` | 785 | 28 |
| `core/version.h` | 593 | 24 |
| `core/version.h.in` | 650 | 24 |
| `doc/build_wamr.md` | 23,851 | 368 |
| `doc/embed_wamr.md` | 12,840 | 346 |
| `doc/export_native_api.md` | 10,666 | 292 |
| `doc/linux_sgx.md` | 11,822 | 271 |
| `doc/memory_tune.md` | 5,863 | 35 |
| `doc/multi_module.md` | 5,365 | 160 |
| `doc/security_issue_runbook.md` | 4,175 | 46 |
| `doc/security_need_to_know.md` | 2,103 | 33 |
| `doc/stability_wasm_proposals.md` | 4,313 | 82 |
| `doc/xip.md` | 7,796 | 131 |

### B 组：WASM 加载、校验、内存、解释器与原生接口（27 个）

| 归档文件（相对 `wamr-2.4.6/`） | 字节数 | 行数 |
| --- | ---: | ---: |
| `core/iwasm/common/wasm_c_api.c` | 156,786 | 5391 |
| `core/iwasm/common/wasm_exec_env.c` | 9,679 | 336 |
| `core/iwasm/common/wasm_exec_env.h` | 8,643 | 328 |
| `core/iwasm/common/wasm_loader_common.c` | 7,491 | 242 |
| `core/iwasm/common/wasm_memory.c` | 59,735 | 1999 |
| `core/iwasm/common/wasm_memory.h` | 4,944 | 154 |
| `core/iwasm/common/wasm_native.c` | 53,748 | 1532 |
| `core/iwasm/common/wasm_native.h` | 3,572 | 117 |
| `core/iwasm/common/wasm_runtime_common.c` | 259,892 | 8070 |
| `core/iwasm/common/wasm_runtime_common.h` | 45,766 | 1396 |
| `core/iwasm/common/wasm_shared_memory.c` | 13,127 | 477 |
| `core/iwasm/common/wasm_shared_memory.h` | 2,041 | 63 |
| `core/iwasm/include/wasm_c_api.h` | 30,021 | 910 |
| `core/iwasm/include/wasm_export.h` | 80,848 | 2440 |
| `core/iwasm/interpreter/wasm.h` | 42,337 | 1492 |
| `core/iwasm/interpreter/wasm_interp.h` | 3,203 | 122 |
| `core/iwasm/interpreter/wasm_interp_classic.c` | 290,841 | 7557 |
| `core/iwasm/interpreter/wasm_interp_fast.c` | 305,944 | 7998 |
| `core/iwasm/interpreter/wasm_loader.c` | 642,009 | 16909 |
| `core/iwasm/interpreter/wasm_loader.h` | 2,396 | 80 |
| `core/iwasm/interpreter/wasm_mini_loader.c` | 325,358 | 8718 |
| `core/iwasm/interpreter/wasm_opcode.h` | 45,115 | 1043 |
| `core/iwasm/interpreter/wasm_runtime.c` | 179,626 | 5174 |
| `core/iwasm/interpreter/wasm_runtime.h` | 27,883 | 912 |
| `core/shared/mem-alloc/ems/ems_alloc.c` | 33,199 | 1169 |
| `core/shared/mem-alloc/ems/ems_gc.c` | 13,549 | 497 |
| `core/shared/mem-alloc/mem_alloc.c` | 6,181 | 252 |

### C 组：AOT、LLVM 编译与 Fast JIT 执行链（27 个）

| 归档文件（相对 `wamr-2.4.6/`） | 字节数 | 行数 |
| --- | ---: | ---: |
| `core/iwasm/aot/aot_intrinsic.c` | 26,602 | 934 |
| `core/iwasm/aot/aot_loader.c` | 165,170 | 4758 |
| `core/iwasm/aot/aot_reloc.h` | 9,000 | 261 |
| `core/iwasm/aot/aot_runtime.c` | 198,531 | 5670 |
| `core/iwasm/aot/aot_runtime.h` | 25,706 | 899 |
| `core/iwasm/aot/aot_validator.c` | 1,143 | 45 |
| `core/iwasm/aot/aot_validator.h` | 351 | 15 |
| `core/iwasm/compilation/aot.c` | 33,227 | 929 |
| `core/iwasm/compilation/aot.h` | 8,579 | 366 |
| `core/iwasm/compilation/aot_compiler.c` | 165,884 | 4323 |
| `core/iwasm/compilation/aot_emit_aot_file.c` | 160,610 | 4650 |
| `core/iwasm/compilation/aot_emit_control.c` | 65,155 | 1759 |
| `core/iwasm/compilation/aot_emit_exception.c` | 7,063 | 188 |
| `core/iwasm/compilation/aot_emit_function.c` | 124,420 | 3256 |
| `core/iwasm/compilation/aot_emit_memory.c` | 82,729 | 2323 |
| `core/iwasm/compilation/aot_emit_table.c` | 22,882 | 747 |
| `core/iwasm/compilation/aot_llvm.c` | 145,308 | 4190 |
| `core/iwasm/fast-jit/cg/x86-64/jit_codegen_x86_64.cpp` | 327,432 | 9513 |
| `core/iwasm/fast-jit/fe/jit_emit_memory.c` | 33,850 | 1193 |
| `core/iwasm/fast-jit/jit_codecache.c` | 2,280 | 86 |
| `core/iwasm/fast-jit/jit_compiler.c` | 8,045 | 291 |
| `core/iwasm/fast-jit/jit_compiler.h` | 3,568 | 162 |
| `core/iwasm/fast-jit/jit_frontend.c` | 95,658 | 2621 |
| `core/iwasm/fast-jit/jit_frontend.h` | 11,375 | 514 |
| `core/iwasm/fast-jit/jit_ir.c` | 39,999 | 1427 |
| `core/iwasm/fast-jit/jit_ir.def` | 9,838 | 346 |
| `core/iwasm/fast-jit/jit_ir.h` | 53,599 | 1882 |

### D 组：WASI/SSP、共享堆、线程网络与平台原语（17 个）

| 归档文件（相对 `wamr-2.4.6/`） | 字节数 | 行数 |
| --- | ---: | ---: |
| `core/iwasm/libraries/lib-pthread/lib_pthread_wrapper.c` | 40,248 | 1434 |
| `core/iwasm/libraries/lib-socket/inc/wasi_socket_ext.h` | 35,006 | 1023 |
| `core/iwasm/libraries/lib-socket/src/wasi/wasi_socket_ext.c` | 31,792 | 1054 |
| `core/iwasm/libraries/lib-wasi-threads/lib_wasi_threads_wrapper.c` | 5,957 | 204 |
| `core/iwasm/libraries/libc-builtin/libc_builtin_wrapper.c` | 33,670 | 1203 |
| `core/iwasm/libraries/libc-wasi/libc_wasi_wrapper.c` | 78,845 | 2500 |
| `core/iwasm/libraries/libc-wasi/libc_wasi_wrapper.h` | 2,393 | 63 |
| `core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/include/wasmtime_ssp.h` | 26,778 | 606 |
| `core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/src/posix.c` | 110,990 | 3421 |
| `core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/src/posix.h` | 2,238 | 90 |
| `core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/src/rights.h` | 5,823 | 113 |
| `core/iwasm/libraries/shared-heap/shared_heap.cmake` | 348 | 8 |
| `core/iwasm/libraries/shared-heap/shared_heap_wrapper.c` | 1,683 | 57 |
| `core/shared/platform/common/posix/posix_file.c` | 26,051 | 1041 |
| `core/shared/platform/common/posix/posix_memmap.c` | 9,192 | 302 |
| `core/shared/platform/common/posix/posix_socket.c` | 25,399 | 1038 |
| `core/shared/platform/common/posix/posix_thread.c` | 18,636 | 784 |

## 复验方法与静态边界

1. 核对归档集合：本目录下应有且仅有 `README.md`、`SHA256SUMS.txt` 与 `wamr-2.4.6/` 目录；`wamr-2.4.6/` 下恰好 90 个文件，不多不少。
2. 核对清单：`SHA256SUMS.txt` 应为 90 行、10,203 字节，自身 SHA-256 为 `777dbe339e94d27b996f126f0d9498287796b8ca5e05efdcb0222688bf22abca`，首行与末行同上；逐行计算 90 个文件 SHA-256 并比对，应全部一致。
3. 核对字节：对每个归档文件检查无 CR、非空、小于 5 MB、可严格 UTF-8 解码，并与 `git -C sub_wamr cat-file blob HEAD:<路径>` 的字节比较；3 个无末尾换行文件应保持原样。
4. 核对行号与节选：按 [拆解注释索引](../拆解注释/README.md) 中的“原文件 `路径` L起-止：”从 `wamr-2.4.6/` 对应文件读取 1-based 闭区间，逐行与注释围栏比较。
5. 静态边界：本目录仅保存上游原文、哈希清单与本说明，不包含可执行程序、构建产物、测试载荷或自动生成的检测规则；本次工作未安装、未编译、未执行、未实测 WAMR 及其依赖，所有机制与检测结论均为静态阅读所得。

相关入口：[专题 README](../README.md)、[机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md)、[拆解注释索引](../拆解注释/README.md)、[SHA256SUMS.txt](SHA256SUMS.txt)、[来源说明](../../../../参考资料/来源说明/红队与对抗/WAMR运行时与WebAssembly沙箱边界.md)。

<!-- kb-navigation:start -->

- [wamr-2.4.6/](wamr-2.4.6/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
