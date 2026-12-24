# 上游原文归档说明：SWIFT 与 ISO 20022

本目录保存 [报文安全.md](../报文安全.md) 与 [拆解注释/MX验签配置注释.md](../拆解注释/MX验签配置注释.md) 引用与核对的开源样例、XSD 与许可原件，按原字节复制，未做翻译、注释或改写。取得时间统一为 **2026-12-24**，仅作静态阅读与离线文档核对。

- 版权与分发边界：`moov-io/iso20022` 为 Apache-2.0，`svapnil/iso20022.js` 为 MIT；第三方原文**独立归档，不并入自写 MIT 内容**，保留原版权头与许可文本。
- 证据状态：`静态摘录`（未接入真实 SWIFTNet、RMA 或 MX 验签网关）。

## 来源 URL、固定版本与许可

| 子目录 | 上游项目与 URL | 固定分支与提交 commit | 许可与许可文件 | 源文件数（不含许可/说明） |
| --- | --- | --- | --- | --- |
| `moov-iso20022/` | moov-io/iso20022，<https://github.com/moov-io/iso20022> | 分支 `master`，commit `05aa282eb151466fd6b80c431e1cf9b2fada9cdd` | Apache-2.0（`LICENSE`） | 5 |
| `iso20022js/` | svapnil/iso20022.js，<https://github.com/svapnil/iso20022.js> | 分支 `main`，commit `68ce4fb04694345c4b22d2bd11f3130b6882a873` | MIT（`LICENSE`） | 5 |

## 各文件说明与对应主文档小节

| 归档相对路径 | 原仓库路径 | 选取内容与关键定义 | 对应主文档小节 |
| --- | --- | --- | --- |
| `moov-iso20022/docs/messages.md` | `docs/messages.md` | ISO 20022 消息命名格式（L1–5）与业务域表（L8–46，含 `pain*`、`pacs*`、`camt*`、`head`） | 2 |
| `moov-iso20022/README.md` | `README.md` | ISO 20022 定义与支持的 XML/JSON 结构（L30–32、L58–75）；仓库已弃用并转向定向仓库的说明 | 2、3 |
| `moov-iso20022/docs/specifications/payments_clearing_and_settlement_10/pacs.008.001.09.xsd` | 同名路径 | `pacs.008` 金融机构贷记转账 XSD 结构样例 | 2 |
| `moov-iso20022/test/testdata/valid_pacs_v11.xml` | `test/testdata/valid_pacs_v11.xml` | `pacs.002.001.11` 最小 XML 样例，含 `GrpHdr/MsgId`、`CreDtTm`；无签名元素 | 2、3 |
| `moov-iso20022/test/testdata/valid_pain_v11.xml` | `test/testdata/valid_pain_v11.xml` | `pain.002.001.11` XML 样例，含 `OrgnlGrpInfAndSts/OrgnlMsgId`；无签名元素 | 2、3 |
| `iso20022js/schemas/pain/pain.001.001.12.xsd` | `schemas/pain/pain.001.001.12.xsd` | `pain.001` 支付发起 XSD | 2 |
| `iso20022js/schemas/camt/camt.053.001.12.xsd` | `schemas/camt/camt.053.001.12.xsd` | `camt.053` 对账报告 XSD | 2 |
| `iso20022js/src/pain/001/swift-credit-payment-initiation.ts` | `src/pain/001/swift-credit-payment-initiation.ts` | SWIFT 贷记发起类（L41–80），`messageId`、`paymentInformationId` 生成与字段定义 | 2 |
| `iso20022js/examples/swift-credit-transfer.ts` | `examples/swift-credit-transfer.ts` | 上游原样示例（L3–59，含虚构机构与账号示例值，仅作阅读，不作真实路由） | 2 |
| `*/LICENSE`、`*/README.md` | 对应根目录 | 许可全文与项目说明 | 来源与许可 |

## 未取得的上游原文与如实说明

- **SWIFT FIN/InterAct 规范、MT 块结构、CSP/CSCF 与 RMA 官方文档**：上游原文未取得（官方站点 <https://www.swift.com/standards/customer-security-programme> 等在抓取时返回 `403`，属会员/许可限制）；未伪造 Commit、许可或控制项编号。主文档仅给出概念定位，具体条款与算法套件须写卡时按机构持有的现行文档核对。
- **ISO 20022 标准正文与 Business Application Header XSD**：ISO 标准为付费内容，本次仅归档开源仓库内的 XSD 与最小样例；命名空间与命名规则按 `docs/messages.md` 静态核对。

## 排除范围与校验

- 排除了 `moov-iso20022` 的大量其余 XSD/PDF 与 `iso20022js` 的构建配置、运行时依赖与测试；未复制二进制、vendor 或超过 5 MB 的单个文件；归档中含虚构账号/地址的 `examples/swift-credit-transfer.ts` 为上游原样示例，未被改写为真实值。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件的 SHA-256（含本 `README.md` 与许可文件），每行 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
