# 按构建运行与提交筛选候选 artifact

此 Python 3.11+ 函数筛选 GitHub REST API 2022-11-28 元数据。artifacts 是受信客户端从固定 owner/repo 获得并汇总所有分页后的数组；expected_run 为整数，expected_sha 为审批的完整提交，expected_name 为所需制品名。

```python
def select_artifacts(artifacts, expected_run, expected_sha, expected_name):
    selected = []
    for artifact in artifacts:
        run = artifact.get("workflow_run") or {}
        # 缺失过期状态按不满足处理；同名制品仍需运行和提交双重匹配。
        if artifact.get("expired") is not False:
            continue
        if (run.get("id") == expected_run and
            run.get("head_sha") == expected_sha and
            artifact.get("name") == expected_name):
            selected.append({key: artifact[key] for key in ("id", "name", "expires_at")})
    return selected
```

本例筛选元数据，不证明构建可信或文件安全。下载时还需重新处理过期及授权失败；在另一仓库取得的元数据不能直接复用本结果。

官方依据：[GitHub REST artifacts — Get an artifact、List workflow run artifacts 的响应字段](https://docs.github.com/en/rest/actions/artifacts?apiVersion=2022-11-28)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

调用前须固定仓库并汇总 artifact 元数据的全部分页，再传入审批的 run/sha/name。

预期只返回运行 ID、提交和名称匹配且未过期的制品元数据。本次未查询或下载 artifact。

## 本地参考原文

- [GitHub工作流制品接口：全文](../../参考资料/引用原文/GitHub工作流制品接口/原文正文.md)
