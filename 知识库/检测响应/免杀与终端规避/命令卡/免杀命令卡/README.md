# 免杀与终端规避命令卡

本目录收录 RED-HANDOFF 中与 Windows 检测基线、Defender 本地扫描、静态特征核对、沙箱与调试器检测、环境指纹、下载执行链、签名与证书核对、LOLBins 无害分支相关的命令卡，面向本地隔离目录、自建测试服务和自有测试文件。卡内的查询、扫描、下载、签名与工具调用只用于验证命令行为、失败分支和观测点，不针对生产主机或真实账号。

## 索引

| 编号 | 命令卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-EVA-01 | [基线采集.md](基线采集.md) | 系统版本、Defender 状态与策略、Sysmon 服务、AMSI/PowerShell 日志配置和事件日志可读性 | 靶场实测 |
| R-EVA-02 | [本地扫描判读.md](本地扫描判读.md) | MpCmdRun 与 Defender PowerShell 扫描、威胁/检测记录、隔离列表与恢复参数 | 靶场实测 |
| R-EVA-03 | [静态扫描.md](静态扫描.md) | 哈希、strings、PE 导入表、YARA 规则与 capa 能力的静态特征核对 | 靶场实测 |
| R-EVA-05 | [下载执行链.md](下载执行链.md) | PowerShell、certutil、bitsadmin 与 BitsTransfer 的本地下载、落地属性和 SHA-256 核对 | 靶场实测 |
| R-EVA-14 | [签名滥用.md](签名滥用.md) | 自签代码签名证书、脚本/PE 签名、签名篡改、PFX 导出与 signtool 校验分支 | 靶场实测 |
| R-EVA-15 | [Lolbins执行链.md](Lolbins执行链.md) | certutil、mshta、rundll32、regsvr32、wmic、MSBuild 与 InstallUtil 的查询/无害入口和退出码 | 靶场实测 |
| R-EVA-18 | [沙箱与调试器检测.md](沙箱与调试器检测.md) | 调试 API、进程/命令行线索、短睡眠耗时、模块与环境变量名检查及误判来源 | 靶场实测 |
| R-EVA-19 | [环境指纹.md](环境指纹.md) | 硬件、BIOS、CPU/显卡/网卡/磁盘指纹、虚拟化字段、时间时区与元数据端点连通性 | 靶场实测 |

## 判读要点

- 基线采集先保存服务状态、策略、日志可读性与权限上下文；`Get-MpComputerStatus` 或扫描命令失败时记录错误码，不把失败当成“无防护”或“无威胁”。
- 本地扫描与静态特征分开判读：Defender 扫描结果取决于 WinDefend 状态、第三方安全软件接管和签名版本；YARA/capa/strings 只能说明指定规则集和解析器下的静态可见特征，capa 需提供本地规则目录。
- 调试器与沙箱检查容易出现高误判：Hyper-V/WSL、远程桌面、虚拟显示适配器、安全分析工具和调度抖动都可能是线索，应保存组合证据，不仅凭单个 API、名称或耗时。
- 环境指纹涉及主机名、用户名、序列号、MAC 和硬件型号等标识，报告与卡片中应脱敏或使用占位符；单看 HypervisorPresent、MAC 前缀或时区不能判定虚拟机。
- 下载类先核对本地服务、目标文件与 SHA-256；`Invoke-WebRequest`、`certutil`、`bitsadmin` 和 `Start-BitsTransfer` 的错误分支受 PowerShell 版本、代理、证书与 BITS 服务状态影响。
- 签名类区分 `Valid`、`NotSigned`、`UnknownError` 与不受信任链：自签测试证书只能证明签名结构，不代表发布者受信；测试结束删除测试证书、PFX 与隔离副本。
- LOLBins 卡片只运行帮助、版本查询、哈希或无界面无害入口；不加载未知 DLL、远程 HTA、未审查的 MSBuild 项目或程序集，检测时应看父子进程、完整命令行和落地文件。
- Windows/Sysmon 与 PowerShell 日志的可用性取决于采集配置；本机非提权环境未验证 Defender/EDR 的实际拦截结果。

## 相关导航

- [免杀与终端规避](../../README.md)
- [免杀与终端规避代码卡](../../代码卡/README.md)
- [Sigma 规则](../../../Sigma规则/README.md)
- [Sysmon 日志采集](../../../Sysmon日志采集/README.md)
- [Windows 日志分析](../../../Windows日志分析/README.md)
- [RED-HANDOFF](../../../../../RED-HANDOFF.md)

## 来源与许可

库内卡片为项目补写，采用 MIT 许可；命令行为在 Windows 10 Pro 19045 隔离环境的 PowerShell 5.1 与 WSL2 Kali 目录验证，工具按各自许可使用。
