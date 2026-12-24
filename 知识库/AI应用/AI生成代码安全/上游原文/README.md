# 上游原文：AI 生成代码安全

## 1. Gitleaks（密钥与凭据静态检测实现）

- 来源项目：`gitleaks/gitleaks`
- 来源 URL：https://github.com/gitleaks/gitleaks
- 固定 commit：`5f6ec56cfa6f8c67648d863582c7ae2f206d5c1c`（`--depth 1` 克隆默认分支所得 HEAD）
- 取得时间：2026-12-24
- 取得方式：`git clone --depth 1`
- 许可：MIT License（见 `Gitleaks-5f6ec56c/LICENSE`，Copyright (c) 2019 Zachary Rice）。

文件说明（保留上游相对路径）：

| 文件 | 用途 |
| --- | --- |
| `Gitleaks-5f6ec56c/LICENSE` | MIT 许可原文 |
| `Gitleaks-5f6ec56c/detect/detect.go` | `Detector.detectRule`、`MaxTargetMegaBytes`、shannon 熵阈值与白名单过滤流程 |
| `Gitleaks-5f6ec56c/config/config.go` | `ViperConfig`、`Config`、`Rule`、`Allowlist` 配置结构 |
| `Gitleaks-5f6ec56c/config/gitleaks.toml` | 默认规则集与全局白名单，含 `generic-api-key` 规则 |

## 2. OWASP GenAI Security Project 官方公开文档

- 文档标题：LLM05:2025 Improper Output Handling
- 原始 URL：https://genai.owasp.org/llmrisk/llm052025-improper-output-handling/
- 抓取日期：2026-12-24
- 抓取方式：`Invoke-WebRequest` 保存原始 HTML 至 `OWASP-LLM05-2025-Improper-Output-Handling.html`
- 许可：Creative Commons Attribution-ShareAlike v4.0（页面声明）；独立归档，不并入自写 MIT 内容。
- 文件说明：模型输出未经处理进入下游 shell、解释器或浏览器的风险定义与缓解方向。

校验清单：同目录 `SHA256SUMS.txt`，按 `<SHA256>  <相对路径>` 格式记录每个已复制/抓取文件。排除 vendor、二进制、测试夹具与超过 5 MB 的文件。
