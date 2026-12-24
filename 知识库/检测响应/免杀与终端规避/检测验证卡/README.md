# 检测验证卡

本目录收录蓝队方向「本地免杀与终端规避检测验证（对照 R-EVA）」的只读检查与检测对照卡，用于记录提交前基线、遥测事件字段、规则方向与误报对照。每张卡给出完整可复制的只读命令、合成字段样例、失败或空结果判据、对应事件与日志字段、来源与许可及证据状态；不含真实凭据、主机标识或生产日志敏感数据，导入与检索不执行卡内命令。

| 编号 | 卡片 | 用途 |
| --- | --- | --- |
| B-EVA-01 | [基线与对照](基线与对照.md) | 提交前采集引擎/签名版本、云保护、篡改保护、ASR、Sysmon 配置与日志通道作为复测对照 |
| B-EVA-02 | [Defender事件](Defender事件.md) | 1116/1117、5007 与 `Get-MpThreatDetection` 字段含义，厘清 Security 1102 归属 |
| B-EVA-03 | [PowerShell遥测](PowerShell遥测.md) | 4104/4103、`-EncodedCommand` 解码对照及 PowerShell 5.1/7.x 策略路径差异 |
| B-EVA-04 | [AMSI观测](AMSI观测.md) | AMSI 1100/1101/1102 版本条件、被扫描内容类型与内存补丁的可观测差异 |
| B-EVA-05 | [ETW观测](ETW观测.md) | ETW 会话与 provider 盘点、日志停止或缺口识别、丢事件与绕过的区分 |
| B-EVA-06 | [系统调用与钩子](系统调用与钩子.md) | 用户态钩子完整性、Sysmon 7/8/10/25、直接系统调用观测点与误报基线 |
| B-EVA-07 | [进程创建链](进程创建链.md) | 4688/1 父进程链、命令行、`-w hidden` 与 Lolbins 组合规则方向 |
| B-EVA-08 | [下载执行链](下载执行链.md) | `certutil`/`bitsadmin`/`iwr`/`mshta`/`regsvr32` 的签名、命令行与网络连接关联 |
| B-EVA-09 | [进程注入观测](进程注入观测.md) | 进程访问权限、跨进程写入、映像未支持与 `CreateRemoteThread` 类事件观测 |
| B-EVA-10 | [脚本宿主与宏](脚本宿主与宏.md) | WMI ScriptBlock、Office 宏事件、HTA/VBS/JS 启动链与工具进程 |
| B-EVA-11 | [DotNet加载](DotNet加载.md) | `Assembly.Load`、反射加载、编译工具与 .NET 程序集加载日志 |
| B-EVA-12 | [加密与加壳](加密与加壳.md) | 熵值、节区特征、资源异常、导入表稀疏的静态规则与运行期观测 |
| B-EVA-13 | [签名与证书异常](签名与证书异常.md) | Authenticode 校验、签名者/时间戳/证书链、目录签名差异与 Sysmon 7/AppLocker/WDAC 遥测的异常判据 |
| B-EVA-14 | [防御削弱](防御削弱.md) | Defender 偏好/排除项/ASR/篡改保护基线、5001/5007 配置事件与注册表/Sysmon 12/13/14 变更检测 |
| B-EVA-15 | [日志清理](日志清理.md) | 1102/104/1100/1101、`wevtutil cl`/`Clear-EventLog` 命令行、PowerShell 历史与 Prefetch 清理痕迹及日志缺口 |
| B-EVA-16 | [持久化检测](持久化检测.md) | Run/RunOnce/Winlogon、服务 7045/4697、计划任务 4698 与 WMI 永久订阅、IFEO/COM 的检测规则与误报基线 |
| B-EVA-17 | [环境感知](环境感知.md) | 虚拟化/调试器/计时检测特征、环境查询的 Sysmon 1/WMI-Activity 遥测、轨迹稀疏与沙箱侧观测 |
| B-EVA-18 | [测试矩阵](测试矩阵.md) | 按系统/引擎/PowerShell/Sysmon 版本采集基线，组织用例矩阵、命中判定与正常管理行为误报对照 |

相关目录：[免杀与终端规避](../README.md)、[命令卡](../命令卡/README.md)、[代码卡](../代码卡/README.md)、[Sysmon 日志采集](../../Sysmon日志采集/README.md)、[Sigma 规则](../../Sigma规则/README.md)、[YARA 文件规则](../../YARA文件规则/README.md)、[Windows 系统与应用事件字段表](../../检测工程与证据/字段与事件/Windows系统事件.md)。

本页为项目补写，MIT 许可，见 [来源及许可说明](../../../参考资料/来源说明/本项目自写片段.md)。
