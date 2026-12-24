# 上游原文：Azure DevOps 与 ARM/Bicep 提权

本目录保存 [AzureDevOps与ARM提权](../README.md) 引用的上游原文副本，原文与补写分开；校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。取得时间均为 2026-12-24，方式均为 `git clone --depth 1 --filter=blob:none --sparse` 后按路径稀疏检出。

| 项目目录 | 来源 URL | 固定 commit | 许可 | 文件说明 |
| --- | --- | --- | --- | --- |
| `azure-devops-cli-extension/` | https://github.com/Azure/azure-devops-cli-extension | `1c71d5a0985da33437c033527631a956f1a58f4c` | MIT（`LICENSE`） | `azure-devops/azext_devops/dev/team/service_endpoint.py`（服务连接创建、凭据参数、全项目授权、联合凭据迁移）；`azure-devops/azext_devops/dev/pipelines/pipeline_variables.py`（流水线变量与 `allow_override`）；`azure-devops/azext_devops/dev/pipelines/agent_pool_queue.py`（代理池与队列列举）；`azure-devops/azext_devops/dev/pipelines/pipeline_utils.py`（资源授权接口封装） |
| `azure-pipelines-agent/` | https://github.com/microsoft/azure-pipelines-agent | `e822b96fa251430eeae77380c23c71991a1d7b99` | MIT（`LICENSE`） | `src/Agent.Sdk/SecretMasking/OssSecretMasker.cs`（`AddRegex`/`AddValue`/`MaskSecrets` 与 `MaskHints` 正则）；`src/Agent.Worker/Variables.cs`（变量读入与 secret 分流）；`src/Agent.Listener/CommandLine/ConfigureAgent.cs`（代理配置参数入口） |
| `bicep/` | https://github.com/Azure/bicep | `c4116f29240bf63f1241455a77ddc702bc68dc1a` | MIT（`LICENSE`） | `docs/grammar.md`（Bicep 语法与资源声明）；`docs/params-file-grammar.md`（参数文件语法） |
| `azure-docs/` | https://github.com/MicrosoftDocs/azure-docs | `e4490f70c615fdbf3d7496dd99d2b222309936e4` | CC BY 4.0（`LICENSE`） | `articles/role-based-access-control/quickstart-role-assignments-bicep.md`（角色分配三要素与 Bicep 部署）；`articles/role-based-access-control/change-history-report.md`（Azure Activity Log 的 RBAC 变更字段与 90 天查询）；`articles/role-based-access-control/role-assignments-alert.md`（角色分配告警）；`articles/role-based-access-control/overview.md`（RBAC 模型） |

适用条件：仅按原文许可保留副本供离线查阅与逐条引用，未修改原文；原文中的命令与 API 仅用于授权测试租户或文档对照，不直接对应真实环境操作。上游原文内部跨页链接（如 `~/quickstart-templates/...`）未在本库展开，按「明确上游原件的内部跨页链接不计入错误」处理。
