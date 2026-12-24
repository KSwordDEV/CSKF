# Secure Element（ISO/IEC 7816、GlobalPlatform、Java Card APDU）与 Apple SEP 机制对照

## 1. 标题与范围

本文对应红队补缺条目 R-DEEP-062，对照两类“设备内可信执行环境”的机制与边界：一类是以 ISO/IEC 7816-4 APDU、GlobalPlatform 卡管理和 Java Card applet 为代表的 Secure Element（SE，含智能卡/eSE/eUICC/嵌入式 SE）；另一类是以独立 Boot ROM、sepOS 固件和 Data Protection 密钥层级为核心的 Apple Secure Enclave Processor（SEP）。与 B-DEEP-055（HSM/硬件钱包）按“密钥不出安全边界与生命周期管理”主题互链。

- 上游页面位置与许可：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。归档了 Apple Platform Security Guide 四页与 GlobalPlatform 规格库页面快照（2026-12-24）。
- 证据状态：**来源报告**。Apple 与 GlobalPlatform 结论来自官方公开页面；ISO/IEC 7816-4、GlobalPlatform Card Specification、Oracle Java Card Specification 为付费/注册许可规范，正文未归档（未取得许可原文），本文只按公开章节名称与通用协议知识描述，具体条款以持有规范为准。
- 安全边界：仅用于自有测试卡、自购开发板/手机与授权实验室；不提供针对第三方支付卡、eSIM/eUICC、门禁卡或他人 Apple 设备的密钥提取、克隆、中继或绕过步骤。不记录真实密钥、PID/UID、PAN 或凭据。

## 2. 机制与材料拆解

### 2.1 Secure Element 的物理边界与 ISO/IEC 7816-4 APDU

SE 通常是一颗防篡改安全微控制器（接触式 ISO/IEC 7816-3 T=0/T=1、非接触 ISO/IEC 14443，或集成到 SoC/封装内的 eSE、eUICC、UFS 卡等）。它对外暴露的最小接口是 APDU（Application Protocol Data Unit），ISO/IEC 7816-4 定义命令/响应结构、文件与记录访问、安全报文与状态字：

- **命令 APDU**：4 字节头 `CLA INS P1 P2`，可选 `Lc`、命令数据 `Data`、响应长度 `Le`；ISO/IEC 7816-4 定义 Case 1–4 四种长度组合。**响应 APDU**：可选响应数据 `Data` + 2 字节状态字 `SW1 SW2`（如 `9000` 成功、`6A82` 未找到文件、`6982` 安全状态不满足；具体取值按 ISO 7816-4 与卡规范核对）。
- **文件与访问控制**：ISO/IEC 7816-4 以 MF/DF/EF 文件结构组织数据，通过 `SELECT`、`READ BINARY`、`UPDATE BINARY`、`GET RESPONSE` 等命令访问；每个文件有访问条件（如 MAC/认证后读写），密钥与安全属性由卡内文件系统/操作系统执行，不随 APDU 明文下发。
- **边界**：APDU 层只保证逻辑命令/响应格式；物理防篡改、侧信道防护、故障注入抵抗属于芯片与卡 OS 的评估范围，不在 APDU 协议层可观测。标准正文受版权保护，本文未归档 ISO/IEC 7816-4 原文。

### 2.2 GlobalPlatform：卡管理、安全域与安全通道协议（SCP）

GlobalPlatform Card Specification 在 SE 上定义卡内容管理与安全域生命周期，是 eUICC/eSE/Java Card 卡常见的信任管理框架（规范库页面见 [globalplatform-specs-library.html](上游原文/文档/GlobalPlatform/globalplatform-specs-library.html)，列出 Card Specification、Secure Element、SCP 等条目）：

- **角色**：Card Manager/Issuer Security Domain（ISD）、Supplementary Security Domain（SSD）、Application Provider 与 applet；卡的信任锚在发卡方安全域，应用/补充安全域通过密钥与权限委托管理各自 applet。
- **生命周期操作**：安全域与 applet 的安装、实例化、删除、密钥更新（如 `INSTALL`、`PUT KEY`、`DELETE` 类管理命令）通常经安全通道执行；EXTRA 权限、Mandated DAP/令牌等机制决定谁能加载/授权 applet（以具体 Card Spec 版本为准）。
- **SCP 安全通道**：SCP02 基于 3DES、SCP03 基于 AES；通过 `INITIALIZE UPDATE`（协商密钥版本/序列号、生成卡挑战）与 `EXTERNAL AUTHENTICATE`（验证主机密码学、建立会话）派生会话密钥（ENC/MAC/DEK），后续命令带 C-MAC、响应带 R-MAC，并支持 MAC 链防重放/防乱序。命令编码、密钥派生细节由 GP 规范定义，本文不复制规范原文。
- 核对点：SCP 密钥版本、密钥用途与生命周期状态必须与发卡/管理策略一致；SCP02 的 3DES 属于遗留算法，新部署应核对是否支持/强制 SCP03；安全域密钥与 SCP 会话密钥不得与 applet 业务密钥混用。

### 2.3 Java Card：CAP 文件、applet 防火墙与 APDU 分发

Java Card 在 SE 内提供 Java applet 运行环境，典型组成（Oracle Java Card Specification，未归档）：

- **加载与安装**：开发者编译为 CAP 文件，经安全域/卡管理流程加载到卡内并实例化 applet；applet 以 AID（Application Identifier）标识，运行时由 JCRE 按 AID/逻辑通道选择。
- **APDU 分发**：JCRE 把经 ISO 7816 接口收到的 APDU 交给当前选中 applet 的 `process(APDU)`；applet 调用 `APDU.getBuffer()`、`setOutgoing()` 等返回数据或抛 `ISOException` 映射状态字。
- **隔离机制**：Java Card 防火墙按 applet 上下文（context）隔离对象引用与字段访问；跨 applet 共享需通过 Shareable Interface；`transient` 对象按 `CLEAR_ON_RESET`/`CLEAR_ON_DESELECT` 清除；逻辑通道允许并发选择多个 applet，但隔离仍依赖 JCRE 与卡 OS 实现正确性。
- 边界：Java Card 是同一 SE 上的逻辑隔离，不替代 GP 安全域权限与物理防护；JCRE/本地方法/卡 OS 漏洞或错误权限配置会打破 applet 隔离。

### 2.4 Apple SEP：独立 Boot ROM、sepOS 固件与启动校验

Apple Platform Security Guide（页面标注 August 2026）的硬件安全页与 Secure Enclave 页（[hardware overview](上游原文/文档/Apple-Platform-Security/apple-hardware-security-overview.html)、[the Secure Enclave](上游原文/文档/Apple-Platform-Security/apple-secure-enclave.html)）说明：

- **独立子系统**：Secure Enclave 是集成在 Apple SoC 内的专用安全子系统，与主处理器隔离；即使 Application Processor 内核被攻破，也设计用于保护敏感用户数据。它采用与 SoC 相同的设计原则：Boot ROM 作为硬件信任根、AES Engine、受保护内存。SEP 本体不含大容量存储，但有机制把信息加密保存在与应用处理器 NAND 分开的附加存储上。
- **硬件覆盖**：指南列出 iPhone 5s 及以后、iPad Air 及以后、Apple silicon Mac、带 T1/T2 芯片的 Intel Mac、Apple TV HD 及以后、Apple Watch Series 1 及以后、HomePod 等设备具备该硬件特性（以页面列表为准）。
- **sepOS 加载**：Application Processor 把 sepOS 镜像交给 Secure Enclave Boot ROM；Boot ROM 将镜像复制到 SEP 受保护内存后校验其哈希与签名，确认镜像被允许在该设备运行才移交控制权；签名无效则阻止进一步使用 SEP 直到下次芯片复位。A10 及以后，Secure Enclave Boot ROM 把 sepOS 哈希锁进专用寄存器，供 Public Key Accelerator 用于 OS-bound 密钥。
- **Boot Monitor（A13 及以后）**：在 sepOS 启动后持续更新运行哈希，纳入关键安全参数；每次有新代码可执行时更新，启动完成时把最终哈希送 Public Key Accelerator 用于 OS-bound 密钥。页面表述其目的包括即使 Secure Enclave Boot ROM 存在漏洞也避免绕过操作系统密钥绑定；同时以 SCIP 配置限制 SEP 只执行受允许代码（具体寄存器/配置细节由 Apple 芯片实现，公开页面未给寄存器级定义）。
- **随机源与根密钥**：SEP 使用多环形振荡器 + CTR_DRBG 的 TRNG 生成密钥/种子；每个设备有唯一 UID 根密钥，制造时熔入 SoC（A9 起由 SEP TRNG 在制造软件流程中生成并写入熔丝，过程不暴露给外部），sepOS 用 UID 保护设备特定秘密，例如文件系统密钥层级包含 UID，物理移动 SSD 后文件不可访问。

### 2.5 Apple Data Protection 密钥层级（与 SE 的差异）

Data Protection overview 页（[apple-data-protection-overview.html](上游原文/文档/Apple-Platform-Security/apple-data-protection-overview.html)）给出以下要点：

- Data Protection 通过构造与管理密钥层级实现，建立在 Apple 设备的硬件加密能力上；按文件分配保护类别（class），文件是否可访问取决于对应类密钥（class key）是否已解锁；APFS 还能按 extent 细分密钥。指南另有 “Data Protection classes”“Keybags for Data Protection” 章节（本次未归档对应页面，具体类名/解锁条件查原指南）。
- 创建数据卷文件时生成新的 256-bit 每文件密钥（per-file key）交给硬件 AES Engine 加密写入闪存；A14–A18 与 M1 及以后采用 AES-256-XTS（每文件密钥经 NIST SP 800-108 KDF 派生 256-bit tweak 与 256-bit 密文密钥），A9–A13 与 S5 及以后采用 AES-128-XTS；Apple silicon Mac 默认 Class C、对用户数据采用卷密钥（等效 FileVault 模型），macOS 26.4+ 默认启用 FileVault 并进一步把密钥层级与用户密码绑定。
- **对照结论**：SE（ISO 7816/GP/Java Card）以“卡—APDU—安全域—applet”组织，密钥和访问控制由卡 OS/安全域管理，外部通过标准命令访问；Apple SEP 不对开发者暴露通用 APDU/卡管理器，而是作为 SoC 内独立安全子系统负责 Boot ROM→sepOS 固件校验、UID/AES 密钥保护与 Data Protection 类密钥/每文件密钥链的硬件根，密钥边界与 Apple OS/硬件强绑定。两者都强调“密钥不离开安全边界”，但信任锚形态、更新通道、可编程性与审计接口完全不同。

## 3. 检测观测与核对清单

| 核对项 | 观测信号/位置 | 通过标准 | 误报/边界 |
| --- | --- | --- | --- |
| APDU 结构与类别 | 读卡器/中间件 APDU 日志中的 `CLA INS P1 P2 Lc Data Le` 与响应 `SW1 SW2` | 仅出现业务与授权管理需要的命令；长度与 Case 类型匹配 | 不同卡/应用自定义 CLA/INS；日志可能截断数据，需以协议解析器为准 |
| 认证与安全通道 | 是否出现 `INITIALIZE UPDATE`/`EXTERNAL AUTHENTICATE`；SCP 版本、密钥版本、C-MAC/R-MAC 校验结果 | 管理命令在安全通道内完成，密钥版本符合发卡策略，MAC 校验失败被拒绝 | 发卡/换钥/OTA 期间会正常出现管理 APDU；测试卡调试模式会产生异常序列 |
| 访问拒绝与状态字 | 连续的 `SELECT`/读取敏感 EF 失败、`6982`（安全状态不满足）、认证失败计数 | 未认证读取被拒；失败次数受策略限制；无异常高频重试 | 卡被锁（PIN/PUK 重试超限）后状态字不同；中间件重试会造成短时多次失败 |
| Java Card applet 隔离 | JCRE 抛 `SecurityException`/`ISOException` 后映射的状态字、applet 安装/删除记录 | 跨上下文访问被防火墙拒绝；仅授权 AID 可被选择 | 应用自身业务异常也常映射为 `6F00` 等通用错误，需结合 applet 日志区分 |
| SEP 固件与启动状态 | 设备版本基线、更新记录、恢复/诊断日志（经授权导出的 sysdiagnose）、设备管理/MDM 资产 | SEP/sepOS 版本在批准基线；无异常降级、无未授权恢复模式变更 | 系统更新会正常改变 sepOS/固件版本；不支持 SEP 的旧设备本来无 SEP 信息 |
| Apple Data Protection 基线 | 设备是否启用密码/生物识别、FileVault/数据保护类别策略、丢失模式/远程擦除配置 | 设备锁定时类别密钥不可用；未越权关闭保护 | 企业配置可调整锁定时延；恢复/迁移流程会暂时改变密钥状态 |

说明：Apple SEP 没有公开的通用 APDU 接口，不能把 PC/SC 读卡器日志套到 SEP 上；SE 侧也没有 Apple 的 UID/Boot ROM 抽象。ATT&CK：写卡时核对（与凭据保护、信任根相关的 technique ID 需按目标 ATT&CK 版本核对）。

## 4. 来源与许可

- 来源：Apple Platform Security Guide，<https://support.apple.com/guide/security/welcome/web>（页面标注 August 2026）；归档页：
  - `apple-platform-security-welcome.html`（<https://support.apple.com/guide/security/welcome/web>）
  - `apple-hardware-security-overview.html`（<https://support.apple.com/guide/security/hardware-security-overview-secf020d1074/1/web/1>）
  - `apple-secure-enclave.html`（<https://support.apple.com/guide/security/secure-enclave-sec59b0b31ff/1/web/1>）
  - `apple-data-protection-overview.html`（<https://support.apple.com/guide/security/data-protection-overview-secf6276da8a/1/web/1>）
  位置：[上游原文/文档/Apple-Platform-Security/](上游原文/文档/Apple-Platform-Security/)，取得 2026-12-24；许可 © Apple Inc. 2026，独立归档仅作离线引用核对，不并入自写 MIT 内容。
- 来源：GlobalPlatform Specifications Archive，<https://globalplatform.org/specs-library/>，快照 [globalplatform-specs-library.html](上游原文/文档/GlobalPlatform/globalplatform-specs-library.html)，取得 2026-12-24；© GlobalPlatform，独立归档引用。GlobalPlatform Card Specification、SCP 规范正文需在 GlobalPlatform 网站获取，本文未复制其正文。
- 未归档规范：ISO/IEC 7816-4（ISO 版权、付费获取）、Oracle Java Card Specification（Oracle 版权、注册获取）；本文仅按公开章节名与通用协议知识描述，未伪造条款原文或版本号。
- 适用条件：仅限自有 SE/智能卡测试与授权终端；Apple 部分仅限自有设备与授权取证/运维，不用于绕过他人设备保护。证据状态：来源报告。中文拆解与核对清单为本库原创补写（MIT）。
