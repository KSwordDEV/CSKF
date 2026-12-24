# 攻击模拟方法：Atomic Red Team、CALDERA 与 MITRE Engenuity 计划（R-FRM-08）

## 1. 标题与范围

本文对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 的 `R-FRM-08` 行，补「Atomic Red Team、CALDERA（Apache 孵化）、MITRE Engenuity 计划的使用、覆盖度量与复现记录格式」。内容包括三类模拟资源的定位与使用步骤、覆盖度量的计算口径、单次测试的复现记录字段与核对清单。适用范围仅限书面授权或隔离靶场；不提供针对真实第三方的投毒、持久化或横向移动步骤；测试 YAML 中的命令只作阅读材料，导入与检索不执行代码。占位符统一为 `<TEST_GUID>`、`<TECHNIQUE_ID>`、`<ABILITY_ID>`、`<AGENT_PAW>`、`<OPERATION_ID>`、`<EVIDENCE_ID>`、`<OWNER>`、`<RETEST_DATE>`，示例网段只用 `192.0.2.0/24`、`198.51.100.0/24`。

证据状态：**静态摘录**。只摘录固定提交的 Atomic Red Team YAML 与库内 CALDERA 源码字段，未安装 Invoke-Atomic/Atomic Red Team 执行框架，未启动 CALDERA，未运行任何测试或采集靶场输出。

## 2. 机制与材料拆解

### 2.1 三类资源的定位与边界

| 资源 | 定位（上游/公开材料） | 能回答的问题 | 不能替代的事 |
| --- | --- | --- | --- |
| Atomic Red Team | [`README.md`](上游原文/atomic-red-team/README.md)：「a library of tests mapped to the MITRE ATT&CK® framework ... quickly, portably, and reproducibly test their environments.」 | 某技术在本机/本版本能否执行、触发了哪些遥测 | 不是完整攻击链，也不证明防守方整体有效 |
| MITRE CALDERA | 库内 [评估/上游原文/CALDERA](../评估/上游原文/CALDERA/)：带代理、规划器与计划的对手模拟平台 | 多步骤、带依赖与清理的自动化演练 | 不能把代理自报结果当作防守侧证据 |
| MITRE Engenuity ATT&CK Evaluations | 公开的对手模拟评测计划入口：<https://attackevals.mitre.org/> | 厂商防护产品在公开场景中对步骤的检测/阻断对比 | 公开站点本机抓取失败（TLS/403），**原文未取得**；不凭记忆写具体评测轮次或结论 |

### 2.2 Atomic Red Team：YAML 字段与执行契约

以归档的 [`atomics/T1059/T1059.yaml`](上游原文/atomic-red-team/atomics/T1059/T1059.yaml)（第 1–38 行）为例，单个原子测试的最小结构为：

> `attack_technique: T1059`、`display_name: "Command and Scripting Interpreter"`、`atomic_tests:` 列表；条目含 `name`、`auto_generated_guid: a9b93f17-31cb-435d-a462-5e838a2a6026`、`description`、`supported_platforms: [windows]`、`dependency_executor_name: powershell`、`dependencies`（`prereq_command` 与 `get_prereq_command`）、`input_arguments`（`script_path`、`autoit_path`）与 `executor`（`command`、`name: powershell`）。

复现与清理要点（来自 [`T1059.001.yaml`](上游原文/atomic-red-team/atomics/T1059.001/T1059.001.yaml) 第 1–34 行与 [`T1003.yaml`](上游原文/atomic-red-team/atomics/T1003/T1003.yaml) 第 50–88 行）：

- **依赖先核对**：`prereq_command` 用 `exit 0/1` 判定前置条件，`get_prereq_command` 负责下载/安装依赖。执行前须在隔离环境核对依赖来源与哈希，不在生产机自动拉取外部二进制。
- **提权要求**：多个条目带 `elevation_required: true`（如 T1059.001 第 34 行、T1003 第 88 行），未满足时应跳过并记录原因，不应临时扩大权限。
- **清理字段**：`cleanup_command` 显式撤销改动，例如 T1003 的 NPPSpy 用例（第 79–86 行）恢复 `ProviderOrder`、删除服务注册表键与 `NPPSpy.txt`/DLL，并在失败时使用 `-ErrorAction Ignore`。演练记录须逐项验证清理结果。
- **输入参数**：`input_arguments` 中的默认路径、URL、哈希是测试定义的一部分；替换为内网受控地址时保留原值记录，不写真实外部 C2 或凭据。

### 2.3 CALDERA：计划、跳过原因与操作报告

CALDERA 源码在库内 [评估/上游原文/CALDERA](../评估/上游原文/CALDERA/)（提交 `8c9808b888bb913323976ef8a1ecca18cd482945`，Apache-2.0），与攻击模拟直接相关的字段：

- [`planning_svc.py`](../评估/上游原文/CALDERA/app/service/planning_svc.py) 第 101–138 行 `execute_planner` 从 `next_bucket` 逐桶执行，停止条件为「桶全部执行完 / planner 停止条件满足 / 外部停止」（`not await planner.operation.is_finished()`）；每步切换通过 `event_svc.fire_event(exchange='planner', queue='bucket_transition', bucket=..., operation_id=..., operation_name=...)` 发布。第 140–170 行 `get_links` 以 adversary 的 `atomic_ordering` 匹配 ability 并生成可执行链接，默认 `trim=True`。
- [`c_operation.py`](../评估/上游原文/CALDERA/app/objects/c_operation.py) 第 312–344 行 `report` 生成结构化操作报告：顶层含 `name`、`host_group`、`start`、`finish`、`planner`、`adversary`、`jitter`、`objectives`、`facts`、`steps` 与 `skipped_abilities`；每个 step 记录 `link_id`、`ability_id`、`command`、`plaintext_command`、`delegated`、`run`、`status`、`platform`、`executor`、`pid`、`attack`（`tactic`/`technique_name`/`technique_id`）。
- 同文件第 496–534 行 `_check_reason_skipped` 把未执行能力归因到可审计原因：`Platform not available`、`Mismatched ability platform and executor`、`Ability privilege not fulfilled`、`Fact dependency not fulfilled`、`Link ignored - highly visible or discarded link`、`Agent not trusted`、`Operation not completed`、`Other`。覆盖度量必须区分「已执行但无检测」与「因依赖/权限/可见性被跳过」。
- [`c_agent.py`](../评估/上游原文/CALDERA/app/objects/c_agent.py) 第 119–145 行保存 `sleep_min`/`sleep_max`/`watchdog`、`platform`、`executors`、`trusted` 等字段；[`event_svc.py`](../评估/上游原文/CALDERA/app/service/event_svc.py) 第 71–85 行 `fire_event` 在 `timestamp=True` 时写入 UTC 时间戳 `datetime.now(timezone.utc).timestamp()`，时间线须统一 UTC。

### 2.4 MITRE Engenuity 计划的使用边界

公开评测计划的总体用法可归纳为「公开场景 + 公开步骤 + 厂商结果」，用于采购或检测工程中的能力对比，而非单一分数排名；但 **本机未取得公开站点原文**，具体评测轮次、场景、评分口径、发布版本与许可均**写卡时核对**。使用时遵守：

- 只引用公开官方页面和其许可；不复制评测报告中未授权的厂商图表或数据。
- 把评测结果当作外部来源报告，与本靶场实测分开记录；不把「某产品在评测中检出」推断为「本环境也能检出」。
- 先核对本地 ATT&CK 版本与评测所用版本的差异，再映射到 [威胁建模](../筹划/威胁建模.md) 的攻击者画像。

### 2.5 覆盖度量口径

覆盖率不能只算「执行了多少测试」：

| 指标 | 定义（占位符版） | 口径要点 |
| --- | --- | --- |
| 计划覆盖 | 目标技术集合中已有测试定义的比例：`已映射技术数 / 目标技术数` | 分母来自威胁建模确定的技术清单，不取 ATT&CK 全集 |
| 可执行覆盖 | 在目标平台/权限/依赖满足后可执行的测试数 / 计划测试数 | 扣掉被跳过的 `reason_id`，逐条列在报告中 |
| 已执行覆盖 | 实际运行并进入终态的测试数（去重 `<TEST_GUID>`） | 同一 GUID 重复运行记次数，不重复计分子 |
| 检出覆盖 | 防守侧有对应事件且能在约定时间窗内关联 `<EVIDENCE_ID>` 的测试数 | 区分「未检出」与「无遥测/采集缺口」 |
| 阻断覆盖 | 防守侧在约定层级实际阻断/隔离的测试数 | 与检出分开统计，不把告警当作阻断 |

Atomic Red Team 的 [`art-navigator-layer.json`](上游原文/atomic-red-team/atomics/Indexes/Attack-Navigator-Layers/art-navigator-layer.json) 与 `Indexes` 目录给出覆盖图层格式；生成自定义图层前核对 ATT&CK 版本与技术 ID。

### 2.6 复现记录格式

单次测试记录建议用下表（除 `<OWNER>` 等责任人外可脱敏；不写真实主机名与凭据）：

| 字段 | 填写要求 |
| --- | --- |
| 测试标识 | `<TECHNIQUE_ID>`、`<TEST_GUID>`、来源文件 `atomics/Txxxx/Txxxx.yaml` 与仓库提交 |
| 环境 | 目标平台/版本、权限、隔离网段 `192.0.2.0/24`、代理 `<AGENT_PAW>`（如用 CALDERA） |
| 前置与依赖 | `prereq_command` 结果、依赖来源与哈希校验、是否 `elevation_required` |
| 执行 | 实际命令摘要（占位符化）、开始/结束 UTC 时间、操作者、`<OPERATION_ID>` |
| 预期与结果 | 预期输出特征、实际退出码/关键输出、是否为「已执行 / 跳过（原因）」 |
| 清理 | `cleanup_command` 执行结果、残留检查项、复核人 |
| 防守侧观测 | 日志源、事件字段、首次告警时间与行动侧时间差、`<EVIDENCE_ID>`；无采集写「无采集」 |
| 结论与再测 | 检出/未检出/被阻断、偏差原因、再测用例与 `<RETEST_DATE>` |

## 3. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界与核对要点 |
| --- | --- | --- |
| 测试定义篡改 | YAML 文件哈希、`auto_generated_guid`、仓库提交 | 自定义修改后的 GUID 可能沿用原值；须同时记文件哈希与修改说明 |
| 依赖下载与外联 | 下载 URL 域名/IP、进程命令行、文件哈希 | 测试依赖可能指向公网仓库；在隔离网段应阻断并记录「依赖未满足」而非改为真实外联 |
| 跳过原因 | CALDERA `skipped_abilities` 的 `reason_id`、`ability_id`、`agent_paw` | 环境差异与配置错误都会造成同一原因；以原始字段与代理状态交叉核对 |
| 执行状态 | `link_id`、`status`、`delegated`、`run`、`agent_reported_time` | 状态为完成不等于目标侧生效；以独立遥测核对 |
| 清理残留 | 注册表/服务/文件/账号变更、清理命令输出 | 清理失败可能留下服务或文件；收尾检查不能只看报告中的「已清理」字段 |
| 覆盖统计 | 测试清单、技术清单、ATT&CK 版本、检测关联结果 | 分母口径变化会放大覆盖率；固定目标技术清单与版本后重算 |
| 时间线偏差 | 行动侧 UTC 时间戳 vs EDR/SIEM 收包时间 | 时钟漂移、代理回报延迟与批量入库会造成伪时间差；先校时再判定响应时效 |
| 外部评测对照 | 评测报告版本、场景、许可、引用页码 | 厂商报告口径与本地环境不同；仅作来源报告参考，不并入实测统计 |

**ATT&CK ID**：归档 Atomic Red Team 测试涉及 `T1059`、`T1059.001`、`T1003`（已按固定提交 YAML 的 `attack_technique` 核对）；具体用例的战术、子技术与 ATT&CK 版本映射**写卡时核对**，不凭印象扩展。

## 4. 来源与许可

- **证据状态**：`静态摘录`。只摘录固定提交的 Atomic Red Team YAML 与库内 CALDERA 源码字段，未运行测试、未启动 CALDERA、未采集真实日志。
- **代码上游**：Atomic Red Team，<https://github.com/redcanaryco/atomic-red-team>，提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`，取得时间 2026-12-24，许可 MIT（[`LICENSE.txt`](上游原文/atomic-red-team/LICENSE.txt)）。归档说明见 [上游原文/README.md](上游原文/README.md)，哈希见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- **CALDERA 上游**：MITRE CALDERA，<https://github.com/mitre/caldera>，提交 `8c9808b888bb913323976ef8a1ecca18cd482945`，取得时间 2026-12-24，许可 Apache-2.0，归档见 [评估/上游原文/README.md](../评估/上游原文/README.md)；第三方原文**独立归档，不并入自写 MIT 内容**。
- **MITRE Engenuity 计划**：公开入口 <https://attackevals.mitre.org/>，本机抓取失败（TLS 握手失败/HTTP 403），上游原文未取得；正文不复制其报告或数据。
- **本项目补写**：资源边界表、覆盖度量口径、复现记录字段、检测观测核对表为原创内容，采用 MIT 许可，见 [本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)。
- **适用条件**：仅用于书面授权或隔离靶场；占位符与文档网段不得替换为真实目标、真实凭据或真实 C2 地址；上游测试定义版本更新后按新提交重核。
