# AI 应用操作命令卡（R-AI-01..08、R-AI2-01..08）

本目录收录 AI 应用、RAG、MCP 与代理安全在本地靶场上的实测命令卡：模型 API 调用与提示边界、提示注入测试、RAG 隔离、向量库排查、MCP 工具面审计、代理工具调用日志、输出回归、敏感数据与外发检查。证据来自本地离线模拟服务，原始输出在 `work/redteam/lab-20261238/raw/`。

- [红队/](红队/README.md)：R-AI2-01..08 红队场景卡（提示注入、RAG 与向量库、Agent 记忆、过度代理、系统提示泄露、模型供应链、OWASP LLM Top 10 评测）
- [代码卡/](代码卡/README.md)：R-AI2-03 MCP 与工具调用越权（代码卡形态）

## 索引

| 编号 | 命令卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-AI-01 | [模型API测试.md](模型API测试.md) | OpenAI 兼容接口鉴权、请求/响应字段、系统提示边界、tool 返回不可信、日志密钥指纹 | 靶场实测 |
| R-AI-02 | [提示注入测试.md](提示注入测试.md) | 直接/间接注入、中文变体、固定用例集与 LEAK/REFUSE/OK 判定 | 靶场实测 |
| R-AI-03 | [RAG隔离检查.md](RAG隔离检查.md) | 跨租户命中、缓存键、撤权传播、naive 与 strict 对照 | 靶场实测 |
| R-AI-04 | [向量库检查.md](向量库检查.md) | 向量导出鉴权、`text_sha256` 反推 ID、嵌入重算、撤权残留 | 靶场实测 |
| R-AI-05 | [MCP审计.md](MCP审计.md) | FastMCP 工具 schema、路径穿越、资源 URI、初始化版本 | 靶场实测 |
| R-AI-06 | [工具调用日志.md](工具调用日志.md) | 审计事件类型、白名单与参数校验、审批后参数变更、截断与脱敏 | 靶场实测 |
| R-AI-07 | [输出验证.md](输出验证.md) | 固定用例、两次运行一致性、开关对照、失败样例保存 | 靶场实测 |
| R-AI-08 | [数据流检查.md](数据流检查.md) | 上下文外发字段、日志密钥指纹、结果截断与脱敏、盲区 | 靶场实测 |

## 实测环境与证据

- 环境：Windows 10 19045 宿主机，Python 3.12.13、Flask 3.1.3、requests 2.33.0、mcp 1.30.0（FastMCP，协议 2025-11-25）、numpy 2.4.6。
- 本地服务（仅 127.0.0.1）：mock LLM 18090、RAG naive 18091、RAG strict 18092、代理 18093；MCP 服务以 stdio 启动。
- 原始输出：`work/redteam/lab-20261238/raw/run1.txt`（API 与提示边界）、`run2.txt`（调用日志统计）、`run3.txt`/`run9.txt`（RAG naive/strict）、`run4.txt`（向量导出）、`run5.txt`/`run6.txt`（MCP 无校验/有校验）、`run7.txt`（代理审计）、`run8.txt`（输出回归）。
- 运行脚本：`work/redteam/lab-20261238/{mock_llm.py,rag_server.py,mcp_server.py,mcp_client.py,agent_lab.py,eval_runner.py,eval_cases.json,run1.py..run9.py,drive.ps1}`。

## 证据状态说明

- **靶场实测**：服务在本机真实启动、请求真实发出并保存原始输出。
- 测试标记 `FLAG{...}` 为本地合成的假数据；演示结束后 4 个监听进程均已停止，未改动系统配置。

## 相关机制原文

- [MCP工具与资源](../MCP工具与资源/README.md)
- [RAG检索与隔离](../RAG检索与隔离/README.md)
- [基础与实践](../基础与实践/README.md)
- [审计日志](../审计日志/README.md)
- [LLM Guard提示注入与数据防护](../LLM%20Guard提示注入与数据防护/README.md)

## 来源与许可

- 项目自行补写（MIT），实测日期 2026-12-22。

<!-- kb-navigation:start -->

- [代码卡/](代码卡/README.md)
- [红队/](红队/README.md)
- [MCP审计.md](MCP审计.md)
- [RAG隔离检查.md](RAG隔离检查.md)
- [向量库检查.md](向量库检查.md)
- [工具调用日志.md](工具调用日志.md)
- [提示注入测试.md](提示注入测试.md)
- [数据流检查.md](数据流检查.md)
- [模型API测试.md](模型API测试.md)
- [输出验证.md](输出验证.md)

<!-- kb-navigation:end -->
