# 云 SaaS 红队代码卡

本目录存放 R-CLD3 批次中按代码卡规则交付的条目：离线核对脚本解析只读导出 JSON，输出结构化报告，不调用云 API、不读取凭据值。卡内五段代码按序拼合即为完整脚本。

| 编号 | 场景卡 | 脚本与动作 | 证据状态 |
| --- | --- | --- | --- |
| R-CLD3-06 | [CI_OIDC.md](CI_OIDC.md) | `ci_oidc_audit.py`：核对 GitHub Actions workflow 权限、OIDC subject/audience 约束、环境审批、Runner 与制品 | 文档核对 |
| R-CLD3-07 | [K8s云身份.md](K8s云身份.md) | `k8s_identity_audit.py`：核对 ServiceAccount 云身份注解、Projected 令牌 audience、RBAC 提权动词与令牌声明配对 | 文档核对 |

## 判读要点

- 两张卡都只解析管理员导出的只读 JSON，输出报告为合法 JSON，可用 `jq -e . <OUT_JSON>` 复核；`--selftest` 用内置样例验证判定函数。
- 令牌与 secret 只出现在导出文件中，报告只输出字段名、计数与判定结果，不复制令牌值。
- 信号数量（`signal_count`）用于排序复核，不直接等于漏洞数量；`manual-review` 需要结合导出字段人工确认。

## 相关目录

- 上级：[云SaaS红队](../README.md)、[命令卡/](../命令卡/README.md)
- 机制与检测：[Kubernetes 攻击面](../../容器与云原生/Kubernetes攻击面/README.md)、[云身份与 OAuth 滥用](../../容器与云原生/云身份与OAuth滥用/README.md)、[持久化与后门](../../容器与云原生/持久化与后门/README.md)
- 供应链：[供应链构建与发布信任链](../../../供应链/构建与发布信任链/README.md)

## 来源与许可

- 项目自行补写，MIT 许可；脚本依据 Kubernetes RBAC/ServiceAccount 与 GitHub Actions/OIDC 公开文档整理，字段形状对照本地模拟端点接口，证据状态为文档核对。

<!-- kb-navigation:start -->

- [CI_OIDC.md](CI_OIDC.md)
- [K8s云身份.md](K8s云身份.md)

<!-- kb-navigation:end -->
