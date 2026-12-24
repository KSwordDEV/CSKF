# IBM i / AS400

本目录保存 IBM i 的 QAUDJRN 审计检测映射与系统值/权限只读基线检查卡；entry type 与命令语法按现场版本手册核对。

| 子目录 | 用途 |
| --- | --- |
| [检测映射/](检测映射/README.md) | QAUDJRN 字段、*SECADM/*AUTL 变更与规则方向、误报基线 |
| [检查卡/](检查卡/README.md) | 系统值、权限与留存只读基线检查卡 |
| [对象权限/](对象权限/README.md) | 对象模型、*PUBLIC/*AUTL、采用权限与 CL/QCMDEXC 调用机制（R-DEEP-164） |
| [命令卡/](命令卡/README.md) | TN5250、Telnet、FTP、ODBC/JDBC 与 HTTP 管理口只读核对命令卡（R-DEEP-165） |

## 来源与许可

本 README 为项目自写说明，采用 MIT；取得时间 2026-12-24；证据状态：文档核对。
