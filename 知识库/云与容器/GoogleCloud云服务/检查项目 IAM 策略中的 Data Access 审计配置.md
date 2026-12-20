# 检查项目 IAM 策略中的 Data Access 审计配置

```bash
# Bash；项目 ID 来自资产台账；get-iam-policy 读取 allow policy 及审计配置。
project='example-project'
gcloud projects get-iam-policy "$project" --format=json |
  # 项目未配置 auditConfigs 时保留为空数组，不将其解释为祖先也未配置。
  jq '.auditConfigs // [] | map({service, auditLogConfigs})'
```

每项 `service` 可以为 `allServices` 或服务名，如 `storage.googleapis.com`。`auditLogConfigs[].logType` 的 `ADMIN_READ`、`DATA_READ`、`DATA_WRITE` 分别控制相应 Data Access 类型，需按业务操作核对。`exemptedMembers` 表示豁免主体；检查已启用类型时也要检查是否把目标业务身份排除。

Data Access 审计日志通常默认关闭，BigQuery 等例外按服务文档确认。组织、文件夹与项目配置共同作用，启用项按继承规则合并，豁免也需一并追踪；项目输出为空不足以判断有效配置。没有看到日志还可能由查看者缺少 `roles/logging.privateLogViewer` 等权限、路由排除或保留期造成。

命令只读 IAM 配置，不启用 Data Access 或制造测试事件。启用前要确认日志量和费用，再选择正常业务事件检查实际日志。

依据：Google Cloud，[Enable Data Access audit logs](https://cloud.google.com/logging/docs/audit/configure-data-access)，Audit configuration / Exemptions / Configuration inheritance。2026-12-20 核对；原创注释，未留网页。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中使用 gcloud CLI 和 jq 1.6+，通过 IAM auditConfigs 检查 Cloud Audit Logs 配置。提供项目 ID，以及 resourcemanager.projects.getIamPolicy 等读取权限；祖先策略需另读。命令只读取项目策略，不会开启收费日志，本次未执行。

预期输出服务、审计类型与豁免，审查时须区分项目本地配置和最终有效配置。

## 本地参考原文

- [GoogleCloud数据访问审计配置：全文](../../参考资料/引用原文/GoogleCloud数据访问审计配置/原文.html)
