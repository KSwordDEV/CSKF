# 为只读 GitHub Actions 作业声明最小 token 权限

```yaml
name: Read-only permissions example
on: workflow_dispatch
# 顶层关闭所有 GITHUB_TOKEN 权限；后续作业显式领取所需权限。
permissions: {}
jobs:
  inspect:
    runs-on: ubuntu-24.04
    permissions:
      # 允许读取仓库内容；该层列出权限后，其余未列权限为 none。
      contents: read
    steps:
      - name: Show policy boundary
        shell: bash
        run: printf '%s\n' 'This job may read repository contents.'
```

该步骤仅输出说明，用于保留一个语法完整的工作流骨架；实际只读仓库操作放在此作业内。组织、企业及来自 fork 的工作流策略还可能进一步收紧有效权限。工作流内另行注入的 PAT 或云凭据拥有各自权限，需独立审查。

官方依据：[Workflow syntax — permissions、jobs.<job_id>.permissions](https://docs.github.com/en/actions/writing-workflows/workflow-syntax-for-github-actions)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

草稿面向 GitHub Actions 的 ubuntu-24.04 hosted runner，拟放置于 .github/workflows/，仓库需已启用 Actions。本次仅编写 YAML，未创建或触发工作流，也未运行 Actions。

按此配置调度时，预期 inspect 作业的 GITHUB_TOKEN 至多取得所列 contents:read 权限。

## 本地参考原文

- [GitHubActions工作流语法：全文](../../参考资料/引用原文/GitHubActions工作流语法/原文.html)
