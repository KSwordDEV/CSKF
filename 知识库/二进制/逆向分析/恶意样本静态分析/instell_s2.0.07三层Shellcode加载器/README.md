# instell_s2.0.07三层Shellcode加载器

- 风险定性：极高危（多阶段 Shellcode 加载器）
- 分析要点：伪装剪映数字签名、三层 Shellcode 静态解包与载荷还原
- 安全说明：本目录仅收录纯静态分析报告、逆向方法论与离线分析脚本，不包含任何恶意软件原始二进制或加密样本包。

## 文档与脚本

- [深入静态分析报告](深入静态分析报告.md)
- [纯静态逆向分析方法论与实操指南](纯静态逆向分析方法论与实操指南.md)

### 离线分析脚本与静态产物

- [01_unpack_3stage_shellcode.py](scripts/01_unpack_3stage_shellcode.py)

<!-- kb-navigation:start -->

- [scripts/](scripts/README.md)
- [深入静态分析报告.md](深入静态分析报告.md)
- [纯静态逆向分析方法论与实操指南.md](纯静态逆向分析方法论与实操指南.md)

<!-- kb-navigation:end -->

## 来源与许可

- 类型：本库原创纯静态恶意样本分析报告与离线复现脚本
- 整理日期：2026-12-21
- 许可：MIT（见仓库根目录 [LICENSE](../../../../../LICENSE)）
