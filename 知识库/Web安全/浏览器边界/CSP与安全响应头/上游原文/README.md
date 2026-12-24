# CSP 与安全响应头：上游原文清单

本目录归档两组互补上游：Google `csp-evaluator` 的 TypeScript 解析与策略检查源码（解释 nonce/hash/`strict-dynamic`/白名单绕过与 CSP 版本差异），以及 OWASP WSTG 关于 CSP、附加浏览器安全响应头、HSTS 的测试章节。文件均用 `git archive` 原样导出，未修改内容与换行；逐文件摘要见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源、固定版本与许可

| 项目子目录 | 来源 URL | 固定版本 | 提交时间 | 取得时间 | 许可与 LICENSE |
| --- | --- | --- | --- | --- | --- |
| `csp-evaluator/` | `https://github.com/google/csp-evaluator`（`git clone --depth 1`） | commit `ad530f3ae5473f9e03c8bf500ee0ada8d9e9b822`（分支 `master`） | `2026-05-26T05:52:14-07:00` | 2026-12-24 | Apache License 2.0，见 [csp-evaluator/LICENSE](csp-evaluator/LICENSE)（11,357 字节） |
| `wstg/` | `https://github.com/OWASP/wstg`（`git clone --depth 1`） | commit `9416755578669d3ba84bfcd95b88f32581debaa3`（分支 `master`） | `2026-12-23T17:51:44-05:00` | 2026-12-24 | CC BY-SA 4.0，见 [wstg/LICENSE](wstg/LICENSE)（20,561 字节） |

- 两组上游均非 MIT：**独立归档，不并入自写 MIT 内容**。`csp-evaluator` 归档源码保留原 Apache-2.0 头部注释与 LICENSE；WSTG 原文遵循 CC BY-SA 4.0 署名与相同方式共享条款。自写拆解只作事实性短句引用、行号定位与独立中文分析，不把上游文件内容并入自写 MIT 文本。
- `csp-evaluator` 的 `package.json`/编译产物/`node_modules`/测试文件未归档，因此不能直接在本目录运行 `npm test`；若需复现工具输出，应另行克隆对应固定 commit 构建，不在本库执行。

## 文件说明

### `csp-evaluator/`（6 个源码文件 + LICENSE）

| 库内文件 | 上游原始路径 | 角色 |
| --- | --- | --- |
| [csp.ts](csp-evaluator/csp.ts) | `csp.ts` | `Csp.getEffectiveCsp(cspVersion)` 处理 CSP1/2/3 对 `unsafe-inline`、nonce/hash、`strict-dynamic` 的忽略与移除；`getEffectiveDirective` 的 `default-src` 回退边界；`STRICT_NONCE_PATTERN` 与 Base64 字符集判定（行 83–185、378–388 等） |
| [parser.ts](csp-evaluator/parser.ts) | `parser.ts` | `CspParser.parse` 以 `;` 切分指令、指令名转小写、同名指令仅保留第一次出现（`directiveName in this.csp.directives` 后 `continue`）、keyword/scheme 值转小写而 nonce/hash 保持大小写（行 45–98） |
| [checks/parser_checks.ts](csp-evaluator/checks/parser_checks.ts) | `checks/parser_checks.ts` | `checkUnknownDirective`（含指令名末尾多冒号）、`checkMissingSemicolon`（下一个指令名被吞成值）、`checkInvalidKeyword`（漏单引号的 `nonce-`/`sha256-`/`unsafe-inline` 等拼写错误） |
| [checks/security_checks.ts](csp-evaluator/checks/security_checks.ts) | `checks/security_checks.ts` | `checkScriptUnsafeInline`（要求传入 `effectiveCsp`）、`unsafe-hashes` 风险、`checkMultipleMissingBaseUriDirective`（nonce 或 hash+`strict-dynamic` 时缺 `base-uri` 的高危判定）、`checkNonceLength`（长度 <8 与字符集） |
| [checks/strictcsp_checks.ts](csp-evaluator/checks/strictcsp_checks.ts) | `checks/strictcsp_checks.ts` | `checkStrictDynamic`（有 host/scheme 白名单却无 `strict-dynamic`）、`checkStrictDynamicNotStandalone`（无 nonce/hash 时单独使用会阻断全部脚本）、`checkUnsafeInlineFallback` 与 `checkAllowlistFallback`（面向不支持新语法的旧浏览器的回退项及“新浏览器忽略”依据） |
| [allowlist_bypasses/jsonp.ts](csp-evaluator/allowlist_bypasses/jsonp.ts) | `allowlist_bypasses/jsonp.ts` | `NEEDS_EVAL`（部分 JSONP/类 JSONP 绕过仅在策略允许 `eval()` 时成立）与 `URLS`（常见被白名单域名上的 JSONP 路径样例，注释明确“仅列最常见路径，非穷尽”） |
| [LICENSE](csp-evaluator/LICENSE) | `LICENSE` | Apache-2.0 许可证全文 |

### `wstg/`（3 个章节文件 + LICENSE）

| 库内文件 | 上游原始路径 | 角色 |
| --- | --- | --- |
| [10-Content_Security_Policy.md](wstg/document/06-Configuration_and_Deployment_Management/10-Content_Security_Policy.md) | `document/06-Configuration_and_Deployment_Management/10-Content_Security_Policy.md` | 强制策略与 Report-Only 区分、`<meta>` CSP 不支持 `frame-ancestors`/`report-uri`/`report-to`/`sandbox`、`*`/`https://*`/`data:`/`wss:` 差异、`default-src` 不覆盖 `base-uri`/`form-action`/`frame-ancestors`、nonce 每响应重生成、hash 空白敏感与 hash gadget、`strict-dynamic` 旧浏览器回退、Trusted Types 强制条件、`report-to` 与 `Reporting-Endpoints` 组名不匹配静默丢报告 |
| [12-Additional_Browser_Security_Controls.md](wstg/document/06-Configuration_and_Deployment_Management/12-Additional_Browser_Security_Controls.md) | `document/06-Configuration_and_Deployment_Management/12-Additional_Browser_Security_Controls.md` | XFO/`frame-ancestors`、`nosniff`、`Referrer-Policy`、`Permissions-Policy`、COOP/COEP、`Clear-Site-Data` 适用边界；废弃头 `X-XSS-Protection`/HPKP/`ALLOW-FROM`；空值/拼写/重复/位置错误；HTTP 与 `<meta>` 双定义；`Connection` 跳一跳头剥离（`X-Forwarded-For`、`X-Authenticated-User` 示例） |
| [06-HTTP_Strict_Transport_Security.md](wstg/document/06-Configuration_and_Deployment_Management/06-HTTP_Strict_Transport_Security.md) | `document/06-Configuration_and_Deployment_Management/06-HTTP_Strict_Transport_Security.md` | `max-age` 与 `includeSubDomains` 影响面、`preload` 指令本身无浏览器效果（取决于 Chromium preload list 实际成员）、TOFU 首访明文窗口、`includeSubDomains` 对邮件/测试子域可用性影响、回滚耗时与测试时不得擅自提交 preload |
| [LICENSE](wstg/LICENSE) | `LICENSE` | WSTG CC BY-SA 4.0 许可证全文 |

## 排除范围与核验

- 未复制 `csp-evaluator` 的 `node_modules`、编译 JS、测试快照与 `allowlist_bypasses` 中其余 Angular/Flash 条目（主文档只引用已归档 JSONP 与核心检查，避免超量复制）；未复制 WSTG 图片与相邻未选章节。
- SHA-256 使用 PowerShell `Get-FileHash -Algorithm SHA256` 逐文件计算，写入 `SHA256SUMS.txt`（格式 `<hash>  <相对本目录路径>`，正斜杠分隔）。

证据状态：`静态摘录`。所有源码行号与策略行为均按上述固定 commit 静态核对；未在本机启动浏览器版本矩阵或运行 `csp-evaluator`。
