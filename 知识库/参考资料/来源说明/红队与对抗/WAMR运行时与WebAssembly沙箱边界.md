# WAMR 运行时与 WebAssembly 沙箱边界（WAMR 2.4.6，固定提交归档）

本说明对应专题 [WAMR 运行时与 WebAssembly 沙箱边界](../../../二进制/沙箱边界/WAMR运行时与WebAssembly沙箱边界/README.md)，记录该专题归档的上游来源、许可依据、未复制全文的来源、取得与校验方式、未执行声明与已知缺口。取得日期为 2026-12-23。全部记录依据静态阅读与本地文件哈希校验，未安装、未编译、未执行、未实测 WAMR、CMake、wamrc、LLVM、Fast JIT、WASI 运行时、测试驱动、任何依赖库、模块任务或本地服务。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交/版本 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/bytecodealliance/wasm-micro-runtime>（标签 `WAMR-2.4.6`） | Bytecode Alliance 与 WAMR 项目贡献者（提交作者 `liang.he <liang.he@intel.com>`） | 轻量标签 `WAMR-2.4.6` 直接指向提交 `0fa421193212b3fb45c7f59ec53662cc2851fcc7`（无独立标签对象），提交者 `GitHub <noreply@github.com>`，作者与提交时间戳 `1794895391`（`2026-11-17T14:03:11+08:00`），提交主题 `bump version to 2.4.6 (#5210)`，提交正文为空 | `Apache-2.0 WITH LLVM-exception`（根目录 `LICENSE` 219 行、12,242 字节，Apache 2.0 正文与 LLVM Exception 分别在 L1-40 与 L204-218；根目录 `README.md` L108-113 说明 WAMR 与 LLVM 同许可；`ATTRIBUTIONS.md` L1-39 列出第三方组件） | [上游原文（说明页）](../../../二进制/沙箱边界/WAMR运行时与WebAssembly沙箱边界/上游原文/README.md)，文件位于专题 `上游原文/wamr-2.4.6/` | 共 90 个内容文件、5,144,498 字节、147,950 行：A 组 19 个 / 207,511 字节 / 4,283 行；B 组 27 个 / 2,653,934 字节 / 75,378 行；C 组 27 个 / 1,828,004 字节 / 53,348 行；D 组 17 个 / 455,049 字节 / 14,941 行。逐文件路径、字节、行数与 SHA-256 见 [上游原文/README.md](../../../二进制/沙箱边界/WAMR运行时与WebAssembly沙箱边界/上游原文/README.md) 与 [SHA256SUMS.txt](../../../二进制/沙箱边界/WAMR运行时与WebAssembly沙箱边界/上游原文/SHA256SUMS.txt) |

说明：

- 选取原则：保留“根目录许可/版本/构建/安全文档 → WASM 加载与校验、内存、解释器、原生接口 → AOT/LLVM/Fast JIT 执行链 → WASI/SSP、共享堆、线程、网络与平台原语”这条主链上可直接引用的文件。A 组归档根目录 `ATTRIBUTIONS.md`、`CMakeLists.txt`、`LICENSE`、`README.md`、`RELEASE_NOTES.md`、`SECURITY.md`，`build-scripts/version.cmake`，`core/version.h`，以及 `doc/` 下构建、嵌入、内存、多模块、安全、XIP、SGX、稳定性等 10 篇说明；B 组归档 `wasm_loader.c`、`wasm_loader_common.c`、`wasm.h`、`wasm_opcode.h`、`wasm_memory.c`、`wasm_runtime.c`、`wasm_runtime_common.c`、`wasm_native.c`、`wasm_interp_classic.c`、`wasm_interp_fast.c`、`wasm_exec_env.c/.h`、`wasm_shared_memory.c`、`wasm_c_api.c`、`wasm_memory.h`、`wasm_native.h`、`wasm_runtime_common.h`、`wasm_runtime.h`、`wasm_shared_memory.h`、`wasm_loader.h`、`wasm_interp.h`、`wasm_c_api.h`、`wasm_export.h`、`wasm_mini_loader.c`、`mem_alloc.c`、`ems_alloc.c`、`ems_gc.c`；C 组归档 `aot_validator.c/.h`、`aot_loader.c`、`aot_runtime.c/.h`、`aot_compiler.c`、`aot_emit_memory.c`、`aot_emit_exception.c`、`aot_emit_function.c`、`aot_emit_aot_file.c`、`aot_llvm.c`、`jit_compiler.c/.h`、`jit_codecache.c`、`jit_frontend.c/.h`、`jit_ir.c/.def/.h`、`fe/jit_emit_memory.c`、`cg/x86-64/jit_codegen_x86_64.cpp` 以及 AOT 格式头与编译相关头文件；D 组归档 `libc_wasi_wrapper.c/.h`、`rights.h`、`wasmtime_ssp.h`、`posix.c/.h`、共享堆包装与构建片段、`libc_builtin_wrapper.c`、`lib_pthread_wrapper.c`、`lib_wasi_threads_wrapper.c`、socket 扩展头与源码、`posix_file.c`、`posix_memmap.c`、`posix_socket.c`、`posix_thread.c`。未复制整仓、未检出 Git 历史与其它分支。
- 原文存放：全部 90 个文件由 `git -C sub_wamr cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，按仓库相对路径原样写入专题 `上游原文/wamr-2.4.6/`，未经过工作区换行转换、未改动任何字符。归档文件全部无 CR、非空、小于 5 MB、合法 UTF-8；全部保留原始行分隔方式，其中 3 个文件末尾没有换行（`core/iwasm/libraries/libc-wasi/libc_wasi_wrapper.h` 2,393 字节/63 行、`core/iwasm/libraries/shared-heap/shared_heap.cmake` 348 字节/8 行、`doc/memory_tune.md` 5,863 字节/35 行），按原始字节保留并在上游原文说明中逐一点名，不得概括为所有归档文件均有末尾换行。归档中 33 个文件共 124 处出现上游自带的占位注记、修正注记或待定短词，均用类别码 `T`/`F`/`B` 在上游原文说明中逐文件逐行列出，五篇注释的节选区间均已避开，归档原文保持原样；归档中非 UTF-8 文件为 0 个。
- 版本选择理由：`WAMR-2.4.6` 是上游轻量标签，直接指向提交 `0fa421193212b3fb45c7f59ec53662cc2851fcc7`，没有独立标签对象与签名；版本声明在 `build-scripts/version.cmake` L9-11 与 `core/version.h` L19-21 两处一致为 2.4.6，根目录 `README.md` L10-16 说明组件定位。固定该提交后，专题中所有行号与机制描述均以其为准；归档保留 `CMakeLists.txt`、`build-scripts/version.cmake`、`core/version.h` 等构建与版本元数据，但未安装或执行任何构建工具。
- 仓库规模说明：固定提交树扫描共统计 1,895 个 blob 文件，其中 195 个含 CR、10 个为空文件、0 个不小于 5 MB、1,600 个为合法 UTF-8（295 个非 UTF-8）、574 个原始字节没有末尾换行；全树扫描命中的禁用语汇共 822 处、分布在 143 个文件。本专题归档其中 90 个文件，共 5,144,498 字节、147,950 行，单文件最大为 `core/iwasm/interpreter/wasm_loader.c`（642,009 字节、16,909 行），最小为 `SECURITY.md`（268 字节、3 行）；其余 1,805 个路径仅登记未复制。
- 许可注意：根目录 `LICENSE`（219 行、12,242 字节）为 Apache License 2.0 并附 LLVM Exception，根目录 `README.md` L108-113 说明 WAMR 与 LLVM 同许可；`ATTRIBUTIONS.md` L1-39 列出 llvm、wasm-c-api、wasmtime、uvwasi、asmjit、zydis 等第三方组件；`SECURITY.md`（3 行、268 字节）只指向 Bytecode Alliance 报告渠道，不构成安全担保。归档文件、注释节选与自写文档的再分发需保留 `LICENSE`、`ATTRIBUTIONS.md` 与源文件中的版权/许可声明；本专题只引用许可文本与发布声明，未对许可作法律解释。
- 引用入口：[专题 README](../../../二进制/沙箱边界/WAMR运行时与WebAssembly沙箱边界/README.md)、[机制与源码拆解](../../../二进制/沙箱边界/WAMR运行时与WebAssembly沙箱边界/机制与源码拆解.md)、[检测映射](../../../二进制/沙箱边界/WAMR运行时与WebAssembly沙箱边界/检测映射.md)、[拆解注释索引](../../../二进制/沙箱边界/WAMR运行时与WebAssembly沙箱边界/拆解注释/README.md)、[上游原文 README](../../../二进制/沙箱边界/WAMR运行时与WebAssembly沙箱边界/上游原文/README.md) 与 [SHA256SUMS.txt](../../../二进制/沙箱边界/WAMR运行时与WebAssembly沙箱边界/上游原文/SHA256SUMS.txt)。

以下按四组列出全部 90 个已归档文件（路径相对 `wamr-2.4.6/`，字节与行数为归档实测值）：

**A 组：根目录、许可、版本、构建与安全文档（19 个，207,511 字节，4,283 行）**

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

**B 组：WASM 加载、校验、内存、解释器与原生接口（27 个，2,653,934 字节，75,378 行）**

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

**C 组：AOT、LLVM 编译与 Fast JIT 执行链（27 个，1,828,004 字节，53,348 行）**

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

**D 组：WASI/SSP、共享堆、线程网络与平台原语（17 个，455,049 字节，14,941 行）**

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

## 二、仅登记来源、未复制全文的来源

固定提交树 1,895 个 blob 中，本专题归档 90 个，其余 1,805 个路径仅登记未复制。未选路径按顶层目录计数如下：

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

`core` 下未选的 479 个再分为 `core/iwasm` 317 个、`core/shared` 159 个、`core/deps` 2 个与 `core/config.h` 1 个；`tests` 下未选的 670 个包含 `tests/unit` 201、`tests/regression` 164、`tests/standalone` 126、`tests/malformed` 52、`tests/fuzz` 40、`tests/benchmarks` 31、`tests/requirement-engineering` 28、`tests/wamr-test-suites` 25、`tests/wamr-compiler` 3；`samples` 未选 225 个分布在 26 个子目录与 1 个 README；`product-mini` 未选 96 个（`platforms` 89、`app-samples` 6、`README.md` 1）；`language-bindings` 未选 58 个（`python` 36、`go` 21、`rust` 1）；`doc` 未选 34 个（`pics` 16 与 18 篇其它文档）。

| 上游/内容 | 固定版本 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| 仓库中未选的 1,805 个路径：`tests/` 670（含 `malformed` 52、`fuzz` 40、`regression` 164、`unit` 201 等）；`core/` 其余 479（`core/iwasm` 317、`core/shared` 159、`core/deps` 2、`core/config.h` 1）；`samples/` 225；`test-tools/` 129；`product-mini/` 96；`language-bindings/` 58；`.github/` 38；`doc/` 其余 34；`wamr-sdk/` 19；`wamr-wasi-extensions/` 17；`build-scripts/` 其余 13；根目录其余 12；`wamr-compiler/` 7；`ci/` 5；`.devcontainer/` 2；`zephyr/` 1 | 标签 `WAMR-2.4.6` 固定提交下未选部分 | 本次静态机制拆解以 90 个文件为归档上限，主线聚焦加载/内存/解释器/原生接口、AOT/LLVM/Fast JIT、WASI/SSP/共享堆/线程与构建安全文档；测试、示例、平台移植、语言绑定、工具与扩展库属于外围或重复性内容 | 主文、检测映射与注释只按已归档调用点、头文件、文档与发布说明描述；`tests/malformed` 与 `tests/fuzz` 未归档，无法逐项核对畸形样本语料；`samples/` 与 `product-mini/` 未归档，无法核对具体嵌入示例与平台移植实现；`language-bindings/`、`test-tools/`、`wamr-sdk/`、`wamr-wasi-extensions/` 未核对 |
| 第三方工具链：CMake、wamrc/WAMR 编译器入口、LLVM 与 clang/gcc/MSVC、WASI SDK、平台 libc/系统调用接口、测试驱动、sanitizer、fuzzer、调试器与模拟器 | 未安装、未归档 | 属于第三方工具与开发环境，不在固定提交的源码归档内；本专题不安装不运行 | 只读取 `CMakeLists.txt`、`build-scripts/version.cmake`、`doc/build_wamr.md`、源码注释与发布说明的静态配置；未执行配置、编译、链接、测试、fuzz 或调试，工具版本、行为与许可全文未核对 |
| 子模块/外部依赖与 `ATTRIBUTIONS.md` 所列第三方组件：`core/deps` 2 个未选路径（空 `README.md` 与 `install_tensorflow.sh`）、llvm、wasm-c-api、wasmtime、uvwasi、asmjit、zydis 等 | 固定提交树中 `core/deps` 仅见 2 个普通文件，树扫描的 1,895 个 blob 中未见 `.gitmodules`；第三方组件未单独检出 | 第三方组件与外部依赖不在 90 文件归档内，且未检出子模块或依赖源码 | 只按 `ATTRIBUTIONS.md` L1-39、根 `LICENSE` 与源码调用点间接说明；第三方实现、版本差异与独立许可全文未逐行核对；如上游历史存在外部依赖，本次未检出也未归档 |
| Sigma/YARA/Suricata 检测规则、SIEM 查询与日志采集配置 | 无（未取得、未固定） | 检测规则与采集配置不属于固定归档的源码仓库；任务约束下只静态阅读并归档选定上游原文，不保存规则文件 | 仅在检测映射第 6 节以“查询与验证方向草稿”列出思路，明确未执行、未实测，不构成可部署规则；全文无代码围栏与规则字段 |
| 真实 WASM/AOT 模块、生产嵌入配置、真实业务日志、宿主服务与网络数据 | 未取得、未固定 | 不属于固定源码提交；本专题不启动进程、不安装包、不访问网络、不接触真实模块或用户数据 | 只在源码错误文本、异常消息、WASI errno、配置字段与检测映射中描述静态可见线索；运行态、平台差异与真实数据流未核对 |

## 三、取得方式与校验

- 来源固定为 GitHub 仓库 `bytecodealliance/wasm-micro-runtime` 标签 `WAMR-2.4.6` 指向的提交 `0fa421193212b3fb45c7f59ec53662cc2851fcc7`。取得方式为只读使用工作目录外已有的本地克隆 `sub_wamr` 核对标签与提交，未重新克隆、未从网络拉取新对象、未检出历史与其它分支、未修改 `sub_wamr` 或 `repo` 既有文件；取得与归档日期 2026-12-23。核对结果：`HEAD` 等于上述提交，标签 `WAMR-2.4.6` 为轻量标签并直接指向该提交；提交作者 `liang.he <liang.he@intel.com>`，提交者 `GitHub <noreply@github.com>`，作者与提交时间戳 `1794895391`（`2026-11-17T14:03:11+08:00`），提交主题 `bump version to 2.4.6 (#5210)`，提交正文为空。选定文件全部经 `git -C sub_wamr cat-file blob HEAD:<路径>` 从对象库读取原始字节，不经工作区换行转换，因此 3 个无末尾换行文件与所有原始字节保持一致。
- 归档目录 `上游原文/` 下的 `SHA256SUMS.txt` 列出 90 个内容文件的 SHA-256，路径相对 `上游原文/`（形如 `wamr-2.4.6/ATTRIBUTIONS.md`），每行以两个空格分隔 64 位小写十六进制 hash 与路径，按路径码点排序，UTF-8 无 BOM、LF 换行且末尾有换行；不包含 `上游原文/README.md` 与校验文件自身。`SHA256SUMS.txt` 共 90 行（10,203 字节），其自身 SHA-256 为 `777dbe339e94d27b996f126f0d9498287796b8ca5e05efdcb0222688bf22abca`，首行为 `b678717b5ed13844946754407d258727019b3731f44315886bb1c857ed18649c  wamr-2.4.6/ATTRIBUTIONS.md`，末行为 `1ad1f14b1616b5c099123264ab5e28acda3c6097317b814939089750c4d52753  wamr-2.4.6/doc/xip.md`。
- 生成后用 Python `hashlib.sha256` 重新计算并逐项比较，90 个文件全部一致，0 个不匹配；归档文件与源克隆固定提交对象逐字节一致；全部 90 个文件无 CR、非空、小于 5 MB、合法 UTF-8。全部原始字节按原样保留，其中 3 个文件无末尾换行（`core/iwasm/libraries/libc-wasi/libc_wasi_wrapper.h` 2,393 字节/63 行、`core/iwasm/libraries/shared-heap/shared_heap.cmake` 348 字节/8 行、`doc/memory_tune.md` 5,863 字节/35 行）。复验方法：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`（按相对 `上游原文/` 解析路径），或使用 Python 读取 `SHA256SUMS.txt` 逐行计算比对；校验清单自身时单独计算 `SHA256SUMS.txt` 的 SHA-256 并对照上文数值。
- 体量：共 90 个内容文件、5,144,498 字节、147,950 行；单文件最大 `core/iwasm/interpreter/wasm_loader.c`（642,009 字节、16,909 行），最小 `SECURITY.md`（268 字节、3 行），全部小于 5 MB。分组为 A 组 19 个 / 207,511 字节 / 4,283 行；B 组 27 个 / 2,653,934 字节 / 75,378 行；C 组 27 个 / 1,828,004 字节 / 53,348 行；D 组 17 个 / 455,049 字节 / 14,941 行。逐文件明细见 {link('上游原文/README.md', '上游原文/README.md')}。
- 归档中 33 个文件、共 124 处出现上游自带的占位注记、修正注记或待定短词，属于本专题自写文档的禁用语汇。为不在自写文档中复述字面量，类别码 `T` 表示原文占位注记词，`F` 表示原文修正注记词，`B` 表示原文待定短词，具体字面量见对应归档行；第四类中文占位记号 0 处。五篇注释的节选区间均已避开这些行，自写文档中也未引用原词，归档原文保持原样。逐文件逐行行号见第五节与 {link('上游原文/README.md', '上游原文/README.md')} 的“禁用语汇行号”表。
- 本专题共有 11 个自写 Markdown 文件（专题 README、机制与源码拆解、五篇逐段注释、拆解注释索引、检测映射、上游原文 README、本来源说明）。发布前自检脚本检查了 UTF-8 无 BOM、LF、末尾换行、零宽字符与禁用字面量为 0、代码围栏配对，机制主文 16 个二级章节、非代码块汉字 11,217 字，五篇注释节选数（26、28、26、28、28，各篇在 15～28 处范围内，合计 136 处、覆盖 39 个不同归档文件）及导语“节选 N 处”、三级编号连续、标记行紧接围栏、围栏逐行与归档闭区间一致、围栏后空行再讲解，检测映射 7 个二级章节与 C1～C9、声明句位置、禁用字段为 0，来源说明 5 个二级章节，剥离代码块后的本地相对链接全部指向仓库内真实文件，以及 `SHA256SUMS.txt` 与归档 90 文件逐项复算、归档与 `git cat-file blob HEAD:<路径>` 逐字节一致；最终自检结果以 `wamr_validate.py` 的 0 错误输出为准。临时克隆、统计 JSON 与构建/自检脚本保存在仓库外的会话工作目录（`sub_wamr/`、`wamr_*.py`、`wamr_*.json` 等），不在知识库正文中建立链接。

## 四、未执行声明

- 未安装、未编译、未启动、未执行 WAMR、iwasm、wamrc、wamr-compiler、CMake、LLVM、clang、gcc、MSVC、WASI SDK、WASI/SSP 运行时、Fast JIT、LLVM JIT、测试驱动、sanitizer、fuzzer、调试器、模拟器或任何依赖、工具链、本地服务与检测查询；未构建任何字节码、AOT、JIT、Fast JIT、多模块、共享堆、WASI 线程配置。
- 未实际加载、校验、实例化或执行任何 WASM 模块或 AOT 模块；未运行 `wasm_runtime_load_ex`、`wasm_runtime_instantiate`、`wasm_runtime_call_wasm`、`wasm_func_call`、`wasm_runtime_module_malloc`、`wasm_enlarge_memory` 等接口；未执行任何内存访存、扩页、表调用、原生函数调用、WASI 文件/目录/环境/套接字请求；未触发任何异常、trap、超时或指令计量；未构造或复现任何畸形模块、边界输入、越界偏移或 `RELEASE_NOTES.md` 中列出的修复项。
- 未执行检测映射中的任何查询方向、隔离验证设计、行为链观测、宿主系统调用追踪或网络探测；检测映射第 6 节仅为文字草稿，不是可部署的 Sigma、YARA、Suricata 或 SIEM 规则；所有观测指标与验证步骤均为未执行、未实测。
- 所有“默认值”“加载错误文本”“段顺序约束”“地址校验与扩页边界”“异常/陷阱模型”“Native 签名解析”“WASI 权限与路径/网络限制”“线程入口签名”“构建开关与安全声明”结论均来自固定提交源码文本、官方文档、构建元数据与发布说明的静态阅读；运行时行为、平台差异、硬件边界陷阱、LLVM/Fast JIT 代码生成、依赖内部实现、日志实际输出与部署环境影响未实测，全部结论未执行、未实测。

## 五、已知缺口

- **未归档文件造成的缺口**：未选的 1,805 个路径未复制、未逐文件核对。其中 `tests/` 670 个（`tests/malformed` 52、`tests/fuzz` 40、`tests/regression` 164、`tests/unit` 201、`tests/standalone` 126 等）未归档，无法用畸形模块或 fuzz 语料对照加载器与解释器边界；`samples/` 225 个（含 `wasm-c-api` 35、`socket-api` 17、`shared-heap` 8、`multi-module` 9、`wasi-threads` 6 等）未归档，嵌入示例与 WASI 用法不能逐项核对；`product-mini/` 96 个（平台 89、应用示例 6）与 `zephyr/` 1 个未归档，平台移植与最小运行时配置未核对；`language-bindings/` 58 个、`test-tools/` 129 个、`wamr-sdk/` 19 个、`wamr-wasi-extensions/` 17 个、`build-scripts/` 其余 13 个、`doc/` 其余 34 个、`core/` 其余 479 个（`core/iwasm` 317、`core/shared` 159、`core/deps` 2、`core/config.h` 1）、根目录 12 个、`.github/` 38 个、`ci/` 5 个、`wamr-compiler/` 7 个与 `.devcontainer/` 2 个未归档，相关工具、生成脚本、平台封装、扩展接口与文档细节只能按已归档调用点间接说明。
- **子模块与第三方组件缺口**：固定提交树扫描的 1,895 个 blob 中未见 `.gitmodules` 文件，`core/deps` 仅见 2 个未选普通文件（空 `README.md` 与 `install_tensorflow.sh`）；若上游存在外部依赖或第三方构建产物，本次未检出也未归档。工具链（CMake、wamrc、LLVM、Clang/GCC/MSVC、WASI SDK、平台 libc）未安装，`ATTRIBUTIONS.md` 所列 llvm、wasm-c-api、wasmtime、uvwasi、asmjit、zydis 等第三方组件未随归档复制，第三方内部实现、版本差异与独立许可全文只能通过 `ATTRIBUTIONS.md` 与调用点间接了解。
- **禁用语汇行号**：归档 90 个文件中有 33 个文件、124 处出现上游自带的禁用语汇类别，其余 57 个文件为 0 处；第四类中文占位记号 0 处。类别码 `T`=原文占位注记词、`F`=原文修正注记词、`B`=原文待定短词，具体字面量见对应归档行；以下逐文件逐行列出行号，归档原文保持原样，五篇注释节选区间与全部自写文档均未出现这些字面量：
  - `core/iwasm/aot/aot_loader.c`：L417:T、L828:T、L830:T、L1476:T、L1541:T、L1885:T、L2001:T、L2032:T、L2811:T、L3010:T、L3961:T
  - `core/iwasm/aot/aot_runtime.c`：L861:T、L1111:T、L2998:T、L3076:T、L3136:T、L3203:T、L3646:T、L4387:T、L4696:T
  - `core/iwasm/aot/aot_runtime.h`：L309:T
  - `core/iwasm/common/wasm_c_api.c`：L2822:T、L3519:T、L3934:T、L4150:T、L4158:T
  - `core/iwasm/common/wasm_native.c`：L103:T
  - `core/iwasm/common/wasm_runtime_common.c`：L135:T、L342:T、L1502:T、L2327:T、L4905:T、L6101:T、L7030:T、L7040:T
  - `core/iwasm/compilation/aot_compiler.c`：L907:T、L987:T、L1551:T、L4038:T
  - `core/iwasm/compilation/aot_emit_aot_file.c`：L1621:T、L1623:T、L1776:T、L1998:T、L3211:T、L3217:T、L4433:T、L4438:T
  - `core/iwasm/compilation/aot_emit_function.c`：L2521:T、L3033:T
  - `core/iwasm/compilation/aot_emit_memory.c`：L788:T、L888:T、L1432:T、L1634:T、L1701:T
  - `core/iwasm/compilation/aot_llvm.c`：L2395:T、L3296:T
  - `core/iwasm/fast-jit/cg/x86-64/jit_codegen_x86_64.cpp`：L706:T、L710:T、L5531:T、L5902:T、L7861:T、L7867:T
  - `core/iwasm/fast-jit/fe/jit_emit_memory.c`：L605:T
  - `core/iwasm/fast-jit/jit_frontend.c`：L207:T、L224:T、L1457:T
  - `core/iwasm/fast-jit/jit_ir.c`：L537:T
  - `core/iwasm/include/wasm_c_api.h`：L87:T、L192:T、L541:T
  - `core/iwasm/include/wasm_export.h`：L255:B、L256:B、L257:B、L278:T
  - `core/iwasm/interpreter/wasm.h`：L657:T、L996:T
  - `core/iwasm/interpreter/wasm_interp_classic.c`：L1644:T、L3031:T、L5787:T、L5815:T、L5930:T
  - `core/iwasm/interpreter/wasm_interp_fast.c`：L1391:T、L1577:T、L2431:T、L3686:T、L3993:T、L6001:T
  - `core/iwasm/interpreter/wasm_loader.c`：L43:T、L2526:T、L3382:T、L4494:T、L5531:T、L5533:T、L15882:T
  - `core/iwasm/interpreter/wasm_mini_loader.c`：L33:T、L782:T、L2235:T、L2237:T、L3881:T、L4165:T、L7176:T、L8437:T
  - `core/iwasm/interpreter/wasm_opcode.h`：L318:T、L320:T
  - `core/iwasm/interpreter/wasm_runtime.c`：L1155:T、L2068:T、L3316:T、L3800:T、L3865:T、L3919:T、L3976:T
  - `core/iwasm/interpreter/wasm_runtime.h`：L155:T
  - `core/iwasm/libraries/lib-pthread/lib_pthread_wrapper.c`：L1202:T
  - `core/iwasm/libraries/lib-socket/inc/wasi_socket_ext.h`：L1014:T
  - `core/iwasm/libraries/lib-socket/src/wasi/wasi_socket_ext.c`：L513:T
  - `core/iwasm/libraries/lib-wasi-threads/lib_wasi_threads_wrapper.c`：L78:T
  - `core/iwasm/libraries/libc-builtin/libc_builtin_wrapper.c`：L168:F
  - `core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/src/posix.c`：L38:T、L2136:T、L2748:T
  - `core/shared/mem-alloc/ems/ems_gc.c`：L337:T、L452:T、L464:T
  - `core/shared/platform/common/posix/posix_file.c`：L610:T
  - 其余 57 个归档文件：0 处（完整逐文件表含 0 处文件见 {link('上游原文/README.md', '上游原文/README.md')}）。
- **字节、换行与编码缺口**：归档 90 个文件均为合法 UTF-8，非 UTF-8 文件 0 个；固定提交全树中另有 295 个非 UTF-8 文件未选入归档，不能在 UTF-8 文本注释中引用。归档中有 3 个文件末尾没有换行：`core/iwasm/libraries/libc-wasi/libc_wasi_wrapper.h`（2,393 字节、63 行）、`core/iwasm/libraries/shared-heap/shared_heap.cmake`（348 字节、8 行）、`doc/memory_tune.md`（5,863 字节、35 行），原始字节未补换行，行数按 Python `splitlines()` 口径统计，不得概括为所有归档文件均有末尾换行。
- **版本与发布声明缺口**：本专题只固定一个提交 `0fa421193212b3fb45c7f59ec53662cc2851fcc7`（版本声明 2.4.6），轻量标签 `WAMR-2.4.6` 没有独立标签对象与签名，未检出历史、未与其他版本做源码差异、未访问任何漏洞公告或外部链接；`RELEASE_NOTES.md` L1-17 列出的 2.4.6 修复项（libc-wasi 悬空 DIR 句柄、libc-builtin `strtol`/`strtoul` 越界写、`realloc` guest 指针、wasi_thread_start/pthread_create/pthread_key_create 入口签名校验、module_malloc 偏移检查、libc-wasi iovec/socket 地址双重读取、fd_renumber 双重递减、加载器常量表达式崩溃、AOT 常量折叠与批量内存边界整数溢出）只作为修复位置线索，未复现旧版本行为或验证修复效果；`SECURITY.md`、`doc/security_need_to_know.md`、`doc/security_issue_runbook.md` 与 `doc/build_wamr.md` 中的支持范围、响应目标与构建声明均为上游文本，未在本地验证。
- **源码层面的静态边界与待验证差异**：`wasi_ssp_sock_connect`（`posix.c` L2572-2603）静态请求 `__WASI_RIGHT_SOCK_BIND` 而不是 `__WASI_RIGHT_SOCK_CONNECT`，仅作为权限审计线索，未验证可利用性或实际影响；`aot_validator.c` L1-45 仅校验内存信息并拒绝导入内存，不能假设存在完整机器码验证；Fast JIT 代码缓存以 RWX 映射（`jit_codecache.c` L14-34），属于设计行为而非恶意指标；LLVM 编译在 memory64 下强制打开软件边界检查（`aot_llvm.c` L3300-3310）；`WAMR_BUILD_SHRUNK_MEMORY` 可能改变标准预期行为（`doc/memory_tune.md` L35）；JIT、Fast JIT、多模块、共享堆、线程与指令计量在默认构建中并非全部启用，相关观测点在默认部署可能不可达；硬件边界陷阱、信号处理、平台差异与运行时日志输出未验证。以上差异均来自固定提交静态阅读，未安装、未编译、未执行、未实测，不能替代隔离环境中的运行与边界验证。
