# Night Shift V6 · Low Tide

- **样本类型**　Crackmes.one 公开逆向练习，Windows x64 控制台程序。
- **分析要点**　读出双槽算术虚拟机的指令，从 66 个距离还原拼块约束，再沿 32 个节点恢复闭合路线。
- **验证结果**　原始 x64 `main` 在 Unicorn 中输出 `ACCEPTED` 并返回 0。两次单字符改动均被拒绝。未在原生 Windows 上运行。
- **材料范围**　收录原创分析和三个脚本。静态分析只读文件，模拟验证需显式运行第三个脚本。题目原包和 EXE 由作者提供。

## 文档与脚本

- [深入静态分析报告](深入静态分析报告.md)记录样本指纹、地址、数学约束、解答和对照结果。
- [纯静态逆向分析方法论与实操指南](纯静态逆向分析方法论与实操指南.md)从第一条指令开始，给出复现命令、数值检查点和常见误读。

### 离线分析脚本与验证

| 文件 | 用途 | 依赖 |
| --- | --- | --- |
| [01_dump_vm.py](scripts/01_dump_vm.py) | 输出两段虚拟机的 393 条伪指令 | Python 3.9+ 标准库 |
| [02_solve.py](scripts/02_solve.py) | 读取数据表，计算两段输入并检查候选数量 | Python 3.9+ 标准库 |
| [03_verify_main.py](scripts/03_verify_main.py) | 可选，模拟原始 x64 主函数及两个对照输入 | Python、Unicorn 2.1.4 |

<!-- kb-navigation:start -->

- [scripts/](scripts/README.md)
- [深入静态分析报告.md](深入静态分析报告.md)
- [纯静态逆向分析方法论与实操指南.md](纯静态逆向分析方法论与实操指南.md)

<!-- kb-navigation:end -->

## 来源与许可

- danky222，[Night Shift V6: Low Tide](https://crackmes.one/crackme/6b1efe2e2c7537120cbe9343)，Windows x64 版，2026-12-22 UTC 取得。
- 本库原创说明与配套代码采用 [MIT](../../../../../LICENSE)。题目再分发许可待核实，此处只链接作者发布页。
