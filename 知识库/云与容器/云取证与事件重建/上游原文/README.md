# 上游原文：云取证与事件重建

本目录保存 [云取证与事件重建](../README.md) 引用的上游原文副本，原文与补写分开；校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。取得时间均为 2026-12-24。

## Git 仓库原文

| 项目目录 | 来源 URL | 固定 commit | 许可 | 文件说明 |
| --- | --- | --- | --- | --- |
| `azure-docs/` | https://github.com/MicrosoftDocs/azure-docs | `e4490f70c615fdbf3d7496dd99d2b222309936e4` | CC BY 4.0（`LICENSE`） | `articles/role-based-access-control/change-history-report.md`（Azure Activity Log 中 RBAC 变更操作、`authorization:action`/`authorization:scope`/`caller`/`eventTimestamp`/`status:value` 字段与 90 天查询）；`articles/role-based-access-control/role-assignments-alert.md`（角色分配告警）；`articles/role-based-access-control/overview.md`（RBAC 模型） |
| `forensicartifacts-artifacts/` | https://github.com/forensicartifacts/artifacts | `3879588e7c525078ae9c1c6891831fa198b71fc7` | Apache-2.0（`LICENSE`） | `artifacts/data/cloud_services.yaml`、`artifacts/data/kubernetes.yaml`、`artifacts/data/docker.yaml`（云与容器取证路径和采集源定义） |

## 官方公开文档 HTML 快照

以 `Invoke-WebRequest` 抓取原始 HTML 存入 `官方文档/`，未改写内容；许可按各页面标注（AWS Documentation 与 Google Cloud Documentation 页面以页面内说明为准，通常允许在署名条件下引用），不并入自写 MIT 内容。

| 文件 | 原始 URL | 抓取日期 |
| --- | --- | --- |
| `官方文档/AWS-CloudTrail-用户指南.html` | https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-user-guide.html | 2026-12-24 |
| `官方文档/AWS-CloudTrail-管理事件记录.html` | https://docs.aws.amazon.com/awscloudtrail/latest/userguide/logging-management-events-with-cloudtrail.html | 2026-12-24 |
| `官方文档/GCP-Cloud-Audit-Logs.html` | https://cloud.google.com/logging/docs/audit | 2026-12-24 |
| `官方文档/GCP-数据访问日志配置.html` | https://cloud.google.com/logging/docs/audit/configure-data-access | 2026-12-24 |

适用条件：仅作审计字段、保留窗口与证据缺口核对，原文内跨页链接未在本库展开。
