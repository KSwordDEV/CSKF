# 健侠全VMP3保护工具箱

- 风险定性：灰产/高风险工具（Riskware/PUA）
- 分析要点：VMProtect 3.x 加壳虚拟化、Unicorn 离线仿真脱壳、scs.dll 挑战-应答逆向、易语言双层字符串反混淆
- 安全说明：本目录仅收录纯静态分析报告、逆向方法论与离线分析脚本，不包含任何恶意软件原始二进制或加密样本包。

## 文档与脚本

- [深入静态分析报告](深入静态分析报告.md)
- [纯静态逆向分析方法论与实操指南](纯静态逆向分析方法论与实操指南.md)

### 离线分析脚本与静态产物

- [01_triage.py](scripts/01_triage.py)
- [02_inspect_eps.py](scripts/02_inspect_eps.py)
- [03_unpack_locker.py](scripts/03_unpack_locker.py)
- [04_unpack_vmp.py](scripts/04_unpack_vmp.py)
- [04b_unpack_vmp_full_iat.py](scripts/04b_unpack_vmp_full_iat.py)
- [05_inspect_unpacked.py](scripts/05_inspect_unpacked.py)
- [06_analyze_elang.py](scripts/06_analyze_elang.py)
- [07_deobf_locker.py](scripts/07_deobf_locker.py)
- [08_analyze_scs_dll.py](scripts/08_analyze_scs_dll.py)
- [09_trace_scs_vmp.py](scripts/09_trace_scs_vmp.py)
- [10_inspect_jianxiaquan.py](scripts/10_inspect_jianxiaquan.py)
- [11_deep_dump_jianxiaquan.py](scripts/11_deep_dump_jianxiaquan.py)
- [12_dump_core_strings.py](scripts/12_dump_core_strings.py)
- [13_decode_cjk_cipher.py](scripts/13_decode_cjk_cipher.py)
- [14_audit_mechanisms.py](scripts/14_audit_mechanisms.py)
- [15_dump_ui_and_hidden.py](scripts/15_dump_ui_and_hidden.py)
- [16_trace_scs_e2e.py](scripts/16_trace_scs_e2e.py)
- [17_analyze_jxq_danger.py](scripts/17_analyze_jxq_danger.py)
- [18_deep_code_audit.py](scripts/18_deep_code_audit.py)
- [19_build_textbook.py](scripts/19_build_textbook.py)
- [20_emulate_scs_export.py](scripts/20_emulate_scs_export.py)
- [21_audit_jxq_complete.py](scripts/21_audit_jxq_complete.py)
- [22_crack_scs_algo.py](scripts/22_crack_scs_algo.py)
- [23_dissect_jxq_modules.py](scripts/23_dissect_jxq_modules.py)
- [24_jxq_callgraph_and_ui.py](scripts/24_jxq_callgraph_and_ui.py)

<!-- kb-navigation:start -->

- [scripts/](scripts/README.md)
- [深入静态分析报告.md](深入静态分析报告.md)
- [纯静态逆向分析方法论与实操指南.md](纯静态逆向分析方法论与实操指南.md)

<!-- kb-navigation:end -->

## 来源与许可

- 类型：本库原创纯静态恶意样本分析报告与离线复现脚本
- 整理日期：2026-12-21
- 许可：MIT（见仓库根目录 [LICENSE](../../../../../LICENSE)）
