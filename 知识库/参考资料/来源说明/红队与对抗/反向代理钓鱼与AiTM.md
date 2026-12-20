# Evilginx 3.0、MITRE ATT&CK 与 Azure Sentinel AiTM 检测规则

本说明对应专题 [反向代理钓鱼与 AiTM](../../../../知识库/红队与对抗/初始访问与多阶段利用/反向代理钓鱼与AiTM/README.md)，记录该专题归档的上游来源、固定提交、许可依据、选取与排除范围、取得方式与校验，以及已知缺口。取得日期均为 2026-12-20。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/kgretzky/evilginx2> | Kuba Gretzky（@kgretzky） | `4c0988a1d9db4d172a185e979a38bfd0efdb5830` | BSD-3 风格许可，`LICENSE` 原文已保留；第三条含 “Google Inc.” 字样，照录 | [上游原文/evilginx2](../../../../知识库/红队与对抗/初始访问与多阶段利用/反向代理钓鱼与AiTM/上游原文/evilginx2/) | `LICENSE`、`README.md`、`main.go`、`core/phishlet.go`、`core/http_proxy.go`、`core/session.go`、`phishlets/example.yaml` |
| <https://github.com/mitre-attack/attack-stix-data> | The MITRE Corporation | `a8db2f52eb933c9c99060c123e088b3326d3a607`（提交日期 2026-11-05） | MITRE ATT&CK 使用许可，`LICENSE.txt` 原文已保留 | [上游原文/attack-stix-data](../../../../知识库/红队与对抗/初始访问与多阶段利用/反向代理钓鱼与AiTM/上游原文/attack-stix-data/) | `LICENSE.txt`、`README.md`、`enterprise-attack-aitm-excerpt.json`（过滤摘录，非完整 STIX bundle） |
| <https://github.com/Azure/Azure-Sentinel> | Microsoft Corporation | `718b23c60cbe96675d1d7fb5272dc51f36c06474` | MIT License，`LICENSE` 原文已保留 | [上游原文/azure-sentinel](../../../../知识库/红队与对抗/初始访问与多阶段利用/反向代理钓鱼与AiTM/上游原文/azure-sentinel/) | `LICENSE`、`README.md` 与 4 个 AiTM/钓鱼相关规则 YAML（见专题 [上游原文/README.md](../../../../知识库/红队与对抗/初始访问与多阶段利用/反向代理钓鱼与AiTM/上游原文/README.md)） |

说明：

- evilginx2 的 `LICENSE` 为标准三条款 BSD 文本但第三条写有 “Google Inc.”，与项目作者不一致；本库不改动许可文本，照实归档并在此标注。
- attack-stix-data 仓库未整体复制：其 `enterprise-attack/enterprise-attack.json` 为 55,277,605 字节，超过单文件 5 MB 上限。归档的 `enterprise-attack-aitm-excerpt.json` 是按确定规则从该文件 `objects[]` 中过滤出的 13 个 `attack-pattern` 对象（T1557 及子技术、T1539、T1550.004、T1566、T1566.002、T1111、T1621、T1556.006、T1078.004），对象本体未改，仅在顶层加 `x_excerpt` 说明包装；上游文件 SHA-256 与过滤方法见该文件及专题 `上游原文/README.md`。
- Azure/Azure-Sentinel 仅保存与 AI TM/钓鱼检测直接相关的 4 个 YAML；上游文件名中的空格在归档时被替换，内容未改。
- 未发现需要“仅登记、不复制正文”的许可不明来源；微软安全博客等文章未归档正文，仅在专题正文与检测映射中作为公开研究背景引用（未复制其正文）。

## 二、未归档或仅引用的事项

| 事项 | 处理 | 原因 |
| --- | --- | --- |
| evilginx2 `vendor/`、`media/`、其余 `core/*.go`、`database/*.go`、`.git` | 未保存 | 依赖与图片体积大，非本专题机制分析对象；入口、phishlet、HTTP 代理与会话代码已保存 |
| attack-stix-data 其他历史版本与 mobile/ics 数据 | 未保存 | 超出范围且体积大 |
| Azure-Sentinel 其他规则、连接器、工作簿 | 未保存 | 非本专题直接相关 |
| Microsoft 安全博客《From cookie theft to BEC》等公开文章 | 仅登记链接、未复制正文 | 博客页面未附可再分发许可，正文版权归 Microsoft；需要时请访问原文 <https://www.microsoft.com/security/blog/2022/07/12/from-cookie-theft-to-bec-attackers-use-aitm-phishing-sites-as-entry-point-to-further-financial-fraud/> |

## 三、取得方式与校验

- 取得方式：三个仓库均以 `git clone --depth 1` 或 `git clone --filter=blob:none --no-checkout` 取得工作副本，提交号由 `git rev-parse HEAD` 记录，未携带 Git 历史。取得日期 2026-12-20。
- 校验：在专题 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`，17 个文件（含 `README.md` 与 `SHA256SUMS.txt` 本身）全部 `OK`。
- 体量：`SHA256SUMS.txt` 所列 17 个文件合计 约 219 KB（不含 `SHA256SUMS.txt` 自身），单文件最大 `evilginx2/core/http_proxy.go`（61,945 字节），均小于 5 MB；未保存二进制文件。
- 临时克隆目录已删除；构建过程记录见 `work/红队深水区-批次2/反向代理钓鱼与AiTM/handoff.md`。

## 四、未执行声明

本专题全部内容为静态阅读、源码文本分析、规则文本审阅与 SHA-256 校验。没有编译或运行 Evilginx，没有配置 DNS、TLS 证书、phishlet 或上线代理，没有发送任何钓鱼链接或凭据，没有执行任何 Sentinel 查询或 XDR 检测规则。`检测映射.md` 中的观测点与规则方向是依据源码与公开规则文本推理的设计，不是实测结果。

## 五、已知缺口

- 仅保存了 evilginx2 的 5 个 Go 文件，`core/config.go`、`core/database`、`core/redirector.go`、`core/lure.go`、`core/crt` 等未归档；正文中涉及其行为之处均通过调用点与函数名描述，未逐行核对实现。
- 非交互式登录、令牌刷新在 Entra ID 中的具体日志字段随版本变化，归档规则使用的时间窗口与列名需在目标租户核对。
- ATT&CK 摘录只含 13 个 attack-pattern 对象，不含 mitigation、group、software、relationship 对象；不能作为完整 ATT&CK 数据集使用。
- Microsoft 安全博客、其他厂商关于 AiTM 的研究未归档正文，检测映射中未引用其具体结论。
- 本机无实测：所有规则草稿未在 Suricata、Sigma 引擎或 Entra ID 上验证。

## 六、许可与版本

- evilginx2：BSD-3 风格许可（`LICENSE` 原文保留），版本 `4c0988a1d9db4d172a185e979a38bfd0efdb5830`。
- attack-stix-data：MITRE ATT&CK 使用许可（`LICENSE.txt` 原文保留），版本 `a8db2f52eb933c9c99060c123e088b3326d3a607`。
- Azure/Azure-Sentinel：MIT License（`LICENSE` 原文保留），版本 `718b23c60cbe96675d1d7fb5272dc51f36c06474`。
- 本库原创文章采用 MIT；原文与补写分开保存。