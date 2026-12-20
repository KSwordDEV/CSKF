# LLVM 20.1.8：ELF 头、LLDB、AddressSanitizer 与 libFuzzer

本条选定 LLVM Project 的源码标签 llvmorg-20.1.8：https://github.com/llvm/llvm-project/tree/llvmorg-20.1.8 。本批只保存原创短卡和来源定位，未保存文档原页、源码原件或编译产物。

已核对固定标签 LICENSE.TXT 中的声明：The LLVM Project is under the Apache License v2.0 with LLVM Exceptions，许可登记为 Apache-2.0 WITH LLVM-exception。以后归档或改编原文，须保留版权、许可、适用 NOTICE 和修改说明。许可地址为 https://raw.githubusercontent.com/llvm/llvm-project/llvmorg-20.1.8/LICENSE.TXT 。

选定范围仅为 LICENSE.TXT、llvm/include/llvm/BinaryFormat/ELF.h、clang/docs/AddressSanitizer.rst、llvm/docs/LibFuzzer.rst、lldb/docs/use/tutorial.rst，不含其他子项目、third-party/**、**/test/**、**/*.a、**/*.so、**/*.exe，以及密码分析和保护机制绕过研究。原创 C++ 示例限定 Linux x86-64、Clang/LLDB 20.1.8 和同版 compiler-rt；iOS 权限示例独立于此宿主工具链。

2026-12-20 的核对记录显示，上述五个 raw.githubusercontent.com/llvm/llvm-project/llvmorg-20.1.8/ 下的路径均返回 200。ELF.h 的 ELF identification index、Elf32_Ehdr/Elf64_Ehdr、Object file classes/byte orderings 定义了 EI_CLASS=4、EI_DATA=5、ELFCLASS32=1、ELFCLASS64=2、ELFDATA2LSB=1、ELFDATA2MSB=2。AddressSanitizer.rst 的 Usage、Symbolizing the Reports 解释编译链接插桩、帧指针和符号化。

LibFuzzer.rst 的 Fuzz Target、Options 定义了 LLVMFuzzerTestOneInput、-runs、-max_len、-timeout、-rss_limit_mb。该次核对的在线手册位于 https://llvm.org/docs/LibFuzzer.html ，旧地址 clang.llvm.org/docs/LibFuzzer.html 返回 404，不应继续使用。LLDB tutorial.rst 的 Examining Thread State、Examining Stack Frame State 列出 thread list、thread backtrace all、frame variable；固定标签路径仍用于复查。

