# Kubernetes 攻击面：来源说明

本说明对应专题 [Kubernetes 攻击面](../../../云与容器/容器与云原生/Kubernetes攻击面/README.md)。归档与整理日期为 **2026-12-21**。保存内容全部为公开源码、声明式清单、审计规则与许可文件，以及本库补写的中文说明；未保存真实凭据、集群配置或攻击载荷，未在本机部署集群或执行测试。

## 1. 已归档来源清单

| 发布者 | 仓库 / URL | 固定提交 | 许可依据 | 归档文件数 |
| --- | --- | --- | --- | --- |
| Kubernetes (`kubernetes/kubernetes`) | <https://github.com/kubernetes/kubernetes> | `5a0d3e2fd9a437f38c0243f8f8c0dc8c726d3086` | Apache-2.0（随附 `LICENSE`） | 6 |
| BishopFox (`badPods`) | <https://github.com/BishopFox/badPods> | `107e5d8c23375edb27d723c112a36c93547afef8` | MIT（随附 `LICENSE`） | 5 |
| Falco Security (`plugins`) | <https://github.com/falcosecurity/plugins> | `c5f2217646abcf004d0faff6545e5f1c16141ee8` | Apache-2.0（随附 `LICENSE`） | 2 |
| SigmaHQ (`sigma`) | <https://github.com/SigmaHQ/sigma> | `5ba74f214919cf937f1f1c37ea0044940913eca0` | DRL-1.1（随附 `LICENSE`） | 4 |

合计 17 个文件，均经 `raw.githubusercontent.com` 按固定提交直接拉取并写入 [SHA256SUMS.txt](../../../云与容器/容器与云原生/Kubernetes攻击面/上游原文/SHA256SUMS.txt)，全部文件均小于 5 MB。

## 2. 仅登记、未复制的公开资料

- Kubernetes 1.30 官方博客（`ValidatingAdmissionPolicy` GA）：<https://kubernetes.io/blog/2024/04/24/validating-admission-policy-ga/>。

## 3. 未执行声明与已知缺口

- **未执行声明**：未在任何真实或本地集群中提交 `badPods` 清单、执行 `kubectl exec` 或发起 RBAC/Kubelet 探测。
- **已知缺口**：`SigmaHQ/sigma` 仓库当前无独立通用 `rules/cloud/kubernetes` 目录，本专题归档的是 GCP 审计子目录下的 Kubernetes 规则作为字段参考；未归档 `etcd` 完整源码，其存储与 mTLS 机制在主文中按官方架构说明整理。
