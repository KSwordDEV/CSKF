# 在模型和数据锁文件入口拒绝可移动 revision

Python 3.11+。rows 为本应用依赖锁记录列表，每项含 repo_type、repo_id、revision、filename；当前 Hub 仓库采用 40 位十六进制提交 ID。校验只检查形状，提交存在性及审批来源由维护流程核对。

```python
import re

def validate_locks(rows):
    for row in rows:
        if row["repo_type"] not in ("model", "dataset"):
            raise ValueError("unsupported repository type")
        revision = row["revision"]
        # main、标签和短提交都被拒绝；未来 ID 格式变化时更新此契约。
        if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-fA-F]{40}", revision):
            raise ValueError("full commit revision required")
    return rows
```

repo_id/filename 的允许清单由依赖审批入口检查；此函数只检查 revision 是否固定。变更提交后应重新检查兼容性和数据版本差异。

官方依据：[huggingface_hub 0.36.0 — revision 可接受分支、标签或提交](https://huggingface.co/docs/huggingface_hub/v0.36.0/package_reference/file_download)。只接受完整提交是本应用收紧的配置规则。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

函数使用 Python 3.11+，输入为本应用的 rows 锁记录列表，适用于当前使用 40 位提交 ID 的 Hub 仓库。

预期静态入口拒绝分支名、标签及短提交；完整 ID 的真实性仍需审批核对。本次未执行校验函数。

## 本地参考原文

- [HuggingFaceHub036文件下载接口：全文](../../参考资料/引用原文/HuggingFaceHub036文件下载接口/原文.html)
