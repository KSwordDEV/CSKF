# 免杀与终端规避进阶文档

本目录收录 R-EVA2 中偏向机制、版本与静态判读的进阶文档。所有测试只在隔离虚拟机快照或自有副本中执行，记录系统版本、工具版本、样本哈希、引擎状态与回滚结果；不运行真实恶意样本，不修改生产主机策略。

## 索引

| 编号 | 文档 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-EVA2-16 | [CET兼容性.md](CET兼容性.md) | Shadow Stack/CET 与 indirect syscall、stack spoof 的冲突机制、Windows 策略读取与本机限制 | 靶场实测 |
| R-EVA2-21 | [驱动信任缺口.md](驱动信任缺口.md) | 驱动签名/目录签名、时间戳与副本篡改、CodeIntegrity 日志、WDAC/驱动阻止列表与 LOLDrivers 核对边界 | 靶场实测 |
| R-EVA2-24 | [静态免杀补遗.md](静态免杀补遗.md) | 签名类型与时间戳判读、PE 元数据/节区/overlay、UPX/LIEF/rcedit 与 VMProtect/LLVM 混淆器核对边界 | 靶场实测 |
| R-EVA2-11 | [多引擎矩阵.md](多引擎矩阵.md) | 静态 AV/EDR/在线扫描与本地引擎的矩阵记录方法、版本字段和误报边界 | 文档核对 |
| R-EVA2-12 | [检测映射.md](检测映射.md) | 免杀行为到 Windows/Sysmon/EDR/网络遥测的映射、规则分层与关联思路 | 文档核对 |
| R-EVA2-13 | [EDR-FREEZE与BYOI.md](EDR-FREEZE与BYOI.md) | EDR 进程冻结/挂起、安装器更新窗口与 BYOI 案例的机制边界、恢复条件与检测 | 文档核对 |
| R-EVA2-20 | [EDR杀手生态.md](EDR杀手生态.md) | EDRKillShifter、Terminator、EDRSilencer、EDR-Freeze 与 Qilin/HeartCrypt 案例的遥测与检测边界 | 文档核对 |
| R-EVA2-23 | [产品版本矩阵.md](产品版本矩阵.md) | Defender/MDE、WdFilter/ELAM/ASR 与第三方 EDR 的版本、策略和遥测字段矩阵 | 文档核对 |

## 判读要点

- 先记录目标系统版本、CPU/虚拟化状态、进程策略和签名状态，再解释枚举结果；`NOTSET`/`OFF`、权限失败和缺少模块都是需要保留的事实。
- 驱动或 PE 副本的签名验证结果不能直接外推到原始系统文件；目录签名、嵌入签名、时间戳和证书有效期要分开记录。
- 静态节区高熵、异常节名、overlay、Rich header 与导入表变化只是线索，应与签名、资源、版本信息、YARA/capa 输出和动态观测交叉验证。
- VMProtect、LLVM 混淆器和过期证书链未在本机执行的部分明确标为文档核对，不把文档结论写成实测结果。
- EDR Freeze、BYOI、EDR 杀手生态和第三方产品矩阵只做检测建模与版本核对，不在本机运行真实工具，不把公开案例外推到其他产品版本或把日志缺口写成绕过成功。
- 多引擎/产品版本号与策略模式必须按租户和主机分别记录；本地无告警只说明观测缺口，不能替代云端和静态/动态多引擎交叉验证。

## 相关导航

- [免杀与终端规避命令卡](../README.md)
- [免杀与终端规避](../../../README.md)
- [Sigma 规则](../../../../Sigma规则/README.md)
- [RED-HANDOFF](../../../../../../RED-HANDOFF.md)

## 来源与许可

本目录文档为项目补写，采用 MIT 许可；命令行为在 Windows 10 Pro 19045 隔离环境的 PowerShell 5.1/7 与本地工具中验证，第三方工具按各自许可使用。

<!-- kb-navigation:start -->

- [CET兼容性.md](CET兼容性.md)
- [EDR-FREEZE与BYOI.md](EDR-FREEZE与BYOI.md)
- [EDR杀手生态.md](EDR杀手生态.md)
- [产品版本矩阵.md](产品版本矩阵.md)
- [多引擎矩阵.md](多引擎矩阵.md)
- [检测映射.md](检测映射.md)
- [静态免杀补遗.md](静态免杀补遗.md)
- [驱动信任缺口.md](驱动信任缺口.md)

<!-- kb-navigation:end -->
