# Windows-Customization-Tool

- 风险定性：高危（Bat2Exe RC4 加密恶意工具）
- 分析要点：PE 资源提取、反汇编与 Bat2Exe RC4 载荷离线解密
- 安全说明：本目录仅收录纯静态分析报告、逆向方法论与离线分析脚本，不包含任何恶意软件原始二进制或加密样本包。

## 文档与脚本

- [深入静态分析报告](深入静态分析报告.md)
- [纯静态逆向分析方法论与实操指南](纯静态逆向分析方法论与实操指南.md)

### 离线分析脚本与静态产物

- [01_triage_pe.py](scripts/01_triage_pe.py)
- [02_extract_rsrc_and_disasm.py](scripts/02_extract_rsrc_and_disasm.py)
- [03_decrypt_b2e_rc4.py](scripts/03_decrypt_b2e_rc4.py)

<!-- kb-navigation:start -->

- [scripts/](scripts/README.md)
- [深入静态分析报告.md](深入静态分析报告.md)
- [纯静态逆向分析方法论与实操指南.md](纯静态逆向分析方法论与实操指南.md)

<!-- kb-navigation:end -->

## 来源与许可

- 类型：本库原创纯静态恶意样本分析报告与离线复现脚本
- 整理日期：2026-12-21
- 许可：MIT（见仓库根目录 [LICENSE](../../../../../LICENSE)）
