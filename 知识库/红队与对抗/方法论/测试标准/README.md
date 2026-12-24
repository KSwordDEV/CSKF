# 测试标准原文与要点：PTES、NIST SP 800-115 与 OSSTMM（R-FRM-03）

## 1. 标题与范围

本文对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 的 `R-FRM-03` 行，补「PTES 7 阶段、NIST SP 800-115 四阶段、OSSTMM 5 通道+RAV 的要点、原文出处与适用范围」。三者定位不同：PTES 是渗透测试执行标准的七节组织与报告规范；NIST SP 800-115 是技术安全测试与检查指南，给出密码破解、漏洞扫描、渗透测试、社会工程等技术与四阶段渗透测试流程；OSSTMM 3 是以操作安全（OpSec）量化度量为核心、覆盖五通道与 RAV 攻击面指标的审计方法论。

本文只做原文要点核对与适用边界说明，不提供真实目标探测步骤、真实凭据或真实 C2 地址；示例占位符统一为 `<OPERATION_ID>`、`<TARGET_IP>`、`<DOMAIN>`、`<USER>`、`<SCOPE_ID>`，示例网段仅用 `192.0.2.0/24`、`198.51.100.0/24`、`203.0.113.0/24`。证据状态：**静态摘录**（三份官方原文逐条核对）。

## 2. 机制与材料拆解

### 2.1 PTES 7 阶段：范围与 ROE 分离、七节交付

上游镜像 `pentest-standard/docs` 的 [Main_Page](上游原文/PTES-docs/Main_Page) `:3` 原文：

> The penetration testing execution standard consists of seven (7) main sections. These cover everything related to a penetration test - from the initial communication and reasoning behind a pentest, through the intelligence gathering and threat modeling phases where testers are working behind the scenes in order to get a better understanding of the tested organization, through vulnerability research, exploitation and post exploitation, where the technical security expertise of the testers come to play and combine with the business understanding of the engagement, and finally to the reporting...

`:8`–`:14` 定义七节：Pre-engagement Interactions、Intelligence Gathering、Threat Modeling、Vulnerability Analysis、Exploitation、Post Exploitation、Reporting；`:5` 说明此版为 v1.0，并预告按「levels」区分测试强度。

| 阶段 | 原文要点（文件与行） | 库内落点 |
| --- | --- | --- |
| 1 Pre-engagement Interactions | [Pre-engagement](上游原文/PTES-docs/Pre-engagement) `:10`：「The scope of a project specifically defines what is to be tested. How each aspect of the test will be conducted will be covered in the Rules of Engagement section.」；`:251`：「the rules of engagement defines how that testing is to occur. These are two different aspects which need to be handled independently from each other.」 | [ROE模板.md](../筹划/ROE模板.md)、[测试计划.md](../筹划/测试计划.md) |
| 2 Intelligence Gathering | 同目录上游 `Intelligence_Gathering` 定义 Level 1（合规驱动、工具为主）/ Level 2（自动 + 人工分析业务）/ Level 3（高强度人工与社交画像），强度需与级别匹配 | [威胁建模.md](../筹划/威胁建模.md)、[OSINT检查卡](../../../数字取证/开源信息调查/命令卡/README.md) |
| 3 Threat Modeling | [Threat_Modeling](上游原文/PTES-docs/Threat_Modeling) `:7`–`:9`：不明确指定单一模型，但要求一致、可重复；至少记录 business assets、business processes、threat communities、capabilities 四要素，并补充动机与影响建模；模型须随最终报告交付 | [威胁建模.md](../筹划/威胁建模.md) |
| 4 Vulnerability Analysis | 上游 `Vulnerability_Analysis`「Testing」：按 depth（工具位置、认证要求）与 breadth（网段、主机、应用清单）分别校验覆盖；主动测试分 automated 与 manual | [模型对照/模型映射.md](../模型对照/模型映射.md) §2.4、库内 [Web安全/操作命令卡](../../../Web安全/操作命令卡/README.md) |
| 5 Exploitation | 上游 `Exploitation`「Purpose」：先据漏洞分析形成高价值目标清单，按成功概率与业务影响选择入口；先枚举对策（HIPS、WAF 等）再触发利用 | [ROE模板.md](../筹划/ROE模板.md) 禁止动作条款 |
| 6 Post Exploitation | 上游 `Post_Exploitation`：判定已控主机价值与后续用途；ROE 要求改动须记录并尽量还原、凭据不得明文入报告、持久化手段须书面同意与鉴权 | [运营/README.md](../运营/README.md)、[基础设施命令卡/清理撤收.md](../../基础设施命令卡/清理撤收.md) |
| 7 Reporting | [Reporting](上游原文/PTES-docs/Reporting) `:6`–`:10`、`:56`–`:58`：报告分 Executive Summary 与 Technical Report 两大节；目标变更须列明并附修正函 | [报告与复测.md](../../基础设施命令卡/报告与复测.md) |

适用范围：PTES 是商业/内部渗透测试的流程与报告基线，强调「测试不是对抗性『看能否黑掉你』」（[Pre-engagement](上游原文/PTES-docs/Pre-engagement) `:4`），以业务风险识别为目标；它对具体技术只给原则，不替代技术指南（[Main_Page](上游原文/PTES-docs/Main_Page) `:16`–`:18` 指向 Technical Guidelines）。

### 2.2 NIST SP 800-115 四阶段：Planning / Discovery / Attack / Reporting

上游 [SP800-115.pdf](上游原文/NIST-SP800-115/SP800-115.pdf)（NIST Special Publication 800-115，2008-09，官方页 [csrc-nist-sp800-115.html](上游原文/NIST-SP800-115/csrc-nist-sp800-115.html)）§5.2.1「Penetration Testing Phases」PDF p36（印刷页 5-2）原文：

> Figure 5-1 represents the four phases of penetration testing. In the planning phase, rules are identified, management approval is finalized and documented, and testing goals are set. The planning phase sets the groundwork for a successful penetration test. No actual testing occurs in this phase.

同页脚注 18 明确「This is an example of how the penetration process can be divided into phases. There are many acceptable ways of grouping the actions involved in performing penetration testing.」四阶段内容为：

| 阶段 | 原文位置与要点 | 关键控制 |
| --- | --- | --- |
| Planning | PDF p36（5-2）：识别规则、完成并记录管理层批准、设定测试目标；**此阶段不开展实际测试** | 授权、时间窗、风险告知与停止条件 |
| Discovery | PDF p37（5-3）：Figure 5-1「Four-Stage Penetration Testing Methodology」；第一部分信息收集与扫描（DNS/WHOIS、主机名、共享、banner、端口与服务识别），第二部分漏洞分析（对照漏洞库与人工知识，如 NVD） | 先确认资产与覆盖（depth/breadth），避免无授权扫描 |
| Attack | PDF p38（5-4）：「While vulnerability scanners check only for the possible existence of a vulnerability, the attack phase of a penetration test exploits the vulnerability to confirm its existence.」；列出误配置、内核缺陷、缓冲区溢出、输入验证不足、符号链接、文件描述符、竞态、权限错误等类别；Figure 5-2 给出 Attack→Discovery 的回环 | 生产系统风险高，须在 ROE 中限定可验证的影响与升级路径 |
| Reporting | PDF p39（5-5）：「The reporting phase occurs simultaneously with the other three phases of the penetration test」；Planning 产出评估计划/ROE，Discovery/Attack 保留书面日志并定期通报，收尾给出漏洞、风险评级与缓解建议 | 日志与阶段性通报与执行并行，不事后补写 |

补充口径：§2（PDF p12–p13）把一般信息安全评估分为 Planning、Execution、Post-Execution 三段，并将评估方法分为 testing、examination、interviewing 三类；§5.2（PDF p36）把渗透测试定义为「security testing in which assessors mimic real-world attacks to identify methods for circumventing the security features of an application, system, or network」，并指出物理与社会工程测试方法超出该指南范围。§5.4 表 5-1/5-2（PDF p41，5-7）给出密码破解、渗透测试、社会工程的能力与风险对照。该指南明确渗透测试「poses a high risk to the organization's networks and systems because it uses real exploits and attacks against production systems and data」（PDF p40，5-6），因此需谨慎通知与规划，可按年度或按达到「再进一步将造成损害」的点停止。

### 2.3 OSSTMM 3：5 通道 + RAV 攻击面指标

上游 [OSSTMM.3.pdf](上游原文/ISECOM-OSSTMM/OSSTMM.3.pdf)（ISECOM，*The Open Source Security Testing Methodology Manual* 3.0，213 页，页脚许可 `Creative Commons 3.0 Attribution-Non-Commercial-NoDerivs 2010, ISECOM`）。

**五通道与三类**（PDF p36，印刷页 34，§2.2 Scope）原文：

> The scope is comprised of three classes of which there are five channels: Telecommunications and Data Networks security Channels of the COMSEC class, Physical and Human Security Channels of the PHYSSEC class, and the full spectrum Wireless Security Channel of the SPECSEC class.

PDF p37（印刷页 35）Channels 表逐项定义：

| 类（Class） | 通道（Channel） | 原文定义要点 |
| --- | --- | --- |
| PHYSSEC（Physical Security） | Human | 物理或心理层面的人际互动，涵盖人的安全要素 |
| PHYSSEC | Physical | 非电子的有形安全，需物理努力或能量传递方能操作 |
| SPECSEC（Spectrum Security） | Wireless | 已知电磁频谱上的电子通信、信号与辐射，含 ELSEC / SIGSEC / EMSEC |
| COMSEC（Communications Security） | Telecommunications | 经既有电话或类电话线路的数字/模拟电信网络 |
| COMSEC | Data Networks | 经既有有线线缆与网络的电子系统与数据网络 |

同页说明「While a thorough security audit requires testing all five channels, realistically, tests are conducted and categorized by the required expertise of the Analyst and the required equipment for the audit.」；PDF p39（印刷页 37）§2.3 另列 Blind、Double Blind、Gray Box、Double Gray Box、Tandem、Reversal 六种测试类型，其中 Reversal 被注为常称 Red Team exercise。

**RAV**（PDF p65，印刷页 63，§4.1 Getting to Know the Rav）原文：

> The rav is a scale measurement of an attack surface, the amount of uncontrolled interactions with a target, which is calculated by the quantitative balance between porosity, limitations, and controls.

同页续：「In this scale, 100 rav (also shown as 100% rav for simplicity of understanding although not precisely a percentage) is perfect balance and anything less is too few controls and therefore a greater attack surface. More than 100 rav shows more controls than are necessary...」；RAV 以常用对数（base 10 logarithm）计算，并明确「The rav does not measure risk for an attack surface, rather it enables the measurement of it.」PDF p67（印刷页 65）进一步写「The rav does not represent risk where risk is known as Risk = Threat x Vulnerability x Asset」，即 RAV 是风险评估的事实基础而非风险值本身；PDF p4 还警告 OSSTMM 2.x 与 3.0 的 RAV 不兼容，3.0 RC 12 之前的草稿值须用最终公式重算。

适用范围：OSSTMM 3 适用于需要跨物理/ human/无线/电信/数据五通道、并以可重复量化指标（孔隙度、限制、控制）表达操作安全状态的审计；其 CC BY-NC-ND 3.0 许可限制商业再利用与演绎，引用时须保留署名与原文，不改写为自写标准。

### 2.4 三者对照与库内衔接

| 维度 | PTES | NIST SP 800-115 | OSSTMM 3 |
| --- | --- | --- | --- |
| 对象 | 渗透测试项目七节流程与报告 | 技术安全测试与检查（含四阶段渗透测试子流程） | 操作安全（OpSec）五通道审计与 RAV 度量 |
| 阶段数 | 7 个主节 | 一般评估 3 段；渗透测试 4 阶段（含 Attack→Discovery 回环） | 无强制线性阶段，按通道并行测试 + 审计流程 |
| 输出 | 范围/ROE、威胁模型、发现与两段式报告 | 评估计划/ROE、日志、漏洞与风险评级、缓解建议 | 各通道测试事实、RAV 攻击面指标、可量化改进建议 |
| 与红队关系 | 渗透测试基线；通过 ROE 与强度 levels 衔接红队 | 明确技术验证与生产风险边界，不覆盖物理/社工执行细节 | 提供五通道覆盖与度量口径，六种测试类型含 Reversal（红队） |
| 库内入口 | [模型映射.md](../模型对照/模型映射.md)、[ROE模板.md](../筹划/ROE模板.md) | [运营/README.md](../运营/README.md)、[测试计划.md](../筹划/测试计划.md) | [物理渗透/方法论](../../../物理安全与楼宇安防/物理渗透/方法论/README.md)、[无线与射频安全](../../../网络流量/无线与射频安全/README.md) |

## 3. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界与核对要点 |
| --- | --- | --- |
| 范围与 ROE 是否一致 | 授权资产清单、时间窗（UTC）、`<SCOPE_ID>`、ROE 哈希、操作日志目标字段 | 同网段内非授权资产易被误纳入；PTES 要求 scope 与 ROE 独立成文，核对时两项分别比对 |
| Discovery 覆盖是否完整 | 扫描任务清单、目标存活数、端口/服务清点、认证扫描账号范围 | 主机离线或认证失败会造成「已全覆盖」假象；SP 800-115 要求分别校验 depth 与 breadth |
| Attack 阶段影响是否越界 | 漏洞验证记录、系统改动与回滚单、服务可用性告警、应急停止记录 | 扫描器的自动利用与运维变更可能触发同一告警；须按 ROE 禁止项（DoS、用户数据删改）核对 |
| 并行报告与日志留痕 | 阶段通报时间、操作日志原文哈希、证据清单 | 事后补写日志无法证明时序；SP 800-115 要求 Reporting 与其余三阶段并行 |
| 五通道覆盖（OSSTMM） | 人员访谈与社工授权记录、物理门禁/监控日志、无线频谱与射频观测、电信与有线网络清单 | 五通道要求「彻底审计」但实际按资质与设备分批；未测通道必须标为未覆盖，不得默认计入达标 |
| RAV 指标口径 | 孔隙度、限制、控制的逐项计数与公式版本（OSSTMM 3.0，非 2.x 与 RC12 前草稿） | RAV ≠ 风险值，且 100 为平衡点而非百分比；混用版本或把 100 当作「满分」会误判 |
| ATT&CK 映射 | 仅按测试动作核对对应战术/技术 | 三份标准均非 ATT&CK 技术清单；具体技术 ID **写卡时核对** 对应 ATT&CK 版本 |

## 4. 来源与许可

- **证据状态**：`静态摘录`（PTES 原文逐行、NIST SP 800-115 与 OSSTMM 3 原文逐页核对）。
- **PTES**：`pentest-standard/docs` 提交 `48d01db07d3c690326d9729f7c5db0bd03bd99b9`，原始站点 <http://pentest-standard.org>，库内 [PTES-docs/](上游原文/PTES-docs/)；取得 2026-12-24；许可 GNU Free Documentation License 1.2（[LICENSE-GFDL-1.2](上游原文/PTES-docs/LICENSE-GFDL-1.2)），**独立归档，不并入自写 MIT 内容**。
- **NIST SP 800-115**：K. Scarfone、M. Souppaya、A. Cody、A. Orebaugh，*Technical Guide to Information Security Testing and Assessment*，NIST，2008-09，原始地址 <https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf>，官方页 <https://csrc.nist.gov/pubs/sp/800/115/final>，库内 [SP800-115.pdf](上游原文/NIST-SP800-115/SP800-115.pdf) 与 [csrc-nist-sp800-115.html](上游原文/NIST-SP800-115/csrc-nist-sp800-115.html)；取得 2026-12-24；美国政府作品，公共领域，无 commit/tag。
- **OSSTMM 3**：ISECOM（Pete Herzog），*OSSTMM 3 – The Open Source Security Testing Methodology Manual*，原始地址 <https://www.isecom.org/OSSTMM.3.pdf>，库内 [OSSTMM.3.pdf](上游原文/ISECOM-OSSTMM/OSSTMM.3.pdf)；取得 2026-12-24；许可 Creative Commons Attribution-NonCommercial-NoDerivs 3.0（页脚声明 `Creative Commons 3.0 Attribution-Non-Commercial-NoDerivs 2010, ISECOM`），**独立归档，不并入自写 MIT 内容**，商业用途或演绎须另行获得 ISECOM 许可。
- **本项目补写**：对照表、要点归纳与检测核对表为原创内容，采用 MIT 许可，见 [本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)。
- **适用条件**：仅用于离线检索、授权测试方案设计与检测覆盖核对；四阶段/五通道/RAV 口径以固定版本为准，不替代现场 ROE 与监管要求；上游校验见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

相关入口：[红队与对抗](../../../README.md)、[模型映射.md](../模型对照/模型映射.md)、[TLPT/README.md](../TLPT/README.md)。
