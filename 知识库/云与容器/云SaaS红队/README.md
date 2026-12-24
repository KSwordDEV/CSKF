# 云SaaS红队

<!-- red-candidate-topics:start -->

## 扩展研究方向专题（2026-12-24）

以下专题来自 [RED-HANDOFF.md](../../../RED-HANDOFF.md) 的扩展研究候选方向，已交付为独立说明；证据状态为文档核对。

- [云资产枚举与元数据](云资产枚举与元数据/README.md)：账号/租户/订阅/项目、公网 IP、DNS、证书、存储桶、函数、队列、托管身份、元数据服务、区域与版本。
- [IAM 权限提升路径](IAM权限提升路径/README.md)：AWS IAM 策略求值、角色链、PassRole、STS、跨账号；Azure RBAC/Entra 角色、托管身份；GCP IAM 继承、服务账号、Workload Identity 与提权路径。
- [云凭据与令牌窃取](云凭据与令牌窃取/README.md)：实例元数据 IMDS、容器凭据、CI/CD 环境变量、配置文件、CLI 凭证、服务账号密钥、OAuth 令牌、SSO 会话、日志与缓存。
- [云持久化](云持久化/README.md)：IAM 用户/密钥、角色信任、Lambda/函数、EventBridge/定时任务、虚拟机启动脚本、容器镜像、OAuth 应用、服务主体、托管身份与日志隐藏。
- [云日志与审计对抗](云日志与审计对抗/README.md)：CloudTrail/GuardDuty/Security Hub、Azure Monitor/Defender、GCP Audit Logs、日志转发、S3 日志桶、删除/停止日志、跨区域与保留策略。
- [Serverless 与托管服务](Serverless与托管服务/README.md)：Lambda/Function/Cloud Functions、API Gateway、事件源、执行角色、环境变量、层、临时存储、冷启动、日志与回滚。
- [SaaS 与企业云](SaaS与企业云/README.md)：Microsoft 365/Exchange Online/SharePoint/Teams、Google Workspace、Okta/Entra ID、Salesforce、Slack、GitHub/GitLab 的集成与 OAuth 应用。
- [云原生 C2 与隐蔽通道](云原生C2与隐蔽通道/README.md)：云存储、消息队列、DNS、Lambda、API 网关、GitHub、SaaS API 作为 C2；限制、日志与检测。
- [多云与混合身份](多云与混合身份/README.md)：跨云信任、Entra Connect、ADFS、工作负载身份、联邦、OIDC、SAML、跨账号角色链与混合边界。

<!-- red-candidate-topics:end -->

<!-- kb-navigation:start -->

- [SaaS平台专项/](SaaS平台专项/README.md)
- [代码卡/](代码卡/README.md)
- [命令卡/](命令卡/README.md)

<!-- kb-navigation:end -->
