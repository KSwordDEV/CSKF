# 上游原文说明：社工话术、pretext 与人工诱导演练

本目录为 [README.md](../README.md) 的上游原文归档，取得日期 2026-12-24。归档只含纯文本源码、许可与官方 HTML 文档，逐字节未改动；校验见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)（14 个文件，按 `<sha256>  <相对路径>` 两空格分隔）。

## 固定版本与许可

- 社工模板与菜单上游：<https://github.com/trustedsec/social-engineer-toolkit>，提交 `5e0fbb50ca8b156ac93532a0a4d138900c6e0827`（`git clone --depth 1` 默认分支 HEAD，日期 2026-06-04，版本元数据 8.1.3）。许可：BSD 3-Clause 风格（含非背书条款），原文 `Social-Engineer-Toolkit/readme/LICENSE`（2,608 字节，`Copyright 2020, The Social-Engineer Toolkit (SET) by TrustedSec, LLC`）。**独立归档，不并入自写 MIT 内容。**
- 官方公开文档：<https://attack.mitre.org/>，取得时间 2026-12-24，按 MITRE ATT&CK 许可使用，**独立归档，不并入自写 MIT 内容**。页面 URL 形如 `https://attack.mitre.org/techniques/T1684/`、`https://attack.mitre.org/techniques/T1684/001/`，对应 `文档/T1684.html`、`文档/T1684.001.html` 等。技术 ID 与描述另与 `mitre-attack/attack-stix-data` 标签 `v20.2`（提交 `1a83e72713353005cd271abcf6a7ff18dae2e80f`）静态核对。

## 文件说明

| 相对路径 | 用途 |
| --- | --- |
| `Social-Engineer-Toolkit/readme/LICENSE` | BSD 3-Clause 风格许可与非背书条款原文。 |
| `Social-Engineer-Toolkit/src/core/menu/text.py` | `main_menu`、`main`、`spearphish_menu`、`spearphish_text` 与 `webattack_text`，记录鱼叉钓鱼/模板/社工菜单分类及说明文本。 |
| `Social-Engineer-Toolkit/src/core/setcore.py` | `custom_template`、`yesno_prompt`、`setprompt`、`cleanup_routine`、`log` 等交互与模板/清理函数，用于授权提示与记录字段核对。 |
| `Social-Engineer-Toolkit/src/core/config.baseline` | 默认配置基线（发送、模板与路径开关），只作字段核对，不据此配置真实发送。 |
| `Social-Engineer-Toolkit/src/templates/securityupdates.template`、`report.template` | 模板文本样例，用于 pretext 结构拆解（不含真实目标与凭据）。 |
| `文档/T1684.html`、`T1684.001.html`、`T1684.002.html` | Social Engineering、Impersonation、Email Spoofing 技术页。 |
| `文档/T1566.html`、`T1566.001.html`–`T1566.003.html` | Phishing 及附件/链接/第三方服务子技术页。 |
| `文档/T1598.004.html` | Spearphishing Voice（电话诱导演练映射）页面。 |

## 校验与限制

- 复验：在本目录执行 `sha256sum -c SHA256SUMS.txt`；克隆目录 `git -C <克隆目录> rev-parse HEAD` 应为上述提交号。
- 未安装、运行 SET 或发送任何邮件/短信/语音，未使用模板生成真实内容；SET 仅提供菜单与模板结构线索，pretext 剧本、拒绝分支、授权与影响记录为本项目自写方法论，不得把上游静态文本写成演练实测。
