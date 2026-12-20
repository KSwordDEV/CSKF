# 审查只读 CI 检出作业的权限边界

## 问题

一个 GitHub Actions 作业只需要检出仓库。它的 token 权限、checkout 提交与凭据保存方式应怎样限定？

## 输入条件

准备工作流草稿、已审查的 action 提交，以及对应 runner 的运行时要求。

## 需要先了解

理解作业、`GITHUB_TOKEN` 和提交引用。

## 完成标准

- 核对顶层空权限声明、作业的 `contents: read`，以及未列权限的处理方式。
- 检查 checkout 是否固定到完整提交引用，是否设置 `persist-credentials: false`。
- 单独标记其他注入的凭据，不把 `GITHUB_TOKEN` 的限制扩成所有凭据的限制。

## 阅读材料

- [为只读 GitHub Actions 作业声明最小 token 权限](../知识库/供应链/GitHubActions工作流/为只读%20GitHub%20Actions%20作业声明最小%20token%20权限.md)
- [固定 checkout 的完整提交引用并关闭凭据持久化](../知识库/供应链/GitHubActions工作流/固定%20checkout%20的完整提交引用并关闭凭据持久化.md)
