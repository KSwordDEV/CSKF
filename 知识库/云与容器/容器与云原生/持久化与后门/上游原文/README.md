# 上游原文归档说明：容器与云工作负载持久化

本目录保存本专题论证所依据的公开上游文件副本，仅用于离线核对原文、版本与许可。取得日期均为 **2026-12-20**。原文未作改写；中文解释、行号分析和推断另见上级目录的 [机制与源码拆解.md](../机制与源码拆解.md)、[拆解注释/](../拆解注释/) 与 [检测映射.md](../检测映射.md)。

## 来源与许可

| 上游仓库 | 发布者 | 固定提交（取得日期 2026-12-20） | 许可依据 | 本地目录 | 选取范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/kubernetes/website> | Kubernetes SIG Docs / The Kubernetes Authors | `62f19daf4d8c5966182d190f17f7f97ee6597a43` | CC BY 4.0，归档 `kubernetes-website/LICENSE` | [kubernetes-website/](kubernetes-website/) | `content/en/docs/` 下 6 篇英文文档：ServiceAccount 概念、配置与投影任务、DaemonSet、Admission 控制器、Secret 最佳实践、API Server 绕过风险；根 `LICENSE` |
| <https://github.com/kubernetes/kubernetes> | The Kubernetes Authors | `5a0d3e2fd9a437f38c0243f8f8c0dc8c726d3086` | Apache-2.0，归档 `kubernetes/LICENSE` | [kubernetes/](kubernetes/) | ServiceAccount 注入准入插件、kubelet 令牌管理器、ServiceAccount 令牌声明与校验（含 legacy）、apiserver 插件顺序、通用 webhook 调度器；根 `LICENSE` |
| <https://github.com/aws/aws-sdk-go-v2> | Amazon Web Services | `1f2d1c43ff57449db87a022447f4e9adc5859158` | Apache-2.0，归档 `aws-sdk-go-v2/LICENSE.txt`、`NOTICE.txt` | [aws-sdk-go-v2/](aws-sdk-go-v2/) | `config/resolve_credentials.go`、`config/env_config.go`、`config/shared_config.go`、`credentials/static_provider.go`；许可与声明文件 |
| <https://github.com/aws/amazon-ec2-metadata-mock> | Amazon Web Services | `bdf3096a6413e4e5ba90ea5890224f847f676faa` | Apache-2.0，归档 `amazon-ec2-metadata-mock/LICENSE`、`NOTICE` | [amazon-ec2-metadata-mock/](amazon-ec2-metadata-mock/) | `README.md`、`docs/usage.md`、`pkg/config/server.go`、`pkg/mock/root/root.go`、`pkg/mock/handlers/handlers.go`、`pkg/mock/imdsv2/tokengenerator.go`、`pkg/mock/imdsv2/tokenvalidator.go`；许可与声明文件 |

- Kubernetes website 的文字与 YAML 示例按 CC BY 4.0 保留；Kubernetes 代码按 Apache-2.0 保留，版权与许可声明随根 `LICENSE` 保留。
- 两个 AWS 仓库均为 Apache-2.0；`NOTICE.txt` / `NOTICE` 已随附，未改动上游文件。本库只新增中文注释页，不修改原文。
- 云厂商门户文档（AWS/Azure/GCP 的 IAM 长期凭据、实例元数据、Kubernetes 托管服务安全文档）未逐项核实许可，**没有复制正文或代码**；仅在 [来源说明](../../../../参考资料/来源说明/红队与对抗/容器与云工作负载持久化.md) 登记公开入口，本目录的云凭证分析以可核实许可的 SDK 与测试工具源码为据。
- 许可原文：`kubernetes-website/LICENSE`（CC BY 4.0）、`kubernetes/LICENSE`（Apache-2.0 全文）、`aws-sdk-go-v2/LICENSE.txt`、`amazon-ec2-metadata-mock/LICENSE`；其中两个 `NOTICE*` 文件为上游声明。

## 选取与排除范围

- 只取与本专题直接相关的文档段落所在整篇 Markdown、准入/令牌/webhook 相关 Go 源文件、凭证解析相关 Go 源文件和 IMDSv2 mock 的令牌与路由源码；未复制仓库其余文件。
- 排除 `.git`、二进制、构建产物、图片、测试数据、生成的 API/样例目录、依赖模块缓存和其他控制器实现。
- 文档中的 Hugo shortcode（如 `{{< ... >}}`）保持上游原样，未渲染；对应语义以原文文本和代码为准。
- 上游文件全部小于 5 MB：共 **29** 个文件、**400,239** 字节，最大文件 `aws-sdk-go-v2/config/shared_config.go`（53,276 字节）。
- 取得方式：`git clone --depth 1` 复制到临时目录，按上表选取文件复制并保留相对路径；提交号用 `git rev-parse HEAD` 记录。临时克隆目录在交付前已删除；`.git` 不在库内。

## 校验清单

`SHA256SUMS.txt` 收录上述 4 个子目录中的 29 个上游文件（不含本 README 与校验文件本身），路径相对 `上游原文/`，格式为 `sha256sum` 标准输出。

在 `上游原文/` 目录执行：

```bash
sha256sum -c SHA256SUMS.txt
```

2026-12-21 交付前核对：29 条全部返回 `OK`。校验文件见 [SHA256SUMS.txt](SHA256SUMS.txt)。任何文件在后续编辑中被改动都会使校验失败；更新上游版本时应重新取得固定提交并重建清单。

## 已知缺口

- 未归档 AWS、Azure、GCP 官方门户文档正文，也未验证其许可条款；本专题涉及的云平台差异只写到 SDK/公开代码能支持的范围。
- 未取得 Kubernetes 某个发行版 release 的独立 `CHANGELOG`；版本差异以归档的 website 当前分支文档和源码为准，未在真实集群验证。
- 未归档 DaemonSet 控制器、admission webhook 实际调度实现（`dispatcher`）或 etcd 源码；本专题只描述已保存文件和其明确可见的调用关系。
- IMDS mock 是测试工具，不是 AWS 生产 IMDS 的实现；token 算法细节只用于解释 mock 和 v2 协议流程，不代表生产端安全实现。

<!-- kb-navigation:start -->

- [amazon-ec2-metadata-mock/](amazon-ec2-metadata-mock/README.md)
- [aws-sdk-go-v2/](aws-sdk-go-v2/)
- [kubernetes/](kubernetes/)
- [kubernetes-website/](kubernetes-website/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
