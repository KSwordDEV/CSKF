# 源码与配置泄露：上游原文清单

本目录归档 `gitleaks/gitleaks` 的密钥规则、扫描/熵/白名单/基线过滤与 CLI 参数源码，以及 OWASP WSTG 关于旧备份与未引用文件、云存储、管理/调试接口、网页内容与 Source Map 泄露的四篇章节。所有文件以 `git archive` 从固定 commit 原样导出，未改写内容或行尾；哈希见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源、固定版本与许可

| 项目子目录 | 来源 URL | 固定版本 | 提交时间 | 取得时间 | 许可 |
| --- | --- | --- | --- | --- | --- |
| `gitleaks/` | `https://github.com/gitleaks/gitleaks`（`git clone --depth 1`） | commit `5f6ec56cfa6f8c67648d863582c7ae2f206d5c1c` | `2026-10-23T15:44:59-05:00` | 2026-12-24 | MIT（[gitleaks/LICENSE](gitleaks/LICENSE)，1,069 字节） |
| `wstg/` | `https://github.com/OWASP/wstg`（`git clone --depth 1`） | commit `9416755578669d3ba84bfcd95b88f32581debaa3` | `2026-12-23T17:51:44-05:00` | 2026-12-24 | CC BY-SA 4.0（[wstg/LICENSE](wstg/LICENSE)，20,561 字节） |

- `gitleaks` 为 MIT 许可；`wstg` 为 CC BY-SA 4.0（非 MIT），其中 **WSTG 原文独立归档，不并入自写 MIT 内容**。两组上游原文均与自写中文分析分开保存。
- `gitleaks/config/gitleaks.toml` 文件头注明由脚本自动生成（`auto-generated. Do not edit manually`），归档版本保留原样；本地核验时不在本目录手工修改它。

## 文件说明

### `gitleaks/`（6 个文件 + LICENSE）

| 库内文件 | 上游原始路径 | 角色 |
| --- | --- | --- |
| [gitleaks.toml](gitleaks/config/gitleaks.toml) | `config/gitleaks.toml`（3,209 行） | 默认密钥规则集（`minVersion = "v8.25.0"`，行 19）；全局路径白名单（`node_modules`、lock 文件、`\.git$`、常见 `.min.js.map` 库文件等，行 21–50）与全局正则/占位符/CI 表达式白名单（如 `github`/`secrets` 上下文变量引用，行 51–70）；代表规则 `aws-access-token`（行 206–220，熵阈值 3，allowlist `EXAMPLE`）与 `generic-api-key`（行 638–680，熵阈值 3.5，`secretGroup` 捕获、白名单 `regexTarget = "match"` 及大量 `stopwords`） |
| [rule.go](gitleaks/config/rule.go) | `config/rule.go` | `Rule` 结构：`Entropy` 与 `SecretGroup` 关系、`Regex` 与仅按路径匹配的 `Path`、`Keywords` 预过滤、`RequiredRules` 组合规则（行 11–61）；`Validate()` 拒绝空 id、无 regex/path 与越界 `secretGroup`（行 64–105） |
| [allowlist.go](gitleaks/config/allowlist.go) | `config/allowlist.go` | `Allowlist` 默认 `OR` 匹配条件（`AllowlistMatchOr` 为 iota 首值）及 `AND` 条件、commits/paths/regexes/stopwords 四类维度、`RegexTarget` 的 `match`/`line`/默认 secret 区别；`ContainsStopWord` 不区分大小写子串匹配（行 27–69、117–178） |
| [detect.go](gitleaks/detect/detect.go) | `detect/detect.go` | `DetectContext` 跳过配置文件与 baseline 自身路径、全局路径/commit 白名单、按关键词预过滤后执行规则、按 `MaxDecodeDepth` 递归解码再扫（行 290–367）；`detectRule` 中 `secretGroup` 取值、Shannon 熵 `<= r.Entropy` 丢弃、全局与规则级 allowlist 顺序（行 530–568）；`AddFinding` 指纹 `commit:file:rule:startLine`（非 Git 为 `file:rule:startLine`）与 `.gitleaksignore`/baseline 去重（行 710–745） |
| [root.go](gitleaks/cmd/root.go) | `cmd/root.go` | CLI 参数与默认值：`--baseline-path`、`--exit-code` 默认 1、`--redact` 默认 0（裸输出）而 `NoOptDefVal="100"`（只写 `--redact` 时才按 100% 脱敏）、`--ignore-gitleaks-allow`、`--max-decode-depth` 默认 5、`--max-archive-depth` 默认 0（默认不遍历嵌套压缩包）、`--diagnostics` 可开 `http` pprof 诊断服务（行 76–97） |
| [config.go](gitleaks/config/config.go) | `config/config.go` | 配置翻译：`[allowlist]` 与 `[[allowlists]]` 旧新格式互斥报错、`[[allowlists]]` 带 `targetRules` 时并入对应规则而非全局、全局 `allowlists` 无 `targetRules` 时保留全局（行 153–275） |
| [LICENSE](gitleaks/LICENSE) | `LICENSE` | MIT 许可证全文（Copyright (c) 2019 Zachary Rice） |

### `wstg/`（4 个章节文件 + LICENSE）

| 库内文件 | 上游原始路径 | 角色 |
| --- | --- | --- |
| [03-Review_Old_Backup_and_Unreferenced_Files_for_Sensitive_Information.md](wstg/document/06-Configuration_and_Deployment_Management/03-Review_Old_Backup_and_Unreferenced_Files_for_Sensitive_Information.md) | `document/06-Configuration_and_Deployment_Management/03-Review_Old_Backup_and_Unreferenced_Files_for_Sensitive_Information.md` | 备份后缀/敏感扩展名/特殊路径 `.git/` `.docker/` 分类表（行 51–58）、`.inc` 被当纯文本返回示例、8.3 短文件名（行 64–74）、盲猜词表派生（行 139–142）、云存储遗留 `tfstate`/`.env`/数据库导出/CI 构建产物与“空占位对象非发现”核对（行 176–183）、Web 目录不存配置/数据文件的修复原则（行 198–211） |
| [09-Cloud_Storage.md](wstg/document/06-Configuration_and_Deployment_Management/09-Cloud_Storage.md) | `document/06-Configuration_and_Deployment_Management/09-Cloud_Storage.md` | S3/Azure Blob/GCS URL 形态与 List/Get/Write 探针、`Blob` 与 `Container` 公共访问差异、`allUsers`/`allAuthenticatedUsers`/`AuthenticatedUsers` 区别、Block Public Access、预签名/SAS URL 过期/作用域/日志泄露/不可单独吊销、对象版本与 lifecycle/跨区域复制导致“已删除”数据仍可恢复（行 25–90） |
| [04-Enumerate_Infrastructure_and_Application_Admin_Interfaces.md](wstg/document/06-Configuration_and_Deployment_Management/04-Enumerate_Infrastructure_and_Application_Admin_Interfaces.md) | `document/06-Configuration_and_Deployment_Management/04-Enumerate_Infrastructure_and_Application_Admin_Interfaces.md` | Spring Actuator `/actuator/env` `/heapdump` `/httptrace` `/mappings` `/loggers`、Django `DEBUG=True`/admin、Kong Admin 历史默认 8001 无认证、Jenkins `/script` 与匿名/默认口令/设置向导未收尾等管理面与 CI/CD 控制台核对项（行 139–164） |
| [05-Review_Web_Page_Content_for_Information_Leakage.md](wstg/document/05-Information_Gathering/05-Review_Web_Page_Content_for_Information_Leakage.md) | `document/05-Information_Gathering/05-Review_Web_Page_Content_for_Information_Leakage.md` | HTML 注释/元数据中的 SQL、用户名口令、内网 IP（行 23–27）、JS 链接与 `jsluice`/LinkFinder 提取（行 125–135）、Source Map 以 `.js.map` 命名探测及 `sources` 泄露构建机绝对路径 `/home/sysadmin/...` 示例（行 140–161） |
| [LICENSE](wstg/LICENSE) | `LICENSE` | WSTG CC BY-SA 4.0 许可证全文 |

## 边界与核验

- 未复制 gitleaks 的测试文件、报告模板目录、`cmd/git.go` 或 Go 依赖 `vendor/`（本批未 vendor 化克隆）；`detect.go` 中的 `IsNew` 定义所在文件未单独归档，正文只引用已归档的调用点与指纹构造。
- 未复制 WSTG 未选中的 Host Header Injection、Application Platform Configuration 等章节；上游原文内部指向这些未选章节的相对链接在离线库内不可展开属预期边界（上游原件本身受校验清单保护）。
- 哈希用 PowerShell `Get-FileHash -Algorithm SHA256` 计算，写入 `SHA256SUMS.txt`。

证据状态：`静态摘录`。所有源码与文档行号均按上述固定 commit 静态核对；未在本机运行 gitleaks 扫描任何真实或第三方仓库，也未向任何云桶执行写入探针。
