# 社工话术、pretext 与人工诱导演练（R-AUDIT-65）

## 1. 标题与范围

本目录对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 的 `R-AUDIT-65` 行，补「邮件、电话、短信与聊天 pretext 剧本、失败与拒绝分支、授权与影响记录、演练复盘、深伪在社工中的识别与使用边界」。基础设施预热见 [投递设施.md](../基础设施/投递设施.md)，OSINT/深伪技术见 `R-AUDIT-57`（不在本文展开）。适用前提是书面授权的社工演练与隔离靶场角色扮演；不提供针对真实第三方组织或个人的冒充、投毒或欺诈步骤，不写真实身份、真实号码、真实凭据与真实 C2 地址。占位符统一为 `<TARGET_USER>`、`<PRETEXT_ROLE>`、`<ORG_LABEL>`、`<CHANNEL>`、`<STOP_WORD>`、`<SESSION_ID>`、`<OWNER>`、`<REPORT_ID>`，示例仅用 `lab.test`、`192.0.2.0/24`。

证据状态：**静态摘录**。本文只摘录 SET 固定提交的菜单/模板结构与 ATT&CK v20.2 官方页面定义，未安装或运行 SET，未发送邮件/短信或拨打电话，未生成或检测任何深伪素材，未开展真实演练。

## 2. 机制与材料拆解

### 2.1 上游菜单与模板结构：SET 提供的是骨架而非合规剧本

[SET `src/core/menu/text.py`](上游原文/Social-Engineer-Toolkit/src/core/menu/text.py) 第 23–44 行把社工入口分为 `Social-Engineer Attacks`、`Spear-Phishing Attack Vectors`、`Create a Social-Engineering Template`、`Mass Mailer Attack` 等；`spearphish_text`（第 46–56 行）原文：「The Spearphishing module allows you to specially craft email messages and send them to a large (or small) number of people with attached fileformat malicious payloads.」该工具定位是攻击载荷自动化，不能直接作为授权演练剧本。

[`src/core/setcore.py`](上游原文/Social-Engineer-Toolkit/src/core/setcore.py) 提供三个可对照的字段/流程点：

- `custom_template`（第 1304–1332 行）写出模板文件头 `# Author: <作者>` 与 `SUBJECT="..."`、`BODY="..."` 两段，说明 pretext 可拆成「身份线索 + 主题 + 正文」并独立评审。
- `yesno_prompt`（第 251–264 行）强制把交互回答归一为 `YES`/`NO`，可借鉴为演练中「是否继续/是否举报」的显式记录口径，而非用自由文本猜测同意。
- `cleanup_routine`（第 541–564 行）与 `log`（第 857 行）体现收尾清理与日志入口；演练应按授权清单清理模板、临时文件与录音，不留下含真实个人信息的副本。

归档的 [`securityupdates.template`](上游原文/Social-Engineer-Toolkit/src/templates/securityupdates.template) 与 [`report.template`](上游原文/Social-Engineer-Toolkit/src/templates/report.template) 仅作模板字段结构参考：其中要求关闭防病毒软件的载荷话术**不得复用**；本文剧本不包含附件投递或关闭防护的诱导。

### 2.2 ATT&CK 口径：社会工程、冒充与渠道映射

[`T1684.html`](上游原文/文档/T1684.html)（Social Engineering，v20.2 原文，与 `attack-stix-data` v20.2 核对）：「Adversaries may use social engineering techniques to influence users to take actions that result in unauthorized access, approval of changes, disclosure of sensitive information, or execution of adversary-supplied instructions ... while minimizing technical indicators.」同页明确列出「executive, vendor, or help desk scenarios, including AI-enabled voice interactions」，为深伪语音的授权边界提供分类依据。

| ATT&CK ID | 名称 | 演练对应面 |
| --- | --- | --- |
| `T1684` / `T1684.001` | Social Engineering / Impersonation | 冒充内部角色、供应商、帮助台（[T1684.001.html](上游原文/文档/T1684.001.html)） |
| `T1684.002` | Email Spoofing | 邮件头伪造与 SPF/DKIM/DMARC 对齐（[T1684.002.html](上游原文/文档/T1684.002.html)），与 [投递设施.md](../基础设施/投递设施.md) 对齐 |
| `T1566` / `T1566.001`–`.003` | Phishing 及附件/链接/第三方服务 | 邮件与聊天渠道的场景标签（[T1566.html](上游原文/文档/T1566.html) 等） |
| `T1598.004` | Spearphishing Voice | 电话/语音诱导演练（[T1598.004.html](上游原文/文档/T1598.004.html)） |

### 2.3 四渠道 pretext 剧本骨架

每场演练只选一个 `<CHANNEL>`、一个 `<PRETEXT_ROLE>` 与一个明确目标动作（例如「在测试工单中确认收到通知」），不使用真实业务凭证：

| 渠道 | pretext 骨架（占位符版） | 成功分支 | 失败/拒绝分支 |
| --- | --- | --- | --- |
| 邮件 | `From: <PRETEXT_ROLE>@lab.test`；主题 `<ORG_LABEL> 演练通知 <SESSION_ID>`；正文只请求回执确认 | 记录回复时间、`<SESSION_ID>` 与是否命中网关提示；立即终止后续诱导 | 退信/隔离/未回复 → 记为未触达，不追加第二轮发信 |
| 电话 | 开场声明演练编号与 `<STOP_WORD>`；以 `<PRETEXT_ROLE>` 身份询问是否愿意继续 | 仅在对方明确同意后按脚本提问；记录是否主动回拨官方号码核验 | 对方拒绝、质疑或要求工单号 → 立即报出 `<STOP_WORD>` 结束并记「拒绝/核验通过」 |
| 短信 | 单条短文本含 `<ORG_LABEL>`、`<SESSION_ID>` 与回执说明，不含链接与附件 | 记录回执内容与时间 | 未送达/拒收/举报 → 停止，不换号重发 |
| 聊天 | 在授权测试工作区以 `<PRETEXT_ROLE>` 发起 `<SESSION_ID>` 会话 | 记录对方是否请求二次身份验证 | 对方要求身份核验或结束会话 → 配合核验并终止 |

**失败与拒绝分支的硬规则**：出现 `<STOP_WORD>`、对方明确拒绝、要求转人工核验、投诉或超出时间窗，立即停止并保留记录；「未配合」是演练成功的一种防御结果，不是继续加码的理由。

### 2.4 授权与影响记录、演练复盘

授权与影响记录最小字段（除 `<OWNER>` 外均脱敏）：`<REPORT_ID>`、授权书编号、批准人、时间窗、允许渠道、允许 `<PRETEXT_ROLE>` 列表、禁止声称的身份与禁止触碰的系统、`<STOP_WORD>`、停止联系人、可能影响范围（邮箱网关、工单系统、被演练人员的情绪与工作中断）、数据与录音保存期限。

演练复盘按 [失败复盘.md](../评估/失败复盘.md) 的时间线口径逐项核对：预期动作与实际动作、触达/拒绝/举报计数、首次举报时间与防守侧告警时间差、话术是否超出授权、受影响人员告知与心理/流程补救是否完成、是否需要再测及 `<REPORT_ID>` 归档位置。复盘稿只写 `<TARGET_USER>` 等占位符，不写真实姓名、号码与邮箱。

### 2.5 深伪在社工中的识别与使用边界

- **识别线索（防御侧核对，不依赖单一特征）**：音视频口型与音素不同步、眨眼/光照/阴影不一致、背景噪声与说话人空间感矛盾、同一人多渠道声纹或措辞异常；要求通过官方独立渠道回拨核验；C2PA/内容凭证与文件元数据可作辅助，缺失不等于伪造，存在也不等于真实。**写卡时核对**具体检测工具版本与误报率。
- **使用边界**：仅在书面授权、参与方知情或事后告知流程齐备、且使用自建合成素材的条件下讨论；不得冒充真实个人实施真实语音/视频诱骗，不提供深伪生成、克隆声纹或伪造证件步骤。演练默认使用文字脚本或人工角色扮演，深伪只在授权实验室作为识别训练样本出现。

### 2.6 演练前核对表与停止条件

| 核对项 | 要求 | 未满足时动作 |
| --- | --- | --- |
| 授权范围 | `<ORG_LABEL>`、`<CHANNEL>`、时间窗、允许冒充的 `<PRETEXT_ROLE>` 均已书面批准 | 不启动任何触达 |
| 停止机制 | `<STOP_WORD>`、停止联系人、单场最长时长与单轮次数已登记 | 不启动任何触达 |
| 话术评审 | 不含真实附件、真实链接、关闭防护诱导与真实身份冒充 | 退回修改剧本后重审 |
| 影响告知 | 已约定演练结束后的告知方式、记录保存期限与数据删除责任人 `<OWNER>` | 补齐后再启动 |
| 记录口径 | 同意/拒绝/举报/未触达四类结果均按 `YES`/`NO` 显式标记，借鉴 [`yesno_prompt`](上游原文/Social-Engineer-Toolkit/src/core/setcore.py) 的归一口径 | 不把未回复推断为同意 |

停止条件优先级高于演练目标：任一参与者投诉、监管或内部政策介入、出现越界身份、或 `<STOP_WORD>` 被触发时，立即停止全部渠道并记录时间线与 `<REPORT_ID>`，由 `<OWNER>` 决定是否重新授权。

## 3. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界与核对要点 |
| --- | --- | --- |
| 邮件冒充与举报 | MTA `authentication-results`（`spf`/`dkim`/`dmarc`）、网关隔离原因、用户举报按钮事件、`<SESSION_ID>` | 合法外包通知与转发同样触发对齐告警；按授权域名与演练名单过滤 |
| 电话/语音 | 呼叫详单主叫/被叫/时长、语音网关与反诈/合规录音抽检标记、回拨核验记录 | 正常客服回访与诈骗电话形态相近，只用授权号码段与时间窗关联 |
| 短信/聊天 | 短信网关投递状态、聊天平台审核/举报事件、测试工作区消息 ID | 平台风控批量策略会误伤测试账号，须预注册测试范围 |
| 行为与流程 | 工单/回执时间、`<STOP_WORD>` 使用记录、拒绝/核验通过计数 | 未回复不等于未识破；须结合询问与举报通道统计 |
| 深伪识别训练 | 合成样本标记、内容凭证/元数据核对结果、人工复核结论 | 压缩与转码会丢失水印，元数据可被剥离，结论只作训练反馈 |

**ATT&CK ID（已按 `mitre-attack/attack-stix-data` v20.2 核对）**：`T1684`、`T1684.001`、`T1684.002`、`T1566`、`T1566.001`–`T1566.003`、`T1598.004`；深伪检测与具体平台行为 ID **写卡时核对**。

## 4. 来源与许可

- **证据状态**：`静态摘录`。只摘录 SET 固定提交菜单/模板字段与 ATT&CK v20.2 官方页面，未安装或运行 SET、未发送任何诱导演练内容、未生成或分析深伪样本。
- **代码上游**：Social-Engineer Toolkit（SET），<https://github.com/trustedsec/social-engineer-toolkit>，提交 `5e0fbb50ca8b156ac93532a0a4d138900c6e0827`，取得时间 2026-12-24，许可 BSD 3-Clause 风格（含非背书条款，[`readme/LICENSE`](上游原文/Social-Engineer-Toolkit/readme/LICENSE)）。**独立归档，不并入自写 MIT 内容。**
- **官方公开文档**：MITRE ATT&CK <https://attack.mitre.org/>，技术 ID 与描述另与 `mitre-attack/attack-stix-data` 标签 `v20.2`（提交 `1a83e72713353005cd271abcf6a7ff18dae2e80f`）核对，取得时间 2026-12-24，按 MITRE ATT&CK 许可使用，**独立归档，不并入自写 MIT 内容**。归档说明见 [上游原文/README.md](上游原文/README.md)，哈希见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- **本项目补写**：四渠道剧本骨架、拒绝分支硬规则、授权与影响记录字段、演练复盘与深伪使用边界为原创内容，采用 MIT 许可，见 [本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)。
- **适用条件**：仅用于书面授权的社工演练与隔离靶场角色扮演；SET 模板中的载荷话术不得复用，占位符与文档网段不得替换为真实目标、真实身份或真实凭据。

上游原文归档与校验见 [上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
