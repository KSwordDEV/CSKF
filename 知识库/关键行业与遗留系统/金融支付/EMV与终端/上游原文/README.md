# EMV 与 POS/ATM 专题：上游原文归档说明

取得日期：2026-12-24。本目录保存 R-DEEP-174 选定的 EMV 终端内核（Rust）、JavaCard EMV 卡模拟器（Java）源码选段与许可证，以及 EMVCo、PCI SSC 官方公开网页快照，供离线核对机制与条款出处。所有 Git 来源均以 `git clone --depth 1` 拉取后按固定提交原样复制，未改写文件字节；单文件均小于 5 MB。

各上游许可均非本项目自写 MIT（Zlib License 与官方网页版权条款），按「独立归档，不并入自写 MIT 内容」处理；保留各自 `LICENSE` 文件与网页版权信息。校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源总表

| 归档目录 | 上游项目与固定版本 | 许可依据 | 归档文件数（不含本说明与清单） |
| --- | --- | --- | --- |
| `emvpt/` | [mrautio/emvpt](https://github.com/mrautio/emvpt)，提交 `74e3442e3b82b2bc92a25fce73ea937a81d92fd5`（默认分支 `master` 浅克隆 HEAD） | Zlib License（[LICENSE](emvpt/LICENSE)，Copyright (c) 2020 Mika Rautio）；独立归档，不并入自写 MIT 内容 | 5 |
| `emv-card-simulator/` | [mrautio/emv-card-simulator](https://github.com/mrautio/emv-card-simulator)，提交 `ab8b1278a3bc83412065b73656ed7f0a988ca753`（默认分支 `master` 浅克隆 HEAD） | Zlib License（[LICENSE](emv-card-simulator/LICENSE)，Copyright (c) 2020 Mika Rautio）；独立归档，不并入自写 MIT 内容 | 5 |
| `PCI-SSC官方页面/` | [PCI SSC PIN Transaction Security (POI)](https://www.pcisecuritystandards.org/standards/pts-point-of-interaction-poi/)，`Invoke-WebRequest` 抓取原始 HTML | 网页正文版权归 PCI Security Standards Council 所有；仅作离线只读核对快照；独立归档，不并入自写 MIT 内容 | 1 |
| `EMVCo官方页面/` | [EMVCo Contact Chip](https://www.emvco.com/emv-technologies/emv-contact-chip/)，`Invoke-WebRequest` 抓取原始 HTML | 网页正文与 EMV 商标归 EMVCo, LLC 所有；仅作离线只读核对快照；独立归档，不并入自写 MIT 内容 | 1 |

## 文件说明与选取理由

### emvpt（4 个内容文件 + LICENSE）

- [emvpt/src/lib.rs](emvpt/emvpt/src/lib.rs)：终端 EMV L2 内核主体（约 30 万字节单文件）。含 `CryptogramType`（L439 起，AAC/ARQC/TC 位定义）、`ProtocolDeviations`（L957–993，非标准测试偏差开关，默认 `ignore_certificate_expiry = true`）、`handle_1st_generate_ac`（L3307）、`handle_2nd_generate_ac`（L3402）、`validate_signed_dynamic_application_data`（L4316）、`handle_signed_static_application_data`（L4408）、`handle_terminal_action_analysis`（L5162）。
- [emvpt/src/config/emv_tags.yaml](emvpt/emvpt/src/config/emv_tags.yaml)：BER-TLV 标签名称与格式表，含 `82`（L55，AIP）、`90`（L83，Issuer Public Key Certificate）、`95`（L97，TVR）、`9F26`（L453，Application Cryptogram）、`9F27`（L432，CID）、`9F36`（L439，ATC）、`9F10`（L463，IAD）、`93`（L379，Signed Static Application Data）、`9F4B`（L422，Signed Dynamic Application Data）、`9F49`（DDOL）等。
- [emvpt/src/config/scheme_ca_public_keys_test.yaml](emvpt/emvpt/src/config/scheme_ca_public_keys_test.yaml)：卡组织测试环境 CA 公钥参数（公开公钥与 RID/Index，不含任何私钥），用于说明终端本地信任库按 RID+Index 选 CA 公钥的机制。
- [terminalsimulator/src/main.rs](emvpt/terminalsimulator/src/main.rs)：基于 PC/SC（`ctx.connect(reader, ShareMode::Shared, Protocols::ANY)`，L100 起）的读卡器命令行终端模拟器，默认加载 `config/settings.yaml`（L381），支持 `censor_sensitive_fields` 敏感字段打码（L303、L374–383）。
- [LICENSE](emvpt/LICENSE)：Zlib License 全文。

### emv-card-simulator（4 个内容文件 + LICENSE）

- [src/main/java/emvcardsimulator/PaymentApplication.java](emv-card-simulator/src/main/java/emvcardsimulator/PaymentApplication.java)：JavaCard 支付应用。含 CID 常量（`CID_AAC=0x00`、`CID_TC=0x40`、`CID_ARQC=0x80`，L27–29 附近）、CVR 风险位（`RISK_SDA_FAILED`、`RISK_DDA_FAILED`、`RISK_SCRIPT_FAILED`）、ARPC 方法（L108–109，`ARPC_METHOD_1=0x01`、`ARPC_METHOD_2=0x02`）、`processGenerateAc`（L1194）、`processGetData`（L1787）、`processGetProcessingOptions`（L1818）、`processDynamicDataAuthentication`（L2064）、`processVerifyPin`（L2117）、`processScriptCommand`（L2304–2331，Issuer Script 安全报文 MAC 校验与状态约束）、`processPutData`（L2401）。
- [src/main/java/emvcardsimulator/EmvApplet.java](emv-card-simulator/src/main/java/emvcardsimulator/EmvApplet.java)：JavaCard applet APDU 入口与安全报文检查。含安全报文格式 1/2 识别（L68、L258–276）、DF Name SELECT 检查（L518，`EMV Book 1, 11.3` 注释）、非支持 INS 返回 `SW_INS_NOT_SUPPORTED`。
- [src/main/java/emvcardsimulator/EmvTag.java](emv-card-simulator/src/main/java/emvcardsimulator/EmvTag.java)：卡侧 EMV 标签与构造模板常量定义。
- [lib/src/main/java/emvcardsimulator/api/ApduScript.java](emv-card-simulator/lib/src/main/java/emvcardsimulator/api/ApduScript.java)：YAML 格式 APDU 脚本（`req`/`res` 十六进制状态字配对）解析器（`parse` 在 L91），用于卡片个性化与仿真脚本编排核对。
- [LICENSE](emv-card-simulator/LICENSE)：Zlib License 全文。

### 官方网页快照

- [PCI-SSC官方页面/PTS-POI.html](PCI-SSC官方页面/PTS-POI.html)：原始 URL `https://www.pcisecuritystandards.org/standards/pts-point-of-interaction-poi/`，抓取日期 2026-12-24，HTTP 200。正文列出 PTS POI 设备类别（PEDs、UPT、Non-PEDs、EPPs、SCRs、SCRPs）、适用对象（POS 与 ATM 厂商）及经 PCI 认可实验室评估、PCI SSC 审批的 Approved PTS Devices 流程。
- [EMVCo官方页面/EMV-Contact-Chip.html](EMVCo官方页面/EMV-Contact-Chip.html)：原始 URL `https://www.emvco.com/emv-technologies/emv-contact-chip/`，抓取日期 2026-12-24，HTTP 200。正文说明 EMV Contact Chip 定义、Level 1/Level 2 测试与 Approvals/Evaluations 链接、规范与公告列表入口。

## 未取得的材料与排除范围

- **EMV Book 1–4 规范全文 PDF**：EMVCo 的完整规范文本通过 EMVCo 官网规范检索/许可流程提供（页面中部分规范条目标注 `Accessible to subscriber`，部分公告为 `Public Access`），不在本目录复制 PDF 全文；机制条款号通过上游实现源码注释中明确标注的 `EMV Book 1/2/3` 小节号与 EMVCo 公开页面交叉核对。
- **PCI PTS POI 完整标准文本**：PCI SSC 标准 PDF 需经其 Document Library 下载与条款流程，本目录只归档公开介绍页 HTML，不声称持有标准全文。
- 上游仓库中的测试/配置用私钥 PEM 文件（如 `config/*_private_key.pem`）、`gradle-wrapper.jar`、Docker/CI 配置、整仓测试夹具均未复制；无私钥、无真实持卡人数据、无真实卡号。
