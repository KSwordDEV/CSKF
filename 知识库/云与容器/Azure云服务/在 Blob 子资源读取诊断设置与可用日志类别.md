# 在 Blob 子资源读取诊断设置与可用日志类别

```bash
# Bash；输入为存储账号 ARM ID，Blob 数据面日志的诊断资源是 blobServices/default。
storage_id='/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg-audit-example/providers/Microsoft.Storage/storageAccounts/examplestorageaudit'
blob_id="${storage_id}/blobServices/default"
# 先看当前服务实际支持哪些类别/类别组，不硬编码其它资源的日志名。
az monitor diagnostic-settings categories list --resource "$blob_id" -o json
# 再看开启项及投递目标；不创建设置、不读取任何实际 Blob 内容。
az monitor diagnostic-settings list --resource "$blob_id" -o json
```

预期输出列出日志类别，例如存储资源支持的 `StorageRead`、`StorageWrite`、`StorageDelete`，以及设置中各项的 `enabled`、`category` 或 `categoryGroup`。目的端字段包括 `workspaceId`、`storageAccountId`、`eventHubAuthorizationRuleId`；保留完整 JSON 以适应 CLI 输出封装差异。使用 `allLogs` 类别组时，新加入该组的类别可随组纳入；仅列出一个类别不等于全部审计。

确认至少一个业务要求的投递目标存在，随后在目标工作区或存储中核对一条已知业务事件。诊断设置存在只能说明配置意图，目标权限、网络或服务延迟仍可能影响投递。活动日志记录 ARM 控制面操作；Blob 读取等资源日志需要在相应服务子资源审查。账号下的 Queue、Table、File 各自另查。

依据：Microsoft，[Diagnostic settings in Azure Monitor](https://learn.microsoft.com/en-us/azure/azure-monitor/platform/diagnostic-settings)，Sources / Destinations / Category groups。2026-12-20 在线核对；CC BY 4.0，原创注释。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中使用 Azure CLI 2.x，提供存储账号 ARM ID，以及读取诊断类别和设置的权限。查询对象是 Microsoft.Storage/storageAccounts/blobServices 的 Azure Monitor 诊断设置，仅列出元数据和目的资源 ID。本次未执行。

预期得到 Blob 子资源的可选类别、已启用类别及投递目标；尚未确认目标已收到日志。

## 本地参考原文

- Azure诊断设置：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Azure诊断设置/原文.html`；许可未核实，未公开分发。
