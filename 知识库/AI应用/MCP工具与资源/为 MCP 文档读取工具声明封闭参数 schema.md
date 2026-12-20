# 为 MCP 文档读取工具声明封闭参数 schema

以下 JSON 是 MCP 2025-06-18 tools/list 返回的 tools 数组中的一个对象。JSON Schema 默认允许额外属性，因此这里显式设置 additionalProperties=false。服务端调用处理器须接入 JSON Schema 校验器，实际校验 arguments。

```json
{
  "name": "kb.read_doc",
  "description": "Read an authorized document by its local ID",
  "inputSchema": {
    "type": "object",
    "properties": {
      "doc_id": {
        "type": "string",
        "minLength": 1,
        "maxLength": 128
      }
    },
    "required": ["doc_id"],
    "additionalProperties": false
  }
}
```

name 与 doc_id 是应用定义的名称，inputSchema 是 MCP 标准字段。示例中的 doc_id 是 1..128 字符的本地 ID；长度限制应按文档 ID 的设计调整，实际解析器还需分别考虑字符长度和编码后的字节长度。租户从服务端认证上下文取得，不开放给模型参数。通过 schema 校验只表示参数结构符合要求，tools/call 入口仍须单独检查文档权限。

官方依据：[MCP Tools — Tool definition、inputSchema](https://modelcontextprotocol.io/specification/2025-06-18/server/tools)、[JSON Schema — Additional Properties、Required Properties](https://json-schema.org/understanding-json-schema/reference/object)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：启用 schema 校验后，缺失、非字符串或超长的 doc_id，以及额外参数都会被拒绝。这里只给出协议数据草稿，未运行校验器，也未启动 MCP 服务。

## 本地参考原文

- JSONSchema对象约束：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/JSONSchema对象约束/原文.html`；许可未核实，未公开分发。
- [MCP20250618工具接口：全文](../../参考资料/引用原文/MCP20250618工具接口/原文.html)
