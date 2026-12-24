# 实验脚本

[实操教程](../实操教程.md) · [换样本](../观测格式.md) · [数据表](../data/README.md)

从实验根目录运行，使用 Python 3.9 以上的标准库。脚本不会安装依赖或访问网络。

| 脚本 | 用途 | 可替换的输入 |
| --- | --- | --- |
| [profile_pe.py](profile_pe.py) | 读取文件摘要、PE 头和节统计 | PE32 与 PE32+，内存版上限 256 MiB |
| [convert.py](convert.py) | 转换 JSONL 格式，生成教学用状态 | 新样本的前后状态或合成练习 |
| [lesson.py](lesson.py) | 把某个位置的控制变量并排显示 | 添加 `--file` 指向另一张 CSV |
| [infer.py](infer.py) | 用五行筛选唯一表达式，再检查其余各行 | 满足[输入契约](../观测格式.md)的 CSV |
| [reproduce.py](reproduce.py) | 逐条检查主实验、逐位干预、标志、事件和对照表 | 本报告的成套数据 |
| [test_analysis.py](test_analysis.py) | 用已知例子、故意改坏的副本与参考结果测试分析器 | 内置 18 项 |

建议阅读顺序为 `lesson.py`、`infer.py` 中的 `investigate`、`reproduce.py` 中的 `check_bits` 与 `check_detail`，最后看测试程序怎样保证反例不能悄悄通过。

所有脚本均为本次独立编写的离线复算程序。原始采集和复算的区别见[对照与来源](../对照与来源.md)。2026 年 12 月 22 日，MIT 许可。

<!-- kb-navigation:start -->

- [convert.py](convert.py)
- [infer.py](infer.py)
- [lesson.py](lesson.py)
- [profile_pe.py](profile_pe.py)
- [reproduce.py](reproduce.py)
- [test_analysis.py](test_analysis.py)

<!-- kb-navigation:end -->
