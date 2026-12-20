# CTF 基础：CTF Wiki 原文章节

这里收录 CTF Wiki 的 140 篇中文完整章节，按主题重排；不包含整个站点。代码围栏保持上游原样。补齐直接引用的外部附件后，3 篇文章的 4 个源码链接改为本地，并保留原始外链回退；其他正文未改。

建议先学处理器架构与可执行文件，再看用户态内存、内核和虚拟化；Web、逆向工具和文件取证可按兴趣单独学习。内存实验部分应先读原理与环境章节，再读具体案例。

版本提醒：本批包含 Python 2、旧 glibc、旧 PHP 和特定版本 Linux / V8 的案例。原文已有版本条件继续保留；不能把旧版行为直接当作当前生产环境结论。仅归档资料，未执行示例或探测目标。

[来源与许可](../../知识库/参考资料/来源说明/CTF-Wiki/来源与许可.md) · [章节对照](../../知识库/参考资料/来源说明/CTF-Wiki/章节对照.md) · [缺图与未归档附件](../../知识库/参考资料/来源说明/CTF-Wiki/缺图与未归档附件.md)

外链附件已补到 29 张原图和 7 份源码：4 份源码许可明确，见[外链附件](../../知识库/参考资料/附件/CTF-Wiki外链附件/README.md)；29 张图及另 3 份源码只在本机 `本地阅读/README.md` 使用，不公开分发。仍有 4 张原图未取得，实际 HTTP 状态列在缺图表中。本地离线视图不另计教程篇数。

**许可：CTF Wiki contributors，CC BY-NC-SA 4.0，含非商业限制；本批第三方材料不适用本库 MIT。**

## 课程顺序

### 1. 处理器架构/ARM

- [ARM](../../知识库/二进制/处理器架构/CTF-Wiki/ARM/入门.md)

### 2. 处理器架构/MIPS

- [MIPS](../../知识库/二进制/处理器架构/CTF-Wiki/MIPS/入门.md)

### 3. 处理器架构/RISC-V

- [Risc-V](../../知识库/二进制/处理器架构/CTF-Wiki/RISC-V/入门.md)

### 4. 可执行文件/ELF/结构

- [ELF 文件](../../知识库/二进制/可执行文件/CTF-Wiki/ELF/结构/ELF文件基础.md)
- [Sections](../../知识库/二进制/可执行文件/CTF-Wiki/ELF/结构/节区概览.md)
- [Code Section](../../知识库/二进制/可执行文件/CTF-Wiki/ELF/结构/代码节.md)
- [.symtab: Symbol Table](../../知识库/二进制/可执行文件/CTF-Wiki/ELF/结构/符号表.md)
- [String Sections](../../知识库/二进制/可执行文件/CTF-Wiki/ELF/结构/字符串节.md)
- [Dynamic Sections](../../知识库/二进制/可执行文件/CTF-Wiki/ELF/结构/动态链接相关节.md)
- [Misc Sections](../../知识库/二进制/可执行文件/CTF-Wiki/ELF/结构/其他节.md)

### 5. 可执行文件/ELF/链接

- [程序链接](../../知识库/二进制/可执行文件/CTF-Wiki/ELF/链接/程序链接.md)
- [Symbol Resolution](../../知识库/二进制/可执行文件/CTF-Wiki/ELF/链接/符号解析.md)

### 6. 可执行文件/ELF

- [程序执行流程](../../知识库/二进制/可执行文件/CTF-Wiki/ELF/程序执行流程.md)
- [程序加载](../../知识库/二进制/可执行文件/CTF-Wiki/ELF/程序加载.md)

### 7. 可执行文件/PE

- [PE 文件格式](../../知识库/二进制/可执行文件/CTF-Wiki/PE/PE文件格式.md)
- [导入表](../../知识库/二进制/可执行文件/CTF-Wiki/PE/导入表.md)
- [导出表](../../知识库/二进制/可执行文件/CTF-Wiki/PE/导出表.md)
- [基址重定位表](../../知识库/二进制/可执行文件/CTF-Wiki/PE/基址重定位表.md)

### 8. 系统与内存/Linux/用户态

- [简介](../../知识库/二进制/Linux用户态/CTF-Wiki/环境与工具.md)

### 9. 系统与内存/Linux/用户态/栈内存/x86

- [栈介绍](../../知识库/二进制/栈内存/CTF-Wiki/x86/栈介绍.md)
- [栈溢出原理](../../知识库/二进制/栈内存/CTF-Wiki/x86/栈溢出原理.md)
- [基本 ROP](../../知识库/二进制/栈内存/CTF-Wiki/x86/基本ROP.md)
- [中级ROP](../../知识库/二进制/栈内存/CTF-Wiki/x86/中级ROP.md)
- [花式栈溢出技巧](../../知识库/二进制/栈内存/CTF-Wiki/x86/栈溢出进阶技巧.md)

### 10. 系统与内存/Linux/用户态/栈内存/x86/进阶ROP

- [SROP](../../知识库/二进制/栈内存/CTF-Wiki/x86/进阶ROP/SROP.md)
- [ret2VDSO](../../知识库/二进制/栈内存/CTF-Wiki/x86/进阶ROP/ret2VDSO.md)
- [ret2dlresolve](../../知识库/二进制/栈内存/CTF-Wiki/x86/进阶ROP/ret2dlresolve.md)

### 11. 系统与内存/Linux/用户态/栈内存/ARM

- [Arm ROP](../../知识库/二进制/栈内存/CTF-Wiki/ARM/ROP.md)

### 12. 系统与内存/Linux/用户态/栈内存/MIPS

- [mips - ROP](../../知识库/二进制/栈内存/CTF-Wiki/MIPS/ROP.md)

### 13. 系统与内存/Linux/用户态/格式化字符串

- [原理介绍](../../知识库/二进制/格式化字符串/CTF-Wiki/格式化字符串原理.md)
- [利用](../../知识库/二进制/格式化字符串/CTF-Wiki/格式化字符串实验方法.md)
- [例子](../../知识库/二进制/格式化字符串/CTF-Wiki/格式化字符串实例.md)

### 14. 系统与内存/Linux/用户态/整数溢出

- [整数溢出](../../知识库/二进制/整数溢出/CTF-Wiki/入门.md)

### 15. 系统与内存/Linux/用户态/堆内存/ptmalloc2

- [堆利用](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/入门.md)
- [堆概述](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/堆概述.md)
- [堆相关数据结构](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/堆数据结构.md)
- [堆中的检查](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/堆检查机制.md)
- [堆溢出](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/堆溢出原理.md)
- [Chunk Extend and Overlapping](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/堆块扩展与重叠.md)
- [堆中的 Off-By-One](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/堆中的OffByOne.md)
- [Use After Free](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/释放后使用.md)
- [通过堆进行信息泄漏](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/堆地址泄漏.md)
- [Fastbin Attack](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/Fastbin机制与实验.md)
- [House Of Einherjar](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/HouseOfEinherjar.md)
- [House Of Force](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/HouseOfForce.md)
- [House of Lore](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/HouseOfLore.md)
- [House of Orange](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/HouseOfOrange.md)
- [House of Pig](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/HouseOfPig.md)
- [House of Rabbit](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/HouseOfRabbit.md)
- [House of Roman](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/HouseOfRoman.md)
- [Large Bin Attack](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/LargeBin机制与实验.md)
- [tcache makes heap exploitation easy again](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/Tcache机制与实验.md)
- [Unlink](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/Unlink机制.md)
- [Unsorted Bin Attack](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/UnsortedBin机制与实验.md)

### 16. 系统与内存/Linux/用户态/堆内存/ptmalloc2/分配器实现

- [基础操作](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/分配器实现/基础操作.md)
- [malloc_state 相关函数](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/分配器实现/malloc_state相关函数.md)
- [申请内存块](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/分配器实现/申请内存块.md)
- [释放内存块](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/分配器实现/释放内存块.md)
- [tcache](../../知识库/二进制/堆内存/CTF-Wiki/ptmalloc2/分配器实现/Tcache实现.md)

### 17. 系统与内存/Linux/用户态/文件流结构

- [FILE结构](../../知识库/二进制/Linux用户态/CTF-Wiki/文件流结构/入门.md)
- [FSOP](../../知识库/二进制/Linux用户态/CTF-Wiki/文件流结构/FSOP.md)
- [glibc 2.24下 IO_FILE 的利用](../../知识库/二进制/Linux用户态/CTF-Wiki/文件流结构/glibc2.24文件流实验.md)
- [伪造vtable劫持程序流程](../../知识库/二进制/Linux用户态/CTF-Wiki/文件流结构/虚函数表与控制流.md)

### 18. 系统与内存/Linux/用户态/条件竞争

- [Race Condition](../../知识库/二进制/Linux用户态/CTF-Wiki/条件竞争/入门.md)
- [题目](../../知识库/二进制/Linux用户态/CTF-Wiki/条件竞争/题目实例.md)

### 19. 系统与内存/Linux/用户态/地址定位

- [shell 获取小结](../../知识库/二进制/Linux用户态/CTF-Wiki/地址定位/控制流与Shell.md)
- [获取地址](../../知识库/二进制/Linux用户态/CTF-Wiki/地址定位/获取地址.md)

### 20. 系统与内存/Linux/用户态/保护机制

- [Canary](../../知识库/二进制/内存保护/CTF-Wiki/栈Canary机制与实验.md)

### 21. 系统与内存/Linux/内核态

- [基础知识](../../知识库/二进制/Linux内核安全/CTF-Wiki/基础知识.md)

### 22. 系统与内存/Linux/内核态/环境构建

- [内核源码下载与编译](../../知识库/二进制/Linux内核安全/CTF-Wiki/环境构建/内核下载与编译.md)
- [编写一个 Loadable Kernel Module](../../知识库/二进制/Linux内核安全/CTF-Wiki/环境构建/编写内核模块.md)
- [搭建内核运行环境](../../知识库/二进制/Linux内核安全/CTF-Wiki/环境构建/搭建内核运行环境.md)
- [System.map](../../知识库/二进制/Linux内核安全/CTF-Wiki/环境构建/System.map符号文件.md)

### 23. 系统与内存/Linux/内核态/权限与影响/权限提升

- [Change Others](../../知识库/二进制/Linux内核安全/CTF-Wiki/权限与影响/权限提升/其他进程权限修改.md)
- [Change Self](../../知识库/二进制/Linux内核安全/CTF-Wiki/权限与影响/权限提升/当前进程权限修改.md)

### 24. 系统与内存/Linux/内核态/保护机制/访问控制

- [信息泄漏](../../知识库/二进制/Linux内核安全/CTF-Wiki/保护机制/访问控制/信息泄漏防护.md)

### 25. 系统与内存/Linux/内核态/保护机制/检测

- [Kernel Stack Canary](../../知识库/二进制/Linux内核安全/CTF-Wiki/保护机制/检测/内核栈Canary.md)

### 26. 系统与内存/Linux/内核态/保护机制/随机化

- [FGKASLR](../../知识库/二进制/Linux内核安全/CTF-Wiki/保护机制/随机化/FGKASLR.md)

### 27. 系统与内存/Linux/内核态/保护机制/隔离/用户与内核

- [KPTI - Kernel Page Table Isolation](../../知识库/二进制/Linux内核安全/CTF-Wiki/保护机制/隔离/用户与内核/KPTI页表隔离.md)
- [用户代码不可执行](../../知识库/二进制/Linux内核安全/CTF-Wiki/保护机制/隔离/用户与内核/用户代码不可执行.md)
- [用户数据不可访问](../../知识库/二进制/Linux内核安全/CTF-Wiki/保护机制/隔离/用户与内核/用户数据不可访问.md)

### 28. 系统与内存/Linux/内核态/保护机制/隔离/内核内部

- [内部隔离](../../知识库/二进制/Linux内核安全/CTF-Wiki/保护机制/隔离/内核内部/堆块隔离.md)

### 29. 系统与内存/Linux/内核态/实验机制/堆内存

- [内核堆概述](../../知识库/二进制/Linux内核安全/CTF-Wiki/实验机制/堆内存/内核堆概述.md)

### 30. 系统与内存/Linux/内核态/实验机制/堆内存/SLUB分配器

- [简介](../../知识库/二进制/Linux内核安全/CTF-Wiki/实验机制/堆内存/SLUB分配器/入门.md)
- [kernel UAF](../../知识库/二进制/Linux内核安全/CTF-Wiki/实验机制/堆内存/SLUB分配器/内核UAF.md)
- [Heap Spray](../../知识库/二进制/Linux内核安全/CTF-Wiki/实验机制/堆内存/SLUB分配器/堆喷射机制.md)
- [freelist 劫持](../../知识库/二进制/Linux内核安全/CTF-Wiki/实验机制/堆内存/SLUB分配器/空闲链表机制与实验.md)

### 31. 系统与内存/Linux/内核态/实验机制/堆内存/Buddy分配器

- [Cross-Cache UAF](../../知识库/二进制/Linux内核安全/CTF-Wiki/实验机制/堆内存/Buddy分配器/跨缓存UAF.md)
- [Cross-Cache Overflow & Page-level Heap Fengshui](../../知识库/二进制/Linux内核安全/CTF-Wiki/实验机制/堆内存/Buddy分配器/跨缓存溢出与页布局.md)
- [Page-level UAF](../../知识库/二进制/Linux内核安全/CTF-Wiki/实验机制/堆内存/Buddy分配器/页级UAF.md)

### 32. 系统与内存/Linux/内核态/实验机制/条件竞争

- [Double Fetch](../../知识库/二进制/Linux内核安全/CTF-Wiki/实验机制/条件竞争/DoubleFetch机制.md)
- [用 userfaultfd 创造条件竞争](../../知识库/二进制/Linux内核安全/CTF-Wiki/实验机制/条件竞争/userfaultfd与条件竞争.md)

### 33. 系统与内存/Linux/内核态/实验机制

- [简介](../../知识库/二进制/Linux内核安全/CTF-Wiki/实验机制/入门.md)

### 34. 系统与内存/Linux/内核态/实验机制/ROP

- [Kernel ROP with KPTI bypass](../../知识库/二进制/Linux内核安全/CTF-Wiki/实验机制/ROP/KPTI与ROP实验.md)
- [Kernel ROP](../../知识库/二进制/Linux内核安全/CTF-Wiki/实验机制/ROP/ROP.md)
- [bypass-smep （已过时）](../../知识库/二进制/Linux内核安全/CTF-Wiki/实验机制/ROP/SMEP机制与ROP实验.md)
- [ret2dir](../../知识库/二进制/Linux内核安全/CTF-Wiki/实验机制/ROP/ret2dir.md)
- [利用 pt\_regs 构造通用内核 ROP](../../知识库/二进制/Linux内核安全/CTF-Wiki/实验机制/ROP/ret2ptregs.md)
- [ret2usr（已过时）](../../知识库/二进制/Linux内核安全/CTF-Wiki/实验机制/ROP/ret2usr.md)

### 35. 系统与内存/Linux/内核态/实验机制/安全调试

- [利用 QEMU Monitor 读取 flag](../../知识库/二进制/Linux内核安全/CTF-Wiki/实验机制/安全调试/QEMU监视器辅助调试.md)

### 36. 系统与内存/虚拟化/基础机制

- [虚拟化技术简介](../../知识库/云与容器/虚拟化安全/CTF-Wiki/基础机制/基础知识.md)
- [CPU 虚拟化](../../知识库/云与容器/虚拟化安全/CTF-Wiki/基础机制/CPU虚拟化.md)
- [内存虚拟化](../../知识库/云与容器/虚拟化安全/CTF-Wiki/基础机制/内存虚拟化.md)
- [IO 虚拟化](../../知识库/云与容器/虚拟化安全/CTF-Wiki/基础机制/IO虚拟化.md)

### 37. 系统与内存/虚拟化/QEMU/环境构建

- [QEMU 下载与编译](../../知识库/云与容器/虚拟化安全/CTF-Wiki/QEMU/环境构建/下载与编译.md)
- [编写 QEMU 模拟设备](../../知识库/云与容器/虚拟化安全/CTF-Wiki/QEMU/环境构建/编写模拟设备.md)

### 38. 系统与内存/虚拟化/QEMU/基础机制

- [QEMU 内存管理](../../知识库/云与容器/虚拟化安全/CTF-Wiki/QEMU/基础机制/内存管理.md)
- [QEMU 设备模拟](../../知识库/云与容器/虚拟化安全/CTF-Wiki/QEMU/基础机制/设备模拟.md)

### 39. 系统与内存/虚拟化/QEMU/实验机制

- [QEMU 逃逸入门](../../知识库/云与容器/虚拟化安全/CTF-Wiki/QEMU/实验机制/QEMU逃逸入门.md)

### 40. 系统与内存/浏览器/Chromium

- [Chromium](../../知识库/二进制/浏览器内存安全/CTF-Wiki/Chromium/入门.md)

### 41. 系统与内存/浏览器/Chromium/JavaScript引擎

- [V8 Engine Intro](../../知识库/二进制/浏览器内存安全/CTF-Wiki/Chromium/JavaScript引擎/V8引擎入门.md)
- [V8 Design History](../../知识库/二进制/浏览器内存安全/CTF-Wiki/Chromium/JavaScript引擎/V8设计历史.md)
- [Ignition Interpreter](../../知识库/二进制/浏览器内存安全/CTF-Wiki/Chromium/JavaScript引擎/Ignition解释器.md)
- [TurboFan JIT Compiler](../../知识库/二进制/浏览器内存安全/CTF-Wiki/Chromium/JavaScript引擎/TurboFan编译器.md)
- [Mutable Heap Numbers](../../知识库/二进制/浏览器内存安全/CTF-Wiki/Chromium/JavaScript引擎/MutableHeapNumber机制.md)

### 42. 系统与内存/Windows/用户态/栈内存

- [栈溢出原理](../../知识库/二进制/Windows内存安全/CTF-Wiki/用户态/栈内存/栈溢出原理.md)
- [ret2dll利用](../../知识库/二进制/Windows内存安全/CTF-Wiki/用户态/栈内存/ret2dll.md)
- [执行 Shellcode](../../知识库/二进制/Windows内存安全/CTF-Wiki/用户态/栈内存/栈内Shellcode实验.md)

### 43. 系统与内存/沙箱/Python

- [Python 沙盒](../../知识库/二进制/沙箱边界/CTF-Wiki/Python/Python沙箱逃逸.md)

### 44. 系统与内存/沙箱/Seccomp

- [C 沙盒逃逸](../../知识库/二进制/沙箱边界/CTF-Wiki/Seccomp/Seccomp沙箱分析.md)

### 45. 逆向分析/工具/静态分析

- [IDA Pro](../../知识库/二进制/逆向分析/CTF-Wiki/工具/静态分析/IDA.md)

### 46. 逆向分析/工具/模拟执行

- [Unicorn Engine](../../知识库/二进制/逆向分析/CTF-Wiki/工具/模拟执行/Unicorn.md)
- [angr](../../知识库/二进制/逆向分析/CTF-Wiki/工具/模拟执行/angr.md)

### 47. 逆向分析/迷宫

- [迷宫问题](../../知识库/二进制/逆向分析/CTF-Wiki/迷宫/迷宫问题.md)

### 48. Web安全

- [Web 简介](../../知识库/参考资料/来源说明/CTF-Wiki/Web安全/入门.md)
- [CSRF](../../知识库/Web安全/CSRF防护/CTF-Wiki-CSRF.md)
- [SSRF](../../知识库/参考资料/来源说明/CTF-Wiki/Web安全/SSRF.md)

### 49. Web安全/PHP

- [PHP 代码审计](../../知识库/Web安全/代码审计/CTF-Wiki-PHP/PHP代码审计.md)

### 50. 文件与流量取证/编码

- [计算机相关的编码](../../知识库/数字取证/文件与内存/CTF-Wiki/编码/计算机编码.md)

### 51. 文件与流量取证/图片格式

- [图片分析简介](../../知识库/数字取证/文件与内存/CTF-Wiki/图片格式/入门.md)
- [GIF](../../知识库/数字取证/文件与内存/CTF-Wiki/图片格式/GIF格式.md)
- [PNG](../../知识库/数字取证/文件与内存/CTF-Wiki/图片格式/PNG格式.md)

### 52. 文件与流量取证/磁盘与内存

- [磁盘内存分析](../../知识库/数字取证/文件与内存/CTF-Wiki/磁盘与内存/入门.md)
- [题目](../../知识库/数字取证/文件与内存/CTF-Wiki/磁盘与内存/题目实例.md)

### 53. 文件与流量取证/流量

- [流量包分析简介](../../知识库/网络流量/流量取证/CTF-Wiki/入门.md)
- [PCAP 文件修复](../../知识库/网络流量/流量取证/CTF-Wiki/PCAP文件修复.md)

### 54. 文件与流量取证/流量/协议

- [HTTP](../../知识库/网络流量/流量取证/CTF-Wiki/协议/HTTP.md)
- [DNS](../../知识库/网络流量/流量取证/CTF-Wiki/协议/DNS.md)
- [USB](../../知识库/网络流量/流量取证/CTF-Wiki/协议/USB.md)
- [Wireshark](../../知识库/网络流量/流量取证/CTF-Wiki/协议/Wireshark.md)

