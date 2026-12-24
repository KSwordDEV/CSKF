# 隐私攻击：重识别、k-匿名与差分隐私（R-AUDIT-56）

范围：发布数据的重识别路径与准标识符、k-匿名/ℓ-多样性/t-接近性与差分隐私的参数和失效条件、发布数据评估与合规边界。本文用于自有或授权数据集的发布前隐私评估，不写针对真实个人外部数据的重识别执行步骤。

证据状态：**静态摘录**（google/differential-privacy 源码与文档）+ **文档核对**（ARX 官方公开隐私模型页面）。未在本机对任何真实数据集执行重识别或匿名化变换，未计算实测风险数值。

## 1. 机制与材料拆解

### 1.1 披露威胁、属性分类与攻击者模型

上游文档：[ARX-Privacy-Criteria.html](上游原文/ARX-Privacy-Criteria.html)（ARX Data Anonymization Tool《Privacy models》，原始 URL `https://arx.deidentifier.org/overview/privacy-criteria/`，抓取日期 2026-12-24）。

- 三类披露威胁：ARX 列出 `Membership disclosure`（链接后判定某个人是否在数据集中）、`Attribute disclosure`（无需链接到具体条目即可推导敏感属性）、`Identity disclosure (or re-identification)`（把个人链接到特定记录）。原文对身份披露的说明：`"Identity disclosure (or re-identification) means that an individual can be linked to a specific data entry. This is a serious type of attack, as it has legal consequences for data owners according to many laws and regulations worldwide."`
- 字段分类：ARX 将输入属性分为 `Identifying attributes`（如姓名、社保号，直接删除）、`Quasi-identifying attributes`（`"can in combination be used for re-identification attacks"`，如性别、出生日期、邮编，需变换）、`Sensitive attributes`（`"encode properties with which individuals are not willing to be linked with"`，保留原值但可加 ℓ-多样性或 t-接近性约束）与 `Insensitive attributes`。
- 攻击者模型：`prosecutor`（已知目标在集中）、`journalist`（针对特定个人但不预设成员关系）、`marketer`（不针对特定个人，追求重识别较大比例记录）。同一份数据在不同模型下的风险结论不同，评估须先声明模型。

### 1.2 k-匿名、ℓ-多样性与 t-接近性

仍见 [ARX-Privacy-Criteria.html](上游原文/ARX-Privacy-Criteria.html)：

- k-匿名定义摘录：`"is k-anonymous if each record cannot be distinguished from at least k-1 other records regarding the quasi-identifiers. Each group of indistinguishable records forms a so-called equivalence class."` 即每条记录在准标识符上至少与 `k-1` 条记录不可区分；k 越大等价类越大，但泛化/抑制越强、数据效用越低。
- 失效条件：k-匿名只在 prosecutor 模型下约束身份披露，不约束等价类内敏感属性分布；当同一等价类敏感值高度同质（同质攻击）或与外部背景知识结合时，即使满足 k-匿名也可能发生属性披露。ARX 用 `ℓ-Diversity` 要求每个等价类的敏感属性至少有 `ℓ` 个「well represented」取值（含 distinct、recursive-(c, ℓ)、entropy 变体），用 `t-Closeness` 要求类内敏感值分布与全表分布的距离（earth mover's distance）不超过 `t`。
- 人口唯一性估计边界：ARX 明确注明 `"Methods for estimating population uniqueness assume that the dataset is a uniform sample of the population. If this is not the case, results may be inaccurate."` 非均匀抽样数据上的唯一性估计不能直接作为合规结论。

### 1.3 差分隐私的参数、组合与失效条件

上游文档：[differential_privacy.md](上游原文/google-differential-privacy-4e26aa02/differential_privacy.md)；上游代码：[dp_event.py](上游原文/google-differential-privacy-4e26aa02/python/dp_accounting/dp_accounting/dp_event.py)、[privacy_accountant.py](上游原文/google-differential-privacy-4e26aa02/python/dp_accounting/dp_accounting/privacy_accountant.py)（google/differential-privacy，commit `4e26aa021b243916e0a38f3c407fcac6b7024672`）。

- 与 k-匿名的失效差异（`differential_privacy.md` 第 3–9 行）摘录：`"Unlike other anonymization schemes (such as k-anonymity) that completely fail once too much data is released, differential privacy degrades slowly when more data is released."` 差分隐私用 ε（隐私损失上界）与 δ（例外概率）显式记账，而非依赖等价类大小。
- 核心前提（同文件第 22–38 行）：`partition` 是按聚合条件划分的数据子集；`privacy unit` 是要保护的实体（个人，或「个人+场所」等复合单位）；`contribution bounding` 限制单个实体的贡献，`"protecting unbounded contributions would require adding infinite noise."` 未做贡献上界是参数失效的首要原因。
- 事件与参数校验：`dp_event.py` 的 `EpsilonDeltaDpEvent`（第 312–328 行）校验 `_validate_nonnegative(self.epsilon, 'epsilon')` 与 `_validate_in_zero_to_one(self.delta, 'delta')`；机制事件还包括 `RandomizedResponseDpEvent`（第 290–309 行）、`GaussianDpEvent`（第 332 行）、`LaplaceDpEvent`（第 347 行）与 `DiscreteGaussianDpEvent`（第 385 行）；组合事件 `SelfComposedDpEvent`（第 424 行）、`ComposedDpEvent`（第 442 行）与 `ParallelComposedDpEvent`（第 453 行）区分顺序与并行组合。
- 非 DP 操作的硬失效：`NonPrivateDpEvent`（第 269–275 行）原文：`"All `PrivacyAccountant`s should return infinite epsilon/delta when encountering a `NonPrivateDpEvent`."` 即一次未记账的明文查询或后处理泄露即可使整条预算声明失效。
- 预算累计：`PrivacyAccountant.compose`（`privacy_accountant.py` 第 101–130 行）按 `event` 与 `count` 更新 `_ledger`；`get_epsilon(target_delta)`（第 138 行）与 `get_delta(target_epsilon)`（第 148 行）输出累计预算。同一底层数据被反复发布或重复查询时，必须把全部事件记入账本并声明 `NeighboringRelation`（第 26 行）。

### 1.4 发布数据评估与合规边界

- 评估顺序：先按属性分类删除标识字段、识别准标识符与敏感属性；再分别报告 k-匿名等价类最小规模、ℓ-多样性/ t-接近性达标情况、以及差分隐私累计 `(ε, δ)` 与贡献上界；三类指标不可互相替代。
- 合规边界：k-匿名或差分隐私达标不等于取得个人信息发布授权；发布前须完成数据最小化、用途限定、留存期限与授权审批，评估产物只存聚合统计，不存可回连到个人的原始记录。
- 发布版本控制：每次准标识符集合、泛化层级或 `(ε, δ)` 预算变更后重新出具评估报告；对外提供多个视图时，须把跨视图可链接字段一并纳入准标识符集合与预算账本。

### 1.5 参数选择与失效条件对照

| 模型/参数 | 约束对象 | 典型失效条件 | 评估输出 |
| --- | --- | --- | --- |
| k-匿名 `k` | 准标识符等价类最小规模 | 等价类内敏感值同质、外部背景知识可缩小候选集、准标识符选择遗漏可链接字段 | `min_equivalence_class_size`、`unique_record_count` |
| ℓ-多样性 `ℓ` | 每个等价类敏感值多样性 | 敏感值分布高度偏斜导致「well represented」定义不达标；递归变体受主值频率限制 | `distinct_values_per_class`、所选变体与参数 |
| t-接近性 `t` | 类内敏感值分布与全表分布距离（EMD） | 全表分布本身已泄露或类内样本过少，距离估计不稳定 | `emd_distance`、`t_target` |
| 差分隐私 `(ε, δ)` | 单次/累计随机机制的隐私损失 | 无贡献上界、混入 `NonPrivateDpEvent`、反复查询未入账、`δ` 超出样本量倒数尺度、`NeighboringRelation` 与真实保护单位不符 | 账本 `cumulative_epsilon`、`cumulative_delta`、`contribution_bound` |

参数选择原则：先定义保护实体与攻击者模型，再按发布用途选择模型与参数；k/ℓ/t 报告等价类与分布统计，差分隐私报告完整账本。两类结论不能互相折算，也不能用单一阈值宣称「已匿名化」。

## 2. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| 准标识符异常唯一或小等价类 | 发布前评估报告 `quasi_identifiers`、`min_equivalence_class_size`、`unique_record_count`、`records_total`、`k_target` | 稀疏业务表天然小等价类；须结合抽样率与人口唯一性估计假设核对，不把估计值当事实 | 写卡时核对 |
| 等价类内敏感值同质 | 评估报告 `sensitive_attribute`、`distinct_values_per_class`、`l_target`、`t_target`、`emd_distance` | 低基数敏感属性（二元字段）天然易同质；需按类别与业务含义设阈值 | 写卡时核对 |
| 差分隐私预算超支或未记账操作 | 隐私账本 `event_type`、`noise_mechanism`、`epsilon`、`delta`、`sensitivity`、`contribution_bound`、`neighboring_relation`、`cumulative_epsilon`、`target_delta` | 并行组合与不相交分区可能不累加预算；须按账本的 `ComposedDpEvent`/`ParallelComposedDpEvent` 结构判断 | 写卡时核对 |
| 发布后异常关联查询 | 数据服务审计 `requester`、`query_filter`、`joined_dataset_ref`、`result_row_count`、`timestamp` | 合法统计报表同样按多字段筛选；按授权用途与行规模基线降噪 | 写卡时核对 |

核对清单（仅授权数据集离线核对，不写实测结论）：

- [ ] 记录字段分类结果（标识/准标识/敏感/不敏感）与声明的攻击者模型（prosecutor/journalist/marketer）。
- [ ] 分别核对 k、ℓ、t 的定义、达标范围与数据效用损失；注明等价类规模分布而非只报最小值。
- [ ] 核对差分隐私的隐私单位、贡献上界、邻接近关系、`(ε, δ)` 与账本中全部组合事件；确认无 `NonPrivateDpEvent` 混入。
- [ ] 核对上表字段在本机评估工具与日志中是否落盘；ATT&CK ID 写卡时核对，不凭猜测回填。

### 2.1 误报治理与证据边界

- 等价类过小是结构信号而非重识别成功证据：若数据仅在受控内部使用、已有访问控制且外部无可用准标识符链接表，风险需按实际背景知识重新评估。
- 人口唯一性估计依赖均匀抽样假设（见 ARX 页面注记）；非均匀抽样、分层抽样或去重后的发布片不能照搬估计值。
- 差分隐私的 `epsilon`/`delta` 是相对特定 `NeighboringRelation` 的保证；更换保护单位（例如从「个人」改为「个人+场所」）后必须重新计算，不能沿用旧账本结论。
- 本文未记录本机匿名化前后的实测风险数值或误报率；所有指标口径仅用于离线核对与文档核对。

## 3. 来源与许可

- 上游代码与文档：google/differential-privacy，commit `4e26aa021b243916e0a38f3c407fcac6b7024672`，来源 `https://github.com/google/differential-privacy`；取得时间 2026-12-24；许可 Apache-2.0（见归档 `LICENSE`），**独立归档，不并入自写 MIT 内容**。
- 上游公开页面：ARX Data Anonymization Tool《Privacy models》，URL `https://arx.deidentifier.org/overview/privacy-criteria/`，抓取日期 2026-12-24；页面版权 `© 2026 ARX Developers`，页面未见单独开源许可声明，**独立归档，不并入自写 MIT 内容**。
- 库内归档：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)、[LICENSE](上游原文/google-differential-privacy-4e26aa02/LICENSE)、[differential_privacy.md](上游原文/google-differential-privacy-4e26aa02/differential_privacy.md)、[dp_event.py](上游原文/google-differential-privacy-4e26aa02/python/dp_accounting/dp_accounting/dp_event.py)、[privacy_accountant.py](上游原文/google-differential-privacy-4e26aa02/python/dp_accounting/dp_accounting/privacy_accountant.py)、[ARX-Privacy-Criteria.html](上游原文/ARX-Privacy-Criteria.html)。
- 本文为项目原创补写，采用 MIT 许可；适用条件：仅用于自有或授权数据集的发布前评估与教学，评估结论须由数据治理流程复核。证据状态：**静态摘录**（google/differential-privacy）、**文档核对**（ARX 官方页面）。
