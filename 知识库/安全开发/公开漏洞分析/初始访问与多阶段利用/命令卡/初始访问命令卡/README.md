# 初始访问命令卡

本目录收录初始访问阶段的演练域名/证书隔离、AiTM 本地反向代理核对、边界设备登录门户指纹、第三方与 SaaS 供应链入口只读核对、邮件认证检查、绕过分析、文件容器与 HTML smuggling 下载链、脚本宿主/安装器、USB 物理媒介演练、ClickFix 类交互诱导、OAuth 同意/设备码与 ConsentFix 类链路、浏览器扩展与会话属性、邮箱规则与 OAuth 持久化、外部服务入口/TLS 与日志核对，以及协作平台和网关载体矩阵，面向自有域名、授权测试域、测试租户或隔离 DNS/SMTP/Windows/WSL 环境。查询类命令只读指定 DNS/Graph 或测试服务记录；模拟、写规则和探测类命令必须先获得目标所有者授权，且只在本地 mock 或书面授权的测试租户执行。

| 编号 | 命令卡 | 主题 |
| --- | --- | --- |
| R-IA-01 | [邮件认证检查.md](邮件认证检查.md) | SPF、DKIM、DMARC 记录查询与基本判读 |
| R-IA-02 | [演练环境.md](演练环境.md) | 测试域名/证书 SAN、邮件域与落地页隔离、代理日志与清理 |
| R-IA-03 | [AiTM演练.md](AiTM演练.md) | TLS 反向代理闭环、会话/代理日志、自定义 phishlet 与 lure 核对 |
| R-IA-04 | [OAuth同意钓鱼.md](OAuth同意钓鱼.md) | OAuth 设备码/授权码回调、应用注册、委托授权 grant、租户策略与目录审计 |
| R-IA-05 | [文件容器投递.md](文件容器投递.md) | LNK/OOXML/ISO/IMG/VHD/VHDX 容器构造、MOTW 与静态检查 |
| R-IA-06 | [HTML-smuggling.md](HTML-smuggling.md) | 浏览器端 base64/Blob 解码、下载链与静态特征 |
| R-IA-07 | [脚本宿主与安装器.md](脚本宿主与安装器.md) | cscript/mshta/Office 宏容器、下载链与安装器静态检查 |
| R-IA-08 | [边界设备核对.md](边界设备核对.md) | 边界设备及协作/邮件门户登录页响应头、指纹、自写模板与本地索引 |
| R-IA-09 | [USB与物理媒介.md](USB与物理媒介.md) | 卷/盘符、AutoRun 策略、VHD/VHDX/ISO 与物理媒介边界 |
| R-IA-10 | [第三方入口.md](第三方入口.md) | 供应商状态、GitHub App/仓库/Actions 权限、npm 与 OAuth 入口读取 |
| R-IA-11 | [ClickFix类交互诱导.md](ClickFix类交互诱导.md) | 伪造验证页、剪贴板权限与运行框交互判读 |
| R-IA-12 | [ConsentFix.md](ConsentFix.md) | OAuth 授权码本地回调、重放与错误回调分支、ConsentFix 类链路核对 |
| R-IA-13 | [协作平台载体.md](协作平台载体.md) | ICS、PDF、HTML/SVG 与二维码协作邀请载体的生成和静态检查 |
| R-IA-14 | [浏览器扩展与会话.md](浏览器扩展与会话.md) | 扩展清单、Native Messaging 主机与注册表、扩展包及 HTTP/HTTPS Cookie 属性 |
| R-IA-15 | [邮箱规则与OAuth持久化.md](邮箱规则与OAuth持久化.md) | Graph 邮件文件夹/收件规则、委托授权 grant、审计/登录日志与 Exchange 分支 |
| R-IA-16 | [邮件认证绕过分析.md](邮件认证绕过分析.md) | 原始邮件头、认证结果解析与配置薄弱点分析 |
| R-IA-18 | [设备码与PRT.md](设备码与PRT.md) | 设备码轮询/重放、id_token 声明、设备信任、条件访问与 PRT 边界 |
| R-IA-19 | [网关绕过载体.md](网关绕过载体.md) | HTML/SVG/PDF/二维码、加密 ZIP、Unicode 与 ICS 网关载体矩阵 |
| R-IA-20 | [外部服务入口.md](外部服务入口.md) | HTTP/HTTPS 头与表单、TLS 证书、API/JWT、登录日志与日志脱敏 |

## 判读要点

- 先固定要查询的域名和权威 DNS 服务器：SPF 可能通过 `include` 展开，DKIM 需要知道 `selector._domainkey`，DMARC 位于 `_dmarc` 子域；只查单一公开解析器可能受缓存影响。
- 多条 SPF 记录、`include` 链路过深、`+all`/缺失 `-all`、DKIM 公钥过短或缺失、DMARC `p=none` 只监控不拦截，都应记录原始记录和查询时间，不要只看单个在线评分页面。
- 邮件头分析以原始 `.eml` 的 `Authentication-Results`、`Received-SPF`、`DKIM-Signature` 和 `From`/`Return-Path` 为准；不同接收网关会重写或追加头，评估时要按实际收件路径核对对齐关系。
- 文件容器与脚本宿主类检查先固定样本哈希、容器结构和 MOTW/签名状态，再决定是否在隔离虚拟机中打开；不要直接运行未知 LNK、宏、HTA、安装器或镜像内程序。
- HTML smuggling 与 ClickFix 类页面以浏览器真实渲染和权限分支为准：自动点击通常没有用户激活，剪贴板写入可能返回 `NotAllowedError`；应记录页面、DOM、代理日志和用户交互步骤。
- USB/物理媒介演练要区分 subst 映射盘、虚拟磁盘镜像和真实可移动设备，核对 `NoDriveTypeAutoRun` 等策略；物理 BadUSB 只在专用硬件与书面授权下进行，结束后卸载镜像并清理盘符映射。
- OAuth/ConsentFix 类核对只在本地 mock 或书面授权的测试租户进行：观察授权码回调、state/nonce、PKCE、redirect URI 精确匹配、授权码单次兑换与同意记录；本地回环回调不代表真实身份提供商策略，测试结束清理测试应用与 token。
- 设备码与 PRT 核对要区分本地 mock 中的 `authorization_pending`/单次兑换/id_token 声明与真实租户的设备注册、条件访问和登录日志；本机未获取真实 PRT，不能把解码出的测试声明或设备字段当作可重放凭据。
- 浏览器扩展/会话与邮箱/授权持久化核对只读本地 fixture、注册表、Mock Graph 或授权测试租户：检查扩展权限、native host 清单/注册项、Cookie 属性、隐藏文件夹、收件规则、委托 grant、审计与登录日志；写规则只在本地 mock 中执行并回归清理，不触碰真实邮箱。
- 外部服务入口检查只扫描本地 mock 或书面授权目标：HTTP/TLS 头、表单、证书、JWT 声明、未认证/已认证 API 与测试日志脱敏分别核对；日志中出现密码/token 时立即移出报告，不能把本地 mock 的服务版本或日志字段当作生产告警。
- 协作平台与网关载体（ICS、PDF、HTML/SVG、二维码、加密 ZIP、Unicode 变体）先做静态类型、链接和字节检查，再在隔离环境渲染；本机输出只说明载体本身，不能代替 Teams/Slack 租户策略或邮件网关的真实拦截结论。
- 演练域名与 AiTM 环境只在本地隔离目录或书面授权测试域验证：核对测试证书 SAN、邮件域/落地页分离、反向代理 Host/Cookie/Set-Cookie/上游日志、会话重定向和收尾清理；evilginx2 仅验证自定义 phishlet 加载、hostname、enable 与 lure 创建，不能把测试 lure 发到公网或当作真实身份提供商结果。
- 边界设备登录门户核对只读取本地 mock 或授权测试目标的响应头、页面指纹和指定端口；whatweb/nmap/nuclei 与本地 searchsploit 结果都只是线索，需要结合厂商公告、补丁状态和资产归属核对，不能执行检索到的利用代码。
- 第三方与 SaaS 供应链入口核对使用只读 token 和脱敏证据文件：分别查看供应商状态/版本、GitHub App 安装与仓库范围、Actions 策略、npm 包元数据、OAuth 应用与委托 grant，并生成证据哈希；不得修改真实安装、仓库、包或权限。
- 所有测试邮件、DNS 记录、下载地址、脚本与容器只使用占位符或自有测试域/隔离目录，不在卡片、工单或日志中保留真实凭据、真实收件人、真实用户和未授权目标。

## 相关导航

- [初始访问与多阶段利用](../../README.md)
- [投递格式与恶意附件检测映射](../../投递格式与恶意附件/检测映射.md)
- [公开漏洞分析](../../../README.md)
- [Sigma 规则](../../../../../检测响应/Sigma规则/README.md)
- [Suricata 流量检测](../../../../../检测响应/Suricata流量检测/README.md)
- [RED-HANDOFF](../../../../../../RED-HANDOFF.md)

<!-- kb-navigation:start -->

- [AiTM演练.md](AiTM演练.md)
- [ClickFix类交互诱导.md](ClickFix类交互诱导.md)
- [ConsentFix.md](ConsentFix.md)
- [HTML-smuggling.md](HTML-smuggling.md)
- [OAuth同意钓鱼.md](OAuth同意钓鱼.md)
- [USB与物理媒介.md](USB与物理媒介.md)
- [协作平台载体.md](协作平台载体.md)
- [外部服务入口.md](外部服务入口.md)
- [文件容器投递.md](文件容器投递.md)
- [浏览器扩展与会话.md](浏览器扩展与会话.md)
- [演练环境.md](演练环境.md)
- [第三方入口.md](第三方入口.md)
- [网关绕过载体.md](网关绕过载体.md)
- [脚本宿主与安装器.md](脚本宿主与安装器.md)
- [设备码与PRT.md](设备码与PRT.md)
- [边界设备核对.md](边界设备核对.md)
- [邮件认证检查.md](邮件认证检查.md)
- [邮件认证绕过分析.md](邮件认证绕过分析.md)
- [邮箱规则与OAuth持久化.md](邮箱规则与OAuth持久化.md)

<!-- kb-navigation:end -->
