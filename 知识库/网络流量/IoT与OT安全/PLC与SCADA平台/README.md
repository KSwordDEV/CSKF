# PLC 与 SCADA 平台

本目录归档 PLC/HMI/SCADA 商业平台与协议实现机制、配置基线和只读核查方法。当前仅适用于授权实验台与隔离仿真环境，不连接生产 PLC 或 SCADA 系统。

| 编号 | 文档 | 范围 | 证据状态 |
| --- | --- | --- | --- |
| R-DEEP-023 | [SiemensTIA与WinCC.md](SiemensTIA与WinCC.md) | Siemens TIA Portal/S7-1500/WinCC：S7comm 与 S7comm-plus 认证/会话、项目保护与 WinCC 审计日志字段核对 | 静态摘录 |
| B-DEEP-029 | [Omron与Ignition.md](Omron与Ignition.md) | Omron NJ/CX-One（FINS/CIP）与 Ignition 8.1 Gateway 权限模型、Tag Provider 配置与日志基线 | 文档核对 |
| B-DEEP-030 | [Historian与工程站基线.md](Historian与工程站基线.md) | AVEVA PI/Historian 采集与归档写入、工程站备份访问控制、配置变更日志与规则方向 | 文档核对 |

上游原文与许可见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。通用 S7comm 只读识别见 [S7comm.md](../工控协议命令卡/S7comm.md)，管理面核对见 [PLC管理面.md](../工控协议命令卡/PLC管理面.md)，通用检测与边界见 [OT检测.md](../工控协议命令卡/OT检测.md)、[安全边界.md](../工控协议命令卡/安全边界.md)。
