# 上游原文：Evilginx 3.0 源码、MITRE ATT&CK 技术定义与 Azure Sentinel AiTM 检测规则

本目录保存与“反向代理钓鱼与 AiTM”专题直接相关的三个公开来源的选定文件。除 `attack-stix-data/enterprise-attack-aitm-excerpt.json` 为注明方法的过滤摘录外，其余文件均为上游文件原样副本，未改写、未翻译。取得日期 2026-12-20。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源

| 子目录 | 上游 | 固定提交 | 许可 | 选取文件 |
| --- | --- | --- | --- | --- |
| `evilginx2/` | <https://github.com/kgretzky/evilginx2> | `4c0988a1d9db4d172a185e979a38bfd0efdb5830` | BSD-3 风格许可（`LICENSE` 原文保留，Copyright (c) 2018-2023 作者；第三条写 “Google Inc.”，照录） | `LICENSE`、`README.md`（Evilginx 3.0 说明）、`main.go`（启动与装配流程）、`core/phishlet.go`（phishlet 结构与加载校验）、`core/http_proxy.go`（请求/响应代理主链）、`core/session.go`（会话与令牌容器）、`phishlets/example.yaml`（示例配置） |
| `attack-stix-data/` | <https://github.com/mitre-attack/attack-stix-data> | `a8db2f52eb933c9c99060c123e088b3326d3a607`（提交日期 2026-11-05） | MITRE ATT&CK 使用许可（`LICENSE.txt` 原文保留，要求复制版权声明与许可） | `LICENSE.txt`、`README.md`、`enterprise-attack-aitm-excerpt.json`（过滤摘录：T1557 及子技术、T1539、T1550.004、T1566、T1566.002、T1111、T1621、T1556.006、T1078.004，共 13 个 attack-pattern 对象） |
| `azure-sentinel/` | <https://github.com/Azure/Azure-Sentinel> | `718b23c60cbe96675d1d7fb5272dc51f36c06474` | MIT License（`LICENSE` 原文保留，Copyright (c) Microsoft Corporation） | `LICENSE`、`README.md`、4 个 AiTM/钓鱼相关查询与检测规则 YAML（见下表） |

### azure-sentinel 文件对照

上游文件名含空格，归档时把空格改为 `.` 或直接命名，内容未改。

| 归档文件 | 上游路径 | 要点 |
| --- | --- | --- |
| `AnomalousTokenIssuanceAfterAiTM.hunting.yaml` | `Hunting Queries/MultipleDataSources/AnomalousTokenIssuanceAfterAiTM.yaml` | 查询 id `2a2c676e-885f-43d9-90cb-2c035772e31c`，作者 descambiado；同一用户交互式登录后 10 分钟内出现不同 IP 且不同 ASN 的非交互式登录（T1539、T1550） |
| `PossibleAiTMPhishingAttemptAgainstAAD.analytic-rule.yaml` | `Solutions/SecurityThreatEssentialSolution/Analytic Rules/PossibleAiTMPhishingAttemptAgainstAAD.yaml` | 规则 id `16daa67c-b137-48dc-8eb7-76598a44791a`，version 1.0.4；Entra ID 高危成功登录前 10 分钟内，`_Im_WebSession` 中有指向同一登录 IP 的成功网络连接（T1078.004、T1557、T1111） |
| `PossibleAiTMPhishingAttemptAgainstAAD.xdr-detection.yaml` | `Solutions/SecurityThreatEssentialSolution/XDR Detections/PossibleAiTMPhishingAttemptAgainstAAD.yaml` | 由上一规则转换的 Defender XDR 自定义检测，version 3.2.2；内含源规则 id、版本与 querySha256 追溯信息 |
| `PhishinglinkExecutionObserved.yaml` | `Detections/MultipleDataSources/PhishinglinkExecutionObserved.yaml` | 规则 id `2fed0668-6d43-4c78-87e6-510f96f12145`；Office ATP 告警（含 “Suspicious network connection to AitM phishing site”）与未阻断的三方防火墙/代理日志按用户和 URL 关联（T1566） |

## 未保存的文件

- evilginx2 仓库：`vendor/` 依赖树、`media/` 图片、`.git`，以及未直接用于本专题机制分析的其余 `core/*.go` 与 `database/*.go` 文件。原因：依赖与图片体积大且不是机制分析对象；机制相关的入口、phishlet、代理与会话代码已全部保存。
- attack-stix-data 仓库：`enterprise-attack/enterprise-attack.json`（55,277,605 字节，超过 5 MB 限制）、各历史版本 JSON、mobile-attack 与 ics-attack、`index.json`、`.git`。只保存从中过滤出的 AiTM 相关 attack-pattern 摘录。
- Azure-Sentinel 仓库：其余检测、工作簿、连接器、`.git`，以及上游仓库内同名规则在其他产品目录下的副本。只保存 4 个与本专题直接相关的 YAML。

## 取得与校验

- 取得方式：三个仓库均通过 `git clone --depth 1`（attack-stix-data 与 Azure-Sentinel 为 `--filter=blob:none --no-checkout` 后按路径 `git show HEAD:<path>` 取出）获得，提交号由 `git rev-parse HEAD` 记录，未携带 Git 历史。
- `SHA256SUMS.txt` 使用 `sha256sum` 兼容格式，路径相对本目录；在本目录执行 `sha256sum -c SHA256SUMS.txt` 全部返回 `OK`（17 个文件，含本目录 `README.md`）。
- 体量：`SHA256SUMS.txt` 所列 17 个文件合计约 219 KB（不含 `SHA256SUMS.txt` 自身），单文件最大 `evilginx2/core/http_proxy.go`（61,945 字节），均小于 5 MB。
- 状态：仅静态保存与阅读，未编译 Evilginx、未运行其 DNS/HTTP 服务、未执行任何查询或检测规则。

### ATT&CK 摘录的确定性方法

从 `enterprise-attack/enterprise-attack.json`（SHA-256 `539a843a7b53ed9749740b2123dddae3726b1a4831841c32aca740b011b910b5`，STIX bundle id `bundle--334dd54f-ac9f-4990-9d9e-e51ecfff5430`）的 `objects[]` 中，保留 `type == "attack-pattern"` 且任一 `external_references[].external_id`（`source_name == "mitre-attack"`）属于以下列表的对象：T1557、T1557.001、T1557.002、T1557.003、T1557.004、T1539、T1550.004、T1566、T1566.002、T1111、T1621、T1556.006、T1078.004。对象本体不改动，按上述列表顺序输出，仅在顶层加 `x_excerpt` 说明包装。该文件不是完整 STIX bundle，不能直接导入 ATT&CK Workbench 当作发布集合使用。

## 与库内文章的对应

| 上游文件 | 库内文章 |
| --- | --- |
| `evilginx2/main.go`、`core/phishlet.go` | [../机制与源码拆解.md](../机制与源码拆解.md)、[../拆解注释/01-phishlet-加载与令牌定义注释.md](../拆解注释/01-phishlet-加载与令牌定义注释.md) |
| `evilginx2/core/http_proxy.go` | [../拆解注释/02-http_proxy-请求链注释.md](../拆解注释/02-http_proxy-请求链注释.md)、[../拆解注释/03-http_proxy-响应链与会话注释.md](../拆解注释/03-http_proxy-响应链与会话注释.md) |
| `evilginx2/core/session.go`、`phishlets/example.yaml` | [../拆解注释/03-http_proxy-响应链与会话注释.md](../拆解注释/03-http_proxy-响应链与会话注释.md) |
| `attack-stix-data/enterprise-attack-aitm-excerpt.json` | [../检测映射.md](../检测映射.md) 技术编号对照 |
| `azure-sentinel/*.yaml` | [../检测映射.md](../检测映射.md) 来源报告部分 |

## 许可

- evilginx2：BSD-3 风格许可，见 [evilginx2/LICENSE](evilginx2/LICENSE)；上游 README 写 “released under BSD-3 license”。
- attack-stix-data：MITRE ATT&CK 许可，见 [attack-stix-data/LICENSE.txt](attack-stix-data/LICENSE.txt)，须随副本保留 “© 2026 The MITRE Corporation. This work is reproduced and distributed with the permission of The MITRE Corporation.”。
- azure-sentinel：MIT License，见 [azure-sentinel/LICENSE](azure-sentinel/LICENSE)。

版本：evilginx2 `4c0988a1d9db4d172a185e979a38bfd0efdb5830`；attack-stix-data `a8db2f52eb933c9c99060c123e088b3326d3a607`；Azure-Sentinel `718b23c60cbe96675d1d7fb5272dc51f36c06474`。取得日期 2026-12-20。