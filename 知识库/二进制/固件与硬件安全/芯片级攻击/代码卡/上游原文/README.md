# 上游原文：ChipWhisperer 5.7.0（CPA 与泄漏模型）

本目录归档 [DPA-CPA与ChipWhisperer.md](../DPA-CPA与ChipWhisperer.md) 静态摘录的 ChipWhisperer 分析侧源码与许可文件。

- 来源项目：ChipWhisperer（NewAE Technology）
- 来源 URL：`https://github.com/newaetech/chipwhisperer`（tag `5.7.0`）
- 固定提交：`d38eae52080fab801624e905046a5ee042da560f`
- 取得时间：2026-12-24（`git clone --depth 1 --branch 5.7.0`）
- 许可：仓库默认 `LICENSE.txt` 为 Apache-2.0；已复制的 `analyzer` 目录各 `.py` 文件头单独声明 `GPL-3.0-or-later`。以各文件头为准，许可全文保留 `LICENSE.txt`；**独立归档，不并入自写 MIT 内容**。
- 适用条件：仅用于 AES-128 功耗迹相关性分析与波形对齐的静态核对和教学推导；未编译、未运行硬件采集。

| 相对路径 | 用途 |
| --- | --- |
| `ChipWhisperer/software/chipwhisperer/analyzer/attacks/cpa_new.py` | `CPA` 封装类：`trace_range`、`point_range`、`subkey_list`、`run()` 参数传递 |
| `ChipWhisperer/software/chipwhisperer/analyzer/attacks/cpa_algorithms/progressive.py` | `CPAProgressiveOneSubkey.oneSubkey`：增量协方差与 Pearson 相关系数计算 |
| `ChipWhisperer/software/chipwhisperer/analyzer/attacks/models/AES128_8bit.py` | `AESLeakageHelper` 与 AES-128 S 盒输出汉明重量泄漏模型 |
| `ChipWhisperer/software/chipwhisperer/analyzer/preprocessing/resync_cross_correlation.py` | `ResyncCrossCorrelation`：参考迹互相关对齐 |
| `ChipWhisperer/software/chipwhisperer/analyzer/attacks/coefficient_vs_trace_number.py` | 相关系数随迹数增长的增量统计与公式说明 |
| `ChipWhisperer/LICENSE.txt` | 仓库默认许可文本（Apache-2.0；部分源文件另有 GPL-3.0-or-later 文件头） |

SHA-256 清单见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。
