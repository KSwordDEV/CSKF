# Spaghetti · Linux 与 Windows 二进制对照

同一份练习提供两种 x86-64 构建。展开后，两版的初始化数据约占各自文件的 98%。将数据按 4 KiB 切块，双向各有 262 / 263 块完全匹配。把代码按 256 字节切块，两边都没有找到完整匹配。本文用文件头、导入表和单字节 I/O 的反汇编解释这组差异。

## 文档与脚本

- [深入静态分析报告](深入静态分析报告.md)从文件布局、依赖、调用约定和栈展开信息比较两个构建。
- [纯静态逆向分析方法论与实操指南](纯静态逆向分析方法论与实操指南.md)给出核查命令、参数判读和复测标准。
- [结构统计脚本](scripts/01_compare.py)使用 Python 3.9+ 标准库，仅接受记录在案的样本，仅读取文件。
- [实测数据](measurements.json)保留四个文件的 SHA-256、结构统计和双向块匹配结果。

<!-- kb-navigation:start -->

- [scripts/](scripts/README.md)
- [measurements.json](measurements.json)
- [深入静态分析报告.md](深入静态分析报告.md)
- [纯静态逆向分析方法论与实操指南.md](纯静态逆向分析方法论与实操指南.md)

<!-- kb-navigation:end -->

## 来源与许可

- aj21h，[Spaghetti](https://crackmes.one/crackme/69f4d57e2b3df128c1df5ab7)，2026-05-01 发布，2026-12-22 UTC 取得。适用于报告标明的 Linux 与 Windows x86-64 样本。题包再分发许可待核实，仅链接作者发布页。
- 本文与配套脚本为原创，采用 [MIT](https://github.com/KSwordDEV/CSKF/blob/main/LICENSE)。格式与接口规范在报告对应段落列出，2026-12-22 UTC 查阅。未转载上游正文，未附带可执行文件。
