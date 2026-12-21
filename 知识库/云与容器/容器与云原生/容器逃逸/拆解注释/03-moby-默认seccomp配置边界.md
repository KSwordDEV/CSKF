# 03：moby 默认 Seccomp 配置边界

- 对应上游：`../上游原文/moby/profiles/seccomp/default.json`（提交 `49e76d1c56579ef68d44b95a832671783061cae3`，Apache-2.0）

## 1. 默认拒绝基线：`default.json:2`

```json
{
  "defaultAction": "SCMP_ACT_ERRNO",
  ...
}
```

### 逐项注释
1. **白名单模型**：`defaultAction` 为 `SCMP_ACT_ERRNO`，意味着任何未在 `syscalls` 数组中显式声明 `SCMP_ACT_ALLOW` 的系统调用都会直接返回错误码（`EPERM`），而不是放行。
2. **对逃逸链的阻断作用**：大量容器逃逸技术（如 `CVE-2022-0492` 依赖的 `unshare` + `mount`、`CAP_DAC_READ_SEARCH` 依赖的 `open_by_handle_at`、内核模块加载 `init_module`/`finit_module`、以及 `bpf` 系统调用）均不在普通非特权白名单中。

## 2. 按能力条件放行的高危系统调用：`default.json:589-613`

在 `default.json:589-613` 中，以下系统调用被集中归入同一条件块：
- 第 590 行：`"bpf"`
- 第 594 行：`"mount"`
- 第 602–604 行：`"umount"`、`"umount2"`、`"unshare"`
- 第 611 行：放行条件 `"includes": { "caps": ["CAP_SYS_ADMIN"] }`

### 逐项注释
1. **能力耦合效应**：只要容器被授予 `CAP_SYS_ADMIN`（例如 `--cap-add=SYS_ADMIN` 或 `--privileged`），Docker 默认 Seccomp 配置会自动解禁 `mount`、`umount2`、`unshare`、`bpf` 等一整组系统调用，导致 Seccomp 护栏与能力边界同时失守。
2. **版本演进差异**：不同版本的 moby/Docker 对 `clone`/`unshare` 及内核版本条件（`minKernel`）的放行规则存在调整；且在较新的 `moby/moby` 仓库中，默认配置路径已迁移至 `vendor/github.com/moby/profiles/seccomp/default.json`。生产审计需以目标节点实际加载的运行时版本与策略 JSON 为准。
3. **常见配置误区**：在 Kubernetes 中，历史上默认不对 Pod 启用 `RuntimeDefault` seccomp 配置（需显式设置 `seccompProfile.type: RuntimeDefault` 或集群级默认配置），这使同镜像在 K8s 默认配置下可能比 `docker run` 暴露更大的系统调用面。

## 来源与证据状态

- 来源：`moby/moby` 提交 `49e76d1c56579ef68d44b95a832671783061cae3`（Apache-2.0），取得日期 2026-12-21。
- 证据状态：静态配置阅读，未在实机加载测试。
