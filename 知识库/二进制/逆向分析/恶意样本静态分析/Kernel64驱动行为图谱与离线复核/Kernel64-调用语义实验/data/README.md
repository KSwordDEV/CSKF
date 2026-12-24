# 实验输入

[报告](../README.md) · [字段说明](../观测格式.md) · [采集范围](../对照与来源.md)

| 文件 | 数据量 | 来源和用途 |
| --- | ---: | --- |
| [identity.json](identity.json) | 2 个文件 | 输入 PE 的 SHA-256、架构和节表 |
| [histograms.json](histograms.json) | 2 组各 6 节 | 每个节 256 个频数和整节摘要，无原始节字节 |
| [reference.csv](reference.csv) | 6 行 | 原作者固定版本中的数值，出处见对照页 |
| [trace.csv](trace.csv) | 2,156 行 | 驱动 98 个位置，两组各 11 个条件 |
| [slots.csv](slots.csv) | 13,056 行 | 单比特干预。before 与 after 表示基线和变体的输入槽值，输出列记录两次测量的差异 |
| [flags.csv](flags.csv) | 12,544 行 | 每个点两组各 64 个算术标志组合 |
| [detail.jsonl](detail.jsonl) | 48 行 | 六个示范点的数值与访问事件。s 为栈，r 为映像数据区域，非栈地址已省略 |
| [precheck.csv](precheck.csv) | 98 行 | 相邻字节候选、普通续接和基于观测续接的区间遍历结果 |
| [context.csv](context.csv) | 98 行 | 补查的前序和直接引用。uncertain 表示没有可唯一指定的线性前驱 |
| [control.csv](control.csv) | 396 行 | EXE 33 个普通调用，两组各 6 行 |
| [classroom.jsonl](classroom.jsonl) | 12 行 | 合成练习，由 `convert.py --demo` 生成，未计入样本实测 |

数据表按 UTF-8 读取。CSV 数量均不含表头。计数有不同的单位，逐事件表是示例子集。引用与许可见[来源](../对照与来源.md)。

<!-- kb-navigation:start -->

- [histograms.json](histograms.json)
- [identity.json](identity.json)

<!-- kb-navigation:end -->
