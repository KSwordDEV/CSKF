# 容器与云工作负载持久化

本目录归档 C4 专题的公开资料：**云元数据、IAM 长期凭据、Kubernetes ServiceAccount、DaemonSet、Admission 控制器与集群后门**。资料以官方文档和可核对的源码为主，服务于机制理解、检测设计与隔离验证规划，不包含针对真实环境的执行步骤。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 中文机制长文：IMDS/元数据与凭据链、ServiceAccount 准入与投射、令牌缓存与校验、legacy Secret、DaemonSet、Admission 顺序与绕过、集群后门面；附版本与许可 |
| [拆解注释/Kubernetes-ServiceAccount投影与令牌刷新注释.md](拆解注释/Kubernetes-ServiceAccount投影与令牌刷新注释.md) | `admission.go`、`token_manager.go`、`claims.go`、`legacy.go` 的逐段/逐函数行号注释与错误字符串 |
| [拆解注释/AWS凭证链与IMDSv2令牌校验注释.md](拆解注释/AWS凭证链与IMDSv2令牌校验注释.md) | `aws-sdk-go-v2` 凭证链解析与 `amazon-ec2-metadata-mock` 的令牌生成/校验逐行对照 |
| [检测映射.md](检测映射.md) | 按观测面列信号、Sigma/YARA/Suricata 方向、覆盖条件与盲区、隔离验证设计；区分来源报告/预期推理/本机实测 |
| [上游原文/README.md](上游原文/README.md) | 4 个归档来源的地址、固定提交、许可、选取范围与排除项 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 29 个归档文件的 SHA-256 清单（路径相对上游原文目录） |
| `上游原文/kubernetes-website/`、`kubernetes/`、`aws-sdk-go-v2/`、`amazon-ec2-metadata-mock/` | 选定的上游文档/源码及各自 LICENSE/NOTICE |
| [来源说明](../../../参考资料/来源说明/红队与对抗/容器与云工作负载持久化.md) | 发布者、仓库/URL、固定提交、取得日期、许可依据、选定/排除范围与校验说明 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md)，建立“凭据在哪里产生、如何注入、何时失效、哪些路径绕过控制平面”的整体图。
2. 对照 [上游原文/README.md](上游原文/README.md) 的提交与许可信息，进入相应源码/文档核验。
3. 读两篇 [拆解注释](拆解注释/Kubernetes-ServiceAccount投影与令牌刷新注释.md)，把机制结论绑定到函数、行号与报错文本。
4. 读 [检测映射.md](检测映射.md) 选择观测点与规则方向，按“隔离验证设计”规划本地实验；该页明确区分来源报告与预期推理，本机无实测。
5. 需要引用或复核许可时读 [来源说明](../../../参考资料/来源说明/红队与对抗/容器与云工作负载持久化.md)，并用 `上游原文/SHA256SUMS.txt` 校验。

## 证据状态

- **来源性质**：4 个来源均为公开仓库快照；Kubernetes 官方文档与源码、AWS SDK for Go v2、AWS 开源的 EC2 元数据 mock。取得日期统一为 **2026-12-20**，固定提交见上文。
- **证据等级**：目录内的机制与注释来自静态阅读与源码对照；官方文档为**来源报告**，本库补写的检测推导标注为**预期推理**。
- **未做事项**：未编译或运行任何上游项目/脚本，未创建集群，未读取本机云凭据，未调用云 API 或元数据服务，未执行探测或载荷；**本机实测为空**。
- **版本注意**：K8s 行为随版本与特性门控变化，正文标出 v1.22、v1.24–1.26、v1.27、v1.31、v1.32 等文档节点；源码结论以归档 commit 为准，不代表所有集群版本。AWS SDK 以归档 commit 的客户端解析顺序为准，不代表云服务端强制策略；EC2 IMDS mock 是教学实现，不是生产 IMDS。
- **许可边界**：AWS/Azure/GCP 在线产品文档未归档正文，只登记入口；原因与依据见来源说明。

## 来源与许可摘要

| 来源 | 仓库与固定提交 | 许可 | 归档内容数 |
| --- | --- | --- | --- |
| Kubernetes 官方文档 | `https://github.com/kubernetes/website`，`62f19daf4d8c5966182d190f17f7f97ee6597a43` | CC BY 4.0（根 `LICENSE`） | 7（6 篇英文文档 + LICENSE） |
| Kubernetes 源码 | `https://github.com/kubernetes/kubernetes`，`5a0d3e2fd9a437f38c0243f8f8c0dc8c726d3086` | Apache-2.0（根 `LICENSE`） | 7（6 个 Go 文件 + LICENSE） |
| AWS SDK for Go v2 | `https://github.com/aws/aws-sdk-go-v2`，`1f2d1c43ff57449db87a022447f4e9adc5859158` | Apache-2.0（`LICENSE.txt`、`NOTICE.txt`） | 6（4 个 Go 文件 + LICENSE + NOTICE） |
| amazon-ec2-metadata-mock | `https://github.com/aws/amazon-ec2-metadata-mock`，`bdf3096a6413e4e5ba90ea5890224f847f676faa` | Apache-2.0（`LICENSE`、`NOTICE`） | 9（2 篇文档 + 5 个 Go 文件 + LICENSE + NOTICE） |

归档文件均保留原路径与许可文件（仅复制选定文件，不含 `.git`、二进制、构建产物），未修改原文；本库补写文字与注释按仓库约定采用 MIT。原文与补写分开，引用时请保留来源说明中的提交与许可。

## 相邻与相关资料

- [红队与对抗总览](../../README.md)
- [凭据获取与身份攻击](../../../身份权限/凭据获取与身份攻击/README.md)
- [终端检测机制深挖：直接与间接系统调用](../../../检测响应/终端检测机制深挖/直接与间接系统调用/README.md)
- [云与容器：Kubernetes 安全工程](../../../云与容器/Kubernetes安全工程/README.md)
- [云与容器：Kubernetes 安全基线](../../../云与容器/Kubernetes安全基线/README.md)
- [云与容器：Kubernetes 权限](../../../云与容器/Kubernetes权限/README.md)
- [云与容器：Kubernetes 风险](../../../云与容器/Kubernetes风险/README.md)
- [云与容器：AWS 云服务](../../../云与容器/AWS云服务/README.md)
- [来源说明：容器与云工作负载持久化](../../../参考资料/来源说明/红队与对抗/容器与云工作负载持久化.md)

取得日期：2026-12-20。上游提交与许可详见 [上游原文/README.md](上游原文/README.md) 与来源说明；本目录自写内容按 MIT。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
