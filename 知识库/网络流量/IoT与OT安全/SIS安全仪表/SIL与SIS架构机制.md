# IEC 61508/61511 SIL 分级、SIF 冗余表决与 SIS/BPCS 分离机制（R-DEEP-026）

## 1. 标题与范围

本页解释过程工业安全仪表系统（SIS, Safety Instrumented System）的机制层：IEC 61508 与 IEC 61511 的分工、安全完整性等级（SIL, Safety Integrity Level）与风险降低关系、安全仪表功能（SIF, Safety Instrumented Function）的传感器—逻辑求解器—最终元件链路、1oo1/1oo2/2oo3 冗余表决与共因失效（β）的量化影响，以及 SIS 与基本过程控制系统（BPCS）的分离要求。SIL 数值区间与 PFDavg 公式以开源参考算例仓库 `sil-reference-cases` 固定提交为可核对锚点；IEC 标准正文为付费标准，本次未取得，条款号与合规性判定均标「写卡时核对」。本页与 [Triton复盘.md](../OT恶意软件与案例/Triton复盘.md) 构成「SIS 架构 → 针对 SIS 的攻击案例」链条，不提供任何针对安全控制器的操作或复现步骤。

- 上游原文与许可见 [上游原文/README.md](上游原文/README.md)，逐文件 SHA-256 见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。下文行号均指 `上游原文/sil-reference-cases/` 内对应原仓库路径的行号。
- 证据状态：**静态摘录**（只读固定提交的公式、算例与校验器代码；未运行检查器，未取得 IEC 61508/61511 标准正文，现场条款与设备认证材料标为文档核对/写卡时核对）。
- 安全边界：仅用于机理学习、风险沟通与检测字段设计；不连接 SIS 控制器、不改动联锁逻辑或旁路状态、不以本页公式替代资质机构 SIL 验证；先评估联锁跳闸与停机风险。

## 2. 机制与材料拆解

### 2.1 IEC 61508 与 IEC 61511 的分工及 SIL 区间

IEC 61508 是电气/电子/可编程电子（E/E/PE）功能安全的通用基础标准，IEC 61511 是过程工业领域 SIS 的行业实施标准；两者定义的安全完整性等级按需求模式给出量化的平均按需失效概率（PFDavg，低需求模式）或每小时危险失效频率（PFH，高需求/连续模式）。[LICENSE-DATA](上游原文/sil-reference-cases/LICENSE-DATA) 明确声明：「The cases contain numbers and short descriptions made by SILProof. They contain no text or tables from IEC 61508 or IEC 61511, which remain the property of their copyright holders.」因此本页只引用该开源算例可复算的区间与公式，不复述标准条款原文。

[docs/formulas.md](上游原文/sil-reference-cases/docs/formulas.md) 的「SIL bands」表给出低需求 PFDavg 区间与边界规则：

| SIL | 低需求 PFDavg 区间 | RRF = 1 / PFDavg（约） |
| --- | --- | --- |
| 4 | `[1E-5, 1E-4)` | 10000–100000 |
| 3 | `[1E-4, 1E-3)` | 1000–10000 |
| 2 | `[1E-3, 1E-2)` | 100–1000 |
| 1 | `[1E-2, 1E-1)` | 10–100 |

「The lower limit of a band is inclusive and the upper limit exclusive, so a PFDavg of exactly 1E-3 is SIL 2.」[check.py](上游原文/sil-reference-cases/check/check.py) 第 15–16 行以精确分数给出 `LOW` 与 `HIGH` 两张表：`LOW` 为上表；`HIGH`（高需求 PFH）为 `SIL 4 [1E-9, 1E-8)`、`SIL 3 [1E-8, 1E-7)`、`SIL 2 [1E-7, 1E-6)`、`SIL 1 [1E-6, 1E-5)`。第 26–30 行 `sil_band()` 以 `low <= value < high` 判定区间，第 33–34 行 `rrf()` 用 `math.floor(1 / pfd + F(1, 2))` 取四舍五入到整数的风险降低因子。第 9–11 行文件头说明使用 Python `fractions` 精确分数而非浮点，避免边界算例被浮点误差判到相邻更高等级（对应 `BM-09`、`BM-10`、`BM-11` 三个边界用例）。

### 2.2 SIF 链路与低需求 PFDavg 近似公式

一个 SIF 由检测危险的传感器子系统、执行逻辑判断的逻辑求解器（SIS 控制器）与把过程带入安全态的最终元件（如切断阀、停机继电器）串联组成；[docs/formulas.md](上游原文/sil-reference-cases/docs/formulas.md) 的「Equations (low demand)」表给出串联系统口径：「Series of subsystems: the sum of the subsystem PFDavg values」，即整条 SIF 的 PFDavg 近似为各子系统之和，[check.py](上游原文/sil-reference-cases/check/check.py) 第 45–46 行 `pfd_avg()` 对 `arch == 'series'` 直接 `sum(num(x) for x in i['subsystem_pfd_avg'])`。

[docs/formulas.md](上游原文/sil-reference-cases/docs/formulas.md) 的假设限定为低需求模式、仅考虑危险未检测失效（λ_DU）、不计诊断（λ_DD）、不计修复时间、不计误动作停机，且各通道相同、共用一个校验测试周期 TI；[formulas.md](上游原文/sil-reference-cases/docs/formulas.md) 同时注明这些是 IEC 61508-6 Annex B 失效率模型的「common engineering approximations」，完整模型须阅读标准正文。具体公式（λ_DU 为单通道危险未检测失效率，TI 为校验测试间隔，T 为任务时间，c 为校验测试覆盖率，β 为共因失效占比）：

| 结构 | PFDavg 近似式 | `check.py` 对应实现 |
| --- | --- | --- |
| 1oo1，完美校验测试 | `λ_DU × TI / 2` | [check.py](上游原文/sil-reference-cases/check/check.py) 第 49–50 行 |
| 1oo1，非完美校验测试 | `c × λ_DU × TI / 2 + (1 - c) × λ_DU × T / 2` | [check.py](上游原文/sil-reference-cases/check/check.py) 第 47–48 行 |
| 1oo2 | `((1 - β) × λ_DU × TI)² / 3 + β × λ_DU × TI / 2` | [check.py](上游原文/sil-reference-cases/check/check.py) 第 51–52 行 |
| 2oo3 | `((1 - β) × λ_DU × TI)² + β × λ_DU × TI / 2` | [check.py](上游原文/sil-reference-cases/check/check.py) 第 53–54 行 |
| 串联子系统 | `Σ PFDavg(子系统)` | [check.py](上游原文/sil-reference-cases/check/check.py) 第 45–46 行 |

[README.md](上游原文/sil-reference-cases/README.md) 与 [formula-cases.csv](上游原文/sil-reference-cases/cases/formula-cases.csv) 给出相同输入 `λ_DU = 1E-6/h`、`TI = 8760 h` 下的关键对照：`BM-04` 1oo2 且 `β = 0` 得 `2.55792E-5`（SIL 4，RRF 39094）；`BM-05` `β = 0.05` 得 `2.42085228E-4`（SIL 3，RRF 4131）；`BM-06` `β = 0.10` 得 `4.58719152E-4`（SIL 3，RRF 2180）；`BM-07` 2oo3 且 `β = 0.05` 得 `2.88255684E-4`（SIL 3，RRF 3469）。同一架构下 β 从 0 增至 0.05 即令 PFDavg 上升约一个数量级、SIL 从 4 降到 3，说明共因项 `β × λ_DU × TI / 2` 构成冗余收益的上限；[README.md](上游原文/sil-reference-cases/README.md) 还说明 28 个参考算例覆盖诊断、修复时间、β_D、部分行程测试、高需求 PFH、1oo2D 与冗余支路合并等更完整模型，本页不展开其数值。

### 2.3 冗余表决与误动作停机之间的取舍

1oo1 在单通道危险失效发生时无法执行 SIF；1oo2（任一通道要求动作即动作）提高安全性但增加误动作停机概率；2oo3（三取二）在安全性与可用性之间折中，其独立失效项系数由 1oo2 的 `1/3` 变为 `1`，而共因项与 1oo2 相同（见上表）。因此表决结构的选择不是「通道越多越好」，而需同时校核 PFDavg、误动作率、共因隔离与检验测试周期；[formulas.md](上游原文/sil-reference-cases/docs/formulas.md) 的「Tolerance」说明公式算例接受 0.1% 相对容差，SIL 区间必须精确匹配，RRF 取四舍五入整数，并强调完整模型（诊断覆盖率、修复时间、数值或马尔可夫模型）可能给出不同但合理的结果。

### 2.4 SIS 与 BPCS 分离机制（文档核对口径）

SIS 与 BPCS 分离的核心是把「正常过程控制」与「把过程带入安全态」划分为独立防线：按独立程度从低到高，可体现为独立控制器与 I/O 机柜、独立网络与通信路径、独立电源与仪表气源、独立工程站与账户/变更管理、独立校验测试与旁路审批流程；SIS 动作在安全优先级上应能越过 BPCS 指令并最终作用于最终元件。分离不足会把 BPCS 的失效、工程改动或网络入侵共因传播到 SIF 全链路，直接抵消 1oo2/2oo3 表决带来的 PFDavg 收益，对应上节 β 项增大的工程后果。

本页不写死具体条款号、独立性等级名称、旁路/复位时限或 SIL 验证周期：IEC 61508 与 IEC 61511 正文未取得，具体合规判定、SIL 定级与验证活动须由具备资质的人员按采购的标准正式版、SRS（安全要求说明书）与控制器安全手册执行，写卡时核对。

### 2.5 校验测试周期与共因参数的敏感性

[formula-cases.csv](上游原文/sil-reference-cases/cases/formula-cases.csv) 的算例把参数变化与 PFDavg 的对应关系量化到可复算的精度，便于理解「仅靠增加冗余不能替代共因隔离与检验测试」：

| 算例 | 架构与输入要点 | 期望 PFDavg | SIL / RRF | 说明 |
| --- | --- | --- | --- | --- |
| `BM-01` | 1oo1，λ_DU=1E-6/h，TI=8760 h，完美测试 | `4.38E-3` | SIL 2 / 228 | `λ_DU × TI / 2` 基准 |
| `BM-02` | 1oo1，TI=4380 h | `2.19E-3` | SIL 2 / 457 | 测试周期减半，PFDavg 近似减半 |
| `BM-03` | 1oo1，覆盖率 c=0.9，任务时间 131400 h | `1.0512E-2` | SIL 1 / 95 | 非完美测试引入任务时间项，等级下降 |
| `BM-04` | 1oo2，β=0 | `2.55792E-5` | SIL 4 / 39094 | 理想独立双通道上限 |
| `BM-05` | 1oo2，β=0.05 | `2.42085228E-4` | SIL 3 / 4131 | 5% 共因即损失一个 SIL |
| `BM-06` | 1oo2，β=0.10 | `4.58719152E-4` | SIL 3 / 2180 | 共因项继续主导 |
| `BM-07` | 2oo3，β=0.05 | `2.88255684E-4` | SIL 3 / 3469 | 与 1oo2 同 β 下的表决折中 |
| `BM-08` | 1oo2，β=0.05，TI=17520 h | `5.30340912E-4` | SIL 3 / 1886 | 周期加倍削弱冗余收益 |
| `BM-12` | 三个子系统串联 | `2.20993E-4` | SIL 3 / 4525 | 各子系统占比 85.0% / 12.0% / 3.0% |

上述数值来自 [formula-cases.csv](上游原文/sil-reference-cases/cases/formula-cases.csv) 与 [README.md](上游原文/sil-reference-cases/README.md)，仅用于工程近似与工具自检，不构成具体 SIF 的 SIL 认证结论；[docs/formulas.md](上游原文/sil-reference-cases/docs/formulas.md) 说明完整模型还需考虑诊断覆盖率、修复时间与误动作停机。

### 2.6 SIS 与 BPCS 分离核对维度

| 维度 | 分离目标 | 失效/共因传播表现 | 写卡时核对项 |
| --- | --- | --- | --- |
| 控制器与 I/O | SIS 逻辑求解器独立于 BPCS PLC，SIF 传感器与最终元件不共用普通控制 I/O | 共享 I/O 模块或网络使 BPCS 故障直接阻断 SIF | 机柜接线图、I/O 清单、控制器型号与固件 |
| 网络与通信 | SIS 工程/安全网络与 BPCS 网络分区，跨区访问受控 | 同一工程网段使 BPCS 侧入侵可直达 SIS 工程口 | 网络拓扑、防火墙策略、跳板机清单 |
| 电源与环境 | 独立供电与必要时的独立仪表气源 | 共用电源故障同时瘫痪两层防线 | 供电单线图、UPS 与冗余测试记录 |
| 工程与账户 | 独立工程站、账户与变更审批（MOC） | 共用管理员账户或共享工程站扩大共因 | 账户清单、策略导出、审计日志配置 |
| 测试与旁路 | 校验测试、旁路/强制有审批与限时恢复 | 长期旁路使表决结构降级而未被记录 | 旁路工单、测试规程与 SOE 时间线 |

## 3. 检测观测与核对清单

- 信号（SIS 工程与运行面）：安全控制器与工程站之间的工程协议会话（如 TriStation UDP 1502，见 [Triton复盘.md](../OT恶意软件与案例/Triton复盘.md)）、程序上传/下载/追加、逻辑求解器运行/停止/编程模式切换、SIF 旁路/强制/复位与校验测试完成标志、冗余通道状态不一致或单通道离线、最终元件动作与过程变量不匹配的告警。具体端口与服务名仅按现场设备与厂商手册核对。
- 日志与事件字段：SIS 工程站与控制器审计日志（程序变更、账户登录、模式切换、旁路起止、校验测试结果）、BPCS/SIS 边界防火墙与跳板机日志、DCS 报警与事件顺序记录（SOE）时间戳；上述日志的文件路径、事件 ID 与字段名写卡时核对，不预设某一厂商格式。
- 量化核对口径：需要评估 SIF 是否达到目标 SIL 时，按 [formulas.md](上游原文/sil-reference-cases/docs/formulas.md) 核对 λ_DU、TI、c、β、任务时间 T 与需求模式，确认完整模型还是简化近似；边界值按 `[下界, 上界)` 判定，不用浮点比较边界（[check.py](上游原文/sil-reference-cases/check/check.py) 第 15–16、26–30 行）。
- 误报边界：计划内校验测试会产生旁路、强制与通道状态变化；冗余降级（单通道维修）会临时改变有效表决结构但属于受控状态；控制器模式切换与程序下载在检修工单内属正常；仅凭网络流量中的工程协议无法判断下载内容是否恶意，须与工单及审计记录对齐。

| 观测面 | 优先信号 | 字段/口径 | 主要误报边界 |
| --- | --- | --- | --- |
| SIS 工程通道 | 工程协议会话、程序上传/下载/追加、模式切换 | 端口与事件 ID 按现场设备手册核对 | 计划内工程变更与校验测试 |
| 表决健康度 | 冗余通道离线、通道状态不一致、有效表决结构降级 | 控制器诊断与 SOE 记录（写卡时核对） | 单通道维修的受控降级 |
| 旁路/强制 | SIF 旁路或强制启停、未按时恢复 | 旁路工单、控制器审计与 MOC 记录 | 已审批的检修旁路 |
| 安全态动作 | 最终元件动作与 BPCS 指令/过程变量不匹配 | SOE 时间戳、BPCS 与 SIS 日志对齐 | 工艺扰动引发的正常联锁跳闸 |
| SIL 数值核对 | λ_DU、TI、c、β、T 与目标区间 | 精确分数边界 `[下界, 上界)`，见 [check.py](上游原文/sil-reference-cases/check/check.py) | 完整模型与简化近似的口径差异 |

- ATT&CK ID（已由 MITRE ATT&CK for ICS 运动 C0030 页面核对，见 [MITRE-ATT&CK-C0030-Triton.html](../OT恶意软件与案例/上游原文/文档/MITRE-ATT&CK-C0030-Triton.html)）：ICS `T0843.003`（Program Download: Program Append）、`T1692.001`（Unauthorized Message: Command Message）、`T0872`（Indicator Removal on Host）、`T0828`（Loss of Productivity and Revenue）、`T0886`（Remote Services）、`T0859`（Valid Accounts）；其余未核对的 SIS 专用技术 ID 写卡时核对。

## 4. 来源与许可

- 来源：SILProof / silproofengineering-ui/sil-reference-cases（<https://github.com/silproofengineering-ui/sil-reference-cases>），库内 [上游原文/sil-reference-cases/](上游原文/sil-reference-cases/)；固定提交 `dcdb965dcc990dbed5c7c759fe7a3633505d3c36`（`main` 浅克隆，无 tag）；取得 2026-12-24；许可代码 `check/` 为 MIT（[LICENSE](上游原文/sil-reference-cases/LICENSE)），`cases/` 与 `docs/` 为 CC BY 4.0（[LICENSE-DATA](上游原文/sil-reference-cases/LICENSE-DATA)，署名「SIL reference cases, SILProof」）。第三方许可文件原样保留，**独立归档，不并入自写 MIT 内容**。
- 未取得的上游原文：IEC 61508 与 IEC 61511 标准正文（IEC 付费标准）及厂商 SIS 控制器认证手册，本次未取得、未复制标准条款文本或表格；所有条款号与合规性要求均标「写卡时核对」，不伪造条款编号或认证数值。
- 自写正文：项目补写，MIT 许可；适用条件：仅静态摘录开源算例的 PFDavg 公式、SIL 区间与表决假设用于机制学习与检测核对，不运行检查器、不用于实际 SIL 认证或替代资质机构评估；现场安全决策以采购标准正式版、SRS 与设备手册为准。
- 证据状态：静态摘录。
