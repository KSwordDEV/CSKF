# 固定 checkout 的完整提交引用并关闭凭据持久化

以下是已有 job 的 steps 字段片段；job 需 contents: read，runner 需支持该版 action 的 Node 20 运行时。示例提交为 actions/checkout v4.2.2，只作为可核对的固定引用样本；新项目使用审核后的适用版本和对应完整提交。

```yaml
steps:
  # 完整提交属于 actions/checkout 上游；版本注释便于人工和依赖更新工具审查。
  - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2
    with:
      # 此版本默认 true；false 避免把 token/SSH 凭据写入本地 git 配置。
      persist-credentials: false
      # 仅取一个提交，适合无需历史的审查任务；需要 merge-base 时调整深度。
      fetch-depth: 1
```

固定引用后，更新要通过依赖更新流程提出新提交并审查差异；仅固定 action 不会固定 runner 镜像、远端依赖或仓库内容。若后续需要认证 git 操作，另行设计短期凭据使用边界。

官方依据：[GitHub — Security hardening，Pin actions to a full-length commit SHA](https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions)、[所固定提交的 action.yml 参数默认值和运行时](https://github.com/actions/checkout/blob/11bd71901bbe5b1630ceea73d27597364c9af683/action.yml)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

该 steps 片段用于现有 GitHub Actions job，要求 runner 支持 Node 20 action，且 job 具有 contents:read 权限。完整提交引用是历史样本，当前适用版本由维护者选择。

预期检出使用指定 checkout 实现，仅获取单提交历史，且不将认证凭据持久化到 git 配置。本次未执行检出或触发工作流。

## 本地参考原文

- [GitHub工作流安全加固：全文](../../参考资料/引用原文/GitHub工作流安全加固/原文正文.md)
- [GitHub检出动作定义：全文](../../参考资料/引用原文/GitHub检出动作定义/原文.yml)
