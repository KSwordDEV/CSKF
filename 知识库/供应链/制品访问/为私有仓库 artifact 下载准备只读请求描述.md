# 为私有仓库 artifact 下载准备只读请求描述

此函数用 Python 3.11+ 为 GitHub.com REST API 2022-11-28 构造下载请求描述。repos 是管理员配置的 (owner, repo) 元组集合，artifact_id 来自已核对的同仓库元数据。调用客户端通过凭据管理器使用仅授予该仓库 Actions:read 的细粒度 token；函数返回值不携带 token。

```python
from urllib.parse import quote

def artifact_request(owner, repo, artifact_id, repos):
    if (owner, repo) not in repos:
        raise PermissionError("repository not allowed")
    if type(artifact_id) is not int or artifact_id <= 0:
        raise ValueError("invalid artifact id")
    # 编码单个路径段，域名固定；不接受元数据里的任意下载 URL 作为基础地址。
    base = f"https://api.github.com/repos/{quote(owner, safe='')}/{quote(repo, safe='')}"
    return {
        "method": "GET", "url": f"{base}/actions/artifacts/{artifact_id}/zip",
        "headers": {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"},
    }
```

下载接口返回重定向；实际客户端处理临时位置时不得把 GitHub Authorization 转发给跨源目标。只读权限仍可读取该仓库其他授权制品，敏感文件需在发布前排除；token 的仓库范围由签发配置约束。

官方依据：[GitHub REST artifacts — Download an artifact，细粒度 token 的 Actions(read) 权限及响应](https://docs.github.com/en/rest/actions/artifacts?apiVersion=2022-11-28)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

输入包括管理员批准的仓库清单和已核对的 artifact_id。函数只构造请求描述；认证和重定向交给既有客户端，凭据由独立的凭据管理器提供。

预期仅为清单内仓库及正整数 artifact_id 生成无凭据的请求描述。本次未发送请求或取得 token。

## 本地参考原文

- [GitHub工作流制品接口：全文](../../参考资料/引用原文/GitHub工作流制品接口/原文正文.md)
