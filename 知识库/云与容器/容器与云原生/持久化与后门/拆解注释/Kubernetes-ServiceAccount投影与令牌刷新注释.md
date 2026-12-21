# 拆解注释：Kubernetes ServiceAccount 投射、缓存与校验

本文是逐函数中文注释与行号对照，不是上游源码改写。归档原文位于 `../上游原文/kubernetes/`，固定提交 `5a0d3e2fd9a437f38c0243f8f8c0dc8c726d3086`，Apache-2.0（原文 `LICENSE` 已保留）；官方文档原文位于 `../上游原文/kubernetes-website/`，提交 `62f19daf4d8c5966182d190f17f7f97ee6597a43`，CC BY 4.0。取得日期 2026-12-20。以下行号均指归档文件；仅作静态阅读，未编译或运行 Kubernetes。

机制主文见 [机制与源码拆解](../机制与源码拆解.md)，检测侧见 [检测映射](../检测映射.md)。

## 1. `admission.go`：Pod 创建/动态更新时注入令牌卷

文件路径：`上游原文/kubernetes/plugin/pkg/admission/serviceaccount/admission.go`（相对本页为 `../上游原文/kubernetes/plugin/pkg/admission/serviceaccount/admission.go`）。

### 1.1 `Plugin.Admit`（143–158 行）

```go
func (s *Plugin) Admit(ctx context.Context, a admission.Attributes, o admission.ObjectInterfaces) (err error) {
    if shouldIgnore(a) { return nil }
    switch {
    case a.GetOperation() == admission.Create:
        return s.admitCreate(ctx, a, o)
    case a.GetOperation() == admission.Update && a.GetSubresource() == "dynamic":
        s.admitDynamicUpdate(a); return nil
    default:
        return nil
    }
}
```

- 145–147：`shouldIgnore` 先排除非 Pod、DELETE 及非 Pod 对象（284–296 行）；该入口只修改，不在这里做所有校验。
- 149–150：只有创建进入 `admitCreate`；普通 `Update` 并不重跑默认化。
- 151–153：`dynamic` 子资源只做 `admitDynamicUpdate`，不新增 ServiceAccount 或卷，只把旧 Pod 已有令牌卷挂到新容器（见 1.5）。
- 155–156：其余请求直接放行，验证阶段由 `Validate` 单独承担（校验逻辑不在本页展开）。

### 1.2 `admitCreate`（160–192 行）

逐段：
1. 161–168：取 Pod；若带 `api.MirrorPodAnnotationKey`（`kubernetes.io/mirror-pod`）注解则只调用 `Validate` 并返回，**不修改 mirror Pod**。源码注释解释：改动 spec 会让 kubelet 认为与期望不一致而立刻删除 Pod；因此 static Pod 创建的 mirror Pod 不享受本插件的默认 ServiceAccount/挂载注入。
2. 170–175：`ServiceAccountName` 为空 → 写入 `default`，同时写已弃用别名 `DeprecatedServiceAccount` 以保持 defaulting 稳定。
3. 177–180：`getServiceAccount(namespace, name)` 失败返回 `admission.NewForbidden(a, fmt.Errorf("error looking up service account %s/%s: %w", ...))`。缓存找不到且是 `default` 时会重试 10 次、每次间隔 100–200 ms（328–357）；其他账号仅再尝试一次 API 直查。
4. 181–183：若插件开关 `MountServiceAccountToken` 为真且 `shouldAutomount(serviceAccount, pod)` 为真，调用 `mountServiceAccountToken`。
5. 184–189：Pod 没有 `imagePullSecrets` 时，复制 ServiceAccount 的 `ImagePullSecrets` 名称到 Pod。
6. 191：最后把请求交给 `Validate`。

**边界**：mirror Pod 不经此路径获令牌；账号查不到是 Forbidden，并非“会延迟重试直到永远”；默认账号的 10 次重试只针对缓存缺失，底层大量 API 错误会直接返回。

### 1.3 `shouldAutomount`（299–310 行）

```go
func shouldAutomount(sa *corev1.ServiceAccount, pod *api.Pod) bool {
    if pod.Spec.AutomountServiceAccountToken != nil { return *pod.Spec.AutomountServiceAccountToken }
    if sa.AutomountServiceAccountToken != nil { return *sa.AutomountServiceAccountToken }
    return true
}
```

- Pod 字段（非 nil）优先于 ServiceAccount 字段；两者都 nil 才默认 true。
- `false` 的语义是跳过自动注入；不删除容器镜像或自定义卷里已有的凭据文件，也不验证 Pod 是否通过其他方式获得 token。
- 检测上应取 **Pod spec 值与 ServiceAccount 对象的有效值** 两层；只看 Pod 的 YAML 可能误判（Pod 未写，但 SA 写了 true/false）。

### 1.4 `mountServiceAccountToken`（498–564 行）与 `TokenVolumeSource`（566–617 行）

`mountServiceAccountToken` 算法：
1. 486? 不适用；从 498 起遍历 `pod.Spec.Volumes`，遇到名字以 `ServiceAccountVolumeName + "-"`（即 `kube-api-access-`）开头的卷就记录其名并停止（503–510）。
2. 无既有卷名时用 `generateName("kube-api-access-")` 生成新名（512–515）。
3. 构造只读 `VolumeMount`：`Name=tokenVolumeName`，`MountPath=DefaultAPITokenMountPath`（即 `/var/run/secrets/kubernetes.io/serviceaccount`）（517–522）。
4. **Init 容器**逐个检查 `MountPath == DefaultAPITokenMountPath`；已有同路径挂载则不加，否则追加挂载并设 `needsTokenVolume=true`（525–539）；**普通容器**同样处理（540–553）。
5. 若此前没有 `kube-api-access-*` 卷且至少一个容器需要挂载，追加 projected 卷，其 source 为 `TokenVolumeSource()`（555–563）。

关键细节：
- 只要**某个**容器缺令牌挂载、**没有**已有令牌卷，就创建卷；若所有容器都已有同路径挂载，则既不加挂载也不加卷（`needsTokenVolume` 保持 false）。
- 容器自己声明了同路径挂载时，该容器**不会被追加平台令牌挂载**，即使 `automount=true`。这会制造“Pod 有 automount 但容器内读不到 token”的合法配置状态，也可能与镜像内预置文件同路径重叠。
- 名字前缀匹配只用于识别已有卷，不会拒绝用户自定义同名卷；同名卷唯一的来源不会被改名。
- 函数只修改 Pod spec，不检查挂载目标里文件是否真实存在；实际文件由 kubelet 投射。

`TokenVolumeSource` 构造 projected 卷（566–617）：
- `DefaultMode` 明确设为 `corev1.ProjectedVolumeSourceDefaultMode`（592–593，防历史默认值差异 #104464）；
- Source 1：`ServiceAccountToken{Path:"token", ExpirationSeconds: 3607}`（594–600）；3607 来自 `serviceaccount.WarnOnlyBoundTokenExpirationSeconds = 60*60+7`（`pkg/serviceaccount/claims.go:40–46`），是投射卷的请求值；
- Source 2：`ConfigMap` 的 `kube-root-ca.crt` 里 key `ca.crt` → path `ca.crt`（568–580）；若 feature gate `KubeAPIServerWorkloadsTrust` 开启，则改为 `ClusterTrustBundle` 投影 `ca.crt`（581–589）；
- Source 3：DownwardAPI 取 `metadata.namespace` 写 `namespace` 文件（602–614）。
- 因此标准挂载目录通常有 `token`、`ca.crt`、`namespace`；缺文件、内容为空或挂载点被用户替换，都属于部署/配置现象而非令牌自动生成失败。

### 1.5 `admitDynamicUpdate`（435–496 行）

该函数只处理 `dynamic` 子资源，逐段：
1. 插件开关关闭→return（439–441）；旧对象不是 Pod→return（443–446）。
2. 当前 Pod 的 `automountServiceAccountToken` 显式为 false→return；否则若 lister 能查到 SA 且 `shouldAutomount(sa, pod)` 为 false→return（447–454）。**注意这是当前 Pod 与当前 SA 的判定，不是当初创建时的判定**；源码注释（435–437）称自动挂载决定在创建时作出，不会在这里新增令牌卷。
3. 遍历 `oldPod.Spec.Volumes` 找 `kube-api-access-*` 名（455–461）；没有则 return（462–464）。再确认当前 Pod 的卷列表仍包含该名，没有则 return（465–474）。
4. 对 `ContainerPairs(pod, oldPod, podutil.Containers)` 中 `Old==nil` 的**新容器**：若其 VolumeMounts 已有默认路径则跳过，否则追加对该令牌卷的只读挂载（475–495）。

**失败现象**：旧 Pod 创建时 `automount=false` 或发生了路径冲突→没有 `kube-api-access-*` 卷；后续 dynamic 更新即便新容器看似应该拿令牌，也不会补卷。反过来，旧 Pod 有卷而用户删掉卷后再更新→第 2 步不通过，旧 token 文件也可能已被 kubelet 移除。动态检查应比较 oldPod 与 newPod 的卷列表和新增容器挂载，而非只看新 Pod。

## 2. `token_manager.go`：kubelet 侧的请求、缓存与续期

文件：`../上游原文/kubernetes/pkg/kubelet/token/token_manager.go`。

### 2.1 常量、结构与构造（39–94 行）

- `maxTTL = 24 * time.Hour`、`gcPeriod = time.Minute`、`maxJitter = 10 * time.Second`（39–43）。
- `Manager.cache` 是受 `cacheMutex sync.RWMutex` 保护的 `map[string]*authenticationv1.TokenRequest`；`getToken` 字段为可替换函数，便于测试；`clock` 可注入（84–94）。
- `NewManager` 注入的 `getToken`：客户端为 nil 返回 `cannot use TokenManager when kubelet is in standalone mode`；调用 `ServiceAccounts(namespace).CreateToken`；若 NotFound 且服务不支持 `serviceaccounts/token`，用 `sync.Once` 缓存发现结果并返回 `the API server does not have TokenRequest endpoints enabled`；构造后立即起每分钟一次的 `cleanup` goroutine（45–82）。

### 2.2 `GetServiceAccountToken`（96–131 行）

```text
key = keyFunc(namespace, name, tr)          // 107
old, ok = get(key)                           // 109
if ok && !requiresRefresh(old): return old   // 111-113
new, err = getToken(name, namespace, tr)     // 115
if err != nil:
  !ok              -> error 'failed to fetch token: %v'                 // 118-119
  expired(old)     -> error 'token <key> expired and refresh failed: %v' // 120-121
  else             -> log "Couldn't update token", return old           // 122-125
set(key, new); return new                    // 129-130
```

逐段说明：
- 107–113：缓存键包含请求参数；即使缓存中有别的 expiration/audience/boundRef 令牌，只要键不同就无法复用。命中但 `requiresRefresh=true` 仍进入刷新。
- 115–119：无缓存且 CreateToken 失败，调用者得到带 `failed to fetch token` 的错误，投射卷无法写令牌。
- 120–121：有缓存但已过期且刷新失败，返回硬错误；旧令牌不能用。
- 122–125：有缓存、未过期但刷新失败，**仍返回旧 token 并记录错误日志**。因此检测刷新故障时不能只看 Pod/卷状态：令牌文件可能仍可用，日志是重要线索。
- 129–130：刷新成功就覆盖缓存；旧 token 的 JWT 可能仍到自身 exp 才失效，但 kubelet 不再下发它，缓存中的新值用于后续投射更新。

### 2.3 `requiresRefresh`（172–195 行）与 `keyFunc`（197–219 行）

`requiresRefresh`：
- 175–181：`Spec.ExpirationSeconds == nil` 时记录 `Expiration seconds was nil for token request`，返回 false，不刷新；这只适用于异常/不完整对象。
- 182–184：`now = clock.Now()`；`exp = tr.Status.ExpirationTimestamp`；`iat = exp - Spec.ExpirationSeconds`（即反推请求开始时间）。
- 186–189：随机 jitter 取 `[0, 10s)`；若 `now.After(iat + 24h - jitter)` 则返回 true。这是**缓存重用上限**逻辑，不是令牌的过期时刻。
- 190–193：若 `now.After(exp - (ExpirationSeconds*20/100) - jitter)` 则返回 true，即在到期前最后 20% 时间（整数运算）加抖动内提前刷新。

`keyFunc` 只把非敏感字段拼成日志安全 key：name、namespace、audiences、expirationSeconds、BoundObjectRef、以及 `tr.UID`（存在时）；源码注释说明 UID 用作 preconditions，避免 ServiceAccount 同名重建后返回旧 token（209–216）。**该 key 不含旧 TokenRequest.Status.Token 内容**，也不以 Secret 名作为缓存键。

`expired`（168–170）只是 `m.clock.Now().After(t.Status.ExpirationTimestamp.Time)`，没有 leeway；后台每分钟才清理过期缓存；删除 Pod 时 `DeleteServiceAccountToken(podUID)` 则遍历全部缓存删除 `Spec.BoundObjectRef.UID == podUID` 的条目（133–143）。

## 3. `claims.go`：绑定令牌声明与验证器

文件：`../上游原文/kubernetes/pkg/serviceaccount/claims.go`。

### 3.1 `Claims`（76–140 行）

公共声明：`Subject` 由 `apiserverserviceaccount.MakeUsername(sa.Namespace, sa.Name)` 生成；`Audience`、`IssuedAt`、`NotBefore` 取当前时间；`Expiry = now + expirationSeconds`；`ID` 为新 UUID（78–85）。私有 `kubernetes` 字段先填 namespace、ServiceAccount name/UID、Attestations（86–95）。

绑定选择 switch（97–133）：Secret 与 Pod 或 Node 同时非 nil 返回 `token can only be bound to one object type`；Pod 优先填 Pod ref，Node 若存在再填 Node ref；否则依次 Single Secret / Node / ValidatingWebhookConfiguration / MutatingWebhookConfiguration。`warnafter` 非零时以 `now + warnafter` 填 `WarnAfter`（135–137）。

可观测含义：同一 JWT 中的 Pod/Node/Webhook 引用是校验器判断“绑定对象是否还存在”的输入；声称绑定 Node 或 Webhook 的令牌会有不同拒绝条件。Node 字段在 Pod 绑定中也出现（106–112），但不是额外查库要求（见下一节）。

### 3.2 `validator.Validate`（154–327 行）

| 行段 | 检查 | 失败返回/行为 |
| --- | --- | --- |
| 155–180 | `public.Validate(jwt.Expected{Time: nowTime})` | 过期/未生效/未来签发分别返回固定错误；偏解码失败返回 `service account token claims could not be validated`；意外错误返回不透明文案 |
| 182–205 | `GetServiceAccount(namespace, name)`，比 UID；若 `DeletionTimestamp` 早于 `now - jwt.DefaultLeeway` 则拒绝 | 取不到传播 err；UID 不符合返回 `service account UID (...) does not match claim (...)`；已删返回 `service account ... has been deleted` |
| 207–222 | 有 `secref` 则查 Secret，比 UID，检查删除标记 | 失败返回 `service account token has been invalidated` 或 `secret UID ... does not match ...` |
| 224–242 | 有 `podref` 则查 Pod、比 UID、检查删除标记 | 失败返回 `service account token has been invalidated` 或 `pod UID ... does not match ...` |
| 244–268 | 有 `noderef`：若同时绑定 Pod，只提取 Node name/UID，不查 Node；否则查 Node、比 UID、检查删除标记 | 查询失败返回 invalidated；UID 不符/已删分别固定错误 |
| 275–297 | Webhook 绑定时要求 feature gate `APIServerWebhookAuthenticationToken` 开启且 attestation `admissionReviewAPIGroups` 非空；再校验相应配置元数据 | 缺 gate/attestation 或配置校验失败都返回错误 |
| 299–310 | `warnafter` 非零时：超过则加审计注解 `authentication.k8s.io/stale-token` 并计数；否则 validTokensTotal 计数 | **不拒绝**；这是告警阈值而非有效期 |

返回值（312–326）把 namespace/name/UID、PodName/UID、NodeName/UID、Webhook 名称/UID、attestation groups 以及 `CredentialID = authenticationtokenjwt.CredentialIDForJTI(public.ID)` 交给认证/审计链。检测中如果只有 JWT 的 `sub` 而无返回值里的凭证 ID、Pod/Node 绑定，不易关联到具体 kubelet 请求。

删除宽限：无效判断统一用 `invalidIfDeletedBefore := nowTime.Add(-jwt.DefaultLeeway)`（183），意味着刚进入删除流程的对象在 leeway 内仍可能通过；这解释了“删除 Pod 后短时间内 TokenReview 仍成功”的现象，而文档（service-accounts.md:272–296）描述的是删除后立即失效的预期行为，实际以此处 leeway 与版本为准。

## 4. `legacy.go`：Secret 长期令牌校验

文件：`../上游原文/kubernetes/pkg/serviceaccount/legacy.go`。

### 4.1 `LegacyClaims`（42–68 行）

`Subject` 用 `MakeUsername(namespace, name)`；私有声明包含 `namespace`、ServiceAccount name/UID、Secret name，JSON key 都带 `kubernetes.io/serviceaccount/` 前缀；常量 `LegacyIssuer = "kubernetes/serviceaccount"`，以及 `LastUsedLabelKey = "kubernetes.io/legacy-token-last-used"`、`InvalidSinceLabelKey = "kubernetes.io/legacy-token-invalid-since"`（40、58–68）。该 legacy 路径没有 `Expiry` 字段可见（JWT 声明只填 Subject 和私有字段），因此“长期 Secret 令牌不过期”是设计行为而非漏检。

### 4.2 `legacyValidator.Validate`（92–186 行）

1. 93–117：要求 `sub`、namespace、serviceAccountName、serviceAccountUID、secret.name 全部非空；把 `sub` 拆成 namespace/name，必须和私有声明一致。
2. 119–125：`lookup=true` 时按 namespace/secretName 调 `GetSecret`；取不到返回 `Token has been invalidated`。
3. 126–129：Secret 有 `DeletionTimestamp` 即拒绝，**没有** claims 路径使用的 `DefaultLeeway` 宽限。
4. 130–133：`subtle.ConstantTimeCompare(secret.Data[v1.ServiceAccountTokenKey], []byte(tokenData))` 不为 0 → `Token does not match server's copy`。常量时间比较避免逐字节时间差，但仍只是本地校验。
5. 135–148：查 ServiceAccount，检查未删除、UID 一致；到这一步说明令牌仍可被 API Server 接受。
6. 150–158：若 Secret 有 `InvalidSinceLabelKey` 非空，写审计注解 `authentication.k8s.io/legacy-token-invalidated`、计数、更新 last-used，然后返回带修复提示的错误。
7. 161–176：遍历 `serviceAccount.Secrets`，若引用当前 Secret 则标记自动生成，添加 warning `Use tokens from the TokenRequest API ...` 与审计注解 `legacy-token-autogenerated-secret`；否则添加 `legacy-token-manual-secret` 注解并计数。
8. 178、188–202：`patchSecretWithLastUsedDate` 只在该 Secret 的 `last-used` 标签不是今天也不是明天时，用 merge patch 将 `LastUsedLabelKey` 写成 UTC 当日 `2006-01-02`。**只有 `lookup=true` 的认证请求会触发该写操作**；patch 失败只记录日志，不使认证失败。

### 4.3 观测要点

- 审计注解：`legacy-token-autogenerated-secret` 与 `legacy-token-manual-secret` 区分自动/手工来源；`legacy-token-invalidated` 标明已打失效标签仍被使用。手工 Secret 的令牌可无限期使用（除非删除对象/标签），是持久凭据检测的最高价值对象。
- API Server 会因 legacy 认证回写 Secret 标签，若审计仅看写操作可能被高频 last-used patch 噪声淹没；可按 `kubernetes.io/legacy-token-last-used` 过滤。
- `lookup=false` 时校验器只检查声明格式与 sub 一致性，不查 Secret 也不查 ServiceAccount；这依赖调用方配置，不能把该模式下的认证成功当作对象仍存在的证据。

## 5. 对照总结

| 阶段 | 投射令牌 | Secret legacy 令牌 |
| --- | --- | --- |
| Pod 创建 | ServiceAccount 准入插件加 projected 卷（除非 automount false/路径占用）；默认请求 3607s | 由 Pod volume 显式挂载 Secret；没有准入自动投影逻辑 |
| 续期 | kubelet 缓存，按 20% 窗口/24h 上限刷新，失败可退回未过期旧值 | 不续期；Secret 内容删除/修改才改变 |
| 失效 | 到期、对象删除（leeway 内可能仍通）、UID 变化、audience/Webhook 条件 | 删除 Secret/SA、令牌不匹配、UID 变化、invalid-since 标签；不按时间 |
| 观测 | kubelet `Couldn't update token`、审计 stale-token 注解、TokenRequest API 调用 | 审计 legacy-token-* 注解、Secret last-used patch、Secret 对象更改 |

未编译、未在集群运行；所有行号和错误字符串来自归档文件。
