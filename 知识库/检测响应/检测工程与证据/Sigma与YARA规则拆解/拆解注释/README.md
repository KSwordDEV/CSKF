# H2 拆解注释索引

本目录对归档在 [上游原文](../上游原文/README.md) 中的核心源码与典型规则进行逐段中文拆解，所有行号均与固定提交归档文件一一对应。

| 拆解文档 | 对应上游原文 | 拆解重点 |
| --- | --- | --- |
| [Sigma 修饰符与管道转换拆解](Sigma修饰符与管道转换拆解.md) | `pySigma/modifiers.py`、`pySigma/pipeline.py`、`pySigma/correlations.py` | 修饰符类继承链、`base64offset`/`windash`/`all` 实现与管道处理顺序 |
| [YARA 原子提取与 PE 模块拆解](YARA原子提取与PE模块拆解.md) | `yara/atoms.c`、`yara/ahocorasick.c`、`yara/pe.c` | 启发式原子质量公式、短板效应、AC 失败指针构建与 `imphash`/`imports` |
| [库内规则实例逐段注释](库内规则实例逐段注释.md) | `sigma/*.yml`、`yara-rules/JJencode.yar` | Windows 注册表规则、Zeek HTTP 规则与历史 YARA 混淆规则的逐段剖析 |

<!-- kb-navigation:start -->

- [Sigma修饰符与管道转换拆解.md](Sigma修饰符与管道转换拆解.md)
- [YARA原子提取与PE模块拆解.md](YARA原子提取与PE模块拆解.md)
- [库内规则实例逐段注释.md](库内规则实例逐段注释.md)

<!-- kb-navigation:end -->
