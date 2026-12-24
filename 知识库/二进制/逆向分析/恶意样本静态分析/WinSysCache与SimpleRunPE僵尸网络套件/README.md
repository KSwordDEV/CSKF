# WinSysCache与SimpleRunPE僵尸网络套件

- 风险定性：极高危（僵尸网络/代理变现/远控）
- 分析要点：ConfuserEx .NET 字符串解密、SimpleRunPE 内存加载、ProxiesPeer/ScreenConnect、OU=WU438D 伪造根证书与 Defender 排除项
- 安全说明：本目录仅收录纯静态分析报告、逆向方法论与离线分析脚本，不包含任何恶意软件原始二进制或加密样本包。

## 文档与脚本

- [深入静态分析报告](深入静态分析报告.md)
- [纯静态逆向分析方法论与实操指南](纯静态逆向分析方法论与实操指南.md)

### 离线分析脚本与静态产物

- [decrypt_confuserex_strings.py](scripts/decrypt_confuserex_strings.py)
- [RuntimeHost_decrypted_strings.txt](scripts/RuntimeHost_decrypted_strings.txt)
- [triage_all.py](scripts/triage_all.py)
- [triage_summary.json](scripts/triage_summary.json)

<!-- kb-navigation:start -->

- [scripts/](scripts/README.md)
- [深入静态分析报告.md](深入静态分析报告.md)
- [纯静态逆向分析方法论与实操指南.md](纯静态逆向分析方法论与实操指南.md)

<!-- kb-navigation:end -->

## 来源与许可

- 类型：本库原创纯静态恶意样本分析报告与离线复现脚本
- 整理日期：2026-12-21
- 许可：MIT（见仓库根目录 [LICENSE](../../../../../LICENSE)）
