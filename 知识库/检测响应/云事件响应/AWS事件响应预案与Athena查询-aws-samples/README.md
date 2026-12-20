# AWS事件响应预案与Athena查询-aws-samples

- 上游：[aws-samples/aws-incident-response-playbooks](https://github.com/aws-samples/aws-incident-response-playbooks)
- 固定提交：`6e2341d988cf696cf203b34cc1711e06ed127b51`
- 提交日期：2026-12-19T07:38:35Z
- 该提交作者：Frank Phillis；各篇作者、贡献者与版权保留在上游原文及许可声明中。
- 取得时间：2026-12-20T09:28:23.138197+00:00
- 许可：MIT-0

## 选定范围

事件分诊、监管说明及 playbooks 下的 Markdown/SQL 响应正文，含 GuardDuty 和 AgentCore 处置；不取 AI 代理提示词目录。4 个出现疑似凭据格式的文件整篇未保存，具体路径见下方；不判断这些字符串是否有效。命令属于上游预案，未执行或连接任何云账户。

原文字节未改写；本页、文件清单和校验清单为归档补写。提交作者不是全部正文的唯一作者。
这里是离线参考材料：未执行所存源码、命令、检测规则或查询，未读取本机真实日志，未探测任何外部目标。

按日志源、事件编号或具体问题选择正文。规则命中不等于事件已确认；适用版本、日志前提、误报和处置影响以各篇原文为准。

## 本地入口

- [逐文件来源、类型和大小](文件清单.md)
- [SHA-256 校验清单](SHA256SUMS.txt)

- [LICENSE](原文/LICENSE)
- [README.md](原文/README.md)
- [REGULATORY_CONTEXT.md](原文/REGULATORY_CONTEXT.md)
- [TRIAGE_GUIDE.md](原文/TRIAGE_GUIDE.md)
- [playbooks/Amazon Bedrock AgentCore Playbooks/IRP-AgentCoreAgentIntegrity.md](原文/playbooks/Amazon%20Bedrock%20AgentCore%20Playbooks/IRP-AgentCoreAgentIntegrity.md)
- [playbooks/Amazon Bedrock AgentCore Playbooks/IRP-AgentCoreAuthorizationBypass.md](原文/playbooks/Amazon%20Bedrock%20AgentCore%20Playbooks/IRP-AgentCoreAuthorizationBypass.md)
- [playbooks/Amazon Bedrock AgentCore Playbooks/IRP-AgentCoreIdentityCompromise.md](原文/playbooks/Amazon%20Bedrock%20AgentCore%20Playbooks/IRP-AgentCoreIdentityCompromise.md)
- [playbooks/Amazon Bedrock AgentCore Playbooks/IRP-AgentCoreObservabilityTampering.md](原文/playbooks/Amazon%20Bedrock%20AgentCore%20Playbooks/IRP-AgentCoreObservabilityTampering.md)
- [playbooks/Amazon Bedrock AgentCore Playbooks/IRP-AgentCoreToolAbuse.md](原文/playbooks/Amazon%20Bedrock%20AgentCore%20Playbooks/IRP-AgentCoreToolAbuse.md)
- [playbooks/Amazon GuardDuty Playbooks/EKS Findings/IRP-GD-PrivilegeEscalation-Kubernetes_PrivilegedContainer.md](原文/playbooks/Amazon%20GuardDuty%20Playbooks/EKS%20Findings/IRP-GD-PrivilegeEscalation-Kubernetes_PrivilegedContainer.md)
- [playbooks/Amazon GuardDuty Playbooks/EKS Findings/IRP-GD-SuccessfulAnonymousAccess-Kubernetes.md](原文/playbooks/Amazon%20GuardDuty%20Playbooks/EKS%20Findings/IRP-GD-SuccessfulAnonymousAccess-Kubernetes.md)
- [playbooks/Amazon GuardDuty Playbooks/IAM Findings/IAMAnomolousBehavior-Impact.md](原文/playbooks/Amazon%20GuardDuty%20Playbooks/IAM%20Findings/IAMAnomolousBehavior-Impact.md)
- [playbooks/Amazon GuardDuty Playbooks/Malware Findings/EC2MalwareFindings.md](原文/playbooks/Amazon%20GuardDuty%20Playbooks/Malware%20Findings/EC2MalwareFindings.md)
- [playbooks/IRP-CredCompromise.md](原文/playbooks/IRP-CredCompromise.md)
- [playbooks/IRP-DataAccess.md](原文/playbooks/IRP-DataAccess.md)
- [playbooks/IRP-DoS.md](原文/playbooks/IRP-DoS.md)
- [playbooks/IRP-FederatedAccessAbuse.md](原文/playbooks/IRP-FederatedAccessAbuse.md)
- [playbooks/IRP-IdentityCenterCompromise.md](原文/playbooks/IRP-IdentityCenterCompromise.md)
- [playbooks/IRP-PersonalDataBreach.md](原文/playbooks/IRP-PersonalDataBreach.md)
- [playbooks/IRP-STSTokenAbuse.md](原文/playbooks/IRP-STSTokenAbuse.md)
- [playbooks/IRP-SatelliteOperations.md](原文/playbooks/IRP-SatelliteOperations.md)

## 实收统计

| 类型 | 文件数 | 字节 |
| --- | ---: | ---: |
| 许可与署名 | 1 | 925 |
| 说明正文 | 20 | 783531 |
| 规则查询配置 | 6 | 56939 |

## 未取得或排除

- `PLAYBOOK_TEMPLATE.md`：出现疑似凭据，整篇不保存。
- `playbooks/IRP-InsiderThreat.md`：出现疑似凭据，整篇不保存。
- `playbooks/IRP-Ransomware.md`：出现疑似凭据，整篇不保存。
- `playbooks/resources/athena-queries-credential-compromise.sql`：出现疑似凭据，整篇不保存。

<!-- kb-navigation:start -->

- [原文/](原文/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)
- [文件清单.md](文件清单.md)

<!-- kb-navigation:end -->
