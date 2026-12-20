# 把 MCP 资源 URI 映射到固定目录内的已登记文件

适用于 Python 3.11+、MCP 2025-06-18。registry 是服务端登记的 URI→相对路径字典，不能由请求正文改写；root 是管理员配置的目录。kb://manual/intro 这样的 URI 是应用自定义标识，不能直接当作文件路径。

```python
from pathlib import Path

def resource_path(uri, registry, root):
    # 未登记 URI 直接拒绝，避免向模型开放任意 file:// 或系统路径。
    if uri not in registry:
        raise PermissionError("unknown resource")
    base = Path(root).resolve(strict=True)
    target = (base / registry[uri]).resolve(strict=True)
    # resolve 展开已有符号链接；相对归属判断避免字符串前缀误判。
    if not target.is_relative_to(base) or not target.is_file():
        raise PermissionError("outside resource root")
    return target
```

文件树应只读，且不允许不可信主体对文件树及其父目录改名或替换符号链接。有并发写入者时，须改用句柄级目录约束；这里的路径检查与稍后的打开操作不构成原子授权。入口还须单独核对主体的读取权限。

官方依据：[MCP Resources — URI、Reading Resources、Security Considerations](https://modelcontextprotocol.io/specification/2025-06-18/server/resources)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：只返回已登记且位于固定根目录内的普通文件路径；拒绝未知 URI、越界路径和目录。本次未执行文件系统示例。

## 本地参考原文

- [MCP资源规范：全文](../../参考资料/引用原文/MCP资源规范/原文.mdx)
