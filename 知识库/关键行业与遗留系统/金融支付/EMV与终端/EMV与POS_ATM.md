# EMV Book 1–4、卡片认证与 POS/ATM 终端安全（R-DEEP-174）

范围：芯片卡（接触式与非接触式）从物理/数据链路接口、安全与密钥管理、应用交易流程到通信协议规范的机制拆解，覆盖 SDA/DDA/CDA 脱机数据认证、ARQC/TC/AAC 应用密文与 ARPC 发卡行认证、发卡行脚本（Issuer Script）、EMV BER-TLV 关键数据元、PCI PTS 终端设备分类与 POS/ATM 固件、读卡器安全，以及**仅使用合成卡与测试密钥的仿真终端复现边界**。本文聚焦芯片卡交易密码学、终端硬件与收单侧观测；移动端的银行木马、Android 无障碍服务滥用、覆盖层与短信拦截归 `R-AUDIT-66`（`知识库/移动安全/` 方向）负责，不在本文展开。

证据状态：**静态摘录**（对照库内归档的开源 EMV 终端/卡模拟器源码与官方公开页面逐点摘录核对，附固定提交与行号）；未在真实 POS、ATM 或银行卡上运行交易，未加载真实发卡行密钥。规范分节映射采用上游代码注释标注的 `EMV Book 1/2/3` 条款号，Book 1–4 正式 PDF 全文与 PCI PTS 全文未归档（原因见 [上游原文/README.md](上游原文/README.md)），具体版次差异标为 `文档核对` 并在写卡时复核。

## 1. 上游材料与规范分册对应关系

EMV 集成电路卡规范按四册组织（Book 名称与分册定位按 EMV 4.x 体系通行结构整理，版次差异 `文档核对`）：

| 分册 | 主题定位 | 本文对应的机制点与库内上游锚点 |
| --- | --- | --- |
| Book 1 | 应用无关的 ICC 到终端接口要求（EMV Level 1，接触式电气特性、T=0/T=1 传输协议、APDU 命令-响应封装与状态字 SW1/SW2） | 读卡器与终端 L1 交互；APDU 长度异常与状态字处理见 [EmvApplet.java](上游原文/emv-card-simulator/src/main/java/emvcardsimulator/EmvApplet.java) L296 附近 `EMV Book 1, 9.3.1` 长度校验注释；SELECT 按 DF Name 选择见 L518（`EMV Book 1, 11.3`） |
| Book 2 | 安全与密钥管理（CA 公钥体系、发卡行/ICC 公钥证书、SDA/DDA/CDA、应用密文生成与 ARPC、PIN 加密与安全报文 MAC） | 应用密文注释直接引用 `EMV Book 2, 8.1`（[PaymentApplication.java](上游原文/emv-card-simulator/src/main/java/emvcardsimulator/PaymentApplication.java) L112），ARPC 注释引用 `EMV Book 2, 8.2`（L108），安全报文注释引用 `EMV Book 2, 9.2` / `9.2.1.2`（[EmvApplet.java](上游原文/emv-card-simulator/src/main/java/emvcardsimulator/EmvApplet.java) L272–276） |
| Book 3 | 应用规范（EMV Level 2：应用选择 PSE/PPSE、数据处理、GPO、脱机认证调度、持卡人验证 CVM、终端风险控制 TAA、GENERATE AC 与二次授权、发卡行脚本） | `processGenerateAc`（[PaymentApplication.java](上游原文/emv-card-simulator/src/main/java/emvcardsimulator/PaymentApplication.java) L1194，响应模板注释引用 `EMV Book 3, 6.5.5.4` L551）；发卡后命令注释引用 `EMV Book 3, 6.5`（[EmvApplet.java](上游原文/emv-card-simulator/src/main/java/emvcardsimulator/EmvApplet.java) L68） |
| Book 4 | 通信协议（应用与终端/收单侧报文组织，常见以 ISO 8583 等收单报文承载 EMV 域 55 `ICC data`；具体版次命名 `写卡时核对`） | 终端内核组装收单授权请求所需密文、CID、ATC、IAD、TVR 等 TLV 标签；ISO 8583 字段级编解码不在本目录复制源码，本文只写 EMV TLV 载荷与状态边界 |

补充官方定位：[EMVCo Contact Chip 官方页面快照](上游原文/EMVCo官方页面/EMV-Contact-Chip.html) 写明「EMV Contact Chip supports in-store chip card payments that require physical contact with the acceptance terminal」，并列出 Level 1 规范（页面快照中出现 `EMV Level 1 Contact Specification v2.0` 征求意见稿条目，提示级次与状态不同）、EMVCo Approvals and Evaluations 流程与规范公告入口。测试与认证状态以 EMVCo 正式批准版本为准，不以 Draft Bulletin 当现行强制基线。

## 2. 机制与源码拆解（逐点引用上游原文）

### 2.1 应用选择、AIP 与关键 BER-TLV 数据元

- **应用选择与文件定位**：卡片应用由 AID 标识（EMV Tag `4F`；`emv_tags.yaml` L125 条目），接触式按目录名 `1PAY.SYS.DDF01`（PSE）SELECT 后按 AFL（`94`）读记录，非接触式按 `2PAY.SYS.DDF01`（PPSE）列出候选应用列表。`SELECT by DF name` 的 `P2='00'` 取首个、`P2='02'` 取下一匹配项规则见 [EmvApplet.java](上游原文/emv-card-simulator/src/main/java/emvcardsimulator/EmvApplet.java) L518 注释；FCI 结构含 DF Name（`84`）与 FCI Proprietary Template（`A5`），同处注释标注 `EMV Book 1, 11.3.4`。
- **AIP 与 TVR**：[emv_tags.yaml](上游原文/emvpt/emvpt/src/config/emv_tags.yaml) 将 `82` 定义为 `Application Interchange Profile (AIP)`（L55）、`95` 定义为 `Terminal Verification Results`（TVR，L97）。AIP 是卡向终端声明的能力位（是否支持 SDA/DDA/CDA、持卡人验证、发卡行认证、脱机电子现金等）；TVR 是终端记录的本笔验证结果位（如脱机数据认证失败、脱机 PIN 验证失败、卡出现在异常文件等），收单风控与事后取证都依赖 TVR 原值而非仅凭交易成败。
- **终端能力声明**：`9F33`（Terminal Capabilities）与 `9F40`（Additional Terminal Capabilities）声明终端是否支持脱机 PIN、联机 PIN、签名、非接加密能力等；终端参数被篡改以弱化 CVM（例如强制无 PIN 离线批准）属于篡改类风险，需结合 TVR 与 CVM 结果字段交叉核对（具体字节位定义 `写卡时核对` EMV Book 3 表项）。
- **TLV 表结构核对**：[emv_tags.yaml](上游原文/emvpt/emvpt/src/config/emv_tags.yaml) 同时给出 `format` 字段（如 `Binary`、`TerminalVerificationResults`、`DataObjectList`），可用于解释为什么按字符串解析二进制密文或按定长 2 字节 tag 扫描会错位（多字节 tag 首字节低 5 位为 `1F` 时继续读 tag 字节，长度字段高位为 1 时后接长度计数）。

### 2.2 SDA、DDA、CDA 脱机数据认证

三种脱机认证解决不同问题，防御侧不能混为一谈：

| 机制 | 验证对象与密钥链 | 关键 APDU / 标签 | 局限与攻击面 |
| --- | --- | --- | --- |
| SDA（静态数据认证） | 用卡组织 CA 公钥解出并校验 Issuer Public Key Certificate（Tag `90`）得到发卡行公钥，再验 Signed Static Application Data（Tag `93`，[emv_tags.yaml](上游原文/emvpt/emvpt/src/config/emv_tags.yaml) L379）签名 | `READ RECORD` 读出 `90`/`93`/`9F32`（Issuer Public Key Exponent）等；无专用签名命令 | 签名只覆盖**静态**卡片数据，不含当笔金额与随机数；伪造卡若能重放复制的静态签名数据仍可能通过纯 SDA（SAD 复制风险），因此高风控场景要求 DDA/CDA |
| DDA（动态数据认证） | 在 SDA 证书链基础上取 ICC Public Key，用卡内 ICC 私钥对 INTERNAL AUTHENTICATE 的 DDOL 数据（含终端随机数 `9F37`）签名，终端用公钥验签 | `INTERNAL AUTHENTICATE`（CLA `00`，INS `88`）；响应含 Signed Dynamic Application Data（`9F4B`，[emv_tags.yaml](上游原文/emvpt/emvpt/src/config/emv_tags.yaml) L422） | 证明卡持有 ICC 私钥且响应了本次随机挑战，但动态签名本身不绑定本次金额与交易授权决定；`processDynamicDataAuthentication` 见 [PaymentApplication.java](上游原文/emv-card-simulator/src/main/java/emvcardsimulator/PaymentApplication.java) L2064 |
| CDA（复合动态数据认证） | 把动态数据认证与交易密码学生成绑定：对交易数据哈希计算签名，随 GENERATE AC 一起返回（可在 1st 或 2nd GENERATE AC 完成） | `GENERATE AC`（INS `AE`）响应中的 Signed Dynamic Application Data（`9F4B`）；上游 `responseTemplateGenerateAcCda` 见 [PaymentApplication.java](上游原文/emv-card-simulator/src/main/java/emvcardsimulator/PaymentApplication.java) L159 | 终端需核对交易数据哈希（CDOL 数据 + 随机数）与签名一致；上游在注释中定义了 `TXN_CDA_PERFORMED`（L38 附近）与 `VERIFICATION_CDA_FIRST_GENERATE_AC` / `SECOND_GENERATE_AC` 验证状态位 |

上游终端侧验证函数与原文锚点：

1. **SDA 终端入口**：[emvpt `src/lib.rs`](上游原文/emvpt/emvpt/src/lib.rs) L4408 `handle_signed_static_application_data`。SDA 失败会记入 TVR 脱机数据认证失败位；卡侧对应风险位为 `RISK_SDA_FAILED`（[PaymentApplication.java](上游原文/emv-card-simulator/src/main/java/emvcardsimulator/PaymentApplication.java) L50 附近定义）。
2. **CDA/动态签名验证**：[emvpt `src/lib.rs`](上游原文/emvpt/emvpt/src/lib.rs) L4316 `pub fn validate_signed_dynamic_application_data(`；非接内核 3（Visa 类流程）另在 `kernel_3_oda_failure_outcome` 汇总 ODA 失败后的处理结果（同文件搜索结果锚点）。
3. **证书有效期与本地 CA 公钥信任库**：终端按 RID + Key Index 索引本地 CA 公钥（公开测试 CA 公钥文件见 [scheme_ca_public_keys_test.yaml](上游原文/emvpt/emvpt/src/config/scheme_ca_public_keys_test.yaml)），验证证书有效期、哈希算法标识、签名算法标识与剩余模数拼接。CA 公钥有效期与证书有效期是两层日期，不能只看卡面有效期。

### 2.3 ARQC / TC / AAC、ATC、IAD 与 ARPC 发卡行认证

- **三种密文决定动作**：卡在第 1 次 `GENERATE AC`（P1 参考控制参数低 7 位请求类型）返回的密文类型由 CID（Tag `9F27`）标识。[emvpt `src/lib.rs`](上游原文/emvpt/emvpt/src/lib.rs) L440–445 原文：
  - `ApplicationAuthenticationCryptogram = 0b0000_0000, // AAC, transaction declined`
  - `AuthorisationRequestCryptogram = 0b1000_0000, // ARQC, online authorisation requested`
  - `TransactionCertificate = 0b0100_0000, // TC, transaction approved`
  [emv-card-simulator](上游原文/emv-card-simulator/src/main/java/emvcardsimulator/PaymentApplication.java) 在 L27–29 同样定义 `CID_AAC=0x00`、`CID_TC=0x40`、`CID_ARQC=0x80`。CID 高两位之外的位携带加密信息（如 CVR 格式指示），解析时不能只做全字节相等判断。
- **密文计算输入与标签**：`9F26` 为 Application Cryptogram（[emv_tags.yaml](上游原文/emvpt/emvpt/src/config/emv_tags.yaml) L453），`9F36` 为 ATC 应用交易计数器（L439，单调递增 2 字节），`9F10` 为 Issuer Application Data（IAD，L463，含密文版本号/CVN 或密钥推导相关参数与发卡行自定义数据）。上游注释明确「Application Cryptogram generation: over CDOL related data (EMV Book 2, 8.1)」（[PaymentApplication.java](上游原文/emv-card-simulator/src/main/java/emvcardsimulator/PaymentApplication.java) L112），典型输入包括授权金额 `9F02`、其他金额 `9F03`、终端国家代码 `9F1A`、终端验证结果 `95`、交易货币代码 `5F2A`、交易日期 `9A`、交易类型 `9C`、不可预知数 `9F37`、终端类型 `9F35` 等 CDOL 集合，实际清单由卡内 CDOL（`8C` 第一次、`8D` 第二次）定义。
- **一次与二次 GENERATE AC 及 CDA 衔接**：`handle_1st_generate_ac` 在 [emvpt `src/lib.rs`](上游原文/emvpt/emvpt/src/lib.rs) L3307，`handle_2nd_generate_ac` 在 L3402。联机路径常见为：第 1 次 GENERATE AC 请求 `ARQC`（或离线超过限额/风控命中后终端请求强制联机）→ 终端发收单授权请求（携 `9F26`/`9F27`/`9F36`/`9F10` 等）→ 发卡行验 ARQC 并算 ARPC → 若发卡行以联机结果批准，终端做 EXTERNAL AUTHENTICATE 并（对 CDA 流程）或发卡行脚本要求触发第 2 次 GENERATE AC 取 `TC`。若卡返回的密文类型高于终端请求的密文等级（例如请求 TC 却回 ARQC），默认视为非标准，`ProtocolDeviations.accept_higher_cryptogram_type` 专门控制是否容忍（[lib.rs](上游原文/emvpt/emvpt/src/lib.rs) L962–963 注释：「EMV Book 3, 9.3 treats it as an ICC logic error」）。
- **卡内状态机锚点**：[PaymentApplication.java](上游原文/emv-card-simulator/src/main/java/emvcardsimulator/PaymentApplication.java) L941 在卡风控中决定 `goOnline ? CID_ARQC : CID_TC`；L1309–1310 在响应密文为 `CID_ARQC` 时将交易状态置为 `STATE_ARQC_ISSUED`（L34 常量），L1767 检查 `transactionState[OFFSET_STATE] != STATE_ARQC_ISSUED || transactionState[OFFSET_EXTERNAL_AUTHENTICATE_DONE] != 0` 以约束后续 EXTERNAL AUTHENTICATE。
- **ARPC 与发卡行认证**：ARPC（Authorization Response Cryptogram，承载于发卡行认证数据 Tag `91` Issuer Authentication Data，[emv_tags.yaml](上游原文/emvpt/emvpt/src/config/emv_tags.yaml) L552）证明发卡行系统持有与卡匹配的发卡行主密钥并对本次 ARQC/授权响应编码做了运算。上游支持 `ARPC_METHOD_1 = 0x01` 与 `ARPC_METHOD_2 = 0x02` 两种方法（[PaymentApplication.java](上游原文/emv-card-simulator/src/main/java/emvcardsimulator/PaymentApplication.java) L108–109 及常量区），若卡收到不支持的 `arpcMethod` 会在参数设置阶段拒绝。终端执行 `EXTERNAL AUTHENTICATE`（INS `82`）把 ARPC 送卡验证；未获卡支持却强制发送 EXTERNAL AUTHENTICATE 属于上游列出的非标准偏差 `external_authenticate_without_aip_support`（[lib.rs](上游原文/emvpt/emvpt/src/lib.rs) L964–966）。

### 2.4 发卡行脚本（Issuer Script）

- **报文载体与通道**：联机响应中发卡行脚本模板常用 Tag `71`（Issuer Script Template 1，单次长度受限）与 Tag `72`（Issuer Script Template 2），内层命令模板为 Tag `86`（Issuer Script Command）——这组标签不在 `emv_tags.yaml` 精简表内，按通用规范条目列出并标 `文档核对`，写解析规则时以现场收单 55 域 TLV 抓包核对。
- **安全报文与 MAC**：发卡行脚本不是明文指令，必须经安全报文保护完整性（及按命令要求保密性）。上游 [EmvApplet.java](上游原文/emv-card-simulator/src/main/java/emvcardsimulator/EmvApplet.java) L68 注释：`Post-issuance commands with secure messaging (EMV Book 3, 6.5), format 1 (CLA '8C') or format 2 (CLA '84')`；L258–263 检查 `CLA & 0x0C`：若等于 `0x08`（带安全报文指示但非 EMV 使用的无头认证形式）直接返回 `SW_SECURE_MESSAGING_NOT_SUPPORTED`。MAC 链初始值与链式推进见 [PaymentApplication.java](上游原文/emv-card-simulator/src/main/java/emvcardsimulator/PaymentApplication.java) L185 注释（`MAC chaining value of issuer script commands with secure messaging format 1 (EMV Book 2, 9.2.3.1)`）。
- **执行前提与状态限制**：[PaymentApplication.java `processScriptCommand`](上游原文/emv-card-simulator/src/main/java/emvcardsimulator/PaymentApplication.java)（L2304–2331）逐行体现真实约束：
  - 仅当交易状态为 `STATE_ARQC_ISSUED` 或 `STATE_COMPLETED` 才允许脚本命令，否则抛 `SW_CONDITIONS_NOT_SATISFIED`；
  - 必须已设置脚本安全报文 MAC 主密钥（`secureMessagingMacMasterKey`）；
  - 首次脚本事件设置 `TXN_SCRIPT_RECEIVED`、清零 `lastScriptCommandCount` 并复位 `RISK_SCRIPT_FAILED`；计数上限封顶在 15 条（`if (lastScriptCommandCount < (byte) 15)`）；
  - 按安全报文格式调用 `verifySecureMessagingFormat2` 或 `verifySecureMessagingFormat1` 验 MAC，通过后 `executeScriptCommand` 分发 `APPLICATION BLOCK`（`CMD_APPLICATION_BLOCK`，注释标 `EMV Book 3, 6.5.1`）、`APPLICATION UNBLOCK`（`EMV Book 3, 6.5.2`）、`CARD BLOCK`（`EMV Book 3, 6.5.3`）等命令；
  - 任何脚本异常设置 `RISK_SCRIPT_FAILED` 为真并上抛异常，注释说明「Script results of the latest transaction with scripts are reported in the CVR」。
- **安全含义**：Issuer Script 是发卡行跨网络修改卡片状态（挂失锁卡、应用解锁、PIN 状态复位或脚本参数更新）的正规远程通道。它能绕过本地持卡人 PIN 完成高危操作，因此防御方要审计的是「发卡行授权是否真实、安全报文密钥是否受保护、脚本失败率与异常时段发卡请求」，而不是在终端侧简单丢弃 `71`/`72`（盲目丢弃会导致应锁未锁或持卡人投诉）。

### 2.5 终端风险控制与错误决策

[emvpt `src/lib.rs`](上游原文/emvpt/emvpt/src/lib.rs) L5162 `handle_terminal_action_analysis` 对应 TAA（Terminal Action Analysis）：终端结合自身终端动作码 TAC-Denial（`9F0E`，见 [emv_tags.yaml](上游原文/emvpt/emvpt/src/config/emv_tags.yaml) 附近 `9F0D`/`9F0E`/`9F0F` 三个 IAC/TAC 结构）与卡侧 IAC-Denial/Default/Online（`9F0D`/`9F0E`/`9F0F`），把 TVR（`95`）、TSI（`9B`）与上下限金额（`9F1B` Terminal Floor Limit、累计脱机额度等）综合后决定请求 AAC、ARQC 或 TC。上游卡侧卡风险管理注释见 `Card risk management`（[PaymentApplication.java](上游原文/emv-card-simulator/src/main/java/emvcardsimulator/PaymentApplication.java) L206、L930）。当收单网络超时或终端无法联机时，卡与终端按各自风控决定降级、拒绝或用脱机限额放行，日志必须记录 `unable_to_go_online` 类分支，避免把正常弱网降级当成攻击。

## 3. PCI PTS、POS/ATM 固件与读卡器攻击面

### 3.1 PCI PTS 设备类别与评估边界

依据库内归档的 PCI SSC 官方页面快照 [PTS-POI.html](上游原文/PCI-SSC官方页面/PTS-POI.html)（`https://www.pcisecuritystandards.org/standards/pts-point-of-interaction-poi/`，取得 2026-12-24）原文：

- **保护对象**：`The PIN Transaction Security (PTS) Point of Interaction (POI) Standard offers security requirements for the characteristics and management of devices used to protect cardholder PINs (personal identification numbers), account data, and other sensitive payment card data at the point of interaction.`
- **设备类别**：原文列出六类——`PIN Entry Devices (PEDs)`、`Unattended Payment Terminals (UPT)`、`Non-PIN acceptance devices (Non-PEDs)`、`Encrypting PIN pads (EPPs)`（集成到 ATM 等主机）、`Secure Card Readers (SCRs)`（POS 安全部件）、以及 `Secure Card Reader-PINs (SCRPs)`（配 COTS 手机/平板使用的加密读卡器）。
- **评估机制**：`Independent PCI-Recognized Laboratories evaluate PTS POI devices against PTS POI security requirements. PCI SSC reviews evaluation reports, approves PTS POI devices, and provides a listing of approved devices.` 即「实验室评估 → PCI SSC 审查批准 → Approved PTS Devices 名录」。

落地核对要点（`文档核对`，具体 PTS 版本号以 PCI SSC 现行 Document Library 为准）：

1. 核对设备型号与序列号是否出现在 Approved PTS Devices 名录及其硬件/固件批准版本清单内；已过期或退役列表中的型号不等于立即禁止运行，但属于风险登记项。
2. 区分 PIN 域与账户数据域：EPP/ATM 加密 PIN 键盘和 SRED（Sensitive Data Encryption，敏感数据加密读卡器）在终端入口即加密 PIN/PAN，终端主控应用不应接触明文 PIN；源码中默认明文 PIN 测试块 `0000` 见 [PaymentApplication.java](上游原文/emv-card-simulator/src/main/java/emvcardsimulator/PaymentApplication.java) L531 注释（`Default PIN 0000 as plaintext PIN block (EMV Book 3, 6.5.12)`）——**此值只可用于测试卡仿真，严禁出现在生产配置**。测试终端源码也有 `censor_sensitive_fields` 打码开关（[terminalsimulator/src/main.rs](上游原文/emvpt/terminalsimulator/src/main.rs) L303、L383），生产日志必须开启等效脱敏。

### 3.2 POS/ATM 固件、读卡器与密钥装载风险

| 部位 | 典型风险形态 | 防御与只读核对方向（仅在自有设备与隔离维护窗口） |
| --- | --- | --- |
| 外置插卡口 / 非接读卡器 | 叠加式盗刷器（skimmer）、薄片内插读卡器（shimmer，针对芯片触点中间人转发）、非接中继天线与改装外壳 | 物理巡检核对封印与外壳缝隙、AT 安防告警日志（设备移除/开仓门事件，ATM XFS 传感器事件日志）；外接 USB 读卡器或异常 HID 设备接入日志（系统设备枚举事件）；不给出盗刷器制作或改装方法 |
| 密码键盘 PIN Pad / EPP | 键盘覆膜/伪键盘（PIN pad overlay）、PIN Pad 固件被替换、维修端口未加锁 | 设备自检与防拆开关（tamper）状态位、固件签名/哈希白名单核对；覆膜类攻击更多依赖物理巡检与交易视频/时序关联，单靠交易报文难发现 |
| POS/ATM 终端主控固件与应用 | 固件升级包签名校验被关闭、降级刷入带恶意模块的旧固件、维护后门账户或未授权远程维护通道 | 升级包签名校验配置与证书指纹只读核对、固件版本与批准基线差异比对、系统服务与计划任务只读核查、供应商远程维护 VPN/跳板会话日志审计 |
| 密钥装载与派生（MK/SK、TSM/RKL） | 初始密钥通过不可信渠道下发、远程密钥装载（RKL/TSM）证书或签名验证关闭、测试密钥遗留生产 | 密钥注入记录（双人操作审计、密钥分量分离登记）、生产配置禁用测试主密钥索引与 `ignore_certificate_expiry` 类开发开关；绝不读取或导出明文密钥分量 |
| 收单报文中继与降级 | 禁止 CDA 强制回落 SDA、屏蔽非接风控参数、伪造联机不可达以促成脱机批准 | 比对同终端同卡组织交易的 CVM 类型分布（`9F34` CVM Result）、AIP/TVR/CDA 占比突变、离线批准率与联机超时率基线（交易日志字段级核对，见第 5 节） |

## 4. 仿真终端复现边界（隔离靶场）

### 4.1 可用上游组件与拓扑

库内归档的两个上游均为面向测试的开源项目（Zlib License），组合使用可覆盖「终端内核 ↔ PC/SC 读卡器 ↔ 模拟卡片」闭环：

- **终端侧**：`mrautio/emvpt` 的 `emvpt` 内核库与 `terminalsimulator` CLI。终端 CLI 通过 PC/SC 建立共享模式连接（`ctx.connect(reader, ShareMode::Shared, Protocols::ANY)`，见 [main.rs](上游原文/emvpt/terminalsimulator/src/main.rs) L100 附近），默认读取 `config/settings.yaml`（L381），并支持 `--stop-after-connect`（仅连接卡片后退出，见 `stop_after_connect` 参数定义）。
- **卡片侧**：`mrautio/emv-card-simulator` 是 JavaCard 小程序，可部署到兼容的 JavaCard 测试卡/离线 JavaCard 模拟器（如基于 Java Card Reference Implementation 的模拟环境），通过 `ApduScript`（[ApduScript.java](上游原文/emv-card-simulator/lib/src/main/java/emvcardsimulator/api/ApduScript.java)，L17 说明 YAML 格式为 `req` 命令与 `res` 状态字十六进制对，`parse` 在 L91）完成个性化脚本下发；测试所需的 CA/ICC 密钥由使用者自行在隔离环境生成，上游仓库的示例 `.pem` 私钥本库未归档。

### 4.2 环境、输入、观察、判断依据与恢复

- **环境前提**：隔离工作站、专用测试 JavaCard 卡或纯软件 JavaCard 模拟器、PC/SC 服务（Linux `pcscd` / Windows Smart Card 服务）、Rust 稳定工具链（构建 `emvpt`/`terminalsimulator`）与 JDK/Gradle（构建 `emv-card-simulator`，具体最低版本以两仓库当时 `Cargo.toml`/`build.gradle` 为准，本次未复制构建文件，构建版本写卡时核对）。
- **输入数据**：仅使用合成 PAN（如文档保留测试 BIN 或自建非发行 BIN）、合成有效期、测试默认 PIN，使用终端自带的测试 CA 公钥表（[scheme_ca_public_keys_test.yaml](上游原文/emvpt/emvpt/src/config/scheme_ca_public_keys_test.yaml)）与本地自生成的测试发卡行密钥对。禁止导入真实银行卡、真实收单终端密钥或连接生产收单前置。
- **观察重点**：
  1. 正常 DDA 交易：`GPO → READ RECORD → INTERNAL AUTHENTICATE → GENERATE AC(TC/ARQC)` 的 APDU 顺序、`SW=9000` 比例与 TVR 对应位；
  2. 篡改测试：修改 `93`（Signed Static Application Data）一字节后观察 SDA 失败与 TVR bit、修改响应 CID（模拟 `accept_higher_cryptogram_type` 分支）观察内核 `IC logic error` 或自定义偏差分支；
  3. 过期证书测试：`ProtocolDeviations` 的默认行为本身就是最重要的复现边界——[lib.rs](上游原文/emvpt/emvpt/src/lib.rs) L957–979 注释写明 `Deviations are disabled by default, except ignoring certificate expiry so that test cards with expired certificates can be used`，`default_ignore_certificate_expiry()` 返回 `true`；**测试结束必须显式把 `ignore_certificate_expiry` 设为 `false` 再测生产合规路径**。
- **判断依据与影响边界**：脚本运行只作用于测试卡或模拟器内部对象（例如测试脚本 `APPLICATION BLOCK` 会把测试卡 `applicationBlocked` 置真，见 [PaymentApplication.java](上游原文/emv-card-simulator/src/main/java/emvcardsimulator/PaymentApplication.java) L2344–2347，卡阻后需按卡片约定重新个性化或恢复测试备份，非物理销毁）；所有测试抓包日志若含卡号须先开 `censor_sensitive_fields` 并确认脱敏结果再保存。
- **安全红线**：本库只提供上述复现边界与核对项，不提供对第三方 POS/ATM 的抓包劫持、密钥窃取、拒绝服务、改装固件刷入或真实银行卡克隆步骤。

## 5. 检测观测与核对清单

### 5.1 观测字段与信号清单

前提是收单日志/交易流水记录完整 EMV 数据元（常见在 ISO 8583 域 55 TLV 或收单平台结构化 JSON 字段中）且时间戳与设备编号（`41` Terminal ID / `42` Merchant ID）可关联；仅有交易成功/失败结果码时，下列多数细粒度指标无法直接计算，需先补字段采集。

| 观测面 | 信号与字段 | 异常判据（相对基线，非单一绝对阈值） | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- | --- |
| 离线数据认证 | Tag `95` TVR 脱机数据认证失败位、Tag `82` AIP（SDA/DDA/CDA 能力位）、日志字段 `oda_type`、`oda_result`、`icc_pubkey_cert_verify_result` | 同一商户/终端短时 SDA/DDA/CDA 失败率突升，或 CDA 能力终端突然出现大量纯 SDA 交易 | 终端 CA 公钥库未更新（卡组织轮换 CA 公钥或 RID/Index 变更窗口）会批量误伤正常卡；测试卡证书过期 | 写卡时核对 |
| 应用密文与状态 | Tag `9F27` CID（区分 `0x00` AAC / `0x40` TC / `0x80` ARQC 及加密位）、`9F26` AC 验签结果、`9F36` ATC | 发卡侧 ARQC 验签失败率突升；同一卡 ATC 回退或长时间不递增（按发卡主密钥分片核对）；非联机原因的高频 ARQC→TC 异常转换 | 持卡人连插多张卡失败重试、终端固件缺陷导致 ATC 计数异常；发卡系统密钥轮换窗口可能出现短时校验失败 | 写卡时核对 |
| 发卡行脚本 | Tag `91` 存在性、联机报文 `71`/`72` 下发记录、`script_result`、CVR `RISK_SCRIPT_FAILED`、卡片 `APPLICATION BLOCK` 计数 | 非业务批次时段大规模发卡行脚本下发、单卡短时间多次脚本失败、非挂失流程的批量 `CARD_BLOCK` | 发卡行统一批处理风险卡锁卡或月度参数下发会产生集中脚本流量，需与发卡行维护窗口白名单比对 | 写卡时核对 |
| PIN 与 CVM | CVM Result（`9F34`）、联机 PIN 验证错误码、SW `63Cx`（PIN 重试剩余次数）、离线 PIN 失败 TVR 位、PIN Pad tamper 事件 | 单终端同卡多次 `63C0` 后换卡再试（盗刷试探特征）、无 PIN 交易占比突然跃升、防拆告警触发后紧跟大额交易 | 持卡人忘记密码的正常重试分布较分散且金额正常；防拆告警可能由搬运设备触发 | 键盘输入捕获方向可对照 `T1056.001`（Input Capture: Keylogging，仅作映射参考，写卡时核对具体 POS 子类） |
| 终端资产与固件 | Approved PTS 型号/固件版本、固件包签名验证结果、USB/外设枚举日志、终端远程维护会话日志 | 未在基线清单的固件版本上线、签名验证被关闭的配置变更、非维护窗口的远程会话与异常 USB HID 设备接入 | 厂商灰度升级与已审批的紧急补丁窗口会产生短时版本漂移，须与变更单号关联 | 写卡时核对 |

### 5.2 现场核对清单（勾选式）

- [ ] 收单与发卡日志是否完整保留 Tag `82`、`95`、`9A`、`9B`、`9C`、`9F02`、`9F26`、`9F27`、`9F33`、`9F34`、`9F36`、`9F10`、`9F1A` 及失败原因码（字段名映射按现场日志 schema 核对）？
- [ ] 敏感字段脱敏是否在日志写入前生效（PAN 掩码、不记录明文 PIN、密钥材料与 `91` 全量内容按最小化策略处理）？
- [ ] 终端固件版本、密钥装载方式（RKL 证书指纹/CA）与 PCI PTS 批准型号清单是否有季度对账？
- [ ] `ProtocolDeviations` 或厂商「测试模式/忽略证书过期/允许降级」开关是否有上线前自动配置审计拦截？

## 6. 来源与许可

- **来源 1**：`mrautio/emvpt`，<https://github.com/mrautio/emvpt>，固定提交 `74e3442e3b82b2bc92a25fce73ea937a81d92fd5`，库内归档见 [上游原文/emvpt/](上游原文/emvpt/)（[lib.rs](上游原文/emvpt/emvpt/src/lib.rs)、[emv_tags.yaml](上游原文/emvpt/emvpt/src/config/emv_tags.yaml)、[scheme_ca_public_keys_test.yaml](上游原文/emvpt/emvpt/src/config/scheme_ca_public_keys_test.yaml)、[main.rs](上游原文/emvpt/terminalsimulator/src/main.rs)）；取得 2026-12-24；许可 Zlib License（原样保留于 [LICENSE](上游原文/emvpt/LICENSE)）；校验清单见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- **来源 2**：`mrautio/emv-card-simulator`，<https://github.com/mrautio/emv-card-simulator>，固定提交 `ab8b1278a3bc83412065b73656ed7f0a988ca753`，库内归档见 [上游原文/emv-card-simulator/](上游原文/emv-card-simulator/)（[PaymentApplication.java](上游原文/emv-card-simulator/src/main/java/emvcardsimulator/PaymentApplication.java)、[EmvApplet.java](上游原文/emv-card-simulator/src/main/java/emvcardsimulator/EmvApplet.java)、[EmvTag.java](上游原文/emv-card-simulator/src/main/java/emvcardsimulator/EmvTag.java)、[ApduScript.java](上游原文/emv-card-simulator/lib/src/main/java/emvcardsimulator/api/ApduScript.java)）；取得 2026-12-24；许可 Zlib License（[LICENSE](上游原文/emv-card-simulator/LICENSE)）。
- **来源 3（官方网页快照）**：PCI SSC `PTS Point of Interaction (POI)` 官方介绍页（<https://www.pcisecuritystandards.org/standards/pts-point-of-interaction-poi/>），库内 [PTS-POI.html](上游原文/PCI-SSC官方页面/PTS-POI.html)；EMVCo `EMV Contact Chip` 官方介绍页（<https://www.emvco.com/emv-technologies/emv-contact-chip/>），库内 [EMV-Contact-Chip.html](上游原文/EMVCo官方页面/EMV-Contact-Chip.html)；均于 2026-12-24 取得。网页版权归原机构所有，仅作长期离线只读核对归档，不并入 MIT，不再作商业再分发。
- **独立归档声明**：上述上游与网页许可均非 MIT，**独立归档，不并入自写 MIT 内容**。上游与网页中示例密钥、测试卡参数属上游公开测试材料；本目录未复制任何私钥 PEM 文件。
- **适用条件与证据状态**：适用于理解 EMV L2 交易密码学、终端风控、Issuer Script 与 POS/ATM 防御观测；主文档机制拆解标为 `静态摘录`（基于上述固定提交源码与归档官方页面），涉及 Book 4 分册名称细节、具体 PTS 版次条款号与未在 `emv_tags.yaml` 收录标签（如 `71`/`72`）的条目标为 `文档核对`，落地规则前须按现场设备版次核对。
- **本库补写部分**：章节组织、映射表、风险边界归纳、仿真边界说明与检测核对清单为本项目补写，采用 MIT。
