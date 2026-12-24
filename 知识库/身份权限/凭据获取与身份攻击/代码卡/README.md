# 代码卡

本目录收录 `RED-HANDOFF.md` 第四十二节中改为代码卡的提权条目，正文为「一段解析 + 一个代码块」结构，可直接拼合运行：

| 编号 | 代码卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-PE-04 | [漏洞与中继提权.md](漏洞与中继提权.md) | `elevation_relay_audit.py`：PrintNightmare、HiveNightmare、PetitPotam、KrbRelayUp 的补丁/构建/服务面/ACL 静态核对 | 文档核对 |
| R-PE-05 | [Linux新链.md](Linux新链.md) | `linux_lpe_chain_audit.py`：Dirty Pipe、overlayfs、nf_tables、Looney Tunables、sudo CVE-2025-32462/63、CVE-2025-6018/6019 与容器逃逸前提核对 | 文档核对 |

## 相关

- 命令卡：[提权命令卡/README.md](../命令卡/提权命令卡/README.md)、[凭据命令卡/README.md](../命令卡/凭据命令卡/README.md)
- 检测映射：[Linux 提权检测映射](../../../Linux/Linux与内核攻防/Linux提权/检测映射.md)、[NTLM 与认证中继](../NTLM与认证中继/README.md)
- 主题入口：[凭据获取与身份攻击](../README.md)

## 来源与许可

- 项目补写（MIT）；补丁与版本区间依据上游安全公告与库内拆解注释整理。
- 本目录两张卡均为文档核对，未在真实主机上运行脚本评估。

<!-- kb-navigation:start -->

- [Linux新链.md](Linux新链.md)
- [漏洞与中继提权.md](漏洞与中继提权.md)

<!-- kb-navigation:end -->
