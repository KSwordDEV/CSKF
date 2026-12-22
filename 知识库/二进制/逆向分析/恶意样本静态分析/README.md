# 恶意样本静态分析

本目录收录 20 个 Windows/Linux 恶意与高风险样本分析专题，包括静态逆向报告、方法论指南、离线分析脚本、行为图谱和核验数据。部分专题使用隔离的 CPU 仿真核对代码片段，具体范围见各篇报告。目录不收录恶意软件二进制或加密样本归档。

## 样本分析总览

| 专题目录 | 风险定性 | 核心技术与分析要点 | 报告入口 |
| --- | --- | --- | --- |
| [健侠全VMP3保护工具箱](健侠全VMP3保护工具箱/README.md) | 灰产/高风险工具（Riskware/PUA） | VMProtect 3.x 加壳虚拟化、Unicorn 离线仿真脱壳、scs.dll 挑战-应答逆向、易语言双层字符串反混淆 | [分析报告](健侠全VMP3保护工具箱/深入静态分析报告.md) / [方法论指南](健侠全VMP3保护工具箱/纯静态逆向分析方法论与实操指南.md) |
| [Kernel64驱动行为图谱与离线复核](Kernel64驱动行为图谱与离线复核/README.md) | 高风险内核工具（Kernel64 Fast 1.0.2.4） | 驱动外层解包复核、进程通知与创建判定、通用监控和 VT 事件通道 | [技术报告](Kernel64驱动行为图谱与离线复核/06-Kernel64-技术报告.md) / [新增证据](Kernel64驱动行为图谱与离线复核/13-Kernel64-新增证据.md) |
| [SKT64与Kernel64双款VMP3内核驱动分析](SKT64与Kernel64双款VMP3内核驱动分析/README.md) | 极高危（泄露签名 / UEFI Bootkit / VT-x & SVM 虚拟化 / BYOVD） | Unicorn x64 离线 Ring-0 VMP3 脱壳、BOOTKIT.efi 引导链劫持、Intel VT-x `0x1145141919810` 后门与 AMD-V SVM `MySvmSvm` 深度逆向 | [分析报告](SKT64与Kernel64双款VMP3内核驱动分析/深入静态分析报告.md) / [方法论指南](SKT64与Kernel64双款VMP3内核驱动分析/纯静态逆向分析方法论与实操指南.md) |
| [WinSysCache与SimpleRunPE僵尸网络套件](WinSysCache与SimpleRunPE僵尸网络套件/README.md) | 极高危（僵尸网络/代理变现/远控） | ConfuserEx .NET 字符串解密、SimpleRunPE 内存加载、ProxiesPeer/ScreenConnect、OU=WU438D 伪造根证书与 Defender 排除项 | [分析报告](WinSysCache与SimpleRunPE僵尸网络套件/深入静态分析报告.md) / [方法论指南](WinSysCache与SimpleRunPE僵尸网络套件/纯静态逆向分析方法论与实操指南.md) |
| [Abantes木马](Abantes木马/README.md) | 高危（木马/信息窃取与破坏） | Abantes v2.0.0.163 静态解包与多载荷提取分析 | [分析报告](Abantes木马/深入静态分析报告.md) / [方法论指南](Abantes木马/纯静态逆向分析方法论与实操指南.md) |
| [CheeseClient奶酪病毒](CheeseClient奶酪病毒/README.md) | 高危（破坏性木马） | 双层嵌套归档解包、PE 静态特征与恶意行为剖析 | [分析报告](CheeseClient奶酪病毒/深入静态分析报告.md) / [方法论指南](CheeseClient奶酪病毒/纯静态逆向分析方法论与实操指南.md) |
| [ETroJanDW](ETroJanDW/README.md) | 高危（VMP 加壳远控木马） | VMProtect 加壳特征识别与静态结构分诊 | [分析报告](ETroJanDW/深入静态分析报告.md) / [方法论指南](ETroJanDW/纯静态逆向分析方法论与实操指南.md) |
| [instell_s2.0.07三层Shellcode加载器](instell_s2.0.07三层Shellcode加载器/README.md) | 极高危（多阶段 Shellcode 加载器） | 伪装剪映数字签名、三层 Shellcode 静态解包与载荷还原 | [分析报告](instell_s2.0.07三层Shellcode加载器/深入静态分析报告.md) / [方法论指南](instell_s2.0.07三层Shellcode加载器/纯静态逆向分析方法论与实操指南.md) |
| [O加密](O加密/README.md) | 极高危（含内嵌驱动的破坏性样本） | 内嵌内核驱动提取与 PE 静态逆向剖析 | [分析报告](O加密/深入静态分析报告.md) / [方法论指南](O加密/纯静态逆向分析方法论与实操指南.md) |
| [virus综合恶意软件合集](virus综合恶意软件合集/README.md) | 极高危（49 样本综合病毒库） | 49 个有效样本批量静态分诊、家族聚类与高危载荷特征图谱 | [分析报告](virus综合恶意软件合集/深入静态分析报告.md) / [方法论指南](virus综合恶意软件合集/纯静态逆向分析方法论与实操指南.md) |
| [Windows-Customization-Tool](Windows-Customization-Tool/README.md) | 高危（Bat2Exe RC4 加密恶意工具） | PE 资源提取、反汇编与 Bat2Exe RC4 载荷离线解密 | [分析报告](Windows-Customization-Tool/深入静态分析报告.md) / [方法论指南](Windows-Customization-Tool/纯静态逆向分析方法论与实操指南.md) |
| [中华黑豹增强版](中华黑豹增强版/README.md) | 高危（破坏性木马/自解压载荷） | 损坏 RAR 头静态修补、内嵌脚本与载荷解码 | [分析报告](中华黑豹增强版/深入静态分析报告.md) / [方法论指南](中华黑豹增强版/纯静态逆向分析方法论与实操指南.md) |
| [免杀远控Go-WebSocket-RAT矩阵](免杀远控Go-WebSocket-RAT矩阵/README.md) | 极高危（Go 1.22.5 全功能 WebSocket RAT） | Go 二进制符号恢复、多架构免杀远控构建矩阵与 C2 协议静态分析 | [分析报告](免杀远控Go-WebSocket-RAT矩阵/深入静态分析报告.md) / [方法论指南](免杀远控Go-WebSocket-RAT矩阵/纯静态逆向分析方法论与实操指南.md) |
| [初音病毒1.1](初音病毒1.1/README.md) | 高危（二次元伪装破坏性木马） | 加壳样本静态解包与破坏逻辑审计 | [分析报告](初音病毒1.1/深入静态分析报告.md) / [方法论指南](初音病毒1.1/纯静态逆向分析方法论与实操指南.md) |
| [彩虹猫与CMD删盘样本集](彩虹猫与CMD删盘样本集/README.md) | 极高危（MBR/GDI 破坏与批处理删盘） | MEMZ 彩虹猫变种、CMD 破坏脚本与批处理载荷静态提取 | [分析报告](彩虹猫与CMD删盘样本集/深入静态分析报告.md) / [方法论指南](彩虹猫与CMD删盘样本集/纯静态逆向分析方法论与实操指南.md) |
| [未知ELF共享库样本](未知ELF共享库样本/README.md) | 低危/良性对照（ELF 共享库） | Linux ELF `.so` 二进制结构、导出符号与洁净度静态核验 | [分析报告](未知ELF共享库样本/深入静态分析报告.md) / [方法论指南](未知ELF共享库样本/纯静态逆向分析方法论与实操指南.md) |
| [电脑勒索病毒样本集](电脑勒索病毒样本集/README.md) | 极高危（勒索脚本与 DiskMurder 破坏） | Bat2Exe RC4 解密、勒索批处理逻辑与 DiskMurder 磁盘破坏模块分析 | [分析报告](电脑勒索病毒样本集/深入静态分析报告.md) / [方法论指南](电脑勒索病毒样本集/纯静态逆向分析方法论与实操指南.md) |
| [电脑病毒一混合病毒库](电脑病毒一混合病毒库/README.md) | 极高危（14 样本混合病毒库） | 14 个 Windows 恶意样本批量静态分诊与特征归类 | [分析报告](电脑病毒一混合病毒库/深入静态分析报告.md) / [方法论指南](电脑病毒一混合病毒库/纯静态逆向分析方法论与实操指南.md) |
| [电脑病毒二后门与GDI-MBR病毒库](电脑病毒二后门与GDI-MBR病毒库/README.md) | 极高危（27 样本后门与 GDI/MBR 病毒库） | 27 个独立 PE 样本（Bifrose/Cabrotor/PcClient 等远控与 GDI/MBR 破坏木马）静态分诊 | [分析报告](电脑病毒二后门与GDI-MBR病毒库/深入静态分析报告.md) / [方法论指南](电脑病毒二后门与GDI-MBR病毒库/纯静态逆向分析方法论与实操指南.md) |
| [疑似病毒Inno安装包样本](疑似病毒Inno安装包样本/README.md) | 中低危/可疑安装包（Inno Setup） | Inno Setup LZMA 安装包纯静态解包与组件安全审计 | [分析报告](疑似病毒Inno安装包样本/深入静态分析报告.md) / [方法论指南](疑似病毒Inno安装包样本/纯静态逆向分析方法论与实操指南.md) |

<!-- kb-navigation:start -->

- [Abantes木马/](Abantes木马/README.md)
- [CheeseClient奶酪病毒/](CheeseClient奶酪病毒/README.md)
- [ETroJanDW/](ETroJanDW/README.md)
- [Kernel64驱动行为图谱与离线复核/](Kernel64驱动行为图谱与离线复核/README.md)
- [O加密/](O加密/README.md)
- [SKT64与Kernel64双款VMP3内核驱动分析/](SKT64与Kernel64双款VMP3内核驱动分析/README.md)
- [WinSysCache与SimpleRunPE僵尸网络套件/](WinSysCache与SimpleRunPE僵尸网络套件/README.md)
- [Windows-Customization-Tool/](Windows-Customization-Tool/README.md)
- [instell_s2.0.07三层Shellcode加载器/](instell_s2.0.07三层Shellcode加载器/README.md)
- [virus综合恶意软件合集/](virus综合恶意软件合集/README.md)
- [中华黑豹增强版/](中华黑豹增强版/README.md)
- [健侠全VMP3保护工具箱/](健侠全VMP3保护工具箱/README.md)
- [免杀远控Go-WebSocket-RAT矩阵/](免杀远控Go-WebSocket-RAT矩阵/README.md)
- [初音病毒1.1/](初音病毒1.1/README.md)
- [彩虹猫与CMD删盘样本集/](彩虹猫与CMD删盘样本集/README.md)
- [未知ELF共享库样本/](未知ELF共享库样本/README.md)
- [电脑勒索病毒样本集/](电脑勒索病毒样本集/README.md)
- [电脑病毒一混合病毒库/](电脑病毒一混合病毒库/README.md)
- [电脑病毒二后门与GDI-MBR病毒库/](电脑病毒二后门与GDI-MBR病毒库/README.md)
- [疑似病毒Inno安装包样本/](疑似病毒Inno安装包样本/README.md)

<!-- kb-navigation:end -->

## 来源与许可

- 类型：本库原创纯静态逆向分析案例集
- 整理日期：2026-12-22
- 许可：MIT（见仓库根目录 [LICENSE](../../../../LICENSE)）
