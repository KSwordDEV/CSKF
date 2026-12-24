# 可复算结果

[逐点模型](points.json)包含 98 个驱动位置和 33 个 EXE 对照位置。[统计汇总](summary.json)包含逐位响应、标志、前序、写入覆盖、示范事件和节统计。字段 `slot_to_reg` 只汇总来自栈槽的寄存器，`transfer` 在每个点给出来源。

在实验根目录运行 `python3 -B scripts/reproduce.py --out my-run` 可从 [data](../data/README.md) 重新计算。运行 `python3 -B scripts/test_analysis.py` 会逐对象比较结果，并检查反例。

结果仅适用于[报告](../README.md)列出的观测条件。2026 年 12 月 22 日，MIT 许可。

<!-- kb-navigation:start -->

- [points.json](points.json)
- [summary.json](summary.json)

<!-- kb-navigation:end -->
