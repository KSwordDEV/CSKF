# 遗留主机

本目录保存 AIX、Solaris、HP-UX 与旧版 Windows 的审计基线与集中观测静态核对卡。

| 子目录 | 用途 |
| --- | --- |
| [检测映射/](检测映射/README.md) | 旧 Unix/Windows 审计配置、事件号映射与 `.rhosts`/SMBv1/NTLMv1 基线 |
| [旧Unix/](旧Unix/README.md) | AIX/Solaris/HP-UX 口令散列、安全口令文件与 PAM 配置拆解（R-DEEP-166） |
| [旧Windows/](旧Windows/README.md) | XP/2003/7 版本差异（SafeDllSearchMode、UAC、SCM、WDigest、at、Sysmon 22）（R-DEEP-167） |
| [工控遗留宿主/](工控遗留宿主/README.md) | 工控 HMI/工程站宿主备份残留、跨网段跳板与迁移风险只读核对（R-DEEP-168） |

## 来源与许可

本 README 为项目自写说明，采用 MIT；取得时间 2026-12-24；证据状态：文档核对。
