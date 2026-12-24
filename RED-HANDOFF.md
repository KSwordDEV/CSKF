# 进攻方向待办与交接清单

这里记录红队与进攻侧的研究问题、资料缺口、已完成公开归档和待执行的命令卡验证任务。公开资料已按方向存入 [红队与对抗](知识库/红队与对抗/README.md)，保留原文、配置、测试定义和中文注释。默认交付为静态材料；在提供可授权的靶场、可用工具与运行环境并确认授权范围时，接单在隔离环境做实测，预期、来源报告与实测证据在交接记录中分别保存。

资料沿用知识库的普通文件、直接链接、来源与许可约定。

认领规则：开工前先 `git fetch origin` 并确认目标行未标明认领；认领时把所在表的状态或认领列改写为 `认领中（<名字>，YYYY-MM-DD）`，只改本清单目标行并单独提交推送 `main`，推送成功后才开始交付，一次可认领任意数量。已有认领（含旧写法 `WangWei_CM认领`）保持有效，不覆盖、不迁移。push 被拒时重新 fetch：目标行已被他人认领先占则让出改选，仍空闲则重放自己的认领行后再推；有 `main` 写权限者自行整合并解决冲突，不强推。超过 7 天无提交或交接说明的认领，他人可在批次记录说明后收回。完成后删除该行，并在对应任务的交接记录中写明交付物与证据状态。未标认领的行可以直接认领。

## 请求进展记录

这里记录已经提出、需要归档或推进的进攻侧需求与当前状态。归档只表示公开材料已在库内，不代表已在本机执行、取得目标结果或完成验证。

| 记录日期 | 需求 | 实际状态 | 与现有方向的关系 |
| --- | --- | --- | --- |
| 2026-12-22 | [gRPC 与网关边界](知识库/Web安全/gRPC与网关边界/README.md) | 已归档 gRPC 协议文档、grpc-go 和 grpc-gateway 源码，补充方法授权、服务身份和转码检测说明。52 份原文通过 SHA-256 校验，未运行服务或检测规则 | 浏览器、协议与网关边界 |
| 2026-12-22 | [GraphQL 权限与预算](知识库/Web安全/GraphQL权限与预算/README.md) | 已归档 GraphQL 规范、传输草案和 graphql-js 源码，补充字段授权、执行预算与订阅检测说明。38 份原文通过 SHA-256 校验，未运行服务或检测规则 | 浏览器、协议与网关边界 |
| 2026-12-22 | [WebSocket 连接与消息](知识库/Web安全/WebSocket连接与消息/README.md) | 已归档 3 份 RFC 和 coder/websocket 固定版本源码，补充机制拆解与检测映射。仅静态核对，未运行协议测试或检测规则 | 浏览器、协议与网关边界 |
| 2026-12-20 | 批量搜集、归档隐藏恶意载荷、进程注入、持久化、凭据获取、C2 与终端规避相关公开资料 | 已归档 Atomic Red Team 等公开测试定义、C2 框架文档、开源工具手册、公开文章与微软官方机制文档，入口见 [红队与对抗](知识库/红队与对抗/README.md)；未在本机执行载荷或攻击命令，未做有效性实测 | 覆盖下表全部方向；各方向 README 列出已归档材料、中文注释和剩余缺口 |
| 2026-12-20 | 为批量采集吾爱破解、CSDN、看雪等站点文章而绕过 WAF 或反自动化限制 | 未执行绕过；公开页面按站点访问规则采集。CSDN、看雪已停，吾爱此前实收后在新的列表请求触发挑战，现也停止正文与列表同族；不标作目标批次已取得全文 | 保留实际失败和未请求项，不附绕过方法、载荷或部署步骤；离线工具与可访问来源扩充另行交付 |

## 待推进方向与已归档材料

| 方向 | 希望回答的问题 | 当前需要补齐的框架材料 | 当前状态 |
| --- | --- | --- | --- |
| 免杀与终端检测规避 | 如何定义检测范围、漏报和环境差异，使评测结果可复查？ | 产品及引擎版本矩阵、隔离环境说明、样本来源与处理规范、误报/漏报的证据格式；先收公开研究和防守侧观测 | 已归档 Atomic Red Team T1027/T1140/T1218 等测试定义与 [免杀与终端规避](知识库/检测响应/免杀与终端规避/README.md) 注释；未执行、待补版本矩阵与实测 |
| 对抗 EDR 与终端监控 | 哪些观测缺口来自配置、采集覆盖或产品行为，哪些只是实验错误？ | 监控组件模型、遥测依赖、健康状态、失效后的恢复与告警记录规范 | 已归档 Atomic 相关测试、微软 AMSI/ETW 文档与研究文章，见 [EDR 对抗与终端监控](知识库/检测响应/EDR对抗与终端监控/README.md)；未执行、待补遥测实测 |
| 内存驻留与进程内执行研究 | 怎样描述执行环境、内存痕迹与检测证据，避免只靠截图下结论？ | 操作系统/架构矩阵、实验进程模型、内存证据说明、崩溃及清理记录；可先补正常机制与取证材料 | 已归档 T1055/T1620 等测试定义与 [内存驻留与进程执行](知识库/检测响应/内存驻留与进程执行/README.md) 注释；未执行、待补调试与内存取证证据 |
| 隐蔽持久化与启动链研究 | 如何记录某机制的触发范围、可见性、生命周期和恢复结果？ | 生命周期模型、系统状态差异、审计字段、卸载与回滚证据；与正常自动启动机制清楚对应 | 已归档 T1547/T1053/T1543/T1546/T1136/T1098 等测试定义与 [持久化与启动链](知识库/检测响应/持久化与启动链/README.md) 注释；未执行、待补卸载回滚实测 |
| 隐蔽控制通道与远程任务框架 | 如何描述通道边界、任务授权、审计、隔离和停止条件？ | 通信模型、任务状态机、可观察网络与主机事件、可停止性和数据处理约定 | 已归档 Sliver、Caldera、Stockpile 文档、配置与能力 YAML，见 [控制通道与远程任务](知识库/网络流量/控制通道与远程任务/README.md)；未部署运行、待补隔离实测 |
| 针对真实用户的凭据获取与交互诱导 | 怎样在不涉及真实凭据的演练材料中评估身份流程与响应？ | 虚构身份与同意流程、模拟提交数据、事件关联、账户恢复与通知证据 | 已归档 T1003/T1552/T1555/T1558/T1110 等测试定义、凭据工具文档与 [凭据获取与身份攻击](知识库/身份权限/凭据获取与身份攻击/README.md) 注释；仅用上游占位值，未采集真实凭据、未执行 |
| 多阶段漏洞武器化与部署链 | 如何把公开研究的依赖条件、版本组合与每一步证据分开核实？ | 固定版本依赖图、失败条件、影响判断、检测与补丁关联；先接公开补丁及局部 Sandbox 材料 | 已归档 T1566/T1204/T1059/T1021/T1570 测试定义、Vulhub 多阶段环境与 [初始访问与多阶段利用](知识库/安全开发/公开漏洞分析/初始访问与多阶段利用/README.md) 注释；未部署环境或发起利用 |

提案按内容、目标环境、影响与可核验性逐项审阅。可以独立贡献机制图、公开原文、环境矩阵、检测、修复或失败案例，提案通过前不计为已完成覆盖。

## 2026-12-23 全库审查补充缺口

本节于 2026-12-23 根据全库审查补充，初始状态均为 `候选`。只登记与已有 15 组方向、前线扩展、扩展二、方法论待办、命令卡表及 [RED-C2X-HANDOFF.md](RED-C2X-HANDOFF.md) 查重后仍未覆盖的事项；C2、免杀与白加黑代码卡由 RED-C2X-HANDOFF 负责，本节不重复。编号 `R-AUDIT-xx` 仅用于本批查重后的顺序索引，可逐行认领。

### 方法论、行动工程与评估

| 编号 | 方向/问题 | 需要补的交付物 | 建议落点 | 状态 |
| --- | --- | --- | --- | --- |
| R-AUDIT-01 | 红队失败案例与复盘方法 | 失败类型与根因分类、证据与时间线复核、OPSEC/工具/流程改进项、脱敏复盘模板与再测判据 | `知识库/红队与对抗/方法论/评估/失败复盘.md` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-02 | 钓鱼设施预热与投递节奏（补充 R-OPS-02） | 域名与邮箱预热、声誉建立、SPF/DKIM/DMARC 分阶段配置、发送节奏、退信/隔离观测与收尾清理 | `知识库/红队与对抗/方法论/基础设施/投递设施.md` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-03 | 侦察与资产发现方法 | 被动/主动侦察流程、DNS/证书/ASN/云资产/子域发现、端口服务与版本识别、来源置信度与去重记录 | `知识库/网络流量/网络与内网移动/侦察与资产发现/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-04 | Defense Impairment 战术专题索引（补充已有 EDR 削弱/BYOVD/内核回调行） | 对齐 ATT&CK Defense Impairment 子技术的索引，补非 EDR 控制削弱（日志、备份、防火墙、审计策略、安全代理停服）的机制、恢复与审计证据 | `知识库/红队与对抗/方法论/ATT&CK/DefenseImpairment索引.md` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-65 | 社工话术、pretext 与人工诱导演练 | 邮件、电话、短信与聊天 pretext 剧本、失败与拒绝分支、授权与影响记录、演练复盘、深伪在社工中的识别与使用边界（基础设施预热见 R-AUDIT-02，OSINT/深伪技术见 R-AUDIT-57） | `知识库/红队与对抗/方法论/社会工程/` | 认领中（WangWei_CM，2026-12-23） |

### Web 红队与 RAR 缺口

| 编号 | 方向/问题 | 需要补的交付物 | 建议落点 | 状态 |
| --- | --- | --- | --- | --- |
| R-AUDIT-05 | Web 缓存投毒与缓存欺骗 | 缓存键/Vary/未认证响应/Host 与路径混淆机制、CDN 与应用缓存差异、检测与修复核对 | `知识库/Web安全/缓存与CDN/缓存投毒与欺骗/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-06 | 单包攻击与 TOCTOU 竞态测试 | HTTP/2 单包并发、限流与配额竞态、TOCTOU 文件/权限检查窗口的复现条件与失败记录 | `知识库/Web安全/竞态与幂等/单包与TOCTOU/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-07 | 业务逻辑与支付链路 | 订单/优惠券/退款/回调/对账状态机、幂等与重放、金额与并发校验缺口、公开根因案例 | `知识库/Web安全/业务逻辑/支付链路/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-08 | WAF/IDS 绕过与 ModSecurity/SecRule+CRS 规则编写 | 规则语法与阶段、CRS 规则集与排除项、解析差异/编码/请求走私绕过、规则测试与误报语料 | `知识库/Web安全/代理与请求解析/WAF与WAF规则/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-09 | 限流、验证码与 OTP 绕过（含 API 限流算法与网关配置） | 固定/滑动/令牌桶与网关限流配置、验证码与 OTP 重放/枚举/绕过条件、API 配额与失败分支 | `知识库/Web安全/限流与验证码/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-10 | 登录、密码重置与账户接管链路 | 登录流程、令牌/邮箱/手机号绑定、密码重置与回调污染、会话固定/接管条件及检测 | `知识库/Web安全/登录与账户接管/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-11 | CSP 与安全响应头绕过 | CSP 策略与 nonce/hash/dynamic 绕过、安全头缺失与冲突、浏览器版本差异与验证方法 | `知识库/Web安全/浏览器边界/CSP与安全响应头/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-12 | 源码与配置泄露 | Git/备份/环境变量/调试接口/构建产物泄露面、云存储与 CI 残留、发现方法与修复核对 | `知识库/Web安全/案例与补丁/源码与配置泄露/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-13 | 前端与服务端渲染攻击面（Next.js Server Actions、RSC、Image Optimization SSRF） | Server Actions 授权与绑定、RSC 数据流与序列化、Image Optimization/中间件 SSRF 的前提、版本与补丁 | `知识库/Web安全/前端与服务端渲染/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-14 | 子域接管中文机制与复核 | 悬空 CNAME/NS/A 记录、云静态托管与 SaaS 域名声明流程、接管验证方法与所有者确认证据 | `知识库/网络流量/网络与内网移动/侦察与资产发现/子域接管/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-15 | LDAP/XPath/SSTI 注入测试方法 | 过滤与属性构造、XPath 查询边界、模板上下文与沙箱逃逸条件、与 SQL/ORM 边界的分工 | `知识库/Web安全/漏洞机制与输入边界/注入测试方法/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-16 | CDN 绕过、源站发现与 HTTP/2/H3 边缘差异 | 源站 DNS/证书/历史记录发现、CDN 回源与缓存规则差异、HTTP/2/HTTP/3 与边缘解析差异 | `知识库/Web安全/缓存与CDN/CDN绕过与源站发现/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-17 | WebShell 管理工具与查杀（菜刀/蚁剑/冰蝎/哥斯拉） | 各工具通信与载荷特征、加密/流量形态对比、服务端线索与查杀规则、授权样本处理规范 | `知识库/检测响应/WebShell与后门检测/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-18 | Tomcat manager 默认口令与 AJP 暴露场景（Ghostcat 原理与修复已覆盖） | 补 manager 应用与角色配置、AJP 端口暴露面、默认口令与加固核对；Ghostcat 见 `知识库/安全开发/公开漏洞分析/初始访问与多阶段利用/04-Vulhub多阶段环境前提利用链与修复.md` | `知识库/Web安全/服务端框架/Tomcat/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-19 | BeEF 浏览器利用框架中文教程 | 安装与模块、挂钩与会话管理、客户端攻击场景、授权边界与日志观测 | `知识库/Web安全/浏览器边界/BeEF教程/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-20 | Redis/MongoDB/Elasticsearch 未授权攻击面 | 默认端口与无认证配置、写文件/模块加载/脚本执行条件、版本差异、加固与暴露面核查 | `知识库/数据库/未授权访问面/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-21 | Burp/Nessus/AWVS 场景卡与证据规范 | 工具配置、扫描策略与范围限制、结果复核与误报处理、报告字段和证据保存格式 | `知识库/Web安全/操作命令卡/工具场景/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-22 | 网络安全法、等保2.0 与个人信息保护法合规基线 | 授权与测评边界、等级保护条款映射、日志与个人信息处理要求、跨境与删除场景的合规核对表 | `知识库/安全开发/应用安全工程/安全治理与合规/法规基线/` | 认领中（WangWei_CM，2026-12-23） |

### 身份、AD 与企业身份

| 编号 | 方向/问题 | 需要补的交付物 | 建议落点 | 状态 |
| --- | --- | --- | --- | --- |
| R-AUDIT-23 | AdminSDHolder、DSRM 等域内持久化机制（SID History 见已有行） | 受保护对象与权限继承、AdminSDHolder 同步、DSRM 账户与恢复模式、变更审计与检测误报 | `知识库/身份权限/凭据获取与身份攻击/ActiveDirectory攻击面/域内持久化/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-24 | LAPS 与 gMSA 凭据管理 | LAPS 读取权限与轮换流程、旧版/新版差异、gMSA 密码读取服务与权限条件、审计与加固 | `知识库/身份权限/凭据获取与身份攻击/ActiveDirectory攻击面/LAPS与gMSA/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-25 | ADCS ESC17 及后续变体补核 | 对照 ESC9–16 已有行补 ESC17 等新变体的条件、模板/CA 配置、补丁与检测，并注明版本时点 | `知识库/身份权限/凭据获取与身份攻击/ActiveDirectory攻击面/ADCS_ESC/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-26 | Entra ID 攻击链：ROPC 喷射、PIM 与跨租户/B2B | 传统认证与 ROPC 前提、PIM 激活/审批绕过、跨租户与 B2B 信任、条件访问与日志对应 | `知识库/身份权限/凭据获取与身份攻击/EntraID攻击链/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-27 | SAML 攻击视角：XSW、签名剥离、注释注入与重放 | XML 签名覆盖范围、包装与断言替换、签名剥离/注释注入条件、重放窗口与修复检测 | `知识库/Web安全/SAML集成/攻击视角/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-28 | 凭据跨系统重用与撞库/喷洒链 | 同主体跨系统密码/令牌重用、撞库与喷洒限速差异、泄露凭据验证边界与检测告警 | `知识库/身份权限/凭据获取与身份攻击/凭据重用/` | 认领中（WangWei_CM，2026-12-23） |

### 主机端点（Windows、Linux 与 macOS）

| 编号 | 方向/问题 | 需要补的交付物 | 建议落点 | 状态 |
| --- | --- | --- | --- | --- |
| R-AUDIT-29 | Windows 枚举与发现机制 | 本地账户/组/服务/进程/补丁/策略/共享/会话枚举来源，原生命令与接口差异、日志与权限要求 | `知识库/Windows/Windows端点攻防/Windows枚举/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-30 | Windows 容器隔离与逃逸面 | 容器基础镜像与隔离模式、宿主/容器权限边界、命名管道/挂载/网络暴露、版本与逃逸条件 | `知识库/Windows/Windows端点攻防/Windows容器/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-31 | Windows 凭据存储入口：Credential Manager、DPAPI 与服务账户凭据 | 凭据管理器条目与 DPAPI 保护范围、机器/用户主密钥、服务账户与 LSA 存储、提取前提与审计 | `知识库/Windows/Windows端点攻防/Windows凭据存储/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-32 | Linux 内核与本地提权公开漏洞专题（Dirty Pipe/PwnKit/overlayfs/io_uring/nftables 等） | 版本与补丁条件、触发前提、公开 PoC 与修复核对、隔离复现窗口和检测/取证线索 | `知识库/Linux/Linux攻击面/内核漏洞专题/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-33 | Linux 主机枚举与发现机制 | 用户/组/capability/sudo/服务/定时任务/挂载/网络/包信息枚举来源、权限要求与日志痕迹 | `知识库/Linux/Linux攻击面/主机枚举/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-34 | macOS dylib 注入/劫持与桌面应用加载链 | DYLD 环境变量与运行时限制、弱链接/搜索路径、签名与 hardened runtime 影响、版本差异与检测 | `知识库/移动安全/macOS攻击面/dylib注入与加载链/` | 认领中（WangWei_CM，2026-12-23） |

### 网络基础设施与协议

| 编号 | 方向/问题 | 需要补的交付物 | 建议落点 | 状态 |
| --- | --- | --- | --- | --- |
| R-AUDIT-35 | 边界 SSL-VPN/防火墙设备 CVE 矩阵 | Cisco ASA、Fortinet FortiOS、Citrix NetScaler、Ivanti、Palo Alto GlobalProtect、SonicWall、F5、VMware vCenter/ESXi 的版本—CVE—前提—补丁—检测矩阵 | `知识库/网络流量/网络基础设施攻击面/边界设备CVE矩阵/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-36 | 网络分段绕过与 IPv6 双栈隔离逃逸 | VLAN/ACL/微隔离策略绕过条件、双栈与隧道绕行、IPv6 RA/DHCPv6/邻居发现与隔离设备配置差异 | `知识库/网络流量/网络基础设施攻击面/分段绕过与IPv6/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-37 | NTP 与时间同步攻击面 | 时间源与认证配置、伪造/偏移对 Kerberos、日志时间线与 TLS 的影响、检测与加固 | `知识库/网络流量/网络基础设施攻击面/NTP时间同步/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-38 | DNS rebinding 与解析层攻击 | DNS rebinding 浏览器/服务端前提、TTL 与解析器差异、缓存投毒与 DoH/DoT 绕过、应用出口校验 | `知识库/网络流量/网络基础设施攻击面/DNS重绑定与解析攻击/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-67 | IEC 61850/GOOSE/SV 变电站协议补充 | IEC 61850 MMS、GOOSE 与 SV 报文机制、抓包与只读核查、异常注入前提与检测观测（通用工控清单见既有 OT/ICS 行） | `知识库/网络流量/IoT与OT安全/工控协议命令卡/` | 认领中（WangWei_CM，2026-12-23） |

### 云、容器与虚拟化

| 编号 | 方向/问题 | 需要补的交付物 | 建议落点 | 状态 |
| --- | --- | --- | --- | --- |
| R-AUDIT-39 | Azure DevOps、ARM/Bicep 与托管身份提权 | 服务连接与代理池权限、流水线变量/审批绕过、ARM/Bicep 模板与角色分配、托管身份滥用与日志 | `知识库/云与容器/Azure/AzureDevOps与ARM提权/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-40 | ECS/EKS 任务角色与 Pod Identity 滥用 | 任务角色/服务账户令牌获取、工作负载身份绑定、网络与元数据暴露、权限边界与审计 | `知识库/云与容器/容器与云原生/工作负载身份滥用/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-41 | Proxmox 与 KVM 虚拟化攻击面 | 管理面与认证、集群/存储/迁移接口、虚拟机与宿主权限边界、快照/备份与版本差异 | `知识库/云与容器/虚拟化安全/Proxmox与KVM/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-42 | 云取证与事件重建 | CloudTrail/Azure/GCP 审计与控制面日志、资源删除与保留策略、跨账号/跨服务时间线重建与证据缺口 | `知识库/云与容器/云取证与事件重建/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-43 | 容器运行时检测（自写规则与逃逸行为检测） | 自写检测规则、逃逸与异常挂载/特权/命名空间行为观测、规则测试与误报语料、与已有逃逸机制链接 | `知识库/云与容器/容器与云原生/容器运行时检测/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-44 | SaaS 平台专项：Okta、Salesforce、Atlassian、Snowflake | 各平台管理员角色、SAML/SCIM/API 令牌、集成与工作流滥用、审计日志与租户隔离差异 | `知识库/云与容器/云SaaS红队/SaaS平台专项/` | 认领中（WangWei_CM，2026-12-23） |

### 移动、桌面、二进制与新兴方向

| 编号 | 方向/问题 | 需要补的交付物 | 建议落点 | 状态 |
| --- | --- | --- | --- | --- |
| R-AUDIT-45 | iOS 应用包（IPA）、越狱、ATS 与 dylib 注入 | IPA 结构与签名、越狱环境与检测、ATS 配置与证书固定、dylib 注入与 Keychain 访问、MASVS 对照 | `知识库/移动安全/iOS攻击面/应用包与越狱/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-46 | Thick client 桌面客户端攻击面 | 本地信任边界、更新与插件加载、IPC/本地服务、反调试与凭据缓存、抓包与协议重放条件 | `知识库/桌面客户端/ThickClient攻击面/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-47 | 智能合约安全与 Foundry PoC | Solidity/EVM 常见漏洞类、Foundry 测试与复现结构、链上证据与影响边界、审计与修复核对 | `知识库/安全开发/智能合约与区块链安全/Foundry与合约安全/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-66 | Android 无障碍服务滥用、银行木马与移动恶意样本动态行为 | 无障碍服务权限与滥用面、覆盖层/短信/通知拦截、银行木马常见行为链、样本隔离动态分析与检测遥测（逆向与固定绕过见 R-AUDIT-45） | `知识库/移动安全/安卓/恶意行为与检测/` | 认领中（WangWei_CM，2026-12-23） |

### AI、数据、隐私与密码学

| 编号 | 方向/问题 | 需要补的交付物 | 建议落点 | 状态 |
| --- | --- | --- | --- | --- |
| R-AUDIT-48 | 越狱技术族与评测语料（多轮、many-shot、编码混淆） | 越狱方法分类与适用模型、编码/多语言/多轮组合、评测集与成功判据、防护与拒绝边界 | `知识库/AI应用/越狱技术族/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-49 | OWASP Agentic ASI 2026 与代理身份安全 | ASI 风险项清单、代理身份/权限/工具与记忆边界、场景映射与验证方法、与 LLM Top 10 差异 | `知识库/AI应用/Agentic安全/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-50 | Markdown/OOB 外泄与 ASCII smuggling | Markdown 图片/链接与外部回调、不可见字符/同形字符编码、渲染端与出口日志观测、防护与检测 | `知识库/AI应用/AI数据外泄/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-51 | MCP 工具描述投毒与 OAuth 令牌直通 | 工具元数据注入与信任边界、OAuth 令牌传递/直通条件、服务端校验与日志、隔离与最小权限 | `知识库/AI应用/AI应用与代理边界/MCP安全深化/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-52 | AI 评测工具（garak、promptfoo、PyRIT） | 工具能力与测试用例组织、评测报告与复现格式、许可与依赖、与自有语料的对接方式 | `知识库/AI应用/安全评测工具/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-53 | 模型供应链加载期利用（恶意权重/序列化） | 权重与 pickle/序列化格式风险、加载器与反序列化前提、签名/哈希校验、版本差异与检测 | `知识库/AI应用/模型供应链加载安全/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-54 | 模型窃取与成员推断 | 查询接口与提取边界、成员推断与隐私评估方法、防御/脱敏与水印、证据与伦理边界 | `知识库/AI应用/模型隐私与窃取/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-55 | AI 生成代码安全 | 代码生成中的不安全模式、依赖与密钥泄露、审查清单与测试方法、来源与责任边界 | `知识库/AI应用/AI生成代码安全/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-56 | 隐私攻击：重识别、k-匿名与差分隐私 | 重识别路径与准标识符、k-匿名/差分隐私参数与失效条件、发布数据评估与合规边界 | `知识库/安全开发/应用安全工程/数据安全与隐私/隐私攻击/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-57 | 图像地理定位、OSINT 与深度伪造 | 图像元数据/视觉线索与地理定位方法、开源情报交叉验证、深度伪造识别与社工风险、授权边界 | `知识库/数字取证/开源信息调查/图像地理定位与深伪/` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-58 | 密码学攻击与 CTF（Padding Oracle、CBC 翻转、长度扩展、弱随机、RSA 共模） | 各类攻击原理与前提、可复现 CTF/PoC 环境、填充与 MAC 校验差异、修复与检测说明 | `知识库/安全开发/密码学基础/攻击与CTF/` | 认领中（WangWei_CM，2026-12-23） |

### 资料质量与导航（非攻击方向）

下表为 2026-12-23 全库审查的文档质量与导航项；RAR 章节 10 项缺口已逐项落在 R-AUDIT-08/09/10/16/17/18/19/20/21/22，不再重复登记。

| 编号 | 方向/问题 | 需要补的交付物 | 建议落点 | 状态 |
| --- | --- | --- | --- | --- |
| R-AUDIT-59 | 33 个一行标题空壳目录补内容 | 逐目录补机制正文、来源与许可、目录导航；无法补内容者登记原因并清理标注 | 对应 33 个空壳目录的 `README.md` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-60 | 32 个 README、167 处断链修复 | 逐条核对并修复相对链接、目标重命名或删除项，输出核对清单与剩余无法解析项 | 对应 `README.md` 与 `项目文档/` 审查记录 | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-61 | 55 组重复 Markdown 去重 | 按内容哈希与语义分组，保留唯一正文，其余改相对链接或清理暂存副本，不删除唯一原件 | 全库对应重复文件 | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-62 | 33 个空壳目录清理/标注 | 复核空壳目录是否已有材料或应建目录，给出保留/合并/删除标注及维护者确认记录 | 对应目录与 `项目文档/` 审查记录 | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-63 | `知识库/Linux/Linux与内核攻防/` README 补齐 | 补齐目录说明、已有文章导航、缺口与来源许可，链接到 Linux 攻击面相关方向 | `知识库/Linux/Linux与内核攻防/README.md` | 认领中（WangWei_CM，2026-12-23） |
| R-AUDIT-64 | 导航过期说明与未完成项登记 | 标记与本轮导航修复不同步的旧说明、待维护者合并的授权/目录项，避免与已完成导航混用 | 相关 `README.md` 与 `项目文档/` 导航说明 | 认领中（WangWei_CM，2026-12-23） |

## 2026-12-23 深度补齐方向清单（11 方向普查，红队）

来源：2026-12-23 用 CodeBuddy CLI 只读子代理对 11 个方向做覆盖审查；子代理输出为 TMP 编号，本表统一重编号为 `R-DEEP-001` 起。初始状态均为 `候选`。`红/蓝` 双归属条目同时进入红队清单与蓝队清单，蓝队侧在交付重点末尾补检测观测说明。建议落点中未带顶级目录的短路径（如 `上游原文/`、`命令卡/...`）需按同方向主目录补全；`.../` 已展开为完整目录。动手前按本文件顶部认领规则改为 `认领中（<名字>，YYYY-MM-DD）`。本清单不替代原 R-AUDIT/R-FRM 条目，重叠处在“与现有条目关系”列标注。

### 覆盖审查摘要

#### 1. IoT 设备全链路与消费级 IoT

- **已有深度（目录、md 数量、代表性文件）**：
  - `知识库/网络流量/IoT与OT安全/`：2 个源码级专题。`Mosquitto消息代理解析与ACL边界/`（mosquitto v2.1.4，90 个上游文件+SHA256SUMS，含 `机制与源码拆解.md`、`检测映射.md`、5 篇 `拆解注释/`）与 `OPCUA安全机制/`（open62541 v1.5.11，90 个上游文件+SHA256SUMS，同结构）；另 `工控协议命令卡/` 共 15 个 md（11 张 R-OT-01..09/11/12 命令卡、1 张 `代码卡/协议fuzz.md`、3 个 README，代表 `OT检测.md`、`安全边界.md`），均为工控侧。
  - 邻近可复用：`知识库/供应链/构建与发布信任链/TUF元数据验证与更新边界/`（python-tuf v7.0.1 源码级）、`知识库/身份权限/证书身份与运维/`（RFC 5280/8555 等原文）、`知识库/云与容器/容器与云原生/云身份与OAuth滥用/拆解注释/01-RFC8628设备授权流程逐节对照.md`。均非设备侧 IoT。
- **仅命令卡/空壳/README**：
  - `知识库/二进制/固件与硬件安全/` 18 个 md：13 张 R-HW-01..13 命令卡（`binwalk提取.md`、`固件仿真.md`、`签名与更新.md` 等）、1 张 R-HW-14 `代码卡/嵌入式fuzz.md`、4 个 README；无机制/源码拆解、无检测映射。
  - `知识库/网络流量/无线与射频安全/命令卡/无线命令卡/` 16 张卡（含 `BLE分析.md`、`Zigbee.md`、`检测观测.md`），证据状态多为文档核对，无协议栈源码拆解。
  - `知识库/移动安全/安卓/` 下 4 个 README 空壳（数据存储、网络通信、应用加固与检测、逆向分析），0 篇正文；`知识库/网络流量/防守检查命令卡/` 0 个 md。
- **完全缺失**：Grep 在 `知识库/` 对 CoAP、LwM2M、Matter、ONVIF、OpenWrt、Tuya、ESP32/FreeRTOS、NVR、LoRaWAN、AWS/Azure IoT、HomeKit、配网、智能家居、物联网均无专题命中（仅零散出现在 curl 端口表、Windows SSDP 基线、WAMR 发行说明等）。设备侧 RTOS/嵌入式 Linux 与启动链、配网与本地发现、云 IoT 平台与设备身份、App-设备-云信任链、摄像头/NVR、路由器/网关、设备 OTA、消费级 IoT 资产与流量检测映射均属真缺。
- **HANDOFF 已有相关条目与被遗漏处**：
  - RED：`R-AUDIT-67` IEC 61850/GOOSE/SV 变电站协议补充（仅工控增量）。
  - BLUE：`B-HW-01` 固件成分与 SBOM 核对；`B-HW-02` 固件签名与安全启动；`B-HW-03` 调试接口与熔丝状态；`B-HW-04` Flash 写入保护与备份；`B-HW-05` 固件默认凭据与密钥核查；`B-HW-06` 更新机制与回滚检查；`B-HW-07` 仿真与测试边界；`B-HW-08` OT/IoT 资产与配置基线；`B-RF-05` 蓝牙与 BLE 异常活动；`B-AUDIT-27` OT/IoT 协议检测观测（仅 Modbus/DNP3/BACnet/S7）；`B-CHK-32` 网络设备管理面；`B-NET-11` 网络设备日志检查。
  - 遗漏：RED 中「硬件、固件与嵌入式」「无线、射频与车联网」「OT/ICS 与工控」「网络设备漏洞与固件」仅为一句大方向；R-HW-01..14、R-OT-01..12、R-RF-01..16 已交付并退表，仅留卡内索引。消费/工业 IoT 全链路与 App-云侧在两份清单均无编号条目。

#### 2. OT/ICS 与工控系统

- 已有深度（目录、md 数量、代表性文件）：
  - OT 内容全部集中在 `知识库/网络流量/IoT与OT安全/`，约 217 个文件、47 个 `.md`，仅 3 个子目录。
  - 2 个源码级专题（各 90 个上游文件 + 5 篇拆解注释 + 机制主文 + 检测映射 + README，证据状态均为「静态摘录/文档核对」，未执行）：`OPCUA安全机制/`（open62541 v1.5.11，MPL-2.0，代表文件 `机制与源码拆解.md`、`检测映射.md` C1～C9）；`Mosquitto消息代理解析与ACL边界/`（v2.1.4，代表文件 `机制与源码拆解.md`、`检测映射.md` C1～C9）。配套来源说明在 `知识库/参考资料/来源说明/红队与对抗/` 2 份。
  - 11 张命令卡 + 1 张代码卡（`工控协议命令卡/README.md` 登记 R-OT-01..12，均「靶场实测」，本地仿真端点、只读/回环）：`Modbus.md`、`S7comm.md`、`DNP3.md`、`IEC104.md`、`OPCUA.md`、`EtherNetIP.md`、`BACnet.md`、`PLC管理面.md`、`测绘与分区.md`、`OT检测.md`、`安全边界.md`、`代码卡/协议fuzz.md`。
  - 外围复用：`OT检测.md:39` 引用 Suricata 的 `Modbus字段`、`DNP3字段`、`ENIP与CIP字段`，但本地阅读章节未落盘（仅见 `知识库/检测响应/网络入侵检测/Suricata官方手册/SHA256SUMS`）；`测绘与分区.md:31` 仅一句话映射 IEC 62443 区域与管道。
- 仅命令卡/空壳/README：
  - Modbus/TCP、S7comm、DNP3、IEC 104、EtherNet/IP、BACnet 各仅 1 张只读识别/总召卡，无机制长文、上游原文、检测映射或配置拆解。
  - `IoT与OT安全/README.md` 仅 3 条导航；`工控协议命令卡/README.md`、`代码卡/README.md` 为索引；`工控协议命令卡/PLC管理面.md` 只是通用 HTTP 标题/证书核对，无具体厂商平台。
  - `B-AUDIT-27`、`B-HW-08` 建议落点 `知识库/网络流量/防守检查命令卡/`、`固件检查卡/` 中无 OT 检查卡；`RED-HANDOFF.md:598` 建议落点 `OT与ICS/` 未建立；`RED-HANDOFF.md:102` 的 R-AUDIT-67 只是指向命令卡目录的一句话条目。
- 完全缺失：电力（IEC 61850 MMS/GOOSE/SV、IEC 61968/61970 CIM、IEEE C37.118、IEC 62351）；工业以太网与现场总线（PROFINET、PROFIBUS、EtherCAT、CC-Link、DeviceNet、HART/WirelessHART/ISA100、Modbus RTU）；PLC/HMI/SCADA 平台（TIA/S7/WinCC、Studio 5000/FactoryTalk、Schneider、MELSEC、Omron、Ignition、Historian）；SIS；OT 恶意软件与案例（Industroyer、Triton、Pipedream）；IEC 62443/NIST SP 800-82/Purdue 正式条款与纵深防御；Nozomi/Claroty 及开源被动监测；油气、水务、制造、矿山、港口行业场景（仅 `IEC104.md:37` 一句变电站告警方向）。
- HANDOFF 已有相关条目（编号+主题）与被遗漏处：
  - `R-AUDIT-67` IEC 61850/GOOSE/SV 变电站协议补充（候选，仅一句话，无正文）；`R-OT-01..12` 已完成并从清单移除（`工控协议命令卡/README.md`、`RED-HANDOFF.md:711` 仅存 R-OT-10 代码卡说明）；`R-FRM-01` ATT&CK 四矩阵层级目录（含 ICS）；`R-IMP-01` 影响模拟边界（含 ICS 操纵）；`RED-HANDOFF.md:598`「OT/ICS 与工控」扩展二方向行（无编号，仅列既有协议名）；`RED-HANDOFF.md:643` ATT&CK ICS 矩阵来源行（无编号）；`B-HW-08` OT/IoT 资产与配置基线；`B-AUDIT-27` OT/IoT 协议检测观测；`B-RF-07` 车载 CAN 异常观察（相邻）。
  - 遗漏：R-AUDIT-67 只覆盖变电站协议命令卡，未覆盖 CIM/C37.118/62351；蓝队仅 2 条泛化条目，缺 SIS、平台日志、被动监测、行业基线与合规条款；上述扩展二方向行未细分到具体标准/版本/证据形态。

#### 3. 无线通信、蜂窝、卫星与定位

- 已有深度（目录、md 数量、代表性文件）：
  - `知识库/网络流量/无线与射频安全/` 共 19 个 md：3 个 README + 16 张命令卡（R-RF-01..16，位于 `命令卡/无线命令卡/`）；证据状态 15 张`文档核对`、1 张`靶场实测`（`CAN总线.md`）。代表：`WPA离线测试.md`（`hcxdumptool`/`hcxpcapngtool`/`hashcat -m 22000`）、`aireplay.md`、`airodump.md`、`SDR接收.md`（`rtl_sdr`/`gqrx`/GNU Radio 入口）、`检测观测.md`（deauth/disassoc/EAPOL/PMKID 离线过滤）。WPA3/SAE/PMF/802.11w/WIDS 仅作为“抓不到握手”“客户端不掉线”的失败分支出现，无机制正文。
  - 目录外可复用片段 4 类：`知识库/身份权限/凭据获取与身份攻击/口令攻击与凭据复用/上游原文/hashcat/docs/hashcat-example-hashes.md`（22000/22001 示例）、`知识库/数字取证/Windows痕迹/Windows取证痕迹手册-Psmths/原文/network/evtx-8001-wlan-connect.md`（`PHYType=802.11ax`、`AuthenticationAlgorithm`、`OnexEnabled`）、`知识库/安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/Drone_Security_Cheat_Sheet.md`（WPA3/802.11w/GPS spoofing 防御原文）、`知识库/网络流量/网络检测工程/Zeek官方手册/阅读/logs/ntp.md` 与 `logs/analyzer.md`（NTP 观察、SIP binpac 异常示例）。
- 仅命令卡/空壳/README：上述无线目录全部为命令卡+导航，0 机制长文、0 上游原文、0 代码/配置拆解、0 独立检测映射；`BLUE-HANDOFF.md` 建议的 `检测验证卡/射频检测卡/` 与 `RED-HANDOFF.md` 扩展二的 `无线与车联网/` 目录均未建立；B-RF-01..08 全为`候选`。
- 完全缺失：802.11ax/be、WPA3/SAE/OWE/PMF/802.1X/EAP/EAPOL/RADIUS 机制；WIDS/WIPS、Rogue AP、Wi-Fi 指纹与信道定位；4G/5G 核心（SBA、N2/N3、PFCP、GTP、Diameter、SUCI/ECIES、IMSI catcher、切片、O-RAN）；SIM/eSIM/eUICC/RSP/OTA/SIM 交换；SS7/SIGTRAN；SIP/VoLTE/IMS/RCS/WebRTC/PBX/短信诈骗；卫星（DVB-S2/VSAT/Iridium/Inmarsat/Starlink/CCSDS）与 GNSS 干扰欺骗；TETRA/DMR/P25、UWB/定位、GNU Radio/HackRF/USRP 代码配置拆解与无线电监管。BLE/Zigbee/Matter/LoRaWAN/RFID/NFC 已有卡，本轮不展开。
- HANDOFF 已有相关条目（编号+主题，13 条）与被遗漏处：
  - RED：`扩展二·无线、射频与车联网`（WPA3/SAE、802.1X/EAP、WIDS/WIPS、SDR、CAN/UDS/OTA/GNSS，无编号单行）；`扩展二·物理媒介与近场`（无线/蓝牙/NFC）；`前线·二层攻击`（802.1X 有线侧）；`R-AUDIT-65`（短信 pretext）；`R-AUDIT-37`（NTP 时间同步）；`R-AUDIT-10`（手机号绑定/账户接管）；`R-LAB-09`（命令卡复验）。
  - BLUE：`B-RF-01` Rogue AP/非法 SSID/BSSID/信道；`B-RF-02` deauth 与注入特征；`B-RF-03` WPA 离线测试痕迹；`B-RF-04` WIPS 与 AP 日志核对；`B-RF-08` 频谱与合规监测；`B-AUDIT-26` 时间源与欺骗检测（NTP 侧）。
  - 被遗漏处：R-RF-01..16 交付后清单已无编号红队无线待办；扩展二仅一行提到 GNSS 与 OTA，蜂窝核心、SIM/eSIM、SS7、IMS/VoLTE、卫星、专网、UWB、Wi-Fi 指纹与信道定位、802.11ax/be 与 EAP/RADIUS 机制均未立项；B-RF 八项均为候选且无蜂窝/卫星/GNSS/专网蓝队条目；ATT&CK T1669（Wi-Fi）回填见 RED-HANDOFF.md:638。

#### 4. 硬件、芯片与固件信任链

- 已有深度（目录、md 数量、代表性文件）：`知识库/二进制/固件与硬件安全/` 共 18 个 md = 4 个 README + 13 张命令卡（R-HW-01～13）+ 1 张代码卡（R-HW-14），无机制长文、上游原文、拆解注释、检测映射或检查卡目录。14 张卡卡头均标「靶场实测」，但实质为离线解析与只读检查：`命令卡/固件命令卡/UEFI检查.md:3`（uefi-firmware-parser 1.17、CHIPSEC 1.13.16；平台模块在未识别平台返回 `NOT APPLICABLE`）、`Flash提取.md:3`（flashrom 1.8.0 + CH341A dummy，未接活体芯片）、`JTAG调试.md:3`（OpenOCD 0.12.0、stlink-tools 1.9.0，pyOCD 仅文档核对）、`逻辑分析仪.md:3`（sigrok-cli 0.7.2 demo 驱动）、`固件仿真.md:3`（QEMU 11.1.2/OVMF 4M 启动；FirmAE/Firmadyne 仅文档核对）、`签名与更新.md:3`（openssl 3.6.5 RSA/ECDSA/CMS 验签 + `sort -V` 降级比较）、`代码卡/嵌入式fuzz.md:3`（boofuzz 0.4.2，本地隔离 TCP 接收端）。跨目录相邻资料属于其他专题，不计本方向深度：`知识库/检测响应/持久化与启动链/Windows启动链全景/机制与源码拆解.md:39` 明确把 UEFI/Bootmgr 标为未归档缺口（仅 1 篇 `secure-boot-and-appinit-dlls.md` 原文）；`知识库/Web安全/多因素认证/WebAuthn注册与断言校验/检测映射.md:43` 有 TPM 2.0 应用层证明源码注释；`知识库/云与容器/虚拟化安全/CTF-Wiki/基础机制/IO虚拟化.md:168` 有 IOMMU/DMA 重映射机制；另有 `USB.md`、`USB与物理媒介.md`（R-IA-09）、`Unicorn.md`、`2.4.4_binwalk.md` 与 TUF、SPDX/CycloneDX 软件供应链卡片各 1 组。
- 仅命令卡/空壳/README：上述 13 张 R-HW 命令卡均只覆盖格式识别、解包、串口/调试连接、只读转储、仿真启动与通用验签；`UEFI检查.md:37` 仅提及读取 PK/KEK/db/dbx 变量名，无信任链机制；`固件仿真.md:35` 的 FirmAE 与 `JTAG调试.md:3` 的 pyOCD 为文档核对；`命令卡/README.md`、`代码卡/README.md` 仅导航与 1 条索引；BLUE-HANDOFF.md:457 规划的 `检查卡/` 目录尚未创建，B-HW-01～08 全部为候选。
- 完全缺失：UEFI/Secure Boot 信任链、dbx 撤销、BlackLotus、Boot Guard、SMM；TPM 2.0 平台侧度量启动/远程证明/BitLocker 绑定；Intel ME/AMD PSP/Pluton；TrustZone/OP-TEE/SE/Apple SEP；AVB/dm-verity/BootROM/OTP/熔丝；UEFI capsule/fwupd/LVFS/A-B OTA；固件 SBOM/CBOM、EMBA/FACT/avatar；chip-off/PCB 逆向/DPA/CPA/TVLA/故障注入/ChipWhisperer；BadUSB/Facedancer、PCIe/DMA/Thunderbolt；HSM/硬件钱包/防克隆；固件与硬件蓝队检测映射、日志字段与合规基线。
- HANDOFF 已有相关条目（编号+主题，15 条）与被遗漏处：R-HW-14 嵌入式 TCP 协议 fuzz（RED-HANDOFF.md:711 改为代码卡）；R-IA-09 USB 与物理媒介（同处代码卡说明，已交命令卡）；B-HW-01 固件成分与 SBOM 核对、B-HW-02 固件签名与安全启动、B-HW-03 调试接口与熔丝状态、B-HW-04 Flash 写入保护与备份、B-HW-05 固件默认凭据与密钥核查、B-HW-06 更新机制与回滚检查、B-HW-07 仿真与测试边界、B-HW-08 OT/IoT 资产与配置基线；B-CRY-07 密钥存储与访问（含 HSM）、B-CRY-08 静态数据加密配置；B-AUDIT-33 密码学误用与侧信道检测（属应用层 padding/耗时，非芯片功耗侧信道）、B-AUDIT-27 OT/IoT 协议检测观测；B-MOB-05 设备管理与合规基线。另有 RED-HANDOFF.md:434/467/599/544 的无编号方向行（Credential Guard/TPM/BitLocker、引导与 initramfs、硬件固件嵌入式、物理媒介与近场）。遗漏：所有平台信任根（ME/PSP/Pluton、TrustZone/SEP、Boot Guard/SMM）、TPM 度量启动与证明、AVB/dm-verity/熔丝、标准更新框架与防回滚机理、物理芯片级攻击、BadUSB/PCIe DMA/Thunderbolt、硬件钱包与防克隆，以及 Secure Boot/TPM/BitLocker/USB 外设的蓝队检测映射与基线。

#### 5. 车联网、交通与无人系统

- 已有深度（目录、md 数量、代表性文件）：
  - 本方向直接相关仅 `知识库/网络流量/无线与射频安全/` 1 个目录、19 个 md（3 个 README + 16 张 R-RF-01..16 命令卡）。真正命中本方向的只有 `命令卡/无线命令卡/CAN总线.md`（R-RF-15，靶场实测仅在虚拟 `vcan` 完成经典 CAN 标准帧收发，SavvyCAN、物理 CAN-FD 为文档核对）和 `命令卡/无线命令卡/检测观测.md`（R-RF-16，文档核对，仅一节 CAN 观测）；其余 14 张为 Wi-Fi/蓝牙/RFID/NFC/SDR。无机制长文、上游原文、代码配置拆解或独立检测映射。
  - 邻接可复用深度：`供应链/构建与发布信任链/TUF元数据验证与更新边界/`（机制与源码拆解、检测映射、5 篇拆解注释、python-tuf v7.0.1 共 90 个上游文件，静态摘录；仅 README 一处提及 Uptane，非车端）；`安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/Automotive_Security_Cheat_Sheet.md`（6,152 B）与 `Drone_Security_Cheat_Sheet.md`（20,126 B，含 MAVLink 2.0/CVE 条目），均为英文上游原文；`网络流量/IoT与OT安全/` 46 个 md（OPC UA、Mosquitto 具备上游原文+机制+注释+检测映射，另有 12 张工控命令卡与 1 张 fuzz 代码卡）；`二进制/固件与硬件安全/` 18 个 md（13 张命令卡、1 张嵌入式 fuzz 代码卡）。
- 仅命令卡/空壳/README：`无线与射频安全/README.md`、`命令卡/无线命令卡/README.md` 仅范围与索引；`OWASP安全速查手册/中文导读/设备与反滥用/README.md` 仅章节链接，无中文机制拆解或检查卡；`BLUE-HANDOFF.md` B-RF-07 的目标 `射频检测卡/CAN异常.md` 及 `防守检查命令卡/` 尚未建立。无独立车联网/交通/无人机/机器人/铁路/航空/海事目录（故无对应空壳目录）。
- 完全缺失（Grep 精确词检索命中 0 个实质文件）：CAN-FD/LIN/FlexRay/AUTOSAR/SecOC/ISO-TP/UDS/OBD-II/SOME-IP/DoIP/Automotive Ethernet/SavvyCAN/CAN fuzz；RKE/PKE/滚动码/防盗/TPMS/IVI/Android Automotive/TCU/Telematics；Uptane/车端 OTA；OCPP/ISO 15118/Plug&Charge/V2G/BMS；UNECE R155/R156/ISO/SAE 21434（检索仅命中 MDN 文档编号、pdf.js `AIS`、Rancher `RKE` 等误报）；ADAS/LiDAR/毫米波雷达/V2X；ERTMS/ETCS/GSM-R/CBTC/ARINC 429/ADS-B/ACARS/AIS/ECDIS/NMEA 2000；DJI/DroneID/Remote ID/ROS/ROS2/DDS/工业机器人/AGV；车载蓝队检测映射、取证检查卡与案例复现边界。
- HANDOFF 已有相关条目与被遗漏处：
  - 红队：RED-HANDOFF 第 600 行规划行「无线、射频与车联网」（无编号，含 CAN/UDS/OTA/GNSS 一句）、第 599 行「硬件、固件与嵌入式」（OTA）、R-AUDIT-37 NTP 时间同步攻击面、R-AUDIT-67 IEC 61850/GOOSE/SV 变电站协议补充、R-FRM-01 ATT&CK 四矩阵（含 ICS）、R-IMP-01 影响模拟边界（含 ICS 操纵）；旧编号 R-RF-15/16、R-OT-10/11、R-HW-13/14 仅见库内卡头与第 711 行代码卡改写说明，原待办表已撤下。
  - 蓝队：B-RF-07 车载 CAN 异常观察、B-RF-05 蓝牙与 BLE 异常活动、B-RF-08 频谱与合规监测、B-HW-06 更新机制与回滚检查、B-HW-08 OT/IoT 资产与配置基线、B-AUDIT-27 OT/IoT 协议检测观测、B-AUDIT-36 空壳防守目录与 RAR 防守缺口登记。
  - 遗漏：B-RF-07 仅一句话，未给帧 ID/诊断会话日志字段、基线与规则方向，也无落盘卡；红队无线规划行未拆成可执行登记项；EV 充电、Uptane 车端、法规合规、ADAS/V2X、铁路/航空/海事、无人机/机器人及跨载具取证均无编号条目。

#### 6. 网络设备、路由交换与企业网络

- 已有深度（目录、md 数量、代表性文件）：
  - `知识库/网络流量/网络基础设施攻击面/` 共 15 md：`README.md`、`命令卡/README.md` + 14 张卡（R-NET-01..03，均标“靶场实测”），如 `命令卡/SNMP系统信息读取.md`、`命令卡/管理端口开放探测.md`、`命令卡/DNSSEC链与信任锚验证.md`、`命令卡/IPv6地址路由与连通性检查.md`；无机制长文、上游原文、代码配置拆解或本方向检测映射。
  - `知识库/网络流量/网络与内网移动/` 共 161 md：`横向移动机制/机制与源码拆解.md`、`检测映射.md`、`拆解注释/` 5 篇、`场景入口/` 19 篇、`上游原文/`（impacket、sysinternals、win32）与 100+ 命令卡；本方向直接相关仅 `命令卡/信息收集/SNMP与时间.md` 与 `命令卡/横向命令卡/VPN与设备会话.md`。
  - 跨方向可复用深度：`网络流量/DNS解析/DNS报文解析与DNSSEC校验边界/`（机制与源码拆解 + 5 拆解注释 + 上游原文 miekg/dns v1.1.74）；`网络流量/远程访问/OpenSSH认证通道与权限隔离边界/`（机制与源码拆解 + 5 拆解注释 + 检测映射 + 上游原文 OpenSSH V_10_6_P2）；`检测响应/检测工程与证据/网络检测与协议日志/`（机制与源码拆解 + 检测映射 + 3 拆解注释 + Suricata/Zeek/ja3 原文，检测映射仅 HTTP/TLS/DNS/扫描/SMB/Kerberos 5 行）；`网络流量/Zeek日志/` 14 篇原文含 `Zeek时间协议观察/原文.md`（ntp.log）、`Zeek地址分配/原文.md`（dhcp.log）；`身份权限/.../SPIRE零信任工作负载身份/`（机制+拆解注释+检测映射）；OWASP `Zero_Trust_Architecture_Cheat_Sheet.md`、`Network_Segmentation_Cheat_Sheet.md`；`WSTG选读/09-网络基础设施的配置边界.md`；`学习参考/计算机网络导论/` 22 篇 HTML（含 15-BGP.html 的 RPKI 节，属通用教学原文）。
- 仅命令卡/空壳/README：上述 14 卡与 2 个 README；`网络流量/协议命令卡/` 25 md（24 卡+README，抓包/DNS/IPv6/Suricata/Zeek）；`网络流量/无线与射频安全/` 19 md（16 卡+3 README，`WPA离线测试.md` 仅提 RADIUS 作日志线索）；`网络流量/流量日志/README.md` 仅导航；`网络流量/网络检测工程/README.md` 仅链 Zeek 手册；单卡 `Web安全/扫描与结果判读/SNMP枚举.md`、`安全开发/.../初始访问命令卡/边界设备核对.md`、`数字取证/操作命令卡/网络证据.md`；`知识库/网络流量/防守检查命令卡/` 目录尚不存在。
- 完全缺失：多厂商 OS/配置/固件机制（Cisco/Juniper/Fortinet/PAN-OS/Check Point/F5/Citrix/SonicWall/华为/华三/锐捷）；NETCONF/RESTCONF/gNMI/YANG/Telemetry；TACACS+/RADIUS 设备侧 AAA；BGP/OSPF/IS-IS/VRRP/HSRP 安全机制与 RPKI/ROV 校验；VLAN/STP/VXLAN/EVPN/MPLS/SRv6/LACP/LLDP/CDP；DHCP/RA/ND 服务端与中继机制；NTP/PTP 设备侧；DMZ/NAC/802.1X/SASE/SD-WAN/ZTNA/堡垒机/PAM；设备日志规范、配置审计与网络设备取证；本方向专用检测映射与蓝队检查卡。
- HANDOFF 已有相关条目（13 条）与被遗漏处：
  - 红：R-AUDIT-35 边界 SSL-VPN/防火墙设备 CVE 矩阵；R-AUDIT-36 网络分段绕过与 IPv6 双栈隔离逃逸；R-AUDIT-37 NTP 与时间同步攻击面；R-AUDIT-38 DNS rebinding 与解析层攻击；R-AUDIT-67 IEC 61850/GOOSE/SV 变电站协议补充（OT 外围）。
  - 蓝：B-CHK-30 防火墙与路由状态；B-CHK-31 DNS 与证书记录；B-CHK-32 网络设备管理面；B-NET-11 网络设备日志检查；B-AUDIT-24 边界 VPN/防火墙与虚拟化管理面日志及 CVE 检测；B-AUDIT-25 路由协议与网络分段绕过检测；B-AUDIT-26 时间、DNS 与邮件身份欺骗检测；B-AUDIT-34 等保 2.0 日志留存与审计。
  - 被遗漏：R-AUDIT-35/B-AUDIT-24 只覆盖边界设备 CVE 与日志采集，缺多厂商 OS 配置语义、NETCONF/RESTCONF/gNMI、AAA 与固件审计；B-AUDIT-25 仅覆盖 BGP/OSPF 与分段观测，缺 RPKI/ROV、IS-IS/VRRP/HSRP、二层与 VXLAN/EVPN/MPLS；两清单扩展章节虽列“二层攻击/路由协议/网络设备与管理面/企业管理面与远程接入”细方向，但无编号条目与交付约定。

#### 7. 密码学工程、PKI、后量子与国密

- 已有深度（目录、md 数量、代表性文件）：
  - `安全开发/密码学基础/` 41 md：29 张 R-CRY 场景命令卡（`命令卡/README.md`，多为靶场实测，覆盖 OpenSSL/GPG/SSH/哈希/hashcat/证书/吊销/CT），加 1 个完整源码拆解专题 `libsodium密码原语与误用边界/`（机制与源码拆解.md、5 篇拆解注释、检测映射.md、1.0.23-RELEASE 上游 C/H 与 SHA256SUMS），深度在常量时间、nonce/随机源与 AEAD 误用边界，而非 PKI。
  - `Web安全/TLS与证书/` 37 md：`rustls证书验证与握手机制边界/`（0.23.49，机制+5 注释+检测映射，含 webpki 链校验、SNI、TLS1.3 密钥调度，上游 ROADMAP 仅提及 X25519MLKEM768）、`mbedTLS握手与证书校验边界/`（4.3.0，归档 90 个上游文件，机制+5 注释+检测映射，含 X.509 解析、PSA、early data）；均为固定版本静态分析。
  - `身份权限/证书身份与运维/` 20 md：cert-manager v1.22.0 + trust-manager v0.26.0 单一专题（`机制与源码拆解.md`、5 注释、`检测映射.md`、RFC 5280/8555/8659/8737/8738/9773 原文、45 文件 SHA256SUMS），深度在 K8s 签发/续期/ARI/信任束，含 ML-DSA 门控与 CAA 由 CA 侧检查的说明。
  - 相邻可复用：`身份权限/凭据获取与身份攻击/ADCS与PKI攻击/`（ESC1–8 + Certipy/Certify/PSPKIAudit 注释+检测映射）、`供应链/构建与发布信任链/Cosign制品签名与验证/`（3.1.7）、`Web安全/HTTP协议/QUIC传输与流控边界/`、`Web安全/多因素认证/WebAuthn注册与断言校验/`（ML-DSA 提及）、`网络流量/远程访问/OpenSSH认证通道与权限隔离边界/`；OWASP 速查手册原文多处推荐 X25519MLKEM768/ML-DSA/SLH-DSA。

- 仅命令卡/空壳/README：`密码学基础/命令卡/` 的 `CSR与CA.md`、`证书解析.md`、`吊销检查.md`、`证书透明度.md`、`SSH密钥.md`（含 SSH 用户证书）、`GPG.md`、`签名验证流程.md`、`TLS连接验证.md`、`TLS配置检查.md` 均无机制长文；`移动安全/操作命令卡/移动命令卡/证书固定.md`、`二进制/漏洞利用与开发/CTF命令卡/密码学工具.md`、`身份权限/凭据获取与身份攻击/命令卡/补充工具/ssh-audit.md` 为单卡；`密码学基础/攻击与CTF/`、`密码学基础/检查卡/`、`密码学基础/代码卡/`、`TLS与证书/检查卡/`、`证书身份与运维/检查卡/` 尚不存在；两份上级 README 仅导航，B-CRY-01..15 全部候选。

- 完全缺失：国密 SM2/SM3/SM4/ZUC 与密评/密码法（仅 hashcat 上游文档列 SM3 哈希模式）；HSM/PKCS#11/密钥仪式/密钥托管/密钥封装/FIPS 140-3；交叉签名、名称约束独立机制、X.509 路径校验专题、DANE、S/MIME、RFC 3161 时间戳、mTLS 机制、OCSP stapling/must-staple；后量子 FIPS 203/204/205 与混合模式、HNDL 迁移路线；padding oracle/nonce 重用/ECDSA 偏差/RSA 攻击族/长度扩展/降级/侧信道及 Kerberos/WPA/GSM/LoRaWAN 协议 crypto 机制；零知识/MPC/FHE/匿名凭证；蓝队密码误用检测映射与规则。

- HANDOFF 已有相关条目（编号+主题，15 条）与被遗漏处：
  - 红：`R-AUDIT-58` 密码学攻击与 CTF（Padding Oracle/CBC/长度扩展/弱随机/RSA 共模）、`R-AUDIT-45` iOS ATS 与证书固定、`R-AUDIT-37` NTP 偏移对 Kerberos/TLS 影响、`证书身份与ADCS配置`（CA 层级与职责）、`ADCS ESC9–16 与 CA 持久化`、`流量与设施指纹`（JA3/JA4/TLS 指纹）。
  - 蓝：`B-CRY-01` TLS 配置审计、`B-CRY-04` CRL/OCSP 状态、`B-CRY-06` GPG 与代码签名密钥、`B-CRY-07` KMS/HSM 密钥存储、`B-CRY-09` 应用密码使用、`B-CRY-13` CT 监控、`B-CRY-14` 旧算法清单、`B-CRY-15` 发布签名验证、`B-RF-03` WPA 离线测试痕迹、`B-AUDIT-30` Android 证书固定绕过检测。
  - 被遗漏处：R-CRY-01..29 已从 RED-HANDOFF 删除（仅命令卡 README 留有编号），缺机制与检测映射登记；无国密/密评/密码法、HSM 仪式/密钥封装、后量子迁移、零知识/MPC/FHE、S/MIME/DANE/时间戳、ECH、TLS 指纹红队机制及蓝队密码误用检测映射条目；CA 持久化与 ADCS 扩展未落到本方向目录。

#### 8. 物理安全、楼宇自控与安防

- 已有深度（目录、md 数量、代表性文件）：
  - 本方向**无独立专题目录、无机制长文、无上游原文、无独立检测映射**。相邻可复用深度仅 3 处：`知识库/网络流量/IoT与OT安全/OPCUA安全机制/`（机制与源码拆解 1、检测映射 1、拆解注释 5、README 2，上游原文 open62541 v1.5.11 共 90 份源码 + SHA256SUMS，静态摘录）；同层 `Mosquitto消息代理解析与ACL边界/`（同形态）；`知识库/Web安全/多因素认证/WebAuthn注册与断言校验/`（机制 1、拆解注释 5、检测映射 1、WebAuthn-v0.18.2 原文，含 UP/UV、TPM AIK 与证明，不涉及生物传感器与证件）。
  - 楼控直接相关的唯一深度是 OPC UA（非 BACnet/KNX）；`知识库/身份权限/凭据获取与身份攻击/口令攻击与凭据复用/上游原文/hashcat/docs/hashcat-example-hashes.md` 仅以上游静态摘录列出 25900 KNX IP Secure、36900/36901 iClass、37000 MIFARE Ultralight C 3DES 样例，无中文拆解。`知识库/供应链/构建与发布信任链/Cosign制品签名与验证/` 有 PIV/PKCS#11 签名路径源码拆解，面向制品签名而非证件评估。
- 仅命令卡/空壳/README：
  - `知识库/网络流量/无线与射频安全/`：共 19 份 md = 16 张命令卡（R-RF-01..16）+ 3 份 README，无机制/原文/独立检测映射。本方向相关 3 张：`命令卡/无线命令卡/RFID高频.md`（R-RF-11）、`RFID低频.md`（R-RF-12）、`NFC与MIFARE.md`（R-RF-13），均标“文档核对”，含 Proxmark3、`mfoc`/`mfcuk` 只读命令与检测观测段；`BLE分析.md`、`SDR接收.md`、`检测观测.md` 为近场相邻卡。
  - `知识库/网络流量/IoT与OT安全/工控协议命令卡/`：11 张场景卡 + 1 张代码卡 + 2 份 README（靶场实测）；本方向仅 `BACnet.md`（R-OT-07，47808/udp Who-Is/ReadProperty 只读发现）、`Modbus.md`（R-OT-01）、`OT检测.md`、`安全边界.md`；无 BACnet/SC、KNX、LonWorks、DALI、门禁控制器与 HVAC 专题。
  - `知识库/安全开发/公开漏洞分析/初始访问与多阶段利用/命令卡/初始访问命令卡/USB与物理媒介.md`（R-IA-09，靶场实测，明确未接入真实 USB/BadUSB，仅 subst/镜像/AutoRun 策略核对）。
  - 按中英文关键词 Glob/Grep 全库，未发现名为“门禁/锁/物理/楼宇/监控/摄像/生物/证件”的目录或空壳 README；HANDOFF 建议的 `物理与近场入口/`、`WindowsHello与FIDO/`、`射频检测卡/门禁审计.md` 在库内均无对应文件。
- 完全缺失：
  - 门禁与智能锁机制：HID Prox 125kHz/Wiegand 编码、iClass/Seos、MIFARE Classic Crypto1 机制（仅命令卡）、DESFire EV1/EV2/EV3、BLE 锁配对、密码锁、机械锁具与开锁、门禁控制器与发卡体系。
  - 证件：ICAO 9303 eMRTD（BAC/EAC/PACE/CSCA）、PIV/CAC（FIPS 201）、身份证 NFC 与证件核验。
  - 生物识别：指纹/人脸/虹膜/语音/活体、模板保护与呈现攻击检测（PAD）。
  - 物理渗透：尾随/伪装/锁具绕过、USB drop/BadUSB、无线遥控与近场重放、物理社工与授权恢复规范。
  - 楼宇自控：KNX/IP Secure、LonWorks、BACnet/SC、DALI、HVAC/BA 与集成平台。
  - CCTV/视频监控：ONVIF、RTSP、Dahua/Hikvision、P2P 云、NVR；报警/对讲/集成平台；ATM/保险柜/自助终端；物理安全评估标准与检测。
- HANDOFF 已有相关条目（编号+主题，15 条）与被遗漏处：
  - RED：`R-AUDIT-65` 社工话术/pretext 与人工诱导演练；`R-AUDIT-22` 网安法/等保 2.0/个保法合规基线；`R-AUDIT-67` IEC 61850/GOOSE/SV；`R-ACC-02` 社会工程剧本库（含物理 pretext）；`R-LAB-09` 全量命令卡复验（认领中，非本方向）；方向行（无编号）`物理媒介与近场`、`OT/ICS 与工控`、`无线、射频与车联网`、`数据外传与物理社工`、`Windows Hello、FIDO2 与 passkeys`。
  - BLUE：`B-RF-05` 蓝牙与 BLE 异常活动；`B-RF-06` RFID/NFC 门禁审计；`B-RF-08` 频谱与合规监测；`B-HW-08` OT/IoT 资产与配置基线；`B-AUDIT-27` OT/IoT 协议检测观测（含 BACnet）。
  - 被遗漏处：全部为“候选”方向行，无一覆盖证件、生物识别、KNX/LonWorks/DALI/BACnet 机制、CCTV/ONVIF/RTSP、报警对讲、ATM/保险柜及物理评估标准；已完成的 R-RF-11..13、R-OT-07、R-IA-09 未配机制长文与独立检测映射，B-RF-06 的目标文件尚未落地。

#### 9. 关键行业与遗留系统

- 已有深度（目录、md 数量、代表性文件）：
  - 顶层 19 个方向无「关键行业与遗留系统」目录；本方向专属机制长文、上游原文、代码/配置拆解、检测映射、命令卡/代码卡均为 **0**。仅约 20 篇邻接可复用 md：
  - 大型机/IBM i/旧 Unix（约 5 篇）：`身份权限/凭据获取与身份攻击/口令攻击与凭据复用/上游原文/hashcat/docs/hashcat-example-hashes.md` 与 `hashcat-hash-recipe.md`（RACF 8500/14200/37400/37500、AS/400 DES 8501/SSHA1 35200、AIX 6300/40015–40017 散列格式）；`Web安全/漏洞机制与输入边界/Web漏洞载荷与边界示例/SQL Injection/DB2 Injection.md`（PayloadsAllTheThings 原文，含 `QSYS2.QCMDEXC`）；`Web安全/编码与解析/PCRE2回溯与匹配资源边界/拆解注释/05-构建文档工具与发布声明注释.md`、`云与容器/容器与云原生/runc容器配置与隔离边界/拆解注释/01-OCI配置校验与命令入口注释.md`（各 1 处 z/OS 平台字段）。均无 CICS/COBOL/JCL/SMF/5250/HP-UX 正文。
  - 医疗（约 5 篇）：`安全开发/应用安全工程/数据安全与隐私/Presidio敏感信息识别与匿名化/` 的 `机制与源码拆解.md`、`检测映射.md`、`拆解注释/04-结构化脱敏-镜像脱敏-OCR与框选.md`、`上游原文/Presidio-2.2.366/presidio-image-redactor/README.md` 与 `docs/image-redactor/index.md`，仅 DICOM 像素脱敏，且注明 DICOM 引擎未归档、元数据 PHI 不处理；`检测响应/云事件响应/AWS事件响应预案与Athena查询-aws-samples/原文/REGULATORY_CONTEXT.md` 及 playbooks 约 10 篇提及 HIPAA 60 天通报；`OWASP安全速查手册/cheatsheets/Zero_Trust_Architecture_Cheat_Sheet.md` 1 处 HIPAA。
  - 金融支付（约 5 篇）：`安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/Third_Party_Payment_Gateway_Integration_Cheat_Sheet.md`、`AML_Sanctions_AI_Agent_Payments_Cheat_Sheet.md`（支付网关流程、反洗钱，属上游原文）；AWS playbooks 约 10 篇提及 PCI-DSS v4.0 要求 12.10，`SWIFT codes` 仅作数据分类；`Linux/主机加固/Linux加固操作指南/上游原文/README.md`、`Web安全/安全测试方法/WSTG选读/02-把安全放进设计和开发.md` 提及 PCI-DSS；`编程调试/已有服务端参考/Java服务端/分布式系统/` 2 篇支付幂等为通用工程参考。
  - 旧 Windows（约 6 篇）：`Windows/Windows端点攻防/代码卡/白加黑/` 10 张卡中 `宿主清单与触发点.md`、`搜索顺序劫持.md`、`DLL侧加载最小演示.md` 含 XP SP2/Win7/2003 版本条件；`身份权限/凭据获取与身份攻击/令牌与权限模型/机制与源码拆解.md`（UAC、XP/2003 SCM）、`二进制/漏洞利用与开发/漏洞利用基础/缓解机制-Windows与Linux.md`（DEP/NX）、`参考资料/引用原文/SysinternalsSysmon说明/可读原文.md`（事件 22 自 8.1 起）。
  - 邻接通用/OT（可链接不重复）：`安全开发/应用安全工程/安全治理与合规/OpenSCAP合规扫描与基准评估/`（机制与源码拆解.md + 5 篇拆解注释 + 检测映射.md + 上游原文 OpenSCAP-1.4.6，通用基准）；`网络流量/IoT与OT安全/` 的 OPCUA 与 Mosquitto 两组各含 1 机制 + 5 注释 + 1 检测映射 + 上游原文，及 `工控协议命令卡/` 12 卡 + 1 代码卡（OT 方向）。

- 仅命令卡/空壳/README：
  - `Windows/操作命令卡/` 约 20 张卡（`wmic.md`、`sc命令.md`、`schtasks.md`、`auditpol.md`、`事件日志工具.md` 等），无 XP/2003/7 专卡；
  - `Web安全/业务逻辑/README.md`（16 B）、`Web安全/竞态与幂等/README.md`（19 B）、`Windows/文件系统/README.md`（16 B）均为一行标题空壳；`安全开发/应用安全工程/安全治理与合规/README.md` 与 `云与容器/多云合规/README.md` 仅 7 行导航；
  - `网络流量/IoT与OT安全/工控协议命令卡/README.md` 及 12 卡 + 1 代码卡仅覆盖协议测绘与实验台，不含行业合规或遗留宿主；
  - `RED-HANDOFF.md` 的 R-AUDIT-59/62 已登记 33 个一行标题空壳目录与 32 个 README 待修。

- 完全缺失：
  - z/OS 全链（RACF/ACF2/Top Secret、CICS/IMS/JCL/COBOL、SMF、TN3270/AT-TLS、z/OS STIG）；IBM i/AS400/5250/QAUDJRN；AIX/Solaris/HP-UX 审计与加固；XP/2003/7 遗留宿主隔离与补偿控制；HL7 v2/FHIR/ATNA/DICOM DIMSE/PACS/IoMT/IEC 80001；SWIFT MT/ISO 20022/ISO 8583/EMV/HSM/POS/ATM/PCI-DSS 4.0 技术细则；电子政务/社保/税务、能源/交通行业系统；迁移遗留风险与跨行业日志归一化。上述均无专属目录、命令卡、代码卡与检测映射。

- HANDOFF 已有相关条目（编号+主题，15 条）与被遗漏处：
  - RED：`R-AUDIT-07` 业务逻辑与支付链路；`R-AUDIT-22` 网安法/等保2.0/个保法合规基线；`R-AUDIT-59` 33 个空壳目录补内容；`R-AUDIT-62` 空壳目录清理标注；`R-AUDIT-66` Android 无障碍服务与银行木马；`R-AUDIT-67` IEC 61850/GOOSE/SV 变电站协议；`R-OT-10` 工控协议 fuzz 代码卡（及 R-OT-01..12 工控命令卡）。
  - BLUE：`B-CRY-07` 密钥存储与访问（KMS/HSM）；`B-IDN-12` MFA 与遗留认证协议检查；`B-HW-08` OT/IoT 资产与配置基线；`B-AUDIT-03` 业务逻辑与支付防重放/幂等；`B-AUDIT-27` OT/IoT 协议检测观测；`B-AUDIT-34` 等保2.0 日志审计；`B-AUDIT-35` 网安法与个保法审计；`B-AUDIT-36` 空壳防守目录登记。
  - 被遗漏处：两份清单均无 z/OS、IBM i、AIX/Solaris/HP-UX、旧 Windows 宿主与补偿控制、医疗协议与设备、SWIFT/ISO 8583/20022/EMV/HSM/POS/ATM/PCI-DSS 4.0 细则、政务/社保/税务、能源/交通行业系统、迁移并行期风险条目；`RED-HANDOFF.md` 仅在外部框架对照中以「CBEST」一行提及金融韧性，无编号与交付物。

#### 10. 数据安全、隐私与合规治理

- 已有深度（目录、md 数量、代表性文件）：
  - 无顶级 `安全治理与合规/`；仅在 `知识库/安全开发/应用安全工程/` 下有 2 个嵌套目录，各 1 个完整专题（证据状态均为`静态摘录`，未执行）：
    - `数据安全与隐私/` 共 25 md：`Presidio敏感信息识别与匿名化/`（机制与源码拆解.md、5 篇拆解注释、检测映射.md、上游原文 Presidio-2.2.366 共 90 文件、SHA256SUMS.txt），覆盖 PII 识别、replace/mask/hash/encrypt/redact、结构化与 OCR 脱敏、回填盲区。
    - `安全治理与合规/` 共 12 md：`OpenSCAP合规扫描与基准评估/`（机制与源码拆解.md、5 篇注释、检测映射.md、上游原文 OpenSCAP-1.4.6 共 90 文件），覆盖 XCCDF/OVAL/CPE/SDS 策略评估与评分。
  - `知识库/云与容器/多云合规/多云权限与合规检查原理/`：Prowler 上游原文（`docs/developer-guide/security-compliance-framework.mdx`、12 个 IAM/RBAC 检查脚本），含 CIS、NIST 800-53、ISO 27001、PCI DSS、HIPAA、GDPR、DORA 框架映射定义，但无中文机制拆解与检测映射。
  - `知识库/检测响应/事件响应/业务连续性与恢复/`：Velero v1.19.0 机制与源码拆解.md、5 篇注释、检测映射.md、116 个上游文件，覆盖备份/恢复/GC/仓库密钥与信任重建，属 DR 工具层而非 BCP 治理层。
  - `知识库/检测响应/云事件响应/AWS事件响应预案与Athena查询-aws-samples/原文/REGULATORY_CONTEXT.md` 与 `playbooks/IRP-PersonalDataBreach.md`、`IRP-DataAccess.md`：英文原文，含 GDPR Art.33/34、NIS2、DORA、HIPAA、PCI DSS 12.10 通报时限矩阵及 ROPA/DPIA 字段。
  - `知识库/AI应用/LLM Guard提示注入与数据防护/`：v0.3.16 机制/注释/检测映射/上游原文，含 `anonymize.py`、`vault.py`、`deanonymize.py` 与 `secrets.py` 扫描器，限于 LLM 输入输出边界。
  - `知识库/数据库/`：4 个源码机制专题（Kafka、pgx、Redis、SQLite/etcd）与 11 篇行级/权限短示例；`知识库/安全开发/数据库安全/` 仅 2 个 README（导读 + PostgreSQL 19 权限工程导读）。OWASP 速查手册含 `User_Privacy_Protection_Cheat_Sheet.md` 等英文原文。
- 仅命令卡/空壳/README：
  - `知识库/供应链/操作命令卡/密钥泄露扫描.md`（gitleaks 8.x、trufflehog 3.x，`靶场实测`）；`身份权限/凭据获取与身份攻击/后渗透命令卡/数据定位.md`、`数据打包外传.md`；`AI应用/操作命令卡/数据流检查.md`（仅一行 DLP 提示）；`检测响应/免杀与终端规避/AtomicRedTeam/atomics/T1027/T1027.md`（测试 #5/#6 DLP Evasion 定义）。
  - `安全开发/应用安全工程/数据安全与隐私/README.md`、`安全治理与合规/README.md`、`安全开发/数据库安全/README.md` 均只有 1–2 条导航链接或导读，无检查卡目录。
- 完全缺失：数据分类分级规则与标签体系、数据资产测绘/DSPM、数据血缘与 ROPA、端点/网络/云 DLP 及绕过检测、tokenization/FPE、差分隐私与参数审计、k-匿名与重识别评估、合成数据评估、数据出境评估/标准合同/认证与 GDPR 第五章 SCC/TIA、FHE/TEE/MPC 隐私计算、PBOM 与隐私工程、Vault/Secrets 生命周期与云原生 Secret 轮换、日志脱敏字段规范、国内法规条款全文与映射（网安法/数安法/个保法/关基条例/密码法/密评/等保）、ISO 27001/27701/27017/27018、NIST CSF 2.0/800-53 Rev.5、SOC 2、PCI DSS 4.0、HIPAA、NIS2、DORA、CRA、风险评估/策略/度量/BCP/DR 演练治理。
- HANDOFF 已有相关条目（15 条）与被遗漏处：
  - `B-AUDIT-34` 等保 2.0 日志审计；`B-AUDIT-35` 网安法与个保法审计；`B-AUDIT-36` 空壳防守目录与缺口登记；`B-CRY-07` 密钥存储与访问；`B-CRY-08` 静态数据加密配置；`B-CRY-09` 应用密码使用审查；`B-ENG-07` 数据保护与备份检查；`B-SUP-02` 密钥与凭据暴露检查；`B-AI-07` 输出校验与审计日志；`B-AUDIT-32` AI 攻击与 DLP 检测；`B-DB-10` 数据库证书与加密；`B-DB-11` 数据库备份与恢复验证；`R-AUDIT-22` 网安法/等保/个保合规基线；`R-AUDIT-56` 重识别、k-匿名与差分隐私；`R-EXF-01` 外传通道与 DLP 观测。
  - 被遗漏：B-AUDIT-34/35 仅覆盖日志留存与处理审计，未含数安法/关基/密码法/密评及国际条款；无分类分级、DSPM、DLP 体系、数据出境、隐私计算、PBOM、日志脱敏、Secrets 生命周期、治理度量与 BCP/DR 演练条目；`R-AUDIT-54`（成员推断）、`R-FRM-04`（DORA TLPT）、`B-LAB-01/08`（证据脱敏）分散在其他板块，缺少与本方向互链。

#### 11. 威胁情报、安全运营与安全架构

- 已有深度（目录、md 数量、代表性文件）：
  - `知识库/检测响应/威胁狩猎/情报运营/`：MISP v2.5.56 深度专题，11 篇自写 md + 62 个上游文件（SHA-256 校验，AGPL-3.0），含 `机制与源码拆解.md`、`检测映射.md`、`拆解注释/01-05`，覆盖共享组/分发、事件属性生命周期、关联与 Warninglist、Sighting 与衰减、Feed/同步、审计与 Suricata/YARA/哈希导出；证据状态为静态摘录，未实测。
  - `知识库/检测响应/事件响应/业务连续性与恢复/`：Velero v1.19.0 深度专题，11 篇自写 md + 116 个上游文件，覆盖备份/恢复状态机、GC、信任重建与检测映射（K8s 工具层，非组织级 BCP/DR）。
  - `知识库/检测响应/检测工程与证据/`：59 md、6 个专题均具「机制与源码拆解 + 拆解注释 + 检测映射 + 上游原文」，如 `Sigma与YARA规则拆解/`、`Windows审计与Sysmon/`、`遥测覆盖与盲区/拆解注释/OSSEM与ATT&CK数据源模型拆解.md`。
  - `知识库/检测响应/事件响应/`：58 md，含 counteractive 计划与角色 playbook 17 篇、dfir-dd 处置手册 9 篇、Velero 25 篇；`Sigma规则/` 11 md（SigmaHQ 原文与 4 篇规则示例）。
  - `知识库/安全开发/应用安全工程/安全治理与合规/OpenSCAP合规扫描与基准评估/`：11 md + 90 上游文件，XCCDF/OVAL/SCAP 基准评估、评分与修复机制（合规扫描引擎，非治理框架）。
  - `知识库/身份权限/凭据获取与身份攻击/企业身份与信任关系/SPIRE零信任工作负载身份/`：机制与源码拆解、检测映射、拆解注释，属零信任工作负载身份一角；`云与容器/容器与云原生/云身份与OAuth滥用/上游原文/attack-stix-data/` 仅 ATT&CK STIX 2.1 的 6 个技术对象派生子集与 README。
  - `知识库/Web安全/机制与测试教程/Web安全学习笔记/source/defense/`：`sdl.rst`（SDL 6 阶段简介）、`honeypot.rst`（蜜罐分类/牵引/诱饵/识别），属来源报告式简介。
- 仅命令卡/空壳/README：
  - `知识库/红队与对抗/`：10 md，仅 README + `基础设施命令卡/` 9 张（ROE核对、工具自检、域名证书核对、报告与复测等），无机制长文。
  - `知识库/检测响应/主机观测/`、`审计日志/`：仅一行标题 README；`日志安全/` 3 行说明；`事件响应/公开事件调查通报/`（README+采集状态）、`中文响应实践/`（README+来源与阅读说明）、`Talos响应观察/`、`Elastic公开调查/`均为状态/入口说明。
  - `知识库/检测响应/Wazuh检测工程/`：3 md（`官方工程手册/README.md`、`阅读范围与版本条件.md`），原文仅本地阅读、上游取 `current` 未固定版本、再分发许可未确认，无机制拆解与检测映射。
  - `知识库/数字取证/开源信息调查/命令卡/OSINT命令卡/`：17 张命令卡（泄漏查询、证书透明度、IP与ASN、邮件头分析等），无情报分级与归因机制；`defense/zt.rst` 仅 6 行/1 条外链，`defense/secops.rst` 仅外链列表。
- 完全缺失：
  - CTI 流程/情报分级/需求规划、STIX 2.1 与 TAXII 2.1 规范与工程、OpenCTI/theHive(Cortex)、Diamond Model/Kill Chain 蓝队视角、ATT&CK Navigator layer 工程、APT 追踪与归因置信度、IOC 生命周期、漏洞情报（CVE/KEV/EPSS/SSVC）、暗网与泄露情报、情报共享与合规（TLP 2.0/共享审批）。
  - SOC/SIEM/SOAR 工程、日志源接入与归一化、用例与告警分诊、值班升级与 MSSP/外包、SOC 度量与蓝队组织。
  - 安全架构（零信任总体架构/ZTNA、纵深防御/分段/DMZ、堡垒机/PAM、SDL 工程化、STRIDE/PASTA/攻击树、控制框架、安全度量、组织级演练/BCP/DR、欺骗防御/蜜罐工程）。
- HANDOFF 已有相关条目（编号+主题，14 条）与被遗漏处：
  - RED：`R-FRM-01` ATT&CK 四矩阵层级目录（含 Navigator layer 示例）、`R-FRM-02` 攻击模型对照表（CKC/UKC/ATT&CK/PTES）、`R-FRM-04` TLPT 监管框架（TIBER-EU/CBEST 含 TI 与紫队）、`R-ENG-02` 情报驱动威胁建模、`R-ENG-04` 红队度量与 KPI、`R-MET-01` 检测覆盖映射、`R-OPS-03` OPSEC 检查表（归因控制）、`R-AUDIT-57` OSINT 与深伪、`R-AUDIT-22` 法规基线。
  - BLUE：`B-RUL-07` 检测规则覆盖矩阵、`B-CHK-33` 流量采集与告警检查、`B-SCN-01~06` 资产/暴露面/变化告警、`B-AUDIT-34/35` 等保2.0与网安法/个保法日志审计、`B-AUDIT-36` 空壳防守目录登记。
  - 被遗漏处：两清单均无 STIX/TAXII/OpenCTI/theHive、IOC 生命周期、漏洞情报（KEV/EPSS）、暗网与泄露情报、情报共享合规；BLUE 无 SOC/SIEM/SOAR/MSSP/值班升级/蓝队度量、零信任架构/纵深防御/DMZ/堡垒机PAM/STRIDE/PASTA/攻击树/欺骗防御工程条目；`R-FRM` 系列仅登记方法论，与蓝队知识收录须避免重复、以相对链接复用。

### 红队条目

#### IoT 设备全链路与消费级 IoT（红 16 条）

| 编号 | 子方向 | 交付重点 | 建议落点 | 与现有条目关系 | 状态 |
| --- | --- | --- | --- | --- | --- |
| R-DEEP-001 | 设备侧固件/启动链 | U-Boot v2025.10 FIT 签名（`boot/image-fit-sig.c`）、MCUboot v2.1.0 镜像槽与回滚、TF-A v2.13 BL2/BL31；上游原文+机制与源码拆解+静态摘录；启动日志/熔丝/回滚计数检测映射；靶场用 QEMU 虚拟板与自建测试密钥 | `知识库/二进制/固件与硬件安全/设备启动链与信任根/` | 补 B-HW-02，衔接 R-HW-13 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-002 | 设备侧 RTOS | FreeRTOS v11.1.0（heap_5、MPU 封装、任务栈边界）、Zephyr v4.1（系统调用与用户模式/MCUboot）；上游原文+拆解注释+静态摘录；镜像符号/内存布局基线 | `知识库/二进制/固件与硬件安全/RTOS内核安全边界/` | 全新，补齐 R-HW 无 RTOS 机制 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-003 | 嵌入式 Linux | OpenWrt 24.10 与 Buildroot 2025.02 的 squashfs/overlayfs、init/procd、只读根与 UCI 配置；代码卡（只读挂载与包清单核对）+检测映射；目录 `命令卡/固件命令卡/` 互补 | `知识库/二进制/固件与硬件安全/嵌入式Linux配置与根文件系统.md` | 补 R-HW-03/11，细化 B-HW-01 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-004 | 仿真与模糊测试边界 | FirmAE/Firmadyne、boofuzz 0.3.2 串口/TCP 协议模型与崩溃判据；代码卡+靶场隔离/快照回滚证据形态；限定授权虚拟镜像 | `知识库/二进制/固件与硬件安全/代码卡/嵌入式协议fuzz扩展.md` | 扩 R-HW-14，衔接 B-HW-07 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-005 | 配网与本地发现 | RFC 6762 §6/§9、RFC 6763 §9 与 Avahi 0.8 源码；mDNS 服务枚举/缓存与应答冲突机制拆解、检测映射（服务实例名、TTL、响应突发字段）；隔离 VLAN 靶场 | `知识库/网络流量/IoT与OT安全/配网与本地发现/mDNS与DNS-SD/` | 全新，不与 Responder 卡重复 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-006 | 配网与本地发现 | UPnP Device Architecture 2.0 §2/§3、MiniUPnPd 2.3.7；M-SEARCH/NOTIFY、XML 描述与端口映射边界；只读命令卡+蓝队映射表变更日志基线 | `知识库/网络流量/IoT与OT安全/配网与本地发现/SSDP与UPnP/` | 补 Windows SSDP 基线，衔接 B-DEEP-017 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-007 | 配网与本地发现 | BLE Core Spec 5.4 Vol 3 Part C、BlueZ 5.79 `src/agent.c`/`gatt-database.c`、Wi-Fi Easy Connect 与 SoftAP 配网；配网窗口与配对事件日志蓝队检查卡 | `知识库/网络流量/IoT与OT安全/配网与本地发现/BLE与WiFi配网.md` | 扩 R-RF-05/09、B-RF-05 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-008 | 配网与本地发现 | Matter 1.4 Core Spec §4 Commissioning、Thread 1.4 与 Zigbee 3.0 信任中心入网；connectedhomeip v1.4.x / openthread 上游源码与 DAC/NOC 链拆解；仅静态摘录与入网窗口观测 | `知识库/网络流量/IoT与OT安全/配网与本地发现/Matter与Thread入网/` | 全新，深化 R-RF-10 单卡 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-009 | 云 IoT 与设备身份 | RFC 7252 §9（CoAP/DTLS）、LwM2M 1.1 §6 引导与 §7 安全模式；Eclipse Californium 3.12 / wakaama 上游原文+机制拆解+只读命令卡；隔离仿真端点 | `知识库/网络流量/IoT与OT安全/云IoT与设备身份/CoAP与LwM2M/` | 全新，平行于已有 MQTT 专题 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-010 | App-设备-云信任链 | 智能家居 App 登录令牌→云端下发本地控制密钥→LAN 控制链路与设备解绑；公开协议文档静态摘录+来源报告；仅用虚构占位符，不写真实账号/设备操作 | `知识库/网络流量/IoT与OT安全/App设备云信任链/智能家居配网与绑定机制.md` | 全新，连接 R-DEEP-007/B-DEEP-006/12 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-011 | App-设备-云信任链 | HomeKit HAP v2 Pair-Setup/Pair-Verify（SRP+HKDF+Ed25519）与 Matter DAC→NOC→ICAC 链；connectedhomeip 上游源码拆解+静态摘录+配对事件检测映射 | `知识库/网络流量/IoT与OT安全/App设备云信任链/HAP与Matter配对信任链/` | 与 R-DEEP-008/B-DEEP-007 互链，无重复正文 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-012 | 摄像头/NVR | ONVIF Core Spec 2.12/2.13（WS-Security UsernameToken、GetDeviceInformation/GetStreamUri、Profile T/S/G）与 gsoap 上游；只读命令卡+机制拆解+静态摘录 | `知识库/网络流量/IoT与OT安全/摄像头与NVR/ONVIF服务与鉴权/` | 全新，补 B-HW-08 资产字段 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-013 | 路由器/网关 | OpenWrt 24.10 UCI/rpcd/ubus/LuCI/sysupgrade 配置信任链与包签名校验；上游原文+代码配置拆解+检测映射（配置变更与进程字段） | `知识库/网络流量/IoT与OT安全/路由器与网关/OpenWrt管理面与更新校验/` | 全新，细化 B-CHK-32 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-014 | OTA | MCUboot v2.1.0 swap/rollback、RAUC 1.11 bundle 与 slot、SWUpdate 2025.05；上游原文+机制拆解+签名失败/版本单调性/回滚计数检测字段；隔离测试镜像 | `知识库/网络流量/IoT与OT安全/OTA与更新信任/设备端更新包与回滚/` | 深化 R-HW-13 与 B-HW-06 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-015 | OTA 分发元数据 | TUF 1.0.35 规范 §5/§6 与 Uptane 2.1.0（Director/Image 双仓库、时间服务器）；复用 python-tuf v7.0.1 专题并补工业 OTA 上游原文与检测映射 | `知识库/网络流量/IoT与OT安全/OTA与更新信任/Uptane与TUF分发元数据.md` | 复用既有 TUF 专题，不重复源码 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-016 | 测试框架 | boofuzz 0.3.2 扩展 CoAP/MQTT/ONVIF 报文模型、AFLNet、FIRM-AFL；代码卡+靶场隔离/限次/崩溃判据与证据状态 | `知识库/二进制/固件与硬件安全/代码卡/IoT协议模糊测试模型.md` | 扩 R-HW-14 与 R-OT-10 | 认领中（WangWei_CM，2026-12-23） |

#### OT/ICS 与工控系统（红 13 条）

| 编号 | 子方向 | 交付重点 | 建议落点 | 与现有条目关系 | 状态 |
| --- | --- | --- | --- | --- | --- |
| R-DEEP-017 | 电力/变电站 | IEC 61850 Ed.2/2.1（61850-8-1 MMS、9-2 SV、GOOSE）报文栈与 libiec61850 固定版本源码拆解；静态摘录+文档核对 | `知识库/网络流量/IoT与OT安全/电力变电站安全/机制与源码拆解.md`、`上游原文/` | 落实 R-AUDIT-67 的机制层；不重复 OPC UA 专题 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-018 | 电力/变电站 | IEC 61850 只读命令卡：MMS 端点浏览、GOOSE/SV 离线 pcap 解析（`tshark` 过滤与 GOOSE 控制块字段），靶场实测 | `知识库/网络流量/IoT与OT安全/工控协议命令卡/IEC61850.md` | R-AUDIT-67 建议落点；与 `IEC104.md` 并列 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-019 | 工业以太网/现场总线 | PROFINET v2.4 DCP/RT/IRT 帧结构、GSDML 设备描述与工程端口；机制拆解+命令卡，文档核对/靶场实测 | `知识库/网络流量/IoT与OT安全/工业以太网与现场总线/PROFINET机制与识别.md` | 补 R-OT-06 EtherNet/IP 之外的工业以太网 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-020 | 工业以太网/现场总线 | EtherCAT ESC 寄存器、CoE/FoE 邮箱与过程数据帧周期；离线抓包与只读寄存器查看，静态摘录/文档核对 | `知识库/网络流量/IoT与OT安全/工业以太网与现场总线/EtherCAT帧与邮箱.md` | 全库零覆盖；与 PROFINET 并列 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-021 | 工业以太网/现场总线 | PROFIBUS DP（RS-485 帧、GSD）与 Modbus RTU（功能码 01–06/15/16、CRC、广播）串行链路机制与网关边界，文档核对 | `知识库/网络流量/IoT与OT安全/工业以太网与现场总线/PROFIBUS与ModbusRTU.md` | 扩展仅覆盖 Modbus/TCP 的 `Modbus.md` | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-022 | 工业以太网/现场总线 | HART 7 与 WirelessHART（IEEE 802.15.4、TDMA 时隙、会话密钥）及 ISA100.11a 安全机制对照；静态摘录 | `知识库/网络流量/IoT与OT安全/工业以太网与现场总线/HART与工业无线.md` | 全库零覆盖；补仪表层 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-023 | PLC/HMI/SCADA 平台 | Siemens TIA Portal/S7-1500/WinCC：S7comm+ 认证与会话、STEP 7 项目文件与 WinCC 审计日志字段；配置拆解与基线，文档核对 | `知识库/网络流量/IoT与OT安全/PLC与SCADA平台/SiemensTIA与WinCC.md` | 深化通用 `S7comm.md`、`PLC管理面.md` | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-024 | PLC/HMI/SCADA 平台 | Rockwell Studio 5000/Logix 5000 与 FactoryTalk：CIP 会话/身份、FactoryTalk Directory/Audit 日志与项目文件权限，文档核对 | `知识库/网络流量/IoT与OT安全/PLC与SCADA平台/Studio5000与FactoryTalk.md` | 深化 `EtherNetIP.md`，补厂商平台层 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-025 | PLC/HMI/SCADA 平台 | Schneider EcoStruxure/Unity Pro（UMAS）与 Mitsubishi MELSEC（MC 协议、GX Works）工程协议与默认配置拆解，静态摘录/文档核对 | `知识库/网络流量/IoT与OT安全/PLC与SCADA平台/Schneider与MELSEC.md` | 全库零覆盖 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-026 | SIS 安全仪表 | IEC 61508/61511 SIL 分级、SIF 与冗余表决、SIS 与 BPCS 分离机制长文；静态摘录/文档核对 | `知识库/网络流量/IoT与OT安全/SIS安全仪表/SIL与SIS架构机制.md` | 全库零覆盖；与 Triton 案例链 R-DEEP-028 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-027 | OT 恶意软件/案例 | Industroyer/Industroyer2 公开报告复盘：IEC 104/DNP3/Modbus 模块、目标版本前提、影响与来源报告核对（仅离线静态分析） | `知识库/网络流量/IoT与OT安全/OT恶意软件与案例/Industroyer复盘.md` | 关联 `IEC104.md`、`DNP3.md`；证据状态「来源报告」 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-028 | OT 恶意软件/案例 | Triton/TRISIS 公开报告复盘：Triconex 安全控制器、工程站前提、恶意逻辑与检测线索，来源报告+文档核对 | `知识库/网络流量/IoT与OT安全/OT恶意软件与案例/Triton复盘.md` | 链 R-DEEP-026/B-DEEP-031；不作复现执行 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-029 | OT 恶意软件/案例 | Pipedream/Incontroller 公开分析与 ATT&CK ICS 技术映射（T0831/T0836/T0840 等）、复现边界：仅靶场桌面推演与离线样本元数据，不执行载荷，来源报告 | `知识库/网络流量/IoT与OT安全/OT恶意软件与案例/Pipedream与ICS映射.md` | 链 R-FRM-01、R-IMP-01 授权边界 | 认领中（WangWei_CM，2026-12-23） |

#### 无线通信、蜂窝、卫星与定位（红 23 条）

| 编号 | 子方向 | 交付重点 | 建议落点 | 与现有条目关系 | 状态 |
| --- | --- | --- | --- | --- | --- |
| R-DEEP-030 | Wi-Fi 802.11ax/be 与 WPA3 | 上游标准摘录+机制长文：IEEE 802.11ax-2021/802.11be-2024（OFDMA、TWT、MLO、6 GHz）、WPA3-SAE（IEEE 802.11-2020、RFC 7664）握手与公开分析前提；`静态摘录` | `知识库/网络流量/无线与射频安全/机制长文/80211ax_be与WPA3_SAE.md` | 补 R-RF-02/04 中“SAE 无传统握手”的机制出处 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-031 | Wi-Fi 加密与开放认证 | 机制对照：OWE（RFC 8110）、PMF/802.11w-2009（SA Query）、WPA3-Enterprise 192-bit；版本兼容与失败现象；`文档核对` | `知识库/网络流量/无线与射频安全/机制长文/OWE与PMF80211w.md` | 承接 R-RF-03/客户端测试的 PMF 失败分支 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-032 | 802.1X/EAP/EAPOL/RADIUS | 机制+时序拆解：IEEE 802.1X-2020、EAPOL-Key、EAP-TLS（RFC 9190）、TEAP（RFC 7170）、RADIUS（RFC 2865/3579）、RadSec（RFC 6614）；`文档核对` | `知识库/网络流量/无线与射频安全/机制长文/8021X_EAP_EAPOL与RADIUS.md` | 补 B-RF-04 与 RED 二层攻击 802.1X 的无线侧 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-033 | 802.1X 配置拆解 | 代码卡：`hostapd.conf`/`wpa_supplicant.conf` 2.11 与 FreeRADIUS 3.2 `eap.conf`/`clients.conf` 逐段注释，占位符化共享密钥，附 `hostapd -t` 等校验命令；`文档核对` | `知识库/网络流量/无线与射频安全/代码卡/hostapd_FreeRADIUS企业认证配置.md` | 新增配置拆解，链 R-DEEP-032 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-034 | WPA3 能力识别命令卡 | 场景卡：`iw` 6.17、`nmcli` 与 `tshark` 4.6.9 过滤 SAE/PMF/OWE/SA Query 帧，离线核对能力字段，无真实 SSID/MAC；`文档核对` | `知识库/网络流量/无线与射频安全/命令卡/无线命令卡/WPA3与PMF能力识别.md` | 扩展 R-RF-02/04 的 WPA2 前提 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-035 | WIDS/WIPS 与 Rogue AP | 机制长文：Rogue AP/Evil Twin/Karma、传感器布点、WIPS 主动遏制副作用与授权边界、RSSI/TDoA 定位原理；`来源报告` | `知识库/网络流量/无线与射频安全/机制长文/WIDS_WIPS与RogueAP机制.md` | 补 B-RF-01/04 与 R-RF-16 机制出处 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-036 | Wi-Fi 指纹与信道定位 | 命令卡：自有 AP 的 Beacon/Probe 能力字段与厂商标签、信道占用离线统计（`tshark` 字段/统计），仅被动采集并脱敏；`文档核对` | `知识库/网络流量/无线与射频安全/命令卡/无线命令卡/WiFi指纹与信道观测.md` | 扩 R-RF-02 的指纹维度，链 R-DEEP-035 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-037 | Wi-Fi 案例复现边界 | 案例对照：公开 WPA2/WPA3/WPS 分析报告按版本、前提、影响、授权边界与恢复办法整理，不含真实凭据；`来源报告` | `知识库/网络流量/无线与射频安全/案例与复现边界/WiFi公开案例对照.md` | 汇总 R-RF-04/05 失败分支 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-038 | 4G/5G 核心网 | 上游标准摘录+机制长文：3GPP TS 23.501/23.502（Rel-17/18）SBA、N2/NGAP、N3/GTP-U、AMF/SMF/UPF/UDM，4G EPC S1AP/S11/Diameter S6a 信任边界；`静态摘录` | `知识库/网络流量/蜂窝核心/机制长文/4G5G核心网SBA与N2N3.md` | 全新增，HANDOFF 未立项 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-039 | 蜂窝用户面协议 | 报文字段拆解：GTPv1-U（TS 29.281）、GTPv2-C（TS 29.274）、PFCP（TS 29.244，N4）的 TEID/SEID 与会话流程，附 `tshark` 过滤字段；`文档核对` | `知识库/网络流量/蜂窝核心/机制长文/PFCP与GTP报文拆解.md` | 复用库内协议拆解体例，链 R-DEEP-038 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-040 | 蜂窝身份与鉴权 | 机制+复现边界：SUCI/ECIES（TS 33.501 Rel-16/17）、5G AKA/EPS-AKA、IMSI catcher 原理，仅屏蔽室与授权合规前提；`静态摘录` | `知识库/网络流量/蜂窝核心/机制长文/SUCI_ECIES与IMSI_catcher机制.md` | 新增，明确不接真实公网 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-041 | 5G 核心配置拆解 | 代码卡：Open5GS 2.7.x `amf.yaml`/`smf.yaml`/`upf.yaml` 的 PLMN、切片、证书与 N4/N6 字段注释及配置校验命令，全占位符；`文档核对` | `知识库/网络流量/蜂窝核心/代码卡/Open5GS核心网配置拆解.md` | 配置拆解形态，链 R-DEEP-038/12 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-042 | 网络切片与 O-RAN | 机制长文：S-NSSAI/NSI 隔离、O-RAN 近实时 RIC（E2AP）与 F1/NG 开放接口攻击面；`静态摘录` | `知识库/网络流量/蜂窝核心/机制长文/网络切片与ORAN安全边界.md` | 与 R-DEEP-038 并列，不重复核心网基础 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-043 | SIM/eSIM/RSP/OTA | 机制长文：ISO/IEC 7816-4、USIM/ISIM、GSMA SGP.02/SGP.22/SGP.32（RSP）、OTA SMS-SB/APDU 与 SIM 交换流程；`静态摘录` | `知识库/网络流量/蜂窝核心/机制长文/SIM_eSIM_RSP与OTA机制.md` | 补 R-AUDIT-10 手机号绑定项底层原理 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-044 | SS7/SIGTRAN | 机制+案例前提：ITU-T Q.7xx MAP/ISUP/CAP、SIGTRAN M3UA/SCTP（RFC 4666/3868）信任链与公开报告影响条件；`来源报告` | `知识库/网络流量/蜂窝核心/机制长文/SS7与SIGTRAN信令安全.md` | 与 R-DEEP-038 的 5G SBA 区分 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-045 | IMS/VoLTE/SIP | 机制长文：3GPP TS 23.228/24.229、RFC 3261 SIP、VoLTE QCI/5QI 与 AMR、RCS（GSMA RCC.07）、IMS AKA 与 SRTP/DTLS；`静态摘录` | `知识库/网络流量/语音与消息/机制长文/IMS_VoLTE与SIP注册呼叫.md` | 补 Zeek `analyzer.md` 仅 SIP 异常示例的空白 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-046 | WebRTC/PBX 配置 | 代码卡：RFC 8445/5764 ICE/DTLS-SRTP 与 Asterisk 18/20 `pjsip.conf` 认证、拨号计划字段注释及 `asterisk -C <FILE> -t` 校验；`文档核对` | `知识库/网络流量/语音与消息/代码卡/Asterisk_PJSIP与WebRTC媒体配置.md` | 新增语音配置拆解，链 R-DEEP-045 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-047 | 卫星通信链路 | 上游标准摘录+机制长文：DVB-S2/S2X（ETSI EN 302 307-1/-2）、VSAT 拓扑、Iridium/Inmarsat/Starlink 终端协议栈、CCSDS 131.0-B/132.0-B；`静态摘录` | `知识库/网络流量/卫星与定位/机制长文/卫星链路协议与终端栈.md` | 全新子方向 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-048 | 卫星接收流图拆解 | 上游原文+代码卡：GNU Radio 3.10/3.11 `gr-dvbs2rx`/`gr-ccsds` 流图与 IQ 输入参数逐段注释，固定版本与许可，仅授权频段被动接收；`静态摘录` | `知识库/网络流量/卫星与定位/代码卡/卫星接收流图与CCSDS配置拆解.md` | 由 R-RF-14 SDR接收.md 的 IQ 采集延伸 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-049 | GNSS 干扰与欺骗 | 机制+案例边界：GPS L1 C/A、Galileo E1 OS、BeiDou B1C/B1I 信号与导航电文，Jamming/Spoofing/Meaconing 前提与影响，仅屏蔽室/仿真器；`来源报告` | `知识库/网络流量/卫星与定位/机制长文/GNSS信号与干扰欺骗机制.md` | 补 RED 扩展二 GNSS 单行与 OWASP Drone GPS spoofing 项 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-050 | TETRA/DMR/P25 专网 | 机制长文+命令卡：ETSI TETRA（TEA1/2/3）、DMR Tier II/III、P25 Phase 1/2 加密与鉴权，授权频段被动监测与离线回放（`multimon-ng`/`trunk-recorder`）；`来源报告` | `知识库/网络流量/专网与定位/机制长文/TETRA_DMR_P25专网安全.md`；`知识库/网络流量/无线与射频安全/命令卡/无线命令卡/专网被动监测.md` | 新增，与 R-RF-14 并列 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-051 | UWB 与定位 | 机制长文：IEEE 802.15.4z HRPP/IR-UWB、FiRa MAC、ToF/TDoA/AoA 与中继/测距放大前提；`静态摘录` | `知识库/网络流量/专网与定位/机制长文/UWB测距与定位安全.md` | 补 BLE/Zigbee/Matter 之外定位物理层 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-052 | SDR 物理层流图 | 代码卡：GNU Radio 3.11 + SoapySDR 源、FM/ASK/FSK 解调、采样率与 ppm 校准注释，HackRF One/USRP B200 授权前提与校验命令；`文档核对` | `知识库/网络流量/专网与定位/代码卡/GNU_Radio物理层流图.md` | 扩展 R-RF-14 的流图入口，链 R-DEEP-048/29 | 认领中（WangWei_CM，2026-12-23） |

#### 硬件、芯片与固件信任链（红 23 条）

| 编号 | 子方向 | 交付重点 | 建议落点 | 与现有条目关系 | 状态 |
| --- | --- | --- | --- | --- | --- |
| R-DEEP-053 | UEFI 启动链与固件防护 | UEFI Spec 2.10/2.11 安全启动与 Authenticated Variables（PK/KEK/db/dbx、EFI_SIGNATURE_LIST、ESRT）；机制长文 + 规范原文摘录（版本/许可/取得时间） | `知识库/二进制/固件与硬件安全/UEFI安全启动/机制与源码拆解.md`、`上游原文/` | 深化 R-HW-08，补 Windows启动链全景 UEFI 缺口 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-054 | UEFI 启动链与固件防护 | BlackLotus（CVE-2022-21894）、dbx 撤销与 KB5025885 更新边界：影响版本、前提、ESP/bootmgfw 持久化条件、影响与恢复；来源报告 + 案例复现边界（不含真实样本） | `知识库/二进制/固件与硬件安全/UEFI安全启动/案例/BlackLotus与dbx撤销.md` | 链 R-HW-08 与 Windows启动链全景检测映射盲区 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-055 | UEFI 启动链与固件防护 | Intel Boot Guard（FIT/BPM/ACM/KeyManifest，Verified/Measured Boot）与 SMM/SMRR/DMA 隔离；CHIPSEC 1.13.16 模块判读与失败分支；机制 + 场景命令卡 | `知识库/二进制/固件与硬件安全/UEFI安全启动/BootGuard与SMM.md`、`命令卡/固件命令卡/CHIPSEC平台检查.md` | 承接 R-HW-08 `common.bios_wp`/`spi_lock`/`secureboot.variables` | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-056 | TPM 2.0 与度量启动证明 | TCG TPM 2.0 Library Spec Part 1–3（PCR 扩展、SHA-256 bank、NV Index、EK/AK、TPM2_Quote）；机制长文 + tpm2-tools 5.x/6.x 只读命令卡（`tpm2_getcap`、`tpm2_pcrread`、`tpm2_quote`） | `知识库/二进制/固件与硬件安全/TPM与度量启动/TPM2机制与命令卡.md` | 与 WebAuthn TPM 2.0 证明注释相对链接，避免重复 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-057 | TPM 2.0 与度量启动证明 | 度量启动链（CRTM→UEFI→bootmgr→内核，TCG PC Client PFP、IMA 事件日志）与 BitLocker TPM+PIN/PCR7、远程证明消息结构；代码卡（Python 事件日志与 Quote 校验，逐段注释） | `知识库/二进制/固件与硬件安全/TPM与度量启动/代码卡/度量日志与Quote校验.md` | 补 RED-HANDOFF.md:434/467 两条无编号方向行 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-058 | 平台管理引擎与信任根 | Intel ME/CSME 架构（BUP、HAP、CCA、ME FW 分区）、TXE 与 `me_cleaner` 1.2 支持矩阵/风险；上游文档摘录 + 机制长文（文档核对/来源报告） | `知识库/二进制/固件与硬件安全/平台信任根/IntelME与CSME.md` | 新子方向，链 R-HW-08 固件卷解析 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-059 | 平台管理引擎与信任根 | AMD PSP（AMD-SP/PSP FW、SEV/SEV-SNP 证明链）与 Pluton/Titan 类片上信任根机制对照；注明型号与固件版本边界（来源报告） | `知识库/二进制/固件与硬件安全/平台信任根/AMD-PSP与Pluton.md` | 与 R-DEEP-058 平台对照，链 R-DEEP-057 证明链 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-060 | ARM TrustZone/TEE 与 SE | ARM TrustZone（Secure/Non-secure 状态、SCR_EL3、TZASC/TZPC、SMC 约定、安全启动链）机制长文 + ARM 官方文档摘录（版本/许可） | `知识库/二进制/固件与硬件安全/TrustZone与TEE/TrustZone机制.md` | 与 R-DEEP-055 SMM 隔离对照 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-061 | ARM TrustZone/TEE 与 SE | OP-TEE 3.x 源码与配置拆解（CA/TA、安全世界驱动、共享内存与 RPC 边界）、QEMU virt + optee-qemuv8 构建配置代码卡（校验命令与失败分支） | `知识库/二进制/固件与硬件安全/TrustZone与TEE/代码卡/OP-TEE边界拆解.md` | 关联 R-HW-11 QEMU、R-HW-14 fuzz | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-062 | ARM TrustZone/TEE 与 SE | Secure Element（ISO/IEC 7816、GlobalPlatform、Java Card APDU）与 Apple SEP（Boot ROM、固件、数据保护密钥层级）机制对照，来源报告 + 适用条件 | `知识库/二进制/固件与硬件安全/TrustZone与TEE/SE与Apple-SEP.md` | 与 B-DEEP-055 HSM/硬件钱包互链 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-063 | Android 启动信任链与熔丝 | BootROM→ABL→AVB 2.0（vbmeta 哈希/签名、dm-verity 哈希树、回滚索引、verity/permanent 模式）；机制长文 + AOSP `external/avb` 原文摘录 | `知识库/二进制/固件与硬件安全/Android启动链/AVB与dm-verity.md` | 补 RED-HANDOFF「移动端高级」启动链空白 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-064 | Android 启动信任链与熔丝 | OTP/eFuse 与 Anti-Rollback（高通 SECBOOT、熔丝位、SoC 唯一密钥、回滚计数器）、解锁状态判定与不可逆风险；来源报告 + 案例复现边界 | `知识库/二进制/固件与硬件安全/Android启动链/OTP与熔丝.md` | 补 B-HW-03 熔丝项的机理面 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-065 | 固件更新与反回滚 | UEFI capsule（UEFI Spec 2.10 Capsule Update、ESRT、FwUpdateDxe、CapsuleApp）与 fwupd 2.x/LVFS 元数据签名；机制长文 + `fwupdmgr get-devices/get-updates/verify` 只读命令卡 | `知识库/二进制/固件与硬件安全/固件更新/UEFI-capsule与fwupd.md` | 将 R-HW-13 通用验签深化为标准更新框架 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-066 | 固件更新与反回滚 | A/B 分区与 OTA 签名（Android `update_engine`、bootctrl、slot 元数据、delta OTA、回滚窗口）配置/代码拆解 + 签名验证命令卡（静态摘录） | `知识库/二进制/固件与硬件安全/固件更新/AB分区与OTA签名.md` | 补 R-HW-13 版本比较与 B-HW-06 机理 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-067 | 固件成分、提取与仿真 | EMBA 2.x、FACT、binwalk 2.4.3、unblob 26.11.26、avatar 2.x 的提取流程、依赖、权限、误报边界对照；上游 README 摘录与配置拆解（文档核对） | `知识库/二进制/固件与硬件安全/固件分析/提取与仿真工具对照.md` | 汇总并扩展 R-HW-01/02/11 工具边界 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-068 | 固件成分、提取与仿真 | Unicorn 2.x + QEMU 对 Cortex-M/ARM 固件片段做指令级模拟与 MMIO Hook 的代码卡（复用 boofuzz 输入、逐段注释与失败分支） | `知识库/二进制/固件与硬件安全/代码卡/Unicorn固件片段模拟.md` | 关联 R-HW-10/11/14 与 CTF-Wiki Unicorn 页 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-069 | 调试接口与电路观测 | JTAG/SWD 协议与调试认证（IEEE 1149.1 TAP、ARM ADI v6 DP/AP、Secure Debug 解锁）；机制长文 + OpenOCD 0.12.0 目标配置逐段注释 | `知识库/二进制/固件与硬件安全/调试与电路/JTAG-SWD机制与配置.md` | 补 R-HW-05 仅命令卡的机理空白 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-070 | 调试接口与电路观测 | SPI/I2C/UART 电平与时序、CH341A 25xx 引脚与写保护、sigrok-cli 0.7.2 协议解码参数与接线风险；场景命令卡（含失败分支） | `知识库/二进制/固件与硬件安全/命令卡/固件命令卡/板级总线与电平判读.md` | 合并深化 R-HW-04/06/07 的共用电路前提 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-071 | 芯片级攻击与实验 | chip-off 与 PCB 逆向（BGA 拆焊、X-ray/显微检查、飞线、板载总线抓取）流程、前提、损坏风险与复现边界（来源报告，不含真实设备） | `知识库/二进制/固件与硬件安全/芯片级攻击/chip-off与PCB逆向.md` | 补 R-HW-06 离线编程器之外的物理路径 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-072 | 芯片级攻击与实验 | 侧信道 DPA/CPA/TVLA 原理与 ChipWhisperer 5.x（AES-128 功耗迹、相关性系数、迹对齐、固定/随机明文对照）；代码卡与靶场实测边界 | `知识库/二进制/固件与硬件安全/芯片级攻击/代码卡/DPA-CPA与ChipWhisperer.md` | 与 B-AUDIT-33 应用层耗时/填充侧信道区分 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-073 | 芯片级攻击与实验 | 故障注入/电压毛刺（ChipWhisperer Husky、Clock/Voltage glitch、EMFI）机理、成功判据、防护（双轨校验、冗余计算、重试计数）与复现边界 | `知识库/二进制/固件与硬件安全/芯片级攻击/故障注入与防护.md` | 与 R-DEEP-064 熔丝、R-DEEP-069 调试认证构成物理对抗面 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-074 | 外设 DMA 与硬件信任模块 | USB/BadUSB/Facedancer（HID 描述符、Facedancer 固件、按键注入前提、USB 枚举特征）；机制 + 代码卡与授权边界 | `知识库/二进制/固件与硬件安全/外设接口/BadUSB与Facedancer.md` | 补 R-IA-09 未接真实 USB/BadUSB 的空白 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-075 | 外设 DMA 与硬件信任模块 | PCIe/DMA/Thunderbolt 攻击面（IOMMU/VT-d DMA 重映射、中断重映射、Thunderbolt 设备授权与 DMA 防护）；机制长文 + 检测映射链接 | `知识库/二进制/固件与硬件安全/外设接口/PCIe-DMA与Thunderbolt.md` | 深化 IO虚拟化.md IOMMU 理论段，链 R-DEEP-055 SMRR | 认领中（WangWei_CM，2026-12-23） |

#### 车联网、交通与无人系统（红 23 条）

| 编号 | 子方向 | 交付重点 | 建议落点 | 与现有条目关系 | 状态 |
| --- | --- | --- | --- | --- | --- |
| R-DEEP-076 | 车载总线与诊断 | CAN 2.0B/CAN-FD（ISO 11898-1:2015/-2:2016）帧格式、BRS/ESI、位定时、错误帧与 BusOff；`can-utils` 2023.03、SavvyCAN 上游文档；机制+上游原文+命令卡，文档核对 | `知识库/车联网与交通/车载总线与诊断/CAN与CANFD/机制与源码拆解.md`、`上游原文/`、`命令卡/CANFD帧捕获与基线.md` | 扩展 R-RF-15（仅经典 CAN vcan 收发） | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-077 | 车载总线与诊断 | LIN 2.2A/ISO 17987 调度表、同步间隔场、增强校验和与诊断；上游原文+配置拆解+只读命令卡，文档核对 | `知识库/车联网与交通/车载总线与诊断/LIN总线/机制与源码拆解.md`、`上游原文/`、`命令卡/LIN调度表只读观察.md` | 补 R-RF-15 未覆盖总线，链 R-HW-07 逻辑分析仪卡 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-078 | 车载总线与诊断 | FlexRay 3.1.1 静态/动态段、双通道冗余与时钟同步；机制长文+台架只读复现边界，静态摘录 | `知识库/车联网与交通/车载总线与诊断/FlexRay机制/机制与源码拆解.md`、`案例与复现边界.md` | 全新增补，与 R-DEEP-076 并列 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-079 | 车载总线与诊断 | AUTOSAR CP R25-11 SecOC（Freshness Value、MAC、Secured I-PDU）与信任域隔离；上游原文+配置拆解+检测映射（新鲜度/MAC 失败、网关允许列表），静态摘录 | `知识库/车联网与交通/车载总线与诊断/AUTOSAR与SecOC/机制与源码拆解.md`、`上游原文/`、`检测映射.md` | 补 OWASP Automotive 原文提及但无拆解的条目 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-080 | 车载总线与诊断 | UDS ISO 14229-1:2020（0x10/0x22/0x27/0x31/0x34–0x37）、ISO-TP 15765-2、OBD-II 15031-5；`udsoncan` 1.x 源码拆解+台架只读代码卡+检测映射（会话切换、安全访问失败计数、DTC 字段），文档核对，禁道路车辆 | `知识库/车联网与交通/车载总线与诊断/UDS与OBD诊断/机制与源码拆解.md`、`代码卡/UDS只读诊断脚本.md`、`检测映射.md` | 展开 R-RF-15 提及的 UDS，支撑 B-RF-07 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-081 | 车载总线与诊断 | SavvyCAN 上游脚本/DBC 加载与 `vcan` 确定性变异代码卡（参照 R-OT-10 结构）；上游原文+代码卡+案例复现边界，文档核对，仅隔离台架 | `知识库/车联网与交通/车载总线与诊断/CANfuzz与SavvyCAN/上游原文/`、`代码卡/CAN确定性变异实验台.md`、`案例与复现边界.md` | 复用 R-OT-10 代码卡体例，补 R-RF-15 未实测部分 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-082 | 车载以太网与车端计算 | IEEE 802.3bw/802.3bp 100/1000BASE-T1、802.1Q/802.1AE MACsec、gPTP 802.1AS；机制+`tshark` 4.6.9 过滤命令卡，静态摘录/文档核对 | `知识库/车联网与交通/车载以太网与车端计算/车载以太网/机制与源码拆解.md`、`命令卡/车载以太网只读抓包.md` | 新增，位于 R-DEEP-076 总线上层 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-083 | 车载以太网与车端计算 | SOME/IP（R25-11 SD、SOME/IP-TP）与 DoIP（ISO 13400-2:2019 车辆公告/路由激活）；`vsomeip` 上游原文+拆解注释+检测映射（UDP 30490/TCP 13400、路由激活拒绝字段），文档核对 | `知识库/车联网与交通/车载以太网与车端计算/SOMEIP与DoIP/机制与源码拆解.md`、`上游原文/`、`检测映射.md` | 与 R-DEEP-080/B-DEEP-057 通过 DoIP 承载 UDS 形成链路 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-084 | 车载以太网与车端计算 | IVI/Android Automotive（AOSP 14/15 CarService、Vehicle HAL、车控权限）与 TCU/Telematics（eSIM、TLS/MQTT 后端）；机制+配置拆解+蓝队基线（权限、证书校验、调试端口关闭），静态摘录 | `知识库/车联网与交通/车载以太网与车端计算/IVI_TCU与车端计算/IVI与AAOS机制.md`、`TCU与Telematics机制.md`、`检测映射.md` | 相对链接复用库内 Android 权限与 Mosquitto ACL 章节 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-085 | 钥匙准入与定位 | RKE/PKE 滚动码（Keeloq 类计数器同步窗口）与无钥匙进入/启动中继前提；机制+案例复现边界，静态摘录/来源报告，仅自有设备与屏蔽环境 | `知识库/车联网与交通/钥匙准入与定位/滚动码与RKE/机制与源码拆解.md`、`案例与复现边界.md` | 新增，与 R-RF-08/09 蓝牙扫描卡衔接 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-086 | 钥匙准入与定位 | 防盗应答器（ISO 14443/18092）与 TPMS（315/433 MHz 传感器 ID、低频唤醒）；上游原文+只读解码命令卡+检测映射（认证失败、ID 突现基线），文档核对 | `知识库/车联网与交通/钥匙准入与定位/防盗与TPMS/机制与源码拆解.md`、`命令卡/TPMS与应答器只读观察.md`、`检测映射.md` | 复用 R-RF-11/12/14 Proxmark3 与 SDR 文档核对口径 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-087 | OTA与合规 | Uptane 2.1.0 Standard（Director/Image 仓库、Primary/Secondary ECU、partial verification、冻结更新与 rollback）；上游原文+机制+与 python-tuf v7.0.1 差异对照，静态摘录 | `知识库/车联网与交通/OTA与合规/Uptane与车端OTA/上游原文/`、`机制与源码拆解.md`、`与TUFv7.0.1差异对照.md` | 直接复用现有 TUF 专题并补车端专属角色 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-088 | OTA与合规 | 车端 OTA 验签与防降级代码卡（CMS/ECDSA、版本号、中断恢复）；代码卡+检测映射（验签失败、版本回退、写入窗口日志字段），文档核对 | `知识库/车联网与交通/OTA与合规/代码卡/OTA验签与防降级校验.md`、`检测映射.md` | 扩展 R-HW-13 与 B-HW-06 更新基线 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-089 | EV充电与BMS | OCPP 1.6J/2.0.1（WebSocket/JSON-RPC、Authorize/StartTransaction/RemoteStart、Security Profile 1/2 与证书轮换）；上游原文+配置拆解+检测映射（未授权远程启动、证书轮换失败字段），文档核对 | `知识库/车联网与交通/EV充电与BMS/OCPP/机制与源码拆解.md`、`上游原文/`、`代码卡/OCPP只读报文观察配置.md`、`检测映射.md` | 新增，与 R-DEEP-084/B-DEEP-059 TCU 后端通道互链 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-090 | EV充电与BMS | ISO 15118-2/-20（PLC HomePlug Green PHY、V2G 报文、TLS 证书链）与 Plug & Charge 合同证书授权；上游原文+机制+检测映射（握手失败、证书链校验字段），静态摘录 | `知识库/车联网与交通/EV充电与BMS/ISO15118与PlugAndCharge/机制与源码拆解.md`、`上游原文/`、`检测映射.md` | 与 R-DEEP-089/B-DEEP-065 组成桩—车—云链路 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-091 | ADAS与V2X | C-V2X PC5（3GPP/ISO 21217）与 IEEE 1609.2 签名、CAM/DENM/BSM；上游原文+机制+检测映射（验签失败、位置跳变、消息频率基线），静态摘录 | `知识库/车联网与交通/ADAS与V2X/V2X消息安全/机制与源码拆解.md`、`上游原文/`、`检测映射.md` | 新增，复用 OWASP Automotive 信任域分层 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-092 | ADAS与V2X | LiDAR 回放/激光、摄像头对抗与 77 GHz 毫米波干扰公开研究；来源报告+案例复现边界（仿真/台架、隔离场地），静态摘录/来源报告 | `知识库/车联网与交通/ADAS与V2X/传感器欺骗与对抗/机制与源码拆解.md`、`案例与复现边界.md` | 新增，与 B-DEEP-061 GNSS 欺骗互补 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-093 | 交通专用系统 | 铁路 ERTMS/ETCS L1–L3（Euroradio、RBC 切换、Balise 报文）与 GSM-R；上游原文+机制+检测映射（无线鉴权失败、RBC 会话异常、频谱基线），静态摘录 | `知识库/车联网与交通/铁路航空海事/铁路ERTMS与GSM-R/机制与源码拆解.md`、`上游原文/`、`检测映射.md` | 新增，与 R-AUDIT-67 同属关键基础设施协议族 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-094 | 交通专用系统 | 航空 ARINC 429（32-bit 字/奇偶/SSM）、ADS-B（1090 MHz DF17/18 无认证广播）、ACARS；上游原文+只读接收命令卡（`dump1090`/SDR，文档核对）+检测映射（位置跳变、重复 ICAO24、信号强度基线），静态摘录 | `知识库/车联网与交通/铁路航空海事/航空ARINC与ADS-B_ACARS/机制与源码拆解.md`、`上游原文/`、`命令卡/ADS-B与ACARS只读接收.md`、`检测映射.md` | 复用 R-RF-14 SDR 接收卡与 B-RF-08 频谱监测；只读不发射 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-095 | 交通专用系统 | 海事 AIS（161.975/162.025 MHz TDMA）、ECDIS（IEC 61174 海图与航线完整性）、NMEA 0183/2000 PGN；上游原文+只读解码命令卡+检测映射（MMSI 冲突、AIS 跳变、校验和失败），文档核对 | `知识库/车联网与交通/铁路航空海事/海事AIS_ECDIS_NMEA2000/机制与源码拆解.md`、`上游原文/`、`命令卡/AIS与NMEA只读解码.md`、`检测映射.md` | 新增，与 R-RF-14 共用 SDR 前提与脱敏要求 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-096 | 无人机与机器人 | MAVLink 2.0 消息签名、timestamp/生命计数、SERIAL_CONTROL/COMMAND_LONG 边界与 PX4/ArduPilot 公开 CVE 复现边界；上游原文+签名配置代码卡+检测映射（未签名命令、系统 ID 白名单、序号回退），文档核对，仅 SITL | `知识库/车联网与交通/无人机与机器人/MAVLink与飞控/机制与源码拆解.md`、`上游原文/`、`代码卡/MAVLink签名配置与解析.md`、`检测映射.md` | 把 OWASP Drone 英文原文转为库内拆解与 SITL 边界 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-097 | 无人机与机器人 | DJI/DroneID 与 Remote ID（ASTM F3411-22a 蓝牙/Wi-Fi 广播、网络 UTM 上报）；上游原文+机制+检测映射（广播字段完整性、时间/位置跳变、频段合规要求），静态摘录 | `知识库/车联网与交通/无人机与机器人/DroneID与RemoteID/机制与源码拆解.md`、`上游原文/`、`检测映射.md` | 衔接 B-RF-08 频谱合规监测与 RED-HANDOFF 600 GNSS 行 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-098 | 无人机与机器人 | ROS 1/2（Humble/Jazzy）与 DDS/RTPS 发现、SROS 2/DDS Security 证书与 topic 权限；上游原文+策略配置代码卡+检测映射（未授权参与者、异常 topic 频率、权限拒绝日志），文档核对；附工业机器人/AGV（OPC UA/MQTT、示教器与 PLC 边界）及跨载具日志时间线与脱敏取证检查卡 | `知识库/车联网与交通/无人机与机器人/ROS2与DDS安全/机制与源码拆解.md`、`上游原文/`、`代码卡/SROS2策略配置.md`、`检测映射.md`、`工业机器人与AGV/检测映射.md`、`知识库/车联网与交通/检测取证/跨载具日志与时间线.md` | 复用 OPC UA/Mosquitto 拆解体例，汇总 B-RF-07、B-HW-08、B-AUDIT-27 | 认领中（WangWei_CM，2026-12-23） |

#### 网络设备、路由交换与企业网络（红 20 条）

| 编号 | 子方向 | 交付重点 | 建议落点 | 与现有条目关系 | 状态 |
| --- | --- | --- | --- | --- | --- |
| R-DEEP-099 | 多厂商设备 OS/配置 | Cisco IOS 15.2/IOS-XE 17.9/NX-OS 10.x 特权级别、AAA、配置寄存器与运行/启动配置差异；厂商配置指南原文摘录+配置拆解；文档核对 | `知识库/网络流量/网络基础设施攻击面/多厂商OS与配置/CiscoIOS与NXOS配置边界.md` | 细化 R-AUDIT-35，补 CVE 矩阵之外的 OS 机制 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-100 | 多厂商设备 OS/配置 | Juniper JunOS 23.4R2、Fortinet FortiOS 7.4/7.6 管理面层级、回滚、admin 权限与 VDOM 边界；上游原文选章+配置拆解；文档核对 | `知识库/网络流量/网络基础设施攻击面/多厂商OS与配置/JunOS与FortiOS管理面边界.md` | 补 R-AUDIT-35 未展开的 Juniper/Fortinet 配置面 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-101 | 多厂商设备 OS/配置 | PAN-OS 11.1、Check Point R81.20、F5 BIG-IP 17.1、Citrix ADC 14.1、SonicWall SonicOS 7.x 策略对象与管理面模型；配置拆解+只读命令卡；文档核对 | `知识库/网络流量/网络基础设施攻击面/多厂商OS与配置/边界设备配置对象与只读命令卡.md` | 与 R-AUDIT-35、B-AUDIT-24 同产品族，下沉至配置对象 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-102 | 多厂商设备 OS/配置 | 华为 VRP 5.20/8.x、华三 Comware 7、锐捷 RGOS 11.x 管理员级别、AAA/配置保存与导出审计；机制长文+配置拆解；文档核对 | `知识库/网络流量/网络基础设施攻击面/多厂商OS与配置/国产设备VRP与Comware配置边界.md` | HANDOFF 完全遗漏 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-103 | 管理面协议与 AAA | SNMPv3 USM/VACM（RFC 3414/3415）、engineID 与防重放、v1/v2c 差异；RFC 摘录+机制长文；静态摘录/文档核对 | `知识库/网络流量/网络基础设施攻击面/管理面与AAA/SNMPv3机制与RFC原文.md` | 现有仅 `SNMP系统信息读取.md` 等读卡 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-104 | 管理面协议与 AAA | NETCONF（RFC 6241/6242）、RESTCONF（RFC 8040）、gNMI 0.9/1.0 与 YANG；代码卡：模型片段+只读查询请求与鉴权失败分支；文档核对 | `知识库/网络流量/网络基础设施攻击面/管理面与AAA/NETCONF_RESTCONF_gNMI只读代码卡.md` | 管理端口卡仅列 830/tcp，无协议拆解 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-105 | 管理面协议与 AAA | TACACS+（RFC 8907）、RADIUS（RFC 2865/3579/5080）报文与属性；RFC 摘录+机制长文+FreeRADIUS 3.2/tac_plus 配置拆解；文档核对 | `知识库/网络流量/网络基础设施攻击面/管理面与AAA/TACACS与RADIUS机制及配置拆解.md` | 仅 `VPN与设备会话.md` 提及 AAA 日志名 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-106 | 路由协议与劫持 | BGP-4（RFC 4271）选路与路径属性、MD5（RFC 2385）/TCP-AO（RFC 5925）、前缀劫持与路由泄露隔离复现边界；机制长文+案例边界；文档核对 | `知识库/网络流量/网络基础设施攻击面/路由协议安全/BGP机制与劫持复现边界.md` | 仅通用教材 `15-BGP.html`，无安全机制 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-107 | 路由协议与劫持 | RPKI/ROV（RFC 6480/6811/8218）、IRR/AS-SET 与 Routinator/RIPE Validator 校验配置；上游原文+代码配置拆解+只读命令卡 | `知识库/网络流量/网络基础设施攻击面/路由协议安全/RPKI与ROV校验配置拆解.md` | 扩展章节提及 RPKI，无编号条目 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-108 | 路由协议与劫持 | OSPFv2/v3（RFC 2328/5340）与 IS-IS（RFC 1142/5308）认证、邻接条件与 LSA/LSDB 报文字段；机制长文+报文拆解；静态摘录 | `知识库/网络流量/网络基础设施攻击面/路由协议安全/OSPF与ISIS认证及LSDB机制.md` | B-AUDIT-25 有检测项，缺机制 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-109 | 路由协议与劫持 | VRRP（RFC 5798）与 HSRP 虚拟 IP/MAC、优先级抢占与认证机制、网关漂移条件；机制长文+只读命令卡；文档核对 | `知识库/网络流量/网络基础设施攻击面/路由协议安全/VRRP与HSRP首跳冗余机制.md` | 完全缺失 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-110 | 二层与叠加网络 | VLAN（802.1Q）、STP/RSTP/MSTP（802.1D/802.1w/802.1s）BPDU 与根桥状态机、BPDU Guard/Root Guard/端口安全；机制长文+配置拆解 | `知识库/网络流量/网络基础设施攻击面/二层与叠加/VLAN与STP保护机制.md` | R-AUDIT-36 仅分段绕过，补二层根因 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-111 | 二层与叠加网络 | VXLAN（RFC 7348）与 EVPN（RFC 7432/9136）VNI/VTEP、BGP EVPN 路由类型与 ARP/ND 抑制；RFC 摘录+机制长文+配置拆解；文档核对 | `知识库/网络流量/网络基础设施攻击面/二层与叠加/VXLAN与EVPN控制面机制.md` | 完全缺失 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-112 | 二层与叠加网络 | MPLS（RFC 3031）标签栈/LDP、SRv6（RFC 8986）SID、LACP（802.1AX）、LLDP（802.1AB）/CDP 字段与伪造面；机制长文+抓包字段拆解 | `知识库/网络流量/网络基础设施攻击面/二层与叠加/MPLS_SRv6与链路发现协议.md` | 完全缺失 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-113 | IPv6/ND、DHCP 与 DNS 基础设施 | IPv6 ND/RA/SLAAC（RFC 4861/4862/6106）、DHCPv6（RFC 8415）、RA Guard/ND Snooping 与双栈隔离差异；机制长文+配置拆解 | `知识库/网络流量/网络基础设施攻击面/IPv6与基础服务/IPv6_ND与RA安全机制.md` | 细化 R-AUDIT-36 的 RA/DHCPv6 部分 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-114 | IPv6/ND、DHCP 与 DNS 基础设施 | DHCPv4（RFC 2131/2132）与 Relay/Option 82（RFC 3046）、Rogue DHCP 与 DHCP Snooping/DAI 前提；机制长文+只读抓包与租约命令卡 | `知识库/网络流量/网络基础设施攻击面/IPv6与基础服务/DHCP与中继安全机制.md` | 仅 Zeek `Zeek地址分配/原文.md` 有 dhcp.log | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-115 | IPv6/ND、DHCP 与 DNS 基础设施 | BIND 9.20/nsd/Unbound 的 TSIG 动态更新（RFC 2845/2136）、AXFR/IXFR ACL、缓存投毒与 DNSSEC 验证链；上游 ARM 摘录+代码配置拆解 | `知识库/网络流量/网络基础设施攻击面/IPv6与基础服务/DNS服务器配置与解析边界.md` | 现有 DNS 卡为客户端查询，源码专题为 miekg/dns | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-116 | 企业架构与设备取证 | DMZ/多层分段、NAC/802.1X（IEEE 802.1X-2020、EAP-TLS、动态 VLAN/MAB）与 RADIUS 联动；机制长文+配置拆解；文档核对 | `知识库/网络流量/网络基础设施攻击面/企业架构与AAA/NAC与8021X机制.md` | 完全缺失；OWASP 速查仅原则层 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-117 | 企业架构与设备取证 | SASE/SD-WAN/ZTNA 架构（NIST SP 800-207、CSA SASE 框架）策略执行点、控制面与隧道/身份绑定；上游原文节选+机制长文；静态摘录 | `知识库/网络流量/网络基础设施攻击面/企业架构与AAA/SASE_SDWAN_ZTNA架构边界.md` | 完全缺失；SPIRE 是工作负载身份非网络接入 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-118 | 企业架构与设备取证 | 堡垒机/PAM 运维路径：会话录制、凭据代填、命令审计、跳机链路与分段绕过条件；机制长文+授权隔离拓扑案例复现边界；文档核对 | `知识库/网络流量/网络基础设施攻击面/企业架构与AAA/堡垒机与PAM运维路径.md` | 完全缺失 | 认领中（WangWei_CM，2026-12-23） |

#### 密码学工程、PKI、后量子与国密（红 21 条）

| 编号 | 子方向 | 交付重点 | 建议落点 | 与现有条目关系 | 状态 |
| --- | --- | --- | --- | --- | --- |
| R-DEEP-119 | PKI 路径与层级 | RFC 5280 §6.1/6.2 路径校验、BasicConstraints/KeyUsage/NameConstraints/PolicyConstraints、交叉签名与信任锚切换；以 rustls 0.23.49 `webpki/verify.rs` 与 mbedTLS 4.3.0 x509 对照；机制与源码拆解+静态摘录 | `知识库/身份权限/证书身份与运维/PKI路径与信任锚/机制与源码拆解.md`（附`上游原文/`与`拆解注释/`） | 补 `证书身份与运维` 仅覆盖 K8s 续期的空白，链 RFC5280 原文 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-120 | 吊销与 CT | RFC 5280 §5 CRL、RFC 6960 OCSP、RFC 6066 §8 stapling/must-staple、RFC 6962/9162 CT；OpenSSL 3.6.5 `crl`/`ocsp`/`verify -crl_check`；上游原文+代码卡+复现边界 | `知识库/身份权限/证书身份与运维/吊销与透明度/机制与源码拆解.md`、`代码卡/OCSP与CRL校验.md` | 深化 R-CRY-08/26 命令卡，对应 B-CRY-04/13 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-121 | ACME/CAA/ARI | RFC 8555、8659、8737/8738、9773；cert-manager v1.22.0 订单与挑战源码对照，明确 CAA 由 CA 侧校验与 DNS-01 委派前提；代码卡+文档核对 | `知识库/身份权限/证书身份与运维/ACME与CAA/代码卡/ACME订单与CAA核查.md` | 复用本目录 6 份 RFC，补 CAA 独立视角 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-122 | mTLS | RFC 8446 §4.4.2/4.4.4 双向认证与客户端证书身份映射；rustls `client_verifier.rs`/`server_verifier.rs` 与 nginx 1.27、Envoy 1.34 配置；机制+代码卡+静态摘录 | `知识库/Web安全/TLS与证书/mTLS双向认证/机制与源码拆解.md`、`代码卡/mTLS网关配置.md` | 链 rustls 专题，补 B-CRY-01 配置基线对应机制 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-123 | DANE/S-MIME/时间戳 | RFC 6698 TLSA、RFC 8551 S/MIME 4.0、RFC 3161 TSA；OpenSSL `ts`/`smime` 与 `dig` TLSA 查询；上游原文+命令卡+机制说明 | `知识库/身份权限/证书身份与运维/DANE与S-MIME/命令卡/TLSA与邮件签名校验.md` | 补 R-CRY-10 GPG 卡之外的邮件与 DNS 信任体系 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-124 | 代码签名与时间戳 | Authenticode PKCS#7/SignerInfo、RFC 3161 计数器签名、WinVerifyTrust、Apple codesign/notarization、Cosign 3.1.7 对照；机制+上游原文+靶场自签复现边界 | `知识库/安全开发/密码学基础/代码签名与时间戳/机制与源码拆解.md`、`检测映射.md` | 链 R-CRY-28 与 Cosign 专题，对应 B-CRY-06/15 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-125 | HSM 与 PKCS#11 | PKCS#11 v3.0/2.40 会话/对象/属性与权限模型、SoftHSMv2 2.6.1、OpenSC 0.25 `pkcs11-tool`、FIPS 140-3 Level 2/3；机制+源码拆解+静态摘录 | `知识库/身份权限/证书身份与运维/HSM与PKCS11/机制与源码拆解.md`、`上游原文/` | 补 B-CRY-07 中 HSM 机制的空缺 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-126 | 密钥封装与托管 | RFC 9180 HPKE、RFC 7518 JWE、Shamir 门限与托管恢复、envelope 加密；age 1.2 与 AWS KMS `Encrypt`/`Decrypt` 配置代码卡+静态核对 | `知识库/安全开发/密码学基础/密钥封装与托管/代码卡/HPKE与信封加密.md` | 补 R-CRY-11（age 文档核对）的原理与配置层 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-127 | 国密算法工程 | GM/T 0001 ZUC、0002 SM4、0003 SM2、0004 SM3 与 GB/T 32905/32907/32918；GmSSL 3.1/OpenSSL 3.6 国密引擎、hashcat 31100/35100 模式对照；上游原文+机制+代码卡 | `知识库/安全开发/密码学基础/国密算法工程/机制与源码拆解.md`、`上游原文/`、`代码卡/SM2SM4示例.md` | 全库无国密专题，仅 hashcat 上游提及 SM3 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-128 | TLS 1.3/QUIC TLS | RFC 8446、9001、9002；quic-go 0.67.0 与 rustls 0.23.49 握手、0-RTT、密钥调度与恢复对照；机制+拆解注释+静态摘录 | `知识库/Web安全/TLS与证书/TLS13与QUIC-TLS/机制与源码拆解.md`、`拆解注释/` | 复用 QUIC 专题与 rustls 专题，补协议层对照 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-129 | ECH 与 TLS 指纹 | draft-ietf-tls-esni 当前草案、RFC 8446 §4.1.2、JA3/JA4/JARM 与 QUIC 初始包填充；上游原文+机制+检测映射，证据状态标静态摘录/文档核对 | `知识库/Web安全/TLS与证书/ECH与TLS指纹/机制与源码拆解.md`、`检测映射.md` | 补「流量与设施指纹」与 R-C2X 传输指纹的机制依据 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-130 | 证书固定 | RFC 7469 HPKP 废弃说明；Android NSC `network_security_config`、iOS ATS/TrustKit、OkHttp 4.12 CertificatePinner；代码卡+隔离复现边界与回滚 | `知识库/移动安全/操作命令卡/移动命令卡/证书固定.md` 增链 `代码卡/证书固定配置.md` | 将单卡扩为配置代码卡，对应 B-MOB-04/B-AUDIT-30 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-131 | PQC 标准原语 | FIPS 203 ML-KEM、204 ML-DSA、205 SLH-DSA 参数集与安全强度、NIST IR 8547；上游原文摘要+机制长文+文档核对 | `知识库/安全开发/密码学基础/后量子迁移/算法标准与参数集.md`、`上游原文/` | 将 OWASP 速查与 jwx/WebAuthn 的上游提及转为专题 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-132 | 混合模式与复合证书 | draft-ietf-tls-hybrid-design、X25519MLKEM768、RFC 9880 复合 ML-KEM、IETF composite signature、cert-manager v1.22 `MLDSAPrivateKeys`、OpenSSL 3.5/BoringSSL；代码卡+静态摘录 | `知识库/安全开发/密码学基础/后量子迁移/混合密钥交换与复合证书.md`、`代码卡/混合套件配置.md` | 复用 cert-manager 门控注释与 OWASP TLS 推荐 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-133 | Padding Oracle | RFC 5246 §6.2.3.2、Vaudenay 2002、Bleichenbacher 1998；OpenSSL 1.1.1/3.6 与 python-paddingoracle 响应差异对照；代码卡+靶场复现边界与修复主张 | `知识库/安全开发/密码学基础/攻击与CTF/PaddingOracle与CBC翻转.md`、`代码卡/` | 落实 R-AUDIT-58，补 R-CRY-02 对称加密卡机制层 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-134 | nonce/ECDSA/长度扩展 | RFC 5116/8439、RFC 6979 确定性 k、SHA-1/SHA-2 长度扩展、CVE-2022-21449；对照 libsodium 1.0.23 常量时间实现；代码卡+静态摘录 | `知识库/安全开发/密码学基础/攻击与CTF/nonce重用与ECDSA偏差.md`、`长度扩展.md` | 深化 libsodium 专题与 R-CRY-23 弱随机卡 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-135 | RSA 攻击与降级 | Coppersmith、Wiener、共模/小指数、Bleichenbacher 与 RSA-PSS；RFC 8446 §4.1.3/4.2.1 降级防护；机制长文+CTF 案例复现边界 | `知识库/安全开发/密码学基础/攻击与CTF/RSA攻击族与TLS降级.md` | 补 R-AUDIT-58 与 R-CRY-03 非对称卡的原理 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-136 | 协议 crypto | RFC 4120/6113 Kerberos AES-CTS 与 FAST、IEEE 802.11i WPA3/SAE、GSM A5/1–A5/3、LoRaWAN 1.0.4/1.1 AES-128 CMAC；机制长文+上游原文+检测映射 | `知识库/安全开发/密码学基础/协议密码机制/Kerberos-WPA-GSM-LoRaWAN.md` | 对应 B-IDN-02/B-NET-05/B-RF-03，补协议密码层 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-137 | 零知识证明 | Schnorr/Fiat-Shamir、Groth16、PLONK、Bulletproofs、RFC 9380 hash-to-curve；上游原文+机制长文+证明者与验证者边界 | `知识库/安全开发/密码学基础/隐私增强密码/零知识证明机制.md`、`上游原文/` | 全库空白，与 R-AUDIT-56 隐私攻击形成攻防对照 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-138 | MPC 与阈值签名 | Shamir 门限、GG18/GG20、RFC 9591 FROST、阈值 ECDSA；机制+代码卡（自有测试密钥）+静态核对 | `知识库/安全开发/密码学基础/隐私增强密码/MPC与阈值签名.md`、`代码卡/FROST示例.md` | 与 R-DEEP-126 密钥托管、R-DEEP-125 PKCS#11 互补 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-139 | FHE 与匿名凭证 | BFV/CKKS/TFHE 与 Zama TFHE-rs 1.x、Idemix/CL 签名、W3C VC 选择性披露、ISO/IEC 18013-5 mdoc；上游原文+机制长文+文档核对 | `知识库/安全开发/密码学基础/隐私增强密码/FHE与匿名凭证.md`、`上游原文/` | 补隐私计算与可验证凭证方向空白 | 认领中（WangWei_CM，2026-12-23） |

#### 物理安全、楼宇自控与安防（红 21 条）

| 编号 | 子方向 | 交付重点 | 建议落点 | 与现有条目关系 | 状态 |
| --- | --- | --- | --- | --- | --- |
| R-DEEP-140 | 门禁与智能锁 | HID Prox 125kHz、HID 26/37-bit Wiegand、AWID/EM410x 编码与 Facility Code 字段；机制长文+上游协议静态摘录，文档核对；仅自有卡片 | `知识库/物理安全与楼宇安防/门禁与智能锁/机制与源码拆解.md` | 补 R-RF-12 机制层 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-141 | 门禁与智能锁 | iClass Legacy/Standard（hashcat 36900/36901）与 Seos 认证/密钥派生；Proxmark3 Iceman 稳定版 `hf iclass` 拆解；上游原文+拆解注释+命令卡，限授权卡并写明读卡器恢复 | `知识库/物理安全与楼宇安防/门禁与智能锁/拆解注释/01-iClass与Seos.md`、`知识库/物理安全与楼宇安防/命令卡/iClass只读识别.md` | 复用 hashcat-example-hashes 静态摘录 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-142 | 门禁与智能锁 | MIFARE Classic Crypto1（nested/hardnested 前提）与 DESFire EV1/EV2/EV3 AES 认证及安全等级对照；机制长文+来源报告，仅自有标签 | `知识库/物理安全与楼宇安防/门禁与智能锁/机制与源码拆解-MIFARE与DESFire.md` | 深化 R-RF-11、R-RF-13 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-143 | 门禁与智能锁 | BLE 智能锁配对/GATT 特征值、密码锁键盘时序与机械锁芯等级（ANSI/BHMA A156）；命令卡+配置拆解，限自有锁具并写明恢复原凭据与机械复位 | `知识库/物理安全与楼宇安防/门禁与智能锁/命令卡/BLE锁与密码锁.md` | 衔接 R-RF-09 BLE分析 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-144 | 证件 | ICAO 9303 Part 11 eMRTD：BAC/EAC/PACE、EF/DG 结构、CSCA/DSC 信任链；上游规范静态摘录+机制长文 | `知识库/物理安全与楼宇安防/证件/上游原文/ICAO9303-Part11/`、`知识库/物理安全与楼宇安防/证件/机制与源码拆解.md` | 全新增补 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-145 | 证件 | PIV/CAC（FIPS 201-2、SP 800-73/78）CHUID/CERT 数据对象、PC/SC 与 PIV 槽位只读枚举；拆解注释+命令卡，文档核对、限自有测试卡 | `知识库/物理安全与楼宇安防/证件/拆解注释/PIV与CAC数据对象.md`、`知识库/物理安全与楼宇安防/命令卡/PIV只读枚举.md` | 关联 Cosign PIV 签名路径，补证件侧 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-146 | 生物识别 | 指纹/人脸/虹膜/语音采集与 ISO/IEC 19794 模板格式、ISO/IEC 30107 PAD 等级；上游标准静态摘录+机制长文 | `知识库/物理安全与楼宇安防/生物识别/机制与源码拆解.md` | 全新增补 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-147 | 生物识别 | 活体检测与深伪呈现边界、Windows Hello 生物识别与 TPM 绑定、WebAuthn UV 标志信任关系；拆解注释+来源报告，限自有设备 | `知识库/物理安全与楼宇安防/生物识别/拆解注释/活体与UV信任链.md` | 链接 WebAuthn 与 Windows Hello 方向行 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-148 | 物理渗透 | 尾随/伪装/角色 pretext 与反折返、访客流程的授权演练剧本与失败分支；方法论模板+来源报告，仅书面授权自有场地、明确时间窗与现场恢复/告知要求 | `知识库/物理安全与楼宇安防/物理渗透/方法论/尾随与伪装演练边界.md` | 衔接 R-AUDIT-65、R-ACC-02 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-149 | 物理渗透 | USB drop/BadUSB（HID 描述符、大容量存储）与 315/433 MHz 遥控滚动码重放边界；命令卡+配置拆解，文档核对，限自有设备与隔离终端并写明设备移除与策略恢复 | `知识库/物理安全与楼宇安防/物理渗透/命令卡/USB与遥控入口.md` | 衔接 R-IA-09 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-150 | 楼宇自控 | KNX/KNXnet/IP（3671）与 KNX IP Secure 报文结构、Device Authentication Code（hashcat 25900）；上游规范静态摘录+机制长文 | `知识库/物理安全与楼宇安防/楼宇自控/机制与源码拆解-KNX.md` | 复用 hashcat 25900 条目 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-151 | 楼宇自控 | LonWorks（LonTalk/FTT-10、Neuron ID、LNS）与 DALI/DALI-2 照明总线寻址/命令帧；机制长文+来源报告，仅仿真或自有设备 | `知识库/物理安全与楼宇安防/楼宇自控/机制与源码拆解-LonWorks与DALI.md` | 新增 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-152 | 楼宇自控 | BACnet/IP 与 BACnet/SC（BVLC/NPDU/APDU、Who-Is、ReadProperty、COV、WriteProperty 权限）；上游规范静态摘录+只读命令卡，限授权仿真台、禁止生产写入 | `知识库/物理安全与楼宇安防/楼宇自控/机制与源码拆解-BACnet.md`、`知识库/物理安全与楼宇安防/命令卡/BACnet只读发现.md` | 深化 R-OT-07 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-153 | 楼宇自控 | 门禁控制器与 HVAC/BA 集成点映射（BACnet 对象到门/空调、BACnet–Modbus 网关、默认凭据与固件版本）；代码配置拆解+文档核对 | `知识库/物理安全与楼宇安防/楼宇自控/拆解注释/门禁控制器与HVAC映射.md` | 连接 B-DEEP-098 与 R-OT-01 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-154 | CCTV/视频监控 | ONVIF Profile S/T（GetCapabilities/GetStreamUri、WS-Security UsernameToken）与 RTSP 554 Basic/Digest 认证；上游规范静态摘录+机制长文 | `知识库/物理安全与楼宇安防/CCTV与视频监控/机制与源码拆解-ONVIF与RTSP.md` | 新增，curl 仅列端口 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-155 | CCTV/视频监控 | Dahua/Hikvision 设备与 NVR/P2P 云公开版本差异、默认凭据与固件更新边界；来源报告+只读命令卡，限自有设备、不连生产视频网、测试后恢复账户与网络设置 | `知识库/物理安全与楼宇安防/CCTV与视频监控/命令卡/设备与NVR只读核对.md` | 新增 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-156 | 报警/对讲/集成平台 | 入侵报警主机（分区/布撤防/CID 事件码）与楼宇对讲（SIP/RTSP 门口机、室内机）协议与日志机制；上游手册静态摘录+机制长文 | `知识库/物理安全与楼宇安防/报警对讲与集成平台/机制与源码拆解.md` | 新增 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-157 | 报警/对讲/集成平台 | 安防集成平台（VMS/ACS/BA 联动）API、事件总线、权限模型与默认证书/口令；代码配置拆解+来源报告，限自有平台只读审计 | `知识库/物理安全与楼宇安防/报警对讲与集成平台/拆解注释/集成平台权限与联动.md` | 串联 B-DEEP-098/19/22 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-158 | ATM/保险柜/自助终端 | 保险柜机械/电子锁、ATM 出钞模块、自助终端 USB/串口服务面与 HSM/PIN Pad 机制；标准与厂商公开手册静态摘录+机制长文 | `知识库/物理安全与楼宇安防/ATM保险柜与自助终端/机制与源码拆解.md` | 新增 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-159 | ATM/保险柜/自助终端 | 自助终端系统服务加固核对、外设固件版本与默认凭据审计清单；命令卡+配置拆解（文档核对），限自有/书面授权设备，禁止接入生产支付网并保留恢复镜像 | `知识库/物理安全与楼宇安防/ATM保险柜与自助终端/命令卡/终端只读核对.md` | 关联 B-HW-05、B-HW-08 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-160 | 物理安全评估标准与检测 | 物理评估方法：NIST SP 800-115 四阶段、PTES 前期交互与范围、ISO/IEC 27001:2022 附录 A 7.1–7.4 物理控制；上游原文静态摘录+方法论模板，含范围、停止条件、证据分级与恢复要求 | `知识库/物理安全与楼宇安防/评估标准与方法/机制与源码拆解-评估标准.md` | 衔接 PTES/NIST 行与 R-AUDIT-22 | 认领中（WangWei_CM，2026-12-23） |

#### 关键行业与遗留系统（红 18 条）

| 编号 | 子方向 | 交付重点 | 建议落点 | 与现有条目关系 | 状态 |
| --- | --- | --- | --- | --- | --- |
| R-DEEP-161 | 大型机 z/OS | RACF RACFDB/profile/PERMIT/SETROPTS、KDFAES（hashcat 8500/14200/37500）、ACF2 LOGONID、Top Secret 分区；IBM 手册选章+机制长文+只读核查命令卡；静态摘录/文档核对 | `知识库/关键行业与遗留系统/大型机zOS/身份与访问/RACF与ACF2机制.md`、`命令卡/RACF只读核查.md` | 衔接 hashcat 散列样例，无机制正文 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-162 | 大型机 z/OS | CICS TRANSID/COMMAREA、IMS MPP、DB2 for z/OS 授权与 SYSIBMADM、JCL JOBLIB/STEPLIB/APF、COBOL 调用边界；机制长文+JCL 注释拆解+只读命令卡；文档核对 | `知识库/关键行业与遗留系统/大型机zOS/事务与作业/CICS_IMS_JCL_COBOL.md`、`拆解注释/JCL片段注释.md` | 链接 `SQL Injection/DB2 Injection.md` | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-163 | 大型机 z/OS | VTAM/APPN、TN3270E、AT-TLS、OMVS/FTP、z/OS Connect EE；入口指纹与证书策略只读核查、失败分支与复现边界；命令卡+检测映射；文档核对 | `知识库/关键行业与遗留系统/大型机zOS/命令卡/TN3270与AT-TLS核查.md`、`检测映射/zOS网络观测.md` | 新增，不重复通用网络卡 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-164 | IBM i / AS400 | IBM i 7.4/7.5 对象模型、*PUBLIC/授权列表、adopted authority、QSYS2.QCMDEXC 与 CL 调用前提；机制长文+IBM 文档选章；静态摘录/文档核对 | `知识库/关键行业与遗留系统/IBM-i/对象权限/IBM_i权限与CL执行面.md` | 衔接 `DB2 Injection.md` 中 IBM i 段 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-165 | IBM i / AS400 | TN5250（992/tcp）、Telnet、FTP、ODBC/JDBC、Navigator 与 HTTP 管理口；只读服务与版本核对命令卡、占位符、隔离复现边界；文档核对 | `知识库/关键行业与遗留系统/IBM-i/命令卡/5250与外围入口.md` | 新增，无专用卡 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-166 | 旧 Unix 与旧 Windows | AIX {smd5}/{ssha256}/{ssha512}、/etc/security/passwd、Solaris shadow/crypt、HP-UX trusted system、PAM/NSS；机制长文+上游 hashcat 对照+PAM 配置拆解；静态摘录/文档核对 | `知识库/关键行业与遗留系统/遗留主机/旧Unix/认证与口令机制.md`、`拆解注释/PAM配置注释.md` | 扩展 hashcat 散列样例 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-167 | 旧 Unix 与旧 Windows | XP SP2 SafeDllSearchMode、Win7 UAC「Never notify」与 Win8+ 差异、XP/2003 SCM 默认权限、KB2871997 WDigest、at.exe/.job、Sysmon 22 自 8.1 起；机制长文+Microsoft Docs 版本对照；文档核对 | `知识库/关键行业与遗留系统/遗留主机/旧Windows/XP_2003_7版本差异与观测缺口.md` | 汇总白加黑卡与令牌模型中的散点版本条件 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-168 | 旧 Unix 与旧 Windows | XP/2003/7 HMI 与工程站宿主、工程备份与凭据残留、跨网段跳板与数据摆渡；公开复盘静态摘录+边界与只读核查命令卡；来源报告/静态摘录 | `知识库/关键行业与遗留系统/遗留主机/工控遗留宿主/上位机与迁移风险.md` | 只写宿主，链接 `工控协议命令卡/安全边界.md`，不重复 OT 协议 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-169 | 医疗 | HL7 v2.x MLLP 帧/MSH/PID/OBX 转义与 ACK、FHIR R4/R5 REST 与 SMART on FHIR OAuth scope/$export；机制长文+MLLP 解析注释+只读命令卡；文档核对 | `知识库/关键行业与遗留系统/医疗健康/HL7与FHIR/接口机制.md`、`代码卡/MLLP解析校验.md` | 新增，与 Presidio 无重叠 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-170 | 医疗 | DICOM PS3.10/PDU、DIMSE C-STORE/C-FIND/C-MOVE、Worklist、像素烧录文本与元数据 PHI；上游标准选章+脱敏配置代码卡+复现边界；静态摘录/文档核对 | `知识库/关键行业与遗留系统/医疗健康/DICOM与PACS/DICOM_PHI边界.md`、`代码卡/元数据与像素脱敏配置.md` | 补齐 Presidio「不脱元数据 PHI」缺口 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-171 | 医疗 | IEC 80001-1/2-2、FDA 医疗器械网络安全指南、UL 2900、病房/临床网分区、默认凭据与明文遥测；上游原文选章+只读资产核查命令卡+禁写操作边界；文档核对 | `知识库/关键行业与遗留系统/医疗健康/IoMT与合规/医疗设备风险.md`、`命令卡/IoMT只读核查.md` | 新增，分区思路链 `测绘与分区.md` | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-172 | 金融支付 | SWIFTNet FIN/InterAct、MT 块结构与认证、ISO 20022 MX（pacs/pain/camt）XML 签名、RMA、SWIFT CSP/CSCF；上游样例与清单+机制长文+验签配置拆解；静态摘录/文档核对 | `知识库/关键行业与遗留系统/金融支付/SWIFT与ISO20022/报文安全.md`、`拆解注释/MX验签配置注释.md` | 新增，AWS playbook 仅提 SWIFT code | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-173 | 金融支付 | ISO 8583 MTI/位图/DE、ISO 9564 PIN Block（Format 0/1/3）、ANSI X9.9/X9.19 MAC、ZMK/ZPK/TMK 层级与收单—转接—发卡流；机制长文+解析与 MAC 校验代码卡；文档核对 | `知识库/关键行业与遗留系统/金融支付/ISO8583/授权报文机制.md`、`代码卡/8583解析与MAC校验.md` | 新增，仅用占位符，不写真实密钥 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-174 | 金融支付 | EMV Book 1–4、SDA/DDA/CDA、ARQC/TC/AAC、Issuer Script、PCI PTS、POS/ATM 固件与读卡器；上游选章+机制长文+仿真终端复现边界；静态摘录/文档核对 | `知识库/关键行业与遗留系统/金融支付/EMV与终端/EMV与POS_ATM.md` | 新增，与移动银行木马 R-AUDIT-66 分工 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-175 | 电子政务/社保/税务 | 政务统一身份认证、政务 CA 与电子印章、X.509 证书链/SAML/OIDC 联邦、等保2.0 三级身份鉴别；机制长文+验签配置拆解+检测映射；文档核对 | `知识库/关键行业与遗留系统/电子政务/统一身份/政务CA与联邦认证.md`、`拆解注释/验签配置注释.md` | 衔接 `R-AUDIT-22` 的合规基线 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-176 | 电子政务/社保/税务 | 社保/税务申报报文签名、政务数据共享交换平台与前置机摆渡、批量查询接口；只读接口与证书配置命令卡+配置拆解；文档核对 | `知识库/关键行业与遗留系统/电子政务/社保税务接口/申报与共享交换.md`、`命令卡/前置机只读核查.md` | 新增，与支付链路 R-AUDIT-07 业务不同 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-177 | 能源/交通行业系统 | ETC 收费清分、轨道交通 AFC 票务与信号维护终端、时钟同步与旧证书接口；机制长文+只读资产与证书核对命令卡+复现边界；文档核对 | `知识库/关键行业与遗留系统/能源交通/交通/收费与信号运维系统.md`、`命令卡/交通旧接口核对.md` | 新增，不含 Modbus/DNP3 协议细节 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-178 | 迁移遗留风险与补偿控制 | 大型机/IBM i 数据迁移、主机身份与 AD/Kerberos/LDAP 桥接、协议转换网关、双写对账差异与影子接口；上游迁移指南选章+机制长文+只读账户映射核对命令卡；静态摘录/文档核对 | `知识库/关键行业与遗留系统/迁移与补偿/迁移并行期风险.md`、`命令卡/身份映射只读核对.md` | 新增，串接 R-DEEP-161/05/08 目录 | 认领中（WangWei_CM，2026-12-23） |

#### 数据安全、隐私与合规治理（红 3 条）

| 编号 | 子方向 | 交付重点 | 建议落点 | 与现有条目关系 | 状态 |
| --- | --- | --- | --- | --- | --- |
| R-DEEP-179 | DLP 绕过观测 | 基于库内 T1027 测试 #5/#6 原文，补宏/编码/压缩/分块/ASCII smuggling 的网关与出口日志字段、关联规则方向与误报；`静态摘录`+检测映射 | `知识库/安全治理与合规/DLP与数据外发/DLP规避观测.md` | 对照 B-AUDIT-32、R-EXF-01 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-180 | 重识别/k-匿名 | 准标识符链接、singling-out/推断路径，k-匿名/l-多样性/t-接近性定义与 ARX 固定版本参数；发布数据评估判据；`静态摘录`+机制对照 | `知识库/安全治理与合规/脱敏与隐私增强/重识别与k匿名评估.md` | 承接 R-AUDIT-56，补蓝队评估 | 认领中（WangWei_CM，2026-12-23） |
| R-DEEP-181 | 合成数据 | SDV/CTGAN 固定版本、成员/属性推断评估指标与效用-隐私权衡；发布前检查卡与证据状态要求；`静态摘录` | `知识库/安全治理与合规/脱敏与隐私增强/合成数据隐私评估.md` | 关联 R-AUDIT-54 | 认领中（WangWei_CM，2026-12-23） |

#### 威胁情报、安全运营与安全架构（红 1 条）

| 编号 | 子方向 | 交付重点 | 建议落点 | 与现有条目关系 | 状态 |
| --- | --- | --- | --- | --- | --- |
| R-DEEP-182 | APT 追踪与归因 | 公开活动报告结构化字段、TTP 重叠与基础设施关联、归因置信度与误归因案例；少量红队情报消费机制说明（来源报告） | `知识库/检测响应/威胁情报/攻击模型与归因/APT追踪与归因.md` | 链接 `R-OPS-03`、`R-AUDIT-57`，避免写入真实目标与凭据 | 认领中（WangWei_CM，2026-12-23） |


## 扩展研究与资料收集方向

本节于2026-12-21补充，供协作选题、查找和收集资料，共15组、120个细方向。各项初始状态均为“候选／待查重”，尚未逐项核对已有材料，不表示已认领、已收录或已验证；本次只补规划，未联网检索资料。

优先补企业身份、Web/API权限、云身份和构建发布，再把日志、版本条件、失败案例和恢复证据连接起来。每行可以独立交付，按一个问题收完整章节、配置、源码片段或公开案例，不要求先完成整组。

### 选题与归档方式

- 下列“目录”是建议位置，反引号中的路径不代表目录已经建立；有实际材料后再建目录。已有相同正文只保存一份，跨方向用相对链接引用。
- Web、云、供应链、移动端和检测资料优先归入现有学科树。红队入口串联跨组件场景、权限关系与证据，避免复制第二套教程。
- 选题时先核对原文实际许可、平台和版本；需要固定行为时，记录源码提交、依赖和配置。厂商文档、维护者说明、补丁、测试和公开复盘可以互相补充，检索词或公告标题不算取得全文。
- 每次交接分别写“原文已存”“说明已交付”“静态核验通过”“来源报告”“本机实测”及剩余缺口。已交付选题保留对应正文入口，并在对应任务的交接记录中说明完成情况。
- 既有A—H编号保持原状；以下按语义标题选题，不增加全局资料编号。

### 企业身份与权限生命周期

建议目录：`知识库/身份权限/凭据获取与身份攻击/企业身份与信任关系/`。适合收身份架构图、权限配置说明、目录变更事件与账户生命周期案例。

| 细方向 | 具体研究问题与值得收集的材料 | 建议子目录 |
| --- | --- | --- |
| 目录信任与身份同步 | 本地目录、云目录、同步代理和业务应用分别以哪个标识识别人；同步范围、冲突和失败如何改变授权结果？ | `目录信任与身份同步/` |
| 用户、组与嵌套授权 | 直接成员、嵌套组、动态组、继承和显式拒绝如何合并；应用取得的组信息是否完整？ | `组成员与授权继承/` |
| 服务账户生命周期 | 谁创建、使用、轮换和停用服务账户；无人维护的账户、共享账户及依赖关系如何记录？ | `服务账户生命周期/` |
| 临时管理员权限 | 提权申请、审批、激活、过期、紧急访问和审计之间如何衔接；已有会话何时失去权限？ | `临时权限与审批/` |
| 来宾与外部协作身份 | 邀请、外部租户、共享空间、域限制和来宾清退如何协作；外部身份的权限由哪方管理？ | `来宾与跨组织协作/` |
| 入职、转岗与离职 | 账户停用后，应用会话、API凭据、后台任务与共享资源访问何时停止；哪些系统需要独立撤销？ | `入转离与权限撤销/` |
| 身份恢复与支持流程 | 人工客服、管理员重置、自助恢复和备用联系方式如何确认主体；恢复后哪些权限需要重新核对？ | `身份恢复与支持流程/` |
| 身份标识与审计关联 | 用户名、对象ID、主体ID、设备ID和关联ID能否跨应用对应；重命名、删除重建和时间偏差怎样影响调查？ | `身份标识与事件关联/` |

### OAuth、OIDC、SAML与会话集成

优先复用目录：`知识库/Web安全/OAuth与OIDC/`、`知识库/Web安全/SAML集成/`、`知识库/Web安全/Cookie与会话/`。按应用集成和授权流程收集完整资料。

| 细方向 | 具体研究问题与值得收集的材料 | 建议专题名 |
| --- | --- | --- |
| 登录流程与参与方 | 浏览器、客户端、身份提供方、资源服务器各自维护什么状态；公开与机密客户端的部署前提有何不同？ | `登录流程与参与方/` |
| 回调与登录事务关联 | 回调地址注册、登录事务关联、浏览器标签页和并发登录如何配合；失败时是否留下错误的会话状态？ | `回调与登录事务/` |
| 账户绑定与解除 | 首次登录、已有账号匹配、邮箱变更和解除绑定如何决定账户归属；是否要求重新确认当前身份？ | `账户绑定与解除/` |
| 租户与组织路由 | 登录发现、组织域、访客身份、默认租户与应用实例如何关联；身份认证成功后由谁决定组织访问权？ | `租户与组织路由/` |
| 授权范围与用户同意 | scope、应用角色、管理员同意、增量授权与实际API权限如何对应；撤回同意后哪些访问仍存在？ | `授权范围与同意/` |
| 刷新与设备会话管理 | 刷新凭据轮换、设备列表、并发会话、异常复用告警与用户主动撤销如何配合？ | `刷新与设备会话/` |
| SAML应用集成 | 主体标识、属性映射、应用实例、接收方、有效期和会话建立配置如何对应；收集厂商互操作及错误配置案例。 | `SAML属性与会话配置/` |
| 单点退出与权限变更传播 | 应用退出、身份提供方退出、浏览器关闭、账号停用和角色变更分别影响哪些会话；失败能否被观察？ | `退出与变更传播/` |

### 证书身份与ADCS配置

建议目录：`知识库/身份权限/凭据获取与身份攻击/证书身份与ADCS配置/`。聚焦申请、配置、权限、信任部署与审计，使用官方运维文档和配置案例。

| 细方向 | 具体研究问题与值得收集的材料 | 建议子目录 |
| --- | --- | --- |
| CA层级与运维职责 | 根CA、签发CA、注册服务和使用证书的业务分别由谁维护；信任分发和故障影响范围是什么？ | `CA层级与职责/` |
| 模板与申请权限 | 谁能读取、申请、自动注册或管理模板；模板权限与最终证书用途是否一致？ | `模板与申请权限/` |
| 申请主体与审批 | 申请者身份、证书主体字段、人工审批、代理申请和业务登记信息如何对应？ | `主体与审批流程/` |
| 证书用途与身份映射 | 证书用途约束、使用方身份映射和账户状态如何共同决定访问；收集版本迁移说明与配置差异。 | `用途与身份映射/` |
| 注册服务与管理接口 | Web注册、设备注册、代理服务和管理接口的认证、网络暴露与日志分别在哪里配置？ | `注册服务与管理接口/` |
| 自动注册与设备生命周期 | 设备入网、续期、重装、退出组织和丢失后怎样停止继续使用既有身份；失败怎样告警？ | `自动注册与设备生命周期/` |
| 吊销与信任变更传播 | 吊销发布、验证端缓存、离线节点和业务重连如何影响失效时间；如何记录实际生效窗口？ | `吊销与信任变更/` |
| 配置变更与事件调查 | 模板修改、权限调整、证书签发和吊销事件如何关联；备份恢复与迁移前后哪些设置需要复核？ | `配置审计与恢复/` |

### Web与API权限及业务状态

优先复用目录：`知识库/Web安全/对象权限/`、`多租户隔离/`、`业务逻辑/`、`竞态与幂等/`。适合收访问矩阵、状态机、查询作用域和公开根因分析。

| 细方向 | 具体研究问题与值得收集的材料 | 建议专题名 |
| --- | --- | --- |
| 对象与动作授权 | 读取、修改、删除、复制和分享是否分别检查权限；父资源授权是否覆盖子对象及附件？ | `对象与动作授权/` |
| 多租户上下文传播 | 租户信息如何进入查询、缓存、消息和后台任务；服务端使用哪个字段作为可信租户上下文？ | `租户上下文传播/` |
| 字段级读写权限 | 请求模型、更新白名单、数据库字段和响应模型如何对应；内部状态字段是否存在独立控制？ | `字段级读写权限/` |
| 批量与异步接口 | 批量操作逐项还是整体授权；导出、报表、通知和定时任务是否保留发起者及租户约束？ | `批量与异步权限/` |
| 邀请、分享与链接生命周期 | 受邀主体、分享范围、有效期、撤回、资源转移和权限降级怎样影响既有访问？ | `邀请与分享生命周期/` |
| 管理员代操作与支持工具 | 代登录、工单附件、客服检索和后台修复接口如何授权、提示用户并留下可关联记录？ | `管理员代操作/` |
| 业务状态转换 | 订单、审批、积分、订阅和退款的前置状态由谁检查；不同接口是否共享同一套规则？ | `业务状态转换/` |
| 并发、幂等与失败补偿 | 重复提交、消息重投、超时重试和部分失败是否破坏业务约束；事务、唯一约束和补偿如何配合？ | `并发与失败补偿/` |

### 服务端输入与处理链

优先复用Web安全下对应漏洞目录；跨组件说明可归入`知识库/Web安全/漏洞机制与输入边界/`。每项跟踪输入、解析结果、资源与最终影响，不只按漏洞名称收文章。

| 细方向 | 具体研究问题与值得收集的材料 | 建议专题名 |
| --- | --- | --- |
| 规范化与重复解析 | URL、路径、Unicode、重复参数和类型转换经过多层组件后是否保持相同含义；修复在哪一层生效？ | `规范化与重复解析/` |
| SQL、ORM与查询结构 | 数据值、排序、字段、表名、表达式和原始查询分别如何构造；二次读取的数据是否重新进入查询结构？ | `查询结构与二阶数据流/` |
| 文档数据库与搜索DSL | 对象、数组、操作符、过滤条件和脚本功能怎样进入数据库或搜索服务；模式校验覆盖哪些结构？ | `文档查询与搜索DSL/` |
| 服务端取回资源 | URL校验、DNS、重定向、代理、出口控制和目标服务权限如何协作；不同客户端库有何差异？ | `服务端取回资源边界/` |
| 文件与归档处理 | 上传、解压、重命名、符号链接、覆盖和下载经过哪些目录边界；检查与实际打开之间有什么时间差？ | `文件与归档处理链/` |
| 模板与序列化边界 | 哪些输入仅是数据，哪些会被解释为模板或对象结构；默认配置、允许类型和升级改变了什么？ | `模板与对象还原/` |
| 媒体与文档转换器 | 图片、PDF、Office和音视频任务会读取哪些外部资源、启动哪些子进程；资源预算与隔离怎样设置？ | `媒体与文档转换链/` |
| 任务队列与回调 | 消息生产者、消费者、Webhook发送方和接收方分别在哪里验证主体、目标和操作；重放与失败如何处理？ | `任务队列与回调边界/` |

### 浏览器、协议与网关边界

优先复用目录：`知识库/Web安全/浏览器边界/`、`代理与请求解析/`、`缓存与CDN/`及各协议目录。按具体组件组合保留版本和拓扑。

| 细方向 | 具体研究问题与值得收集的材料 | 建议专题名 |
| --- | --- | --- |
| DOM数据流与输出上下文 | 同一数据经过HTML、URL、脚本、CSS和后续DOM改写时如何改变含义；框架默认处理覆盖到哪里？ | `DOM数据流与输出上下文/` |
| 跨源通信与跨站请求 | CORS、postMessage、嵌入页面、Cookie和CSRF控制分别限制什么；浏览器是否发送与脚本能否读取分开说明。 | `跨源通信与跨站请求/` |
| HTTP定界与协议转换 | HTTP版本转换、消息定界、连接复用和异常请求处理在前后端是否一致；收维护者补丁与回归材料。 | `HTTP定界与协议转换/` |
| 缓存键与身份数据 | 缓存键、Vary、Cookie、认证头、路径规范化和错误响应如何影响共享；CDN与应用策略是否一致？ | `缓存键与身份数据/` |
| Host、代理头与重定向 | 公开主机名、转发头、URL生成、密码恢复链接和入口路由分别信任哪个组件提供的值？ | `主机与代理头信任/` |

### 云身份与托管资源

优先复用`知识库/云与容器/`下AWS、Azure、Google Cloud相关目录；跨云对照可以放在`知识库/云与容器/容器与云原生/云身份与资源权限/`。

| 细方向 | 具体研究问题与值得收集的材料 | 建议专题名 |
| --- | --- | --- |
| AWS权限求值 | 身份策略、资源策略、组织限制、权限边界和会话策略如何共同影响访问；显式拒绝与继承怎样记录？ | `AWS权限求值/` |
| AWS角色与跨账户信任 | 角色信任、调用方条件、外部业务集成、会话标识和CloudTrail如何关联；角色链何时失效？ | `AWS角色与跨账户信任/` |
| Azure目录与资源权限 | Entra目录角色、Azure RBAC、托管身份和应用权限分别管什么；目录与订阅边界如何对应？ | `Azure目录与资源授权/` |
| Google Cloud资源层级 | 组织、文件夹、项目、服务账户、继承策略和组织政策如何合并；身份代理与工作负载如何登记？ | `GoogleCloud身份与层级/` |
| 对象存储与分发 | 存储策略、对象权限、临时分享地址、CDN来源和缓存怎样协作；撤回分享后各层何时失效？ | `对象存储与分发权限/` |
| 工作负载身份与元数据 | 虚拟机、容器、函数和构建任务如何取得临时身份；元数据访问、网络位置和业务权限如何约束？ | `工作负载身份与元数据/` |
| Serverless与托管任务 | 函数入口、事件来源、执行角色、临时目录、重试和死信队列如何形成完整边界？ | `Serverless事件与权限/` |
| 云端撤销与控制面日志 | 角色删除、策略修改、账户停用和资源迁移后，既有会话与缓存多久更新；控制面与数据面日志如何对应？ | `云权限撤销与日志/` |

### 容器、Kubernetes与虚拟化

优先复用`知识库/云与容器/Kubernetes安全工程/`等已有目录，并衔接已交付的 [容器逃逸](../../知识库/云与容器/容器与云原生/容器逃逸/README.md)、[Kubernetes攻击面](../../知识库/云与容器/容器与云原生/Kubernetes攻击面/README.md)，不重复其整体任务。

| 细方向 | 具体研究问题与值得收集的材料 | 建议专题名 |
| --- | --- | --- |
| namespace、cgroup与用户映射 | 进程、文件系统、网络和用户隔离分别由什么机制提供；rootless、用户映射和资源限制如何影响边界？ | `容器隔离与用户映射/` |
| 运行时接口与宿主挂载 | Docker、containerd、CRI接口和宿主路径暴露了哪些管理能力；套接字权限、挂载模式和身份如何配合？ | `运行时接口与宿主挂载/` |
| Pod权限与安全上下文 | capability、seccomp、LSM、特权模式和文件系统设置分别限制哪些行为；版本和节点配置怎样影响结果？ | `Pod权限与安全上下文/` |
| RBAC与服务账户 | Role、Binding、聚合角色、命名空间和ServiceAccount生命周期怎样影响实际可用权限？ | `RBAC与服务账户生命周期/` |
| Admission与策略执行 | 变更和校验阶段、策略顺序、排除项、超时及失败策略如何影响资源准入；升级如何回归？ | `Admission与策略执行/` |
| 集群网络与服务连接 | NetworkPolicy、CNI、DNS、Ingress、服务网格和出口代理分别控制哪些流量；哪些路径不在策略覆盖内？ | `集群网络与服务连接/` |
| Secret、配置与运维任务 | Secret、ConfigMap、调试会话、临时容器、日志和备份中的数据由谁读取；轮换后工作负载怎样更新？ | `集群配置与运维权限/` |
| 虚拟化与共享设备 | 虚拟机管理接口、共享目录、设备直通、嵌套虚拟化和快照恢复分别有什么边界；收配置及补丁案例。 | `虚拟化与共享设备边界/` |

### 软件供应链与构建发布

优先复用`知识库/供应链/`；跨产品流程图可新增`构建与发布信任链/`。从源码事件一直追踪到生产制品与运行环境。

| 细方向 | 具体研究问题与值得收集的材料 | 建议专题名 |
| --- | --- | --- |
| 仓库事件与工作流身份 | 不同事件以谁的身份运行、可读取哪些上下文、会获得什么权限；分支保护与审批在哪一步生效？ | `仓库事件与工作流身份/` |
| 不可信输入与构建步骤 | PR内容、分支名、提交说明、生成文件和脚本参数经过哪些解释器；数据何时成为执行指令？ | `构建输入与解释边界/` |
| Runner隔离与清理 | 托管或自建Runner的工作目录、缓存、网络、容器和残留进程如何隔离；任务结束后清理到哪里？ | `Runner隔离与生命周期/` |
| 依赖解析与包来源 | 私有／公共源优先级、命名空间、锁文件、镜像源和安装钩子如何决定最终安装的内容？ | `依赖解析与包来源/` |
| 构建缓存与制品交接 | 不同分支、身份和工作流是否共享缓存或制品；下载和发布阶段怎样核对来源与对应提交？ | `缓存与制品交接/` |
| 发布凭据与环境审批 | 仓库权限、包发布权限、部署身份和生产审批如何分离；短期身份与长期凭据的生命周期如何管理？ | `发布身份与环境审批/` |
| SBOM与来源证明集成 | SBOM覆盖构建期还是运行期依赖；来源证明、制品标识、策略检查和实际部署如何相互对应？ | `SBOM与来源证明集成/` |
| 基础设施即代码与GitOps | IaC计划、状态文件、模块来源、控制器身份和配置漂移如何管理；回滚会恢复哪些权限和资源？ | `IaC与GitOps权限/` |

### 企业管理面与远程接入

建议目录：`知识库/网络流量/基础设施与管理面/`。每类按产品家族、部署方式、受支持版本和已公开维护记录细分。

| 细方向 | 具体研究问题与值得收集的材料 | 建议子目录 |
| --- | --- | --- |
| VPN与远程接入网关 | 登录、设备条件、策略下发、管理接口和审计是否属于同一组件；升级、会话失效和配置迁移怎样处理？ | `VPN与远程接入/` |
| 反向代理与应用网关 | 管理面、数据面、上游身份、路由和健康检查如何分离；边缘策略与应用权限分别在哪里执行？ | `代理与应用网关/` |
| 虚拟化管理平台 | 管理员、自动化账户、宿主机、存储和备份之间有什么信任关系；平台恢复后哪些权限会保留？ | `虚拟化管理平台/` |
| 备份、恢复与容灾平台 | 谁能读备份、修改任务、执行恢复及删除历史；恢复目标和生产身份权限如何隔离？ | `备份与恢复平台/` |
| 邮件、协作与文档系统 | 邮箱规则、应用集成、共享链接、委托权限和附件处理如何记录；云与本地部署有哪些差异？ | `邮件与协作系统/` |
| 运维、RMM与设备管理 | 管理员会话、代理注册、脚本任务、软件分发和设备清退如何授权与审计；代理失联怎样处理？ | `运维与设备管理/` |
| 日志、监控与资产平台 | 采集代理、数据源、查询权限、告警动作和外部连接器分别具有什么权限；敏感数据进入哪里？ | `日志与资产管理面/` |
| 数据平台与中间件控制台 | 数据库、搜索、消息队列和作业平台的控制台与业务接口是否共享身份；默认暴露与插件权限如何管理？ | `数据与中间件管理面/` |

### Windows、Linux与macOS主机边界

优先复用现有主机学科与红队机制目录。以下补正常机制、权限配置和观测材料，与已认领的注入、持久化和终端机制专题互相链接。

| 细方向 | 具体研究问题与值得收集的材料 | 建议专题名 |
| --- | --- | --- |
| Windows令牌与对象权限 | 用户令牌、完整性级别、特权、ACL和继承如何决定进程、文件、注册表及服务访问？ | `Windows令牌与对象权限/` |
| Windows服务与IPC | 服务身份、命名管道、RPC、COM及管理接口如何认证调用方；模拟、权限检查和服务账户如何配合？ | `Windows服务与IPC边界/` |
| 软件安装、更新与加载 | 安装程序、更新器、插件和库加载使用哪些目录及账户；写权限、搜索路径和更新阶段如何对应？ | `安装更新与加载权限/` |
| Linux进程与权限传递 | UID、GID、capability、sudo、polkit及服务管理器如何传递权限；配置继承与环境变量怎样影响行为？ | `Linux进程与权限传递/` |
| Linux文件、挂载与IPC | 文件描述符、符号链接、命名空间、挂载传播、Unix socket和共享内存各自有什么访问边界？ | `Linux文件挂载与IPC/` |
| LSM与服务沙箱配置 | SELinux、AppArmor、seccomp和systemd限制各自控制什么；默认策略、例外与业务兼容如何记录？ | `LSM与服务沙箱/` |
| macOS应用权限与管理 | TCC、entitlement、沙箱、系统扩展和MDM配置怎样共同决定应用能力；升级及配置变更如何审计？ | `macOS应用权限与管理/` |
| 主机更新与恢复状态 | 补丁、重启、休眠、快照回滚和策略同步怎样影响防护与日志；如何区分版本差异和环境异常？ | `主机更新与恢复状态/` |

### 移动端、桌面客户端与浏览器扩展

优先按现有移动端、客户端及浏览器相关学科归档；跨端身份流程链接到Web安全现有章节，不另存重复原文。

| 细方向 | 具体研究问题与值得收集的材料 | 建议专题名 |
| --- | --- | --- |
| Android组件与调用身份 | Activity、Service、Receiver、Provider的导出、权限和调用方身份如何配合；操作系统版本改变了什么？ | `Android组件与调用身份/` |
| Android WebView与深链接 | 导航、JS桥、文件访问、Intent和应用链接怎样跨越Web与原生权限；返回应用时如何关联事务？ | `Android跨端链接与WebView/` |
| iOS链接与应用间通信 | URL Scheme、Universal Links、扩展和共享容器如何关联调用方、用户动作与业务会话？ | `iOS链接与应用间通信/` |
| 客户端存储与数据生命周期 | 日志、缓存、剪贴板、备份、崩溃报告和本地数据库中有哪些身份或业务数据；退出与卸载怎样清理？ | `客户端存储与数据生命周期/` |
| 客户端与服务端信任 | 哪些决策只在客户端做、哪些由服务端重算；旧客户端、离线模式和设备状态如何影响权限？ | `客户端与服务端信任/` |
| Electron与桌面IPC | 渲染进程、主进程、preload、IPC通道、协议处理器和导航如何分权；插件和远程内容怎样进入？ | `Electron与桌面IPC/` |
| 浏览器扩展与原生桥 | 扩展权限、页面脚本、内容脚本、后台组件及Native Messaging之间如何校验消息来源与操作范围？ | `浏览器扩展与原生桥/` |
| 客户端更新与配置分发 | 更新来源、渠道、回滚、远程配置和功能开关分别由谁控制；更新失败后哪些旧配置继续生效？ | `客户端更新与配置分发/` |

### AI、RAG与代理工具权限

建议按现有AI应用学科归档；跨组件场景可在`知识库/AI应用/AI应用与代理边界/`设阅读入口。收实际数据流、权限和可验证结果。

| 细方向 | 具体研究问题与值得收集的材料 | 建议专题名 |
| --- | --- | --- |
| 指令来源与信任层级 | 用户输入、检索文档、网页、邮件、代码和工具返回分别怎样影响代理决策；来源边界怎样标识？ | `指令来源与信任层级/` |
| RAG权限与多租户检索 | 文档导入、切块、向量记录、检索过滤和引用原文是否共享同一套权限；删除后索引何时更新？ | `RAG权限与租户隔离/` |
| 知识更新与共享语料 | 用户上传、连接器同步、版本替换和共享知识库如何审核与回滚；错误内容能影响哪些用户和会话？ | `知识更新与共享语料/` |
| 工具注册与MCP权限 | 工具描述、服务器身份、参数模式、执行账户和资源范围如何绑定；连接器更新会改变哪些能力？ | `工具注册与MCP权限/` |
| 浏览器与电脑操作代理 | 页面文字、下载文件、登录状态和操作系统权限怎样影响动作；导航、文件选择及提交行为如何记录？ | `浏览器与电脑操作代理/` |
| 会话记忆与敏感信息 | 对话、长期记忆、摘要、调试日志和可观测平台保存了什么；租户切换、删除与导出如何授权？ | `代理记忆与数据生命周期/` |
| 动作审批与任务状态 | 用户意图、拟执行参数、审批、重试和实际动作是否对应；审批后参数变化或任务恢复怎样处理？ | `动作审批与任务状态/` |
| 结果验证与回归材料 | 如何用合成数据、独立会话、工具日志和业务状态确认实际影响；随机输出、模型编造和工具失败如何区分？ | `AI结果验证与回归/` |

### 公开漏洞、补丁与版本研究

优先复用`知识库/安全开发/公开漏洞分析/`、`知识库/Web安全/案例与补丁/`及`知识库/二进制/漏洞利用与开发/`。与已有E4、E5衔接，按具体问题选小范围材料。

| 细方向 | 具体研究问题与值得收集的材料 | 建议专题名 |
| --- | --- | --- |
| 公告到根因对应 | 公告中的版本、组件、入口、权限和影响能否逐项对应维护者说明、源码与测试；未知处如何标明？ | `公告与根因对应/` |
| 补丁差异与信任假设 | 修复改变了哪条数据流、权限检查或状态转换；仅比较新增检查是否足以理解修补范围？ | `补丁差异与信任假设/` |
| 发行分支与回移修复 | 上游提交、维护分支、发行商软件包和厂商回移之间怎样对应；版本号相同是否可能包含不同补丁？ | `分支与回移修复/` |
| 配置与依赖组合 | 组件版本、插件、运行参数、代理和操作系统如何共同决定触发前提；默认与非默认配置分别记录。 | `配置与依赖组合/` |
| 解析器与内存边界 | 长度、生命周期、类型、整数和并发错误如何定位；崩溃位置、根因及实际影响有哪些证据差别？ | `解析器与内存边界/` |
| 模糊测试与最小输入 | harness、输入格式、覆盖、语料、Sanitizer和最小化结果怎样复查；同一根因的重复崩溃如何归并？ | `模糊测试与输入最小化/` |
| 漏洞链与前置依赖 | 公开案例中各步骤需要什么权限与状态、产生什么新能力；某一步失败后哪些影响仍成立？ | `漏洞链与前置依赖/` |
| 修复回归与负面结果 | 修复后正常功能、拒绝分支、旧输入和相邻路径如何检查；无法复现时怎样记录环境与证据？ | `修复回归与失败案例/` |

### 遥测、事件取证与实验工程

建议目录：`知识库/检测响应/检测工程与证据/`，正文优先引用已有Zeek、Suricata、Windows审计、取证和日志工程资料，并衔接已交付的 [Windows审计与Sysmon](知识库/检测响应/检测工程与证据/Windows审计与Sysmon/README.md)、[Sigma与YARA规则拆解](知识库/检测响应/检测工程与证据/Sigma与YARA规则拆解/README.md)、[网络检测与协议日志](知识库/检测响应/检测工程与证据/网络检测与协议日志/README.md)。

| 细方向 | 具体研究问题与值得收集的材料 | 建议子目录 |
| --- | --- | --- |
| 操作到事件的对应关系 | 一次进程、文件、权限、登录或远程调用会产生哪些事件；事件缺失来自配置、版本还是采集错误？ | `操作与事件对应/` |
| 遥测健康与采集链 | 数据源、代理、队列、处理器和存储分别怎样丢失、延迟或重排事件；健康告警与业务告警如何区分？ | `遥测健康与采集链/` |
| 时间线与跨系统关联 | 时区、时钟偏差、事件时间、接收时间、关联ID和对象重命名怎样影响跨主机、应用与云端调查？ | `时间线与跨系统关联/` |
| 检测规则与误报语料 | Sigma、YARA、Suricata和查询规则依赖哪些字段、解析器与版本；正常管理行为如何纳入对照材料？ | `检测规则与误报语料/` |
| 身份与控制面取证 | 登录、角色变更、资源操作、工作流运行和设备管理日志怎样连接到同一主体与业务动作？ | `身份与控制面取证/` |
| 内存、磁盘与网络证据互证 | 各种证据能说明什么、不能说明什么；采集时机、易失性和观察工具如何影响结论？ | `多源证据互证/` |
| 隔离环境与可重复条件 | 系统镜像、架构、补丁、依赖、网络拓扑、合成身份和初始状态怎样记录，才能复查失败与成功？ | `隔离环境与重复条件/` |
| 回滚、残留与证据发布 | 停止任务后怎样确认服务、文件、账户和配置恢复；脱敏、许可、原件摘要和报告附件怎样对应？ | `回滚残留与证据发布/` |

### 可以跨专题收集的案例线索

这些是组合阅读的问题，不另计为新增方向或正文；每个案例仍引用所属学科的唯一正文。

- **账户离职后仍有访问：** 身份同步、刷新会话、外部应用、分享链接、后台任务和撤销传播。
- **一次提交如何进入生产：** 仓库事件、Runner、依赖、缓存、制品、部署身份、审批与控制面日志。
- **异步导出泄露其他租户数据：** 请求权限、消息上下文、查询作用域、对象存储、分享地址及下载日志。
- **代理之后的身份和URL判断错误：** 公开Host、转发头、路径前缀、登录回调、缓存与重定向。
- **上传文件进入后台转换器：** 接收校验、对象存储、任务队列、解析器、出口、临时目录和结果访问。
- **支持人员代操作缺乏可追踪性：** 人员授权、代操作会话、业务动作、数据查询、审批和事件关联。
- **集群工作负载获得过大的云权限：** Pod身份、服务账户、云端角色、资源策略和数据面审计。
- **修复已部署但旧行为仍存在：** 回移补丁、配置漂移、旧实例、路由、缓存、兼容分支及回归覆盖。

## 前线红队研究方向（扩展）

本节于 2026-12-21 补充，供前线红队、渗透测试与安全研究者批量选题、查找和收集资料，共 7 组、62 个细方向。各项初始状态均为“候选／待查重”，尚未逐项核对已有材料，不表示已认领、已收录或已验证；本次只补规划，不创建目录，未联网检索资料。与上节按架构和防守视角的扩展方向互补，本节按进攻链、操作面与实证方法选题；同一正文只保存一份，已有材料用相对链接引用。

### Active Directory 与域内攻击面

建议目录：`知识库/身份权限/凭据获取与身份攻击/ActiveDirectory攻击面/`。已有 D1、D4、D5、D6 专题保留，本组补域枚举、ACL、GPO、信任、终端管理与混合身份等未覆盖部分。

| 细方向 | 具体研究问题与值得收集的材料 | 建议子目录 |
| --- | --- | --- |
| 域枚举与攻击路径 | 用户、组、计算机、信任、ACL、会话、共享与 SPN 分别从哪里枚举；BloodHound/SharpHound 采集哪些协议与权限，哪些数据靠 LDAP、SMB、WMI 或 NetSession 获得？ | `域枚举与攻击路径/` |
| ACL 与权限继承 | ACE 类型、继承、对象类型、GenericAll/WriteDACL/WriteOwner/ForceChangePassword/AddMember 等如何组合成路径；审计与复核要哪些事件？ | `ACL与权限继承/` |
| 组策略与 SYSVOL | GPO 链接、安全过滤、SYSVOL 脚本与文件、组策略首选项、本地管理员、登录脚本、计划任务如何读写；GPO 写入权限与复制关系？ | `组策略与SYSVOL/` |
| 域信任与林间关系 | 单向/双向信任、SID 过滤、SID 历史、林信任、外部信任、选择性认证、信任密钥与跨域票据如何影响边界？ | `域信任与林间关系/` |
| SCCM、MECM 与终端管理 | 站点服务器、管理点、分发点、PXE、网络访问账户、客户端策略、脚本与应用分发、凭据与日志在哪里？ | `SCCM与终端管理/` |
| Exchange 与协作服务 | Exchange 角色、EWS/OWA、Autodiscover、代理地址、邮箱权限、委派、邮箱搜索、提权与持久化材料。 | `Exchange与协作服务/` |
| ADFS、Entra Connect 与混合身份 | ADFS 签名/加密证书、令牌签名、DKM、同步账户、Seamless SSO、密码哈希同步、直通认证与连接器；混合身份的信任边界。 | `ADFS与混合身份/` |
| DCSync、DCShadow 与目录复制 | Replicating Directory Changes 权限、DRSUAPI、DCShadow 注册与复制、目录复制日志、检测与误报。 | `DCSync与目录复制/` |
| 机器账户、RBCD 与 Shadow Credentials | ms-DS-MachineAccountQuota、机器账户创建、RBCD 写入、msDS-KeyCredentialLink、证书映射与 Kerberos 交互。 | `机器账户与RBCD/` |
| AD 审计与检测 | 4662、4624、4768、4769、5136、5137、5141、目录服务访问、复制监控、LDAP 查询、GPO 变更与 SYSVOL 监控。 | `AD审计与检测/` |

### Windows 端点提权与对抗

建议目录：`知识库/Windows/Windows端点攻防/`。与已完成的 AMSI、ETW、用户态钩子、直接系统调用、进程注入、睡眠混淆、PE 加载链、托管代码执行等专题互相链接，不重复其正文。

| 细方向 | 具体研究问题与值得收集的材料 | 建议子目录 |
| --- | --- | --- |
| UAC 绕过与提权机制 | auto-elevating COM/EXE、fodhelper、computerdefaults、sdclt、silentcleanup、CMSTPLUA、ICMLuaUtil、UIAccess、完整性级别与白名单；失败条件与日志。 | `UAC绕过机制/` |
| 令牌、特权与访问控制 | 令牌类型、完整性级别、SeDebugPrivilege/SeTakeOwnership/SeBackup/SeRestore/SeImpersonate/SeAssignPrimaryToken、ACL、继承与所有权。 | `令牌与特权/` |
| COM、RPC 与 ALPC | COM 激活、AppID、DCOM 配置、RPC 接口、ALPC 端口、命名管道、身份验证、模拟与安全描述符。 | `COM_RPC与ALPC/` |
| AppLocker、WDAC 与代码完整性 | AppLocker 规则、WDAC 策略、CI 策略、Smart App Control、CIG、签名、白名单绕过与版本差异。 | `AppLocker与WDAC/` |
| Windows Defender 与安全中心 | 实时保护、排除项、篡改保护、受控文件夹访问、ASR、云保护、扫描接口、更新机制、配置与日志。 | `Defender与安全中心/` |
| Credential Guard、VBS、HVCI 与 TPM | 虚拟化安全、HVCI、Credential Guard、VBS、TPM、BitLocker、Secure Boot 的启用条件、影响与已知绕过/配置差异。 | `CredentialGuard与VBS/` |
| Windows Hello、FIDO2 与 passkeys | 生物识别、TPM 绑定、PIN、WebAuthn、凭据提供程序、密钥存储、设备注册与企业策略。 | `WindowsHello与FIDO/` |
| 事件日志与注册表取证 | EVTX、Security/System/Application、Windows 事件转发、注册表 hive、事务日志、LastWriteTime、AmCache、Prefetch、ShimCache、USN。 | `事件日志与注册表取证/` |
| DLL 搜索顺序与侧加载 | DLL search order、KnownDLLs、App Paths、PATH、manifest、签名、安装目录权限、搜索路径劫持与版本差异。 | `DLL搜索顺序与侧加载/` |
| Windows 更新、MSI 与安装器 | MSI、MSP、Windows Update、WSUS、Intune、软件分发、更新器、服务账户、临时目录、回滚与权限。 | `更新与安装器攻击面/` |

### macOS 攻击面

建议目录：`知识库/移动安全/macOS攻击面/` 或 `知识库/Windows/macOS攻击面/` 视既有学科归属选择；先查现有目录再归位。

| 细方向 | 具体研究问题与值得收集的材料 | 建议子目录 |
| --- | --- | --- |
| TCC 与隐私权限 | TCC 数据库、服务、应用授权、用户同意、Full Disk Access、屏幕录制、辅助功能、TCC.db 保护、TCC 绕过与版本差异。 | `TCC与隐私权限/` |
| Entitlements、沙箱与签名 | entitlements、hardened runtime、notarization、Gatekeeper、quarantine、代码签名、Team ID、公证、沙箱容器、临时例外。 | `Entitlements与沙箱/` |
| SIP、SSV 与系统卷 | SIP、Signed System Volume、受保护路径、快照、恢复模式、配置变更与失败条件。 | `SIP与系统卷/` |
| XPC、Mach 端口与进程间通信 | XPC 服务、Mach 端口、audit token、代码签名校验、进程权限、launchd 服务、授权。 | `XPC与Mach端口/` |
| Keychain 与本地凭据 | Keychain、iCloud Keychain、访问控制、ACL、钥匙串项、应用沙箱、导出、密码与令牌存储。 | `Keychain与本地凭据/` |
| Endpoint Security 与系统扩展 | ES framework、endpoint security 客户端、系统扩展、kext、DriverKit、授权、防护与日志。 | `EndpointSecurity与扩展/` |
| Apple Silicon 与 Rosetta | ARM64e、PAC、指针认证、Rosetta 2、通用二进制、安全启动、Local Policy、恢复模式、启动链。 | `AppleSilicon与启动链/` |
| MDM、配置描述文件与设备管理 | MDM 注册、配置描述文件、PPPC、隐私偏好、软件更新、远程锁定、丢失模式、企业应用与证书。 | `MDM与设备管理/` |

### Linux 主机与内核攻击面

建议目录：`知识库/Linux/Linux攻击面/`。与 G1 提权、G2 eBPF、G3 LKM rootkit、B2 Linux 进程注入互相链接，不重复其机制正文。

| 细方向 | 具体研究问题与值得收集的材料 | 建议子目录 |
| --- | --- | --- |
| 内核利用与缓解 | SMEP/SMAP、KASLR、KPTI、CFI、stack protector、slab 随机化、ret2dir、modprobe_path、userfaultfd、io_uring、nftables、netfilter 与内核漏洞。 | `内核利用与缓解/` |
| 命名空间、cgroup 与隔离 | user/mount/pid/network 命名空间、cgroup v1/v2、rootless、seccomp、LSM、capability、设备节点、proc/sysfs 暴露面。 | `命名空间与cgroup隔离/` |
| systemd、服务与定时任务 | unit 文件、drop-in、timer、socket activation、generator、tmpfiles、sysusers、path、service 类型、环境变量与日志。 | `systemd与服务/` |
| PAM、认证与授权 | PAM 配置、模块、su/sudo、polkit、D-Bus 服务、SSH 认证、authorized_keys、SSH 代理、证书、Kerberos、LDAP/SSSD。 | `PAM与认证授权/` |
| 包管理与软件安装 | apt/dpkg、rpm/dnf、pacman、snap/flatpak、AppImage、仓库签名、安装后脚本、供应商仓库、自动更新、包缓存与日志。 | `包管理与供应链/` |
| Linux 网络与防火墙 | netfilter/nftables、iptables、eBPF/XDP、tc、网络命名空间、veth、桥接、路由、DNS、DHCP、容器网络与日志。 | `Linux网络与防火墙/` |
| 引导、固件与 initramfs | GRUB、systemd-boot、Secure Boot、initramfs、内核命令行、模块加载、TPM、测量启动、恢复与救援。 | `引导与initramfs/` |
| 桌面与显示服务 | X11、Wayland、Xauthority、D-Bus session、剪贴板、输入法、桌面环境、自动启动、屏幕锁定与本地 IPC。 | `桌面与显示服务/` |
| 容器运行时与内核接口 | runc、containerd、CRI-O、Podman、namespace、cgroup、seccomp、AppArmor/SELinux、挂载、设备、/proc 与 /sys。 | `容器运行时与内核接口/` |

### 云与 SaaS 红队

建议目录：`知识库/云与容器/云SaaS红队/`。与现有 AWS/Azure/GCP 目录、D7 云身份与 OAuth 滥用、C4 云持久化互相链接。

| 细方向 | 具体研究问题与值得收集的材料 | 建议子目录 |
| --- | --- | --- |
| 云资产枚举与元数据 | 账号/租户/订阅/项目、公网 IP、DNS、证书、存储桶、函数、队列、托管身份、元数据服务、区域与版本。 | `云资产枚举与元数据/` |
| IAM 权限提升路径 | AWS IAM 策略求值、角色链、PassRole、STS、跨账号；Azure RBAC/Entra 角色、托管身份；GCP IAM 继承、服务账号、Workload Identity 与提权路径。 | `IAM权限提升路径/` |
| 云凭据与令牌窃取 | 实例元数据 IMDS、容器凭据、CI/CD 环境变量、配置文件、CLI 凭证、服务账号密钥、OAuth 令牌、SSO 会话、日志与缓存。 | `云凭据与令牌窃取/` |
| 云持久化 | IAM 用户/密钥、角色信任、Lambda/函数、EventBridge/定时任务、虚拟机启动脚本、容器镜像、OAuth 应用、服务主体、托管身份与日志隐藏。 | `云持久化/` |
| 云日志与审计对抗 | CloudTrail/GuardDuty/Security Hub、Azure Monitor/Defender、GCP Audit Logs、日志转发、S3 日志桶、删除/停止日志、跨区域与保留策略。 | `云日志与审计对抗/` |
| Serverless 与托管服务 | Lambda/Function/Cloud Functions、API Gateway、事件源、执行角色、环境变量、层、临时存储、冷启动、日志与回滚。 | `Serverless与托管服务/` |
| SaaS 与企业云 | Microsoft 365/Exchange Online/SharePoint/Teams、Google Workspace、Okta/Entra ID、Salesforce、Slack、GitHub/GitLab 的集成与 OAuth 应用。 | `SaaS与企业云/` |
| 云原生 C2 与隐蔽通道 | 云存储、消息队列、DNS、Lambda、API 网关、GitHub、SaaS API 作为 C2；限制、日志与检测。 | `云原生C2与隐蔽通道/` |
| 多云与混合身份 | 跨云信任、Entra Connect、ADFS、工作负载身份、联邦、OIDC、SAML、跨账号角色链与混合边界。 | `多云与混合身份/` |

### 容器与 Kubernetes 攻防深化

建议目录：`知识库/云与容器/容器与云原生/Kubernetes攻击面/` 与 `容器逃逸/` 已有整体机制文章；本组补镜像、运行时、K8s 提权/持久化与节点侧材料，避免重复其整体机制内容。

| 细方向 | 具体研究问题与值得收集的材料 | 建议子目录 |
| --- | --- | --- |
| 镜像与仓库 | Dockerfile/构建层、基础镜像、镜像仓库认证、标签/摘要、签名、拉取策略、恶意镜像、镜像扫描与供应链。 | `镜像与仓库/` |
| 运行时与 shim | runc/crun、containerd、CRI-O、shim、容器进程、namespace、cgroup、seccomp、AppArmor/SELinux、特权与 capability。 | `运行时与shim/` |
| Kubernetes 权限提升 | RBAC、RoleBinding、ClusterRole、聚合角色、ServiceAccount、TokenRequest、Projected Token、impersonate、escalate、bind、create pods/exec。 | `Kubernetes权限提升/` |
| Kubernetes 持久化 | DaemonSet、CronJob、Deployment、Admission Webhook、MutatingWebhook、ServiceAccount、Secret、ConfigMap、etcd、kubelet 与 static pod。 | `Kubernetes持久化/` |
| 节点与 kubelet | kubelet API、10250/10255、证书、节点权限、static pods、容器运行时 socket、主机挂载与节点逃逸。 | `节点与kubelet/` |
| etcd、控制面与网络 | etcd 备份/证书、API server、aggregator、CNI、NetworkPolicy、Ingress、Service Mesh、DNS 与 eBPF。 | `etcd与控制面/` |
| 容器逃逸与宿主访问 | 特权容器、挂载 docker.sock/containerd.sock、hostPath、hostPID/hostNetwork、CAP_SYS_ADMIN、cgroup release_agent、/proc/sysrq 与设备。 | `容器逃逸与宿主访问/` |
| Serverless 容器与沙箱 | Kata Containers、gVisor、Firecracker、MicroVM、函数计算、容器实例、隔离边界与逃逸面。 | `Serverless容器与沙箱/` |

### 网络基础设施与路由协议

建议目录：`知识库/网络流量/网络基础设施攻击面/` 或 `知识库/网络流量/网络与内网移动/` 下新建；按协议与设备分层。

| 细方向 | 具体研究问题与值得收集的材料 | 建议子目录 |
| --- | --- | --- |
| 二层攻击 | ARP、VLAN、STP、MAC 泛洪、DHCP、Rogue DHCP、802.1X、LLDP、CDP、端口安全与交换机配置。 | `二层攻击/` |
| 路由协议 | BGP、OSPF、IS-IS、RIP、EIGRP、路由注入、认证、前缀劫持、路由泄露、流量工程与控制面安全。 | `路由协议/` |
| 隧道与 VPN | IPsec、WireGuard、OpenVPN、SSL VPN、GRE、VXLAN、隧道协议、证书与认证、配置错误与客户端。 | `隧道与VPN/` |
| 网络设备与管理面 | Cisco/Juniper/Fortinet/Palo Alto 等设备 Web/SSH/SNMP、默认凭据、固件、管理接口、AAA 与日志。 | `网络设备与管理面/` |
| 代理、NAT 与负载均衡 | HTTP 代理、SOCKS、反向代理、NAT、负载均衡、X-Forwarded-For、健康检查、粘性会话与缓存。 | `代理与负载均衡/` |
| IPv6 与 DNS | IPv6 邻居发现、RA、DHCPv6、IPv6 隧道、双栈、DNS 解析、DNSSEC、DoH/DoT、DNS 缓存与投毒。 | `IPv6与DNS/` |
| BGP、流量劫持与中间人 | 前缀劫持、流量重定向、TLS 拦截、证书透明、RPKI、路由监听与 ISP 内部路径。 | `BGP与流量劫持/` |
| 网络设备漏洞与固件 | 路由器、防火墙、负载均衡、IDS 的公开漏洞、固件提取、更新机制与默认配置。 | `网络设备漏洞与固件/` |

## 激进红队深化研究方向（扩展二）

本节于 2026-12-22 补充，来自对现有目录、既有扩展方向与第三批命令卡的只读盘点：现有材料偏“机制阅读/防守检测/单条命令”，对激进红队的行动工程、初始访问、C2 基础设施、域内横向深化、免杀进阶、macOS/OT/新兴攻击面与对抗评估仍缺可落实的待办。共 7 组、61 个细方向，另于 2026-12-22 联网补充“2025–2026 演化与新增攻击面”组 12 项（合计 8 组、73 项）；各项初始状态均为“候选／待查重”，尚未逐项核对已有材料，不表示已认领、已收录或已验证；本次只补规划，不创建目录，未执行任何载荷或针对真实目标的操作。与既有扩展一、前线红队方向及 R-EVA/R-POST/R-WIN/R-IDN/R-RF/R-HW 等命令卡互相链接，同一正文只保存一份。

### 红队行动工程、授权范围与 OPSEC

| 细方向 | 具体研究问题与值得收集的材料 | 建议子目录 |
| --- | --- | --- |
| 作战规则与授权记录 | 授权范围、时间窗、允许与禁止动作、联系人、停止条件、数据处理、证据脱敏与留存；形成可核对的 ROE 模板与检查表。 | `作战规则与授权/` |
| 目标画像与假设 | 业务、资产、身份、网络边界、高价值目标、可达路径与成功判据；把假设与后续证据分开记录。 | `目标画像与假设/` |
| 基础设施分离与生命周期 | 独立域名、证书、VPS/云账号、邮件域、CDN、跳板与测试环境的隔离、复用限制、注销与销毁流程。 | `基础设施生命周期/` |
| 流量与设施指纹 | JA3/JA4/JARM、TLS/HTTP 头顺序、默认证书、扫描器特征、ASN/PTR/域名年龄、CDN 与域前置；收集公开指纹与识别方法。 | `流量与设施指纹/` |
| 行动噪声与日志意识 | 身份、端点、网络、云审计各会产生哪些日志；每个动作对应哪些遥测、如何降低噪声、如何验证告警。 | `行动噪声与日志/` |
| 归因对抗与 OPSEC 复盘 | 公开归因依据、工具元数据、代码签名/调试路径/时间线泄露、默认配置与失败案例；只做授权环境与静态核对。 | `归因对抗与OPSEC/` |
| 工具链与可复现构建 | 自研/第三方 loader、C2 插件、BOF、脚本的版本、依赖、许可、签名与供应链自检；固定版本与可复现构建。 | `工具链与构建/` |
| 报告、紫队与证据 | ATT&CK 映射、攻击路径图、证据链、风险评级、修复建议、与蓝队联调和复测记录模板。 | `报告与紫队/` |

### 初始访问与投递

| 细方向 | 具体研究问题与值得收集的材料 | 建议子目录 |
| --- | --- | --- |
| 邮件认证与投递链路 | SPF/DKIM/DMARC/ARC/BIMI、网关与租户配置、原始邮件头、信封发件人与显示名差异；授权靶场与检测观测。 | `邮件认证与投递/` |
| AiTM 与会话令牌 | 反向代理钓鱼、条件访问、设备信任、会话 Cookie/令牌窃取后的重用条件、日志与检测。 | `AiTM与会话令牌/` |
| OAuth、设备码与同意钓鱼 | 应用注册、scope 与管理员同意、设备码流程、令牌持久化、租户策略与审计日志。 | `OAuth与同意钓鱼/` |
| 文件与容器格式投递 | LNK/ISO/IMG/VHD/CHM/HTA/WSF/OneNote/Office 宏/XLL、MOTW、HTML smuggling 的触发条件与版本差异。 | `文件容器投递/` |
| 脚本宿主与安装器 | PowerShell/CMD/mshta/msbuild/ClickOnce/MSI/MSIX/更新器/软件分发渠道的执行前提与痕迹。 | `脚本宿主与安装器/` |
| 边界设备与公开漏洞链 | VPN、防火墙、邮件网关、Exchange、SharePoint、Confluence 等入口的版本识别、公开 n-day 前置条件与补丁核对（授权资产）。 | `边界设备与公开漏洞/` |
| 物理媒介与近场 | USB/BadUSB、无线/蓝牙/NFC、门禁与证件；仅限授权物理评估，记录范围、影响与恢复。 | `物理与近场入口/` |
| 第三方与供应链入口 | 托管服务商、外包账号、CI/CD、包仓库、GitHub App/OIDC、SaaS 集成与共享链接。 | `第三方与供应链入口/` |

### C2 框架与隐蔽基础设施

| 细方向 | 具体研究问题与值得收集的材料 | 建议子目录 |
| --- | --- | --- |
| C2 框架架构对照 | Sliver、Mythic、Havoc、Caldera、公开 Cobalt Strike/Brute Ratel 资料：teamserver、listener、implant、session、插件与日志差异。 | `C2框架架构/` |
| Redirector 与流量分导 | nginx/iptables/socat、云函数/CDN/负载均衡；筛选规则、证书、日志、故障排查与停止条件。 | `Redirector与分导/` |
| Profile 与协议伪装 | Malleable C2/Beacon 配置、URI/Host/UA/TLS/jitter/sleep/killdate；公开 profile 的差异与检测特征。 | `Profile与协议伪装/` |
| 通信通道与协议 | HTTP/HTTPS/HTTP2/WebSocket、DNS/DoH/DoT、ICMP、SMB/NamedPipe、TCP、QUIC、云 API 与 SaaS C2 的可用条件。 | `C2通信通道/` |
| P2P、链式与出口验证 | 出站策略、代理、DNS/ICMP 可达性、分阶段回连、多级跳板与失败分支。 | `P2P与出口验证/` |
| 域前置、CDN 与云 C2 | SNI/Host、证书、CDN/云函数/云存储/协作平台作为通道的限制、日志、成本与检测。 | `云与CDN_C2/` |
| 隧道与代理链 | ligolo-ng、chisel、frp、ssf、socat、SSH 隧道、Cloudflare Tunnel、SOCKS 与多级 pivot。 | `隧道与代理链/` |
| C2 主机侧 OPSEC | 进程、内存、服务、文件、注册表与网络连接痕迹；与 EDR/AMSI/ETW 遥测的对应关系。 | `C2主机侧OPSEC/` |
| C2 检测与撤离 | Suricata/Zeek/DNS/代理/EDR 的观测、beacon 特征、kill switch、监听关闭、资源清理与销毁。 | `C2检测与撤离/` |

### 内网横向与身份链深化

| 细方向 | 具体研究问题与值得收集的材料 | 建议子目录 |
| --- | --- | --- |
| Kerberos 攻击族 | AS-REP/Kerberoast、无约束/约束委派、RBCD、S4U2Self/U2U、跨域/信任、Golden/Silver/Diamond/Sapphire 票据的前提与日志。 | `Kerberos攻击族深化/` |
| ADCS ESC 与证书链 | ESC1–ESC15 及后续变体、模板权限、CA 配置、主体映射、注册服务、补救与检测。 | `ADCS_ESC/` |
| ACL 与 BloodHound 路径 | ACE 权限与继承、GenericAll/WriteDACL/WriteOwner/ForceChangePassword/AddMember/WriteKeyCredentialLink 的组合与复核。 | `ACL与攻击路径/` |
| 域信任与林边界 | 单向/双向信任、SID 过滤、SID History、外部/林信任、选择性认证、信任密钥与跨域票据。 | `域信任与林边界/` |
| GPO、SYSVOL 与 GPP | GPO 写入/链接/安全过滤、SYSVOL 脚本、GPP cpassword、本地管理员策略与变更日志。 | `GPO与SYSVOL/` |
| SCCM/MECM 与终端管理 | 站点/管理点/分发点、网络访问账户、PXE、客户端推送、策略、服务账号与接管前提。 | `SCCM与终端管理/` |
| Exchange、ADFS 与 Entra Connect | 邮箱委派/EWS、ADFS 签名/加密证书与 DKM、同步账户、直通认证与混合身份信任链。 | `Exchange与混合身份/` |
| NTLM 中继与强制认证 | SMB/LDAP(S)/HTTP/ADCS 目标、签名/EPA、PetitPotam/PrinterBug/DFSCoerce 类触发链、日志与修复。 | `NTLM中继与强制认证/` |
| 数据服务与远程执行横向 | MSSQL（xp_cmdshell、linked server、模拟）、WinRM/WMI/DCOM/SMB/RDP Restricted Admin/SCCM 的通道差异与日志。 | `数据服务横向/` |
| 跨环境横向与 pivot | Linux/SSH、K8s/容器、云跨账号/SaaS 令牌、网络设备/VPN、多级代理与 DNS/路由边界。 | `跨环境横向/` |

### 免杀与终端对抗深化

| 细方向 | 具体研究问题与值得收集的材料 | 建议子目录 |
| --- | --- | --- |
| 系统调用与钩子对抗 | 直接/间接 syscall、SysWhispers 变体、unhooking/remap、Halo's Gate/RecycledGate 与系统版本差异。 | `系统调用与钩子/` |
| 调用栈与线程上下文 | stack spoofing、callstack/返回地址、Fiber/线程池、APC/early bird 与等待链的观测点。 | `调用栈与线程上下文/` |
| AMSI、ETW 与脚本日志深化 | AMSI provider/内存补丁、ETW provider/TI、PowerShell 脚本块日志/CLM、.NET 事件与遥测缺口。 | `AMSI_ETW深化/` |
| 高级进程注入 | APC、线程池、回调、NtCreateThreadEx、进程/模块镂空、Process Ghosting/Herpaderping/Doppelganging。 | `高级进程注入/` |
| BOF、反射加载与 .NET | CS BOF/COFF loader、反射 DLL/sRDI、Assembly.Load/CLR Profiling/AppDomain/JIT hook。 | `BOF与托管代码/` |
| Shellcode 与语言加载器 | Go/Rust/Nim/Zig/C++ loader、Donut/sRDI/PE→shellcode、分阶段加载、编码与体积特征。 | `Shellcode加载器/` |
| PE、签名与信任 | 加壳、导入表/资源/时间戳、合法签名滥用、自签/吊销、LOLBAS、DLL 侧加载与路径差异。 | `PE与签名信任/` |
| 内存与睡眠混淆 | 加密休眠、SleepMask、堆/栈加密、内存隐藏与扫描观测点。 | `内存与睡眠混淆/` |
| 端点产品对抗 | Defender/ASR/云保护/提交频率、EDR 用户态/内核态 hook、驱动回调、BYOVD 与内核边界。 | `端点产品对抗/` |
| 检测矩阵与评估 | 引擎/系统/架构/版本矩阵、快照隔离、样本哈希、误报/漏报/云查杀延迟与规则映射。 | `免杀评估矩阵/` |

### 特定环境与新兴攻击面

| 细方向 | 具体研究问题与值得收集的材料 | 建议子目录 |
| --- | --- | --- |
| macOS 攻击面 | TCC、SIP/SSV、Keychain、XPC/Mach、launchd、Endpoint Security、Apple Silicon、MDM 与配置描述文件。 | `macOS攻击面/` |
| 移动端高级 | Android/iOS 加固与脱壳、Frida/Objection、证书固定、Keystore/Keychain、深链、MDM、MASVS/MASTG。 | `移动端高级/` |
| 浏览器扩展与桌面客户端 | Manifest V3、native messaging、content script 隔离、Electron/Tauri IPC、更新器与代码签名。 | `扩展与桌面客户端/` |
| OT/ICS 与工控 | Modbus/TCP、S7comm、DNP3、IEC 104、EtherNet/IP、BACnet、OPC UA、PLC/HMI/EWS、IEC 62443 与安全区划。 | `OT与ICS/` |
| 硬件、固件与嵌入式 | UEFI/Secure Boot、TPM、JTAG/SWD、SPI/UART、固件提取/仿真、签名/回滚、侧信道/故障注入与 OTA。 | `硬件与固件/` |
| 无线、射频与车联网 | WPA3/SAE、802.1X/EAP、WIDS/WIPS、BLE 配对、Zigbee、RFID/NFC、SDR、CAN/UDS/OTA/GNSS。 | `无线与车联网/` |
| 云与 SaaS 深化 | IMDS/SSRF、对象存储、Lambda/Serverless、跨账号角色、Entra/Okta/M365/Google Workspace、OAuth 应用、CSPM/CIEM 绕过。 | `云与SaaS深化/` |
| 供应链与 CI/CD | 依赖混淆/typosquatting、缓存投毒、自托管 Runner、GitHub Actions/OIDC、制品签名、SLSA 与包注册表。 | `供应链与CI_CD/` |
| AI/LLM/Agent | 直接/间接提示注入、RAG 投毒/多租户、MCP/工具调用越权、Agent 记忆、模型权重供应链、越狱评测与治理。 | `AI与Agent攻击面/` |
| 数据外传与物理社工 | DNS/ICMP/HTTPS/云存储/协作平台外传、分块/加密/隐写、DLP 绕过；物理入侵、门禁/证件、USB、钓鱼演练与深伪社工。 | `数据外传与社工/` |

### 漏洞武器化与对抗评估

| 细方向 | 具体研究问题与值得收集的材料 | 建议子目录 |
| --- | --- | --- |
| 补丁 diff 与 n-day | 公告、补丁、根因、触发条件、版本/配置组合、PoC 复现规范与回移差异。 | `补丁diff与n-day/` |
| 漏洞链与利用原语 | 信息泄露、绕过、提权、横向组合；前置条件、可达性、失败点与检测关联。 | `漏洞链与利用原语/` |
| 目标类别 | 浏览器/V8/JIT、内核/驱动、网络/安全设备、云控制面、容器运行时、虚拟化/固件的利用研究。 | `目标类别利用/` |
| 武器化与投递格式 | shellcode/加载器/文档/服务化投递；与免杀测试矩阵、检测观测和授权边界联动。 | `武器化与投递/` |
| ATT&CK、Atomic 与 Caldera 对齐 | 技术映射、测试定义、检测观测、结果证据、误报与覆盖缺口。 | `ATT&CK对齐/` |
| 紫队与对抗评估 | adversary emulation plan、检测覆盖率、MTTD/MTTR、行动复盘与再测。 | `紫队与对抗评估/` |

### 2025–2026 演化与新增攻击面（联网补充）

下表为 2026-12-22 联网调研后的增量方向，来源线索见“外部红队知识体系对照”；仅补规划，未收录原文、未验证、未执行。已并入上方研究方向与下方命令卡的行不再重复。

| 细方向 | 具体研究问题与值得收集的材料 | 建议子目录 |
| --- | --- | --- |
| ClickFix、FileFix、ConsentFix 类交互诱导 | 剪贴板/运行框/资源管理器/OAuth 本地回调等“让用户自己操作”的流程；Windows/macOS/Linux 差异、多语言与品牌伪装、检测与用户教育。 | `交互诱导钓鱼/` |
| 协作平台、日历、PDF 与二维码投递 | Teams/Slack 私信、外部租户、Outlook/Google 日历邀请、PDF 内链、二维码海报等绕过邮件网关的载体与日志。 | `协作平台与多载体投递/` |
| 浏览器扩展与会话层攻击 | Manifest V3、商店更新供应链、native messaging、会话 Cookie/令牌窃取、恶意扩展权限与检测。 | `浏览器与会话攻击/` |
| 防御工具反用与 EDR 削弱 | EDR Freeze、BYOI（滥用 EDR 自身安装器/更新窗口）、安装器与驱动服务滥用、进程挂起而非终止、审计与恢复条件。 | `EDR削弱与防御工具反用/` |
| 内核回调、调用栈与硬件断点 | 内核回调脱钩与 PatchGuard、硬件断点 hook、Exception handler、间接 syscall + stack spoof、CET/Shadow Stack 兼容性与版本差异。 | `内核与调用栈对抗/` |
| 现代 C2 生态与 Profile 演进 | Cobalt Strike 4.12（UDC2、drip loading、Sleepmask 入口）、Brute Ratel、Merlin HTTP/2/HTTP/3/QUIC、Mythic v4、Covenant/Pupy 的公开资料与差异。 | `现代C2生态/` |
| 云原生与 SaaS C2 及审计 | Serverless、API Gateway、CDN/Worker、SaaS API（Slack/Notion/Teams/Dropbox/GitHub）作通道；限速、权限最小化、云端日志与配额。 | `云原生与SaaS_C2/` |
| ADCS ESC9–16 与 CA 持久化 | ESC9–16、Certifried、KB5014754、PKINIT UnPAC、DPERSIST/PERSIST、NTAuth 伪造、吊销盲区与修复/检测。 | `ADCS扩展与CA持久化/` |
| Kerberos 与域新机制 | Diamond/Sapphire、U2U、Bronze Bit、dMSA 黄金攻击、SID History、Kerberos relay、MDI SAM-R 强认证利用、SMB 客户端反射（CVE-2025-33073 等公开案例）。 | `Kerberos与域新机制/` |
| 混合身份与令牌型凭据 | ADFS DKM/Golden SAML、AZUREADSSOACC、MSOL DCSync、Syncjacking、PRT、refresh token、device code、MFA fatigue、Cookie 重放。 | `混合身份与令牌/` |
| 容器/K8s 与云跨账号横向 | SA token、exec/port-forward、kubelet、CDK/badPods、云身份联动、AssumeRole 链、托管身份、B2B 来宾。 | `容器与云横向/` |
| OWASP LLM Top 10 2025 与 Agent 红队 | Prompt Injection、Sensitive Information Disclosure、Supply Chain、Data/Model Poisoning、Improper Output Handling、Excessive Agency、System Prompt Leakage、Vector/Embedding Weaknesses、Misinformation、Unbounded Consumption；MCP/工具越权与记忆污染。 | `LLM与Agent红队/` |

## 外部红队知识体系对照（联网调研）

本节于 2026-12-22 联网核对公开红队/安全测试框架，仅用于查漏和选题，不复制框架正文；各项目的许可与引用要求按原项目执行。调研时 [MITRE ATT&CK Enterprise](https://attack.mitre.org/) 当前矩阵为 15 个战术：Reconnaissance、Resource Development、Initial Access、Execution、Persistence、Privilege Escalation、Stealth（TA0005，原 Defense Evasion 位置）、Defense Impairment（TA0112）、Credential Access、Discovery、Lateral Movement、Collection、Command and Control、Exfiltration、Impact。**因此本库“免杀与终端规避”应同时映射 Stealth 与 Defense Impairment，不再只按旧 Defense Evasion 单列**；后续交付的命令卡/机制文应在文末回填对应的 ATT&CK technique/sub-technique ID。另有公开研究指出 ATT&CK v19/v20 系列已拆分 Defense Evasion、撤销 T1562 并改用 T1685–T1690，新增 T1684（社会工程）、T1682/T1683（AI）、T1669（Wi-Fi）、T1671（云应用集成）、T1098.005（设备注册）、T1556.006–.009、T1547.010/.013/.015、T1546.017/.018、T1176.002、T1653 等；仓库与 Atomic 快照仍用旧编号，**需单独建“旧编号→新编号”映射表并核对 `https://attack.mitre.org/resources/updates/` 当前版本**，不凭记忆改旧条目。

| 框架/体系 | 公开入口 | 核心分域/用法 | 对本库红队待办的落点 |
| --- | --- | --- | --- |
| MITRE ATT&CK Enterprise | https://attack.mitre.org/ | 当前 15 战术（含 Stealth、Defense Impairment）；技术/子技术/检测/缓解；v19/v20 有改号与新子技术 | 为 R-IA、R-C2、R-LAT、R-EVA2、R-POST、R-PERS、R-PE 等逐条回填 technique ID；补 Defense Impairment 专门条目；补旧/新编号映射表 |
| ATT&CK Cloud/Mobile/ICS 矩阵 | https://attack.mitre.org/matrices/ | 云（IaaS/PaaS/SaaS）、移动、工控的分域技术 | 支撑 R-CLD3、R-MOB、R-OT、R-AI2 的选题与检测映射 |
| Lockheed Martin Cyber Kill Chain | https://www.lockheedmartin.com/en-us/capabilities/cyber/cyber-kill-chain.html | 侦察→武器化→投递→利用→安装→C2→目标行动 7 阶段 | 与攻击链阶段对照，避免只盯单点利用 |
| Unified Kill Chain | https://www.unifiedkillchain.com/ | 结合 Kill Chain 与 ATT&CK，按 Getting In / Hacking Through / Taking It Out 组织 | 补行动前、基础设施、目标达成与撤收阶段；对应扩展二“行动工程” |
| PTES | http://www.pentest-standard.org/ | 前期交互、情报收集、威胁建模、漏洞分析、利用、后渗透、报告 | 补授权/威胁建模/报告，不只做命令卡 |
| NIST SP 800-115 | https://csrc.nist.gov/pubs/sp/800/115/final | 规划、发现、攻击、报告 four phases；证据与文档 | 补齐评估方法、证据留存与授权边界 |
| TIBER-EU | https://tiber-eu.fr/ | 情报驱动的红队测试；蓝队、情报提供方、红队提供方、白队、TIBER 团队 | 补威胁情报驱动、白队/控制团队与演练治理（红队自身流程） |
| CBEST | https://www.bankofengland.co.uk/financial-stability/operational-resilience-of-the-financial-sector/cbest | 英国央行情报驱动渗透测试框架 | 补金融关键基础设施场景与运营韧性 |
| OWASP WSTG / ASVS / API Security Top 10 / MASVS-MASTG / LLM Top 10 2025 | https://owasp.org/ | Web、应用、API、移动、LLM 的测试与验收项；LLM 2025 含 Prompt Injection、Sensitive Information Disclosure、Supply Chain、Data/Model Poisoning、Improper Output Handling、Excessive Agency、System Prompt Leakage、Vector/Embedding Weaknesses、Misinformation、Unbounded Consumption | 补 Web/API 覆盖检查表；新增 AI/LLM/Agent 红队卡 R-AI2 |
| Atomic Red Team / MITRE CALDERA / MITRE Engenuity | https://github.com/redcanaryco/atomic-red-team · https://caldera.mitre.org/ | 可复现测试定义、自动化 adversary emulation、ATT&CK 评测 | 命令卡与检测映射联动；补 ATT&CK 对齐与紫队复测 |
| LOLBAS / GTFOBins | https://lolbas-project.github.io/ · https://gtfobins.github.io/ | Windows/Linux 合法二进制/脚本滥用与提权执行 | 补跨平台执行链、检测与版本差异（R-EVA2、R-LAT） |
| HackTricks / PayloadsAllTheThings | https://book.hacktricks.wiki/ · https://github.com/swisskyrepo/PayloadsAllTheThings | 技巧索引与载荷/绕过样例；只作选题和来源线索 | 不整库搬入；按许可核对、去重后再入库 |
| Red Team Development and Operations（Joe Vest） | https://www.redteam-guide.com/ | 红队全流程：发起、规划、执行、报告；授权、OPSEC、团队协作 | 补红队工程、报告与授权（R-INFRA、扩展二行动工程） |
| NICE Framework / CSEC2017 / CISSP CBK | https://www.nist.gov/itl/applied-cybersecurity/nice · https://csrc.nist.gov/ | 岗位角色、知识域与能力分类 | 用于给学习路线与能力矩阵定边界，不新增通用教材 |

**外部调研查漏要点（已落到新增条目）**：ATT&CK 已拆分 Stealth/Defense Impairment；2025–2026 初始访问的交互诱导（ClickFix/FileFix/ConsentFix）、协作平台与二维码载体、EDR 削弱（BYOI/EDR Freeze/内核回调脱钩）、现代 C2（Cobalt Strike 4.12 UDC2/drip loading、Brute Ratel、Merlin HTTP/3、Mythic v4、Covenant/Pupy）、ADCS ESC9–16、Diamond/Sapphire/Bronze Bit、dMSA、Kerberos relay、混合身份（ADFS Golden SAML/MSOL DCSync/Syncjacking）、令牌型凭据（PRT/refresh token/device code）与 K8s/云跨账号横向，均已在下表和命令卡中单列；正式收录外部正文前按各自许可与来源说明归档。

## 红队方法论与标准框架待办（外部调研补充）

本节于 2026-12-22 依据联网调研补充，填补方法/标准/行动筹划层空白；目录统一在 `知识库/红队与对抗/方法论/` 下，正式收录外部正文前核对原许可与来源说明。测试类任务仅在本地隔离环境或明确授权的书面范围内进行。

| 编号 | 任务 | 交付重点 | 目标位置 | 状态 |
| --- | --- | --- | --- | --- |
| R-FRM-01 | ATT&CK 四矩阵层级目录 | Enterprise 15 战术（含 Stealth TA0005、Defense Impairment TA0112）、Cloud/ICS/Mobile 战术-技术-平台差异、v19/v20 改号与新旧编号映射、Navigator layer 示例 | `方法论/ATT&CK/四矩阵目录.md` | 认领中（WangWei_CM，2026-12-23） |
| R-FRM-02 | 攻击模型对照表 | Cyber Kill Chain 7 阶段、Unified Kill Chain 18 阶段（Getting In/Hacking Through/Taking It Out）、ATT&CK 15 战术、PTES 7 阶段逐项映射 | `方法论/模型对照/模型映射.md` | 认领中（WangWei_CM，2026-12-23） |
| R-FRM-03 | 测试标准原文与要点 | PTES 7 阶段、NIST SP 800-115 四阶段、OSSTMM 5 通道+RAV 的要点、原文出处与适用范围 | `方法论/测试标准/` | 认领中（WangWei_CM，2026-12-23） |
| R-FRM-04 | TLPT 监管框架 | TIBER-EU 2025 版（准备/测试/收尾+TI 与紫队指南）、CBEST、STAR-FS、DORA TLPT 的流程、角色与交付模板 | `方法论/TLPT/` | 认领中（WangWei_CM，2026-12-23） |
| R-FRM-05 | 应用安全标准目录 | WSTG 12 类、ASVS 5.0 17 章、API Top10 2023、LLM Top10 2025、MASVS 8 组的索引与到本库命令卡的映射 | `方法论/应用标准/` | 认领中（WangWei_CM，2026-12-23） |
| R-FRM-06 | 认可与人才体系 | NICE 7 类、CSEC2017 8 领域、CISSP 8 域、CREST/SANS 红队课程与认证大纲对照 | `方法论/能力体系/` | 认领中（WangWei_CM，2026-12-23） |
| R-FRM-07 | 红队运营方法 | Red Team Development and Operations 等公开方法论的流程、团队角色、去冲突与检查表落点 | `方法论/运营/` | 认领中（WangWei_CM，2026-12-23） |
| R-FRM-08 | 攻击模拟方法 | Atomic Red Team、CALDERA（Apache 孵化）、MITRE Engenuity 计划的使用、覆盖度量与复现记录格式 | `方法论/攻击模拟/` | 认领中（WangWei_CM，2026-12-23） |
| R-ENG-01 | 客户级 ROE 与授权模板 | 范围/禁止项/时间窗/紧急停止/回滚/数据处置/法律与合规字段，附填写示例 | `方法论/筹划/ROE模板.md` | 认领中（WangWei_CM，2026-12-23） |
| R-ENG-02 | 情报驱动威胁建模 | CTI→攻击者画像→ATT&CK Navigator layer→关键业务与假设清单 | `方法论/筹划/威胁建模.md` | 认领中（WangWei_CM，2026-12-23） |
| R-ENG-03 | 测试与风险管理计划 | 里程碑、风险登记、去冲突联系人、回滚计划与沟通节奏 | `方法论/筹划/测试计划.md` | 认领中（WangWei_CM，2026-12-23） |
| R-ENG-04 | 红队度量与 KPI | 覆盖度、MTTD/MTTR、目标达成、可检测性、复测通过率与统计口径 | `方法论/筹划/度量.md` | 认领中（WangWei_CM，2026-12-23） |
| R-OPS-01 | C2 基础设施架构 | 重定向器、域名/证书分类、长驻与一次性设施隔离、失败切换与资产清单 | `方法论/基础设施/C2架构.md` | 认领中（WangWei_CM，2026-12-23） |
| R-OPS-02 | 钓鱼与投递设施 | SPF/DKIM/DMARC、GoPhish、反向代理 AiTM、载荷托管与清理 | `方法论/基础设施/投递设施.md` | 认领中（WangWei_CM，2026-12-23） |
| R-OPS-03 | OPSEC 检查表 | 身份/IP/时区、工具指纹、日志自审、归因控制、禁止动作核对 | `方法论/基础设施/OPSEC检查表.md` | 认领中（WangWei_CM，2026-12-23） |
| R-OPS-04 | C2 通道矩阵 | HTTP/S/DNS/SMB/TCP/WS/QUIC/云信道的可用条件、心跳、回退、审计与停机 | `方法论/基础设施/C2通道矩阵.md` | 认领中（WangWei_CM，2026-12-23） |
| R-ACC-01 | 初始访问手段目录 | 钓鱼/有效账号/暴露面/供应链/信任关系/介质，对齐 TA0001 子技术并链到 R-IA | `方法论/进攻链/初始访问.md` | 认领中（WangWei_CM，2026-12-23） |
| R-ACC-02 | 社会工程剧本库 | 邮件/电话/短信/物理 pretext 与合规边界、失败分支与记录 | `方法论/进攻链/社会工程.md` | 认领中（WangWei_CM，2026-12-23） |
| R-EXE-01 | 执行与持久化索引 | 跨平台子技术导航，指向 R-EVA/R-PERS 等已有专题 | `方法论/进攻链/执行与持久化索引.md` | 认领中（WangWei_CM，2026-12-23） |
| R-PRIV-01 | Windows 提权索引 | UAC/令牌/服务/ACL/安装器链，指向 R-PE 与 R-WIN 命令卡 | `方法论/进攻链/提权-Windows.md` | 认领中（WangWei_CM，2026-12-23） |
| R-PRIV-02 | Linux 与云提权索引 | sudo/SUID/capabilities/PAM 与 IAM 角色链，指向 R-LNX2/R-CLD3 | `方法论/进攻链/提权-Linux云.md` | 认领中（WangWei_CM，2026-12-23） |
| R-COL-01 | 收集与暂存 | 本地/云/邮件/协作/剪贴板/屏幕与数据分级、证据留存方式 | `方法论/进攻链/收集.md` | 认领中（WangWei_CM，2026-12-23） |
| R-EXF-01 | 外传通道与 DLP 观测 | C2/DNS/HTTPS/云存储/邮件/USB 通道及对应 DLP/代理/NDR 观测点 | `方法论/进攻链/外传.md` | 认领中（WangWei_CM，2026-12-23） |
| R-IMP-01 | 影响模拟边界 | 加密/擦除/停服/劫持/ICS 操纵的授权边界与安全替代，明确仅做桌面推演与隔离验证 | `方法论/进攻链/影响模拟.md` | 认领中（WangWei_CM，2026-12-23） |
| R-MET-01 | 检测覆盖映射 | ATT&CK↔Atomic↔Sigma/YARA/Sysmon 事件与规则索引 | `方法论/评估/覆盖映射.md` | 认领中（WangWei_CM，2026-12-23） |
| R-RPT-01 | 报告模板族 | 执行摘要/技术报告/时间线/证据等级/修复建议 | `方法论/评估/报告模板.md` | 认领中（WangWei_CM，2026-12-23） |
| R-RPT-02 | 紫队与复测 | TIBER-EU 紫队指南、CBEST 收尾与复测清单、复测记录格式 | `方法论/评估/紫队复测.md` | 认领中（WangWei_CM，2026-12-23） |
| R-KM-01 | 岗位-知识-认证矩阵 | 角色到知识域、课程与认证路径（CREST/SANS/CISSP/NICE） | `方法论/能力/岗位矩阵.md` | 认领中（WangWei_CM，2026-12-23） |

## 操作层与命令卡任务（第三批）

本节于 2026-12-21 追加，面向“用户给一个 IP 或站点，模型借助知识库带人做横向渗透并给出可供修改的逐条命令”的用途，把已有机制资料转成可检索、可组合、可验证的操作单元。所有行初始状态为 `候选`，可独立认领；不另建 JSON 跟踪或磁盘索引，命令卡直接存为普通 Markdown 并用相对链接引用机制与原文。

### 接单与命令卡规则

本节于 2026-12-22 调整：先止血，新写和认领的命令卡一律按“场景卡”粒度交付，不再扩充按工具组织的粗粒度卡和单机运行记录，避免错误形态继续堆叠。字段与写法见 [数据契约](项目文档/数据契约.md)；需要自写或修改源码、脚本与配置的条目按下方“代码卡”规则交付。

- 默认交付静态命令卡。需要确认命令是否可用或预期输出是否准确时，**先询问用户**：是否提供可授权靶场、可用工具与版本、目标系统/架构/网络拓扑、授权范围、允许动作、时间窗、回滚与清理方式。
- 用户给出靶场、工具、环境并确认授权后接单，在隔离环境实测，按下方命令单元格式记录命令、条件与输出依据。授权范围之外的目标不执行。
- **场景卡粒度**：一张卡对应“一个服务 × 一个动作”（如 `MySQL版本探测.md`、`SMB已签名主机枚举.md`），卡内并列 nmap/NSE/专用客户端/Metasploit/banner 抓取等多种工具针对同一场景的完整命令。不为单个工具另开卡（如 `curl代理与TLS.md`），不把多个无关服务塞进同一张卡。卡按命令单元组织，便于按场景检索并只返回命中的命令，而不是整篇文章。
- **命令单元固定格式**：每条命令写成三行——第一行完整可复制命令；第二行 `条件：` 写何时用、前提和权限；第三行 `作用：` 用一句话解释本条命令实际用到的关键参数（如 `--version-light` 是轻量扫描深度、`-p 3306` 是目标端口、`-sV` 是版本探测）。只解释本条用到的参数，其余参数与版本差异以 `--help`、man 和官方文档为准，不写参数全集或速查表。
- 命令卡字段：服务 / 端口 / 动作 / 工具 / 适用系统与版本 / 前提 / 占位符约定 / 预期输出与失败分支 / 对应检测观测（链接到检测映射）/ 来源与许可 / 证据状态。预期输出与退出码写成可迁移的规范表述（如 `ERROR 1045`、`VERSION 列`），作为判断命令成没成的依据。
- 证据状态分四级：`静态摘录`（仅上游原文或文档）、`文档核对`（对照官方文档或 `--help`）、`靶场实测`（隔离环境运行并保存原始输出）、`来源报告`（第三方报告，未本机复现）。在卡头用一个标签标出所属级别，不展开实测叙述。
- **不写运行记录**：run*.txt 行号、PID、字节数、耗时、主机名、域名、单机实验目录与 `work/` 路径引用不进入正式命令卡；`work/` 被 `.gitignore` 排除，离线分发中是悬空引用。来源只写库内可打开的正文或文末出处。
- 占位符统一用 `<TARGET_IP>`、`<DOMAIN>`、`<USER>`、`<PASS>`、`<HASH>`、`<TICKET>`、`<DOMAIN_SID>`、`<SHARE>` 等固定写法，禁止写入真实凭据、真实主机或真实用户信息。
- **按交付形态分卡**：一行现成工具调用写命令卡（场景卡）；需自写或修改源码、脚本或配置（含 C2 Profile、nginx、plist、K8s YAML）的写代码卡，放同主题 `代码卡/`（原目标位置中的 `命令卡/` 换成 `代码卡/`），卡头、代码单元、构建/校验、收尾与占位符按 [数据契约](项目文档/数据契约.md) 代码卡一节；测试矩阵、证据格式、映射表与流程模板不写卡，归方法论模板或 `work/`。C2、免杀与白加黑的代码卡需求已单列到 [RED-C2X-HANDOFF.md](RED-C2X-HANDOFF.md)，按 `R-C2X-xx` 认领，不在本节重复；其余代码卡沿用原 `R-*`。
- **改为代码卡的条目（不含已移入 R-C2X 的 C2/免杀项）**：`R-IA-03/06/07/09/11/12/14/17`、`R-CTF-01/08/09/12/13/15`、`R-WEB-17`、`R-MOB-08`、`R-HW-14`、`R-OT-10`、`R-CLD3-06/07`、`R-MAC-04/07/08`、`R-PERS-02/05/06/07`、`R-PE-04/05`、`R-AI2-03`；其中配置/Profile 类（如 `R-WEB-17`、`R-IA-03/17`）按代码卡记，语言写配置格式并附校验命令。提示注入载荷、LNK/HTA 等非源码工件不硬套命令卡，形态另定。

### 二、命令卡：基础信息收集

建议目录：`知识库/网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/`。

| 编号 | 任务 | 交付重点 | 目标位置 | 状态 |
| --- | --- | --- | --- | --- |

### 三、命令卡：Web 与漏洞测试

建议目录：`知识库/Web安全/操作命令卡/`，每张卡引用 `知识库/Web安全/` 下对应机制正文，按“请求 → 响应判断 → 验证 → 证据保存”组织。以下编号为 2026-12-21 追加（第四批）。

| 编号 | 任务 | 交付重点 | 目标位置 | 状态 |
| --- | --- | --- | --- | --- |

### 八、命令卡：Windows 域与横向执行

建议目录：`知识库/网络流量/网络与内网移动/横向移动机制/命令卡/Windows横向/`。

| 编号 | 任务 | 交付重点 | 目标位置 | 状态 |
| --- | --- | --- | --- | --- |

### 二十二、命令卡全量复验与本地补测（续）

| 编号 | 任务 | 交付重点 | 目标位置 | 状态 |
| --- | --- | --- | --- | --- |

### 二十三、命令卡：本地免杀与终端规避实战（第五批补缺）

建议目录：`知识库/检测响应/免杀与终端规避/命令卡/` 与 `知识库/Windows/Windows端点攻防/命令卡/免杀/`。机制正文链接已有 AMSI、ETW、用户态钩子、直接系统调用、进程注入、睡眠混淆、PE 加载链等专题；每张卡只写实测可用的完整命令，注明适用的 Windows 与引擎版本，并标出证据状态。原按代码卡交付的 `R-EVA-04/06/07/08/09/10/11/12/16/17` 已移入 [RED-C2X-HANDOFF.md](RED-C2X-HANDOFF.md)，本节只保留命令卡与方法/矩阵类条目。

| 编号 | 任务 | 交付重点 | 目标位置 | 状态 |
| --- | --- | --- | --- | --- |

### 三十一、命令卡：初始访问、邮件与钓鱼投递

建议目录：`知识库/安全开发/公开漏洞分析/初始访问与多阶段利用/命令卡/` 与 `知识库/检测响应/免杀与终端规避/命令卡/投递/`。仅限授权靶场与自有域名/邮箱；不采集真实凭据、不向未授权目标发送邮件或链接。`R-IA-03/06/07/09/11/12/14/17` 按代码卡交付（页面/回调脚本、phishlet 与 MTA 配置写配置格式并附校验命令），目标文件放同主题 `代码卡/`。

| 编号 | 任务 | 交付重点 | 目标位置 | 状态 |
| --- | --- | --- | --- | --- |

## 社区提案格式

提案用 Markdown 说明以下内容，相关资料用相对链接关联：

- 研究问题与已有资料：公开出处、作者、许可和固定版本，引用文章保留库内全文，注明自行补写的部分。
- 适用条件：平台、架构、目标及组件版本、依赖、隔离环境和必要权限；未知项如实标记。
- 可核验的结果：输入、观察、判断依据和失败现象；区分预期、来源报告与实际运行证据。
- 对应的防守材料：可观察痕迹、检测覆盖与局限、缓解或修复、环境恢复要求。
- 文件与数据范围：选定小型材料，单文件不超过 5 MB；大型样本、镜像、敏感数据使用带版本和校验值的清单，不随正文打包。

不要提交真实账户凭据、访问令牌、个人数据或未经处理的受害者材料。实验材料与证据分别说明，导入与检索不执行提交内容。

## 在知识树中的位置

已集中归入 [知识库/红队与对抗](知识库/红队与对抗/README.md)，按免杀与终端规避、EDR 对抗、内存驻留、持久化、凭据获取、控制通道、初始访问与多阶段利用分目录；终端检测机制原文见 [终端检测机制官方文档](知识库/检测响应/终端检测机制官方文档/README.md)，公开文章与工具手册另在两份选编中。同一正文只保存一份，其他方向用相对链接引用。

方向获准进入具体任务后，写明输入、交付物、证据状态与停止条件。关闭或替换选题时记录原因和替代链接，不在本清单追加操作实现。
