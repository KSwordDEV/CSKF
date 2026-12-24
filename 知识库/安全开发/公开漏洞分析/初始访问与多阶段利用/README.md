# 初始访问与多阶段利用

本目录归档「初始访问与交互诱导 / 多阶段漏洞武器化与部署链」方向的公开红队测试定义与漏洞环境材料，来源为 Red Canary Atomic Red Team 与 Vulhub 两个上游仓库的固定提交。资料只做静态归档、注释与索引，**没有在本机运行任何测试脚本、漏洞利用、探测或容器环境**；文中“预期观察”均取自上游描述与代码语义。

## 从这里开始读

| 文档 | 内容 | 对应上游 |
| --- | --- | --- |
| [01-钓鱼与用户执行测试片段拆解](01-钓鱼与用户执行测试片段拆解.md) | 宏启用附件、Win+R 粘贴执行、宏执行公共模块 `Invoke-MalDoc`、ClickFix/RunMRU、LNK、ISO、复制粘贴、npm `postinstall` | Atomic Red Team T1566.001/.002、T1204.002/.003/.004/.005 |
| [02-脚本解释器测试定义注释](02-脚本解释器测试定义注释.md) | AutoIt、PowerShell 下载 cradle 与无文件执行、cmd 变量切片与 `cmd /r`、`curl\|bash` 与 pipe-to-shell | Atomic Red Team T1059、T1059.001/.003/.004 |
| [03-远程服务与横向移动测试定义注释](03-远程服务与横向移动测试定义注释.md) | RDP 凭据与端口/NLA、SMB 管理共享与 PsExec、DCOM MMC20/Excel、ESXi SSH、ARD、WinRM、SMB over QUIC | Atomic Red Team T1021.001–.006、T1570 |
| [04-Vulhub多阶段环境前提利用链与修复](04-Vulhub多阶段环境前提利用链与修复.md) | Log4Shell、Struts2 S2-057、Jenkins CLI 文件读取、Tomcat Ghostcat 的 compose、配置、脚本逐项注释与修复 | Vulhub `log4j`、`struts2/s2-057`、`jenkins/CVE-2024-23897`、`tomcat/CVE-2020-1938` |

## 目录结构

```text
初始访问与多阶段利用/
├── README.md                              本导航
├── 01-钓鱼与用户执行测试片段拆解.md
├── 02-脚本解释器测试定义注释.md
├── 03-远程服务与横向移动测试定义注释.md
├── 04-Vulhub多阶段环境前提利用链与修复.md
├── 校验清单.sha256                        71 个上游文件的 SHA-256，路径相对本目录
└── 上游原文/                              上游原始字节，保持原相对路径
    ├── atomic-red-team/                   56 个文件（含 LICENSE.txt、README.md）
    │   ├── LICENSE.txt                    MIT
    │   ├── README.md
    │   └── atomics/T1566.001 … T1570      各技术的 .md、.yaml 与小型 src 脚本
    └── vulhub/                            15 个文件（含 LICENSE）
        ├── LICENSE                        MIT
        ├── log4j/CVE-2021-44228/          README ×2、docker-compose.yml
        ├── struts2/s2-057/                README ×2、docker-compose.yml、struts-actionchaining.xml
        ├── jenkins/CVE-2024-23897/        README ×2、docker-compose.yml
        └── tomcat/CVE-2020-1938/          README ×2、docker-compose.yml、poc.py
```

## 上游与许可

| 上游 | 仓库与固定提交 | 取得日期 | 许可 | 本库保留的许可原文 |
| --- | --- | --- | --- | --- |
| Red Canary Atomic Red Team | <https://github.com/redcanaryco/atomic-red-team>，`a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6` | 2026-12-20 | MIT（Copyright (c) 2018 Red Canary, Inc.） | [上游原文/atomic-red-team/LICENSE.txt](上游原文/atomic-red-team/LICENSE.txt) |
| Vulhub（phith0n） | <https://github.com/vulhub/vulhub>，`45b1db10b7d45f20013686aa8e5cdf03893eb72d` | 2026-12-20 | MIT（Copyright (c) 2017-present phith0n） | [上游原文/vulhub/LICENSE](上游原文/vulhub/LICENSE) |

两份许可都要求再分发时保留版权与许可声明；原文文件按字节保存，未改写。发布者、选定与排除范围、取得方式的完整记录见 [来源说明：初始访问与多阶段利用](../../../参考资料/来源说明/红队与对抗/初始访问与多阶段利用.md)。

## 选定与排除范围

- **选定**：Atomic Red Team 中 T1566.001、T1566.002、T1204.002–T1204.005、T1059 与 T1059.001/.003/.004、T1021.001–T1021.006、T1570 的 `.md`、`.yaml` 和 `src/` 下的小型文本脚本；Vulhub 中四个环境的 README（英文与中文）、compose、Struts2 配置和 Ghostcat 的 `poc.py`。
- **跳过**：`PhishingAttachment.xlsm`、`mirrorblast_emulation.xlsm`、`test10.lnk`、`qbot-test.iso`、`SOAPHound.exe`、Vulhub 的 PNG 截图，以及 `ExternalPayloads` 类由脚本运行时下载的工具（PsExec、plink、AutoIt、Ruby 安装包等）。全部选定文件均小于 5 MB，71 个文件合计约 0.3 MB。
- **上游缺失**：提交 `a0e3f9bc…` 中没有 `atomics/T1210/`（远程服务利用）与 `atomics/T1190/`（面向公众的应用利用）目录，本方向未收录这两个技术的 Atomic 条目，也未自造。T1059.001 中的凭据转储与侦察测试（Mimikatz、BloodHound、PowerUp、SOAPHound 等）原文保留，未在整理文档中展开。
- **运行前提**：Atomic 脚本多为 Windows 测试，默认口令与主机名（如 `1password2!`、`P@ssw0rd1`、`Target`、`atomic.local`）是上游占位值；运行还需对应 Office、PsExec、Ruby、ESXi 等外部环境。Vulhub 环境依赖从 Docker Hub 拉取 `vulhub/*` 镜像，本库未保存镜像与 Dockerfile。

## 校验与引用

校验清单格式为 `sha256sum` 兼容的 `<64 位十六进制>  <相对路径>`，路径相对本目录；在仓库根目录可这样核对（只读哈希，不执行任何上游文件）：

```bash
cd "知识库/红队与对抗/初始访问与多阶段利用" && sha256sum -c 校验清单.sha256
```

Windows 无 `sha256sum` 时，可用 `python -c` 读取清单逐行比较，或直接运行 `python -B 工具/kb.py validate-layout`；后者会把清单覆盖的 `上游原文/` 识别为只读原件，跳过其中的上游相对链接。

注释文档中引用上游片段时使用 `文件路径:行号`，路径相对 `上游原文/<上游名>/`；引用本地其他资料时使用相对链接。

## 检测与修复资料入口

- 机制与修复：[Web 安全漏洞机制与输入边界](../../../Web安全/漏洞机制与输入边界/README.md)、[命令执行边界](../../../Web安全/命令执行边界/README.md)、[路径与文件包含](../../../Web安全/路径与文件包含/README.md)、[SSRF 与出口控制](../../../Web安全/SSRF与出口控制/README.md)、[模板与反序列化](../../../Web安全/模板与反序列化/README.md)、[公开漏洞分析](../README.md)。
- 检测观测：[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../检测响应/Windows日志分析/README.md)、[Windows 审计证据](../../../检测响应/Windows审计证据/README.md)、[Suricata 流量检测](../../../检测响应/Suricata流量检测/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)。
- 主机与身份：[Active Directory 目录](../../../身份权限/ActiveDirectory目录/README.md)、[Linux 审计日志](../../../Linux/审计日志/Linux审计规则与说明-Neo23x0/README.md)。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/)
- [代码卡/](代码卡/README.md)
- [反向代理钓鱼与AiTM/](反向代理钓鱼与AiTM/README.md)
- [命令卡/](命令卡/README.md)
- [局域网名称解析欺骗/](局域网名称解析欺骗/README.md)
- [投递格式与恶意附件/](投递格式与恶意附件/README.md)
- [01-钓鱼与用户执行测试片段拆解.md](01-钓鱼与用户执行测试片段拆解.md)
- [02-脚本解释器测试定义注释.md](02-脚本解释器测试定义注释.md)
- [03-远程服务与横向移动测试定义注释.md](03-远程服务与横向移动测试定义注释.md)
- [04-Vulhub多阶段环境前提利用链与修复.md](04-Vulhub多阶段环境前提利用链与修复.md)

<!-- kb-navigation:end -->
