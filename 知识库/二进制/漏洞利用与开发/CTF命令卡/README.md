# CTF 与二进制利用工具链命令卡

本目录对应 RED-HANDOFF 第三十节的命令卡任务 R-CTF-02..07、10、11、14、16..21，聚焦 CTF 与二进制分析中可复现的本地工具命令、参数边界和失败判读。命令在隔离环境中用自建小样本实测；未安装或无法在本机验证的第三方工具在对应卡片中明确标注为文档核对。

## 目录

| 编号 | 命令卡 | 主题 |
| --- | --- | --- |
| R-CTF-02 | [pwndbg与gef.md](pwndbg与gef.md) | 加载 GDB 插件、保护检查、内存映射、GOT 与字符串搜索 |
| R-CTF-03 | [ROPgadget.md](ROPgadget.md) | ROPgadget/ropper 查找 gadget、字符串、坏字节与自动链 |
| R-CTF-04 | [libc匹配.md](libc匹配.md) | one_gadget、LibcSearcher、符号偏移与 libc 版本匹配 |
| R-CTF-05 | [seccomp.md](seccomp.md) | seccomp-tools 反汇编、strace 观察与 allowlist 解释 |
| R-CTF-06 | [patchelf与pwninit.md](patchelf与pwninit.md) | patchelf 修改解释器/RPATH、pwninit 准备运行环境 |
| [跨架构.md](跨架构.md) | R-CTF-07 | qemu-user 运行/`-L` sysroot、`-g` GDB stub 附加、`set architecture` 与断点流程、交叉链接 |
| R-CTF-10 | [radare2.md](radare2.md) | radare2/rizin 分析、函数、字符串与反汇编 |
| R-CTF-11 | [Ghidra无界面.md](Ghidra无界面.md) | analyzeHeadless 导入、脚本执行与反编译文本导出 |
| R-CTF-14 | [堆观察.md](堆观察.md) | pwndbg heap、bins、tcache、vis 观察 glibc 堆 |
| R-CTF-16 | [隐写工具.md](隐写工具.md) | binwalk、foremost、exiftool、steghide、zsteg |
| R-CTF-17 | [压缩包口令.md](压缩包口令.md) | zipinfo、fcrackzip、zip2john、john 与伪加密修复 |
| R-CTF-18 | [编码分析.md](编码分析.md) | base64、xxd、xortool、ciphey 与 CyberChef 入口 |
| R-CTF-19 | [密码学工具.md](密码学工具.md) | OpenSSL、RsaCtfTool、hashpump 与 RSA 常见攻击 |
| R-CTF-20 | [pyc反编译.md](pyc反编译.md) | py_compile、PyInstaller、pyinstxtractor 与反编译 |
| R-CTF-21 | [WebCTF.md](WebCTF.md) | Flask SSTI/session、PHP filter 与 filter chain |

## 判读要点

- 先确认二进制架构、保护与符号状态，再选择调试器、反汇编器或静态扫描工具；跨架构样本优先使用 qemu-user 与 gdb-multiarch。
- 工具输出必须结合样本版本与运行环境解释；例如 checksec 不显示裸 seccomp BPF，pwndbg 新版本的堆可视化命令为 `vis`（旧文档中的 `vis_heap_chunks` 可能不存在）。
- 本目录的命令以授权 CTF/靶场样本为前提；涉及远程服务、网络请求或文件写入的命令应限制在隔离环境。

## 相关

- [漏洞利用与开发](../README.md)
- [栈溢出与ROP](../漏洞利用基础/栈溢出与ROP.md)
- [堆利用基础](../漏洞利用基础/堆利用基础.md)
- [调试与实验记录](../漏洞利用基础/调试与实验记录.md)
- [pwntools-ROP与GDB注释](../漏洞利用基础/拆解注释/pwntools-ROP与GDB注释.md)
- [tcache-poisoning-2.31与2.35对照注释](../漏洞利用基础/拆解注释/tcache-poisoning-2.31与2.35对照注释.md)
- [Shellcode命令卡](../Shellcode命令卡/README.md)
- [二进制导航](../../README.md)
- [RED-HANDOFF 第三十节](../../../../RED-HANDOFF.md)

<!-- kb-navigation:start -->

- [Ghidra无界面.md](Ghidra无界面.md)
- [ROPgadget.md](ROPgadget.md)
- [WebCTF.md](WebCTF.md)
- [libc匹配.md](libc匹配.md)
- [patchelf与pwninit.md](patchelf与pwninit.md)
- [pwndbg与gef.md](pwndbg与gef.md)
- [pyc反编译.md](pyc反编译.md)
- [radare2.md](radare2.md)
- [seccomp.md](seccomp.md)
- [压缩包口令.md](压缩包口令.md)
- [堆观察.md](堆观察.md)
- [密码学工具.md](密码学工具.md)
- [编码分析.md](编码分析.md)
- [跨架构.md](跨架构.md)
- [隐写工具.md](隐写工具.md)

<!-- kb-navigation:end -->
