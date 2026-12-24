# 跨系统身份工程案例：目录同步、SAML 联邦、GitHub OIDC 与 AWS 权限求值

本案例把三个专题放进同一条可审计链路：本地 Active Directory 主体经 Entra Connect 同步到 Microsoft Entra ID，由 AD FS 联合断言完成人员认证，再通过 SAML 联邦进入 AWS 人员角色；发布侧由 GitHub Actions 以 OIDC 工作负载身份换取另一个 AWS 角色，最终对同一组织内的 S3 发布资源做权限求值。两条身份链在 AWS 策略层与 CloudTrail 中汇合。

文中的组织名、用户名、对象标识、账号、仓库、角色名与策略参数均为静态设计样例。全部结论来自对三个专题归档文档与源码的静态阅读、行号核对与手工推演，未在本地 AD、Entra ID、AD FS、AWS 或 GitHub 上部署、调用或实测。

## 1. 场景、边界与静态声明

示例组织为北辰（`beichen.example`）。本地域 `corp.beichen.example` 保留员工主目录；Entra 租户同步本地用户并通过 AD FS 完成联合登录；AWS 组织 `o-beichen` 下有构建账号 `111122223333` 与生产制品账号 `222233334444`；GitHub 组织 `beichen-cloud` 管理发布仓库 `release-platform` 与可复用工作流仓库 `release-workflows`。

案例的目标不是提出新机制，而是回答三个工程问题：

1. 本地目录中哪一个属性把“同一个人”带到云端，并在同步、匹配保护、联合断言之间保持一致。
2. 一个经 Entra ID 联邦进入 AWS 的人员会话，与一个经 GitHub OIDC 换取的 AWS 工作负载会话，分别受哪些信任策略和权限边界约束。
3. 当目录映射被改写、联合签名密钥泄露或工作流主体条件过宽时，本地 AD、Entra 审计、GitHub Audit Log 与 AWS CloudTrail 应如何拼成证据链。

边界如下：

- 人员进入 AWS 的主路径采用 **Entra ID 作为 SAML 身份提供方，联邦到 AWS IAM Role**。归档中没有 `AWS IAM Identity Center` 的文档或源码，因此不编造其实例、权限集或属性映射细节，也不把它写进求值样本。
- 发布工作流采用 **GitHub OIDC → AWS IAM Role**。GitHub OIDC 的签发方是 `token.actions.githubusercontent.com`，与 Entra ID 是两个独立信任根；不存在“Entra 用户令牌自动变成 GitHub 工作负载令牌”的交换。两者通过同一个 AWS 组织边界与同一个发布资源相接。
- 认证模型以 AD FS 联合为主，用于展示 `sourceAnchor`/`ImmutableID` 与联合断言的直接关系；PTA 作为替代认证路径放在攻击面章节对照。
- 所有示例值仅用于推导条件键和策略求值，不代表任何真实租户、账号或仓库。

## 2. 参与系统与主体标识

### 2.1 主体与标识对照表

| 层级 | 主体或对象 | 标识与示例值 | 可变性与作用 |
| --- | --- | --- | --- |
| 本地 AD | 员工林乔（`CN=Lin Qiao`） | `objectGUID`（二进制，示例中回写为 `mS-DS-ConsistencyGuid`）；`mS-DS-ConsistencyGuid` 的 Base64 表示为 `q83vEjRWeJq83vEjRWeJqg==`；UPN `lin.qiao@beichen.example`；主 SMTP `SMTP:lin.qiao@beichen.example`；`objectSid` `S-1-5-21-...-1107` | `objectGUID` 由域控生成且不可变；`mS-DS-ConsistencyGuid` 可写；UPN 与主 SMTP 可变，是软匹配依据 |
| Entra Connect 同步引擎 | 同步账户、Metaverse 对象、导出的源锚点 | `sourceAnchor` 取 `mS-DS-ConsistencyGuid` 的 Base64；导出到云端成为 `onPremisesImmutableId`；`onPremisesSecurityIdentifier` 对应本地 `objectSid` | 进入 Metaverse 后不能修改；同步账户需要写 `mS-DS-ConsistencyGuid` 的权限以完成首次回写 |
| AD FS | 联合身份提供方 | 令牌签名证书及其私钥、`ImmutableID` 声明、UPN 声明 | 签名私钥决定能否签发被 Entra 信任的联合令牌；声明取值必须与导出的源锚点一致 |
| Microsoft Entra ID | 同步用户对象 | `onPremisesImmutableId` 等于 `sourceAnchor`；UPN `lin.qiao@beichen.example`；`onPremisesObjectIdentifier` 为云端硬匹配保护字段；权威源（SoA）在本地 | 同一对象不能部分属性由本地管理、部分属性由云端管理；匹配完成后本地属性覆盖云端对应属性 |
| AWS 组织与账号 | `o-beichen`、构建账号 `111122223333`、生产账号 `222233334444` | 组织 ID、账号 ID、OU 挂接的 SCP 与 RCP | 作为权限上限与资源边界参与最终求值 |
| AWS 人员角色 | `arn:aws:iam::222233334444:role/WorkforceReleaseApproverRole` | 信任 SAML 提供方；会话主体为 `assumed-role`；受 SCP、权限边界与 RCP 约束 | 用于读取发布说明、审批或执行受控人员操作 |
| GitHub 仓库与工作流 | `beichen-cloud/release-platform`、可复用工作流 `beichen-cloud/release-workflows/.github/workflows/deploy.yml@refs/heads/main` | 所有者 ID `123456`、仓库 ID `456789`；环境 `production`；受保护分支 `main` | 决定 OIDC `sub` 与 `job_workflow_ref`，是 IAM 信任策略的主体条件 |
| AWS 工作负载角色 | `arn:aws:iam::111122223333:role/ReleaseDeployRole` | 信任 GitHub OIDC 提供方；角色会话经跨账户资源策略写入生产 S3 | 只持有发布前缀的 `s3:PutObject`，再受权限边界与组织策略交集约束 |
| 生产资源 | `arn:aws:s3:::beichen-prod-releases-222233334444/releases/*` | 桶策略、RCP、调用方身份策略与边界共同作用 | 人员的读操作与工作流的写操作在此得到不同求值结果 |

### 2.2 两条身份链为什么不能混为一条

人员链的信任根是“本地 AD 与 Entra 租户的同步锚点 + 企业联合认证”，最终以 SAML 断言换取 AWS 人员角色。工作负载链的信任根是“GitHub OIDC 提供方签发的主体声明 + AWS IAM 角色信任策略”，不经过本地 AD 或 Entra ID。

两者只在这些位置发生工程关联：同一 AWS 组织策略约束两类会话；同一发布桶的桶策略区分角色 ARN；同一套 Git 仓库权限决定谁能修改工作流；同一套审计与告警把“人员身份被接管”和“工作流主体被放宽”联系起来。把人员令牌当作工作负载凭据，或把 GitHub 的 `sub` 当作企业用户名，都会导致错误的信任判断。

## 3. 端到端身份链

### 3.1 本地 AD 到 Entra Connect：源锚点确定

Entra Connect 1.1.524.0 及之后版本对 User 对象默认使用 `mS-DS-ConsistencyGuid` 作为 `sourceAnchor` 来源，其他对象类型仍可使用 `objectGUID`。如果本地用户的 `mS-DS-ConsistencyGuid` 为空，同步引擎会先把 `objectGUID` 回写到该属性，再导出到 Entra ID；因此同步账户必须在本地 AD 具备该属性的写权限。一旦对象导入 Metaverse，源锚点值就不能再改，必须在导入前配置好。[plan-connect-design-concepts.md](../上游原文/entra-docs/plan-connect-design-concepts.md) L60–L73

本案例中，林乔的 `objectGUID` 与回写后的 `mS-DS-ConsistencyGuid` 语义一致，Entra Connect 对二进制值做 Base64 编码后得到 `q83vEjRWeJq83vEjRWeJqg==`，写入 Metaverse 的 `sourceAnchor` 并导出为云端的 `onPremisesImmutableId`。文档明确规定源锚点长度需少于 60 个字符、不能包含 `@` 等特殊字符、必须全局唯一、不应基于姓名或可变属性；若使用非 AD FS 的联合服务器，还必须保证其能输出同样的 Base64 值。[plan-connect-design-concepts.md](../上游原文/entra-docs/plan-connect-design-concepts.md) L27–L49

云端收到新对象后按以下顺序匹配：

1. **硬匹配**：用传入的 `sourceAnchor` 比对现有云对象的 `onPremisesImmutableId`。命中后，云端对象的权威源转移至本地，后续本地属性覆盖云端属性。
2. **软匹配**：硬匹配失败后，用传入 UPN 或主 SMTP 地址查找现有云对象；`proxyAddresses` 只取大写的 `SMTP:` 主地址。软匹配成功后，云端对象补写 `sourceAnchor`，之后可按硬匹配处理。
3. **冲突**：软匹配命中了主 SMTP 相同但 `sourceAnchor` 不同的云对象时，尝试新建对象通常会触发 `AttributeValueMustBeUnique`。若新对象与既有云对象 SID 相同而锚点不同，冲突名为 `OnPremiseSecurityIdentifier`；若 SID 也不同但主 SMTP 相同，冲突名为 `ProxyAddresses`。[how-to-connect-install-existing-tenant.md](../上游原文/entra-docs/how-to-connect-install-existing-tenant.md) L44–L65

本案例要求租户保持两道匹配保护：`BlockCloudObjectTakeoverThroughHardMatchEnabled` 与 `BlockSoftMatchEnabled` 均置为启用，仅在明确接管纯云账户的变更窗口临时放开，完成后再恢复。[how-to-connect-install-existing-tenant.md](../上游原文/entra-docs/how-to-connect-install-existing-tenant.md) L69–L102 [how-to-connect-syncservice-features.md](../上游原文/entra-docs/how-to-connect-syncservice-features.md) L104–L116

自 2026-07-01 起，云端还会对硬匹配增加保护：目标云账户已设置 `onPremisesObjectIdentifier`、已直接分配高权限 Entra 角色或具备高权限角色资格时，硬匹配会被阻止。该检查在云端执行，不依赖 Entra Connect Sync 或 Cloud Sync 客户端版本，也不影响已经正确匹配对象的持续同步。若目标已有不同的 `onPremisesObjectIdentifier`，典型结果是 `AttributeUpdateNotAllowed`，需要确认映射后将值清为 `null` 再同步；租户级旁路标志 `allowOnPremUpdateOfOnPremisesObjectIdentifierEnabled` 默认关闭，只应在迁移或恢复窗口临时启用。[how-to-connect-install-existing-tenant.md](../上游原文/entra-docs/how-to-connect-install-existing-tenant.md) L104–L144

### 3.2 AD FS 到 Entra ID：联合断言携带同一锚点

采用 AD FS 联合时，`sourceAnchor` 与 `userPrincipalName` 一起用于联合声明中唯一标识用户。若 Entra Connect 管理 AD FS，安装或切换源锚点时它会自动更新声明规则，使 AD FS 发出的 `ImmutableID` 与云端导出的 `sourceAnchor` 一致；若 AD FS 或第三方联合服务器由外部管理，运维必须手动更新 `ImmutableID` 声明规则，否则断言中的主体与云端 `onPremisesImmutableId` 不一致。[plan-connect-design-concepts.md](../上游原文/entra-docs/plan-connect-design-concepts.md) L14–L23 [plan-connect-design-concepts.md](../上游原文/entra-docs/plan-connect-design-concepts.md) L149–L152

本案例的 AD FS 规则输出：

- 用户林乔登录 `https://adfs.corp.beichen.example/adfs/ls/`；
- 断言包含 `UPN=lin.qiao@beichen.example` 与 `ImmutableID=q83vEjRWeJq83vEjRWeJqg==`；
- Entra ID 校验联合域配置中的签发方与令牌签名证书，确认签名有效后建立云会话。

这里需要区分“标识”与“密钥”：`ImmutableID` 不是秘密，它的作用是把本地对象、云端对象和下游 SAML 会话绑定到同一主体；真正决定能否伪造任意用户联合断言的是 AD FS 令牌签名证书私钥，以及 Entra 联合域配置中的签名证书集合。后续攻击分支将围绕这两点展开。

作为对照，PTA 模型的密码校验发生在本地：Entra STS 通过租户专用 Service Bus 队列把加密后的密码验证请求发给本地 PTA Agent，Agent 调用 `Win32 LogonUser` 并设置 `LOGON32_LOGON_NETWORK` 校验后回传结果；Agent 服务器应按域控制器级别加固。[how-to-connect-pta-security-deep-dive.md](../上游原文/entra-docs/how-to-connect-pta-security-deep-dive.md) L37–L45 [how-to-connect-pta-security-deep-dive.md](../上游原文/entra-docs/how-to-connect-pta-security-deep-dive.md) L131–L152 本案例主路径不采用 PTA，但保持其日志与 Agent 注册监测。

### 3.3 Entra ID 到 AWS：人员身份 SAML 联邦

AWS 角色的信任策略是一种特殊的资源策略。归档中的 `AssumeRolePolicyDocument` 继承自 `ResourcePolicyDocument`，用于解析 `AssumeRole` 信任策略中的 `Statement`、`Principal`、`Effect` 与 `Action`，并检查计算服务、跨账户主体、任意主体及其带条件版本。[assume_role_policy_document.py](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/上游原文/cloudsplaining/assume_role_policy_document.py) L27–L31 [assume_role_policy_document.py](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/上游原文/cloudsplaining/assume_role_policy_document.py) L127–L203 角色信任策略即使在同一账号内也必须由资源侧显式允许，不能只靠调用方身份策略。

本案例为人员角色配置 SAML 信任：

- 提供方为 `arn:aws:iam::222233334444:saml-provider/EntraBeichen`；
- 动作为 `sts:AssumeRoleWithSAML`；
- 条件固定 `SAML:aud`，用于把角色接受断言的受众限定到 AWS SAML 端点；
- 身份提供方侧把林乔的 `onPremisesImmutableId` 与 UPN 映射到角色会话主体和角色属性，控制台属性映射细节不在本静态案例展开。

归档源码 `resource_policy_document.py` 将 `saml:aud` 归类为 `saml-endpoint` 条件键，并在解析资源策略条件时保留相关限制。[resource_policy_document.py](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/上游原文/cloudsplaining/resource_policy_document.py) L24–L27 [resource_policy_document.py](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/上游原文/cloudsplaining/resource_policy_document.py) L133–L172 工具模板也把 `assume-role-with-saml` 与 `assume-role-with-web-identity` 作为独立 STS 动作类别处理。[template.py](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/上游原文/policy_sentry/template.py) L53–L60

人员成功登录后，AWS 侧得到的不是“林乔这个 AD 用户”，而是一个角色会话主体，例如 `arn:aws:sts::222233334444:assumed-role/WorkforceReleaseApproverRole/lin.qiao`。CloudTrail 中会以 `userIdentity.type=AssumedRole`、`userIdentity.sessionContext.sessionIssuer` 与 `webIdFederationData` 还原这个联邦链；这正是后续把 AWS 操作回连到 Entra 用户的关键字段。[检测映射.md](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/检测映射.md) L5–L12

### 3.4 GitHub Actions 到 AWS：工作负载身份 OIDC 联邦

GitHub OIDC 令牌由 `https://token.actions.githubusercontent.com` 签发。默认 `aud` 是仓库所有者 URL，也可以通过 Toolkit 或登录动作设置自定义 `aud`；`sub` 是云端验证的核心主体声明，按工作流所在组织、仓库、分支、标签或环境拼接。令牌还包含 `repository`、`repository_id`、`repository_owner_id`、`ref`、`environment`、`job_workflow_ref`、`job_workflow_sha`、`run_id`、`workflow_ref` 等声明。[oidc.md](../../../../../供应链/构建与发布信任链/仓库事件与工作流身份/上游原文/github-docs/oidc.md) L23–L29 [oidc.md](../../../../../供应链/构建与发布信任链/仓库事件与工作流身份/上游原文/github-docs/oidc.md) L46–L83

自 2026-07-15 起，新建仓库、在该日期后重命名或转移的仓库、以及主动选择加入的既有仓库，默认使用不可变主体格式，把所有者和仓库的数字 ID 嵌入 `sub`：

- 旧格式：`repo:octo-org/octo-repo:ref:refs/heads/main`
- 不可变格式：`repo:octo-org@123456/octo-repo@456789:ref:refs/heads/main`

文档解释旧格式只用名称，命名空间被回收后不同所有者可能产生相同 `sub`；不可变格式用名称与数字 ID 消除这一风险。[oidc.md](../../../../../供应链/构建与发布信任链/仓库事件与工作流身份/上游原文/github-docs/oidc.md) L168–L182

本案例的仓库 `beichen-cloud/release-platform` 在 2026-08-01 创建，因此使用不可变主体格式。工作流通过组织自定义 `sub` 模板同时约束仓库、环境和可复用工作流：自定义模板包含 `repo`、`context` 与 `job_workflow_ref` 时，文档给出的格式为 `repo:ORG-NAME/REPO-NAME:environment:ENVIRONMENT-NAME:job_workflow_ref:REUSABLE-WORKFLOW-PATH`；对于启用不可变主体的仓库，`owner_id` 与 `repo_id` 始终保留在 `repo` 段，不能通过自定义去掉。[oidc.md](../../../../../供应链/构建与发布信任链/仓库事件与工作流身份/上游原文/github-docs/oidc.md) L333–L345 [oidc.md](../../../../../供应链/构建与发布信任链/仓库事件与工作流身份/上游原文/github-docs/oidc.md) L401–L422

按上述两条规则静态组合，本案例部署 Job 预期的 `sub` 为：

`repo:beichen-cloud@123456/release-platform@456789:environment:production:job_workflow_ref:beichen-cloud/release-workflows/.github/workflows/deploy.yml@refs/heads/main`

该字符串属于静态推导值，未在 GitHub 租户或 AWS 上验证。工作流配置如下：

```yaml
name: release
on:
  push:
    branches: [main]

permissions: {}

jobs:
  deploy:
    uses: beichen-cloud/release-workflows/.github/workflows/deploy.yml@refs/heads/main
    permissions:
      contents: read
      id-token: write
```

被调用的可复用工作流中，发布 Job 绑定 `environment: production`，并在 Job 级只保留 `contents: read` 与 `id-token: write`。`id-token: write` 是申请 OIDC JWT 的必要权限，不代表对其他仓库资源有写权限；`actions/checkout` 显式设置 `persist-credentials: false`，避免 `GITHUB_TOKEN` 被写入工作区配置并随产物外传。[oidc.md](../../../../../供应链/构建与发布信任链/仓库事件与工作流身份/上游原文/github-docs/oidc.md) L552–L563 [artipacked.rs](../../../../../供应链/构建与发布信任链/仓库事件与工作流身份/上游原文/zizmor/artipacked.rs) L122–L137

环境保护规则在引用该环境的 Job 启动前生效，带 `environment` 声明的 OIDC 令牌不会在审批前签发；管理员默认绕过保护规则的风险需单独关闭。由于 Job 引用了环境，`sub` 中包含 `environment:production`，再由 `job_workflow_ref` 锁定可复用工作流路径，防止同仓库其他工作流冒用发布角色。

## 4. 关键配置与策略

### 4.1 Entra 租户同步保护

| 配置项 | 目标值 | 作用 |
| --- | --- | --- |
| `BlockCloudObjectTakeoverThroughHardMatchEnabled` | `true` | 除非确需接管纯云账号，否则禁用硬匹配；与 2026-07-01 云端强制保护叠加 |
| `BlockSoftMatchEnabled` | `true` | 阻止通过 UPN 或主 SMTP 自动匹配既有云账号；混合加入等必要窗口才临时关闭并恢复 |
| `AllowOnPremUpdateOfOnPremisesObjectIdentifierEnabled` | `false` | 保持硬匹配身份对象标识保护；仅在已确认的迁移、恢复或合并窗口临时开启 |
| 同步账户对 `mS-DS-ConsistencyGuid` 的权限 | 仅授予所需写权限 | 支持 `objectGUID` 首次回写，同时把该属性视为高价值身份锚点加以审计 |

租户示例输出显示这些保护字段的初始值可为 `False`，因此“默认存在字段”不等于“默认已开启”。[how-to-connect-syncservice-features.md](../上游原文/entra-docs/how-to-connect-syncservice-features.md) L29–L53 文档明确建议客户启用 `BlockSoftMatchEnabled` 与硬匹配禁用，并在完成匹配后恢复保护。

### 4.2 AWS 人员角色 SAML 信任策略

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "AllowEntraSamlFederation",
      "Effect": "Allow",
      "Principal": {
        "Federated": "arn:aws:iam::222233334444:saml-provider/EntraBeichen"
      },
      "Action": "sts:AssumeRoleWithSAML",
      "Condition": {
        "StringEquals": {
          "SAML:aud": "https://signin.aws.amazon.com/saml"
        }
      }
    }
  ]
}
```

该策略只说明“哪家 SAML 提供方可以向此角色签发会话”。它不替代身份策略，也不放宽 SCP、权限边界或 RCP。

### 4.3 AWS 工作负载角色 OIDC 信任策略

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "AllowReleaseWorkflowOnly",
      "Effect": "Allow",
      "Principal": {
        "Federated": "arn:aws:iam::111122223333:oidc-provider/token.actions.githubusercontent.com"
      },
      "Action": "sts:AssumeRoleWithWebIdentity",
      "Condition": {
        "StringEquals": {
          "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
          "token.actions.githubusercontent.com:sub": "repo:beichen-cloud@123456/release-platform@456789:environment:production:job_workflow_ref:beichen-cloud/release-workflows/.github/workflows/deploy.yml@refs/heads/main"
        }
      }
    }
  ]
}
```

AWS 官方文档给出的信任策略示例使用 `<provider>:sub` 作为条件键，并在 2026-07-15 后要求把信任策略更新为带数字 ID 的不可变格式。[oidc.md](../../../../../供应链/构建与发布信任链/仓库事件与工作流身份/上游原文/github-docs/oidc.md) L184–L202 本例的 audience 值 `sts.amazonaws.com` 是配置输入，归档文档只证明 `aud` 可自定义，不提供 AWS 登录动作内部实现。

### 4.4 身份策略、权限边界、桶策略与组织策略

工作负载角色 `ReleaseDeployRole` 挂接两层权限：

- 身份策略 `ReleaseDeployPolicy`：允许 `s3:PutObject` 到 `arn:aws:s3:::beichen-prod-releases-222233334444/releases/*`。
- 权限边界 `ReleaseDeployBoundary`：同样只允许该前缀的 `s3:PutObject`。身份策略以后若误加 `s3:GetObject` 或 `s3:*`，边界仍把它挡在交集之外；权限边界只设上限，不能独立授权。

生产账号的桶策略采用跨账户角色 ARN 授权：

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "AllowReleaseRolePutObject",
      "Effect": "Allow",
      "Principal": {
        "AWS": "arn:aws:iam::111122223333:role/ReleaseDeployRole"
      },
      "Action": "s3:PutObject",
      "Resource": "arn:aws:s3:::beichen-prod-releases-222233334444/releases/*"
    }
  ]
}
```

此处需要区分“授权角色 ARN”与“授权角色会话 ARN”。归档机制文档指出：同账户资源策略若直接授予 `assumed-role/...` 会话 ARN，可不被身份策略、权限边界或会话策略中的隐式拒绝限制；授予 IAM Role ARN 时，角色会话仍受权限边界和会话策略约束。[机制与源码拆解.md](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/机制与源码拆解.md) L35–L37 本案例刻意使用角色 ARN，使边界保持有效。

构建账号挂接的组织 RCP 使用归档样例的 OIDC 主体约束结构，把占位提供方替换为 GitHub OIDC 提供方，把受信主体替换为本案例的 `sub`：

```json
{
  "Sid": "EnforceTrustedOIDCTenants",
  "Effect": "Deny",
  "Principal": "*",
  "Action": "sts:AssumeRoleWithWebIdentity",
  "Resource": "*",
  "Condition": {
    "StringNotEqualsIfExists": {
      "token.actions.githubusercontent.com:sub": "repo:beichen-cloud@123456/release-platform@456789:environment:production:job_workflow_ref:beichen-cloud/release-workflows/.github/workflows/deploy.yml@refs/heads/main"
    },
    "Null": {
      "token.actions.githubusercontent.com:sub": "false"
    }
  }
}
```

样例另外定义了 `EnforceTrustedOIDCProviders`：当受信 OIDC 提供方的 `sub` 键均为空时直接拒绝，用来避免请求来自其他提供方、条件键缺失导致前一条 `NotEquals` 规则不生效的情况。[identity_perimeter_rcp.json](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/上游原文/data-perimeter-policy-examples/identity_perimeter_rcp.json) L53–L80 资源侧 RCP 同时采用 `StringNotEqualsIfExists` 控制组织身份访问，并以 `BoolIfExists` 排除 AWS 服务主体。[identity_perimeter_rcp.json](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/上游原文/data-perimeter-policy-examples/identity_perimeter_rcp.json) L37–L51

组织 SCP 使用归档样例 `Deny-modifications-to-specific-IAM-roles.json` 的结构保护 `ReleaseDeployRole` 与人员角色，拒绝非特权主体对受保护角色执行角色策略修改、信任策略修改、权限边界变更及 `sts:AssumeRole`：

```json
{
  "Effect": "Deny",
  "Action": [
    "iam:AttachRolePolicy",
    "iam:DeleteRolePermissionsBoundary",
    "iam:PutRolePermissionsBoundary",
    "iam:UpdateAssumeRolePolicy",
    "sts:AssumeRole"
  ],
  "Resource": [
    "arn:aws:iam::*:role/ReleaseDeploy*",
    "arn:aws:iam::*:role/Workforce*"
  ],
  "Condition": {
    "ArnNotLike": {
      "aws:PrincipalARN": "arn:aws:iam::111122223333:role/OrgBreakGlassAdmin"
    }
  }
}
```

归档样例使用 `[PROTECTED_ROLE_PREFIX]`、`[PROTECTED_ROLE_NAME]`、`[PRIVILEGED_ROLE]` 等占位符，并要求用 ARN 条件运算符比较主体 ARN。[Deny-modifications-to-specific-IAM-roles.json](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/上游原文/service-control-policy-examples/Deny-modifications-to-specific-IAM-roles.json) L3–L31 本案例在逻辑上沿用该写法，具体角色前缀与特权角色 ARN 属于本地配置输入。

## 5. 权限求值过程

### 5.1 请求求值矩阵

| 编号 | 请求主体、动作与资源 | 关键策略判断 | 最终结果 |
| --- | --- | --- | --- |
| R1 | GitHub OIDC：`sts:AssumeRoleWithWebIdentity`，角色 `ReleaseDeployRole`，`aud` 与 `sub` 正确 | 角色信任策略允许；RCP 的受信 OIDC 提供方与 `sub` 检查不触发拒绝；SCP 未限制该动作；无显式拒绝 | 允许建立角色会话 |
| R2 | GitHub OIDC：同一角色，但 `sub` 为特性分支 `ref:refs/heads/feature/x` | RCP `EnforceTrustedOIDCTenants` 对不等的 `sub` 触发显式 `Deny`；信任策略的精确 `sub` 也不匹配 | 显式拒绝；即使信任策略被放宽，RCP 仍拒绝 |
| R3 | 角色会话 `ReleaseDeployRole`：`s3:PutObject` 到生产桶 `releases/app.tar.gz` | 跨账户求值；显式拒绝层未命中；身份策略允许；权限边界允许；桶策略允许角色 ARN；资源 RCP 对组织内账号放行；调用方 SCP 资源边界对组织内资源不拒绝 | 允许写入 |
| R4 | 同一角色会话：`s3:GetObject` 到 `releases/app.tar.gz` | 身份策略无 `GetObject` 允许；权限边界也无；桶策略只允许 `PutObject`；无显式允许 | 隐式拒绝 |
| R5 | 被接管的人员管理员会话（身份策略含 `iam:UpdateAssumeRolePolicy`）修改 `ReleaseDeployRole` 信任策略 | SCP 对受保护角色命中显式 `Deny`；主体 ARN 不匹配 `ArnNotLike` 指向的应急管理员角色 | 显式拒绝，优先于身份策略允许 |
| R6 | 组织内人员 SAML 会话：`s3:GetObject` 到 `releases/README.txt`，人员角色与桶同在账号 `222233334444`，角色与边界允许读取，RCP 未拒绝 | 同账户 S3 访问为并集：身份策略允许且权限边界允许，桶策略无显式拒绝；无其他显式拒绝 | 允许读取 |
| R7 | 组织外主体尝试对同一桶 `s3:PutObject` | 资源 RCP `EnforceOrgIdentities` 因 `aws:PrincipalOrgID` 不匹配组织 ID 触发显式拒绝 | 显式拒绝 |

R6 与 R3 对照说明同账户和跨账户的差异：人员角色与生产桶同在 `222233334444`，身份策略和权限边界允许即可走通同账户并集；工作负载角色在 `111122223333`，写入生产桶属于跨账户，调用方身份策略与资源侧桶策略必须同时允许，再叠加边界、SCP 与 RCP。若同账户桶策略中存在显式拒绝，仍按显式拒绝优先处理。

### 5.2 R3 的逐步推演

1. **确定请求上下文**：主体是角色会话 `arn:aws:sts::111122223333:assumed-role/ReleaseDeployRole/gh-<run_id>`；动作 `s3:PutObject`；资源位于 `222233334444` 的桶内；来源是 GitHub 托管 Runner 的公网出口，不经过 VPC Endpoint，因此本例不叠加 VPCE 策略。
2. **扫描显式拒绝**：检查调用方账号 SCP、资源账号 RCP、权限边界中的拒绝语句、桶策略拒绝语句。资源属于组织内账号，组织资源边界不触发拒绝；调用方属于组织内受信账号，组织身份 RCP 不触发拒绝。
3. **检查调用方身份策略**：`ReleaseDeployPolicy` 显式允许 `s3:PutObject` 到目标 ARN，满足动作与资源前缀。
4. **检查权限边界**：`ReleaseDeployBoundary` 显式允许同一动作与资源前缀，因此交集保留该权限。
5. **检查资源策略**：生产账号桶策略显式允许 `ReleaseDeployRole` 角色 ARN 执行 `s3:PutObject`；调用方身份策略与资源策略同时允许，满足跨账户的交集要求。
6. **检查会话策略**：本案例未在 `AssumeRoleWithWebIdentity` 请求中传入会话策略；若传入，会话策略也必须允许该动作，否则交集失败。
7. **合并结果**：无显式拒绝，且所有必要交集均满足，结果为 `Allow`。

归档的 IAM 策略解析代码把 `PolicyDocument.all_allowed_actions` 实现为“先收集 `Effect=Allow` 的展开动作，再减去 `Effect=Deny` 的动作”，可帮助静态检查策略文档中的动作覆盖与显式拒绝关系，但不替代 AWS 运行时对条件键的求值。[policy_document.py](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/上游原文/cloudsplaining/policy_document.py) L72–L90 通配符动作可通过 `policy_sentry.expand` 展开再核对，例如把 `s3:*` 展开为服务动作列表，避免只凭字面误判权限范围。[expand.py](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/上游原文/policy_sentry/expand.py) L17–L54

## 6. 失败与攻击面分支

### 6.1 目录锚点篡改与匹配接管

最直接的攻击面是改变“本地对象与云端对象如何绑定”：

- **修改 `mS-DS-ConsistencyGuid`**：拥有该属性写权限的主体可改变本地对象的源锚点。若原对象已同步，导出会报错并冻结该对象后续变更，直到锚点改回；若配合新建对象、复用 UPN 或主 SMTP，则可能撞上软匹配保护或 `AttributeValueMustBeUnique`。[plan-connect-design-concepts.md](../上游原文/entra-docs/plan-connect-design-concepts.md) L51–L58 [how-to-connect-install-existing-tenant.md](../上游原文/entra-docs/how-to-connect-install-existing-tenant.md) L52–L67
- **关闭 `BlockSoftMatchEnabled`**：攻击者创建与高权限云账号同名 UPN 或主 SMTP 的本地用户，可能触发软匹配并接管权威源。文档特别说明 Entra 默认不会把本地用户软匹配到已有管理员角色的云用户，但一旦管理员为排障移除了角色并完成匹配，后续恢复角色就会把高权限授予被接管的身份。[how-to-connect-install-existing-tenant.md](../上游原文/entra-docs/how-to-connect-install-existing-tenant.md) L238–L245
- **滥用硬匹配旁路**：2026-07-01 后，目标云用户已有 `onPremisesObjectIdentifier`、已分配高权限角色或具备高权限角色资格时，硬匹配被阻止。若租户长期保持 `allowOnPremUpdateOfOnPremisesObjectIdentifierEnabled` 开启，硬匹配保护被削弱，可能把错误本地对象绑定到高权限云账号。[how-to-connect-install-existing-tenant.md](../上游原文/entra-docs/how-to-connect-install-existing-tenant.md) L104–L144 [how-to-connect-syncservice-features.md](../上游原文/entra-docs/how-to-connect-syncservice-features.md) L122–L128
- **滥用同步账户或目录复制**：PHS 与同步引擎场景下，持有目录复制权限的 `MSOL_` 服务账户或同步服务器可写入身份锚点或导出目录数据。归档检测映射要求在本地 AD 关注 `4662`、`4738`、`4720`、`4742`，在同步侧关注 `AttributeValueMustBeUnique` 与 `InvalidHardMatch`。[检测映射.md](../检测映射.md) L7–L12

一旦人员身份被错误绑定，后续 SAML 登录会以受害者 UPN 和 `ImmutableID` 进入 AWS 人员角色；如果此时攻击者同时能触发作者权限提交发布工作流，人员链与工作负载链就会在发布审批和 S3 读权限上形成组合影响。

### 6.2 AD FS 令牌签名密钥与联合域篡改

AD FS 信任边界的核心是令牌签名证书私钥。归档的 `ADFS.ps1` 展示构造刷新令牌时需要提供签名证书 PFX 与加密证书 PFX，并由签名私钥签名令牌。[ADFS.ps1](../上游原文/AADInternals/ADFS.ps1) L163–L219

归档的 `FederatedIdentityTools.ps1` 展示了两种联合配置滥用：

- 对已联合域，读取现有联合设置，并把攻击者控制的 `NextSigningCertificate` 写回联合配置，保留原签发方与 URL；
- 对托管域，直接把域认证改为 Federated，并把签名证书替换为攻击者证书。

[FederatedIdentityTools.ps1](../上游原文/AADInternals/FederatedIdentityTools.ps1) L690–L720 [FederatedIdentityTools.ps1](../上游原文/AADInternals/FederatedIdentityTools.ps1) L777–L795

这类修改对应 Entra 审计活动 `Set federation settings on domain`，归档 Sigma 规则即以此作为检测选择条件。[azure_federation_modified.yml](../上游原文/sigma/azure_federation_modified.yml) L16–L22 此外，AD FS Hybrid Health 服务被删除或新增虚假 AD FS 服务器，可能干扰混合健康监控，归档提供了 `MICROSOFT.ADHYBRIDHEALTHSERVICE/SERVICES/DELETE` 与新增服务器规则作为方向参考。[azure_aadhybridhealth_adfs_service_delete.yml](../上游原文/sigma/azure_aadhybridhealth_adfs_service_delete.yml) L22–L27

### 6.3 PTA Agent 与替代认证路径

若租户改用 PTA，风险重心从联合签名密钥转到本地 Agent 与注册流程：Agent 注册由 Hybrid Identity Administrator 完成，Azure SQL Database 保存 Agent 公钥，Agent 用私钥解密云端下发的密码验证请求，并通过双向 HTTPS 与 Service Bus 通信。文档要求把运行 Agent 的服务器当作域控制器加固。[how-to-connect-pta-security-deep-dive.md](../上游原文/entra-docs/how-to-connect-pta-security-deep-dive.md) L62–L106 [how-to-connect-pta-security-deep-dive.md](../上游原文/entra-docs/how-to-connect-pta-security-deep-dive.md) L125–L152

归档 `PTA.ps1` 的 `Register-PTAAgent` 与 `SyncAgent.ps1` 的 `Register-SyncAgent` 通过 `Register-ProxyAgent` 注册代理并可续期信任、导出 PFX 证书。[PTA.ps1](../上游原文/AADInternals/PTA.ps1) L6–L59 [SyncAgent.ps1](../上游原文/AADInternals/SyncAgent.ps1) L6–L57 获得高权限 Entra 令牌的攻击者可滥用注册流程植入代理，或窃取 Agent 私钥响应密码校验请求；因此需要监测 Agent 新增与证书轮换事件。

### 6.4 GitHub 工作流身份与触发器滥用

工作负载身份分支主要有四类失配：

1. **信任策略主体过宽**：只写 `repo:beichen-cloud/*`、只校验 `repository_owner`，或不锁定环境与 `job_workflow_ref`，都会让非发布分支、非发布工作流甚至同组织其他仓库换取发布角色。使用不可变数字 ID 可避免仓库重命名或转移后被命名空间回收利用。[oidc.md](../../../../../供应链/构建与发布信任链/仓库事件与工作流身份/上游原文/github-docs/oidc.md) L168–L182
2. **误用 `pull_request_target` 检出并执行 PR 代码**：该事件运行在基础仓库上下文，能读取基础仓库 Secrets 与可写 `GITHUB_TOKEN`；若 `actions/checkout` 显式检出 PR head 并在后续步骤运行构建或测试，就形成 pwn request。[securely-using-pull_request_target.md](../../../../../供应链/构建与发布信任链/仓库事件与工作流身份/上游原文/github-docs/securely-using-pull_request_target.md) L18–L44 若该 Job 还声明 `id-token: write`，PR 代码可能申请 OIDC 令牌；此时 AWS 信任策略的精确 `sub`、环境与 `job_workflow_ref` 成为最后一道防线。
3. **`workflow_run` 与 `issue_comment` 特权触发**：`workflow_run` 可读取 Secrets 并运行默认分支工作流，但上游 Artifact 可能来自 Fork PR；若直接解压执行，等价于在特权上下文运行不可信代码。`issue_comment` 允许任意可评论用户触发默认分支特权工作流，必须把评论正文视为不可信输入。
4. **权限与凭证外泄**：顶层未声明权限会继承仓库默认权限，`write-all` 会把宽权限传播到全部 Job；zizmor 将 `contents`、`id-token`、`packages`、`deployments` 等写权限列为高危。[excessive_permissions.rs](../../../../../供应链/构建与发布信任链/仓库事件与工作流身份/上游原文/zizmor/excessive_permissions.rs) L13–L37 旧版 `actions/checkout` 默认持久化凭证且上传整个工作区时，`GITHUB_TOKEN` 可能随 Artifact 泄露；即使 checkout v6+ 把凭证改存到临时目录，显式关闭持久化仍是基线。[artipacked.rs](../../../../../供应链/构建与发布信任链/仓库事件与工作流身份/上游原文/zizmor/artipacked.rs) L68–L87 actionlint 则将 `id-token` 的合法取值限定为 `write` 或 `none`。[rule_permissions.go](../../../../../供应链/构建与发布信任链/仓库事件与工作流身份/上游原文/actionlint/rule_permissions.go) L5–L22

### 6.5 AWS 策略与求值缺口

- **条件键缺失**：RCP/SCP 若直接用 `StringNotEquals` 判断 `aws:PrincipalOrgID` 或 OIDC `sub`，键缺失时条件不成立，`Deny` 可能不触发。归档 RCP 使用 `StringNotEqualsIfExists` 搭配 `BoolIfExists` 和 `Null` 检查；其中 OIDC 样例用 `Null` 单独拒绝缺少受信提供方 `sub` 键的请求。[identity_perimeter_rcp.json](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/上游原文/data-perimeter-policy-examples/identity_perimeter_rcp.json) L37–L80
- **资源边界误配**：资源边界 SCP 使用 `Deny + NotResource` 放行 AWS 托管资源；`NotAction` 在 Allow 语句中会随 AWS 新增动作自动扩大权限，静态检查工具需要展开通配符并人工复核 `NotAction`。[resource_perimeter_scp.json](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/上游原文/data-perimeter-policy-examples/resource_perimeter_scp.json) L4–L62 [expand.py](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/上游原文/policy_sentry/expand.py) L78–L126
- **受保护角色条件写错**：`Deny-modifications-to-specific-IAM-roles.json` 用 `ArnNotLike` 对 `aws:PrincipalARN` 放行应急角色；若错用普通 `StringLike` 或忘记替换占位符，会导致保护失效或应急通道被阻断。[Deny-modifications-to-specific-IAM-roles.json](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/上游原文/service-control-policy-examples/Deny-modifications-to-specific-IAM-roles.json) L26–L30
- **信任策略与 PassRole 组合提权**：若低权主体可执行 `iam:PassRole` 且 `Resource` 未限定角色 ARN、未用 `iam:PassedToService` 限定服务，就能把高权限角色传给计算服务；同时必须保护 `iam:UpdateAssumeRolePolicy` 与权限边界变更，以免信任策略被写入新主体。归档检测映射把 `iam:CreateAccessKey`、`glue:CreateDevEndpoint`、`lambda:CreateFunction`、`sts:AssumeRole` 与 `iam:UpdateAssumeRolePolicy` 列为高关注事件。[检测映射.md](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/检测映射.md) L14–L21 [aws_passed_role_to_glue_development_endpoint.yml](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/上游原文/sigma/aws_passed_role_to_glue_development_endpoint.yml) L16–L23 [aws_iam_backdoor_users_keys.yml](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/上游原文/sigma/aws_iam_backdoor_users_keys.yml) L21–L27

## 7. 日志证据链

### 7.1 观测点与关键字段

| 控制面 | 日志或数据源 | 关键字段与事件 | 用途 |
| --- | --- | --- | --- |
| 本地 AD | Windows Security 日志 | `4662`（目录对象属性访问，关注 `mS-DS-ConsistencyGuid` 属性 GUID 与复制权限）、`4738`、`4720`、`4742`；`objectGUID`、`objectSid`、UPN | 定位锚点、SID 或用户属性变更 |
| 同步引擎 | Entra Connect / Cloud Sync 导出与事件日志 | `AttributeValueMustBeUnique`、`AttributeConflictName=OnPremiseSecurityIdentifier` 或 `ProxyAddresses`、`InvalidHardMatch` | 区分硬匹配被保护阻止与软匹配冲突 |
| AD FS 与 Entra | Entra Audit Logs、Activity Logs、混合健康日志 | `Set federation settings on domain`、`Update user`、`Set directory feature on tenant`、AD FS Hybrid Health 服务变更 | 发现联合域、签名证书、匹配开关变更 |
| AWS | CloudTrail | `errorCode`、`errorMessage`、`userIdentity.type`、`userIdentity.arn`、`userIdentity.sessionContext`、`requestParameters.roleArn`、`requestParameters.roleSessionName`、S3 请求对象键 | 还原 STS 换发、角色会话、SAML/OIDC 联邦来源与资源访问结果 |
| GitHub | Enterprise Audit Log 与工作流运行元数据 | `workflow_run.created`、`workflow_run.completed`、`workflow_job.prepared`、`run_id`、`run_attempt`、环境审批记录、OIDC 主体声明调试输出 | 还原触发事件、工作流引用、审批与实际下发权限 |

CloudTrail 字段与入口依据 AWS 专题检测映射整理，其中 `sessionContext` 包含 `sessionIssuer`、`mfaAuthenticated`、`creationDate` 与 `webIdFederationData`，可用于区分角色会话、MFA 会话与 OIDC/SAML 联邦。[检测映射.md](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/检测映射.md) L5–L12 GitHub 侧则用 `workflow_job.prepared` 记录的 Secrets 名称列表与 `workflow_run` 事件复盘触发上下文。[检测映射.md](../../../../../供应链/构建与发布信任链/仓库事件与工作流身份/检测映射.md) L7–L12

### 7.2 两个需要还原的时间线

**时间线 A：人员链异常**

1. `02:10:14Z` 本地 AD 对某用户的 `mS-DS-ConsistencyGuid` 或用户属性发生修改，对应 `4662` 或 `4738`；同一主体可能写入 `objectSid` 或重建用户。
2. `02:12:40Z` Entra Connect 导出阶段出现 `InvalidHardMatch` 或 `AttributeValueMustBeUnique`，说明云端匹配保护或唯一性约束命中。
3. `02:18:05Z` Entra 审计出现 `Set federation settings on domain` 或匹配开关变更，需核对操作者、来源 IP 与变更前后值。若出现 AD FS 混合健康服务删除，则同时比对 `resourceId` 含 `AdFederationService` 的 Administrative 日志。
4. `02:22:31Z` AWS CloudTrail 出现 SAML 角色会话的 `AssumedRole` 请求；`sessionContext.webIdFederationData`、`sessionIssuer.arn` 与角色会话名指向人员角色，随后出现对 `releases/*` 的 `GetObject`。此时需要把 AWS 会话时间与 Entra 用户 `onPremisesImmutableId`、UPN 和登录日志对齐。

**时间线 B：工作负载链异常**

1. GitHub Audit Log 记录 `workflow_run.created`，触发事件可能是 `pull_request_target`、`workflow_run` 或分支 `push`；`workflow_job.prepared` 显示实际工作流路径、环境与 Secrets 名称列表。
2. 如果 Job 具备 `id-token: write`，Runner 可向 OIDC 提供方请求 JWT；信任策略的 `aud`、`sub` 与 `job_workflow_ref` 决定 `sts:AssumeRoleWithWebIdentity` 是否成功。
3. CloudTrail 记录 STS 请求与后续 S3 访问：成功的角色会话以 `userIdentity.type=AssumedRole`、`sessionIssuer.type=Role` 出现，失败的换发请求则查看 `errorCode` 与目标 `roleArn`。归档 Sigma 规则用 `userIdentity.type=AssumedRole` 与 `sessionIssuer.type=Role` 识别 `AssumeRole` 使用场景，可作为字段设计参照。[aws_sts_assumerole_misuse.yml](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/上游原文/sigma/aws_sts_assumerole_misuse.yml) L20–L24
4. 若同一时间段出现异常 Artifact 上传或下载，则结合 zizmor 的 ArtiPACKED 检查与 GitHub 审计日志判断 `GITHUB_TOKEN` 是否随工作区外泄。

### 7.3 跨系统关联键与易错点

- **锚点对齐**：把本地 `mS-DS-ConsistencyGuid` 与云端 `onPremisesImmutableId` 都按 Base64 比较；不要把十六进制 GUID 文本与 Base64 字符串直接比对。
- **SID 对齐**：本地 `objectSid` 对应云端 `onPremisesSecurityIdentifier`，可用于识别 “不同 sourceAnchor、相同 SID、相同主 SMTP” 的 `OnPremiseSecurityIdentifier` 冲突。
- **时间对齐**：所有时间统一到 UTC，并注意本地 AD、Entra 与 AWS 的采集延迟，不把“同一分钟”直接当作因果。
- **SAML 会话关联**：从 CloudTrail 的角色 ARN、角色会话名、`webIdFederationData` 反查 Entra 登录与 SAML 断言；`ImmutableID` 与 UPN 是主体连接键，不是 AWS 访问密钥。
- **OIDC 运行关联**：CloudTrail 不一定保存完整 OIDC JWT 声明，需用 `run_id`、`run_attempt`、工作流路径、环境审批时间、角色 ARN 与 `roleSessionName` 在 GitHub Audit Log 与 CloudTrail 之间对齐。

## 8. 检测映射与响应方向

### 8.1 跨系统检测方向

| 风险场景 | 目录与同步侧判据 | 工作流侧判据 | AWS 侧判据 | 响应方向 |
| --- | --- | --- | --- | --- |
| 篡改 `mS-DS-ConsistencyGuid`、关闭匹配保护 | `4662`/`4738` 针对目标属性；`AttributeValueMustBeUnique`、`InvalidHardMatch`；Entra `Set directory feature on tenant` | 无直接工作流事件，核查是否为同一操作者 | 后续人员角色 `AssumeRole` 与敏感读取；`sessionContext.webIdFederationData` | 立即恢复租户保护开关，禁用旁路标志，冻结同步并核对本地锚点历史；撤销异常会话 |
| 联合域或签名证书篡改 | `Set federation settings on domain`；AD FS Hybrid Health 服务增删；域控与 AD FS 主机证书导出行为 | 检查攻击者是否借机修改发布工作流或环境规则 | 新签发证书对应的 SAML 角色会话；异常 `roleArn` 与 `roleSessionName` | 移除未授权签名证书，轮换令牌签名证书，禁用受影响联合域或角色信任并排查签发的所有会话 |
| OIDC 主体过宽或分支/环境绕过 | 无 | zizmor `dangerous-triggers`、`excessive-permissions`、`artipacked`；actionlint 权限语法；Scorecard `Token-Permissions`；`workflow_job.prepared` 的权限与环境审批记录 | 受信 `sub` 之外的 `AssumeRoleWithWebIdentity` 成功或失败记录；RCP 显式拒绝事件 | 收紧信任策略 `aud`/`sub`/`job_workflow_ref` 并改用不可变格式；收紧顶层 `permissions: {}`；阻断不可信检出；轮换角色权限 |
| 受保护角色或权限边界被修改 | 无 | 保护发布工作流变更审计 | CloudTrail `iam:UpdateAssumeRolePolicy`、`iam:DeleteRolePermissionsBoundary`、`iam:PutRolePermissionsBoundary`；SCP 拒绝记录 | 检查 SCP 与角色策略基线，恢复信任策略与边界，核查是否伴随 `iam:PassRole` 或新建 Access Key |
| 公开或跨账户桶策略暴露 | 无 | 无 | CloudTrail `s3:PutBucketPolicy`；静态检查 `internet_accessible_actions`；Access Analyzer 外部访问 | 撤销公开授权，限制 Principal、资源前缀与条件，启用 RCP 显式拒绝 |

上表只给出检测方向与字段判据，不提供可部署的 Sigma、YARA 或 Suricata 规则。归档规则可用于核对字段语义，但上线前必须按本地日志模式另行验证误报。

### 8.2 发布前静态门禁

- 工作流静态检查：使用 zizmor 检查 `dangerous-triggers`、`dangerous-checkout`、`excessive-permissions`、`artipacked`；使用 actionlint 校验权限 scope 与触发事件语法。危险触发判断中，`pull_request_target` 除单步 `actions/labeler` 外的用法被列为高危，`workflow_run` 与 `issue_comment` 同样被列为高危。[dangerous_triggers.rs](../../../../../供应链/构建与发布信任链/仓库事件与工作流身份/上游原文/zizmor/dangerous_triggers.rs) L57–L105 [rule_permissions.go](../../../../../供应链/构建与发布信任链/仓库事件与工作流身份/上游原文/actionlint/rule_permissions.go) L52–L82
- AWS 策略静态检查：使用 `policy_sentry` 展开通配符后核对 `s3:*`、`sts:*` 的实际动作范围；使用 `cloudsplaining` 检查无资源约束的写动作、权限管理动作、凭证暴露动作与跨账户信任主体；上线前用 IAM Access Analyzer 对外部访问和新增权限做校验。[policy_document.py](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/上游原文/cloudsplaining/policy_document.py) L92–L121 [assume_role_policy_document.py](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/上游原文/cloudsplaining/assume_role_policy_document.py) L52–L90

### 8.3 响应步骤

1. **隔离身份映射**：发现异常硬/软匹配或锚点修改时，立即关闭 `allowOnPremUpdateOfOnPremisesObjectIdentifierEnabled`，恢复 `BlockSoftMatchEnabled` 与硬匹配保护，冻结相关同步对象，保存 AD 属性历史和 ADSync 日志。
2. **撤销联合信任**：发现未知令牌签名证书、`NextSigningCertificate` 或 AD FS 健康服务变更时，移除未授权证书/提供方，轮换签名密钥，撤销相关角色会话，并检查是否已有新 Access Key 或权限边界变更。
3. **收紧工作负载主体**：发现非预期 OIDC 换发时，先冻结角色或移除信任策略中的宽条件，再核对 GitHub 运行记录与环境审批；修复后将 `sub` 迁移到不可变格式，锁定 `environment` 与 `job_workflow_ref`。
4. **收口资源与组织边界**：发现跨账户或公开桶策略暴露时，先撤销异常 Principal，恢复组织 RCP/SCP 事件告警，再按最小前缀与最小动作重建桶策略；检查 `iam:PassRole`、`iam:UpdateAssumeRolePolicy` 等高危动作的调用链。

## 9. 未执行声明、假设与缺口

- **未执行声明**：本文的全部策略求值、匹配判断、OIDC `sub` 拼接与日志时间线均为静态推演；未在本地或云租户运行 Entra Connect、AD FS、PTA Agent、PowerShell 脚本、AWS CLI、GitHub Actions、zizmor、actionlint、policy_sentry 或 cloudsplaining，也未在真实租户、AWS 账号或 GitHub 仓库验证。
- **假设**：人员进入 AWS 使用 IAM Role SAML 联邦而非 IAM Identity Center；SAML 控制台属性映射与角色属性名由平台管理员按 AWS 与 Entra 文档另行配置；OIDC 登录动作的 audience 取 `sts.amazonaws.com`；带不可变数字 ID 的自定义 `sub` 依据归档文档 L345 与 L409–L422 组合推导。
- **缺口**：归档没有 IAM Identity Center 文档，无法在本库内核对其权限集与主体属性；没有 PHS 与同步账户全量权限的独立源码证据，只采用专题已有结论；没有真实 CloudTrail 样本验证 `webIdFederationData` 结构；没有在 AWS 上验证 RCP 对 `sts:AssumeRoleWithWebIdentity` 的实际生效范围，只按归档样例的语句结构做策略语义推演。
- **复核建议**：在实际落地前，应由租户管理员核对 OIDC 提供方、SAML 属性映射、RCP 挂接点与 CloudTrail 字段；用最小测试账号验证跨账户 S3 写入，再开启拒绝策略，避免将静态样例直接复制到生产。

## 10. 来源与版本

本案例引用的行号均以三个专题归档的固定提交为准：

- 目录信任与身份同步：`MicrosoftDocs/entra-docs` `b38714994adddaa78114e6550c2adaa5c6c340df`（MIT）、`Gerenios/AADInternals` `13f207d9ec08761ac85d9fb1311ecb719e25add4`（MIT）、`SigmaHQ/sigma` `5ba74f214919cf937f1f1c37ea0044940913eca0`（DRL-1.1）；见[上游原文清单](../上游原文/README.md)。
- AWS 权限求值：`aws-samples/data-perimeter-policy-examples` `398e6d19f6961dc151cb90aa7f9eb0d1101377ec`（MIT-0）、`aws-samples/service-control-policy-examples` `fa87634990e6c4f8af744e7041520a8ee582011d`（MIT-0）、`salesforce/cloudsplaining` `2fd50970007334e86af383f645480ac1d19d3495`（BSD-3-Clause）、`salesforce/policy_sentry` `dd15615eef0aaecb3fe7c78db7b5ecb847225308`（MIT）、`SigmaHQ/sigma` `5ba74f214919cf937f1f1c37ea0044940913eca0`（DRL-1.1）；见[上游原文清单](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/上游原文/README.md)。
- 仓库事件与工作流身份：`zizmorcore/zizmor` `e861826137568f6c76fc89d1a5f55e520f47d6bd`（MIT）、`ossf/scorecard` `315fcf486ec33d15721263037cf7d5394251e386`（Apache-2.0）、`rhysd/actionlint` `011a6d15e749bb3f2d771eed9c7aa0e7e3e10ee7`（MIT）、`github/docs` `92b5c4d58ad626ce9babb7aef4e37f687f76f1ca`（CC-BY-4.0）；见[上游原文清单](../../../../../供应链/构建与发布信任链/仓库事件与工作流身份/上游原文/README.md)。

本案例配套文件：

- [证据片段](证据片段.md)：按归档相对路径、行号与固定提交摘录的关键原文及跨系统作用说明。
- [输入输出与参考答案](输入输出与参考答案.md)：九道静态推演练习，包含输入、预期输出与参考答案。

三个专题入口：[目录信任与身份同步](../README.md)、[AWS 权限求值](../../../../../云与容器/容器与云原生/云身份与资源权限/AWS权限求值/README.md)、[仓库事件与工作流身份](../../../../../供应链/构建与发布信任链/仓库事件与工作流身份/README.md)。

<!-- kb-navigation:start -->

- [证据片段.md](证据片段.md)
- [输入输出与参考答案.md](输入输出与参考答案.md)

<!-- kb-navigation:end -->
