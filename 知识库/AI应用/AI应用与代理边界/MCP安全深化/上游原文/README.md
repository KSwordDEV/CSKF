# 上游原文说明：MCP 工具描述投毒与 OAuth 令牌直通

本目录归档 [MCP安全深化](../README.md) 引用的 Model Context Protocol 规范与安全最佳实践原文，逐字节未改动。来源：`modelcontextprotocol/modelcontextprotocol`，<https://github.com/modelcontextprotocol/modelcontextprotocol>，固定提交 `fb2bcf7ed6be7c262d60b4323690b08d08b8c1ad`（`git clone --depth 1` 默认分支 HEAD），取得时间 2026-12-24；逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 许可与适用条件

- 仓库根目录 `LICENSE` 说明：项目正处于从 MIT 向 Apache-2.0 的许可过渡；新代码与规范贡献采用 Apache-2.0，非规范文档贡献采用 CC-BY-4.0，未获得改许可同意的 MIT 原贡献仍为 MIT。
- 本目录原文按各自条款**独立归档，不并入自写 MIT 内容**；引用须保留原许可与署名。
- 适用条件：规范条款使用 `MUST`/`SHOULD`/`MAY` 语义，主文引用时保留原强制级别；具体版本路径（`2025-11-25`、`2026-07-28`）为仓库内固定快照，与在线站点可能不同。

## 文件说明

| 文件 | 关键内容 |
| --- | --- |
| `LICENSE` | 项目许可过渡与贡献许可声明原文 |
| `docs/docs/2025-11-25/tutorials/security/security_best_practices.mdx` | `### Token Passthrough`（L278 起）定义反模式、四类风险（安全控制绕过、审计归因、信任边界、未来兼容）与 `MUST NOT` 缓解要求 |
| `docs/specification/2026-07-28/basic/authorization/security-considerations.mdx` | 授权安全考虑（L116-131）：入站令牌校验、OAuth 2.1 §5.2、`audience` 校验、`MUST NOT` 透传、`resource` 参数与 RFC 8707 |
| `docs/specification/2026-07-28/server/tools.mdx` | Tools 规范（L31-43 人在回路与 UI 指示、L289-312 `description`/`inputSchema`/`annotations` 字段与不可信注解警告） |
| `docs/docs/2025-11-25/tutorials/security/authorization.mdx` | 授权教程：为 MCP 服务器配置独立 `audience` 以避免令牌直通场景（L187 起） |

## 排除范围与校验

未复制 `vendor/`、构建产物、其他版本目录（`2024-11-05`、`2025-03-26`、`2025-06-18`、`draft`）与 SEP 全文；单文件均小于 5 MB。复验方式：在本目录运行 `sha256sum -c SHA256SUMS.txt`，或逐文件对照 [SHA256SUMS.txt](SHA256SUMS.txt)。
