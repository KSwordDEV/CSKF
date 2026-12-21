# 04：Pod Security Admission 基线校验与 `badPods` 对照

- 对应上游：
  - `../上游原文/kubernetes/staging/src/k8s.io/pod-security-admission/policy/check_privileged.go`（Apache-2.0）
  - `../上游原文/kubernetes/staging/src/k8s.io/pod-security-admission/policy/check_hostNamespaces.go`（Apache-2.0）
  - `../上游原文/badPods/manifests/...`（MIT）

## 1. PSA `baseline` 校验源码定位

- **`check_privileged.go:37, 56`**：`init()` 注册 `privileged` 检查项（归属 `api.LevelBaseline`），`privileged_1_0()` 遍历所有容器（含 `initContainers` 与 `ephemeralContainers`），只要存在 `securityContext.privileged == true` 即拒绝准入。
- **`check_hostNamespaces.go:43, 62`**：`init()` 注册 `hostNamespaces` 检查项（同属 `api.LevelBaseline`），`hostNamespaces_1_0()` 检查 `podSpec.HostNetwork`、`podSpec.HostPID` 与 `podSpec.HostIPC`，任一为 `true` 即拒绝准入。

## 2. 与 `BishopFox/badPods` 典型危险清单对照

| 归档清单（`上游原文/badPods/manifests/`） | 声明的危险字段 | PSA `baseline` 拦截情况 | 未启用 PSA 时的风险 |
| --- | --- | --- | --- |
| `everything-allowed/pod/everything-allowed-exec-pod.yaml` | `hostNetwork: true`、`hostPID: true`、`hostIPC: true`、`privileged: true`、`hostPath: /` | 同时触发 `privileged`、`hostNamespaces`、`hostPathVolumes` 拦截 | 直接获得宿主机完整命名空间与根文件系统访问权 |
| `priv-and-hostpid/pod/priv-and-hostpid-exec-pod.yaml` | `hostPID: true`、`privileged: true` | 触发 `privileged` 与 `hostNamespaces` 拦截 | 可通过宿主机 PID 1 命名空间进入宿主执行环境 |
| `hostpath/pod/hostpath-exec-pod.yaml` | `volumes[].hostPath.path: /` | 触发 `hostPathVolumes` 拦截 | 读写宿主机文件系统（如 `/etc/crontab`、静态 Pod 目录、kubelet 凭据） |
| `hostnetwork/pod/hostnetwork-exec-pod.yaml` | `hostNetwork: true` | 触发 `hostNamespaces` 拦截 | 绕过 Pod 级 `NetworkPolicy`，可嗅探宿主网卡或访问仅监听回环/宿主网段的服务 |

### 配置坑点
- PSA 仅在命名空间带有 `pod-security.kubernetes.io/enforce: baseline`（或 `restricted`）标签、或集群级 `AdmissionConfiguration` 设置默认基线时才会拦截；若仅配置了 `warn`/`audit` 而未设 `enforce`，危险 Pod 依然会被成功创建。

## 来源与证据状态

- 来源：`kubernetes/kubernetes`（`5a0d3e2fd9a437f38c0243f8f8c0dc8c726d3086`，Apache-2.0）与 `BishopFox/badPods`（`107e5d8c23375edb27d723c112a36c93547afef8`，MIT），取得日期 2026-12-21。
- 证据状态：静态源码与 YAML 清单对照，未向集群提交任何 Pod 清单。
