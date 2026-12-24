# 上游原文归档说明：IoMT 与合规

本目录保存 [医疗设备风险.md](../医疗设备风险.md) 与 [命令卡/IoMT只读核查.md](../命令卡/IoMT只读核查.md) 核对所用的官方公开页面原件，按原字节复制，未做翻译、注释或改写。取得时间统一为 **2026-12-24**，仅作静态阅读与离线文档核对。

- 版权与分发边界：FDA 页面为美国联邦政府官方公开信息，归档仅作条款与表述核对，**不并入自写 MIT 内容**；页面设计、商标与外链资源的权利归各自权利人。
- 证据状态：`文档核对`（未连接任何真实医疗设备或临床网）。

## 来源 URL、版本与抓取方式

| 归档相对路径 | 原始 URL | 版本/日期 | 抓取方式与许可说明 |
| --- | --- | --- | --- |
| `文档/FDA-cybersecurity-QMS-premarket-2026.html` | <https://www.fda.gov/regulatory-information/search-fda-guidance-documents/cybersecurity-medical-devices-quality-system-considerations-and-content-premarket-submissions> | *Cybersecurity in Medical Devices: Quality Management System Considerations and Content of Premarket Submissions*，2026-02（Docket `FDA-2021-D-1158`，Content current as of 02/03/2026）；抓取 2026-12-24 | `curl -k -sS -L` 取回官方 HTML；本机代理根证书不受信任导致默认 TLS 校验失败，来源以官方 `.gov` 域名与页面标识为准；页面为美国联邦政府公开信息 |

## 未取得的上游标准与如实说明

- **IEC 80001-1 / IEC 80001-2-2**：标准正文为付费内容，未归档；抓取 IEC 官网系列页返回 `202`（空正文），Webstore 检索页返回 `404`。主文档仅按公开名称与适用范围作框架性说明，条款号写卡时以现行付费标准核对。
- **UL 2900**：标准正文为付费内容，未归档；尝试的 UL 官方页面返回 `404`。主文档仅作产品级安全测试口径说明，测试项编号写卡时核对。
- **FDA 指南 PDF 全文**：本次仅归档官方指南页面 HTML（含摘要、适用范围、版本与取代关系），未下载 PDF 正文；具体上市前文档清单以 FDA 官方 PDF 为准。

## 校验

- `SHA256SUMS.txt` 记录本目录除自身外全部文件的 SHA-256（含本 `README.md`），每行 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
