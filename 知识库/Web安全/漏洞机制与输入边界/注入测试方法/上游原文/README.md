# 上游原文清单（LDAP / XPath / SSTI / ORM 注入测试方法）

取得时间：2026-12-24。所有文件均为按固定提交复制的原文，未改写、未执行其中的测试载荷；校验值见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。

## OWASP Web Security Testing Guide（WSTG）

- 来源 URL：https://github.com/OWASP/wstg
- 固定提交：`9416755578669d3ba84bfcd95b88f32581debaa3`（`git clone --depth 1`）
- 许可：CC BY-SA 4.0（见 `OWASP-WSTG/LICENSE`）；原文署名保留，独立归档，不并入自写 MIT 内容
- 适用条件：仅作授权测试的方法论与语法边界核对；文中示例域名与数据出自上游，不在本库复现，不针对第三方部署执行

| 文件（相对本目录） | 对应章节与用途 |
| --- | --- |
| `OWASP-WSTG/LICENSE` | CC BY-SA 4.0 许可全文 |
| `OWASP-WSTG/document/11-Injection/03-LDAP_Injection.md` | WSTG-INJT-03：LDAP 过滤器前缀语法、元字符表、搜索过滤与登录绕过示例 |
| `OWASP-WSTG/document/11-Injection/04-XPath_Injection.md` | WSTG-INJT-04：XPath 1.0 与 2.0+ 差异、恒真条件、盲注与无 ACL 约束 |
| `OWASP-WSTG/document/11-Injection/07-Server-side_Template_Injection.md` | WSTG-INJT-07：SSTI 文本/代码上下文、引擎识别、指令语法与沙箱前提 |
| `OWASP-WSTG/document/11-Injection/01.6-ORM_Injection.md` | ORM 注入与 SQL/ORM 边界，位置参数与原始查询 API 的分工 |

> 说明：WSTG 章节按提交当时的 `document/11-Injection/` 路径保存；本目录只归档上述 4 篇与注入边界直接相关的章节，不复制整库。
