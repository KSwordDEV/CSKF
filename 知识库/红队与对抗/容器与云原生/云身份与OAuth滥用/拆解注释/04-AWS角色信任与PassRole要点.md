# AWS IAM 角色信任、传递与策略求值要点

本文是库内 AWS IAM 用户指南快照的行号对照注释，不是 AWS 代码注释。快照来自 `awsdocs/iam-user-guide` 仓库，README 标注其内容已归档、可能过时；下列结论以快照正文为依据，当前控制台字段和默认值可能已变化，需用现行 AWS 文档复核。原文在 `上游原文/aws-iam-docs/doc_source/`，许可与提交见文末。

## 1. 角色、信任策略与临时凭证

| 文件与行号 | 原文要点 | 阅读含义 |
| --- | --- | --- |
| `id_roles.md` 第 3 行 | IAM 角色是不与特定用户关联的身份，可由需要权限的实体承担；不拥有长期凭证（密码或访问密钥）。 | 角色安全性的核心在**谁可以代入**（信任策略）以及角色权限策略，而不是用户名密码。 |
| `id_roles_common-scenarios_aws-accounts.md` 第 15–43 行 | 跨账户访问流程：受信任账户中的管理员创建角色并附加权限，信任策略指定谁可代入；被授权实体调用 `AssumeRole` 获取临时凭证后访问。实际步骤使用 `sts:ExternalId` 等条件。 | 若信任策略过宽，第三方或同组织其他账户可被允许代入；分析应把“信任策略”与“角色的权限策略”分开。 |
| `id_roles_use_switch-role-ec2.md` 第 7 行 | 一个角色可被多个 EC2 实例使用，作为实例共同的启动权限边界；同账户角色可共享。 | 多个实例共享同一角色时，任何实例上的 SSRF/代码执行都可能取到该角色的凭证，影响范围相同。 |
| 同文件第 31–41 行 | EC2 应用从实例元数据服务 `iam/security-credentials/role-name` 取得临时凭证；实例元数据端点在 `169.254.169.254`，凭证到期前由 SDK/实例刷新。 | 云元数据服务既是凭证自动续期渠道，也是 SSRF 的高价值目标；是否可达取决于网络隔离与 IMDSv2 等设置。 |
| 同文件第 81–83 行 | 把角色传递给 EC2 需要 `iam:PassRole`；文档强调将可传递的角色限制到最小。 | 拥有 `iam:PassRole` 的主体可能把高权限角色绑定到新建或修改的计算资源上，从而提权；这是权限组合问题，不是角色信任策略漏洞本身。 |

## 2. `iam:PassRole`：权限不是 API 操作

| 位置 | 原文内容 | 注释 |
| --- | --- | --- |
| `id_roles_use_passrole.md` 第 3 行 | 很多 AWS 服务在配置时需要把一个角色“传给”服务，服务随后以该角色执行动作；通常配置时传一次。 | 角色传递是服务配置参数的一部分，例如把角色 ARN 填入 Lambda 的 `Role` 或 EC2 的实例配置。 |
| 同文件第 5 行 | 要把角色传给服务，用户必须拥有 `iam:PassRole`。 | 有 `iam:PassRole` 不等于能调用角色内的任意 API；它允许把角色权限授予目标服务，再由该服务使用。 |
| 同文件第 13–15 行 | 可用 `Resources` 限制可传递的角色 ARN；可用 `iam:PassedToService` 条件键限制可传给哪个服务主体。 | 最小化 `Resource` 与条件键可直接收窄“角色→服务”组合。 |
| 同文件第 18–60 行 | 示例给出三件事：角色权限策略、角色信任策略允许 `ec2.amazonaws.com` 执行 `sts:AssumeRole`、用户策略只允许对指定前缀角色做 `iam:PassRole`（通常加上 `iam:GetRole`）。 | 三层策略缺一不可且各管一件事；用户策略控制谁能“传”，角色信任策略控制服务能否“接”，角色权限策略控制接了之后能做什么。 |
| 同文件第 110–112 行 | `PassRole` 不是 API 调用，不生成 CloudTrail 的 `PassRole` 日志；要追踪某个角色传给了哪个服务，应查接收或配置该资源的事件（例如 Lambda 的 `CreateFunction`）。 | 检测要基于实际服务配置 API（`CreateFunction`、`RunInstances`、更新函数配置等）及其请求参数中的角色 ARN，而不是寻找名为 `PassRole` 的 CloudTrail 事件。 |

**错误组合示例**（属于权限设计说明，不是实验）：某低权限用户拥有 `iam:PassRole` 且资源范围是 `*`，同时拥有 `lambda:CreateFunction` 与 `lambda:UpdateFunctionConfiguration`，那么其可把管理员角色绑定到一个可控制的 Lambda 函数，再让 Lambda 以该角色调用资源。求值时的 `PassRole` 检查发生在服务 API 侧；CloudTrail 记录的是 `CreateFunction` 等 API 调用。是否成功还取决于目标服务的信任策略是否允许该服务主体、调用者是否有创建/调用函数本身的权限。

## 3. 信任策略中的 Principal 与 OIDC 条件

| 位置 | 原文要点 | 风险/检测含义 |
| --- | --- | --- |
| `reference_policies_elements_principal.md` 第 3 行及第 54–68 行 | 信任策略指定可承担角色的主体；把账户 ARN 指定为 principal 时，是委托给该账户，账户管理员还可进一步把权限委托给该账户内的用户或角色；并不只等于 root 用户。 | 看到整账户 ARN 信任时，应把它视作对该账户（受其管理员控制）的信任，而不是只信任某个管理员。 |
| 同文件第 91–128 行 | 角色会话 principal（`arn:aws:sts::ACCOUNT:assumed-role/role/session`）与角色 ARN 的差异；资源策略如何限制会话。 | 审计资源策略中的主体时，要区分角色本体与会话实例；不同主体粒度对应不同限制。 |
| `id_roles_create_for-idp_oidc.md` 第 20–70 行 | OIDC 提供商的信任策略用 `Federated` principal、`sts:AssumeRoleWithWebIdentity`，并要求检查 OIDC 令牌的 `aud`；`sub` 等条件用于限定具体主体。 | 若信任策略只验证提供商的 `iss`/`aud` 而缺少 `sub` 或组织/仓库约束，任何持有该 OIDC 提供商签发的合法令牌的主体都可能满足条件。 |
| 同文件第 183–185 行 | GitHub OIDC 示例明确警告：若不把 `token.actions.githubusercontent.com:sub` 限制到特定组织、仓库或分支，你控制之外的组织或仓库里的 GitHub Actions 可以承担关联到该 GitHub IdP 的角色。 | 这是 OIDC 信任策略配置的典型过宽条件；条件字符串是否包含仓库/分支限定是检测重点。 |
| 同文件第 187–230 行 | 示例：`StringEquals` 精确限制到 `repo:GitHubOrg/GitHubRepo:ref:refs/heads/GitHubBranch`；`StringLike` 放宽到仓库任意分支 `repo:GitHubOrg/GitHubRepo:*`；全文限制到组织下仓库使用 `repo:GitHubOrg/*`。 | `StringLike` + 通配符扩展范围。过宽模式比 `StringEquals` 应触发更严格的人工复核。 |

## 4. 策略求值逻辑与检测边界

`reference_policies_evaluation-logic.md` 给出了单账户内求值顺序（第 26–38 行把策略类型排序，第 62–125 行给出判定流程）：

1. **显式拒绝优先**：任何适用策略中的显式 `Deny` 直接拒绝（第 38 行、第 72 行）。
2. **默认隐式拒绝**：没有显式允许即拒绝，账户 root 用户例外（第 63 行）。
3. **SCP**：组织 SCP 必须允许该请求；SCP 与身份策略/边界同时存在时取交集（第 34 行、第 54 行、第 74 行）。
4. **资源策略**：同账户中，资源策略的允许与身份策略的允许对多数资源取并集（第 42 行、第 76 行）；但角色信任策略和 KMS 密钥策略是例外，必须有显式允许（第 78 行）。
5. **权限边界**：身份策略与权限边界取交集（第 48 行、第 118 行）。
6. **会话策略**：角色会话还受会话策略交集限制（第 36 行、第 120–125 行）；资源策略直接授权给角色会话 ARN 时，隐式拒绝可能不影响最终决定（第 80 行、第 92 行）。

读法：分析一个角色能做什么时，不能只看角色的 identity policy。要把 SCP、权限边界、会话策略、资源策略（含信任策略）叠加；反过来，资源策略显式允许会话 ARN 可能绕过身份策略的隐式拒绝，这解释了为什么**角色内权限收紧并不总能阻止资源侧授权**。这是对文档规则的推演，具体请求仍需以 AWS 服务端返回为准。

## 5. CloudTrail 观测字段

`logging-using-cloudtrail.md` 第 34–84 行给出的示例事件里，`userIdentity` 的字段包括：

- `type: "AssumedRole"`；
- `principalId`（形如 `AROA...:session-name`）与 `arn`（形如 `arn:aws:sts::ACCOUNT:assumed-role/role-name/session-name`）；
- `accessKeyId`、`sessionContext.sessionIssuer`（`type: Role` 等）与 `sessionContext.attributes`；
- 顶层 `eventSource`、`eventName`、`sourceIPAddress`、`userAgent`、`requestParameters`、`responseElements`。

这些字段可用于区分“某角色会话调用了 API”与“某用户直接调用 API”。但角色是通过 `PassRole` 传给服务后，服务再代入执行，因此**传递动作本身**通常出现在创建/修改服务的 CloudTrail 事件参数中。第 34–84 行只展示示例结构，具体事件字段随服务变化；本专题没有调用 AWS API 验证。

## 6. 最小审查清单

1. 信任策略：逐条列出 `Principal`（尤其 `{"AWS": "arn:aws:iam::ACCT:root"}` 这类整账户委托）、`Action`（是否仅 `sts:AssumeRole*`）与 `Condition`（OIDC 的 `aud`、`sub` 是否具体；有没有 `StringLike` 过宽通配）。
2. 身份策略：谁拥有 `iam:PassRole`、资源范围是否被 ARN/前缀限制、是否加了 `iam:PassedToService`；这些主体还能调用哪些接收角色的服务 API（创建/更新函数、启动实例、创建任务等）。
3. 服务信任：目标服务主体是否在角色信任策略中被允许；仅拥有 PassRole 不会让任意服务代入任意角色。
4. 权限交集：SCP、权限边界、会话策略以及资源策略是否可能把有效权限再收窄；记住资源策略对会话 ARN 的直接授权。
5. 日志：不要找 `PassRole` 事件；围绕 `CreateFunction`、`UpdateFunctionConfiguration`、`RunInstances` 等服务 API 的 `requestParameters` 中的 role ARN 建立检测，并与 `userIdentity` 关联。

## 出处、版本、取得时间与许可

- 来源：awsdocs/iam-user-guide，固定提交 `e2b8637a825b9f292bb04af61277d067dfcc5676`（仓库已归档，快照中包含内容过时提示）。
- 库内目录：[上游原文/aws-iam-docs/](../上游原文/aws-iam-docs/)；许可：Creative Commons Attribution-ShareAlike 4.0 基础上按仓库 LICENSE 声明的修改版 MIT（以 `上游原文/aws-iam-docs/LICENSE` 原文为准）。取得日期 2026-12-20。
- 本文只摘录/对照文档段落，未发送 AWS API 请求，未在 AWS 账户中验证。
