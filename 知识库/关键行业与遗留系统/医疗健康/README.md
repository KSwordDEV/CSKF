# 医疗健康

本目录保存 ATNA/RFC 3881、HL7 FHIR AuditEvent 与 DICOM 审计的合规检查卡和检测映射，全部输出仅用合成占位，不写入真实 PHI。

| 子目录 | 用途 |
| --- | --- |
| [检查卡/](检查卡/README.md) | 医疗审计字段、HIPAA/等保/个保法合规自查与留存核对 |
| [检测映射/](检测映射/README.md) | HL7/DICOM AuditEvent 告警规则方向与误报边界 |
| [HL7与FHIR/](HL7与FHIR/README.md) | HL7 v2.x MLLP 帧/MSH/OBX 转义/ACK、FHIR R4/R5 REST 与 SMART on FHIR（R-DEEP-169） |
| [DICOM与PACS/](DICOM与PACS/README.md) | DICOM PS3.10/PDU/DIMSE/Worklist 与元数据、像素 PHI 边界（R-DEEP-170） |
| [IoMT与合规/](IoMT与合规/README.md) | IEC 80001 / FDA / UL 2900 框架、临床网分区与只读资产核查（R-DEEP-171） |

## 来源与许可

本 README 为项目自写说明，采用 MIT；取得时间 2026-12-24；证据状态：文档核对。
