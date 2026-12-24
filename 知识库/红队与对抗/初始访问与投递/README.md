# 初始访问与投递

本目录为 RED-HANDOFF 扩展研究方向「初始访问与投递」等专题的入口与分组索引。各专题说明用于整理机制、核对条件、观测字段与授权环境验证步骤；未归档上游原文的页面，证据状态为文档核对。

<!-- red-candidate-topics:start -->

## 扩展研究方向专题（2026-12-24）

以下专题来自 [RED-HANDOFF.md](../../../RED-HANDOFF.md) 的扩展研究候选方向，已交付为独立说明；证据状态为文档核对。

- [邮件认证与投递链路](邮件认证与投递/README.md)：SPF/DKIM/DMARC/ARC/BIMI、网关与租户配置、原始邮件头、信封发件人与显示名差异；授权靶场与检测观测。
- [AiTM 与会话令牌](AiTM与会话令牌/README.md)：反向代理钓鱼、条件访问、设备信任、会话 Cookie/令牌窃取后的重用条件、日志与检测。
- [OAuth、设备码与同意钓鱼](OAuth与同意钓鱼/README.md)：应用注册、scope 与管理员同意、设备码流程、令牌持久化、租户策略与审计日志。
- [文件与容器格式投递](文件容器投递/README.md)：LNK/ISO/IMG/VHD/CHM/HTA/WSF/OneNote/Office 宏/XLL、MOTW、HTML smuggling 的触发条件与版本差异。
- [脚本宿主与安装器](脚本宿主与安装器/README.md)：PowerShell/CMD/mshta/msbuild/ClickOnce/MSI/MSIX/更新器/软件分发渠道的执行前提与痕迹。
- [边界设备与公开漏洞链](边界设备与公开漏洞/README.md)：VPN、防火墙、邮件网关、Exchange、SharePoint、Confluence 等入口的版本识别、公开 n-day 前置条件与补丁核对（授权资产）。
- [物理媒介与近场](物理与近场入口/README.md)：USB/BadUSB、无线/蓝牙/NFC、门禁与证件；仅限授权物理评估，记录范围、影响与恢复。
- [第三方与供应链入口](第三方与供应链入口/README.md)：托管服务商、外包账号、CI/CD、包仓库、GitHub App/OIDC、SaaS 集成与共享链接。

<!-- red-candidate-topics:end -->
