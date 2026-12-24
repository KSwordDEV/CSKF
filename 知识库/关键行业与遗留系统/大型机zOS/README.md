# 大型机 z/OS

本目录保存 z/OS SMF 审计字段映射与采集留存只读检查卡；记录类型与字段偏移按现场版本手册核对。

| 子目录 | 用途 |
| --- | --- |
| [检测映射/](检测映射/README.md) | SMF 类型与 RACF/SAF 字段、留存与告警规则方向、误报基线 |
| [检查卡/](检查卡/README.md) | SMF 采集与留存只读核对命令和判据 |
| [身份与访问/](身份与访问/README.md) | RACF/ACF2/Top Secret 机制与 KDFAES 散列模式（R-DEEP-161） |
| [事务与作业/](事务与作业/README.md) | CICS/IMS/DB2/JCL/COBOL 边界与 JCL 片段注释（R-DEEP-162） |
| [命令卡/](命令卡/README.md) | RACF 只读查询与 TN3270/AT-TLS 入口核查命令卡（R-DEEP-161/163） |

## 来源与许可

本 README 为项目自写说明，采用 MIT；取得时间 2026-12-24；证据状态：文档核对。
