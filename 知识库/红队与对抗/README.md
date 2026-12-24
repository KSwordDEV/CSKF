# 红队与对抗

本页是跨学科阅读索引。红队与对抗各专题已按知识主题归入对应学科目录，正文只保存一份，方向入口如下。

## 方向入口

| 方向 | 内容 | 入口 |
| --- | --- | --- |
| 免杀与终端规避 | 混淆与解码、脚本与签名二进制代理执行、防御削弱与痕迹清理测试 | [README](../检测响应/免杀与终端规避/README.md) |
| EDR 对抗与终端监控 | EDR/AMSI/ETW 相关测试定义与研究文章，对照遥测与日志前提 | [README](../检测响应/EDR对抗与终端监控/README.md) |
| 内存驻留与进程注入 | 进程注入、反射加载、进程镂空等测试定义与调试观察 | [README](../检测响应/内存驻留与进程执行/README.md) |
| 持久化与启动链 | 注册表自启动、计划任务、系统服务、WMI 事件订阅、账户创建 | [README](../检测响应/持久化与启动链/README.md) |
| 凭据获取与身份攻击 | LSASS/SAM/NTDS/LSA 凭据导出、文件与历史中的凭据、Kerberos 票据测试 | [README](../身份权限/凭据获取与身份攻击/README.md) |
| 控制通道与远程任务 | Sliver、Caldera 等框架的架构、通信配置、能力定义与检测关联 | [README](../网络流量/控制通道与远程任务/README.md) |
| 初始访问与多阶段利用 | 钓鱼与用户执行、脚本解释器、远程服务横向移动与 Vulhub 漏洞环境 | [README](../安全开发/公开漏洞分析/初始访问与多阶段利用/README.md) |
| 公开文章与工具选编 | 国外公开技术文章、官方文档与 MITRE ATT&CK 相关材料的翻译导读 | [README](../参考资料/引用原文/公开文章与工具选编/README.md) |
| 开源红队工具手册 | PayloadsAllTheThings、LOLBAS、BloodHound、Certipy 等开源工具文档与配置片段 | [README](../参考资料/引用原文/开源红队工具手册/README.md) |
| 终端检测机制官方文档 | 微软 AMSI 与 ETW 官方文档原文、接口说明与配图 | [README](../检测响应/终端检测机制官方文档/README.md) |
| 终端检测机制深挖 | 用户态钩子、直接系统调用、ETW、内核回调与驱动检测机制拆解 | [README](../检测响应/终端检测机制深挖/README.md) |
| 内存与执行环境 | PE 格式与加载器、无文件执行、托管代码执行等执行环境材料 | [README](../检测响应/内存与执行环境/README.md) |
| 漏洞利用与开发 | 漏洞利用基础、PoC 分析与复现规范 | [漏洞利用基础](../二进制/漏洞利用与开发/漏洞利用基础/README.md)、[PoC分析与复现规范](../二进制/漏洞利用与开发/PoC分析与复现规范/README.md) |
| 容器与云原生 | 容器与云工作负载持久化、云身份与 OAuth 滥用 | [持久化与后门](../云与容器/容器与云原生/持久化与后门/README.md)、[云身份与OAuth滥用](../云与容器/容器与云原生/云身份与OAuth滥用/README.md) |
| 网络与内网移动 | 横向移动机制、NTLM 与认证中继、局域网名称解析欺骗 | [横向移动机制](../网络流量/网络与内网移动/横向移动机制/README.md)、[README](../网络流量/网络与内网移动/README.md) |
| Linux 与内核攻防 | Linux 提权、进程注入与内存执行、eBPF 监控、内核模块与 rootkit 分析 | [Linux 提权](../Linux/Linux与内核攻防/Linux提权/README.md)、[Linux 进程注入与内存执行](../Linux/Linux与内核攻防/Linux进程注入与内存执行/README.md)、[eBPF 监控与内核可见性](../Linux/Linux与内核攻防/eBPF监控与内核可见性/README.md)、[内核模块与 rootkit 分析](../Linux/Linux与内核攻防/内核模块与rootkit分析/README.md) |
| 红队基础设施与行动安全 | 授权与 ROE 核对、资产隔离、域名证书核对、重定向器基线、工具供应链自检、行动日志、清理撤收、报告与复测 | [基础设施命令卡](基础设施命令卡/README.md) |

## 来源、许可与证据状态

各专题保留上游 LICENSE、固定提交或链接、取得时间与 SHA-256 清单，并在 [来源说明](../参考资料/来源说明/红队与对抗/) 汇总。Atomic Red Team 为 MIT，Sliver、Caldera、Vulhub、PayloadsAllTheThings 等分别按各自仓库许可使用；许可待核的材料只记来源，不复制全文。

- 上游测试 YAML、脚本与文档按原路径保存，文件大小上限 5 MB；二进制、镜像、转储和大型数据集不随库保存。
- 中文注释与拆解文档标明上游文件位置与版本，区分上游原文、本库补写和本机实测。测试定义里的命令只作为阅读材料，导入和检索不会执行。
- 检测与防护配合已有资料：[Sigma 规则](../检测响应/Sigma规则/README.md)、[YARA 文件规则](../检测响应/YARA文件规则/README.md)、[Sysmon 日志采集](../检测响应/Sysmon日志采集/README.md)、[Windows 审计证据](../检测响应/Windows审计证据/README.md)、[Suricata 流量检测](../检测响应/网络入侵检测/Suricata官方手册/README.md)。

<!-- kb-navigation:start -->

- [基础设施命令卡/](基础设施命令卡/README.md)

<!-- kb-navigation:end -->
