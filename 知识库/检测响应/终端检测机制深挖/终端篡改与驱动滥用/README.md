# 终端篡改与驱动滥用

本专题归档公开资料中关于**终端安全产品篡改**与**白驱动/BYOVD（Bring Your Own Vulnerable Driver，自带漏洞驱动）**的机制说明，重点放在两类攻击面：

1. 用户态服务控制面：Windows 服务控制管理器（SCM）如何启动、停止、配置与保护反恶意软件服务，服务安全描述符与失败恢复动作如何影响停止/删除尝试，以及以 Windows 8.1 起引入的受保护反恶意软件服务（ELAM 证书登记、`SERVICE_CONFIG_LAUNCH_PROTECTED`、PPL）如何改变访问边界。
2. 内核驱动面：已签名但存在设计缺陷的驱动如何被加载并经 IOCTL 暴露内核内存读写能力；以 KDU、EDRSandblast 和公开漏洞驱动目录为线索，拆解服务注册表项、`NtLoadDriver`、设备句柄与 IOCTL 请求结构，以及这些原语如何被用于改写进程保护级别等后续动作。

本专题只做静态资料整理、源码阅读与机理/检测分析，不在本机加载驱动、不注册或停止服务、不执行任何工具或载荷。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 服务控制面与保护模型、BYOVD 加载链、IOCTL 原语、版本差异、失败现象与检测盲区 |
| [拆解注释/KDU-服务加载与漏洞驱动IOCTL链注释.md](拆解注释/KDU-服务加载与漏洞驱动IOCTL链注释.md) | 对 KDU 中驱动提取、注册表服务项、`NtLoadDriver`、设备打开、DACL 调整、卸载清理与 blocklist 状态检测的逐函数注释 |
| [拆解注释/EDRSandblast-内存原语与PPL保护字段注释.md](拆解注释/EDRSandblast-内存原语与PPL保护字段注释.md) | 对 EDRSandblast 的 RTCore64/DBUtil 驱动读写原语、驱动服务安装逻辑、PPL 字段写入函数的逐段注释 |
| [拆解注释/LOLDrivers-指标安全边界与样本记录对照.md](拆解注释/LOLDrivers-指标安全边界与样本记录对照.md) | 对 LOLDrivers 指标安全规则文档与 4 条驱动样本 YAML 记录的对照注释 |
| [拆解注释/Microsoft-服务保护与SCM文档摘注.md](拆解注释/Microsoft-服务保护与SCM文档摘注.md) | 对微软 SCM、服务 DACL、受保护反恶意服务与 `SERVICE_LAUNCH_PROTECTED_INFO` 文档的逐节摘注 |
| [检测映射.md](检测映射.md) | SCM/审计、Sysmon、ETW、Code Integrity、WDAC/App Control、驱动与网络日志的观测点、规则方向、覆盖条件、盲区与隔离验证设计 |
| [上游原文/README.md](上游原文/README.md) | 已归档来源的地址、固定提交、许可、选取与排除范围、校验方式 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 43 个上游文件的 SHA-256 清单（在 `上游原文/` 目录执行 `sha256sum -c`） |

## 建议阅读顺序

1. 先读本页的“证据状态”和“来源与许可摘要”，明确哪些内容来自文档/源码、哪些只是推理。
2. 读 [机制与源码拆解.md](机制与源码拆解.md)，建立“SCM 数据模型 → 服务控制/保护 → 驱动加载 → IOCTL 原语 → PPL/内核内存后果”的完整链路。
3. 对照 [拆解注释/](拆解注释/) 中的行号注释，回到 [上游原文/](上游原文/) 核对 KDU、EDRSandblast、LOLDrivers 与微软文档原文。
4. 最后读 [检测映射.md](检测映射.md)，按观测层次检查日志覆盖条件与缺口；需要接入隔离环境验证时，从该文的验证设计入手。

## 证据状态

- 本专题**仅做静态阅读与源码文本分析**：未编译 KDU、EDRSandblast 或任何驱动/测试程序；未在 Windows 上加载驱动、创建或停止服务、调用 `NtLoadDriver`、发送 IOCTL、修改注册表、DACL 或进程保护级别；未运行 Sigma/YARA/Suricata 规则，未开启 Sysmon 或 ETW-TI 会话。
- 文中所有“预期结果”“来源报告”“预期推理”均在对应段落标注；“本机实测：无”。
- 微软 Learn 的驱动 blocklist 页面没有明确的内容许可声明，因此只登记 URL 与事实摘要，不复制页面正文；其启动默认值、开关路径、策略生效方式等来自该页面的静态阅读。
- Backstab 与 Terminator 仓库未提供 `LICENSE` 文件，因此只登记固定提交、URL 与 README 所述的机理，不复制代码正文；其功能描述属“来源报告”，本专题未独立验证。

## 来源与许可摘要

| 来源 | 归档/处理 | 许可 | 固定提交 | 选取范围 |
| --- | --- | --- | --- | --- |
| [KDU](https://github.com/hfiref0x/KDU) | 复制选定文件到 `上游原文/KDU/` | MIT，`LICENSE.txt` 已保留 | `0827d72e2dd0dad314d6a95f520320ec283178e4` | README、providers 帮助文档、`kduprov.h/.cpp`、`sup.cpp`、`main.cpp`、`idrv/rtcore.cpp`、`idrv/dell.cpp` |
| [EDRSandblast](https://github.com/wavestone-cdt/EDRSandblast) | 复制选定文件到 `上游原文/EDRSandblast/` | CC BY 4.0（README 末尾“Licence”声明，仓内无独立 LICENSE 文件；另存出处说明 `LICENSE-NOTE.txt`） | `0710fad92dbcdf373ed30c536b99012fcd46dbcc` | README、`DriverOps.c`、`DriverRTCore.c`、`DriverDBUtil.c`、`RunAsPPL.c`、`KernelMemoryPrimitives.h` |
| [LOLDrivers](https://github.com/magicsword-io/LOLDrivers) | 复制选定文件到 `上游原文/LOLDrivers/` | Apache-2.0，`LICENSE` 已保留 | `59c904e1c3f7b6cc4bc600e96950f980a91bd8c5` | README、`docs/indicator-safety.md`、4 条漏洞驱动 YAML（dbutil_2_3、RTCore64、procexp、zam64） |
| [MicrosoftDocs/win32](https://github.com/MicrosoftDocs/win32) | 复制 13 篇相关文档到 `上游原文/Win32-docs/` | CC BY 4.0，`LICENSE` 已保留 | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | 受保护反恶意服务、SCM、服务数据库、控制请求、安全与访问权限、DACL、服务状态/配置相关文档 |
| [MicrosoftDocs/sdk-api](https://github.com/MicrosoftDocs/sdk-api) | 复制 5 篇 winsvc 文档到 `上游原文/sdk-api/` | 文档 CC BY 4.0（`LICENSE`），代码样例 MIT（`LICENSE-CODE`） | `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | `SERVICE_LAUNCH_PROTECTED_INFO`、`ChangeServiceConfig2`、`QueryServiceConfig2`、`ControlService`、`ControlServiceEx` |
| [Microsoft recommended driver block rules](https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/design/microsoft-recommended-driver-block-rules) | 只登记 URL 与静态阅读摘要，不复制 | 未检索到明确内容许可声明 | 无 Git 提交 | 默认启用条件、版本差异、策略与事件说明 |
| Backstab、Terminator | 只登记来源说明，不复制 | 仓库无 `LICENSE` 文件 | 见 [来源说明](../../../参考资料/来源说明/红队与对抗/终端篡改与驱动滥用.md) | README 机理摘要 |

库内已归档、本专题直接以相对链接复用的资料：

- [BestEdrOfTheMarket](../../../参考资料/引用原文/开源红队工具手册/BestEdrOfTheMarket/README.md)（MIT）：驱动回调、栈与 ShadowStack 相关实现，作为驱动回调被移除/绕过的相邻背景材料。
- [Microsoft Win32 API 文档中的 sdk-api 条目](../../../参考资料/引用原文/公开文章与工具选编/Microsoft-Win32-API与启动项文档/sdk-api/changeserviceconfigw.md)（同目录 `createservicew.md`、`startservicew.md` 及 `LICENSE-CC-BY-4.0.txt`、`LICENSE-CODE-MIT.txt`）：服务配置、创建与启动的库内入口。

上游文件的取得日期统一记为 **2026-12-20**；各来源的许可依据、选取与排除范围、校验清单详见 [知识库/参考资料/来源说明/红队与对抗/终端篡改与驱动滥用.md](../../../参考资料/来源说明/红队与对抗/终端篡改与驱动滥用.md)。

## 相邻目录

- 上级：[终端检测机制深挖](../README.md)
- 同批专题：[内核回调与驱动检测](../内核回调与驱动检测/README.md)、[用户态钩子与解除](../用户态钩子与解除/)、[直接与间接系统调用](../直接与间接系统调用/README.md)、[睡眠混淆与内存加密](../睡眠混淆与内存加密/)、[行为规避与环境指纹](../行为规避与环境指纹/README.md)
- 相邻方向：[免杀与终端规避](../../免杀与终端规避/README.md)、[EDR 对抗与终端监控](../../EDR对抗与终端监控/README.md)、[终端检测机制官方文档](../../终端检测机制官方文档/README.md)
- 检测规则：[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../检测响应/Windows日志分析/README.md)
- 来源说明：[终端篡改与驱动滥用](../../../参考资料/来源说明/红队与对抗/终端篡改与驱动滥用.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
