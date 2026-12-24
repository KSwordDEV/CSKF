# 重识别与 k-匿名发布评估

范围：针对自有或授权数据集的发布前评估，梳理准标识符链接、singling-out 与属性推断路径，给出 ARX 固定版本（`v3.9.3`）中 k-匿名、ℓ-多样性、t-接近性的源码判据与参数，以及发布数据评估判据。不写针对真实个人的外部数据重识别执行步骤，也不计算或伪造实测风险数值。上游归档见 [上游原文/](上游原文/)，校验见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

相关入口：[隐私攻击：重识别、k-匿名与差分隐私（R-AUDIT-56）](../../安全开发/应用安全工程/数据安全与隐私/隐私攻击/README.md)、[差分隐私预算审计](差分隐私预算审计.md)、[数据库与应用脱敏对照](数据库与应用脱敏对照.md)、[令牌化与FPE机制](令牌化与FPE机制.md)。

## 1. 机制与材料拆解

### 1.1 披露路径与属性分类

上游文档：[ARX-Privacy-Criteria.html](上游原文/ARX-Privacy-Criteria.html)（ARX Data Anonymization Tool《Privacy models》，原始 URL `https://arx.deidentifier.org/overview/privacy-criteria/`，抓取日期 2026-12-24，页面版权 `© 2026 ARX Developers`）。原文摘录：

> `Identity disclosure (or re-identification) means that an individual can be linked to a specific data entry.`
>
> `Attribute disclosure may be achieved even without linking an individual to a specific item in a dataset.`
>
> `Membership disclosure means that data linkage allows an attacker to determine whether or not data about an individual is contained in a dataset.`

按字段角色拆解（本库补写对照）：

- 标识属性（姓名、证件号、账号）：发布前移除或经令牌化替换，见 [令牌化与FPE机制](令牌化与FPE机制.md)。
- 准标识符（性别、出生日期、邮编、部门等）：单独不唯一，组合后可与外部背景知识表链接；准标识符集合必须由发布方按「可获得的外部表」声明，而不是只看字段名。
- 敏感属性（诊断、薪资、处分等）：保留原值供分析，但需施加 ℓ-多样性或 t-接近性约束，防止等价类内同质推断。

三条推断路径：

1. **Singling-out（唯一化）**：某个准标识符组合只匹配一条记录；ARX 在 `KAnonymity` 中把等价类最小规模固定为 `k`，并在 [KAnonymity.java](上游原文/ARX/src/main/org/deidentifier/arx/criteria/KAnonymity.java) `:99-101` 给出 `getRiskThresholdProsecutor() { return 1d / (double)k; }`，即 `k=1` 对应 prosecutor 模型下 1.0 的重识别风险上界。
2. **链接重识别（Identity disclosure）**：攻击者用外部准标识符表与发布表做等值或泛化连接，把个体对应到具体记录；ARX 页面将 k-匿名定位为「aims at protecting datasets from re-identification in the prosecutor model」。
3. **属性推断（Attribute disclosure）**：无需锁定具体行，等价类内敏感值同质或分布偏斜即可推断；ARX 页面要求每个等价类的敏感属性至少有 ℓ 个「well represented」取值，或用 t-接近性约束类内分布与全表分布距离。

### 1.2 ARX `v3.9.3` 固定版本参数与源码判据

上游代码：`arx-deidentifier/arx`，标签 `v3.9.3`，提交 `eccacf2a4ba9c7b9d006a37f9a3c524168e6ba41`，许可 Apache-2.0（[LICENSE](上游原文/ARX/LICENSE)）。逐项引用归档源码：

| 模型 | 源码文件与行 | 原文关键段落/判据 | 参数含义 |
| --- | --- | --- | --- |
| k-匿名 | [KAnonymity.java](上游原文/ARX/src/main/org/deidentifier/arx/criteria/KAnonymity.java) `:49-52`、`:69-71`、`:99-101` | `public KAnonymity(int k)`；`getMinimalClassSize() { return k; }`；`getRiskThresholdProsecutor() { return 1d / (double)k; }` | 整数 `k >= 1`，等价类最少 `k` 条；`getRiskThresholdJournalist()`/`:83-85` 与 `getRiskThresholdMarketer()`/`:91-93` 均直接返回 prosecutor 阈值 |
| ℓ-多样性（基类） | [LDiversity.java](上游原文/ARX/src/main/org/deidentifier/arx/criteria/LDiversity.java) `:40-75` | 记录 `minSize = (int) Math.ceil(l)`（`:55`），`getRequirements()` 要求 `ARXConfiguration.REQUIREMENT_DISTRIBUTION` | 非整数 `l` 向上取整为类内最小不同值数；不同变体对「well represented」判据不同，需连同变体名报告 |
| distinct-ℓ-多样性 | [DistinctLDiversity.java](上游原文/ARX/src/main/org/deidentifier/arx/criteria/DistinctLDiversity.java) `:44-56` | `isAnonymous(...)` 返回 `entry.distributions[index].size() >= minSize` | 只数等价类内不同敏感值个数，不约束频率分布 |
| recursive-(c, ℓ)-多样性 | [RecursiveCLDiversity.java](上游原文/ARX/src/main/org/deidentifier/arx/criteria/RecursiveCLDiversity.java) `:51-54`、`:73-101` | 先检查 `d.size() < minSize` 返回 false（`:78`）；频次升序排序后，对末尾 `l` 个位置之前的低频桶求和（`:95-97`）乘以 `c` 得阈值，要求最高频 `frequencyCopy[length-1] < threshold`（`:101`） | 双参数 `c`（实数）与 `l`（整数），限制最常见敏感值占比；高偏斜数据下可能不可满足 |
| t-接近性（基类） | `src/main/org/deidentifier/arx/criteria/TCloseness.java` `:45-54`（同固定提交，未复制） | `public TCloseness(String attribute, double t)`，依赖 `ARXConfiguration.REQUIREMENT_DISTRIBUTION` | `t` 为分布距离上界，需指定敏感属性与距离度量 |
| 等距 EMD t-接近性 | [EqualDistanceTCloseness.java](上游原文/ARX/src/main/org/deidentifier/arx/criteria/EqualDistanceTCloseness.java) `:65-99` | 注释 `:75-86` 给出 `D[P, Q] = 1/2 SUM_{i in Q} (|p_i - q_i|)` 及其变形；判据 `return val <= t;` | `initialize()`/`:59-62` 从 `manager.getDistribution(attribute)` 取全表分布，类内分布与之比较 |

配置与抑制参数（同版本 `src/main/org/deidentifier/arx/ARXConfiguration.java`，按固定提交行号引用，未复制）：`create()`/`:305-307` 默认 `relMaxOutliers = 0d`/`:443` 即禁止元组抑制，`create(double suppressionLimit)`/`:316-318` 与 `setSuppressionLimit(double limit)`/`:1320-1322` 允许按百分比抑制离群元组，构造函数 `:453` 校验 `supp >= 0 && supp < 1`。发布评估须同时记录 `suppressionLimit` 与实际抑制行数，否则「满足 k/ℓ/t」可能只是把少量记录删除后的结果。

ARX 页面还给出两个易混模型：`δ-Presence` 保护成员披露（需提供 population table），`Population uniqueness` 在 marketer 模型下约束总体唯一记录比例，并明确注明：

> `Methods for estimating population uniqueness assume that the dataset is a uniform sample of the population. If this is not the case, results may be inaccurate.`

### 1.3 发布数据评估判据（机制对照）

先声明保护目标与攻击者模型，再逐层核对，三类指标不可替代：

1. **唯一化层**：报告准标识符集合、`min_equivalence_class_size`、`unique_record_count`、`records_total`、所选 `k` 与 `suppressionLimit`；`k` 不达标时区分「泛化不足」与「抑制比例过高」。
2. **链接层**：报告 prosecutor/journalist/marketer 模型下的风险阈值与估计口径；非均匀抽样或分层抽样数据不得照搬人口唯一性估计值。
3. **属性推断层**：对每个敏感属性分别报告 `distinct`/`recursive-(c,ℓ)`/`entropy` 变体与参数，以及等距 EMD 距离和 `t` 上界；低基数二元敏感属性天然易同质，应结合业务语义设置阈值而非机械套用 `ℓ >= 2`。
4. **跨版本与跨视图**：准标识符集合、泛化层级或抑制比例变更后重新出具报告；对外提供多个视图时把跨视图可链接字段合并进准标识符集合。

k/ℓ/t 达标不等于差分隐私保证，也不等于取得个人信息发布授权；差分隐私参数与预算账本见 [差分隐私预算审计](差分隐私预算审计.md) 与 [隐私攻击 README](../../安全开发/应用安全工程/数据安全与隐私/隐私攻击/README.md)。

## 2. 检测观测与核对清单

发布评估本身是离线治理动作，不涉及运行时攻击检测；下表列出评估报告与发布后审计中应落盘的核对信号。

| 信号 | 日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| 等价类过小或存在唯一记录 | 发布评估报告 `quasi_identifiers`、`k_target`、`min_equivalence_class_size`、`unique_record_count`、`records_total`、`suppression_limit`、`suppressed_rows` | 稀疏业务表天然小等价类；须结合抽样率与人口唯一性假设，不能把估计值当事实 | 写卡时核对 |
| 等价类内敏感值同质/分布偏移 | 评估报告 `sensitive_attribute`、`l_variant`、`l_target`、`c_target`、`t_target`、`emd_distance`、`distinct_values_per_class` | 二元/低基数敏感属性易同质；recursive 变体在偏斜分布下可能无解 | 写卡时核对 |
| 跨视图可链接字段变化 | 发布清单 `view_id`、`quasi_identifiers`、`generalization_hierarchy`、`release_timestamp` | 内部受控视图复用相同字段未必扩大风险，须按实际外部可链接表判断 | 写卡时核对 |
| 发布后异常关联查询 | 数据服务审计 `requester`、`query_filter`、`joined_dataset_ref`、`result_row_count`、`timestamp` | 合法统计报表同样按多字段筛选；按授权用途与行规模基线降噪 | 写卡时核对 |

核对清单：

- [ ] 记录字段分类结果（标识/准标识/敏感/不敏感）与声明的攻击者模型；准标识符集合附「假定外部可链接表」说明。
- [ ] 记录 ARX 固定版本 `v3.9.3`（提交 `eccacf2a4ba9c7b9d006a37f9a3c524168e6ba41`）、`k`、`l` 变体与 `c`/`l`、`t` 距离度量、`suppressionLimit`。
- [ ] 分别报告等价类规模分布（非仅最小值）与每个敏感属性的达标情况；注明抑制行数与信息损失。
- [ ] 核对上表字段在本机评估工具与审计日志中是否落盘；ATT&CK ID 写卡时核对，不凭猜测回填。

### 2.1 误报与证据边界

- 等价类过小是结构信号，不等于已发生重识别：若数据仅在受控内部使用、已有访问控制且外部无可用准标识符链接表，风险需按实际背景知识重新评估。
- 人口唯一性估计依赖均匀抽样假设（ARX 页面注记）；分层抽样、去重后发布片不能直接套用。
- 本文为上游源码与官方文档的静态摘录及机制对照，未在本机运行 ARX，未对任何真实数据集计算风险数值或误报率。

## 3. 来源与许可

- 上游代码：`arx-deidentifier/arx`，标签 `v3.9.3`，提交 `eccacf2a4ba9c7b9d006a37f9a3c524168e6ba41`，来源 `https://github.com/arx-deidentifier/arx`；取得时间 2026-12-24；许可 Apache-2.0（[LICENSE](上游原文/ARX/LICENSE)），**独立归档，不并入自写 MIT 内容**。归档文件：`KAnonymity.java`、`LDiversity.java`、`DistinctLDiversity.java`、`RecursiveCLDiversity.java`、`EqualDistanceTCloseness.java`（位于 `上游原文/ARX/src/main/org/deidentifier/arx/criteria/`）。
- 上游公开页面：ARX Data Anonymization Tool《Privacy models》，URL `https://arx.deidentifier.org/overview/privacy-criteria/`，抓取日期 2026-12-24；页面版权 `© 2026 ARX Developers`，未见单独开源许可声明，**独立归档，不并入自写 MIT 内容**；归档 [ARX-Privacy-Criteria.html](上游原文/ARX-Privacy-Criteria.html)。
- `ARXConfiguration.java` 的行号引用对应上述固定提交的同名源码；按单目录 2–6 个源文件与许可的归档口径，该文件未复制，行号以固定提交为准。
- 校验见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 本文为项目原创补写，采用 MIT；适用条件：仅用于自有或授权数据集的发布前离线评估，结论须由数据治理流程复核。证据状态：**静态摘录**。
